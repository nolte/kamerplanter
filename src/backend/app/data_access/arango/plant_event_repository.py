"""ArangoDB store of the plant event index (REQ-055 §11, F-25)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from time import monotonic
from typing import Any, cast

import structlog
from arango.collection import StandardCollection
from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError
from pydantic import ValidationError

from app.common.enums import EventActorKind, EventOrigin, EventVisibility, IdentityStatus, PlantEventType
from app.common.exceptions import WriteConflictError
from app.common.source_changes import SOURCE_COLLECTIONS
from app.data_access.arango import collections as col
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.plant_identity_repository import shared_profiles_of
from app.data_access.arango.transactions import lock_timeout_as_conflict, stream_transaction
from app.domain.engines.storage.storage_key_builder import generate_ulid
from app.domain.interfaces.plant_event_repository import IPlantEventRepository
from app.domain.models.plant_event import (
    RETOLD_ORIGINS,
    EventDraft,
    EventPlan,
    PlantEvent,
    PlantEventSource,
    is_photo_or_milestone,
)
from app.domain.models.plant_event_backfill import BackfillResult, PlantHistory, Recall, StoredEvent
from app.domain.models.plant_identity import IdentityRow
from app.domain.models.plant_timeline import (
    KEPT_INSIDE,
    EventRelease,
    ProfileEvents,
    TimelineCursor,
    TimelineFilter,
    TimelineRow,
    clock_reading,
    instant_text,
)
from app.domain.models.privacy import ANONYMIZED_MARKER
from app.domain.models.public_projection import YearMoments

logger = structlog.get_logger(__name__)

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

#: §9.5 — the profile of the plant rests: paused, blocked or in the archive. What is recorded then waits for a release.
#: ``!= null`` lets the query use the sparse index. It stands right in the ``UPDATE`` where a ``LET`` before it would
#: let the optimizer read a small collection of events as a whole.
_RESTS = f"""LENGTH(
    FOR profile IN {col.PLANT_IDENTITIES}
      FILTER profile.plant_instance_key == {{plant}} AND profile.plant_instance_key != null
      FILTER profile.status != "{IdentityStatus.ACTIVE}"
      LIMIT 1
      RETURN 1
  ) > 0"""

#: An edit may change what kind of event a source is (a note becomes a milestone): the same event goes on.
_RETYPE = f"""
FOR d IN @edits
  FOR e IN {col.PLANT_EVENTS}
    FILTER e.source_ref.collection == d.source.collection AND e.source_ref.key == d.source.key
    FILTER e.event_type != d.event_type
    UPDATE e WITH {{
      event_type: d.event_type,
      waits_for_release: e.waits_for_release == true OR {_RESTS.format(plant="e.plant_instance_key")}
    }} IN {col.PLANT_EVENTS}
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
    UPDATE e WITH {{
      source_deleted_at: null,
      waits_for_release: e.waits_for_release == true OR {_RESTS.format(plant="e.plant_instance_key")},
      updated_at: @now
    }} IN {col.PLANT_EVENTS}
"""

#: Of ``OLD``/``e``: an edit never takes the mark of an event that was told after the fact (PS-SOC-023).
_RETOLD = str([origin.value for origin in sorted(RETOLD_ORIGINS)])

#: PS-SOC-004a — what becomes of a release when its source changes. A level chosen by hand covers the photos it was
#: chosen for: one that is added takes it back. A photo or milestone that appears by itself keeps doing so, unless
#: somebody else adds the photo. While the profile rests (``rests``), what comes new to it waits: a photo, or an event
#: whose source is back.
_GETS_PHOTO = "LENGTH(MINUS(NOT_NULL(r.changes.attachment_ids, []), NOT_NULL({event}.attachment_ids, []))) > 0"
_LOSES_LEVEL = f"""({{event}}.visibility_set_by_hand == true AND {{event}}.visibility != "{EventVisibility.INTERNAL}"
      AND {_GETS_PHOTO})"""
_AFTER_EDIT = f"""released_by_own_action: {{event}}.released_by_own_action == true
      AND (r.is_own OR NOT ({_GETS_PHOTO})),
      visibility: {_LOSES_LEVEL} ? "{EventVisibility.INTERNAL}" : {{event}}.visibility,
      visibility_set_by_hand: {{event}}.visibility_set_by_hand == true AND NOT {_LOSES_LEVEL},
      waits_for_release: {{event}}.waits_for_release == true
        OR (rests AND ({{event}}.source_deleted_at != null OR {_GETS_PHOTO}))"""

#: The insert is repeatable: the same source, type and plant is the same event. Only an edit raises the version, and
#: an edit that does not say who acted leaves what the event says.
_WRITE = f"""
FOR r IN @rows
  LET rests = {_RESTS.format(plant="r.event.plant_instance_key")}
  UPSERT {{
    source_ref: {{
      collection: r.event.source_ref.collection,
      key: r.event.source_ref.key,
      changed_at: r.event.source_ref.changed_at
    }},
    event_type: r.event.event_type,
    plant_instance_key: r.event.plant_instance_key
  }}
  INSERT MERGE(r.event, {{waits_for_release: rests}})
  UPDATE r.is_edit ? MERGE(
    r.changes,
    r.keeps_actor ? {{}} : {{
      origin: OLD.origin IN {_RETOLD} ? OLD.origin : r.event.origin,
      actor: r.event.actor
    }},
    {{{_AFTER_EDIT.format(event="OLD")}}},
    {{payload_version: OLD.payload_version + 1, source_deleted_at: null, updated_at: @now}}
  ) : (OLD.source_deleted_at == null ? {{}} : MERGE(
    r.changes,
    {{{_AFTER_EDIT.format(event="OLD")}}},
    {{payload_version: OLD.payload_version + 1, source_deleted_at: null, updated_at: @now}}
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
    LET rests = {_RESTS.format(plant="e.plant_instance_key")}
    LET origin = r.changes.origin == null OR e.origin IN {_RETOLD} ? e.origin : r.changes.origin
    UPDATE e WITH MERGE(r.changes, {{{_AFTER_EDIT.format(event="e")}}},
      {{origin, payload_version: e.payload_version + 1, updated_at: @now}})
    INTO {col.PLANT_EVENTS}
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
    LET origin = e.origin IN {_RETOLD} ? e.origin : a.origin
    UPDATE e WITH {{origin, actor: a.actor, updated_at: @now}} IN {col.PLANT_EVENTS}
    OPTIONS {{mergeObjects: false}}
"""

#: An event ``e`` with what the timeline says about it. A name is read for an account that is an active member of this
#: garden, and for nobody else.
_ROW = f"""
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
    recorded_at: e.recorded_at,
    origin: e.origin,
    actor: e.actor,
    source_ref: e.source_ref,
    visibility: e.visibility,
    visibility_set_by_hand: e.visibility_set_by_hand == true,
    released_by_own_action: e.released_by_own_action == true,
    recovered_by_reconcile: e.recovered_by_reconcile == true,
    waits_for_release: e.waits_for_release == true,
    checked_texts: e.checked_texts || [],
    held_texts: e.held_texts || [],
    attachment_ids: e.attachment_ids || [],
    payload: e.payload,
    member_name: member.display_name,
    source_exists: source != null,
    source_title: e.source_ref.collection == "{col.PLANT_DIARY_ENTRIES}" ? source.title : null
  }}
"""

#: One page of a plant's timeline (F-27). Ordered by instant, not by spelling; the joins run for the page only.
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
  {_ROW}
"""

#: One event, found by every segment of its path: the plant, and the garden of the plant (PS-SEC-034).
_ONE_EVENT = f"""
FOR e IN {col.PLANT_EVENTS}
  FILTER e._key == @event_key AND e.plant_instance_key == @plant_key AND e.tenant_key == @tenant_key
  FILTER e.source_deleted_at == null
  {_ROW}
"""

_SET_LEVEL = f"""
FOR e IN {col.PLANT_EVENTS}
  FILTER e._key == @event_key AND e.plant_instance_key == @plant_key AND e.tenant_key == @tenant_key
  FILTER e.source_deleted_at == null
  UPDATE e WITH @changes IN {col.PLANT_EVENTS}
  RETURN 1
"""

#: The ``timezone`` of the garden the plant ``@plant_key`` stands in, or null.
_TIMEZONE = f"""
LET plant = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", @plant_key))
LET slot = plant.slot_key == null ? null : DOCUMENT(CONCAT("{col.SLOTS}/", plant.slot_key))
LET bed_key = NOT_NULL(plant.location_key, slot.location_key)
LET bed = bed_key == null ? null : DOCUMENT(CONCAT("{col.LOCATIONS}/", bed_key))
LET site = bed.site_key == null ? null : DOCUMENT(CONCAT("{col.SITES}/", bed.site_key))
LET timezone = site.tenant_key == @tenant_key ? site.timezone : null
"""

#: What a profile may show of its plant (F-44), with the time zone of the garden it stands in. Newest first only to
#: keep the latest ones: what is shown is ordered by the day that is shown.
_OF_PROFILE = f"""
{_TIMEZONE}
RETURN {{
  timezone,
  events: (
    FOR shown IN (
    FOR e IN {col.PLANT_EVENTS}
      FILTER e.plant_instance_key == @plant_key AND e.tenant_key == @tenant_key
      FILTER e.source_deleted_at == null AND e.aggregated_into == null
      LET is_retold = e.recovered_by_reconcile == true OR e.origin IN {_RETOLD}
      LET is_told = e.event_type IN @told_types OR (@tells_own_actions AND e.released_by_own_action == true)
      FILTER e.visibility_set_by_hand == true ? e.visibility == "{EventVisibility.PUBLIC}"
        : is_told AND NOT is_retold AND e.waits_for_release != true
      SORT DATE_TIMESTAMP(e.occurred_at) DESC, e._key DESC
      LIMIT @limit
      RETURN e
    )
      // After the limit: a picture is reachable exactly while the list can name its event.
      FILTER @attachment_id == null OR @attachment_id IN shown.attachment_ids
      RETURN shown
  )
}}
"""

#: The event of a photo in the gallery (F-45); one source has one event for each plant.
_EVENT_OF_PHOTO = f"""
FOR e IN {col.PLANT_EVENTS}
  FILTER e.source_ref.collection == "{col.ATTACHMENTS}" AND e.source_ref.key == @attachment_id
  FILTER e.plant_instance_key == @plant_key AND e.tenant_key == @tenant_key
  FILTER e.source_deleted_at == null
  LIMIT 1
  {_ROW}
"""

#: Kind and moment only: nothing else of an event is needed to count it (PS-UX-017). Unlike ``_OF_PROFILE`` with those a
#: weekly review has retold (``aggregated_into``): the plant was watered, and the review is an event of another kind.
_MOMENTS = f"""
{_TIMEZONE}
RETURN {{
  timezone,
  moments: (
    FOR e IN {col.PLANT_EVENTS}
      FILTER e.plant_instance_key == @plant_key AND e.tenant_key == @tenant_key
      FILTER e.event_type IN @event_types AND e.source_deleted_at == null
      LET at = DATE_TIMESTAMP(e.occurred_at)
      FILTER at >= DATE_TIMESTAMP(@from) AND at < DATE_TIMESTAMP(@to)
      RETURN [e.event_type, e.occurred_at]
  )
}}
"""

_TITLES = f"""
FOR entry IN {col.PLANT_DIARY_ENTRIES}
  FILTER entry._key IN @keys AND entry.tenant_key == @tenant_key AND entry.plant_key == @plant_key
  RETURN [entry._key, entry.title]
"""

# ── Backfill and reconciliation (F-26) ───────────────────────────────────────

#: Nobody waits for a background statement; the task has limits of its own.
MAX_BACKGROUND_STATEMENT_SECONDS = 20.0

_EVENTS_OF_PLANT = f"""
FOR e IN {col.PLANT_EVENTS}
  FILTER e.plant_instance_key == @plant_key AND e.tenant_key == @tenant_key
  RETURN {{event: e, source: DOCUMENT(CONCAT(e.source_ref.collection, "/", e.source_ref.key))}}
"""

_IS_COMPLETE = f"""
FOR e IN {col.PLANT_EVENTS}
  FILTER e.source_ref.collection == "{col.PLANT_INSTANCES}" AND e.source_ref.key == @plant_key
  FILTER e.event_type == "{PlantEventType.PLANTED}"
  LIMIT 1
  RETURN true
"""

#: How a source collection leads to a plant: by the plant itself, by its slot, by its bed.
_NAMES_THE_PLANT: tuple[tuple[str, str], ...] = (
    (col.CARE_CONFIRMATIONS, "d.plant_key == @plant"),
    (col.CARE_EVENTS, "@plant IN d.plant_keys[*]"),
    (col.FEEDING_EVENTS, "d.plant_key == @plant"),
    (col.FEEDING_EVENTS, "@plant IN d.plant_keys[*]"),
    (col.HARVEST_BATCHES, "d.plant_key == @plant"),
    (col.INSPECTIONS, "d.plant_key == @plant"),
    (col.PEST_DETECTIONS, "d.plant_instance_key == @plant"),
    (col.PLANT_DIAGNOSIS_REQUESTS, "d.plant_instance_key == @plant"),
    (col.PLANT_DIARY_ENTRIES, "d.plant_key == @plant"),
    (col.PROPAGATION_EVENTS, "@plant IN d.parent_plant_keys[*]"),
    (col.PROPAGATION_EVENTS, "@plant IN d.child_plant_keys[*]"),
    (col.TREATMENT_APPLICATIONS, "d.plant_key == @plant"),
    (col.WATERING_EVENTS, "@plant IN d.plant_keys[*]"),
    (col.WATERING_LOGS, "@plant IN d.plant_keys[*]"),
)
_NAMES_THE_SLOT: tuple[tuple[str, str], ...] = (
    (col.WATERING_EVENTS, "@slot IN d.slot_keys[*]"),
    (col.WATERING_LOGS, "@slot IN d.slot_keys[*]"),
)
_NAMES_THE_BED: tuple[tuple[str, str], ...] = (
    (
        col.CARE_EVENTS,
        "d.tenant_key == @tenant AND d.location_key == @bed AND d.location_key != null"
        " AND LENGTH(NOT_NULL(d.plant_keys, [])) == 0",
    ),
    (
        col.FEEDING_EVENTS,
        "d.location_key == @bed AND d.location_key != null AND NOT d.plant_key"
        " AND LENGTH(NOT_NULL(d.plant_keys, [])) == 0",
    ),
)


#: All of them, whatever the window: an entry is read with the one before it.
_PHASES_OF_PLANT = f"""
FOR d IN 1..1 OUTBOUND CONCAT("{col.PLANT_INSTANCES}/", @plant_key) {col.PHASE_HISTORY_EDGE}
  RETURN d
"""

_CONFIRMATIONS_OF_LOGS = f"""
FOR key IN @keys
  FOR d IN {col.CARE_CONFIRMATIONS}
    FILTER d.watering_log_key == key AND d.watering_log_key != null
    RETURN d
"""

_LINES_OF_SOURCES = f"""
FOR r IN @refs
  FOR d IN {col.CARE_EVENTS}
    FILTER d.tenant_key == @tenant_key AND d.source_ref.collection == r[0] AND d.source_ref.key == r[1]
    FILTER d.source_ref.collection != null AND d.source_ref.key != null
    RETURN d
"""

_WHICH_ARE_PLANTS = f"""
FOR key IN @keys
  FILTER DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", key)) != null
  RETURN key
"""

#: Whether the account ``who`` must not be named: it is gone, or its erasure is running (PS-PRI-052).
_IS_GONE = f"""(who != null AND who != "" AND who != "{ANONYMIZED_MARKER}" AND (
    DOCUMENT(CONCAT("{col.USERS}/", who)) == null
    OR LENGTH(
      FOR q IN {col.ERASURE_REQUESTS}
        FILTER q.user_key == who AND q.status IN ["in_progress", "partially_completed"]
        LIMIT 1
        RETURN 1
    ) > 0
  ))"""
#: They belong to the account that asked for them (``user_key``) and go with it, event included.
_FINDINGS = (col.PEST_DETECTIONS, col.PLANT_DIAGNOSIS_REQUESTS)
_GONE_ACCOUNTS = f"FOR who IN @accounts FILTER {_IS_GONE} RETURN who"
_NOBODY = f"""{{user_key: "{ANONYMIZED_MARKER}", label: ""}}"""

#: Insert only, and only while plant and source are as they were read. ``ignoreErrors``: the recorder may have written
#: the same event meanwhile; the unique index keeps its one. A finding belongs to the account that made it: its erasure
#: takes it along.
_ADD = f"""
FOR r IN @rows
  LET plant = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", r.event.plant_instance_key))
  FILTER plant != null AND plant.tenant_key == r.event.tenant_key
  LET source = DOCUMENT(CONCAT(r.event.source_ref.collection, "/", r.event.source_ref.key))
  FILTER source != null AND source._rev == r.revision
  LET is_finding = r.event.source_ref.collection IN {list(_FINDINGS)}
  LET owner_gone = is_finding ? FIRST(FOR who IN [source.user_key] RETURN {_IS_GONE}) : false
  FILTER NOT owner_gone
  LET actor_gone = FIRST(FOR who IN [r.event.actor.user_key] RETURN {_IS_GONE})
  INSERT MERGE(r.event, actor_gone ? {{actor: MERGE(r.event.actor, {_NOBODY})}} : {{}}) INTO {col.PLANT_EVENTS}
  OPTIONS {{ignoreErrors: true}}
"""

#: What was deleted between the read of the insert and its commit.
_SETTLE = f"""
FOR key IN @keys
  LET e = DOCUMENT(CONCAT("{col.PLANT_EVENTS}/", key))
  FILTER e != null
  LET orphan = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", e.plant_instance_key)) == null
    OR DOCUMENT(CONCAT(e.source_ref.collection, "/", e.source_ref.key)) == null
  RETURN {{key, orphan, gone: FIRST(FOR who IN [e.actor.user_key] RETURN {_IS_GONE})}}
"""
_DROP = f"FOR key IN @keys REMOVE {{_key: key}} IN {col.PLANT_EVENTS} OPTIONS {{ignoreErrors: true}}"
_UNNAME = f"""
FOR key IN @keys
  UPDATE {{_key: key}} WITH {{actor: {_NOBODY}, updated_at: @now}} IN {col.PLANT_EVENTS} OPTIONS {{ignoreErrors: true}}
"""

_CORRECT = f"""
FOR r IN @rows
  LET e = DOCUMENT(CONCAT("{col.PLANT_EVENTS}/", r.key))
  FILTER e != null AND e._rev == r.event_revision AND e.source_deleted_at == null
  LET source = DOCUMENT(CONCAT(r.source[0], "/", r.source[1]))
  FILTER source != null AND source._rev == r.revision
  LET actor_gone = FIRST(FOR who IN [r.changes.actor.user_key] RETURN {_IS_GONE})
  LET actor = actor_gone ? {{actor: MERGE(r.changes.actor, {_NOBODY})}} : {{}}
  LET rests = {_RESTS.format(plant="e.plant_instance_key")}
  UPDATE e WITH MERGE(r.changes, actor, {{{_AFTER_EDIT.format(event="e")}}},
    {{payload_version: e.payload_version + 1, updated_at: @now}})
  IN {col.PLANT_EVENTS} OPTIONS {{mergeObjects: false}}
  RETURN 1
"""

#: Only while event and source are as they were read: the recorder may have moved the event on to the line of a
#: correction, or a source may be back. The plant is read before its events, so a photo may be in the gallery by now.
_WITHDRAW = f"""
FOR r IN @rows
  LET e = DOCUMENT(CONCAT("{col.PLANT_EVENTS}/", r.key))
  FILTER e != null AND e._rev == r.event_revision AND e.source_deleted_at == null
  LET source = DOCUMENT(CONCAT(e.source_ref.collection, "/", e.source_ref.key))
  FILTER source._rev == r.revision
  LET plant = DOCUMENT(CONCAT("{col.PLANT_INSTANCES}/", e.plant_instance_key))
  FILTER e.source_ref.collection != "{col.ATTACHMENTS}" OR source == null
    OR e.source_ref.key NOT IN NOT_NULL(plant.photo_refs, [])
  UPDATE e WITH {{source_deleted_at: @now, updated_at: @now}} IN {col.PLANT_EVENTS}
  RETURN 1
"""

_PLANT_KEYS = f"""
FOR p IN {col.PLANT_INSTANCES}
  FILTER p.tenant_key == @tenant_key AND p._key > @after
  SORT p._key
  LIMIT @limit
  RETURN p._key
"""

#: What an edit of the source may change on its event.
_EDITABLE = ("occurred_at", "payload", "attachment_ids")


def _ref(source: PlantEventSource) -> dict[str, Any]:
    return {"collection": source.collection, "key": source.key, "changed_at": source.changed_at}


def _background(until: float) -> Any:
    return _limit(until, MAX_BACKGROUND_STATEMENT_SECONDS)


def _rows(cursor: Any) -> list[Any]:
    return list(cast("Cursor", cursor))


def _readable(stored: Mapping[str, Any]) -> PlantEvent | None:
    """An event of an older payload model is left out: a stranger gets neither it nor an error."""
    try:
        return PlantEvent.model_validate(stored)
    except ValidationError:
        logger.warning("plant_event_unreadable", event_type=str(stored.get("event_type"))[:50])
        return None


def _limit(until: float, longest: float = MAX_STATEMENT_SECONDS) -> Any:  # the driver's stub says int
    """The limit of the next statement; raises once the time of the recording is used up."""
    left = until - monotonic()
    if left <= 0:
        raise TimeoutError("the time for recording plant events is used up")
    return min(left, longest)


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
    def apply(
        self, plan: EventPlan, *, now: datetime, until: float, is_shown: Callable[[IdentityRow], bool]
    ) -> list[tuple[str, Exception]]:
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
        refused = self._write_drafts(plan.drafts, now, stamp, until, is_shown)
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
        self,
        drafts: Sequence[EventDraft],
        now: datetime,
        stamp: str,
        until: float,
        is_shown: Callable[[IdentityRow], bool],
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
        self._release_own_actions(writes.rows, until, is_shown)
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

    def _release_own_actions(
        self, rows: Sequence[dict[str, Any]], until: float, is_shown: Callable[[IdentityRow], bool]
    ) -> None:
        """PS-SOC-004a: whoever records a photo or milestone while the profile is seen means it for the profile.

        Decided now and for good: a profile that is seen later does not bring out what was recorded before, and a
        photo added to an entry while nobody sees the profile takes the entry back.
        """
        own = [
            row
            for row in rows
            if row["is_own"]
            and (
                row["event"]["attachment_ids"]
                or is_photo_or_milestone(row["event"]["event_type"], row["event"]["payload"])
            )
        ]
        if not own:
            return
        plants = {row["event"]["plant_instance_key"] for row in own}
        shown = {
            profile.identity.plant_instance_key
            for profile in shared_profiles_of(self._db, plants, max_runtime=_limit(until))
            if is_shown(profile)
        }
        for row in own:
            event = row["event"]
            row["is_own"] = event["plant_instance_key"] in shown
            event["released_by_own_action"] = row["is_own"] and is_photo_or_milestone(
                event["event_type"], event["payload"]
            )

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
            changes = {name: event[name] for name in fields}
            # Its plants are not known here, so neither is who sees them: a photo added to it waits for its release.
            writes.in_place = [{"source": source, "changes": changes, "is_own": False}]
        for plant in plants:
            event = self._event(draft, plant, now)
            changes = {name: event[name] for name in (*_EDITABLE, "place_key")}
            writes.rows += [
                {
                    "event": event,
                    "changes": changes,
                    "is_edit": draft.is_edit and not stays,
                    "keeps_actor": keeps_actor,
                    "is_own": draft.is_own_action,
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
            recovered_by_reconcile=draft.recovered_by_reconcile,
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

    # ── What the profile shows (F-44) ─────────────────────────────────────

    def get_event(self, event_key: str, *, plant_key: str, tenant_key: str) -> TimelineRow | None:
        bind_vars: dict[str, Any] = {"event_key": event_key, "plant_key": plant_key, "tenant_key": tenant_key}
        cursor = self._db.aql.execute(_ONE_EVENT, bind_vars=bind_vars)
        return next((TimelineRow(**row) for row in cast("Cursor", cursor)), None)

    def set_level(
        self,
        event_key: str,
        visibility: EventVisibility | None,
        *,
        release: EventRelease | None,
        plant_key: str,
        tenant_key: str,
        now: datetime,
    ) -> bool:
        changes: dict[str, Any] = {
            "visibility": visibility or EventVisibility.INTERNAL,
            "visibility_set_by_hand": visibility is not None,
            "updated_at": now.isoformat(),
        }
        bind_vars: dict[str, Any] = {
            "event_key": event_key,
            "plant_key": plant_key,
            "tenant_key": tenant_key,
            "changes": changes,
        }
        if release is None:
            if visibility not in KEPT_INSIDE:
                raise ValueError("a level above internal needs a release")
            return bool(_rows(self._db.aql.execute(_SET_LEVEL, bind_vars=bind_vars)))
        if release.checked_texts is not None:
            changes["checked_texts"] = list(release.checked_texts)
        # Exclusive, like every change of a profile: a deletion takes the releases back before this one or after it.
        with (
            lock_timeout_as_conflict("plant_event"),
            stream_transaction(
                self._db, write=(col.PLANT_EVENTS,), exclusive=(col.PLANT_IDENTITIES,), entity="plant_event"
            ) as txn,
        ):
            identities = cast("StandardCollection", txn.collection(col.PLANT_IDENTITIES))
            profile: dict[str, Any] | None = get_document(identities, release.profile_key)
            events = cast("StandardCollection", txn.collection(col.PLANT_EVENTS))
            event: dict[str, Any] = get_document(events, event_key) or {}
            photos: list[str] = event.get("attachment_ids") or []
            is_of_plant = profile is not None and profile.get("plant_instance_key") == plant_key
            if not is_of_plant or not set(photos) <= set(release.photos):
                raise WriteConflictError("plant_event", event_key)
            return bool(_rows(txn.aql.execute(_SET_LEVEL, bind_vars=bind_vars)))

    def list_for_profile(
        self,
        plant_key: str,
        *,
        tenant_key: str,
        told_types: Collection[PlantEventType],
        tells_own_actions: bool,
        limit: int,
        attachment_id: str | None = None,
    ) -> ProfileEvents:
        bind_vars: dict[str, Any] = {
            "plant_key": plant_key,
            "tenant_key": tenant_key,
            "told_types": sorted(told_types),
            "tells_own_actions": tells_own_actions,
            "attachment_id": attachment_id,
            "limit": limit,
        }
        (found,) = _rows(self._db.aql.execute(_OF_PROFILE, bind_vars=bind_vars, max_runtime=MAX_STATEMENT_SECONDS))
        return ProfileEvents(
            timezone=found["timezone"] or "UTC",
            events=[event for stored in found["events"] if (event := _readable(stored)) is not None],
        )

    def get_event_of_photo(self, attachment_id: str, *, plant_key: str, tenant_key: str) -> TimelineRow | None:
        bind_vars: dict[str, Any] = {"attachment_id": attachment_id, "plant_key": plant_key, "tenant_key": tenant_key}
        cursor = self._db.aql.execute(_EVENT_OF_PHOTO, bind_vars=bind_vars, max_runtime=MAX_STATEMENT_SECONDS)
        return next((TimelineRow(**row) for row in cast("Cursor", cursor)), None)

    def timezone_of_plant(self, plant_key: str, *, tenant_key: str) -> str:
        bind_vars: dict[str, Any] = {"plant_key": plant_key, "tenant_key": tenant_key}
        (timezone,) = _rows(self._db.aql.execute(f"{_TIMEZONE} RETURN timezone", bind_vars=bind_vars))
        return timezone or "UTC"

    def moments_around(
        self, year: int, plant_key: str, *, tenant_key: str, event_types: Collection[PlantEventType]
    ) -> YearMoments:
        bind_vars: dict[str, Any] = {
            "plant_key": plant_key,
            "tenant_key": tenant_key,
            "event_types": list(event_types),
            "from": f"{year - 1}-12-31T00:00:00Z",
            "to": f"{year + 1}-01-02T00:00:00Z",
        }
        (found,) = _rows(self._db.aql.execute(_MOMENTS, bind_vars=bind_vars, max_runtime=MAX_STATEMENT_SECONDS))
        return YearMoments(
            timezone=found["timezone"] or "UTC",
            moments=[(PlantEventType(kind), datetime.fromisoformat(at)) for kind, at in found["moments"]],
        )

    def titles_of_entries(self, keys: Collection[str], *, plant_key: str, tenant_key: str) -> dict[str, str]:
        if not keys:
            return {}
        bind_vars: dict[str, Any] = {"keys": list(keys), "plant_key": plant_key, "tenant_key": tenant_key}
        return {key: title for key, title in _rows(self._db.aql.execute(_TITLES, bind_vars=bind_vars)) if title}

    # ── Backfill and reconciliation (F-26) ────────────────────────────────

    def has_complete_timeline(self, plant_key: str) -> bool:
        return bool(list(cast("Cursor", self._db.aql.execute(_IS_COMPLETE, bind_vars={"plant_key": plant_key}))))

    @_unanswered_is_a_timeout()
    def load_history(
        self, plant_key: str, *, tenant_key: str, since: datetime | None, until: float
    ) -> PlantHistory | None:
        plant: dict[str, Any] | None = next(iter(self._documents(col.PLANT_INSTANCES, [plant_key], until)), None)
        if plant is None or not tenant_key or plant.get("tenant_key") != tenant_key:
            return None
        owner: dict[str, Any] = {"plant_key": plant_key, "tenant_key": tenant_key}
        events = self._db.aql.execute(_EVENTS_OF_PLANT, bind_vars=owner, max_runtime=_background(until))
        history = PlantHistory(plant, [StoredEvent(**row) for row in _rows(events)], {})
        found = self._sources(plant, tenant_key, since if history.is_complete else None, until)
        named = {
            key
            for (collection, _), document in found.items()
            if collection in (col.WATERING_EVENTS, col.WATERING_LOGS) and document.get("slot_keys")
            for key in document.get("plant_keys") or []
        }
        plants = (
            _rows(
                self._db.aql.execute(
                    _WHICH_ARE_PLANTS, bind_vars={"keys": sorted(named)}, max_runtime=_background(until)
                )
            )
            if named
            else []
        )
        return replace(history, documents=found, plants_named=frozenset(plants))

    def _documents(self, collection: str, keys: Sequence[str], until: float) -> list[dict[str, Any]]:
        return (
            _rows(
                self._db.aql.execute(
                    _LOAD, bind_vars={"collection": collection, "keys": list(keys)}, max_runtime=_background(until)
                )
            )
            if keys
            else []
        )

    def _sources(
        self, plant: Mapping[str, Any], tenant_key: str, since: datetime | None, until: float
    ) -> dict[tuple[str, str], dict[str, Any]]:
        found: dict[tuple[str, str], dict[str, Any]] = {}

        def add(collection: str, documents: Sequence[dict[str, Any]]) -> None:
            found.update({(collection, str(document["_key"])): document for document in documents})

        lookups = [(names, {"plant": plant["_key"]}) for names in _NAMES_THE_PLANT]
        if plant.get("slot_key"):
            lookups += [(names, {"slot": plant["slot_key"]}) for names in _NAMES_THE_SLOT]
        if plant.get("location_key"):
            lookups += [(names, {"bed": plant["location_key"]}) for names in _NAMES_THE_BED]
        window = {"tenant": tenant_key, "since": since.isoformat() if since else None}
        for (collection, condition), subject in lookups:
            query = f"""
            FOR d IN {collection}
              FILTER {condition}
              FILTER d.tenant_key == null OR d.tenant_key == "" OR d.tenant_key == @tenant
              LET written = NOT_NULL(d.updated_at, d.created_at)
              FILTER @since == null OR written == null OR written >= @since
              RETURN d
            """
            add(
                collection,
                _rows(self._db.aql.execute(query, bind_vars={**subject, **window}, max_runtime=_background(until))),
            )
        add(
            col.PHASE_HISTORIES,
            _rows(
                self._db.aql.execute(
                    _PHASES_OF_PLANT, bind_vars={"plant_key": plant["_key"]}, max_runtime=_background(until)
                )
            ),
        )
        add(col.ATTACHMENTS, self._documents(col.ATTACHMENTS, plant.get("photo_refs") or [], until))

        # A line written later says who acted: its source is read with it, however old.
        for line in [document for (collection, _), document in found.items() if collection == col.CARE_EVENTS]:
            source = line.get("source_ref") or {}
            ref = (source.get("collection"), source.get("key"))
            if ref[1] and ref[0] in SOURCE_COLLECTIONS and ref not in found:
                add(ref[0], self._documents(ref[0], [ref[1]], until))
        logs = [key for collection, key in found if collection == col.WATERING_LOGS]
        add(
            col.CARE_CONFIRMATIONS,
            _rows(
                self._db.aql.execute(_CONFIRMATIONS_OF_LOGS, bind_vars={"keys": logs}, max_runtime=_background(until))
            )
            if logs
            else [],
        )
        refs = [list(ref) for ref in found if ref[0] != col.CARE_EVENTS]
        if refs:
            add(
                col.CARE_EVENTS,
                _rows(
                    self._db.aql.execute(
                        _LINES_OF_SOURCES,
                        bind_vars={"refs": refs, "tenant_key": tenant_key},
                        max_runtime=_background(until),
                    )
                ),
            )
        return self._without_ownerless_findings(found, until)

    def _without_ownerless_findings(
        self, found: dict[tuple[str, str], dict[str, Any]], until: float
    ) -> dict[tuple[str, str], dict[str, Any]]:
        """A finding whose account is gone never gets an event (:data:`_ADD`); it is not missing one either."""
        owners = {ref: document.get("user_key") for ref, document in found.items() if ref[0] in _FINDINGS}
        if not owners:
            return found
        accounts: list[Any] = list(set(owners.values()))
        gone = _rows(
            self._db.aql.execute(_GONE_ACCOUNTS, bind_vars={"accounts": accounts}, max_runtime=_background(until))
        )
        return {ref: document for ref, document in found.items() if ref not in owners or owners[ref] not in gone}

    @_unanswered_is_a_timeout()
    def write_recall(
        self, recall: Recall, plant_key: str, *, tenant_key: str, now: datetime, until: float
    ) -> BackfillResult:
        stamp = now.isoformat()
        plant = {"key": plant_key, "tenant_key": tenant_key}
        rows: list[Any] = [
            {"event": self._event(m.draft, {**plant, "place": m.place_key}, now), "revision": m.revision}
            for m in recall.missing
        ]
        added = 0
        if rows:
            _rows(self._db.aql.execute(_ADD, bind_vars={"rows": rows}, max_runtime=_background(until)))
            keys = [row["event"]["_key"] for row in rows]
            settled = _rows(self._db.aql.execute(_SETTLE, bind_vars={"keys": keys}, max_runtime=_background(until)))
            orphans = [row["key"] for row in settled if row["orphan"]]
            if orphans:
                _rows(self._db.aql.execute(_DROP, bind_vars={"keys": orphans}, max_runtime=_background(until)))
            unnamed = [row["key"] for row in settled if row["gone"] and not row["orphan"]]
            if unnamed:
                _rows(
                    self._db.aql.execute(
                        _UNNAME, bind_vars={"keys": unnamed, "now": stamp}, max_runtime=_background(until)
                    )
                )
            added = len(settled) - len(orphans)
        corrections: list[Any] = [
            {
                "key": c.event_key,
                "event_revision": c.event_revision,
                "source": list(c.source),
                "revision": c.revision,
                "changes": c.changes,
            }
            for c in recall.corrections
        ]
        corrected = (
            _rows(
                self._db.aql.execute(
                    _CORRECT, bind_vars={"rows": corrections, "now": stamp}, max_runtime=_background(until)
                )
            )
            if corrections
            else []
        )
        withdrawals: list[Any] = [
            {"key": w.event_key, "event_revision": w.event_revision, "revision": w.revision} for w in recall.withdrawn
        ]
        withdrawn = (
            _rows(
                self._db.aql.execute(
                    _WITHDRAW, bind_vars={"rows": withdrawals, "now": stamp}, max_runtime=_background(until)
                )
            )
            if withdrawals
            else []
        )
        return BackfillResult(added=added, corrected=len(corrected), withdrawn=len(withdrawn))

    def list_plant_keys(self, tenant_key: str, *, after: str | None, limit: int) -> list[str]:
        bind_vars: dict[str, Any] = {"tenant_key": tenant_key, "after": after or "", "limit": limit}
        return [str(key) for key in cast("Cursor", self._db.aql.execute(_PLANT_KEYS, bind_vars=bind_vars))]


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
