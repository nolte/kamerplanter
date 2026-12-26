"""F-29 — the soil-water balance through ``compute_irrigation_demand`` (REQ-037 v1.6 §3.1, §3.3).

The task runs with ``app.common.dependencies`` replaced: in-memory weather records (F-28's double), an in-memory
demand store that replaces whole records like the full-replace repository, an in-memory care log and real domain
models for site, location, run, substrate and zone. The clock is frozen at noon UTC on 6 July 2026; the site's
timezone is UTC, so the local day and the balance day coincide. Kc is fixed at 1.0 (a phase Kc), so ETc = ET₀.
No database.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
import structlog.testing
from celery.exceptions import SoftTimeLimitExceeded

from app.common.enums import (
    GrowingMediumKind,
    IrrigationSystem,
    IrrigationZoneType,
    PlantingRunType,
    SoilTexture,
    SubstrateType,
)
from app.domain.calculators.evapotranspiration_calculator import EvapotranspirationCalculator
from app.domain.models.care_event import CareEvent
from app.domain.models.irrigation_demand import IrrigationDemand, RainInput
from app.domain.models.irrigation_zone import IrrigationZone
from app.domain.models.planting_run import PlantingRun
from app.domain.models.site import Location, SoilProfile
from app.domain.models.substrate import Substrate
from app.domain.models.weather import WeatherForecast
from app.domain.services.weather_settings_service import env_effective_weather_settings
from tests.support.measured_rain_doubles import InMemoryWeatherForecastRepo
from tests.support.soil_water_balance_doubles import InMemoryCareEvents, InMemoryIrrigationDemandRepo

NOW = datetime(2026, 7, 6, 12, 0, tzinfo=UTC)
TODAY = NOW.date()
YESTERDAY = TODAY - timedelta(days=1)

#: Loam, 16 mm/dm × 3 dm (no species → 30 cm root zone).
LOAM_C = 48.0


def _forecast(day: date, *, rain: float = 0.0, temp_max: float = 26.0) -> WeatherForecast:
    return WeatherForecast(
        site_key="site1",
        tenant_key="t1",
        forecast_date=day,
        temp_min_c=14.0,
        temp_max_c=temp_max,
        humidity_percent=60.0,
        wind_speed_kmh=10.0,
        precipitation_mm=rain,
        source="open-meteo",
        fetched_at=NOW - timedelta(hours=2),
    )


def _observed(day: date, rain: float, read_at: datetime) -> WeatherForecast:
    return WeatherForecast(
        site_key="site1",
        tenant_key="t1",
        forecast_date=day,
        precipitation_mm=rain,
        precipitation_read_at=read_at,
        source="ha_weather",
        fetched_at=read_at,
        data_kind="observed",
    )


def _week(**rain: float) -> list[WeatherForecast]:
    """Forecasts for yesterday through today + 3; ``rain`` by offset name ``d0`` (today), ``d1``, ``dm1``."""
    offsets = {"dm1": -1, "d0": 0, "d1": 1, "d2": 2, "d3": 3}
    return [
        _forecast(TODAY + timedelta(days=offset), rain=rain.get(name, 0.0), temp_max=24.0 + offset)
        for name, offset in offsets.items()
    ]


def _location(**fields: Any) -> Location:
    base: dict[str, Any] = {"_key": "loc1", "name": "Beet", "site_key": "site1", "area_m2": 2.0}
    base.setdefault("location_type_key", "bed")
    return Location(**(base | fields))


def _loam_bed(**fields: Any) -> Location:
    return _location(soil_profile=SoilProfile(soil_texture=SoilTexture.LOAM), **fields)


def _store(
    day: date, *, start: float, end: float, etc: float, capacity: float = LOAM_C, **fields: Any
) -> IrrigationDemand:
    """A stored record of an earlier computation with a store."""
    return IrrigationDemand(
        tenant_key="t1",
        site_key="site1",
        run_key="run1",
        demand_date=day,
        et0_mm=etc,
        et_method="hargreaves",
        weather_source="open-meteo",
        kc_used=1.0,
        etc_mm=etc,
        net_demand_mm=0.0,
        net_demand_mm_capped=0.0,
        recommended_volume_liters=0.0,
        area_m2=2.0,
        balance_tier="soil_texture",
        capacity_mm=capacity,
        root_depth_cm=30.0,
        store_start_mm=start,
        store_end_mm=end,
        **fields,
    )


@pytest.fixture
def task(monkeypatch: pytest.MonkeyPatch):
    state = SimpleNamespace(
        forecasts=InMemoryWeatherForecastRepo(_week()),
        demands=InMemoryIrrigationDemandRepo(),
        care=InMemoryCareEvents(),
        locations={"loc1": _loam_bed()},
        site={"type": "outdoor"},
        substrates={},
        zones={},
        now=NOW,
        horizon=3,
    )
    deps = ModuleType("app.common.dependencies")

    site_repo = MagicMock()
    site_repo.find_site_docs_by_types.side_effect = lambda _types: [
        {"_key": "site1", "name": "Garten", "tenant_key": "t1", "gps_coordinates": [52.5, 13.4], "timezone": "UTC"}
        | state.site
    ]
    site_repo._from_doc.side_effect = lambda doc: doc
    site_repo.get_location_by_key.side_effect = lambda key: state.locations.get(key)
    deps.get_site_repo = lambda: site_repo  # type: ignore[attr-defined]
    deps.get_weather_forecast_repo = lambda: state.forecasts  # type: ignore[attr-defined]
    config_repo = MagicMock()
    config_repo.get_by_site.return_value = None
    deps.get_weather_source_config_repo = lambda: config_repo  # type: ignore[attr-defined]
    deps._effective_weather_settings = env_effective_weather_settings  # type: ignore[attr-defined]
    run_repo = MagicMock()
    run_repo.get_runs_at_site.return_value = [
        PlantingRun(
            _key="run1",
            tenant_key="t1",
            name="Run",
            run_type=PlantingRunType.MONOCULTURE,
            current_phase_key="p1",
            location_key="loc1",
        )
    ]
    run_repo.get_entries.return_value = []
    state.run_repo = run_repo
    deps.get_planting_run_repo = lambda: run_repo  # type: ignore[attr-defined]
    deps.get_species_repo = MagicMock()  # type: ignore[attr-defined]
    lifecycle_repo = MagicMock()
    lifecycle_repo.get_phase_by_key.return_value = SimpleNamespace(crop_coefficient_kc=1.0)
    deps.get_lifecycle_repo = lambda: lifecycle_repo  # type: ignore[attr-defined]
    deps.get_phase_sequence_repo = MagicMock()  # type: ignore[attr-defined]
    deps.get_irrigation_demand_repo = lambda: state.demands  # type: ignore[attr-defined]
    deps.get_tenant_repo = MagicMock()  # type: ignore[attr-defined]
    substrate_repo = MagicMock()
    substrate_repo.get_substrate_by_key.side_effect = lambda key: state.substrates.get(key)
    deps.get_substrate_repo = lambda: substrate_repo  # type: ignore[attr-defined]
    deps.get_care_event_repo = lambda: state.care  # type: ignore[attr-defined]
    zone_repo = MagicMock()

    def _zone_doc(key: str, tenant_key: str) -> dict[str, Any] | None:
        """The stored zone document as the database holds it — a model, or a raw dict that need not validate."""
        zone = state.zones.get(key)
        doc = zone.model_dump(mode="json", by_alias=True) if isinstance(zone, IrrigationZone) else zone
        return doc if doc is not None and doc.get("tenant_key") == tenant_key else None

    # Like ``ArangoIrrigationZoneRepository``: the by-key read builds the model (and raises on a document that
    # violates a field pattern), the projection hands back the one attribute unchecked.
    zone_repo.get_zone_by_key.side_effect = lambda key, *, tenant_key: (
        IrrigationZone(**doc) if (doc := _zone_doc(key, tenant_key)) is not None else None
    )
    zone_repo.zone_application_efficiency.side_effect = lambda key, *, tenant_key: (
        doc.get("application_efficiency") if (doc := _zone_doc(key, tenant_key)) is not None else None
    )
    deps.get_irrigation_zone_repo = lambda: zone_repo  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)

    import app.tasks.irrigation_tasks as module

    class _Frozen(datetime):
        @classmethod
        def now(cls, tz=None):  # noqa: ANN001, ANN206 — datetime.now signature
            return state.now

    monkeypatch.setattr(module, "datetime", _Frozen)
    monkeypatch.setattr(module.settings, "weather_enabled", True, raising=False)
    monkeypatch.setattr(module.settings, "irrigation_demand_enabled", True, raising=False)
    monkeypatch.setattr(module.settings, "irrigation_demand_horizon_days", 3, raising=False)
    return module, state


def _run(module, state) -> dict:  # noqa: ANN001
    result = module.compute_irrigation_demand()
    assert result["errors"] == 0, result
    return result


def _watering(day: date, **fields: Any) -> CareEvent:
    return CareEvent(
        tenant_key="t1",
        site_key="site1",
        location_key="loc1",
        category=fields.pop("category", "watering"),
        performed_at=datetime.combine(day, datetime.min.time(), tzinfo=UTC) + timedelta(hours=8),
        **fields,
    )


# ── security review: a site without a tenant ─────────────────────────────────────


def test_a_site_without_a_tenant_is_skipped_and_nothing_is_written(task) -> None:  # noqa: ANN001
    module, state = task
    state.site = {"type": "outdoor", "tenant_key": ""}
    result = module.compute_irrigation_demand()
    assert (result["errors"], result["written"], result["skipped"]) == (0, 0, 1)
    assert (state.demands.upserts, state.demands.deleted) == ([], [])
    state.run_repo.get_runs_at_site.assert_not_called()


def test_a_run_without_a_key_writes_and_deletes_nothing(task) -> None:  # noqa: ANN001
    module, state = task
    state.run_repo.get_runs_at_site.return_value = [
        PlantingRun(tenant_key="t1", name="Run", run_type=PlantingRunType.MONOCULTURE, location_key="loc1")
    ]
    result = _run(module, state)
    assert result["written"] == 0
    assert (state.demands.upserts, state.demands.deleted) == ([], [])


# ── acceptance-12: look-ahead ────────────────────────────────────────────────────


class TestLookAhead:
    def test_a_store_location_gets_today_and_three_following_days(self, task) -> None:
        module, state = task
        result = _run(module, state)

        assert result["written"] == 4
        assert state.demands.days() == [TODAY + timedelta(days=i) for i in range(4)]
        today = state.demands.on(TODAY)
        assert today.is_lookahead is False
        assert [state.demands.on(TODAY + timedelta(days=i)).is_lookahead for i in (1, 2, 3)] == [True, True, True]
        # No record before: the store starts exactly at the threshold, C − 0.40·C.
        assert (today.balance_tier, today.capacity_mm, today.root_depth_cm) == ("soil_texture", LOAM_C, 30.0)
        assert today.store_start_mm == 28.8

    def test_each_following_day_carries_its_own_et_rain_store_and_demand(self, task) -> None:
        module, state = task
        state.forecasts = InMemoryWeatherForecastRepo(_week(d2=4.0))
        _run(module, state)

        calculator = EvapotranspirationCalculator()
        previous_end = state.demands.on(TODAY).store_end_mm
        for offset in (1, 2, 3):
            day = TODAY + timedelta(days=offset)
            record = state.demands.on(day)
            et0 = calculator.calculate_et0(
                latitude_deg=52.5,
                day_of_year=day.timetuple().tm_yday,
                temp_min_c=14.0,
                temp_max_c=24.0 + offset,
                humidity_percent=60.0,
                wind_speed_kmh=10.0,
                solar_radiation_mj_m2=None,
            )
            assert (record.et0_mm, record.et_method, record.quality) == (et0.et0_mm, et0.method, et0.quality)
            assert record.kc_used == 1.0  # today's Kc
            assert record.etc_mm == round(et0.et0_mm * 1.0, 3)
            rain = 4.0 if offset == 2 else 0.0
            assert record.rain_inputs == [RainInput(day=day, amount_mm=rain, origin="forecast", credited=True)]
            assert record.store_start_mm == previous_end
            assert record.store_end_mm == round(min(LOAM_C, max(0.0, previous_end + rain - record.etc_mm)), 3)
            assert record.recommended_volume_liters == round(record.net_demand_mm * 2.0, 2)
            assert record.weather_source == "open-meteo"
            previous_end = record.store_end_mm

    def test_today_carries_the_store_and_the_first_day_with_demand(self, task) -> None:
        module, state = task
        _run(module, state)
        today = state.demands.on(TODAY)
        # 28.8 − ETc: the depletion passes 19.2 mm today already.
        assert today.store_end_mm == round(28.8 - today.etc_mm, 3)
        assert today.net_demand_mm == round(LOAM_C - today.store_end_mm, 3)
        assert today.first_demand_date == TODAY
        assert all(state.demands.on(TODAY + timedelta(days=i)).first_demand_date is None for i in (1, 2, 3))

    def test_no_demand_within_the_horizon(self, task) -> None:
        module, state = task
        state.forecasts = InMemoryWeatherForecastRepo(_week(d0=60.0, d1=10.0, d2=10.0, d3=10.0))
        _run(module, state)
        assert state.demands.on(TODAY).first_demand_date is None
        assert all(state.demands.on(TODAY + timedelta(days=i)).net_demand_mm == 0.0 for i in range(4))

    def test_a_following_day_without_a_forecast_carries_the_previous_day_forward(self, task) -> None:
        module, state = task
        state.forecasts = InMemoryWeatherForecastRepo(_week()[:-1])  # nothing for today + 3
        _run(module, state)
        before, last = state.demands.on(TODAY + timedelta(days=2)), state.demands.on(TODAY + timedelta(days=3))
        assert last.rain_inputs == [RainInput(day=last.demand_date, amount_mm=0.0, origin="gap", credited=True)]
        assert (last.et0_mm, last.et_method, last.etc_mm) == (before.et0_mm, before.et_method, before.etc_mm)
        assert last.quality == "low"
        assert last.method_reason == module.FORECAST_MISSING_REASON
        assert "forecast_missing" in last.method_reason

    def test_a_shorter_horizon_removes_the_days_beyond_it(self, task, monkeypatch) -> None:
        module, state = task
        _run(module, state)
        monkeypatch.setattr(module.settings, "irrigation_demand_horizon_days", 1, raising=False)
        _run(module, state)
        assert state.demands.days() == [TODAY, TODAY + timedelta(days=1)]

    def test_a_fallback_location_gets_todays_record_only(self, task) -> None:
        module, state = task
        state.locations = {"loc1": _location()}  # no soil profile, no site default
        result = _run(module, state)
        assert result["written"] == 1
        assert state.demands.days() == [TODAY]
        record = state.demands.on(TODAY)
        assert (record.balance_tier, record.fallback_reason) == ("fallback", "no_capacity")
        assert record.store_start_mm is None and record.store_end_mm is None and record.capacity_mm is None
        assert record.is_lookahead is False

    def test_a_location_that_leaves_the_store_loses_its_following_days_and_its_store(self, task) -> None:
        module, state = task
        _run(module, state)
        assert len(state.demands.days()) == 4
        state.locations = {"loc1": _location(location_type_key="planter")}
        _run(module, state)
        assert state.demands.days() == [TODAY]
        record = state.demands.on(TODAY)
        assert (record.balance_tier, record.fallback_reason) == ("fallback", "vessel")
        assert (record.capacity_mm, record.store_start_mm, record.store_end_mm, record.first_demand_date) == (
            None,
            None,
            None,
            None,
        )


# ── acceptance-5: idempotency and the recomputed previous day ────────────────────


class TestPreviousDayAndIdempotency:
    def test_two_computations_on_one_day_give_the_same_records(self, task) -> None:
        module, state = task
        state.demands = InMemoryIrrigationDemandRepo([_store(YESTERDAY, start=30.0, end=26.0, etc=4.0)])
        _run(module, state)
        first = {day: state.demands.on(day).model_dump(exclude={"computed_at"}) for day in state.demands.days()}
        _run(module, state)
        second = {day: state.demands.on(day).model_dump(exclude={"computed_at"}) for day in state.demands.days()}
        assert first == second
        assert state.demands.on(TODAY).store_start_mm == 26.0  # never drawn twice

    def test_the_morning_read_replaced_yesterdays_measured_rain(self, task) -> None:
        # Yesterday's last computation counted the 3 mm read then; "Regen gestern" now says 10 mm.
        module, state = task
        stored = _store(
            YESTERDAY,
            start=30.0,
            end=29.0,
            etc=4.0,
            rain_inputs=[RainInput(day=YESTERDAY, amount_mm=3.0, origin="measured", credited=True)],
        )
        state.demands = InMemoryIrrigationDemandRepo([stored])
        state.forecasts = InMemoryWeatherForecastRepo([*_week(), _observed(YESTERDAY, 10.0, NOW - timedelta(hours=5))])
        _run(module, state)

        yesterday = state.demands.on(YESTERDAY)
        assert yesterday.rain_inputs == [RainInput(day=YESTERDAY, amount_mm=10.0, origin="measured", credited=True)]
        assert (yesterday.store_start_mm, yesterday.store_end_mm) == (30.0, 36.0)  # 30 + 10 − 4
        assert yesterday.etc_mm == 4.0  # the day's own ETc stays
        assert yesterday.is_lookahead is False
        assert state.demands.on(TODAY).store_start_mm == 36.0

    def test_yesterdays_last_computation_took_the_forecast_although_a_measurement_exists_now(self, task) -> None:
        module, state = task
        stored = _store(
            YESTERDAY,
            start=30.0,
            end=28.0,
            etc=4.0,
            rain_inputs=[RainInput(day=YESTERDAY, amount_mm=2.0, origin="forecast", credited=True)],
        )
        state.demands = InMemoryIrrigationDemandRepo([stored])
        state.forecasts = InMemoryWeatherForecastRepo(
            [*_week(dm1=2.0), _observed(YESTERDAY, 6.0, NOW - timedelta(hours=20))]
        )
        _run(module, state)

        yesterday = state.demands.on(YESTERDAY)
        assert yesterday.rain_inputs == [RainInput(day=YESTERDAY, amount_mm=6.0, origin="measured", credited=True)]
        assert yesterday.store_end_mm == 32.0
        assert state.demands.on(TODAY).store_start_mm == 32.0

    def test_a_gap_steps_the_missing_days_with_no_rain_and_the_last_etc(self, task) -> None:
        module, state = task
        state.demands = InMemoryIrrigationDemandRepo([_store(TODAY - timedelta(days=3), start=34.0, end=30.0, etc=4.0)])
        _run(module, state)
        # Two days missing (T−2, T−1): 30 − 2 × 4 = 22; no records are written for them.
        assert state.demands.on(TODAY).store_start_mm == 22.0
        assert state.demands.days()[0] == TODAY - timedelta(days=3)
        assert TODAY - timedelta(days=1) not in state.demands.days()

    def test_a_past_look_ahead_record_is_not_a_start_and_is_deleted(self, task) -> None:
        module, state = task
        lookahead = _store(YESTERDAY, start=10.0, end=5.0, etc=5.0, is_lookahead=True)
        state.demands = InMemoryIrrigationDemandRepo([lookahead])
        _run(module, state)
        assert state.demands.on(TODAY).store_start_mm == 28.8
        # Review M1: a following day whose date has passed was never computed as an actual day; it goes.
        assert YESTERDAY not in state.demands.days()

    def test_the_fallback_deletes_a_passed_look_ahead_record_too(self, task) -> None:
        module, state = task
        state.locations = {"loc1": _location()}
        state.demands = InMemoryIrrigationDemandRepo(
            [
                _store(TODAY - timedelta(days=2), start=30.0, end=26.0, etc=4.0),
                _store(YESTERDAY, start=10.0, end=5.0, etc=5.0, is_lookahead=True),
            ]
        )
        _run(module, state)
        assert state.demands.days() == [TODAY - timedelta(days=2), TODAY]  # the actual record stays

    def test_after_a_fallback_day_the_store_starts_at_the_threshold(self, task) -> None:
        module, state = task
        fallback = _store(YESTERDAY, start=0.0, end=0.0, etc=4.0).model_copy(
            update={
                "balance_tier": "fallback",
                "fallback_reason": "no_capacity",
                "capacity_mm": None,
                "store_start_mm": None,
                "store_end_mm": None,
            }
        )
        state.demands = InMemoryIrrigationDemandRepo([fallback])
        _run(module, state)
        assert state.demands.on(TODAY).store_start_mm == 28.8
        assert state.demands.on(YESTERDAY).balance_tier == "fallback"  # not rewritten


# ── acceptance-3: provenance per day ─────────────────────────────────────────────


class TestProvenance:
    def test_a_fresh_measurement_today_is_measured(self, task) -> None:
        module, state = task
        state.forecasts = InMemoryWeatherForecastRepo([*_week(d0=9.0), _observed(TODAY, 2.0, NOW - timedelta(hours=6))])
        _run(module, state)
        assert state.demands.on(TODAY).rain_inputs == [
            RainInput(day=TODAY, amount_mm=2.0, origin="measured", credited=True)
        ]

    def test_a_stale_measurement_today_gives_way_to_the_forecast(self, task) -> None:
        module, state = task
        state.forecasts = InMemoryWeatherForecastRepo([*_week(d0=9.0), _observed(TODAY, 2.0, NOW - timedelta(hours=7))])
        _run(module, state)
        assert state.demands.on(TODAY).rain_inputs == [
            RainInput(day=TODAY, amount_mm=9.0, origin="forecast", credited=True)
        ]


# ── acceptance-4: the chain and the fallback rain at task level ─────────────────


class TestChainAtTaskLevel:
    def test_a_raised_bed_takes_its_substrate_times_its_fill_depth(self, task) -> None:
        module, state = task
        state.substrates = {"sub1": Substrate(_key="sub1", type=SubstrateType.SOIL, easily_available_water_percent=20)}
        state.locations = {
            "loc1": _location(
                location_type_key="raised_bed", height_m=0.4, soil_profile=SoilProfile(substrate_key="sub1")
            )
        }
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.balance_tier, today.capacity_mm) == ("substrate_volume", 60.0)

    def test_another_tenants_substrate_is_not_read(self, task) -> None:
        module, state = task
        state.substrates = {
            "sub1": Substrate(_key="sub1", tenant_key="t2", type=SubstrateType.SOIL, easily_available_water_percent=20)
        }
        state.locations = {
            "loc1": _location(
                location_type_key="raised_bed", height_m=0.4, soil_profile=SoilProfile(substrate_key="sub1")
            )
        }
        _run(module, state)
        assert state.demands.on(TODAY).fallback_reason == "no_capacity"

    def test_the_site_default(self, task) -> None:
        module, state = task
        state.site = {"type": "outdoor", "soil_water_capacity_default_mm_per_dm": 10.0}
        state.locations = {"loc1": _location(soil_profile=SoilProfile(soil_texture=SoilTexture.CLAY_LOAM))}
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.balance_tier, today.capacity_mm) == ("site_default", 30.0)

    @pytest.mark.parametrize("vessel", ["planter", "container", "shelf", "tent"])
    def test_vessels_and_tents_fall_back_although_substrate_and_volume_are_known(self, task, vessel) -> None:  # noqa: ANN001
        module, state = task
        state.substrates = {"sub1": Substrate(_key="sub1", type=SubstrateType.SOIL, easily_available_water_percent=20)}
        state.locations = {
            "loc1": _location(
                location_type_key=vessel,
                height_m=0.4,
                soil_profile=SoilProfile(substrate_key="sub1", soil_texture=SoilTexture.LOAM),
            )
        }
        _run(module, state)
        assert state.demands.days() == [TODAY]
        assert state.demands.on(TODAY).fallback_reason == "vessel"

    def test_the_fallback_record_carries_both_rain_amounts(self, task) -> None:
        module, state = task
        state.locations = {"loc1": _location()}
        state.forecasts = InMemoryWeatherForecastRepo(
            [*_week(d0=3.0), _observed(YESTERDAY, 3.0, NOW - timedelta(hours=14))]
        )
        _run(module, state)
        record = state.demands.on(TODAY)
        assert record.rain_inputs == [
            RainInput(day=YESTERDAY, amount_mm=3.0, origin="measured", credited=True),
            RainInput(day=TODAY, amount_mm=3.0, origin="forecast", credited=True),
        ]
        assert record.effective_precipitation_mm == 4.8

    def test_a_forecast_for_yesterday_never_counts_in_the_fallback(self, task) -> None:
        module, state = task
        state.locations = {"loc1": _location()}
        state.forecasts = InMemoryWeatherForecastRepo(_week(dm1=20.0, d0=2.0))
        _run(module, state)
        record = state.demands.on(TODAY)
        assert record.rain_inputs == [RainInput(day=TODAY, amount_mm=2.0, origin="forecast", credited=True)]
        assert record.effective_precipitation_mm == 2.0


# ── acceptance-6: watering ───────────────────────────────────────────────────────


class TestWatering:
    def test_a_watering_with_a_quantity_fills_by_it_after_the_zone_efficiency(self, task) -> None:
        module, state = task
        state.zones = {
            "z1": IrrigationZone(
                _key="z1",
                tenant_key="t1",
                site_key="site1",
                name="Tropf",
                irrigation_type=IrrigationZoneType.DRIP,
                application_efficiency=0.9,
            )
        }
        state.locations = {"loc1": _loam_bed(irrigation_zone_key="z1")}
        state.care = InMemoryCareEvents([_watering(TODAY, quantity=10.0, unit="l")])  # 10 l over 2 m² = 5 mm
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.watering_credit_mm, today.balance_notes) == (4.5, [])
        assert today.store_end_mm == round(28.8 + 4.5 - today.etc_mm, 3)

    def test_a_zone_with_an_invalid_entity_id_neither_aborts_the_run_nor_reaches_a_log(self, task) -> None:
        """Security review: the efficiency is projected, so the zone's HA entity id never enters the task's path."""
        module, state = task
        entity_id = "sensor.Garden Flow Meter!"
        state.zones = {
            "z1": {
                "_key": "z1",
                "tenant_key": "t1",
                "site_key": "site1",
                "name": "Tropf",
                "irrigation_type": IrrigationZoneType.DRIP.value,
                "application_efficiency": 0.9,
                "flow_rate_ha_entity_id": entity_id,
            }
        }
        state.locations = {"loc1": _loam_bed(irrigation_zone_key="z1")}
        state.care = InMemoryCareEvents([_watering(TODAY, quantity=10.0, unit="l")])
        with structlog.testing.capture_logs() as logs:
            result = module.compute_irrigation_demand()
        assert result["errors"] == 0, result
        assert state.demands.on(TODAY).watering_credit_mm == 4.5
        assert logs, "the run logs its completion"
        assert all(entity_id not in repr(entry) for entry in logs)

    @pytest.mark.parametrize("stored", ["0.9", True, 1.5, 0, None], ids=["string", "bool", "above-1", "zero", "none"])
    def test_an_unreadable_efficiency_counts_as_unknown(self, task, stored) -> None:  # noqa: ANN001
        module, state = task
        state.zones = {
            "z1": {"_key": "z1", "tenant_key": "t1", "site_key": "site1", "application_efficiency": stored},
        }
        state.locations = {"loc1": _loam_bed(irrigation_zone_key="z1")}
        state.care = InMemoryCareEvents([_watering(TODAY, quantity=5.0, unit="l_per_m2")])
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.watering_credit_mm, today.balance_notes) == (5.0, ["efficiency_unknown"])

    def test_another_tenants_zone_counts_as_unknown(self, task) -> None:
        module, state = task
        state.zones = {"z1": {"_key": "z1", "tenant_key": "t2", "site_key": "site1", "application_efficiency": 0.5}}
        state.locations = {"loc1": _loam_bed(irrigation_zone_key="z1")}
        state.care = InMemoryCareEvents([_watering(TODAY, quantity=5.0, unit="l_per_m2")])
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.watering_credit_mm, today.balance_notes) == (5.0, ["efficiency_unknown"])

    def test_without_a_zone_the_depth_counts_uncut_and_is_noted(self, task) -> None:
        module, state = task
        state.care = InMemoryCareEvents([_watering(TODAY, quantity=5.0, unit="l_per_m2")])
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.watering_credit_mm, today.balance_notes) == (5.0, ["efficiency_unknown"])

    def test_a_watering_without_a_quantity_fills_the_store(self, task) -> None:
        module, state = task
        state.care = InMemoryCareEvents([_watering(TODAY)])
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.store_end_mm, today.net_demand_mm) == (LOAM_C, 0.0)
        assert (today.watering_credit_mm, today.balance_notes) == (None, ["filled_without_volume"])

    def test_a_rainfall_event_never_enters_the_balance(self, task) -> None:
        module, state = task
        state.care = InMemoryCareEvents(
            [_watering(TODAY, category="rainfall"), _watering(TODAY, category="rainfall", quantity=20.0, unit="l")]
        )
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.watering_credit_mm, today.balance_notes) == (None, [])
        assert today.store_end_mm == round(28.8 - today.etc_mm, 3)

    def test_a_voided_watering_does_not_count(self, task) -> None:
        module, state = task
        state.care = InMemoryCareEvents([_watering(TODAY, voided_at=NOW)])
        _run(module, state)
        assert state.demands.on(TODAY).balance_notes == []

    def test_an_allocated_zone_round_counts_like_a_measured_one(self, task) -> None:
        # What ``IrrigationZoneService.log_watering`` writes per bed: the bed's share in litres, no total.
        module, state = task
        state.care = InMemoryCareEvents([_watering(TODAY, quantity=4.0, unit="l", allocation="by_area")])
        _run(module, state)
        # 4 l / 2 m² = 2 mm, uncut without a zone efficiency.
        today = state.demands.on(TODAY)
        assert (today.watering_credit_mm, today.balance_notes) == (2.0, ["efficiency_unknown"])

    def test_an_area_dose_counts_as_its_depth_whatever_the_area_today(self, task) -> None:
        # The care log derived 15 l from 5 l/m² over the 3 m² the bed had then; it has 2 m² today. 5 l/m² = 5 mm.
        module, state = task
        state.care = InMemoryCareEvents(
            [_watering(TODAY, quantity=5.0, unit="l_per_m2", quantity_total=15.0, quantity_total_unit="l")]
        )
        _run(module, state)
        assert state.demands.on(TODAY).watering_credit_mm == 5.0

    def test_yesterdays_watering_enters_yesterdays_recomputation(self, task) -> None:
        module, state = task
        state.demands = InMemoryIrrigationDemandRepo([_store(YESTERDAY, start=30.0, end=26.0, etc=4.0)])
        state.care = InMemoryCareEvents([_watering(YESTERDAY, quantity=6.0, unit="l_per_m2")])
        _run(module, state)
        yesterday = state.demands.on(YESTERDAY)
        assert (yesterday.store_end_mm, yesterday.watering_credit_mm) == (32.0, 6.0)
        assert state.demands.on(TODAY).watering_credit_mm is None


# ── acceptance-10: rain exposure ─────────────────────────────────────────────────


class TestRainExposure:
    RECORDS = staticmethod(lambda: [*_week(d0=9.0, d1=5.0), _observed(TODAY, 4.0, NOW - timedelta(hours=1))])

    @pytest.mark.parametrize(("site_type", "credited"), [("outdoor", True), ("greenhouse", False), ("balcony", False)])
    def test_per_site_type_measured_and_forecast(self, task, site_type, credited) -> None:  # noqa: ANN001
        module, state = task
        state.site = {"type": site_type}
        state.forecasts = InMemoryWeatherForecastRepo(self.RECORDS())
        _run(module, state)
        today, tomorrow = state.demands.on(TODAY), state.demands.on(TODAY + timedelta(days=1))
        assert today.rain_inputs == [RainInput(day=TODAY, amount_mm=4.0, origin="measured", credited=credited)]
        assert tomorrow.rain_inputs == [
            RainInput(day=tomorrow.demand_date, amount_mm=5.0, origin="forecast", credited=credited)
        ]
        expected_end = round(28.8 + (4.0 if credited else 0.0) - today.etc_mm, 3)
        assert today.store_end_mm == expected_end

    @pytest.mark.parametrize(("site_type", "override"), [("greenhouse", True), ("balcony", True), ("outdoor", False)])
    def test_the_location_override(self, task, site_type, override) -> None:  # noqa: ANN001
        module, state = task
        state.site = {"type": site_type}
        state.locations = {"loc1": _loam_bed(rain_exposed=override)}
        state.forecasts = InMemoryWeatherForecastRepo(self.RECORDS())
        _run(module, state)
        assert state.demands.on(TODAY).rain_inputs[0].credited is override

    def test_in_the_fallback_under_glass_nothing_is_credited(self, task) -> None:
        module, state = task
        state.site = {"type": "greenhouse"}
        state.locations = {"loc1": _location()}
        state.forecasts = InMemoryWeatherForecastRepo(self.RECORDS())
        _run(module, state)
        record = state.demands.on(TODAY)
        assert record.rain_inputs == [RainInput(day=TODAY, amount_mm=4.0, origin="measured", credited=False)]
        assert record.effective_precipitation_mm == 0.0

    def test_the_location_type_does_not_decide_exposure(self, task) -> None:
        # A "greenhouse" location type on an outdoor site: only site type and override count.
        module, state = task
        state.locations = {"loc1": _loam_bed(location_type_key="greenhouse")}
        state.forecasts = InMemoryWeatherForecastRepo(self.RECORDS())
        _run(module, state)
        assert state.demands.on(TODAY).rain_inputs[0].credited is True


# ── acceptance-11: soilless culture at task level ────────────────────────────────


class TestSoillessAtTaskLevel:
    @pytest.mark.parametrize(
        "system", [IrrigationSystem.HYDRO, IrrigationSystem.NFT, IrrigationSystem.EBB_FLOW, IrrigationSystem.MIST]
    )
    def test_each_excluded_irrigation_system(self, task, system) -> None:  # noqa: ANN001
        module, state = task
        state.locations = {"loc1": _loam_bed(irrigation_system=system)}
        _run(module, state)
        assert state.demands.days() == [TODAY]
        assert state.demands.on(TODAY).fallback_reason == "soilless"

    def test_the_mineral_substrate_growing_medium(self, task) -> None:
        module, state = task
        state.locations = {
            "loc1": _location(
                soil_profile=SoilProfile(
                    growing_medium_kind=GrowingMediumKind.MINERAL_SUBSTRATE, soil_texture=SoilTexture.LOAM
                )
            )
        }
        _run(module, state)
        assert state.demands.on(TODAY).fallback_reason == "soilless"

    @pytest.mark.parametrize(
        "substrate",
        [
            SubstrateType.CLAY_PEBBLES,
            SubstrateType.ROCKWOOL_SLAB,
            SubstrateType.ROCKWOOL_PLUG,
            SubstrateType.PERLITE,
            SubstrateType.VERMICULITE,
            SubstrateType.PON_MINERAL,
            SubstrateType.HYDRO_SOLUTION,
            SubstrateType.NONE,
            SubstrateType.ORCHID_BARK,
            SubstrateType.SPHAGNUM,
        ],
    )
    def test_each_excluded_substrate(self, task, substrate) -> None:  # noqa: ANN001
        module, state = task
        state.substrates = {"sub1": Substrate(_key="sub1", type=substrate, easily_available_water_percent=20)}
        state.locations = {
            "loc1": _location(
                location_type_key="raised_bed",
                height_m=0.4,
                soil_profile=SoilProfile(substrate_key="sub1", soil_texture=SoilTexture.LOAM),
            )
        }
        _run(module, state)
        assert state.demands.days() == [TODAY]
        assert state.demands.on(TODAY).fallback_reason == "soilless"

    @pytest.mark.parametrize("substrate", [SubstrateType.COCO, SubstrateType.SOIL])
    def test_coco_is_balanced_like_soil(self, task, substrate) -> None:  # noqa: ANN001
        module, state = task
        state.substrates = {"sub1": Substrate(_key="sub1", type=substrate, easily_available_water_percent=20)}
        state.locations = {
            "loc1": _location(
                location_type_key="raised_bed", height_m=0.4, soil_profile=SoilProfile(substrate_key="sub1")
            )
        }
        _run(module, state)
        today = state.demands.on(TODAY)
        assert (today.balance_tier, today.capacity_mm) == ("substrate_volume", 60.0)
        assert len(state.demands.days()) == 4


# ── review L7: a run without a location ──────────────────────────────────────────


class TestARunWithoutALocation:
    def test_it_computes_in_the_fallback_although_the_site_has_a_default(self, task) -> None:
        # Without a place there is neither an area nor a watering confirmation: no store from the site default.
        module, state = task
        state.site = {"type": "outdoor", "soil_water_capacity_default_mm_per_dm": 10.0}
        state.run_repo.get_runs_at_site.return_value = [
            PlantingRun(
                _key="run1", tenant_key="t1", name="Run", run_type=PlantingRunType.MONOCULTURE, current_phase_key="p1"
            )
        ]
        result = _run(module, state)

        assert result["written"] == 1
        record = state.demands.on(TODAY)
        assert (record.balance_tier, record.fallback_reason, record.capacity_mm) == ("fallback", "no_capacity", None)
        assert state.demands.days() == [TODAY]


# ── review L1: ET₀ of the balance day comes from its own date ────────────────────


class TestTheBalanceDayTakesTheWeatherOfItsOwnDate:
    """Europe/Berlin at 22:30 UTC: the site's local day is already T+1, the record is UTC day T.

    F-28's choice for the local day is the weather of T+1. The store path computes record T from the weather of T —
    ET₀ and rain of one balance day from one date —, and tomorrow's recomputation of T keeps exactly that ETc.
    """

    LATE = datetime(2026, 7, 6, 22, 30, tzinfo=UTC)

    @staticmethod
    def _et0(day: date) -> float:
        offset = (day - TODAY).days
        return (
            EvapotranspirationCalculator()
            .calculate_et0(
                latitude_deg=52.5,
                day_of_year=day.timetuple().tm_yday,
                temp_min_c=14.0,
                temp_max_c=24.0 + offset,
                humidity_percent=60.0,
                wind_speed_kmh=10.0,
                solar_radiation_mj_m2=None,
            )
            .et0_mm
        )

    def test_record_t_carries_the_et0_of_t_and_the_recomputed_day_before_keeps_it(self, task) -> None:
        module, state = task
        state.site = {"type": "outdoor", "timezone": "Europe/Berlin"}
        state.forecasts = InMemoryWeatherForecastRepo([*_week(), _forecast(TODAY + timedelta(days=4), temp_max=28.0)])
        state.now = self.LATE
        tomorrow = TODAY + timedelta(days=1)
        assert self._et0(TODAY) != self._et0(tomorrow)  # the two dates are told apart

        _run(module, state)
        first = state.demands.on(TODAY)
        assert (first.et0_mm, first.etc_mm) == (self._et0(TODAY), round(self._et0(TODAY), 3))
        assert first.is_lookahead is False

        state.now = self.LATE + timedelta(days=1)
        _run(module, state)
        recomputed, today = state.demands.on(TODAY), state.demands.on(tomorrow)
        assert (recomputed.et0_mm, recomputed.etc_mm) == (first.et0_mm, first.etc_mm)
        assert recomputed.store_end_mm == round(first.store_start_mm - first.etc_mm, 3)
        assert (today.et0_mm, today.is_lookahead) == (self._et0(tomorrow), False)
        assert today.store_start_mm == recomputed.store_end_mm

    def test_without_weather_of_t_today_keeps_f28s_choice(self, task) -> None:
        module, state = task
        state.site = {"type": "outdoor", "timezone": "Europe/Berlin"}
        state.forecasts = InMemoryWeatherForecastRepo([_forecast(TODAY + timedelta(days=offset)) for offset in (1, 2)])
        state.now = self.LATE
        _run(module, state)
        record, f28 = state.demands.on(TODAY), state.demands.on(TODAY + timedelta(days=1))
        # No record of T: T's ET₀ is the local day's (T+1) — the same calculation as the following day's own.
        assert record.et0_mm == f28.et0_mm
        assert record.rain_inputs == [RainInput(day=TODAY, amount_mm=0.0, origin="gap", credited=True)]


# ── acceptance-7: the fallback result of today stays ─────────────────────────────


class TestFallbackRegression:
    def test_an_outdoor_bed_without_measurement_and_capacity_keeps_todays_numbers(self, task) -> None:
        """Pinned single-day result, fixed Kc 1.0: forecast 14/26 °C, 60 % rH, 10 km/h, 1.5 mm rain, 2 m².

        Before F-29 the task computed ``calculate_water_balance(et0, kc, precipitation_mm=forecast rain)``; without a
        measurement of yesterday, the fallback sums today's forecast only and gives the same numbers.
        """
        module, state = task
        state.locations = {"loc1": _location()}
        state.forecasts = InMemoryWeatherForecastRepo([_forecast(TODAY, rain=1.5)])
        _run(module, state)
        record = state.demands.on(TODAY)
        pre_f29 = EvapotranspirationCalculator().calculate_water_balance(
            et0_mm=record.et0_mm, crop_coefficient_kc=1.0, precipitation_mm=1.5, area_m2=2.0
        )
        assert (record.et_method, record.quality) == ("fao56_penman_monteith", "medium")
        assert record.et0_mm == 4.713
        assert record.etc_mm == 4.713
        assert record.effective_precipitation_mm == 1.5
        assert (record.net_demand_mm, record.net_demand_mm_capped) == (3.213, 3.213)
        assert record.recommended_volume_liters == 6.43
        assert (record.net_demand_mm, record.recommended_volume_liters) == (
            pre_f29.net_demand_mm,
            pre_f29.recommended_volume_liters,
        )


class TestTheBalanceWithoutAForecast:
    """F-30: ``deferral_*`` — what the reminder deferral decides on. A forecast never closes demand there."""

    def test_measured_rain_of_today_closes_the_demand(self, task) -> None:  # noqa: ANN001
        module, state = task
        state.forecasts.put(_observed(TODAY, 40.0, NOW - timedelta(hours=1)))
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.deferral_net_demand_mm == 0
        assert record.deferral_first_demand_date is None or record.deferral_first_demand_date > TODAY
        assert [(i.day, i.amount_mm) for i in record.deferral_rain_inputs] == [(TODAY, 40.0)]

    def test_forecast_rain_covers_the_day_but_leaves_the_deferral_demand(self, task) -> None:  # noqa: ANN001
        """acceptance-3: 2 mm measured in the evening, 40 mm announced for the day."""
        module, state = task
        state.forecasts = type(state.forecasts)(_week(dm1=40.0, d0=40.0, d1=40.0))
        state.forecasts.put(_observed(TODAY, 2.0, NOW - timedelta(hours=7)))  # stale: the day itself uses the forecast
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.net_demand_mm == 0
        assert record.deferral_net_demand_mm is not None and record.deferral_net_demand_mm > 0
        assert record.deferral_first_demand_date == TODAY

    def test_yesterdays_measured_rain_counts_beside_a_dry_today(self, task) -> None:  # noqa: ANN001
        module, state = task
        yesterday = TODAY - timedelta(days=1)
        state.demands.upsert(_store(yesterday, start=10.0, end=6.0, etc=4.0))
        state.forecasts.put(_observed(yesterday, 40.0, NOW - timedelta(hours=1)))
        state.forecasts.put(_observed(TODAY, 0.0, NOW - timedelta(hours=1)))
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.deferral_net_demand_mm == 0
        assert [(i.day, i.amount_mm) for i in record.deferral_rain_inputs] == [(yesterday, 40.0), (TODAY, 0.0)]

    def test_yesterdays_forecast_rain_is_taken_out_again(self, task) -> None:  # noqa: ANN001
        """Yesterday's record was filled by an announced rain; its start level counts, its end level does not."""
        module, state = task
        yesterday = TODAY - timedelta(days=1)
        state.demands.upsert(_store(yesterday, start=10.0, end=46.0, etc=4.0))
        state.forecasts = type(state.forecasts)(_week(dm1=40.0))
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.net_demand_mm == 0
        assert record.deferral_net_demand_mm is not None and record.deferral_net_demand_mm > 0

    def test_a_confirmed_watering_counts(self, task) -> None:  # noqa: ANN001
        module, state = task
        state.care.events.append(_watering(TODAY))
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.deferral_net_demand_mm == 0
        assert record.deferral_rain_inputs == []

    def test_an_announced_rain_does_not_push_the_target_day_back(self, task) -> None:  # noqa: ANN001
        module, state = task
        state.forecasts.put(_observed(TODAY, 40.0, NOW - timedelta(hours=1)))
        _run(module, state)
        dry = state.demands.on(TODAY).deferral_first_demand_date
        for record in _week(d1=40.0, d2=40.0, d3=40.0)[2:]:
            state.forecasts.put(record)
        _run(module, state)

        assert state.demands.on(TODAY).deferral_first_demand_date == dry

    def test_only_todays_record_carries_it(self, task) -> None:  # noqa: ANN001
        module, state = task
        _run(module, state)

        following = [d for d in state.demands.rows.values() if d.is_lookahead]
        assert following and all(d.deferral_net_demand_mm is None for d in following)

    @pytest.mark.parametrize(
        ("offset", "read_ago"), [(0, 1), (0, 9), (-1, 1)], ids=["today", "stale today", "yesterday"]
    )
    def test_the_fallback_takes_measured_rain_of_both_days(self, task, offset: int, read_ago: int) -> None:  # noqa: ANN001
        module, state = task
        state.locations["loc1"] = _location()
        state.forecasts.put(_observed(TODAY + timedelta(days=offset), 12.0, NOW - timedelta(hours=read_ago)))
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.balance_tier == "fallback"
        assert (record.deferral_net_demand_mm, record.deferral_first_demand_date) == (0, None)

    def test_the_fallback_ignores_announced_rain(self, task) -> None:  # noqa: ANN001
        module, state = task
        state.locations["loc1"] = _location()
        state.forecasts = type(state.forecasts)(_week(dm1=30.0, d0=30.0))
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.net_demand_mm_capped == 0
        assert record.deferral_net_demand_mm is not None and record.deferral_net_demand_mm > 0

    def test_rain_that_does_not_reach_the_bed_is_not_credited(self, task) -> None:  # noqa: ANN001
        module, state = task
        state.site = {"type": "greenhouse"}
        state.forecasts.put(_observed(TODAY, 40.0, NOW - timedelta(hours=1)))
        _run(module, state)

        record = state.demands.on(TODAY)
        assert record.deferral_net_demand_mm is not None and record.deferral_net_demand_mm > 0
        assert [i.credited for i in record.deferral_rain_inputs] == [False]


class TestTheDeferralIsQueued:
    def test_behind_every_computation_with_the_chain_day_handed_on(self, task, sent_tasks) -> None:  # noqa: ANN001
        module, _state = task
        module.compute_irrigation_demand()
        module.compute_irrigation_demand(chain_day="2026-07-06")

        name = "app.tasks.watering_deferral_tasks.defer_watering_tasks"
        assert [(m.name, m.kwargs) for m in sent_tasks] == [(name, {}), (name, {"chain_day": "2026-07-06"})]

    def test_a_run_out_of_time_queues_nothing(self, task, sent_tasks, monkeypatch) -> None:  # noqa: ANN001
        module, _state = task
        monkeypatch.setattr(module, "_materialise_for_run", MagicMock(side_effect=SoftTimeLimitExceeded()))

        with pytest.raises(SoftTimeLimitExceeded):
            module.compute_irrigation_demand(chain_day="2026-07-06")
        assert sent_tasks == []
