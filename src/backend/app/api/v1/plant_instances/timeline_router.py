"""REQ-055 §23.3 — the timeline of a plant (F-27) and its backfill (F-26). Events come from their source."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request, Response, status

from app.api.v1.auth.router import limiter, tenant_rate_limit_key, user_rate_limit_key
from app.api.v1.plant_identities.schemas import IDENTITY_CHANGES, confirmed_findings
from app.api.v1.plant_instances.timeline_schemas import (
    EventVisibilityChange,
    TimelineBackfillResponse,
    TimelineEventDetailResponse,
    TimelinePageResponse,
    timeline_event_to_response,
    timeline_page_to_response,
)
from app.common.auth import get_budgeted_tenant, get_current_tenant, get_current_user, require_permission
from app.common.datetimes import utc_range
from app.common.dependencies import (
    get_plant_event_backfill_service,
    get_plant_profile_event_service,
    get_plant_timeline_service,
)
from app.common.enums import EventOrigin, PlantEventType
from app.common.openapi_responses import CONFLICT_RESPONSE, FORBIDDEN_RESPONSE, NOT_FOUND_RESPONSE, VALIDATION_RESPONSE
from app.config.settings import settings
from app.core.permissions import Action, ResourceType
from app.domain.models.plant_timeline import TIMELINE_CURSOR_PATTERN, TimelineCursor, TimelineFilter
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User, allows_interactive_auth
from app.domain.services.plant_event_backfill_service import PlantEventBackfillService
from app.domain.services.plant_profile_event_service import PlantProfileEventService
from app.domain.services.plant_timeline_service import PlantTimelineService

router = APIRouter(
    prefix="/plant-instances/{key}/timeline",
    tags=["plant-timeline"],
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_RESPONSE},
)


PlantKey = Annotated[str, Path(description="Document key of the plant instance.")]
EventKey = Annotated[str, Path(max_length=254, description="`key` of the event in the timeline of this plant.")]


@router.get("", response_model=TimelinePageResponse, summary="List what happened to a plant, newest first")
def list_plant_timeline(
    key: Annotated[str, Path(description="Document key of the plant instance.")],
    background_tasks: BackgroundTasks,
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
    backfill: PlantEventBackfillService = Depends(get_plant_event_backfill_service),
) -> TimelinePageResponse:
    """The events of one plant, newest first; every member of the garden may read them.

    An event whose record was deleted is left out. Events are recorded since the event index exists. For a plant that
    is older, the first call (once a day) queues a background run that adds its earlier records; this call writes
    nothing, and the events appear once the run is done.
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
    if cursor is None:
        # After the response is sent: an unreachable broker costs the reader nothing (PS-EVT-006).
        background_tasks.add_task(backfill.on_timeline_opened, key, tenant_key=ctx.tenant_key)
    return timeline_page_to_response(page)


@router.get("/events/{event_key}", response_model=TimelineEventDetailResponse, summary="Read one event of a plant")
def get_plant_event(
    key: PlantKey,
    event_key: EventKey,
    ctx: TenantContext = Depends(get_current_tenant),
    user: User = Depends(get_current_user),
    service: PlantTimelineService = Depends(get_plant_timeline_service),
) -> TimelineEventDetailResponse:
    """Every member. 404 `event.not_found` for an event of another plant or garden as for one that does not exist."""
    entry = service.get_event(key, event_key, viewer=ctx, viewer_is_service_account=not allows_interactive_auth(user))
    return timeline_event_to_response(entry)


@router.patch(
    "/events/{event_key}",
    response_model=TimelineEventDetailResponse,
    summary="Choose who may see one event of a plant",
    responses={**FORBIDDEN_RESPONSE, **CONFLICT_RESPONSE},
)
@limiter.shared_limit(settings.rate_limit_identity_changes, scope=IDENTITY_CHANGES, key_func=user_rate_limit_key)
def change_plant_event_visibility(
    request: Request,
    response: Response,
    key: PlantKey,
    event_key: EventKey,
    body: EventVisibilityChange,
    ctx: TenantContext = Depends(require_permission(ResourceType.SOCIAL, Action.UPDATE)),
    user: User = Depends(get_current_user),
    service: PlantTimelineService = Depends(get_plant_timeline_service),
    profile_events: PlantProfileEventService = Depends(get_plant_profile_event_service),
) -> TimelineEventDetailResponse:
    """Growers and leads. Nothing else of an event can be changed: a correction belongs into its source.

    A level above that of the profile is no error: `effective_visibility` says what applies, and the chosen level does
    once the profile is shared. Events added after the fact (`backfill`, `import`) appear only this way.

    404 `event.not_found` as when reading. 409 `identity.text_hints` for `public`, when a text of the event that the
    rules release may say too much; it uses the same budget as the other changes of a profile. Another 409 for a level
    above `internal` when the plant has no profile, or when the profile or the photos of the event changed meanwhile:
    nothing is stored.
    """
    profile_events.set_visibility(
        key,
        event_key,
        body.visibility,
        confirm_hints=confirmed_findings(body.confirm_hints),
        tenant_key=ctx.tenant_key,
    )
    entry = service.get_event(key, event_key, viewer=ctx, viewer_is_service_account=not allows_interactive_auth(user))
    return timeline_event_to_response(entry)


#: How FastAPI spells a true query parameter.
_TRUE = frozenset({"1", "true", "t", "yes", "y", "on"})


def _is_preview(request: Request) -> bool:
    """A preview writes nothing: it neither uses the garden's budget of runs nor needs any of it left."""
    return request.query_params.get("dry_run", "").lower() in _TRUE


@router.post(
    "/backfill",
    response_model=TimelineBackfillResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Add the earlier records of a plant to its timeline",
    responses={
        200: {"model": TimelineBackfillResponse, "description": "`dry_run=true`: what a run would add."},
        **FORBIDDEN_RESPONSE,
        **CONFLICT_RESPONSE,
    },
)
@limiter.limit(settings.rate_limit_timeline_backfill_requests, key_func=user_rate_limit_key)
@limiter.limit(settings.rate_limit_timeline_backfill, key_func=tenant_rate_limit_key, exempt_when=_is_preview)
def backfill_plant_timeline(
    request: Request,
    response: Response,
    key: Annotated[str, Path(description="Document key of the plant instance.")],
    dry_run: bool = Query(False, description="Only count what would be added; nothing is written or queued."),
    ctx: TenantContext = Depends(require_permission(ResourceType.PLANT, Action.UPDATE)),
    _budget: TenantContext = Depends(get_budgeted_tenant),
    service: PlantEventBackfillService = Depends(get_plant_event_backfill_service),
) -> TimelineBackfillResponse:
    """Growers and leads. The run reads every record of the plant and adds the events that are missing.

    409 `timeline.backfill_running` while a run for this plant is queued or at work, 429 after 20 runs an hour in one
    garden, 503 `timeline.backfill_unavailable` when no worker can be reached; nothing was started then.
    """
    if dry_run:
        response.status_code = status.HTTP_200_OK
        preview = service.preview(key, tenant_key=ctx.tenant_key)
        return TimelineBackfillResponse(
            dry_run=True, total=preview.total, by_type=preview.by_type, left_out=preview.left_out
        )
    service.start(key, tenant_key=ctx.tenant_key)
    return TimelineBackfillResponse(dry_run=False)
