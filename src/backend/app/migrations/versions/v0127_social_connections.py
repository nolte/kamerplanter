"""v0127 - REQ-055 F-46 (#2140): the collections of the linked accounts.

**What it does.** Creates ``social_provider_apps`` and ``social_connections`` with their indexes on an existing volume,
as ``ensure_collections`` does at every start; the standalone ``python -m app.migrations`` does not call that.

**What it leaves alone.** It writes no document: nobody's account is linked by an update.

**Idempotent (M-3).** What exists already is not created again.
**Dry run (M-5).** Names what is missing, creates nothing.
**Reversible (M-6).** ``down`` removes both collections as long as neither holds a document. With linked accounts in
them it refuses: the permissions exist nowhere else, and only with them can the services be told that they end. Who
wants them gone disconnects every account first; 30 days later the nightly run has removed the connections, and with
them every registration that is that old. A younger one goes when it is 30 days old.

**What an older version leaves behind.** It runs with both collections present and knows neither. An account or a
garden it erases keeps its linked accounts, and so does a plant profile it deletes; after the next update
``retention.purge_social_connections`` ends them in its first night.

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
    col.SOCIAL_PROVIDER_APPS: col.SOCIAL_PROVIDER_APP_INDEXES,
    col.SOCIAL_CONNECTIONS: col.SOCIAL_CONNECTION_INDEXES,
}


class SocialConnectionsMigration(Migration):
    version = "0127"
    name = "social_connections"
    description = "F-46 (#2140): create the collections of the linked accounts; no document is written."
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
            col.ensure_social_connection_indexes(db)
        missing = {"collections": collections, "indexes": indexes}
        logger.info("social_connections_migration", dry_run=dry_run, **missing)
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
            raise MigrationError(f"v0127 cannot be undone while there are linked accounts or registrations: {held}")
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


migration = SocialConnectionsMigration()
