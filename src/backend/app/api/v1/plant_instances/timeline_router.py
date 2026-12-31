"""REQ-055 §23.3 — the timeline of a plant (F-27). Read-only: an event comes from its source (PS-EVT-003)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.v1.plant_instances.timeline_schemas import TimelinePageResponse, timeline_page_to_response
from app.common.auth import get_current_tenant, get_current_user
from app.common.datetimes import utc_range
from app.common.dependencies import get_plant_timeline_service
from app.common.enums import EventOrigin, PlantEventType
from app.common.openapi_responses import NOT_FOUND_RESPONSE, VALIDATION_RESPONSE
from app.domain.models.plant_timeline import TIMELINE_CURSOR_PATTERN, TimelineCursor, TimelineFilter
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User, allows_interactive_auth
from app.domain.services.plant_timeline_service import PlantTimelineService

router = APIRouter(
    prefix="/plant-instances/{key}/timeline",
    tags=["plant-timeline"],
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_RESPONSE},
)


@router.get("", response_model=TimelinePageResponse, summary="List what happened to a plant, newest first")
def list_plant_timeline(
    key: Annotated[str, Path(description="Document key of the plant instance.")],
    cursor: str | None = Query(
        None, pattern=TIMELINE_CURSOR_PATTERN, description="`next_cursor` of the previous page; opaque."
    ),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of events to return (1-200)."),
    event_types: list[PlantEventType] = Query(
        default=[], max_length=50, description="Only these event types; repeat the parameter for several."
    ),
    origins: list[EventOrigin] = Query(
        default=[], max_length=20, description="Only these origins; repeat the parameter for several."
    ),
    occurred_from: datetime | None = Query(
        None,
        alias="from",
        description="`occurred_at` from (inclusive). Send your UTC offset: a record of a day is compared by day.",
    ),
    occurred_to: datetime | None = Query(
        None,
        alias="to",
        description="`occurred_at` until (inclusive), read like `from`.",
    ),
    ctx: TenantContext = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    service: PlantTimelineService = Depends(get_plant_timeline_service),
) -> TimelinePageResponse:
    """The events of one plant, newest first; every member of the garden may read them.

    An event whose record was deleted is left out. Events are recorded since the event index exists: a plant that is
    older may have records (diary, waterings, phases) that are not in this list.
    """
    start, end = utc_range(occurred_from, occurred_to)
    page = service.list_events(
        key,
        TimelineFilter(event_types=event_types, origins=origins, occurred_from=start, occurred_to=end),
        viewer=ctx,
        viewer_is_service_account=not allows_interactive_auth(user),
        limit=limit,
        cursor=TimelineCursor.decode(cursor) if cursor is not None else None,
    )
    return timeline_page_to_response(page)
