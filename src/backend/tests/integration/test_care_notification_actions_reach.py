"""#3397 / #3398 — a care notification from the daily batch to the stored action, over the real parts.

The real beat (``_dispatch_due_care``) reads the stored care tasks and writes the notification rows; the real
notification and task routers over the services of :mod:`app.common.dependencies` act on them. Only the
authentication is replaced (``get_current_tenant``). What a request leaves behind is read off the collections.
"""

from __future__ import annotations

from datetime import timedelta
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
from app.common.exceptions import KamerplanterError
from app.data_access.arango import collections as col
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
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


def _act(client: TestClient, key: str, action_id: str) -> Any:
    return client.post(f"{BASE}/notifications/{key}/act", params={"action_id": action_id})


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


def test_the_next_watering_announced_on_the_same_row_stays_open(db, client) -> None:  # noqa: ANN001
    """Confirming the plant's own row schedules the next watering onto it: that one was not acted on (#769)."""
    db.collection(col.TASKS).insert(_care_task("k1", "p1", "Basil — watering", reminder_type="watering"))
    db.collection(col.NOTIFICATIONS).insert(
        {
            "_key": "n1",
            "tenant_key": T,
            "user_key": USER,
            "notification_type": "care.watering",
            "title": "Basil",
            "body": "due",
            "group_key": "care.watering:p1",
            "status": "delivered",
            "acted_at": "2026-01-01T00:00:00+00:00",
            "acted_action_id": "dismiss",
            "data": {"plant_key": "p1", "reminder_type": "watering", "task_key": "k1"},
            "actions": [{"action_id": "confirm", "title": "Done"}],
        }
    )

    response = _act(client, "n1", "confirm")

    assert response.status_code == 200, response.text
    assert _logs(db) == 1
    stored = db.collection(col.NOTIFICATIONS).get("n1")
    assert stored["data"]["task_key"] != "k1", "the next watering is announced on the row"
    assert (stored.get("read_at"), stored.get("acted_at"), stored.get("acted_action_id")) == (None, None, None)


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
