"""F-28 — the Home Assistant weather adapter reads a rain helper only in millimetres.

acceptance-5: Home Assistant delivers the unit with every value; ``mm`` / ``l/m²`` / ``l/m2``
and — operator decision of 2026-12-10 — no unit at all write a precipitation, any other unit
writes none, and a record without any value is not produced. acceptance-4: the mode-B record
is stamped with the site's local day. acceptance-2: no entity id reaches a log record of the adapter.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import httpx
import pytest
import structlog

from app.data_access.external.home_assistant_weather_adapter import HomeAssistantWeatherAdapter, read_rain_helper_mm
from app.domain.models.weather import HaSensorMapping, WeatherSourceHaConfig


def _ha(states: dict[str, dict]) -> MagicMock:
    ha = MagicMock()
    ha.get_state.side_effect = lambda entity_id, **_: states.get(entity_id)
    return ha


def _mapping_config(**fields: str) -> WeatherSourceHaConfig:
    return WeatherSourceHaConfig(mode="sensor_mapping", sensor_mapping=HaSensorMapping(**fields))


async def _fetch(adapter: HomeAssistantWeatherAdapter, config: WeatherSourceHaConfig):
    return await adapter.fetch_daily(latitude=0.0, longitude=0.0, config=config)


class TestUnitAtRead:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("unit", ["mm", "l/m²", "l/m2", " MM "])
    async def test_a_millimetre_unit_writes_the_precipitation(self, unit: str) -> None:
        adapter = HomeAssistantWeatherAdapter(_ha({"sensor.rain_today": {"value": 3.2, "unit": unit}}))

        (record,) = await _fetch(adapter, _mapping_config(precipitation_entity="sensor.rain_today"))

        assert record.precipitation_mm == 3.2
        assert record.precipitation_read_at == record.fetched_at
        assert record.data_kind == "observed"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("unit", [None, "", "  "])
    async def test_no_unit_counts_as_millimetres(self, unit: str | None) -> None:
        """Operator decision of 2026-12-10: a helper without a unit is read as millimetres."""
        adapter = HomeAssistantWeatherAdapter(_ha({"sensor.rain_today": {"value": 3.2, "unit": unit}}))

        (record,) = await _fetch(adapter, _mapping_config(precipitation_entity="sensor.rain_today"))

        assert record.precipitation_mm == 3.2
        assert record.precipitation_read_at == record.fetched_at

    def test_a_state_without_a_unit_key_counts_as_millimetres(self) -> None:
        ha = _ha({"sensor.rain_today": {"value": 1.5}})

        assert read_rain_helper_mm(ha, "sensor.rain_today", field="precipitation_entity") == 1.5

    @pytest.mark.asyncio
    @pytest.mark.parametrize("unit", ["in", "cm", "mm/h"])
    async def test_another_unit_writes_no_precipitation_and_no_empty_record(self, unit: str) -> None:
        adapter = HomeAssistantWeatherAdapter(_ha({"sensor.rain_today": {"value": 3.2, "unit": unit}}))

        records = await _fetch(adapter, _mapping_config(precipitation_entity="sensor.rain_today"))

        assert records == []  # a rain-only mapping without a millimetre value has nothing to write

    @pytest.mark.asyncio
    async def test_another_unit_keeps_the_other_values_of_a_mapping_with_temperature(self) -> None:
        adapter = HomeAssistantWeatherAdapter(
            _ha(
                {
                    "sensor.rain_today": {"value": 0.1, "unit": "in"},
                    "sensor.outside": {"value": 18.5, "unit": "°C"},
                }
            )
        )

        (record,) = await _fetch(
            adapter, _mapping_config(precipitation_entity="sensor.rain_today", temp_current_entity="sensor.outside")
        )

        assert record.precipitation_mm is None
        assert record.precipitation_read_at is None
        assert record.temp_max_c == 18.5

    @pytest.mark.asyncio
    async def test_a_non_numeric_state_writes_nothing(self) -> None:
        adapter = HomeAssistantWeatherAdapter(_ha({"sensor.rain_today": {"value": None, "unit": "mm"}}))

        assert await _fetch(adapter, _mapping_config(precipitation_entity="sensor.rain_today")) == []

    @pytest.mark.parametrize("value", [2000.1, 1e300])
    def test_an_implausibly_large_sum_counts_as_no_value(self, value: float) -> None:
        """Review I2: above ``MAX_PLAUSIBLE_DAILY_RAIN_MM`` (2000 mm) the helper is broken, not wet."""
        ha = _ha({"sensor.rain_today": {"value": value, "unit": "mm"}})

        assert read_rain_helper_mm(ha, "sensor.rain_today", field="precipitation_entity") is None

    def test_the_ceiling_itself_is_still_read(self) -> None:
        ha = _ha({"sensor.rain_today": {"value": 2000.0, "unit": "mm"}})

        assert read_rain_helper_mm(ha, "sensor.rain_today", field="precipitation_entity") == 2000.0

    def test_an_unreachable_home_assistant_propagates_to_the_caller(self) -> None:
        ha = MagicMock()
        ha.get_state.side_effect = httpx.ConnectError("down")

        with pytest.raises(httpx.HTTPError):
            read_rain_helper_mm(ha, "sensor.rain_today", field="precipitation_entity")


class TestLocalDayStamp:
    """acceptance-4: 00:30 local in Berlin is still 22:30 UTC of the day before."""

    @pytest.mark.asyncio
    async def test_the_record_is_stamped_with_the_sites_local_day(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import app.data_access.external.home_assistant_weather_adapter as module

        late_utc = datetime(2026, 7, 6, 22, 30, tzinfo=UTC)

        class _Frozen(datetime):
            @classmethod
            def now(cls, tz=None):  # noqa: ANN001, ANN206 — datetime.now signature
                return late_utc

        monkeypatch.setattr(module, "datetime", _Frozen)
        adapter = HomeAssistantWeatherAdapter(
            _ha({"sensor.rain_today": {"value": 1.0, "unit": "mm"}}), timezone="Europe/Berlin"
        )

        (record,) = await _fetch(adapter, _mapping_config(precipitation_entity="sensor.rain_today"))

        assert record.forecast_date == date(2026, 7, 7)  # the local day, not the UTC 6 July
        assert record.fetched_at == late_utc


class TestNoEntityIdInLogs:
    """acceptance-2: neither the invalid-id warnings nor the unit notice name the entity."""

    @pytest.mark.asyncio
    async def test_no_log_record_of_the_adapter_carries_an_entity_id(self) -> None:
        secret_weather = "weather.x/../../api/config"
        secret_sensor = "sensor.ok/../secrets"
        rain = "sensor.operator_rain_gauge"
        adapter = HomeAssistantWeatherAdapter(_ha({rain: {"value": 2.0, "unit": "in"}}))

        with structlog.testing.capture_logs() as logs:
            await _fetch(adapter, WeatherSourceHaConfig(mode="weather_entity", weather_entity_id=secret_weather))
            await _fetch(adapter, _mapping_config(temp_min_entity=secret_sensor, precipitation_entity=rain))
            read_rain_helper_mm(adapter._ha, rain, field="precipitation_yesterday_entity")  # noqa: SLF001

        assert logs, "the adapter logged nothing — the test would prove nothing"
        rendered = repr(logs)
        for entity_id in (secret_weather, secret_sensor, rain, "operator_rain_gauge"):
            assert entity_id not in rendered
