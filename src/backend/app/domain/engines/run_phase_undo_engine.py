"""Whether the last phase change of a planting run can be undone (REQ-013 §4.3b, #3420). Pure decisions, no reads.

The undo is no backward transition: it takes back one recorded change as a whole, or nothing of it. The rule that a
phase does not change backwards (REQ-003) stays with :class:`PhaseTransitionEngine`.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.common.datetimes import ensure_aware_utc
from app.common.enums import PlantingRunStatus
from app.domain.models.phase import MovedPlant, RunTransitionRecord
from app.domain.models.run_phase_undo import (
    MovedPlantState,
    RunHistoryState,
    RunMembersState,
    RunPhaseUndoPlan,
    RunPhaseUndoRefusal,
)

#: Operator decision 2026-12-29: a fixed period, not a setting.
UNDO_PERIOD = timedelta(hours=24)

#: ``transition_reason`` of the entry a run starts with; there is no change before it.
_INITIAL_REASON = "initial"


class RunPhaseUndoEngine:
    def plan(self, state: RunHistoryState, *, now: datetime) -> RunPhaseUndoPlan | RunPhaseUndoRefusal:
        """The transition an undo would take back, judged by the run alone; the refusal if there is none."""
        if state.status not in (PlantingRunStatus.ACTIVE, PlantingRunStatus.HARVESTING):
            return RunPhaseUndoRefusal.RUN_ENDED
        if not state.readable:
            return RunPhaseUndoRefusal.NOT_RECORDED
        current = next((e for e in reversed(state.entries) if e.undone_at is None and e.exited_at is None), None)
        undone = [e.undone_at for e in state.entries if e.undone_at is not None]
        # The entry an undo reopened began before it. It may carry the record of an older transition, which is not
        # offered: only the last change can be taken back, and that was the undo.
        if undone and (current is None or max(undone) > current.entered_at):
            return RunPhaseUndoRefusal.ALREADY_UNDONE
        if current is None or current.transition_reason == _INITIAL_REASON:
            return RunPhaseUndoRefusal.NOTHING_TO_UNDO
        if current.run_transition is None:
            return RunPhaseUndoRefusal.NOT_RECORDED
        if now >= self.available_until(current.run_transition):
            return RunPhaseUndoRefusal.EXPIRED
        if state.current_phase_key != current.phase_key or not self._reopens_what_it_closed(
            state, current.run_transition
        ):
            return RunPhaseUndoRefusal.PHASE_CHANGED
        return RunPhaseUndoPlan(entry=current, record=current.run_transition)

    def refusal_by_members(self, record: RunTransitionRecord, members: RunMembersState) -> RunPhaseUndoRefusal | None:
        """Why what happened to the plants since ``record`` rules the undo out, or ``None``."""
        if not members.readable:
            return RunPhaseUndoRefusal.NOT_RECORDED
        states = {state.plant_key: state for state in members.plants}
        for moved in record.plants:
            state = states.get(moved.plant_key)
            if state is None or not state.in_run:
                return RunPhaseUndoRefusal.PLANT_LEFT
        if members.changed_plant_keys or any(
            not self._stands_where_moved(moved, states[moved.plant_key]) for moved in record.plants
        ):
            return RunPhaseUndoRefusal.PHASE_CHANGED
        if members.recorded:
            return RunPhaseUndoRefusal.DATA_RECORDED
        tasks = {task.task_key: task for task in members.tasks}
        for started in (task for moved in record.plants for task in moved.started_tasks):
            # A task deleted since is the user's decision and stays deleted.
            task = tasks.get(started.task_key)
            if task and (not task.owned or task.status != "pending" or task.due_date != started.started_due_date):
                return RunPhaseUndoRefusal.TASK_CHANGED
        return None

    @staticmethod
    def available_until(record: RunTransitionRecord) -> datetime:
        return (ensure_aware_utc(record.transitioned_at) or record.transitioned_at) + UNDO_PERIOD

    @staticmethod
    def _reopens_what_it_closed(state: RunHistoryState, record: RunTransitionRecord) -> bool:
        """Whether the entries ``record`` closed are the run's own, still closed, and of the phase it goes back to."""
        closed = {entry.key: entry.phase_key for entry in state.entries if entry.exited_at and not entry.undone_at}
        keys = [entry.history_key for entry in record.closed_entries]
        return all(key in closed for key in keys) and (
            not keys or record.previous_phase_key in {closed[key] for key in keys}
        )

    @staticmethod
    def _stands_where_moved(moved: MovedPlant, state: MovedPlantState) -> bool:
        """Whether the entry the transition opened is still the plant's only open one and those it closed exist."""
        open_entries = [entry for entry in state.entries if entry.exited_at is None]
        keys = {entry.key for entry in state.entries}
        return (
            [entry.key for entry in open_entries] == [moved.history_key]
            and open_entries[0].phase_key == state.current_phase_key
            and all(closed.history_key in keys for closed in moved.closed_entries)
        )
