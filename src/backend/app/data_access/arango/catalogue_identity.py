"""Keeps the stored identity of shared catalogue rows right and refuses a second one (F-55, #3393).

Every write of a model into one of the nine catalogues runs through :func:`write_catalogue_row`
(``BaseArangoRepository._write_row``), so the check, the stored field and the answer to a lost race are the same for a
route, a seed loader, the CSV import and a clone. The identity itself is
:func:`~app.domain.engines.catalogue_identity.shared_identity`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import DocumentInsertError, DocumentUpdateError

from app.common.exceptions import CatalogueDuplicateError
from app.data_access.arango.collection_entity_names import entity_name_for_collection
from app.data_access.arango.conflicts import (
    UNIQUE_CONSTRAINT_VIOLATED,
    WRITE_WRITE_CONFLICT,
    extract_unique_field,
)
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.query_builder import aql_field
from app.domain.engines.catalogue_identity import (
    IDENTITY_FIELD,
    NATURAL_KEYS,
    SHIPPED_FIELD,
    Load,
    describe,
    shared_identity,
    spoken_parts,
)

#: Writes of one row before a conflict with an uncommitted row of the same name is handed on.
_ATTEMPTS = 3

_HOLDER = f"""
FOR doc IN @@collection
  FILTER doc.{aql_field(IDENTITY_FIELD)} == @identity AND doc._key != @key
  SORT doc._key
  LIMIT 1
  RETURN doc
"""


def document_loader(db: StandardDatabase) -> Load:
    """Reads referenced rows by key, each at most once."""
    seen: dict[tuple[str, str], dict[str, Any] | None] = {}

    def load(collection: str, key: str) -> dict[str, Any] | None:
        if not key:
            return None
        if (collection, key) not in seen:
            seen[collection, key] = get_document(db.collection(collection), key)
        return seen[collection, key]

    return load


def _holder(db: StandardDatabase, collection: str, identity: str, key: str | None) -> dict[str, Any] | None:
    """Another shared row of ``collection`` with this identity."""
    bind_vars: dict[str, Any] = {"@collection": collection, "identity": identity, "key": key or ""}
    return next(cast(Cursor, db.aql.execute(_HOLDER, bind_vars=bind_vars)), None)


def _duplicate(db: StandardDatabase, collection: str, holder: dict[str, Any]) -> CatalogueDuplicateError:
    declared = NATURAL_KEYS[collection]
    parts = spoken_parts(collection, holder, document_loader(db))
    return CatalogueDuplicateError(
        entity_name_for_collection(collection),
        declared.name_field or declared.parts[-1].field,
        describe(parts),
        [asdict(part) for part in parts],
    )


def _claim_identity(
    db: StandardDatabase, collection: str, data: dict[str, Any], *, key: str | None, shipped_as: str | None
) -> str | None:
    """Set the stored fields in ``data``; the identity the write newly takes, or ``None`` when it takes none.

    A row that keeps its name is never refused, also when it is one of several duplicates: only a new name is checked.
    """
    stored = get_document(db.collection(collection), key) if key else None
    if key and stored is None:
        return None  # the write itself answers that the row is gone
    load = document_loader(db)
    identity = shared_identity(collection, {**(stored or {}), **data}, load)
    if identity is None:
        for field in (IDENTITY_FIELD, SHIPPED_FIELD):
            if stored and stored.get(field) is not None:
                data[field] = None
        return None
    if shipped_as:
        data[SHIPPED_FIELD] = shipped_as
    if stored and stored.get(IDENTITY_FIELD) == identity:
        return None
    holder = _holder(db, collection, identity, key)
    if holder is not None:
        if stored and shared_identity(collection, stored, load) == identity:
            return None
        raise _duplicate(db, collection, holder)
    data[IDENTITY_FIELD] = identity
    return identity


def write_catalogue_row[T](
    db: StandardDatabase,
    collection: str,
    data: dict[str, Any],
    write: Callable[[dict[str, Any]], T],
    *,
    key: str | None = None,
    shipped_as: str | None = None,
) -> T:
    """Run ``write`` with the identity fields of the row added to ``data``.

    Args:
        key: The row an update writes; ``None`` for an insert.
        shipped_as: The name a seed file states for the row, when a seed loader writes it.

    Raises:
        CatalogueDuplicateError: another shared row has the name, or took it while this one was written.
    """
    claimed = _claim_identity(db, collection, data, key=key, shipped_as=shipped_as)
    for remaining in reversed(range(_ATTEMPTS)):
        try:
            return write(data)
        except (DocumentInsertError, DocumentUpdateError) as exc:
            lost = (
                exc.error_code == UNIQUE_CONSTRAINT_VIOLATED
                and extract_unique_field(exc.error_message) == IDENTITY_FIELD
            )
            if claimed is None or not (lost or exc.error_code == WRITE_WRITE_CONFLICT):
                raise
            holder = _holder(db, collection, claimed, key)
            if holder is not None:
                raise _duplicate(db, collection, holder) from exc
            if not remaining:
                raise
    raise AssertionError("unreachable")  # the last attempt returns or raises
