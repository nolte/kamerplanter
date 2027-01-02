"""The plant event index (REQ-055 §11): what happened to a plant, derived from the documents that record it.

Every payload field carries one of three classes (PS-EVT-014): ``public_safe`` may enter a public projection,
``optional`` only with an opt-in per field, ``never`` stays internal. Free text of a source is not copied into an
event; whoever shows it reads it through ``source_ref``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.common.enums import (
    DiaryEntryType,
    EventActorKind,
    EventOrigin,
    EventVisibility,
    HarvestType,
    MilestoneKind,
    PestPressureLevel,
    PhaseEventLabel,
    PlantEventType,
    PropagationMethod,
    PropagationRole,
    TerminationCause,
    TerminationType,
)

MAX_EVENT_ATTACHMENTS = 5


class FieldClass(StrEnum):
    """PS-EVT-014 — whether a payload field may ever leave the garden."""

    PUBLIC_SAFE = "public_safe"
    OPTIONAL = "optional"
    NEVER = "never"


class EventPayload(BaseModel):
    """Base of the payload models. ``FIELD_CLASSES`` names the class of every field, no more and no less."""

    model_config = ConfigDict(extra="forbid")

    FIELD_CLASSES: ClassVar[Mapping[str, FieldClass]] = {}


class EmptyPayload(EventPayload):
    """An event whose type and time say everything there is to say."""


class PhaseChangedPayload(EventPayload):
    to_phase_label: str = Field(max_length=200)
    label: PhaseEventLabel | None = None
    phase_key: str | None = None
    is_premature: bool = False

    FIELD_CLASSES = {
        "to_phase_label": FieldClass.PUBLIC_SAFE,
        "label": FieldClass.PUBLIC_SAFE,
        "phase_key": FieldClass.NEVER,
        "is_premature": FieldClass.NEVER,
    }


class WateredPayload(EventPayload):
    #: Of the whole watering, not of this plant.
    total_volume_liters: float | None = None

    FIELD_CLASSES = {"total_volume_liters": FieldClass.NEVER}


class FertilizedPayload(EventPayload):
    #: Of the whole application, not of this plant.
    total_volume_liters: float | None = None
    fertilizer_keys: list[str] = Field(default_factory=list)

    FIELD_CLASSES = {"total_volume_liters": FieldClass.NEVER, "fertilizer_keys": FieldClass.NEVER}


class CareDonePayload(EventPayload):
    care_category: str = Field(max_length=100)

    FIELD_CLASSES = {"care_category": FieldClass.OPTIONAL}


class MovedPayload(EventPayload):
    from_slot_key: str | None = None
    to_slot_key: str | None = None

    FIELD_CLASSES = {"from_slot_key": FieldClass.NEVER, "to_slot_key": FieldClass.NEVER}


class MeasuredPayload(EventPayload):
    """The measurements REQ-055 §11.2 names; the open rest of the diary's measurements stays in the entry."""

    height_cm: float | None = None
    leaf_count: float | None = None
    leaf_length_cm: float | None = None
    stem_diameter_mm: float | None = None
    count: float | None = None

    FIELD_CLASSES = {
        "height_cm": FieldClass.OPTIONAL,
        "leaf_count": FieldClass.OPTIONAL,
        "leaf_length_cm": FieldClass.OPTIONAL,
        "stem_diameter_mm": FieldClass.OPTIONAL,
        "count": FieldClass.OPTIONAL,
    }


class MilestonePayload(MeasuredPayload):
    milestone_kind: MilestoneKind | None = None

    FIELD_CLASSES = {**MeasuredPayload.FIELD_CLASSES, "milestone_kind": FieldClass.OPTIONAL}


class JournalPayload(EventPayload):
    entry_type: DiaryEntryType

    FIELD_CLASSES = {"entry_type": FieldClass.NEVER}


class PestDetectedPayload(EventPayload):
    #: The taxon name of a detection; never what a person typed.
    pest_name: str | None = Field(default=None, max_length=300)
    pest_keys: list[str] = Field(default_factory=list)
    pressure_level: PestPressureLevel | None = None
    confidence: float | None = None

    FIELD_CLASSES = {
        "pest_name": FieldClass.OPTIONAL,
        "pest_keys": FieldClass.NEVER,
        "pressure_level": FieldClass.NEVER,
        "confidence": FieldClass.NEVER,
    }


class DiseaseDetectedPayload(EventPayload):
    #: The class label of the diagnosis model; never what a person typed.
    label: str | None = Field(default=None, max_length=300)
    disease_keys: list[str] = Field(default_factory=list)
    pressure_level: PestPressureLevel | None = None
    confidence: float | None = None

    FIELD_CLASSES = {
        "label": FieldClass.OPTIONAL,
        "disease_keys": FieldClass.NEVER,
        "pressure_level": FieldClass.NEVER,
        "confidence": FieldClass.NEVER,
    }


class TreatmentAppliedPayload(EventPayload):
    treatment_key: str | None = None

    FIELD_CLASSES = {"treatment_key": FieldClass.NEVER}


class HarvestedPayload(EventPayload):
    harvest_type: HarvestType | None = None
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=20)

    FIELD_CLASSES = {
        "harvest_type": FieldClass.OPTIONAL,
        "quantity": FieldClass.OPTIONAL,
        "unit": FieldClass.OPTIONAL,
    }


class PropagatedPayload(EventPayload):
    method: PropagationMethod
    role: PropagationRole

    FIELD_CLASSES = {"method": FieldClass.PUBLIC_SAFE, "role": FieldClass.OPTIONAL}


class RemovedPayload(EventPayload):
    termination_type: TerminationType | None = None
    termination_cause: TerminationCause | None = None

    FIELD_CLASSES = {"termination_type": FieldClass.OPTIONAL, "termination_cause": FieldClass.NEVER}


#: The payload model of every event type; ``test_plant_event_model.py`` holds it against the enum.
PAYLOAD_MODELS: Mapping[PlantEventType, type[EventPayload]] = {
    PlantEventType.PLANTED: EmptyPayload,
    PlantEventType.PHASE_CHANGED: PhaseChangedPayload,
    PlantEventType.WATERED: WateredPayload,
    PlantEventType.FERTILIZED: FertilizedPayload,
    PlantEventType.CARE_DONE: CareDonePayload,
    PlantEventType.REPOTTED: EmptyPayload,
    PlantEventType.PRUNED: EmptyPayload,
    PlantEventType.MOVED: MovedPayload,
    PlantEventType.NEW_LEAF: MeasuredPayload,
    PlantEventType.FLOWER: MeasuredPayload,
    PlantEventType.FRUIT: MeasuredPayload,
    PlantEventType.RECOVERED: MeasuredPayload,
    PlantEventType.MILESTONE: MilestonePayload,
    PlantEventType.MEASUREMENT: MeasuredPayload,
    PlantEventType.PHOTO_ADDED: EmptyPayload,
    PlantEventType.JOURNAL_ENTRY: JournalPayload,
    PlantEventType.PROBLEM_NOTED: EmptyPayload,
    PlantEventType.PEST_DETECTED: PestDetectedPayload,
    PlantEventType.DISEASE_DETECTED: DiseaseDetectedPayload,
    PlantEventType.TREATMENT_APPLIED: TreatmentAppliedPayload,
    PlantEventType.HARVESTED: HarvestedPayload,
    PlantEventType.PROPAGATED: PropagatedPayload,
    PlantEventType.REMOVED: RemovedPayload,
}

#: The same classes for the texts of a source that no event holds (PS-EVT-014, PS-PRI-002).
SOURCE_TEXT_CLASSES: Mapping[str, FieldClass] = {
    "title": FieldClass.OPTIONAL,
    "caption": FieldClass.OPTIONAL,
    "text": FieldClass.NEVER,
    "note": FieldClass.NEVER,
}


class PlantEventActor(BaseModel):
    """Who acted. ``label`` is a name the source holds for a person without an account here."""

    kind: EventActorKind
    user_key: str | None = None
    label: str | None = Field(default=None, max_length=200)


class PlantEventSource(BaseModel):
    """The document an event comes from. ``changed_at`` only where the source is the plant itself (``moved``)."""

    model_config = ConfigDict(frozen=True)

    collection: str = Field(min_length=1)
    key: str = Field(min_length=1)
    changed_at: str | None = None


#: The events a diary entry can be: the only ones whose source has a title, and with ``photo_added`` the only ones
#: with photos of the plant.
DIARY_EVENT_TYPES: frozenset[PlantEventType] = frozenset(
    {
        PlantEventType.NEW_LEAF,
        PlantEventType.FLOWER,
        PlantEventType.FRUIT,
        PlantEventType.RECOVERED,
        PlantEventType.MILESTONE,
        PlantEventType.MEASUREMENT,
        PlantEventType.JOURNAL_ENTRY,
        PlantEventType.PROBLEM_NOTED,
    }
)


def disclosable_fields(event_type: PlantEventType) -> frozenset[str]:
    """What a garden can release for a kind of event (PS-SOC-005): its ``optional`` fields, and those of its source."""
    texts = {"title", "caption"} if event_type in DIARY_EVENT_TYPES else set()
    if event_type is PlantEventType.PHOTO_ADDED:
        texts = {"caption"}
    classes = {**PAYLOAD_MODELS[event_type].FIELD_CLASSES, **{name: SOURCE_TEXT_CLASSES[name] for name in texts}}
    return frozenset(name for name, field_class in classes.items() if field_class == FieldClass.OPTIONAL)


#: Milestones and photos: what appears at once when somebody records it themselves (PS-SOC-004a).
_OWN_ACTION_TYPES: frozenset[PlantEventType] = frozenset(
    {
        PlantEventType.PHOTO_ADDED,
        PlantEventType.NEW_LEAF,
        PlantEventType.FLOWER,
        PlantEventType.FRUIT,
        PlantEventType.RECOVERED,
        PlantEventType.MILESTONE,
    }
)


def is_photo_or_milestone(event_type: PlantEventType, payload: Mapping[str, Any]) -> bool:
    """PS-SOC-004a: also a diary entry of the kind "photo". A photo beside a note or a problem belongs to that entry."""
    # By value: a stored event names its type as a plain string.
    is_photo_entry = event_type == PlantEventType.JOURNAL_ENTRY and payload.get("entry_type") == DiaryEntryType.PHOTO
    return event_type in _OWN_ACTION_TYPES or is_photo_entry


#: Events told after the fact. Permanent, like ``recovered_by_reconcile``: an edit of the source leaves both.
RETOLD_ORIGINS: frozenset[EventOrigin] = frozenset({EventOrigin.BACKFILL, EventOrigin.IMPORT})


class PlantEvent(BaseModel):
    """One line of a plant's timeline (REQ-055 §11.1). Written by the recorder only."""

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = Field(min_length=1)
    plant_instance_key: str = Field(min_length=1)
    event_type: PlantEventType
    occurred_at: datetime
    recorded_at: datetime
    origin: EventOrigin
    actor: PlantEventActor
    source_ref: PlantEventSource
    #: The slot or bed that brought the plant in; ``None`` where the source names the plant. Internal, never shown.
    place_key: str | None = None
    #: The level somebody chose for this one event, and only with ``visibility_set_by_hand``; otherwise the rules of the
    #: profile decide (``EventVisibilityEngine``).
    visibility: EventVisibility = EventVisibility.INTERNAL
    visibility_set_by_hand: bool = False
    #: Somebody signed in recorded their own photo or milestone while the profile was shared (PS-SOC-004a). It names
    #: nobody; an edit by somebody else that adds a photo takes it back.
    released_by_own_action: bool = False
    #: Recorded while the profile was paused, blocked or in the archive (PS-SOC-004a): only a level chosen by hand shows
    #: it, also once the profile is active again.
    waits_for_release: bool = False
    #: The hints somebody has answered for (PS-SOC-072), each as kind and digest of the text: ``TextFinding.answer``.
    checked_texts: list[str] = Field(default_factory=list)
    #: The fields whose text named somebody who has left (``DepartingNameService``): each needs a confirmation.
    held_texts: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    attachment_ids: list[str] = Field(default_factory=list, max_length=MAX_EVENT_ATTACHMENTS)
    aggregated_into: str | None = None
    source_deleted_at: datetime | None = None
    payload_version: int = Field(default=1, ge=1)
    recovered_by_reconcile: bool = False
    evaluated_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @property
    def never_posts(self) -> bool:
        """Whether no post may ever come from this event, not even a draft (PS-SOC-023)."""
        return self.recovered_by_reconcile or self.origin in RETOLD_ORIGINS

    @model_validator(mode="after")
    def _payload_fits_the_type(self) -> Self:
        self.payload = PAYLOAD_MODELS[self.event_type](**self.payload).model_dump(mode="json")
        return self


def as_event_time(value: Any) -> datetime | None:
    """A stored instant or calendar day as an aware UTC datetime (a day is its midnight); ``None`` if unreadable."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    return None


class NamedBefore(BaseModel):
    """Whom the source meant before an edit."""

    target_keys: list[str]
    place_keys: list[str]


class EventDraft(BaseModel):
    """What one source document says, before its plants are resolved."""

    source: PlantEventSource
    event_type: PlantEventType
    occurred_at: datetime
    origin: EventOrigin = EventOrigin.UNKNOWN
    actor: PlantEventActor = Field(default_factory=lambda: PlantEventActor(kind=EventActorKind.UNKNOWN))
    payload: dict[str, Any] = Field(default_factory=dict)
    #: Payload fields that differ between the plants of the source, by plant key.
    payload_by_plant: dict[str, dict[str, Any]] = Field(default_factory=dict)
    attachment_ids: list[str] = Field(default_factory=list)
    #: The tenant the source states; ``None`` where the source has none and the plant decides.
    tenant_key: str | None = None
    #: The plants the source names.
    target_keys: list[str] = Field(default_factory=list)
    #: Slots and beds that stand for the plants in them; they count only while no target is a plant (PS-EVT-020).
    slot_keys: list[str] = Field(default_factory=list)
    location_keys: list[str] = Field(default_factory=list)
    #: What the source named before this edit; ``None`` where that is not known.
    before: NamedBefore | None = None
    #: A watering that may be the answer to a fertilizing reminder: an edit leaves such an event a fertilizing.
    may_be_fertilizing: bool = False
    #: An edit: raises the version of the events there are and adds none to a source that has none.
    is_edit: bool = False
    #: The source is the authority on who acted, also when it names nobody (any more): an edit then clears the actor.
    states_actor: bool = False
    #: Found by the reconciliation, not recorded when it happened (PS-EVT-023).
    recovered_by_reconcile: bool = False
    #: The person who acted is the one signed in to this request.
    is_own_action: bool = False

    @field_validator("attachment_ids")
    @classmethod
    def _at_most_five(cls, value: list[str]) -> list[str]:
        return value[:MAX_EVENT_ATTACHMENTS]

    @property
    def names_plants(self) -> bool:
        return bool(self.target_keys or self.slot_keys or self.location_keys)

    @property
    def place_keys(self) -> list[str]:
        return [*self.slot_keys, *self.location_keys]


@dataclass(frozen=True)
class EventRemoval:
    """The source (or this one event type or plant of it) is gone."""

    collection: str
    key: str
    event_type: PlantEventType | None = None
    plant_key: str | None = None


@dataclass(frozen=True)
class EventRepoint:
    """The events of ``old`` go on under ``new`` (a correction replaces its predecessor)."""

    old: PlantEventSource
    new: PlantEventSource


@dataclass(frozen=True)
class EventAttribution:
    """Who did it, learned from another document than the source."""

    source: PlantEventSource
    origin: EventOrigin
    actor: PlantEventActor


@dataclass
class EventPlan:
    """What the recorder writes for a batch of source changes."""

    repoints: list[EventRepoint] = field(default_factory=list)
    drafts: list[EventDraft] = field(default_factory=list)
    removals: list[EventRemoval] = field(default_factory=list)
    attributions: list[EventAttribution] = field(default_factory=list)
    #: Sources that could not be read, with the error; the others are recorded.
    unreadable: list[tuple[str, Exception]] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.repoints or self.drafts or self.removals or self.attributions)
