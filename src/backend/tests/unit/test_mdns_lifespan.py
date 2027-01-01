"""The application start and stop with ``MDNS_ENABLED`` (#3400).

Drives the real lifespan. What needs a database or another service is stubbed; the zeroconf
engine is real but bound to loopback, so nothing is announced on the network of the machine that
runs the tests. A second engine on loopback plays Home Assistant.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest
import zeroconf._core as zeroconf_core
from zeroconf import ServiceInfo, ServiceListener, Zeroconf
from zeroconf.asyncio import AsyncZeroconf

from app import main
from app.config.settings import Settings, settings
from app.domain.engines.notification_channel_registry import NotificationChannelRegistry
from app.domain.interfaces.instance_identity_repository import IInstanceIdentityRepository
from app.domain.services.instance_identity_service import InstanceIdentityService

_TYPE = "_kamerplanter._tcp.local."
_ADDRESS = "192.168.1.20"
_DISCOVERY_SECONDS = 10


class _Repository(IInstanceIdentityRepository):
    def __init__(self) -> None:
        self.stored: str | None = None

    def get_or_create(self, candidate: str) -> str:
        self.stored = self.stored or candidate
        return self.stored


@pytest.fixture
def repository(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Repository]:
    """Stub every other start-up step and switch mDNS on."""
    repo = _Repository()
    for name in ("setup_logging", "get_connection", "ensure_collections", "record_client_event_indexes"):
        monkeypatch.setattr(main, name, MagicMock())
    for name in ("get_soil_hazard_knowledge_source", "close_connection", "freeze_startup_heap", "stop_metrics_server"):
        monkeypatch.setattr(main, name, MagicMock())
    monkeypatch.setattr(main, "enforce_default_secret_gate", MagicMock(return_value=[]))
    monkeypatch.setattr(main, "get_ha_client", MagicMock(return_value=None))
    monkeypatch.setattr(main, "get_public_profile_switch", MagicMock())
    monkeypatch.setattr(main, "start_configured_metrics_server", MagicMock(return_value=None))
    monkeypatch.setattr("app.migrations.framework.runner.run_pending_migrations", MagicMock())
    monkeypatch.setattr("app.migrations.seeds.registry.run_seeds", MagicMock())
    monkeypatch.setattr(settings, "timescaledb_enabled", False)
    monkeypatch.setattr(settings, "mdns_enabled", True)
    monkeypatch.setattr(settings, "instance_id", "")
    monkeypatch.setattr(settings, "app_base_url", "http://localhost:5173")

    # ``raising=False``: the same file runs against the code before the fix, which has neither.
    monkeypatch.setattr("app.common.mdns.local_addresses", lambda: [_ADDRESS], raising=False)
    monkeypatch.setattr(
        main,
        "get_instance_identity_service",
        lambda: InstanceIdentityService(repo, configured_id=settings.instance_id),
        raising=False,
    )
    create_sockets = zeroconf_core.create_sockets
    monkeypatch.setattr(
        zeroconf_core,
        "create_sockets",
        lambda _interfaces, *args, **kwargs: create_sockets(["127.0.0.1"], *args, **kwargs),
    )
    yield repo
    NotificationChannelRegistry.clear()


class _Browser(ServiceListener):
    """Plays Home Assistant: records which services of one installation appear and go.

    Only the named instance: parallel test workers share the loopback multicast group.
    """

    def __init__(self, instance_id: str) -> None:
        self._instance_id = instance_id
        self.appeared: asyncio.Queue[str] = asyncio.Queue()
        self.gone: asyncio.Queue[str] = asyncio.Queue()

    def add_service(self, _zc: Zeroconf, _type: str, name: str) -> None:
        if self._instance_id in name:
            self.appeared.put_nowait(name)

    def remove_service(self, _zc: Zeroconf, _type: str, name: str) -> None:
        if self._instance_id in name:
            self.gone.put_nowait(name)

    def update_service(self, _zc: Zeroconf, _type: str, name: str) -> None:
        """Required by the interface; nothing here depends on it."""


@asynccontextmanager
async def _browsing(instance_id: str) -> AsyncIterator[tuple[AsyncZeroconf, _Browser]]:
    async with AsyncZeroconf() as engine:
        browser = _Browser(instance_id)
        await engine.async_add_service_listener(_TYPE, browser)
        yield engine, browser


async def _resolve(engine: AsyncZeroconf, browser: _Browser) -> ServiceInfo:
    # The queries go out after about 0, 1 and 3 seconds; an answer to the third needs more than 3.
    async with asyncio.timeout(_DISCOVERY_SECONDS):
        name = await browser.appeared.get()
    info = await engine.async_get_service_info(_TYPE, name, timeout=_DISCOVERY_SECONDS * 1000)
    assert info is not None
    return info


@asynccontextmanager
async def _running(repository: _Repository) -> AsyncIterator[ServiceInfo]:
    """The started application, as a browser that starts after it resolves it."""
    async with main.lifespan(main.app):
        instance_id = settings.instance_id or repository.stored
        assert instance_id is not None
        async with _browsing(instance_id) as (engine, browser):
            info = await _resolve(engine, browser)
        yield info


async def test_a_started_backend_can_be_discovered(repository: _Repository, monkeypatch: pytest.MonkeyPatch) -> None:
    # Assembled at runtime (BACKEND.md §16.3): a URL with credentials is a scanner hit.
    monkeypatch.setattr(settings, "app_base_url", f"https://{':'.join(['ops', 'secret'])}@garden.example")
    monkeypatch.setattr(settings, "mdns_port", 8123)

    async with _running(repository) as info:
        assert info.parsed_addresses() == [_ADDRESS]
        assert info.port == 8123
        # The whole record: anything added here is readable by every device on the network.
        assert info.decoded_properties == {
            "version": settings.app_version,
            "mode": settings.kamerplanter_mode,
            "api_path": "/api",
            "instance_id": repository.stored,
            "external_url": "https://garden.example",
        }


async def test_a_shutdown_withdraws_the_service_from_a_browser_that_knows_it(
    repository: _Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The browser has the record cached, so only a goodbye makes it go this early (it lives 75 minutes)."""
    monkeypatch.setattr(settings, "instance_id", "kp-goodbye")

    async with _browsing("kp-goodbye") as (engine, browser):
        async with main.lifespan(main.app):
            await _resolve(engine, browser)
            assert browser.gone.empty()
        async with asyncio.timeout(_DISCOVERY_SECONDS):
            await browser.gone.get()


async def test_the_id_survives_a_restart_and_the_setting_overrides_it(
    repository: _Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str | None] = []
    for configured in ("", "", "kp-homelab"):
        monkeypatch.setattr(settings, "instance_id", configured)
        async with _running(repository) as info:
            seen.append(info.decoded_properties["instance_id"])

    assert seen == [repository.stored, repository.stored, "kp-homelab"]


@pytest.mark.parametrize("failure", ["raises", "hangs"])
async def test_a_broken_zeroconf_stops_neither_start_nor_shutdown(
    repository: _Repository, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    async def hang(*_args: object, **_kwargs: object) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr("app.common.mdns.MDNS_TIMEOUT_SECONDS", 0.05)
    effect = OSError("no multicast") if failure == "raises" else hang
    monkeypatch.setattr(AsyncZeroconf, "async_register_service", AsyncMock(side_effect=effect))
    monkeypatch.setattr(AsyncZeroconf, "async_close", AsyncMock(side_effect=effect))
    served = False

    async with asyncio.timeout(10), main.lifespan(main.app):
        served = True

    assert served
    main.close_connection.assert_called_once()  # type: ignore[attr-defined]


async def test_a_failing_id_store_does_not_stop_the_start(
    repository: _Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repository, "get_or_create", MagicMock(side_effect=RuntimeError("database is read-only")))
    served = False

    async with main.lifespan(main.app):
        served = True

    assert served


async def test_a_start_that_fails_announces_nothing(repository: _Repository, monkeypatch: pytest.MonkeyPatch) -> None:
    """An announcement nobody withdraws stays visible until its records expire."""
    monkeypatch.setattr(main, "start_configured_metrics_server", MagicMock(side_effect=OSError("port in use")))
    register = AsyncMock()
    monkeypatch.setattr(AsyncZeroconf, "async_register_service", register)

    with pytest.raises(OSError, match="port in use"):
        async with main.lifespan(main.app):
            pass  # pragma: no cover - the start fails

    register.assert_not_awaited()


def test_mdns_is_off_by_default() -> None:
    assert Settings.model_fields["mdns_enabled"].default is False


async def test_nothing_is_announced_when_it_is_off(repository: _Repository, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mdns_enabled", False)
    register = AsyncMock()
    monkeypatch.setattr(AsyncZeroconf, "async_register_service", register)

    async with main.lifespan(main.app):
        pass

    register.assert_not_awaited()
    assert repository.stored is None
