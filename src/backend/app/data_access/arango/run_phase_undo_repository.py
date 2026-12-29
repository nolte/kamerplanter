"""Reads and the one write of undoing a planting run's last phase change (REQ-013 §4.3b, #3420)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import structlog
from arango.database import StandardDatabase

from app.common.exceptions import NotFoundError
from app.common.types import PlantingRunKey
from app.data_access.arango import collections as col
from app.data_access.arango.transactions import TransactionAql, stream_transaction
from app.domain.interfaces.run_phase_undo_repository import IRunPhaseUndoReads, IRunPhaseUndoRepository
from app.domain.models.phase import PhaseHistory, RunTransitionRecord
from app.domain.models.run_phase_undo import (
    MovedPlantState,
    RecordedKind,
    RunHistoryState,
    RunMembersState,
    RunPhaseUndoPlan,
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

_TASKS = f"""
FOR task IN {col.TASKS}
  FILTER task._key IN @keys AND task.tenant_key == @tenant_key
  RETURN {{task_key: task._key, status: task.status, due_date: task.due_date}}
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

#: A measurement at the plant: a value taken after the dose or in the runoff. The values before a dose describe the
#: solution, not the plant, and are filled in with every watering.
_MEASURED = f"""
LET care = (
  FOR event IN {col.CARE_EVENTS}
    FILTER event.tenant_key == @tenant_key AND event.voided_at == null AND event.superseded_by_key == null
    FILTER LENGTH(event.measurements || []) > 0 AND LENGTH(INTERSECTION(event.plant_keys || [], @plants)) > 0
    FILTER DATE_TIMESTAMP(event.created_at) >= DATE_TIMESTAMP(@since)
      OR DATE_TIMESTAMP(event.performed_at) >= DATE_TIMESTAMP(@since)
    LIMIT 1
    RETURN 1
)
LET feeding = (
  FOR event IN {col.FEEDING_EVENTS}
    FILTER event.tenant_key == @tenant_key
    FILTER event.plant_key IN @plants OR LENGTH(INTERSECTION(event.plant_keys || [], @plants)) > 0
    FILTER event.measured_ec_after != null OR event.measured_ph_after != null
      OR event.runoff_ec != null OR event.runoff_ph != null OR event.runoff_volume_liters != null
    FILTER DATE_TIMESTAMP(event.created_at) >= DATE_TIMESTAMP(@since)
      OR DATE_TIMESTAMP(event.timestamp) >= DATE_TIMESTAMP(@since)
    LIMIT 1
    RETURN 1
)
LET watering = (
  FOR log IN {col.WATERING_LOGS}
    FILTER log.tenant_key == @tenant_key AND LENGTH(INTERSECTION(log.plant_keys || [], @plants)) > 0
    FILTER log.ec_after != null OR log.ph_after != null
      OR log.runoff_ec != null OR log.runoff_ph != null OR log.runoff_volume_liters != null
    FILTER DATE_TIMESTAMP(log.created_at) >= DATE_TIMESTAMP(@since)
      OR DATE_TIMESTAMP(log.logged_at) >= DATE_TIMESTAMP(@since)
    LIMIT 1
    RETURN 1
)
RETURN LENGTH(care) + LENGTH(feeding) + LENGTH(watering) > 0
"""

_HOLD_RUN = f"""
FOR run IN {col.PLANTING_RUNS}
  FILTER run._key == @run_key AND run.tenant_key == @tenant_key
  UPDATE run WITH {{updated_at: @now}} IN {col.PLANTING_RUNS}
  RETURN NEW._key
"""

_MARK_UNDONE = f"""
FOR entry IN {col.PHASE_HISTORIES}
  FILTER entry._key IN @keys
  UPDATE entry WITH {{
    exited_at: @now,
    actual_duration_days: MAX([0, FLOOR(DATE_DIFF(entry.entered_at, @now, 'd', true))]),
    undone_at: @now,
    undone_by_user_key: @user_key,
    updated_at: @now
  }} IN {col.PHASE_HISTORIES}
"""

_REOPEN = f"""
FOR closed IN @closed
  UPDATE closed.history_key WITH {{
    exited_at: null,
    actual_duration_days: null,
    transition_reason: closed.transition_reason,
    updated_at: @now
  }} IN {col.PHASE_HISTORIES}
"""

#: The start is the one the reopened entry holds now, so a start date corrected since stays corrected.
_RESTORE_PLANTS = f"""
FOR moved IN @moved
  LET reopened = moved.history_key == null ? null : DOCUMENT(CONCAT('{col.PHASE_HISTORIES}/', moved.history_key))
  UPDATE moved.plant_key WITH {{
    current_phase_key: moved.phase_key,
    current_phase_started_at: reopened == null ? moved.started_at : reopened.entered_at,
    reversion_count: moved.reversion_count,
    updated_at: @now
  }} IN {col.PLANT_INSTANCES}
"""

_RESTORE_TASKS = f"""
FOR started IN @tasks
  FOR task IN {col.TASKS}
    FILTER task._key == started.task_key
    UPDATE task WITH {{status: 'dormant', due_date: started.due_date, updated_at: @now}} IN {col.TASKS}
    RETURN NEW._key
"""

_RESTORE_RUN = f"""
UPDATE @run_key WITH {{
  current_phase_key: @phase_key,
  current_phase_started_at: @started_at,
  updated_at: @now
}} IN {col.PLANTING_RUNS}
"""

_BY_PLANT = (
    (RecordedKind.HARVEST_BATCH, col.HARVEST_BATCHES, "harvest_date"),
    (RecordedKind.HARVEST_OBSERVATION, col.HARVEST_OBSERVATIONS, "observed_at"),
    (RecordedKind.TREATMENT, col.TREATMENT_APPLICATIONS, "applied_at"),
)


def _entry(doc: dict[str, Any]) -> PhaseHistory:
    return PhaseHistory(**{name: value for name, value in doc.items() if name not in ("_id", "_rev")})


class _RunPhaseUndoReads(IRunPhaseUndoReads):
    def __init__(self, aql: Any) -> None:
        self._aql = aql

    def _rows(self, query: str, **bind_vars: Any) -> list[Any]:
        return list(self._aql.execute(query, bind_vars=bind_vars))

    def run_state(self, run_key: PlantingRunKey, *, tenant_key: str) -> RunHistoryState | None:
        rows = self._rows(_RUN, run_key=run_key, tenant_key=tenant_key)
        if not rows:
            return None
        return RunHistoryState(**{**rows[0], "entries": [_entry(doc) for doc in rows[0]["entries"]]})

    def members_state(
        self, run_key: PlantingRunKey, record: RunTransitionRecord, *, tenant_key: str
    ) -> RunMembersState:
        moved = [plant.plant_key for plant in record.plants]
        since = record.transitioned_at.isoformat()
        rows = self._rows(_PLANTS, run_key=run_key, tenant_key=tenant_key, moved=moved, since=since)
        tasks = [task.task_key for plant in record.plants for task in plant.started_tasks]
        return RunMembersState(
            plants=[
                MovedPlantState(
                    plant_key=row["plant_key"],
                    in_run=row["in_run"],
                    current_phase_key=row["current_phase_key"],
                    entries=[_entry(doc) for doc in row["entries"]],
                )
                for row in rows
                if row["plant_key"] in moved
            ],
            changed_plant_keys=[
                row["plant_key"] for row in rows if row["plant_key"] not in moved and row["changed_since"]
            ],
            tasks=[StartedTaskState(**row) for row in self._rows(_TASKS, keys=tasks, tenant_key=tenant_key)]
            if tasks
            else [],
            recorded=self._recorded(moved, since, tenant_key=tenant_key) if moved else [],
        )

    def _recorded(self, plants: list[str], since: str, *, tenant_key: str) -> list[RecordedKind]:
        kinds = [
            kind
            for kind, collection, dated in _BY_PLANT
            if self._rows(
                _RECORDED_BY_PLANT, **{"@collection": collection, "plants": plants, "since": since, "dated": dated}
            )[0]
        ]
        if self._rows(_MEASURED, plants=plants, since=since, tenant_key=tenant_key)[0]:
            kinds.append(RecordedKind.MEASUREMENT)
        return kinds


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
    ) -> tuple[RunPhaseUndoPlan, list[str]]:
        now = at.isoformat()
        with stream_transaction(self._db, write=_WRITE, read=_READ, entity=col.PLANTING_RUNS) as txn:
            aql: TransactionAql = txn.aql
            # First of all, so that a second undo or a change of the run conflicts here instead of being overwritten.
            held = {"run_key": run_key, "tenant_key": tenant_key, "now": now}
            if not list(aql.execute(_HOLD_RUN, bind_vars=held)):
                raise NotFoundError("PlantingRun", run_key)
            plan = decide(_RunPhaseUndoReads(aql))
            record, plants = plan.record, plan.record.plants

            undone = [plan.entry.key, *(plant.history_key for plant in plants)]
            aql.execute(_MARK_UNDONE, bind_vars={"keys": undone, "user_key": user_key, "now": now})
            closed = [*record.closed_entries, *(entry for plant in plants for entry in plant.closed_entries)]
            aql.execute(_REOPEN, bind_vars={"closed": [entry.model_dump() for entry in closed], "now": now})
            moved = [
                {
                    "plant_key": plant.plant_key,
                    "phase_key": plant.previous_phase_key,
                    "started_at": _iso(plant.previous_phase_started_at),
                    "reversion_count": plant.previous_reversion_count,
                    "history_key": plant.closed_entries[-1].history_key if plant.closed_entries else None,
                }
                for plant in plants
            ]
            aql.execute(_RESTORE_PLANTS, bind_vars={"moved": moved, "now": now})
            tasks = [
                {"task_key": task.task_key, "due_date": _iso(task.previous_due_date)}
                for plant in plants
                for task in plant.started_tasks
            ]
            waiting = [str(key) for key in aql.execute(_RESTORE_TASKS, bind_vars={"tasks": tasks, "now": now})]
            restored = {
                "phase_key": record.previous_phase_key,
                "started_at": _iso(record.previous_phase_started_at),
            }
            aql.execute(_RESTORE_RUN, bind_vars={"run_key": run_key, "now": now, **restored})
        logger.info("run_phase_undone", run_key=run_key, plants=len(plants), tasks=len(waiting))
        return plan, waiting


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None
