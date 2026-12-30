"""#3472 — which species names a sync hands to an external source, over a real ArangoDB.

Drives the real engine with the real repositories on both paths (daily incremental and
weekly full) and records what the adapter receives. Existing enrichment data of a
user's species must survive the runs unchanged.
"""

from __future__ import annotations

import pytest
from arango import ArangoClient

from app.domain.interfaces.external_source_adapter import ExternalSourceAdapter
from app.domain.models.enrichment import ExternalSpeciesData
from tests.support.arango_integration import ARANGO_PASSWORD, ARANGO_URL, ARANGO_USERNAME, run_database_name

pytestmark = pytest.mark.usefixtures("arango_db")

_DB_NAME = run_database_name("enrich_scope")
SOURCE = "recorder"

#: key → (stored ownership / provenance fields, already mapped)
_SPECIES: dict[str, tuple[dict[str, str], bool]] = {
    "global": ({"tenant_key": "", "origin": "system"}, False),
    "globalNoFields": ({}, False),
    "globalMapped": ({"tenant_key": "", "origin": "enrichment"}, True),
    "tenantOwn": ({"tenant_key": "tenant-a", "origin": "tenant"}, False),
    "tenantOwnMapped": ({"tenant_key": "tenant-a", "origin": "tenant"}, True),
    "legacyUser": ({"tenant_key": "", "origin": "tenant"}, False),
    "legacyImport": ({"tenant_key": "", "origin": "import"}, False),
    "oldCsvImport": ({"tenant_key": "", "origin": "system"}, False),
    "shippedAsTenant": ({"tenant_key": "", "origin": "tenant"}, False),
}

#: Rows whose name the seed files carry. ``tenantOwn`` ships as a name, but its row belongs to a garden.
_SHIPPED = {"global", "globalNoFields", "globalMapped", "shippedAsTenant", "tenantOwn", "tenantOwnMapped"}


def _name(key: str) -> str:
    """A valid binomial for the row: the enrichment writes through the ``Species`` model."""
    return f"Planta {key.lower()}"


class RecordingAdapter(ExternalSourceAdapter):
    source_key = SOURCE

    def __init__(self) -> None:
        self.sent: list[str] = []

    def search_species(self, query: str) -> list[ExternalSpeciesData]:
        self.sent.append(query)
        return [ExternalSpeciesData(external_id="1", scientific_name=query, description="from outside")]

    def get_species_by_id(self, external_id: str) -> ExternalSpeciesData | None:
        return None

    def get_species_list(self, page: int = 1, per_page: int = 30) -> tuple[list[ExternalSpeciesData], int]:
        return [], 0


@pytest.fixture
def db():
    from app.config.settings import Settings
    from app.data_access.arango import collections as col
    from app.data_access.arango.connection import ArangoConnection

    conn = ArangoConnection(Settings(arangodb_database=_DB_NAME))
    database = conn.connect()
    col.ensure_collections(database)
    for key, (fields, mapped) in _SPECIES.items():
        database.collection(col.SPECIES).insert(
            {"_key": key, "scientific_name": _name(key), "scientific_name_normalized": _name(key).lower(), **fields}
        )
        if mapped:
            database.collection(col.EXTERNAL_MAPPINGS).insert(
                {
                    "_key": f"m-{key}",
                    "internal_collection": "species",
                    "internal_key": key,
                    "source_key": SOURCE,
                    "external_id": "old",
                    "field_mappings": {},
                    "checksum": "old",
                }
            )
    yield database

    sysdb = ArangoClient(hosts=ARANGO_URL).db("_system", username=ARANGO_USERNAME, password=ARANGO_PASSWORD)
    if sysdb.has_database(_DB_NAME):
        sysdb.delete_database(_DB_NAME)
    conn.close()


def _engine(db):
    from app.data_access.arango.enrichment_repository import ArangoExternalMappingRepository, ArangoSyncRunRepository
    from app.data_access.arango.species_repository import ArangoSpeciesRepository
    from app.domain.engines.enrichment_engine import EnrichmentEngine

    return EnrichmentEngine(
        ArangoSpeciesRepository(db),
        ArangoExternalMappingRepository(db),
        ArangoSyncRunRepository(db),
        is_shipped=lambda name: name in {_name(key) for key in _SHIPPED},
    )


@pytest.mark.parametrize(
    ("full_sync", "expected"),
    [
        (False, {"global", "globalNoFields", "shippedAsTenant"}),
        (True, {"global", "globalNoFields", "globalMapped", "shippedAsTenant"}),
    ],
)
def test_only_shipped_species_reach_the_source(db, full_sync: bool, expected: set[str]) -> None:
    from app.data_access.arango import collections as col

    before = {key: db.collection(col.SPECIES).get(key) for key in _SPECIES if key not in expected}
    adapter = RecordingAdapter()

    run = _engine(db).sync_source(adapter, full_sync=full_sync)

    assert set(adapter.sent) == {_name(key) for key in expected}
    assert run.errors == []
    # Shipped species are enriched as before …
    assert db.collection(col.SPECIES).get("global")["description"] == "from outside"
    # … and nothing of the others is touched, neither the species nor its stored mapping.
    assert {key: db.collection(col.SPECIES).get(key) for key in before} == before
    assert db.collection(col.EXTERNAL_MAPPINGS).get("m-tenantOwnMapped")["checksum"] == "old"
