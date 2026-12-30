"""#3450 review: a confirmed watering of a run closes its open plan task, whichever way it is confirmed.

The run tab confirms a *date*, not a task. The plan task stayed open, the generator put none beside it, and the care
reminders were silent because the plan waters the run: the plants were never due again.
Both confirmation services are the real ones and run over the same doubles.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ApplicationMethod, TaskCategory, TaskStatus
from app.domain.engines.watering_engine import WateringEngine
from app.domain.models.nutrient_plan import NutrientPlan
from app.domain.models.task import Task, WateringDeferral
from app.domain.services.watering_log_service import WateringLogService
from app.domain.services.watering_service import WateringService

TENANT = "tenant"
NOW = datetime.now(UTC)


def _plan_task(key: str, days_ago: int = 0, channel: str = "", **fields: Any) -> Task:
    day = (NOW - timedelta(days=days_ago)).date()
    values: dict[str, Any] = {
        "_key": key,
        "name": f"watering:run:{f'{channel}:' if channel else ''}{day.isoformat()}",
        "category": TaskCategory.FEEDING,
        "planting_run_key": "run",
        "tenant_key": TENANT,
        "due_date": NOW - timedelta(days=days_ago),
    }
    return Task(**(values | fields))


class _Tasks:
    def __init__(self, *tasks: Task) -> None:
        self.tasks = {task.key: task for task in tasks}

    def get_by_key(self, key: str) -> Task | None:
        return self.tasks.get(key)

    def find_by_field(self, field: str, value: Any) -> list[Task]:
        return [task for task in self.tasks.values() if getattr(task, field) == value]

    def update_fields(self, key: str, fields: dict[str, Any]) -> None:
        self.tasks[key] = Task.model_validate(self.tasks[key].model_dump(by_alias=True) | fields)

    def closed(self) -> set[str]:
        return {key for key, task in self.tasks.items() if task.status == TaskStatus.COMPLETED}


class _World:
    def __init__(self, path: str, *tasks: Task, method: ApplicationMethod | None = None) -> None:
        self.tasks, self.written, self.fed = _Tasks(*tasks), [], []
        runs = MagicMock()
        runs.get_by_key.return_value = SimpleNamespace(key="run", tenant_key=TENANT)
        runs.get_run_nutrient_plan_key.return_value = "plan"
        runs.get_run_plants.return_value = [{"_key": "plant", "slot_key": "slot"}]
        plants = MagicMock()
        plants.get_by_key.return_value = SimpleNamespace(key="plant", tenant_key=TENANT)
        plans = MagicMock()
        plans.get_readable_or_raise.return_value = plans.get_by_key.return_value = NutrientPlan(
            name="Plan", tenant_key=TENANT, watering_schedule={"schedule_mode": "interval", "interval_days": 3}
        )
        shared: dict[str, Any] = {"run_repo": runs, "task_repo": self.tasks, "plant_repo": plants}
        shared["nutrient_plan_repo"] = plans
        if method is not None:
            shared["planned_method"] = lambda run, channel, *, tenant_key: method
        store = SimpleNamespace(create=self._keep(self.written))
        if path == "logs":
            self.service: Any = WateringLogService(store, WateringEngine(), site_repo=MagicMock(), **shared)
        else:
            feeding = SimpleNamespace(create=self._keep(self.fed))
            self.service = WateringService(
                repo=store, engine=MagicMock(), site_repo=MagicMock(), feeding_repo=feeding, **shared
            )

    @staticmethod
    def _keep(into: list[Any]) -> Any:
        return lambda item: (into.append(item), item)[1]


@pytest.fixture(params=["events", "logs"])
def path(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.mark.parametrize("confirm", ["confirm_watering", "quick_confirm_watering"])
def test_confirming_a_date_closes_the_open_plan_task(path: str, confirm: str) -> None:
    world = _World(path, _plan_task("open", days_ago=2))

    result = getattr(world.service, confirm)("run", "2026-12-30", tenant_key=TENANT)

    assert world.tasks.closed() == {"open"}
    assert result["task_completed"] is True


def test_a_deferred_task_is_answered_as_well(path: str) -> None:
    deferral = WateringDeferral(original_due_date=NOW - timedelta(days=2))
    world = _World(
        path, _plan_task("deferred", days_ago=2, due_date=NOW + timedelta(days=1), watering_deferral=deferral)
    )

    world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT)

    assert world.tasks.closed() == {"deferred"}


@pytest.mark.parametrize("confirm", ["confirm_watering", "quick_confirm_watering"])
def test_a_channel_answers_only_its_own_task(path: str, confirm: str) -> None:
    world = _World(path, _plan_task("tank", channel="tank"), _plan_task("leaf", channel="leaf"))

    getattr(world.service, confirm)("run", "2026-12-30", channel_id="tank", tenant_key=TENANT)

    assert world.tasks.closed() == {"tank"}
    assert world.written[0].channel_id == "tank"


def test_a_named_task_takes_its_older_siblings_and_names_the_channel(path: str) -> None:
    world = _World(
        path,
        _plan_task("today", channel="tank"),
        _plan_task("older", days_ago=3, channel="tank"),
        _plan_task("leaf", channel="leaf"),
    )

    world.service.confirm_watering("run", "today", tenant_key=TENANT)

    assert world.tasks.closed() == {"today", "older"}
    assert world.written[0].channel_id == "tank"


def test_nothing_else_is_closed(path: str) -> None:
    """Another tenant's task on the run key, a user's own task on the run, a task the user skipped."""
    world = _World(
        path,
        _plan_task("foreign", tenant_key="other"),
        _plan_task("own", name="Gießen am Abend"),
        _plan_task("skipped", status=TaskStatus.SKIPPED),
    )

    result = world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT)

    assert world.tasks.closed() == set()
    assert result["task_completed"] is False


def test_the_method_comes_from_what_the_plan_waters_today(path: str) -> None:
    """An override of the phase, or a channel, applies its own method - not the one of the plan-level schedule."""
    world = _World(path, method=ApplicationMethod.TOP_DRESS)

    world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT)

    assert {item.application_method for item in [*world.written, *world.fed]} == {ApplicationMethod.TOP_DRESS}
