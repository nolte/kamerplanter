"""Every path with a cadence takes its date from the ``RecurrenceEngine`` (F-7 acceptance-1, #1061).

The gate counts date arithmetic outside the engine, and a written reason lowers that count as well as a conversion does.
So the engine is moved a hundred days off here, and each path has to follow it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from app.common.enums import ConfirmAction, MaintenancePriority, MaintenanceType, ReminderType, ScheduleMode
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.inspection_scheduler import InspectionScheduler
from app.domain.engines.recurrence_engine import RecurrenceEngine
from app.domain.engines.succession_plan_engine import SuccessionPlanEngine
from app.domain.engines.tank_engine import TankEngine
from app.domain.engines.watering_forecast_engine import WateringForecastEngine
from app.domain.engines.watering_schedule_engine import WateringScheduleEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.nutrient_plan import WateringSchedule
from app.domain.models.succession_plan import SuccessionPlan
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import build_care_reminder_task
from app.domain.services.task_service import TaskService
from tests.unit.domain.services.test_care_dashboard_for_widgets import TENANT, _World

OFF = timedelta(days=100)
DAY = date(2026, 6, 10)
NOW = datetime(2026, 6, 10, 9, tzinfo=UTC)


@pytest.fixture(autouse=True)
def an_engine_a_hundred_days_off(monkeypatch: pytest.MonkeyPatch) -> None:
    after, following, dates = (
        RecurrenceEngine.after_interval,
        RecurrenceEngine.next_occurrence,
        RecurrenceEngine.occurrences,
    )
    # The engine's own steps go through each other; only the outermost call is moved, or it would count twice.
    inside = [False]

    def after_interval(start: date, days: float) -> date:
        if inside[0]:
            return after(start, days)
        inside[0] = True
        try:
            return after(start, days) + OFF
        finally:
            inside[0] = False

    def next_occurrence(rule: str | None, start: datetime) -> datetime | None:
        moment = following(rule, start)
        return moment if moment is None or inside[0] else moment + OFF

    monkeypatch.setattr(RecurrenceEngine, "after_interval", staticmethod(after_interval))
    monkeypatch.setattr(RecurrenceEngine, "next_occurrence", staticmethod(next_occurrence))
    monkeypatch.setattr(
        RecurrenceEngine,
        "occurrences",
        staticmethod(lambda rule, start, *, before: [day + OFF for day in dates(rule, start, before=before)]),
    )


def _profile() -> CareProfile:
    return CareProfile(
        _key="cp",
        plant_key="aloe",
        watering_interval_days=6,
        winter_watering_multiplier=1.0,
        pest_check_interval_days=6,
    )


@pytest.mark.parametrize("kind", [ReminderType.PEST_CHECK, ReminderType.WINTER_PROTECTION, ReminderType.WATERING])
@pytest.mark.parametrize("snoozed", [False, True])
def test_a_care_reminder(kind: ReminderType, snoozed: bool) -> None:
    answer = CareConfirmation(
        plant_key="aloe",
        care_profile_key="cp",
        reminder_type=kind,
        action=ConfirmAction.SNOOZED if snoozed else ConfirmAction.CONFIRMED,
        confirmed_at=NOW,
        snooze_days=3 if snoozed else None,
    )
    days = 3 if snoozed else 365 if kind is ReminderType.WINTER_PROTECTION else 6
    assert CareReminderEngine().calculate_due_date(_profile(), kind, answer) == DAY + timedelta(days=days) + OFF


def test_the_task_of_a_snoozed_reminder() -> None:
    world = _World(
        build_care_reminder_task(
            plant_key="aloe",
            plant_label="Aloe",
            tenant_key=TENANT,
            reminder_type=ReminderType.WATERING,
            due_date=NOW.replace(hour=0),
        ).model_copy(update={"key": "open"})
    )
    world.care.get_profile_by_plant_key.side_effect = lambda key: _profile()
    with freeze_time(NOW):
        world.service.snooze_reminder("aloe", ReminderType.WATERING, 2, tenant_key=TENANT)
    [task] = world.tasks.open_care_tasks(ReminderType.WATERING)
    assert task.due_date is not None and task.due_date.date() == DAY + timedelta(days=2) + OFF


def test_a_recurring_task() -> None:
    done = Task(_key="t", tenant_key=TENANT, name="Check", category="maintenance", recurrence_rule="FREQ=DAILY")
    with freeze_time(NOW):
        following = TaskService(MagicMock(), MagicMock(), MagicMock()).next_occurrence_of(done)
    assert following is not None and following.due_date == NOW + timedelta(days=1) + OFF


def test_an_inspection() -> None:
    assert InspectionScheduler().next_inspection_date(NOW, "vegetative", "none") == NOW + timedelta(days=7) + OFF


def test_a_tank_maintenance() -> None:
    schedule = SimpleNamespace(
        key="s",
        interval_days=7,
        reminder_days_before=1,
        maintenance_type=MaintenanceType.CLEANING,
        priority=MaintenancePriority.LOW,
    )
    log = SimpleNamespace(performed_at=NOW)
    result = TankEngine().calculate_next_maintenance(schedule, log, NOW)  # type: ignore[arg-type]
    assert result["next_due"] == (NOW + timedelta(days=7) + OFF).isoformat()


def test_a_succession_batch() -> None:
    plan = SuccessionPlan(
        _key="sp",
        tenant_key=TENANT,
        name="Lettuce",
        species_key="s",
        interval_days=21,
        start_date=DAY,
        end_date=DAY + timedelta(days=42),
        plants_per_batch=1,
        location_key="l",
    )
    run = SuccessionPlanEngine().generate_batch_run(plan, 2)
    assert run.planned_start_date == DAY + timedelta(days=21) + OFF


@pytest.mark.parametrize(
    "schedule",
    [
        WateringSchedule(schedule_mode=ScheduleMode.INTERVAL, interval_days=7),
        WateringSchedule(schedule_mode=ScheduleMode.WEEKDAYS, weekday_schedule=[DAY.weekday()]),
    ],
)
def test_a_watering_plan(schedule: WateringSchedule) -> None:
    assert WateringScheduleEngine().get_next_watering_dates(schedule, DAY, 7) == [DAY + OFF]


def test_the_watering_forecast() -> None:
    first = DAY + timedelta(days=6) + OFF
    assert WateringForecastEngine().generate_forecast(_profile(), DAY, DAY, first) == [first]
