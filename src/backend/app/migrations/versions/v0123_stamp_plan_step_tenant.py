"""v0123 - F-61 (#3393): a step of a garden's own care plan gets the tenant of its plan.

**Why.** The private copy of a shared plan (#1003) and a plan a garden generated itself were written with steps whose
``tenant_key`` is empty. An empty owner reads as "shared", so another garden could read such a step by its key, and
neither the garden's archive nor its deletion found it. New steps are stamped, and the readers ask the plan; this
version repairs the stored rows.

**What it does.** Every row of ``task_templates`` without a tenant whose ``workflow_template_key`` names a plan **with**
one takes the plan's tenant.

**What it leaves alone, counted.** ``shared_plan``: the plan is shared, so the step is. ``plan_missing``: the plan is
gone; the first :attr:`LISTED` keys are reported. ``standalone``: a step that never had a plan; v0035 found no owner
either. Nothing is guessed and nothing deleted; the readers refuse the last two.

**Idempotent (M-3).** A stamped row no longer matches.
**Dry run (M-5).** The same counts, nothing written.
**Reversible (M-6).** A stamped row carries ``tenant_key_stamped_by = "v0123"``; ``down`` empties the tenant of exactly
those rows and removes the marker.
**Frozen (M-7).** Collections, fields and marker are literals.
"""

from __future__ import annotations

from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


class StampPlanStepTenantMigration(Migration):
    version = "0123"
    name = "stamp_plan_step_tenant"
    description = (
        "F-61 (#3393): stamp the steps of a tenant's own care plan with the plan's tenant; marked "
        "tenant_key_stamped_by=v0123 so down empties exactly those."
    )
    reversible = True

    #: Frozen (M-7).
    STEPS = "task_templates"
    PLANS = "workflow_templates"
    MARKER = "v0123"

    #: Keys of steps without their plan the report lists before it only counts.
    LISTED = 25
    #: Rows per update statement.
    BATCH_SIZE = 500

    SCAN = """
    FOR s IN task_templates
      FILTER s.tenant_key == null OR s.tenant_key == ""
      LET plan_key = NOT_NULL(s.workflow_template_key, "")
      LET plan = plan_key == "" ? null : FIRST(FOR p IN workflow_templates FILTER p._key == plan_key RETURN p)
      SORT s._key
      RETURN {
        key: s._key,
        kind: plan_key == "" ? "standalone"
          : plan == null ? "plan_missing"
          : NOT_NULL(plan.tenant_key, "") == "" ? "shared_plan"
          : "own_plan"
      }
    """

    APPLY = """
    FOR s IN task_templates
      FILTER s._key IN @keys AND (s.tenant_key == null OR s.tenant_key == "")
      FOR p IN workflow_templates
        FILTER p._key == s.workflow_template_key AND NOT_NULL(p.tenant_key, "") != ""
        UPDATE s WITH { tenant_key: p.tenant_key, tenant_key_stamped_by: @marker } IN task_templates
        RETURN 1
    """

    MARKED = """
    FOR s IN task_templates
      FILTER s.tenant_key_stamped_by == @marker
      SORT s._key
      RETURN s._key
    """

    RESTORE = """
    FOR s IN task_templates
      FILTER s._key IN @keys AND s.tenant_key_stamped_by == @marker
      UPDATE s WITH { tenant_key: "", tenant_key_stamped_by: null } IN task_templates OPTIONS { keepNull: false }
      RETURN 1
    """

    def _has_collections(self, db: StandardDatabase) -> bool:
        return bool(db.has_collection(self.STEPS)) and bool(db.has_collection(self.PLANS))

    def _write(self, db: StandardDatabase, query: str, keys: list[str]) -> int:
        written = 0
        for start in range(0, len(keys), self.BATCH_SIZE):
            bind_vars: dict[str, Any] = {"keys": keys[start : start + self.BATCH_SIZE], "marker": self.MARKER}
            written += len(list(cast(Cursor, db.aql.execute(query, bind_vars=bind_vars))))
        return written

    def _report(self, *, scanned: int, changed: int, dry_run: bool, details: dict[str, Any]) -> MigrationReport:
        return MigrationReport(
            version=self.version, name=self.name, scanned=scanned, changed=changed, dry_run=dry_run, details=details
        )

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not self._has_collections(db):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        found: dict[str, list[str]] = {"own_plan": [], "shared_plan": [], "plan_missing": [], "standalone": []}
        for row in cast(Cursor, db.aql.execute(self.SCAN)):
            found[row["kind"]].append(str(row["key"]))
        scanned = sum(map(len, found.values()))
        own = found.pop("own_plan")
        details: dict[str, Any] = {kind: len(keys) for kind, keys in found.items()}
        details["plan_missing_keys"] = found["plan_missing"][: self.LISTED]
        if dry_run:
            details["will_write"] = len(own)
            logger.info("plan_step_tenant_dry_run", scanned=scanned, will_write=len(own))
            return self._report(scanned=scanned, changed=0, dry_run=True, details=details)
        written = self._write(db, self.APPLY, own)
        details["skipped_changed_since_scan"] = len(own) - written
        logger.info("plan_step_tenant_stamped", scanned=scanned, written=written, plan_missing=details["plan_missing"])
        return self._report(scanned=scanned, changed=written, dry_run=False, details=details)

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not self._has_collections(db):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        keys = [str(k) for k in cast(Cursor, db.aql.execute(self.MARKED, bind_vars={"marker": self.MARKER}))]
        if dry_run:
            return self._report(scanned=len(keys), changed=0, dry_run=True, details={"will_write": len(keys)})
        restored = self._write(db, self.RESTORE, keys)
        logger.info("plan_step_tenant_reverted", restored=restored)
        return self._report(scanned=len(keys), changed=restored, dry_run=False, details={"restored": restored})


migration = StampPlanStepTenantMigration()
