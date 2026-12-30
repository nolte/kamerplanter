"""#3450: the watering dates of a run follow the plan entry that applies today, like its watering tasks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.datetimes import today_utc
from app.common.enums import ApplicationMethod
from app.common.exceptions import NotFoundError
from app.domain.engines.nutrient_plan_engine import PlanPosition
from app.domain.engines.watering_schedule_engine import RunRest
from app.domain.models.nutrient_plan import DeliveryChannel, NutrientPlan, NutrientPlanPhaseEntry
from app.domain.models.task import Task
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


def _service(
    plans: MagicMock, phase: str | None, entries: list[NutrientPlanPhaseEntry], **repos: Any
) -> PlantingRunService:
    plans.get_phase_entries.return_value = entries
    runs = MagicMock()
    runs.get_or_raise.return_value = MagicMock(tenant_key="tenant")
    runs.get_run_nutrient_plan_key.return_value = "plan"
    service = PlantingRunService(runs, MagicMock(), MagicMock(), nutrient_plan_repo=plans, **repos)
    since = today_utc() - timedelta(days=3)
    position = PlanPosition(phase, since, since) if phase else None
    service.get_plan_standing = lambda _run, *, tenant_key: (position, RunRest())  # type: ignore[method-assign]
    return service


def _schedule(
    plans: MagicMock, phase: str | None, entries: list[NutrientPlanPhaseEntry], **repos: Any
) -> dict[str, Any]:
    return _service(plans, phase, entries, **repos).get_watering_schedule("run", 7, tenant_key="tenant")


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


def test_the_dates_count_from_the_last_watering_of_each_channel(plans: MagicMock) -> None:
    """The same answer the watering tasks use: the records of the channel, or a plan task that was completed."""
    channels = [
        {"channel_id": name, "application_method": method, "schedule": _interval(4)}
        for name, method in (("tank", "fertigation"), ("leaf", "foliar"), ("done", "drench"))
    ]
    entry = _entry("vegetative", 1, (1, 4), "tank", None).model_copy(
        update={"delivery_channels": [DeliveryChannel(**c) for c in channels]}
    )
    yesterday, before = today_utc() - timedelta(days=1), today_utc() - timedelta(days=2)
    records = MagicMock()
    records.get_last_watering_date_for_run.side_effect = (
        lambda run, *, tenant_key, channel_id, methods, since, leaving_out: yesterday if channel_id == "tank" else None
    )
    tasks = MagicMock()
    tasks.find_by_field.return_value = [
        Task(
            name=f"watering:run:done:{before.isoformat()}",
            category="feeding",
            planting_run_key="run",
            tenant_key="tenant",
            status="completed",
            completed_at=datetime(before.year, before.month, before.day, 9, tzinfo=UTC),
        )
    ]

    result = _schedule(plans, "vegetative", [entry], watering_repo=records, task_repo=tasks)

    dates = {c["channel_id"]: c["dates"] for c in result["channel_calendars"]}
    assert dates == {"tank": _days(3), "leaf": _days(0, 4), "done": _days(2, 6)}


@pytest.mark.parametrize(
    ("channel", "method"), [(None, "top_dress"), ("grow", "foliar"), ("bloom", "drench"), ("gone", None)]
)
def test_the_planned_method_is_that_of_the_channel_or_the_override(
    plans: MagicMock, channel: str | None, method: str | None
) -> None:
    grow = _entry(
        "vegetative",
        1,
        (1, 4),
        "grow",
        None,
        watering_schedule_override={**_interval(4), "application_method": "top_dress"},
    )
    grow.delivery_channels[0].application_method = ApplicationMethod.FOLIAR
    service = _service(plans, "vegetative", [grow, BLOOM])

    assert service.planned_application_method("run", channel, tenant_key="tenant") == method
