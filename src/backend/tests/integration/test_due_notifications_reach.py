"""#3473 over the real routers, services and repositories: who is told about a due task, and when.

Only the authentication is replaced. What a request or the morning dispatch leaves behind is read off the collections.
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import Any

import pytest
from arango import ArangoClient
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.tasks.tenant_router import router as tasks_router
from app.common import auth
from app.common import dependencies as deps
from app.common.datetimes import today_utc
from app.common.enums import TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import KamerplanterError
from app.data_access.arango import collections as col
from app.data_access.arango.notification_repository import ArangoNotificationRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.tasks.notification_tasks import _dispatch_due_care
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

TEST_DATABASE = run_database_name("due_notifications")
T, OTHER = "ten_a", "ten_b"
ROLES = {"lead": "lead", "grower": "grower", "viewer": "viewer", "robot": "grower"}
BASE = "/api/v1/t/a"


def noon(days: int = 0) -> datetime:
    """12:00 UTC, *days* from today."""
    return datetime.combine(today_utc() + timedelta(days=days), time(12), tzinfo=UTC)


@pytest.fixture(scope="module")
def database():  # noqa: ANN201
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(TEST_DATABASE):
        system.delete_database(TEST_DATABASE)
    system.create_database(TEST_DATABASE)
    db = client.db(TEST_DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    col.ensure_collections(db)
    yield db
    system.delete_database(TEST_DATABASE)


@pytest.fixture
def db(database, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN001, ANN201
    for name in (
        col.TENANTS,
        col.USERS,
        col.MEMBERSHIPS,
        col.TASKS,
        col.NOTIFICATIONS,
        col.WORKFLOW_TEMPLATES,
        col.TASK_TEMPLATES,
        col.PLANT_INSTANCES,
    ):
        database.collection(name).truncate()
    for tenant, slug in ((T, "a"), (OTHER, "b")):
        row = {"_key": tenant, "name": slug, "slug": slug, "tenant_type": "organization", "status": "active"}
        database.collection(col.TENANTS).insert({**row, "owner_user_key": "lead"})
    for user, role in ROLES.items():
        account = {"_key": user, "email": f"{user}@example.com", "display_name": user, "is_active": True}
        database.collection(col.USERS).insert(account | ({"account_type": "service"} if user == "robot" else {}))
        database.collection(col.MEMBERSHIPS).insert(
            {"_key": f"m-{user}", "user_key": user, "tenant_key": T, "role": role, "is_active": True}
        )
    database.collection(col.PLANT_INSTANCES).insert(
        {"_key": "p1", "tenant_key": T, "instance_id": "P1", "species_key": "s", "planted_on": "2026-05-01"}
    )
    monkeypatch.setattr(deps, "get_db", lambda: database)
    return database


@pytest.fixture
def client(db) -> TestClient:  # noqa: ANN001
    app = FastAPI()
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.include_router(tasks_router, prefix="/api/v1/t/{tenant_slug}")
    context = TenantContext(tenant_key=T, tenant_slug="a", user_key="grower", role=TenantRole.LEAD, admin_scopes=[])
    app.dependency_overrides[auth.get_current_tenant] = lambda: context
    app.dependency_overrides[auth.get_current_user] = lambda: User(
        _key="grower", email="grower@example.com", display_name="G"
    )
    return TestClient(app)


def _store(db: Any, key: str, due: datetime | str | None = None, **fields: Any) -> None:
    row = {"_key": key, "tenant_key": T, "name": key, "category": "maintenance", "status": "pending"}
    due_date = (due or noon()).isoformat() if not isinstance(due, str) else due
    db.collection(col.TASKS).insert({**row, "due_date": due_date, **fields})


def _told(db: Any, *, unread: bool = True) -> list[tuple[str, str]]:
    rows = [row for row in db.collection(col.NOTIFICATIONS).all() if row["notification_type"] == "task.due"]
    return sorted((row["title"], row["user_key"]) for row in rows if not (unread and row.get("read_at")))


def _ok(response: Any) -> Any:
    assert response.status_code in (200, 201), response.text
    return response.json()


class TestTheRoutesNameTheCaller:
    def test_a_clone(self, db, client) -> None:  # noqa: ANN001
        _store(db, "source", noon(-40))
        clone = _ok(client.post(f"{BASE}/tasks/source/clone", json={"due_date_offset_days": 0}))

        assert _told(db) == [("source", "grower")]
        assert db.collection(col.TASKS).get(clone["key"])["acting_user_key"] == "grower"
        assert "acting_user_key" not in clone

    def test_an_accepted_suggestion(self, db, client) -> None:  # noqa: ANN001
        _store(db, "hint", suggested=True)
        _ok(client.post(f"{BASE}/tasks/hint/accept-suggestion"))

        assert _told(db) == [("hint", "grower")]

    def test_a_workflow_is_announced_on_the_due_day_only(self, db, client, monkeypatch) -> None:  # noqa: ANN001
        db.collection(col.WORKFLOW_TEMPLATES).insert({"_key": "wf", "tenant_key": T, "name": "Prune"})
        db.collection(col.TASK_TEMPLATES).insert(
            {"_key": "tt", "tenant_key": T, "name": "Prune", "workflow_template_key": "wf", "days_offset": 3}
        )
        body = {"entity_key": "p1", "entity_type": "plant_instance"}
        _ok(client.post(f"{BASE}/tasks/workflows/wf/instantiate", json=body))
        _dispatch_due_care()
        assert _told(db, unread=False) == []

        for module in ("notification_propagation_service", "task_service"):
            monkeypatch.setattr(f"app.domain.services.{module}.today_utc", lambda: noon(3).date())
        _dispatch_due_care()
        assert _told(db) == [("Prune", "grower")]


class TestTheMorningDispatch:
    def test_every_editor_hears_of_an_unassigned_task_once_and_completing_ends_it(self, db, client) -> None:  # noqa: ANN001
        _store(db, "tank")
        _dispatch_due_care()
        _dispatch_due_care()
        assert _told(db) == [("tank", "grower"), ("tank", "lead")]

        _ok(client.post(f"{BASE}/tasks/tank/complete", json={}))
        assert _told(db) == []

    def test_an_entry_of_the_previous_version_is_kept_and_not_doubled(self, db) -> None:  # noqa: ANN001
        _store(db, "old")
        db.collection(col.NOTIFICATIONS).insert(
            {
                "tenant_key": T,
                "user_key": "grower",
                "notification_type": "task.due",
                "title": "old",
                "body": "Task due",
                "group_key": "task.due:old",
                "status": "delivered",
                "data": {"task_key": "old", "due_date": noon().isoformat()},
            }
        )
        _dispatch_due_care()
        assert _told(db, unread=False) == [("old", "grower")]

    def test_what_is_selected(self, db) -> None:  # noqa: ANN001
        day = noon().date()
        _store(db, "first-moment", f"{day}T00:00:00+00:00")
        _store(db, "last-moment", f"{day}T23:59:59.999000+00:00")
        _store(db, "naive", f"{day}T12:00:00")
        _store(db, "in-progress", status="in_progress")
        _store(db, "care-without-a-plant", category="care_reminder")
        _store(db, "week-ago", noon(-7))
        _store(db, "too-old", noon(-8))
        _store(db, "tomorrow", f"{day + timedelta(days=1)}T00:00:00+00:00")
        _store(db, "offset-tomorrow", f"{day + timedelta(days=1)}T01:00:00-02:00")
        _store(db, "completed", status="completed")
        _store(db, "dormant", status="dormant")
        _store(db, "suggestion", suggested=True)
        plant_care = {"category": "care_reminder", "entity_key": "p1", "entity_type": "plant_instance"}
        _store(db, "care-of-a-plant", **plant_care, reminder_type="watering")
        _store(db, "care-of-no-known-type", **plant_care)
        _store(
            db,
            "care-of-a-bed",
            category="care_reminder",
            entity_key="b1",
            entity_type="location",
            reminder_type="watering",
        )
        _store(db, "foreign", tenant_key=OTHER)
        db.collection(col.TASKS).insert({"tenant_key": T, "name": "dateless", "status": "pending"})

        _dispatch_due_care()

        assert {title for title, _user in _told(db)} == {
            "care-of-no-known-type",
            "care-of-a-bed",
            "first-moment",
            "last-moment",
            "naive",
            "in-progress",
            "care-without-a-plant",
            "week-ago",
        }


def test_who_leaves_is_neither_assignee_nor_acting_user_of_that_garden_any_more(db) -> None:  # noqa: ANN001
    _store(db, "acting", acting_user_key="grower", assigned_to_user_key="lead")
    _store(db, "assigned", acting_user_key="lead", assigned_to_user_key="grower")
    _store(db, "untouched", acting_user_key="lead")
    _store(db, "foreign", tenant_key=OTHER, acting_user_key="grower", assigned_to_user_key="grower")

    assert ArangoTaskRepository(db).clear_assignee(tenant_key=T, user_key="grower") == 2

    def people(key: str) -> tuple[Any, Any]:
        row = db.collection(col.TASKS).get(key)
        return row.get("acting_user_key"), row.get("assigned_to_user_key")

    assert {key: people(key) for key in ("acting", "assigned", "untouched", "foreign")} == {
        "acting": (None, "lead"),
        "assigned": ("lead", None),
        "untouched": ("lead", None),
        "foreign": ("grower", "grower"),
    }


class TestTheDailyMail:
    """The opt-in digest takes the last 24 hours, the newest 100 rows (REQ-030 §3.8b)."""

    def _digest(self, db: Any) -> list[str]:  # noqa: ANN401
        since = datetime.now(UTC) - timedelta(hours=24)
        return [row.title for row in ArangoNotificationRepository(db).list_for_user_since("grower", since)]

    def test_a_task_due_today_is_in_it_one_of_the_catch_up_is_not(self, db) -> None:  # noqa: ANN001
        _store(db, "today", acting_user_key="grower")
        _store(db, "late", noon(-3), acting_user_key="grower")
        _dispatch_due_care()

        assert _told(db) == [("late", "grower"), ("today", "grower")]
        assert self._digest(db) == ["today"]

    def test_due_tasks_do_not_push_out_a_frost_warning(self, db) -> None:  # noqa: ANN001
        early = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
        base = {"user_key": "grower", "tenant_key": T, "body": "", "urgency": "critical", "status": "delivered"}
        frost = {**base, "notification_type": "weather.frost", "title": "Frost", "created_at": early}
        db.collection(col.NOTIFICATIONS).insert(frost)
        for number in range(101):
            _store(db, f"t{number}", acting_user_key="grower")
        _dispatch_due_care()

        titles = self._digest(db)
        assert "Frost" in titles
        assert len(titles) == 100
