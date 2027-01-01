"""F-30 — defer an open watering reminder the soil does not need, and take it back (REQ-037 §3.4).

One path decides over a watering reminder the balance covers (#3266): the task itself is moved to its new date and
its ``care.watering`` notification follows. No new occurrence is created, the escalation level stays, and "Overdue"
rows already sent are settled. Which day it moves to is :mod:`app.domain.engines.watering_deferral_engine`; this
service selects the tasks, reads the demand records and writes.

The tasks from the watering plan of a run follow the same rules when they are a plain water application
(:mod:`app.domain.engines.watering_task_purity`); one that carries fertilizer stays due. They have no
``care.watering`` row and no escalation, and a run has at most one open deferred task per channel.

Every write is one conditional statement of the repository (:meth:`ITaskRepository.write_watering_deferral`): it only
lands while the task is still pending and stands where it was read, so a completion, a restore or an edit between the
read and the write wins.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time

import structlog
from pydantic import ValidationError as PydanticValidationError

from app.common.datetimes import today_utc
from app.common.enums import ReminderType
from app.common.exceptions import StoredDocumentInvalidError, TaskNotDeferredError
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import require_owned_document
from app.domain.engines.watering_deferral_engine import DeferralDecision, decide_deferral, is_covered_today
from app.domain.engines.watering_task_purity import is_plain_watering, plan_task_channel
from app.domain.interfaces.irrigation_demand_repository import IIrrigationDemandRepository
from app.domain.interfaces.nutrient_plan_repository import INutrientPlanRepository
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.planting_run import PlantingRun
from app.domain.models.task import Task
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.watering_confirmation_scope import readable_run_plan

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
        plan_repo: INutrientPlanRepository,
    ) -> None:
        self._tasks = task_repo
        self._runs = run_repo
        self._demands = demand_repo
        self._plants = plant_repo
        self._notifications = notifications
        self._plans = plan_repo

    # ── System path: after every demand computation ───────────────────

    def _owned_plant(self, plant_key: str, tenant_key: str) -> PlantInstance | None:
        return owned_or_conflict(
            lambda: self._plants.get_by_key(plant_key),
            lambda: self._plants.stored_owner(plant_key) == tenant_key,
            entity="PlantInstance",
            key=plant_key,
        )

    def _owned_run(self, run_key: str, tenant_key: str) -> PlantingRun | None:
        return owned_or_conflict(
            lambda: self._runs.get_by_key(run_key),
            lambda: self._runs.stored_owner(run_key) == tenant_key,
            entity="PlantingRun",
            key=run_key,
        )

    def defer_for_tenant(self, *, tenant_key: str, today: date) -> DeferralRun:
        """Defer, re-target or pull forward one tenant's open watering reminders and plan tasks for *today*."""
        outcome = DeferralRun()
        if not tenant_key:
            return outcome
        due_until = datetime.combine(today, time.max, tzinfo=UTC)
        demand_of_run: dict[str, IrrigationDemand | None] = {}
        self._defer_reminders(outcome, demand_of_run, tenant_key=tenant_key, today=today, due_until=due_until)
        self._defer_plan_tasks(outcome, demand_of_run, tenant_key=tenant_key, today=today, due_until=due_until)
        return outcome

    def _demand(
        self, run_key: str, demand_of_run: dict[str, IrrigationDemand | None], *, tenant_key: str, today: date
    ) -> IrrigationDemand | None:
        """The run's newest demand record up to *today*, read once per pass."""
        if run_key not in demand_of_run:
            demand_of_run[run_key] = self._demands.get_latest_for_run(run_key, tenant_key, on_or_before=today)
        return demand_of_run[run_key]

    def _defer_reminders(
        self,
        outcome: DeferralRun,
        demand_of_run: dict[str, IrrigationDemand | None],
        *,
        tenant_key: str,
        today: date,
        due_until: datetime,
    ) -> None:
        tasks = self._tasks.list_deferrable_watering_tasks(tenant_key=tenant_key, due_until=due_until)
        for start in range(0, len(tasks), _PLANTS_PER_READ):
            page = tasks[start : start + _PLANTS_PER_READ]
            runs = self._runs.get_run_refs_for_plants(
                [task.entity_key for task in page if task.entity_key], tenant_key=tenant_key
            )
            for task in page:
                outcome.examined += 1
                demands: list[IrrigationDemand] = []
                for ref in runs.get(task.entity_key or "", []):
                    demand = self._demand(ref["key"], demand_of_run, tenant_key=tenant_key, today=today)
                    if demand is not None:
                        demands.append(demand)
                decision = decide_deferral(task, demands, today=today)
                if decision is not None and self._move(task, decision, tenant_key=tenant_key):
                    outcome.moved += 1

    # ── System path: the tasks from the watering plan of a run (acceptance-8) ──

    def _defer_plan_tasks(
        self,
        outcome: DeferralRun,
        demand_of_run: dict[str, IrrigationDemand | None],
        *,
        tenant_key: str,
        today: date,
        due_until: datetime,
    ) -> None:
        by_run: dict[str, dict[str | None, list[Task]]] = defaultdict(lambda: defaultdict(list))
        for task in self._tasks.list_deferrable_plan_watering_tasks(tenant_key=tenant_key, due_until=due_until):
            is_plan_task, channel_id = plan_task_channel(task)
            if is_plan_task and task.planting_run_key:
                outcome.examined += 1
                by_run[task.planting_run_key][channel_id].append(task)
        for run_key, by_channel in by_run.items():
            try:
                run = self._owned_run(run_key, tenant_key)
                if run is None or run.tenant_key != tenant_key:
                    continue
                demand = self._demand(run_key, demand_of_run, tenant_key=tenant_key, today=today)
                if demand is None:
                    continue
                plain = self._plain_channels(run_key, list(by_channel), tenant_key=tenant_key)
            except (PydanticValidationError, StoredDocumentInvalidError) as exc:
                # A stored run or plan that no longer validates says nothing about its channels: leave their tasks
                # alone, and go on with the next run.
                logger.warning("watering_deferral_plan_unreadable", run_key=run_key, error_type=type(exc).__name__)
                continue
            for channel_id, tasks in by_channel.items():
                if channel_id in plain:
                    outcome.moved += self._defer_channel(tasks, demand, tenant_key=tenant_key, today=today)
                else:
                    outcome.moved += self._put_back(tasks, tenant_key=tenant_key)

    def _plain_channels(
        self, run_key: str, channel_ids: Sequence[str | None], *, tenant_key: str
    ) -> frozenset[str | None]:
        """Those of *channel_ids* the run's plan gives plain water only; none without a plan the tenant may read."""
        plan_key, plan = readable_run_plan(self._runs, self._plans, run_key, tenant_key=tenant_key)
        if plan_key is None or plan is None:
            return frozenset()
        entries = self._plans.get_phase_entries(plan_key)
        return frozenset(
            channel_id
            for channel_id in channel_ids
            if is_plain_watering(channel_id, entries, schedule=plan.watering_schedule)
        )

    def _defer_channel(self, tasks: list[Task], demand: IrrigationDemand, *, tenant_key: str, today: date) -> int:
        """Apply today's balance to the open tasks of one channel; the number of tasks moved (0 or 1).

        The generator adds a task per due day, so several missed ones can be open at once. They ask for the same
        watering: the oldest one carries the deferral, and the others are closed as ``skipped``, so it stands alone on
        its target day. That holds on every pass without demand, not only on the one that moves the carrier: a pass
        may have ended in between, a close may have lost to another write, or the generator may have added a task at
        the same moment. A task the user reopened is left alone.
        """
        if any(task.deferral_restored_on == today for task in tasks):
            return 0  # the user took this watering back today
        carrier = next((task for task in tasks if task.watering_deferral is not None), tasks[0])
        decision = decide_deferral(carrier, [demand], today=today)
        if decision is not None:
            moved = self._tasks.write_watering_deferral(
                carrier,
                tenant_key=tenant_key,
                due_date=decision.due_date,
                deferral=decision.deferral,
                restored_on=carrier.deferral_restored_on,
            )
            if moved is None:
                return 0  # completed, restored or edited since the read: that change wins
            self._follow(moved, tenant_key=tenant_key)
        # Without demand the carrier is deferred here: by this pass, or by an earlier one that left it in place.
        if is_covered_today([demand], today=today):
            for sibling in tasks:
                if sibling.key != carrier.key and sibling.reopened_at is None:
                    self._skip_superseded(sibling, tenant_key=tenant_key)
        return 0 if decision is None else 1

    def _skip_superseded(self, task: Task, *, tenant_key: str) -> None:
        closed = self._tasks.skip_pending_task(task, tenant_key=tenant_key)
        if closed is None:
            return
        try:
            self._notifications.on_task_completed(closed)
        except Exception:  # noqa: BLE001 — best-effort like every propagation (NFR-007)
            logger.warning("watering_deferral_notification_failed", task_key=closed.key)

    def _put_back(self, tasks: list[Task], *, tenant_key: str) -> int:
        """Return the tasks whose plan gives them fertilizer since they were deferred to their original date."""
        moved = 0
        for task in tasks:
            if task.watering_deferral is None:
                continue
            restored = self._tasks.write_watering_deferral(
                task,
                tenant_key=tenant_key,
                due_date=task.watering_deferral.original_due_date,
                deferral=None,
                restored_on=task.deferral_restored_on,
            )
            if restored is not None:
                self._follow(restored, tenant_key=tenant_key)
                moved += 1
        return moved

    def _move(self, task: Task, decision: DeferralDecision, *, tenant_key: str) -> bool:
        # ``task`` came from this tenant's own selection; the plant is checked like on every other care path (#2107).
        plant = self._owned_plant(task.entity_key or "", tenant_key)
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
        task = require_owned_document(self._tasks.get_task_or_raise, self._tasks, task_key, tenant_key, "Task")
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
        """Retime the task's notification: the plant's ``care.watering`` row, or the ``task.due`` row of a plan task.

        No acting user, so no row is invented.

        Best-effort like every propagation (NFR-007): the task has moved already.
        """
        if plan_task_channel(task)[0]:
            try:
                self._notifications.sync_task_due_notification(task)
            except Exception:  # noqa: BLE001 — a notification problem must not undo or fail the retiming
                logger.warning("watering_deferral_notification_failed", task_key=task.key)
            return
        plant_key = task.entity_key or ""
        plant = self._owned_plant(plant_key, tenant_key)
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
