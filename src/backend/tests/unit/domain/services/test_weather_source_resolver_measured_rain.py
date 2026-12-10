"""F-28 — the resolver returns the HA measurement *beside* the public forecast.

acceptance-1: a site with a bound rain helper and an active public source gets both an
``observed`` and a ``forecast`` record for the day (no source wins any more).
acceptance-5: HA unreachable or without a value → no measurement, the forecast still comes.
acceptance-9: an ungranted binding beside a public source is inert and the forecast runs; as
the site's only source it makes the site fail (``HaWeatherEntitiesNotGrantedError``).

The real :class:`HomeAssistantWeatherAdapter` runs against a stubbed client; the public source
is a stub adapter. No HTTP, no database.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest

from app.data_access.external.home_assistant_weather_adapter import HomeAssistantWeatherAdapter
from app.domain.interfaces.weather_adapter import WeatherAdapter
from app.domain.models.weather import (
    HaSensorMapping,
    WeatherForecast,
    WeatherSourceConfig,
    WeatherSourceEntry,
    WeatherSourceHaConfig,
)
from app.domain.services.weather_adapter_registry import WeatherAdapterRegistry
from app.domain.services.weather_source_resolver import HaWeatherEntitiesNotGrantedError, WeatherSourceResolver
from tests.support.ha_entity_grants import grant_service

TENANT = "t1"
RAIN = "sensor.rain_today"


class _PublicForecast(WeatherAdapter):
    source_name = "open-meteo"
    kind = "public"
    calls = 0

    def __init__(self, **_: object) -> None:
        pass

    async def fetch_daily(self, *, latitude, longitude, config=None):  # noqa: ARG002
        type(self).calls += 1
        return [
            WeatherForecast(
                site_key="",
                forecast_date=datetime.now(tz=UTC).date(),
                temp_min_c=10.0,
                temp_max_c=22.0,
                precipitation_mm=5.0,
                source="open-meteo",
                fetched_at=datetime.now(tz=UTC),
                data_kind="forecast",
            )
        ]


@pytest.fixture(autouse=True)
def registry():
    original = WeatherAdapterRegistry._adapters.copy()
    WeatherAdapterRegistry.clear()
    _PublicForecast.calls = 0
    WeatherAdapterRegistry.register(_PublicForecast)
    WeatherAdapterRegistry.register(HomeAssistantWeatherAdapter)
    yield
    WeatherAdapterRegistry._adapters = original


def _site(timezone: str = "UTC"):
    return SimpleNamespace(gps_coordinates=(52.5, 13.4), timezone=timezone)


def _config(*, with_public: bool = True, ha_first: bool = True) -> WeatherSourceConfig:
    ha = WeatherSourceEntry(
        source_name="ha_weather",
        kind="home_assistant",
        config=WeatherSourceHaConfig(mode="sensor_mapping", sensor_mapping=HaSensorMapping(precipitation_entity=RAIN)),
    )
    public = WeatherSourceEntry(source_name="open-meteo", kind="public")
    sources = [ha, public] if ha_first else [public, ha]
    return WeatherSourceConfig(site_key="s1", tenant_key=TENANT, sources=sources if with_public else [ha])


def _resolver(client: object | None, granted: set[str] | None = None) -> WeatherSourceResolver:
    gate = grant_service({TENANT: granted if granted is not None else {RAIN}}).snapshot()
    return WeatherSourceResolver(MagicMock(), lambda: client, ha_entity_gate=gate)


def _client(value: float | None = 2.5, unit: str | None = "mm") -> MagicMock:
    client = MagicMock()
    client.get_state.return_value = {"value": value, "unit": unit}
    return client


class TestMeasurementBesideForecast:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("ha_first", [True, False])
    async def test_both_records_for_the_day(self, ha_first: bool) -> None:
        records = await _resolver(_client()).resolve_daily(_site(), _config(ha_first=ha_first))

        kinds = sorted((r.data_kind, r.source) for r in records)
        assert kinds == [("forecast", "open-meteo"), ("observed", "ha_weather")]
        observed = next(r for r in records if r.data_kind == "observed")
        forecast = next(r for r in records if r.data_kind == "forecast")
        assert observed.forecast_date == forecast.forecast_date
        # The measurement is the day's sum as the helper delivers it — nothing summed.
        assert observed.precipitation_mm == 2.5
        assert forecast.precipitation_mm == 5.0

    @pytest.mark.asyncio
    async def test_ha_unreachable_gives_no_measurement_and_the_forecast_still_comes(self) -> None:
        client = MagicMock()
        client.get_state.side_effect = httpx.ConnectError("down")

        records = await _resolver(client).resolve_daily(_site(), _config())

        assert [(r.data_kind, r.source) for r in records] == [("forecast", "open-meteo")]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("value", "unit"), [(None, "mm"), (2.0, "in")])
    async def test_no_value_or_another_unit_gives_no_measurement(self, value, unit) -> None:
        records = await _resolver(_client(value, unit)).resolve_daily(_site(), _config())

        assert [(r.data_kind, r.source) for r in records] == [("forecast", "open-meteo")]

    @pytest.mark.asyncio
    async def test_no_unit_gives_a_measurement_in_millimetres(self) -> None:
        """Operator decision of 2026-12-10: a helper without a unit counts as millimetres."""
        records = await _resolver(_client(2.0, None)).resolve_daily(_site(), _config())

        observed = [r for r in records if r.data_kind == "observed"]
        assert [r.precipitation_mm for r in observed] == [2.0]

    @pytest.mark.asyncio
    async def test_no_ha_token_skips_the_measurement_only(self) -> None:
        records = await _resolver(None).resolve_daily(_site(), _config())

        assert [r.data_kind for r in records] == ["forecast"]


class TestUngrantedBinding:
    @pytest.mark.asyncio
    async def test_beside_a_public_source_it_is_inert_and_the_forecast_runs(self) -> None:
        client = _client()

        records = await _resolver(client, granted=set()).resolve_daily(_site(), _config())

        assert [r.data_kind for r in records] == ["forecast"]
        client.get_state.assert_not_called()  # an ungranted entity is never asked of HA

    @pytest.mark.asyncio
    async def test_as_the_only_source_the_site_fails(self) -> None:
        client = _client()

        with pytest.raises(HaWeatherEntitiesNotGrantedError) as raised:
            await _resolver(client, granted=set()).resolve_daily(_site(), _config(with_public=False))

        client.get_state.assert_not_called()
        assert RAIN not in str(raised.value)

    @pytest.mark.asyncio
    async def test_after_the_grant_the_binding_reads_without_a_new_bind(self) -> None:
        records = await _resolver(_client(), granted={RAIN}).resolve_daily(_site(), _config(with_public=False))

        assert [(r.data_kind, r.precipitation_mm) for r in records] == [("observed", 2.5)]

    @pytest.mark.asyncio
    async def test_a_granted_binding_without_millimetres_writes_nothing_and_does_not_fail(self) -> None:
        # Effective by a later grant, but the helper reports inches: no value is read
        # (acceptance-5/-9) — and that is not a failure of the site.
        records = await _resolver(_client(1.0, "in"), granted={RAIN}).resolve_daily(_site(), _config(with_public=False))

        assert records == []
