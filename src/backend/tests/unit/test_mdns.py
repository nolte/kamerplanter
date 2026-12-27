"""Tests for mDNS/Zeroconf service announcement."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from zeroconf import ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

from app.common.mdns import (
    MDNS_SERVICE_TYPE,
    MdnsAnnouncer,
    create_service_info,
    generate_instance_id,
    local_addresses,
)


class TestGenerateInstanceId:
    def test_format(self) -> None:
        iid = generate_instance_id()
        assert iid.startswith("kp-")
        assert len(iid) == 11  # "kp-" + 8 hex chars

    def test_uniqueness(self) -> None:
        ids = {generate_instance_id() for _ in range(100)}
        assert len(ids) == 100


class TestCreateServiceInfo:
    def test_required_txt_records(self) -> None:
        info = create_service_info(
            port=8000,
            version="1.0.0",
            mode="full",
            instance_id="kp-abc123",
        )
        assert isinstance(info, ServiceInfo)
        assert info.type == MDNS_SERVICE_TYPE
        assert info.port == 8000

        props = info.properties
        assert props[b"version"] == b"1.0.0"
        assert props[b"mode"] == b"full"
        assert props[b"api_path"] == b"/api"
        assert props[b"instance_id"] == b"kp-abc123"

    def test_optional_tenant(self) -> None:
        info = create_service_info(
            port=8000,
            version="1.0.0",
            mode="full",
            instance_id="kp-abc123",
            tenant="my-garden",
        )
        assert info.properties[b"tenant"] == b"my-garden"

    def test_no_tenant_when_omitted(self) -> None:
        info = create_service_info(
            port=8000,
            version="1.0.0",
            mode="light",
            instance_id="kp-abc123",
        )
        assert b"tenant" not in info.properties

    def test_custom_api_path(self) -> None:
        info = create_service_info(
            port=8000,
            version="1.0.0",
            mode="full",
            api_path="/custom/api",
            instance_id="kp-abc123",
        )
        assert info.properties[b"api_path"] == b"/custom/api"

    def test_light_mode(self) -> None:
        info = create_service_info(
            port=8000,
            version="1.0.0",
            mode="light",
            instance_id="kp-abc123",
        )
        assert info.properties[b"mode"] == b"light"


class TestAddresses:
    def test_a_service_names_the_given_addresses(self) -> None:
        info = create_service_info(
            port=8000, version="1.0.0", mode="full", instance_id="kp-test", addresses=["192.168.1.20"]
        )
        assert info.parsed_addresses() == ["192.168.1.20"]

    def test_the_default_is_the_local_address(self) -> None:
        with patch("app.common.mdns.local_addresses", return_value=["10.0.0.7"]):
            info = create_service_info(port=8000, version="1.0.0", mode="full", instance_id="kp-test")
        assert info.parsed_addresses() == ["10.0.0.7"]

    def test_the_local_address_is_never_loopback(self) -> None:
        assert all(not address.startswith("127.") for address in local_addresses())

    def test_a_host_without_a_route_has_no_address(self) -> None:
        with patch("app.common.mdns.socket.socket") as socket_cls:
            socket_cls.return_value.__enter__.return_value.connect.side_effect = OSError("unreachable")
            assert local_addresses() == []


def _done() -> asyncio.Future[None]:
    """Stand in for the broadcast task the zeroconf calls return."""
    future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    future.set_result(None)
    return future


def _info(addresses: list[str] | None = None) -> ServiceInfo:
    return create_service_info(
        port=8000,
        version="1.0.0",
        mode="full",
        instance_id="kp-test",
        addresses=["192.168.1.20"] if addresses is None else addresses,
    )


class TestMdnsAnnouncer:
    async def test_registration_runs_on_the_running_loop(self) -> None:
        """The real zeroconf engine registers and says goodbye inside a loop.

        The blocking ``Zeroconf.register_service`` raised ``EventLoopBlocked``
        here (#3400); the engine is real, so that regression would fail this
        test. It is pinned to loopback, so nothing is announced on the network
        of the machine that runs the test.
        """
        goodbyes: list[str] = []

        class LoopbackZeroconf(AsyncZeroconf):
            def __init__(self) -> None:
                super().__init__(interfaces=["127.0.0.1"])
                send = self.zeroconf.async_send

                def spy(out: Any, *args: Any, **kwargs: Any) -> None:
                    goodbyes.extend(record.name for record, _ in out.answers if record.ttl == 0)
                    send(out, *args, **kwargs)

                self.zeroconf.async_send = spy  # type: ignore[method-assign]

        announcer = MdnsAnnouncer(_info(["127.0.0.1"]))
        with patch("app.common.mdns.AsyncZeroconf", LoopbackZeroconf):
            try:
                await asyncio.wait_for(announcer.start(), timeout=20)
                if announcer._zeroconf is None:
                    pytest.skip("no loopback multicast socket available")
            finally:
                await asyncio.wait_for(announcer.stop(), timeout=20)

        assert announcer._zeroconf is None
        # Closing before the goodbye was sent used to drop it.
        assert goodbyes

    async def test_start_registers_and_stop_unregisters(self) -> None:
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            zeroconf = zeroconf_cls.return_value
            zeroconf.async_register_service = AsyncMock(return_value=_done())
            zeroconf.async_unregister_service = AsyncMock(return_value=_done())
            zeroconf.async_close = AsyncMock()
            info = _info()
            announcer = MdnsAnnouncer(info)

            await announcer.start()
            await announcer.stop()

        zeroconf.async_register_service.assert_awaited_once_with(info)
        zeroconf.async_unregister_service.assert_awaited_once_with(info)
        zeroconf.async_close.assert_awaited_once()

    async def test_a_failed_registration_does_not_raise(self) -> None:
        """Discovery is optional: startup goes on and the socket is released."""
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            zeroconf = zeroconf_cls.return_value
            zeroconf.async_register_service = AsyncMock(side_effect=OSError("no multicast"))
            zeroconf.async_unregister_service = AsyncMock(return_value=_done())
            zeroconf.async_close = AsyncMock()
            announcer = MdnsAnnouncer(_info())

            await announcer.start()
            await announcer.stop()

        zeroconf.async_close.assert_awaited_once()
        zeroconf.async_unregister_service.assert_not_awaited()

    async def test_a_service_without_an_address_is_not_registered(self) -> None:
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            await MdnsAnnouncer(_info([])).start()

        zeroconf_cls.assert_not_called()

    async def test_stop_without_start_is_noop(self) -> None:
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            await MdnsAnnouncer(_info()).stop()

        zeroconf_cls.assert_not_called()

    async def test_a_failed_cleanup_after_a_failed_registration_does_not_raise(self) -> None:
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            zeroconf = zeroconf_cls.return_value
            zeroconf.async_register_service = AsyncMock(side_effect=OSError("no multicast"))
            zeroconf.async_close = AsyncMock(side_effect=RuntimeError("already closed"))

            await MdnsAnnouncer(_info()).start()

    def test_a_host_without_ipv4_has_no_address(self) -> None:
        with patch("app.common.mdns.socket.socket", side_effect=OSError("address family not supported")):
            assert local_addresses() == []
