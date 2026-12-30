from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.config import JsonDict

from app.domain.models.user_dashboard import (
    MAX_DASHBOARDS_PER_TENANT,
    MAX_NAME_LENGTH,
    MAX_VIEWS_PER_DASHBOARD,
    DashboardView,
)
from app.domain.models.user_preference import DashboardLayout

_LAYOUT_EXAMPLE: JsonDict = {
    "schema_version": 2,
    "widgets": [{"instance_id": "w-1", "widget_key": "harvest_forecast", "config": {"timeframe_days": 30}}],
    "placements": {"lg": [{"instance_id": "w-1", "x": 0, "y": 0, "w": 4, "h": 4}]},
}


class UserDashboardResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "first-3f1c0a9be2d44c7f8a5b6d7e8f901234",
                    "schema_version": 3,
                    "name": None,
                    "order": 0,
                    "is_default": True,
                    "views": [{"view_id": "view-1", "name": None, "revision": 1, "layout": _LAYOUT_EXAMPLE}],
                    "created_at": "2026-12-30T08:00:00Z",
                    "updated_at": "2026-12-30T08:00:00Z",
                }
            ]
        }
    )

    key: str
    schema_version: int
    name: str | None
    order: int
    is_default: bool
    views: list[DashboardView]
    created_at: datetime | None
    updated_at: datetime | None


class DashboardViewUpdate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"base_revision": 0, "layout": _LAYOUT_EXAMPLE}]})

    base_revision: int = Field(ge=0, description="The revision of the view this change was made on (REQ-045 §3.2).")
    #: Required, so that ``null`` (back to the experience-level default) is always said and never implied.
    layout: DashboardLayout | None = Field(description="The whole layout of the view; null = experience-level default.")


#: ``null``: not named, the client shows its localised default name.
_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_NAME_LENGTH)]


class DashboardViewCreate(BaseModel):
    """A new view: with the layout sent, or as a copy of a view of the same dashboard."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"name": "Balcony", "layout": _LAYOUT_EXAMPLE}]})

    name: _Name | None = None
    layout: DashboardLayout | None = Field(default=None, description="null = experience-level default.")
    copy_of: str | None = Field(default=None, min_length=1, description="The view_id to copy, instead of a layout.")

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if ("layout" in self.model_fields_set) == (self.copy_of is not None):
            raise ValueError("Send either layout or copy_of.")
        return self


class NewDashboardView(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"name": "Balcony", "layout": _LAYOUT_EXAMPLE}]})

    name: _Name | None = None
    layout: DashboardLayout | None = Field(description="null = experience-level default.")


class DashboardCreate(BaseModel):
    """A new dashboard: with the views sent, or as a copy of another one."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"name": "Greenhouse", "views": [{"name": "Overview", "layout": _LAYOUT_EXAMPLE}]}]
        }
    )

    name: _Name | None = None
    views: list[NewDashboardView] | None = Field(default=None, min_length=1, max_length=MAX_VIEWS_PER_DASHBOARD)
    copy_of: str | None = Field(default=None, min_length=1, description="The key to copy, instead of views.")
    replace_untouched: bool = Field(
        default=False,
        description="Take the place of the caller's only dashboard if it was never changed. Used by the take-over of "
        "dashboards kept in the browser.",
    )

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.views is None) == (self.copy_of is None):
            raise ValueError("Send either views or copy_of.")
        return self


class DashboardViewName(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"view_id": "view-1", "name": "Overview"}]})

    view_id: str = Field(min_length=1)
    name: _Name | None


class DashboardUpdate(BaseModel):
    """Only the fields sent are changed."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"name": "Greenhouse", "is_default": True}]})

    name: _Name | None = Field(default=None, description="null = no name of its own; leave out to keep it.")
    is_default: Literal[True] | None = Field(
        default=None, description="Makes this the default dashboard. To unset it, choose another one."
    )
    views: list[DashboardViewName] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_VIEWS_PER_DASHBOARD,
        description="Every view of the dashboard with its name, in the new order.",
    )


class DashboardOrder(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"keys": ["5d0c1f7a2b9e4c3f8a6b7d1e2f304152", "first-3f1c0a9be2d44c7f"]}]}
    )

    keys: list[str] = Field(
        min_length=1,
        max_length=MAX_DASHBOARDS_PER_TENANT,
        description="The keys of all dashboards of the caller in this tenant, in the new order.",
    )
