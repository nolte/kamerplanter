"""ArangoDB side of the duplicated shared catalogue rows (F-55, #3393)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.enums import SharedCatalogue
from app.common.exceptions import CatalogueEntryInUseError, CatalogueEntryNotDuplicatedError, NotFoundError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.catalogue_identity import document_loader
from app.data_access.arango.collection_entity_names import COLLECTION_ENTITY_MODELS, entity_name_for_collection
from app.data_access.arango.graph_edges import edges_touching, remove_edges
from app.data_access.arango.query_builder import aql_field
from app.data_access.arango.species_phases import phase_names_of_species
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.transactions import StreamTransaction, stream_transaction
from app.domain.engines.catalogue_identity import (
    IDENTITY_FIELD,
    NATURAL_KEYS,
    SHIPPED_FIELD,
    describe,
    shared_identity,
    spoken_parts,
)
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.tenant_export_engine import TenantExportEngine
from app.domain.interfaces.catalogue_duplicate_repository import ICatalogueDuplicateRepository
from app.domain.models.catalogue_duplicate import CatalogueDuplicateGroup, CatalogueDuplicateRow

#: Stored on every row or computed: no difference a person decides by. References (``*_key``) are left out as well.
_NOT_COMPARED: Final = frozenset({"created_at", "updated_at", IDENTITY_FIELD, SHIPPED_FIELD})

#: What hangs on a row in the catalogue, counted for the list: catalogue -> (collection, field).
_DEPENDENTS: Final[dict[str, tuple[str, str]]] = {
    col.PHASE_SEQUENCES: (col.PHASE_SEQUENCE_ENTRIES, "phase_sequence_key"),
    col.LIFECYCLE_CONFIGS: (col.GROWTH_PHASES, "lifecycle_key"),
    col.NUTRIENT_PLANS: (col.NUTRIENT_PLAN_PHASE_ENTRIES, "plan_key"),
    col.WORKFLOW_PHASES: (col.TASK_TEMPLATES, "workflow_phase_key"),
}

#: The children of a growth phase, by the fields that name it, with the edge that shares one between phases.
_PHASE_CHILDREN: Final = (
    (col.REQUIREMENT_PROFILES, ("phase_key",), col.REQUIRES_PROFILE),
    (col.NUTRIENT_PROFILES, ("phase_key",), col.USES_NUTRIENTS),
    (col.PHASE_TRANSITION_RULES, ("from_phase_key", "to_phase_key"), col.GOVERNED_BY),
)

_GROUPS = f"""
FOR doc IN @@collection
  FILTER doc.{aql_field(IDENTITY_FIELD)} != null
  COLLECT identity = doc.{aql_field(IDENTITY_FIELD)} INTO held = doc
  FILTER LENGTH(held) > 1
  SORT identity
  RETURN (FOR row IN held SORT DATE_TIMESTAMP(row.created_at), row._key RETURN row)
"""

_COUNT = """
FOR doc IN @@collection
  FILTER doc[@field] IN @keys
  COLLECT key = doc[@field] WITH COUNT INTO total
  RETURN { key, total }
"""

#: The species and name of growth phases, read before they go.
_NAMED_PHASES = f"""
FOR phase IN {col.GROWTH_PHASES}
  FILTER phase._key IN @keys
  LET lifecycle = DOCUMENT("{col.LIFECYCLE_CONFIGS}", phase.lifecycle_key)
  FILTER lifecycle != null
  RETURN {{ species_key: lifecycle.species_key, name: phase.name }}
"""

#: Those of ``@phases`` whose species has no phase of that name any more.
#: Bound with an empty ``@tenant_key``: the species of a shared row is a shared one.
_LOST_PHASES = f"""
FOR gone IN @phases
  {phase_names_of_species("gone.species_key")}
  FILTER gone.name NOT IN phase_names
  RETURN gone
"""

#: The rows that name one of the lost phases by its name: a garden's own targets (REQ-003 §3a) and control profiles
#: (F-60), and the dormant tasks that wait for the phase, by the rule of ``get_dormant_tasks_for_phase``. The watering
#: days of cultivars are read by ``ArangoSpeciesRepository.cultivars_watered_by_phase``. Every other field that
#: holds a phase name is decided in ``tests/unit/guards/test_phase_name_references_are_decided.py``.
_ROWS_NAMING_PHASE = f"""
FOR gone IN @phases
  FOR id IN UNION_DISTINCT(
    (FOR target IN {col.GARDEN_PHASE_TARGETS}
      FILTER target.species_key == gone.species_key AND target.phase_name == gone.name
      RETURN target._id),
    (FOR profile IN {col.PHASE_CONTROL_PROFILES}
      FILTER profile.species_key == gone.species_key AND profile.phase_name == gone.name
      RETURN profile._id),
    (FOR task IN {col.TASKS}
      FILTER task.status == "dormant" AND task.entity_type == "plant_instance"
      FILTER (task.trigger_phase_override == null ? task.trigger_phase : task.trigger_phase_override) == gone.name
      LET plant = DOCUMENT("{col.PLANT_INSTANCES}", task.entity_key)
      FILTER plant != null AND plant.removed_on == null AND plant.species_key == gone.species_key
      RETURN task._id)
  )
    RETURN DISTINCT id
"""


class _CatalogueRows(BaseArangoRepository[Any]):
    """The rows of one of the catalogues, for a write of the name alone."""

    def rename(self, key: str, field: str, name: str) -> None:
        self._update_doc_fields(key, {field: name})


class ArangoCatalogueDuplicateRepository(ICatalogueDuplicateRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    # ── List ──────────────────────────────────────────────────────────

    def list_groups(self) -> list[CatalogueDuplicateGroup]:
        load = document_loader(self._db)
        found: list[CatalogueDuplicateGroup] = []
        for catalogue in SharedCatalogue:
            declared = NATURAL_KEYS[catalogue]
            groups: list[list[dict[str, Any]]] = list(
                cast(Cursor, self._db.aql.execute(_GROUPS, bind_vars={"@collection": catalogue.value}))
            )
            dependents = self._dependents(catalogue, [row["_key"] for rows in groups for row in rows])
            for rows in groups:
                parts = spoken_parts(catalogue, rows[0], load)
                differing = _differing_fields(rows)
                found.append(
                    CatalogueDuplicateGroup(
                        catalogue=catalogue,
                        label=describe(parts),
                        label_parts=parts,
                        resolved_by=declared.resolved_by,
                        rows=[_listed(row, declared.name_field, dependents, differing) for row in rows],
                    )
                )
        return found

    def _dependents(self, catalogue: SharedCatalogue, keys: list[str]) -> dict[str, int] | None:
        if catalogue not in _DEPENDENTS:
            return None
        collection, field = _DEPENDENTS[catalogue]
        rows = (
            list(
                cast(
                    Cursor,
                    self._db.aql.execute(_COUNT, bind_vars={"@collection": collection, "field": field, "keys": keys}),
                )
            )
            if keys
            else []
        )
        return {row["key"]: row["total"] for row in rows}

    # ── Rename ────────────────────────────────────────────────────────

    def rename(self, catalogue: SharedCatalogue, key: str, name: str) -> None:
        field = NATURAL_KEYS[catalogue].name_field
        if field is None:
            raise ValueError(f"'{catalogue}' has no name to change")
        load = document_loader(self._db)
        self._shared_row(catalogue, load(catalogue, key), key, load)
        _CatalogueRows(self._db, catalogue.value, COLLECTION_ENTITY_MODELS[catalogue]).rename(key, field, name)

    @staticmethod
    def _shared_row(catalogue: SharedCatalogue, row: Mapping[str, Any] | None, key: str, load: Any) -> str:
        """The identity of the row; a garden's row answers like a missing one."""
        identity = shared_identity(catalogue, row, load) if row is not None else None
        if identity is None:
            raise NotFoundError(entity_name_for_collection(catalogue), key)
        return identity

    # ── Remove ────────────────────────────────────────────────────────

    def remove(self, catalogue: SharedCatalogue, key: str) -> None:
        """One transaction: check, count and removal see the same rows, and two removals of one name do not overlap.

        A reference a garden writes while this runs is not seen (snapshot), as with every other delete here.
        """
        entity = entity_name_for_collection(catalogue)
        with_phases = catalogue in (SharedCatalogue.LIFECYCLE_CONFIGS, SharedCatalogue.GROWTH_PHASES)
        vertices = [catalogue.value, *([col.GROWTH_PHASES] if catalogue == SharedCatalogue.LIFECYCLE_CONFIGS else [])]
        edges = {edge for vertex in vertices for edge, _field in edges_touching(vertex)}
        children = [name for name, _fields, _edge in _PHASE_CHILDREN] if with_phases else []
        written = sorted({*edges, *children, col.GROWTH_PHASES, col.WORKFLOW_TEMPLATES})
        # ``allow_implicit``: a reference is looked for in every collection that can hold one, the parents of a row too.
        with stream_transaction(
            self._db, write=written, exclusive=[catalogue.value], entity=entity, allow_implicit=True
        ) as txn:

            def load(collection: str, row_key: str) -> dict[str, Any] | None:
                query = "RETURN DOCUMENT(@@collection, @key)"
                row: dict[str, Any] | None = list(
                    txn.aql.execute(query, bind_vars={"@collection": collection, "key": row_key})
                )[0]
                return row

            identity = self._shared_row(catalogue, load(catalogue, key), key, load)
            same = f"FOR d IN @@c FILTER d.{aql_field(IDENTITY_FIELD)} == @identity AND d._key != @key LIMIT 1 RETURN 1"
            if not list(txn.aql.execute(same, bind_vars={"@c": catalogue.value, "identity": identity, "key": key})):
                raise CatalogueEntryNotDuplicatedError(entity)

            targets = {catalogue.value: [key]}
            if catalogue == SharedCatalogue.LIFECYCLE_CONFIGS:
                targets[col.GROWTH_PHASES] = list(
                    txn.aql.execute(
                        "FOR p IN @@phases FILTER p.lifecycle_key == @key RETURN p._key",
                        bind_vars={"@phases": col.GROWTH_PHASES, "key": key},
                    )
                )
            referring = {found for name, keys in targets.items() for found in self._garden_references(txn, name, keys)}
            phases = list(txn.aql.execute(_NAMED_PHASES, bind_vars={"keys": targets.get(col.GROWTH_PHASES, [])}))
            self._remove(txn, targets)
            # Some rows name a phase by its name: only what is left tells whether they lose it. Raising
            # here undoes the removal.
            lost = list(txn.aql.execute(_LOST_PHASES, bind_vars={"phases": phases, "tenant_key": ""}))
            if lost:
                referring.update(txn.aql.execute(_ROWS_NAMING_PHASE, bind_vars={"phases": lost}))
                referring.update(ArangoSpeciesRepository.cultivars_watered_by_phase(txn, lost))
            if referring:
                raise CatalogueEntryInUseError(entity, len(referring))

    def _garden_references(self, txn: StreamTransaction, target: str, keys: Sequence[str]) -> set[str]:
        """The ids of the rows a garden owns that name one of the rows, by a field or by an edge."""
        found: set[str] = set()
        for entry in TenantErasureEngine.INVENTORY:
            paths = [
                path
                for path, reference in TenantExportEngine.references_of(entry.collection).items()
                if target in reference.targets or target in reference.by_value.values()
            ]
            if not paths or not self._db.has_collection(entry.collection):
                continue
            # The rows a garden owns; a catalogue shared with the gardens holds the platform's rows beside them.
            owned = 'FILTER doc.tenant_key NOT IN [null, ""]' if self._is_shared(entry.collection) else ""
            named = " OR ".join(f"LENGTH(INTERSECTION(@keys, {_values(path)})) > 0" for path in paths)
            query = f"FOR doc IN @@collection {owned} FILTER {named} RETURN doc._id"
            found.update(txn.aql.execute(query, bind_vars={"@collection": entry.collection, "keys": list(keys)}))
        ids = [f"{target}/{key}" for key in keys]
        for edge, field in edges_touching(target):
            other = "_to" if field == "_from" else "_from"
            query = f"""
            FOR e IN @@edge
              FILTER e.{aql_field(field)} IN @ids
              LET holder = PARSE_IDENTIFIER(e.{aql_field(other)}).collection
              FILTER holder NOT IN @catalogues
              LET row = DOCUMENT(e.{aql_field(other)})
              FILTER row != null
              FILTER holder NOT IN @hybrid OR row.tenant_key NOT IN [null, ""]
              RETURN row._id
            """
            bind_vars = {
                "@edge": edge,
                "ids": ids,
                "catalogues": sorted(TenantExportEngine.global_catalogues()),
                "hybrid": sorted(TenantExportEngine.HYBRID_CATALOGUES),
            }
            found.update(txn.aql.execute(query, bind_vars=bind_vars))
        return found

    @staticmethod
    def _is_shared(collection: str) -> bool:
        return collection in TenantExportEngine.HYBRID_CATALOGUES

    def _remove(self, txn: StreamTransaction, targets: Mapping[str, Sequence[str]]) -> None:
        phases = targets.get(col.GROWTH_PHASES, [])
        linked = {
            child: list(
                txn.aql.execute(
                    "FOR e IN @@edge FILTER e._from IN @ids RETURN e._to",
                    bind_vars={"@edge": edge, "ids": [f"{col.GROWTH_PHASES}/{key}" for key in phases]},
                )
            )
            for child, _fields, edge in _PHASE_CHILDREN
            if phases
        }
        for collection, keys in targets.items():
            ids = [f"{collection}/{key}" for key in keys]
            for edge, field in edges_touching(collection):
                remove_edges(txn, edge, field, ids)
        for child, fields, edge in _PHASE_CHILDREN if phases else ():
            named = " OR ".join(f"c.{aql_field(field)} IN @phases" for field in fields)
            # A profile another phase points at stays with that phase.
            txn.aql.execute(
                f"""
                FOR c IN @@child
                  FILTER c._id IN @linked OR {named}
                  FILTER LENGTH(FOR e IN @@edge FILTER e._to == c._id LIMIT 1 RETURN 1) == 0
                  REMOVE c IN @@child
                """,
                bind_vars={"@child": child, "@edge": edge, "linked": linked[child], "phases": list(phases)},
            )
        if col.LIFECYCLE_CONFIGS in targets:
            # A shared care plan names the lifecycle it was generated from.
            txn.aql.execute(
                "FOR w IN @@plans FILTER w.lifecycle_key IN @keys UPDATE w WITH { lifecycle_key: null } IN @@plans",
                bind_vars={"@plans": col.WORKFLOW_TEMPLATES, "keys": list(targets[col.LIFECYCLE_CONFIGS])},
            )
        for collection, keys in targets.items():
            txn.aql.execute(
                "FOR k IN @keys REMOVE k IN @@collection", bind_vars={"@collection": collection, "keys": list(keys)}
            )


def _values(path: str) -> str:
    """The AQL expression for every value at a dotted path; lists on the way are walked."""
    expression = "[doc]"
    for segment in path.split("."):
        expression = f"FLATTEN({expression}[*].{aql_field(segment)})"
    return expression


def _listed(
    row: dict[str, Any], name_field: str | None, dependents: dict[str, int] | None, differing: list[str]
) -> CatalogueDuplicateRow:
    return CatalogueDuplicateRow(
        key=row["_key"],
        name=row.get(name_field) if name_field else None,
        created_at=row.get("created_at"),
        dependents=None if dependents is None else dependents.get(row["_key"], 0),
        differences={field: row.get(field) for field in differing},
    )


def _compared(field: str) -> bool:
    """Whether a difference in the field says something to a person: no internal field and no key."""
    return field not in _NOT_COMPARED and not field.startswith("_") and not field.endswith(("_key", "_keys"))


def _differing_fields(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    stored: set[str] = {field for row in rows for field in row}
    fields: list[str] = sorted(stored)
    return [
        field
        for field in fields
        if _compared(field) and any(_stated(row, field) != _stated(rows[0], field) for row in rows[1:])
    ]


def _stated(row: Mapping[str, Any], field: str) -> Any:
    """The value; an empty text or list says as little as a missing field."""
    value = row.get(field)
    return None if value in ("", [], {}) else value
