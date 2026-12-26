"""F-30 — defer an open watering reminder the soil does not need, and take it back (REQ-037 §3.4).

One path decides over a watering reminder the balance covers (#3266): the task itself is moved to its new date and
its ``care.watering`` notification follows. No new occurrence is created, the escalation level stays, and "Overdue"
rows already sent are settled. Which day it moves to is :mod:`app.domain.engines.watering_deferral_engine`; this
service selects the tasks, reads the demand records and writes.

Every write is one conditional statement of the repository (:meth:`ITaskRepository.write_watering_deferral`): it only
lands while the task is still pending and stands where it was read, so a completion, a restore or an edit between the
read and the write wins.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time

import structlog

from app.common.datetimes import today_utc
from app.common.enums import ReminderType
from app.common.exceptions import TaskNotDeferredError
from app.common.tenant_guard import verify_tenant_ownership
from app.domain.engines.watering_deferral_engine import DeferralDecision, decide_deferral
from app.domain.interfaces.irrigation_demand_repository import IIrrigationDemandRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.task import Task
from app.domain.services.notification_propagation_service import NotificationPropagationService

logger = structlog.get_logger(__name__)

#: Plants whose runs are read in one query.
_PLANTS_PER_READ = 500


def answers_deferred_reminder(
    task_repo: ITaskRepository | None, plant_key: str, reminder_type: ReminderType, *, tenant_key: str
) -> bool:
    """Whether a confirmation written now answers a watering reminder that was deferred (F-30 acceptance-4).

    Asked by every writer of a watering confirmation **before** it closes the task, so the stretched interval stays
    out of the adaptive learning whichever path the user confirmed on.
    """
    if task_repo is None or not tenant_key or reminder_type != ReminderType.WATERING:
        return False
    task = task_repo.find_open_care_task(plant_key, reminder_type, tenant_key, include_completed_today=False)
    return isinstance(task, Task) and task.was_deferred


@dataclass
class DeferralRun:
    """What one pass over a tenant's watering reminders did."""

    examined: int = 0
    moved: int = 0


class WateringDeferralService:
    def __init__(
        self,
        task_repo: ITaskRepository,
        run_repo: IPlantingRunRepository,
        demand_repo: IIrrigationDemandRepository,
        plant_repo: IPlantInstanceRepository,
        notifications: NotificationPropagationService,
    ) -> None:
        self._tasks = task_repo
        self._runs = run_repo
        self._demands = demand_repo
        self._plants = plant_repo
        self._notifications = notifications

    # ── System path: after every demand computation ───────────────────

    def defer_for_tenant(self, *, tenant_key: str, today: date) -> DeferralRun:
        """Defer, re-target or pull forward the open watering reminders of one tenant for the balance day *today*."""
        outcome = DeferralRun()
        if not tenant_key:
            return outcome
        tasks = self._tasks.list_deferrable_watering_tasks(
            tenant_key=tenant_key, due_until=datetime.combine(today, time.max, tzinfo=UTC)
        )
        demand_of_run: dict[str, IrrigationDemand | None] = {}
        for start in range(0, len(tasks), _PLANTS_PER_READ):
            page = tasks[start : start + _PLANTS_PER_READ]
            runs = self._runs.get_run_refs_for_plants(
                [task.entity_key for task in page if task.entity_key], tenant_key=tenant_key
            )
            for task in page:
                outcome.examined += 1
                demands: list[IrrigationDemand] = []
                for ref in runs.get(task.entity_key or "", []):
                    run_key = ref["key"]
                    if run_key not in demand_of_run:
                        demand_of_run[run_key] = self._demands.get_latest_for_run(
                            run_key, tenant_key, on_or_before=today
                        )
                    demand = demand_of_run[run_key]
                    if demand is not None:
                        demands.append(demand)
                decision = decide_deferral(task, demands, today=today)
                if decision is not None and self._move(task, decision, tenant_key=tenant_key):
                    outcome.moved += 1
        return outcome

    def _move(self, task: Task, decision: DeferralDecision, *, tenant_key: str) -> bool:
        # ``task`` came from this tenant's own selection; the plant is checked like on every other care path (#2107).
        plant = self._plants.get_by_key(task.entity_key or "")
        if plant is None or plant.tenant_key != tenant_key or plant.removed_on is not None:
            return False
        moved = self._tasks.write_watering_deferral(
            task,
            tenant_key=tenant_key,
            due_date=decision.due_date,
            deferral=decision.deferral,
            restored_on=task.deferral_restored_on,
        )
        if moved is None:
            return False  # completed, restored or edited since the read: that change wins
        self._follow(moved, tenant_key=tenant_key)
        return True

    # ── User path: take a deferred task back ──────────────────────────

    def restore(self, task_key: str, *, tenant_key: str) -> Task:
        """Put a deferred task of *tenant_key* back on its original due date (acceptance-2).

        It is not deferred again on the current UTC day, the day the balance record is keyed by.

        Raises:
            NotFoundError: the task does not exist or belongs to another tenant (404 alike).
            TaskNotDeferredError: the task carries no deferral, is not pending any more, or changed at the same time.
        """
        task = self._tasks.get_task_or_raise(task_key)
        verify_tenant_ownership(task, tenant_key, "Task")
        if task.watering_deferral is None:
            raise TaskNotDeferredError
        restored = self._tasks.write_watering_deferral(
            task,
            tenant_key=tenant_key,
            due_date=task.watering_deferral.original_due_date,
            deferral=None,
            restored_on=today_utc(),
        )
        if restored is None:
            raise TaskNotDeferredError
        self._follow(restored, tenant_key=tenant_key)
        return restored

    # ── The notification follows ──────────────────────────────────────

    def _follow(self, task: Task, *, tenant_key: str) -> None:
        """Retime the plant's ``care.watering`` row with the task; no acting user, so no row is invented.

        Best-effort like every propagation (NFR-007): the task has moved already.
        """
        plant_key = task.entity_key or ""
        plant = self._plants.get_by_key(plant_key)
        # The same predicate as in ``_move``: a task that points at another tenant's plant must not reveal its name.
        label = None
        if plant is not None and plant.tenant_key == tenant_key:
            label = plant.plant_name or plant.instance_id
        try:
            self._notifications.sync_care_notification(
                tenant_key=tenant_key,
                user_key="",
                plant_key=plant_key,
                plant_label=label or plant_key,
                reminder_type=ReminderType.WATERING,
                due_date=task.due_date,
                task_key=task.key,
                settle_escalations=task.watering_deferral is not None,
            )
        except Exception:  # noqa: BLE001 — a notification problem must not undo or fail the retiming
            logger.warning("watering_deferral_notification_failed", task_key=task.key)
