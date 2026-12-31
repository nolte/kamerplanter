"""No recurring date changes by going through the one ``RecurrenceEngine`` (ADR-008 boundary 1, F-7, #1061).

"Nobody sees a different date" is the operator's sentence. Each ``_was_*`` function below is the arithmetic a path used
on its own before F-7, copied and kept as the reference; every test compares it with what the path answers. They ran
green against the unconverted code first, so a difference is a changed date and never a test to adapt.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone
from itertools import product
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from dateutil.rrule import rrulestr
from freezegun import freeze_time

from app.common.enums import (
    ConfirmAction,
    MaintenancePriority,
    MaintenanceType,
    ReminderType,
    ScheduleMode,
)
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.inspection_scheduler import PHASE_MULTIPLIERS, PRESSURE_MULTIPLIERS, InspectionScheduler
from app.domain.engines.recurrence_engine import RecurrenceEngine
from app.domain.engines.succession_plan_engine import SuccessionPlanEngine
from app.domain.engines.tank_engine import TankEngine
from app.domain.engines.watering_forecast_engine import PhaseInterval, WateringForecastEngine
from app.domain.engines.watering_schedule_engine import WateringScheduleEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile
from app.domain.models.nutrient_plan import WateringSchedule
from app.domain.models.succession_plan import SuccessionPlan
from app.domain.models.tank import MaintenanceLog, MaintenanceSchedule

BERLIN = ZoneInfo("Europe/Berlin")

#: Month ends, leap days of a leap, a common and a century year, both DST changes of Berlin, the turn of the year.
DAYS = (
    date(2026, 1, 31),
    date(2026, 2, 28),
    date(2026, 3, 28),
    date(2026, 3, 29),
    date(2026, 4, 30),
    date(2026, 10, 24),
    date(2026, 10, 25),
    date(2026, 12, 31),
    date(2027, 1, 1),
    date(2028, 2, 28),
    date(2028, 2, 29),
    date(2028, 3, 1),
    date(2100, 2, 28),
)
INTERVALS = (1, 2, 3, 6, 7, 10, 14, 28, 29, 30, 31, 38, 90, 180, 364, 365, 366)


def _instants(day: date) -> Iterator[datetime]:
    """Instants of *day* a stored timestamp may hold: microseconds, a naive one, other offsets, the repeated hour."""
    yield datetime(day.year, day.month, day.day, tzinfo=UTC)
    yield datetime(day.year, day.month, day.day, 23, 59, 59, 999_999, tzinfo=UTC)
    yield datetime(day.year, day.month, day.day, 12, 34, 56, 789_012)
    yield datetime(day.year, day.month, day.day, 1, 2, 3, 4, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    yield datetime(day.year, day.month, day.day, 2, 30, 0, 5, tzinfo=BERLIN)
    yield datetime(day.year, day.month, day.day, 2, 30, 0, 5, tzinfo=BERLIN, fold=1)


# ── Care reminders ───────────────────────────────────────────────────────────


def _profile(**changes: object) -> CareProfile:
    values: dict[str, object] = {
        "plant_key": "p1",
        "watering_interval_days": 6,
        "winter_watering_multiplier": 1.5,
        "fertilizing_interval_days": 14,
        "dormancy_check_interval_days": 30,
        "created_at": datetime(2026, 1, 31, 22, 0, tzinfo=UTC),
    }
    return CareProfile.model_validate(values | changes)


def _answer(at: datetime, action: ConfirmAction = ConfirmAction.CONFIRMED, days: int | None = None) -> CareConfirmation:
    return CareConfirmation(
        plant_key="p1",
        care_profile_key="cp1",
        reminder_type=ReminderType.WATERING,
        action=action,
        confirmed_at=at,
        snooze_days=days,
    )


def _was_care_due(
    engine: CareReminderEngine, profile: CareProfile, kind: ReminderType, last: CareConfirmation | None
) -> date | None:
    interval = engine._get_interval_days(profile, kind)
    if interval is None:
        return None
    if last is not None:
        base = last.confirmed_at.date()
        if last.action == ConfirmAction.SNOOZED and last.snooze_days:
            return base + timedelta(days=last.snooze_days)
        return base + timedelta(days=interval)
    return profile.created_at.date() if profile.created_at else datetime.now(UTC).date()


class TestCareReminders:
    engine = CareReminderEngine()

    @pytest.mark.parametrize("today", ["2026-01-15T12:00:00Z", "2026-07-15T12:00:00Z"])
    @pytest.mark.parametrize("kind", list(ReminderType))
    def test_every_kind_after_every_answer(self, kind: ReminderType, today: str) -> None:
        profiles = (_profile(), _profile(dormancy_care_mode=True, dormancy_watering="none"))
        with freeze_time(today):
            for day, profile in product(DAYS, profiles):
                for at in _instants(day):
                    answers = [_answer(at), _answer(at, ConfirmAction.SKIPPED), _answer(at, ConfirmAction.SNOOZED)]
                    answers += [_answer(at, ConfirmAction.SNOOZED, days) for days in (0, 1, 2, 7, 45)]
                    for last in answers:
                        assert self.engine.calculate_due_date(profile, kind, last) == _was_care_due(
                            self.engine, profile, kind, last
                        )

    def test_a_paused_watering_has_no_date(self) -> None:
        profile = _profile(dormancy_care_mode=True, dormancy_watering="none")
        assert self.engine.calculate_due_date(profile, ReminderType.WATERING, _answer(datetime.now(UTC))) is None

    @pytest.mark.parametrize("created_at", [datetime(2026, 2, 28, 23, 30, tzinfo=UTC), None])
    def test_the_first_reminder_has_no_answer_to_count_from(self, created_at: datetime | None) -> None:
        profile = _profile(created_at=created_at)
        with freeze_time("2026-07-15T12:00:00Z"):
            due = self.engine.calculate_due_date(profile, ReminderType.WATERING, None)
        assert due == (date(2026, 2, 28) if created_at else date(2026, 7, 15))

    @pytest.mark.parametrize("interval", [0, -3])
    def test_a_stored_interval_that_is_no_cadence(self, interval: int) -> None:
        """``dormancy_check_interval_days`` carries no bound in the model, so an old document may hold one."""
        profile = _profile(dormancy_care_mode=True, dormancy_check_interval_days=interval)
        last = _answer(datetime(2026, 3, 1, 8, tzinfo=UTC))
        due = self.engine.calculate_due_date(profile, ReminderType.DORMANCY_HEALTH_CHECK, last)
        assert due == date(2026, 3, 1) + timedelta(days=interval)


# ── Inspections ──────────────────────────────────────────────────────────────


class TestInspections:
    def test_every_phase_and_pressure_to_the_microsecond(self) -> None:
        """The scaled interval is a fraction of days (1.848 for a seedling under high pressure)."""
        scheduler = InspectionScheduler()
        phases, pressures = (*PHASE_MULTIPLIERS, "unknown"), (*PRESSURE_MULTIPLIERS, "unknown")
        for day, phase, pressure in product(DAYS, phases, pressures):
            days = max(1, 7 * PHASE_MULTIPLIERS.get(phase, 1.0) * PRESSURE_MULTIPLIERS.get(pressure, 1.0))
            for last in _instants(day):
                aware = last.replace(tzinfo=UTC) if last.tzinfo is None else last.astimezone(UTC)
                assert scheduler.next_inspection_date(last, phase, pressure) == aware + timedelta(days=days)


# ── Tanks ────────────────────────────────────────────────────────────────────


class TestTankMaintenance:
    @pytest.mark.parametrize("interval", INTERVALS)
    def test_the_next_step(self, interval: int) -> None:
        schedule = MaintenanceSchedule(
            _key="s1",
            tank_key="t1",
            maintenance_type=MaintenanceType.CLEANING,
            interval_days=interval,
            reminder_days_before=0,
            priority=MaintenancePriority.LOW,
        )
        for last in (instant for day in DAYS for instant in _instants(day)):
            log = MaintenanceLog(tank_key="t1", maintenance_type=MaintenanceType.CLEANING, performed_at=last)
            now = datetime(2026, 7, 1, tzinfo=UTC if log.performed_at.tzinfo else None)
            due = log.performed_at + timedelta(days=interval)
            result = TankEngine().calculate_next_maintenance(schedule, log, now)
            assert result["next_due"] == due.isoformat()
            assert result["days_until"] == round((due - now).total_seconds() / 86400, 1)


# ── Succession sowing ────────────────────────────────────────────────────────


class TestSuccession:
    @pytest.mark.parametrize("start", DAYS)
    def test_every_batch(self, start: date) -> None:
        for interval in (days for days in INTERVALS if days <= 365):
            plan = SuccessionPlan(
                _key="sp",
                tenant_key="t",
                name="Lettuce",
                species_key="s",
                interval_days=interval,
                start_date=start,
                end_date=start + timedelta(days=min(interval * 20, 1000)),
                plants_per_batch=1,
                location_key="l",
                batch_duration_days=30,
            )
            runs = SuccessionPlanEngine().generate_batch_runs(plan)
            expected = [start + timedelta(days=n * interval) for n in range(len(runs))]
            assert [run.planned_start_date for run in runs] == expected
            assert [run.planned_from for run in runs] == expected
            assert [run.planned_until for run in runs] == [day + timedelta(days=29) for day in expected]


# ── Watering plans ───────────────────────────────────────────────────────────


def _was_plan_dates(schedule: WateringSchedule, start: date, days_ahead: int, last: date | None) -> list[date]:
    if schedule.schedule_mode == ScheduleMode.WEEKDAYS:
        days = (start + timedelta(days=offset) for offset in range(days_ahead))
        return [day for day in days if day.weekday() in schedule.weekday_schedule]
    interval = schedule.interval_days
    assert interval is not None
    if last is None:
        following = start
    else:
        since = (start - last).days
        remaining = interval - (since % interval)
        following = start if remaining == interval and since > 0 else start + timedelta(days=remaining)
    dates = []
    while following < start + timedelta(days=days_ahead):
        dates.append(following)
        following += timedelta(days=interval)
    return dates


class TestWateringPlans:
    engine = WateringScheduleEngine()

    @pytest.mark.parametrize("days_ahead", [-1, 0, 1, 14, 60, 400])
    def test_weekdays(self, days_ahead: int) -> None:
        for weekdays in ([0], [6], [2, 4], [5, 0, 5], list(range(7))):
            schedule = WateringSchedule(schedule_mode=ScheduleMode.WEEKDAYS, weekday_schedule=weekdays)
            for start in DAYS:
                assert self.engine.get_next_watering_dates(schedule, start, days_ahead) == _was_plan_dates(
                    schedule, start, days_ahead, None
                )

    @pytest.mark.parametrize("interval", [i for i in INTERVALS if i <= 90])
    def test_intervals_counted_from_every_side_of_the_last_watering(self, interval: int) -> None:
        """Watered long ago, on the grid, today, and (a clock ahead) after today."""
        schedule = WateringSchedule(schedule_mode=ScheduleMode.INTERVAL, interval_days=interval)
        gaps = {*range(-15, 16), *(n * interval for n in (-2, -1, 1, 2, 5)), 400}
        for start, days_ahead in product(DAYS, (-1, 0, 1, 14, 100)):
            for last in (None, *(start - timedelta(days=gap) for gap in gaps)):
                assert self.engine.get_next_watering_dates(schedule, start, days_ahead, last) == _was_plan_dates(
                    schedule, start, days_ahead, last
                )

    def test_a_schedule_without_an_interval_names_no_day(self) -> None:
        schedule = WateringSchedule.model_construct(schedule_mode=ScheduleMode.INTERVAL, interval_days=None)
        assert self.engine.get_next_watering_dates(schedule, date(2026, 1, 1)) == []


class TestTheForecast:
    @pytest.mark.parametrize("hemisphere", ["north", "south"])
    @pytest.mark.parametrize("dormancy", [None, "none", "minimal", "reduced", "normal"])
    def test_a_year_through_seasons_phases_and_winter_care(self, hemisphere: str, dormancy: str | None) -> None:
        engine = WateringForecastEngine()
        for last, days in product(DAYS, (1, 6, 29, 90)):
            profile = _profile(
                watering_interval_days=days, dormancy_care_mode=dormancy is not None, dormancy_watering=dormancy
            )
            end = last + timedelta(days=365)
            until = last + timedelta(days=60)
            phases = [
                PhaseInterval(
                    phase_name="vegetative",
                    start_date=last + timedelta(days=20),
                    end_date=last + timedelta(days=80),
                    interval_days=3,
                )
            ]
            expected, current = [], last
            for _ in range(500):
                step = engine._interval_for_date(
                    profile, current, hemisphere, phases, winter_care=dormancy is not None and current < until
                )
                current = current + timedelta(days=step)
                if current > end:
                    break
                if not (dormancy == "none" and current < until):
                    expected.append(current)
            assert expected == engine.generate_forecast(
                profile, last, last, end, hemisphere, phases, winter_care_until=until
            )


# ── Recurring tasks ──────────────────────────────────────────────────────────


class TestTaskRules:
    @pytest.mark.parametrize(
        "rule",
        [
            "FREQ=DAILY",
            "FREQ=DAILY;INTERVAL=6",
            "FREQ=WEEKLY;INTERVAL=2",
            "FREQ=WEEKLY;BYDAY=MO,WE",
            "FREQ=WEEKLY;BYDAY=MO;BYHOUR=8;BYMINUTE=0",
            "FREQ=MONTHLY",
            "FREQ=MONTHLY;BYMONTHDAY=31",
            "FREQ=MONTHLY;BYMONTHDAY=-1",
            "FREQ=MONTHLY;BYDAY=1SA",
            "FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=28",
        ],
    )
    def test_a_rule_answers_what_it_answered(self, rule: str) -> None:
        for after in (instant for day in DAYS for instant in _instants(day)):
            assert RecurrenceEngine.next_occurrence(rule, after) == rrulestr(rule, dtstart=after).after(after)


class TestTheTankTask:
    """The daily job had its own copy of the tank date, twice in one function."""

    @pytest.mark.parametrize(
        ("days_ago", "created"),
        [(1, False), (3.9, False), (4, True), (6, True), (7, True), (30, True), (None, True)],
    )
    def test_when_it_creates_the_task_and_for_which_day(
        self, monkeypatch: pytest.MonkeyPatch, days_ago: float | None, created: bool
    ) -> None:
        from unittest.mock import MagicMock

        from app.common import dependencies
        from app.tasks import tank_maintenance_tasks, task_notifications

        now = datetime(2026, 3, 29, 4, 5, 6, 789_012, tzinfo=UTC)
        performed = None if days_ago is None else now - timedelta(days=days_ago)
        tanks, tasks, tenants = MagicMock(), MagicMock(), MagicMock()
        tanks.get_active_auto_create_schedules.return_value = [
            SimpleNamespace(
                tank_key="t1",
                maintenance_type=MaintenanceType.CLEANING,
                interval_days=7,
                reminder_days_before=3,
                priority=MaintenancePriority.LOW,
                instructions=None,
            )
        ]
        tanks.get_last_maintenance_by_type.return_value = performed and SimpleNamespace(performed_at=performed)
        tanks.get_by_key.return_value = SimpleNamespace(name="Tank", tenant_key="tenant")
        tasks.find_open_task_by_name.return_value = None
        monkeypatch.setattr(dependencies, "get_tank_repo", lambda: tanks)
        monkeypatch.setattr(dependencies, "get_task_repo", lambda: tasks)
        monkeypatch.setattr(dependencies, "get_tenant_repo", lambda: tenants)
        monkeypatch.setattr("app.tasks.tenant_gate.ActiveTenants", lambda _repo: lambda _key: True)
        monkeypatch.setattr(task_notifications, "announce_task", lambda task: task)

        with freeze_time(now):
            tank_maintenance_tasks.generate_tank_maintenance_tasks()

        dates = [call.args[0].due_date for call in tasks.create_task.call_args_list]
        assert dates == ([performed + timedelta(days=7) if performed else now] if created else [])
