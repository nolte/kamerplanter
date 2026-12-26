"""REQ-037 §4 — ``WaterBalanceService``: the read side of the irrigation demand (F-31).

Reads what ``compute_irrigation_demand`` stored and computes nothing: per planting run today's record and the
following days, and for the site the measured beside the forecast rain of its last completed local day. Neither
rain value is corrected by the other.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from app.common.datetimes import local_date
from app.common.enums import PlantingRunStatus
from app.domain.engines.measured_rain_engine import rain_of_completed_day
from app.domain.models.water_balance import RunWaterBalance, SiteWaterBalance
from app.domain.services.location_ownership import require_owned_site

if TYPE_CHECKING:
    from datetime import date

    from app.domain.interfaces.irrigation_demand_repository import IIrrigationDemandRepository
    from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
    from app.domain.interfaces.site_repository import ISiteRepository
    from app.domain.interfaces.weather_forecast_repository import IWeatherForecastRepository
    from app.domain.models.irrigation_demand import IrrigationDemand
    from app.domain.services.weather_source_service import WeatherSourceService


class WaterBalanceService:
    """Reads the stored water balance of a site."""

    def __init__(
        self,
        demand_repo: IIrrigationDemandRepository,
        run_repo: IPlantingRunRepository,
        site_repo: ISiteRepository,
        weather_forecast_repo: IWeatherForecastRepository,
        weather_sources: WeatherSourceService,
    ) -> None:
        self._demand_repo = demand_repo
        self._run_repo = run_repo
        self._site_repo = site_repo
        self._weather_forecast_repo = weather_forecast_repo
        self._weather_sources = weather_sources

    def get_site_balance(self, site_key: str, *, tenant_key: str, now: datetime | None = None) -> SiteWaterBalance:
        """The water balance of the tenant's site.

        A site without a demand record of today (no run, or the computation did not run) answers with no runs; the
        rain pair of the previous day is returned all the same.

        Args:
            site_key: The site.
            tenant_key: The caller's tenant; the site must belong to it.
            now: The current instant (default: now, UTC).

        Raises:
            NotFoundError: The site is unknown or belongs to another tenant — the same answer for both.
        """
        site = require_owned_site(self._site_repo, site_key, tenant_key, "Site", site_key)
        moment = now if now is not None else datetime.now(UTC)
        today = moment.astimezone(UTC).date()
        previous_day = local_date(site.timezone, now=moment) - timedelta(days=1)
        records = self._weather_forecast_repo.find_by_site(site_key, tenant_key)
        return SiteWaterBalance(
            site_key=site_key,
            timezone=site.timezone,
            today=today,
            runs=self._runs(site_key, tenant_key, today=today),
            previous_day=rain_of_completed_day(
                records,
                day=previous_day,
                source_priority=self._weather_sources.active_source_priority(site_key, tenant_key),
            ),
        )

    def _runs(self, site_key: str, tenant_key: str, *, today: date) -> list[RunWaterBalance]:
        """The site's runs that have an actual record of today, current runs before completed ones."""
        by_run: dict[str, list[IrrigationDemand]] = defaultdict(list)
        for record in self._demand_repo.list_for_site_from(site_key, tenant_key=tenant_key, from_day=today):
            if record.run_key:
                by_run[record.run_key].append(record)
        # A following day computed yesterday carries today's date until today's computation has run; it is never
        # the demand of the day (REQ-037 §3.3), so the run then has no balance to show.
        computed = {
            run_key: days
            for run_key, days in by_run.items()
            if any(day.demand_date == today and not day.is_lookahead for day in days)
        }
        if not computed:
            return []
        runs = [run for run in self._run_repo.get_runs_at_site(site_key, tenant_key=tenant_key) if run.key in computed]
        location_keys = sorted({run.location_key for run in runs if run.location_key})
        names = {
            location.key: location.name
            for location in self._site_repo.get_locations_by_keys(location_keys)
            if location.site_key == site_key
        }
        balances = [
            RunWaterBalance(
                run_key=run.key,
                run_name=run.name,
                run_status=run.status,
                location_key=run.location_key,
                location_name=names.get(run.location_key) if run.location_key else None,
                days=sorted(computed[run.key], key=lambda day: day.demand_date),
            )
            for run in runs
            if run.key
        ]
        return sorted(
            balances,
            key=lambda run: (run.run_status == PlantingRunStatus.COMPLETED, run.run_name.casefold(), run.run_key),
        )
