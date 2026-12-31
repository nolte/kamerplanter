"""#3465 — v0118 measured on a real ArangoDB: the source of every stored watering interval, and the way back.

Asserted: a generated interval is told from the user's, one that cannot be told stays empty, no interval and no learned
value changes, the dry run and a second run write nothing, and ``down`` restores the documents of before.
"""

from __future__ import annotations

from typing import Any

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.collections import ensure_collections
from app.migrations.versions.v0118_watering_interval_source import migration
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration's scan, guarded UPDATE and REPLACE are AQL over a real server"),
]

_DB_NAME = run_database_name("v0118_watering_interval_source")

#: plant -> (species, stored interval, still marked as generated, further fields, expected source)
CASES: dict[str, tuple[str, int, bool, dict[str, Any], str | None]] = {
    "from_the_guide": ("with_guide", 17, True, {}, "species"),
    "from_the_template": ("cactus", 21, True, {"watering_interval_learned": 15}, "template"),
    "another_field_edited": ("cactus", 21, False, {"notes": "window"}, "template"),
    "set_by_the_user": ("cactus", 9, False, {}, "user"),
    "nobody_can_tell": ("cactus", 7, True, {}, None),
    "do_not_water_in_winter": ("lithops", 21, True, {}, "species"),
    "former_fallback_then_edited": ("cactus", 7, False, {"notes": "window"}, None),
    "template_from_before_the_guide": ("with_guide", 21, False, {}, None),
    "recorded": ("cactus", 21, False, {"watering_interval_source": "user"}, "user"),
}


SPECIES: dict[str, dict[str, Any]] = {
    "cactus": {},
    "with_guide": {"watering_guide": {"interval_days": 17}},
    # As seeded for Lithops: 1 day in winter stands for "do not water".
    "lithops": {
        "watering_guide": {"interval_days": 21, "seasonal_adjustments": [{"months": [12, 1, 2], "interval_days": 1}]}
    },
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
    database.collection(col.BOTANICAL_FAMILIES).insert({"_key": "1", "name": "Cactaceae"})
    for key, fields in SPECIES.items():
        database.collection(col.SPECIES).insert(
            {
                "_key": key,
                "scientific_name": f"Planta {key}",
                "scientific_name_normalized": f"planta {key}",
                "tenant_key": "",
                "family_key": "1",
                **fields,
            }
        )
    for plant, (species, days, generated, fields, _) in CASES.items():
        database.collection(col.PLANT_INSTANCES).insert(
            {"_key": plant, "instance_id": plant, "species_key": species, "tenant_key": "t"}
        )
        database.collection(col.CARE_PROFILES).insert(
            {
                "_key": plant,
                "plant_key": plant,
                "watering_interval_days": days,
                "auto_generated": generated,
                **fields,
            }
        )
    database.collection(col.CARE_PROFILES).insert(
        {"_key": "orphan", "plant_key": "gone", "watering_interval_days": 7, "auto_generated": True}
    )
    yield database
    system.delete_database(_DB_NAME)


def _documents(db, *without: str) -> dict[str, dict[str, Any]]:  # type: ignore[no-untyped-def]
    return {
        doc["_key"]: {k: v for k, v in doc.items() if k not in without}
        for doc in db.collection(col.CARE_PROFILES).all()
    }


def test_up_records_the_source_and_changes_nothing_else(db) -> None:  # type: ignore[no-untyped-def]
    before = _documents(db, "_rev", "watering_interval_source")

    report = migration.up(db)

    stored = {key: doc.get("watering_interval_source") for key, doc in _documents(db).items()}
    assert stored == {**{plant: case[4] for plant, case in CASES.items()}, "orphan": None}
    assert (report.scanned, report.changed) == (9, 5)
    assert report.details == {
        "by_answer": {"plant_missing": 1, "species": 2, "template": 2, "unknown": 3, "user": 1},
        "skipped_changed_since_scan": 0,
    }
    assert _documents(db, "_rev", "watering_interval_source") == before


def test_the_dry_run_and_a_second_run_write_nothing(db) -> None:  # type: ignore[no-untyped-def]
    before = _documents(db)
    report = migration.up(db, dry_run=True)
    assert (report.changed, report.details["will_write"]) == (0, 5)
    assert _documents(db) == before

    migration.up(db)
    after = _documents(db)
    again = migration.up(db)
    assert (again.scanned, again.changed) == (4, 0)
    assert _documents(db) == after


def test_down_restores_the_documents(db) -> None:  # type: ignore[no-untyped-def]
    db.collection(col.CARE_PROFILES).delete("recorded")
    before = _documents(db, "_rev")
    migration.up(db)

    assert migration.down(db, dry_run=True).details == {"will_remove": 5}
    assert migration.down(db).changed == 5
    assert _documents(db, "_rev") == before
