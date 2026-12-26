"""REQ-037 v1.6 §3.1/§3.3 (F-29) — the multi-day soil-water balance of one planting run's location.

Pure rules, no I/O. The task (``compute_irrigation_demand``) reads the inputs and writes the records; everything
that decides a number lives here:

* :func:`resolve_capacity` — the capacity chain with its tier and, in the fallback, the one reason
  (vessel → soilless → no capacity; vessel and soilless are checked **before** the tiers). The vessel flag is the
  location scope of :mod:`app.domain.engines.demand_kc_engine` (tent and vessel), not a second set.
* :data:`SOIL_TEXTURE_FIELD_CAPACITY` — the confirmed table of usable field capacity per soil texture, each value
  with its source. Fixed in code, not configuration (REQ-037 §3.1, §5).
* :func:`root_depth_cm`, :func:`is_soilless`, :func:`rain_counts` — root depth, soilless exclusion, rain exposure.
* :func:`step_store`, :func:`run_store_balance`, :func:`advance_through_gap`, :func:`start_level` — the daily
  bucket step ``S_end = min(C, max(0, S_start + rain + watering − ETc))``, the threshold ``D ≥ 0.40 × C`` and
  the look-ahead. :func:`run_store_balance` is the **callable step** of acceptance-12: it starts from a given store
  level and takes given rain amounts for the previous day, the current day and the following days, so F-30 can
  run it without forecast rain.
* :func:`rain_input_of`, :func:`fallback_rain_inputs` — which rain amount of a day counts and with which origin;
  in the fallback the completed previous day counts only when measured, and the house rule acts on the sum
  (in :class:`~app.domain.calculators.evapotranspiration_calculator.EvapotranspirationCalculator`).
* :func:`watering_depth_mm`, :func:`watering_credit` — confirmed watering as inflow.

Model and parameters: ``spec/analysis/agrobiology-soil-water-balance-review-3002.md`` (§1.1, §6, §7), confirmed by
the operator on 2026-12-10; the two operator decisions of 2026-12-11 (``height_m`` caps the root depth of a raised
bed; 30 cm without a species value) are in :func:`root_depth_cm`.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from app.common.enums import GrowingMediumKind, IrrigationSystem, SiteType, SoilTexture, SubstrateType
from app.domain.engines.demand_kc_engine import KcLocationScope
from app.domain.engines.measured_rain_engine import DailyWeather
from app.domain.models.irrigation_demand import (
    BALANCE_NOTES,
    BalanceNote,
    BalanceTier,
    FallbackReason,
    RainInput,
    RainOrigin,
)

#: Demand arises once the store is depleted by this share of its capacity (review §7 Nr. 4, "from ranges").
DEMAND_THRESHOLD_FRACTION = 0.40

#: Cap of the root depth in cm (review §7 Nr. 1).
ROOT_DEPTH_CAP_CM = 30.0
#: Root depth in cm of a run whose species carries no ``effective_root_depth_cm`` (operator decision 2026-12-11).
DEFAULT_ROOT_DEPTH_CM = 30.0

#: Location types whose capacity may come from substrate × fill depth (REQ-037 §3.1; REQ-053 GP-FR-113).
RAISED_BED_LOCATION_TYPES: frozenset[str] = frozenset({"raised_bed"})

#: Soilless culture (review §2 Parameter 10, acceptance-11): any one of these keeps a location out of the store.
SOILLESS_IRRIGATION_SYSTEMS: frozenset[IrrigationSystem] = frozenset(
    {IrrigationSystem.HYDRO, IrrigationSystem.NFT, IrrigationSystem.EBB_FLOW, IrrigationSystem.MIST}
)
SOILLESS_GROWING_MEDIA: frozenset[GrowingMediumKind] = frozenset({GrowingMediumKind.MINERAL_SUBSTRATE})
SOILLESS_SUBSTRATE_TYPES: frozenset[SubstrateType] = frozenset(
    {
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
    }
)

#: Site types where rain counts unless a location overrides it (review §7 Nr. 9): open land yes; greenhouse and
#: balcony (under glass, under a roof) no. The default follows the site type only; location types are
#: user-extensible and do not decide it (REQ-037 §3.1, "known limit").
RAIN_EXPOSED_SITE_TYPES: frozenset[SiteType] = frozenset({SiteType.OUTDOOR})

#: Reference of every value of the soil-texture table (REQ-053 E-10: each value carries its source).
_REVIEW_REFERENCE = "agrobiology-soil-water-balance-review-3002 §2 Parameter 3, §7 Nr. 3"

#: Places a stored store level and a demand keep.
_DECIMALS = 3


@dataclass(frozen=True, slots=True)
class FieldCapacityValue:
    """A usable field capacity in mm per dm of root zone, with where it comes from."""

    mm_per_dm: float
    #: ``from_ranges``: within the ranges of three independent sources (operator decision 2026-11-27).
    source: Literal["from_ranges"]
    reference: str


#: Usable field capacity per soil texture (review §7 Nr. 3, confirmed 2026-12-10). ``clay_loam`` (the sources
#: contradict each other) and ``unknown`` have no value and fall through to the next tier. Apart from this table
#: Kamerplanter carries no built-in capacity value.
SOIL_TEXTURE_FIELD_CAPACITY: Mapping[SoilTexture, FieldCapacityValue] = {
    SoilTexture.SAND: FieldCapacityValue(5.0, "from_ranges", _REVIEW_REFERENCE),
    SoilTexture.LOAMY_SAND: FieldCapacityValue(8.0, "from_ranges", _REVIEW_REFERENCE),
    SoilTexture.SANDY_LOAM: FieldCapacityValue(12.0, "from_ranges", _REVIEW_REFERENCE),
    SoilTexture.LOAM: FieldCapacityValue(16.0, "from_ranges", _REVIEW_REFERENCE),
    SoilTexture.SILT_LOAM: FieldCapacityValue(17.0, "from_ranges", _REVIEW_REFERENCE),
    SoilTexture.CLAY: FieldCapacityValue(13.0, "from_ranges", _REVIEW_REFERENCE),
}


# ── Capacity chain ──────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class CapacityResolution:
    """The tier of a location, its capacity C and root depth Zr; in the fallback the one reason and no store."""

    tier: BalanceTier
    fallback_reason: FallbackReason | None = None
    capacity_mm: float | None = None
    root_depth_cm: float | None = None

    @property
    def has_store(self) -> bool:
        return self.tier != "fallback"


def root_depth_cm(species_root_depth_cm: float | None, *, raised_bed_height_m: float | None = None) -> float:
    """``Zr = min(species value or 30, 30 cm)``, for a raised bed also at most its ``height_m``.

    A species value of 0 or below is no value (a root zone of 0 cm holds nothing); it reads as missing.
    """
    depth = (
        float(species_root_depth_cm)
        if species_root_depth_cm is not None and species_root_depth_cm > 0
        else DEFAULT_ROOT_DEPTH_CM
    )
    depth = min(depth, ROOT_DEPTH_CAP_CM)
    if raised_bed_height_m is not None and raised_bed_height_m > 0:
        depth = min(depth, raised_bed_height_m * 100.0)
    return round(depth, _DECIMALS)


def is_soilless(
    *,
    irrigation_system: IrrigationSystem | None,
    growing_medium_kind: GrowingMediumKind | None,
    substrate_type: SubstrateType | None,
) -> bool:
    """Whether the location is soilless culture by the review's list (§2 Parameter 10, acceptance-11).

    ``coco`` is not excluded and counts like ``soil``, ``living_soil`` and ``peat``.
    """
    return (
        irrigation_system in SOILLESS_IRRIGATION_SYSTEMS
        or growing_medium_kind in SOILLESS_GROWING_MEDIA
        or substrate_type in SOILLESS_SUBSTRATE_TYPES
    )


def resolve_capacity(
    *,
    scope: KcLocationScope,
    location_type_key: str,
    height_m: float | None,
    irrigation_system: IrrigationSystem | None,
    growing_medium_kind: GrowingMediumKind | None,
    soil_texture: SoilTexture | None,
    substrate_type: SubstrateType | None,
    substrate_easily_available_water_percent: float | None,
    site_default_mm_per_dm: float | None,
    species_root_depth_cm: float | None,
) -> CapacityResolution:
    """The capacity chain of REQ-037 §3.1 for one location.

    Order: vessel (``scope`` TENT or VESSEL) → soilless → substrate × fill depth (raised bed with ``height_m`` and a
    substrate with ``easily_available_water_percent``) → soil texture (the table) → site default → fallback with the
    reason ``no_capacity``. A tier whose capacity comes out at 0 mm yields no value and falls through.

    Args:
        scope: :func:`~app.domain.engines.demand_kc_engine.location_scope` of the run's location.
        location_type_key: The location's type key.
        height_m: The location's ``height_m``; the fill depth of a raised bed.
        irrigation_system: The location's irrigation system.
        growing_medium_kind: ``soil_profile.growing_medium_kind``.
        soil_texture: ``soil_profile.soil_texture``.
        substrate_type: Type of the substrate ``soil_profile.substrate_key`` resolves to.
        substrate_easily_available_water_percent: That substrate's easily available water (never the total
            water-holding capacity, review §7 Nr. 2).
        site_default_mm_per_dm: ``Site.soil_water_capacity_default_mm_per_dm``.
        species_root_depth_cm: ``effective_root_depth_cm`` of the run's first species.
    """
    if scope in (KcLocationScope.TENT, KcLocationScope.VESSEL):
        return CapacityResolution(tier="fallback", fallback_reason="vessel")
    if is_soilless(
        irrigation_system=irrigation_system, growing_medium_kind=growing_medium_kind, substrate_type=substrate_type
    ):
        return CapacityResolution(tier="fallback", fallback_reason="soilless")

    raised_bed = location_type_key in RAISED_BED_LOCATION_TYPES
    depth_cm = root_depth_cm(species_root_depth_cm, raised_bed_height_m=height_m if raised_bed else None)

    if raised_bed and height_m is not None and substrate_easily_available_water_percent is not None:
        capacity = substrate_easily_available_water_percent / 100.0 * depth_cm * 10.0
        if capacity > 0:
            return CapacityResolution("substrate_volume", None, round(capacity, _DECIMALS), depth_cm)

    table_value = SOIL_TEXTURE_FIELD_CAPACITY.get(soil_texture) if soil_texture is not None else None
    if table_value is not None:
        return CapacityResolution(
            "soil_texture", None, round(table_value.mm_per_dm * depth_cm / 10.0, _DECIMALS), depth_cm
        )

    if site_default_mm_per_dm is not None and site_default_mm_per_dm > 0:
        return CapacityResolution(
            "site_default", None, round(site_default_mm_per_dm * depth_cm / 10.0, _DECIMALS), depth_cm
        )

    return CapacityResolution(tier="fallback", fallback_reason="no_capacity")


# ── Rain exposure and rain per day ──────────────────────────────────────────────


def rain_counts(site_type: SiteType, override: bool | None) -> bool:
    """Whether rain counts at a location: the location's override, else the default of the site type."""
    if override is not None:
        return override
    return site_type in RAIN_EXPOSED_SITE_TYPES


def rain_input_of(daily: DailyWeather | None, *, day: date, exposed: bool) -> RainInput | None:
    """The rain amount the per-day choice of F-28 made for *day*, with its origin; ``None`` without a value.

    ``measured`` when the chosen rain is an observed record's, ``forecast`` otherwise. *daily* is the result of
    :func:`~app.domain.engines.measured_rain_engine.select_daily_weather` for *day*; its 6-hour and completed-day
    rules decide which amount it carries.
    """
    if daily is None or daily.weather.precipitation_mm is None:
        return None
    origin: RainOrigin = "measured" if daily.precipitation_data_kind == "observed" else "forecast"
    return RainInput(
        day=day, amount_mm=max(0.0, float(daily.weather.precipitation_mm)), origin=origin, credited=exposed
    )


def gap_rain_input(day: date, *, exposed: bool) -> RainInput:
    """A day without any rain value: 0 mm, origin ``gap``."""
    return RainInput(day=day, amount_mm=0.0, origin="gap", credited=exposed)


def measured_rain_input(amount_mm: float | None, *, day: date, exposed: bool) -> RainInput:
    """The rain of *day* for the computation without a forecast (F-30): the measured amount, else a 0 mm gap."""
    if amount_mm is None:
        return gap_rain_input(day, exposed=exposed)
    return RainInput(day=day, amount_mm=max(0.0, float(amount_mm)), origin="measured", credited=exposed)


def credited_rain_mm(inputs: Iterable[RainInput]) -> float:
    """The sum of the amounts that count at the location (``credited``); uncut."""
    return sum(item.amount_mm for item in inputs if item.credited)


def fallback_rain_inputs(
    *, previous_day: RainInput | None, current_day: RainInput | None, exposed: bool, today: date
) -> list[RainInput]:
    """The rain inputs of a fallback record (REQ-037 §3.1 "Rückfall").

    The completed previous day counts only when it is **measured** — a forecast for it never counts, and then the
    record carries no entry for it. The current day takes what the F-28 choice gave (a measurement at most 6 hours
    old, else the forecast); a current day without any value is 0 mm with the origin ``gap``. The house rule acts on
    the sum of the credited amounts, in the calculator.
    """
    inputs: list[RainInput] = []
    if previous_day is not None and previous_day.origin == "measured":
        inputs.append(previous_day.model_copy(update={"credited": exposed}))
    inputs.append(
        current_day.model_copy(update={"credited": exposed})
        if current_day is not None
        else gap_rain_input(today, exposed=exposed)
    )
    return inputs


# ── Watering as inflow ──────────────────────────────────────────────────────────

#: Care-event units that are a volume of water, as litres per unit.
_LITRES_PER_UNIT: Mapping[str, float] = {"l": 1.0, "ml": 0.001}
#: Care-event units that are already a depth (1 l/m² = 1 mm).
_DEPTH_UNITS: frozenset[str] = frozenset({"l_per_m2"})


def watering_depth_mm(
    *,
    quantity: float | None,
    unit: str | None,
    quantity_total: float | None,
    quantity_total_unit: str | None,
    area_m2: float,
) -> float | None:
    """The depth in mm one watering confirmation applied, before the zone's efficiency; ``None`` = no usable amount.

    ``quantity`` by its ``unit`` first: an area dose (``l_per_m2``) is the depth itself (1 l/m² = 1 mm), so neither
    the ``quantity_total`` the care log derived from it nor today's area of the location enters; litres and
    millilitres go over the location's area. ``quantity_total`` in litres is only the fallback for a confirmation
    whose own quantity is no amount of water. A confirmation with neither counts like one without a quantity
    (``None``).
    """
    if quantity is not None and unit is not None and math.isfinite(quantity):
        if unit in _DEPTH_UNITS:
            return max(0.0, quantity)
        if unit in _LITRES_PER_UNIT:
            return max(0.0, quantity * _LITRES_PER_UNIT[unit] / area_m2)
    if (
        quantity_total is not None
        and quantity_total_unit is not None
        and quantity_total_unit in _LITRES_PER_UNIT
        and math.isfinite(quantity_total)
    ):
        return max(0.0, quantity_total * _LITRES_PER_UNIT[quantity_total_unit] / area_m2)
    return None


@dataclass(frozen=True, slots=True)
class WateringCredit:
    """What confirmed watering adds to one balance day."""

    #: Sum of the credits with a quantity after the efficiency; ``None`` when no confirmation carried one.
    credit_mm: float | None = None
    #: A confirmation without a usable quantity was among them: the store is full at the end of the day.
    fills_store: bool = False
    notes: tuple[BalanceNote, ...] = ()


def watering_credit(depths_mm: Sequence[float | None], *, efficiency: float | None) -> WateringCredit:
    """Combine the day's confirmations (:func:`watering_depth_mm` each) into one credit.

    With a quantity: depth × the zone's ``application_efficiency``; without an efficiency (or without a zone) the
    depth counts uncut and the day carries ``efficiency_unknown``. Without a quantity: the store is full at the end
    of the day (``filled_without_volume``; operator decision 2026-11-27, which departs from review §7 Nr. 7).
    """
    if not depths_mm:
        return WateringCredit()
    with_amount = [depth for depth in depths_mm if depth is not None]
    noted: set[BalanceNote] = set()
    credit: float | None = None
    if with_amount:
        factor = efficiency if efficiency is not None and efficiency > 0 else 1.0
        if efficiency is None or efficiency <= 0:
            noted.add("efficiency_unknown")
        credit = round(sum(with_amount) * factor, _DECIMALS)
    fills = len(with_amount) < len(depths_mm)
    if fills:
        noted.add("filled_without_volume")
    return WateringCredit(
        credit_mm=credit, fills_store=fills, notes=tuple(note for note in BALANCE_NOTES if note in noted)
    )


# ── The store ──────────────────────────────────────────────────────────────────


def demand_threshold_mm(capacity_mm: float) -> float:
    """The depletion at which demand arises: ``0.40 × C``."""
    return round(DEMAND_THRESHOLD_FRACTION * capacity_mm, 9)


def start_level(capacity_mm: float) -> float:
    """The level of a store without any earlier record: exactly at the threshold, ``C − 0.40 × C`` (review §7 Nr. 6)."""
    return round(capacity_mm - demand_threshold_mm(capacity_mm), _DECIMALS)


def demand_of(depletion_mm: float, capacity_mm: float) -> float:
    """The net demand of a depletion: the depletion itself once it reaches the threshold, else 0."""
    depletion = round(depletion_mm, 9)
    return round(depletion, _DECIMALS) if depletion >= demand_threshold_mm(capacity_mm) else 0.0


@dataclass(frozen=True, slots=True)
class StoreDay:
    """The inputs of one balance day: ETc, the rain that counts there (uncut) and confirmed watering."""

    day: date
    etc_mm: float
    rain_mm: float = 0.0
    watering_mm: float = 0.0
    fills_store: bool = False


@dataclass(frozen=True, slots=True)
class StoreStep:
    """One balance day of the store."""

    day: date
    store_start_mm: float
    store_end_mm: float
    depletion_mm: float
    net_demand_mm: float

    @property
    def has_demand(self) -> bool:
        return self.net_demand_mm > 0


def step_store(store_start_mm: float, capacity_mm: float, day: StoreDay) -> StoreStep:
    """``S_end = min(C, max(0, S_start + rain + watering − ETc))``; full when a watering without quantity fell.

    What goes beyond C is overflow and is lost the same day. The start is clipped to C (a capacity that shrank).
    """
    start = min(max(0.0, store_start_mm), capacity_mm)
    if day.fills_store:
        end = capacity_mm
    else:
        end = min(capacity_mm, max(0.0, start + day.rain_mm + day.watering_mm - day.etc_mm))
    end = round(end, _DECIMALS)
    depletion = round(capacity_mm - end, _DECIMALS)
    return StoreStep(
        day=day.day,
        store_start_mm=round(start, _DECIMALS),
        store_end_mm=end,
        depletion_mm=depletion,
        net_demand_mm=demand_of(capacity_mm - end, capacity_mm),
    )


@dataclass(frozen=True, slots=True)
class StoreBalance:
    """The steps of a run of balance days and the first day with demand."""

    steps: tuple[StoreStep, ...] = field(default_factory=tuple)
    first_demand_date: date | None = None


def run_store_balance(
    *,
    store_start_mm: float,
    capacity_mm: float,
    days: Sequence[StoreDay],
    first_demand_from: date | None = None,
) -> StoreBalance:
    """Run the store over *days* in order, each day starting from the previous day's end (acceptance-12).

    The callable step: the task passes the previous day (when it recomputes it), the current day and the
    following days with the rain it chose; another caller passes its own rain amounts — F-30 passes none from the
    forecast. ``first_demand_date`` is the first day on or after *first_demand_from* (default: the first day) whose
    depletion reaches the threshold, ``None`` when no day in *days* does.
    """
    level = store_start_mm
    steps: list[StoreStep] = []
    for day in days:
        step = step_store(level, capacity_mm, day)
        steps.append(step)
        level = step.store_end_mm
    since = first_demand_from if first_demand_from is not None else (days[0].day if days else None)
    first = next((step.day for step in steps if step.has_demand and since is not None and step.day >= since), None)
    return StoreBalance(steps=tuple(steps), first_demand_date=first)


def advance_through_gap(*, store_end_mm: float, capacity_mm: float, etc_mm: float, missing_days: int) -> float:
    """The level after *missing_days* days without a record, each with rain 0 and the ETc of the last record.

    Closed form of stepping each day (``max(0, S − n × ETc)``), so a long gap costs nothing; the level runs out at 0
    by itself, and no length limit is set (REQ-037 §3.1). The start is clipped to *capacity_mm*.
    """
    level = min(max(0.0, store_end_mm), capacity_mm)
    if missing_days <= 0 or etc_mm <= 0:
        return round(level, _DECIMALS)
    return round(max(0.0, level - missing_days * etc_mm), _DECIMALS)
