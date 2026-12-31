from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.domain.models.user_preference import DashboardLayout

DASHBOARD_SCHEMA_VERSION = 3
MAX_DASHBOARDS_PER_TENANT = 10
MAX_VIEWS_PER_DASHBOARD = 10
MAX_NAME_LENGTH = 60


class DashboardView(BaseModel):
    """One view of a dashboard (REQ-045 §2.1)."""

    view_id: str
    #: ``None``: the client shows its localised default name.
    name: str | None = None
    #: Counts the writes of this view; 0 while it was only derived, never stored (§3.2).
    revision: int = Field(default=0, ge=0)
    #: ``None``: the default of the user's experience level, also once stored (§3.5).
    layout: DashboardLayout | None = None


class UserDashboard(BaseModel):
    """A personal dashboard of one user in one tenant (REQ-045 §2.1); the list order is the view order."""

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str
    user_key: str
    schema_version: int = DASHBOARD_SCHEMA_VERSION
    name: str | None = None
    order: int = 0
    is_default: bool = False
    views: list[DashboardView] = Field(min_length=1)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @field_validator("views")
    @classmethod
    def _unique_view_ids(cls, views: list[DashboardView]) -> list[DashboardView]:
        if len({view.view_id for view in views}) != len(views):
            raise ValueError("view_id values of a dashboard must be unique")
        return views

    def view(self, view_id: str) -> DashboardView | None:
        return next((view for view in self.views if view.view_id == view_id), None)
