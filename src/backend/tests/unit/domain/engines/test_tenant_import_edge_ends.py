"""F-62 (#3393) - which ends an edge of a garden archive may have, over every edge definition of the named graph.

An archive is untrusted. An edge that starts at a shared row is read as part of that row in every garden, so it takes a
decision per edge collection; an edge between collections the graph does not connect is no edge of the app at all.
"""

from __future__ import annotations

from itertools import product

import pytest

from app.data_access.arango.collections import GRAPH_EDGE_DEFINITIONS
from app.domain.engines.tenant_export_engine import TenantArchiveError, TenantExportEngine
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.models.tenant_export import TenantArchive

SOURCE, TARGET = "ten-src", "ten-new"
DECLARED = {
    str(edge["edge_collection"]): (frozenset(edge["from_vertex_collections"]), frozenset(edge["to_vertex_collections"]))
    for edge in GRAPH_EDGE_DEFINITIONS
}
_SHARED = TenantExportEngine.global_catalogues() | TenantExportEngine.HYBRID_CATALOGUES
_CARRIED = set(TenantExportEngine.exported_collections()) | {"tenants"}

#: The edges a shared row may start, written out here: another one is a decision, not a declaration.
_FROM_SHARED = {
    "has_cultivar",
    "compatible_with",
    "incompatible_with",
    "fert_incompatible",
    "has_stock",
    "mixed_into",
}


def _owners(collection: str) -> list[str]:
    """Who a row of *collection* can belong to, as an archive may claim it."""
    return [
        *(["own"] if collection in _CARRIED else []),
        *(["shared"] if collection in _SHARED else []),
        "other-garden",
        "unknown",
    ]


#: Every importable edge, every pair of collections it connects, every pair of owners.
_MATRIX = [
    (name, start, start_owner, end, end_owner)
    for name, (starts, ends) in sorted(DECLARED.items())
    if name in TenantExportEngine.IMPORTABLE_EDGES
    for start, end in product(sorted(starts), sorted(ends))
    for start_owner, end_owner in product(_owners(start), _owners(end))
]


def _document_id(collection: str, owner: str) -> str:
    return f"tenants/{SOURCE}" if (collection, owner) == ("tenants", "own") else f"{collection}/{owner}"


def _engine(name: str, edge: dict[str, str]) -> TenantImportEngine:
    collections = {edge[end].partition("/")[0] for end in ("_from", "_to")} - {"tenants"}
    archive = TenantArchive(
        format="kamerplanter-tenant-export/2",
        source_tenant_key=SOURCE,
        source_migration="9999",
        tenant={"name": "Garden", "slug": "garden"},
        collections={collection: [{"_key": "own"}] for collection in collections if collection in _CARRIED},
        edges={name: [edge]},
    )
    return TenantImportEngine(archive, target_tenant_key=TARGET, member_accounts={})


@pytest.mark.parametrize(("name", "start", "start_owner", "end", "end_owner"), _MATRIX)
def test_an_edge_is_written_only_where_it_changes_nobody_elses_row(name, start, start_owner, end, end_owner) -> None:
    edge = {"_from": _document_id(start, start_owner), "_to": _document_id(end, end_owner)}
    engine = _engine(name, edge)
    # The catalogue check finds the shared rows by name; another garden's and an unknown one it refuses or clears.
    here = {f"{collection}/shared": "here" for collection in (start, end) if collection in _SHARED}
    try:
        engine.validate_edge_ends(DECLARED)
        written = engine.remap_edge(name, edge, catalogue=here)
    except TenantArchiveError as refused:
        assert refused.code in ("IMPORT_FORMAT_UNSUPPORTED", "IMPORT_FORMAT_OUTDATED")
        written = None
    else:
        assert written is not None or engine.nulled_references == 1, "left out without a word"
    # A step belongs to exactly one plan: a shared one under the plan's key is no step of it (F-61).
    both_ends = name in TenantExportEngine.OWN_SPECIES_EDGES or name == "wf_contains"
    wanted = (start_owner, end_owner) in (
        {("own", "own")}
        | (set() if both_ends else {("own", "shared")})
        | ({("shared", "own")} if name in _FROM_SHARED else set())
    )
    assert (written is not None) is wanted
    if written is not None:
        owners = {"own": None, "shared": "here"}
        for document_id, owner in ((written["_from"], start_owner), (written["_to"], end_owner)):
            collection, _, key = document_id.partition("/")
            assert key == (owners[owner] or (TARGET if collection == "tenants" else engine.mapping[collection]["own"]))


@pytest.mark.parametrize("name", sorted(TenantExportEngine.IMPORTABLE_EDGES))
def test_an_edge_between_collections_the_graph_does_not_connect_is_refused(name: str) -> None:
    starts, ends = DECLARED[name]
    wrong = next(c for c in ("harvest_batches", "sites") if c not in starts | ends)
    right = {"_from": _document_id(min(starts), "own"), "_to": _document_id(min(ends), "own")}
    _engine(name, right).validate_edge_ends(DECLARED)
    for end in ("_from", "_to"):
        edge = {**right, end: f"{wrong}/own"}
        with pytest.raises(TenantArchiveError):
            _engine(name, edge).validate_edge_ends(DECLARED)


def test_an_edge_the_seed_wrote_is_left_out_in_the_check_as_well_and_asks_for_no_fish() -> None:
    edge = {"_from": "fish_species/shared", "_to": "species/own"}
    engine = _engine("compatible_fish_plant", edge)
    assert engine.remap_edge("compatible_fish_plant", edge, catalogue={}, dry_run=True) is None
    assert engine.nulled_references == 0
    assert engine.catalogue_requirements() == {}


def test_every_edge_a_shared_row_may_start_says_why() -> None:
    assert set(TenantExportEngine.FROM_A_SHARED_ROW) == _FROM_SHARED
    assert all(reason.strip() for reason in TenantExportEngine.FROM_A_SHARED_ROW.values())
    TenantExportEngine.validate()
