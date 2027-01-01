"""#3510 - every reference into a shared template or nutrient plan is the past's or the present's, by decision.

An import empties a link of the past and refuses for everything else. A new field or edge that names one of these
catalogues would refuse silently; here it fails until somebody says which of the two it is. Read from the models of
every exported collection and from the named graph, so neither table can be forgotten or go stale.

Not seen: a reference declared ``opaque``, and a field no model declares.
"""

from __future__ import annotations

from collections.abc import Iterable

import pytest
from pydantic import BaseModel, TypeAdapter

from app.data_access.arango.collections import GRAPH_EDGE_DEFINITIONS
from app.domain.engines.tenant_document_check import DOCUMENT_MODELS, UNCHECKED_MODELS
from app.domain.engines.tenant_export_engine import TenantExportEngine
from app.domain.engines.tenant_past_references import (
    CURRENT_EDGES,
    CURRENT_FIELDS,
    PAST_CATALOGUES,
    PAST_EDGES,
    PAST_FIELDS,
)
from tests.unit.guards.test_tenant_export_covers_the_inventory import reference_paths


def _fields_into_the_catalogues(collection: str, models: Iterable[type[BaseModel]]) -> set[tuple[str, str]]:
    declared = TenantExportEngine.references_of(collection)
    found: set[tuple[str, str]] = set()
    for model in models:
        # ``recurring_task_templates`` is no ``*_key``: the declared paths count as well as the key-shaped ones.
        for path in reference_paths(model) | (set(model.model_fields) & set(declared)):
            reference = declared.get(path)
            if reference is None or reference.provenance:
                continue
            if PAST_CATALOGUES & {*reference.targets, *reference.by_value.values()}:
                found.add((collection, path))
    return found


def _all_fields() -> set[tuple[str, str]]:
    return {
        place
        for collection in TenantExportEngine.exported_collections()
        for place in _fields_into_the_catalogues(
            collection, (*DOCUMENT_MODELS.get(collection, ()), *UNCHECKED_MODELS.get(collection, {}))
        )
    }


def _all_ends() -> set[tuple[str, str]]:
    return {
        (definition["edge_collection"], end)
        for definition in GRAPH_EDGE_DEFINITIONS
        if definition["edge_collection"] in TenantExportEngine.IMPORTABLE_EDGES
        for end, side in (("_from", "from_vertex_collections"), ("_to", "to_vertex_collections"))
        if PAST_CATALOGUES & set(definition[side])
        and not (end == "_to" and definition["edge_collection"] in TenantExportEngine.PROVENANCE_EDGES)
    }


def test_every_field_is_decided_and_no_decision_is_stale() -> None:
    assert _all_fields() == set(PAST_FIELDS) | set(CURRENT_FIELDS)


def test_every_edge_end_is_decided_and_no_decision_is_stale() -> None:
    assert _all_ends() == set(PAST_EDGES) | set(CURRENT_EDGES)


def test_nothing_is_both_and_every_refusal_has_a_reason() -> None:
    assert set(PAST_FIELDS) & set(CURRENT_FIELDS) == set()
    assert set(PAST_EDGES) & set(CURRENT_EDGES) == set()
    assert all(reason.strip() for reason in (*CURRENT_FIELDS.values(), *CURRENT_EDGES.values()))


@pytest.mark.parametrize("field", ["nutrient_plan_key", "workflow_phase_key"])
def test_a_new_field_is_found(field: str) -> None:
    """The detector fires: a harvest that started to name a plan would have to be decided."""
    model = type("Harvest", (BaseModel,), {"__annotations__": {field: str | None}, field: None})
    assert _fields_into_the_catalogues("harvest_batches", [model]) == {("harvest_batches", field)}


def test_every_emptied_field_is_accepted_by_its_model() -> None:
    for (collection, field), rule in PAST_FIELDS.items():
        for model in DOCUMENT_MODELS[collection]:
            annotation = model.model_fields[field].annotation
            assert TypeAdapter(annotation).validate_python(rule.empty) == rule.empty, (collection, field)
