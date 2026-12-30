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
from app.domain.engines.watering_schedule_engine import RunRest
from app.domain.models.nutrient_plan import DeliveryChannel, NutrientPlanPhaseEntry, WateringSchedule
from app.domain.models.task import Task
from app.domain.services.plan_tasks_at_rest import with_rest_note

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
        self.position: PlanPosition | None = None
        self.rest = RunRest()
        deps.get_planting_run_service.return_value.get_plan_standing.side_effect = lambda _run, **_scope: (
            self.position,
            self.rest,
        )
        runs = deps.get_planting_run_repo.return_value
        runs.get_active_runs_with_schedule.return_value = [self.row]
        # The query answers for the runs it is asked about; before #3450 it took no argument and answered for all.
        runs.get_plant_keys_with_active_schedule.side_effect = lambda keys=("run",): (
            {"plant"} if "run" in keys else set()
        )
        tasks = deps.get_task_repo.return_value
        tasks.create_plan_task.side_effect = self._create
        tasks.complete_task_unless_settled.side_effect = self._complete
        tasks.skip_pending_task.side_effect = self._skip
        tasks.write_pending_instruction.side_effect = self._instruct
        #: The day most plants of the run were watered last, as the watering records say.
        self.recorded: date | None = None
        self.other_worker_was_faster = False
        self.user_was_faster = False
        deps.get_watering_repo.return_value.get_last_watering_date_for_run.side_effect = lambda run, **_scope: (
            self.recorded
        )
        tasks.find_by_field.side_effect = lambda field, value: [t for t in self.tasks if getattr(t, field) == value]

    def stands(self, phase: str | None, days: int = 3, *, entries: list[NutrientPlanPhaseEntry]) -> _World:
        start = _today() - timedelta(days=days)
        self.position = None if phase is None else PlanPosition(phase, phase_started_on=start, growing_since=start)
        self.deps.get_nutrient_plan_repo.return_value.get_phase_entries.return_value = entries
        return self

    def rests(self, dry_rest: RunRest) -> _World:
        self.rest = dry_rest
        return self

    def watered(self, days_ago: int, channel: str = "", status: TaskStatus = TaskStatus.COMPLETED) -> _World:
        at = datetime.now(UTC) - timedelta(days=days_ago)
        self.tasks.append(self._task(at, channel, status=status, completed_at=at))
        return self

    def has_open_task(self, days_ago: int, channel: str = "", **fields: Any) -> _World:
        self.tasks.append(self._task(datetime.now(UTC) - timedelta(days=days_ago), channel, **fields))
        return self

    def recorded_watering(self, days_ago: int) -> _World:
        """A watering that closed no task: confirmed by date in the run tab, or logged by hand."""
        self.recorded = _today() - timedelta(days=days_ago)
        return self

    def _create(self, task: Task) -> Task | None:
        if self.other_worker_was_faster:
            return None
        self.tasks.append(task)
        return task

    def _complete(self, task: Task, *, tenant_key: str, completed_at: datetime) -> Task:
        return self._store(task, status=TaskStatus.COMPLETED, completed_at=completed_at)

    def _skip(self, task: Task, *, tenant_key: str) -> Task | None:
        assert tenant_key == task.tenant_key
        if self.user_was_faster:
            return None
        return self._store(task, status=TaskStatus.SKIPPED, completed_at=datetime.now(UTC))

    def _instruct(self, task: Task, *, tenant_key: str, instruction: str) -> Task:
        assert tenant_key == task.tenant_key
        return self._store(task, instruction=instruction)

    def _store(self, task: Task, **fields: Any) -> Task:
        index = self.tasks.index(task)
        self.tasks[index] = Task.model_validate(task.model_dump(by_alias=True) | fields)
        return self.tasks[index]

    @staticmethod
    def _task(at: datetime, channel: str, **fields: Any) -> Task:
        middle = f"{channel}:" if channel else ""
        return Task(
            _key=f"task:{channel}:{at.date().isoformat()}",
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

    def care_reminder_runs(self, tenant_key: str | None = None) -> bool:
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
        self.care = care
        generate_due_care_reminders(tenant_key)
        return care.ensure_and_announce_next_watering_task.called


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> _World:
    deps = ModuleType("app.common.dependencies")
    for getter in (
        "get_care_reminder_service",
        "get_lifecycle_repo",
        "get_membership_repo",
        "get_notification_propagation_service",
        "get_nutrient_plan_repo",
        "get_phase_sequence_repo",
        "get_plant_repo",
        "get_planting_run_repo",
        "get_planting_run_service",
        "get_season_state_repo",
        "get_task_repo",
        "get_tenant_repo",
        "get_watering_repo",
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


EVERY_THREE_DAYS = {**DAILY, "interval_days": 3}
UNSCHEDULED = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _channel("grow"), watering_schedule_override=EVERY_THREE_DAYS)


@pytest.mark.parametrize(("days_ago", "created"), [(1, []), (3, [""])])
def test_a_recorded_watering_starts_the_interval(world: _World, days_ago: int, created: list[str]) -> None:
    """A run watered yesterday gets no task with the first run after the update."""
    assert world.stands("vegetative", entries=[UNSCHEDULED]).recorded_watering(days_ago).new_tasks() == created


def test_an_open_task_older_than_the_last_watering_does_not_block_the_next(world: _World) -> None:
    """Runs whose waterings were confirmed by date before the confirmation closed the task."""
    world.stands("vegetative", days=20, entries=[UNSCHEDULED]).has_open_task(6).recorded_watering(4)

    assert world.new_tasks() == [""]
    assert world.tasks[0].status == TaskStatus.COMPLETED
    assert world.tasks[0].completed_at is not None
    assert world.tasks[0].completed_at.date() == _today() - timedelta(days=4)


def test_a_task_the_user_opened_again_after_the_watering_stays_open(world: _World) -> None:
    world.stands("vegetative", entries=[UNSCHEDULED]).has_open_task(6, reopened_at=datetime.now(UTC))

    assert world.recorded_watering(4).new_tasks() == []
    assert world.tasks[0].status == TaskStatus.PENDING


def test_a_skipped_task_counts_for_the_interval(world: _World) -> None:
    world.stands("vegetative", entries=[UNSCHEDULED]).watered(1, status=TaskStatus.SKIPPED)

    assert world.new_tasks() == []


@pytest.mark.parametrize(
    ("method", "status", "created"),
    [
        ("drench", TaskStatus.COMPLETED, []),
        ("drench", TaskStatus.SKIPPED, [""]),
        ("foliar", TaskStatus.COMPLETED, [""]),
    ],
)
def test_a_channel_task_delays_the_run_only_when_it_watered(
    world: _World, method: str, status: TaskStatus, created: list[str]
) -> None:
    channel = DeliveryChannel(channel_id="tank", application_method=method, schedule=DAILY)
    earlier = _entry(PhaseName.SEEDLING, 1, (1, 2), channel)
    grow = UNSCHEDULED.model_copy(update={"sequence_order": 2, "week_start": 3, "week_end": 6})

    world.stands("vegetative", entries=[earlier, grow]).watered(1, "tank", status=status)

    assert world.new_tasks() == created


def test_a_task_another_worker_created_first_is_not_counted(world: _World) -> None:
    from app.tasks.watering_tasks import generate_watering_tasks

    world.stands("vegetative", entries=[GROW]).other_worker_was_faster = True

    assert generate_watering_tasks() == {"created": 0, "skipped": 1}


def test_a_deferred_task_the_user_took_back_blocks_a_second_one(world: _World) -> None:
    world.stands("vegetative", entries=[GROW])
    world.has_open_task(3, "grow", deferral_restored_on=_today() - timedelta(days=1))

    assert world.new_tasks() == []


def test_fixed_weekdays_ask_for_nothing_on_a_day_that_was_watered(world: _World) -> None:
    every_day = {"schedule_mode": "weekdays", "weekday_schedule": list(range(7))}
    entry = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _channel("grow", every_day))

    assert world.stands("vegetative", entries=[entry]).recorded_watering(0).new_tasks() == []


def test_a_watering_is_asked_for_by_run_channel_and_kind_under_the_tenant(world: _World) -> None:
    world.stands("vegetative", entries=[GROW]).new_tasks()

    (call,) = world.deps.get_watering_repo.return_value.get_last_watering_date_for_run.call_args_list
    assert call.args == ("run",)
    assert (call.kwargs["tenant_key"], call.kwargs["channel_id"]) == ("tenant", "grow")
    assert "drench" in call.kwargs["methods"]
    assert "foliar" not in call.kwargs["methods"]
    # The longest interval is 90 days: an older watering changes no answer.
    assert call.kwargs["since"] == _today() - timedelta(days=90)


def test_a_plan_that_waters_again_closes_the_care_task_it_replaces(world: _World) -> None:
    world.stands("vegetative", entries=[GROW])

    assert not world.care_reminder_runs()
    world.care.close_care_tasks_replaced_by_the_plan.assert_called_once_with("plant", tenant_key="tenant")


def test_without_an_applying_entry_the_care_task_stays(world: _World) -> None:
    world.stands("dormancy", entries=[GROW])

    assert world.care_reminder_runs()
    world.care.close_care_tasks_replaced_by_the_plan.assert_not_called()


@pytest.mark.parametrize("tenant", ["tenant", None])
def test_a_request_evaluates_only_the_runs_of_its_tenant(world: _World, tenant: str | None) -> None:
    world.stands("vegetative", entries=[GROW]).care_reminder_runs(tenant)

    runs = world.deps.get_planting_run_repo.return_value
    runs.get_active_runs_with_schedule.assert_called_once_with(tenant_key=tenant)


REST = _entry(PhaseName.DORMANCY, 1, (1, 4), _channel("rest", DAILY))


@pytest.mark.parametrize("entries", [[REST], []], ids=["an entry for the rest", "a plan without entries"])
def test_a_plan_does_not_water_a_run_at_dry_rest(world: _World, entries: list[NutrientPlanPhaseEntry]) -> None:
    world.stands("dormancy", entries=entries).rests(RunRest({"plant": "D-1"}, stops_the_plan=True))

    assert world.new_tasks() == []
    assert world.care_reminder_runs()


def test_the_task_of_a_mixed_run_names_the_plants_that_stay_dry(world: _World) -> None:
    """The dry plant keeps the reminders of its own phase; the plan does not count it as watered."""
    world.stands("vegetative", entries=[GROW]).rests(RunRest({"plant": "D-1"}))

    assert world.new_tasks() == ["grow"]
    assert world.tasks[-1].instruction.endswith(" [Do not water, at dry rest: D-1]")
    (call,) = world.deps.get_watering_repo.return_value.get_last_watering_date_for_run.call_args_list
    assert set(call.kwargs["leaving_out"]) == {"plant"}
    assert world.care_reminder_runs()


# ── Tasks from before the rest ─────────────────────────────────────────

ALL_DRY = RunRest({"plant": "D-1"}, stops_the_plan=True)


def _statuses(world: _World) -> list[TaskStatus]:
    return [task.status for task in world.tasks]


def test_an_open_task_from_before_the_dry_rest_is_skipped_and_its_notification_ended(world: _World) -> None:
    world.stands("dormancy", entries=[REST]).rests(ALL_DRY).has_open_task(3, "grow").has_open_task(40)

    assert world.new_tasks() == []
    assert _statuses(world) == [TaskStatus.SKIPPED, TaskStatus.SKIPPED]
    ended = world.deps.get_notification_propagation_service.return_value.on_task_completed.call_args_list
    assert [call.args[0].status for call in ended] == [TaskStatus.SKIPPED, TaskStatus.SKIPPED]


@pytest.mark.parametrize(
    "fields",
    [
        {"status": TaskStatus.IN_PROGRESS},
        {"reopened_at": datetime.now(UTC)},
        {"recurrence_rule": "FREQ=DAILY"},
        {"name": "Mix the feed"},
        {"tenant_key": "another"},
    ],
    ids=["in progress", "opened again", "a series", "the user's own", "another tenant's"],
)
def test_a_task_the_user_works_with_survives_the_dry_rest(world: _World, fields: dict[str, Any]) -> None:
    world.stands("dormancy", entries=[REST]).rests(ALL_DRY).has_open_task(3)
    world.tasks[0] = world.tasks[0].model_copy(update=fields)

    world.new_tasks()

    assert world.tasks[0].status == fields.get("status", TaskStatus.PENDING)


def test_a_task_the_user_changes_meanwhile_ends_no_notification(world: _World) -> None:
    world.stands("dormancy", entries=[REST]).rests(ALL_DRY).has_open_task(3)
    world.user_was_faster = True

    world.new_tasks()

    assert _statuses(world) == [TaskStatus.PENDING]
    world.deps.get_notification_propagation_service.return_value.on_task_completed.assert_not_called()


def test_without_an_applying_entry_an_open_task_still_stays(world: _World) -> None:
    """Only the rest closes tasks; a phase the plan does not cover leaves them, as before."""
    world.stands(None, entries=[GROW]).has_open_task(3, "grow").new_tasks()

    assert _statuses(world) == [TaskStatus.PENDING]


def test_an_open_task_of_a_mixed_run_names_the_plants_that_went_dry_since(world: _World) -> None:
    world.stands("vegetative", entries=[GROW]).has_open_task(3, "grow", instruction="Scheduled drench. My own words")

    world.rests(RunRest({"plant": "D-1"})).new_tasks()
    assert world.tasks[0].instruction == "Scheduled drench. My own words [Do not water, at dry rest: D-1]"

    world.rests(RunRest({"plant": "D-1", "p2": "D-2"})).new_tasks()
    assert world.tasks[0].instruction == "Scheduled drench. My own words [Do not water, at dry rest: D-1, D-2]"

    world.rests(RunRest()).new_tasks()
    assert world.tasks[0].instruction == "Scheduled drench. My own words"


def test_what_the_user_wrote_around_the_note_stays() -> None:
    noted = with_rest_note("Scheduled drench. Slowly", RunRest({"p": "D-1"}, unfed={"q": "Rose cv. Bob"}), feeds=True)
    edited = f"{noted} Take the small can.\nThen the bed. "

    assert (
        with_rest_note(edited, RunRest(), feeds=True) == "Scheduled drench. Slowly Take the small can.\nThen the bed. "
    )
    renamed = with_rest_note(edited, RunRest({"p": "D-2"}), feeds=True)
    assert "D-2" in renamed and "D-1" not in renamed and "Bob" not in renamed
    assert "Take the small can.\nThen the bed. " in renamed
    assert with_rest_note(renamed, RunRest({"p": "D-2"}), feeds=True) == renamed


def test_a_plant_name_cannot_end_the_note_early() -> None:
    noted = with_rest_note("Scheduled drench", RunRest({"p": "D [old] 1"}), feeds=False)

    assert with_rest_note(noted, RunRest(), feeds=False) == "Scheduled drench"


def test_an_instruction_that_is_right_is_not_written_again(world: _World) -> None:
    world.stands("vegetative", entries=[GROW]).rests(RunRest({"plant": "D-1"})).new_tasks()
    world.new_tasks()

    world.deps.get_task_repo.return_value.write_pending_instruction.assert_not_called()


# ── Resting plants get no fertilizer ───────────────────────────────────


def _feeding(channel_id: str) -> DeliveryChannel:
    return DeliveryChannel(
        channel_id=channel_id,
        application_method="fertigation",
        schedule=DAILY,
        fertilizer_dosages=[{"fertilizer_key": "f1", "ml_per_liter": 1.0}],
    )


FEED = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _feeding("feed"))
FEED_AND_WATER = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _feeding("feed"), _channel("water", DAILY))
FEED_THE_RUN = _entry(PhaseName.VEGETATIVE, 1, (1, 4), npk_ratio=(3.0, 1.0, 2.0))
ONE_RESTS = RunRest(unfed={"plant": "R-1"})
ALL_REST = RunRest(unfed={"plant": "R-1"}, nobody_to_feed=True)


def _left_out(world: _World) -> dict[str | None, set[str]]:
    calls = world.deps.get_watering_repo.return_value.get_last_watering_date_for_run.call_args_list
    return {call.kwargs["channel_id"]: set(call.kwargs["leaving_out"]) for call in calls}


@pytest.mark.parametrize(("entry", "channel"), [(FEED, "feed"), (FEED_THE_RUN, "")], ids=["channel", "whole run"])
def test_a_feeding_task_leaves_a_resting_plant_to_its_watering_reminder(
    world: _World, entry: NutrientPlanPhaseEntry, channel: str
) -> None:
    world.stands("vegetative", entries=[entry]).rests(ONE_RESTS)

    assert world.new_tasks() == [channel]
    assert world.tasks[-1].instruction.endswith(" [Plain water only, no fertilizer: R-1]")
    assert _left_out(world) == {channel or None: {"plant"}}
    assert world.care_reminder_runs()


def test_a_task_of_plain_water_serves_a_resting_plant(world: _World) -> None:
    world.stands("vegetative", entries=[GROW]).rests(ONE_RESTS)

    assert world.new_tasks() == ["grow"]
    assert "R-1" not in world.tasks[-1].instruction
    assert _left_out(world) == {"grow": set()}
    assert not world.care_reminder_runs()


def test_beside_a_feeding_channel_the_water_channel_serves_the_resting_plant(world: _World) -> None:
    world.stands("vegetative", entries=[FEED_AND_WATER]).rests(ONE_RESTS)

    assert world.new_tasks() == ["feed", "water"]
    assert ["R-1" in task.instruction for task in world.tasks] == [True, False]
    assert _left_out(world) == {"feed": {"plant"}, "water": set()}


@pytest.mark.parametrize("rest", ["ONE_RESTS", "ALL_REST"])
def test_a_rare_flush_does_not_replace_the_watering_reminder_of_an_unfed_plant(world: _World, rest: str) -> None:
    """The plan counts on the feed for the days between; without it the plant would get water every 14 days only."""
    flush = _channel("flush", {"schedule_mode": "interval", "interval_days": 14})
    entry = _entry(PhaseName.VEGETATIVE, 1, (1, 4), _feeding("feed"), flush)

    world.stands("vegetative", entries=[entry]).rests({"ONE_RESTS": ONE_RESTS, "ALL_REST": ALL_REST}[rest])

    assert world.care_reminder_runs()


@pytest.mark.parametrize("entry", [FEED, FEED_THE_RUN], ids=["channel", "whole run"])
def test_a_run_nobody_may_feed_gets_no_feeding_task(world: _World, entry: NutrientPlanPhaseEntry) -> None:
    world.stands("vegetative", entries=[entry]).rests(ALL_REST).has_open_task(3, "feed").has_open_task(3)

    assert world.new_tasks() == []
    assert world.care_reminder_runs()
    assert _statuses(world) == [TaskStatus.SKIPPED, TaskStatus.SKIPPED]


def test_a_run_nobody_may_feed_keeps_its_plain_water(world: _World) -> None:
    world.stands("vegetative", entries=[FEED_AND_WATER]).rests(ALL_REST).has_open_task(3, "water")

    assert world.new_tasks() == []
    assert _statuses(world) == [TaskStatus.PENDING]


# ── A plan or a rest that cannot be read ───────────────────────────────


def _unreadable_plan(world: _World) -> None:
    world.deps.get_nutrient_plan_repo.return_value.get_phase_entries.side_effect = RuntimeError("unreadable")


def test_an_unreadable_plan_waters_no_plant_at_dry_rest(world: _World) -> None:
    _unreadable_plan(world)

    assert world.rests(ALL_DRY).new_tasks() == []
    assert world.care_reminder_runs()

    assert world.rests(RunRest({"plant": "D-1"})).new_tasks() == [""]
    assert world.tasks[-1].instruction.endswith(" [Do not water, at dry rest: D-1]")
    assert world.care_reminder_runs()


def test_an_unreadable_plan_counts_as_feeding(world: _World) -> None:
    _unreadable_plan(world)

    assert world.rests(ALL_REST).new_tasks() == []
    assert world.rests(ONE_RESTS).new_tasks() == [""]
    assert world.care_reminder_runs()


def test_with_unreadable_phases_the_care_reminders_take_over(world: _World) -> None:
    """The plan cannot know who rests; the reminder of each plant does. The names in an open task stay."""
    text = "Scheduled drench [Do not water, at dry rest: D-1]"
    world.stands("vegetative", entries=[GROW]).has_open_task(3, "grow", instruction=text)
    runs = world.deps.get_planting_run_service.return_value
    runs.get_plan_standing.side_effect = RuntimeError("unreadable")

    assert world.new_tasks() == []
    assert world.care_reminder_runs()
    assert (world.tasks[0].status, world.tasks[0].instruction) == (TaskStatus.PENDING, text)
