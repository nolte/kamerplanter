"""F-28 acceptance-7 — the other readers of the weather data with a rain-only measurement.

Frost warning, season signal (and the environment snapshot, pinned in
``test_environment_snapshot_service.py``) return the same with an additional ``observed``
record that carries only rain as without it. The forecast widget read shows one row per day:
the temperature of the forecast, the rain of the measurement with its provenance, following
the 6-hour rule; without a forecast record the measurement's temperature or none.
No assertion is made for a mapping that also binds temperature (F-28 promises nothing there).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from app.common.enums import SiteType
from app.config.settings import settings
from app.domain.engines.frost_warning_engine import evaluate_forecast_frost_warning
from app.domain.models.site import Site
from app.domain.models.weather import WeatherForecast, WeatherSourceConfig, WeatherSourceEntry
from app.domain.services.season_signal_resolver import SeasonSignalResolver
from app.domain.services.sensor_service import SensorService
from app.domain.services.weather_source_service import WeatherSourceService
from tests.support.measured_rain_doubles import InMemoryWeatherForecastRepo

#: One moment for the records built at import and for the service: a run across midnight kept yesterday's TODAY.
NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
TODAY = NOW.date()


@pytest.fixture(autouse=True)
def _frozen_clock():
    with freeze_time(NOW):
        yield


def _forecast(day: date, *, t_min: float, t_max: float = 20.0, rain: float = 4.0, source: str = "open-meteo"):
    return WeatherForecast(
        site_key="s1",
        tenant_key="t1",
        forecast_date=day,
        temp_min_c=t_min,
        temp_max_c=t_max,
        precipitation_mm=rain,
        source=source,
        fetched_at=NOW - timedelta(hours=1),
        data_kind="forecast",
    )


def _rain_only(day: date, *, rain: float = 1.2, hours_ago: float = 1.0, temp_max: float | None = None):
    read_at = NOW - timedelta(hours=hours_ago)
    return WeatherForecast(
        site_key="s1",
        tenant_key="t1",
        forecast_date=day,
        temp_max_c=temp_max,
        precipitation_mm=rain,
        precipitation_read_at=read_at,
        source="ha_weather",
        fetched_at=read_at,
        data_kind="observed",
        is_current_conditions=True,
    )


FORECASTS = [_forecast(TODAY, t_min=5.0), _forecast(TODAY + timedelta(days=1), t_min=-1.0)]


class TestFrostWarning:
    def test_same_summary_with_and_without_the_rain_only_record(self) -> None:
        without = evaluate_forecast_frost_warning(FORECASTS, 2.0, 3, TODAY)
        with_rain = evaluate_forecast_frost_warning([*FORECASTS, _rain_only(TODAY)], 2.0, 3, TODAY)

        assert with_rain == without
        assert without["predicted"] is True


class TestSeasonSignal:
    def test_same_signal_with_and_without_the_rain_only_record(self) -> None:
        site = Site(_key="s1", tenant_key="t1", name="G", type=SiteType.OUTDOOR, gps_coordinates=(52.5, 13.4))

        without = SeasonSignalResolver(InMemoryWeatherForecastRepo(list(FORECASTS))).resolve(site, TODAY)
        with_rain = SeasonSignalResolver(InMemoryWeatherForecastRepo([*FORECASTS, _rain_only(TODAY)])).resolve(
            site, TODAY
        )

        assert with_rain == without


@pytest.fixture
def widget(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "weather_enabled", True)
    monkeypatch.setattr(settings, "frost_forecast_horizon_days", 3)
    monkeypatch.setattr(settings, "frost_forecast_threshold_celsius", 2.0)
    repo = InMemoryWeatherForecastRepo()
    site_repo = MagicMock()
    site_repo.get_site_by_key.return_value = Site(
        _key="s1", tenant_key="t1", name="G", type=SiteType.OUTDOOR, gps_coordinates=(52.5, 13.4), timezone="UTC"
    )
    service = SensorService(MagicMock(), None, weather_forecast_repo=repo, site_repo=site_repo)
    return service, repo


class TestForecastWidgetRows:
    def test_one_row_per_day_with_the_forecast_temperature_and_the_measured_rain(self, widget) -> None:
        service, repo = widget
        repo.rows.clear()
        for record in [*FORECASTS, _rain_only(TODAY, rain=1.2, temp_max=31.0)]:
            repo.upsert_daily(record)

        result = service.get_site_weather_forecast("s1", "t1", source_priority=["ha_weather", "open-meteo"])

        rows = result["forecasts"]
        assert [row["forecast_date"] for row in rows] == [TODAY, TODAY + timedelta(days=1)]
        today = rows[0]
        assert today["temp_max_c"] == 20.0  # the forecast's, not the measured 31.0
        assert today["source"] == "open-meteo"
        assert today["precipitation_mm"] == 1.2
        assert (today["precipitation_source"], today["precipitation_data_kind"]) == ("ha_weather", "observed")
        assert rows[1]["precipitation_data_kind"] == "forecast"
        # The frost summary is unchanged by the measurement.
        assert result["forecast_frost_warning"] is True

    def test_a_stale_measurement_shows_the_forecast_rain(self, widget) -> None:
        service, repo = widget
        for record in [*FORECASTS, _rain_only(TODAY, rain=1.2, hours_ago=7)]:
            repo.upsert_daily(record)

        today = service.get_site_weather_forecast("s1", "t1")["forecasts"][0]

        assert today["precipitation_mm"] == 4.0
        assert today["precipitation_data_kind"] == "forecast"

    def test_without_a_forecast_the_row_shows_the_measured_temperature_or_none(self, widget) -> None:
        service, repo = widget
        repo.upsert_daily(_rain_only(TODAY, rain=0.5, temp_max=12.0))

        (row,) = service.get_site_weather_forecast("s1", "t1")["forecasts"]
        assert row["temp_max_c"] == 12.0
        assert row["data_kind"] == "observed"

        repo.rows.clear()
        repo.upsert_daily(_rain_only(TODAY, rain=0.5))
        (row,) = service.get_site_weather_forecast("s1", "t1")["forecasts"]
        assert row["temp_max_c"] is None
        assert row["precipitation_mm"] == 0.5


class TestAMeasuredZeroInTheWidget:
    """F-28 review M3: a fresh 0.0 mm measurement shows 0.0 with measured provenance."""

    def test_the_row_shows_the_measured_zero(self, widget) -> None:
        service, repo = widget
        for record in [_forecast(TODAY, t_min=5.0, rain=9.0), _rain_only(TODAY, rain=0.0)]:
            repo.upsert_daily(record)

        (today,) = service.get_site_weather_forecast("s1", "t1")["forecasts"]

        assert today["precipitation_mm"] == 0.0
        assert (today["precipitation_source"], today["precipitation_data_kind"]) == ("ha_weather", "observed")


class TestTheDefaultPublicSourceInTheWidget:
    """F-28 review H2: the widget route asks the same active-source decision as the fetch."""

    @pytest.mark.parametrize("sources", [[], "all-off"], ids=["no-entries", "all-entries-disabled"])
    def test_rows_of_the_default_source_are_shown(self, widget, sources) -> None:
        service, repo = widget
        repo.upsert_daily(_forecast(TODAY, t_min=5.0, source="open-meteo"))
        entries = [WeatherSourceEntry(source_name="dwd", kind="public", enabled=False)] if sources == "all-off" else []
        config_repo = MagicMock()
        config_repo.get_by_site.return_value = WeatherSourceConfig(site_key="s1", tenant_key="t1", sources=entries)
        site_repo = MagicMock()
        site_repo.get_site_by_key.return_value = Site(
            _key="s1", tenant_key="t1", name="G", type=SiteType.OUTDOOR, gps_coordinates=(52.5, 13.4)
        )
        sources_service = WeatherSourceService(config_repo, site_repo, MagicMock(), lambda: None)

        priority = sources_service.active_source_priority("s1", "t1")
        rows = service.get_site_weather_forecast("s1", "t1", source_priority=priority)["forecasts"]

        assert priority == ["open-meteo"]
        assert [row["source"] for row in rows] == ["open-meteo"]
