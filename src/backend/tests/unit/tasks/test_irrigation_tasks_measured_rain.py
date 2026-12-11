"""F-28 acceptance-3 — the irrigation demand takes rain from the measurement, the rest from the forecast.

``compute_irrigation_demand`` with ``app.common.dependencies`` replaced and an in-memory
``weather_forecasts`` double; the clock is frozen inside the task module so the site's local
day and the UTC day can be told apart around local midnight. No database.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.domain.models.site import Location
from app.domain.models.weather import WeatherForecast, WeatherSourceConfig, WeatherSourceEntry
from app.domain.services.weather_settings_service import env_effective_weather_settings
from tests.support.measured_rain_doubles import InMemoryWeatherForecastRepo

#: 22:30 UTC on 6 July is 00:30 on 7 July in Berlin (CEST).
LATE_UTC = datetime(2026, 7, 6, 22, 30, tzinfo=UTC)
NOON_UTC = datetime(2026, 7, 6, 12, 0, tzinfo=UTC)


def _forecast(day: date, *, rain: float, source: str = "open-meteo", temp_max: float = 26.0) -> WeatherForecast:
    return WeatherForecast(
        site_key="site1",
        tenant_key="t1",
        forecast_date=day,
        temp_min_c=14.0,
        temp_max_c=temp_max,
        humidity_percent=60.0,
        wind_speed_kmh=10.0,
        precipitation_mm=rain,
        source=source,
        fetched_at=NOON_UTC - timedelta(hours=2),
        data_kind="forecast",
    )


def _observed(day: date, *, rain: float, read_at: datetime) -> WeatherForecast:
    return WeatherForecast(
        site_key="site1",
        tenant_key="t1",
        forecast_date=day,
        precipitation_mm=rain,
        precipitation_read_at=read_at,
        source="ha_weather",
        fetched_at=read_at,
        data_kind="observed",
        is_current_conditions=True,
    )


@pytest.fixture
def task(monkeypatch: pytest.MonkeyPatch):
    deps = ModuleType("app.common.dependencies")
    state = SimpleNamespace(
        forecasts=InMemoryWeatherForecastRepo(), config=None, timezone="UTC", now=NOON_UTC, demands=[]
    )

    site_repo = MagicMock()
    site_repo.find_site_docs_by_types.side_effect = lambda _types: [
        {
            "_key": "site1",
            "name": "Beet",
            "type": "outdoor",
            "tenant_key": "t1",
            "gps_coordinates": [52.5, 13.4],
            "timezone": state.timezone,
        }
    ]
    site_repo._from_doc.side_effect = lambda doc: doc
    # The real model: the soil-water balance (F-29) reads more of the location than the area, and a stand-in
    # would answer only what the test wrote down. A bed without a soil profile has no store - the fallback.
    site_repo.get_location_by_key.return_value = Location(
        _key="loc1", name="Beet", site_key="site1", area_m2=1.0, location_type_key="bed"
    )
    deps.get_site_repo = lambda: site_repo  # type: ignore[attr-defined]
    deps.get_weather_forecast_repo = lambda: state.forecasts  # type: ignore[attr-defined]
    config_repo = MagicMock()
    config_repo.get_by_site.side_effect = lambda *_: state.config
    deps.get_weather_source_config_repo = lambda: config_repo  # type: ignore[attr-defined]
    deps._effective_weather_settings = env_effective_weather_settings  # type: ignore[attr-defined]  # open-meteo
    run_repo = MagicMock()
    run_repo.get_runs_at_site.return_value = [
        SimpleNamespace(key="run1", tenant_key="t1", current_phase_key="p1", location_key="loc1")
    ]
    run_repo.get_entries.return_value = []
    deps.get_planting_run_repo = lambda: run_repo  # type: ignore[attr-defined]
    deps.get_species_repo = MagicMock()  # type: ignore[attr-defined]
    lifecycle_repo = MagicMock()
    lifecycle_repo.get_phase_by_key.return_value = SimpleNamespace(crop_coefficient_kc=1.0)
    deps.get_lifecycle_repo = lambda: lifecycle_repo  # type: ignore[attr-defined]
    deps.get_phase_sequence_repo = MagicMock()  # type: ignore[attr-defined]  # F-36: the phase name behind the Kc stage
    demand_repo = MagicMock()
    demand_repo.upsert.side_effect = state.demands.append
    deps.get_irrigation_demand_repo = lambda: demand_repo  # type: ignore[attr-defined]
    deps.get_tenant_repo = MagicMock()  # type: ignore[attr-defined]
    # F-29: no store, so neither substrate, care log nor zone is read; present because the task wires them.
    deps.get_substrate_repo = MagicMock()  # type: ignore[attr-defined]
    deps.get_care_event_repo = MagicMock()  # type: ignore[attr-defined]
    deps.get_irrigation_zone_repo = MagicMock()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)

    import app.tasks.irrigation_tasks as module

    class _Frozen(datetime):
        @classmethod
        def now(cls, tz=None):  # noqa: ANN001, ANN206 — datetime.now signature
            return state.now

    monkeypatch.setattr(module, "datetime", _Frozen)
    monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
    monkeypatch.setattr(module.settings, "irrigation_demand_enabled", True, raising=False)
    return module, state


def _demand(module, state):  # noqa: ANN001, ANN202
    result = module.compute_irrigation_demand()
    assert result["written"] == 1, result
    (demand,) = state.demands
    return demand


class TestRainFromTheMeasurement:
    def test_a_fresh_measurement_gives_the_rain(self, task) -> None:
        module, state = task
        day = NOON_UTC.date()
        state.forecasts = InMemoryWeatherForecastRepo(
            [_forecast(day, rain=0.0), _observed(day, rain=25.0, read_at=NOON_UTC - timedelta(hours=1))]
        )

        demand = _demand(module, state)

        assert demand.effective_precipitation_mm > 0  # the measured 25 mm, not the forecast's 0
        assert demand.weather_source == "open-meteo"  # temperature & co. from the forecast

    def test_a_stale_measurement_gives_way_to_the_forecast(self, task) -> None:
        module, state = task
        day = NOON_UTC.date()
        state.forecasts = InMemoryWeatherForecastRepo(
            [_forecast(day, rain=0.0), _observed(day, rain=25.0, read_at=NOON_UTC - timedelta(hours=7))]
        )

        assert _demand(module, state).effective_precipitation_mm == 0

    def test_a_rain_only_measurement_does_not_cost_the_site_its_demand(self, task) -> None:
        module, state = task
        day = NOON_UTC.date()
        # Stored first: the pre-F-28 pick took the first exact-day record and skipped the site.
        state.forecasts = InMemoryWeatherForecastRepo(
            [_observed(day, rain=2.0, read_at=NOON_UTC), _forecast(day, rain=0.0)]
        )

        demand = _demand(module, state)

        assert demand.et0_mm > 0

    def test_records_of_an_inactive_source_are_not_chosen(self, task) -> None:
        module, state = task
        day = NOON_UTC.date()
        state.config = WeatherSourceConfig(
            site_key="site1",
            tenant_key="t1",
            sources=[
                WeatherSourceEntry(source_name="open-meteo", kind="public", enabled=False),
                WeatherSourceEntry(source_name="dwd", kind="public"),
            ],
        )
        state.forecasts = InMemoryWeatherForecastRepo(
            [_forecast(day, rain=25.0, source="open-meteo"), _forecast(day, rain=0.0, source="dwd")]
        )

        demand = _demand(module, state)

        assert demand.weather_source == "dwd"
        assert demand.effective_precipitation_mm == 0

    def test_two_enabled_forecast_sources_the_higher_priority_wins(self, task) -> None:
        module, state = task
        day = NOON_UTC.date()
        state.config = WeatherSourceConfig(
            site_key="site1",
            tenant_key="t1",
            sources=[
                WeatherSourceEntry(source_name="dwd", kind="public"),
                WeatherSourceEntry(source_name="open-meteo", kind="public"),
            ],
        )
        state.forecasts = InMemoryWeatherForecastRepo(
            [_forecast(day, rain=0.0, source="open-meteo"), _forecast(day, rain=0.0, source="dwd")]
        )

        assert _demand(module, state).weather_source == "dwd"


class TestLocalDayAroundMidnight:
    def test_the_local_days_records_are_chosen_while_demand_date_stays_utc(self, task) -> None:
        module, state = task
        state.timezone = "Europe/Berlin"
        state.now = LATE_UTC
        utc_day, local_day = date(2026, 7, 6), date(2026, 7, 7)
        state.forecasts = InMemoryWeatherForecastRepo(
            [
                _forecast(utc_day, rain=30.0),
                _forecast(local_day, rain=0.0),
                _observed(local_day, rain=0.0, read_at=LATE_UTC),
            ]
        )

        demand = _demand(module, state)

        assert demand.effective_precipitation_mm == 0  # 7 July's weather, not the 30 mm of 6 July
        assert demand.demand_date == utc_day  # the stored day is still the UTC date


class TestAMeasuredZeroIsAValue:
    """F-28 review M3: a fresh measurement of 0.0 mm beats forecast rain — 0 is a value, not "none"."""

    def test_no_rain_measured_means_no_rain_credited(self, task) -> None:
        module, state = task
        day = NOON_UTC.date()
        state.forecasts = InMemoryWeatherForecastRepo(
            [_forecast(day, rain=25.0), _observed(day, rain=0.0, read_at=NOON_UTC - timedelta(hours=1))]
        )

        assert _demand(module, state).effective_precipitation_mm == 0


class TestTheDefaultPublicSourceCounts:
    """F-28 review H2: the records the fetch writes from the default public source are chosen.

    For an enabled configuration without an enabled entry the resolver fetches the default
    public source (here the env default ``open-meteo``); before the fix the choice treated the
    configuration as having no active source and the site lost its demand.
    """

    @pytest.mark.parametrize(
        "sources",
        [[], [WeatherSourceEntry(source_name="dwd", kind="public", enabled=False)]],
        ids=["no-entries", "all-entries-disabled"],
    )
    def test_an_enabled_configuration_without_an_enabled_entry_keeps_its_demand(self, task, sources) -> None:
        module, state = task
        day = NOON_UTC.date()
        state.config = WeatherSourceConfig(site_key="site1", tenant_key="t1", sources=sources)
        state.forecasts = InMemoryWeatherForecastRepo([_forecast(day, rain=0.0, source="open-meteo")])

        demand = _demand(module, state)

        assert demand.weather_source == "open-meteo"

    def test_a_disabled_configuration_has_no_demand(self, task) -> None:
        module, state = task
        day = NOON_UTC.date()
        state.config = WeatherSourceConfig(site_key="site1", tenant_key="t1", enabled=False, sources=[])
        state.forecasts = InMemoryWeatherForecastRepo([_forecast(day, rain=0.0, source="open-meteo")])

        result = module.compute_irrigation_demand()

        assert result["written"] == 0
        assert state.demands == []
