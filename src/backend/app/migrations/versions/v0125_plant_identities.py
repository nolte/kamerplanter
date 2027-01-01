"""v0125 - REQ-055 F-39 (#2141): the collections of the plant profiles.

**What it does.** Creates ``plant_identities`` and ``social_audit_events`` with their indexes on an existing volume, as
``ensure_collections`` does at every start; the standalone ``python -m app.migrations`` does not call that.

**What it leaves alone.** It writes no document. No plant gets a profile by an update (PS-PI-001).

**Idempotent (M-3).** What exists already is not created again.
**Dry run (M-5).** Names what is missing, creates nothing.
**Reversible (M-6).** ``down`` removes both collections as long as neither holds a document. With profiles or their
audit in them it refuses: they exist nowhere else, and the audit is the only record of who changed or deleted what. An
audit row is kept for a year, so once a garden has had a profile ``down`` can refuse for that long, even when every
profile is deleted. Nothing needs it before: an older version runs with both collections present - it reads neither.
Who wants them gone at once backs them up and empties them by hand. Migrations are undone from the newest down, so
while this one refuses, v0124 and everything older cannot be undone either.

**What an older version leaves behind.** It runs with both collections present and knows neither. A plant it deletes
leaves its profile listed and counted against the quota; a garden it deletes leaves its profiles and their log; an
account it erases stays named in ``created_by`` and in the log. After the next update
``retention.purge_plant_identity_addresses`` settles all three in its first night (``settle_leftovers``). A plant it
only takes out of the garden leaves a profile that is not archived; its plant exists, so the night does not touch it.

**Frozen (M-7).** The indexes come from the running code, on purpose: the start compares with the same list.
"""

from __future__ import annotations

from typing import Any

import structlog
from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationError, MigrationReport
from app.migrations.support.legacy_indexes import is_index_on

logger = structlog.get_logger(__name__)

_COLLECTIONS = {
    col.PLANT_IDENTITIES: col.PLANT_IDENTITY_INDEXES,
    col.SOCIAL_AUDIT_EVENTS: col.SOCIAL_AUDIT_INDEXES,
}


class PlantIdentitiesMigration(Migration):
    version = "0125"
    name = "plant_identities"
    description = "F-39 (#2141): create the collections of the plant profiles and their audit; no profile is created."
    reversible = True

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        collections = [name for name in _COLLECTIONS if not db.has_collection(name)]
        indexes = [
            f"{name}:{','.join(fields)}"
            for name, specs in _COLLECTIONS.items()
            for fields, unique, sparse in specs
            if name in collections or not _has_index(db, name, fields, unique=unique, sparse=sparse)
        ]
        if not dry_run and (collections or indexes):
            for name in collections:
                db.create_collection(name)
            col.ensure_plant_identity_indexes(db)
        missing = {"collections": collections, "indexes": indexes}
        logger.info("plant_identities_migration", dry_run=dry_run, **missing)
        return MigrationReport(
            version=self.version,
            name=self.name,
            scanned=len(_COLLECTIONS) + sum(len(specs) for specs in _COLLECTIONS.values()),
            changed=0 if dry_run else len(collections) + len(indexes),
            dry_run=dry_run,
            details=missing,
        )

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        present = [name for name in _COLLECTIONS if db.has_collection(name)]
        held = {name: count for name in present if (count := _count(db, name))}
        if held:
            raise MigrationError(f"v0125 cannot be undone while there are plant profiles or audit rows: {held}")
        for name in [] if dry_run else present:
            db.delete_collection(name)
        return MigrationReport(
            version=self.version,
            name=self.name,
            scanned=len(_COLLECTIONS),
            changed=0 if dry_run else len(present),
            dry_run=dry_run,
            details={"collections": present},
        )


def _enforces(index: dict[str, Any], *, unique: bool, sparse: bool) -> bool:
    return bool(index.get("unique")) == unique and bool(index.get("sparse")) == sparse


def _has_index(db: StandardDatabase, name: str, fields: tuple[str, ...], *, unique: bool, sparse: bool) -> bool:
    indexes: Any = db.collection(name).indexes()
    return any(
        isinstance(index, dict) and is_index_on(index, list(fields)) and _enforces(index, unique=unique, sparse=sparse)
        for index in indexes
    )


def _count(db: StandardDatabase, name: str) -> int:
    count: Any = db.collection(name).count()
    return int(count)


migration = PlantIdentitiesMigration()
