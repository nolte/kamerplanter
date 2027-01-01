"""What hangs below a species, and who uses it (F-62, #3393, REQ-056 §8.3, REQ-001 §3).

A life cycle, a phase, a target, a transition rule or a sign of ripeness names no garden: the species above it says
whose it is. Three deletions take such rows: the garden's, that of an own species and that of a single phase. All three
ask here who else uses one. The app reaches these rows in two ways, so both count: an edge of the named graph, and a
stored field. No edge leads from a plant to the phase it stands in, for one.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from typing import Any, Final, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase, TransactionDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.query_builder import aql_field
from app.data_access.arango.transactions import StreamTransaction
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine

_Database = StandardDatabase | TransactionDatabase | StreamTransaction

#: The collections below a species, a parent before its children: collection -> (field naming the parent, parent).
BELOW_A_SPECIES: Final[dict[str, tuple[str, str]]] = {
    entry.collection: (entry.parents[0].field, entry.parents[0].collection)
    for entry in TenantErasureEngine.INVENTORY
    if entry.only_through_parents
}

#: The stored fields that name such a row without being its parent: (collection, field, collection it names).
#: ``tests/unit/guards/test_what_hangs_on_a_species_is_decided.py`` derives them from the models.
NAMED_BY_FIELD: Final[tuple[tuple[str, str, str], ...]] = (
    (col.HARVEST_OBSERVATIONS, "indicator_key", col.HARVEST_INDICATORS),
    (col.PHASE_HISTORIES, "phase_key", col.GROWTH_PHASES),
    # Undoing a run transition (#3420) puts the run and its plants back into these.
    (col.PHASE_HISTORIES, "run_transition.plants.previous_phase_key", col.GROWTH_PHASES),
    (col.PHASE_HISTORIES, "run_transition.previous_phase_key", col.GROWTH_PHASES),
    (col.PHASE_TRANSITION_RULES, "to_phase_key", col.GROWTH_PHASES),
    (col.PLANT_INSTANCES, "current_phase_key", col.GROWTH_PHASES),
    (col.PLANTING_RUNS, "current_phase_key", col.GROWTH_PHASES),
    (col.PLANTING_RUNS, "lifecycle_config_key", col.LIFECYCLE_CONFIGS),
    (col.WORKFLOW_TEMPLATES, "lifecycle_key", col.LIFECYCLE_CONFIGS),
)

#: The lists on the way to a field of :data:`NAMED_BY_FIELD`.
_LISTS: Final = frozenset({"run_transition.plants"})

#: A user outside the tree is told by its collection alone: how many there are does not matter, and a phase can have
#: thousands of histories.
_LINKED_FROM = """
FOR link IN @@edge
  FILTER link._to IN @ids
  LET start = PARSE_IDENTIFIER(link._from).collection
  FILTER start IN @starts
  FILTER DOCUMENT(link._from) != null
  RETURN DISTINCT { id: link._to, by: start IN @tree ? link._from : start }
"""

#: One key after the other: only then does ArangoDB use the index of a field inside a list.
_NAMED_FROM = """
FOR key IN @keys
  FOR row IN @@collection
    FILTER {names}
    RETURN DISTINCT {{ id: CONCAT(@target, "/", key), by: @inside ? row._id : @source }}
"""

_CLEAR_STAMP = """
FOR key IN @keys
  UPDATE key WITH { tenant_key: null } IN @@collection OPTIONS { keepNull: false, ignoreErrors: true }
"""


def _names_key(path: str) -> str:
    """The AQL condition that ``row`` names ``key`` at *path*."""
    above, _, field = path.rpartition(".")
    if above in _LISTS:
        return f"key IN row.{aql_field(above)}[*].{aql_field(field)}"
    return f"row.{aql_field(path)} == key"


def edges_onto(collection: str) -> dict[str, list[str]]:
    """``edge collection -> collections it can start in`` of every named-graph edge that can end at *collection*."""
    return {
        str(definition["edge_collection"]): [str(start) for start in definition["from_vertex_collections"]]
        for definition in col.GRAPH_EDGE_DEFINITIONS
        if collection in definition["to_vertex_collections"]
    }


def read_for_users(collection: str) -> set[str]:
    """Every collection :func:`users_of` reads for rows of *collection*; a transaction has to declare them."""
    onto = edges_onto(collection)
    fields = {source for source, _field, target in NAMED_BY_FIELD if target == collection}
    return {*onto, *(start for starts in onto.values() for start in starts), *fields}


def users_of(db: _Database, ids: Iterable[str]) -> dict[str, set[str]]:
    """``row id -> who uses it``: ids of species and rows below one, for everything else the collection's name.

    One query per edge or field and collection, whatever the number of rows.
    """
    tree = [col.SPECIES, *BELOW_A_SPECIES]
    grouped: dict[str, list[str]] = {}
    for row in ids:
        grouped.setdefault(row.partition("/")[0], []).append(row)
    found: dict[str, set[str]] = {}

    def note(rows: Any) -> None:
        for row in cast("Cursor", rows):
            found.setdefault(row["id"], set()).add(row["by"])

    for collection, rows in grouped.items():
        for edge, starts in edges_onto(collection).items():
            linked: dict[str, Any] = {"@edge": edge, "ids": rows, "starts": starts, "tree": tree}
            note(db.aql.execute(_LINKED_FROM, bind_vars=linked))
        keys = [row.partition("/")[2] for row in rows]
        for source, field, target in NAMED_BY_FIELD:
            if target == collection:
                inside = source in BELOW_A_SPECIES
                named: dict[str, Any] = {"@collection": source, "keys": keys, "target": target, "source": source}
                query = _NAMED_FROM.format(names=_names_key(field))
                note(db.aql.execute(query, bind_vars={**named, "inside": inside}))
    return found


def rows_that_go(
    parents: Mapping[str, str], users: Mapping[str, Collection[str]], above_gone: Collection[str]
) -> set[str]:
    """Those of ``parents`` (row id -> id of the row above it) that nothing left behind uses.

    *above_gone* are the rows above the tree that are gone or go with it. What hangs on a row that stays, stays; so does
    the phase a phase that stays leads to.
    """
    going = set(parents)
    while True:
        gone = {*going, *above_gone}
        stays = {row for row in going if parents[row] not in gone or not gone.issuperset(users.get(row, ()))}
        if not stays:
            return going
        going -= stays


def clear_stamps(db: _Database, ids: Iterable[str]) -> None:
    """Take the legacy ``tenant_key`` (before #1397) off rows that stay: the garden it names is gone or has no claim."""
    grouped: dict[str, list[str]] = {}
    for row in ids:
        collection, _, key = row.partition("/")
        grouped.setdefault(collection, []).append(key)
    for collection, keys in grouped.items():
        db.aql.execute(_CLEAR_STAMP, bind_vars={"@collection": collection, "keys": keys})


def count_users_outside(db: _Database, row: str) -> int:
    """How many rows outside every species' tree use *row* (an id): plants, runs, histories, observations, plans."""
    collection, _, key = row.partition("/")
    found: set[str] = set()
    for edge, starts in edges_onto(collection).items():
        outside = [start for start in starts if start != col.SPECIES and start not in BELOW_A_SPECIES]
        if outside:
            query = """
            FOR link IN @@edge
              FILTER link._to == @row AND PARSE_IDENTIFIER(link._from).collection IN @starts
              FILTER DOCUMENT(link._from) != null
              RETURN link._from
            """
            binds: dict[str, Any] = {"@edge": edge, "row": row, "starts": outside}
            found.update(cast("Cursor", db.aql.execute(query, bind_vars=binds)))
    for source, field, target in NAMED_BY_FIELD:
        if target == collection and source not in BELOW_A_SPECIES:
            query = f"FOR key IN [@key] FOR row IN @@source FILTER {_names_key(field)} RETURN row._id"
            found.update(cast("Cursor", db.aql.execute(query, bind_vars={"@source": source, "key": key})))
    return len(found)
