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

import pytest
from arango import ArangoClient
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.notifications.tenant_router import router as notifications_router
from app.api.v1.tasks.tenant_router import router as tasks_router
from app.common import auth
from app.common import dependencies as deps
from app.common.datetimes import today_utc
from app.common.enums import AdminScope, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.notification_repository import ArangoNotificationRepository
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.notification_service import CONFIRM_REPLAY_WINDOW
from app.migrations.versions.v0117_care_task_reminder_type import migration
from app.tasks.care_tasks import type_untyped_care_tasks
from app.tasks.notification_tasks import _dispatch_due_care
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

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

        (row,) = _dispatch(db)

        assert (row["notification_type"], row["data"]["reminder_type"], row["actions"]) == ("care.reminder", None, [])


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


def _watered(db: Any) -> tuple[int, int]:
    """Confirmations and watering logs — the two records a doubled confirmation doubles."""
    return _logs(db), db.collection(col.WATERING_LOGS).count()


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

        def claim_together(self: Any, *args: Any) -> Any:
            if not getattr(waited, "done", False):  # a retried claim does not wait again
                waited.done = True
                both_have_read.wait()
            return claim(self, *args)

        monkeypatch.setattr(ArangoNotificationRepository, "claim_care_confirmation", claim_together)

        with ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(lambda key: _act(client, key, "confirm", task_key), targets))

        assert [answer.status_code for answer in answers] == [200, 200], [answer.text for answer in answers]
        assert _watered(db) == (1, 1)

    def test_a_confirmation_that_fails_can_be_repeated(self, db, client, plant_row, monkeypatch) -> None:  # noqa: ANN001
        def refuse(*_args: Any, **_kwargs: Any) -> None:
            raise WriteConflictError("care_confirmations")

        with monkeypatch.context() as patched:
            patched.setattr(CareReminderService, "confirm_reminder", refuse)
            assert _act(client, plant_row, "confirm", "k1").status_code == 409
        assert _stamps(db, plant_row) == (None, None, None)

        assert _act(client, plant_row, "confirm", "k1").status_code == 200
        assert _watered(db) == (1, 1)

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
