"""What backfilling and reconciling the events of one plant reads and writes (REQ-055 §10.2, F-26)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from app.common.enums import PlantEventType
from app.domain.models.plant_event import EventDraft

type Document = Mapping[str, Any]
#: Collection and key.
type DocumentRef = tuple[str, str]


@dataclass(frozen=True)
class StoredEvent:
    """An event the plant has, with its source as it is now (``None``: deleted)."""

    event: Document
    source: Document | None

    @property
    def source_ref(self) -> DocumentRef:
        return str(self.event["source_ref"]["collection"]), str(self.event["source_ref"]["key"])

    @property
    def is_hidden(self) -> bool:
        return self.event.get("source_deleted_at") is not None


@dataclass(frozen=True)
class PlantHistory:
    """Everything stored about one plant that an event can come from, and the events it has."""

    plant: Document
    events: list[StoredEvent]
    #: The source documents, and the care lines and confirmations that explain them.
    documents: Mapping[DocumentRef, Document]
    #: Of the keys in ``plant_keys`` that may be slots: those that are plants.
    plants_named: frozenset[str] = frozenset()

    @property
    def is_complete(self) -> bool:
        """The backfill writes ``planted`` last, the recorder when the plant is created (PS-EVT-006)."""
        return any(stored.event["event_type"] == PlantEventType.PLANTED for stored in self.events)


@dataclass(frozen=True)
class RecalledEvent:
    """An event the plant lacks. It is written only while the source still has ``revision``."""

    draft: EventDraft
    revision: str
    place_key: str | None = None


@dataclass(frozen=True)
class EventCorrection:
    """What an edit of the source changed on its event and the recorder missed."""

    event_key: str
    event_revision: str
    source: DocumentRef
    revision: str
    changes: dict[str, Any]


@dataclass(frozen=True)
class EventWithdrawal:
    """A visible event whose source is gone (``revision`` is ``None``) or records nothing any more."""

    event_key: str
    event_revision: str
    revision: str | None


@dataclass
class Recall:
    """The difference between what the sources say and the events there are."""

    missing: list[RecalledEvent] = field(default_factory=list)
    corrections: list[EventCorrection] = field(default_factory=list)
    withdrawn: list[EventWithdrawal] = field(default_factory=list)
    #: Sources that cannot be told to concern the plant, or to be an event (PS-EVT-021, PS-EVT-022).
    left_out: int = 0
    #: Sources that could not be read, by collection.
    unreadable: list[tuple[str, Exception]] = field(default_factory=list)

    @property
    def is_settled(self) -> bool:
        return not (self.missing or self.corrections or self.withdrawn)


@dataclass(frozen=True)
class BackfillPreview:
    """What a run would add, counted without writing (PS-ACC-014)."""

    total: int
    by_type: dict[PlantEventType, int]
    left_out: int


@dataclass(frozen=True)
class BackfillResult:
    """What one run did. ``completed`` is false when the sources kept changing: the next night goes on."""

    added: int = 0
    corrected: int = 0
    withdrawn: int = 0
    unreadable: int = 0
    completed: bool = False
