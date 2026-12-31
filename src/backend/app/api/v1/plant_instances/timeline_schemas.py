from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.common.enums import EventActorKind, EventOrigin, EventVisibility, PlantEventType
from app.domain.models.plant_timeline import TimelineEntry, TimelinePage


class TimelineActorResponse(BaseModel):
    kind: EventActorKind = Field(description="What acted; `unknown` when the source does not say.")
    is_me: bool = Field(description="Whether the calling account acted.")
    name: str | None = Field(
        description=(
            "Display name of the other member, or the name noted for a person without an account. `null` when nobody "
            "is named or the caller may not see it: viewers and growers of a commercial organisation "
            "or of one without any `organization_kind` (`unknown_legacy` shows names), service accounts, and always "
            "for someone who left the garden."
        )
    )


class TimelineSourceResponse(BaseModel):
    collection: str = Field(description="Collection of the record the event comes from, e.g. `plant_diary_entries`.")
    key: str = Field(description="Document key of that record.")


class TimelineEventResponse(BaseModel):
    key: str = Field(description="Key of the event.")
    event_type: PlantEventType
    occurred_at: datetime = Field(
        description="When it happened. A source that knows only the day is midnight UTC of that day."
    )
    origin: EventOrigin = Field(description="Who or what caused it; `unknown` when the source does not say.")
    actor: TimelineActorResponse
    visibility: EventVisibility = Field(description="Who may see the event; everything is `internal` so far.")
    source_ref: TimelineSourceResponse | None = Field(description="`null` when the record no longer exists.")
    title: str | None = Field(description="Title of the diary entry the event comes from, read from that entry.")
    payload: dict[str, Any] = Field(
        description="Details by event type (e.g. `to_phase_label`, `height_cm`); fields without a value are left out."
    )


class TimelinePageResponse(BaseModel):
    items: list[TimelineEventResponse]
    next_cursor: str | None = Field(description="Pass it as `cursor` for the next page; `null` on the last one.")


class TimelineBackfillResponse(BaseModel):
    """The answer to a started run, or with ``dry_run`` the count of what it would add."""

    dry_run: bool
    total: int | None = Field(default=None, description="Events a run would add; only with `dry_run`.")
    by_type: dict[PlantEventType, int] | None = Field(
        default=None, description="The same by event type; only with `dry_run`."
    )
    left_out: int | None = Field(
        default=None,
        description="Records that cannot be told to concern this plant, or to be an event; only with `dry_run`.",
    )


def _event(entry: TimelineEntry) -> TimelineEventResponse:
    source = entry.source_ref
    return TimelineEventResponse(
        key=entry.key,
        event_type=entry.event_type,
        occurred_at=entry.occurred_at,
        origin=entry.origin,
        actor=TimelineActorResponse(kind=entry.actor.kind, is_me=entry.actor.is_me, name=entry.actor.name),
        visibility=entry.visibility,
        source_ref=None if source is None else TimelineSourceResponse(collection=source.collection, key=source.key),
        title=entry.title,
        payload=entry.payload,
    )


def timeline_page_to_response(page: TimelinePage) -> TimelinePageResponse:
    return TimelinePageResponse(items=[_event(entry) for entry in page.items], next_cursor=page.next_cursor)
