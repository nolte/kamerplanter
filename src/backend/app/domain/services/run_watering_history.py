"""When a run was last watered, and which of its plan tasks that watering answers (REQ-004 §4.7, #3450).

The generator of the plan tasks, the watering dates of a run and both confirmation paths read this one answer. A
watering is recorded in one of two collections - the run tab writes ``watering_events``, the log form
``watering_logs`` - or only as a plan task somebody completed in the task list. A plan task that was skipped counts
like a completed one: the next is due an interval later, not with the next run of the generator.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from app.common.enums import ApplicationMethod, TaskCategory, TaskStatus
from app.domain.engines.watering_task_purity import applications_of_the_same_kind, plan_task_channel, plan_task_day

if TYPE_CHECKING:
    from app.domain.interfaces.task_repository import ITaskRepository
    from app.domain.interfaces.watering_repository import IWateringRepository

_OPEN = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)


def last_recorded_watering(
    watering_repo: IWateringRepository | None,
    run_key: str,
    channel_id: str | None,
    method: ApplicationMethod,
    *,
    tenant_key: str,
) -> date | None:
    """The last day most plants of the run were watered this way, from both record collections."""
    if watering_repo is None or not tenant_key:
        return None
    return watering_repo.get_last_watering_date_for_run(
        run_key, tenant_key=tenant_key, channel_id=channel_id, methods=applications_of_the_same_kind(method)
    )


def last_settled_task_date(
    task_repo: ITaskRepository | None, run_key: str, task_prefix: str, *, tenant_key: str
) -> date | None:
    """The last day a plan task whose name starts with ``task_prefix`` was completed or skipped.

    Only a task of the run's own tenant counts; a run without a tenant has tasks without one.
    """
    if task_repo is None:
        return None
    days = [
        task.completed_at.date()
        for task in task_repo.find_by_field("planting_run_key", run_key)
        if task.tenant_key == tenant_key
        and task.category == TaskCategory.FEEDING
        and task.name.startswith(task_prefix)
        and task.status in (TaskStatus.COMPLETED, TaskStatus.SKIPPED)
        and task.completed_at is not None
    ]
    return max(days, default=None)


def last_watering(recorded: date | None, settled: date | None) -> date | None:
    """The later of the two answers above."""
    return max((day for day in (recorded, settled) if day is not None), default=None)


def plan_task_prefix(run_key: str, channel_id: str | None) -> str:
    return f"watering:{run_key}:" if channel_id is None else f"watering:{run_key}:{channel_id}:"


def close_answered_plan_tasks(
    task_repo: ITaskRepository, run_key: str, channel_id: str | None, *, tenant_key: str, watered_at: datetime
) -> int:
    """Complete the open plan tasks of the channel (``None``: of the whole run) that ``watered_at`` answers.

    Those are the tasks made for that day or an earlier one, a deferred one included. A task the user opened again
    after the watering stays open, and so does everything the generator did not name.
    """
    if not tenant_key:
        return 0
    closed = 0
    for task in task_repo.find_by_field("planting_run_key", run_key):
        day = plan_task_day(task)
        if (
            task.key is None
            or task.tenant_key != tenant_key
            or task.status not in _OPEN
            or plan_task_channel(task) != (True, channel_id)
            or day is None
            or day > watered_at.date()
            or (task.reopened_at is not None and task.reopened_at > watered_at)
        ):
            continue
        task_repo.update_fields(
            task.key, {"status": TaskStatus.COMPLETED.value, "completed_at": watered_at.isoformat()}
        )
        closed += 1
    return closed
