"""F-62 (#3393, REQ-056 §8.3) - every collection that hangs on a species or on what it grows by is decided.

A garden's own species travels with everything that belongs to it and is deleted with it. Two things say that a row
belongs to one: a field of its model that names a species, a life cycle, a phase, a target, a rule or a harvest
indicator, and an edge of the named graph. Both are read here, so the next collection of that kind needs an answer:

* it is in the erasure inventory: it travels, or ``TenantExportEngine.EXCLUDED`` says why not; or
* :data:`STAYS_OUT` says why it is neither.
"""

from __future__ import annotations

import importlib
import re
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from app.data_access.arango.collections import GRAPH_EDGE_DEFINITIONS
from app.data_access.arango.species_tree import BELOW_A_SPECIES, NAMED_BY_FIELD
from app.data_access.arango.species_use import SPECIES_FIELDS
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.tenant_export_engine import TenantExportEngine
from tests.support.execution_guards import find_project_root
from tests.unit.guards.test_tenant_export_covers_the_inventory import reference_paths
from tests.unit.guards.test_tenant_scoped_reads_are_derived import build_inventory

_APP = find_project_root(Path(__file__)) / "app"

#: A field that names a species or a row below one. ``internal_key`` names it beside ``internal_collection``.
_NAMES_ONE = re.compile(
    r"(?:^|_)(?:species|lifecycle(?:_config)?|phase|(?:requirement|nutrient)_profile|transition_rule|indicator"
    r"|internal)_keys?$"
)

_SHARED = "a shared catalogue row the species points at; the import finds it by its name"

#: Collections that hang on a species or a phase and are not the garden's, with the reason.
STAYS_OUT: dict[str, str] = {
    "botanical_families": _SHARED,
    "diseases": _SHARED,
    "external_mappings": "the enrichment writes one for shared species only (EnrichmentEngine)",
    "external_sources": _SHARED,
    "fish_species": _SHARED,
    "onboarding_states": "an account's wizard state; it goes with the account and never travels",
    "overwintering_profile_templates": "written by the seed alone, for shared species",
    "pests": _SHARED,
    "phase_sequences": _SHARED,
    "reference_image_jobs": "the image search runs for shared species only; a garden's answers 404 there (#2173)",
    "starter_kits": "written by the seed alone, for shared species",
    "users": "favourites are the account's and go with it",
}


#: Fields that name a species or a row below one and have no target in ``TenantExportEngine.references_of``, because the
#: archive does not carry them: what the field names, or why it names nothing of a garden's.
WITHOUT_A_DECLARED_TARGET: dict[tuple[str, str], str] = {
    ("external_mappings", "internal_key"): "nothing: a mapping is written for shared species only (EnrichmentEngine)",
    # An undo puts the run and its plants back into these, so they keep the phase. Mostly the closed history entry
    # names it as well, but a run or plant without one has nothing else.
    ("phase_histories", "run_transition.plants.previous_phase_key"): "growth_phases",
    ("phase_histories", "run_transition.previous_phase_key"): "growth_phases",
}

#: Fields whose name says species and which name a fish (REQ-026).
_FISH = {("fish_stocks", "species_key")}


@cache
def _naming() -> dict[str, set[str]]:
    return naming_collections(build_inventory(_APP).collection_models)


def _targets(collection: str, path: str) -> set[str] | None:
    """The collections the field may name; ``None`` when nothing declares them."""
    reference = TenantExportEngine.references_of(collection).get(path)
    if reference is not None and reference.targets:
        return set(reference.targets)
    named = WITHOUT_A_DECLARED_TARGET.get((collection, path))
    return None if named is None else {named}


@cache
def _tree() -> frozenset[str]:
    return frozenset({"species"}) | TenantExportEngine.owned_by_species()


def naming_collections(collection_models: dict[str, set[tuple[str, str]]]) -> dict[str, set[str]]:
    """``collection -> paths`` of every stored model that names a species or a row below one."""
    found: dict[str, set[str]] = {}
    for collection, classes in collection_models.items():
        for module, name in classes:
            model = getattr(importlib.import_module(module), name, None)
            if not (isinstance(model, type) and issubclass(model, BaseModel)):
                continue
            paths = {path for path in reference_paths(model) if _NAMES_ONE.search(path.rpartition(".")[2])}
            if paths:
                found.setdefault(collection, set()).update(paths)
    return found


def joined_collections(definitions: list[dict[str, object]]) -> dict[str, set[str]]:
    """``collection -> edges`` of every vertex collection an edge joins with a species or a row below one."""
    found: dict[str, set[str]] = {}
    for definition in definitions:
        ends = set(definition["from_vertex_collections"]), set(definition["to_vertex_collections"])  # type: ignore[call-overload]
        for one, other in (ends, ends[::-1]):
            if one & _tree():
                for collection in other:
                    found.setdefault(collection, set()).add(str(definition["edge_collection"]))
    return found


@cache
def _hanging() -> dict[str, set[str]]:
    found = naming_collections(build_inventory(_APP).collection_models)
    for collection, edges in joined_collections(GRAPH_EDGE_DEFINITIONS).items():
        found.setdefault(collection, set()).update(f"edge {edge}" for edge in edges)
    return found


def test_every_collection_that_hangs_on_a_species_is_decided() -> None:
    inventory = {entry.collection for entry in TenantErasureEngine.INVENTORY}
    undecided = {
        collection: sorted(by)
        for collection, by in _hanging().items()
        if collection not in inventory | set(STAYS_OUT) | {TenantErasureEngine.TENANT_COLLECTION}
    }
    assert undecided == {}, "take it into the erasure inventory or say in STAYS_OUT why it is not the garden's"


def test_no_decision_is_stale() -> None:
    inventory = {entry.collection for entry in TenantErasureEngine.INVENTORY}
    assert set(STAYS_OUT) <= set(_hanging()) - inventory


def test_every_edge_between_such_rows_needs_both_ends_in_the_archive() -> None:
    """What joins a species with a row below it, or two such rows, is an own-species edge with exactly these ends."""
    below = TenantExportEngine.owned_by_species()
    between = {
        str(definition["edge_collection"]): (
            *definition["from_vertex_collections"],
            *definition["to_vertex_collections"],
        )
        for definition in GRAPH_EDGE_DEFINITIONS
        if set(definition["from_vertex_collections"]) <= _tree() and set(definition["to_vertex_collections"]) <= below
    }
    assert between == TenantExportEngine.OWN_SPECIES_EDGES


def test_every_field_that_names_a_row_below_a_species_keeps_it() -> None:
    """A garden deletes its own species: what a plant, a history or a plan still names must be known there."""
    below = TenantExportEngine.owned_by_species()
    parents = {(entry.collection, parent.field) for entry in TenantErasureEngine.INVENTORY for parent in entry.parents}
    naming = {
        (collection, path, target)
        for collection, paths in _naming().items()
        for path in paths
        for target in below & (_targets(collection, path) or set())
        if collection not in below or (collection, path) not in parents
    }
    assert naming == set(NAMED_BY_FIELD)


def test_no_field_without_a_target_is_passed_over() -> None:
    """What the archive does not carry has no declared target; the check above would not see it (L-B)."""
    inventory = {entry.collection for entry in TenantErasureEngine.INVENTORY}
    without = {
        (collection, path)
        for collection, paths in _naming().items()
        for path in paths
        if (collection in inventory or (collection, path) in WITHOUT_A_DECLARED_TARGET)
        and ((found := TenantExportEngine.references_of(collection).get(path)) is None or not found.targets)
    }
    assert without == set(WITHOUT_A_DECLARED_TARGET)


def test_every_field_that_names_a_species_says_what_its_deletion_does() -> None:
    """#3505: a garden's own species is deleted only when nothing that matters names it."""
    naming = {
        (collection, path)
        for collection, paths in _naming().items()
        for path in paths
        if path.rpartition(".")[2] == "internal_key"
        or "species" in path.rpartition(".")[2]
        or "species" in (_targets(collection, path) or set())
    }
    assert naming - _FISH == set(SPECIES_FIELDS)
    for place, field in SPECIES_FIELDS.items():
        assert field.decision in {"blocks", "goes", "cleared", "stays"}, place
        assert field.reason, place
        assert bool(field.kind) == (field.decision == "blocks"), place


def test_what_goes_with_a_species_hangs_below_it() -> None:
    below = {collection for collection, (_, parent) in BELOW_A_SPECIES.items() if parent == "species"}
    goes = {collection for (collection, _), field in SPECIES_FIELDS.items() if field.decision == "goes"}
    assert goes == below | {"garden_phase_targets"}


def test_the_derivation_sees_fields_and_edges() -> None:
    hanging = _hanging()
    assert {"species_key", "edge has_harvest_indicator"} <= hanging["harvest_indicators"]
    assert {"from_phase_key", "to_phase_key"} <= hanging["phase_transition_rules"]
    assert hanging["external_mappings"] == {"internal_key"}
    assert "edge has_phase_sequence" in hanging["phase_sequences"]
    assert len(hanging) >= 30


def test_a_new_collection_is_seen() -> None:
    """Falsification: a model with such a field and an edge to an unknown collection both surface."""
    models = {"new_rows": {("app.domain.models.harvest", "HarvestIndicator")}}
    assert naming_collections(models) == {"new_rows": {"species_key"}}
    edge = {
        "edge_collection": "new_edge",
        "from_vertex_collections": ["growth_phases"],
        "to_vertex_collections": ["new_rows"],
    }
    assert joined_collections([edge]) == {"new_rows": {"new_edge"}}
