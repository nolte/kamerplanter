"""The run and task a watering confirmation names must be the confirming tenant's (#1864 sweep, L8).

``POST /t/{slug}/watering-events/confirm`` / ``quick-confirm`` and their
watering-log twins take ``run_key`` and ``task_key`` from the body. Neither was
resolved under the tenant: the task was loaded with an unscoped ``get_by_key``
and then marked ``COMPLETED`` — any tenant's task — and ``task_key`` and the
run's nutrient plan were stored on the new event or log.

One predicate for both services, so the two confirmation paths cannot drift
(the watering-event path was once missed when the log path was repaired, #951).

* The **run** must be the tenant's: a foreign or unknown run answers 404 before
  anything is read through it or written.
* The **task** is optional by contract: the run's watering schedule confirms by
  *date* (``PlantingRunDetailPage`` sends the schedule date as ``task_key``), so
  most confirmations name no task at all. A task is completed only when it
  exists **and** is the tenant's; a foreign task is treated exactly like a
  missing one — nothing is completed and the answer is the same — so it can
  neither be changed nor probed.
* The run's **nutrient plan** is a stored reference: it is followed only when the
  tenant may read it (own or global); an unreadable one is treated as no plan, so
  neither its watering schedule nor its key reaches the event or log (#2107
  review SEC-002).
* The run's **plants** come from ``run_contains`` edges: a plant that is missing
  or another tenant's (a legacy edge) is left out of everything written (#2107
  review SEC-001 sweep).

Read before the transaction, run and plants are looked at once more in it
(:func:`require_run_as_read`, #3493).
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Protocol

from app.common.enums import ApplicationMethod, TaskStatus
from app.common.exceptions import (
    NotFoundError,
    TaskAlreadyClosedError,
    TransactionTimeBudgetExceededError,
    ValidationError,
    WriteConflictError,
)
from app.common.stored_documents import naming_what_it_was_needed_for, read_if_owned
from app.domain.engines.watering_task_purity import plan_task_channel
from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry, WateringSchedule
from app.domain.services.feeding_references import require_readable_nutrient_plan
from app.domain.services.run_plants import own_plant

if TYPE_CHECKING:
    from app.domain.interfaces.task_completion_repository import TransitionContext
    from app.domain.models.planting_run import PlantingRun

#: What to do about a run that takes too long: it is confirmed as a whole and cannot be split.
_TOO_LONG_FOR_A_RUN = "try again later, or record the watering in parts in the watering log"


@contextmanager
def answering_for_the_run(run_key: str) -> Iterator[None]:
    """What the confirmation of a whole run says about a document it cannot read and about its time limit."""
    try:
        with naming_what_it_was_needed_for(f"the watering of run '{run_key}'"):
            yield
    except TransactionTimeBudgetExceededError as exc:
        raise TransactionTimeBudgetExceededError(
            "run_watering",
            budget_seconds=exc.budget_seconds,
            elapsed_seconds=exc.elapsed_seconds,
            advice=_TOO_LONG_FOR_A_RUN,
        ) from exc


class PlannedMethod(Protocol):
    """``PlantingRunService.planned_application_method``."""

    def __call__(self, run_key: str, channel_id: str | None, *, tenant_key: str) -> ApplicationMethod | None: ...


class PlantsLeftOut(Protocol):
    """``PlantingRunService.plants_left_out``."""

    def __call__(self, run_key: str, channel_id: str | None, *, tenant_key: str) -> Collection[str]: ...


class PhaseEntrySource(Protocol):
    """The one read of the nutrient plan repository the channel check needs."""

    def get_phase_entries(self, plan_key: str) -> list[NutrientPlanPhaseEntry]: ...


def confirmed_channel(task: Any, run_key: str) -> str | None:
    """The channel a confirmed task of this run's plan names in its name; ``None`` for any other task."""
    if task is None or getattr(task, "planting_run_key", None) != run_key:
        return None
    return plan_task_channel(task)[1]


def require_channel_of_the_plan(plan_repo: PhaseEntrySource | None, plan_key: str | None, channel_id: str) -> None:
    """Refuse a channel no entry of the run's plan has: a watering recorded for it would answer no task (#3450).

    Raises:
        ValidationError: 422 - the plan has no such channel, or the run has no plan the tenant may read.
    """
    entries = plan_repo.get_phase_entries(plan_key) if plan_repo is not None and plan_key else []
    if not any(channel.channel_id == channel_id for entry in entries for channel in entry.delivery_channels):
        reason = "The nutrient plan of this planting run has no such channel."
        raise ValidationError(
            reason, details=[{"field": "channel_id", "reason": reason, "code": "CHANNEL_NOT_IN_PLAN"}]
        )


def confirmed_method(
    planned: PlannedMethod | None,
    plan_schedule: WateringSchedule | None,
    run_key: str,
    channel_id: str | None,
    *,
    tenant_key: str,
) -> ApplicationMethod:
    """How a confirmed watering was applied: as today's plan entry says, else the plan-level schedule (#3450)."""
    method = planned(run_key, channel_id, tenant_key=tenant_key) if planned is not None else None
    if method is not None:
        return method
    return plan_schedule.application_method if plan_schedule is not None else ApplicationMethod.DRENCH


def require_confirmable_run(run_repo: Any, run_key: str, *, tenant_key: str) -> PlantingRun:
    """The run; one that is not the tenant's is refused.

    Raises:
        NotFoundError: the run does not exist or is another tenant's.
    """
    run = _readable_own(run_repo, run_key, tenant_key=tenant_key)
    if run is None or getattr(run, "tenant_key", None) != tenant_key:
        raise NotFoundError("PlantingRun", run_key)
    return run  # type: ignore[no-any-return]


def require_run_as_read(
    context: TransitionContext, run: PlantingRun, plants: Sequence[dict[str, Any]], *, tenant_key: str
) -> None:
    """Refuse when the run, or a plant about to be watered, changed since it was read; one read in the transaction.

    A plant put into the run meanwhile is not watered with it, that is no reason to refuse. The repeated request
    reads the run as it is now. A care profile deleted meanwhile is not looked for: its confirmation harms nobody.

    Raises:
        NotFoundError: 404 - the run is gone.
        WriteConflictError: 409 - the run's status changed, or a plant left the run or was removed.
    """
    if context.runs is None:
        return
    now = context.runs.get_membership(run.key or "", tenant_key=tenant_key)
    if now is None:
        raise NotFoundError("PlantingRun", run.key or "")
    was_removed = {row["_key"] for row in plants if row.get("removed_on") is not None}
    unchanged = all(
        row["_key"] in now.plants and (now.plants[row["_key"]] is None or row["_key"] in was_removed) for row in plants
    )
    if now.status != run.status or not unchanged:
        raise WriteConflictError("planting_run")


def own_task_or_none(task_repo: Any, task_key: str, *, tenant_key: str) -> Any:
    """The task ``task_key`` if it is the tenant's, else ``None`` — foreign and missing alike."""
    task = _readable_own(task_repo, task_key, tenant_key=tenant_key)
    if task is None or getattr(task, "tenant_key", None) != tenant_key:
        return None
    return task


def require_open_task(task: Any) -> None:
    """Refuse to confirm the watering of a task that is answered already: it would be stored twice (#3493).

    A day names no task, and two waterings on one day are allowed; there nothing tells a repeat from a second one.

    Raises:
        TaskAlreadyClosedError: 409 - the task is completed or skipped.
    """
    status = getattr(task, "status", None)
    if status in (TaskStatus.COMPLETED, TaskStatus.SKIPPED):
        raise TaskAlreadyClosedError(TaskStatus(status).value)


def _readable_own(repo: Any, key: str, *, tenant_key: str) -> Any:
    """The document ``key``; one that cannot be read concerns its own tenant only and is absent for any other."""
    if not key:
        return None
    return read_if_owned(lambda: repo.get_by_key(key), lambda: repo.stored_owner(key) == tenant_key)


def readable_run_plan(run_repo: Any, plan_repo: Any, run_key: str, *, tenant_key: str) -> tuple[str | None, Any]:
    """``(plan_key, plan)`` of the run's nutrient plan if the tenant may read it, else ``(None, None)``."""
    plan_key = run_repo.get_run_nutrient_plan_key(run_key)
    if not plan_key or plan_repo is None:
        return None, None
    try:
        return plan_key, require_readable_nutrient_plan(plan_repo, plan_key, tenant_key)
    except NotFoundError:
        return None, None


def own_run_plants(run_repo: Any, run_key: str, *, tenant_key: str) -> list[dict[str, Any]]:
    """The run's attached plant rows whose plant is the tenant's, from one read."""
    rows = run_repo.get_run_plants(run_key, include_detached=False)
    return [row for row in rows if own_plant(row, tenant_key) is not None]


def watered_run_plants(
    rows: list[dict[str, Any]],
    left_out: PlantsLeftOut | None,
    run_key: str,
    channel_id: str | None,
    *,
    tenant_key: str,
) -> list[dict[str, Any]]:
    """The plants a confirmed watering of the run reached (REQ-004 §4.7, #3450).

    Left out are those at dry rest and, when the watering feeds, those that get no fertilizer. When that leaves no
    standing plant in a phase, all of them count: the user says that the run was watered.
    """
    absent = left_out(run_key, channel_id, tenant_key=tenant_key) if left_out is not None and rows else ()
    if not absent:
        return rows
    reached = [row for row in rows if row.get("_key") not in absent]
    served = any(row.get("removed_on") is None and row.get("current_phase") for row in reached)
    return reached if served else rows
