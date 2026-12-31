"""ArangoDB store of the plant event index (REQ-055 §11, F-25)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from time import monotonic
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError

from app.common.enums import EventActorKind, EventOrigin, PlantEventType
from app.common.source_changes import SOURCE_COLLECTIONS
from app.data_access.arango import collections as col
from app.domain.engines.storage.storage_key_builder import generate_ulid
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.models.plant_event import EventDraft, EventPlan, PlantEvent, PlantEventSource
from app.domain.models.plant_timeline import TimelineCursor, TimelineFilter, TimelineRow, clock_reading, instant_text

#: The action is stored and its caller waits: a statement that hangs is given up, the reconciliation catches up.
MAX_STATEMENT_SECONDS: Any = 2.0  # the driver's stub says int

_LOAD = """
FOR key IN @keys
  LET document = DOCUMENT(CONCAT(@collection, "/", key))
  FILTER document != null
  RETURN document
"""

#: What each draft means. ``named``: the targets that are plants. ``placed``: only where none is, the plants that stood
#: in ``places`` on the day, with the place. ``stored_type``: the type of the source's event, if it has one already.
#: A place that brought in an event of this source before is not looked up again: _RESTORE_PLACED brings that back.
#: The loops over the keys come first, and each names its field as not null: the bed index is sparse.
_RESOLVE = f"""
FOR d IN @drafts
  LET named = (
    FOR key IN d.targets
      LET plant = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", key))
      FILTER plant != null AND plant.tenant_key != null AND plant.tenant_key != ""
      RETURN plant
  )
  LET known_places = d.is_edit ? (
    FOR e IN {col.PLANT_EVENTS}
      FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
      RETURN DISTINCT e.place_key
  ) : []
  LET in_slots = (
    FOR place IN d.slots
      FILTER LENGTH(named) == 0 AND place NOT IN known_places
      FOR plant IN {col.PLANT_INSTANCES}
        FILTER plant.slot_key == place AND plant.slot_key != null
        FILTER plant.planted_on == null OR plant.planted_on <= d.day
        FILTER plant.removed_on == null OR plant.removed_on >= d.day
        RETURN {{plant, place}}
  )
  LET in_beds = (
    FOR place IN d.locations
      FILTER LENGTH(named) == 0 AND place NOT IN known_places
      FOR plant IN {col.PLANT_INSTANCES}
        FILTER plant.location_key == place AND plant.location_key != null
        FILTER plant.planted_on == null OR plant.planted_on <= d.day
        FILTER plant.removed_on == null OR plant.removed_on >= d.day
        RETURN {{plant, place}}
  )
  LET stored_type = FIRST(
    FOR e IN {col.PLANT_EVENTS}
      FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
      FILTER d.single_type OR e.event_type == d.event_type
      LIMIT 1
      RETURN e.event_type
  )
  RETURN {{
    stored_type,
    names_plants: LENGTH(named) > 0,
    plants: (
      FOR found IN APPEND((FOR plant IN named RETURN {{plant, place: null}}), APPEND(in_slots, in_beds))
        FILTER d.tenant_key == null OR found.plant.tenant_key == d.tenant_key
        COLLECT key = found.plant._key, tenant_key = found.plant.tenant_key INTO places = found.place
        FILTER tenant_key != null AND tenant_key != ""
        RETURN {{key, tenant_key, place: FIRST(places)}}
    )
  }}
"""

_REPOINT = f"""
FOR r IN @repoints
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == r.old.collection AND e.source_ref.key == r.old.key
    UPDATE e WITH {{source_ref: r.new, updated_at: @now}} IN {col.PLANT_EVENTS}
"""

#: An edit may change what kind of event a source is (a note becomes a milestone): the same event goes on.
_RETYPE = f"""
FOR d IN @edits
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
    FILTER e.event_type != d.event_type
    UPDATE e WITH {{event_type: d.event_type}} IN {col.PLANT_EVENTS}
"""

#: The source names plants, and no longer these.
_PRUNE = f"""
FOR d IN @edits
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
    FILTER e.event_type == d.event_type AND e.plant_instance_key NOT IN d.plants AND e.source_deleted_at == null
    UPDATE e WITH {{source_deleted_at: @now, updated_at: @now}} IN {col.PLANT_EVENTS}
"""

#: The source names places (PS-EVT-020). Where the plants stand today says nothing about that day, so an event goes only
#: when the place that brought it in is no longer named, when the source named the plant itself and does not any more,
#: or when the day changed to one on which the plant was not planted yet or no longer.
_PRUNE_PLACED = f"""
FOR d IN @edits
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
    FILTER e.source_deleted_at == null
    LET plant = SUBSTRING(e.occurred_at, 0, 10) == d.day ? null
      : DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", e.plant_instance_key))
    FILTER (e.place_key != null AND e.place_key NOT IN d.places)
      OR (e.place_key == null AND e.plant_instance_key IN d.dropped)
      OR (plant.planted_on != null AND plant.planted_on > d.day)
      OR (plant.removed_on != null AND plant.removed_on < d.day)
    UPDATE e WITH {{source_deleted_at: @now, updated_at: @now}} IN {col.PLANT_EVENTS}
"""

#: The way back of _PRUNE_PLACED: the place is named (again) and the plant fits the day. The source exists and reads as
#: an event, or it would not be edited here; a plant that is gone gets nothing back.
_RESTORE_PLACED = f"""
FOR d IN @edits
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
    FILTER e.source_deleted_at != null AND e.place_key != null AND e.place_key IN d.places
    LET plant = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", e.plant_instance_key))
    FILTER plant != null AND plant.tenant_key == e.tenant_key
    FILTER plant.planted_on == null OR plant.planted_on <= d.day
    FILTER plant.removed_on == null OR plant.removed_on >= d.day
    UPDATE e WITH {{source_deleted_at: null, updated_at: @now}} IN {col.PLANT_EVENTS}
"""

#: The insert is repeatable: the same source, type and plant is the same event. Only an edit raises the version, and
#: an edit that does not say who acted leaves what the event says.
_WRITE = f"""
FOR r IN @rows
  UPSERT {{
    source_ref: {{
      collection: r.event.source_ref.collection,
      key: r.event.source_ref.key,
      changed_at: r.event.source_ref.changed_at
    }},
    event_type: r.event.event_type,
    plant_instance_key: r.event.plant_instance_key
  }}
  INSERT r.event
  UPDATE r.is_edit ? MERGE(
    r.changes,
    r.keeps_actor ? {{}} : {{origin: r.event.origin, actor: r.event.actor}},
    {{payload_version: OLD.payload_version + 1, source_deleted_at: null, updated_at: @now}}
  ) : (OLD.source_deleted_at == null ? {{}} : MERGE(
    r.changes, {{payload_version: OLD.payload_version + 1, source_deleted_at: null, updated_at: @now}}
  ))
  INTO {col.PLANT_EVENTS}
  OPTIONS {{mergeObjects: false}}
"""

#: An edited source whose events stay on their plants: a photo, which names none, and one that names places. An event
#: that is hidden stays as it is; what comes back was restored before.
_WRITE_IN_PLACE = f"""
FOR r IN @rows
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == r.source.collection AND e.source_ref.key == r.source.key
    FILTER e.source_deleted_at == null
    UPDATE e WITH MERGE(r.changes, {{payload_version: e.payload_version + 1, updated_at: @now}}) INTO {col.PLANT_EVENTS}
    OPTIONS {{mergeObjects: false}}
"""

_REMOVE_SOURCE = f"""
FOR r IN @removals
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == r.collection AND e.source_ref.key == r.key
    FILTER r.event_type == null OR e.event_type == r.event_type
    FILTER r.plant_key == null OR e.plant_instance_key == r.plant_key
    FILTER e.source_deleted_at == null
    UPDATE e WITH {{source_deleted_at: @now, updated_at: @now}} IN {col.PLANT_EVENTS}
"""

_ATTRIBUTE = f"""
FOR a IN @attributions
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == a.source.collection AND e.source_ref.key == a.source.key
    UPDATE e WITH {{origin: a.origin, actor: a.actor, updated_at: @now}} IN {col.PLANT_EVENTS}
    OPTIONS {{mergeObjects: false}}
"""

#: One page of a plant's timeline (F-27). Ordered by instant, not by spelling; the joins run for the page only. A name
#: is read for an account that is an active member of this garden, and for nobody else.
_TIMELINE = f"""
FOR e IN {col.PLANT_EVENTS}
  FILTER e.plant_instance_key == @plant_key AND e.tenant_key == @tenant_key
  FILTER e.source_deleted_at == null
  FILTER LENGTH(@event_types) == 0 OR e.event_type IN @event_types
  FILTER LENGTH(@origins) == 0 OR e.origin IN @origins
  LET at = DATE_TIMESTAMP(e.occurred_at)
  LET day_only = at % 86400000 == 0
  FILTER @from == null OR at >= DATE_TIMESTAMP(day_only ? @from_reading : @from)
  FILTER @to == null OR at <= DATE_TIMESTAMP(day_only ? @to_reading : @to)
  FILTER @after_ms == null OR at < @after_ms OR (at == @after_ms AND e._key < @after_key)
  SORT at DESC, e._key DESC
  LIMIT @limit
  LET source = DOCUMENT(CONCAT(e.source_ref.collection, "/", e.source_ref.key))
  LET member = FIRST(
    FOR m IN {col.MEMBERSHIPS}
      FILTER e.actor.user_key != null
      FILTER m.user_key == e.actor.user_key AND m.tenant_key == @tenant_key AND m.is_active != false
      LIMIT 1
      LET account = DOCUMENT(CONCAT("{col.USERS}/", m.user_key))
      FILTER account != null AND account.is_active != false
      RETURN account
  )
  RETURN {{
    key: e._key,
    event_type: e.event_type,
    occurred_at: e.occurred_at,
    origin: e.origin,
    actor: e.actor,
    source_ref: e.source_ref,
    visibility: e.visibility,
    payload: e.payload,
    member_name: member.display_name,
    source_exists: source != null,
    source_title: e.source_ref.collection == "{col.PLANT_DIARY_ENTRIES}" ? source.title : null
  }}
"""

#: What an edit of the source may change on its event.
_EDITABLE = ("occurred_at", "payload", "attachment_ids")


def _ref(source: PlantEventSource) -> dict[str, Any]:
    return {"collection": source.collection, "key": source.key, "changed_at": source.changed_at}


def _limit(until: float) -> Any:  # the driver's stub says int
    """The limit of the next statement; raises once the time of the recording is used up."""
    left = until - monotonic()
    if left <= 0:
        raise TimeoutError("the time for recording plant events is used up")
    return min(left, MAX_STATEMENT_SECONDS)


#: ArangoDB's "query killed": the statement ran into ``max_runtime``.
_QUERY_KILLED = 1500


@contextmanager
def _unanswered_is_a_timeout() -> Iterator[None]:
    """Raise a statement the server ended for its time as :class:`TimeoutError`; no connection is an OSError already."""
    try:
        yield
    except AQLQueryExecuteError as exc:
        if exc.error_code == _QUERY_KILLED:
            raise TimeoutError("a statement for recording plant events took too long") from exc
        raise


class ArangoPlantEventRepository(IPlantEventRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    @_unanswered_is_a_timeout()
    def load_sources(self, keys: Mapping[str, Sequence[str]], *, until: float) -> dict[tuple[str, str], dict[str, Any]]:
        if unknown := keys.keys() - SOURCE_COLLECTIONS:
            raise ValueError(f"no event source: {', '.join(sorted(unknown))}")
        return {
            (collection, str(document["_key"])): document
            for collection, wanted in keys.items()
            for document in cast(
                "Cursor",
                self._db.aql.execute(
                    _LOAD, bind_vars={"collection": collection, "keys": list(wanted)}, max_runtime=_limit(until)
                ),
            )
        }

    @_unanswered_is_a_timeout()
    def apply(self, plan: EventPlan, *, now: datetime, until: float) -> list[tuple[str, Exception]]:
        stamp = now.isoformat()
        if plan.repoints:
            repoints: list[Any] = [{"old": _ref(r.old), "new": _ref(r.new)} for r in plan.repoints]
            self._db.aql.execute(_REPOINT, bind_vars={"repoints": repoints, "now": stamp}, max_runtime=_limit(until))
        if plan.removals:
            removals: list[Any] = [
                {"collection": r.collection, "key": r.key, "event_type": r.event_type, "plant_key": r.plant_key}
                for r in plan.removals
            ]
            self._db.aql.execute(
                _REMOVE_SOURCE, bind_vars={"removals": removals, "now": stamp}, max_runtime=_limit(until)
            )
        refused = self._write_drafts(plan.drafts, now, stamp, until)
        if plan.attributions:
            attributions: list[Any] = [
                {"source": _ref(a.source), "origin": a.origin, "actor": a.actor.model_dump(mode="json")}
                for a in plan.attributions
            ]
            self._db.aql.execute(
                _ATTRIBUTE, bind_vars={"attributions": attributions, "now": stamp}, max_runtime=_limit(until)
            )
        return refused

    def _write_drafts(
        self, drafts: Sequence[EventDraft], now: datetime, stamp: str, until: float
    ) -> list[tuple[str, Exception]]:
        if not drafts:
            return []
        sought: list[Any] = [
            {
                "source": _ref(d.source),
                "event_type": d.event_type,
                "is_edit": d.is_edit,
                "single_type": d.source.collection != col.PLANT_INSTANCES,
                "tenant_key": d.tenant_key,
                "targets": d.target_keys,
                "slots": self._new_places(d, d.slot_keys),
                "locations": self._new_places(d, d.location_keys),
                "day": d.occurred_at.date().isoformat(),
            }
            for d in drafts
        ]
        resolved = self._db.aql.execute(_RESOLVE, bind_vars={"drafts": sought}, max_runtime=_limit(until))
        refused: list[tuple[str, Exception]] = []
        writes = _Writes()
        for draft, found in zip(drafts, cast("Cursor", resolved), strict=True):
            if draft.is_edit and found["stored_type"] is None:
                continue  # the source has no event to edit
            if draft.may_be_fertilizing and found["stored_type"] == PlantEventType.FERTILIZED:
                draft = draft.model_copy(update={"event_type": PlantEventType.FERTILIZED})
            try:
                writes.add(self._writes_of(draft, found, now))
            except Exception as exc:  # noqa: BLE001 - a payload its type refuses costs this source its event only
                refused.append((draft.source.collection, exc))
        if writes.edits:
            self._db.aql.execute(_RETYPE, bind_vars={"edits": writes.edits}, max_runtime=_limit(until))
        if writes.named:
            self._db.aql.execute(_PRUNE, bind_vars={"edits": writes.named, "now": stamp}, max_runtime=_limit(until))
        if writes.placed:
            self._db.aql.execute(
                _PRUNE_PLACED, bind_vars={"edits": writes.placed, "now": stamp}, max_runtime=_limit(until)
            )
            self._db.aql.execute(
                _RESTORE_PLACED, bind_vars={"edits": writes.placed, "now": stamp}, max_runtime=_limit(until)
            )
        if writes.in_place:
            self._db.aql.execute(
                _WRITE_IN_PLACE, bind_vars={"rows": writes.in_place, "now": stamp}, max_runtime=_limit(until)
            )
        if writes.rows:
            self._db.aql.execute(_WRITE, bind_vars={"rows": writes.rows, "now": stamp}, max_runtime=_limit(until))
        return refused

    @staticmethod
    def _new_places(draft: EventDraft, places: list[str]) -> list[str]:
        """The places to look up: of an edit only those it added; the others have their events."""
        if not draft.is_edit:
            return places
        return [] if draft.before is None else [key for key in places if key not in draft.before.place_keys]

    def _writes_of(self, draft: EventDraft, found: Mapping[str, Any], now: datetime) -> _Writes:
        writes = _Writes()
        source, plants = _ref(draft.source), found["plants"]
        keeps_actor = (
            not draft.states_actor
            and draft.origin is EventOrigin.UNKNOWN
            and draft.actor.kind is EventActorKind.UNKNOWN
        )
        by_place = not found["names_plants"] and (bool(draft.place_keys) or not draft.names_plants)
        stays = draft.is_edit and by_place
        if draft.is_edit and draft.source.collection != col.PLANT_INSTANCES:
            edit = {"source": source, "event_type": draft.event_type}
            writes.edits = [edit]
            if not by_place:
                writes.named = [{**edit, "plants": [plant["key"] for plant in plants]}]
            elif draft.names_plants:
                before = draft.before.target_keys if draft.before else []
                dropped = [key for key in before if key not in draft.target_keys]
                day = draft.occurred_at.date().isoformat()
                writes.placed = [{**edit, "places": draft.place_keys, "dropped": dropped, "day": day}]
        if stays:
            event = self._event(draft, {"key": "-", "tenant_key": "-", "place": None}, now)
            fields = _EDITABLE if keeps_actor else (*_EDITABLE, "origin", "actor")
            writes.in_place = [{"source": source, "changes": {name: event[name] for name in fields}}]
        for plant in plants:
            event = self._event(draft, plant, now)
            changes = {name: event[name] for name in (*_EDITABLE, "place_key")}
            writes.rows += [
                {
                    "event": event,
                    "changes": changes,
                    "is_edit": draft.is_edit and not stays,
                    "keeps_actor": keeps_actor,
                }
            ]
        return writes

    @staticmethod
    def _event(draft: EventDraft, plant: Mapping[str, Any], now: datetime) -> dict[str, Any]:
        """The document as the model validates it: an unknown type or a payload field its type has not is refused."""
        event = PlantEvent(
            _key=generate_ulid(),
            tenant_key=plant["tenant_key"],
            plant_instance_key=plant["key"],
            event_type=draft.event_type,
            occurred_at=draft.occurred_at,
            recorded_at=now,
            origin=draft.origin,
            actor=draft.actor,
            source_ref=draft.source,
            place_key=plant["place"],
            payload={**draft.payload, **draft.payload_by_plant.get(plant["key"], {})},
            attachment_ids=draft.attachment_ids,
            created_at=now,
            updated_at=now,
        )
        return event.model_dump(by_alias=True, mode="json")

    def list_timeline(
        self,
        plant_key: str,
        criteria: TimelineFilter,
        *,
        tenant_key: str,
        limit: int,
        after: TimelineCursor | None,
    ) -> list[TimelineRow]:
        bind_vars: dict[str, Any] = {
            "plant_key": plant_key,
            "tenant_key": tenant_key,
            "event_types": list(criteria.event_types),
            "origins": list(criteria.origins),
            "from": instant_text(criteria.occurred_from),
            "to": instant_text(criteria.occurred_to),
            "from_reading": clock_reading(criteria.occurred_from),
            "to_reading": clock_reading(criteria.occurred_to),
            "after_ms": after.at_ms if after else None,
            "after_key": after.key if after else "",
            "limit": limit,
        }
        cursor = self._db.aql.execute(_TIMELINE, bind_vars=bind_vars, max_runtime=MAX_STATEMENT_SECONDS)
        return [TimelineRow(**row) for row in cast("Cursor", cursor)]


@dataclass
class _Writes:
    """The rows of each statement, collected per source so that a refused one leaves nothing behind."""

    edits: list[Any] = field(default_factory=list)
    named: list[Any] = field(default_factory=list)
    placed: list[Any] = field(default_factory=list)
    in_place: list[Any] = field(default_factory=list)
    rows: list[Any] = field(default_factory=list)

    def add(self, other: _Writes) -> None:
        self.edits += other.edits
        self.named += other.named
        self.placed += other.placed
        self.in_place += other.in_place
        self.rows += other.rows
