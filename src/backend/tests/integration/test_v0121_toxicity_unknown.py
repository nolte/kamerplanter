"""#3456 - v0121 measured on a real ArangoDB: the scan, the guarded update, the kept values and the way back.

Asserted: an unsupported ``false`` becomes unknown and a supported one stays; ``true`` never changes; the dry run and a
second run write nothing; ``down`` restores every row exactly, keeps a value recorded since, and leaves no copy behind.
"""

from __future__ import annotations

from typing import Any

import pytest
from arango import ArangoClient

from app.data_access.arango import collections as col
from app.data_access.arango.collections import ensure_collections
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.domain.models.species import Species
from app.migrations.versions.v0121_toxicity_unknown import migration
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration's scan, guarded UPDATE and restore are AQL over a real server"),
]

_DB_NAME = run_database_name("v0121_toxicity_unknown")
_KEPT = "toxicity_before_v0121"


def _toxicity(cats: bool, dogs: bool, children: bool, severity: str | None = None, **more: Any) -> dict[str, Any]:
    return {
        "is_toxic_cats": cats,
        "is_toxic_dogs": dogs,
        "is_toxic_children": children,
        "toxic_parts": [],
        "toxic_compounds": [],
        "severity": severity,
        **more,
    }


def _species(key: str, name: str, toxicity: dict[str, Any] | None, tenant_key: str = "") -> dict[str, Any]:
    return {
        "_key": key,
        "scientific_name": name,
        "scientific_name_normalized": name.lower(),
        "tenant_key": tenant_key,
        "toxicity": toxicity,
    }


ROWS = [
    _species("supported", "Adiantum raddianum", _toxicity(False, False, False)),
    _species("supported_group", "Allium cepa", _toxicity(True, True, False, "moderate", toxic_parts=["bulb"])),
    _species("partly", "Aloe vera", _toxicity(True, True, False, toxic_parts=["leaves"])),
    _species("all_clear", "Hedera helix", _toxicity(False, False, False, "none"), "t1"),
    _species("toxic", "Buxus sempervirens", _toxicity(True, True, True, "moderate")),
    _species("no_data", "Ficus lyrata", None),
]


@pytest.fixture
def db():  # type: ignore[no-untyped-def]
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = client.db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    ensure_collections(database)
    for row in ROWS:
        Species(**row)  # a fixture the application could not read would measure nothing
    refused = [r for r in database.collection(col.SPECIES).insert_many(ROWS) if isinstance(r, Exception)]
    assert not refused, refused
    yield database
    system.delete_database(_DB_NAME)


def _rows(db) -> dict[str, dict[str, Any]]:  # type: ignore[no-untyped-def]
    return {doc["_key"]: doc for doc in db.collection(col.SPECIES).all()}


def _revisions(db) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return {key: doc["_rev"] for key, doc in _rows(db).items()}


def test_up_makes_only_the_unsupported_all_clear_unknown(db) -> None:  # type: ignore[no-untyped-def]
    before = _revisions(db)

    report = migration.up(db)

    rows = _rows(db)
    assert {key for key, rev in _revisions(db).items() if rev != before[key]} == {"partly", "all_clear"}
    assert rows["partly"]["toxicity"] == {
        "is_toxic_cats": True,
        "is_toxic_dogs": True,
        "toxic_parts": ["leaves"],
        "toxic_compounds": [],
        "severity": None,
    }
    assert rows["partly"][_KEPT] == {"is_toxic_children": False}
    assert rows["all_clear"]["toxicity"] == {"toxic_parts": [], "toxic_compounds": []}
    assert rows["all_clear"][_KEPT] == {
        "is_toxic_cats": False,
        "is_toxic_dogs": False,
        "is_toxic_children": False,
        "severity": "none",
    }
    assert (report.scanned, report.changed) == (4, 2)
    assert report.details == {
        "made_unknown": {"is_toxic_cats": 1, "is_toxic_dogs": 1, "is_toxic_children": 2},
        "supported": 2,
        "written": 2,
        "skipped_changed_since_scan": 0,
    }


def test_the_repository_reads_unknown(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)
    repo = ArangoSpeciesRepository(db)

    partly, all_clear = repo.get_or_raise("partly").toxicity, repo.get_or_raise("all_clear").toxicity

    assert partly is not None
    assert (partly.is_toxic_cats, partly.is_toxic_children) == (True, None)
    assert all_clear is None


def test_the_dry_run_and_a_second_run_write_nothing(db) -> None:  # type: ignore[no-untyped-def]
    before = _revisions(db)
    dry = migration.up(db, dry_run=True)
    assert _revisions(db) == before
    assert (dry.changed, dry.details["will_write"]) == (0, 2)

    migration.up(db)
    before = _revisions(db)
    again = migration.up(db)

    assert _revisions(db) == before
    assert (again.scanned, again.changed) == (2, 0)


def test_the_update_refuses_a_row_changed_since_the_scan(db) -> None:  # type: ignore[no-untyped-def]
    assert migration._write(db, migration.APPLY, ["toxic", "partly"], groups=["is_toxic_children"]) == 1
    assert _rows(db)["toxic"]["toxicity"]["is_toxic_children"] is True


def test_down_restores_every_row(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)
    before = _revisions(db)
    assert migration.down(db, dry_run=True).details == {"will_write": 2}
    assert _revisions(db) == before

    report = migration.down(db)

    rows = _rows(db)
    for row in ROWS:
        # ``keepNull: false`` leaves out an empty severity; the model reads both alike.
        restored = {k: v for k, v in (rows[row["_key"]]["toxicity"] or {}).items() if v is not None}
        assert restored == {k: v for k, v in (row["toxicity"] or {}).items() if v is not None}, row["_key"]
        assert _KEPT not in rows[row["_key"]]
    assert (report.scanned, report.changed) == (2, 2)


def test_down_keeps_a_value_recorded_since(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)
    db.collection(col.SPECIES).update({"_key": "all_clear", "toxicity": {"is_toxic_cats": True}})

    migration.down(db)

    toxicity = _rows(db)["all_clear"]["toxicity"]
    assert (toxicity["is_toxic_cats"], toxicity["is_toxic_dogs"], toxicity.get("severity")) == (True, False, None)


def test_up_after_down_does_the_same_again(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)
    first = {key: (doc["toxicity"], doc.get(_KEPT)) for key, doc in _rows(db).items()}
    migration.down(db)

    migration.up(db)

    again = {key: (doc["toxicity"], doc.get(_KEPT)) for key, doc in _rows(db).items()}
    assert again["all_clear"] == first["all_clear"]
    assert again["partly"][1] == first["partly"][1]
