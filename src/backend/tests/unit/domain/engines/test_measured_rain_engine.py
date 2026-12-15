"""F-28 — unit tests of the measured-rain rules (unit, freshness, per-day choice).

acceptance-2 (which units are millimetres), acceptance-3 (rain from a fresh measurement,
the rest from the highest-priority active forecast, local day, ``demand_date`` untouched
here), acceptance-4 (date equality around local midnight) and the widget row choice of
acceptance-7 all ask these pure functions.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.common.datetimes import local_date
from app.domain.engines.measured_rain_engine import (
    MAX_PLAUSIBLE_DAILY_RAIN_MM,
    PRECIPITATION_MAX_AGE,
    active_source_entries,
    active_source_priority,
    demand_day,
    precipitation_is_fresh,
    rain_unit_counts_as_millimetre,
    rain_unit_verdict,
    rain_value_is_plausible,
    select_daily_weather,
)
from app.domain.models.weather import WeatherForecast, WeatherSourceConfig, WeatherSourceEntry

NOW = datetime(2026, 7, 6, 12, 0, tzinfo=UTC)
DAY = date(2026, 7, 6)
PRIORITY = ["open-meteo", "dwd", "ha_weather"]
#: The instance's default public source in these tests (``EffectiveWeatherSettings.default_public_source``).
DEFAULT = "open-meteo"


def _forecast(source: str = "open-meteo", *, day: date = DAY, rain: float | None = 4.0, temp_max: float = 25.0):
    return WeatherForecast(
        site_key="s1",
        tenant_key="t1",
        forecast_date=day,
        temp_min_c=12.0,
        temp_max_c=temp_max,
        humidity_percent=60.0,
        wind_speed_kmh=8.0,
        precipitation_mm=rain,
        source=source,
        fetched_at=NOW - timedelta(hours=1),
        data_kind="forecast",
    )


def _observed(*, day: date = DAY, rain: float | None = 1.5, read_hours_ago: float = 1.0, temp_max: float | None = None):
    read_at = NOW - timedelta(hours=read_hours_ago)
    return WeatherForecast(
        site_key="s1",
        tenant_key="t1",
        forecast_date=day,
        temp_max_c=temp_max,
        precipitation_mm=rain,
        source="ha_weather",
        fetched_at=read_at,
        precipitation_read_at=read_at if rain is not None else None,
        data_kind="observed",
        is_current_conditions=True,
    )


def _select(records, *, day: date = DAY, current_day: date = DAY, priority=PRIORITY):
    return select_daily_weather(records, day=day, current_day=current_day, now=NOW, source_priority=priority)


class TestRainUnitVerdict:
    """acceptance-2/-5: ``mm``, ``l/m²``, ``l/m2`` — case and surrounding whitespace do not matter."""

    @pytest.mark.parametrize("unit", ["mm", "l/m²", "l/m2", " MM ", "L/M²", "\tl/M2 "])
    def test_millimetre_units(self, unit: str) -> None:
        assert rain_unit_verdict(unit) == "millimetre"

    @pytest.mark.parametrize("unit", ["in", "cm", "mm/h", "m", "mm/d", "inch"])
    def test_other_units(self, unit: str) -> None:
        assert rain_unit_verdict(unit) == "other"

    @pytest.mark.parametrize("unit", [None, "", "   "])
    def test_no_unit_is_missing(self, unit: str | None) -> None:
        assert rain_unit_verdict(unit) == "missing"

    @pytest.mark.parametrize(
        ("unit", "counts"),
        [("mm", True), ("l/m²", True), (None, True), ("", True), ("  ", True), ("in", False), ("mm/h", False)],
    )
    def test_counts_as_millimetre(self, unit: str | None, counts: bool) -> None:
        """Operator decision of 2026-12-10: no unit counts as millimetres, another unit never does."""
        assert rain_unit_counts_as_millimetre(unit) is counts


class TestFreshness:
    def test_six_hours_is_still_fresh_and_a_minute_more_is_not(self) -> None:
        assert precipitation_is_fresh(_observed(read_hours_ago=6.0), NOW)
        stale = _observed(read_hours_ago=6.0 + 1 / 60)
        assert not precipitation_is_fresh(stale, NOW)
        assert timedelta(hours=6) == PRECIPITATION_MAX_AGE

    def test_the_read_time_of_the_precipitation_wins_over_fetched_at(self) -> None:
        # A later fetch rewrote fetched_at; the sum itself was read 7 hours ago.
        record = _observed(read_hours_ago=7.0).model_copy(update={"fetched_at": NOW})
        assert not precipitation_is_fresh(record, NOW)

    def test_a_legacy_record_falls_back_to_fetched_at(self) -> None:
        record = _observed(read_hours_ago=1.0).model_copy(update={"precipitation_read_at": None})
        assert precipitation_is_fresh(record, NOW)


class TestSelectDailyWeather:
    """acceptance-3: rain from the measurement, temperature/humidity/wind from the forecast."""

    def test_fresh_measurement_gives_the_rain_and_the_forecast_the_rest(self) -> None:
        selected = _select([_forecast(), _observed(rain=1.5, temp_max=30.0)])

        assert selected is not None
        assert selected.weather.precipitation_mm == 1.5
        assert selected.precipitation_data_kind == "observed"
        assert selected.precipitation_source == "ha_weather"
        assert selected.weather.temp_max_c == 25.0  # the forecast's, not the measured 30.0
        assert selected.weather.humidity_percent == 60.0
        assert selected.weather.wind_speed_kmh == 8.0
        assert selected.weather.source == "open-meteo"

    def test_stale_measurement_of_the_current_day_falls_back_to_the_forecast(self) -> None:
        selected = _select([_forecast(rain=4.0), _observed(rain=1.5, read_hours_ago=7.0)])

        assert selected is not None
        assert selected.weather.precipitation_mm == 4.0
        assert selected.precipitation_data_kind == "forecast"

    def test_a_past_day_keeps_its_measurement_regardless_of_age(self) -> None:
        yesterday = DAY - timedelta(days=1)
        selected = _select([_forecast(day=yesterday), _observed(day=yesterday, read_hours_ago=20.0)], day=yesterday)

        assert selected is not None
        assert selected.weather.precipitation_mm == 1.5

    def test_forecast_only(self) -> None:
        selected = _select([_forecast(rain=3.0)])

        assert selected is not None
        assert selected.weather.precipitation_mm == 3.0
        assert selected.precipitation_data_kind == "forecast"

    def test_rain_only_measurement_beside_a_forecast_keeps_the_temperature(self) -> None:
        selected = _select([_observed(rain=2.0), _forecast()])

        assert selected is not None
        assert selected.weather.temp_min_c == 12.0
        assert selected.weather.temp_max_c == 25.0
        assert selected.weather.precipitation_mm == 2.0

    def test_measurement_without_precipitation_falls_back_to_the_forecast_rain(self) -> None:
        selected = _select([_forecast(rain=4.0), _observed(rain=None, temp_max=18.0)])

        assert selected is not None
        assert selected.weather.precipitation_mm == 4.0
        assert selected.precipitation_data_kind == "forecast"

    def test_records_of_an_inactive_source_are_never_chosen(self) -> None:
        selected = _select(
            [_forecast("dwd", rain=9.0, temp_max=31.0), _forecast("open-meteo")], priority=["open-meteo"]
        )

        assert selected is not None
        assert selected.weather.source == "open-meteo"
        assert selected.weather.temp_max_c == 25.0

    def test_a_measurement_of_an_inactive_source_is_not_chosen_either(self) -> None:
        selected = _select([_forecast(rain=4.0), _observed(rain=1.5)], priority=["open-meteo"])

        assert selected is not None
        assert selected.weather.precipitation_mm == 4.0

    def test_two_enabled_forecast_sources_the_higher_priority_wins(self) -> None:
        records = [_forecast("open-meteo", temp_max=20.0), _forecast("dwd", temp_max=30.0)]

        assert _select(records, priority=["dwd", "open-meteo"]).weather.source == "dwd"
        assert _select(records, priority=["open-meteo", "dwd"]).weather.source == "open-meteo"

    def test_without_a_forecast_the_measurement_gives_its_own_temperature_or_none(self) -> None:
        with_temperature = _select([_observed(rain=1.0, temp_max=17.0)])
        assert with_temperature is not None
        assert with_temperature.weather.temp_max_c == 17.0
        assert with_temperature.weather.data_kind == "observed"

        rain_only = _select([_observed(rain=1.0)])
        assert rain_only is not None
        assert rain_only.weather.temp_max_c is None

    def test_without_a_forecast_a_stale_measurement_gives_no_rain(self) -> None:
        selected = _select([_observed(rain=1.0, read_hours_ago=8.0)])

        assert selected is not None
        assert selected.weather.precipitation_mm is None
        assert selected.precipitation_source is None

    def test_no_record_for_the_day(self) -> None:
        assert _select([_forecast(day=DAY + timedelta(days=1))]) is None


class TestLocalDay:
    """acceptance-3/-4 around local midnight on a site east of UTC."""

    def test_local_date_is_the_sites_calendar_day(self) -> None:
        late_utc = datetime(2026, 7, 6, 22, 30, tzinfo=UTC)  # 00:30 on 7 July in Berlin (CEST)
        assert local_date("Europe/Berlin", now=late_utc) == date(2026, 7, 7)
        assert local_date("UTC", now=late_utc) == date(2026, 7, 6)
        assert local_date("America/New_York", now=datetime(2026, 7, 7, 2, 0, tzinfo=UTC)) == date(2026, 7, 6)

    def test_an_unknown_zone_falls_back_to_utc(self) -> None:
        moment = datetime(2026, 7, 6, 23, 30, tzinfo=UTC)
        assert local_date("Not/AZone", now=moment) == date(2026, 7, 6)
        assert local_date("", now=moment) == date(2026, 7, 6)

    def test_the_local_days_measurement_pairs_with_the_forecast_of_the_same_date(self) -> None:
        # 00:30 local on 7 July, 22:30 UTC on 6 July: the measurement counts for 7 July
        # and pairs with the forecast record dated 7 July, not with the UTC day.
        late_utc = datetime(2026, 7, 6, 22, 30, tzinfo=UTC)
        local_today = local_date("Europe/Berlin", now=late_utc)
        records = [
            _forecast(day=date(2026, 7, 6), rain=8.0),
            _forecast(day=date(2026, 7, 7), rain=0.0),
            _observed(day=local_today, rain=0.4, read_hours_ago=0).model_copy(
                update={"fetched_at": late_utc, "precipitation_read_at": late_utc}
            ),
        ]

        day = demand_day(records, current_day=local_today, source_priority=PRIORITY)
        selected = select_daily_weather(
            records, day=day, current_day=local_today, now=late_utc, source_priority=PRIORITY
        )

        assert day == date(2026, 7, 7)
        assert selected is not None
        assert selected.weather.forecast_date == date(2026, 7, 7)
        assert selected.weather.precipitation_mm == 0.4


class TestDemandDay:
    def test_the_local_day_when_it_has_a_forecast(self) -> None:
        assert demand_day([_forecast()], current_day=DAY, source_priority=PRIORITY) == DAY

    def test_the_nearest_forecast_day_otherwise(self) -> None:
        records = [_forecast(day=DAY + timedelta(days=2)), _forecast(day=DAY - timedelta(days=1))]
        assert demand_day(records, current_day=DAY, source_priority=PRIORITY) == DAY - timedelta(days=1)

    def test_a_rain_only_measurement_does_not_pull_the_day_away_from_a_forecast(self) -> None:
        records = [_observed(day=DAY + timedelta(days=1)), _forecast(day=DAY + timedelta(days=3))]
        assert demand_day(records, current_day=DAY + timedelta(days=1), source_priority=PRIORITY) == DAY + timedelta(
            days=3
        )

    def test_nothing_active(self) -> None:
        assert demand_day([_forecast("dwd")], current_day=DAY, source_priority=["open-meteo"]) is None


class TestActiveSourcePriority:
    def test_no_configuration_restricts_nothing(self) -> None:
        assert active_source_priority(None, default_public_source=DEFAULT) is None

    def test_enabled_sources_in_order(self) -> None:
        config = WeatherSourceConfig(
            site_key="s1",
            sources=[
                WeatherSourceEntry(source_name="dwd", kind="public", enabled=False),
                WeatherSourceEntry(source_name="ha_weather", kind="home_assistant"),
                WeatherSourceEntry(source_name="open-meteo", kind="public"),
            ],
        )
        assert active_source_priority(config, default_public_source=DEFAULT) == ["ha_weather", "open-meteo"]

    def test_a_disabled_configuration_has_no_active_source(self) -> None:
        config = WeatherSourceConfig(
            site_key="s1", enabled=False, sources=[WeatherSourceEntry(source_name="dwd", kind="public")]
        )
        assert active_source_priority(config, default_public_source=DEFAULT) == []

    def test_without_a_configuration_every_stored_record_competes(self) -> None:
        """No configuration: nothing can have become inactive, so the stored records are chosen."""
        records = [_forecast("dwd"), _observed(rain=1.5)]
        priority = active_source_priority(None, default_public_source=DEFAULT)

        selected = _select(records, priority=priority)

        assert selected is not None
        assert selected.weather.source == "dwd"
        assert selected.precipitation_data_kind == "observed"
        assert demand_day(records, current_day=DAY, source_priority=priority) == DAY

    def test_with_a_disabled_configuration_no_record_is_chosen(self) -> None:
        """acceptance-3 "Datensätze einer nicht mehr aktiven Quelle werden nicht gewählt": all are inactive."""
        config = WeatherSourceConfig(
            site_key="s1",
            enabled=False,
            sources=[
                WeatherSourceEntry(source_name="open-meteo", kind="public"),
                WeatherSourceEntry(source_name="ha_weather", kind="home_assistant"),
            ],
        )
        records = [_forecast("open-meteo"), _observed(rain=1.5)]
        priority = active_source_priority(config, default_public_source=DEFAULT)

        assert _select(records, priority=priority) is None
        assert demand_day(records, current_day=DAY, source_priority=priority) is None


class TestTheDefaultPublicSourceIsActive:
    """F-28 review H2: the fetch and the choice share one decision about the active sources.

    The resolver writes the default public source's records for an enabled configuration
    without an enabled entry; the choice must accept them, or the site has no demand and no
    widget rows. Only a disabled configuration has no active source.
    """

    @staticmethod
    def _config(*, enabled: bool = True, sources: list[WeatherSourceEntry]) -> WeatherSourceConfig:
        return WeatherSourceConfig(site_key="s1", enabled=enabled, sources=sources)

    @pytest.mark.parametrize(
        "sources",
        [
            [],
            [
                WeatherSourceEntry(source_name="dwd", kind="public", enabled=False),
                WeatherSourceEntry(source_name="ha_weather", kind="home_assistant", enabled=False),
            ],
        ],
        ids=["no-entries", "all-entries-disabled"],
    )
    def test_an_enabled_configuration_without_an_enabled_entry_has_the_default(self, sources) -> None:
        config = self._config(sources=sources)

        assert [e.source_name for e in active_source_entries(config, default_public_source=DEFAULT)] == [DEFAULT]
        priority = active_source_priority(config, default_public_source=DEFAULT)
        assert priority == [DEFAULT]
        selected = _select([_forecast(DEFAULT)], priority=priority)
        assert selected is not None
        assert selected.weather.source == DEFAULT
        assert demand_day([_forecast(DEFAULT)], current_day=DAY, source_priority=priority) == DAY

    def test_a_disabled_configuration_has_no_source_even_without_entries(self) -> None:
        config = self._config(enabled=False, sources=[])

        assert active_source_entries(config, default_public_source=DEFAULT) == []
        assert active_source_priority(config, default_public_source=DEFAULT) == []

    def test_no_configuration_fetches_the_default_and_restricts_nothing(self) -> None:
        assert [e.source_name for e in active_source_entries(None, default_public_source=DEFAULT)] == [DEFAULT]
        assert active_source_priority(None, default_public_source=DEFAULT) is None


class TestPlausibleRainValue:
    """F-28 review I2: a daily sum above the ceiling is a broken helper, not rain."""

    @pytest.mark.parametrize("value", [0.0, 12.5, MAX_PLAUSIBLE_DAILY_RAIN_MM])
    def test_plausible(self, value: float) -> None:
        assert rain_value_is_plausible(value)

    @pytest.mark.parametrize("value", [-0.1, MAX_PLAUSIBLE_DAILY_RAIN_MM + 0.1, 1e300, float("inf"), float("nan")])
    def test_implausible(self, value: float) -> None:
        assert not rain_value_is_plausible(value)
