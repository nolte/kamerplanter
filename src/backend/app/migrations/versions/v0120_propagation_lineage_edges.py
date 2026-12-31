"""v0120 - #3468: the ``descended_from`` edges of the propagation events recorded before the write existed.

**Why.** Until #3468 an event stored its source and result plants but linked none of them, so the lineage view stayed
empty for every cutting a user recorded. Operator decision of 2026-12-30: a reversible migration adds the links.

**What.** For every event that names both sides, one edge ``result -> source`` per pair that has none yet, with the
event's key and - where the event tells - the ``relationship``. Which of several seed parents was the mother was never
asked, so those edges carry none.

**Left alone and counted.**

* ``pairs_without_plant``: a plant is gone, or belongs to another tenant than the event (or the event names no tenant).
* ``cycles``: with this event a plant would become its own ancestor, through edges that exist or that an earlier event
  gets here. The whole event is skipped; report and log name the total and the first
  :attr:`PropagationLineageEdgesMigration.LISTED` event keys.

Events are taken in the order they were created, so the earlier of two contradicting ones wins.

**One transaction.** Plan and writes run in one stream transaction with an exclusive lock on the edges: no replica can
add an edge in between, and a failure leaves nothing behind.

**Idempotent (M-3).** A linked pair is never linked again. **Dry run (M-5).** The same plan, nothing written.
**Reversible (M-6).** Every edge carries ``backfilled_by = "v0120"``; ``down`` removes exactly those.
**Frozen (M-7).** Names, marker, roles and queries are literals on the class.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, ClassVar, Protocol, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.data_access.arango.transactions import stream_transaction
from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


class _Reader(Protocol):
    """What the plan reads through: the database, or the open transaction."""

    @property
    def aql(self) -> Any: ...


class PropagationLineageEdgesMigration(Migration):
    version = "0120"
    name = "propagation_lineage_edges"
    description = (
        "#3468: add the missing descended_from edges of propagation events that name source and result plants; "
        "same-tenant only, no cycles, marked backfilled_by=v0120 so down removes exactly those."
    )
    reversible = True

    #: Frozen (M-7).
    EVENTS = "propagation_events"
    PLANTS = "plant_instances"
    EDGES = "descended_from"
    MARKER = "v0120"
    RELATIONSHIPS: ClassVar[dict[str, str]] = {
        "clone": "clone",
        "cutting": "clone",
        "layering": "clone",
        "offset": "clone",
        "division": "division",
        "graft": "rootstock",
    }

    #: Event keys a report lists before it only counts.
    LISTED = 25
    BATCH_SIZE = 500
    #: The whole run is one transaction; a large installation needs more than the default ten seconds.
    TIME_BUDGET_SECONDS = 120.0

    #: ``plants`` are the named plants that exist in the event's tenant.
    SCAN_EVENTS = """
    FOR e IN @@events
      FILTER LENGTH(e.parent_plant_keys) > 0 AND LENGTH(e.child_plant_keys) > 0
      SORT e.created_at, e._key
      LET named = UNION_DISTINCT(e.parent_plant_keys, e.child_plant_keys)
      RETURN {
        key: e._key,
        method: e.method,
        created_at: e.created_at,
        parents: e.parent_plant_keys,
        children: e.child_plant_keys,
        plants: e.tenant_key == null OR e.tenant_key == "" ? [] : (
          FOR p IN @@plants FILTER p._key IN named AND p.tenant_key == e.tenant_key RETURN p._key
        )
      }
    """

    SCAN_EDGES = "FOR e IN @@edges RETURN [e._from, e._to]"

    COUNT_MARKED = """
    FOR e IN @@edges FILTER e.backfilled_by == @marker COLLECT WITH COUNT INTO marked RETURN marked
    """

    REMOVE_MARKED = """
    FOR e IN @@edges FILTER e.backfilled_by == @marker REMOVE e IN @@edges
      COLLECT WITH COUNT INTO removed RETURN removed
    """

    @classmethod
    def relationship(cls, method: object, parent_count: int) -> str | None:
        """What a source plant is to the result, or ``None`` when the event does not tell."""
        if method == "seed":
            return "seed_mother" if parent_count == 1 else None
        return cls.RELATIONSHIPS.get(str(method))

    @staticmethod
    def reaches(ancestry: dict[str, set[str]], starts: Iterable[str], targets: set[str]) -> bool:
        """Whether one of *targets* is among *starts* or their ancestors."""
        frontier = set(starts)
        seen: set[str] = set()
        while frontier:
            if frontier & targets:
                return True
            seen |= frontier
            frontier = {parent for plant in frontier for parent in ancestry.get(plant, ())} - seen
        return False

    @classmethod
    def plan(
        cls, events: Iterable[dict[str, Any]], edges: Iterable[Iterable[str]], now: datetime
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """The edges to insert, and the counts of the report."""
        ancestry: dict[str, set[str]] = {}
        for child, parent in edges:
            ancestry.setdefault(child, set()).add(parent)
        rows: list[dict[str, Any]] = []
        scanned = linked = without_plant = 0
        cycles: list[str] = []
        for event in events:
            scanned += 1
            parents = list(dict.fromkeys(event["parents"]))
            children = list(dict.fromkeys(event["children"]))
            present = set(event["plants"])
            parent_ids = [f"{cls.PLANTS}/{key}" for key in parents if key in present]
            child_ids = [f"{cls.PLANTS}/{key}" for key in children if key in present]
            without_plant += len(parents) * len(children) - len(parent_ids) * len(child_ids)
            missing = [(c, p) for c in child_ids for p in parent_ids if p not in ancestry.get(c, ())]
            linked += len(child_ids) * len(parent_ids) - len(missing)
            if not missing:
                continue
            if cls.reaches(ancestry, parent_ids, set(child_ids)):
                cycles.append(str(event["key"]))
                continue
            relationship = cls.relationship(event["method"], len(parents))
            for child, parent in missing:
                ancestry.setdefault(child, set()).add(parent)
                rows.append(
                    {
                        "_from": child,
                        "_to": parent,
                        "propagation_event_key": str(event["key"]),
                        "created_at": event["created_at"] or now.isoformat(),
                        "backfilled_by": cls.MARKER,
                        **({"relationship": relationship} if relationship else {}),
                    }
                )
        details: dict[str, Any] = {
            "pairs_already_linked": linked,
            "pairs_without_plant": without_plant,
            "cycles": {"count": len(cycles), "listed": cycles[: cls.LISTED]},
        }
        return rows, {"scanned": scanned, "details": details}

    def _read_plan(self, reader: _Reader) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        events = cast(
            Cursor,
            reader.aql.execute(self.SCAN_EVENTS, bind_vars={"@events": self.EVENTS, "@plants": self.PLANTS}),
        )
        edges = cast(Cursor, reader.aql.execute(self.SCAN_EDGES, bind_vars={"@edges": self.EDGES}))
        return self.plan(list(events), list(edges), datetime.now(UTC))

    def _log(self, event: str, scanned: int, details: dict[str, Any]) -> None:
        cycles = details["cycles"]
        logger.info(event, scanned=scanned, **{name: value for name, value in details.items() if name != "cycles"})
        if cycles["count"]:
            logger.warning(
                "propagation_lineage_edges_cycles_skipped",
                total=cycles["count"],
                first_event_keys=cycles["listed"],
                not_listed=cycles["count"] - len(cycles["listed"]),
            )

    def _report(self, *, scanned: int, changed: int, dry_run: bool, details: dict[str, Any]) -> MigrationReport:
        return MigrationReport(
            version=self.version, name=self.name, scanned=scanned, changed=changed, dry_run=dry_run, details=details
        )

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not all(db.has_collection(name) for name in (self.EVENTS, self.PLANTS, self.EDGES)):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        if dry_run:
            rows, counts = self._read_plan(db)
            details = {**counts["details"], "will_insert": len(rows)}
            self._log("propagation_lineage_edges_dry_run", counts["scanned"], details)
            return self._report(scanned=counts["scanned"], changed=0, dry_run=True, details=details)
        rows, counts = self._read_plan(db)
        if not rows:  # Nothing to add: do not lock the lineage. Otherwise the plan is read again under the lock.
            details = {**counts["details"], "inserted": 0}
            self._log("propagation_lineage_edges_applied", counts["scanned"], details)
            return self._report(scanned=counts["scanned"], changed=0, dry_run=False, details=details)
        with stream_transaction(
            db,
            write=[self.EDGES],
            exclusive=[self.EDGES],
            read=[self.EVENTS, self.PLANTS],
            time_budget_seconds=self.TIME_BUDGET_SECONDS,
        ) as txn:
            rows, counts = self._read_plan(txn)
            for start in range(0, len(rows), self.BATCH_SIZE):
                txn.collection(self.EDGES).insert_many(rows[start : start + self.BATCH_SIZE])
        details = {**counts["details"], "inserted": len(rows)}
        self._log("propagation_lineage_edges_applied", counts["scanned"], details)
        return self._report(scanned=counts["scanned"], changed=len(rows), dry_run=False, details=details)

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not db.has_collection(self.EDGES):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        cursor = cast(
            Cursor,
            db.aql.execute(
                self.COUNT_MARKED if dry_run else self.REMOVE_MARKED,
                bind_vars={"@edges": self.EDGES, "marker": self.MARKER},
            ),
        )
        marked = sum(int(n) for n in cursor)
        details = {"will_remove" if dry_run else "removed": marked}
        logger.info("propagation_lineage_edges_reverted", dry_run=dry_run, **details)
        return self._report(scanned=marked, changed=0 if dry_run else marked, dry_run=dry_run, details=details)


migration = PropagationLineageEdgesMigration()
