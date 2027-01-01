"""v0126 - REQ-055 PS-PI-018 (F-42, #2141): the locked addresses of erased gardens.

**What it does.** Creates ``plant_address_locks`` on an existing volume, as ``ensure_collections`` does at every start;
the standalone ``python -m app.migrations`` does not call that.

**What it leaves alone.** It writes no document. The addresses of a garden that was erased before this version are not
locked: nothing says any more which they were.

**Idempotent (M-3).** What exists already is not created again.
**Dry run (M-5).** Names what is missing, creates nothing.
**Reversible (M-6).** ``down`` removes the collection with its rows. What is lost is the rest of at most 90 days in
which nobody gets the address of an erased garden; no garden's data is in it, and no page depends on it.
"""

from __future__ import annotations

import structlog
from arango.database import StandardDatabase

from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)

_COLLECTION = "plant_address_locks"


class PlantAddressLocksMigration(Migration):
    version = "0126"
    name = "plant_address_locks"
    description = "F-42 (#2141): create the collection of the locked addresses of erased gardens."
    reversible = True

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        is_missing = not db.has_collection(_COLLECTION)
        if is_missing and not dry_run:
            db.create_collection(_COLLECTION)
        return self._report(changed=is_missing, dry_run=dry_run)

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        is_there = bool(db.has_collection(_COLLECTION))
        if is_there and not dry_run:
            db.delete_collection(_COLLECTION)
        return self._report(changed=is_there, dry_run=dry_run)

    def _report(self, *, changed: bool, dry_run: bool) -> MigrationReport:
        affected = [_COLLECTION] if changed else []
        logger.info("plant_address_locks_migration", dry_run=dry_run, collections=affected)
        return MigrationReport(
            version=self.version,
            name=self.name,
            scanned=1,
            changed=0 if dry_run else len(affected),
            dry_run=dry_run,
            details={"collections": affected},
        )


migration = PlantAddressLocksMigration()
