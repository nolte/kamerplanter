"""F-29 — the soil-water balance engine (REQ-037 v1.6 §3.1, §3.3).

Pure functions, no I/O. Every case named in the hooks of ``project/features/soil-water-balance.md`` carries the
hook's numbers; the rain choice of F-28 is reached through :func:`select_daily_weather` itself, not a copy of it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.common.enums import GrowingMediumKind, IrrigationSystem, SiteType, SoilTexture, SubstrateType
from app.domain.calculators.evapotranspiration_calculator import EvapotranspirationCalculator
from app.domain.engines.demand_kc_engine import KcLocationScope
from app.domain.engines.measured_rain_engine import select_daily_weather
from app.domain.engines.soil_water_balance_engine import (
    SOIL_TEXTURE_FIELD_CAPACITY,
    SOILLESS_SUBSTRATE_TYPES,
    StoreDay,
    advance_through_gap,
    credited_rain_mm,
    demand_of,
    demand_threshold_mm,
    fallback_rain_inputs,
    rain_counts,
    rain_input_of,
    resolve_capacity,
    root_depth_cm,
    run_store_balance,
    start_level,
    step_store,
    watering_credit,
    watering_depth_mm,
)
from app.domain.models.irrigation_demand import RainInput
from app.domain.models.weather import WeatherForecast

DAY = date(2026, 7, 6)
NOW = datetime(2026, 7, 6, 12, 0, tzinfo=UTC)


def _capacity(**overrides):  # noqa: ANN202
    inputs = {
        "scope": KcLocationScope.OPEN,
        "location_type_key": "bed",
        "height_m": None,
        "irrigation_system": None,
        "growing_medium_kind": None,
        "soil_texture": None,
        "substrate_type": None,
        "substrate_easily_available_water_percent": None,
        "site_default_mm_per_dm": None,
        "species_root_depth_cm": None,
    }
    return resolve_capacity(**(inputs | overrides))


def _days(*etc: float, rain: tuple[float, ...] = ()) -> list[StoreDay]:
    rains = list(rain) + [0.0] * (len(etc) - len(rain))
    pairs = enumerate(zip(etc, rains, strict=True))
    return [StoreDay(day=DAY + timedelta(days=i), etc_mm=e, rain_mm=r) for i, (e, r) in pairs]


# ── acceptance-2: fill, overflow, depletion ──────────────────────────────────────


class TestMultiDaySeries:
    """C = 48 mm (loam 16 mm/dm × 3 dm); start 28.8 mm (C − 0.40·C)."""

    C = 48.0

    def test_rain_beyond_the_capacity_overflows_and_does_not_lower_later_demand(self) -> None:
        heavy = run_store_balance(store_start_mm=28.8, capacity_mm=self.C, days=_days(4, 4, 4, 4, 4, 4, rain=(30,)))
        flood = run_store_balance(store_start_mm=28.8, capacity_mm=self.C, days=_days(4, 4, 4, 4, 4, 4, rain=(100,)))
        # 28.8 + 30 − 4 = 54.8 → capped at 48; the 70 mm more of the flood are lost the same day.
        assert [s.store_end_mm for s in heavy.steps] == [48.0, 44.0, 40.0, 36.0, 32.0, 28.0]
        assert [s.store_end_mm for s in flood.steps] == [s.store_end_mm for s in heavy.steps]
        assert [s.net_demand_mm for s in flood.steps] == [0.0, 0.0, 0.0, 0.0, 0.0, 20.0]

    def test_rain_below_the_capacity_lowers_the_demand_until_etc_has_used_it(self) -> None:
        dry = run_store_balance(store_start_mm=28.8, capacity_mm=self.C, days=_days(4, 4, 4))
        wet = run_store_balance(store_start_mm=28.8, capacity_mm=self.C, days=_days(4, 4, 4, rain=(10,)))
        assert [s.store_end_mm for s in dry.steps] == [24.8, 20.8, 16.8]
        assert [s.net_demand_mm for s in dry.steps] == [23.2, 27.2, 31.2]
        # 10 mm push the depletion below 19.2 mm for two days; on day three ETc has used them up.
        assert [s.store_end_mm for s in wet.steps] == [34.8, 30.8, 26.8]
        assert [s.net_demand_mm for s in wet.steps] == [0.0, 0.0, 21.2]

    def test_the_store_runs_out_at_zero(self) -> None:
        balance = run_store_balance(store_start_mm=6.0, capacity_mm=self.C, days=_days(4, 4, 4))
        assert [s.store_end_mm for s in balance.steps] == [2.0, 0.0, 0.0]
        assert balance.steps[-1].net_demand_mm == 48.0

    def test_each_day_starts_from_the_previous_end(self) -> None:
        balance = run_store_balance(store_start_mm=28.8, capacity_mm=self.C, days=_days(4, 4))
        assert balance.steps[1].store_start_mm == balance.steps[0].store_end_mm == 24.8


# ── acceptance-9: the threshold 0.40 × C ─────────────────────────────────────────


class TestThreshold:
    """C = 50 mm, threshold 20 mm. The store starts full; one day's ETc sets the depletion."""

    @pytest.mark.parametrize(
        ("etc", "demand"),
        [(20.0, 20.0), (19.99, 0.0), (20.01, 20.01)],
        ids=["at", "just-below", "just-above"],
    )
    def test_demand_arises_from_a_depletion_of_forty_percent(self, etc: float, demand: float) -> None:
        step = step_store(50.0, 50.0, StoreDay(day=DAY, etc_mm=etc))
        assert step.depletion_mm == pytest.approx(etc)
        assert step.net_demand_mm == demand

    def test_the_threshold_and_the_start_level(self) -> None:
        assert demand_threshold_mm(50.0) == 20.0
        assert start_level(50.0) == 30.0
        # 0.4 × 22.5 is 9.000000000000002 in floats; the threshold is rounded, so a depletion of 9 reaches it.
        assert demand_of(9.0, 22.5) == 9.0


# ── acceptance-4: the capacity chain ─────────────────────────────────────────────


class TestCapacityChain:
    def test_a_raised_bed_takes_substrate_times_fill_depth(self) -> None:
        # EAW 20 % × Zr 30 cm (species none → 30, height 0.4 m does not cut) = 60 mm.
        resolution = _capacity(
            location_type_key="raised_bed", height_m=0.4, substrate_easily_available_water_percent=20
        )
        assert (resolution.tier, resolution.capacity_mm, resolution.root_depth_cm) == ("substrate_volume", 60.0, 30.0)

    def test_a_shallow_raised_bed_cuts_the_root_depth(self) -> None:
        resolution = _capacity(
            location_type_key="raised_bed", height_m=0.2, substrate_easily_available_water_percent=20
        )
        assert (resolution.capacity_mm, resolution.root_depth_cm) == (40.0, 20.0)

    def test_substrate_times_volume_is_for_raised_beds_only(self) -> None:
        # A bed with the same substrate and a height falls to the next tier (REQ-053 GP-FR-113 restricted).
        resolution = _capacity(height_m=0.4, substrate_easily_available_water_percent=20, soil_texture=SoilTexture.LOAM)
        assert resolution.tier == "soil_texture"

    @pytest.mark.parametrize(
        ("texture", "per_dm", "capacity"),
        [
            (SoilTexture.SAND, 5.0, 15.0),
            (SoilTexture.LOAMY_SAND, 8.0, 24.0),
            (SoilTexture.SANDY_LOAM, 12.0, 36.0),
            (SoilTexture.LOAM, 16.0, 48.0),
            (SoilTexture.SILT_LOAM, 17.0, 51.0),
            (SoilTexture.CLAY, 13.0, 39.0),
        ],
    )
    def test_each_texture_of_the_confirmed_table(self, texture: SoilTexture, per_dm: float, capacity: float) -> None:
        assert SOIL_TEXTURE_FIELD_CAPACITY[texture].mm_per_dm == per_dm
        resolution = _capacity(soil_texture=texture)
        assert (resolution.tier, resolution.capacity_mm, resolution.root_depth_cm) == ("soil_texture", capacity, 30.0)

    def test_the_table_holds_exactly_the_six_confirmed_textures(self) -> None:
        assert set(SOIL_TEXTURE_FIELD_CAPACITY) == {
            SoilTexture.SAND,
            SoilTexture.LOAMY_SAND,
            SoilTexture.SANDY_LOAM,
            SoilTexture.LOAM,
            SoilTexture.SILT_LOAM,
            SoilTexture.CLAY,
        }

    def test_each_table_value_carries_its_source(self) -> None:
        for value in SOIL_TEXTURE_FIELD_CAPACITY.values():
            assert value.source == "from_ranges"
            assert "review-3002" in value.reference

    @pytest.mark.parametrize("texture", [SoilTexture.CLAY_LOAM, SoilTexture.UNKNOWN])
    def test_clay_loam_and_unknown_fall_through_to_the_site_default(self, texture: SoilTexture) -> None:
        resolution = _capacity(soil_texture=texture, site_default_mm_per_dm=10.0)
        assert (resolution.tier, resolution.capacity_mm) == ("site_default", 30.0)

    @pytest.mark.parametrize("texture", [SoilTexture.CLAY_LOAM, SoilTexture.UNKNOWN])
    def test_clay_loam_and_unknown_without_a_default_fall_back(self, texture: SoilTexture) -> None:
        resolution = _capacity(soil_texture=texture)
        assert (resolution.tier, resolution.fallback_reason, resolution.capacity_mm) == (
            "fallback",
            "no_capacity",
            None,
        )

    def test_the_site_default_has_no_preset(self) -> None:
        assert _capacity().fallback_reason == "no_capacity"

    def test_the_species_root_depth_shortens_the_root_zone(self) -> None:
        resolution = _capacity(soil_texture=SoilTexture.LOAM, species_root_depth_cm=20)
        assert (resolution.capacity_mm, resolution.root_depth_cm) == (32.0, 20.0)

    def test_a_deep_root_is_capped_at_thirty_centimetres(self) -> None:
        assert root_depth_cm(120) == 30.0
        assert root_depth_cm(None) == 30.0
        assert root_depth_cm(0) == 30.0  # no root zone of 0 cm: no value

    @pytest.mark.parametrize("scope", [KcLocationScope.VESSEL, KcLocationScope.TENT])
    def test_vessels_and_tents_fall_back_although_substrate_and_volume_are_known(self, scope: KcLocationScope) -> None:
        resolution = _capacity(
            scope=scope,
            location_type_key="planter",
            height_m=0.4,
            substrate_easily_available_water_percent=20,
            soil_texture=SoilTexture.LOAM,
            site_default_mm_per_dm=10.0,
        )
        assert (resolution.tier, resolution.fallback_reason, resolution.capacity_mm) == ("fallback", "vessel", None)

    def test_exactly_one_reason_vessel_before_soilless(self) -> None:
        resolution = _capacity(scope=KcLocationScope.VESSEL, irrigation_system=IrrigationSystem.HYDRO)
        assert resolution.fallback_reason == "vessel"

    def test_exactly_one_reason_soilless_before_no_capacity(self) -> None:
        assert _capacity(irrigation_system=IrrigationSystem.HYDRO).fallback_reason == "soilless"


# ── acceptance-11: soilless culture ──────────────────────────────────────────────


class TestSoilless:
    @pytest.mark.parametrize(
        "system", [IrrigationSystem.HYDRO, IrrigationSystem.NFT, IrrigationSystem.EBB_FLOW, IrrigationSystem.MIST]
    )
    def test_each_soilless_irrigation_system(self, system: IrrigationSystem) -> None:
        resolution = _capacity(irrigation_system=system, soil_texture=SoilTexture.LOAM)
        assert (resolution.tier, resolution.fallback_reason) == ("fallback", "soilless")

    def test_the_mineral_substrate_growing_medium(self) -> None:
        resolution = _capacity(growing_medium_kind=GrowingMediumKind.MINERAL_SUBSTRATE, soil_texture=SoilTexture.LOAM)
        assert resolution.fallback_reason == "soilless"

    def test_the_excluded_substrates_are_the_reviews_list(self) -> None:
        assert {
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
        } == SOILLESS_SUBSTRATE_TYPES

    @pytest.mark.parametrize("substrate", sorted(SOILLESS_SUBSTRATE_TYPES))
    def test_each_excluded_substrate(self, substrate: SubstrateType) -> None:
        resolution = _capacity(
            location_type_key="raised_bed",
            height_m=0.4,
            substrate_type=substrate,
            substrate_easily_available_water_percent=20,
        )
        assert resolution.fallback_reason == "soilless"

    @pytest.mark.parametrize(
        "substrate", [SubstrateType.COCO, SubstrateType.SOIL, SubstrateType.LIVING_SOIL, SubstrateType.PEAT]
    )
    def test_coco_counts_like_soil(self, substrate: SubstrateType) -> None:
        resolution = _capacity(
            location_type_key="raised_bed",
            height_m=0.4,
            substrate_type=substrate,
            substrate_easily_available_water_percent=20,
        )
        assert (resolution.tier, resolution.capacity_mm) == ("substrate_volume", 60.0)


# ── acceptance-10: rain exposure ─────────────────────────────────────────────────


class TestRainExposure:
    @pytest.mark.parametrize(
        ("site_type", "counts"),
        [(SiteType.OUTDOOR, True), (SiteType.GREENHOUSE, False), (SiteType.BALCONY, False)],
    )
    def test_the_default_follows_the_site_type(self, site_type: SiteType, counts: bool) -> None:
        assert rain_counts(site_type, None) is counts

    @pytest.mark.parametrize("site_type", [SiteType.OUTDOOR, SiteType.GREENHOUSE, SiteType.BALCONY])
    @pytest.mark.parametrize("override", [True, False])
    def test_the_location_override_wins(self, site_type: SiteType, override: bool) -> None:
        assert rain_counts(site_type, override) is override

    def test_an_uncredited_amount_stays_on_the_record_but_does_not_count(self) -> None:
        inputs = [RainInput(day=DAY, amount_mm=12.0, origin="measured", credited=False)]
        assert credited_rain_mm(inputs) == 0.0
        assert inputs[0].amount_mm == 12.0


# ── acceptance-3 / -4: rain per day through F-28's choice ────────────────────────


def _forecast(day: date, rain: float) -> WeatherForecast:
    return WeatherForecast(
        site_key="s",
        tenant_key="t",
        forecast_date=day,
        temp_min_c=12.0,
        temp_max_c=24.0,
        precipitation_mm=rain,
        source="open-meteo",
        fetched_at=NOW - timedelta(hours=2),
    )


def _observed(day: date, rain: float, read_at: datetime) -> WeatherForecast:
    return WeatherForecast(
        site_key="s",
        tenant_key="t",
        forecast_date=day,
        precipitation_mm=rain,
        precipitation_read_at=read_at,
        source="ha_weather",
        fetched_at=read_at,
        data_kind="observed",
    )


def _rain(records: list[WeatherForecast], day: date, *, exposed: bool = True) -> RainInput | None:
    daily = select_daily_weather(records, day=day, current_day=DAY, now=NOW, source_priority=None)
    return rain_input_of(daily, day=day, exposed=exposed)


class TestRainOfADay:
    def test_current_day_a_fresh_measurement_counts(self) -> None:
        rain = _rain([_forecast(DAY, 10.0), _observed(DAY, 4.0, NOW - timedelta(hours=6))], DAY)
        assert rain == RainInput(day=DAY, amount_mm=4.0, origin="measured", credited=True)

    def test_current_day_a_stale_measurement_gives_way_to_the_forecast(self) -> None:
        rain = _rain([_forecast(DAY, 10.0), _observed(DAY, 4.0, NOW - timedelta(hours=7))], DAY)
        assert rain == RainInput(day=DAY, amount_mm=10.0, origin="forecast", credited=True)

    def test_a_completed_day_uses_its_last_measurement_whatever_its_age(self) -> None:
        yesterday = DAY - timedelta(days=1)
        rain = _rain([_forecast(yesterday, 10.0), _observed(yesterday, 7.5, NOW - timedelta(hours=30))], yesterday)
        assert rain == RainInput(day=yesterday, amount_mm=7.5, origin="measured", credited=True)

    def test_forecast_only(self) -> None:
        assert _rain([_forecast(DAY, 3.0)], DAY) == RainInput(day=DAY, amount_mm=3.0, origin="forecast", credited=True)

    def test_no_record_no_value(self) -> None:
        assert _rain([], DAY) is None


class TestFallbackRain:
    """The fallback sums the measured previous day and the current day; the house rule acts on the sum."""

    YESTERDAY = DAY - timedelta(days=1)
    calculator = EvapotranspirationCalculator()

    def _effective(self, inputs: list[RainInput]) -> float:
        return self.calculator.calculate_water_balance(
            et0_mm=4.0, crop_coefficient_kc=1.0, precipitation_mm=credited_rain_mm(inputs)
        ).effective_precipitation_mm

    def _inputs(self, records: list[WeatherForecast], *, exposed: bool = True) -> list[RainInput]:
        return fallback_rain_inputs(
            previous_day=_rain(records, self.YESTERDAY, exposed=exposed),
            current_day=_rain(records, DAY, exposed=exposed),
            exposed=exposed,
            today=DAY,
        )

    def test_three_plus_three_count_as_four_point_eight(self) -> None:
        inputs = self._inputs([_observed(self.YESTERDAY, 3.0, NOW - timedelta(hours=14)), _observed(DAY, 3.0, NOW)])
        assert [(i.day, i.amount_mm, i.origin, i.credited) for i in inputs] == [
            (self.YESTERDAY, 3.0, "measured", True),
            (DAY, 3.0, "measured", True),
        ]
        assert self._effective(inputs) == 4.8

    def test_rain_only_yesterday_covers_todays_demand(self) -> None:
        inputs = self._inputs([_observed(self.YESTERDAY, 10.0, NOW - timedelta(hours=14)), _forecast(DAY, 0.0)])
        balance = self.calculator.calculate_water_balance(
            et0_mm=4.0, crop_coefficient_kc=1.0, precipitation_mm=credited_rain_mm(inputs)
        )
        # 10 mm > 5 mm → 8 mm effective against ETc 4 mm: net −4, capped 0 — no watering today.
        assert (balance.effective_precipitation_mm, balance.net_demand_mm_capped) == (8.0, 0.0)
        assert balance.recommended_volume_liters == 0.0

    def test_a_fresh_zero_beside_a_ten_millimetre_forecast_counts_zero(self) -> None:
        inputs = self._inputs([_forecast(DAY, 10.0), _observed(DAY, 0.0, NOW - timedelta(hours=1))])
        assert [(i.amount_mm, i.origin) for i in inputs] == [(0.0, "measured")]
        assert self._effective(inputs) == 0.0

    def test_yesterday_measured_and_today_stale_takes_todays_forecast(self) -> None:
        inputs = self._inputs(
            [
                _observed(self.YESTERDAY, 2.0, NOW - timedelta(hours=14)),
                _forecast(DAY, 1.0),
                _observed(DAY, 9.0, NOW - timedelta(hours=7)),
            ]
        )
        assert [(i.amount_mm, i.origin) for i in inputs] == [(2.0, "measured"), (1.0, "forecast")]
        assert self._effective(inputs) == 3.0

    def test_no_measurement_at_all_counts_todays_forecast_only(self) -> None:
        inputs = self._inputs([_forecast(self.YESTERDAY, 20.0), _forecast(DAY, 2.0)])
        # A forecast for yesterday never counts, and the record carries no entry for yesterday.
        assert [(i.day, i.amount_mm, i.origin) for i in inputs] == [(DAY, 2.0, "forecast")]
        assert self._effective(inputs) == 2.0

    def test_under_glass_both_amounts_stay_but_none_is_credited(self) -> None:
        inputs = self._inputs(
            [_observed(self.YESTERDAY, 3.0, NOW - timedelta(hours=14)), _forecast(DAY, 3.0)], exposed=False
        )
        assert [(i.amount_mm, i.credited) for i in inputs] == [(3.0, False), (3.0, False)]
        assert self._effective(inputs) == 0.0

    def test_no_value_today_is_a_gap_of_zero(self) -> None:
        assert self._inputs([]) == [RainInput(day=DAY, amount_mm=0.0, origin="gap", credited=True)]


# ── acceptance-6: watering as inflow ─────────────────────────────────────────────


class TestWatering:
    @pytest.mark.parametrize(
        ("quantity", "unit", "total", "total_unit", "area", "depth"),
        [
            (5.0, "l_per_m2", None, None, 2.0, 5.0),  # 1 l/m² = 1 mm
            # Review L5: an area dose is the depth itself — not the total the care log derived from it (over the
            # area at write time, 3 m²) divided by today's area.
            (5.0, "l_per_m2", 15.0, "l", 2.0, 5.0),
            (None, None, 20.0, "l", 2.0, 10.0),  # quantity_total only as the fallback
            (3.0, "kg", 20.0, "l", 2.0, 10.0),  # a quantity that is no water: the total in litres
            (10.0, "l", None, None, 2.0, 5.0),
            (2000.0, "ml", None, None, 1.0, 2.0),
            (3.0, "kg", None, None, 1.0, None),  # no amount of water: like no quantity
            (None, None, None, None, 1.0, None),
        ],
    )
    def test_the_depth_of_one_confirmation(self, quantity, unit, total, total_unit, area, depth) -> None:  # noqa: ANN001
        assert (
            watering_depth_mm(
                quantity=quantity, unit=unit, quantity_total=total, quantity_total_unit=total_unit, area_m2=area
            )
            == depth
        )

    def test_a_watering_with_a_quantity_fills_by_that_quantity_after_the_efficiency(self) -> None:
        credit = watering_credit([10.0], efficiency=0.9)
        assert (credit.credit_mm, credit.fills_store, credit.notes) == (9.0, False, ())
        step = step_store(20.0, 48.0, StoreDay(day=DAY, etc_mm=4.0, watering_mm=credit.credit_mm or 0.0))
        assert step.store_end_mm == 25.0

    def test_without_a_zone_efficiency_the_depth_counts_uncut_and_is_noted(self) -> None:
        credit = watering_credit([10.0], efficiency=None)
        assert (credit.credit_mm, credit.notes) == (10.0, ("efficiency_unknown",))

    def test_a_watering_without_a_quantity_fills_the_store(self) -> None:
        credit = watering_credit([None], efficiency=0.9)
        assert (credit.credit_mm, credit.fills_store, credit.notes) == (None, True, ("filled_without_volume",))
        step = step_store(5.0, 48.0, StoreDay(day=DAY, etc_mm=4.0, fills_store=credit.fills_store))
        assert (step.store_end_mm, step.net_demand_mm) == (48.0, 0.0)

    def test_both_kinds_on_one_day(self) -> None:
        credit = watering_credit([10.0, None], efficiency=None)
        assert (credit.credit_mm, credit.fills_store) == (10.0, True)
        assert credit.notes == ("efficiency_unknown", "filled_without_volume")

    def test_no_confirmation_no_credit(self) -> None:
        credit = watering_credit([], efficiency=0.9)
        assert (credit.credit_mm, credit.fills_store, credit.notes) == (None, False, ())


# ── acceptance-12: the callable step and the gap ─────────────────────────────────


class TestCallableStep:
    """The step from a given start level with given rain for yesterday, today and the following days."""

    C = 48.0

    def test_given_start_and_rain_for_yesterday_today_and_three_following_days(self) -> None:
        days = [
            StoreDay(day=DAY - timedelta(days=1), etc_mm=4.0, rain_mm=6.0),  # yesterday
            StoreDay(day=DAY, etc_mm=4.0),  # today
            StoreDay(day=DAY + timedelta(days=1), etc_mm=5.0),
            StoreDay(day=DAY + timedelta(days=2), etc_mm=5.0, rain_mm=2.0),
            StoreDay(day=DAY + timedelta(days=3), etc_mm=5.0),
        ]
        balance = run_store_balance(store_start_mm=30.0, capacity_mm=self.C, days=days, first_demand_from=DAY)
        assert [s.store_end_mm for s in balance.steps] == [32.0, 28.0, 23.0, 20.0, 15.0]
        assert [s.net_demand_mm for s in balance.steps] == [0.0, 20.0, 25.0, 28.0, 33.0]
        assert balance.first_demand_date == DAY

    def test_the_first_day_with_demand_lies_in_the_horizon(self) -> None:
        balance = run_store_balance(store_start_mm=48.0, capacity_mm=self.C, days=_days(4, 6, 6, 6))
        # Depletion 4, 10, 16, 22 → threshold 19.2 reached on the fourth day.
        assert balance.first_demand_date == DAY + timedelta(days=3)

    def test_no_day_with_demand_in_the_horizon(self) -> None:
        balance = run_store_balance(store_start_mm=48.0, capacity_mm=self.C, days=_days(2, 2, 2, 2))
        assert balance.first_demand_date is None

    def test_a_demand_yesterday_is_not_the_first_day_from_today(self) -> None:
        days = [StoreDay(day=DAY - timedelta(days=1), etc_mm=30.0), StoreDay(day=DAY, etc_mm=0.0, rain_mm=48.0)]
        balance = run_store_balance(store_start_mm=48.0, capacity_mm=self.C, days=days, first_demand_from=DAY)
        assert balance.steps[0].has_demand
        assert balance.first_demand_date is None

    def test_a_gap_steps_each_missing_day_with_no_rain_and_the_last_etc(self) -> None:
        assert advance_through_gap(store_end_mm=30.0, capacity_mm=self.C, etc_mm=4.0, missing_days=3) == 18.0
        assert advance_through_gap(store_end_mm=30.0, capacity_mm=self.C, etc_mm=4.0, missing_days=400) == 0.0
        assert advance_through_gap(store_end_mm=30.0, capacity_mm=self.C, etc_mm=4.0, missing_days=0) == 30.0

    def test_a_shrunken_capacity_clips_the_level(self) -> None:
        step = step_store(48.0, 30.0, StoreDay(day=DAY, etc_mm=0.0))
        assert (step.store_start_mm, step.store_end_mm) == (30.0, 30.0)
