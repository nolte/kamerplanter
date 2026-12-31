"""REQ-045 v2.0 — the caller's own dashboards in a tenant (``/t/{tenant_slug}/dashboards``).

No role gate: a dashboard is a personal view, every member including a viewer keeps their own (§4). An API key is
refused - a dashboard belongs to the user interface, not to an integration.
"""

from fastapi import APIRouter, Depends, status

from app.api.mapping import to_response
from app.api.v1.dashboards.schemas import (
    DashboardCreate,
    DashboardOrder,
    DashboardUpdate,
    DashboardViewCreate,
    DashboardViewUpdate,
    UserDashboardResponse,
)
from app.common.auth import get_current_tenant, refuse_api_key
from app.common.dependencies import get_user_dashboard_service
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user_dashboard import DashboardView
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


@router.post("", response_model=UserDashboardResponse, status_code=status.HTTP_201_CREATED)
def create_dashboard(
    body: DashboardCreate,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> UserDashboardResponse:
    """Create a dashboard, or copy one; 422 at the limit of 10. It becomes the last one."""
    if body.copy_of is not None:
        dashboard = service.duplicate_dashboard(
            body.copy_of, name=body.name, user_key=ctx.user_key, tenant_key=ctx.tenant_key
        )
    else:
        views = [
            DashboardView(view_id=f"new-{i}", name=v.name, layout=v.layout) for i, v in enumerate(body.views or [])
        ]
        dashboard = service.create_dashboard(
            name=body.name,
            views=views,
            replace_untouched=body.replace_untouched,
            user_key=ctx.user_key,
            tenant_key=ctx.tenant_key,
        )
    return to_response(dashboard, UserDashboardResponse)


@router.put("/order", response_model=list[UserDashboardResponse])
def order_dashboards(
    body: DashboardOrder,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> list[UserDashboardResponse]:
    """Set the order of the caller's dashboards; 409 when the keys are not exactly the stored ones."""
    dashboards = service.order_dashboards(body.keys, user_key=ctx.user_key, tenant_key=ctx.tenant_key)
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


@router.patch("/{key}", response_model=UserDashboardResponse)
def update_dashboard(
    key: str,
    body: DashboardUpdate,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> UserDashboardResponse:
    """Rename a dashboard, make it the default, or name and order its views."""
    dashboard = service.update_dashboard(
        key,
        rename=(body.name,) if "name" in body.model_fields_set else None,
        make_default=body.is_default is True,
        views=[(view.view_id, view.name) for view in body.views] if body.views is not None else None,
        user_key=ctx.user_key,
        tenant_key=ctx.tenant_key,
    )
    return to_response(dashboard, UserDashboardResponse)


@router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dashboard(
    key: str,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> None:
    """Delete a dashboard; 422 for the last one. The first remaining one becomes the default if this was it."""
    service.delete_dashboard(key, user_key=ctx.user_key, tenant_key=ctx.tenant_key)


@router.post("/{key}/reset", response_model=UserDashboardResponse)
def reset_dashboard(
    key: str,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> UserDashboardResponse:
    """Reset a dashboard to one view with the experience-level default; its other views are deleted."""
    dashboard = service.reset_dashboard(key, user_key=ctx.user_key, tenant_key=ctx.tenant_key)
    return to_response(dashboard, UserDashboardResponse)


@router.post("/{key}/views", response_model=UserDashboardResponse, status_code=status.HTTP_201_CREATED)
def create_view(
    key: str,
    body: DashboardViewCreate,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> UserDashboardResponse:
    """Add a view, or copy one of the dashboard; 422 at the limit of 10. It becomes the last one."""
    if body.copy_of is not None:
        dashboard = service.duplicate_view(
            key, body.copy_of, name=body.name, user_key=ctx.user_key, tenant_key=ctx.tenant_key
        )
    else:
        dashboard = service.create_view(
            key, name=body.name, layout=body.layout, user_key=ctx.user_key, tenant_key=ctx.tenant_key
        )
    return to_response(dashboard, UserDashboardResponse)


@router.delete("/{key}/views/{view_id}", response_model=UserDashboardResponse)
def delete_view(
    key: str,
    view_id: str,
    ctx: TenantContext = Depends(get_current_tenant),
    service: UserDashboardService = Depends(get_user_dashboard_service),
) -> UserDashboardResponse:
    """Delete a view; 422 for the last one of the dashboard."""
    dashboard = service.delete_view(key, view_id, user_key=ctx.user_key, tenant_key=ctx.tenant_key)
    return to_response(dashboard, UserDashboardResponse)
