"""ADR-008 F-8 acceptance-4/-5 and F-37 acceptance-3/-4: a moved care date reaches the open task and its notification.

One table over what moves the date and what the open task looks like. The services, the engine and the propagation are
the real ones; the stores keep what is written. The plant is watered every 7 days in its phase ``growing``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from app.common.enums import ConfirmAction, ReminderType, StressTolerance, TaskStatus, TransitionTrigger
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.notification import WATERING_ESCALATION_TYPE, Notification, NotificationStatus
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.task import Task, WateringDeferral
from app.domain.services.care_reminder_service import CareReminderService, build_care_reminder_task
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.phase_service import PhaseService
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo

TENANT = "tenant"
WATERING = ReminderType.WATERING
#: No winter month, so the winter multiplier stays out of the numbers.
TODAY = date(2026, 6, 15)
GROUP = "care.watering:p1"
#: Phase key -> its name and watering interval.
PHASES = {
    "growing": ("vegetative", 7),
    "longer": ("ripening", 10),
    "shorter": ("flowering", 3),
    "same": ("flushing", 7),
    "dry": ("dry_storage", 30),
}


def _at(day: int, hour: int = 0) -> datetime:
    return datetime(TODAY.year, TODAY.month, TODAY.day, hour, tzinfo=UTC) + timedelta(days=day)


def _open_task(due: int, **fields: object) -> Task:
    task = build_care_reminder_task(
        plant_key="p1", plant_label="Plant", tenant_key=TENANT, reminder_type=WATERING, due_date=_at(due)
    )
    return task.model_copy(update={"key": "open", **fields})


class _World:
    """One plant, waterings five days apart up to ``watered`` days ago, one open task and its notification."""

    def __init__(self, task: Task | None, *, watered: int, snoozed: tuple[int, int] | None = None) -> None:
        self.profile = CareProfile(
            _key="cp",
            plant_key="p1",
            watering_interval_days=7,
            watering_interval_source="template",
            winter_watering_multiplier=1.0,
            adaptive_learning_enabled=True,
            auto_create_watering_task=True,
            created_at=_at(-100),
        )
        self.answers = [self._answer(-watered - 10), self._answer(-watered - 5), self._answer(-watered)]
        if snoozed is not None:
            self.answers.append(self._answer(snoozed[0], ConfirmAction.SNOOZED, snooze_days=snoozed[1]))
        self.tasks = FakeTaskRepo([task] if task else [])
        self.inbox = FakeNotificationRepo()
        if task is not None and task.due_date is not None:
            self._announce(task, task.due_date)
        self.plant = PlantInstance(
            _key="p1",
            tenant_key=TENANT,
            instance_id="P1",
            species_key="sp",
            plant_name="Plant",
            planted_on=date(2026, 1, 1),
            current_phase_key="growing",
        )
        care = MagicMock()
        care.get_profile_by_plant_key.side_effect = lambda _key: self.profile
        care.update_profile.side_effect = self._store
        care.get_last_confirmation.side_effect = lambda _plant, kind: self._last(kind)
        care.get_confirmations_by_plant.side_effect = lambda _plant, kind, limit=50: sorted(
            (a for a in self.answers if a.reminder_type == kind), key=lambda a: a.confirmed_at, reverse=True
        )[:limit]
        care.create_confirmation.side_effect = self._insert
        care.create_confirmation_logged.side_effect = lambda answer, **_k: self._insert(answer)
        plants = MagicMock()
        plants.get_by_key.side_effect = lambda key: self.plant if key == "p1" else None
        plants.get_or_raise.return_value = self.plant
        phases = MagicMock()
        phases.get_phase_by_key.side_effect = lambda key: GrowthPhase(
            _key=key,
            name=PHASES[key][0],
            typical_duration_days=30,
            sequence_order=list(PHASES).index(key),
            stress_tolerance=StressTolerance.MEDIUM,
            watering_interval_days=PHASES[key][1],
        )
        phases.get_lifecycle_by_species.return_value = None
        self.watered_by_plan: set[str] = set()
        self.care = CareReminderService(
            care,
            CareReminderEngine(),
            self.tasks,  # type: ignore[arg-type]
            plant_repo=plants,
            lifecycle_repo=phases,
            species_repo=MagicMock(get_by_key=MagicMock(return_value=None)),
            notification_propagation=NotificationPropagationService(self.inbox),  # type: ignore[arg-type]
            plants_watered_by_a_plan=lambda _tenant: self.watered_by_plan,
        )
        self.phases = PhaseService(phases, plants, phase_change_follower=self.care.follow_phase_change)
        self.phases._resolver = MagicMock()
        self.phases._transition_engine = MagicMock()
        self.phases._transition_engine.execute_transition.side_effect = self._enter

    @staticmethod
    def _answer(day: int, action: ConfirmAction = ConfirmAction.CONFIRMED, **fields: object) -> CareConfirmation:
        return CareConfirmation(
            _key=f"{action}{day}",
            plant_key="p1",
            care_profile_key="cp",
            reminder_type=WATERING,
            action=action,
            confirmed_at=_at(day, 8),
            interval_at_time=7,
            interval_base_days=7,
            **fields,
        )

    def _announce(self, task: Task, due: datetime) -> None:
        data = {"plant_key": "p1", "task_key": task.key, "due_date": due.isoformat(), "reminder_type": "watering"}
        for kind in ("care.watering", WATERING_ESCALATION_TYPE):
            self.inbox.create(
                Notification(
                    tenant_key=TENANT,
                    user_key="u",
                    notification_type=kind,
                    title="Plant",
                    body="",
                    data=data,
                    group_key=GROUP,
                    status=NotificationStatus.DELIVERED,
                )
            )

    def _store(self, _key: str, profile: CareProfile) -> CareProfile:
        self.profile = profile
        return profile

    def _last(self, kind: ReminderType) -> CareConfirmation | None:
        own = [a for a in self.answers if a.reminder_type == kind]
        return max(own, key=lambda a: a.confirmed_at, default=None)

    def _insert(self, answer: CareConfirmation) -> CareConfirmation:
        stored = answer.model_copy(update={"key": f"new{len(self.answers)}"})
        self.answers.append(stored)
        return stored

    def _enter(self, _plant: str, phase_key: str, *_a: object, **_k: object) -> PlantInstance:
        self.plant.current_phase_key = phase_key
        return self.plant

    def enter(self, phase_key: str) -> None:
        self.phases.transition_phase("p1", phase_key, tenant_key=TENANT, trigger=TransitionTrigger.AUTO)

    def open_day(self) -> int | None:
        """Days from today to the one open task."""
        tasks = self.tasks.open_care_tasks(WATERING)
        assert len(tasks) <= 1
        return (tasks[0].due_date.date() - TODAY).days if tasks and tasks[0].due_date else None

    def rows(self, kind: str = "care.watering") -> list[Notification]:
        return [row for row in self.inbox.all_rows() if row.notification_type == kind]

    def told_day(self) -> int | None:
        rows = self.rows()
        assert len(rows) <= 1
        return (datetime.fromisoformat(rows[0].data["due_date"]).date() - TODAY).days if rows else None

    def state(self) -> tuple[object, ...]:
        return (
            [task.model_dump() for task in self.tasks.store],
            [(row.key, row.data, row.read_at, row.actions) for row in self.inbox.all_rows()],
        )


def _deferred() -> WateringDeferral:
    return WateringDeferral(original_due_date=_at(-2), rain_mm=9.0, rain_day=TODAY)


#: What the open task looks like, and the day it is due.
STATES: dict[str, Callable[[], _World]] = {
    "none": lambda: _World(None, watered=5),
    "due": lambda: _World(_open_task(0), watered=7),
    "not due": lambda: _World(_open_task(2), watered=5),
    "rain-deferred": lambda: _World(_open_task(3, watering_deferral=_deferred()), watered=9),
    "postponed": lambda: _World(_open_task(2, postponed_from=_at(-1)), watered=8, snoozed=(-1, 3)),
    "set by hand": lambda: _World(_open_task(4), watered=5),
    "in progress": lambda: _World(_open_task(2, status=TaskStatus.IN_PROGRESS), watered=5),
}


def _enter(phase: str) -> Callable[[_World], None]:
    def change(world: _World) -> None:
        previous = world.plant.current_phase_key
        if previous != phase:
            world.enter(phase)
        else:  # the follower alone, once more: a repeated run after the first one landed
            world.care.follow_phase_change("p1", previous_phase_key="growing", tenant_key=TENANT)

    return change


def _water(world: _World) -> None:
    world.care.confirm_reminder("p1", WATERING, tenant_key=TENANT, user_key="u")


def _snooze(world: _World) -> None:
    world.care.snooze_reminder("p1", WATERING, 2, tenant_key=TENANT)


CHANGES = {
    "phase, longer interval": _enter("longer"),
    "phase, shorter interval": _enter("shorter"),
    "phase, same interval": _enter("same"),
    "learned interval": _water,
    "snooze": _snooze,
}

#: The day of the open task afterwards, in the order of STATES. After a watering that is the next task where the open
#: one was due; a deferred one teaches nothing, so its follow-up keeps the 7 days.
EXPECTED: dict[str, tuple[int | None, ...]] = {
    #                          none  due  not due  rain  postponed  hand  in progress
    "phase, longer interval": (None, 3, 5, 3, 2, 4, 2),
    "phase, shorter interval": (None, 0, 0, 3, 2, 4, 2),
    "phase, same interval": (None, 0, 2, 3, 2, 4, 2),
    "learned interval": (6, 6, 6, 7, 6, 4, 2),
    "snooze": (None, 2, 4, 5, 4, 6, 4),
}
TABLE = [
    pytest.param(change, state, day, id=f"{change} / {state}")
    for change, days in EXPECTED.items()
    for state, day in zip(STATES, days, strict=True)
]


@pytest.mark.parametrize(("change", "state", "day"), TABLE)
@freeze_time(_at(0, 9))
def test_task_and_notification_name_the_same_new_day(change: str, state: str, day: int | None) -> None:
    world = STATES[state]()

    CHANGES[change](world)

    assert world.open_day() == day
    task = next(iter(world.tasks.open_care_tasks(WATERING)), None)
    if task is None or task.key != "open":
        # The next occurrence is announced on its due day (REQ-030 §7); until then the row stays read.
        assert all(row.read_at is not None for row in world.rows())
    else:
        assert world.told_day() == day
        assert world.rows()[0].data["task_key"] == "open"


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("change", CHANGES)
@freeze_time(_at(0, 9))
def test_the_same_change_twice_counts_once(change: str, state: str) -> None:
    world = STATES[state]()
    CHANGES[change](world)
    if change == "learned interval":
        # A second watering is another record; it must still leave the same open task.
        once: object = (world.open_day(), world.profile.watering_interval_learned)
        CHANGES[change](world)
        assert (world.open_day(), world.profile.watering_interval_learned) == once
        return
    before, answers = world.state(), len(world.answers)

    CHANGES[change](world)

    assert world.state() == before
    assert len(world.answers) == answers


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("phase", ["longer", "shorter"])
@freeze_time(_at(0, 9))
def test_a_phase_change_that_is_taken_back_leaves_the_first_day(phase: str, state: str) -> None:
    world = STATES[state]()
    day = world.open_day()

    world.enter(phase)
    world.enter("growing")

    assert world.open_day() == day


@pytest.mark.parametrize("change", ["phase, longer interval", "snooze"])
@freeze_time(_at(0, 9))
def test_a_reminder_moved_ahead_is_not_overdue_any_more(change: str) -> None:
    world = _World(_open_task(-3), watered=10)
    world.profile.watering_interval_days = 7
    CHANGES[change](world)
    if change == "phase, longer interval":
        assert world.open_day() == 0  # 10 days after the last watering
        return

    assert (world.open_day(), world.told_day()) == (2, 2)
    assert all(row.read_at is not None for row in world.rows(WATERING_ESCALATION_TYPE))


@freeze_time(_at(0, 9))
def test_a_longer_interval_settles_the_overdue_messages_and_offers_no_early_confirmation() -> None:
    world = _World(_open_task(-1), watered=8)

    world.enter("longer")

    assert (world.open_day(), world.told_day()) == (2, 2)
    assert all(row.read_at is not None for row in world.rows(WATERING_ESCALATION_TYPE))
    assert world.rows()[0].actions == []


@pytest.mark.parametrize(("due", "offered"), [(0, True), (1, False)])
@freeze_time(_at(0, 9))
def test_a_postponed_reminder_offers_done_from_its_first_day_on(due: int, offered: bool) -> None:
    """``require_due_reminder`` admits a confirmation from ``postponed_from`` on, so the button must agree."""
    world = _World(_open_task(due), watered=7 - due)

    _snooze(world)

    assert bool(world.rows()[0].actions) is offered


@freeze_time(_at(0, 9))
def test_the_users_day_replaces_the_rain_deferral() -> None:
    world = STATES["rain-deferred"]()

    _snooze(world)

    task = world.tasks.store[0]
    assert (task.watering_deferral, task.deferral_restored_on, task.postponed_from) == (None, TODAY, _at(-2))
    # The balance selects what is due or deferred: nothing until the user's day.
    assert world.tasks.list_deferrable_watering_tasks(tenant_key=TENANT, due_until=_at(4, 23)) == []


@freeze_time(_at(0, 9))
def test_another_number_of_days_is_another_request() -> None:
    world = STATES["not due"]()
    world.care.snooze_reminder("p1", WATERING, 1, tenant_key=TENANT)
    assert world.open_day() == 3

    world.care.snooze_reminder("p1", WATERING, 3, tenant_key=TENANT)

    assert world.open_day() == 6


@freeze_time(_at(0, 9))
def test_without_a_notification_none_is_created() -> None:
    for change in ("phase, longer interval", "snooze"):
        world = STATES["not due"]()
        for row in world.inbox.all_rows():
            world.inbox.delete(row.key or "")

        CHANGES[change](world)

        assert world.inbox.all_rows() == []


@pytest.mark.parametrize("tenant", ["", "other"])
@freeze_time(_at(0, 9))
def test_no_tenant_or_a_foreign_one_moves_nothing(tenant: str) -> None:
    world = STATES["not due"]()
    before = world.state()
    world.plant.current_phase_key = "longer"

    world.care.follow_phase_change("p1", previous_phase_key="growing", tenant_key=tenant)

    assert world.state() == before


@pytest.mark.parametrize("who", ["silent phase", "nutrient plan"])
@freeze_time(_at(0, 9))
def test_a_plant_the_reminder_does_not_water_keeps_its_task_for_the_daily_run(who: str) -> None:
    """The daily run closes it (REQ-022 "Ruhephasen", #3450); a new date here would ask for water in between."""
    world = STATES["not due"]()
    world.watered_by_plan = {"p1"} if who == "nutrient plan" else set()
    before = world.state()

    world.enter("dry" if who == "silent phase" else "shorter")

    assert world.state() == before


@pytest.mark.parametrize(
    "fields", [{"recurrence_rule": "FREQ=DAILY;INTERVAL=7"}, {"reopened_at": _at(-1)}, {"deferral_restored_on": TODAY}]
)
@freeze_time(_at(0, 9))
def test_a_task_the_user_decided_about_stays(fields: dict[str, object]) -> None:
    world = _World(_open_task(2, **fields), watered=5)

    world.enter("longer")

    assert world.open_day() == 2


@freeze_time(_at(0, 9))
def test_a_failing_reminder_does_not_undo_the_phase_change() -> None:
    world = STATES["not due"]()
    world.tasks.find_open_care_task = MagicMock(side_effect=ConnectionError("db"))  # type: ignore[method-assign]

    world.enter("longer")

    assert world.plant.current_phase_key == "longer"


@freeze_time(_at(0, 9))
def test_a_rain_deferral_stays_although_its_day_looks_generated() -> None:
    """F-8 acceptance-5: deferred to today, the day an overdue task with a shorter interval would stand on as well."""
    world = _World(_open_task(0, watering_deferral=_deferred()), watered=9)
    before = world.state()

    world.enter("longer")

    assert world.state() == before


@freeze_time(_at(0, 9))
def test_a_postponed_task_stays_although_a_later_watering_was_logged() -> None:
    """Watered before the day it was first due: the task stays open and the last answer is not the postponement."""
    world = _World(_open_task(2, postponed_from=_at(1)), watered=5)
    before = world.state()

    world.enter("longer")

    assert world.state() == before


@pytest.mark.parametrize(("phase", "day"), [("same", 2), ("longer", 9)])
@freeze_time(_at(0, 9))
def test_a_task_that_outlived_an_early_watering_moves_only_with_the_interval(phase: str, day: int) -> None:
    """Watered yesterday without closing the task (#768): the date from the watering before is still a generated one."""
    world = _World(_open_task(2), watered=5)
    world.answers.append(world._answer(-1))

    world.enter(phase)

    assert (world.open_day(), world.told_day()) == (day, day)
