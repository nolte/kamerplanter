from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from pydantic.config import JsonDict

from app.domain.models.user_dashboard import DashboardView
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
