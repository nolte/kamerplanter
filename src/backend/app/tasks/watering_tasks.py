from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import structlog

from app.common.datetimes import today_utc
from app.tasks import celery_app
from app.tasks.morning_chain import morning_chain_enabled

if TYPE_CHECKING:
    from app.data_access.arango.task_repository import ArangoTaskRepository
    from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry

logger = structlog.get_logger()


@celery_app.task(name="app.tasks.watering_tasks.generate_watering_tasks")
def generate_watering_tasks() -> dict:
    """Generate Task objects for scheduled watering.

    Daily at 05:00 UTC. Idempotent: uses task name pattern watering:{run_key}:{date}
    (legacy) or watering:{run_key}:{channel_id}:{date} (multi-channel) to prevent
    duplicates. While a channel (or the run) has a task that F-30 deferred and is
    still a plain water application, no second one is created beside it.
    """
    from datetime import UTC, datetime

    from app.common.dependencies import get_nutrient_plan_repo, get_planting_run_repo, get_task_repo, get_tenant_repo
    from app.common.enums import TaskCategory, TaskPriority, TaskStatus
    from app.domain.engines.watering_schedule_engine import WateringScheduleEngine
    from app.domain.engines.watering_task_purity import is_plain_watering
    from app.domain.models.nutrient_plan import WateringSchedule
    from app.domain.models.task import Task
    from app.tasks.tenant_gate import ActiveTenants

    run_repo = get_planting_run_repo()
    task_repo = get_task_repo()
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
        schedule_data = run_data["watering_schedule"]
        run_name = run_data.get("run_name", run_key)
        run_tenant_key = run_data.get("tenant_key", "")

        # #2166 — a suspended, pending-deletion, orphaned or erased tenant resolves for nobody, while its
        # memberships stay active on purpose: no new watering task. A tenantless run keeps the sweep.
        if run_tenant_key and not tenant_is_active(run_tenant_key):
            closed_tenant_count += 1
            continue

        try:
            schedule = WateringSchedule(**schedule_data)
        except Exception:
            logger.warning("invalid_watering_schedule", run_key=run_key)
            continue

        # Check for multi-channel entries
        plan_key = run_data.get("plan_key")
        has_channels = False
        entries: list[NutrientPlanPhaseEntry] | None = None
        if plan_key and nutrient_plan_repo:
            try:
                entries = nutrient_plan_repo.get_phase_entries(plan_key)
                for entry in entries:
                    if entry.delivery_channels:
                        has_channels = True
                        # Multi-channel mode: generate per-channel tasks
                        for ch in entry.delivery_channels:
                            if not ch.enabled or ch.schedule is None:
                                continue
                            # Get last channel date
                            ch_task_prefix = f"watering:{run_key}:{ch.channel_id}:"
                            last_ch_date = _find_last_completed_date(
                                task_repo,
                                run_key,
                                ch_task_prefix,
                            )
                            if not engine.is_watering_due(ch.schedule, today, last_ch_date):
                                continue
                            # A channel that got fertilizer since must run, whatever became of the deferred task.
                            if _answered_by_deferred_task(
                                task_repo, run_key, ch.channel_id, today, tenant_key=run_tenant_key
                            ) and is_plain_watering(ch.channel_id, entries, schedule=schedule):
                                skipped_count += 1
                                continue
                            task_name = f"watering:{run_key}:{ch.channel_id}:{today.isoformat()}"
                            existing = task_repo.find_by_field("name", task_name)
                            if existing:
                                skipped_count += 1
                                continue
                            preferred_time = ch.schedule.preferred_time or schedule.preferred_time or "08:00"
                            hour, minute = int(preferred_time[:2]), int(preferred_time[3:])
                            method_label = (
                                ch.application_method.value
                                if hasattr(ch.application_method, "value")
                                else str(ch.application_method)
                            )
                            instruction = (
                                f"Scheduled {method_label} for run {run_name} — channel '{ch.label or ch.channel_id}'"
                            )
                            task = Task(
                                name=task_name,
                                instruction=instruction,
                                category=TaskCategory.FEEDING,
                                planting_run_key=run_key,
                                tenant_key=run_tenant_key,
                                due_date=datetime(today.year, today.month, today.day, hour, minute, tzinfo=UTC),
                                status=TaskStatus.PENDING,
                                priority=TaskPriority.MEDIUM,
                            )
                            task_repo.create(task)
                            created_count += 1
            except Exception:
                logger.warning("multi_channel_schedule_error", run_key=run_key, exc_info=True)

        if has_channels:
            continue

        # Legacy mode: single plan-level schedule
        last_watering_date = _find_last_completed_date(
            task_repo,
            run_key,
            f"watering:{run_key}:",
        )
        if not engine.is_watering_due(schedule, today, last_watering_date):
            continue
        # ``entries is None``: the plan could not be read, so nothing says that the task is plain water.
        if (
            entries is not None
            and _answered_by_deferred_task(task_repo, run_key, None, today, tenant_key=run_tenant_key)
            and is_plain_watering(None, entries, schedule=schedule)
        ):
            skipped_count += 1
            continue

        task_name = f"watering:{run_key}:{today.isoformat()}"
        existing = task_repo.find_by_field("name", task_name)
        if existing:
            skipped_count += 1
            continue

        preferred_time = schedule.preferred_time or "08:00"
        hour, minute = int(preferred_time[:2]), int(preferred_time[3:])

        task = Task(
            name=task_name,
            instruction=f"Scheduled watering for run {run_name}",
            category=TaskCategory.FEEDING,
            planting_run_key=run_key,
            tenant_key=run_tenant_key,
            due_date=datetime(today.year, today.month, today.day, hour, minute, tzinfo=UTC),
            status=TaskStatus.PENDING,
            priority=TaskPriority.MEDIUM,
        )
        task_repo.create(task)
        created_count += 1

    logger.info(
        "watering_tasks_generated",
        created=created_count,
        skipped=skipped_count,
        closed_tenant_runs=closed_tenant_count,
    )
    if created_count:
        _dispatch_deferral()
    return {"created": created_count, "skipped": skipped_count}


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


def _find_last_completed_date(task_repo: ArangoTaskRepository, run_key: str, task_prefix: str) -> date | None:
    """Find the most recent completed watering date for a run/channel prefix."""
    from datetime import UTC, datetime

    from app.common.enums import TaskCategory, TaskStatus

    # The repository wraps ArangoDB documents into Pydantic ``Task`` models, so the
    # dedup/history logic must use attribute access, not ``dict.get`` (regression #456).
    epoch = datetime.min.replace(tzinfo=UTC)
    recent_tasks = task_repo.find_by_field("planting_run_key", run_key)
    for t in sorted(recent_tasks, key=lambda x: x.completed_at or epoch, reverse=True):
        if (
            t.category == TaskCategory.FEEDING.value
            and (t.name or "").startswith(task_prefix)
            and t.status == TaskStatus.COMPLETED.value
            and t.completed_at
        ):
            try:
                return t.completed_at.date()
            except (ValueError, TypeError):  # fmt: skip
                pass
            break
    return None
