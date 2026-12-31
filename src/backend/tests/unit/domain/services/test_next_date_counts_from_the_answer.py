"""The next date counts from the day of the answer; a calendar rule stays on its day (F-7 acceptance-3, #1061).

Due on Monday, done on Wednesday, every six days: the next one is Tuesday, for a care reminder and for a task alike.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from app.common.enums import ReminderType
from app.domain.models.care_reminder import CareProfile
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import build_care_reminder_task
from app.domain.services.task_service import TaskService
from tests.unit.domain.services.test_care_dashboard_for_widgets import TENANT, _World

MONDAY = datetime(2026, 6, 8, tzinfo=UTC)
WEDNESDAY = datetime(2026, 6, 10, 17, 45, tzinfo=UTC)
TUESDAY = date(2026, 6, 16)


def _world(due: datetime, kind: ReminderType) -> _World:
    task = build_care_reminder_task(
        plant_key="aloe", plant_label="Aloe", tenant_key=TENANT, reminder_type=kind, due_date=due
    ).model_copy(update={"key": "open"})
    world = _World(task)
    world.care.get_profile_by_plant_key.side_effect = lambda key: CareProfile(
        _key=f"cp-{key}",
        plant_key=key,
        watering_interval_days=6,
        winter_watering_multiplier=1.0,
        pest_check_interval_days=6,
        adaptive_learning_enabled=False,
        auto_create_watering_task=True,
    )
    return world


def _next_task(rule: str, due: datetime, done: datetime) -> datetime | None:
    service = TaskService(MagicMock(), MagicMock(), MagicMock())
    with freeze_time(done):
        following = service.next_occurrence_of(
            Task(_key="t1", tenant_key=TENANT, name="Check", category="maintenance", recurrence_rule=rule, due_date=due)
        )
    return following.due_date if following else None


def test_a_watering_done_late() -> None:
    world = _world(MONDAY, ReminderType.WATERING)
    with freeze_time(WEDNESDAY):
        world.service.confirm_reminder("aloe", ReminderType.WATERING, tenant_key=TENANT, user_key="u")
        [following] = world.tasks.open_care_tasks(ReminderType.WATERING)
    # A care reminder is anchored on the day of the answer, so it carries midnight.
    assert following.due_date == datetime(2026, 6, 16, tzinfo=UTC)


def test_another_reminder_done_late() -> None:
    world = _world(MONDAY, ReminderType.PEST_CHECK)
    with freeze_time(WEDNESDAY):
        world.service.confirm_reminder("aloe", ReminderType.PEST_CHECK, tenant_key=TENANT, user_key="u")
        profile = world.care.get_profile_by_plant_key("aloe")
        due = world.service._engine.calculate_due_date(
            profile, ReminderType.PEST_CHECK, world.last("aloe", ReminderType.PEST_CHECK)
        )
    assert due == TUESDAY


def test_a_task_done_late_is_anchored_on_the_moment() -> None:
    assert _next_task("FREQ=DAILY;INTERVAL=6", MONDAY, WEDNESDAY) == datetime(2026, 6, 16, 17, 45, tzinfo=UTC)


def test_a_yearly_rule_done_late_stays_on_its_day() -> None:
    following = _next_task("FREQ=YEARLY;BYMONTH=6;BYMONTHDAY=8", MONDAY, WEDNESDAY)
    assert following is not None and following.date() == date(2027, 6, 8)


def test_a_weekday_rule_done_late_stays_on_its_weekday() -> None:
    following = _next_task("FREQ=WEEKLY;BYDAY=MO", MONDAY, WEDNESDAY)
    assert following is not None and following.date() == date(2026, 6, 15)


@pytest.mark.parametrize("due_in", [-3, 0, 2])
@pytest.mark.parametrize("asked", [1, 7])
@pytest.mark.parametrize("today", [date(2026, 12, 30), date(2028, 2, 28), date(2026, 3, 28)])
def test_later_reaches_the_reminder_and_its_task_on_the_same_day(today: date, asked: int, due_in: int) -> None:
    now = datetime(today.year, today.month, today.day, 9, tzinfo=UTC)
    midnight = now.replace(hour=0)
    world = _world(midnight + timedelta(days=due_in), ReminderType.WATERING)
    expected = today + timedelta(days=max(0, due_in) + asked)
    with freeze_time(now):
        answer = world.service.snooze_reminder("aloe", ReminderType.WATERING, asked, tenant_key=TENANT)
        profile = world.care.get_profile_by_plant_key("aloe")
        [task] = world.tasks.open_care_tasks(ReminderType.WATERING)
        assert world.service._engine.calculate_due_date(profile, ReminderType.WATERING, answer) == expected
    assert task.due_date is not None and task.due_date.date() == expected
