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
from app.common.exceptions import TaskAlreadyClosedError, ValidationError
from app.domain.engines.watering_engine import WateringEngine
from app.domain.interfaces.task_completion_repository import without_transaction
from app.domain.models.nutrient_plan import NutrientPlan, NutrientPlanPhaseEntry
from app.domain.models.task import Task, WateringDeferral
from app.domain.services.watering_log_service import WateringLogService
from app.domain.services.watering_service import WateringService
from tests.support.transition_fakes import ManyTasks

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


class _Tasks(ManyTasks):
    def __init__(self, *tasks: Task) -> None:
        self.tasks = {task.key: task for task in tasks}
        #: Skipped by another request after they were read here.
        self.skipped_meanwhile: set[str] = set()

    def get_by_key(self, key: str) -> Task | None:
        return self.tasks.get(key)

    get_task_by_key = get_by_key

    def find_by_field(self, field: str, value: Any) -> list[Task]:
        return [task for task in self.tasks.values() if getattr(task, field) == value]

    def complete_task_unless_settled(self, task: Task, *, tenant_key: str, completed_at: datetime) -> Task | None:
        stored = self.tasks[task.key]
        if task.key in self.skipped_meanwhile:
            stored = self.tasks[task.key] = stored.model_copy(update={"status": TaskStatus.SKIPPED})
        if stored.tenant_key != tenant_key or stored.status in (TaskStatus.COMPLETED, TaskStatus.SKIPPED):
            return None
        fields = {"status": TaskStatus.COMPLETED, "completed_at": completed_at}
        self.tasks[task.key] = Task.model_validate(stored.model_dump(by_alias=True) | fields)
        return self.tasks[task.key]

    def closed(self) -> set[str]:
        return {key for key, task in self.tasks.items() if task.status == TaskStatus.COMPLETED}


class _World:
    def __init__(
        self,
        path: str,
        *tasks: Task,
        method: ApplicationMethod | None = None,
        dry: set[str] | None = None,
        unfed: frozenset[str] = frozenset(),
    ) -> None:
        self.tasks, self.written, self.fed = _Tasks(*tasks), [], []
        runs = MagicMock()
        runs.get_by_key.return_value = SimpleNamespace(key="run", tenant_key=TENANT)
        runs.get_run_nutrient_plan_key.return_value = "plan"
        runs.get_run_plants.return_value = [
            {"_key": "plant", "slot_key": "slot", "current_phase": "vegetative"},
            {"_key": "bulb", "current_phase": "dormancy"},
        ]
        plants = MagicMock()
        plants.get_by_key.side_effect = lambda key: SimpleNamespace(key=key, tenant_key=TENANT)
        plans = MagicMock()
        plans.get_readable_or_raise.return_value = plans.get_by_key.return_value = NutrientPlan(
            name="Plan", tenant_key=TENANT, watering_schedule={"schedule_mode": "interval", "interval_days": 3}
        )
        plans.get_phase_entries.return_value = [
            NutrientPlanPhaseEntry(
                plan_key="plan",
                phase_name="vegetative",
                sequence_order=1,
                week_start=1,
                week_end=4,
                delivery_channels=[
                    {"channel_id": "tank", "application_method": "fertigation"},
                    {"channel_id": "leaf", "application_method": "foliar"},
                ],
            )
        ]
        shared: dict[str, Any] = {"run_repo": runs, "task_repo": self.tasks, "plant_repo": plants}
        shared["nutrient_plan_repo"] = plans
        if dry is not None:
            shared["left_out"] = lambda run, channel, *, tenant_key: dry | (unfed if channel == "tank" else set())
        if method is not None:
            shared["planned_method"] = lambda run, channel, *, tenant_key: method
        store = SimpleNamespace(create=self._keep(self.written))
        if path == "logs":
            self.service: Any = WateringLogService(store, WateringEngine(), site_repo=MagicMock(), **shared)
        else:
            feeding = SimpleNamespace(create_many=self.fed.extend)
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

    result = getattr(world.service, confirm)("run", "2026-12-30", tenant_key=TENANT, user_key="u1")

    assert world.tasks.closed() == {"open"}
    assert result["task_completed"] is True


def test_a_deferred_task_is_answered_as_well(path: str) -> None:
    deferral = WateringDeferral(original_due_date=NOW - timedelta(days=2))
    world = _World(
        path, _plan_task("deferred", days_ago=2, due_date=NOW + timedelta(days=1), watering_deferral=deferral)
    )

    world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT, user_key="u1")

    assert world.tasks.closed() == {"deferred"}


@pytest.mark.parametrize("confirm", ["confirm_watering", "quick_confirm_watering"])
def test_a_channel_answers_only_its_own_task(path: str, confirm: str) -> None:
    world = _World(path, _plan_task("tank", channel="tank"), _plan_task("leaf", channel="leaf"))

    getattr(world.service, confirm)("run", "2026-12-30", channel_id="tank", tenant_key=TENANT, user_key="u1")

    assert world.tasks.closed() == {"tank"}
    assert world.written[0].channel_id == "tank"


def test_a_named_task_takes_its_older_siblings_and_names_the_channel(path: str) -> None:
    world = _World(
        path,
        _plan_task("today", channel="tank"),
        _plan_task("older", days_ago=3, channel="tank"),
        _plan_task("leaf", channel="leaf"),
    )

    world.service.confirm_watering("run", "today", tenant_key=TENANT, user_key="u1")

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

    result = world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT, user_key="u1")

    assert world.tasks.closed() == set()
    assert result["task_completed"] is False


def test_the_method_comes_from_what_the_plan_waters_today(path: str) -> None:
    """An override of the phase, or a channel, applies its own method - not the one of the plan-level schedule."""
    world = _World(path, method=ApplicationMethod.TOP_DRESS)

    world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT, user_key="u1")

    assert {item.application_method for item in [*world.written, *world.fed]} == {ApplicationMethod.TOP_DRESS}


@pytest.mark.parametrize("confirm", ["confirm_watering", "quick_confirm_watering"])
def test_a_channel_the_plan_does_not_have_is_refused_and_nothing_is_written(path: str, confirm: str) -> None:
    world = _World(path, _plan_task("tank", channel="tank"))

    with pytest.raises(ValidationError) as refused:
        getattr(world.service, confirm)("run", "tank", channel_id="gone", tenant_key=TENANT, user_key="u1")

    assert refused.value.status_code == 422
    assert refused.value.details[0]["field"] == "channel_id"
    assert (world.written, world.fed, world.tasks.closed()) == ([], [], set())


@pytest.mark.parametrize("sent", [None, "gone"])
def test_a_task_of_a_channel_that_left_the_plan_can_still_be_confirmed(path: str, sent: str | None) -> None:
    world = _World(path, _plan_task("old", channel="gone"))

    world.service.confirm_watering("run", "old", channel_id=sent, tenant_key=TENANT, user_key="u1")

    assert world.tasks.closed() == {"old"}


def test_a_task_skipped_meanwhile_stays_skipped(path: str) -> None:
    world = _World(path, _plan_task("open"))
    world.tasks.skipped_meanwhile = {"open"}

    result = world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT, user_key="u1")

    assert world.tasks.tasks["open"].status == TaskStatus.SKIPPED
    assert result["task_completed"] is False


def test_a_named_task_skipped_meanwhile_refuses_the_watering(path: str) -> None:
    """Its question is answered: recorded all the same, the watering would be stored beside that answer (#3493)."""
    world = _World(path, _plan_task("open"))
    world.tasks.skipped_meanwhile = {"open"}

    with pytest.raises(TaskAlreadyClosedError):
        world.service.confirm_watering("run", "open", tenant_key=TENANT, user_key="u1")

    assert world.tasks.tasks["open"].status == TaskStatus.SKIPPED
    assert (world.written, world.fed) == ([], [])


@pytest.mark.parametrize(
    ("dry", "reached"),
    [(None, ["plant", "bulb"]), ({"bulb"}, ["plant"]), ({"plant", "bulb"}, ["plant", "bulb"])],
    ids=["nobody rests", "the bulb rests dry", "all rest dry, watered all the same"],
)
def test_a_confirmed_watering_is_not_recorded_for_a_plant_at_dry_rest(
    path: str, dry: set[str] | None, reached: list[str]
) -> None:
    world = _World(path, dry=dry)

    world.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT, user_key="u1")

    assert world.written[0].plant_keys == reached
    assert [feeding.plant_key for feeding in world.fed] == (reached if path == "events" else [])


@pytest.mark.parametrize(("channel", "reached"), [("tank", ["plant"]), ("leaf", ["plant", "bulb"])])
def test_a_confirmed_feeding_is_not_recorded_for_a_plant_that_gets_no_fertilizer(
    path: str, channel: str, reached: list[str]
) -> None:
    """The channel of the confirmation decides; here only ``tank`` stands for one that feeds."""
    world = _World(path, dry=set(), unfed=frozenset({"bulb"}))

    world.service.confirm_watering("run", "2026-12-30", channel_id=channel, tenant_key=TENANT, user_key="u1")

    assert world.written[0].plant_keys == reached
    assert [event.plant_key for event in world.fed] == (reached if path == "events" else [])


@pytest.mark.parametrize("confirm", ["confirm_watering", "quick_confirm_watering"])
@pytest.mark.parametrize("named", [False, True])
def test_the_due_reminder_of_the_answered_task_is_closed(path: str, confirm: str, named: bool) -> None:
    """#3473: the plan task has a ``task.due`` now, which must not stay open for a watering that is confirmed."""
    world = _World(path, _plan_task("open"))
    world.service._care_service = care = MagicMock()
    care.transition.side_effect = lambda **scope: without_transaction(
        tasks=world.tasks,  # type: ignore[arg-type]
        **{name: scope[name] for name in scope if name in ("watering_logs", "watering_events", "feeding_events")},
    )

    getattr(world.service, confirm)("run", "open" if named else "2026-12-30", tenant_key=TENANT, user_key="u1")

    (ended,) = care.end_answered_by_run_watering.call_args_list
    assert [task.key for task in ended.kwargs["answered"]] == ["open"]
