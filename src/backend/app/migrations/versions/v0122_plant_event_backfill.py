"""v0122 - F-26: the timelines of the plants that are older than the event index are completed in the background.

**Why.** The recorder (F-25) writes an event when something happens. What happened before is in the sources only.

**What it does.** It counts the plants without a ``planted`` event and queues ``plant_events.reconcile`` once. It writes
no event itself: telling the past of every plant can take hours on a large installation, and the start waits for the
migrations. The queued run works garden by garden in slices of a minute, and goes on behind the last plant.

**A broker that does not answer** does not stop the start. The nightly beat runs the same task and finds the same
plants.

**Idempotent (M-3).** A plant with ``planted`` is not counted, and the task adds nothing twice.
**Dry run (M-5).** The count, nothing queued.
**Way back.** Every event written after the fact is marked (``origin: backfill`` or ``recovered_by_reconcile``);
``down`` removes exactly those, in batches. Their sources are not touched. An event the recorder itself read as
``backfill`` (from a care line of that kind) goes too, and comes back with the next run. Stop the worker before, or the
nightly run adds them again.
**Frozen (M-7).** Collections, markers and the task name are literals.
"""

from __future__ import annotations

from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


class PlantEventBackfillMigration(Migration):
    version = "0122"
    name = "plant_event_backfill"
    description = (
        "F-26: queue the backfill of the plant events for all plants older than the event index; down removes the "
        "events written after the fact."
    )
    reversible = True

    #: Frozen (M-7).
    PLANTS = "plant_instances"
    EVENTS = "plant_events"
    TASK = "plant_events.reconcile"

    #: Rows per delete statement.
    BATCH_SIZE = 1000

    COUNT = """
    FOR p IN plant_instances
      LET complete = FIRST(
        FOR e IN plant_events
          FILTER e.source_ref.collection == "plant_instances" AND e.source_ref.key == p._key
          FILTER e.event_type == "planted"
          LIMIT 1
          RETURN true
      )
      COLLECT AGGREGATE plants = COUNT(1), open = SUM(complete ? 0 : 1)
      RETURN {plants, open: NOT_NULL(open, 0)}
    """

    COUNT_MARKED = """
    FOR e IN plant_events
      FILTER e.origin == "backfill" OR e.recovered_by_reconcile == true
      COLLECT WITH COUNT INTO marked
      RETURN marked
    """

    REMOVE = """
    FOR e IN plant_events
      FILTER e.origin == "backfill" OR e.recovered_by_reconcile == true
      LIMIT @batch
      REMOVE e IN plant_events
      RETURN 1
    """

    def _report(self, *, scanned: int, changed: int, dry_run: bool, details: dict[str, Any]) -> MigrationReport:
        return MigrationReport(
            version=self.version, name=self.name, scanned=scanned, changed=changed, dry_run=dry_run, details=details
        )

    def _has_collections(self, db: StandardDatabase) -> bool:
        return bool(db.has_collection(self.PLANTS)) and bool(db.has_collection(self.EVENTS))

    def _enqueue(self) -> bool:
        from app.tasks import celery_app

        try:
            celery_app.send_task(self.TASK, retry=False)
        except Exception as exc:  # noqa: BLE001 - see the module docstring: the nightly beat runs the same task
            logger.warning("plant_event_backfill_not_queued", error_type=type(exc).__name__)
            return False
        return True

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not self._has_collections(db):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        counted = next(iter(cast(Cursor, db.aql.execute(self.COUNT))), {"plants": 0, "open": 0})
        details: dict[str, Any] = {"plants_without_history": int(counted["open"]), "queued": False}
        if counted["open"] and not dry_run:
            details["queued"] = self._enqueue()
        logger.info("plant_event_backfill_migration", dry_run=dry_run, **details)
        return self._report(scanned=int(counted["plants"]), changed=0, dry_run=dry_run, details=details)

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not self._has_collections(db):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        marked = int(next(iter(cast(Cursor, db.aql.execute(self.COUNT_MARKED))), 0))
        if dry_run:
            return self._report(scanned=marked, changed=0, dry_run=True, details={"will_remove": marked})
        removed = 0
        batch_size: dict[str, Any] = {"batch": self.BATCH_SIZE}
        while batch := len(list(cast(Cursor, db.aql.execute(self.REMOVE, bind_vars=batch_size)))):
            removed += batch
        logger.info("plant_event_backfill_reverted", removed=removed)
        return self._report(scanned=marked, changed=removed, dry_run=False, details={"removed": removed})


migration = PlantEventBackfillMigration()
