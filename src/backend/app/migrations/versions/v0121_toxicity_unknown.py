"""v0121 - #3456: a stored "not toxic" that no shipped data supports becomes unknown.

**Why.** Until #3456 a toxicity group nobody had named was stored as ``false``, the same value a researched "not toxic"
has. The two are told apart once, here, by the shipped data (operator decision of 2026-12-31).

**Rule.** A stored ``false`` stays where :attr:`ToxicityUnknownMigration.SUPPORTED` names the species and the group: the
seed files of this version state it (``toxicity: {is_toxic_*: false}`` or the flat ``is_toxic: false``). Every other
``false`` becomes unknown, also the former seed value of *Aphelandra squarrosa*, whose comment names an irritant sap.
A ``severity: none`` beside it goes too, because it repeats the same all-clear. The rule goes by the species' name,
whoever owns the row. ``true`` is never read as a candidate and never written.

**How unknown is stored.** The field is removed, not set to ``null``: a replica of the previous version still running
during a rolling update reads a missing group as before, but cannot load a ``null`` one.

**Old values.** What is removed is kept on the row in ``toxicity_before_v0121``, in the same write. ``down`` puts it
back where nothing newer is recorded, and removes the copy. That includes the unsourced all-clear: after ``down`` a
group reads "not toxic" again although it was left unknown on purpose, also one a later seed version cleared of its
value. ``down`` is for going back to the previous version, not a repair.

**Consistent against a live writer.** The update re-checks that every planned group still is ``false``; a row changed
between scan and write is skipped and counted (``skipped_changed_since_scan``).

**Idempotent (M-3).** After a run only supported ``false`` values are left; a second run writes nothing.
**Dry run (M-5).** The same counts, nothing written.
**Frozen (M-7).** Names, groups and fields are literals; the seed files may move on.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, ClassVar, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


class ToxicityUnknownMigration(Migration):
    version = "0121"
    name = "toxicity_unknown"
    description = (
        "#3456: a stored 'not toxic' without support in the shipped data becomes unknown; the old value is kept on "
        "the row and restored by down."
    )
    reversible = True

    #: Frozen (M-7).
    SPECIES = "species"
    CATS = "is_toxic_cats"
    DOGS = "is_toxic_dogs"
    CHILDREN = "is_toxic_children"
    GROUPS: ClassVar[tuple[str, ...]] = (CATS, DOGS, CHILDREN)

    #: Normalized scientific name -> the groups the seed files of this version call "not toxic".
    SUPPORTED: ClassVar[dict[str, tuple[str, ...]]] = {
        "adiantum raddianum": GROUPS,
        "aechmea fasciata": GROUPS,
        "allium cepa": (CHILDREN,),
        "allium sativum": (CHILDREN,),
        "asparagus officinalis": (CHILDREN,),
        "aspidistra elatior": GROUPS,
        "asplenium nidus": GROUPS,
        "astilbe chinensis": GROUPS,
        "beaucarnea recurvata": GROUPS,
        "brassica oleracea var. sabellica": GROUPS,
        "calendula officinalis": GROUPS,
        "cattleya hybrida": GROUPS,
        "ceropegia woodii": GROUPS,
        "chamaedorea elegans": GROUPS,
        "cornus mas": GROUPS,
        "ctenanthe burle-marxii": GROUPS,
        "dahlia x cultorum": (CHILDREN,),
        "dendrobium nobile": GROUPS,
        "echinacea purpurea": GROUPS,
        "streptocarpus ionanthus": GROUPS,
    }

    #: Rows per update statement.
    BATCH_SIZE = 500

    SCAN = """
    FOR s IN @@species
      FILTER s.toxicity.is_toxic_cats == false
          OR s.toxicity.is_toxic_dogs == false
          OR s.toxicity.is_toxic_children == false
      SORT s._key
      RETURN {
        key: s._key,
        name: NOT_NULL(s.scientific_name_normalized, LOWER(s.scientific_name)),
        toxicity: s.toxicity
      }
    """

    #: Removes ``@groups`` (and a ``severity: none``) from the listed rows on which all of them still are ``false``.
    #: A copy an earlier run left wins over the values of this one.
    APPLY = """
    FOR s IN @@species
      FILTER s._key IN @keys
      FILTER LENGTH(FOR g IN @groups FILTER s.toxicity[g] == false RETURN 1) == LENGTH(@groups)
      LET fields = s.toxicity.severity == "none" ? PUSH(@groups, "severity") : @groups
      UPDATE s WITH {
        toxicity: UNSET(s.toxicity, fields),
        toxicity_before_v0121: MERGE(KEEP(s.toxicity, fields), NOT_NULL(s.toxicity_before_v0121, {}))
      } IN @@species OPTIONS { mergeObjects: false }
      COLLECT WITH COUNT INTO written
      RETURN written
    """

    KEPT = """
    FOR s IN @@species
      FILTER s.toxicity_before_v0121 != null
      SORT s._key
      RETURN s._key
    """

    #: Puts back what is still unknown; a value recorded since stays, and ``severity: none`` never joins a toxic group.
    RESTORE = """
    FOR s IN @@species
      FILTER s._key IN @keys AND s.toxicity_before_v0121 != null
      LET now = NOT_NULL(s.toxicity, { toxic_parts: [], toxic_compounds: [] })
      LET toxic = now.is_toxic_cats == true OR now.is_toxic_dogs == true OR now.is_toxic_children == true
      LET fields = (
        FOR f IN ATTRIBUTES(s.toxicity_before_v0121)
          FILTER now[f] == null AND NOT (f == "severity" AND toxic)
          RETURN f
      )
      UPDATE s WITH {
        toxicity: MERGE(now, KEEP(s.toxicity_before_v0121, fields)),
        toxicity_before_v0121: null
      } IN @@species OPTIONS { mergeObjects: false, keepNull: false }
      COLLECT WITH COUNT INTO written
      RETURN written
    """

    @classmethod
    def unsupported(cls, name: str | None, toxicity: Mapping[str, Any]) -> tuple[str, ...]:
        """The groups stored as "not toxic" that the shipped data does not support for the species *name*."""
        supported = cls.SUPPORTED.get(name or "", ())
        return tuple(group for group in cls.GROUPS if toxicity.get(group) is False and group not in supported)

    def _write(self, db: StandardDatabase, query: str, keys: list[str], **bind_vars: Any) -> int:
        written = 0
        for start in range(0, len(keys), self.BATCH_SIZE):
            batch = {"@species": self.SPECIES, "keys": keys[start : start + self.BATCH_SIZE], **bind_vars}
            written += sum(int(n) for n in cast(Cursor, db.aql.execute(query, bind_vars=batch)))
        return written

    def _report(self, *, scanned: int, changed: int, dry_run: bool, details: dict[str, Any]) -> MigrationReport:
        return MigrationReport(
            version=self.version, name=self.name, scanned=scanned, changed=changed, dry_run=dry_run, details=details
        )

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not db.has_collection(self.SPECIES):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        rows = cast(Iterable[dict[str, Any]], db.aql.execute(self.SCAN, bind_vars={"@species": self.SPECIES}))
        scanned = 0
        plan: dict[tuple[str, ...], list[str]] = {}
        for row in rows:
            scanned += 1
            groups = self.unsupported(row["name"], row["toxicity"])
            if groups:
                plan.setdefault(groups, []).append(str(row["key"]))
        planned = sum(map(len, plan.values()))
        details: dict[str, Any] = {
            "made_unknown": {group: sum(len(k) for g, k in plan.items() if group in g) for group in self.GROUPS},
            "supported": scanned - planned,
        }
        if dry_run:
            details["will_write"] = planned
            logger.info("toxicity_unknown_dry_run", scanned=scanned, will_write=planned)
            return self._report(scanned=scanned, changed=0, dry_run=True, details=details)
        written = sum(self._write(db, self.APPLY, keys, groups=list(groups)) for groups, keys in sorted(plan.items()))
        details["written"] = written
        details["skipped_changed_since_scan"] = planned - written
        logger.info("toxicity_unknown_applied", scanned=scanned, written=written)
        return self._report(scanned=scanned, changed=written, dry_run=False, details=details)

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not db.has_collection(self.SPECIES):
            return self._report(scanned=0, changed=0, dry_run=dry_run, details={})
        cursor = cast(Cursor, db.aql.execute(self.KEPT, bind_vars={"@species": self.SPECIES}))
        keys = [str(key) for key in cursor]
        if dry_run:
            return self._report(scanned=len(keys), changed=0, dry_run=True, details={"will_write": len(keys)})
        restored = self._write(db, self.RESTORE, keys)
        logger.info("toxicity_unknown_reverted", restored=restored)
        return self._report(scanned=len(keys), changed=restored, dry_run=False, details={"restored": restored})


migration = ToxicityUnknownMigration()
