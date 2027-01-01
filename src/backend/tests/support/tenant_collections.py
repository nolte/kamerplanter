"""Which model each collection holds, and through what it belongs to a tenant.

Derived from the repositories (``scripts/arango_repository_bindings.py``) and the models. Two declarations complete it:
the hybrid catalogues, and the collections whose tenant is a parent's. ``test_tenant_scoped_reads_are_derived.py`` holds
both against the code.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.data_access.arango import collections as col
from app.domain.services.favorites_service import _TENANT_OWNED_CATALOG_COLLECTIONS
from tests.support.repo_scripts import load_repo_script

bindings = load_repo_script("arango_repository_bindings")

#: Hybrid catalogues: global seeds (``tenant_key == ""``) plus tenant rows, read
#: through the ``tenant_scope`` union. The favouritable set is held equal to the
#: models by ``test_favoritable_collections_declare_ownership.py``; cultivars are
#: added because #1090 made them tenant-ownable while ``v0038`` left the whole
#: legacy population global — the same shape, not favouritable.
#: Workflow and task templates follow the same convention (``TaskTemplate``'s
#: own comment: ``""`` is the hybrid-catalogue marker), and their reads go
#: through ``verify_tenant_read_access``, the hybrid read check.
HYBRID_CATALOGUES: frozenset[str] = frozenset(_TENANT_OWNED_CATALOG_COLLECTIONS) | {
    col.CULTIVARS,
    col.WORKFLOW_TEMPLATES,
    col.TASK_TEMPLATES,
}

#: Collections whose tenant is reachable only through a parent document, as
#: ``collection -> ((foreign-key field, parent collection), ...)``. More than one
#: pair means "exactly one of these parents" (``Sensor`` validates at most one).
#: ``locations`` and ``slots`` used to declare a ``tenant_key`` field no write path
#: filled (#1397); #2107 removed it — the site is the only document in the chain
#: that carries a tenant, and ``test_parent_scoped_models_declare_no_tenant.py``
#: holds every collection declared here to a model without the field.
#:
#: Checked both ways by :class:`TestTheParentChainsAreDeclaredOnceAndComplete`:
#: every field named here exists on the model and every parent carries a tenant,
#: and every non-tenant model with a foreign key onto a tenant-bearing collection
#: is declared here — so a new child collection cannot be forgotten.
PARENT_CHAINS: dict[str, tuple[tuple[str, str], ...]] = {
    col.MAINTENANCE_LOGS: (("tank_key", col.TANKS),),
    col.MAINTENANCE_SCHEDULES: (("tank_key", col.TANKS),),
    col.TANK_STATES: (("tank_key", col.TANKS),),
    col.TANK_FILL_EVENTS: (("tank_key", col.TANKS),),
    col.CARE_PROFILES: (("plant_key", col.PLANT_INSTANCES),),
    col.CARE_CONFIRMATIONS: (("plant_key", col.PLANT_INSTANCES),),
    col.HARVEST_OBSERVATIONS: (("plant_key", col.PLANT_INSTANCES),),
    col.PHASE_HISTORIES: (("plant_instance_key", col.PLANT_INSTANCES),),
    col.QUALITY_ASSESSMENTS: (("batch_key", col.HARVEST_BATCHES),),
    col.YIELD_METRICS: (("batch_key", col.HARVEST_BATCHES),),
    col.DRYING_PROGRESS: (("batch_key", col.POST_HARVEST_BATCHES),),
    col.STORAGE_OBSERVATIONS: (("batch_key", col.POST_HARVEST_BATCHES),),
    col.MOLD_ALERTS: (("batch_key", col.POST_HARVEST_BATCHES),),
    col.BURPING_EVENTS: (("batch_key", col.POST_HARVEST_BATCHES),),
    col.NUTRIENT_PLAN_PHASE_ENTRIES: (("plan_key", col.NUTRIENT_PLANS),),
    col.SENSORS: (("tank_key", col.TANKS), ("site_key", col.SITES), ("location_key", col.LOCATIONS)),
    col.LOCATIONS: (("site_key", col.SITES),),
    col.SLOTS: (("location_key", col.LOCATIONS),),
    # REQ-053 §20.4 (E-01): a garden object belongs to its site like a location does.
    col.GARDEN_OBJECTS: (("site_key", col.SITES),),
    col.TASK_COMMENTS: (("task_key", col.TASKS),),
    col.TASK_AUDIT_ENTRIES: (("task_key", col.TASKS),),
    # ``entity_key`` is polymorphic over ``entity_type`` — every target owns it.
    col.WORKFLOW_EXECUTIONS: (
        ("entity_key", col.PLANT_INSTANCES),
        ("entity_key", col.LOCATIONS),
        ("entity_key", col.TANKS),
        ("entity_key", col.PLANTING_RUNS),
    ),
}


@dataclass
class Placement:
    #: collection -> model identities ``(module, name)`` bound to it
    collection_models: dict[str, set[tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))
    tenant_models: set[tuple[str, str]] = field(default_factory=set)
    #: collection -> ("own" | "hybrid" | "parent")
    tenant_collections: dict[str, str] = field(default_factory=dict)
    unplaceable_by_hand: list[str] = field(default_factory=list)


def place_models(classes: dict[str, Any], fields: dict[tuple[str, str], set[str]]) -> Placement:
    """*classes* and *fields* as ``repository_classes(include_plain=True)`` and ``model_fields`` answer them."""
    placed = Placement()
    # Model identity per binding, resolved through the repository's own imports.
    for repo in classes.values():
        pairs = []
        if repo.model and repo.collection:
            pairs.append((repo.model, repo.collection))
        for attribute, model in repo.attribute_models.items():
            pairs.append((model, repo.attributes[attribute]))
        for model, collection in pairs:
            module = repo.imports.get(model)
            if module is not None and (module, model) in fields:
                placed.collection_models[collection].add((module, model))

    # Models the repositories write without a ``BaseArangoRepository[M]`` binding,
    # placed by the same declaration the privacy inventory reads (#1700).
    for model, collection in bindings.MODEL_COLLECTIONS_BY_HAND.items():
        defined = [ident for ident in fields if ident[1] == model]
        if len(defined) == 1:
            placed.collection_models[collection].add(defined[0])
        else:
            placed.unplaceable_by_hand.append(f"{model}: {len(defined)} definitions")

    for collection, models in placed.collection_models.items():
        if any("tenant_key" in fields[m] for m in models):
            placed.tenant_models |= {m for m in models if "tenant_key" in fields[m]}
            placed.tenant_collections[collection] = "hybrid" if collection in HYBRID_CATALOGUES else "own"
    for collection in HYBRID_CATALOGUES:
        placed.tenant_collections[collection] = "hybrid"
    for collection in PARENT_CHAINS:
        placed.tenant_collections[collection] = "parent"
    return placed


def application_placement(app_root: Path) -> Placement:
    constants = bindings.collection_constants(app_root)
    classes = bindings.repository_classes(app_root, constants, include_plain=True)
    return place_models(classes, bindings.model_fields(app_root))
