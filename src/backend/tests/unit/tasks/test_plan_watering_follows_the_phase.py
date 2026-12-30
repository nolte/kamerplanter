"""#3450: a run gets tasks for the plan entry that applies today, or its plants keep their care reminders.

Never neither.
Both beats run against the real rule, engine and models; only the repositories are doubled.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import PhaseName, TaskCategory, TaskStatus
from app.domain.engines.nutrient_plan_engine import PlanPosition
from app.domain.models.nutrient_plan import DeliveryChannel, NutrientPlanPhaseEntry, WateringSchedule
from app.domain.models.task import Task

DAILY = {"schedule_mode": "interval", "interval_days": 1}
WEEKLY = {"schedule_mode": "interval", "interval_days": 7}


def _today() -> date:
    return datetime.now(UTC).date()


def _channel(channel_id: str, schedule: dict | None = None, *, enabled: bool = True) -> DeliveryChannel:
    return DeliveryChannel(channel_id=channel_id, application_method="drench", schedule=schedule, enabled=enabled)


def _entry(phase: PhaseName, order: int, weeks: tuple[int, int], *channels: DeliveryChannel, **fields: Any):
    return NutrientPlanPhaseEntry(
        plan_key="plan",
        phase_name=phase,
        sequence_order=order,
        week_start=weeks[0],
        week_end=weeks[1],
        delivery_channels=list(channels),
        **fields,
    )


GROW = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _channel("grow", DAILY))
BLOOM = _entry(PhaseName.FLOWERING, 2, (5, 8), _channel("bloom", DAILY))


class _World:
    """One active run whose plan has a plan-level schedule, with one plant that has a care profile."""

    def __init__(self, deps: ModuleType) -> None:
        self.deps = deps
        self.tasks: list[Task] = []
        self.row = {
            "run_key": "run",
            "run_name": "Run",
            "tenant_key": "tenant",
            "plan_key": "plan",
            "watering_schedule": dict(DAILY),
            "cycle_restart_from_sequence": None,
        }
        runs = deps.get_planting_run_repo.return_value
        runs.get_active_runs_with_schedule.return_value = [self.row]
        # The query answers for the runs it is asked about; before #3450 it took no argument and answered for all.
        runs.get_plant_keys_with_active_schedule.side_effect = lambda keys=("run",): (
            {"plant"} if "run" in keys else set()
        )
        tasks = deps.get_task_repo.return_value
        tasks.create.side_effect = self.tasks.append
        tasks.find_by_field.side_effect = lambda field, value: [t for t in self.tasks if getattr(t, field) == value]

    def stands(self, phase: str | None, days: int = 3, *, entries: list[NutrientPlanPhaseEntry]) -> _World:
        start = _today() - timedelta(days=days)
        self.deps.get_planting_run_service.return_value.get_plan_position.return_value = (
            None if phase is None else PlanPosition(phase, phase_started_on=start, growing_since=start)
        )
        self.deps.get_nutrient_plan_repo.return_value.get_phase_entries.return_value = entries
        return self

    def watered(self, days_ago: int, channel: str = "") -> _World:
        at = datetime.now(UTC) - timedelta(days=days_ago)
        self.tasks.append(self._task(at, channel, status=TaskStatus.COMPLETED, completed_at=at))
        return self

    def has_open_task(self, days_ago: int, channel: str = "") -> _World:
        self.tasks.append(self._task(datetime.now(UTC) - timedelta(days=days_ago), channel))
        return self

    @staticmethod
    def _task(at: datetime, channel: str, **fields: Any) -> Task:
        middle = f"{channel}:" if channel else ""
        return Task(
            name=f"watering:run:{middle}{at.date().isoformat()}",
            category=TaskCategory.FEEDING,
            planting_run_key="run",
            tenant_key="tenant",
            due_date=at,
            **fields,
        )

    def new_tasks(self) -> list[str]:
        from app.tasks.watering_tasks import generate_watering_tasks

        before = len(self.tasks)
        generate_watering_tasks()
        suffix = f"{_today().isoformat()}"
        return [t.name.removeprefix("watering:run:").removesuffix(suffix).rstrip(":") for t in self.tasks[before:]]

    def care_reminder_runs(self) -> bool:
        from app.tasks.care_tasks import generate_due_care_reminders

        care = self.deps.get_care_reminder_service.return_value
        care._repo.get_all_profiles.return_value = [SimpleNamespace(plant_key="plant")]
        care._repo.count_plants_without_profile.return_value = 0
        care._engine.should_generate_reminder.return_value = False
        care.ensure_and_announce_next_watering_task.return_value = None
        self.deps.get_plant_repo.return_value.get_by_key.return_value = SimpleNamespace(
            current_phase_key=None,
            tenant_key="tenant",
            removed_on=None,
            species_key="species",
            cultivar_key=None,
            site_key=None,
        )
        generate_due_care_reminders()
        return care.ensure_and_announce_next_watering_task.called


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> _World:
    deps = ModuleType("app.common.dependencies")
    for getter in (
        "get_care_reminder_service",
        "get_lifecycle_repo",
        "get_membership_repo",
        "get_nutrient_plan_repo",
        "get_phase_sequence_repo",
        "get_plant_repo",
        "get_planting_run_repo",
        "get_planting_run_service",
        "get_season_state_repo",
        "get_task_repo",
        "get_tenant_repo",
    ):
        setattr(deps, getter, MagicMock())
    monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)
    monkeypatch.setattr("app.tasks.watering_tasks.morning_chain_enabled", lambda: False)
    return _World(deps)


@pytest.mark.parametrize(("phase", "channel"), [("vegetative", "grow"), ("flowering", "bloom")])
def test_only_the_channels_of_the_current_entry_get_a_task(world: _World, phase: str, channel: str) -> None:
    world.stands(phase, entries=[GROW, BLOOM])

    assert world.new_tasks() == [channel]
    assert not world.care_reminder_runs()


def test_the_week_selects_between_two_entries_of_one_phase(world: _World) -> None:
    late = _entry(PhaseName.VEGETATIVE, 2, (5, 8), _channel("late", DAILY))

    assert world.stands("vegetative", days=30, entries=[GROW, late]).new_tasks() == ["late"]


def test_a_resting_run_whose_plan_knows_no_rest_leaves_the_watering_to_the_care_reminders(world: _World) -> None:
    world.stands("dormancy", entries=[GROW, BLOOM])

    assert world.new_tasks() == []
    assert world.care_reminder_runs()


def test_a_rest_entry_waters_at_its_own_interval(world: _World) -> None:
    rest = _entry(PhaseName.DORMANCY, 3, (9, 20), watering_schedule_override={**WEEKLY, "interval_days": 12})
    world.stands("dormancy", entries=[GROW, BLOOM, rest]).watered(11)

    assert world.new_tasks() == []
    assert not world.care_reminder_runs()

    world.tasks.clear()
    assert world.watered(12).new_tasks() == [""]


def test_a_growing_phase_the_plan_does_not_name_is_fed_by_the_week(world: _World) -> None:
    """Houseplant sequences name none of the phases of their plans."""
    assert world.stands("active_growth", entries=[GROW, BLOOM]).new_tasks() == ["grow"]


def test_channels_without_a_schedule_follow_the_schedule_of_the_plan(world: _World) -> None:
    """The shipped plans: every entry has a channel, none has a schedule of its own."""
    world.stands("vegetative", entries=[_entry(PhaseName.VEGETATIVE, 1, (1, 4), _channel("grow"))])

    assert world.new_tasks() == [""]
    assert not world.care_reminder_runs()


@pytest.mark.parametrize("phase", [None, "vegetative"], ids=["no plant in a phase", "all channels off"])
def test_no_applying_watering_leaves_the_care_reminder(world: _World, phase: str | None) -> None:
    off = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _channel("grow", DAILY, enabled=False))
    world.stands(phase, entries=[off])

    assert world.new_tasks() == []
    assert world.care_reminder_runs()


def test_a_week_no_entry_covers_leaves_the_care_reminder(world: _World) -> None:
    world.stands("active_growth", days=100, entries=[GROW, BLOOM])

    assert world.new_tasks() == []
    assert world.care_reminder_runs()


def test_a_plan_without_entries_follows_its_schedule(world: _World) -> None:
    world.stands(None, entries=[])

    assert world.new_tasks() == [""]
    assert not world.care_reminder_runs()


@pytest.mark.parametrize("channel", ["grow", ""])
def test_an_interval_puts_no_second_task_beside_an_open_one(world: _World, channel: str) -> None:
    entry = GROW if channel else _entry(PhaseName.VEGETATIVE, 1, (1, 4), _channel("grow"))
    world.stands("vegetative", entries=[entry]).has_open_task(2, channel)

    assert world.new_tasks() == []


def test_fixed_weekdays_keep_one_task_per_day(world: _World) -> None:
    every_day = WateringSchedule(schedule_mode="weekdays", weekday_schedule=list(range(7)))
    entry = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _channel("grow", every_day.model_dump()))

    assert world.stands("vegetative", entries=[entry]).has_open_task(2, "grow").new_tasks() == ["grow"]


def test_open_tasks_of_another_phase_stay_as_they_are(world: _World) -> None:
    world.stands("flowering", entries=[GROW, BLOOM]).has_open_task(1, "grow")

    assert world.new_tasks() == ["bloom"]
    assert world.tasks[0].status == TaskStatus.PENDING
