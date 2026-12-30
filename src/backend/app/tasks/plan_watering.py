"""What the nutrient plan of a run waters today, for the two beats that must agree on it (#3450).

``generate_watering_tasks`` creates the tasks, ``generate_due_care_reminders`` silences the reminders of the plants
they cover. Read from one place, a plant gets the one or the other, never neither.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import structlog

from app.common.datetimes import today_utc
from app.domain.engines.watering_schedule_engine import AppliedWatering, DryRest, applied_watering
from app.domain.models.nutrient_plan import WateringSchedule

if TYPE_CHECKING:
    from app.domain.interfaces.nutrient_plan_repository import INutrientPlanRepository
    from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
    from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry

logger = structlog.get_logger()


@dataclass(frozen=True)
class RunWatering:
    """The plan of one run as the beats read it."""

    #: The plan-level schedule.
    schedule: WateringSchedule
    #: All phase entries of the plan; ``None`` when they could not be read.
    entries: list[NutrientPlanPhaseEntry] | None
    #: What is watered today; ``None`` when no entry applies.
    applied: AppliedWatering | None
    #: The plants the plan leaves dry.
    dry_rest: DryRest = DryRest()


def run_watering(run_data: dict[str, Any], plan_repo: INutrientPlanRepository) -> RunWatering | None:
    """The watering of a ``get_active_runs_with_schedule`` row; ``None`` when its schedule is invalid.

    A plan whose entries or position cannot be read is watered by its plan-level schedule, so a defect in one run
    neither stops the beat nor leaves the plants dry.
    """
    run_key = run_data["run_key"]
    try:
        schedule = WateringSchedule(**run_data["watering_schedule"])
    except Exception:
        logger.warning("invalid_watering_schedule", run_key=run_key)
        return None

    plan_key = run_data.get("plan_key")
    try:
        entries = plan_repo.get_phase_entries(plan_key) if plan_key else []
        from app.common.dependencies import get_planting_run_service

        tenant_key: str = run_data.get("tenant_key", "")
        runs = get_planting_run_service()
        run = runs.get_run(run_key, tenant_key=tenant_key)
        dry_rest = runs.get_dry_rest(run, tenant_key=tenant_key)
        applied = applied_watering(
            entries,
            runs.get_plan_position(run, tenant_key=tenant_key) if entries else None,
            schedule,
            run_data.get("cycle_restart_from_sequence"),
            today=today_utc(),
            dry_rest=dry_rest,
        )
    except Exception:
        logger.warning("run_watering_unreadable", run_key=run_key, exc_info=True)
        return RunWatering(schedule=schedule, entries=None, applied=AppliedWatering(schedule=schedule))
    return RunWatering(schedule=schedule, entries=entries, applied=applied, dry_rest=dry_rest)


def plants_watered_by_a_plan(
    run_repo: IPlantingRunRepository, plan_repo: INutrientPlanRepository, *, tenant_key: str | None = None
) -> set[str]:
    """The plants their run's plan waters today; every other plant keeps the care reminders of its phase.

    ``tenant_key`` bounds the answer to the runs of one tenant (#1204); ``None`` is the installation-wide beat.
    """
    watered: list[str] = []
    dry: set[str] = set()
    for run_data in run_repo.get_active_runs_with_schedule(tenant_key=tenant_key):
        watering = run_watering(run_data, plan_repo)
        if watering is not None and watering.applied is not None:
            watered.append(run_data["run_key"])
            dry.update(watering.dry_rest.plants)
    return run_repo.get_plant_keys_with_active_schedule(watered) - dry
