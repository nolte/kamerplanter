"""REQ-037 §3.3 — Celery task that materialises the irrigation demand (soil-water balance since v1.6, F-29).

Queued by ``fetch_weather_forecasts`` after every successful weather fetch
(#2934), by the morning chain (F-30, :mod:`app.tasks.morning_chain`) and, as a safety net, by its daily beat at
06:40 UTC; every run queues the deferral of the watering reminders behind it. For every **weather-relevant**
site (outdoor, greenhouse, balcony) with GPS it takes the weather of the site's local day (F-28: rain from a fresh
measurement beside the forecast, temperature/humidity/wind from the forecast of the
highest-priority active source — :func:`select_daily_weather`), computes the
FAO-56 reference evapotranspiration ET₀ (Penman-Monteith when humidity+wind are
present, Hargreaves otherwise) and, for each active planting run at the site,
resolves the crop coefficient Kc (phase → species → plant type at the season stage of the
run's phase → category → global; :func:`resolve_demand_kc`, F-36).

Then the run's location decides the path (REQ-037 §3.1, :mod:`app.domain.engines.soil_water_balance_engine`):

* **Store path** — the location has a store capacity (substrate × fill depth of a raised bed, soil texture, site
  default). Every computation first recomputes the end level of the previous UTC day from that day's stored start
  level, its completed-day rain, its confirmed watering and its stored ETc, writes it back, starts today from it,
  and computes ``IRRIGATION_DEMAND_HORIZON_DAYS`` following days ahead as look-ahead records. ET₀ and rain of
  every balance day come from the weather of that day's own date (F-28's per-day choice against the local day).
* **Fallback** — vessel, soilless culture or no capacity: today's single-day balance as before F-29, with the
  measured rain of the completed previous day added to today's rain and the house rule on the sum. Only today's
  record; look-ahead records a former store path left behind are deleted.

Look-ahead records whose date has passed are deleted on every run; no reader takes one as a day's demand.

The record of a day is keyed by its UTC date (``demand_date``). One failing site never aborts the cross-tenant run.
Indoor sites are intentionally skipped — their watering stays interval-based (REQ-022). The read/write path is
tenant-scoped (records inherit the site's ``tenant_key``).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import structlog
from celery.exceptions import SoftTimeLimitExceeded

from app.common.datetimes import local_date
from app.common.enums import WEATHER_RELEVANT_SITE_TYPES, TaskCategory
from app.common.log_privacy import loggable_error
from app.config.settings import settings
from app.domain.calculators.evapotranspiration_calculator import Et0Result, EvapotranspirationCalculator
from app.domain.engines.demand_kc_engine import DemandKc, KcLocationScope, location_scope, resolve_demand_kc
from app.domain.engines.measured_rain_engine import (
    DailyWeather,
    active_source_priority,
    demand_day,
    measured_rain_of_day,
    select_daily_weather,
)
from app.domain.engines.phase_key_resolver import PhaseKeyResolver
from app.domain.engines.soil_water_balance_engine import (
    CapacityResolution,
    StoreDay,
    StoreStep,
    WateringCredit,
    advance_through_gap,
    credited_rain_mm,
    fallback_rain_inputs,
    gap_rain_input,
    measured_rain_input,
    rain_counts,
    rain_input_of,
    resolve_capacity,
    run_store_balance,
    start_level,
    step_store,
    watering_credit,
    watering_depth_mm,
)
from app.domain.interfaces.care_event_repository import CareEventFilter, ICareEventRepository
from app.domain.interfaces.irrigation_demand_repository import IIrrigationDemandRepository
from app.domain.interfaces.irrigation_zone_repository import IIrrigationZoneRepository
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.species_repository import ISpeciesRepository
from app.domain.interfaces.substrate_repository import ISubstrateRepository
from app.domain.models.care_event import CareEvent
from app.domain.models.irrigation_demand import IrrigationDemand, RainInput
from app.domain.models.planting_run import PlantingRun
from app.domain.models.site import Location, Site
from app.domain.models.species import Species
from app.domain.models.substrate import Substrate
from app.domain.models.weather import WeatherForecast
from app.domain.services.species_visibility import readable_species
from app.tasks import celery_app
from app.tasks.morning_chain import DEFERRAL_LIMITS

logger = structlog.get_logger(__name__)

#: Upper bound of the watering confirmations read for one location over the two balance days (previous day and
#: today). A bed gets a handful a day; the bound only keeps one read from being unbounded (NFR-007).
_MAX_WATERINGS_READ = 500

#: ``method_reason`` of a following day without a forecast: ET₀, method and ETc are the previous day's.
FORECAST_MISSING_REASON = "forecast_missing: ET0, method and ETc of the previous day carried forward"


@dataclass(frozen=True)
class _Repos:
    """The repositories one run of the task reads and writes through."""

    site: ISiteRepository
    run: IPlantingRunRepository
    species: ISpeciesRepository
    lifecycle: IPhaseRepository
    phase_resolver: PhaseKeyResolver
    demand: IIrrigationDemandRepository
    substrate: ISubstrateRepository
    care_events: ICareEventRepository
    zones: IIrrigationZoneRepository


@dataclass(frozen=True)
class _SiteDay:
    """What one site contributes to the computation of the day."""

    site: Site
    latitude: float
    records: list[WeatherForecast]
    source_priority: list[str] | None
    local_day: date
    #: The balance day: UTC today.
    today: date
    now: datetime
    #: F-28's choice of the weather of the site's local day, else of the nearest: the fallback's ET₀ and rain; the
    #: store path uses it for today's ET₀ only when there is no weather of the balance day's own date.
    weather: DailyWeather
    et0: Et0Result
    horizon_days: int

    def daily(self, day: date) -> DailyWeather | None:
        """The weather of *day* by F-28's per-day choice against the site's local day."""
        return select_daily_weather(
            self.records, day=day, current_day=self.local_day, now=self.now, source_priority=self.source_priority
        )

    def measured_rain(self, day: date, *, exposed: bool) -> RainInput:
        """The measured rain of *day* whatever its age, else 0 mm: never a forecast (F-30)."""
        amount = measured_rain_of_day(self.records, day=day, source_priority=self.source_priority)
        return measured_rain_input(amount, day=day, exposed=exposed)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def compute_irrigation_demand(self, chain_day: str | None = None) -> dict:  # noqa: ANN001 — Celery bound-task self
    """Compute and upsert the irrigation demand for every eligible site/run, then queue the reminder deferral (F-30).

    ``chain_day`` marks a run of the morning chain (:mod:`app.tasks.morning_chain`) and is handed on.
    """
    if not settings.weather_enabled or not settings.irrigation_demand_enabled:
        return {"status": "skipped", "reason": "irrigation_demand_disabled"}

    from app.common.dependencies import (
        _effective_weather_settings,
        get_care_event_repo,
        get_irrigation_demand_repo,
        get_irrigation_zone_repo,
        get_lifecycle_repo,
        get_phase_sequence_repo,
        get_planting_run_repo,
        get_site_repo,
        get_species_repo,
        get_substrate_repo,
        get_tenant_repo,
        get_weather_forecast_repo,
        get_weather_source_config_repo,
    )
    from app.tasks.tenant_gate import ActiveTenants

    site_repo = get_site_repo()
    forecast_repo = get_weather_forecast_repo()
    config_repo = get_weather_source_config_repo()
    lifecycle_repo = get_lifecycle_repo()
    repos = _Repos(
        site=site_repo,
        run=get_planting_run_repo(),
        species=get_species_repo(),
        lifecycle=lifecycle_repo,
        # F-36: the run's phase key lives in one of two key-spaces; the resolver reads both.
        phase_resolver=PhaseKeyResolver(lifecycle_repo, get_phase_sequence_repo()),
        demand=get_irrigation_demand_repo(),
        substrate=get_substrate_repo(),
        care_events=get_care_event_repo(),
        zones=get_irrigation_zone_repo(),
    )
    calculator = EvapotranspirationCalculator()
    # REQ-056 §5.2 — no demand is materialised for a site whose tenant is not ``active``.
    tenant_is_active = ActiveTenants(get_tenant_repo())
    # F-28 review H2: the source the fetch falls back to for an enabled configuration without an
    # enabled entry — its records are the site's weather, so the choice must accept them.
    default_public_source = _effective_weather_settings().default_public_source
    horizon_days = settings.irrigation_demand_horizon_days

    site_docs = site_repo.find_site_docs_by_types([t.value for t in WEATHER_RELEVANT_SITE_TYPES])
    now = datetime.now(UTC)
    # The balance day a record is stored under is the UTC date (REQ-037 §2.2): its readers (irrigation zones,
    # care reminders) compare against it. Which weather it uses is chosen per site by the site's local day.
    today = now.date()
    written = 0
    skipped = 0
    errors: list[dict] = []

    for doc in site_docs:
        site = Site(**site_repo._from_doc(doc))  # noqa: SLF001 — cross-tenant iteration
        if not site.key or site.gps_coordinates is None:
            skipped += 1
            continue
        # A site without a tenant has no owner to write a record for: every read and the upsert below are
        # tenant-scoped and refuse the empty key, so it is skipped here rather than run into the fallback.
        if not site.tenant_key or not tenant_is_active(site.tenant_key):
            skipped += 1
            continue

        try:
            records = forecast_repo.find_by_site(site.key, site.tenant_key)
            source_priority = active_source_priority(
                config_repo.get_by_site(site.key, site.tenant_key), default_public_source=default_public_source
            )
            local_day = local_date(site.timezone, now=now)
            selected = _pick_weather(records, source_priority=source_priority, current_day=local_day, now=now)
            if selected is None or selected.weather.temp_min_c is None or selected.weather.temp_max_c is None:
                skipped += 1
                continue

            latitude, _longitude = site.gps_coordinates
            et0 = _et0_of(calculator, latitude, selected.weather)
            runs = repos.run.get_runs_at_site(site.key, tenant_key=site.tenant_key)
            if not runs:
                skipped += 1
                continue

            site_day = _SiteDay(
                site=site,
                latitude=latitude,
                records=list(records),
                source_priority=source_priority,
                local_day=local_day,
                today=today,
                now=now,
                weather=selected,
                et0=et0,
                horizon_days=horizon_days,
            )
            for run in runs:
                written += _materialise_for_run(site_day=site_day, run=run, calculator=calculator, repos=repos)
        except SoftTimeLimitExceeded:
            raise  # the run's time is up: abort it, do not count it as one bad site
        except Exception as exc:  # noqa: BLE001 — per-site isolation: one failure never aborts the run
            logger.warning("irrigation_demand_site_failed", site_key=site.key, error=loggable_error(exc))
            errors.append({"site_key": site.key, "error": loggable_error(exc)})
            continue

    logger.info("irrigation_demand_complete", written=written, skipped=skipped, errors=len(errors))
    _dispatch_deferral(chain_day)
    return {"status": "ok", "written": written, "skipped": skipped, "errors": len(errors)}


def _dispatch_deferral(chain_day: str | None) -> None:
    """Queue the deferral of the watering reminders behind every computation (F-30 acceptance-9).

    ``send_task`` with a literal name, like ``weather_tasks._dispatch_followups``;
    ``tests/unit/guards/test_beats_skip_inactive_tenants.py`` reads the name from here.
    """
    if chain_day is None:
        celery_app.send_task("app.tasks.watering_deferral_tasks.defer_watering_tasks")
    else:
        celery_app.send_task(
            "app.tasks.watering_deferral_tasks.defer_watering_tasks",
            kwargs={"chain_day": chain_day},
            **DEFERRAL_LIMITS,
        )


def _et0_of(calculator: EvapotranspirationCalculator, latitude: float, weather: WeatherForecast) -> Et0Result:
    """ET₀ of *weather*'s day at the site's latitude; the caller has checked both temperatures."""
    return calculator.calculate_et0(
        latitude_deg=latitude,
        day_of_year=weather.forecast_date.timetuple().tm_yday,
        temp_min_c=float(weather.temp_min_c or 0.0),
        temp_max_c=float(weather.temp_max_c or 0.0),
        humidity_percent=weather.humidity_percent,
        wind_speed_kmh=weather.wind_speed_kmh,
        solar_radiation_mj_m2=weather.solar_radiation_mj_m2,
    )


@dataclass(frozen=True)
class _RunContext:
    """The resolved inputs of one run: Kc, location, area, capacity and rain exposure."""

    run: PlantingRun
    #: The identity of the run's records, both keys present: ``(site_key, run_key)`` of every read and delete.
    site_key: str
    run_key: str
    location: Location | None
    demand_kc: DemandKc
    area_m2: float
    capacity: CapacityResolution
    exposed: bool


def _materialise_for_run(
    *,
    site_day: _SiteDay,
    run: PlantingRun,
    calculator: EvapotranspirationCalculator,
    repos: _Repos,
) -> int:
    """Resolve the run's inputs, compute its balance and upsert the records. Returns how many were written."""
    site = site_day.site
    if not site.key or not run.key:
        # A stored run always carries its key and the caller skips a site without one; a record keyed by neither
        # could never be read back or replaced, so nothing is written for it.
        return 0
    species = _run_species(run, repos.run, repos.species)
    location = repos.site.get_location_by_key(run.location_key) if run.location_key else None
    # The run's one location decides, whatever locations single plants of the run stand at.
    scope = location_scope(location, repos.site.get_location_by_key) if location is not None else KcLocationScope.OPEN
    plant_type = species.kc_plant_type if species is not None else None
    demand_kc = resolve_demand_kc(
        phase_kc=_resolve_phase_kc(run, repos.lifecycle),
        species_kc=species.default_crop_coefficient_kc if species is not None else None,
        plant_type=plant_type,
        # The season stage follows the run's current phase, resolved in both key-spaces (a sequence entry,
        # else a legacy growth phase). No phase or one that resolves to nothing is "" - the stage is assumed.
        phase_name=repos.phase_resolver.resolve_name(run.current_phase_key) if plant_type is not None else None,
        plant_category=species.plant_category if species is not None else None,
        scope=scope,
    )
    context = _RunContext(
        run=run,
        site_key=site.key,
        run_key=run.key,
        location=location,
        demand_kc=demand_kc,
        area_m2=float(location.area_m2) if location is not None and location.area_m2 else 1.0,
        capacity=_capacity(site, location, scope, species, repos.substrate),
        # Rain exposure follows the site type and the location's override only (REQ-037 §3.1).
        exposed=rain_counts(site.type, location.rain_exposed if location is not None else None),
    )
    if not context.capacity.has_store:
        repos.demand.upsert(_fallback_record(site_day, context, calculator))
        # A location that left the store keeps no following days (REQ-037 §3.3): they are deleted, not left
        # standing as if they were still valid. Today's record was just rewritten as an actual one.
        repos.demand.delete_stale_lookahead(
            context.site_key, context.run_key, site.tenant_key, keep_from=site_day.today, keep_to=site_day.today
        )
        return 1
    return _store_path(site_day, context, calculator, repos)


def _capacity(
    site: Site,
    location: Location | None,
    scope: KcLocationScope,
    species: Species | None,
    substrate_repo: ISubstrateRepository,
) -> CapacityResolution:
    """The capacity chain of the run's location (REQ-037 §3.1) with the inputs read from the records.

    A run without a location has no store: without a place there is neither an area nor a watering confirmation, so
    the site default does not make one up — the run computes in the fallback with the reason ``no_capacity``.
    """
    if location is None:
        return CapacityResolution(tier="fallback", fallback_reason="no_capacity")
    profile = location.soil_profile
    substrate = (
        _visible_substrate(substrate_repo, profile.substrate_key, site.tenant_key)
        if profile is not None and profile.substrate_key
        else None
    )
    return resolve_capacity(
        scope=scope,
        location_type_key=location.location_type_key,
        height_m=location.height_m,
        irrigation_system=location.irrigation_system,
        growing_medium_kind=profile.growing_medium_kind if profile is not None else None,
        soil_texture=profile.soil_texture if profile is not None else None,
        substrate_type=substrate.type if substrate is not None else None,
        substrate_easily_available_water_percent=(
            substrate.easily_available_water_percent if substrate is not None else None
        ),
        site_default_mm_per_dm=site.soil_water_capacity_default_mm_per_dm,
        species_root_depth_cm=species.effective_root_depth_cm if species is not None else None,
    )


def _visible_substrate(substrate_repo: ISubstrateRepository, key: str, tenant_key: str) -> Substrate | None:
    """The substrate a stored key names, when the run's tenant may read it (a catalogue one or its own)."""
    substrate = substrate_repo.get_substrate_by_key(key)
    if substrate is None or substrate.tenant_key not in ("", tenant_key):
        return None
    return substrate


# ── Fallback ────────────────────────────────────────────────────────────────────


def _fallback_record(
    site_day: _SiteDay, context: _RunContext, calculator: EvapotranspirationCalculator
) -> IrrigationDemand:
    """Today's single-day balance with the measured rain of the completed previous day (REQ-037 §3.1)."""
    weather_day = site_day.weather.weather.forecast_date
    previous_day = site_day.local_day - timedelta(days=1)
    # The site's previous local day; never the day the current weather already stands for (no rain twice).
    previous = (
        rain_input_of(site_day.daily(previous_day), day=previous_day, exposed=context.exposed)
        if previous_day != weather_day
        else None
    )
    rain_inputs = fallback_rain_inputs(
        previous_day=previous,
        current_day=rain_input_of(site_day.weather, day=weather_day, exposed=context.exposed),
        exposed=context.exposed,
        today=weather_day,
    )
    balance = calculator.calculate_water_balance(
        et0_mm=site_day.et0.et0_mm,
        crop_coefficient_kc=context.demand_kc.kc,
        precipitation_mm=credited_rain_mm(rain_inputs),
        water_holding_capacity_mm=None,
        area_m2=context.area_m2,
    )
    # F-30: the same balance over the same two days without a forecast — what the reminder deferral decides on.
    measured = [site_day.measured_rain(day, exposed=context.exposed) for day in (previous_day, site_day.local_day)]
    measured_balance = calculator.calculate_water_balance(
        et0_mm=site_day.et0.et0_mm,
        crop_coefficient_kc=context.demand_kc.kc,
        precipitation_mm=credited_rain_mm(measured),
        water_holding_capacity_mm=None,
        area_m2=context.area_m2,
    )
    return IrrigationDemand(
        **_head(site_day, context, day=site_day.today, et0=site_day.et0, source=site_day.weather.weather.source),
        kc_used=balance.kc_used,
        etc_mm=balance.etc_mm,
        effective_precipitation_mm=balance.effective_precipitation_mm,
        net_demand_mm=balance.net_demand_mm,
        net_demand_mm_capped=balance.net_demand_mm_capped,
        recommended_volume_liters=balance.recommended_volume_liters,
        # Every field written, empty and None included: a record that was a store day before loses its store.
        balance_tier="fallback",
        fallback_reason=context.capacity.fallback_reason,
        capacity_mm=None,
        root_depth_cm=None,
        store_start_mm=None,
        store_end_mm=None,
        rain_inputs=rain_inputs,
        watering_credit_mm=None,
        balance_notes=[],
        is_lookahead=False,
        first_demand_date=None,
        deferral_net_demand_mm=measured_balance.net_demand_mm_capped,
        deferral_first_demand_date=site_day.today if measured_balance.net_demand_mm_capped > 0 else None,
        deferral_rain_inputs=[item for item in measured if item.origin == "measured"],
    )


def _head(site_day: _SiteDay, context: _RunContext, *, day: date, et0: Et0Result, source: str) -> dict[str, Any]:
    """The fields every record of the run shares: identity, ET₀ provenance, Kc provenance, area."""
    return {
        "tenant_key": site_day.site.tenant_key,
        "site_key": site_day.site.key,
        "run_key": context.run.key,
        "demand_date": day,
        "et0_mm": et0.et0_mm,
        "et_method": et0.method,
        "method_reason": et0.method_reason,
        "quality": et0.quality,
        "weather_source": source,
        "kc_source": context.demand_kc.source,
        # Always the full list, empty included, so a run without a note replaces the notes before it.
        "kc_notes": list(context.demand_kc.notes),
        "area_m2": context.area_m2,
        "computed_at": site_day.now,
    }


# ── Store path ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _DayPlan:
    """One balance day of the store path: its ET₀ with provenance, ETc, rain and watering."""

    day: date
    et0: Et0Result
    source: str
    etc_mm: float
    rain: RainInput
    credit: WateringCredit

    def store_day(self) -> StoreDay:
        return StoreDay(
            day=self.day,
            etc_mm=self.etc_mm,
            rain_mm=credited_rain_mm([self.rain]),
            watering_mm=self.credit.credit_mm or 0.0,
            fills_store=self.credit.fills_store,
        )


def _store_path(
    site_day: _SiteDay, context: _RunContext, calculator: EvapotranspirationCalculator, repos: _Repos
) -> int:
    """Recompute yesterday's end level, then today and the following days (REQ-037 §3.1, §3.3)."""
    site, today = site_day.site, site_day.today
    capacity_mm = float(context.capacity.capacity_mm or 0.0)
    yesterday = today - timedelta(days=1)
    waterings = _watering_depths(repos.care_events, context, site.tenant_key, first=yesterday, last=today)
    efficiency = _zone_efficiency(repos.zones, context.location, site.tenant_key)
    written = 0
    # F-30: yesterday computed a second time from the same start level with measured rain only, when it is recomputed.
    measured_yesterday: tuple[StoreStep, RainInput] | None = None

    previous: IrrigationDemand | None = repos.demand.get_latest_actual_before(
        context.site_key, context.run_key, site.tenant_key, before=today
    )
    if (
        previous is not None
        and previous.demand_date == yesterday
        and previous.store_start_mm is not None
        and previous.capacity_mm
    ):
        # The end level of the previous day, recomputed on every computation by the completed-day rule.
        rain = rain_input_of(site_day.daily(yesterday), day=yesterday, exposed=context.exposed) or gap_rain_input(
            yesterday, exposed=context.exposed
        )
        credit = watering_credit(waterings.get(yesterday, []), efficiency=efficiency)
        plan = _DayPlan(yesterday, site_day.et0, previous.weather_source, previous.etc_mm, rain, credit)
        step = step_store(previous.store_start_mm, previous.capacity_mm, plan.store_day())
        repos.demand.upsert(previous.model_copy(update=_store_fields(step, plan, previous.area_m2)))
        written += 1
        start = step.store_end_mm
        measured_plan = replace(plan, rain=site_day.measured_rain(yesterday, exposed=context.exposed))
        measured_yesterday = (
            step_store(previous.store_start_mm, previous.capacity_mm, measured_plan.store_day()),
            measured_plan.rain,
        )
    elif previous is not None and previous.store_end_mm is not None and previous.capacity_mm is not None:
        # A gap: the newest record before it carries a store; each missing day with rain 0 and its ETc.
        start = advance_through_gap(
            store_end_mm=previous.store_end_mm,
            capacity_mm=previous.capacity_mm,
            etc_mm=previous.etc_mm,
            missing_days=(today - previous.demand_date).days - 1,
        )
    else:
        # No record with a store before today (or the newest one is a fallback day): exactly at the threshold.
        start = start_level(capacity_mm)

    plans = [_today_plan(site_day, context, calculator, waterings, efficiency)]
    plans.extend(_following_plans(site_day, context, calculator, plans[0]))
    balance = run_store_balance(
        store_start_mm=start,
        capacity_mm=capacity_mm,
        days=[plan.store_day() for plan in plans],
        first_demand_from=today,
    )
    deferral = _deferral_fields(site_day, context, plans, start=start, yesterday=measured_yesterday)
    for plan, step in zip(plans, balance.steps, strict=True):
        is_today = plan.day == today
        repos.demand.upsert(
            IrrigationDemand(
                **_head(site_day, context, day=plan.day, et0=plan.et0, source=plan.source),
                kc_used=round(context.demand_kc.kc, 3),
                etc_mm=plan.etc_mm,
                **_store_fields(step, plan, context.area_m2),
                balance_tier=context.capacity.tier,
                fallback_reason=None,
                capacity_mm=context.capacity.capacity_mm,
                root_depth_cm=context.capacity.root_depth_cm,
                is_lookahead=not is_today,
                first_demand_date=balance.first_demand_date if is_today else None,
                **(deferral if is_today else {}),
            )
        )
        written += 1
    # Following days beyond the horizon, and following days whose date has passed without being computed as an
    # actual day (a site skipped since), are removed; today's record was just rewritten as an actual one.
    repos.demand.delete_stale_lookahead(
        context.site_key,
        context.run_key,
        site.tenant_key,
        keep_from=today,
        keep_to=today + timedelta(days=site_day.horizon_days),
    )
    return written


def _deferral_fields(
    site_day: _SiteDay,
    context: _RunContext,
    plans: Sequence[_DayPlan],
    *,
    start: float,
    yesterday: tuple[StoreStep, RainInput] | None,
) -> dict[str, Any]:
    """The balance without forecast rain, for today's record (REQ-037 §3.4, F-30 acceptance-3).

    It starts from the store level at the start of yesterday as the balance keeps it and takes the days' own ETc and
    confirmed watering; every rain that is not measured is 0 mm. Without a store level for yesterday (first day, gap,
    a former fallback day) it starts from today's start level, the one the balance itself uses. A forecast-filled day
    before yesterday stays in the start level (named limit).
    """
    today = site_day.today
    rain_inputs: list[RainInput] = []
    if yesterday is not None:
        step, rain = yesterday
        start = step.store_end_mm
        rain_inputs.append(rain)
    today_rain = site_day.measured_rain(today, exposed=context.exposed)
    rain_inputs.append(today_rain)
    days = [replace(plans[0], rain=today_rain)]
    days.extend(replace(plan, rain=gap_rain_input(plan.day, exposed=context.exposed)) for plan in plans[1:])
    balance = run_store_balance(
        store_start_mm=start,
        capacity_mm=float(context.capacity.capacity_mm or 0.0),
        days=[plan.store_day() for plan in days],
        first_demand_from=today,
    )
    return {
        "deferral_net_demand_mm": balance.steps[0].net_demand_mm,
        "deferral_first_demand_date": balance.first_demand_date,
        "deferral_rain_inputs": [item for item in rain_inputs if item.origin == "measured"],
    }


def _store_fields(step: StoreStep, plan: _DayPlan, area_m2: float) -> dict[str, Any]:
    """The balance fields of one store day: rain, watering, store level and demand (REQ-037 §2.2)."""
    return {
        "effective_precipitation_mm": round(credited_rain_mm([plan.rain]), 3),
        "net_demand_mm": step.net_demand_mm,
        "net_demand_mm_capped": step.net_demand_mm,
        "recommended_volume_liters": round(step.net_demand_mm * area_m2, 2),
        "store_start_mm": step.store_start_mm,
        "store_end_mm": step.store_end_mm,
        "rain_inputs": [plan.rain],
        "watering_credit_mm": plan.credit.credit_mm,
        "balance_notes": list(plan.credit.notes),
    }


def _today_plan(
    site_day: _SiteDay,
    context: _RunContext,
    calculator: EvapotranspirationCalculator,
    waterings: dict[date, list[float | None]],
    efficiency: float | None,
) -> _DayPlan:
    """Today, the balance day T (UTC): ET₀ and rain from the weather of date T, and today's watering.

    ET₀ and rain of one balance day come from the same date (REQ-037 §3.1): the per-day choice of F-28 for T against
    the site's local day, so a T the site has already finished locally (22:00 UTC in Europe/Berlin) takes the rule
    for completed days. Only without weather for T, or without both temperatures, ET₀ stays F-28's choice for the
    local day — the one the fallback computes with.
    """
    today = site_day.today
    daily = site_day.daily(today)
    weather = daily.weather if daily is not None else None
    if weather is not None and weather.temp_min_c is not None and weather.temp_max_c is not None:
        et0, source = _et0_of(calculator, site_day.latitude, weather), weather.source
    else:
        et0, source = site_day.et0, site_day.weather.weather.source
    etc = calculator.calculate_water_balance(et0_mm=et0.et0_mm, crop_coefficient_kc=context.demand_kc.kc)
    rain = rain_input_of(daily, day=today, exposed=context.exposed) or gap_rain_input(today, exposed=context.exposed)
    return _DayPlan(
        day=today,
        et0=et0,
        source=source,
        etc_mm=etc.etc_mm,
        rain=rain,
        credit=watering_credit(waterings.get(today, []), efficiency=efficiency),
    )


def _following_plans(
    site_day: _SiteDay, context: _RunContext, calculator: EvapotranspirationCalculator, today_plan: _DayPlan
) -> list[_DayPlan]:
    """The following days of the look-ahead (REQ-037 §3.3): each with today's Kc and no watering.

    A day with a forecast carries the ET₀ of its own calculation; a day without one takes rain 0 (origin ``gap``)
    and the previous day's ET₀, method and ETc with the quality ``low``.
    """
    plans: list[_DayPlan] = []
    previous = today_plan
    for offset in range(1, site_day.horizon_days + 1):
        day = site_day.today + timedelta(days=offset)
        daily = site_day.daily(day)
        weather = daily.weather if daily is not None else None
        if weather is not None and weather.temp_min_c is not None and weather.temp_max_c is not None:
            et0 = _et0_of(calculator, site_day.latitude, weather)
            etc_mm = calculator.calculate_water_balance(
                et0_mm=et0.et0_mm, crop_coefficient_kc=context.demand_kc.kc
            ).etc_mm
            source = weather.source
        else:
            et0 = Et0Result(
                et0_mm=previous.et0.et0_mm,
                method=previous.et0.method,
                quality="low",
                method_reason=FORECAST_MISSING_REASON,
            )
            etc_mm = previous.etc_mm
            source = previous.source
        rain = rain_input_of(daily, day=day, exposed=context.exposed) or gap_rain_input(day, exposed=context.exposed)
        previous = _DayPlan(day=day, et0=et0, source=source, etc_mm=etc_mm, rain=rain, credit=WateringCredit())
        plans.append(previous)
    return plans


def _watering_depths(
    care_events: ICareEventRepository,
    context: _RunContext,
    tenant_key: str,
    *,
    first: date,
    last: date,
) -> dict[date, list[float | None]]:
    """The confirmed waterings at the run's location per UTC day of ``performed_at``, as depths before efficiency.

    Category ``watering`` only, not voided, not superseded. A ``rainfall`` care event never enters the balance,
    with or without a quantity (REQ-037 §3.1). Allocated zone rounds count like measured ones.
    """
    location = context.location
    if location is None or not location.key or not tenant_key:
        return {}
    rows = care_events.list_events(
        CareEventFilter(
            location_key=location.key,
            category=TaskCategory.WATERING.value,
            performed_from=datetime.combine(first, time.min, tzinfo=UTC),
            performed_to=datetime.combine(last, time.max, tzinfo=UTC),
            exclude_voided=True,
        ),
        tenant_key=tenant_key,
        offset=0,
        limit=_MAX_WATERINGS_READ,
    )
    if len(rows) >= _MAX_WATERINGS_READ:
        # Never reached by a bed in practice; said out loud rather than cut silently (NFR-007).
        logger.warning(
            "irrigation_demand_waterings_bound_reached", location_key=location.key, bound=_MAX_WATERINGS_READ
        )
    depths: dict[date, list[float | None]] = defaultdict(list)
    for row in rows:
        event: CareEvent = row.event
        if event.category != TaskCategory.WATERING.value or event.voided_at is not None or event.superseded_by_key:
            continue
        day = event.performed_at.astimezone(UTC).date()
        if not first <= day <= last:
            continue
        depths[day].append(
            watering_depth_mm(
                quantity=event.quantity,
                unit=event.unit,
                quantity_total=event.quantity_total,
                quantity_total_unit=event.quantity_total_unit,
                area_m2=context.area_m2,
            )
        )
    return dict(depths)


def _zone_efficiency(zones: IIrrigationZoneRepository, location: Location | None, tenant_key: str) -> float | None:
    """The stored ``application_efficiency`` of the location's irrigation zone; ``None`` without zone or value.

    Read as a projection, never as the zone model: a stored zone violating another field's pattern would raise a
    ``ValidationError`` whose text carries the offending input (a Home Assistant entity id) into the site's error
    log. A value that is not a number in ``(0, 1]`` is unreadable and counts as unknown.
    """
    zone_key = location.irrigation_zone_key if location is not None else None
    if not zone_key or not tenant_key:
        return None
    value = zones.zone_application_efficiency(zone_key, tenant_key=tenant_key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    efficiency = float(value)
    return efficiency if 0.0 < efficiency <= 1.0 else None


# ── Weather and species ─────────────────────────────────────────────────────────


def _pick_weather(
    records: Sequence[WeatherForecast],
    *,
    source_priority: list[str] | None,
    current_day: date,
    now: datetime,
) -> DailyWeather | None:
    """The weather of the site's local day, else of the nearest day (F-28 acceptance-3).

    Rain from the measurement when it carries a value and (for the local day) is at most
    6 hours old, otherwise from the forecast; temperature, humidity and wind from the forecast
    of the highest-priority enabled source. Records of an inactive source are never chosen.
    """
    day = demand_day(records, current_day=current_day, source_priority=source_priority)
    if day is None:
        return None
    return select_daily_weather(records, day=day, current_day=current_day, now=now, source_priority=source_priority)


def _resolve_phase_kc(run: PlantingRun, lifecycle_repo: IPhaseRepository | None) -> float | None:
    if not run.current_phase_key or lifecycle_repo is None:
        return None
    phase = lifecycle_repo.get_phase_by_key(run.current_phase_key)
    return getattr(phase, "crop_coefficient_kc", None) if phase else None


def _run_species(
    run: PlantingRun, run_repo: IPlantingRunRepository, species_repo: ISpeciesRepository
) -> Species | None:
    """The run's first species, when the run's tenant may read it; ``None`` otherwise."""
    entries = run_repo.get_entries(run.key) if run.key else []
    if not entries:
        return None
    # The entry's key is a stored one, and rows written before #1876 may name another
    # tenant's private species: only a species the run's tenant may read feeds the demand (#1963).
    return readable_species(species_repo, entries[0].species_key, run.tenant_key)
