"""F-36 — v0115 measured on a real ArangoDB: the scan and the guarded update.

Asserted: an empty catalogue species of the table gets its type (``tenant_key`` empty or absent), a typed one
keeps its own, a tenant's species of a listed name is never written, a species outside the table stays empty, the dry
run writes nothing, a second run writes nothing, and the migrated documents load into ``Species``.

Locally it needs a database::

    docker run -d -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_v0115_species_kc_plant_type.py -v
"""

from __future__ import annotations

import pytest
from arango import ArangoClient

from app.common.enums import KcPlantType
from app.data_access.arango import collections as col
from app.data_access.arango.collections import ensure_collections
from app.domain.models.species import Species
from app.migrations.versions.v0115_species_kc_plant_type import migration
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("the migration's scan and guarded UPDATE are AQL over a real server"),
]

_DB_NAME = run_database_name("v0115_species_kc_plant_type")


@pytest.fixture
def db():  # type: ignore[no-untyped-def]
    client = ArangoClient(hosts=ARANGO_URL)
    system = client.db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if system.has_database(_DB_NAME):
        system.delete_database(_DB_NAME)
    system.create_database(_DB_NAME)
    database = client.db(_DB_NAME, username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    ensure_collections(database)
    docs = [
        {"_key": "sp_currant", "scientific_name": "Ribes rubrum", "tenant_key": ""},
        {"_key": "sp_apple", "scientific_name": "Malus domestica", "tenant_key": ""},
        {"_key": "sp_bean", "scientific_name": "Phaseolus vulgaris"},
        {"_key": "sp_null", "scientific_name": "Fragaria x ananassa", "tenant_key": "", "kc_plant_type": None},
        {"_key": "sp_set_by_admin", "scientific_name": "Cucumis sativus", "tenant_key": "", "kc_plant_type": "herb"},
        {"_key": "sp_tenant_tomato", "scientific_name": "Solanum lycopersicum", "tenant_key": "t_a"},
        {"_key": "sp_monstera", "scientific_name": "Monstera deliciosa", "tenant_key": ""},
    ]
    for doc in docs:
        doc["scientific_name_normalized"] = doc["scientific_name"].lower()
    refused = [r for r in database.collection(col.SPECIES).insert_many(docs) if isinstance(r, Exception)]
    assert not refused, refused
    yield database
    system.delete_database(_DB_NAME)


def _types(db) -> dict[str, str | None]:  # type: ignore[no-untyped-def]
    return {doc["_key"]: doc.get("kc_plant_type") for doc in db.collection(col.SPECIES).all()}


EXPECTED = {
    "sp_currant": "berry",
    "sp_apple": "tree",
    "sp_bean": "legumes",
    "sp_null": "strawberry",
    "sp_set_by_admin": "herb",
    "sp_tenant_tomato": None,
    "sp_monstera": None,
}


def test_up_types_the_empty_catalogue_species_only(db) -> None:  # type: ignore[no-untyped-def]
    report = migration.up(db)

    assert _types(db) == EXPECTED
    assert (report.scanned, report.changed) == (6, 4)
    assert report.details["skipped_changed_since_scan"] == 0
    assert report.details["buckets"]["skipped_tenant_species"]["listed"] == ["sp_tenant_tomato"]


def test_the_migrated_documents_load(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)

    loaded = {doc["_key"]: Species(**doc).kc_plant_type for doc in db.collection(col.SPECIES).all()}

    assert loaded["sp_currant"] is KcPlantType.BERRY
    assert loaded["sp_monstera"] is None


def test_the_dry_run_writes_nothing(db) -> None:  # type: ignore[no-untyped-def]
    before = _types(db)

    report = migration.up(db, dry_run=True)

    assert _types(db) == before
    assert (report.changed, report.details["will_write"]) == (0, 4)


def test_a_second_run_writes_nothing(db) -> None:  # type: ignore[no-untyped-def]
    migration.up(db)

    again = migration.up(db)

    assert _types(db) == EXPECTED
    assert (again.scanned, again.changed) == (6, 0)
    assert set(again.details["buckets"]) == {"kept_typed", "skipped_tenant_species"}


def test_the_update_itself_refuses_a_typed_and_a_tenant_species(db) -> None:  # type: ignore[no-untyped-def]
    """The guard against a writer between scan and write lives in the UPDATE, so it is measured there."""
    written = migration._apply(db, ["sp_currant", "sp_set_by_admin", "sp_tenant_tomato"], "berry")

    assert written == 1
    types = _types(db)
    assert (types["sp_currant"], types["sp_set_by_admin"], types["sp_tenant_tomato"]) == ("berry", "herb", None)
