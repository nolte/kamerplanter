"""#3426 — old notifications are deleted, and no reminder is lost, repeated or reopened by it.

The rows run through the **real** propagation service over the stateful fake; which rows go is held to the case table
the AQL statement answers (``tests/integration/test_notification_retention.py``).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from freezegun import freeze_time

from app.common.enums import ReminderType, TaskCategory, TaskStatus
from app.config.settings import NOTIFICATION_MIN_RETENTION_DAYS, SettingsError, load_settings
from app.domain.interfaces.notification_repository import INotificationRepository
from app.domain.models.notification import Notification
from app.domain.models.task import Task
from app.domain.services.notification_propagation_service import DueAnnouncement, NotificationPropagationService
from app.domain.services.notification_retention_service import BATCH_SIZE, MAX_BATCHES, NotificationRetentionService
from app.domain.services.retention_service import RetentionService
from tests.support.notification_retention_cases import (
    CASES,
    NOW,
    PLANTS,
    READ_BEFORE,
    TASKS,
    UNREAD_BEFORE,
    Case,
    document,
)
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo

TENANT = "tenant-A"
USER = "user-a"
PLANT = "plant-1"


def _service(repo: object) -> NotificationRetentionService:
    return NotificationRetentionService(repo, RetentionService())  # type: ignore[arg-type]


def _member(user_key: str, tenant_key: str) -> bool:
    return bool(user_key and tenant_key)


# ── the fake answers what the statement answers ──────────────────────────────


@pytest.mark.parametrize("case", [case for case in CASES if case.loadable], ids=lambda c: c.name)
def test_the_fake_matches_the_case_table(case: Case) -> None:
    repo = FakeNotificationRepo()
    repo.unfinished_tasks = {key for key, status in TASKS.items() if status in ("pending", "in_progress", "dormant")}
    repo.living_plants = {key for key, removed_on in PLANTS.items() if removed_on is None}
    row = Notification(**document(case))
    repo._store[row.key or ""] = row

    assert repo.count_undated() == int(case.undated)
    removed = repo.purge_expired(read_before=READ_BEFORE, unread_before=UNREAD_BEFORE, batch=10)

    assert removed == int(case.deleted), case.why


# ── the sweep ────────────────────────────────────────────────────────────────


def _mock_repo(*removed: int, undated: int = 0) -> MagicMock:
    repo = MagicMock(spec=INotificationRepository)
    repo.purge_expired.side_effect = list(removed)
    repo.count_undated.return_value = undated
    return repo


def test_it_deletes_in_batches_until_a_short_one_with_the_decided_periods() -> None:
    repo = _mock_repo(BATCH_SIZE, 7, undated=2)

    assert _service(repo).purge_notifications(NOW) == {"purged": BATCH_SIZE + 7, "held_undated": 2}
    assert repo.purge_expired.call_count == 2
    assert repo.purge_expired.call_args.kwargs == {
        "read_before": NOW - timedelta(days=90),
        "unread_before": NOW - timedelta(days=180),
        "batch": BATCH_SIZE,
    }


def test_a_run_is_bounded() -> None:
    repo = _mock_repo(*[BATCH_SIZE] * (MAX_BATCHES + 3))

    assert _service(repo).purge_notifications(NOW)["purged"] == BATCH_SIZE * MAX_BATCHES


def test_a_failing_count_does_not_fail_the_deletion() -> None:
    repo = _mock_repo(3)
    repo.count_undated.side_effect = RuntimeError("no count")

    assert _service(repo).purge_notifications(NOW) == {"purged": 3, "held_undated": None}


# ── the interplay with the reminders (#3397) ─────────────────────────────────


def _watered_before_the_winter_pause(repo: FakeNotificationRepo) -> NotificationPropagationService:
    """The plant's watering reminder, confirmed on the last watering before the dormancy regime ``none``."""
    propagation = NotificationPropagationService(repo)  # type: ignore[arg-type]
    with freeze_time("2026-11-05T08:00:00Z"):
        propagation.sync_care_notification(
            tenant_key=TENANT,
            user_key=USER,
            plant_key=PLANT,
            plant_label="Monstera",
            reminder_type=ReminderType.WATERING,
            due_date=datetime(2026, 11, 5, tzinfo=UTC),
            task_key="t-autumn",
        )
        propagation.on_care_confirmed(tenant_key=TENANT, plant_key=PLANT, reminder_type=ReminderType.WATERING)
    return propagation


def _first_watering_in_spring(propagation: NotificationPropagationService) -> DueAnnouncement:
    """As the season change and the daily producer do it: a new task without an acting user, announced when due."""
    due = datetime(2027, 3, 20, tzinfo=UTC)
    with freeze_time("2027-03-13T06:05:00Z"):
        propagation.sync_care_notification(
            tenant_key=TENANT,
            user_key="",
            plant_key=PLANT,
            plant_label="Monstera",
            reminder_type=ReminderType.WATERING,
            due_date=due,
            task_key="t-spring",
            reset_read=True,
        )
    with freeze_time("2027-03-20T06:05:00Z"):
        return propagation.announce_due_care_notification(
            tenant_key=TENANT,
            plant_key=PLANT,
            plant_label="Monstera",
            reminder_type=ReminderType.WATERING,
            due_date=due,
            task_key="t-spring",
            assignee_user_key="",
            is_active_member=_member,
        )


def test_the_first_watering_after_the_winter_pause_still_reaches_its_recipient() -> None:
    repo = FakeNotificationRepo()
    repo.living_plants = {PLANT}
    propagation = _watered_before_the_winter_pause(repo)

    for month in (1, 2, 3):
        _service(repo).purge_notifications(datetime(2027, month, 10, 5, 35, tzinfo=UTC))
    assert repo.unread_for(USER, TENANT) == [], "the deletion reopens nothing"

    assert _first_watering_in_spring(propagation) is DueAnnouncement.WRITTEN
    (row,) = repo.unread_for(USER, TENANT)
    assert row.data["task_key"] == "t-spring"


def test_the_reminder_of_a_removed_plant_goes_and_does_not_come_back() -> None:
    repo = FakeNotificationRepo()
    propagation = _watered_before_the_winter_pause(repo)

    assert _service(repo).purge_notifications(datetime(2027, 2, 3, 5, 35, tzinfo=UTC))["purged"] == 0
    assert _service(repo).purge_notifications(datetime(2027, 2, 4, 5, 35, tzinfo=UTC))["purged"] == 1
    assert _first_watering_in_spring(propagation) is DueAnnouncement.UNCHANGED
    assert repo.all_rows() == []


def _task(status: TaskStatus = TaskStatus.PENDING, **changes: object) -> Task:
    return Task(
        key="t1",
        name="Clean the greenhouse",
        category=TaskCategory.MAINTENANCE,
        tenant_key=TENANT,
        status=status,
        due_date=datetime(2026, 1, 5, tzinfo=UTC),  # announced on its due day, not before (#3473)
        **changes,  # type: ignore[arg-type]
    )


def _task_read_in_january(repo: FakeNotificationRepo) -> NotificationPropagationService:
    propagation = NotificationPropagationService(repo)  # type: ignore[arg-type]
    with freeze_time("2026-01-05T08:00:00Z"):
        propagation.sync_task_due_notification(_task(acting_user_key=USER))
        (row,) = repo.all_rows()
        repo.mark_read(row.key or "", datetime.now(UTC))
    return propagation


def test_editing_an_open_task_does_not_bring_back_a_notification_read_long_ago() -> None:
    repo = FakeNotificationRepo()
    repo.unfinished_tasks = {"t1"}
    propagation = _task_read_in_january(repo)

    assert _service(repo).purge_notifications(datetime(2026, 9, 1, 5, 35, tzinfo=UTC))["purged"] == 0
    propagation.sync_task_due_notification(_task(instruction="with soap", acting_user_key=USER))

    assert len(repo.all_rows()) == 1
    assert repo.unread_for(USER, TENANT) == []


def test_the_notification_of_a_finished_task_goes_and_no_later_event_recreates_it() -> None:
    repo = FakeNotificationRepo()
    propagation = _task_read_in_january(repo)

    assert _service(repo).purge_notifications(datetime(2026, 9, 1, 5, 35, tzinfo=UTC))["purged"] == 1
    done = _task(TaskStatus.COMPLETED)
    propagation.on_task_completed(done)
    propagation.sync_task_due_notification(done)

    assert repo.all_rows() == []


# ── the periods ──────────────────────────────────────────────────────────────

VARIABLES = ("RETENTION_NOTIFICATION_READ_DAYS", "RETENTION_NOTIFICATION_UNREAD_DAYS")


@pytest.mark.parametrize("variable", VARIABLES)
def test_a_period_shorter_than_the_floor_refuses_to_load(monkeypatch: pytest.MonkeyPatch, variable: str) -> None:
    monkeypatch.setenv(variable, str(NOTIFICATION_MIN_RETENTION_DAYS))
    load_settings()
    monkeypatch.setenv(variable, str(NOTIFICATION_MIN_RETENTION_DAYS - 1))
    with pytest.raises(SettingsError, match=variable):
        load_settings()


@pytest.mark.parametrize("keyword", ["notification_read_days", "notification_unread_days"])
def test_the_service_holds_the_same_floor(keyword: str) -> None:
    with pytest.raises(ValueError, match="R-48"):
        RetentionService(**{keyword: NOTIFICATION_MIN_RETENTION_DAYS - 1})


def test_the_floor_outlasts_every_weather_forecast() -> None:
    """A frost warning is not repeated because its rows still exist; providers forecast up to 16 days."""
    assert NOTIFICATION_MIN_RETENTION_DAYS > 16
