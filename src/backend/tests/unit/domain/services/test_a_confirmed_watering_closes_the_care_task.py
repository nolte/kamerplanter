"""#3450: a plant can have a watering reminder of its own beside a task of its run's plan.

It gets no fertilizer and keeps the reminder, but the plan's plain water reaches it as well. Confirming that watering
answers the reminder too, or the plant is watered twice.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ApplicationMethod, ReminderType, TaskStatus
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.watering_engine import WateringEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import CareReminderService, build_care_reminder_task
from app.domain.services.watering_log_service import WateringLogService
from app.domain.services.watering_service import WateringService
from tests.support.run_rows import run_row
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo

TENANT = "tenant"
NOW = datetime.now(UTC)


class _Tasks(FakeTaskRepo):
    user_was_faster = False

    def find_by_field(self, field: str, value: Any) -> list[Task]:
        return [task for task in self.store if getattr(task, field) == value]

    def get_by_key(self, key: str) -> Task | None:
        return self.get_task(key)

    def complete_task_unless_settled(self, task: Task, *, tenant_key: str, completed_at: datetime) -> Task | None:
        stored = self.get_task_or_raise(task.key or "")
        if self.user_was_faster or stored.tenant_key != tenant_key or stored.status in ("completed", "skipped"):
            return None
        return self.update_task(
            task.key or "", stored.model_copy(update={"status": TaskStatus.COMPLETED, "completed_at": completed_at})
        )


def _care_task(plant: str = "grows", kind: ReminderType = ReminderType.WATERING, days: int = 0, **fields: Any) -> Task:
    task = build_care_reminder_task(
        plant_key=plant, plant_label=plant, tenant_key=TENANT, reminder_type=kind, due_date=NOW + timedelta(days=days)
    )
    return task.model_copy(update={"key": f"{plant}-{kind.value}", **fields})


def _profile(key: str) -> CareProfile:
    return CareProfile(_key=f"cp-{key}", plant_key=key, watering_interval_days=7, winter_watering_multiplier=1.0)


class _World:
    def __init__(
        self, path: str, *tasks: Task, left_out: frozenset[str] = frozenset(), plant_tenant: str = TENANT
    ) -> None:
        self.tasks = _Tasks(list(tasks))
        self.notes = MagicMock()
        care_repo, plants, runs = MagicMock(), MagicMock(), MagicMock()
        self.confirmations: list[CareConfirmation] = []
        care_repo.create_confirmations.side_effect = self.confirmations.extend
        care_repo.get_last_confirmation.side_effect = lambda plant, _type: next(
            (item for item in reversed(self.confirmations) if item.plant_key == plant), None
        )
        care_repo.get_profile_by_plant_key.side_effect = _profile
        care_repo.get_profiles_by_plant_keys.side_effect = lambda keys: {key: _profile(key) for key in keys}
        plants.get_by_key.side_effect = lambda key: SimpleNamespace(
            species_key=None,
            cultivar_key=None,
            key=key,
            tenant_key=TENANT if key == "grows" else plant_tenant,
            plant_name=key,
            instance_id=key,
            current_phase_key=None,
            removed_on=None,
            site_key=None,
            location_key=None,
            slot_key=None,
        )
        runs.get_by_key.return_value = SimpleNamespace(key="run", tenant_key=TENANT)
        runs.get_run_nutrient_plan_key.return_value = None
        runs.get_run_plants.return_value = [
            run_row(key, owner, slot_key="slot", current_phase="vegetative")
            for key, owner in (("grows", TENANT), ("rests", plant_tenant))
        ]
        self.method = ApplicationMethod.DRENCH
        self.care = CareReminderService(
            care_repo,
            CareReminderEngine(),
            self.tasks,  # type: ignore[arg-type]
            plant_repo=plants,
            notification_propagation=self.notes,
        )
        shared: dict[str, Any] = {
            "run_repo": runs,
            "task_repo": self.tasks,
            "care_repo": care_repo,
            "care_service": self.care,
            "left_out": lambda _run, _channel, *, tenant_key: left_out,
            "planned_method": lambda _run, _channel, *, tenant_key: self.method,
        }
        store = SimpleNamespace(create=lambda item: item)
        service = {"logs": WateringLogService, "events": WateringService}[path]
        self.service: Any = service(store, WateringEngine(), site_repo=MagicMock(), **shared)

    def confirm(self) -> dict[str, str]:
        self.service.confirm_watering("run", "2026-12-30", tenant_key=TENANT, user_key="u1")
        return {task.key or "": task.status for task in self.tasks.store}


@pytest.fixture(params=["events", "logs"])
def path(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.mark.parametrize("days", [-3, 0, 2], ids=["overdue", "due", "due in two days"])
def test_the_generated_watering_reminder_of_a_watered_plant_is_done(path: str, days: int) -> None:
    """One due later was scheduled from the watering before: the next daily run schedules it from this one."""
    world = _World(path, _care_task(days=days))

    assert world.confirm() == {"grows-watering": "completed"}
    world.notes.on_run_watered.assert_called_once_with(tenant_key=TENANT, answered=[], plant_keys=["grows"])


def test_no_next_task_is_put_beside_the_plan(path: str) -> None:
    world = _World(path, _care_task())
    world.confirm()

    assert world.tasks.created == []


def test_a_plant_the_watering_did_not_reach_keeps_its_reminder(path: str) -> None:
    world = _World(path, _care_task(), _care_task("rests"), left_out=frozenset({"rests"}))

    assert world.confirm() == {"grows-watering": "completed", "rests-watering": "pending"}


@pytest.mark.parametrize(
    "task",
    [
        _care_task(source=None),
        _care_task(reopened_at=NOW),
        _care_task(status=TaskStatus.IN_PROGRESS),
        _care_task(recurrence_rule="FREQ=DAILY"),
        _care_task(kind=ReminderType.FERTILIZING),
        _care_task(kind=ReminderType.PEST_CHECK),
        _care_task(tenant_key="other"),
    ],
    ids=["the user's own", "opened again", "in progress", "a series", "fertilizing", "pest check", "another tenant's"],
)
def test_every_other_task_stays_as_it_is(path: str, task: Task) -> None:
    world = _World(path, task)

    assert world.confirm() == {task.key: task.status}
    world.notes.on_run_watered.assert_called_once_with(tenant_key=TENANT, answered=[], plant_keys=[])


def test_a_plant_of_another_tenant_keeps_its_reminder(path: str) -> None:
    world = _World(path, _care_task("rests"), plant_tenant="other")

    assert world.confirm() == {"rests-watering": "pending"}


@pytest.mark.parametrize("method", [ApplicationMethod.FOLIAR, ApplicationMethod.TOP_DRESS])
def test_a_leaf_spray_or_top_dressing_is_no_watering(path: str, method: ApplicationMethod) -> None:
    world = _World(path, _care_task())
    world.method = method

    assert world.confirm() == {"grows-watering": "pending"}


def test_a_task_the_user_closes_meanwhile_keeps_its_answer(path: str) -> None:
    world = _World(path, _care_task())
    world.tasks.user_was_faster = True

    world.confirm()

    world.notes.on_run_watered.assert_called_once_with(tenant_key=TENANT, answered=[], plant_keys=[])


def test_a_reminder_that_cannot_be_closed_fails_the_whole_watering(path: str) -> None:
    """Nothing is stored then (#3493), so a retry records it once: see ``test_run_watering_is_atomic``."""
    world = _World(path, _care_task(), _care_task("rests"))

    def fail(_task: Task, **_scope: Any) -> Task | None:
        raise RuntimeError("write failed")

    world.tasks.complete_task_unless_settled = fail  # type: ignore[method-assign]

    with pytest.raises(RuntimeError, match="write failed"):
        world.confirm()
    world.notes.on_run_watered.assert_not_called()


def test_the_next_daily_run_counts_from_the_confirmed_watering(path: str) -> None:
    world = _World(path, _care_task(days=2))
    watered_on = datetime.now(UTC).date()
    world.confirm()
    # The run of tomorrow, seen from today: everything the confirmation wrote is one day old.
    yesterday = timedelta(days=1)
    world.confirmations[:] = [
        item.model_copy(update={"confirmed_at": item.confirmed_at - yesterday}) for item in world.confirmations
    ]
    (done,) = world.tasks.store
    world.tasks.update_task(done.key or "", done.model_copy(update={"completed_at": done.completed_at - yesterday}))
    profile = CareProfile(_key="cp-grows", plant_key="grows", watering_interval_days=7, winter_watering_multiplier=1.0)

    world.care.ensure_next_watering_task(profile, tenant_key=TENANT)

    (following,) = world.tasks.created
    assert following.due_date is not None
    assert following.due_date.date() == watered_on - yesterday + timedelta(days=7)
