"""#3450: the watering dates of a run follow the plan entry that applies today, like its watering tasks."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.datetimes import today_utc
from app.common.exceptions import NotFoundError
from app.domain.engines.nutrient_plan_engine import PlanPosition
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry
from app.domain.services.planting_run_service import PlantingRunService


def _interval(days: int) -> dict[str, Any]:
    return {"schedule_mode": "interval", "interval_days": days}


def _entry(phase: str, order: int, weeks: tuple[int, int], channel: str, schedule: dict | None, **fields: Any):
    return NutrientPlanPhaseEntry(
        plan_key="plan",
        phase_name=phase,
        sequence_order=order,
        week_start=weeks[0],
        week_end=weeks[1],
        delivery_channels=[{"channel_id": channel, "application_method": "drench", "schedule": schedule}],
        **fields,
    )


@pytest.fixture
def plans() -> MagicMock:
    repo = MagicMock()
    plan = NutrientPlan(name="Plan", tenant_key="tenant", watering_schedule=_interval(3))
    repo.get_readable_or_raise.return_value = repo.get_by_key.return_value = plan
    return repo


def _schedule(plans: MagicMock, phase: str | None, entries: list[NutrientPlanPhaseEntry]) -> dict[str, Any]:
    plans.get_phase_entries.return_value = entries
    runs = MagicMock()
    runs.get_or_raise.return_value = MagicMock(tenant_key="tenant")
    runs.get_run_nutrient_plan_key.return_value = "plan"
    service = PlantingRunService(runs, MagicMock(), MagicMock(), nutrient_plan_repo=plans)
    since = today_utc() - timedelta(days=3)
    position = PlanPosition(phase, since, since) if phase else None
    service.get_plan_position = lambda _run, *, tenant_key: position  # type: ignore[method-assign]
    return service.get_watering_schedule("run", 7, tenant_key="tenant")


def _days(*offsets: int) -> list[str]:
    return [(today_utc() + timedelta(days=offset)).isoformat() for offset in offsets]


GROW = _entry("vegetative", 1, (1, 4), "grow", _interval(2))
BLOOM = _entry("flowering", 2, (5, 8), "bloom", _interval(5))


def test_only_the_channels_of_the_current_entry_are_shown(plans: MagicMock) -> None:
    result = _schedule(plans, "flowering", [GROW, BLOOM])

    (calendar,) = result["channel_calendars"]
    assert (calendar["channel_id"], calendar["phase_name"]) == ("bloom", "flowering")
    assert calendar["dates"] == _days(0, 5)


def test_the_override_of_the_entry_replaces_the_schedule_of_the_plan(plans: MagicMock) -> None:
    entry = _entry("vegetative", 1, (1, 4), "grow", None, watering_schedule_override=_interval(4))

    result = _schedule(plans, "vegetative", [entry])

    assert (result["dates"], result["schedule"]["interval_days"]) == (_days(0, 4), 4)


def test_a_resting_run_without_a_rest_entry_has_no_dates(plans: MagicMock) -> None:
    assert _schedule(plans, "dormancy", [GROW, BLOOM])["has_schedule"] is False


def test_a_plan_the_tenant_may_not_read_shows_no_dates(plans: MagicMock) -> None:
    """A run edge written before #950 may name another tenant's plan."""
    plans.get_readable_or_raise.side_effect = NotFoundError("NutrientPlan", "plan")

    assert _schedule(plans, "vegetative", [GROW])["has_schedule"] is False
