"""The timeline of a plant as the API shows it (REQ-055 §10, F-27): a page of the plant event index."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Self

from pydantic import BaseModel, Field

from app.common.enums import EventActorKind, EventHiddenReason, EventOrigin, EventVisibility, PlantEventType
from app.domain.models.plant_event import PAYLOAD_MODELS, FieldClass, PlantEvent, PlantEventActor, PlantEventSource

#: ``<instant in ms>.<event key>``. Opaque to a client; the bounds keep a made-up one out of the query.
TIMELINE_CURSOR_PATTERN = r"^-?\d{1,15}\.[A-Za-z0-9_\-]{1,254}$"


@dataclass(frozen=True)
class TimelineCursor:
    """The last event of a page; the next page starts after it, whatever was recorded in the meantime."""

    at_ms: int
    key: str

    @classmethod
    def of(cls, occurred_at: datetime, key: str) -> Self:
        """Milliseconds, as AQL's ``DATE_TIMESTAMP`` reads the same instant (it cuts, it does not round)."""
        since_epoch = occurred_at - datetime(1970, 1, 1, tzinfo=UTC)
        return cls(at_ms=since_epoch // timedelta(milliseconds=1), key=key)

    def encode(self) -> str:
        return f"{self.at_ms}.{self.key}"

    @classmethod
    def decode(cls, value: str) -> Self:
        if not re.match(TIMELINE_CURSOR_PATTERN, value):
            raise ValueError("not a timeline cursor")
        at_ms, _, key = value.partition(".")
        return cls(at_ms=int(at_ms), key=key)


@dataclass(frozen=True)
class TimelineFilter:
    """What to list; an empty list or ``None`` does not filter. Both bounds are inclusive.

    A bound keeps the offset it came with: an event of which only the day is known is stored as midnight in UTC and is
    compared with the bound as its clock shows it, not as an instant.
    """

    event_types: list[PlantEventType] = field(default_factory=list)
    origins: list[EventOrigin] = field(default_factory=list)
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None


def instant_text(bound: datetime | None) -> str | None:
    return bound.isoformat() if bound is not None else None


def clock_reading(bound: datetime | None) -> str | None:
    """The bound with its date and time unchanged, read as UTC: what an event known only by its day is held to."""
    return bound.replace(tzinfo=UTC).isoformat() if bound is not None else None


def shown_payload(event_type: PlantEventType, payload: Mapping[str, Any]) -> dict[str, Any]:
    """The payload fields the API sends: classed ``public_safe`` or ``optional`` and set (PS-EVT-001).

    An allowlist: a field the payload model does not name stays behind like one classed ``never``.
    """
    classes = PAYLOAD_MODELS[event_type].FIELD_CLASSES
    return {
        name: value
        for name, value in payload.items()
        if value is not None and classes.get(name) in (FieldClass.PUBLIC_SAFE, FieldClass.OPTIONAL)
    }


class TimelineRow(BaseModel):
    """A stored event with what the query joins to it. Internal: it still carries the account key."""

    key: str
    event_type: PlantEventType
    occurred_at: datetime
    recorded_at: datetime
    origin: EventOrigin
    actor: PlantEventActor
    source_ref: PlantEventSource
    visibility: EventVisibility
    visibility_set_by_hand: bool = False
    released_by_own_action: bool = False
    recovered_by_reconcile: bool = False
    waits_for_release: bool = False
    checked_texts: list[str] = Field(default_factory=list)
    held_texts: list[str] = Field(default_factory=list)
    attachment_ids: list[str] = Field(default_factory=list)
    #: As stored, not validated again: a row of an older payload model must not fail the page.
    payload: dict[str, Any] = Field(default_factory=dict)
    #: Display name of the actor's account while it is an active member of the garden.
    member_name: str | None = None
    source_exists: bool = False
    #: Title of the diary entry the event comes from, read there so a redaction holds here (PS-EVT-014).
    source_title: str | None = None


#: What a person chooses to show nothing by hand; ``None`` leaves it to the rule.
KEPT_INSIDE = (None, EventVisibility.INTERNAL)


@dataclass(frozen=True)
class EventRelease:
    """What a level above ``internal`` was given for. When any of it is no longer so, the level is not stored."""

    #: The profile it was chosen for, not one that comes later (PS-PI-019).
    profile_key: str
    #: The photos the event had (PS-SOC-004a).
    photos: Collection[str]
    #: The hints answered for; ``None`` leaves what is stored.
    checked_texts: Sequence[str] | None = None


@dataclass(frozen=True)
class ProfileEvents:
    """Events of a plant that its profile might show, and the time zone that decides their day."""

    timezone: str
    events: list[PlantEvent]


@dataclass(frozen=True)
class EventStanding:
    """Who may see an event, and why it is on the profile or not."""

    #: The level of the event: chosen by hand, or what the rules give it.
    visibility: EventVisibility = EventVisibility.INTERNAL
    set_by_hand: bool = False
    #: ``PUBLIC`` exactly when the profile shows the event to people outside the garden.
    effective: EventVisibility = EventVisibility.INTERNAL
    #: For an event everybody may see that is not shown, and for one that waits for its release.
    hidden_because: EventHiddenReason | None = None


class TimelineActor(BaseModel):
    """Who acted, as far as the reader may know (PS-EVT-007); never an account key."""

    kind: EventActorKind
    is_me: bool = False
    name: str | None = None


class TimelineEntry(BaseModel):
    key: str
    event_type: PlantEventType
    occurred_at: datetime
    origin: EventOrigin
    actor: TimelineActor
    standing: EventStanding
    source_ref: PlantEventSource | None = None
    title: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    #: Released fields that are not shown, because of a hint nobody has answered for. Only of a single event.
    withheld_texts: list[str] = Field(default_factory=list)


class TimelinePage(BaseModel):
    items: list[TimelineEntry]
    #: ``None`` on the last page.
    next_cursor: str | None = None
