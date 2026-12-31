"""F-26 - v0122 on a real ArangoDB: it counts and queues, writes no event, and takes back what came afterwards."""

from __future__ import annotations

from typing import Any

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.migrations.versions.v0122_plant_event_backfill import migration
from app.tasks import celery_app
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration's counts and its removal are AQL over a real server"),
]

DATABASE = run_database_name("v0122_plant_event_backfill")


@pytest.fixture
def db():
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    system.create_database(DATABASE)
    database = client.db(DATABASE, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    for name in (col.PLANT_INSTANCES, col.PLANT_EVENTS):
        database.create_collection(name)
    for key in ("old", "new"):
        database.collection(col.PLANT_INSTANCES).insert({"_key": key, "tenant_key": "t"})
    _event(database, "live", "new", "planted")
    yield database
    system.delete_database(DATABASE)


def _event(db, key: str, plant: str, event_type: str, **fields: Any) -> None:
    source = {"collection": col.PLANT_INSTANCES, "key": plant, "changed_at": None}
    db.collection(col.PLANT_EVENTS).insert(
        {"_key": key, "plant_instance_key": plant, "event_type": event_type, "source_ref": source, "origin": "unknown"}
        | fields
    )


@pytest.fixture
def queued(monkeypatch) -> list[str]:
    sent: list[str] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, **kwargs: sent.append(name))
    return sent


def test_the_dry_run_counts_and_queues_nothing(db, queued: list[str]) -> None:
    report = migration.up(db, dry_run=True)
    assert (report.scanned, report.changed, report.details["plants_without_history"]) == (2, 0, 1)
    assert queued == []


def test_up_queues_the_run_and_writes_no_event(db, queued: list[str]) -> None:
    report = migration.up(db)
    assert report.details == {"plants_without_history": 1, "queued": True}
    assert queued == [migration.TASK]
    assert migration.TASK in {entry["task"] for entry in celery_app.conf.beat_schedule.values()}
    assert db.collection(col.PLANT_EVENTS).count() == 1


def test_nothing_is_queued_when_every_plant_has_its_history(db, queued: list[str]) -> None:
    _event(db, "done", "old", "planted", origin="backfill")
    migration.up(db)
    assert queued == []


def test_a_broker_that_is_down_does_not_stop_the_start(db, monkeypatch) -> None:
    def refuse(name: str, **kwargs: Any) -> None:
        raise ConnectionError("no broker")

    monkeypatch.setattr(celery_app, "send_task", refuse)
    report = migration.up(db)
    assert report.details["queued"] is False
    assert not report.incomplete


def test_down_removes_what_was_written_afterwards_and_nothing_else(db, monkeypatch) -> None:
    monkeypatch.setattr(type(migration), "BATCH_SIZE", 2)
    for number in range(5):
        _event(db, f"b{number}", "old", "watered", origin="backfill")
    _event(db, "r", "new", "watered", recovered_by_reconcile=True)
    _event(db, "u", "new", "fertilized", recovered_by_reconcile=False)
    assert migration.down(db, dry_run=True).details == {"will_remove": 6}
    assert migration.down(db).changed == 6
    assert {e["_key"] for e in db.collection(col.PLANT_EVENTS).all()} == {"live", "u"}


def test_an_empty_installation(db, queued: list[str]) -> None:
    for name in (col.PLANT_INSTANCES, col.PLANT_EVENTS):
        db.collection(name).truncate()
    assert migration.up(db).details == {"plants_without_history": 0, "queued": False}
    assert queued == []
