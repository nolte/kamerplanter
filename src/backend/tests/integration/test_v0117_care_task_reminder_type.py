"""#3398 — v0117 measured on a real ArangoDB: the scan, the guarded update and the dedup key it re-derives.

Asserted: a care task gets the type its name ends in, in every status; a name that spells none stays empty and is
counted; a task of another category is never touched, whatever its name; a typed row keeps its type; the unique
``care_dedup_key`` of an open row is the same before and after; the dry run and a second run write nothing; and the
migrated rows are found by the lookup that reads the field, also after a rename.

Locally it needs a database::

    docker run -d -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_v0117_care_task_reminder_type.py -v
"""

from __future__ import annotations

import pytest
from arango import ArangoClient

from app.common.enums import ReminderType
from app.data_access.arango import collections as col
from app.data_access.arango.collections import ensure_collections
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.migrations.versions.v0117_care_task_reminder_type import CareTaskReminderTypeMigration, migration
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration's scan and guarded UPDATE are AQL over a real server"),
]

_DB_NAME = run_database_name("v0117_care_task_reminder_type")


def _task(key: str, name: str, *, category: str = "care_reminder", status: str = "pending", **fields: object) -> dict:
    return {
        "_key": key,
        "tenant_key": "t",
        "name": name,
        "category": category,
        "entity_type": "plant_instance",
        "entity_key": f"plant_{key}",
        "status": status,
        **fields,
    }


ROWS = [
    _task("open", "Basil — watering"),
    _task("dash_in_label", "Basil — balcony — pest_check"),
    _task("label_spells_a_type", "Notes — watering — fertilizing"),
    _task("completed", "Basil — watering", status="completed"),
    _task("skipped", "Basil — quarter_climate_check", status="skipped"),
    _task("explicit_null", "Basil — repotting", reminder_type=None),
    _task("renamed", "Water the big one"),
    _task("unknown_type", "Strawberry — spring cleanup"),
    _task("typed", "Basil — watering", reminder_type="fertilizing"),
    _task("not_care", "Notes — watering", category="maintenance"),
]

EXPECTED = {
    "open": "watering",
    "dash_in_label": "pest_check",
    "label_spells_a_type": "fertilizing",
    "completed": "watering",
    "skipped": "quarter_climate_check",
    "explicit_null": "repotting",
    "renamed": None,
    "unknown_type": None,
    "typed": "fertilizing",
    "not_care": None,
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
    refused = [r for r in database.collection(col.TASKS).insert_many(ROWS) if isinstance(r, Exception)]
    assert not refused, refused
    yield database
    system.delete_database(_DB_NAME)


def _field(db, name: str) -> dict[str, str | None]:  # type: ignore[no-untyped-def]
    return {doc["_key"]: doc.get(name) for doc in db.collection(col.TASKS).all()}


def test_the_frozen_types_are_the_enum_of_this_version() -> None:
    assert set(CareTaskReminderTypeMigration.TYPES) == {member.value for member in ReminderType}


def test_up_types_the_readable_care_tasks_only(db) -> None:  # type: ignore[no-untyped-def]
    before = _field(db, "_rev")

    report = migration.up(db)

    assert _field(db, "reminder_type") == EXPECTED
    assert (report.scanned, report.changed) == (8, 6)
    assert report.details == {
        "by_type": {"fertilizing": 1, "pest_check": 1, "quarter_climate_check": 1, "repotting": 1, "watering": 2},
        "unreadable": {"count": 2, "listed": ["renamed", "unknown_type"]},
        "written": 6,
        "skipped_changed_since_scan": 0,
    }
    after = _field(db, "_rev")
    assert {key for key in before if before[key] == after[key]} == {"renamed", "unknown_type", "typed", "not_care"}


def test_the_dedup_key_of_an_open_task_does_not_change(db) -> None:  # type: ignore[no-untyped-def]
    before = _field(db, col.CARE_TASK_DEDUP_FIELD)
    assert before["open"] == "t/plant_open/watering"

    migration.up(db)

    assert _field(db, col.CARE_TASK_DEDUP_FIELD) == before


def test_the_dry_run_writes_nothing(db) -> None:  # type: ignore[no-untyped-def]
    before = _field(db, "_rev")

    report = migration.up(db, dry_run=True)

    assert _field(db, "_rev") == before
    assert (report.scanned, report.changed, report.details["will_write"]) == (8, 0, 6)
    assert report.details["unreadable"]["count"] == 2


def test_a_second_run_writes_nothing(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)
    before = _field(db, "_rev")

    again = migration.up(db)

    assert _field(db, "_rev") == before
    assert (again.scanned, again.changed) == (2, 0)


def test_the_update_itself_refuses_a_typed_and_a_foreign_category(db) -> None:  # type: ignore[no-untyped-def]
    assert migration._apply(db, ["open", "typed", "not_care"], "watering") == 1
    types = _field(db, "reminder_type")
    assert (types["open"], types["typed"], types["not_care"]) == ("watering", "fertilizing", None)


def test_a_migrated_task_is_found_by_its_type_after_a_rename(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)
    repo = ArangoTaskRepository(db)
    task = repo.get_task_by_key("open")
    assert task is not None
    task.name = "The big one — fertilizing"
    repo.update_task("open", task)

    found = repo.find_open_care_task("plant_open", ReminderType.WATERING, "t")

    assert found is not None and found.key == "open"
    assert repo.find_open_care_task("plant_open", ReminderType.FERTILIZING, "t") is None
    assert [t.key for t in repo.list_deferred_watering_tasks(tenant_key="t")] == []
    assert _field(db, col.CARE_TASK_DEDUP_FIELD)["open"] == "t/plant_open/watering"


def test_a_row_without_the_field_is_still_the_reminder_its_name_spells(db) -> None:  # type: ignore[no-untyped-def]
    """The lookup and the unique index read an untyped row alike (a rolling deployment writes such rows)."""
    found = ArangoTaskRepository(db).find_open_care_task("plant_open", ReminderType.WATERING, "t")

    assert found is not None and found.key == "open"
