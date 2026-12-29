"""v0117 - #3398: a stored care task gets the reminder type its name spells.

**Why.** Until #3398 a care task's reminder type existed only as the tail of its name,
``"<plant> — <type>"``, and every reader parsed it. ``Task.reminder_type`` is now the one source;
the rows written before it need the value once, from the only place it was kept.

**Which rows.** ``category == "care_reminder"`` without a ``reminder_type``, in every status: the
completed ones answer "was this done today", and clients read the history. No other task is read or
written, whatever its name ends in.

**What is read.** The name must end in ``"— "`` plus one of the thirteen values the type had at this version
(:attr:`CareTaskReminderTypeMigration.TYPES`, frozen). That is the rule the old lookup applied. A name that
does not - the user renamed the task, or typed it by hand - says nothing about the type: the row stays
empty, and the report and the log line count it (``unreadable``; at most 25 keys, never a name).

**Dedup key.** ``tasks`` carries the computed value ``care_dedup_key`` (v0045, unique among open tasks), re-derived on
every write. Its expression reads the field and, while there is none, the name's tail
(``collections.care_task_type_aql``). The value written here *is* that tail, so the key does not change and
no row can collide with another.

**Consistent against a live writer.** The update re-checks category and empty field; a row that got its type between
scan and write is skipped and counted (``skipped_changed_since_scan``).

**Idempotent (M-3).** A second run scans only the unreadable rows and writes nothing.
An hourly beat (``care_tasks.type_untyped_care_tasks``) relies on it: it runs this step again for the rows a replica of
the previous version wrote after the migration.
**Dry run (M-5).** The same counts, nothing written.
**Not reversible (M-6).** The code before this version ignores the field; removing it would only lose the type of
tasks renamed since.
**Frozen (M-7).** Collection name, category and types are literals on the class.
"""

from __future__ import annotations

from typing import Any, ClassVar, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


class CareTaskReminderTypeMigration(Migration):
    version = "0117"
    name = "care_task_reminder_type"
    description = (
        "#3398: a care_reminder task without reminder_type gets the type its name ends in; a name that spells none "
        "leaves it empty and is counted."
    )
    reversible = False

    #: Frozen (M-7).
    TASKS = "tasks"
    CARE_REMINDER = "care_reminder"
    SEPARATOR = "— "
    TYPES: ClassVar[tuple[str, ...]] = (
        "watering",
        "fertilizing",
        "repotting",
        "pest_check",
        "location_check",
        "humidity_check",
        "deadheading",
        "tuber_dig",
        "storage_check",
        "spring_uncover",
        "winter_protection",
        "dormancy_health_check",
        "quarter_climate_check",
    )

    #: Keys of unreadable rows a report lists before it only counts.
    LISTED = 25
    #: Keys per update statement.
    BATCH_SIZE = 500

    SCAN = """
    FOR t IN @@tasks
      FILTER t.category == @care_reminder AND t.reminder_type == null
      SORT t._key
      RETURN { key: t._key, name: t.name }
    """

    #: Writes ``@type`` on the listed care tasks that still have none; returns how many it wrote.
    APPLY = """
    FOR t IN @@tasks
      FILTER t._key IN @keys AND t.category == @care_reminder AND t.reminder_type == null
      UPDATE t WITH { reminder_type: @type } IN @@tasks
      COLLECT WITH COUNT INTO written
      RETURN written
    """

    @classmethod
    def read(cls, name: object) -> str | None:
        """The type *name* ends in, or ``None``."""
        if not isinstance(name, str):
            return None
        return next((value for value in cls.TYPES if name.endswith(f"{cls.SEPARATOR}{value}")), None)

    def _apply(self, db: StandardDatabase, keys: list[str], reminder_type: str) -> int:
        written = 0
        for start in range(0, len(keys), self.BATCH_SIZE):
            cursor = cast(
                Cursor,
                db.aql.execute(
                    self.APPLY,
                    bind_vars={
                        "@tasks": self.TASKS,
                        "keys": keys[start : start + self.BATCH_SIZE],
                        "care_reminder": self.CARE_REMINDER,
                        "type": reminder_type,
                    },
                ),
            )
            written += sum(int(n) for n in cursor)
        return written

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not db.has_collection(self.TASKS):
            return MigrationReport(
                version=self.version, name=self.name, scanned=0, changed=0, dry_run=dry_run, details={}
            )
        rows = cast(
            Cursor,
            db.aql.execute(self.SCAN, bind_vars={"@tasks": self.TASKS, "care_reminder": self.CARE_REMINDER}),
        )
        scanned = 0
        readable: dict[str, list[str]] = {}
        unreadable: list[str] = []
        for row in rows:
            scanned += 1
            reminder_type = self.read(row["name"])
            if reminder_type is None:
                unreadable.append(str(row["key"]))
            else:
                readable.setdefault(reminder_type, []).append(str(row["key"]))
        planned = sum(len(keys) for keys in readable.values())
        details: dict[str, Any] = {
            "by_type": {value: len(keys) for value, keys in sorted(readable.items())},
            "unreadable": {"count": len(unreadable), "listed": unreadable[: self.LISTED]},
        }
        if dry_run:
            details["will_write"] = planned
            logger.info(
                "care_task_reminder_type_dry_run", scanned=scanned, will_write=planned, unreadable=len(unreadable)
            )
            return MigrationReport(
                version=self.version, name=self.name, scanned=scanned, changed=0, dry_run=True, details=details
            )
        written = sum(self._apply(db, keys, value) for value, keys in sorted(readable.items()))
        details["written"] = written
        details["skipped_changed_since_scan"] = planned - written
        logger.info("care_task_reminder_type_applied", scanned=scanned, written=written, unreadable=len(unreadable))
        return MigrationReport(
            version=self.version, name=self.name, scanned=scanned, changed=written, dry_run=False, details=details
        )


migration = CareTaskReminderTypeMigration()
