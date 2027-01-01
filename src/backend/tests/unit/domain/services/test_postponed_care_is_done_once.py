"""REQ-022 §4 — care done after "later" or a rain deferral answers the postponed reminder, whichever way it is recorded.

Every way of recording x how the open task was postponed x same or next day: exactly one follow-up, one interval after
the watering, and nothing open that asks for the same water again.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from app.common.enums import ApplicationMethod, ReminderType, TaskStatus
from app.domain.engines.watering_engine import WateringEngine
from app.domain.models.care_reminder import CareProfile
from app.domain.models.notification import Notification
from app.domain.models.task import WateringDeferral
from app.domain.models.watering_log import WateringLog
from app.domain.services.care_reminder_service import build_care_reminder_task
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.watering_care_confirmation import (
    confirm_care_of_watered_plants,
    prepare_care_of_watered_plants,
)
from app.domain.services.watering_log_service import WateringLogService
from tests.support.run_rows import run_row
from tests.unit.domain.services.notification_fakes import EscalationNotificationRepo
from tests.unit.domain.services.test_care_dashboard_for_widgets import TENANT, _World

WATERING, FERTILIZING = ReminderType.WATERING, ReminderType.FERTILIZING
DAY = date(2026, 6, 10)
INTERVAL = 7


def _at(offset: int, hour: int = 9) -> datetime:
    return datetime(DAY.year, DAY.month, DAY.day, hour, tzinfo=UTC) + timedelta(days=offset)


def _world(due: int, *, original: int | None = None, kind: ReminderType = WATERING) -> _World:
    task = build_care_reminder_task(
        plant_key="aloe", plant_label="Aloe", tenant_key=TENANT, reminder_type=kind, due_date=_at(due, 0)
    ).model_copy(update={"key": "open"})
    if original is not None:
        task.watering_deferral = WateringDeferral(original_due_date=_at(original, 0), rain_mm=9.0, rain_day=DAY)
    world = _World(task)
    world.care.get_profile_by_plant_key.side_effect = lambda key: CareProfile(
        _key=f"cp-{key}",
        plant_key=key,
        watering_interval_days=INTERVAL,
        winter_watering_multiplier=1.0,
        adaptive_learning_enabled=False,
        auto_create_watering_task=True,
    )
    return world


# -- how a watering is recorded ------------------------------------------------


def _open_key(world: _World) -> str:
    return next(t.key for t in world.tasks.store if t.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)) or ""


def _care_overview(world: _World, kind: ReminderType) -> None:
    """The care overview of the plant page and the MCP tool."""
    world.service.confirm_reminder("aloe", kind, tenant_key=TENANT, user_key="u")


def _widget(world: _World, kind: ReminderType) -> None:
    seen = world.service._occurrence_of(kind, world.care.last_confirmation_key("aloe", kind))
    world.service.confirm_reminder("aloe", kind, tenant_key=TENANT, user_key="u", occurrence=seen)


def _notification(world: _World, kind: ReminderType) -> None:
    world.service.confirm_announced_reminder(
        "aloe", kind, announced_task_key=_open_key(world), tenant_key=TENANT, user_key="u"
    )


def _completed_task(world: _World, kind: ReminderType) -> None:
    """The task list and the calendar complete the task itself."""
    task = world.tasks.get_task_or_raise(_open_key(world))
    task.status, task.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
    world.tasks.update_task(task.key or "", task)
    world.service.record_care_task_completion(task, tenant_key=TENANT, user_key="u")


def _watering_log(world: _World, _kind: ReminderType) -> None:
    logs = MagicMock()
    logs.create.side_effect = world._log
    service = WateringLogService(
        logs,
        WateringEngine(),
        site_repo=MagicMock(),
        run_repo=MagicMock(),
        task_repo=world.tasks,  # type: ignore[arg-type]
        care_repo=world.care,
        care_service=world.service,
    )
    log = WateringLog(
        logged_at=datetime.now(UTC),
        application_method=ApplicationMethod.DRENCH,
        volume_liters=1.0,
        plant_keys=["aloe"],
    )
    service.create_log(log, tenant_key=TENANT)


def _run_watering(world: _World, _kind: ReminderType) -> None:
    """A confirmed watering of the plant's run; the follow-up is the daily run's (#3450)."""
    now = datetime.now(UTC)
    world.care.get_profiles_by_plant_keys.return_value = {"aloe": world.care.get_profile_by_plant_key("aloe")}
    confirmations = prepare_care_of_watered_plants(
        [run_row("aloe", TENANT)],
        tenant_key=TENANT,
        care_repo=world.care,
        care_service=world.service,
        confirmed_at=now,
        task_key=None,
    )
    with world.service.transition(tenant_key=TENANT) as context:
        confirm_care_of_watered_plants(
            context,
            confirmations,
            ApplicationMethod.DRENCH,
            care_service=world.service,
            answered=[],
            tenant_key=TENANT,
            confirmed_at=now,
        )


Record = Callable[[_World, ReminderType], None]
EVERY_WAY: list[Record] = [_care_overview, _widget, _notification, _completed_task, _watering_log, _run_watering]

# -- what happened to the open task before: (due, originally due before rain moved it, postponed by the user) --
BEFORE = {
    "untouched": (0, None, False),
    "snoozed": (0, None, True),
    "rain-deferred": (1, 0, False),
    "rain-deferred, then snoozed": (0, -2, True),
}


def _open_days(world: _World, kind: ReminderType) -> list[date]:
    return [t.due_date.date() for t in world.tasks.open_care_tasks(kind) if t.due_date is not None]


@pytest.mark.parametrize("later", [0, 1], ids=["same day", "next day"])
@pytest.mark.parametrize("before", BEFORE)
@pytest.mark.parametrize("record", EVERY_WAY, ids=lambda way: way.__name__.strip("_"))
def test_a_watering_leaves_exactly_the_next_one(record: Record, before: str, later: int) -> None:
    due, original, snoozed = BEFORE[before]
    with freeze_time(_at(0)) as clock:
        world = _world(due, original=original)
        if snoozed:
            world.service.snooze_reminder("aloe", WATERING, 1, tenant_key=TENANT)
        clock.move_to(_at(later, 19))

        record(world, WATERING)

        next_day = (_at(later) + timedelta(days=INTERVAL)).date()
        assert _open_days(world, WATERING) == ([] if record is _run_watering else [next_day])
        listed = world.entries(range_days=7)["aloe"]
        assert (listed.urgency, listed.due_date) == ("upcoming", next_day.isoformat())
        assert len(world.tasks.completed_care_tasks(WATERING)) == 1


@pytest.mark.parametrize("later", [0, 1], ids=["same day", "next day"])
@pytest.mark.parametrize("before", ["untouched", "snoozed"])
@pytest.mark.parametrize(
    "record", [_care_overview, _widget, _notification, _completed_task], ids=lambda way: way.__name__.strip("_")
)
def test_other_care_leaves_no_open_task_either(record: Record, before: str, later: int) -> None:
    with freeze_time(_at(0)) as clock:
        world = _world(0, kind=FERTILIZING)
        if before == "snoozed":
            world.service.snooze_reminder("aloe", FERTILIZING, 1, tenant_key=TENANT)
        clock.move_to(_at(later, 19))

        record(world, FERTILIZING)

        assert _open_days(world, FERTILIZING) == []


def test_postponed_twice_it_still_answers_the_first_day() -> None:
    with freeze_time(_at(0)) as clock:
        world = _world(0)
        world.service.snooze_reminder("aloe", WATERING, 1, tenant_key=TENANT)
        clock.move_to(_at(1))
        world.service.snooze_reminder("aloe", WATERING, 3, tenant_key=TENANT)

        _care_overview(world, WATERING)

        assert _open_days(world, WATERING) == [(_at(1) + timedelta(days=INTERVAL)).date()]


def test_a_second_watering_on_the_day_leaves_the_follow_up_alone() -> None:
    """The follow-up was never postponed: it is not due and stays (#768)."""
    with freeze_time(_at(0)):
        world = _world(0)
        world.service.snooze_reminder("aloe", WATERING, 1, tenant_key=TENANT)
        _care_overview(world, WATERING)
        _care_overview(world, WATERING)

        assert _open_days(world, WATERING) == [_at(INTERVAL).date()]


@pytest.mark.parametrize("with_task", [False, True])
def test_postponing_never_moves_a_reminder_to_an_earlier_day(with_task: bool) -> None:
    with freeze_time(_at(0)):
        world = _world(2)
        if not with_task:
            world.tasks.store.clear()
            world.watered("aloe", 0)
            world.confirmations[0].confirmed_at = _at(2 - INTERVAL)

        world.service.snooze_reminder("aloe", WATERING, 1, tenant_key=TENANT)

        # One day after the day it was due, not after today (F-37, operator decision 2026-12-25).
        assert world.entries(range_days=7)["aloe"].due_date == _at(3).date().isoformat()


@pytest.mark.parametrize("original", [None, -2], ids=["due", "rain-deferred"])
def test_a_postponed_reminder_is_silent_until_its_day(original: int | None) -> None:
    """F-37 acceptance-3: not in the overview, not escalated, not touched by the rain balance before the new day."""
    inbox = EscalationNotificationRepo()
    with freeze_time(_at(0)):
        world = _world(-1 if original is None else 1, original=original)
        world.service._notifications = NotificationPropagationService(inbox)  # type: ignore[arg-type]
        inbox.create(
            Notification(
                tenant_key=TENANT,
                user_key="u",
                notification_type="care.watering",
                title="Aloe",
                body="",
                data={"plant_key": "aloe", "task_key": "open", "due_date": _at(-1, 0).isoformat()},
                group_key="care.watering:aloe",
            )
        )
        world.service.snooze_reminder("aloe", WATERING, 2, tenant_key=TENANT)
        (new_day,) = _open_days(world, WATERING)

    assert new_day == (DAY + timedelta(days=2 if original is None else 3))
    offset = (new_day - DAY).days
    for day in range(offset + 1):
        with freeze_time(_at(day)):
            listed = world.entries(range_days=0)
            overdue = inbox.find_overdue_watering(_at(day, 0), 0, tenant_key=TENANT)
            balance = world.tasks.list_deferrable_watering_tasks(tenant_key=TENANT, due_until=_at(day, 23))
        due = day == offset
        assert ("aloe" in listed, bool(balance)) == (due, due), day
        assert overdue == [], day


def test_a_date_the_user_sets_ends_the_postponement() -> None:
    from app.domain.services.task_service import _redate

    with freeze_time(_at(0)):
        world = _world(0)
        world.service.snooze_reminder("aloe", WATERING, 1, tenant_key=TENANT)
        task = world.tasks.store[0]
        previous = task.due_date
        _redate(task, _at(5), previous_due=previous)

        assert task.postponed_from is None
