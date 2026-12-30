"""REQ-045 v2.0 — the caller's own dashboards in a tenant (``/t/{tenant_slug}/dashboards``).

No role gate: a dashboard is a personal view, every member including a viewer keeps their own (§4). An API key is
refused - a dashboard belongs to the user interface, not to an integration.
"""

from fastapi import APIRouter, Depends

from app.api.mapping import to_response
from app.api.v1.dashboards.schemas import DashboardViewUpdate, UserDashboardResponse
from app.common.auth import get_current_tenant, refuse_api_key
from app.common.dependencies import get_user_dashboard_service
from app.domain.models.tenant_context import TenantContext
from app.domain.services.user_dashboard_service import UserDashboardService

router = APIRouter(prefix="/dashboards", tags=["dashboard"], dependencies=[Depends(refuse_api_key)])


@router.get("", response_model=list[UserDashboardResponse])
def list_dashboards(
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> list[UserDashboardResponse]:
    """The caller's dashboards in this tenant, in their order."""
    dashboards = service.list_dashboards(ctx.user_key, tenant_key=ctx.tenant_key)
    return [to_response(dashboard, UserDashboardResponse) for dashboard in dashboards]


@router.get("/{key}", response_model=UserDashboardResponse)
def get_dashboard(
    key: str,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> UserDashboardResponse:
    """One of the caller's dashboards."""
    return to_response(service.get_dashboard(key, ctx.user_key, tenant_key=ctx.tenant_key), UserDashboardResponse)


@router.patch("/{key}/views/{view_id}", response_model=UserDashboardResponse)
def update_view_layout(
    key: str,
    view_id: str,
    body: DashboardViewUpdate,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> UserDashboardResponse:
    """Write the layout of one view; 409 when the view changed since ``base_revision``."""
    dashboard = service.update_view_layout(
        key,
        view_id,
        layout=body.layout,
        base_revision=body.base_revision,
        user_key=ctx.user_key,
        tenant_key=ctx.tenant_key,
    )
    return to_response(dashboard, UserDashboardResponse)
