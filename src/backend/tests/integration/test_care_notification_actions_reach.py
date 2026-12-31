"""#3397 / #3398 — a care notification from the daily batch to the stored action, over the real parts.

The real beat (``_dispatch_due_care``) reads the stored care tasks and writes the notification rows; the real
notification and task routers over the services of :mod:`app.common.dependencies` act on them. Only the
authentication is replaced (``get_current_tenant``). What a request leaves behind is read off the collections.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, local
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from arango import ArangoClient
from celery.exceptions import SoftTimeLimitExceeded
from fastapi import FastAPI
from fastapi.testclient import TestClient
from structlog.testing import capture_logs

from app.api.v1.notifications.tenant_router import router as notifications_router
from app.api.v1.tasks.tenant_router import router as tasks_router
from app.common import auth
from app.common import dependencies as deps
from app.common.datetimes import today_utc
from app.common.enums import AdminScope, ReminderType, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.care_reminder_repository import ArangoCareReminderRepository
from app.data_access.arango.notification_repository import ArangoNotificationRepository
from app.data_access.external.ha_notification_channel import HomeAssistantNotificationChannel
from app.domain.engines.notification_channel_registry import NotificationChannelRegistry
from app.domain.models.notification import Notification
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.notification_service import CONFIRM_REPLAY_WINDOW
from app.migrations.versions.v0117_care_task_reminder_type import migration
from app.tasks.care_tasks import type_untyped_care_tasks
from app.tasks.notification_tasks import _dispatch_due_care, escalate_overdue_notifications
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name
from tests.support.ha_entity_grants import grant_service

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("care_notification_actions")
T = "ten_a"
USER = "u1"
BASE = "/api/v1/t/a"
_TOUCHED = (
    col.TENANTS,
    col.USERS,
    col.MEMBERSHIPS,
    col.PLANT_INSTANCES,
    col.CARE_PROFILES,
    col.HAS_CARE_PROFILE,
    col.CARE_CONFIRMATIONS,
    col.WATERING_LOGS,
    col.TASKS,
    col.NOTIFICATIONS,
)


@pytest.fixture(scope="module")
def database():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(db)
    yield db
    system.delete_database(TEST_DATABASE)


def _care_task(key: str, plant: str, name: str, **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": T,
        "name": name,
        "category": "care_reminder",
        "entity_type": "plant_instance",
        "entity_key": plant,
        "assigned_to_user_key": USER,
        "status": "pending",
        "due_date": f"{today_utc().isoformat()}T00:00:00+00:00",
        **fields,
    }


@pytest.fixture
def db(database, monkeypatch: pytest.MonkeyPatch):
    for name in _TOUCHED:
        database.collection(name).truncate()
    database.collection(col.TENANTS).insert(
        {"_key": T, "name": "A", "slug": "a", "tenant_type": "personal", "owner_user_key": USER, "status": "active"}
    )
    database.collection(col.USERS).insert({"_key": USER, "email": "u1@example.com", "display_name": "U"})
    database.collection(col.MEMBERSHIPS).insert(
        {"_key": "m1", "user_key": USER, "tenant_key": T, "role": "lead", "admin_scopes": [], "is_active": True}
    )
    for plant in ("p1", "p2"):
        database.collection(col.PLANT_INSTANCES).insert(
            {
                "_key": plant,
                "tenant_key": T,
                "instance_id": plant.upper(),
                "species_key": "sp1",
                "planted_on": (today_utc() - timedelta(days=30)).isoformat(),
            }
        )
        database.collection(col.CARE_PROFILES).insert(
            {"_key": f"cp_{plant}", "plant_key": plant, "care_style": "custom", "auto_create_watering_task": True}
        )
        database.collection(col.HAS_CARE_PROFILE).insert(
            {"_from": f"{col.PLANT_INSTANCES}/{plant}", "_to": f"{col.CARE_PROFILES}/cp_{plant}"}
        )
    monkeypatch.setattr(deps, "get_db", lambda: database)
    return database


@pytest.fixture
def client(db) -> TestClient:  # noqa: ANN001
    app = FastAPI()
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.include_router(notifications_router, prefix="/api/v1/t/{tenant_slug}")
    app.include_router(tasks_router, prefix="/api/v1/t/{tenant_slug}")
    context = TenantContext(
        tenant_key=T, tenant_slug="a", user_key=USER, role=TenantRole.LEAD, admin_scopes=[AdminScope.MANAGEMENT]
    )
    app.dependency_overrides[auth.get_current_tenant] = lambda: context
    app.dependency_overrides[auth.get_current_user] = lambda: User(_key=USER, email="u1@example.com", display_name="U")
    return TestClient(app)


def _dispatch(db: Any) -> list[dict[str, Any]]:
    assert _dispatch_due_care()["status"] == "complete"
    return sorted(db.collection(col.NOTIFICATIONS).all(), key=lambda row: row["data"]["task_key"])


def _act(client: TestClient, key: str, action_id: str, task_key: str | None = None) -> Any:
    params = {"action_id": action_id} | ({"task_key": task_key} if task_key else {})
    return client.post(f"{BASE}/notifications/{key}/act", params=params)


def _plant_row(key: str = "n1", *, task_key: str | None = "k1", **fields: Any) -> dict[str, Any]:
    """The plant's own row, which announces the next watering once that is due (#769)."""
    return {
        "_key": key,
        "tenant_key": T,
        "user_key": USER,
        "notification_type": "care.watering",
        "title": "Basil",
        "body": "due",
        "group_key": "care.watering:p1",
        "status": "delivered",
        "data": {"plant_key": "p1", "reminder_type": "watering", "task_key": task_key},
        "actions": [{"action_id": "confirm", "title": "Done"}],
        **fields,
    }


def _stamps(db: Any, key: str) -> tuple[Any, Any, Any]:
    stored = db.collection(col.NOTIFICATIONS).get(key)
    return stored.get("read_at"), stored.get("acted_at"), stored.get("acted_action_id")


def _logs(db: Any) -> int:
    return db.collection(col.CARE_CONFIRMATIONS).count()


class TestTheDailyBatch:
    def test_every_row_names_its_task_and_offers_the_action(self, db) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        db.collection(col.TASKS).insert(_care_task("k2", "p2", "Feed the big one", reminder_type="fertilizing"))

        first, renamed = _dispatch(db)

        assert first["data"] == {
            "plant_key": "p1",
            "reminder_type": "watering",
            "task_key": "k1",
            "due_date": f"{today_utc().isoformat()}T00:00:00+00:00",
            "action_url": "/pflege",
        }
        assert [action["action_id"] for action in first["actions"]] == ["confirm"]
        assert (first["notification_type"], first["title"]) == ("care.watering", "Basil")
        # The type is the field's, whatever the task is called.
        assert (renamed["notification_type"], renamed["title"]) == ("care.fertilizing", "Feed the big one")

    def test_a_care_task_of_no_type_is_announced_without_a_confirming_action(self, db) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Strawberry tidy-up"))

        rows = {row["notification_type"]: row for row in _dispatch(db)}

        # The channel delivery, and the task's own inbox entry: the plant has no row for a care of no type (#3473).
        assert rows.keys() == {"care.reminder", "task.due"}
        row = rows["care.reminder"]
        assert (row["data"]["reminder_type"], row["actions"]) == (None, [])


class TestTheActionIsStored:
    @pytest.fixture
    def row(self, db) -> dict[str, Any]:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        return _dispatch(db)[0]

    def test_a_dismissed_and_a_confirmed_row_differ(self, db, client, row) -> None:  # noqa: ANN001
        assert _act(client, row["_key"], "dismiss").json()["acted_action_id"] == "dismiss"
        assert _logs(db) == 0

        assert _act(client, row["_key"], "confirm").json()["acted_action_id"] == "confirm"
        assert _logs(db) == 1

        listed = {n["key"]: n for n in client.get(f"{BASE}/notifications").json()["items"]}
        assert listed[row["_key"]]["acted_action_id"] == "confirm"

    def test_an_unknown_action_is_a_422_and_stamps_nothing(self, db, client, row) -> None:  # noqa: ANN001
        response = _act(client, row["_key"], "snooze")

        assert response.status_code == 422, response.text
        stored = db.collection(col.NOTIFICATIONS).get(row["_key"])
        assert (stored.get("read_at"), stored.get("acted_at"), stored.get("acted_action_id")) == (None, None, None)

    def test_confirming_twice_logs_the_care_once(self, db, client, row) -> None:  # noqa: ANN001
        assert _act(client, row["_key"], "confirm").status_code == 200
        assert _act(client, row["_key"], "confirm").status_code == 200

        assert _logs(db) == 1
        assert db.collection(col.WATERING_LOGS).count() == 1

    def test_a_dismissal_does_not_replace_the_confirmation(self, client, row) -> None:  # noqa: ANN001
        _act(client, row["_key"], "confirm")

        assert _act(client, row["_key"], "dismiss").json()["acted_action_id"] == "confirm"

    def test_a_row_whose_task_was_completed_elsewhere_logs_nothing_more(self, db, client, row) -> None:  # noqa: ANN001
        """The batch row outlives the task: completing it in the queue does not close the row."""
        assert client.post(f"{BASE}/tasks/k1/complete", json={}).status_code == 200
        logged = _logs(db)
        assert logged == 1

        assert _act(client, row["_key"], "confirm").status_code == 200

        assert _logs(db) == logged

    def test_another_tenants_notification_is_a_404(self, db, client, row) -> None:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).update({"_key": row["_key"], "tenant_key": "ten_b"})

        assert _act(client, row["_key"], "dismiss").status_code == 404
        assert db.collection(col.NOTIFICATIONS).get(row["_key"]).get("acted_at") is None


def _unread(client: TestClient) -> list[str]:
    assert client.get(f"{BASE}/notifications/count").json()["unread_count"] == len(
        listed := client.get(f"{BASE}/notifications", params={"unread_only": True}).json()["items"]
    )
    return [row["key"] for row in listed]


def _open_watering(db: Any) -> dict[str, Any]:
    (task,) = [t for t in db.collection(col.TASKS).all() if t["entity_key"] == "p1" and t["status"] == "pending"]
    return task


def _a_week_passes(db: Any) -> None:
    """Move what is stored a week back, so that the next watering is due today."""

    def earlier(moment: str) -> str:
        return (datetime.fromisoformat(moment) - (due - today)).isoformat()

    today = datetime.combine(today_utc(), datetime.min.time(), tzinfo=UTC)
    task = _open_watering(db)
    due = datetime.fromisoformat(task["due_date"])
    assert due > today, "control: the next watering is not due yet"
    db.collection(col.TASKS).update({"_key": task["_key"], "due_date": today.isoformat()})
    for confirmation in db.collection(col.CARE_CONFIRMATIONS).all():
        confirmed_at = earlier(confirmation["confirmed_at"])
        db.collection(col.CARE_CONFIRMATIONS).update({"_key": confirmation["_key"], "confirmed_at": confirmed_at})
    for row in db.collection(col.NOTIFICATIONS).all():
        stamps = {name: earlier(row[name]) for name in ("read_at", "acted_at") if row.get(name)}
        db.collection(col.NOTIFICATIONS).update({"_key": row["_key"], **stamps})


class TestTheNextWateringOnTheSameRow:
    """Confirmed, the notification stays read; the next watering takes it over when it is due (#3397, #769)."""

    @pytest.fixture(autouse=True)
    def due_watering(self, db) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))

    @pytest.mark.parametrize("task_key", ["k1", None], ids=["naming the task", "old client"])
    @pytest.mark.parametrize(
        "earlier",
        [{}, {"acted_at": "2026-01-01T00:00:00+00:00", "acted_action_id": "dismiss"}],
        ids=["open", "dismissed"],
    )
    def test_confirming_leaves_the_row_read_and_done(self, db, client, earlier, task_key) -> None:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).insert(_plant_row(**earlier))
        assert _unread(client) == ["n1"]

        answer = _act(client, "n1", "confirm", task_key)

        assert answer.status_code == 200, answer.text
        body = answer.json()
        assert body["read_at"] and body["acted_at"]
        assert (body["acted_action_id"], body["data"]["task_key"]) == ("confirm", "k1")
        assert _unread(client) == []
        assert _open_watering(db)["_key"] != "k1", "control: the next watering is scheduled"

    @pytest.mark.parametrize("names_task", [True, False], ids=["naming the task", "old client"])
    def test_once_due_it_is_unread_and_can_be_confirmed_once(self, db, client, names_task) -> None:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).insert(_plant_row())
        _act(client, "n1", "confirm", "k1" if names_task else None)
        _dispatch_due_care()
        assert _unread(client) == [], "the morning before the next watering is due changes nothing"

        _a_week_passes(db)
        _dispatch_due_care()

        assert _unread(client) == ["n1"]
        follow_up = _open_watering(db)["_key"]
        stored = db.collection(col.NOTIFICATIONS).get("n1")
        assert _stamps(db, "n1") == (None, None, None)
        assert stored["data"]["task_key"] == follow_up
        assert [action["action_id"] for action in stored["actions"]] == ["confirm"]

        for _ in range(2):
            answer = _act(client, "n1", "confirm", follow_up if names_task else None)
            assert (answer.status_code, answer.json()["acted_action_id"]) == (200, "confirm"), answer.text
        assert _watered(db) == (2, 2)
        assert _unread(client) == []

    def test_a_late_repetition_for_the_last_task_does_not_touch_the_next_one(self, db, client) -> None:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).insert(_plant_row())
        _act(client, "n1", "confirm", "k1")
        _a_week_passes(db)
        _dispatch_due_care()

        assert _act(client, "n1", "confirm", "k1").status_code == 200

        assert _watered(db) == (1, 1)
        assert _unread(client) == ["n1"]

    def test_read_on_its_due_day_it_stays_read(self, db, client) -> None:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).insert(_plant_row())
        _act(client, "n1", "confirm", "k1")
        _a_week_passes(db)
        _dispatch_due_care()
        assert client.post(f"{BASE}/notifications/n1/read").status_code == 200

        _dispatch_due_care()

        assert _unread(client) == []


def _join(db: Any, user: str, *, is_active: bool = True) -> None:
    db.collection(col.USERS).insert({"_key": user, "email": f"{user}@example.com", "display_name": user})
    db.collection(col.MEMBERSHIPS).insert(
        {"_key": f"m_{user}", "user_key": user, "tenant_key": T, "role": "grower", "is_active": is_active}
    )


def _leave(db: Any) -> None:
    """``USER``, to whom the plant's row belongs, leaves the garden."""
    db.collection(col.MEMBERSHIPS).update({"_key": "m1", "is_active": False})


def _confirm_in_the_overview(user: str = USER) -> None:
    deps.get_care_reminder_service().confirm_reminder("p1", ReminderType.WATERING, tenant_key=T, user_key=user)


def _day(offset: int) -> str:
    return f"{(today_utc() + timedelta(days=offset)).isoformat()}T00:00:00+00:00"


def _p1_row(db: Any) -> dict[str, Any]:
    (row,) = [r for r in db.collection(col.NOTIFICATIONS).all() if r["group_key"] == "care.watering:p1"]
    return row


def _closed_long_ago(**fields: Any) -> dict[str, Any]:
    """The plant's row as the confirmation of the finished task ``k0`` left it."""
    stamp = _day(-30)
    return _plant_row(task_key="k0", read_at=stamp, acted_at=stamp, acted_action_id="confirm", **fields)


class TestWhoHearsAboutTheNextWatering:
    """The recipient of the plant's row, in a garden with several members (#3397)."""

    @pytest.fixture(autouse=True)
    def two_members(self, db) -> None:  # noqa: ANN001
        _join(db, "u2")

    def test_the_member_who_did_the_care_gets_the_row_still_read(self, db) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        db.collection(col.NOTIFICATIONS).insert(_plant_row())
        _leave(db)

        _confirm_in_the_overview("u2")

        row = _p1_row(db)
        assert (row["_key"], row["user_key"], row["data"]["task_key"]) == ("n1", "u2", "k1")
        assert row.get("read_at") and row.get("acted_at")

        _a_week_passes(db)
        _dispatch_due_care()
        row = _p1_row(db)
        assert (row["user_key"], row.get("read_at"), row["data"]["task_key"]) == (
            "u2",
            None,
            _open_watering(db)["_key"],
        )

    @pytest.mark.parametrize("has_row", [True, False], ids=["with a row", "without one"])
    def test_a_service_account_that_does_the_care_is_no_recipient(self, db, has_row) -> None:  # noqa: ANN001
        _join(db, "svc")
        db.collection(col.USERS).update({"_key": "svc", "account_type": "service"})
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        if has_row:
            db.collection(col.NOTIFICATIONS).insert(_plant_row())

        _confirm_in_the_overview("svc")

        assert _watered(db) == (1, 1), "the care itself is recorded"
        assert [row["user_key"] for row in db.collection(col.NOTIFICATIONS).all()] == ([USER] if has_row else [])
        if has_row:
            assert _p1_row(db)["read_at"] and _p1_row(db)["acted_at"]

    def test_a_recipient_who_left_is_replaced_by_the_assignee(self, db) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(
            _care_task("k1", "p1", "Basil — watering", reminder_type="watering", assigned_to_user_key="u2")
        )
        db.collection(col.NOTIFICATIONS).insert(_closed_long_ago())
        _leave(db)

        _dispatch_due_care()

        assert (_p1_row(db)["user_key"], _p1_row(db).get("read_at")) == ("u2", None)

    def test_a_row_a_service_account_holds_goes_to_the_human_assignee(self, db) -> None:  # noqa: ANN001
        _join(db, "svc")
        db.collection(col.USERS).update({"_key": "svc", "account_type": "service"})
        db.collection(col.TASKS).insert(
            _care_task("k1", "p1", "Basil — watering", reminder_type="watering", assigned_to_user_key="u2")
        )
        db.collection(col.NOTIFICATIONS).insert({**_closed_long_ago(), "user_key": "svc"})

        _dispatch_due_care()

        assert (_p1_row(db)["user_key"], _p1_row(db).get("read_at")) == ("u2", None)

    def test_a_service_account_as_assignee_does_not_inherit_the_row(self, db) -> None:  # noqa: ANN001
        _join(db, "svc")
        db.collection(col.USERS).update({"_key": "svc", "account_type": "service"})
        db.collection(col.TASKS).insert(
            _care_task("k1", "p1", "Basil — watering", reminder_type="watering", assigned_to_user_key="svc")
        )
        db.collection(col.NOTIFICATIONS).insert(_closed_long_ago())
        before = _p1_row(db)
        _leave(db)

        _dispatch_due_care()

        assert _p1_row(db) == before

    @pytest.mark.parametrize("assignee", [None, "u3"], ids=["unassigned", "assignee left too"])
    def test_with_nobody_left_to_address_the_row_is_not_written_and_that_is_logged(self, db, assignee) -> None:  # noqa: ANN001
        _join(db, "u3", is_active=False)
        db.collection(col.TASKS).insert(
            _care_task("k1", "p1", "Basil — watering", reminder_type="watering", assigned_to_user_key=assignee)
        )
        db.collection(col.NOTIFICATIONS).insert(_closed_long_ago())
        before = _p1_row(db)
        _leave(db)

        with capture_logs() as logs:
            _dispatch_due_care()

        assert _p1_row(db) == before
        (entry,) = [log for log in logs if log["event"] == "care_due_announcements_incomplete"]
        assert (entry["failed"], entry["without_recipient"]) == (0, 1)


class TestAWateringThatIsNotDue:
    """No notification offers it, and confirming it through one is refused (#3397)."""

    def test_confirming_without_a_row_leaves_a_read_one_that_offers_nothing(self, db, client) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))

        _confirm_in_the_overview()

        row = _p1_row(db)
        assert (row["data"]["task_key"], row["actions"]) == (None, [])
        assert _unread(client) == []
        assert _act(client, row["_key"], "confirm").status_code == 200, "a repetition of the confirmation just made"
        assert _watered(db) == (1, 1)

        _a_week_passes(db)
        _dispatch_due_care()
        row = _p1_row(db)
        assert row["data"]["task_key"] == _open_watering(db)["_key"]
        assert [action["action_id"] for action in row["actions"]] == ["confirm"]
        assert _unread(client) == [row["_key"]]

    @pytest.fixture
    def legacy(self, db) -> None:  # noqa: ANN001
        """Written between #3424 and this rule: unread, with the button, naming a watering a week ahead."""
        db.collection(col.TASKS).insert(
            _care_task("k2", "p1", "Basil — watering", reminder_type="watering", due_date=_day(7))
        )
        row = _plant_row(task_key="k2")
        row["data"]["due_date"] = _day(7)
        db.collection(col.NOTIFICATIONS).insert(row)

    @pytest.mark.parametrize("task_key", ["k2", None], ids=["naming the task", "old client"])
    def test_an_older_row_is_refused_before_the_due_day_and_confirmed_once_on_it(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
        legacy,  # noqa: ANN001
        task_key,  # noqa: ANN001
    ) -> None:
        refused = _act(client, "n1", "confirm", task_key)

        assert refused.status_code == 422, refused.text
        assert refused.json()["details"][0]["code"] == "reminder_not_due"
        assert (_watered(db), _stamps(db, "n1")) == ((0, 0), (None, None, None))

        db.collection(col.TASKS).update({"_key": "k2", "due_date": _day(0)})
        _dispatch_due_care()
        for _ in range(2):
            assert _act(client, "n1", "confirm", task_key).status_code == 200
        assert _watered(db) == (1, 1)

    def test_the_refusal_names_the_due_day(self, client, legacy) -> None:  # noqa: ANN001
        (detail,) = _act(client, "n1", "confirm", "k2").json()["details"]
        assert detail["due_date"] == _day(7)[:10]

    def test_a_task_moved_in_the_editor_takes_the_button_along(self, db, client) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        db.collection(col.NOTIFICATIONS).insert(_plant_row())

        def moved_to(day: str) -> tuple[Any, ...]:
            answer = client.put(f"{BASE}/tasks/k1", json={"due_date": day})
            assert answer.status_code == 200, answer.text
            row = _p1_row(db)
            due = datetime.fromisoformat(row["data"]["due_date"])
            return due == datetime.fromisoformat(day), [a["action_id"] for a in row["actions"]], row["title"]

        assert moved_to(_day(7)) == (True, [], "Basil")
        assert _day(7)[:10] in _p1_row(db)["body"]
        assert moved_to(_day(0)) == (True, ["confirm"], "Basil")
        assert _unread(client) == ["n1"], "moving a task is no new occasion and closes nothing"

    def test_moving_a_task_the_row_does_not_name_leaves_the_row_alone(self, db, client) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        db.collection(col.NOTIFICATIONS).insert(_closed_long_ago())
        before = _p1_row(db)

        assert client.put(f"{BASE}/tasks/k1", json={"due_date": _day(5)}).status_code == 200

        assert _p1_row(db) == before

    def test_a_due_date_with_an_offset_is_due_on_its_utc_day_everywhere(self, db, client) -> None:  # noqa: ANN001
        """Midnight of tomorrow at +02:00 is still today in UTC: announced, and then confirmable."""
        tomorrow = (today_utc() + timedelta(days=1)).isoformat()
        db.collection(col.TASKS).insert(
            _care_task("k1", "p1", "Basil — watering", reminder_type="watering", due_date=f"{tomorrow}T00:00:00+02:00")
        )
        db.collection(col.NOTIFICATIONS).insert(_closed_long_ago())
        care = deps.get_care_reminder_service()
        care.announce_due_reminders(
            [deps.get_task_repo().get_task_by_key("k1")], tenant_key=T, is_active_member=lambda *_pair: True
        )
        assert _unread(client) == ["n1"]

        answer = _act(client, "n1", "confirm", "k1")

        assert answer.status_code == 200, answer.text
        assert db.collection(col.TASKS).get("k1")["status"] == "completed"

    def test_a_row_naming_no_task_is_refused_for_the_plants_next_watering(self, db, client, legacy) -> None:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).update({"_key": "n1", "data": {"task_key": None}})

        assert _act(client, "n1", "confirm").status_code == 422
        assert _watered(db) == (0, 0)

    def test_dismissing_it_stays_possible(self, client, legacy) -> None:  # noqa: ANN001
        assert _act(client, "n1", "dismiss", "k2").json()["acted_action_id"] == "dismiss"

    def test_a_watering_confirmed_in_advance_by_an_older_version_is_recorded_once_in_total(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
        legacy,  # noqa: ANN001
    ) -> None:
        stamp = _day(-3)
        db.collection(col.NOTIFICATIONS).update(
            {"_key": "n1", "read_at": stamp, "acted_at": stamp, "acted_action_id": "confirm"}
        )
        db.collection(col.TASKS).update({"_key": "k2", "due_date": _day(0), "assigned_to_user_key": None})

        _dispatch_due_care()

        assert _stamps(db, "n1") == (stamp, stamp, "confirm"), "the evidence of the confirmation stays"
        assert _act(client, "n1", "confirm", "k2").status_code == 200
        assert _watered(db) == (0, 0), "nothing beyond what the older version recorded"


class TestTheMorningAnnouncement:
    """The real beat over stored tasks: which plants' rows it opens, and with what (#3397)."""

    def _due(self, db: Any, plant: str = "p1", **fields: Any) -> None:
        task = {"reminder_type": "watering", "assigned_to_user_key": None, "due_date": _day(0), **fields}
        db.collection(col.TASKS).insert(_care_task(f"k_{plant}", plant, "Basil — watering", **task))
        row = _closed_long_ago(group_key=f"care.watering:{plant}")
        row["_key"], row["data"]["plant_key"] = f"n_{plant}", plant
        db.collection(col.NOTIFICATIONS).insert(row)

    def _escalations(self, db: Any) -> list[dict[str, Any]]:
        return [r for r in db.collection(col.NOTIFICATIONS).all() if r["notification_type"] != "care.watering"]

    def test_an_overdue_task_without_an_assignee_is_announced_and_not_escalated_for_the_past(self, db, client) -> None:  # noqa: ANN001
        self._due(db, due_date=_day(-20))

        assert _dispatch_due_care()["status"] == "empty", "control: the batch itself has nobody to send to"

        assert _unread(client) == ["n_p1"]
        assert _p1_row(db)["data"]["due_date"] == _day(-20)
        assert _p1_row(db)["escalation_level"] == 3
        assert escalate_overdue_notifications()["total_escalated"] == 0
        assert self._escalations(db) == []

    def test_a_moved_task_is_announced_with_its_new_date(self, db, client) -> None:  # noqa: ANN001
        self._due(db)
        data = {"task_key": "k_p1", "due_date": _day(-9)}
        db.collection(col.NOTIFICATIONS).update(
            {"_key": "n_p1", "acted_at": None, "acted_action_id": None, "body": "watering due long ago", "data": data}
        )

        _dispatch_due_care()

        row = _p1_row(db)
        assert (row.get("read_at"), row["data"]["due_date"]) == (None, _day(0))
        assert today_utc().isoformat() in row["body"]
        assert escalate_overdue_notifications()["total_escalated"] == 0

    def test_a_removed_plant_is_not_announced(self, db, client) -> None:  # noqa: ANN001
        self._due(db)
        db.collection(col.PLANT_INSTANCES).update({"_key": "p1", "removed_on": today_utc().isoformat()})

        _dispatch_due_care()

        assert _unread(client) == []

    @pytest.mark.parametrize(
        "change", [{"status": "completed"}, {"due_date": _day(5)}, None], ids=["completed", "moved", "deleted"]
    )
    def test_a_task_changed_since_it_was_listed_is_not_announced(self, db, client, change) -> None:  # noqa: ANN001
        self._due(db)
        listed = deps.get_task_repo().list_open_care_reminders_due(
            tenant_key=T, due_until=datetime.now(UTC) + timedelta(days=1)
        )
        assert len(listed) == 1, "control"
        if change is None:
            db.collection(col.TASKS).delete("k_p1")
        else:
            db.collection(col.TASKS).update({"_key": "k_p1", **change})

        deps.get_care_reminder_service().announce_due_reminders(
            listed, tenant_key=T, is_active_member=lambda *_pair: True
        )

        assert _unread(client) == []

    def test_a_shortened_interval_that_makes_the_watering_overdue_sends_nothing_for_the_past(self, db, client) -> None:  # noqa: ANN001
        db.collection(col.CARE_PROFILES).update(
            {"_key": "cp_p1", "watering_interval_days": 14, "winter_watering_multiplier": 1.0}
        )
        db.collection(col.CARE_CONFIRMATIONS).insert(
            {
                "plant_key": "p1",
                "care_profile_key": "cp_p1",
                "reminder_type": "watering",
                "action": "confirmed",
                "confirmed_at": _day(-8),
            }
        )
        db.collection(col.TASKS).insert(
            _care_task("k1", "p1", "Basil — watering", reminder_type="watering", due_date=_day(6))
        )
        db.collection(col.NOTIFICATIONS).insert(_closed_long_ago())

        deps.get_care_reminder_service().update_profile(
            "p1", {"watering_interval_days": 3}, tenant_key=T, user_key=USER
        )

        row = _p1_row(db)
        assert (row["data"]["task_key"], row["data"]["due_date"][:10]) == ("k1", _day(-5)[:10]), "control: overdue"
        assert (row.get("read_at"), row["escalation_level"]) == (None, 2)
        assert escalate_overdue_notifications()["total_escalated"] == 0

    @pytest.mark.parametrize("end", ["completed", "deleted"])
    def test_a_task_that_ends_while_it_is_announced_leaves_no_open_row(self, db, client, monkeypatch, end) -> None:  # noqa: ANN001
        """It ends after the announcement read it as open, before the row is written."""
        self._due(db)
        write = ArangoNotificationRepository.update

        def end_first(repo: Any, *args: Any) -> Any:
            monkeypatch.setattr(ArangoNotificationRepository, "update", write)
            tasks = deps.get_task_service()
            if end == "completed":
                tasks.complete_task("k_p1", tenant_key=T)
            else:
                tasks.delete_task("k_p1", tenant_key=T)
            return write(repo, *args)

        monkeypatch.setattr(ArangoNotificationRepository, "update", end_first)

        _dispatch_due_care()

        task = db.collection(col.TASKS).get("k_p1")
        assert (task["status"] if task else "deleted") == end, "control: it ended"
        assert _p1_row(db)["data"]["task_key"] == "k_p1", "control: the announcement was written"
        assert _unread(client) == []
        assert _p1_row(db)["acted_at"]

    @pytest.mark.parametrize(("conflicts", "failed"), [(1, 0), (2, 1)])
    def test_an_announcement_lost_to_write_conflicts_is_counted_as_failed(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
        monkeypatch,  # noqa: ANN001
        conflicts,  # noqa: ANN001
        failed,  # noqa: ANN001
    ) -> None:
        self._due(db)
        write = ArangoNotificationRepository.update
        attempts: list[str] = []

        def conflicting(repo: Any, *args: Any) -> Any:
            attempts.append("write")
            if len(attempts) <= conflicts:
                raise WriteConflictError("notifications")
            return write(repo, *args)

        monkeypatch.setattr(ArangoNotificationRepository, "update", conflicting)

        with capture_logs() as logs:
            _dispatch_due_care()

        counted = [log["failed"] for log in logs if log["event"] == "care_due_announcements_incomplete"]
        assert (counted, len(attempts)) == ([failed] if failed else [], 2)
        assert _unread(client) == ([] if failed else ["n_p1"])

    @pytest.fixture
    def one_plant_fails(self, db, monkeypatch):  # noqa: ANN001, ANN201
        self._due(db)
        self._due(db, "p2", assigned_to_user_key=USER)

        def fail_with(error: Exception) -> None:
            stored = ArangoNotificationRepository.list_by_group_key

            def lookup(repo: Any, group_key: str, **kwargs: Any) -> Any:
                if group_key.endswith(":p1"):
                    raise error
                return stored(repo, group_key, **kwargs)

            monkeypatch.setattr(ArangoNotificationRepository, "list_by_group_key", lookup)

        return fail_with

    def test_a_failing_announcement_costs_neither_the_others_nor_the_dispatch(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
        one_plant_fails,  # noqa: ANN001
    ) -> None:
        one_plant_fails(RuntimeError("boom"))

        with capture_logs() as logs:
            result = _dispatch_due_care()

        assert (result["status"], result["tasks_found"]) == ("complete", 1)
        assert "n_p2" in _unread(client) and "n_p1" not in _unread(client)
        assert any(row["group_key"].startswith("care:") for row in db.collection(col.NOTIFICATIONS).all())
        (entry,) = [log for log in logs if log["event"] == "care_due_announcements_incomplete"]
        assert (entry["failed"], entry["without_recipient"]) == (1, 0)

    def test_the_time_limit_ends_the_run(self, one_plant_fails) -> None:  # noqa: ANN001
        one_plant_fails(SoftTimeLimitExceeded())

        with pytest.raises(SoftTimeLimitExceeded):
            _dispatch_due_care()


def _watered(db: Any) -> tuple[int, int]:
    """Confirmations and watering logs — the two records a doubled confirmation doubles."""
    return _logs(db), db.collection(col.WATERING_LOGS).count()


def test_the_row_keeps_the_key_its_channels_announced(db) -> None:  # noqa: ANN001
    """#3466: Home Assistant confirms by the key of the event, which is sent before the row is written."""
    announced = Notification(
        _key="a" * 32, tenant_key=T, user_key=USER, notification_type="care.watering", title="Basil", body="due"
    )

    saved = ArangoNotificationRepository(db).create(announced)

    assert saved.key == "a" * 32
    assert db.collection(col.NOTIFICATIONS).has("a" * 32)


class TestHomeAssistantConfirmsByTheEventsKey:
    """#3466: the only thing Home Assistant knows of a reminder is the event the backend fired."""

    @pytest.fixture
    def events(self, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
        ha = MagicMock(
            fire_event=AsyncMock(),
            create_persistent_notification=AsyncMock(),
            dismiss_persistent_notification=AsyncMock(),
            call_service=AsyncMock(),
        )
        channel = HomeAssistantNotificationChannel(ha, ha_entity_grants=grant_service({T: {"notify.notify"}}))
        monkeypatch.setattr(NotificationChannelRegistry, "_channels", {channel.channel_key: channel})
        fired: list[tuple[str, dict[str, Any]]] = []
        ha.fire_event.side_effect = lambda kind, data: fired.append((kind, data))
        return fired

    def test_a_single_reminder(self, db, client, events) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        _dispatch(db)
        ((kind, event),) = events
        assert kind == "kamerplanter_notification"

        response = _act(client, event["notification_key"], "confirm")

        assert response.status_code == 200, response.text
        assert _watered(db) == (1, 1)

    def test_one_reminder_of_a_summary(self, db, client, events) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        db.collection(col.TASKS).insert(_care_task("k2", "p2", "Fern — watering", reminder_type="watering"))
        _dispatch(db)
        ((kind, event),) = events
        assert kind == "kamerplanter_care_summary"
        (basil,) = [r for r in event["data"]["reminders"] if r["plant_key"] == "p1"]

        response = _act(client, basil["notification_key"], "confirm")

        assert response.status_code == 200, response.text
        assert response.json()["data"]["task_key"] == "k1"
        assert _watered(db) == (1, 1)


class TestARepeatedConfirmation:
    """A client that got no answer sends the same request again; the care was done once (#3397)."""

    @pytest.fixture
    def task(self, db) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))

    @pytest.fixture
    def plant_row(self, db, task) -> str:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).insert(_plant_row())
        return "n1"

    @pytest.fixture
    def daily_row(self, db, task) -> str:  # noqa: ANN001
        return next(row["_key"] for row in _dispatch(db) if row["group_key"].startswith("care:"))

    @pytest.mark.parametrize("task_key", ["k1", None], ids=["naming the task", "old client"])
    def test_on_the_plants_row_it_leaves_the_next_watering_open(self, db, client, plant_row, task_key) -> None:  # noqa: ANN001
        first = _act(client, plant_row, "confirm", task_key)
        again = _act(client, plant_row, "confirm", task_key)

        assert (first.status_code, again.status_code) == (200, 200), again.text
        assert _watered(db) == (1, 1)
        assert (again.json()["data"]["task_key"], again.json()["acted_action_id"]) == ("k1", "confirm")
        assert _open_watering(db)["_key"] != "k1"

    def test_snoozes_after_the_confirmation_do_not_hide_it_from_an_old_client(self, db, client, plant_row) -> None:  # noqa: ANN001
        _act(client, plant_row, "confirm")
        (confirmed,) = db.collection(col.CARE_CONFIRMATIONS).all()
        snooze = {key: value for key, value in confirmed.items() if not key.startswith("_")}
        snooze |= {"action": "snoozed", "confirmed_at": datetime.now(UTC).isoformat()}
        db.collection(col.CARE_CONFIRMATIONS).insert_many([dict(snooze) for _ in range(20)])

        _act(client, plant_row, "confirm")

        assert db.collection(col.WATERING_LOGS).count() == 1

    @pytest.mark.parametrize("task_key", ["k1", None], ids=["naming the task", "old client"])
    def test_on_the_daily_row_it_records_nothing_more(self, db, client, daily_row, task_key) -> None:  # noqa: ANN001
        for _ in range(2):
            assert _act(client, daily_row, "confirm", task_key).json()["acted_action_id"] == "confirm"

        assert _watered(db) == (1, 1)

    def test_naming_the_task_holds_however_late_the_repetition_comes(self, db, client, plant_row) -> None:  # noqa: ANN001
        _act(client, plant_row, "confirm", "k1")
        self._age_the_confirmation(db)

        assert _act(client, plant_row, "confirm", "k1").status_code == 200
        assert _act(client, plant_row, "dismiss", "k1").status_code == 200

        assert _watered(db) == (1, 1)
        assert _stamps(db, plant_row)[2] == "confirm"

    def test_without_the_task_a_late_repetition_records_nothing_before_the_next_watering_is_due(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
        plant_row,  # noqa: ANN001
    ) -> None:
        """Until then the row names the finished task. Afterwards the repetition looks like the next confirmation."""
        _act(client, plant_row, "confirm")
        self._age_the_confirmation(db)

        assert _act(client, plant_row, "confirm").status_code == 200

        assert _watered(db) == (1, 1)

    @staticmethod
    def _age_the_confirmation(db: Any) -> None:
        (stored,) = db.collection(col.CARE_CONFIRMATIONS).all()
        earlier = datetime.now(UTC) - CONFIRM_REPLAY_WINDOW - timedelta(seconds=1)
        db.collection(col.CARE_CONFIRMATIONS).update({"_key": stored["_key"], "confirmed_at": earlier.isoformat()})

    @pytest.mark.parametrize("task_key", ["k1", None], ids=["naming the task", "old clients"])
    @pytest.mark.parametrize("rows", ["plant", "daily", "both"])
    def test_two_calls_at_once_record_the_care_once(self, db, client, daily_row, monkeypatch, rows, task_key) -> None:  # noqa: ANN001
        """Both have read the open row before either claims it — the interleaving a read-then-write loses."""
        db.collection(col.NOTIFICATIONS).insert(_plant_row())
        targets = {"plant": ("n1", "n1"), "daily": (daily_row, daily_row), "both": ("n1", daily_row)}[rows]
        both_have_read = Barrier(2, timeout=20)
        claim = ArangoNotificationRepository.claim_care_confirmation
        waited = local()

        def claim_together(self: Any, *args: Any, **kwargs: Any) -> Any:
            if not getattr(waited, "done", False):  # a retried claim does not wait again
                waited.done = True
                both_have_read.wait()
            return claim(self, *args, **kwargs)

        monkeypatch.setattr(ArangoNotificationRepository, "claim_care_confirmation", claim_together)

        with ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(lambda key: _act(client, key, "confirm", task_key), targets))

        assert [answer.status_code for answer in answers] == [200, 200], [answer.text for answer in answers]
        assert _watered(db) == (1, 1)

    def test_a_confirmation_refused_by_the_other_call_is_stored_all_the_same(self, db, client, plant_row) -> None:  # noqa: ANN001
        """F-9: a second call may hold a document of the confirmation's transaction; it was told "done" already."""
        create, attempts = ArangoCareReminderRepository.create_confirmation_logged, []

        def refused_once(self: Any, *args: Any, **kwargs: Any) -> Any:
            attempts.append(1)
            if len(attempts) == 1:
                raise WriteConflictError(col.CARE_CONFIRMATIONS)
            return create(self, *args, **kwargs)

        with patch.object(ArangoCareReminderRepository, "create_confirmation_logged", refused_once):
            answer = _act(client, plant_row, "confirm", "k1")

        assert (answer.status_code, len(attempts)) == (200, 2), answer.text
        assert _watered(db) == (1, 1)

    @pytest.mark.parametrize("started", [0, -2], ids=["began after the tap", "began before the tap"])
    @pytest.mark.parametrize("task_key", ["k1", None], ids=["the row names the task", "the row names none"])
    def test_a_care_overview_that_confirms_first_leaves_nothing_to_repeat(
        self, db, client, task, task_key, started
    ) -> None:  # noqa: ANN001
        """The overview's confirmation commits between two attempts of "Done" (#1061)."""
        db.collection(col.NOTIFICATIONS).insert(_plant_row(task_key=task_key))
        create, attempts = ArangoCareReminderRepository.create_confirmation_logged, []

        def the_overview_first(self: Any, confirmation: Any, **kwargs: Any) -> Any:
            attempts.append(1)
            if len(attempts) == 1:
                raise WriteConflictError(col.CARE_CONFIRMATIONS)
            if len(attempts) == 2:  # the overview's
                confirmation.confirmed_at += timedelta(seconds=started)
            return create(self, confirmation, **kwargs)

        opened, transition = [], CareReminderService.transition

        def open_transition(self: Any, **kwargs: Any) -> Any:
            opened.append(1)
            if len(opened) == 2:
                _confirm_in_the_overview()
            return transition(self, **kwargs)

        with (
            patch.object(ArangoCareReminderRepository, "create_confirmation_logged", the_overview_first),
            patch.object(CareReminderService, "transition", open_transition),
        ):
            answer = _act(client, "n1", "confirm")

        assert answer.status_code == 200, answer.text
        assert len(attempts) == 2, "control: refused once, then recorded by the overview alone"
        assert _watered(db) == (1, 1)

    def test_a_task_completed_just_before_the_transaction_opens_records_nothing_more(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
        plant_row,  # noqa: ANN001
    ) -> None:
        """ "Once per announced task" is decided inside the transaction (#1061)."""
        opened, transition = [], CareReminderService.transition

        def another_first(self: Any, **kwargs: Any) -> Any:
            opened.append(1)
            if len(opened) == 1:
                _confirm_in_the_overview()
            return transition(self, **kwargs)

        with patch.object(CareReminderService, "transition", another_first):
            answer = _act(client, plant_row, "confirm", "k1")

        assert (answer.status_code, len(opened)) == (200, 2), answer.text
        assert _watered(db) == (1, 1)

    @pytest.mark.parametrize("tapped", ["plant", "daily"])
    def test_a_task_reopened_after_a_mistaken_tap_is_announced_and_confirmable_again(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
        plant_row,  # noqa: ANN001
        tapped,  # noqa: ANN001
    ) -> None:
        daily_row = next(row["_key"] for row in _dispatch(db) if row["group_key"].startswith("care:"))
        assert _act(client, plant_row if tapped == "plant" else daily_row, "confirm", "k1").status_code == 200
        self._age_the_confirmation(db)
        # A plant has one open reminder of a type: while the next one is open, reopening this one is a 409.
        db.collection(col.TASKS).delete(_open_watering(db)["_key"])
        assert client.post(f"{BASE}/tasks/k1/reopen").status_code == 200

        _dispatch_due_care()

        assert plant_row in _unread(client)
        client.post(f"{BASE}/notifications/{plant_row}/read")
        _dispatch_due_care()
        assert plant_row not in _unread(client), "announced once per reopening"

        for _ in range(2):
            assert _act(client, plant_row, "confirm", "k1").status_code == 200
        assert _watered(db) == (2, 2)
        assert db.collection(col.TASKS).get("k1")["status"] == "completed"

    def test_a_confirmation_that_fails_can_be_repeated(self, db, client, plant_row, monkeypatch) -> None:  # noqa: ANN001
        def refuse(*_args: Any, **_kwargs: Any) -> None:
            raise WriteConflictError("care_confirmations")

        with monkeypatch.context() as patched:
            patched.setattr(CareReminderService, "confirm_reminder", refuse)
            assert _act(client, plant_row, "confirm", "k1").status_code == 409
        assert _stamps(db, plant_row) == (None, None, None)

        assert _act(client, plant_row, "confirm", "k1").status_code == 200
        assert _watered(db) == (1, 1)

    def test_an_old_client_confirms_again_right_after_a_reopen(self, db, client, plant_row) -> None:  # noqa: ANN001
        """The five minutes in which a call without a task counts as a repetition end with the reopen (#1061)."""
        assert _act(client, plant_row, "confirm").status_code == 200
        db.collection(col.TASKS).delete(_open_watering(db)["_key"])
        assert client.post(f"{BASE}/tasks/k1/reopen").status_code == 200

        for _ in range(2):
            assert _act(client, plant_row, "confirm").status_code == 200

        assert _watered(db) == (2, 2)
        assert db.collection(col.TASKS).get("k1")["status"] == "completed"

    def test_an_old_row_that_names_no_task_is_closed_without_a_second_record(self, db, client, plant_row) -> None:  # noqa: ANN001
        db.collection(col.NOTIFICATIONS).insert(_plant_row("old", task_key=None, group_key="care:u1:watering"))
        _act(client, plant_row, "confirm", "k1")

        assert _act(client, "old", "confirm").json()["acted_action_id"] == "confirm"

        assert _watered(db) == (1, 1)


@pytest.mark.parametrize("reminder_type", [None, "", "mulching"])
def test_a_reminder_without_a_known_type_cannot_be_confirmed(db, client, reminder_type) -> None:  # noqa: ANN001
    """It was stamped as confirmed although nothing was recorded."""
    row = _plant_row(notification_type="care.reminder", actions=[])
    row["data"]["reminder_type"] = reminder_type
    db.collection(col.NOTIFICATIONS).insert(row)

    assert _act(client, "n1", "confirm").status_code == 422
    assert _stamps(db, "n1") == (None, None, None)
    assert _act(client, "n1", "dismiss").json()["acted_action_id"] == "dismiss"


def test_an_overlong_action_id_is_refused(db, client) -> None:  # noqa: ANN001
    db.collection(col.NOTIFICATIONS).insert(_plant_row())

    assert _act(client, "n1", "x" * 65).status_code == 422


class TestATaskAnOlderVersionWroteAfterTheMigration:
    """It names its type only in its name, and no reader parses that (#3398)."""

    @pytest.fixture(autouse=True)
    def migrated(self, db) -> None:  # noqa: ANN001
        assert migration.up(db).changed == 0
        db.collection(col.TASKS).insert(_care_task("late", "p1", "Basil — watering"))

    def test_the_next_sweep_types_it_and_the_morning_dispatch_offers_the_action(self, db) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("renamed", "p2", "Water the big one"))

        assert type_untyped_care_tasks() == {"typed": 1, "unreadable": 1}

        assert db.collection(col.TASKS).get("late")["reminder_type"] == "watering"
        rows = {row["data"]["task_key"]: row for row in _dispatch(db)}
        assert [action["action_id"] for action in rows["late"]["actions"]] == ["confirm"]
        assert rows["renamed"]["actions"] == []
        assert type_untyped_care_tasks() == {"typed": 0, "unreadable": 1}

    def test_completing_it_before_the_sweep_records_the_care_all_the_same(self, db, client) -> None:  # noqa: ANN001
        assert client.post(f"{BASE}/tasks/late/complete", json={}).status_code == 200

        assert _logs(db) == 1
        assert db.collection(col.TASKS).get("late")["reminder_type"] == "watering"


class TestTheTaskApi:
    def test_the_type_is_returned_and_a_rename_keeps_it(self, db, client) -> None:  # noqa: ANN001
        db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
        assert client.get(f"{BASE}/tasks/k1").json()["reminder_type"] == "watering"

        renamed = client.put(f"{BASE}/tasks/k1", json={"name": "Basil — fertilizing"})

        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["reminder_type"] == "watering"
        assert db.collection(col.TASKS).get("k1")["reminder_type"] == "watering"

    def test_a_care_task_created_over_the_api_is_typed_once_and_a_recategorised_one_is_not_a_reminder(
        self,
        db,  # noqa: ANN001
        client,  # noqa: ANN001
    ) -> None:
        body = {
            "name": "Basil — pest_check",
            "category": "care_reminder",
            "entity_type": "plant_instance",
            "entity_key": "p1",
        }
        created = client.post(f"{BASE}/tasks", json=body)
        assert created.status_code == 201, created.text
        assert created.json()["reminder_type"] == "pest_check"

        moved = client.put(f"{BASE}/tasks/{created.json()['key']}", json={"category": "maintenance"})

        assert moved.json()["reminder_type"] is None
