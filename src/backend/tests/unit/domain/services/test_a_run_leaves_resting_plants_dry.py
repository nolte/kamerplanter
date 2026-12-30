"""#3450: a nutrient plan does not water a plant whose phase and winter care silence the watering.

The rule is the one of the care reminders (``silenced_reminder_types``, REQ-022); here it is asked per plant of a run.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.domain.engines.watering_schedule_engine import DryRest
from app.domain.models.care_reminder import CareProfile
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry
from app.domain.services.planting_run_service import PlantingRunService

NO_WATER = CareProfile(dormancy_care_mode=True, dormancy_watering="none")
LITTLE_WATER = CareProfile(dormancy_care_mode=True, dormancy_watering="minimal")

#: One plant of the run: its phase and its care profile.
type Plant = tuple[str, CareProfile | None]


def _service(*plants: Plant, phase_entry: str = "dormancy") -> PlantingRunService:
    keys = [f"p{number}" for number in range(1, len(plants) + 1)]
    care, plans, runs = MagicMock(), MagicMock(), MagicMock()
    profiles = {key: profile for key, (_phase, profile) in zip(keys, plants, strict=True)}
    care.get_profile_by_plant_key.side_effect = profiles.__getitem__
    daily = {"schedule_mode": "interval", "interval_days": 1}
    plans.get_readable_or_raise.return_value = NutrientPlan(name="Plan", tenant_key="t", watering_schedule=daily)
    plans.get_phase_entries.return_value = [
        NutrientPlanPhaseEntry(plan_key="plan", phase_name=phase_entry, sequence_order=1, week_start=1, week_end=4)
    ]
    runs.get_or_raise.return_value = SimpleNamespace(
        key="run", tenant_key="t", location_key=None, current_phase_key=None, started_at=None
    )
    service = PlantingRunService(
        runs, MagicMock(), MagicMock(), nutrient_plan_repo=plans, watering_repo=MagicMock(), care_repo=care
    )
    service._watering_repo.get_last_watering_date_for_run.return_value = None  # type: ignore[union-attr]
    rows: list[dict[str, Any]] = [
        {"_key": key, "instance_id": key.upper(), "current_phase": phase}
        for key, (phase, _profile) in zip(keys, plants, strict=True)
    ]
    service._owned_run_plant_rows = lambda *_: rows  # type: ignore[method-assign]
    return service


def _rest(service: PlantingRunService) -> DryRest:
    return service.get_dry_rest(service.get_run("run", tenant_key="t"), tenant_key="t")


@pytest.mark.parametrize(
    ("phase", "profile", "dry"),
    [
        ("dormancy", NO_WATER, True),
        ("dormancy", LITTLE_WATER, False),
        ("dormancy", None, False),
        ("dry_storage", LITTLE_WATER, True),
        ("dry_storage", None, True),
        ("vegetative", NO_WATER, False),
    ],
)
def test_phase_and_winter_care_decide_like_for_the_care_reminder(
    phase: str, profile: CareProfile | None, dry: bool
) -> None:
    """The plan has an entry for the rest, and it does not count."""
    service = _service((phase, profile))

    assert _rest(service).stops_the_plan is dry
    assert service.get_watering_schedule("run", tenant_key="t")["has_schedule"] is not dry


def test_in_a_mixed_run_the_phase_of_most_plants_decides_and_each_plant_for_itself() -> None:
    bulbs_lead = _service(("dry_storage", None), ("dry_storage", None), ("vegetative", None))
    assert _rest(bulbs_lead) == DryRest({"p1": "P1", "p2": "P2"}, stops_the_plan=True)
    assert bulbs_lead.get_watering_schedule("run", tenant_key="t")["has_schedule"] is False

    one_drinks = _service(("dormancy", NO_WATER), ("dormancy", LITTLE_WATER), ("vegetative", None))
    assert _rest(one_drinks) == DryRest({"p1": "P1"})
    assert one_drinks.get_watering_schedule("run", tenant_key="t")["has_schedule"] is True


def test_the_dates_do_not_count_a_dry_plant_among_the_plants_to_water() -> None:
    service = _service(("vegetative", None), ("vegetative", None), ("dry_storage", None), phase_entry="vegetative")

    service.get_watering_schedule("run", tenant_key="t")

    asked = service._watering_repo.get_last_watering_date_for_run.call_args.kwargs  # type: ignore[union-attr]
    assert set(asked["leaving_out"]) == {"p3"}
