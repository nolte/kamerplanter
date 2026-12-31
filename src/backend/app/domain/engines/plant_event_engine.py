"""Which plant events a batch of committed source changes means (REQ-055 §11.2, F-25).

Pure: the recorder loads what :meth:`PlantEventEngine.documents_needed` names and writes the
:class:`~app.domain.models.plant_event.EventPlan`. The one place that knows how a source document reads as an event, so
the backfill (F-26) derives the same event from the same document.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

from app.common.enums import (
    ConfirmAction,
    DiagnosisCategory,
    DiaryEntryType,
    EventActorKind,
    EventOrigin,
    MilestoneKind,
    PestFindingCategory,
    PestPressureLevel,
    PhaseEventLabel,
    PlantEventType,
    PropagationRole,
    ReminderType,
    TaskCategory,
)
from app.common.source_changes import SOURCE_COLLECTIONS, SourceAction, SourceChange
from app.domain.models.care_event import PROTOCOL_ONLY_CATEGORIES
from app.domain.models.plant_event import (
    EventAttribution,
    EventDraft,
    EventPlan,
    EventRemoval,
    EventRepoint,
    NamedBefore,
    PlantEventActor,
    PlantEventSource,
    as_event_time,
)

type Document = Mapping[str, Any]
type DocumentRef = tuple[str, str]
#: Event type, the field that dates it, the rest of the draft.
type Reading = tuple[PlantEventType, str, dict[str, Any]]

#: History entries that state where a plant or run began, not that it changed (REQ-055 §11.2).
STARTING_REASONS: frozenset[str] = frozenset({"initial", "initial_actual_state", "clonal_pup", "detach_from_run"})

#: ``transition_reason`` of the transitions Kamerplanter makes on its own (``tasks/phase_transitions.py``,
#: ``season_phase_coupler.py``). ``manual`` is a person; any other text is what a caller typed and says nothing.
_SYSTEM_REASON = re.compile(r"^(auto|season)_")

#: A migration that moved a plant to another phase of the same meaning. Nothing happened to the plant that day.
_REPAIR_REASON_PREFIX = "migration:"

#: PS-EVT-019: by the *name* of the target phase. ``bolting`` has the core role flowering and gets no label.
PHASE_LABELS: Mapping[str, PhaseEventLabel] = {
    "seedling": PhaseEventLabel.GERMINATED,
    "flowering": PhaseEventLabel.FLOWERING_STARTED,
}

_MILESTONE_TYPES: Mapping[str, PlantEventType] = {
    MilestoneKind.NEW_LEAF: PlantEventType.NEW_LEAF,
    MilestoneKind.FLOWER: PlantEventType.FLOWER,
    MilestoneKind.FRUIT: PlantEventType.FRUIT,
    MilestoneKind.RECOVERED: PlantEventType.RECOVERED,
}
_MEASUREMENTS = ("height_cm", "leaf_count", "leaf_length_cm", "stem_diameter_mm", "count")

_CARE_TYPES: Mapping[str, PlantEventType] = {
    TaskCategory.TRANSPLANT: PlantEventType.REPOTTED,
    TaskCategory.PRUNING: PlantEventType.PRUNED,
    ReminderType.REPOTTING: PlantEventType.REPOTTED,
}

_BOOKKEEPING = frozenset({"_id", "_rev", "_key", "created_at", "updated_at"})

#: Fields whose change is not an edit of what happened: bookkeeping, and what a machine adds to the record later.
#: Closing a phase rewrites ``transition_reason`` with the reason of the *next* one.
_NOT_AN_EDIT: Mapping[str, frozenset[str]] = {
    "attachments": frozenset({"quality_assessment", "renditions_failed", "client_event_id", "client_event_digest"}),
    "phase_histories": frozenset(
        {"exited_at", "actual_duration_days", "performance_score", "transition_reason", "run_transition"}
    ),
    "pest_detections": frozenset({"feedback", "image_deleted_at", "llm_explanation"}),
    "plant_diagnosis_requests": frozenset({"confirmed_labels", "inspection_key", "image_deleted_at"}),
}
_MACHINE_PREFIXES: Mapping[str, tuple[str, ...]] = {"plant_diary_entries": ("analysis", "environment")}

_PLAIN_ID = re.compile(r"^[0-9A-Za-z_\-]{1,254}$")

#: Events of the plant document itself; every other source has one event type at a time.
PLANTS = "plant_instances"
_CARE = "care_events"
_CONFIRMATIONS = "care_confirmations"
_PHOTOS = "attachments"

_UNKNOWN = PlantEventActor(kind=EventActorKind.UNKNOWN)
_SYSTEM = PlantEventActor(kind=EventActorKind.SYSTEM)
_AI = PlantEventActor(kind=EventActorKind.AI)


def _person(user_key: Any, label: Any = None) -> PlantEventActor | None:
    if user_key:
        return PlantEventActor(kind=EventActorKind.USER, user_key=user_key)
    if label:
        return PlantEventActor(kind=EventActorKind.USER, label=str(label)[:200])
    return None


def _by(person: PlantEventActor | None) -> dict[str, Any]:
    """Origin and actor of a document a person may have signed; nothing when nobody has."""
    return {} if person is None else {"origin": EventOrigin.USER, "actor": person}


def _keys(*values: Any) -> list[str]:
    """The non-empty keys of scalars and lists, in order, each once."""
    found: dict[str, None] = {}
    for value in values:
        for key in value if isinstance(value, list) else [value]:
            if key:
                found[str(key)] = None
    return list(found)


def _photo_ids(document: Document) -> list[str]:
    return [ref for ref in _keys(document.get("photo_refs") or []) if _PLAIN_ID.match(ref)]


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def other_source(care: Document) -> PlantEventSource | None:
    """The document a care line is the log line of, if that document is a source of its own."""
    reference = care.get("source_ref")
    if not isinstance(reference, Mapping):
        return None
    collection, key = reference.get("collection"), reference.get("key")
    if not key or collection not in SOURCE_COLLECTIONS or collection == _CARE:
        return None
    return PlantEventSource(collection=str(collection), key=str(key))


def _source_of_care(key: str, care: Document) -> PlantEventSource:
    return other_source(care) or PlantEventSource(collection=_CARE, key=key)


def fold_changes(changes: Sequence[SourceChange]) -> list[SourceChange]:
    """One change per document: a document created and edited in one action was created, one also deleted never was."""
    folded: dict[DocumentRef, SourceChange | None] = {}
    for change in changes:
        ref = (change.collection, change.key)
        before = folded.get(ref)
        if before is None:
            folded[ref] = change
        elif change.action is SourceAction.DELETED:
            folded[ref] = None if before.action is SourceAction.CREATED else change
        else:
            folded[ref] = SourceChange(
                change.collection, change.key, before.action, change.document, before.previous or change.previous
            )
    return [change for change in folded.values() if change is not None]


class PlantEventEngine:
    """Reads source documents as plant events."""

    # ── What the recorder has to load ─────────────────────────────────────

    def documents_needed(self, changes: Sequence[SourceChange]) -> dict[str, list[str]]:
        """Keys by collection of the documents the changes do not carry themselves."""
        at_hand = {(c.collection, c.key) for c in changes if c.document is not None}
        wanted: dict[DocumentRef, None] = {}
        for change in changes:
            if change.action is SourceAction.DELETED:
                continue
            if change.document is None:
                wanted[(change.collection, change.key)] = None
            elif change.collection == PLANTS:
                for photo in self._added_photos(change):
                    wanted[(_PHOTOS, photo)] = None
            elif change.collection == _CARE and change.document.get("supersedes_key"):
                wanted[(_CARE, str(change.document["supersedes_key"]))] = None
        needed: dict[str, list[str]] = {}
        for collection, key in wanted:
            if (collection, key) not in at_hand:
                needed.setdefault(collection, []).append(key)
        return needed

    # ── The plan ──────────────────────────────────────────────────────────

    def plan(
        self, changes: Sequence[SourceChange], documents: Mapping[DocumentRef, Document], *, now: datetime
    ) -> EventPlan:
        """The writes ``changes`` mean. ``documents`` holds what :meth:`documents_needed` asked for."""
        stored: dict[DocumentRef, Document] = dict(documents)
        stored.update({(c.collection, c.key): c.document for c in changes if c.document is not None})
        live = [c for c in changes if c.action is SourceAction.DELETED or (c.collection, c.key) in stored]

        plan = EventPlan()
        continued = self._continued_by_corrections(live, stored, plan)
        watered = self._watering_by_plant(live, stored)
        care_lines = self._care_lines_by_source(live, stored, watered)
        fertilized = self._confirmed_fertilizings(live, stored, watered)
        drafted: set[DocumentRef] = set()

        for change in live:
            ref = (change.collection, change.key)
            try:
                if change.collection == PLANTS:
                    self._plan_plant(change, stored, plan, now)
                    continue
                draft = self._draft_of(change, stored, plan, continued.get(ref), watered, now)
                if draft is None:
                    continue
                if ref in fertilized and draft.event_type is PlantEventType.WATERED:
                    draft.event_type = PlantEventType.FERTILIZED
                care = care_lines.get(ref)
                if care is not None:
                    self._complete_from_care(draft, care)
            except Exception as exc:  # noqa: BLE001 - one unreadable document must not cost the others their events
                plan.unreadable.append((change.collection, exc))
                continue
            plan.drafts.append(draft)
            drafted.add(ref)

        edited_lines = {c.key for c in live if c.collection == _CARE and c.action is SourceAction.EDITED}
        for ref, care in care_lines.items():
            if ref in drafted:
                continue
            try:
                performer = self._performer(care)
            except Exception as exc:  # noqa: BLE001 - as above
                plan.unreadable.append((_CARE, exc))
                continue
            if performer is None and care.get("_key") in edited_lines:
                # The line was redacted: its name must not live on in the event.
                performer = {"origin": EventOrigin.UNKNOWN, "actor": _UNKNOWN}
            if performer is not None:
                source = PlantEventSource(collection=ref[0], key=ref[1])
                plan.attributions.append(EventAttribution(source=source, **performer))
        return plan

    def _draft_of(
        self,
        change: SourceChange,
        stored: Mapping[DocumentRef, Document],
        plan: EventPlan,
        corrects: bool | None,
        watered: Mapping[str, DocumentRef],
        now: datetime,
    ) -> EventDraft | None:
        """The event ``change`` writes, or ``None``; what it takes back goes into ``plan``."""
        ref = (change.collection, change.key)
        if change.action is SourceAction.DELETED:
            if corrects is None:
                plan.removals.append(EventRemoval(*ref))
            return None
        document = stored[ref]
        if change.collection == _PHOTOS and change.action is SourceAction.CREATED:
            return None  # an upload belongs to no plant until a gallery or an entry names it
        if change.collection == _CARE and document.get("superseded_by_key"):
            return None  # its successor goes on with the event
        if change.action is SourceAction.EDITED and not self._is_edit(change):
            return None
        draft = self.draft(change.collection, change.key, document, now=now)
        if change.collection == _CONFIRMATIONS and self._confirmed_watering(document, watered) is not None:
            draft = None  # the watering document of the same action is the event
        if draft is None:
            if change.action is SourceAction.EDITED or corrects is not None:
                self._remove_unless_logged_elsewhere(ref, document, plan)
            return None
        draft.is_edit = corrects if corrects is not None else self._was_an_event(change, now)
        if draft.is_edit:
            self._state_before(draft, change, stored, now)
        return draft

    def _state_before(
        self, draft: EventDraft, change: SourceChange, stored: Mapping[DocumentRef, Document], now: datetime
    ) -> None:
        """What the source named before the edit; a correction replaces the line it supersedes."""
        previous = change.previous
        if change.collection == _CARE and (corrected := (change.document or {}).get("supersedes_key")):
            previous = previous or stored.get((_CARE, str(corrected)))
        former = None if previous is None else self.draft(change.collection, change.key, previous, now=now)
        if former is not None:
            draft.before = NamedBefore(target_keys=former.target_keys, place_keys=former.place_keys)
        draft.may_be_fertilizing = draft.event_type is PlantEventType.WATERED and (
            former is None or former.event_type is PlantEventType.WATERED
        )

    def _is_edit(self, change: SourceChange) -> bool:
        """Whether something a person records about the event changed; unknown (no document before) counts as yes."""
        if change.previous is None or change.document is None:
            return True
        ignored = _BOOKKEEPING | _NOT_AN_EDIT.get(change.collection, frozenset())
        machine = _MACHINE_PREFIXES.get(change.collection, ())
        return any(
            change.previous.get(name) != change.document.get(name)
            for name in change.previous.keys() | change.document.keys()
            if name not in ignored and not name.startswith(machine)
        )

    def _was_an_event(self, change: SourceChange, now: datetime) -> bool:
        """Whether an edit concerns an existing event. An inspection that only now names a pest is a new one."""
        if change.action is SourceAction.CREATED:
            return False
        if change.previous is None or change.collection == "phase_histories":
            return True
        return self.draft(change.collection, change.key, change.previous, now=now) is not None

    @staticmethod
    def _remove_unless_logged_elsewhere(ref: DocumentRef, document: Document, plan: EventPlan) -> None:
        if ref[0] == _CARE and other_source(document) is not None:
            return
        plan.removals.append(EventRemoval(*ref))

    # ── Care lines: corrections, performer, plants ────────────────────────

    def _continued_by_corrections(
        self, changes: Sequence[SourceChange], stored: Mapping[DocumentRef, Document], plan: EventPlan
    ) -> dict[DocumentRef, bool]:
        """Repoint the event of every corrected care line.

        Returns, for the old and the new source, whether there was an event to go on with.
        """
        continued: dict[DocumentRef, bool] = {}
        for change in changes:
            if change.collection != _CARE or change.action is not SourceAction.CREATED:
                continue
            care = stored[(_CARE, change.key)]
            predecessor_key = str(care.get("supersedes_key") or "")
            predecessor = stored.get((_CARE, predecessor_key))
            if predecessor is None:
                continue
            old, new = _source_of_care(predecessor_key, predecessor), _source_of_care(change.key, care)
            had_event = old.collection != _CARE or self._care_type(predecessor) is not None
            plan.repoints.append(EventRepoint(old=old, new=new))
            continued[(old.collection, old.key)] = had_event
            continued[(new.collection, new.key)] = had_event
        return continued

    @staticmethod
    def _care_lines_by_source(
        changes: Sequence[SourceChange], stored: Mapping[DocumentRef, Document], watered: Mapping[str, DocumentRef]
    ) -> dict[DocumentRef, Document]:
        """The care line written with, or corrected on, each other source."""
        lines: dict[DocumentRef, Document] = {}
        for change in changes:
            if change.collection != _CARE or change.action is SourceAction.DELETED:
                continue
            care = stored[(_CARE, change.key)]
            source = other_source(care)
            if source is None or care.get("superseded_by_key") or care.get("voided_at"):
                continue
            ref = (source.collection, source.key)
            lines[ref] = care
            if source.collection == _CONFIRMATIONS:
                watering = PlantEventEngine._confirmed_watering(stored.get(ref) or {}, watered)
                if watering is not None:
                    lines[watering] = care
        return lines

    @staticmethod
    def _watering_by_plant(
        changes: Sequence[SourceChange], stored: Mapping[DocumentRef, Document]
    ) -> dict[str, DocumentRef]:
        """The watering document of the same action, by the plants it names."""
        return {
            plant: (change.collection, change.key)
            for change in changes
            if change.collection in ("watering_events", "watering_logs") and change.action is SourceAction.CREATED
            for plant in _keys(stored[(change.collection, change.key)].get("plant_keys") or [])
        }

    @staticmethod
    def _confirmed_watering(confirmation: Document, watered: Mapping[str, DocumentRef]) -> DocumentRef | None:
        """The watering document a confirmation is about: the one it names, else that of the same action."""
        if confirmation.get("watering_log_key"):
            return "watering_logs", str(confirmation["watering_log_key"])
        if confirmation.get("reminder_type") not in (ReminderType.WATERING, ReminderType.FERTILIZING):
            return None
        return watered.get(str(confirmation.get("plant_key")))

    @staticmethod
    def _confirmed_fertilizings(
        changes: Sequence[SourceChange], stored: Mapping[DocumentRef, Document], watered: Mapping[str, DocumentRef]
    ) -> set[DocumentRef]:
        """The watering documents that answer a fertilizing reminder, whether or not they list a product."""
        return {
            watering
            for change in changes
            if change.collection == _CONFIRMATIONS and change.action is SourceAction.CREATED
            for confirmation in [stored[(_CONFIRMATIONS, change.key)]]
            if confirmation.get("reminder_type") == ReminderType.FERTILIZING
            and confirmation.get("action") == ConfirmAction.CONFIRMED
            and (watering := PlantEventEngine._confirmed_watering(confirmation, watered)) is not None
        }

    @staticmethod
    def _performer(care: Document) -> dict[str, Any] | None:
        person = _person(care.get("performed_by_user_key"), care.get("performed_by_label"))
        return _by(person) if person is not None else None

    def _complete_from_care(self, draft: EventDraft, care: Document) -> None:
        performer = self._performer(care)
        if performer is not None and draft.actor.kind is EventActorKind.UNKNOWN:
            draft.origin, draft.actor = performer["origin"], performer["actor"]
        if not draft.names_plants:
            draft.target_keys = _keys(care.get("plant_keys") or [])
            if not draft.target_keys:
                draft.location_keys = _keys(care.get("location_key"))

    # ── The plant document: planted, removed, moved, photos ───────────────

    def _plan_plant(
        self, change: SourceChange, stored: Mapping[DocumentRef, Document], plan: EventPlan, now: datetime
    ) -> None:
        if change.action is SourceAction.DELETED:
            return  # the delete takes the plant's events along in its own transaction
        plant = stored[(PLANTS, change.key)]
        if change.action is SourceAction.CREATED:
            plan.drafts.append(self._of_plant(change.key, plant, PlantEventType.PLANTED, plant.get("planted_on"), now))
            if plant.get("removed_on"):
                plan.drafts.append(self._removed(change.key, plant, now))
            return
        before = change.previous
        if before is None:
            return
        if before.get("planted_on") != plant.get("planted_on"):
            draft = self._of_plant(change.key, plant, PlantEventType.PLANTED, plant.get("planted_on"), now)
            draft.is_edit = True
            plan.drafts.append(draft)
        self._plan_removal_of_plant(change.key, plant, before, plan, now)
        slot, old_slot = plant.get("slot_key"), before.get("slot_key")
        if slot and slot != old_slot and not plant.get("removed_on"):
            moved_at = str(plant.get("updated_at") or now.isoformat())
            draft = self._of_plant(change.key, plant, PlantEventType.MOVED, moved_at, now)
            draft.source = PlantEventSource(collection=PLANTS, key=change.key, changed_at=moved_at)
            draft.payload = {"from_slot_key": old_slot, "to_slot_key": slot}
            plan.drafts.append(draft)
        for photo in self._added_photos(change):
            attachment = stored.get((_PHOTOS, photo))
            if attachment is not None:
                draft = self._photo(photo, attachment, now)
                draft.target_keys = [change.key]
                plan.drafts.append(draft)
        kept = set(_photo_ids(plant))
        plan.removals.extend(
            EventRemoval(_PHOTOS, photo, plant_key=change.key) for photo in _photo_ids(before) if photo not in kept
        )

    def _plan_removal_of_plant(
        self, key: str, plant: Document, before: Document, plan: EventPlan, now: datetime
    ) -> None:
        names = ("removed_on", "termination_type", "termination_cause")
        if all(before.get(name) == plant.get(name) for name in names):
            return
        if not plant.get("removed_on"):
            plan.removals.append(EventRemoval(PLANTS, key, event_type=PlantEventType.REMOVED))
            return
        draft = self._removed(key, plant, now)
        draft.is_edit = bool(before.get("removed_on"))
        plan.drafts.append(draft)

    def _removed(self, key: str, plant: Document, now: datetime) -> EventDraft:
        draft = self._of_plant(key, plant, PlantEventType.REMOVED, plant.get("removed_on"), now)
        draft.payload = {
            "termination_type": plant.get("termination_type"),
            "termination_cause": plant.get("termination_cause"),
        }
        return draft

    @staticmethod
    def _of_plant(key: str, plant: Document, event_type: PlantEventType, at: Any, now: datetime) -> EventDraft:
        return EventDraft(
            source=PlantEventSource(collection=PLANTS, key=key),
            event_type=event_type,
            occurred_at=as_event_time(at) or now,
            tenant_key=plant.get("tenant_key") or None,
            target_keys=[key],
        )

    @staticmethod
    def _added_photos(change: SourceChange) -> list[str]:
        if change.document is None or change.previous is None:
            return []
        had = set(_photo_ids(change.previous))
        return [photo for photo in _photo_ids(change.document) if photo not in had]

    # ── One source document as one event ──────────────────────────────────

    def draft(self, collection: str, key: str, document: Document, *, now: datetime) -> EventDraft | None:
        """What ``document`` says happened, or ``None`` when it records nothing about a plant."""
        read = {
            _PHOTOS: self._read_attachment,
            _CARE: self._read_care_event,
            _CONFIRMATIONS: self._read_confirmation,
            "feeding_events": self._read_feeding,
            "harvest_batches": self._read_harvest,
            "inspections": self._read_inspection,
            "pest_detections": self._read_pest_detection,
            "phase_histories": self._read_phase,
            "plant_diagnosis_requests": self._read_diagnosis,
            "plant_diary_entries": self._read_diary,
            "propagation_events": self._read_propagation,
            "treatment_applications": self._read_treatment,
            "watering_events": self._read_watering_event,
            "watering_logs": self._read_watering_log,
        }[collection](document)
        if read is None:
            return None
        event_type, dated, fields = read
        return EventDraft(
            source=PlantEventSource(collection=collection, key=key),
            event_type=event_type,
            occurred_at=as_event_time(document.get(dated)) or as_event_time(document.get("created_at")) or now,
            tenant_key=document.get("tenant_key") or None,
            **fields,
        )

    @staticmethod
    def _photo(key: str, attachment: Document, now: datetime) -> EventDraft:
        return EventDraft(
            source=PlantEventSource(collection=_PHOTOS, key=key),
            event_type=PlantEventType.PHOTO_ADDED,
            occurred_at=as_event_time(attachment.get("taken_on")) or as_event_time(attachment.get("created_at")) or now,
            tenant_key=attachment.get("tenant_key") or None,
            attachment_ids=[key],
            **_by(_person(attachment.get("created_by"))),
        )

    @staticmethod
    def _read_attachment(document: Document) -> Reading | None:
        """An edited photo: the plants of its event stay, only the day may differ."""
        fields = {"attachment_ids": _keys(document.get("_key")), **_by(_person(document.get("created_by")))}
        return PlantEventType.PHOTO_ADDED, "taken_on", fields

    @staticmethod
    def _care_type(care: Document) -> PlantEventType | None:
        category = str(care.get("category") or "")
        if not category or category in PROTOCOL_ONLY_CATEGORIES or care.get("voided_at"):
            return None
        return _CARE_TYPES.get(category, PlantEventType.CARE_DONE)

    def _read_care_event(self, document: Document) -> Reading | None:
        event_type = self._care_type(document)
        if event_type is None or other_source(document) is not None:
            return None
        plants = _keys(document.get("plant_keys") or [])
        fields: dict[str, Any] = {
            "target_keys": plants,
            "location_keys": [] if plants else _keys(document.get("location_key")),
            "attachment_ids": _photo_ids(document),
            "states_actor": True,
            **_by(_person(document.get("performed_by_user_key"), document.get("performed_by_label"))),
        }
        if document.get("trigger") == "backfill":
            fields["origin"] = EventOrigin.BACKFILL
        elif document.get("trigger") == "system":
            fields |= {"origin": EventOrigin.SYSTEM, "actor": _SYSTEM}
        if event_type is PlantEventType.CARE_DONE:
            fields["payload"] = {"care_category": document["category"]}
        return event_type, "performed_at", fields

    @staticmethod
    def _read_confirmation(document: Document) -> Reading | None:
        if document.get("action") != ConfirmAction.CONFIRMED or document.get("watering_log_key"):
            return None
        kind = str(document.get("reminder_type") or "")
        event_type = _CARE_TYPES.get(kind, PlantEventType.CARE_DONE)
        payload = {"care_category": kind} if event_type is PlantEventType.CARE_DONE else {}
        return event_type, "confirmed_at", {"target_keys": _keys(document.get("plant_key")), "payload": payload}

    @staticmethod
    def _read_watering_event(document: Document) -> Reading | None:
        plants, slots = _keys(document.get("plant_keys") or []), _keys(document.get("slot_keys") or [])
        fields = {
            # ``plant_keys`` mirrors ``slot_keys`` where only one was given, so equal lists may hold either.
            "target_keys": plants,
            "slot_keys": slots if not plants or plants == slots else [],
            "payload": {"total_volume_liters": document.get("volume_liters")},
            **_by(_person(document.get("performed_by_user_key"), document.get("performed_by_label"))),
        }
        return PlantEventType.WATERED, "watered_at", fields

    @staticmethod
    def _read_watering_log(document: Document) -> Reading | None:
        plants = _keys(document.get("plant_keys") or [])
        fields: dict[str, Any] = {
            "target_keys": plants,
            "slot_keys": [] if plants else _keys(document.get("slot_keys") or []),
            "payload": {"total_volume_liters": document.get("volume_liters")},
            **_by(_person(document.get("performed_by_user_key"), document.get("performed_by_label"))),
        }
        used = document.get("fertilizers_used") or []
        if not used:
            return PlantEventType.WATERED, "logged_at", fields
        fields["payload"]["fertilizer_keys"] = _keys([line.get("fertilizer_key") for line in used])
        return PlantEventType.FERTILIZED, "logged_at", fields

    @staticmethod
    def _read_feeding(document: Document) -> Reading | None:
        plants = _keys(document.get("plant_key"), document.get("plant_keys") or [])
        used = [line.get("fertilizer_key") for line in document.get("fertilizers_used") or []]
        fields = {
            "target_keys": plants,
            "location_keys": [] if plants else _keys(document.get("location_key")),
            "payload": {
                "total_volume_liters": document.get("volume_applied_liters"),
                "fertilizer_keys": _keys(document.get("product_key"), used),
            },
            **_by(_person(document.get("performed_by_user_key"))),
        }
        return PlantEventType.FERTILIZED, "timestamp", fields

    @staticmethod
    def _read_phase(document: Document) -> Reading | None:
        reason: str = str(document.get("transition_reason") or "")
        if reason in STARTING_REASONS or reason.startswith(_REPAIR_REASON_PREFIX) or document.get("undone_at"):
            return None
        name = str(document.get("phase_name") or "")
        fields: dict[str, Any] = {
            "target_keys": _keys(document.get("plant_instance_key")),
            "payload": {
                "to_phase_label": name,
                "label": PHASE_LABELS.get(name),
                "phase_key": document.get("phase_key") or None,
                "is_premature": bool(document.get("is_premature")),
            },
        }
        if document.get("exited_at"):
            pass  # a closed entry carries the reason it ended for, which says nothing about how it began
        elif _SYSTEM_REASON.match(reason):
            fields |= {"origin": EventOrigin.SYSTEM, "actor": _SYSTEM}
        elif reason == "manual":
            fields["origin"] = EventOrigin.USER
        return PlantEventType.PHASE_CHANGED, "entered_at", fields

    @staticmethod
    def _read_diary(document: Document) -> Reading | None:
        entry_type = str(document.get("entry_type"))
        measured = document.get("measurements") or {}
        numbers = {name: _number(measured.get(name)) for name in _MEASUREMENTS}
        payload: dict[str, Any] = {}
        if entry_type == DiaryEntryType.MILESTONE:
            kind = document.get("milestone_kind")
            event_type = _MILESTONE_TYPES.get(str(kind), PlantEventType.MILESTONE)
            payload = dict(numbers)
            if event_type is PlantEventType.MILESTONE:
                payload["milestone_kind"] = kind
        elif entry_type == DiaryEntryType.MEASUREMENT:
            event_type, payload = PlantEventType.MEASUREMENT, dict(numbers)
        elif entry_type == DiaryEntryType.PROBLEM:
            event_type = PlantEventType.PROBLEM_NOTED
        else:
            event_type, payload = PlantEventType.JOURNAL_ENTRY, {"entry_type": entry_type}
        fields = {
            "target_keys": _keys(document.get("plant_key")),
            "payload": payload,
            "attachment_ids": _photo_ids(document),
            **_by(_person(document.get("created_by"))),
        }
        return event_type, "created_at", fields

    @staticmethod
    def _read_harvest(document: Document) -> Reading | None:
        grams = document.get("wet_weight_g")
        fields = {
            "target_keys": _keys(document.get("plant_key")),
            "payload": {
                "harvest_type": document.get("harvest_type"),
                "quantity": grams,
                "unit": None if grams is None else "g",
            },
            **_by(_person(document.get("harvested_by_key"), document.get("harvester"))),
        }
        return PlantEventType.HARVESTED, "harvest_date", fields

    @staticmethod
    def _read_inspection(document: Document) -> Reading | None:
        """Only a finding is an event: a pest or pest pressure, else a disease; a clean check is none."""
        pests = _keys(document.get("detected_pest_keys") or [])
        diseases = _keys(document.get("detected_disease_keys") or [])
        level = document.get("pressure_level") or PestPressureLevel.NONE
        pressure = None if level == PestPressureLevel.NONE else level
        if pests or (pressure and not diseases):
            event_type, payload = PlantEventType.PEST_DETECTED, {"pest_keys": pests}
        elif diseases:
            event_type, payload = PlantEventType.DISEASE_DETECTED, {"disease_keys": diseases}
        else:
            return None
        fields = {
            "target_keys": _keys(document.get("plant_key")),
            "payload": {**payload, "pressure_level": pressure},
            "attachment_ids": _photo_ids(document),
            **_by(_person(document.get("inspected_by_key"), document.get("inspector"))),
        }
        return event_type, "inspected_at", fields

    @staticmethod
    def _surest(rows: Iterable[Any], score: str) -> Document | None:
        return max((row for row in rows if row), key=lambda row: row.get(score) or 0.0, default=None)

    def _read_pest_detection(self, document: Document) -> Reading | None:
        shown = (PestFindingCategory.PEST, PestFindingCategory.SYMPTOM)
        finding = self._surest([f for f in document.get("findings") or [] if f.get("category") in shown], "confidence")
        if finding is None or not document.get("plant_instance_key"):
            return None
        fields = {
            "target_keys": _keys(document.get("plant_instance_key")),
            "payload": {
                "pest_name": finding.get("common_name") or finding.get("label"),
                "pest_keys": _keys(finding.get("matched_pest_key")),
                "confidence": finding.get("confidence"),
            },
            "origin": EventOrigin.AI,
            "actor": _AI,
        }
        return PlantEventType.PEST_DETECTED, "created_at", fields

    def _read_diagnosis(self, document: Document) -> Reading | None:
        top = self._surest(document.get("classifications") or [], "probability")
        if top is None or top.get("category") == DiagnosisCategory.HEALTHY or not document.get("plant_instance_key"):
            return None
        fields: dict[str, Any] = {
            "target_keys": _keys(document.get("plant_instance_key")),
            "origin": EventOrigin.AI,
            "actor": _AI,
        }
        if top.get("category") == DiagnosisCategory.PEST:
            pests = _keys(top.get("matched_pest_key"))
            fields["payload"] = {
                "pest_name": top.get("label"),
                "pest_keys": pests,
                "confidence": top.get("probability"),
            }
            return PlantEventType.PEST_DETECTED, "created_at", fields
        fields["payload"] = {
            "label": top.get("label"),
            "disease_keys": _keys(top.get("matched_disease_key")),
            "confidence": top.get("probability"),
        }
        return PlantEventType.DISEASE_DETECTED, "created_at", fields

    @staticmethod
    def _read_treatment(document: Document) -> Reading | None:
        fields = {
            "target_keys": _keys(document.get("plant_key")),
            "payload": {"treatment_key": document.get("treatment_key") or None},
            **_by(_person(document.get("applied_by_key"), document.get("applied_by"))),
        }
        return PlantEventType.TREATMENT_APPLIED, "applied_at", fields

    @staticmethod
    def _read_propagation(document: Document) -> Reading | None:
        parents = _keys(document.get("parent_plant_keys") or [])
        children = _keys(document.get("child_plant_keys") or [])
        roles = dict.fromkeys(children, PropagationRole.CHILD) | dict.fromkeys(parents, PropagationRole.PARENT)
        fields = {
            "target_keys": _keys(parents, children),
            "payload": {"method": document.get("method"), "role": PropagationRole.PARENT},
            "payload_by_plant": {key: {"role": role} for key, role in roles.items()},
        }
        return PlantEventType.PROPAGATED, "happened_at", fields
