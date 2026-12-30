"""What the nutrient plan of a run waters today, for the two beats that must agree on it (#3450).

``generate_watering_tasks`` creates the tasks, ``generate_due_care_reminders`` silences the reminders of the plants
they cover. Read from one place, a plant gets the one or the other, never neither.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import structlog

from app.common.datetimes import today_utc
from app.domain.engines.watering_schedule_engine import (
    AppliedWatering,
    RunRest,
    applied_watering,
    watering_of_an_unreadable_plan,
)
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
    #: What is watered today; ``None`` when the plan waters nothing.
    applied: AppliedWatering | None
    #: The plants the plan does not serve; ``None`` when the plants could not be read, and then nothing is watered.
    rest: RunRest | None

    def feeds(self, channel_id: str | None) -> bool:
        """Whether the task of the channel, or of the whole run, gives fertilizer; in doubt it does."""
        applied = self.applied or AppliedWatering()
        return self.entries is None or applied.task_feeds(channel_id, self.entries, self.schedule)


def run_watering(run_data: dict[str, Any], plan_repo: INutrientPlanRepository) -> RunWatering | None:
    """The watering of a ``get_active_runs_with_schedule`` row; ``None`` when its schedule is invalid.

    A defect in one run neither stops the beat nor leaves its plants without water. A plan whose entries cannot be
    read is followed by its plan-level schedule, which leaves the plants at rest out. When the plants themselves
    cannot be read, nobody knows who rests dry: the plan waters nothing and the care reminders of each plant go on.
    """
    run_key = run_data["run_key"]
    try:
        schedule = WateringSchedule(**run_data["watering_schedule"])
    except Exception:
        logger.warning("invalid_watering_schedule", run_key=run_key)
        return None

    try:
        from app.common.dependencies import get_planting_run_service

        tenant_key: str = run_data.get("tenant_key", "")
        runs = get_planting_run_service()
        position, rest = runs.get_plan_standing(runs.get_run(run_key, tenant_key=tenant_key), tenant_key=tenant_key)
    except Exception:
        logger.warning("run_plants_unreadable", run_key=run_key, exc_info=True)
        return RunWatering(schedule=schedule, entries=None, applied=None, rest=None)

    plan_key = run_data.get("plan_key")
    try:
        entries = plan_repo.get_phase_entries(plan_key) if plan_key else []
        applied = applied_watering(
            entries,
            position,
            schedule,
            run_data.get("cycle_restart_from_sequence"),
            today=today_utc(),
            rest=rest,
        )
    except Exception:
        logger.warning("run_watering_unreadable", run_key=run_key, exc_info=True)
        fallback = watering_of_an_unreadable_plan(schedule, rest)
        return RunWatering(schedule=schedule, entries=None, applied=fallback, rest=rest)
    return RunWatering(schedule=schedule, entries=entries, applied=applied, rest=rest)


def plants_watered_by_a_plan(
    run_repo: IPlantingRunRepository, plan_repo: INutrientPlanRepository, *, tenant_key: str | None = None
) -> set[str]:
    """The plants their run's plan waters today; every other plant keeps the care reminders of its phase.

    ``tenant_key`` bounds the answer to the runs of one tenant (#1204); ``None`` is the installation-wide beat.
    """
    watered: list[str] = []
    left_to_reminders: set[str] = set()
    for run_data in run_repo.get_active_runs_with_schedule(tenant_key=tenant_key):
        watering = run_watering(run_data, plan_repo)
        if watering is not None and watering.applied is not None and watering.rest is not None:
            watered.append(run_data["run_key"])
            left_to_reminders |= watering.applied.left_to_reminders(watering.rest)
    return run_repo.get_plant_keys_with_active_schedule(watered) - left_to_reminders
