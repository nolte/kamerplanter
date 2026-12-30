"""The rules of undoing a run's last phase change (REQ-013 §4.3b, #3420), decision by decision."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.common.enums import PlantingRunStatus
from app.domain.engines.run_phase_undo_engine import RunPhaseUndoEngine
from app.domain.models.phase import ClosedPhaseEntry, MovedPlant, PhaseHistory, RunTransitionRecord, StartedTask
from app.domain.models.run_phase_undo import (
    MovedPlantState,
    RecordedKind,
    RunHistoryState,
    RunMembersState,
    RunPhaseUndoPlan,
    RunPhaseUndoRefusal,
    StartedTaskState,
)

START = datetime(2026, 5, 1, tzinfo=UTC)
CHANGED = datetime(2026, 6, 1, 9, tzinfo=UTC)
DUE = datetime(2026, 6, 3, tzinfo=UTC)

RECORD = RunTransitionRecord(
    transitioned_at=CHANGED,
    closed_entries=[ClosedPhaseEntry(history_key="r1", transition_reason="initial")],
    previous_phase_key="veg",
    previous_phase_started_at=START,
    plants=[
        MovedPlant(
            plant_key="p1",
            history_key="h2",
            closed_entries=[ClosedPhaseEntry(history_key="h1", transition_reason="initial")],
            previous_phase_key="veg",
            previous_phase_started_at=START,
            started_tasks=[StartedTask(task_key="t1", previous_due_date=None, started_due_date=DUE)],
        )
    ],
)


def entry(key: str, phase: str, entered: datetime, exited: datetime | None = None, **fields: Any) -> PhaseHistory:
    owner = "run" if key.startswith("r") else "p1"
    base = {"_key": key, "plant_instance_key": owner, "phase_key": phase, "phase_name": phase, "entered_at": entered}
    return PhaseHistory(**{**base, "exited_at": exited, "transition_reason": "manual", **fields})


def history(*, record: RunTransitionRecord | None = RECORD, status: str = "active") -> RunHistoryState:
    entries = [
        entry("r1", "veg", START, CHANGED, transition_reason="initial"),
        entry("r2", "flower", CHANGED, run_transition=record),
    ]
    return RunHistoryState(status=PlantingRunStatus(status), current_phase_key="flower", entries=entries)


def members(**changes: Any) -> RunMembersState:
    plant = MovedPlantState(
        plant_key="p1",
        in_run=True,
        current_phase_key="flower",
        entries=[entry("h1", "veg", START, CHANGED), entry("h2", "flower", CHANGED)],
    )
    tasks = [StartedTaskState(task_key="t1", status="pending", due_date=DUE)]
    return RunMembersState(**{"plants": [plant], "tasks": tasks, **changes})


def plan(state: RunHistoryState, hours: float = 1) -> RunPhaseUndoPlan | RunPhaseUndoRefusal:
    return RunPhaseUndoEngine().plan(state, now=CHANGED + timedelta(hours=hours))


def test_the_last_transition_is_planned() -> None:
    planned = plan(history())
    assert isinstance(planned, RunPhaseUndoPlan)
    assert (planned.entry.key, planned.record) == ("r2", RECORD)


@pytest.mark.parametrize(("hours", "allowed"), [(23.99, True), (24, False), (48, False)])
def test_the_period_is_twenty_four_hours(hours: float, allowed: bool) -> None:
    planned = plan(history(), hours)
    assert isinstance(planned, RunPhaseUndoPlan) if allowed else planned is RunPhaseUndoRefusal.EXPIRED


@pytest.mark.parametrize("status", ["planned", "completed", "cancelled"])
def test_only_a_running_run_is_undone(status: str) -> None:
    assert plan(history(status=status)) is RunPhaseUndoRefusal.RUN_ENDED


def test_a_transition_without_a_record_is_refused() -> None:
    assert plan(history(record=None)) is RunPhaseUndoRefusal.NOT_RECORDED


def test_a_run_that_never_changed_has_nothing_to_undo() -> None:
    state = history()
    first = state.entries[0].model_copy(update={"exited_at": None})
    assert plan(state.model_copy(update={"entries": [first]})) is RunPhaseUndoRefusal.NOTHING_TO_UNDO
    assert plan(state.model_copy(update={"entries": []})) is RunPhaseUndoRefusal.NOTHING_TO_UNDO


def test_after_an_undo_the_older_record_is_not_offered() -> None:
    reopened = entry("r2", "flower", CHANGED, run_transition=RECORD)
    undone = entry("r3", "harvest", CHANGED + timedelta(hours=1), undone_at=CHANGED + timedelta(hours=2))
    state = history().model_copy(update={"entries": [reopened, undone]})
    assert plan(state, 3) is RunPhaseUndoRefusal.ALREADY_UNDONE


def test_a_run_on_another_phase_than_its_history_is_refused() -> None:
    state = history().model_copy(update={"current_phase_key": "harvest"})
    assert plan(state) is RunPhaseUndoRefusal.PHASE_CHANGED


def refusal(state: RunMembersState) -> RunPhaseUndoRefusal | None:
    return RunPhaseUndoEngine().refusal_by_members(RECORD, state)


def test_untouched_plants_do_not_stand_in_the_way() -> None:
    assert refusal(members()) is None
    assert refusal(members(tasks=[])) is None, "a deleted task stays deleted"


def test_a_plant_that_left_or_is_gone_is_refused() -> None:
    gone = members().plants[0].model_copy(update={"in_run": False})
    assert refusal(members(plants=[gone])) is RunPhaseUndoRefusal.PLANT_LEFT
    assert refusal(members(plants=[])) is RunPhaseUndoRefusal.PLANT_LEFT


@pytest.mark.parametrize(
    "change",
    [
        {"current_phase_key": "harvest"},
        {"entries": [entry("h2", "flower", CHANGED)]},
        {"entries": [entry("h1", "veg", START)]},
        {"entries": [*members().plants[0].entries, entry("h3", "harvest", CHANGED + timedelta(hours=1))]},
    ],
    ids=["other-phase", "previous-deleted", "entry-deleted", "another-open"],
)
def test_a_plant_that_does_not_stand_where_it_was_moved_is_refused(change: dict[str, Any]) -> None:
    plant = members().plants[0].model_copy(update=change)
    assert refusal(members(plants=[plant])) is RunPhaseUndoRefusal.PHASE_CHANGED


def test_a_change_of_a_plant_that_was_not_moved_is_refused() -> None:
    assert refusal(members(changed_plant_keys=["p9"])) is RunPhaseUndoRefusal.PHASE_CHANGED


def test_recorded_data_is_refused() -> None:
    assert refusal(members(recorded=[RecordedKind.HARVEST_BATCH])) is RunPhaseUndoRefusal.DATA_RECORDED


@pytest.mark.parametrize("change", [{"status": "completed"}, {"due_date": DUE + timedelta(days=1)}])
def test_a_started_task_that_changed_is_refused(change: dict[str, Any]) -> None:
    task = members().tasks[0].model_copy(update=change)
    assert refusal(members(tasks=[task])) is RunPhaseUndoRefusal.TASK_CHANGED


def test_an_unreadable_history_counts_as_not_recorded() -> None:
    unreadable = RunHistoryState(status=PlantingRunStatus.ACTIVE, current_phase_key="flower", readable=False)
    assert plan(unreadable) is RunPhaseUndoRefusal.NOT_RECORDED
    refusal = RunPhaseUndoEngine().refusal_by_members(RECORD, members(readable=False))
    assert refusal is RunPhaseUndoRefusal.NOT_RECORDED


@pytest.mark.parametrize(
    "change",
    [
        {"closed_entries": [ClosedPhaseEntry(history_key="of-another-run")]},
        {"closed_entries": [ClosedPhaseEntry(history_key="r2")]},
        {"previous_phase_key": "seedling"},
    ],
    ids=["not-in-the-history", "still-open", "of-another-phase"],
)
def test_a_record_that_does_not_fit_the_history_of_the_run_is_refused(change: dict[str, Any]) -> None:
    assert plan(history(record=RECORD.model_copy(update=change))) is RunPhaseUndoRefusal.PHASE_CHANGED


def test_a_started_task_of_somebody_else_is_refused() -> None:
    tasks = [StartedTaskState(task_key="t1", status="pending", due_date=DUE, owned=False)]
    assert RunPhaseUndoEngine().refusal_by_members(RECORD, members(tasks=tasks)) is RunPhaseUndoRefusal.TASK_CHANGED
