"""v0124 - F-55 (#3393): shared catalogue rows get a comparable name and a unique index over it.

**Why.** Nine catalogues had no rule against two shared rows of the same name, so an archive that names a row cannot
say which one is meant.

**What it does.** Every shared row of a catalogue in
:data:`~app.domain.engines.catalogue_identity.NATURAL_KEYS` gets ``catalogue_identity``. A catalogue without duplicates
keeps the sparse unique index over it that ``ensure_collections`` made. One **with** duplicates loses that (still empty)
index first, otherwise the second row could not be written; the first start after the platform admin has resolved them
creates it again.

**What it leaves alone.** Names, owners and rows: nothing is renamed, merged or deleted. Rows of a garden get nothing.
The report counts, per catalogue, the names that several shared rows have.

**Seed names.** ``shipped_as`` is written by the seed loaders, which run right after this version in the same start:
only they know which rows they ship.

**Idempotent (M-3).** A row that already carries its identity is not written.
**Dry run (M-5).** The same counts, nothing written.
**Reversible (M-6).** ``down`` removes the index, ``catalogue_identity`` and ``shipped_as``. Run it *before* the
previous image starts.
**Frozen (M-7).** Not in one point, on purpose: the identity comes from the running code. The stored value has to be the
one that code compares with; a frozen copy of the rule would be a second rule. A later change of the rule needs its own
migration, which writes the values anew.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.data_access.arango.collections import ensure_unique_index_when_clean
from app.domain.engines.catalogue_identity import (
    IDENTITY_FIELD,
    NATURAL_KEYS,
    SHIPPED_FIELD,
    Load,
    shared_identity,
)
from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


class CatalogueIdentityMigration(Migration):
    version = "0124"
    name = "catalogue_identity"
    description = (
        "F-55 (#3393): stamp shared catalogue rows with their comparable name and keep a unique index over it "
        "where the catalogue holds no duplicates; duplicates are counted, never changed."
    )
    reversible = True

    #: Rows per update statement.
    BATCH_SIZE = 500

    ROWS = "FOR doc IN @@collection SORT doc._key RETURN doc"

    #: What the identity of a row reads of the rows above it.
    PARENTS = (
        "FOR doc IN @@collection RETURN { _key: doc._key, tenant_key: doc.tenant_key, species_key: doc.species_key }"
    )

    WRITE = """
    FOR row IN @rows
      UPDATE { _key: row.key } WITH { [@field]: row.identity } IN @@collection
        OPTIONS { keepNull: false, ignoreErrors: false }
      RETURN 1
    """

    CLEAR = """
    FOR doc IN @@collection
      FILTER doc[@identity] != null OR doc[@shipped] != null
      UPDATE doc WITH { [@identity]: null, [@shipped]: null } IN @@collection OPTIONS { keepNull: false }
      RETURN 1
    """

    COUNT = """
    FOR doc IN @@collection
      FILTER doc[@identity] != null OR doc[@shipped] != null
      COLLECT WITH COUNT INTO total
      RETURN total
    """

    def _rows(self, db: StandardDatabase, query: str, bind_vars: dict[str, Any]) -> list[Any]:
        return list(cast(Cursor, db.aql.execute(query, bind_vars=bind_vars)))

    def _parent_loader(self, db: StandardDatabase) -> Load:
        """The owning rows of every catalogue, read once per collection instead of once per row."""
        held: dict[str, dict[str, Mapping[str, Any]]] = {}

        def load(collection: str, key: str) -> Mapping[str, Any] | None:
            if collection not in held:
                rows = (
                    self._rows(db, self.PARENTS, {"@collection": collection}) if db.has_collection(collection) else []
                )
                held[collection] = {str(row["_key"]): row for row in rows}
            by_key: dict[str, Mapping[str, Any]] = held[collection]
            return by_key.get(key)

        return load

    def _drop_index(self, db: StandardDatabase, collection: str) -> bool:
        handle = db.collection(collection)
        dropped = False
        indexes: list[dict[str, Any]] = cast("list[dict[str, Any]]", handle.indexes())
        for index in indexes:
            if index.get("fields") == [IDENTITY_FIELD]:
                handle.delete_index(str(index["id"]))
                dropped = True
        return dropped

    def _write(self, db: StandardDatabase, collection: str, changes: list[dict[str, Any]]) -> int:
        written = 0
        for start in range(0, len(changes), self.BATCH_SIZE):
            bind_vars: dict[str, Any] = {
                "@collection": collection,
                "rows": changes[start : start + self.BATCH_SIZE],
                "field": IDENTITY_FIELD,
            }
            written += len(self._rows(db, self.WRITE, bind_vars))
        return written

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        load = self._parent_loader(db)
        scanned = changed = 0
        duplicated: dict[str, int] = {}
        to_write: dict[str, int] = {}
        for collection in NATURAL_KEYS:
            if not db.has_collection(collection):
                continue
            rows: list[dict[str, Any]] = self._rows(db, self.ROWS, {"@collection": collection})
            scanned += len(rows)
            identities = {str(row["_key"]): shared_identity(collection, row, load) for row in rows}
            repeated = sum(1 for count in Counter(i for i in identities.values() if i).values() if count > 1)
            if repeated:
                duplicated[collection] = repeated
            changes = [
                {"key": str(row["_key"]), "identity": identities[str(row["_key"])]}
                for row in rows
                if row.get(IDENTITY_FIELD) != identities[str(row["_key"])]
            ]
            if changes:
                to_write[collection] = len(changes)
            if dry_run:
                continue
            if repeated:
                self._drop_index(db, collection)
            changed += self._write(db, collection, changes)
            if not repeated:
                ensure_unique_index_when_clean(db.collection(collection), [IDENTITY_FIELD], sparse=True)
        details: dict[str, Any] = {"duplicated_names": duplicated}
        if dry_run:
            details["will_write"] = to_write
        log = logger.warning if duplicated else logger.info
        log("catalogue_identity", scanned=scanned, changed=changed, dry_run=dry_run, duplicated_names=duplicated)
        return MigrationReport(
            version=self.version, name=self.name, scanned=scanned, changed=changed, dry_run=dry_run, details=details
        )

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        found = changed = 0
        for collection in NATURAL_KEYS:
            if not db.has_collection(collection):
                continue
            bind_vars: dict[str, Any] = {
                "@collection": collection,
                "identity": IDENTITY_FIELD,
                "shipped": SHIPPED_FIELD,
            }
            found += sum(self._rows(db, self.COUNT, bind_vars))
            if dry_run:
                continue
            self._drop_index(db, collection)
            changed += len(self._rows(db, self.CLEAR, bind_vars))
        logger.info("catalogue_identity_reverted", found=found, changed=changed, dry_run=dry_run)
        return MigrationReport(version=self.version, name=self.name, scanned=found, changed=changed, dry_run=dry_run)


migration = CatalogueIdentityMigration()
