"""Which events a plant lacks, compared with everything stored about it (REQ-055 §10.2, F-26).

Pure. What a source means is :class:`~app.domain.engines.plant_event_engine.PlantEventEngine`'s to say: every source is
handed to it as the action that once created it, together with the lines written beside it. This module adds only what
the recorder does not need, because it is there when things happen: whom a place meant *then*, and whether a closed
phase began as a change.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from app.common.enums import EventActorKind, EventOrigin, PlantEventType, ReminderType
from app.common.source_changes import SourceAction, SourceChange
from app.domain.engines.plant_event_engine import PlantEventEngine, other_source
from app.domain.models.plant_event import PAYLOAD_MODELS, EventDraft, as_event_time
from app.domain.models.plant_event_backfill import (
    Document,
    DocumentRef,
    EventCorrection,
    EventWithdrawal,
    PlantHistory,
    Recall,
    RecalledEvent,
    StoredEvent,
)
from app.domain.models.privacy import ANONYMIZED_MARKER

_PLANTS = "plant_instances"
_CARE = "care_events"
_CONFIRMATIONS = "care_confirmations"
_PHASES = "phase_histories"
_PHOTOS = "attachments"
_WATERINGS = ("watering_events", "watering_logs")

#: Stands for "the source states no time": such a source gives no event.
_UNDATED = datetime.max.replace(tzinfo=UTC)

#: A reminder and the watering that answers it are written by one action; only newer confirmations name the watering.
_ONE_ACTION = timedelta(seconds=60)


class PlantEventRecallEngine:
    def __init__(self, reader: PlantEventEngine) -> None:
        self._reader = reader

    def recall(self, history: PlantHistory, *, origin: EventOrigin | None) -> Recall:
        """Compare the sources of a plant with its events.

        ``origin`` marks what is missing: ``backfill`` while the timeline is being completed; ``None`` keeps the
        natural origin and marks the event as recovered by the reconciliation.
        """
        recall = Recall()
        stored = _by_source(history.events)
        for draft in self._drafts(history, recall):
            place = self._place(draft, history)
            if place is _UNCONCERNED:
                continue
            known = stored.get(_identity(draft))
            document = self._document_of(draft, history)
            try:
                payload = self._payload(draft, known, str(history.plant["_key"]))
            except ValueError as exc:  # as with the recorder, it costs this source its event only
                recall.unreadable.append((draft.source.collection, exc))
                continue
            if known is not None:
                self._compare(known, draft, payload, document, recall)
            elif place is _UNPROVEN:
                recall.left_out += 1
            else:
                if origin is None:
                    draft.recovered_by_reconcile = True
                else:
                    draft.origin = origin
                recall.missing.append(
                    RecalledEvent(draft, str(document.get("_rev")), place if isinstance(place, str) else None)
                )
        recall.withdrawn = [_withdrawal(s) for s in history.events if self._is_withdrawn(s, history)]
        return recall

    # ── What the sources say ──────────────────────────────────────────────

    def _drafts(self, history: PlantHistory, recall: Recall) -> list[EventDraft]:
        drafts = self._of_plant(history, recall)
        lines = _care_lines(history.documents)
        confirmations = _confirmations_by_watering(history.documents)
        paired = {ref for refs in confirmations.values() for ref in refs}
        phases = [d for (collection, _), d in history.documents.items() if collection == _PHASES]
        for ref, document in history.documents.items():
            collection, _ = ref
            if collection == _PHOTOS or ref in paired:
                continue  # a photo is read with the plant, a confirmation with its watering
            if collection == _CARE and (document.get("superseded_by_key") or other_source(document)):
                continue
            if collection == _PHASES:
                began = _as_it_began(document, phases)
                if began is None:
                    recall.left_out += 1
                    continue
                document = began
            action = [(ref, document), *lines[ref]]
            for confirmation in confirmations[ref]:
                action += [(confirmation, history.documents[confirmation]), *lines[confirmation]]
            drafts += [d for d in self._read(action, recall) if (d.source.collection, d.source.key) == ref]
        return [d for d in drafts if d.tenant_key in (None, history.plant["tenant_key"])]

    def _of_plant(self, history: PlantHistory, recall: Recall) -> list[EventDraft]:
        """``planted``, ``removed`` and the gallery; a move leaves nothing behind it could be read from (O-19)."""
        plant, key = history.plant, str(history.plant["_key"])
        planted = self._read([((_PLANTS, key), plant)], recall)
        photos = SourceChange(_PLANTS, key, SourceAction.EDITED, plant, {**plant, "photo_refs": []})
        return planted + self._plan([photos], history.documents, recall)

    def _read(self, action: list[tuple[DocumentRef, Document]], recall: Recall) -> list[EventDraft]:
        changes = [SourceChange(*ref, SourceAction.CREATED, document) for ref, document in action]
        return self._plan(changes, {}, recall)

    def _plan(
        self, changes: list[SourceChange], documents: Mapping[DocumentRef, Document], recall: Recall
    ) -> list[EventDraft]:
        plan = self._reader.plan(changes, documents, now=_UNDATED)
        recall.unreadable += plan.unreadable
        return [draft for draft in plan.drafts if draft.occurred_at != _UNDATED]

    @staticmethod
    def _document_of(draft: EventDraft, history: PlantHistory) -> Document:
        if draft.source.collection == _PLANTS:
            return history.plant
        return history.documents[(draft.source.collection, draft.source.key)]

    # ── Whom it concerned ─────────────────────────────────────────────────

    @staticmethod
    def _place(draft: EventDraft, history: PlantHistory) -> object:
        """``None``: the source names the plant. A key: the place that brings it in (PS-EVT-021)."""
        plant = history.plant
        if plant["_key"] in draft.target_keys:
            return None
        if not history.plants_named.isdisjoint(draft.target_keys):
            return _UNCONCERNED
        standing = [plant.get("slot_key"), plant.get("location_key")]
        place = next((key for key in draft.place_keys if key in standing), None)
        if place is None:
            return _UNCONCERNED
        day = draft.occurred_at.date().isoformat()
        planted, removed = plant.get("planted_on"), plant.get("removed_on")
        if (planted and str(planted) > day) or (removed and str(removed) < day):
            return _UNCONCERNED
        # Only a plant not written since is known to have stood there: a move to another bed leaves no trace at all.
        unchanged_since = as_event_time(plant.get("updated_at"))
        return place if unchanged_since is not None and unchanged_since <= draft.occurred_at else _UNPROVEN

    # ── Against the events there are ──────────────────────────────────────

    @staticmethod
    def _payload(draft: EventDraft, known: StoredEvent | None, plant_key: str) -> dict[str, Any]:
        """The payload in its stored form. A watering that answered a fertilizing reminder stays a fertilizing."""
        if (
            known is not None
            and draft.event_type is PlantEventType.WATERED
            and known.event["event_type"] == PlantEventType.FERTILIZED
        ):
            draft.event_type = PlantEventType.FERTILIZED
        payload = {**draft.payload, **draft.payload_by_plant.get(plant_key, {})}
        return PAYLOAD_MODELS[draft.event_type](**payload).model_dump(mode="json")

    @staticmethod
    def _compare(
        known: StoredEvent, draft: EventDraft, payload: dict[str, Any], document: Document, recall: Recall
    ) -> None:
        """An edit of the source the recorder missed. Origin and mark stay; a hidden event stays hidden."""
        event = known.event
        if known.is_hidden:
            return
        stated: dict[str, Any] = {
            "event_type": draft.event_type.value,
            "payload": payload,
            "attachment_ids": draft.attachment_ids,
        }
        changes = {name: value for name, value in stated.items() if event.get(name) != value}
        if as_event_time(event.get("occurred_at")) != draft.occurred_at:
            changes["occurred_at"] = draft.occurred_at.isoformat()
        actor = event.get("actor") or {}
        if actor.get("user_key") != ANONYMIZED_MARKER:
            now = draft.actor
            renamed = now.kind is EventActorKind.USER and (actor.get("user_key"), actor.get("label")) != (
                now.user_key,
                now.label,
            )
            if renamed or (actor.get("label") and now.label is None):
                changes["actor"] = now.model_dump(mode="json")
        if changes:
            recall.corrections.append(
                EventCorrection(
                    event_key=str(event["_key"]),
                    event_revision=str(event.get("_rev")),
                    source=(draft.source.collection, draft.source.key),
                    revision=str(document.get("_rev")),
                    changes=changes,
                )
            )

    def _is_withdrawn(self, stored: StoredEvent, history: PlantHistory) -> bool:
        """Whether the source is gone or states nothing about the plant any more.

        An event whose plant or phase start merely cannot be proven today was recorded when it could: it stays.
        """
        if stored.is_hidden:
            return False
        source: Document | None = stored.source
        collection, key = stored.source_ref
        if source is None:
            return True
        if collection == _PLANTS:
            return stored.event["event_type"] == PlantEventType.REMOVED and not source.get("removed_on")
        if collection == _PHOTOS:
            return key not in (history.plant.get("photo_refs") or [])
        if collection == _PHASES:
            return bool(source.get("undone_at"))
        if collection == _CARE:
            if source.get("superseded_by_key") or source.get("voided_at"):
                return True
            if other_source(source):
                return False
        try:
            draft = self._reader.draft(collection, key, source, now=_UNDATED)
        except Exception:  # noqa: BLE001 - what cannot be read says nothing about its event
            return False
        if draft is None:
            return True
        return bool(draft.target_keys) and not draft.place_keys and history.plant["_key"] not in draft.target_keys


_UNCONCERNED = object()
_UNPROVEN = object()


def _withdrawal(stored: StoredEvent) -> EventWithdrawal:
    source = stored.source
    return EventWithdrawal(
        event_key=str(stored.event["_key"]),
        event_revision=str(stored.event.get("_rev")),
        revision=None if source is None else str(source.get("_rev")),
    )


def _identity(draft: EventDraft) -> tuple[str, str, str | None]:
    """A source has one event per plant; the plant document has one of each type."""
    source = draft.source
    return source.collection, source.key, draft.event_type if source.collection == _PLANTS else None


def _by_source(events: Iterable[StoredEvent]) -> dict[tuple[str, str, str | None], StoredEvent]:
    """The events by :func:`_identity`; of two for one source the visible one."""
    found: dict[tuple[str, str, str | None], StoredEvent] = {}
    for stored in sorted(events, key=lambda s: not s.is_hidden):
        collection, key = stored.source_ref
        found[(collection, key, stored.event["event_type"] if collection == _PLANTS else None)] = stored
    return found


def _care_lines(
    documents: Mapping[DocumentRef, Document],
) -> defaultdict[DocumentRef, list[tuple[DocumentRef, Document]]]:
    lines: defaultdict[DocumentRef, list[tuple[DocumentRef, Document]]] = defaultdict(list)
    for ref, document in documents.items():
        source = other_source(document) if ref[0] == _CARE else None
        if source is not None:
            lines[(source.collection, source.key)].append((ref, document))
    return lines


def _confirmations_by_watering(
    documents: Mapping[DocumentRef, Document],
) -> defaultdict[DocumentRef, list[DocumentRef]]:
    """The confirmations of each watering: those that name it, and those written within a minute of it."""
    waterings = {ref: d for ref, d in documents.items() if ref[0] in _WATERINGS}
    found: defaultdict[DocumentRef, list[DocumentRef]] = defaultdict(list)
    for ref, document in documents.items():
        if ref[0] != _CONFIRMATIONS:
            continue
        if named := document.get("watering_log_key"):
            found[("watering_logs", str(named))].append(ref)
        elif document.get("reminder_type") in (ReminderType.WATERING, ReminderType.FERTILIZING):
            written = as_event_time(document.get("created_at"))
            near = [
                (abs(at - written), watering)
                for watering, d in waterings.items()
                if written is not None
                and (at := as_event_time(d.get("created_at"))) is not None
                and abs(at - written) <= _ONE_ACTION
                and document.get("plant_key") in (d.get("plant_keys") or [])
            ]
            if near:
                found[min(near)[1]].append(ref)
    return found


def _as_it_began(entry: Document, phases: Iterable[Document]) -> Document | None:
    """The phase entry with the reason it *began* for; ``None`` when nothing tells a start from a change (PS-EVT-022).

    Closing an entry overwrites its reason with that of the next phase, so the reason stands on the entry before.
    """
    if entry.get("undone_at"):
        return entry
    entered = as_event_time(entry.get("entered_at"))
    ended = [
        (as_event_time(other["exited_at"]), other)
        for other in phases
        if other["_key"] != entry["_key"] and other.get("exited_at") and not other.get("undone_at")
    ]
    before: Document | None = next((other for at, other in ended if at == entered), None)
    if before is not None:
        reason = before.get("transition_reason")
    elif not entry.get("exited_at") and _never_written_again(entry):
        reason = entry.get("transition_reason")
    elif any(at is not None and entered is not None and at < entered for at, _ in ended):
        reason = None
    else:
        return None
    return {**entry, "transition_reason": reason, "exited_at": None}


def _never_written_again(document: Document) -> bool:
    """Whether the entry is as it was inserted (which stamps the two times one after the other)."""
    created, updated = as_event_time(document.get("created_at")), as_event_time(document.get("updated_at"))
    return updated is None or (created is not None and updated - created < timedelta(seconds=1))
