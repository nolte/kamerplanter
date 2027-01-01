"""Delete a garden's own species together with what it grows by (F-62, #3393, REQ-001 §3).

The rows below a species name no garden: the species says whose they are. Without it nobody owns them, no archive
carries them and no garden's deletion finds them, so they go in the transaction that takes the species.

While a plant, a run or a plan of any garden names the species, it is refused (#3505,
:mod:`app.data_access.arango.species_use`). What something else uses of the rows below stays, by the one rule of
:mod:`app.data_access.arango.species_tree`: a plant of another species may stand in one of the phases.
"""

from __future__ import annotations

from arango.database import StandardDatabase

from app.common.exceptions import SpeciesInUseError
from app.data_access.arango import collections as col
from app.data_access.arango.graph_edges import edges_touching, remove_edges
from app.data_access.arango.species_tree import BELOW_A_SPECIES, clear_stamps, rows_that_go, users_of
from app.data_access.arango.species_use import clear_matches, kinds_using
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction
from app.domain.engines.tenant_export_engine import TenantExportEngine

#: The rows below ``@parents``: named by their field, or reached by the edge while the field names nobody.
_CHILDREN = """
FOR id IN UNION_DISTINCT(
  (FOR row IN @@collection FILTER row[@field] IN @parents RETURN row._id),
  (FOR link IN @@edge FILTER link._from IN @parent_ids
    FOR row IN @@collection FILTER row._id == link._to AND row[@field] IN [null, ""]
      RETURN row._id)
)
  LET row = DOCUMENT(id)
  LET linked = FIRST(FOR link IN @@edge FILTER link._to == id AND link._from IN @parent_ids RETURN link._from)
  RETURN { id, parent: row[@field] IN @parents ? CONCAT(@parent, "/", row[@field]) : linked }
"""


def delete_own_species(db: StandardDatabase, key: str, *, owner: str) -> dict[str, list[str]]:
    """Delete the species, its tree and every garden's targets for it; returns the keys that stay, per collection.

    Raises:
        SpeciesInUseError: a row names it. Only the kinds of rows of *owner*, whose species it is, are named.
    """
    species = f"{col.SPECIES}/{key}"
    going = [col.SPECIES, *BELOW_A_SPECIES]
    edges = {edge for collection in going for edge, _end in edges_touching(collection)}
    # ``allow_implicit``: a row that holds one of these may be in any collection an edge can start from.
    with (
        lock_timeout_as_conflict("Species"),
        stream_transaction(
            db,
            write=sorted({*going, *edges, col.GARDEN_PHASE_TARGETS, col.IDENTIFICATION_REQUESTS}),
            exclusive=[col.SPECIES],
            entity="Species",
            allow_implicit=True,
        ) as txn,
    ):
        if using := kinds_using(txn, key):
            raise SpeciesInUseError(sorted(kind for kind, owners in using.items() if owner in owners))
        parents = _tree(txn, species)
        gone = {species, *rows_that_go(parents, users_of(txn, parents), [species])}
        by_collection = {name: [row for row in gone if row.startswith(f"{name}/")] for name in going}
        for name, ids in by_collection.items():
            if not ids:
                continue
            for edge, end in edges_touching(name):
                remove_edges(txn, edge, end, ids)
            txn.aql.execute(
                "FOR id IN @ids REMOVE PARSE_IDENTIFIER(id).key IN @@collection",
                bind_vars={"@collection": name, "ids": ids},
            )
        txn.aql.execute(
            "FOR t IN @@targets FILTER t.species_key == @key REMOVE t IN @@targets",
            bind_vars={"@targets": col.GARDEN_PHASE_TARGETS, "key": key},
        )
        clear_matches(txn, key)
        clear_stamps(txn, parents.keys() - gone)
    kept: dict[str, list[str]] = {}
    for row in sorted(parents.keys() - gone):
        name, _, row_key = row.partition("/")
        kept.setdefault(name, []).append(row_key)
    return kept


def _tree(txn: StreamTransaction, species: str) -> dict[str, str]:
    """``row id -> id of the row above it`` for everything below the species."""
    parents: dict[str, str] = {}
    for collection, (field, above) in BELOW_A_SPECIES.items():
        ids = [species] if above == col.SPECIES else [row for row in parents if row.startswith(f"{above}/")]
        (edge,) = (name for name, ends in TenantExportEngine.OWN_SPECIES_EDGES.items() if ends == (above, collection))
        rows = txn.aql.execute(
            _CHILDREN,
            bind_vars={
                "@collection": collection,
                "@edge": edge,
                "field": field,
                "parent": above,
                "parents": [row.partition("/")[2] for row in ids],
                "parent_ids": ids,
            },
        )
        parents |= {row["id"]: row["parent"] for row in rows}
    return parents
