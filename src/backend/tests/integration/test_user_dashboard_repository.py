"""REQ-045 v2.0 (F-22, #2502) — the dashboard statements against a real ArangoDB.

The service tests use an in-memory repository that applies the same filters. What only the server decides is here:
that the revision is compared in the statement that writes, that a write touches one view and nothing else, that
``null`` survives, and that of several writers on one revision exactly one wins.

Run with: pytest tests/integration/ -v   (requires docker compose up arangodb)
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from arango import ArangoClient

from app.common.exceptions import (
    DashboardLimitReachedError,
    DashboardRevisionConflictError,
    DuplicateError,
    LastDashboardError,
    WriteConflictError,
)
from app.data_access.arango import collections as col
from app.data_access.arango.user_dashboard_repository import ArangoUserDashboardRepository
from app.domain.models.user_dashboard import DashboardView, UserDashboard
from app.domain.models.user_preference import DashboardLayout, DashboardWidgetInstance, WidgetPlacement
from app.domain.services.user_dashboard_service import UserDashboardService
from app.domain.services.user_preference_service import UserPreferenceService
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("F-22: revision check and write conflicts are the database's"),
]

_DB_NAME = run_database_name("user_dashboards")
_RACERS = 4


@pytest.fixture(scope="module")
def database():
    from app.data_access.arango.collections import ensure_collections

    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    db = client.db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    ensure_collections(db)
    yield db
    system.delete_database(_DB_NAME)


@pytest.fixture
def db(database):
    database.collection(col.DASHBOARDS).truncate()
    database.collection(col.USER_PREFERENCES).truncate()
    return database


def _layout(widget_key: str) -> DashboardLayout:
    return DashboardLayout(
        widgets=[DashboardWidgetInstance(instance_id="w-1", widget_key=widget_key)],
        placements={"lg": [WidgetPlacement(instance_id="w-1", x=0, y=0, w=4, h=4)]},
    )


def _stored(repo: ArangoUserDashboardRepository, key: str = "d1", user: str = "ana", tenant: str = "t1") -> None:
    repo.insert_with_key(
        UserDashboard(
            key=key,
            user_key=user,
            tenant_key=tenant,
            name="Balkon",
            views=[DashboardView(view_id="a", layout=_layout("tasks_today")), DashboardView(view_id="b", name="Zwei")],
        )
    )


def _write(repo: ArangoUserDashboardRepository, *, view="a", layout=None, base=0, user="ana", tenant="t1"):
    return repo.update_view_layout("d1", view, layout=layout, base_revision=base, user_key=user, tenant_key=tenant)


def test_a_write_changes_one_view_and_nothing_else(db) -> None:
    repo = ArangoUserDashboardRepository(db)
    _stored(repo)
    before = db.collection(col.DASHBOARDS).get("d1")

    saved = _write(repo, layout=_layout("plant_grid"))

    assert saved is not None
    assert [(v.view_id, v.revision) for v in saved.views] == [("a", 1), ("b", 0)]
    after = db.collection(col.DASHBOARDS).get("d1")
    assert after["views"][0]["layout"] == _layout("plant_grid").model_dump(mode="json")
    assert after["views"][1] == before["views"][1]
    unchanged = set(before) - {"_rev", "views", "updated_at"}
    assert {k: after[k] for k in unchanged} == {k: before[k] for k in unchanged}


def test_null_resets_the_view(db) -> None:
    repo = ArangoUserDashboardRepository(db)
    _stored(repo)

    saved = _write(repo, layout=None)

    assert saved is not None
    assert saved.views[0].layout is None
    assert saved.views[0].revision == 1


@pytest.mark.parametrize(
    "write",
    [{"base": 1}, {"view": "c"}, {"user": "ben"}, {"tenant": "t2"}],
    ids=["stale revision", "unknown view", "other user", "other tenant"],
)
def test_a_write_that_does_not_match_writes_nothing(db, write) -> None:
    repo = ArangoUserDashboardRepository(db)
    _stored(repo)
    before = db.collection(col.DASHBOARDS).get("d1")

    assert _write(repo, layout=_layout("plant_grid"), **write) is None

    assert db.collection(col.DASHBOARDS).get("d1") == before


def test_reads_and_the_delete_stay_with_one_user_in_one_tenant(db) -> None:
    repo = ArangoUserDashboardRepository(db)
    _stored(repo)
    _stored(repo, "d2", tenant="t2")
    _stored(repo, "d3", user="ben")

    assert [d.key for d in repo.list_for_user("ana", tenant_key="t1")] == ["d1"]

    assert repo.delete_by_user("ana", tenant_key="t1") == 1
    assert {d["_key"] for d in db.collection(col.DASHBOARDS).all()} == {"d2", "d3"}


def test_a_taken_key_is_refused(db) -> None:
    repo = ArangoUserDashboardRepository(db)
    _stored(repo)

    with pytest.raises(DuplicateError):
        _stored(repo, user="ben")


@pytest.mark.parametrize("first_write", [True, False], ids=["first write", "stored dashboard"])
def test_of_several_writers_on_one_revision_exactly_one_wins(db, first_write: bool) -> None:
    service = UserDashboardService(ArangoUserDashboardRepository(db), UserPreferenceService(db))
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    view_id, base = mine.views[0].view_id, 0

    def _save(layout: DashboardLayout | None, revision: int) -> UserDashboard:
        return service.update_view_layout(
            mine.key or "", view_id, layout=layout, base_revision=revision, user_key="ana", tenant_key="t1"
        )

    if not first_write:
        _save(None, 0)
        base = 1
    gate = Barrier(_RACERS)

    def _race(_: int) -> str:
        gate.wait()
        try:
            _save(_layout("tasks_today"), base)
        except DashboardRevisionConflictError, WriteConflictError:
            return "refused"
        return "saved"

    with ThreadPoolExecutor(_RACERS) as pool:
        outcomes = list(pool.map(_race, range(_RACERS)))

    assert sorted(outcomes) == ["refused"] * (_RACERS - 1) + ["saved"]
    (stored,) = service.list_dashboards("ana", tenant_key="t1")
    assert stored.views[0].revision == base + 1


# ── Managing dashboards and views (v2.2, F-23) ──


def _service(db) -> UserDashboardService:
    return UserDashboardService(ArangoUserDashboardRepository(db), UserPreferenceService(db))


def _add(service: UserDashboardService) -> UserDashboard:
    views = [DashboardView(view_id="new", layout=_layout("plant_grid"))]
    return service.create_dashboard(name="Balkon", views=views, user_key="ana", tenant_key="t1")


def test_creating_a_dashboard_stores_the_derived_one_with_it(db) -> None:
    service = _service(db)
    (derived,) = service.list_dashboards("ana", tenant_key="t1")

    created = _add(service)

    stored = service.list_dashboards("ana", tenant_key="t1")
    assert [d.key for d in stored] == [derived.key, created.key]
    assert stored[0].views == derived.views
    assert stored[1].views[0].layout == _layout("plant_grid")


def test_a_change_writes_only_what_changed_and_nothing_of_others(db) -> None:
    repo = ArangoUserDashboardRepository(db)
    for key, user, tenant in (("d1", "ana", "t1"), ("d2", "ana", "t2"), ("d3", "ben", "t1"), ("d4", "ana", "t1")):
        _stored(repo, key, user, tenant)
    before = {d["_key"]: d for d in db.collection(col.DASHBOARDS).all()}

    def _change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
        kept = next(d for d in dashboards if d.key == "d1")
        kept.name = None
        kept.views = [DashboardView(view_id="c")]
        return [kept]

    (saved,) = repo.change_dashboards("ana", _change, tenant_key="t1")

    after = {d["_key"]: d for d in db.collection(col.DASHBOARDS).all()}
    assert set(after) == {"d1", "d2", "d3"}
    assert {k: after[k] for k in ("d2", "d3")} == {k: before[k] for k in ("d2", "d3")}
    assert (saved.name, [v.view_id for v in saved.views], saved.views[0].layout) == (None, ["c"], None)
    assert after["d1"]["created_at"] == before["d1"]["created_at"]


def test_a_refused_change_writes_nothing(db) -> None:
    repo = ArangoUserDashboardRepository(db)
    _stored(repo)
    before = db.collection(col.DASHBOARDS).get("d1")

    def _refuse(dashboards: list[UserDashboard]) -> list[UserDashboard]:
        dashboards[0].name = "changed"
        raise LastDashboardError

    with pytest.raises(LastDashboardError):
        repo.change_dashboards("ana", _refuse, tenant_key="t1")
    assert db.collection(col.DASHBOARDS).get("d1") == before


@pytest.mark.parametrize("action", ["delete", "create"])
def test_the_bounds_hold_under_concurrency(db, action: str) -> None:
    """Two deletes at once leave one dashboard, two creates at once do not pass the limit."""
    service = _service(db)
    for _ in range(1 if action == "delete" else 8):
        _add(service)
    keys = [d.key or "" for d in service.list_dashboards("ana", tenant_key="t1")]
    gate = Barrier(2)

    def _race(i: int) -> str:
        gate.wait()
        try:
            if action == "delete":
                service.delete_dashboard(keys[i], user_key="ana", tenant_key="t1")
            else:
                _add(service)
        except LastDashboardError, DashboardLimitReachedError:
            return "refused"
        return "done"

    with ThreadPoolExecutor(2) as pool:
        outcomes = sorted(pool.map(_race, range(2)))

    assert outcomes == ["done", "refused"]
    assert len(service.list_dashboards("ana", tenant_key="t1")) == (1 if action == "delete" else 10)
