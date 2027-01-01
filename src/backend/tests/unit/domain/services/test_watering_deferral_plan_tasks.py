"""F-30 acceptance-8 — the tasks from the watering plan of a run follow the soil-water balance (REQ-037 §3.4)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ApplicationMethod, PhaseName, TaskCategory, TaskStatus
from app.common.exceptions import NotFoundError, StoredDocumentInvalidError
from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.notification import Notification, NotificationStatus
from app.domain.models.nutrient_plan import DeliveryChannel, FertilizerDosage, NutrientPlanPhaseEntry
from app.domain.models.task import Task, WateringDeferral
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.watering_deferral_service import WateringDeferralService
from tests.support.soil_water_balance_doubles import InMemoryIrrigationDemandRepo
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo
from tests.unit.domain.services.test_watering_deferral_service import _demand

TENANT = "tenant-A"
TODAY = datetime.now(UTC).date()
EIGHT = datetime(TODAY.year, TODAY.month, TODAY.day, 8, tzinfo=UTC)
TARGET = TODAY + timedelta(days=2)


def _plan_task(key: str, *, channel: str | None = "tap", days: int = 0, **fields: Any) -> Task:
    day = TODAY + timedelta(days=days)
    middle = "" if channel is None else f"{channel}:"
    return Task(
        key=key,
        name=f"watering:run1:{middle}{day.isoformat()}",
        category=TaskCategory.FEEDING,
        planting_run_key="run1",
        tenant_key=TENANT,
        due_date=EIGHT + timedelta(days=days),
    ).model_copy(update=fields)


def _entry(**fields: Any) -> NutrientPlanPhaseEntry:
    return NutrientPlanPhaseEntry(
        plan_key="plan1", phase_name=PhaseName.VEGETATIVE, sequence_order=1, week_start=1, week_end=4, **fields
    )


def _channel(channel_id: str, *dosages: FertilizerDosage) -> DeliveryChannel:
    return DeliveryChannel(
        channel_id=channel_id, application_method=ApplicationMethod.DRENCH, fertilizer_dosages=list(dosages)
    )


_MIXED = [
    _entry(
        reference_ec_ms=1.2,
        delivery_channels=[_channel("tap"), _channel("feed", FertilizerDosage(fertilizer_key="a", ml_per_liter=2))],
    )
]


class _World:
    def __init__(
        self,
        *tasks: Task,
        entries: list[NutrientPlanPhaseEntry] | None = None,
        demand: IrrigationDemand | None = None,
        run_tenant: str = TENANT,
    ) -> None:
        self.tasks = FakeTaskRepo(list(tasks))
        self.notifications = FakeNotificationRepo()
        self.runs = MagicMock()
        self.runs.get_by_key.side_effect = lambda key: SimpleNamespace(key=key, tenant_key=run_tenant)
        self.runs.get_run_nutrient_plan_key.return_value = "plan1"
        self.plans = MagicMock()
        self.plans.get_readable_or_raise.return_value = SimpleNamespace(watering_schedule=None)
        self.plans.get_phase_entries.return_value = _MIXED if entries is None else entries
        self.demands = InMemoryIrrigationDemandRepo([demand or _demand(first=TARGET, tenant_key=TENANT)])
        self.service = WateringDeferralService(
            self.tasks,  # type: ignore[arg-type]
            self.runs,
            self.demands,
            MagicMock(),
            NotificationPropagationService(self.notifications),  # type: ignore[arg-type]
            self.plans,
        )

    def defer(self) -> int:
        return self.service.defer_for_tenant(tenant_key=TENANT, today=TODAY).moved

    def __getitem__(self, key: str) -> Task:
        task = self.tasks.get_task(key)
        assert task is not None
        return task


def _day(task: Task) -> date | None:
    return task.due_date.date() if task.due_date else None


def test_only_the_plain_water_channel_moves_and_keeps_its_time_of_day() -> None:
    world = _World(_plan_task("tap"), _plan_task("feed", channel="feed"))

    assert world.defer() == 1

    assert world["tap"].due_date == EIGHT + timedelta(days=2)
    assert world["tap"].watering_deferral == WateringDeferral(original_due_date=EIGHT, rain_mm=12.0, rain_day=TODAY)
    assert (world["feed"].due_date, world["feed"].watering_deferral) == (EIGHT, None)
    assert world.defer() == 0


def test_a_channel_that_gets_calmag_automatically_stays_due() -> None:
    """Operator decision 2026-12-26 (#3266)."""
    entry = _entry(reference_ec_ms=1.2, target_calcium_ppm=120.0, delivery_channels=[_channel("tap")])
    world = _World(_plan_task("tap"), entries=[entry])

    assert world.defer() == 0
    assert world["tap"].due_date == EIGHT


@pytest.mark.parametrize(("entry", "moved"), [(_entry(), 1), (_entry(npk_ratio=(3, 1, 2)), 0)], ids=["plain", "feeds"])
def test_the_one_task_of_a_run_without_channels(entry: NutrientPlanPhaseEntry, moved: int) -> None:
    assert _World(_plan_task("t", channel=None), entries=[entry]).defer() == moved


def test_with_demand_nothing_moves_and_a_deferred_task_is_due_again() -> None:
    later = _plan_task("tap", due_date=EIGHT + timedelta(days=2)).model_copy(
        update={"watering_deferral": WateringDeferral(original_due_date=EIGHT - timedelta(days=1))}
    )

    assert _World(_plan_task("tap"), demand=_demand(5.0)).defer() == 0
    world = _World(later, demand=_demand(5.0))
    assert world.defer() == 1
    assert _day(world["tap"]) == TODAY


@pytest.mark.parametrize("why", ["foreign run", "foreign task", "no plan", "unreadable plan", "no demand record"])
def test_what_cannot_be_judged_stays_due(why: str) -> None:
    task = _plan_task("tap", **({"tenant_key": "tenant-B"} if why == "foreign task" else {}))
    world = _World(
        task,
        run_tenant="tenant-B" if why == "foreign run" else TENANT,
        demand=_demand(tenant_key="tenant-B") if why == "no demand record" else None,
    )
    if why == "no plan":
        world.runs.get_run_nutrient_plan_key.return_value = None
    if why == "unreadable plan":
        world.plans.get_readable_or_raise.side_effect = NotFoundError("NutrientPlan", "plan1")

    assert world.defer() == 0
    assert world["tap"] == task


@pytest.mark.parametrize("record", ["plan", "run"])
def test_a_damaged_record_of_one_run_does_not_stop_the_deferral_of_the_next(record: str) -> None:
    """#3496: the read answers it with the conflict, no longer with the model's error."""
    damaged, healthy = _plan_task("damaged"), _plan_task("healthy")
    healthy = healthy.model_copy(update={"planting_run_key": "run2", "name": healthy.name.replace("run1", "run2")})
    world = _World(damaged, healthy)
    world.demands.upsert(_demand(first=TARGET, tenant_key=TENANT).model_copy(update={"run_key": "run2", "key": None}))
    plan, run = world.plans.get_readable_or_raise.return_value, world.runs.get_by_key.side_effect

    def read(answer: Any, is_damaged: bool) -> Any:
        if is_damaged:
            raise StoredDocumentInvalidError("NutrientPlan", "k", ["watering_schedule"])
        return answer

    world.runs.stored_owner.return_value = TENANT
    world.runs.get_run_nutrient_plan_key.side_effect = lambda key: f"plan-{key}"
    world.plans.get_readable_or_raise.side_effect = lambda key, **_: read(plan, record == "plan" and key == "plan-run1")
    world.runs.get_by_key.side_effect = lambda key: read(run(key), record == "run" and key == "run1")

    assert world.defer() == 1

    assert world["damaged"] == damaged
    assert _day(world["healthy"]) == TARGET


def test_missed_tasks_of_the_same_channel_do_not_stand_beside_the_deferred_one() -> None:
    world = _World(_plan_task("new"), _plan_task("old", days=-2), _plan_task("feed", channel="feed", days=-2))

    assert world.defer() == 1

    assert (_day(world["old"]), world["old"].status) == (TARGET, TaskStatus.PENDING)
    assert world["new"].status == TaskStatus.SKIPPED and world["new"].completed_at is not None
    assert world["feed"].status == TaskStatus.PENDING


def test_a_task_reopened_beside_the_deferred_one_is_left_to_the_user() -> None:
    world = _World(_plan_task("new"), _plan_task("old", days=-2))
    world.defer()
    reopened = {"status": TaskStatus.PENDING, "completed_at": None, "reopened_at": datetime.now(UTC)}
    world.tasks.store[0] = world["new"].model_copy(update=reopened)

    assert world.defer() == 0
    assert world["new"].status == TaskStatus.PENDING


@pytest.mark.parametrize("on_target", [True, False], ids=["carrier stays", "carrier moves again"])
def test_a_sibling_left_open_beside_the_deferred_one_is_closed_by_the_next_pass(on_target: bool) -> None:
    """The pass that moved the carrier died, lost the write, or ran while the generator added the task."""
    world = _World(_plan_task("old", days=-2), _plan_task("feed", channel="feed"))
    world.defer()
    world.tasks.store.append(_plan_task("new"))
    if not on_target:
        world.demands.upsert(_demand(first=TARGET + timedelta(days=1), tenant_key=TENANT))

    assert world.defer() == (0 if on_target else 1)

    assert world["new"].status == TaskStatus.SKIPPED
    assert (world["old"].status, world["old"].watering_deferral is not None) == (TaskStatus.PENDING, True)
    assert world["feed"].status == TaskStatus.PENDING


def test_with_demand_today_a_sibling_stays_open() -> None:
    world = _World(_plan_task("old", days=-2))
    world.defer()
    world.tasks.store.append(_plan_task("new"))
    world.demands.upsert(_demand(5.0, tenant_key=TENANT))

    assert world.defer() == 1
    assert (_day(world["old"]), world["new"].status) == (TODAY, TaskStatus.PENDING)


def test_taken_back_it_stays_due_today_and_its_own_notification_follows() -> None:
    world = _World(_plan_task("tap"))
    row = world.notifications.create(
        Notification(
            tenant_key=TENANT,
            user_key="owner",
            notification_type="task.due",
            title="t",
            body="b",
            group_key="task.due:tap",
            status=NotificationStatus.DELIVERED,
            data={"task_key": "tap"},
        )
    )

    def _announced() -> tuple[str, str]:
        stored = world.notifications._store[row.key or ""]
        return stored.user_key, stored.data["due_date"][:10]

    world.defer()
    assert _announced() == ("owner", TARGET.isoformat())

    world.service.restore("tap", tenant_key=TENANT)

    assert _announced() == ("owner", TODAY.isoformat())
    assert world.defer() == 0
    assert (world["tap"].due_date, world["tap"].deferral_restored_on) == (EIGHT, TODAY)
    with pytest.raises(NotFoundError):
        world.service.restore("tap", tenant_key="tenant-B")


def test_a_deferred_task_whose_plan_now_feeds_goes_back_to_its_date() -> None:
    world = _World(_plan_task("tap"))
    world.defer()
    world.plans.get_phase_entries.return_value = [
        _entry(delivery_channels=[_channel("tap", FertilizerDosage(fertilizer_key="a", ml_per_liter=2))])
    ]

    assert world.defer() == 1
    assert (world["tap"].due_date, world["tap"].watering_deferral) == (EIGHT, None)
