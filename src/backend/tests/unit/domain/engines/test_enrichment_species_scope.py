"""#3472 — a sync sends the names of the shipped species only, never what a user typed in.

The adapter is a recorder: whatever it receives would have left the installation. The
AQL half of the incremental path runs against a real database in
``tests/integration/test_enrichment_species_scope.py``.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.common.enums import DataOrigin, SyncTrigger
from app.data_access.arango.enrichment_repository import ArangoExternalMappingRepository
from app.domain.engines.enrichment_engine import EnrichmentEngine
from app.domain.interfaces.external_source_adapter import ExternalSourceAdapter
from app.domain.models.enrichment import SyncRun
from app.domain.models.species import Species
from app.domain.services.enrichment_service import EnrichmentService


class RecordingAdapter(ExternalSourceAdapter):
    source_key = "recorder"

    def __init__(self) -> None:
        self.sent: list[str] = []

    def search_species(self, query: str):
        self.sent.append(query)
        return []

    def get_species_by_id(self, external_id: str):
        return None

    def get_species_list(self, page: int = 1, per_page: int = 30):
        return [], 0


def _species(key: str, name: str, tenant_key: str, origin: DataOrigin) -> Species:
    return Species(_key=key, scientific_name=name, tenant_key=tenant_key, origin=origin)


SPECIES = [
    _species("s1", "Shipped one", "", DataOrigin.SYSTEM),
    _species("s2", "Shipped enriched", "", DataOrigin.ENRICHMENT),
    _species("s3", "Private of a tenant", "tenant-a", DataOrigin.TENANT),
    # v0036 left user-created species of unknown ownership in the shared catalogue.
    _species("s4", "Private without an owner", "", DataOrigin.TENANT),
    _species("s5", "Imported without an owner", "", DataOrigin.IMPORT),
]


class CatalogueRepo:
    """Pages the catalogue with the scoping contract of ``ArangoSpeciesRepository.get_all``."""

    def get_all(self, offset=0, limit=50, *, tenant_key=None):
        rows = [s for s in SPECIES if tenant_key is None or s.tenant_key in (tenant_key, "")]
        return rows[offset : offset + limit], len(rows)


@pytest.fixture
def engine() -> EnrichmentEngine:
    runs = MagicMock()
    runs.create.side_effect = lambda run: SyncRun(**{**run.model_dump(), "_key": "run"})
    runs.update.side_effect = lambda _key, run: run
    return EnrichmentEngine(CatalogueRepo(), MagicMock(), runs)


def test_the_full_sync_sends_shipped_species_only(engine):
    adapter = RecordingAdapter()

    run = engine.sync_source(adapter, full_sync=True, triggered_by=SyncTrigger.CELERY_SCHEDULE)

    assert adapter.sent == ["Shipped one", "Shipped enriched"]
    # A species that is not part of the sync is not a failure of the sync either.
    assert run.errors == []
    assert run.total_processed == 2


def test_the_sync_an_admin_starts_follows_the_same_rule(engine):
    adapter = RecordingAdapter()
    service = EnrichmentService(MagicMock(), MagicMock(), MagicMock(), engine)

    with patch("app.domain.services.enrichment_service.AdapterRegistry") as registry:
        registry.get.return_value = adapter
        service.trigger_sync("recorder", full_sync=True)

    assert adapter.sent == ["Shipped one", "Shipped enriched"]


def test_the_candidates_of_the_incremental_sync_are_filtered_in_the_query():
    db = MagicMock()
    db.aql.execute.return_value = iter([])

    ArangoExternalMappingRepository(db).find_unmapped_species("gbif")

    query = db.aql.execute.call_args.args[0]
    bind_vars = db.aql.execute.call_args.kwargs["bind_vars"]
    assert 's.tenant_key == @tenant_key OR s.tenant_key == "" OR s.tenant_key == null' in query
    assert "s.origin NOT IN @user_origins" in query
    assert bind_vars["tenant_key"] == ""
    assert set(bind_vars["user_origins"]) == {"tenant", "import"}
