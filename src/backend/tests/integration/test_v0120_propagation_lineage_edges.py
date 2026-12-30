"""#3468 - v0120 measured on a real ArangoDB: scan, insert, second run, dry run and ``down``.

Run with: pytest tests/integration/test_v0120_propagation_lineage_edges.py -v   (requires a test ArangoDB)
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.collections import ensure_collections
from app.migrations.versions.v0120_propagation_lineage_edges import migration
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration's statements are AQL over a real server"),
]

_DB_NAME = run_database_name("v0120_propagation_lineage_edges")

PLANTS = [
    {"_key": key, "tenant_key": tenant, "instance_id": key, "species_key": "tomato", "planted_on": "2026-01-01"}
    for key, tenant in {"m": "t", "f": "t", "a": "t", "pup": "t", "foreign": "other"}.items()
]


def _event(key: str, parents: list[str], children: list[str], **fields: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "tenant_key": "t",
        "method": "cutting",
        "parent_plant_keys": parents,
        "child_plant_keys": children,
        "created_at": f"2026-05-0{key[0]}T00:00:00+00:00",
        **fields,
    }


EVENTS = [
    _event("1_cutting", ["m"], ["a"]),
    _event("2_spawned", ["m"], ["pup"], method="clone"),
    _event("3_cross", ["m", "f"], ["a"], method="seed"),
    _event("4_cycle", ["a"], ["m"]),
    _event("5_plants", ["m"], ["foreign", "gone"]),
    _event("6_one_side", ["m"], []),
    _event("7_no_tenant", ["f"], ["pup"], tenant_key=""),
]
SPAWNED = {"_key": "spawned", "_from": f"{col.PLANT_INSTANCES}/pup", "_to": f"{col.PLANT_INSTANCES}/m"}


@pytest.fixture
def db() -> Iterator:  # type: ignore[type-arg]
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = client.db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    ensure_collections(database)
    for plant in PLANTS:
        database.collection(col.PLANT_INSTANCES).insert(plant)
    for event in EVENTS:
        database.collection(col.PROPAGATION_EVENTS).insert(event)
    database.collection(col.DESCENDED_FROM).insert(SPAWNED)
    yield database
    system.delete_database(_DB_NAME)


def _edges(db) -> dict[tuple[str, str], str | None]:  # type: ignore[no-untyped-def]
    return {
        (e["_from"].split("/")[1], e["_to"].split("/")[1]): e.get("propagation_event_key")
        for e in db.collection(col.DESCENDED_FROM).all()
    }


def test_the_missing_edges_are_added_once_and_removed_again(db) -> None:  # type: ignore[no-untyped-def]
    planned = migration.up(db, dry_run=True)
    assert planned.details["will_insert"] == 2
    assert _edges(db) == {("pup", "m"): None}

    report = migration.up(db)

    assert _edges(db) == {("pup", "m"): None, ("a", "m"): "1_cutting", ("a", "f"): "3_cross"}
    assert (report.scanned, report.changed) == (6, 2)
    assert report.details["cycles"] == {"count": 1, "listed": ["4_cycle"]}
    assert report.details["pairs_without_plant"] == 3

    assert migration.up(db).changed == 0
    assert db.collection(col.DESCENDED_FROM).count() == 3

    assert migration.down(db, dry_run=True).details == {"will_remove": 2}
    assert migration.down(db).changed == 2
    assert _edges(db) == {("pup", "m"): None}
