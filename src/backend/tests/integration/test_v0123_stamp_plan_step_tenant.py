"""F-61 - v0123 on a real ArangoDB: only the steps of a tenant's own plan are stamped, and ``down`` undoes it."""

from __future__ import annotations

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.collections import ensure_collections
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.migrations.versions.v0123_stamp_plan_step_tenant import migration
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration's scan, guarded UPDATE and restore are AQL over a real server"),
]

_DB_NAME = run_database_name("v0123_plan_step_tenant")

#: step -> (its plan, its stored tenant)
STEPS: dict[str, tuple[str | None, str | None]] = {
    "own_empty": ("plan-a", ""),
    "own_null": ("plan-a", None),
    "own_stamped": ("plan-a", "ten-a"),
    "shared": ("plan-shared", ""),
    "gone": ("plan-gone", ""),
    "standalone": (None, ""),
}


@pytest.fixture
def db():  # type: ignore[no-untyped-def]
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = client.db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    ensure_collections(database)
    for key, owner in {"plan-a": "ten-a", "plan-shared": ""}.items():
        database.collection(col.WORKFLOW_TEMPLATES).insert({"_key": key, "name": key, "tenant_key": owner})
    for key, (plan, owner) in STEPS.items():
        database.collection(col.TASK_TEMPLATES).insert(
            {"_key": key, "name": key, "workflow_template_key": plan, "tenant_key": owner}
        )
    yield database
    system.delete_database(_DB_NAME)


def _rows(db) -> dict[str, dict]:  # type: ignore[no-untyped-def]
    return {doc["_key"]: doc for doc in db.collection(col.TASK_TEMPLATES).all()}


def test_up_stamps_only_the_steps_of_an_own_plan(db) -> None:  # type: ignore[no-untyped-def]
    before = _rows(db)

    report = migration.up(db)

    after = _rows(db)
    assert {key for key in after if after[key]["_rev"] != before[key]["_rev"]} == {"own_empty", "own_null"}
    assert after["own_empty"]["tenant_key"] == after["own_null"]["tenant_key"] == "ten-a"
    assert (report.scanned, report.changed) == (5, 2)
    assert report.details == {
        "shared_plan": 1,
        "plan_missing": 1,
        "standalone": 1,
        "plan_missing_keys": ["gone"],
        "skipped_changed_since_scan": 0,
    }


def test_the_dry_run_and_a_second_run_write_nothing(db) -> None:  # type: ignore[no-untyped-def]
    before = _rows(db)
    dry = migration.up(db, dry_run=True)
    assert _rows(db) == before
    assert (dry.changed, dry.details["will_write"]) == (0, 2)

    migration.up(db)
    before = _rows(db)
    assert migration.up(db).changed == 0
    assert _rows(db) == before


def test_down_empties_exactly_the_stamped_ones(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)
    # An edit through the application keeps the marker, so the row is still the migration's.
    repo = ArangoTaskRepository(db)
    repo.update_task_template("own_empty", repo.get_task_template_or_raise("own_empty"))
    stamped = _rows(db)
    assert migration.down(db, dry_run=True).details == {"will_write": 2}
    assert _rows(db) == stamped

    report = migration.down(db)

    rows = _rows(db)
    assert (report.changed, rows["own_empty"]["tenant_key"], rows["own_null"]["tenant_key"]) == (2, "", "")
    assert rows["own_stamped"]["tenant_key"] == "ten-a"
    assert not [key for key, row in rows.items() if "tenant_key_stamped_by" in row]
    assert migration.up(db).changed == 2
