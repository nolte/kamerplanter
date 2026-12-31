"""REQ-045 — tenant-scoped dashboard personalization endpoints.

Mounted under ``/t/{tenant_slug}/dashboard`` so tenant membership is enforced
via :func:`get_current_tenant`. Adds:

- ``GET  …/dashboard/widgets/catalog`` — the widgets available to the calling
  user, server-authoritatively gated (REQ-042 module visibility, REQ-027 Light
  mode, REQ-031 AI). Unavailable widgets are returned greyed-out (``available``
  false + i18n ``unavailable_reason``), not omitted.
- ``GET  …/dashboard/aggregated?widgets=<keys>`` — the tenant-scoped REQ-009
  aggregation, sliced to the user's *active* widget keys (N+1 avoidance). It
  replaced the global ``/dashboard/summary?tenant_key=``, which took its tenant
  from the query string without a membership check and was removed (#1853).
- ``GET  …/dashboard/tasks-due`` and ``GET …/dashboard/plants-overview`` — what the
  ``tasks_today`` and ``active_plants_summary`` widgets show, per instance settings
  (REQ-009 §1.8). ``care_reminders`` reads ``…/care-reminders/dashboard``.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.v1.ki_assistent.deps import is_ai_available
from app.common.auth import get_current_tenant
from app.common.dependencies import get_dashboard_service, get_dashboard_widget_service, get_user_preference_service
from app.common.enums import ReminderType
from app.common.locale import get_request_locale
from app.config.settings import settings
from app.domain.models.tenant_context import TenantContext
from app.domain.services.dashboard_service import DashboardService
from app.domain.services.dashboard_widget_catalog import resolve_widget_catalog
from app.domain.services.dashboard_widget_service import DashboardWidgetService
from app.domain.services.user_preference_service import UserPreferenceService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class DashboardWidgetCatalogEntry(BaseModel):
    """One catalog entry as seen by the calling user (REQ-045 §3.3)."""

    widget_key: str
    category: str
    default_level: str
    default_size: dict[str, int]
    min_size: dict[str, int]
    max_size: dict[str, int]
    required_module: str | None = None
    available: bool
    unavailable_reason: str | None = None


class DashboardWidgetCatalogResponse(BaseModel):
    widgets: list[DashboardWidgetCatalogEntry]


class DashboardAggregatedResponse(BaseModel):
    generated_at: datetime
    tenant_key: str
    widgets: dict[str, Any] = Field(default_factory=dict)


class DueTaskResponse(BaseModel):
    key: str
    name: str
    name_de: str | None = None
    due_date: date
    urgency: Literal["overdue", "due_today"]
    plant_key: str | None = None
    plant_name: str | None = None
    location_key: str | None = Field(default=None, description="null without a location and with several.")
    location_name: str | None = Field(default=None, description="With several locations their names, comma-separated.")
    is_planned_watering: bool = Field(
        default=False, description="A watering of a run's nutrient plan; its ``name`` is a technical key."
    )
    planned_run: str | None = Field(default=None, description="The run a planned watering is for.")
    planned_channel: str | None = Field(default=None, description="The delivery channel of a planned watering.")


class DueTasksResponse(BaseModel):
    items: list[DueTaskResponse]
    has_more: bool = Field(description="There are more due tasks than ``limit``.")


class PlantGroupResponse(BaseModel):
    key: str | None = Field(description="Name of the phase or key of the location; null for plants without one.")
    name: str | None = None
    count: int


class PlantAttentionResponse(BaseModel):
    plant_key: str
    plant_name: str
    overdue_tasks: int
    overdue_care: list[ReminderType]


class PlantsOverviewResponse(BaseModel):
    plants_active: int
    groups: list[PlantGroupResponse]
    attention_total: int
    attention: list[PlantAttentionResponse]


@router.get("/widgets/catalog", response_model=DashboardWidgetCatalogResponse)
def get_widget_catalog(
    ctx: TenantContext = Depends(get_current_tenant),
    prefs: UserPreferenceService = Depends(get_user_preference_service),
    ai_available: bool = Depends(is_ai_available),
) -> DashboardWidgetCatalogResponse:
    """Return the widget catalog with per-user availability."""

    pref = prefs.get_preferences(ctx.user_key)
    resolved = resolve_widget_catalog(
        mode=settings.kamerplanter_mode,
        module_visibility=pref.module_visibility,
        ai_available=ai_available,
    )
    entries = [
        DashboardWidgetCatalogEntry(
            widget_key=item.meta.widget_key,
            category=item.meta.category,
            default_level=str(item.meta.default_level),
            default_size=item.meta.default_size,
            min_size=item.meta.min_size,
            max_size=item.meta.max_size,
            required_module=item.meta.required_module,
            available=item.available,
            unavailable_reason=item.unavailable_reason,
        )
        for item in resolved
    ]
    return DashboardWidgetCatalogResponse(widgets=entries)


# Which summary slice each REQ-009-backed widget consumes. Widgets without an
# entry self-fetch their data (like WinterProtectionWidget) and are simply not
# part of the aggregated payload.
def _slice_summary_for(widget_key: str, summary: Any) -> Any | None:
    counts = summary.counts
    match widget_key:
        case "tasks_today":
            return {
                "open_tasks_today": counts.open_tasks_today,
                "overdue_tasks": counts.overdue_tasks,
                "upcoming_tasks": summary.upcoming_tasks,
            }
        case "active_plants_summary":
            return {"plants_total": counts.plants_total, "plants_active": counts.plants_active}
        case "tank_status":
            return {"tanks_low": counts.tanks_low}
        case "care_reminders":
            return {"care_reminders_due": counts.care_reminders_due}
        case "next_calendar_events":
            return {"upcoming_tasks": summary.upcoming_tasks}
        case "plant_grid":
            return {"plants": summary.active_plants}
        case _:
            return None


@router.get("/aggregated", response_model=DashboardAggregatedResponse)
def get_aggregated(
    widgets: str = Query(default="", description="Comma-separated active widget keys (REQ-045)"),
    ctx: TenantContext = Depends(get_current_tenant),
    service: DashboardService = Depends(get_dashboard_service),
    language: str = Depends(get_request_locale),
) -> DashboardAggregatedResponse:
    """Return REQ-009 aggregation sliced to the user's active widget keys.

    Species names (``plant_grid``) follow the request's language (``Accept-Language``, #2902).
    """

    requested = [key.strip() for key in widgets.split(",") if key.strip()]
    summary = service.get_summary(ctx.tenant_key, language=language)
    payloads: dict[str, Any] = {}
    for widget_key in requested:
        payload = _slice_summary_for(widget_key, summary)
        if payload is not None:
            payloads[widget_key] = payload
    return DashboardAggregatedResponse(
        generated_at=summary.generated_at,
        tenant_key=ctx.tenant_key,
        widgets=payloads,
    )


@router.get("/tasks-due", response_model=DueTasksResponse)
def get_due_tasks(
    location_key: Annotated[
        str | None, Query(max_length=254, description="Only tasks at this location or below it; 404 if it is gone.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
    include_overdue: Annotated[bool, Query()] = True,
    ctx: TenantContext = Depends(get_current_tenant),
    service: DashboardWidgetService = Depends(get_dashboard_widget_service),
) -> DueTasksResponse:
    """Open tasks due today or overdue, without care reminders and blocked tasks (REQ-009 §1.8)."""
    due = service.get_due_tasks(
        tenant_key=ctx.tenant_key, location_key=location_key, include_overdue=include_overdue, limit=limit
    )
    return DueTasksResponse.model_validate(asdict(due))


@router.get("/plants-overview", response_model=PlantsOverviewResponse)
def get_plants_overview(
    group_by: Annotated[Literal["phase", "location"], Query()] = "phase",
    ctx: TenantContext = Depends(get_current_tenant),
    service: DashboardWidgetService = Depends(get_dashboard_widget_service),
    language: str = Depends(get_request_locale),
) -> PlantsOverviewResponse:
    """Living plants per phase or location, and the plants with an overdue task or overdue care (REQ-009 §1.8)."""
    overview = service.get_plants_overview(tenant_key=ctx.tenant_key, group_by=group_by, language=language)
    return PlantsOverviewResponse.model_validate(asdict(overview))
