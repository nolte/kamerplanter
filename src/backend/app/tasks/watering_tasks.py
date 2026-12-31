from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import structlog

from app.common.datetimes import today_utc
from app.tasks import celery_app
from app.tasks.morning_chain import morning_chain_enabled

if TYPE_CHECKING:
    from app.common.enums import ApplicationMethod
    from app.data_access.arango.task_repository import ArangoTaskRepository
    from app.domain.models.nutrient_plan import WateringSchedule
    from app.domain.models.task import Task

logger = structlog.get_logger()


@celery_app.task(name="app.tasks.watering_tasks.generate_watering_tasks")
def generate_watering_tasks() -> dict:
    """Generate Task objects for scheduled watering.

    Every 24 h, at no fixed time (an interval beat), for the plan entry that applies today
    (#3450): its channels with a schedule of their own, else one task for the run. Idempotent:
    the task name watering:{run_key}:{date} or watering:{run_key}:{channel_id}:{date} prevents
    duplicates. An open task that a recorded watering has answered is closed first, and one that
    serves no plant now, because all of them rest, is skipped. While a
    channel (or the run) has a task that F-30 deferred and is still a plain water application,
    no second one is created beside it.
    """
    from datetime import UTC, datetime

    from app.common.dependencies import (
        get_nutrient_plan_repo,
        get_planting_run_repo,
        get_task_repo,
        get_tenant_repo,
        get_watering_repo,
    )
    from app.common.enums import ScheduleMode, TaskCategory, TaskPriority, TaskStatus
    from app.domain.engines.watering_schedule_engine import WateringScheduleEngine
    from app.domain.engines.watering_task_purity import channels_of_another_kind, is_plain_watering
    from app.domain.models.task import Task
    from app.domain.services.plan_tasks_at_rest import adapt_open_plan_tasks, with_rest_note
    from app.domain.services.run_watering_history import (
        close_answered_plan_tasks,
        last_recorded_watering,
        last_settled_task_date,
        last_watering,
        plan_task_prefix,
    )
    from app.tasks.plan_watering import run_watering
    from app.tasks.task_notifications import announce_task, end_task_notifications
    from app.tasks.tenant_gate import ActiveTenants

    run_repo = get_planting_run_repo()
    task_repo = get_task_repo()
    watering_repo = get_watering_repo()
    nutrient_plan_repo = get_nutrient_plan_repo()
    engine = WateringScheduleEngine()
    tenant_is_active = ActiveTenants(get_tenant_repo())

    # UTC (#812): the stamped `due_date` carries a UTC label, and the dedup
    # rule that reads it back moved to UTC in #772 — a local date here made
    # producer and deduplicator run on different calendar days.
    today = today_utc()
    created_count = 0
    skipped_count = 0
    closed_tenant_count = 0

    active_runs = run_repo.get_active_runs_with_schedule()

    for run_data in active_runs:
        run_key = run_data["run_key"]
        run_name = run_data.get("run_name", run_key)
        run_tenant_key = run_data.get("tenant_key", "")

        # #2166 — a suspended, pending-deletion, orphaned or erased tenant resolves for nobody, while its
        # memberships stay active on purpose: no new watering task. A tenantless run keeps the sweep.
        if run_tenant_key and not tenant_is_active(run_tenant_key):
            closed_tenant_count += 1
            continue

        watering = run_watering(run_data, nutrient_plan_repo)
        if watering is None or watering.rest is None:
            continue
        rest = watering.rest
        _end_notifications(
            adapt_open_plan_tasks(task_repo, run_key, rest, tenant_key=run_tenant_key, feeds=watering.feeds)
        )
        if watering.applied is None:
            continue
        applied, entries = watering.applied, watering.entries

        # (channel or None for the whole run, its schedule, its application, instruction)
        due: list[tuple[str | None, WateringSchedule, ApplicationMethod, str]] = [
            (
                ch.channel_id,
                ch.schedule,
                ch.application_method,
                f"Scheduled {ch.application_method.value} for run {run_name} — channel '{ch.label or ch.channel_id}'",
            )
            for ch in applied.channels
            if ch.schedule is not None
        ]
        if applied.schedule is not None:
            method = applied.schedule.application_method
            due = [*due, (None, applied.schedule, method, f"Scheduled watering for run {run_name}")]

        for channel_id, schedule, method, instruction in due:
            prefix = plan_task_prefix(run_key, channel_id)
            recorded = last_recorded_watering(
                watering_repo,
                run_key,
                channel_id,
                method,
                tenant_key=run_tenant_key,
                leaving_out=rest.left_out(feeds=channel_id in applied.feeds),
            )
            if recorded is not None:
                # Midnight of that day: a task the user opened again since then stays open.
                watered_at = datetime(recorded.year, recorded.month, recorded.day, tzinfo=UTC)
                close_answered_plan_tasks(
                    task_repo,
                    run_key,
                    channel_id,
                    tenant_key=run_tenant_key,
                    watered_at=watered_at,
                    on_closed=end_task_notifications,
                )
            settled = last_settled_task_date(
                task_repo,
                run_key,
                prefix,
                tenant_key=run_tenant_key,
                other_channels=channels_of_another_kind(entries or (), method),
            )
            if recorded == today or not engine.is_watering_due(schedule, today, last_watering(recorded, settled)):
                continue
            # ``entries is None``: the plan could not be read, so nothing says that the task is plain water. A channel
            # that got fertilizer since must run, whatever became of the deferred task.
            if (
                entries is not None
                and _answered_by_deferred_task(task_repo, run_key, channel_id, today, tenant_key=run_tenant_key)
                and is_plain_watering(channel_id, entries, schedule=watering.schedule)
            ):
                skipped_count += 1
                continue
            # An interval counts from the last watering: while its task is open there is nothing new to ask for.
            if schedule.schedule_mode == ScheduleMode.INTERVAL and _has_open_task(
                task_repo, run_key, channel_id, tenant_key=run_tenant_key
            ):
                skipped_count += 1
                continue
            task_name = f"{prefix}{today.isoformat()}"
            if task_repo.find_by_field("name", task_name):
                skipped_count += 1
                continue

            preferred_time = schedule.preferred_time or watering.schedule.preferred_time or "08:00"
            hour, minute = int(preferred_time[:2]), int(preferred_time[3:])
            created = task_repo.create_plan_task(
                Task(
                    name=task_name,
                    instruction=with_rest_note(instruction, rest, feeds=channel_id in applied.feeds),
                    category=TaskCategory.FEEDING,
                    planting_run_key=run_key,
                    tenant_key=run_tenant_key,
                    due_date=datetime(today.year, today.month, today.day, hour, minute, tzinfo=UTC),
                    status=TaskStatus.PENDING,
                    priority=TaskPriority.MEDIUM,
                )
            )
            if created is None:  # another worker created it since the look-up above
                skipped_count += 1
                continue
            created_count += 1
            announce_task(created)

    logger.info(
        "watering_tasks_generated",
        created=created_count,
        skipped=skipped_count,
        closed_tenant_runs=closed_tenant_count,
    )
    if created_count:
        _dispatch_deferral()
    return {"created": created_count, "skipped": skipped_count}


def _end_notifications(skipped: list[Task]) -> None:
    """A task that nobody has to do any more must not escalate as overdue."""
    if not skipped:
        return
    from app.common.dependencies import get_notification_propagation_service

    propagation = get_notification_propagation_service()
    for task in skipped:
        propagation.on_task_completed(task)
        logger.info("plan_task_skipped_at_rest", run_key=task.planting_run_key, task_key=task.key)


def _dispatch_deferral() -> None:
    """Hold the new tasks against today's balance at once (F-30 acceptance-8).

    The generator runs at no fixed time; without this a task created after the day's last demand computation would
    stay due on a day the soil needs no water. ``tests/unit/guards/test_beats_skip_inactive_tenants.py`` reads the
    literal name from here.
    """
    if morning_chain_enabled():
        celery_app.send_task("app.tasks.watering_deferral_tasks.defer_watering_tasks")


def _answered_by_deferred_task(
    task_repo: ArangoTaskRepository, run_key: str, channel_id: str | None, today: date, *, tenant_key: str
) -> bool:
    """Whether a deferred task of this channel already stands for today's watering (F-30 acceptance-8).

    A deferred task keeps the name of its original day, so the name check does not find it. It stands for today while
    it is open, on the day the user took it back, and on the day it was completed or skipped. Only a task of the run's
    own tenant counts: the read by run key alone would also find another tenant's task that names the run.
    """
    from app.common.enums import TaskStatus
    from app.domain.engines.watering_task_purity import plan_task_channel

    for task in task_repo.find_by_field("planting_run_key", run_key):
        if task.tenant_key != tenant_key or not task.was_deferred or plan_task_channel(task) != (True, channel_id):
            continue
        is_open = task.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)
        if is_open and task.watering_deferral is not None:
            return True
        closed_today = task.completed_at is not None and task.completed_at.date() == today
        if task.deferral_restored_on == today or closed_today:
            return True
    return False


def _has_open_task(task_repo: ArangoTaskRepository, run_key: str, channel_id: str | None, *, tenant_key: str) -> bool:
    """Whether a task of this channel is still open.

    One that is still deferred is :func:`_answered_by_deferred_task`'s; one the user took back is open like any other.
    """
    from app.common.enums import TaskStatus
    from app.domain.engines.watering_task_purity import plan_task_channel

    return any(
        task.tenant_key == tenant_key
        and task.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)
        and task.watering_deferral is None
        and plan_task_channel(task) == (True, channel_id)
        for task in task_repo.find_by_field("planting_run_key", run_key)
    )
