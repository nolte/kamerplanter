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
    # A CSV import before #1110 is stored exactly like a shipped row; only the name tells them apart.
    _species("s6", "Old CSV import", "", DataOrigin.SYSTEM),
    # v0006 did not read adventskalender.yaml: old installations carry shipped species as ``tenant``.
    _species("s7", "Shipped but marked tenant", "", DataOrigin.TENANT),
    # The name ships, the row belongs to a garden.
    _species("s8", "Shipped name of a tenant", "tenant-a", DataOrigin.TENANT),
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
    mappings = MagicMock()
    mappings.find_unmapped_species.return_value = [
        {"_key": s.key, "scientific_name": s.scientific_name} for s in SPECIES if s.key in ("s1", "s6")
    ]
    return EnrichmentEngine(CatalogueRepo(), mappings, runs, is_shipped=lambda name: name.startswith("Shipped"))


def test_the_incremental_sync_skips_a_name_that_does_not_ship(engine):
    adapter = RecordingAdapter()

    run = engine.sync_source(adapter, full_sync=False)

    assert adapter.sent == ["Shipped one"]
    assert run.errors == []


def test_the_full_sync_sends_shipped_species_only(engine):
    adapter = RecordingAdapter()

    run = engine.sync_source(adapter, full_sync=True, triggered_by=SyncTrigger.CELERY_SCHEDULE)

    assert adapter.sent == ["Shipped one", "Shipped enriched", "Shipped but marked tenant"]
    # A species that is not part of the sync is not a failure of the sync either.
    assert run.errors == []
    assert run.total_processed == 3


def test_the_sync_an_admin_starts_follows_the_same_rule(engine):
    adapter = RecordingAdapter()
    service = EnrichmentService(MagicMock(), MagicMock(), MagicMock(), engine)

    with patch("app.domain.services.enrichment_service.AdapterRegistry") as registry:
        registry.get.return_value = adapter
        service.trigger_sync("recorder", full_sync=True)

    assert adapter.sent == ["Shipped one", "Shipped enriched", "Shipped but marked tenant"]


def test_the_candidates_of_the_incremental_sync_are_filtered_in_the_query():
    db = MagicMock()
    db.aql.execute.return_value = iter([])

    ArangoExternalMappingRepository(db).find_unmapped_species("gbif")

    query = db.aql.execute.call_args.args[0]
    bind_vars = db.aql.execute.call_args.kwargs["bind_vars"]
    assert 's.tenant_key == @tenant_key OR s.tenant_key == "" OR s.tenant_key == null' in query
    assert "origin" not in query  # the seed names decide, in the engine
    assert bind_vars["tenant_key"] == ""


def test_every_seed_file_that_creates_species_is_part_of_the_shipped_names():
    from app.domain.calculators.scientific_name import normalize_scientific_name
    from app.migrations.shipped_species import shipped_species_names
    from app.migrations.yaml_loader import SEED_DATA_DIR, load_yaml_path

    creating = [p for p in SEED_DATA_DIR.glob("*.yaml") if "\nnew_species:" in "\n" + p.read_text(encoding="utf-8")]
    assert len(creating) > 5  # the scan sees the files at all
    expected = {
        normalize_scientific_name(entry["scientific_name"])
        for path in creating
        for entry in load_yaml_path(path)["new_species"]
    }

    names = shipped_species_names()

    assert expected <= names
    assert normalize_scientific_name("Solanum lycopersicum") in names  # species.yaml
    assert "old csv import" not in names


@pytest.mark.parametrize(
    ("name", "ships"),
    [
        ("Allium porrum", True),
        ("Beta vulgaris subsp. vulgaris", True),
        ("Brassica oleracea var. gemmifera", True),
        ("  solanum   LYCOPERSICUM ", True),
        ("Typed by a user", False),
        ("", False),
    ],
)
def test_a_name_ships_when_the_seed_files_carry_it(name, ships):
    from app.migrations.shipped_species import is_shipped_species_name

    assert is_shipped_species_name(name) is ships


def test_the_wired_engine_compares_with_the_seed_files(monkeypatch):
    from app.common import dependencies as deps
    from app.migrations.shipped_species import is_shipped_species_name

    for getter in ("get_species_repo", "get_mapping_repo", "get_sync_run_repo", "get_family_repo"):
        monkeypatch.setattr(deps, getter, MagicMock())

    assert deps.get_enrichment_engine()._is_shipped is is_shipped_species_name
