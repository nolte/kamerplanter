"""v0119 — clear the seeded ``sowing_indoor_weeks_before_last_frost`` of the potato (#3467).

The seed carried ``5`` for *Solanum tuberosum*. The Steckbrief's figure (4–6 weeks from March) is the pre-sprouting
of the seed tubers, not raising plants indoors. The sowing calendar starts a planting bar only after the indoor
sowing has ended (REQ-015-A §5.1), so the value moved the planting from April to the last frost.

Dropping the key from ``plant_info_outdoor_2.yaml`` does not reach an installation that was already seeded (the seed
fills empty fields and never clears one), so this migration converges existing installs onto the seed.

Scope guard: only a **global seed row** (``origin == "system"``, no owning tenant) that still carries exactly the
retired value. Idempotent (M-3), dry-run-safe (M-5), reversible (M-6): ``down`` restores the value where it is empty.
"""

from __future__ import annotations

from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger()

#: Frozen (M-7): the species, its retired seed value and the provenance of a curated seed row.
_SCIENTIFIC_NAME = "Solanum tuberosum"
_RETIRED_WEEKS = 5
_SYSTEM_ORIGIN = "system"


class ClearPotatoIndoorSowingMigration(Migration):
    version = "0119"
    name = "clear_potato_indoor_sowing"
    description = "Clear the seeded indoor sowing weeks of Solanum tuberosum: pre-sprouting is not sowing (#3467)."
    reversible = True

    def _keys(self, db: StandardDatabase, stored: int | None) -> list[str]:
        """Keys of the global potato seed rows whose value is *stored* (missing collection → empty list)."""
        if not db.has_collection(col.SPECIES):
            return []
        docs = cast(Cursor, db.aql.execute(f"FOR d IN {col.SPECIES} RETURN d"))
        return [doc["_key"] for doc in docs if self._is_seed_row(doc) and self._weeks(doc) == stored]

    @staticmethod
    def _is_seed_row(doc: dict[str, Any]) -> bool:
        return (
            doc.get("scientific_name") == _SCIENTIFIC_NAME
            and not doc.get("tenant_key")
            and doc.get("origin") == _SYSTEM_ORIGIN
        )

    @staticmethod
    def _weeks(doc: dict[str, Any]) -> int | None:
        return doc.get("sowing_indoor_weeks_before_last_frost")

    def _write(self, db: StandardDatabase, *, stored: int | None, value: int | None, dry_run: bool) -> MigrationReport:
        keys = self._keys(db, stored)
        if not dry_run:
            for key in keys:
                bind_vars: dict[str, Any] = {"key": key, "value": value}
                db.aql.execute(
                    f"UPDATE {{_key: @key, sowing_indoor_weeks_before_last_frost: @value}} IN {col.SPECIES} "
                    "OPTIONS {keepNull: true}",
                    bind_vars=bind_vars,
                )
        logger.info("clear_potato_indoor_sowing", rows=len(keys), value=value, dry_run=dry_run)
        return MigrationReport(
            version=self.version,
            name=self.name,
            scanned=len(keys),
            changed=0 if dry_run else len(keys),
            dry_run=dry_run,
            details={"rows": len(keys)},
        )

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        return self._write(db, stored=_RETIRED_WEEKS, value=None, dry_run=dry_run)

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        return self._write(db, stored=None, value=_RETIRED_WEEKS, dry_run=dry_run)


migration = ClearPotatoIndoorSowingMigration()
