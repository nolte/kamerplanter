from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.plant_identities.schemas import ConfirmedHint
from app.common.enums import EventActorKind, EventHiddenReason, EventOrigin, EventVisibility, PlantEventType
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
    visibility: EventVisibility = Field(
        description="Who may see the event: the level chosen for it, or what the rules of the profile give it. "
        "`followers` is stored and acts like `internal` until an account is linked."
    )
    visibility_set_by_hand: bool = Field(description="Whether somebody chose `visibility` for this one event.")
    effective_visibility: EventVisibility = Field(
        description="`public` exactly when the profile shows the event to people outside the garden, else `internal`. "
        "On an `unlisted` profile these are the people with the link."
    )
    hidden_because: EventHiddenReason | None = Field(
        description="Why a `public` event is not shown: `profile` (there is none, or only the garden sees it) or "
        "`date` (the profile does not say since or until when the plant was there). `waiting`, with `visibility` "
        "`internal`: it was recorded while the profile was paused, blocked or archived, and appears once somebody "
        "releases it. `null` otherwise."
    )
    source_ref: TimelineSourceResponse | None = Field(description="`null` when the record no longer exists.")
    title: str | None = Field(description="Title of the diary entry the event comes from, read from that entry.")
    payload: dict[str, Any] = Field(
        description="Details by event type (e.g. `to_phase_label`, `height_cm`); fields without a value are left out."
    )


class TimelineEventDetailResponse(TimelineEventResponse):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "01JTD3M8Q4V7X2B9K6N5R0HZWE",
                    "event_type": "new_leaf",
                    "occurred_at": "2026-05-04T09:30:00Z",
                    "origin": "user",
                    "actor": {"kind": "user", "is_me": True, "name": None},
                    "visibility": "public",
                    "visibility_set_by_hand": True,
                    "effective_visibility": "public",
                    "hidden_because": None,
                    "source_ref": {"collection": "plant_diary_entries", "key": "4711"},
                    "title": "Das fünfte Blatt",
                    "payload": {"leaf_length_cm": 24.0},
                    "withheld_texts": [],
                }
            ]
        }
    )

    withheld_texts: list[str] = Field(
        description="Released texts the profile leaves out, because of a hint nobody has confirmed: `title`, "
        "`caption`, `pest_name`, `label`. Choosing `public` again asks about them."
    )


class EventVisibilityChange(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"visibility": "public"}]})

    visibility: EventVisibility | None = Field(
        description="Wins over the rule for this kind of event, in both directions; `null` leaves the event to the "
        "rule again. Any level is stored, also one above that of the profile."
    )
    confirm_hints: list[ConfirmedHint] = Field(
        default_factory=list,
        max_length=100,
        description="The entries of a 409 `identity.text_hints`, to keep the texts as they are.",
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


def _fields(entry: TimelineEntry) -> dict[str, Any]:
    source, standing = entry.source_ref, entry.standing
    return dict(
        key=entry.key,
        event_type=entry.event_type,
        occurred_at=entry.occurred_at,
        origin=entry.origin,
        actor=TimelineActorResponse(kind=entry.actor.kind, is_me=entry.actor.is_me, name=entry.actor.name),
        visibility=standing.visibility,
        visibility_set_by_hand=standing.set_by_hand,
        effective_visibility=standing.effective,
        hidden_because=standing.hidden_because,
        source_ref=None if source is None else TimelineSourceResponse(collection=source.collection, key=source.key),
        title=entry.title,
        payload=entry.payload,
    )


def timeline_page_to_response(page: TimelinePage) -> TimelinePageResponse:
    return TimelinePageResponse(
        items=[TimelineEventResponse(**_fields(entry)) for entry in page.items], next_cursor=page.next_cursor
    )


def timeline_event_to_response(entry: TimelineEntry) -> TimelineEventDetailResponse:
    return TimelineEventDetailResponse(**_fields(entry), withheld_texts=entry.withheld_texts)
