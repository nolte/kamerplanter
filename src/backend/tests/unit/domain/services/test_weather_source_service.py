"""Unit tests for the REQ-046 ``WeatherSourceService`` (PR-4, Welle 2).

Covers the substantive logic: OWM key encryption + preservation-on-unchanged
(AC-8), the denormalized ``Site.weather_source_priority`` view, the site
ownership guard (AC-11), the available-sources provider filter, and the unsaved
connection test (AC-7).
"""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from unittest.mock import MagicMock

import httpx
import pytest
from cryptography.fernet import Fernet

from app.api.v1.tenant_scoped.weather.schemas import (
    HaSensorMappingRequest,
    WeatherSourceConfigRequest,
    WeatherSourceEntryRequest,
    WeatherSourceHaConfigRequest,
    WeatherSourcePublicConfigRequest,
)
from app.common.exceptions import NotFoundError
from app.domain.engines.encryption_engine import EncryptionEngine
from app.domain.interfaces.weather_adapter import WeatherAdapter
from app.domain.models.site import Site
from app.domain.models.weather import (
    WeatherForecast,
    WeatherSourceConfig,
    WeatherSourceEntry,
    WeatherSourceHaConfig,
    WeatherSourcePublicConfig,
)
from app.domain.services.weather_adapter_registry import WeatherAdapterRegistry
from app.domain.services.weather_source_service import _MASKED_SECRET, WeatherSourceService
from tests.support.ha_entity_grants import grant_service

TENANT_KEY = "t-1"
SITE_KEY = "site-1"


def _site(tenant_key: str = TENANT_KEY) -> Site:
    return Site(_key=SITE_KEY, tenant_key=tenant_key, name="Garden", gps_coordinates=(52.5, 13.4))


def _forecast(source: str) -> WeatherForecast:
    return WeatherForecast(
        site_key="",
        forecast_date=datetime.now(tz=UTC).date(),
        source=source,
        fetched_at=datetime.now(tz=UTC),
        temp_min_c=5.0,
        temp_max_c=12.0,
    )


@pytest.fixture
def registry_guard():
    original = WeatherAdapterRegistry._adapters.copy()
    WeatherAdapterRegistry.clear()
    yield
    WeatherAdapterRegistry._adapters = original


def _build_service(*, site=None, existing=None, ha_client=None, encryption=None):
    site_repo = MagicMock()
    site_repo.get_site_by_key.return_value = site if site is not None else _site()
    config_repo = MagicMock()
    config_repo.get_by_site.return_value = existing
    config_repo.upsert.side_effect = lambda cfg: cfg
    engine = encryption if encryption is not None else EncryptionEngine(Fernet.generate_key().decode())
    service = WeatherSourceService(
        weather_source_config_repo=config_repo,
        site_repo=site_repo,
        encryption_engine=engine,
        ha_client_factory=lambda: ha_client,
        # MT-015 (#2112): the HA entities these tests name are granted to the site's
        # tenant; the allowlist has its own tests.
        ha_entity_grants=grant_service({TENANT_KEY: {"weather.home", "sensor.outside_temp"}}),
    )
    return service, config_repo, site_repo, engine


def _public_entry_request(api_key=None, units_hint=None):
    return WeatherSourceEntryRequest(
        source_name="openweathermap",
        kind="public",
        enabled=True,
        public_config=WeatherSourcePublicConfigRequest(api_key=api_key, units_hint=units_hint),
    )


class TestSaveConfig:
    def test_new_owm_key_is_encrypted(self):
        service, config_repo, _, engine = _build_service()
        request = WeatherSourceConfigRequest(sources=[_public_entry_request(api_key="plain-secret")])

        saved = service.save_config(SITE_KEY, TENANT_KEY, "user-1", request).config

        stored = saved.sources[0].config
        assert isinstance(stored, WeatherSourcePublicConfig)
        assert stored.api_key_ref is not None
        assert stored.api_key_ref != "plain-secret"  # ciphertext, not plaintext
        assert engine.decrypt(stored.api_key_ref) == "plain-secret"
        config_repo.upsert.assert_called_once()

    def test_masked_key_preserves_existing_ciphertext(self):
        existing = WeatherSourceConfig(
            site_key=SITE_KEY,
            tenant_key=TENANT_KEY,
            sources=[
                WeatherSourceEntry(
                    source_name="openweathermap",
                    kind="public",
                    config=WeatherSourcePublicConfig(api_key_ref="stored-cipher"),
                )
            ],
        )
        service, _, _, _ = _build_service(existing=existing)
        request = WeatherSourceConfigRequest(sources=[_public_entry_request(api_key=_MASKED_SECRET)])

        saved = service.save_config(SITE_KEY, TENANT_KEY, "user-1", request).config

        assert saved.sources[0].config.api_key_ref == "stored-cipher"

    def test_empty_key_preserves_existing_ciphertext(self):
        existing = WeatherSourceConfig(
            site_key=SITE_KEY,
            tenant_key=TENANT_KEY,
            sources=[
                WeatherSourceEntry(
                    source_name="openweathermap",
                    kind="public",
                    config=WeatherSourcePublicConfig(api_key_ref="stored-cipher"),
                )
            ],
        )
        service, _, _, _ = _build_service(existing=existing)
        request = WeatherSourceConfigRequest(sources=[_public_entry_request(api_key=None)])

        saved = service.save_config(SITE_KEY, TENANT_KEY, "user-1", request).config

        assert saved.sources[0].config.api_key_ref == "stored-cipher"

    def test_denormalized_priority_updated_on_site(self):
        service, _, site_repo, _ = _build_service()
        request = WeatherSourceConfigRequest(
            sources=[
                WeatherSourceEntryRequest(source_name="open-meteo", kind="public", enabled=True),
                WeatherSourceEntryRequest(source_name="dwd", kind="public", enabled=False),
            ]
        )

        service.save_config(SITE_KEY, TENANT_KEY, "user-1", request)

        site_repo.update_site.assert_called_once()
        saved_site = site_repo.update_site.call_args.args[1]
        assert saved_site.weather_source_priority == ["open-meteo"]  # only the enabled one

    def test_ha_config_is_stored(self):
        service, _, _, _ = _build_service()
        request = WeatherSourceConfigRequest(
            sources=[
                WeatherSourceEntryRequest(
                    source_name="ha_weather",
                    kind="home_assistant",
                    ha_config=WeatherSourceHaConfigRequest(
                        mode="sensor_mapping",
                        sensor_mapping=HaSensorMappingRequest(temp_max_entity="sensor.outside_temp"),
                    ),
                )
            ]
        )

        saved = service.save_config(SITE_KEY, TENANT_KEY, "user-1", request).config

        stored = saved.sources[0].config
        assert isinstance(stored, WeatherSourceHaConfig)
        assert stored.mode == "sensor_mapping"
        assert stored.sensor_mapping.temp_max_entity == "sensor.outside_temp"


_SITE_BOUND_OPERATIONS = ["get_config", "verify_site_owned", "get_climate_normals", "save_config", "test_source"]


def _refusal(service: WeatherSourceService, operation: str) -> NotFoundError:
    """Run one site-bound operation and return the ``NotFoundError`` it raises.

    ``pytest.raises(NotFoundError)`` is the assertion: a ``ForbiddenError`` (the
    pre-#1871-B8 answer for a foreign site) escapes it and fails the test.
    """
    entry = WeatherSourceEntryRequest(source_name="open-meteo", kind="public")
    empty_request = WeatherSourceConfigRequest(sources=[])
    calls: dict[str, Callable[[], object]] = {
        "get_config": lambda: service.get_config(SITE_KEY, TENANT_KEY),
        "verify_site_owned": lambda: service.verify_site_owned(SITE_KEY, TENANT_KEY),
        "get_climate_normals": lambda: service.get_climate_normals(SITE_KEY, TENANT_KEY),
        "save_config": lambda: service.save_config(SITE_KEY, TENANT_KEY, "user-1", empty_request),
        "test_source": lambda: asyncio.run(service.test_source(SITE_KEY, TENANT_KEY, entry)),
    }
    with pytest.raises(NotFoundError) as exc_info:
        calls[operation]()
    return exc_info.value


class TestOwnershipGuard:
    """A foreign site answers exactly like an unknown one (REQ-046 AC-11, #1871 B8).

    Before the operator decision of 2026-10-03 a foreign site raised a 403 while
    an unknown one raised a 404, so the status alone told a caller that the key
    exists in another tenant.
    """

    @pytest.mark.parametrize("operation", _SITE_BOUND_OPERATIONS)
    def test_foreign_and_unknown_site_refusals_are_identical(self, operation):
        foreign_service, _, _, _ = _build_service(site=_site(tenant_key="other-tenant"))
        unknown_service, _, unknown_sites, _ = _build_service()
        unknown_sites.get_site_by_key.return_value = None

        foreign = _refusal(foreign_service, operation)
        unknown = _refusal(unknown_service, operation)

        assert foreign.status_code == 404
        assert (foreign.status_code, foreign.error_code, foreign.message, foreign.details) == (
            unknown.status_code,
            unknown.error_code,
            unknown.message,
            unknown.details,
        )

    @pytest.mark.parametrize("operation", _SITE_BOUND_OPERATIONS)
    def test_a_foreign_site_does_no_more_work_than_an_unknown_one(self, operation):
        # One site lookup and nothing behind it: neither the config store nor the
        # site document is read further or written.
        service, config_repo, site_repo, _ = _build_service(site=_site(tenant_key="other-tenant"))

        _refusal(service, operation)

        site_repo.get_site_by_key.assert_called_once_with(SITE_KEY)
        site_repo.update_site.assert_not_called()
        config_repo.get_by_site.assert_not_called()
        config_repo.upsert.assert_not_called()

    def test_own_site_passes(self):
        service, _, _, _ = _build_service()

        service.verify_site_owned(SITE_KEY, TENANT_KEY)


class TestAvailableSources:
    def test_lists_enabled_public_plus_ha(self, registry_guard, monkeypatch):
        _register_public("open-meteo", requires_api_key=False)
        _register_public("dwd", requires_api_key=False)
        _register_public("openweathermap", requires_api_key=True)
        _register_ha()
        import app.domain.services.weather_source_service as mod

        monkeypatch.setattr(mod.settings, "dwd_enabled", False, raising=False)
        service, _, _, _ = _build_service(ha_client=object())

        result = service.available_sources(TENANT_KEY)

        names = {s.source_name for s in result.sources}
        assert "open-meteo" in names
        assert "openweathermap" in names
        assert "dwd" not in names  # disabled provider filtered out
        assert "ha_weather" in names
        assert result.ha_token_set is True

    def test_ha_token_absent(self, registry_guard):
        _register_public("open-meteo", requires_api_key=False)
        _register_ha()
        service, _, _, _ = _build_service(ha_client=None)

        result = service.available_sources(TENANT_KEY)

        assert result.ha_token_set is False

    def test_db_disabled_provider_filtered_out(self, registry_guard):
        """A provider disabled via the DB override (not env) is filtered out."""
        from app.domain.services.weather_settings_service import (
            EffectiveWeatherProvider,
            EffectiveWeatherSettings,
        )

        _register_public("open-meteo", requires_api_key=False)
        _register_public("dwd", requires_api_key=False)
        effective = EffectiveWeatherSettings(
            providers={
                "open-meteo": EffectiveWeatherProvider(enabled=True, base_url="https://x"),
                "dwd": EffectiveWeatherProvider(enabled=False, base_url="https://x"),
            },
            fetch_timeout_s=20,
            default_public_source="open-meteo",
        )
        service, *_ = _build_service()
        service._weather_settings_provider = lambda: effective  # noqa: SLF001

        result = service.available_sources(TENANT_KEY)

        names = {s.source_name for s in result.sources}
        assert "open-meteo" in names
        assert "dwd" not in names  # DB-disabled provider filtered out


class TestTestSource:
    @pytest.mark.asyncio
    async def test_reachable_with_preview(self, registry_guard):
        _register_public("open-meteo", records=[_forecast("open-meteo")] * 5)
        service, config_repo, _, _ = _build_service()
        entry = WeatherSourceEntryRequest(source_name="open-meteo", kind="public")

        result = await service.test_source(SITE_KEY, TENANT_KEY, entry)

        assert result.reachable is True
        assert 1 <= len(result.preview) <= 3
        config_repo.upsert.assert_not_called()  # test saves nothing

    @pytest.mark.asyncio
    async def test_http_error_returns_reachable_false(self, registry_guard):
        _register_public("open-meteo", raise_exc=httpx.ConnectError("refused"))
        service, config_repo, _, _ = _build_service()
        entry = WeatherSourceEntryRequest(source_name="open-meteo", kind="public")

        result = await service.test_source(SITE_KEY, TENANT_KEY, entry)

        assert result.reachable is False
        assert result.error
        config_repo.upsert.assert_not_called()

    @pytest.mark.asyncio
    async def test_owm_uses_body_key_not_store(self, registry_guard):
        captured = {}

        @WeatherAdapterRegistry.register
        class _OwmStub(WeatherAdapter):
            source_name = "openweathermap"
            kind = "public"
            requires_api_key = True

            def __init__(self, api_key=None, **kwargs):
                captured["api_key"] = api_key

            async def fetch_daily(self, *, latitude, longitude, config=None):
                return [_forecast("openweathermap")]

            async def health_check(self, *, config=None):
                return True

        service, _, _, _ = _build_service()
        entry = WeatherSourceEntryRequest(
            source_name="openweathermap",
            kind="public",
            public_config=WeatherSourcePublicConfigRequest(api_key="body-key"),
        )

        result = await service.test_source(SITE_KEY, TENANT_KEY, entry)

        assert captured["api_key"] == "body-key"  # straight from the request body
        assert result.reachable is True

    @pytest.mark.asyncio
    async def test_ha_without_token_is_not_reachable(self, registry_guard):
        _register_ha()
        service, _, _, _ = _build_service(ha_client=None)
        entry = WeatherSourceEntryRequest(
            source_name="ha_weather",
            kind="home_assistant",
            ha_config=WeatherSourceHaConfigRequest(mode="weather_entity", weather_entity_id="weather.home"),
        )

        result = await service.test_source(SITE_KEY, TENANT_KEY, entry)

        assert result.reachable is False
        assert result.error

    # #2169: `kind` picks the constructor, `source_name` the class. A mismatch
    # built the adapter with the wrong arguments and raised TypeError — a 500.
    @pytest.mark.asyncio
    async def test_public_source_sent_as_home_assistant_is_refused_not_raised(self, registry_guard):
        _register_public("dwd")
        service, _, _, _ = _build_service(ha_client=MagicMock())
        entry = WeatherSourceEntryRequest(
            source_name="dwd",
            kind="home_assistant",
            ha_config=WeatherSourceHaConfigRequest(mode="weather_entity", weather_entity_id="weather.home"),
        )

        result = await service.test_source(SITE_KEY, TENANT_KEY, entry)

        assert result.reachable is False
        assert result.error == "Weather source 'dwd' is not a home_assistant source."

    @pytest.mark.asyncio
    async def test_home_assistant_source_sent_as_public_is_refused_not_raised(self, registry_guard):
        _register_ha()
        service, _, _, _ = _build_service(ha_client=MagicMock())
        entry = WeatherSourceEntryRequest(source_name="ha_weather", kind="public")

        result = await service.test_source(SITE_KEY, TENANT_KEY, entry)

        assert result.reachable is False
        assert result.error == "Weather source 'ha_weather' is not a public source."


class TestHaEntities:
    def test_weather_entities_with_token(self):
        ha_client = MagicMock()
        ha_client.list_weather_entities.return_value = [{"entity_id": "weather.home", "friendly_name": "Home"}]
        service, _, _, _ = _build_service(ha_client=ha_client)

        assert service.list_ha_weather_entities(tenant_key=TENANT_KEY) == [
            {"entity_id": "weather.home", "friendly_name": "Home"}
        ]

    def test_sensor_entities_without_token_returns_empty(self):
        service, _, _, _ = _build_service(ha_client=None)
        assert service.list_ha_sensor_entities(tenant_key=TENANT_KEY) == []


# ── Stub adapter registration helpers ──────────────────────────────────────


def _register_public(source_name, *, records=None, raise_exc=None, requires_api_key=False):
    resolved_records = records if records is not None else [_forecast(source_name)]

    class _Stub(WeatherAdapter):
        async def fetch_daily(self, *, latitude, longitude, config=None):
            if raise_exc is not None:
                raise raise_exc
            return list(resolved_records)

        async def health_check(self, *, config=None):
            if raise_exc is not None:
                raise raise_exc
            return bool(resolved_records)

    _Stub.source_name = source_name
    _Stub.kind = "public"
    _Stub.requires_api_key = requires_api_key
    WeatherAdapterRegistry.register(_Stub)
    return _Stub


def _register_ha():
    class _HaStub(WeatherAdapter):
        source_name = "ha_weather"
        kind = "home_assistant"
        requires_api_key = False

        def __init__(self, ha_client):
            self._ha = ha_client

        async def fetch_daily(self, *, latitude, longitude, config=None):
            return [_forecast("ha_weather")]

        async def health_check(self, *, config=None):
            return True

    WeatherAdapterRegistry.register(_HaStub)
    return _HaStub
