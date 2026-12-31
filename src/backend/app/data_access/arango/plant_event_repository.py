"""ArangoDB store of the plant event index (REQ-055 §11, F-25)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.enums import EventActorKind, EventOrigin
from app.common.source_changes import SOURCE_COLLECTIONS
from app.data_access.arango import collections as col
from app.domain.engines.storage.storage_key_builder import generate_ulid
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.models.plant_event import EventDraft, EventPlan, PlantEvent, PlantEventSource

#: The action is stored and its caller waits: a statement that hangs is given up, the reconciliation catches up.
MAX_RUNTIME_SECONDS: Any = 2.0  # the driver's stub says int

_LOAD = """
FOR key IN @keys
  LET document = DOCUMENT(CONCAT(@collection, "/", key))
  FILTER document != null
  RETURN document
"""

#: The plants each draft means, and whether its source has events already. A target key is a plant or a slot; a slot
#: and a bed stand for the plants that stood there on the day.
_RESOLVE = f"""
FOR d IN @drafts
  LET named = (
    FOR key IN d.targets
      LET plant = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", key))
      FILTER plant != null
      RETURN plant
  )
  LET placed = (
    FOR plant IN {col.PLANT_INSTANCES}
      FILTER plant.slot_key IN d.targets
      FILTER plant.planted_on == null OR plant.planted_on <= d.day
      FILTER plant.removed_on == null OR plant.removed_on >= d.day
      RETURN plant
  )
  LET standing = (
    FOR plant IN {col.PLANT_INSTANCES}
      FILTER plant.location_key IN d.locations
      FILTER plant.planted_on == null OR plant.planted_on <= d.day
      FILTER plant.removed_on == null OR plant.removed_on >= d.day
      RETURN plant
  )
  LET known = LENGTH(
    FOR e IN {col.PLANT_EVENTS}
      FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
      FILTER d.single_type OR e.event_type == d.event_type
      LIMIT 1
      RETURN 1
  ) > 0
  RETURN {{
    known,
    plants: (
      FOR plant IN UNION_DISTINCT(named, placed, standing)
        FILTER plant.tenant_key != null AND plant.tenant_key != ""
        FILTER d.tenant_key == null OR plant.tenant_key == d.tenant_key
        SORT plant._key
        RETURN {{key: plant._key, tenant_key: plant.tenant_key}}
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

#: An edited source no longer names these plants.
_PRUNE = f"""
FOR d IN @edits
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
    FILTER e.event_type == d.event_type AND e.plant_instance_key NOT IN d.plants AND e.source_deleted_at == null
    UPDATE e WITH {{source_deleted_at: @now, updated_at: @now}} IN {col.PLANT_EVENTS}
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
  ) : (OLD.source_deleted_at == null ? {{}} : {{source_deleted_at: null, updated_at: @now}})
  INTO {col.PLANT_EVENTS}
  OPTIONS {{mergeObjects: false}}
"""

#: An edited source that does not name plants itself (a photo): its events stay on their plants.
_WRITE_IN_PLACE = f"""
FOR r IN @rows
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == r.source.collection AND e.source_ref.key == r.source.key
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

#: What an edit of the source may change on its event.
_EDITABLE = ("occurred_at", "payload", "attachment_ids")


def _ref(source: PlantEventSource) -> dict[str, Any]:
    return {"collection": source.collection, "key": source.key, "changed_at": source.changed_at}


class ArangoPlantEventRepository(IPlantEventRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def load_sources(self, keys: Mapping[str, Sequence[str]]) -> dict[tuple[str, str], dict[str, Any]]:
        if unknown := keys.keys() - SOURCE_COLLECTIONS:
            raise ValueError(f"no event source: {', '.join(sorted(unknown))}")
        return {
            (collection, str(document["_key"])): document
            for collection, wanted in keys.items()
            for document in cast(
                "Cursor",
                self._db.aql.execute(
                    _LOAD, bind_vars={"collection": collection, "keys": list(wanted)}, max_runtime=MAX_RUNTIME_SECONDS
                ),
            )
        }

    def apply(self, plan: EventPlan, *, now: datetime) -> None:
        stamp = now.isoformat()
        if plan.repoints:
            repoints: list[Any] = [{"old": _ref(r.old), "new": _ref(r.new)} for r in plan.repoints]
            self._db.aql.execute(
                _REPOINT, bind_vars={"repoints": repoints, "now": stamp}, max_runtime=MAX_RUNTIME_SECONDS
            )
        if plan.removals:
            removals: list[Any] = [
                {"collection": r.collection, "key": r.key, "event_type": r.event_type, "plant_key": r.plant_key}
                for r in plan.removals
            ]
            self._db.aql.execute(
                _REMOVE_SOURCE, bind_vars={"removals": removals, "now": stamp}, max_runtime=MAX_RUNTIME_SECONDS
            )
        self._write_drafts(plan.drafts, now, stamp)
        if plan.attributions:
            attributions: list[Any] = [
                {"source": _ref(a.source), "origin": a.origin, "actor": a.actor.model_dump(mode="json")}
                for a in plan.attributions
            ]
            self._db.aql.execute(
                _ATTRIBUTE, bind_vars={"attributions": attributions, "now": stamp}, max_runtime=MAX_RUNTIME_SECONDS
            )

    def _write_drafts(self, drafts: Sequence[EventDraft], now: datetime, stamp: str) -> None:
        in_place = [draft for draft in drafts if draft.is_edit and not draft.names_plants]
        named = [draft for draft in drafts if draft.names_plants]
        if in_place:
            photos: list[Any] = [{"source": _ref(d.source), "changes": self._changes(d)} for d in in_place]
            self._db.aql.execute(
                _WRITE_IN_PLACE, bind_vars={"rows": photos, "now": stamp}, max_runtime=MAX_RUNTIME_SECONDS
            )
        if not named:
            return
        sought: list[Any] = [
            {
                "source": _ref(d.source),
                "event_type": d.event_type,
                "single_type": d.source.collection != col.PLANT_INSTANCES,
                "tenant_key": d.tenant_key,
                "targets": d.target_keys,
                "locations": d.location_keys,
                "day": d.occurred_at.date().isoformat(),
            }
            for d in named
        ]
        resolved = self._db.aql.execute(
            _RESOLVE,
            bind_vars={"drafts": sought},
            max_runtime=MAX_RUNTIME_SECONDS,
        )
        live = [
            (d, found["plants"])
            for d, found in zip(named, cast("Cursor", resolved), strict=True)
            if found["known"] or not d.is_edit
        ]
        edits: list[Any] = [
            {"source": _ref(d.source), "event_type": d.event_type, "plants": [plant["key"] for plant in plants]}
            for d, plants in live
            if d.is_edit and d.source.collection != col.PLANT_INSTANCES
        ]
        if edits:
            self._db.aql.execute(_RETYPE, bind_vars={"edits": edits}, max_runtime=MAX_RUNTIME_SECONDS)
            self._db.aql.execute(_PRUNE, bind_vars={"edits": edits, "now": stamp}, max_runtime=MAX_RUNTIME_SECONDS)
        rows: list[dict[str, Any]] = [
            {
                "event": self._event(draft, plant, now),
                "changes": self._changes(draft, plant["key"]),
                "is_edit": draft.is_edit,
                "keeps_actor": not draft.states_actor
                and draft.origin is EventOrigin.UNKNOWN
                and draft.actor.kind is EventActorKind.UNKNOWN,
            }
            for draft, plants in live
            for plant in plants
        ]
        if rows:
            self._db.aql.execute(_WRITE, bind_vars={"rows": rows, "now": stamp}, max_runtime=MAX_RUNTIME_SECONDS)

    @staticmethod
    def _event(draft: EventDraft, plant: Mapping[str, str], now: datetime) -> dict[str, Any]:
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
            payload={**draft.payload, **draft.payload_by_plant.get(plant["key"], {})},
            attachment_ids=draft.attachment_ids,
            created_at=now,
            updated_at=now,
        )
        return event.model_dump(by_alias=True, mode="json")

    def _changes(self, draft: EventDraft, plant_key: str = "") -> dict[str, Any]:
        event = self._event(draft, {"key": plant_key or "-", "tenant_key": "-"}, draft.occurred_at)
        return {name: event[name] for name in _EDITABLE}
