"""REQ-037 §4 — tenant-scoped read endpoint of a site's water balance (F-31).

Read only and open to every member (``get_current_tenant``): the records are written by the
``compute_irrigation_demand`` task alone. All logic lives in :class:`WaterBalanceService`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.api.v1.tenant_scoped.water_balance.schemas import (
    PreviousDayRainResponse,
    RainInputResponse,
    RunWaterBalanceResponse,
    SiteWaterBalanceResponse,
    WaterBalanceDayResponse,
)
from app.common.auth import get_current_tenant
from app.common.dependencies import get_water_balance_service
from app.common.openapi_responses import NOT_FOUND_RESPONSE
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.tenant_context import TenantContext
from app.domain.models.water_balance import RunWaterBalance
from app.domain.services.water_balance_service import WaterBalanceService

router = APIRouter(tags=["water-balance"], responses=NOT_FOUND_RESPONSE)


def _day_response(record: IrrigationDemand) -> WaterBalanceDayResponse:
    return WaterBalanceDayResponse(
        demand_date=record.demand_date,
        is_lookahead=record.is_lookahead,
        et0_mm=record.et0_mm,
        etc_mm=record.etc_mm,
        et_method=record.et_method,
        quality=record.quality,
        rain_inputs=[
            RainInputResponse(day=rain.day, amount_mm=rain.amount_mm, origin=rain.origin, credited=rain.credited)
            for rain in record.rain_inputs
        ],
        store_start_mm=record.store_start_mm,
        store_end_mm=record.store_end_mm,
        net_demand_mm=record.net_demand_mm_capped,
        recommended_volume_liters=record.recommended_volume_liters,
        computed_at=record.computed_at,
    )


def _run_response(balance: RunWaterBalance) -> RunWaterBalanceResponse:
    today = balance.days[0]
    return RunWaterBalanceResponse(
        run_key=balance.run_key,
        run_name=balance.run_name,
        run_status=balance.run_status,
        location_key=balance.location_key,
        location_name=balance.location_name,
        balance_tier=today.balance_tier,
        fallback_reason=today.fallback_reason,
        capacity_mm=today.capacity_mm,
        days=[_day_response(record) for record in balance.days],
    )


@router.get("/sites/{site_key}/water-balance", response_model=SiteWaterBalanceResponse)
def get_site_water_balance(
    site_key: Annotated[str, Path(description="Document key of the site.")],
    ctx: TenantContext = Depends(get_current_tenant),
    service: WaterBalanceService = Depends(get_water_balance_service),
) -> SiteWaterBalanceResponse:
    """Read the site's water balance per planting run: today and the following days of the look-ahead.

    A location without a soil-water store has today only, with the reason in ``fallback_reason``. ``previous_day``
    carries the measured beside the forecast rain of the site's last completed local day, also for a site without
    a run. 404 for an unknown and a foreign site alike.
    """
    balance = service.get_site_balance(site_key, tenant_key=ctx.tenant_key)
    rain = balance.previous_day
    return SiteWaterBalanceResponse(
        site_key=balance.site_key,
        timezone=balance.timezone,
        today=balance.today,
        runs=[_run_response(run) for run in balance.runs],
        previous_day=PreviousDayRainResponse(
            day=rain.day,
            measured_mm=rain.measured_mm,
            measured_source=rain.measured_source,
            forecast_mm=rain.forecast_mm,
            forecast_source=rain.forecast_source,
            forecast_fetched_at=rain.forecast_fetched_at,
        ),
    )
