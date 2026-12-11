"""REQ-037 §7 — Celery task that materialises the daily irrigation demand.

Queued by ``fetch_weather_forecasts`` after every successful weather fetch
(#2934) and, as a safety net, by its daily beat at 06:40 UTC. For every **weather-relevant**
site (outdoor, greenhouse, balcony) with GPS it takes the weather of the site's local day (F-28: rain from a fresh
measurement beside the forecast, temperature/humidity/wind from the forecast of the
highest-priority active source — :func:`select_daily_weather`), computes the
FAO-56 reference evapotranspiration ET₀ (Penman-Monteith when humidity+wind are
present, Hargreaves otherwise) and, for each active planting run at the site,
resolves the crop coefficient Kc (phase → species → plant type at the season stage of the
run's phase → category → global; :func:`resolve_demand_kc`, F-36) and derives
the net irrigation demand. The record names where the Kc came from (``kc_source``) and what is noted about it
(``kc_notes``). One :class:`IrrigationDemand` per (site, run, day) is
upserted (idempotent).

Indoor sites are intentionally skipped — their watering stays interval-based
(REQ-022). The read/write path is tenant-scoped (records inherit the site's
``tenant_key``); one failing site never aborts the cross-tenant run.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import structlog

from app.common.datetimes import local_date
from app.common.enums import WEATHER_RELEVANT_SITE_TYPES
from app.common.log_privacy import loggable_error
from app.config.settings import settings
from app.domain.calculators.evapotranspiration_calculator import EvapotranspirationCalculator
from app.domain.engines.demand_kc_engine import KcLocationScope, location_scope, resolve_demand_kc
from app.domain.engines.measured_rain_engine import active_source_priority, demand_day, select_daily_weather
from app.domain.engines.phase_key_resolver import PhaseKeyResolver
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.weather import WeatherForecast
from app.domain.services.species_visibility import readable_species
from app.tasks import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def compute_irrigation_demand(self) -> dict:  # noqa: ANN001 — Celery bound-task self
    """Compute and upsert the daily irrigation demand for every eligible site/run."""
    if not settings.weather_enabled or not settings.irrigation_demand_enabled:
        return {"status": "skipped", "reason": "irrigation_demand_disabled"}

    from app.common.dependencies import (
        _effective_weather_settings,
        get_irrigation_demand_repo,
        get_lifecycle_repo,
        get_phase_sequence_repo,
        get_planting_run_repo,
        get_site_repo,
        get_species_repo,
        get_tenant_repo,
        get_weather_forecast_repo,
        get_weather_source_config_repo,
    )
    from app.domain.models.site import Site
    from app.tasks.tenant_gate import ActiveTenants

    site_repo = get_site_repo()
    forecast_repo = get_weather_forecast_repo()
    config_repo = get_weather_source_config_repo()
    run_repo = get_planting_run_repo()
    species_repo = get_species_repo()
    lifecycle_repo = get_lifecycle_repo()
    # F-36: the run's phase key lives in one of two key-spaces; the resolver reads both.
    phase_resolver = PhaseKeyResolver(lifecycle_repo, get_phase_sequence_repo())
    demand_repo = get_irrigation_demand_repo()
    calculator = EvapotranspirationCalculator()
    # REQ-056 §5.2 — no demand is materialised for a site whose tenant is not ``active``.
    tenant_is_active = ActiveTenants(get_tenant_repo())
    # F-28 review H2: the source the fetch falls back to for an enabled configuration without an
    # enabled entry — its records are the site's weather, so the choice must accept them.
    default_public_source = _effective_weather_settings().default_public_source

    site_docs = site_repo.find_site_docs_by_types([t.value for t in WEATHER_RELEVANT_SITE_TYPES])
    now = datetime.now(UTC)
    # The day the demand row is stored under stays the UTC date (F-28 acceptance-3): its
    # readers (irrigation zones, care reminders) compare against it. Which weather it uses
    # is chosen per site by the site's local day below.
    today = now.date()
    written = 0
    skipped = 0
    errors: list[dict] = []

    for doc in site_docs:
        site = Site(**site_repo._from_doc(doc))  # noqa: SLF001 — cross-tenant iteration
        if not site.key or site.gps_coordinates is None:
            skipped += 1
            continue
        if site.tenant_key and not tenant_is_active(site.tenant_key):
            skipped += 1
            continue

        try:
            forecast = _pick_weather(
                forecast_repo.find_by_site(site.key, site.tenant_key),
                source_priority=active_source_priority(
                    config_repo.get_by_site(site.key, site.tenant_key), default_public_source=default_public_source
                ),
                current_day=local_date(site.timezone, now=now),
                now=now,
            )
            if forecast is None or forecast.temp_min_c is None or forecast.temp_max_c is None:
                skipped += 1
                continue

            latitude, _longitude = site.gps_coordinates
            et0 = calculator.calculate_et0(
                latitude_deg=latitude,
                day_of_year=forecast.forecast_date.timetuple().tm_yday,
                temp_min_c=forecast.temp_min_c,
                temp_max_c=forecast.temp_max_c,
                humidity_percent=forecast.humidity_percent,
                wind_speed_kmh=forecast.wind_speed_kmh,
                solar_radiation_mj_m2=forecast.solar_radiation_mj_m2,
            )

            runs = run_repo.get_runs_at_site(site.key, tenant_key=site.tenant_key)
            if not runs:
                skipped += 1
                continue

            for run in runs:
                written += _materialise_for_run(
                    site=site,
                    run=run,
                    forecast=forecast,
                    et0=et0,
                    calculator=calculator,
                    species_repo=species_repo,
                    lifecycle_repo=lifecycle_repo,
                    phase_resolver=phase_resolver,
                    run_repo=run_repo,
                    site_repo=site_repo,
                    demand_repo=demand_repo,
                    today=today,
                )
        except Exception as exc:  # noqa: BLE001 — per-site isolation: one failure never aborts the run
            logger.warning("irrigation_demand_site_failed", site_key=site.key, error=loggable_error(exc))
            errors.append({"site_key": site.key, "error": str(exc)})
            continue

    logger.info("irrigation_demand_complete", written=written, skipped=skipped, errors=len(errors))
    return {"status": "ok", "written": written, "skipped": skipped, "errors": len(errors)}


def _materialise_for_run(
    *,
    site,  # noqa: ANN001
    run,  # noqa: ANN001
    forecast,  # noqa: ANN001
    et0,  # noqa: ANN001
    calculator: EvapotranspirationCalculator,
    species_repo,  # noqa: ANN001
    lifecycle_repo,  # noqa: ANN001
    phase_resolver: PhaseKeyResolver,
    run_repo,  # noqa: ANN001
    site_repo,  # noqa: ANN001
    demand_repo,  # noqa: ANN001
    today: date,
) -> int:
    """Resolve Kc + area for one run, compute the balance and upsert. Returns 1."""
    phase_kc = _resolve_phase_kc(run, lifecycle_repo)
    species_kc, plant_category, plant_type = _resolve_species_kc(run, run_repo, species_repo)
    location = site_repo.get_location_by_key(run.location_key) if run.location_key else None
    demand_kc = resolve_demand_kc(
        phase_kc=phase_kc,
        species_kc=species_kc,
        plant_type=plant_type,
        # The season stage follows the run's current phase, resolved in both key-spaces (a sequence entry,
        # else a legacy growth phase). No phase or one that resolves to nothing is "" - the stage is assumed.
        phase_name=phase_resolver.resolve_name(run.current_phase_key) if plant_type is not None else None,
        plant_category=plant_category,
        # The run's one location decides, whatever locations single plants of the run stand at.
        scope=(
            location_scope(location, site_repo.get_location_by_key) if location is not None else KcLocationScope.OPEN
        ),
    )

    area_m2 = float(location.area_m2) if location is not None and location.area_m2 else 1.0
    balance = calculator.calculate_water_balance(
        et0_mm=et0.et0_mm,
        crop_coefficient_kc=demand_kc.kc,
        precipitation_mm=forecast.precipitation_mm or 0.0,
        water_holding_capacity_mm=None,
        area_m2=area_m2,
    )

    demand = IrrigationDemand(
        tenant_key=site.tenant_key,
        site_key=site.key,
        run_key=run.key,
        demand_date=today,
        et0_mm=et0.et0_mm,
        et_method=et0.method,
        method_reason=et0.method_reason,
        quality=et0.quality,
        weather_source=forecast.source,
        kc_used=balance.kc_used,
        kc_source=demand_kc.source,
        # Always the full list, empty included: the upsert merges, a field left out would keep old notes.
        kc_notes=list(demand_kc.notes),
        etc_mm=balance.etc_mm,
        effective_precipitation_mm=balance.effective_precipitation_mm,
        net_demand_mm=balance.net_demand_mm,
        net_demand_mm_capped=balance.net_demand_mm_capped,
        recommended_volume_liters=balance.recommended_volume_liters,
        area_m2=area_m2,
        computed_at=datetime.now(UTC),
    )
    demand_repo.upsert(demand)
    return 1


def _pick_weather(
    records: list[WeatherForecast],
    *,
    source_priority: list[str] | None,
    current_day: date,
    now: datetime,
) -> WeatherForecast | None:
    """The weather of the site's local day, else of the nearest day (F-28 acceptance-3).

    Rain from the measurement when it carries a value and (for the local day) is at most
    6 hours old, otherwise from the forecast; temperature, humidity and wind from the forecast
    of the highest-priority enabled source. Records of an inactive source are never chosen.
    """
    day = demand_day(records, current_day=current_day, source_priority=source_priority)
    if day is None:
        return None
    selected = select_daily_weather(records, day=day, current_day=current_day, now=now, source_priority=source_priority)
    return selected.weather if selected is not None else None


def _resolve_phase_kc(run, lifecycle_repo) -> float | None:  # noqa: ANN001
    if not run.current_phase_key or lifecycle_repo is None:
        return None
    phase = lifecycle_repo.get_phase_by_key(run.current_phase_key)
    return getattr(phase, "crop_coefficient_kc", None) if phase else None


def _resolve_species_kc(run, run_repo, species_repo):  # noqa: ANN001, ANN201
    """Return ``(species_default_kc, plant_category, kc_plant_type)`` for the run's first species."""
    entries = run_repo.get_entries(run.key) if run.key else []
    if not entries:
        return None, None, None
    # The entry's key is a stored one, and rows written before #1876 may name another
    # tenant's private species: only a species the run's tenant may read feeds the demand (#1963).
    species = readable_species(species_repo, entries[0].species_key, run.tenant_key)
    if species is None:
        return None, None, None
    # Read as attributes, not through ``getattr`` with a default: a species object that lacks one of them
    # is a defect to hear about, not a silent "no value".
    return species.default_crop_coefficient_kc, species.plant_category, species.kc_plant_type
