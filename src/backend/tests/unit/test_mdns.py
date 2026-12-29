"""Tests for mDNS/Zeroconf service announcement."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError
from zeroconf import ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

from app.common.mdns import (
    MDNS_SERVICE_TYPE,
    MdnsAnnouncer,
    announced_external_url,
    create_service_info,
    local_addresses,
)
from app.config.settings import Settings
from app.domain.services.instance_identity_service import generate_instance_id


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

    def test_external_url_only_when_there_is_one(self) -> None:
        def properties(external_url: str | None) -> dict[bytes, bytes | None]:
            return create_service_info(
                port=8000, version="1", mode="full", instance_id="kp-a", external_url=external_url
            ).properties

        assert properties("https://garden.example")[b"external_url"] == b"https://garden.example"
        assert b"external_url" not in properties(None)


class TestAnnouncedExternalUrl:
    @pytest.mark.parametrize(
        ("configured", "announced"),
        [
            ("https://garden.example", "https://garden.example"),
            ("http://192.168.1.50:8080/", "http://192.168.1.50:8080"),
            ("https://example.org/garden/", "https://example.org/garden"),
            ("https://[2001:db8::1]:8443", "https://[2001:db8::1]:8443"),
            ("https://garden.example.", "https://garden.example"),
        ],
    )
    def test_a_public_url_is_announced(self, configured: str, announced: str) -> None:
        assert announced_external_url(configured) == announced

    def test_credentials_query_and_fragment_stay_private(self) -> None:
        assert (
            announced_external_url("https://user:secret@garden.example/x?token=abc#frag") == "https://garden.example/x"
        )

    @pytest.mark.parametrize(
        "configured",
        [
            "http://localhost:5173",  # the default
            "http://127.0.0.1:8080",
            "http://[::1]:8080",
            "http://0.0.0.0:8080",
            "http://localhost.:8080",
            "http://app.localhost:8080",
            "http://127.1:8080",
            "http://2130706433",  # 127.0.0.1 as one number
            "http://[::ffff:127.0.0.1]:8080",
            "http://169.254.7.7:8080",
            "http://[fe80::1]:8080",
            "http://kamerplanter-frontend",  # a name only the cluster resolves
            "garden.example",
            "ftp://garden.example",
            "",
            "https://garden.example:notaport",
            "https://garden.example:99999",
            "https://[broken",
            f"https://garden.example/{'x' * 300}",  # does not fit one TXT string
        ],
    )
    def test_an_unusable_url_is_left_out(self, configured: str) -> None:
        assert announced_external_url(configured) is None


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

    @pytest.mark.parametrize("address", ["127.0.0.1", "169.254.7.7", "0.0.0.0"])
    def test_an_address_home_assistant_discards_is_not_used(self, address: str) -> None:
        with patch("app.common.mdns.socket.socket") as socket_cls:
            socket_cls.return_value.__enter__.return_value.getsockname.return_value = (address, 9)
            assert local_addresses() == []

    def test_a_host_without_a_route_has_no_address(self) -> None:
        with patch("app.common.mdns.socket.socket") as socket_cls:
            socket_cls.return_value.__enter__.return_value.connect.side_effect = OSError("unreachable")
            assert local_addresses() == []


def _done() -> asyncio.Future[None]:
    """Stand in for the broadcast task the zeroconf calls return."""
    future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    future.set_result(None)
    return future


async def _hang(*_args: Any, **_kwargs: Any) -> None:
    await asyncio.Event().wait()


def _loopback_zeroconf(interfaces: object = None) -> AsyncZeroconf:
    """The real engine, kept off the network of the machine that runs the test."""
    return AsyncZeroconf(interfaces=["127.0.0.1"])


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
            def __init__(self, interfaces: object = None) -> None:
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
                assert announcer._zeroconf is not None, "the registration failed; see the logged warning"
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

        # Not on every interface: the default would include container bridges, a VPN or a guest network.
        zeroconf_cls.assert_called_once_with(interfaces=["192.168.1.20"])
        zeroconf.async_register_service.assert_awaited_once_with(info, cooperating_responders=True)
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

    @pytest.mark.parametrize("instance_id", ["kp-test", "a" * 49, "a" * 64], ids=["short", "long", "longest"])
    async def test_every_instance_id_the_setting_admits_can_be_registered(self, instance_id: str) -> None:
        """A DNS label ends at 63 bytes; ``INSTANCE_ID`` may have 64 (measured: 49 and more were refused)."""
        info = create_service_info(
            port=8000, version="1", mode="full", instance_id=instance_id, addresses=["192.168.1.20"]
        )
        announcer = MdnsAnnouncer(info)
        with patch("app.common.mdns.AsyncZeroconf", _loopback_zeroconf):
            await announcer.start()
            registered = announcer._zeroconf is not None
            await announcer.stop()

        assert registered
        assert info.properties[b"instance_id"] == instance_id.encode()

    async def test_two_replicas_announce_the_same_instance(self) -> None:
        """Replicas share the stored id; a uniqueness probe would refuse all but the first."""
        first, second = MdnsAnnouncer(_info()), MdnsAnnouncer(_info())
        with patch("app.common.mdns.AsyncZeroconf", _loopback_zeroconf):
            await first.start()
            await second.start()
            registered = [first._zeroconf is not None, second._zeroconf is not None]
            await first.stop()
            await second.stop()

        assert registered == [True, True]

    async def test_a_hanging_registration_is_given_up(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.common.mdns.MDNS_TIMEOUT_SECONDS", 0.05)
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            zeroconf = zeroconf_cls.return_value
            zeroconf.async_register_service = AsyncMock(side_effect=_hang)
            zeroconf.async_close = AsyncMock(side_effect=_hang)
            announcer = MdnsAnnouncer(_info())

            await asyncio.wait_for(announcer.start(), timeout=5)

        assert announcer._zeroconf is None
        zeroconf.async_close.assert_awaited_once()

    @pytest.mark.parametrize("failure", ["raises", "hangs"])
    async def test_a_failing_goodbye_still_releases_the_sockets(
        self, failure: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("app.common.mdns.MDNS_TIMEOUT_SECONDS", 0.05)
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            zeroconf = zeroconf_cls.return_value
            zeroconf.async_register_service = AsyncMock(return_value=_done())
            zeroconf.async_unregister_service = AsyncMock(
                side_effect=OSError("network is down") if failure == "raises" else _hang
            )
            zeroconf.async_close = AsyncMock()
            announcer = MdnsAnnouncer(_info())

            await announcer.start()
            await asyncio.wait_for(announcer.stop(), timeout=5)

        zeroconf.async_close.assert_awaited_once()

    @pytest.mark.parametrize("step", ["start", "stop"])
    async def test_a_cancelled_step_releases_the_sockets(self, step: str) -> None:
        with patch("app.common.mdns.AsyncZeroconf") as zeroconf_cls:
            zeroconf = zeroconf_cls.return_value
            zeroconf.async_register_service = AsyncMock(side_effect=_hang)
            zeroconf.async_unregister_service = AsyncMock(side_effect=_hang)
            zeroconf.async_close = AsyncMock()
            announcer = MdnsAnnouncer(_info())
            if step == "stop":
                announcer._zeroconf = zeroconf

            task = asyncio.create_task(getattr(announcer, step)())
            await asyncio.sleep(0.01)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

        zeroconf.async_close.assert_awaited_once()


class TestInstanceIdSetting:
    @pytest.mark.parametrize("value", ["", "a", "kp-homelab-01", "a" * 64])
    def test_a_dns_label_is_accepted(self, value: str) -> None:
        assert Settings(instance_id=value).instance_id == value

    @pytest.mark.parametrize("value", ["-kp", "kp-", "-", "kp_1", "a" * 65])
    def test_anything_else_is_refused(self, value: str) -> None:
        with pytest.raises(ValidationError):
            Settings(instance_id=value)

    def test_a_shortened_host_name_does_not_end_in_a_hyphen(self) -> None:
        info = create_service_info(port=8000, version="1", mode="full", instance_id="a" * 62 + "-b", addresses=[])
        assert info.server == "a" * 62 + ".local."
