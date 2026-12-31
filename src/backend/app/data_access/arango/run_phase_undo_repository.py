"""Reads and the one write of undoing a planting run's last phase change (REQ-013 §4.3b, #3420)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import structlog
from arango.database import StandardDatabase
from pydantic import ValidationError

from app.common.datetimes import as_utc
from app.common.enums import TaskCategory
from app.common.exceptions import NotFoundError, RunPhaseUndoRefusedError
from app.common.source_changes import SourceAction, SourceChange
from app.common.types import PlantingRunKey
from app.data_access.arango import collections as col
from app.data_access.arango.transactions import TransactionAql, stream_transaction
from app.domain.interfaces.run_phase_undo_repository import IRunPhaseUndoReads, IRunPhaseUndoRepository
from app.domain.models.care_event import PFLSCHG_CATEGORIES
from app.domain.models.phase import PhaseHistory, RunTransitionRecord
from app.domain.models.run_phase_undo import (
    MovedPlantState,
    RecordedKind,
    RunHistoryState,
    RunMembersState,
    RunPhaseUndoPlan,
    RunPhaseUndoRefusal,
    StartedTaskState,
)

logger = structlog.get_logger()

_WRITE = (col.PLANTING_RUNS, col.PLANT_INSTANCES, col.PHASE_HISTORIES, col.TASKS)
_READ = (
    col.PHASE_HISTORY_EDGE,
    col.RUN_CONTAINS,
    col.HARVEST_BATCHES,
    col.HARVEST_OBSERVATIONS,
    col.TREATMENT_APPLICATIONS,
    col.CARE_EVENTS,
    col.FEEDING_EVENTS,
    col.WATERING_LOGS,
    col.WATERING_EVENTS,
    col.SLOTS,
    col.LOCATIONS,
)

#: The history of a run hangs off the run's key under the plant collection, as ``create_plants`` writes it.
_RUN = f"""
FOR run IN {col.PLANTING_RUNS}
  FILTER run._key == @run_key AND run.tenant_key == @tenant_key
  LET entries = (
    FOR edge IN {col.PHASE_HISTORY_EDGE}
      FILTER edge._from == CONCAT('{col.PLANT_INSTANCES}/', run._key)
      LET entry = DOCUMENT(edge._to)
      FILTER entry != null
      SORT DATE_TIMESTAMP(entry.entered_at), DATE_TIMESTAMP(entry.created_at)
      RETURN entry
  )
  RETURN {{status: run.status, current_phase_key: run.current_phase_key, entries: entries}}
"""

#: Every attached or moved plant with its entries that were not undone.
_PLANTS = f"""
LET attached = (
  FOR edge IN {col.RUN_CONTAINS}
    FILTER edge._from == CONCAT('{col.PLANTING_RUNS}/', @run_key) AND edge.detached_at == null
    RETURN PARSE_IDENTIFIER(edge._to).key
)
FOR plant IN {col.PLANT_INSTANCES}
  FILTER plant._key IN UNION_DISTINCT(attached, @moved) AND plant.tenant_key == @tenant_key
  LET entries = (
    FOR edge IN {col.PHASE_HISTORY_EDGE}
      FILTER edge._from == plant._id
      LET entry = DOCUMENT(edge._to)
      FILTER entry != null AND entry.undone_at == null
      SORT DATE_TIMESTAMP(entry.entered_at)
      RETURN entry
  )
  RETURN {{
    plant_key: plant._key,
    in_run: plant._key IN attached AND plant.removed_on == null,
    current_phase_key: plant.current_phase_key,
    entries: entries,
    changed_since: LENGTH(entries) > 1
      AND LENGTH(entries[* FILTER DATE_TIMESTAMP(CURRENT.created_at) >= DATE_TIMESTAMP(@since)]) > 0
  }}
"""

#: Every started task that still exists; ``owned`` is false for a key that is not this tenant's task on this plant.
_TASKS = f"""
FOR started IN @started
  FOR task IN {col.TASKS}
    FILTER task._key == started.task_key
    RETURN {{
      task_key: task._key,
      status: task.status,
      due_date: task.due_date,
      owned: task.tenant_key == @tenant_key
        AND task.entity_type == 'plant_instance' AND task.entity_key == started.plant_key
    }}
"""

_RECORDED_BY_PLANT = """
RETURN LENGTH(
  FOR doc IN @@collection
    FILTER doc.plant_key IN @plants
    FILTER DATE_TIMESTAMP(doc.created_at) >= DATE_TIMESTAMP(@since)
      OR DATE_TIMESTAMP(doc[@dated]) >= DATE_TIMESTAMP(@since)
    LIMIT 1
    RETURN 1
) > 0
"""

#: Where the plants stand: the bed itself, or the bed of the plant's slot.
_PLACES = f"""
FOR plant IN {col.PLANT_INSTANCES}
  FILTER plant._key IN @plants AND plant.tenant_key == @tenant_key
  LET slot = plant.slot_key == null ? null : DOCUMENT(CONCAT('{col.SLOTS}/', plant.slot_key))
  RETURN {{slot_key: plant.slot_key, location_key: plant.location_key || slot.location_key}}
"""

_PARENT_LOCATIONS = f"""
FOR location IN {col.LOCATIONS}
  FILTER location._key IN @keys AND location.parent_location_key != null
  RETURN DISTINCT location.parent_location_key
"""

#: What the care log says of the plants, by category: an entry that names no plant is about every plant standing in its
#: bed or below it (GP-FR-100). A task completed for several plants leaves nothing else that names them. An entry
#: copied from an older record counts by the day of the deed, not by the day of the copy.
_CARE = f"""
FOR event IN {col.CARE_EVENTS}
  FILTER event.tenant_key == @tenant_key AND event.voided_at == null AND event.superseded_by_key == null
  FILTER LENGTH(event.plant_keys || []) == 0
    ? event.location_key IN @beds
    : LENGTH(INTERSECTION(event.plant_keys, @plants)) > 0
  FILTER DATE_TIMESTAMP(event.performed_at) >= DATE_TIMESTAMP(@since)
    OR (event.trigger != 'backfill' AND DATE_TIMESTAMP(event.created_at) >= DATE_TIMESTAMP(@since))
  LET measured = LENGTH(event.measurements || []) > 0 OR event.category == @measuring
  FILTER measured OR event.category == @harvest OR event.category IN @protection
  RETURN DISTINCT {{category: event.category, measured}}
"""

#: A measurement at the plant: a value taken after the dose or in the runoff. The values before a dose describe the
#: solution, not the plant, and are filled in with every watering.
_MEASURED = f"""
LET feeding = (
  FOR event IN {col.FEEDING_EVENTS}
    FILTER event.tenant_key == @tenant_key
    FILTER event.plant_key IN @plants OR LENGTH(INTERSECTION(event.plant_keys || [], @plants)) > 0
      OR (!event.plant_key AND LENGTH(event.plant_keys || []) == 0 AND event.location_key IN @beds)
    FILTER event.measured_ec_after != null OR event.measured_ph_after != null
      OR event.runoff_ec != null OR event.runoff_ph != null OR event.runoff_volume_liters != null
    FILTER DATE_TIMESTAMP(event.created_at) >= DATE_TIMESTAMP(@since)
      OR DATE_TIMESTAMP(event.timestamp) >= DATE_TIMESTAMP(@since)
    LIMIT 1
    RETURN 1
)
LET logs = (
  FOR log IN {col.WATERING_LOGS}
    FILTER log.tenant_key == @tenant_key
    FILTER LENGTH(INTERSECTION(log.plant_keys || [], @plants)) > 0
      OR LENGTH(INTERSECTION(log.slot_keys || [], @slots)) > 0
    FILTER log.ec_after != null OR log.ph_after != null
      OR log.runoff_ec != null OR log.runoff_ph != null OR log.runoff_volume_liters != null
    FILTER DATE_TIMESTAMP(log.created_at) >= DATE_TIMESTAMP(@since)
      OR DATE_TIMESTAMP(log.logged_at) >= DATE_TIMESTAMP(@since)
    LIMIT 1
    RETURN 1
)
LET waterings = (
  FOR event IN {col.WATERING_EVENTS}
    FILTER event.tenant_key == @tenant_key
    LET targets = UNION_DISTINCT(event.plant_keys || [], event.slot_keys || [])
    FILTER LENGTH(INTERSECTION(targets, UNION_DISTINCT(@plants, @slots))) > 0
    FILTER event.runoff_ec != null OR event.runoff_ec_ms != null OR event.runoff_ph != null
    FILTER DATE_TIMESTAMP(event.created_at) >= DATE_TIMESTAMP(@since)
      OR DATE_TIMESTAMP(event.watered_at) >= DATE_TIMESTAMP(@since)
    LIMIT 1
    RETURN 1
)
RETURN LENGTH(feeding) + LENGTH(logs) + LENGTH(waterings) > 0
"""

_HOLD_RUN = f"""
FOR run IN {col.PLANTING_RUNS}
  FILTER run._key == @run_key AND run.tenant_key == @tenant_key
  UPDATE run WITH {{updated_at: @now}} IN {col.PLANTING_RUNS}
  RETURN NEW._key
"""

# Every write below names its row through the verified run or plant and the state the decision saw, and answers what it
# wrote. The keys come out of a stored snapshot: one that is gone, foreign or in another state must not be written.

#: The history entry ``item.history_key`` of the run or plant ``item.owner``.
_ENTRY_OF_OWNER = f"""
FOR item IN @items
  FOR edge IN {col.PHASE_HISTORY_EDGE}
    FILTER edge._from == CONCAT('{col.PLANT_INSTANCES}/', item.owner)
      AND edge._to == CONCAT('{col.PHASE_HISTORIES}/', item.history_key)
    FOR entry IN {col.PHASE_HISTORIES}
      FILTER entry._id == edge._to AND entry.undone_at == null
"""

_MARK_UNDONE = f"""{_ENTRY_OF_OWNER}
      FILTER entry.exited_at == null
      LET days = MAX([0, FLOOR(DATE_DIFF(entry.entered_at, @now, 'd', true))])
      UPDATE entry WITH MERGE(@undone, {{actual_duration_days: days}}) IN {col.PHASE_HISTORIES}
      RETURN NEW._key
"""

_REOPEN = f"""{_ENTRY_OF_OWNER}
      FILTER entry.exited_at != null
      UPDATE entry WITH {{
        exited_at: null,
        actual_duration_days: null,
        transition_reason: item.transition_reason,
        updated_at: @now
      }} IN {col.PHASE_HISTORIES}
      RETURN NEW._key
"""

#: The start is the one the reopened entry holds now, so a start date corrected since stays corrected.
_RESTORE_PLANTS = f"""
FOR moved IN @moved
  LET opened = DOCUMENT(CONCAT('{col.PHASE_HISTORIES}/', moved.opened_key))
  LET reopened = moved.history_key == null ? null : DOCUMENT(CONCAT('{col.PHASE_HISTORIES}/', moved.history_key))
  FOR plant IN {col.PLANT_INSTANCES}
    FILTER plant._key == moved.plant_key AND plant.tenant_key == @tenant_key
      AND plant.removed_on == null AND plant.current_phase_key == opened.phase_key
    UPDATE plant WITH {{
      current_phase_key: moved.phase_key,
      current_phase_started_at: reopened == null ? moved.started_at : reopened.entered_at,
      reversion_count: moved.reversion_count,
      updated_at: @now
    }} IN {col.PLANT_INSTANCES}
    RETURN NEW._key
"""

_RESTORE_TASKS = f"""
FOR started IN @tasks
  FOR task IN {col.TASKS}
    FILTER task._key == started.task_key AND task.tenant_key == @tenant_key
      AND task.entity_type == 'plant_instance' AND task.entity_key == started.plant_key AND task.status == 'pending'
    UPDATE task WITH {{
      status: 'dormant', due_date: started.due_date, acting_user_key: null, updated_at: @now
    }} IN {col.TASKS}
    RETURN NEW._key
"""

_RESTORE_RUN = f"""
FOR run IN {col.PLANTING_RUNS}
  FILTER run._key == @run_key AND run.tenant_key == @tenant_key AND run.current_phase_key == @undone_phase_key
  UPDATE run WITH {{
    current_phase_key: @phase_key,
    current_phase_started_at: @started_at,
    updated_at: @now
  }} IN {col.PLANTING_RUNS}
  RETURN NEW._key
"""

_BY_PLANT = (
    (RecordedKind.HARVEST_BATCH, col.HARVEST_BATCHES, "harvest_date"),
    (RecordedKind.HARVEST_OBSERVATION, col.HARVEST_OBSERVATIONS, "observed_at"),
    (RecordedKind.TREATMENT, col.TREATMENT_APPLICATIONS, "applied_at"),
)


def _entries(owner_key: str, docs: list[dict[str, Any]]) -> list[PhaseHistory] | None:
    """The stored history, naive instants read as UTC; ``None`` when a legacy entry cannot be read."""
    try:
        entries = [PhaseHistory(**{name: v for name, v in doc.items() if name not in ("_id", "_rev")}) for doc in docs]
    except ValidationError as error:
        fields = sorted({".".join(str(part) for part in found["loc"]) for found in error.errors()})
        logger.warning("run_phase_undo_history_unreadable", owner_key=owner_key, fields=fields)
        return None
    return [
        entry.model_copy(
            update={name: as_utc(getattr(entry, name)) for name in ("entered_at", "exited_at", "undone_at")}
        )
        for entry in entries
    ]


class _RunPhaseUndoReads(IRunPhaseUndoReads):
    def __init__(self, aql: Any) -> None:
        self._aql = aql

    def _rows(self, query: str, **bind_vars: Any) -> list[Any]:
        return list(self._aql.execute(query, bind_vars=bind_vars))

    def run_state(self, run_key: PlantingRunKey, *, tenant_key: str) -> RunHistoryState | None:
        rows = self._rows(_RUN, run_key=run_key, tenant_key=tenant_key)
        if not rows:
            return None
        entries = _entries(run_key, rows[0]["entries"])
        return RunHistoryState(**{**rows[0], "entries": entries or [], "readable": entries is not None})

    def members_state(
        self, run_key: PlantingRunKey, record: RunTransitionRecord, *, tenant_key: str
    ) -> RunMembersState:
        moved = [plant.plant_key for plant in record.plants]
        since = record.transitioned_at.isoformat()
        rows = self._rows(_PLANTS, run_key=run_key, tenant_key=tenant_key, moved=moved, since=since)
        histories = {
            row["plant_key"]: _entries(row["plant_key"], row["entries"]) for row in rows if row["plant_key"] in moved
        }
        started = [
            {"task_key": task.task_key, "plant_key": plant.plant_key}
            for plant in record.plants
            for task in plant.started_tasks
        ]
        return RunMembersState(
            readable=None not in histories.values(),
            plants=[
                MovedPlantState(
                    plant_key=row["plant_key"],
                    in_run=row["in_run"],
                    current_phase_key=row["current_phase_key"],
                    entries=histories[row["plant_key"]] or [],
                )
                for row in rows
                if row["plant_key"] in histories
            ],
            changed_plant_keys=[
                row["plant_key"] for row in rows if row["plant_key"] not in moved and row["changed_since"]
            ],
            tasks=[StartedTaskState(**row) for row in self._rows(_TASKS, started=started, tenant_key=tenant_key)]
            if started
            else [],
            recorded=self._recorded(moved, since, tenant_key=tenant_key) if moved else [],
        )

    def _recorded(self, plants: list[str], since: str, *, tenant_key: str) -> list[RecordedKind]:
        kinds = {
            kind
            for kind, collection, dated in _BY_PLANT
            if self._rows(
                _RECORDED_BY_PLANT, **{"@collection": collection, "plants": plants, "since": since, "dated": dated}
            )[0]
        }
        places = self._rows(_PLACES, plants=plants, tenant_key=tenant_key)
        scope = {
            "plants": plants,
            "beds": self._beds_above({row["location_key"] for row in places if row["location_key"]}),
            "since": since,
            "tenant_key": tenant_key,
        }
        slots = [row["slot_key"] for row in places if row["slot_key"]]
        if self._rows(_MEASURED, slots=slots, **scope)[0]:
            kinds.add(RecordedKind.MEASUREMENT)
        harvest, protection = TaskCategory.HARVEST.value, sorted(PFLSCHG_CATEGORIES)
        for row in self._rows(
            _CARE, harvest=harvest, protection=protection, measuring=TaskCategory.EC_CHECK.value, **scope
        ):
            if row["measured"]:
                kinds.add(RecordedKind.MEASUREMENT)
            if row["category"] == harvest:
                kinds.add(RecordedKind.HARVEST_BATCH)
            if row["category"] in protection:
                kinds.add(RecordedKind.TREATMENT)
        return [kind for kind in RecordedKind if kind in kinds]

    def _beds_above(self, location_keys: set[str]) -> list[str]:
        """The locations and every one they lie in: an entry about a bed is about its sub-locations as well."""
        found, level = set(location_keys), set(location_keys)
        while level:
            level = set(self._rows(_PARENT_LOCATIONS, keys=sorted(level))) - found
            found |= level
        return sorted(found)


class ArangoRunPhaseUndoRepository(IRunPhaseUndoRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    @property
    def reads(self) -> IRunPhaseUndoReads:
        return _RunPhaseUndoReads(self._db.aql)

    def undo(
        self,
        run_key: PlantingRunKey,
        decide: Callable[[IRunPhaseUndoReads], RunPhaseUndoPlan],
        *,
        tenant_key: str,
        user_key: str,
        at: datetime,
    ) -> RunPhaseUndoPlan:
        now = at.isoformat()
        with stream_transaction(self._db, write=_WRITE, read=_READ, entity=col.PLANTING_RUNS) as txn:
            aql: TransactionAql = txn.aql
            # First of all, so that a second undo or a change of the run conflicts here instead of being overwritten.
            held = {"run_key": run_key, "tenant_key": tenant_key, "now": now}
            if not list(aql.execute(_HOLD_RUN, bind_vars=held)):
                raise NotFoundError("PlantingRun", run_key)
            plan = decide(_RunPhaseUndoReads(aql))
            record, plants = plan.record, plan.record.plants

            def write(query: str, expected: list[str | None], **bind_vars: Any) -> None:
                """Run one write; the undo is refused as a whole when it did not reach exactly the rows it names."""
                if set(aql.execute(query, bind_vars={**bind_vars, "now": now})) != set(expected):
                    raise RunPhaseUndoRefusedError(RunPhaseUndoRefusal.PHASE_CHANGED.value, run_key=run_key)

            opened = [(run_key, plan.entry.key), *((plant.plant_key, plant.history_key) for plant in plants)]
            write(
                _MARK_UNDONE,
                [key for _owner, key in opened],
                items=[{"owner": owner, "history_key": key} for owner, key in opened],
                undone={"exited_at": now, "undone_at": now, "undone_by_user_key": user_key, "updated_at": now},
            )
            for _owner, key in opened:
                txn.report_change(SourceChange(col.PHASE_HISTORIES, str(key), SourceAction.EDITED))
            closed = [
                {"owner": owner, **entry.model_dump()}
                for owner, entries in (
                    (run_key, record.closed_entries),
                    *((plant.plant_key, plant.closed_entries) for plant in plants),
                )
                for entry in entries
            ]
            write(_REOPEN, [item["history_key"] for item in closed], items=closed)
            write(
                _RESTORE_PLANTS,
                [plant.plant_key for plant in plants],
                moved=[
                    {
                        "plant_key": plant.plant_key,
                        "opened_key": plant.history_key,
                        "phase_key": plant.previous_phase_key,
                        "started_at": _iso(plant.previous_phase_started_at),
                        "reversion_count": plant.previous_reversion_count,
                        "history_key": plant.closed_entries[-1].history_key if plant.closed_entries else None,
                    }
                    for plant in plants
                ],
                tenant_key=tenant_key,
            )
            write(
                _RESTORE_TASKS,
                list(plan.returning_task_keys),
                tasks=[
                    {
                        "task_key": task.task_key,
                        "plant_key": plant.plant_key,
                        "due_date": _iso(task.previous_due_date),
                    }
                    for plant in plants
                    for task in plant.started_tasks
                    if task.task_key in plan.returning_task_keys
                ],
                tenant_key=tenant_key,
            )
            write(
                _RESTORE_RUN,
                [run_key],
                run_key=run_key,
                tenant_key=tenant_key,
                undone_phase_key=plan.entry.phase_key,
                phase_key=record.previous_phase_key,
                started_at=_iso(record.previous_phase_started_at),
            )
        logger.info("run_phase_undone", run_key=run_key, plants=len(plants), tasks=len(plan.returning_task_keys))
        return plan


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None
