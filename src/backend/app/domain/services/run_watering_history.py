"""When a run was last watered, and which of its plan tasks that watering answers (REQ-004 §4.7, #3450).

The generator of the plan tasks, the watering dates of a run and both confirmation paths read this one answer. A
watering is recorded in one of two collections - the run tab writes ``watering_events``, the log form
``watering_logs`` - or only as a plan task somebody completed in the task list. A plan task that was skipped counts
like a completed one: the next is due an interval later, not with the next run of the generator. A supplemental
watering (``is_supplemental``, REQ-014) comes on top of the plan and answers nothing here.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from app.common.datetimes import today_utc
from app.common.enums import ApplicationMethod, TaskCategory, TaskStatus
from app.common.exceptions import TaskMissingError
from app.domain.engines.watering_task_purity import applications_of_the_same_kind, plan_task_channel, plan_task_day
from app.domain.models.nutrient_plan import MAX_WATERING_INTERVAL_DAYS
from app.domain.services.watering_confirmation_scope import require_open_task

if TYPE_CHECKING:
    from app.domain.interfaces.task_completion_repository import TransitionContext
    from app.domain.interfaces.task_repository import ITaskRepository
    from app.domain.interfaces.watering_repository import IWateringRepository
    from app.domain.models.task import Task

_OPEN = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)

#: The longest interval a schedule can have: an older watering answers no question an interval asks.
_LONGEST_INTERVAL = timedelta(days=MAX_WATERING_INTERVAL_DAYS)


def last_recorded_watering(
    watering_repo: IWateringRepository | None,
    run_key: str,
    channel_id: str | None,
    method: ApplicationMethod,
    *,
    tenant_key: str,
    leaving_out: Collection[str],
) -> date | None:
    """The last day most plants of the run were watered this way, from both record collections.

    ``leaving_out`` are the plants the plan does not water now; they do not count among the plants of the run.
    """
    if watering_repo is None or not tenant_key:
        return None
    return watering_repo.get_last_watering_date_for_run(
        run_key,
        tenant_key=tenant_key,
        channel_id=channel_id,
        methods=applications_of_the_same_kind(method),
        # recurrence-owner-ok: how far back the query looks, not a next date.
        since=today_utc() - _LONGEST_INTERVAL,
        leaving_out=leaving_out,
    )


def last_settled_task_date(
    task_repo: ITaskRepository | None,
    run_key: str,
    task_prefix: str,
    *,
    tenant_key: str,
    other_channels: Collection[str] = (),
) -> date | None:
    """The last day a plan task with the name prefix ``task_prefix`` was completed or skipped.

    For the prefix of the whole run a channel's task counts only when it was completed, and not for a channel in
    ``other_channels``, which applies something else (see ``channels_of_another_kind``).

    Only a task of the run's own tenant counts; a run without a tenant has tasks without one.
    """
    if task_repo is None:
        return None
    days = [
        task.completed_at.date()
        for task in task_repo.find_by_field("planting_run_key", run_key)
        if task.tenant_key == tenant_key
        and task.category == TaskCategory.FEEDING
        and _settles(task, run_key, task_prefix, other_channels)
        and task.completed_at is not None
    ]
    return max(days, default=None)


def _settles(task: Task, run_key: str, task_prefix: str, other_channels: Collection[str]) -> bool:
    is_plan_task, channel_id = plan_task_channel(task)
    if not is_plan_task:
        return False
    if plan_task_prefix(run_key, channel_id) == task_prefix:
        return task.status in (TaskStatus.COMPLETED, TaskStatus.SKIPPED)
    return (
        task_prefix == plan_task_prefix(run_key, None)
        and task.status == TaskStatus.COMPLETED
        and channel_id not in other_channels
    )


def last_watering(recorded: date | None, settled: date | None) -> date | None:
    """The later of the two answers above."""
    return max((day for day in (recorded, settled) if day is not None), default=None)


def plan_task_prefix(run_key: str, channel_id: str | None) -> str:
    return f"watering:{run_key}:" if channel_id is None else f"watering:{run_key}:{channel_id}:"


def close_answered_plan_tasks(
    task_repo: ITaskRepository,
    run_key: str,
    channel_id: str | None,
    *,
    tenant_key: str,
    watered_at: datetime,
    on_closed: Callable[[Task], object] | None = None,
) -> int:
    """Complete the open plan tasks of the channel (``None``: of the whole run) that ``watered_at`` answers.

    The catch-up of the daily run for a watering that is stored already; a confirmation closes its tasks in its own
    transaction (:func:`answer_tasks_of_the_run`).

    Those are the tasks made for that day or an earlier one, a deferred one included. A task the user opened again
    after the watering stays open, and so does everything the generator did not name. A task somebody else skipped
    or completed since it was read here keeps that answer and is not counted. ``on_closed`` ends the notifications of
    each task closed here.
    """
    if not tenant_key:
        return 0
    closed = 0
    for task in _answered_plan_tasks(task_repo, run_key, channel_id, tenant_key=tenant_key, watered_at=watered_at):
        completed = task_repo.complete_task_unless_settled(task, tenant_key=tenant_key, completed_at=watered_at)
        if completed is not None:
            closed += 1
            if on_closed is not None:
                on_closed(completed)
    return closed


def _answered_plan_tasks(
    task_repo: ITaskRepository, run_key: str, channel_id: str | None, *, tenant_key: str, watered_at: datetime
) -> list[Task]:
    return [
        task
        for task in task_repo.find_by_field("planting_run_key", run_key)
        if task.key is not None
        and task.tenant_key == tenant_key
        and task.status in _OPEN
        and plan_task_channel(task) == (True, channel_id)
        and (day := plan_task_day(task)) is not None
        and day <= watered_at.date()
        and (task.reopened_at is None or task.reopened_at <= watered_at)
    ]


def answer_tasks_of_the_run(
    context: TransitionContext,
    named: Task | None,
    run_key: str,
    channel_id: str | None,
    *,
    tenant_key: str,
    watered_at: datetime,
) -> list[Task]:
    """Complete the task a confirmation names and every open plan task it answers, in its transaction (#3493).

    The first write of the confirmation: of two that name the same task, only one gets past it.

    Raises:
        TaskAlreadyClosedError: the named task was completed or skipped since it was read.
        TaskMissingError: the named task was deleted since.
    """
    plan_tasks = _answered_plan_tasks(context.tasks, run_key, channel_id, tenant_key=tenant_key, watered_at=watered_at)
    tasks = {task.key: task for task in (*([named] if named is not None else []), *plan_tasks)}
    completed = context.tasks.complete_tasks_unless_settled(
        list(tasks.values()), tenant_key=tenant_key, completed_at=watered_at
    )
    if named is not None and named.key not in {task.key for task in completed}:
        now = context.tasks.get_task_by_key(named.key or "")
        require_open_task(now)
        raise TaskMissingError(named.key or "")
    return completed
