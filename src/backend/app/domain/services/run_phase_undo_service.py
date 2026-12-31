"""Undo of the last phase change of a planting run (REQ-013 §4.3b, operator decision 2026-12-29, #3420)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.common.exceptions import NotFoundError, RunPhaseUndoRefusedError
from app.common.types import PlantingRunKey
from app.domain.engines.phase_key_resolver import PhaseKeyResolver
from app.domain.engines.run_phase_undo_engine import RunPhaseUndoEngine
from app.domain.interfaces.run_phase_undo_repository import IRunPhaseUndoReads, IRunPhaseUndoRepository
from app.domain.interfaces.user_repository import IUserRepository
from app.domain.models.care_event import display_performer
from app.domain.models.run_phase_undo import (
    LastRunPhaseUndo,
    RunHistoryState,
    RunPhaseUndoOutcome,
    RunPhaseUndoPlan,
    RunPhaseUndoRefusal,
    RunPhaseUndoStatus,
)
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.phase_change_follower import PhaseChangeFollower, follow_phase_change


class RunPhaseUndoService:
    """Takes back the last phase change of a run as a whole, or says why it cannot.

    The router admits the role ``lead`` only; whose run it is, is decided here with every read and write.
    """

    def __init__(
        self,
        repo: IRunPhaseUndoRepository,
        engine: RunPhaseUndoEngine,
        resolver: PhaseKeyResolver,
        user_repo: IUserRepository,
        notifications: NotificationPropagationService | None = None,
        phase_change_follower: PhaseChangeFollower | None = None,
    ) -> None:
        self._repo = repo
        self._engine = engine
        self._resolver = resolver
        self._user_repo = user_repo
        self._notifications = notifications
        self._phase_change_follower = phase_change_follower

    def status(self, run_key: PlantingRunKey, *, tenant_key: str) -> RunPhaseUndoStatus:
        """Whether the undo is available now, and what it would do."""
        state = self._state(self._repo.reads, run_key, tenant_key=tenant_key)
        last_undo = self._last_undo(state)
        try:
            plan = self._decide(self._repo.reads, state, run_key, tenant_key=tenant_key, now=datetime.now(UTC))
        except RunPhaseUndoRefusedError as refused:
            return RunPhaseUndoStatus(
                available=False, unavailable_reason=RunPhaseUndoRefusal(refused.reason), last_undo=last_undo
            )
        return RunPhaseUndoStatus(
            available=True,
            available_until=self._engine.available_until(plan.record),
            undoes_phase_name=self._name(plan.entry.phase_key) or plan.entry.phase_name,
            restores_phase_name=self._name(plan.record.previous_phase_key),
            moved_plant_count=len(plan.record.plants),
            last_undo=last_undo,
        )

    def undo(self, run_key: PlantingRunKey, *, tenant_key: str, user_key: str) -> RunPhaseUndoOutcome:
        """Undo the last phase change of the run and of the plants it moved; 422 ``run.undo_*`` when it cannot be."""
        now = datetime.now(UTC)

        def decide(reads: IRunPhaseUndoReads) -> RunPhaseUndoPlan:
            state = self._state(reads, run_key, tenant_key=tenant_key)
            return self._decide(reads, state, run_key, tenant_key=tenant_key, now=now)

        plan = self._repo.undo(run_key, decide, tenant_key=tenant_key, user_key=user_key, at=now)
        record = plan.record
        if self._notifications is not None:
            for task_key in plan.returning_task_keys:  # they wait for their phase again (#3473)
                self._notifications.withdraw_task_due(task_key, tenant_key=tenant_key)
        for plant_key, undone_phase_key in plan.undone_phase_keys.items():
            follow_phase_change(
                self._phase_change_follower, plant_key, previous_phase_key=undone_phase_key, tenant_key=tenant_key
            )
        return RunPhaseUndoOutcome(
            run_key=run_key,
            undone_phase_name=self._name(plan.entry.phase_key) or plan.entry.phase_name,
            restored_phase_key=record.previous_phase_key,
            restored_phase_name=self._name(record.previous_phase_key),
            restored_phase_started_at=record.previous_phase_started_at,
            undone_at=now,
            restored_plant_keys=[plant.plant_key for plant in record.plants],
            returned_task_keys=plan.returning_task_keys,
        )

    @staticmethod
    def _state(reads: IRunPhaseUndoReads, run_key: PlantingRunKey, *, tenant_key: str) -> RunHistoryState:
        state = reads.run_state(run_key, tenant_key=tenant_key) if tenant_key else None
        if state is None:
            raise NotFoundError("PlantingRun", run_key)
        return state

    def _decide(
        self,
        reads: IRunPhaseUndoReads,
        state: RunHistoryState,
        run_key: PlantingRunKey,
        *,
        tenant_key: str,
        now: datetime,
    ) -> RunPhaseUndoPlan:
        plan = self._engine.plan(state, now=now)
        if isinstance(plan, RunPhaseUndoRefusal):
            raise RunPhaseUndoRefusedError(plan.value, run_key=run_key)
        # Read only when the run itself allows the undo: a run is opened far more often than undone.
        members = reads.members_state(run_key, plan.record, tenant_key=tenant_key)
        refusal = self._engine.refusal_by_members(plan.record, members)
        if refusal is not None:
            records = [kind.value for kind in members.recorded] if refusal is RunPhaseUndoRefusal.DATA_RECORDED else []
            raise RunPhaseUndoRefusedError(refusal.value, run_key=run_key, records=records)
        return plan.model_copy(
            update={
                "returning_task_keys": [task.task_key for task in members.tasks],
                "undone_phase_keys": {plant.plant_key: plant.current_phase_key for plant in members.plants},
            }
        )

    def _last_undo(self, state: RunHistoryState) -> LastRunPhaseUndo | None:
        undone = [(entry.undone_at, entry) for entry in state.entries if entry.undone_at is not None]
        if not undone:
            return None
        undone_at, entry = max(undone, key=lambda pair: pair[0])
        key = entry.undone_by_user_key
        account = self._user_repo.get_by_key(key) if key else None
        return LastRunPhaseUndo(
            undone_at=undone_at,
            undone_by=display_performer(key, account.display_name if account else None),
            undone_phase_name=self._name(entry.phase_key) or entry.phase_name,
        )

    def _name(self, phase_key: str | None) -> str:
        return self._resolver.resolve_name(phase_key) if phase_key else ""
