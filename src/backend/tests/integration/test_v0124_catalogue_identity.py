"""F-55 acceptance-3: v0124 on an installation with duplicates changes no row a person wrote."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from app.common.enums import SharedCatalogue
from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS, SHIPPED_FIELD
from app.migrations.versions.v0124_catalogue_identity import migration
from tests.support.arango_integration import run_database_name
from tests.support.seed_boot import create_database
from tests.support.shared_catalogue import catalogues, parents

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration reads, writes and indexes stored rows"),
]

#: The catalogues the test database holds a duplicate of; the others are clean.
DUPLICATED = (SharedCatalogue.CULTIVARS, SharedCatalogue.GROWTH_PHASES, SharedCatalogue.TASK_TEMPLATES)


@pytest.fixture
def old_database() -> Iterator[Any]:
    """The rows as an installation before v0124 holds them: no computed field, no index, some names twice."""
    name = run_database_name("v0124")
    system, db = create_database(name)
    try:
        for catalogue, calls in catalogues(db, parents(db)).items():
            rows = db.collection(catalogue)
            if catalogue == SharedCatalogue.LIFECYCLE_CONFIGS:
                first = next(iter(rows.all()))["_key"]
            else:
                first = calls.create("Eins").key
            if calls.create_own:
                calls.create_own("Eins")
            _drop_index(db, catalogue)
            db.aql.execute(
                "FOR d IN @@c UPDATE d WITH { [@f]: null } IN @@c OPTIONS { keepNull: false }",
                bind_vars={"@c": catalogue.value, "f": IDENTITY_FIELD},
            )
            if catalogue in DUPLICATED:
                copy = {k: v for k, v in rows.get(first).items() if not k.startswith("_")}
                rows.insert({**copy, "name": " EINS "})
        yield db
    finally:
        system.delete_database(name)


def _drop_index(db: Any, collection: str) -> None:
    for index in db.collection(collection).indexes():
        if index["fields"] == [IDENTITY_FIELD]:
            db.collection(collection).delete_index(index["id"])


def _rows(db: Any) -> dict[str, dict[str, Any]]:
    return {
        row["_id"]: {k: v for k, v in row.items() if k not in ("_rev", IDENTITY_FIELD)}
        for name in NATURAL_KEYS
        for row in db.collection(name).all()
    }


def _revisions(db: Any) -> dict[str, str]:
    return {row["_id"]: row["_rev"] for name in NATURAL_KEYS for row in db.collection(name).all()}


def _indexed(db: Any) -> set[str]:
    return {name for name in NATURAL_KEYS if col.has_unique_index(db.collection(name), [IDENTITY_FIELD], sparse=True)}


def test_duplicates_survive_the_update_and_the_way_back(old_database: Any) -> None:
    db = old_database
    before = _rows(db)

    dry = migration.up(db, dry_run=True)
    assert (dry.changed, _rows(db), _indexed(db)) == (0, before, set())

    report = migration.up(db)

    assert _rows(db) == before
    assert report.changed == sum(report_count for report_count in dry.details["will_write"].values()) > 0
    assert report.details["duplicated_names"] == {name.value: 1 for name in DUPLICATED}
    assert _indexed(db) == set(NATURAL_KEYS) - set(DUPLICATED)

    # The next start neither fails nor creates the index over the duplicates; a second run writes nothing.
    assert set(col.ensure_catalogue_identity_indexes(db)) == set(DUPLICATED)
    revisions = _revisions(db)
    assert migration.up(db).changed == 0
    assert _revisions(db) == revisions

    # Once the duplicate has another name, the next start creates the index.
    cultivar = next(row for row in db.collection("cultivars").all() if row["name"] == " EINS ")
    db.collection("cultivars").delete(cultivar)
    assert "cultivars" not in col.ensure_catalogue_identity_indexes(db)
    before.pop(cultivar["_id"])

    migration.down(db)

    assert _rows(db) == before
    assert _indexed(db) == set()
    held = [row for name in NATURAL_KEYS for row in db.collection(name).all()]
    assert not [row["_id"] for row in held if IDENTITY_FIELD in row or SHIPPED_FIELD in row]
    assert migration.down(db).changed == 0
