"""v0118 - #3465: a stored care profile records where its watering interval comes from.

**Why.** Since #3465 the interval a user set goes before every other source and the general template after the phase.
Which of the two a stored ``watering_interval_days`` is was never recorded: ``auto_generated`` covers the whole
profile, and before #1507 an edit did not even clear it.

**Which rows.** Every profile without a ``watering_interval_source``.

**How it is derived.** The interval is compared with the one generated for the plant today:

* equal - generated: ``species`` when a watering guide of the species or cultivar gives it, else ``template``. That
  holds for an edited profile too; its interval is not what was edited.
* different, no former default, and the profile is marked as edited (``auto_generated`` false) - ``user``.
* different, but marked as generated, or equal to a default an older version generated for the plant (the 7 days of the
  former fallback, the template of its care style, the template of its family before the species had a guide). Nobody
  can tell, so the field stays empty and is counted (``unknown``). The code then takes the interval that waters less
  often.
* no plant, or a document that does not hydrate - empty and counted.

**What is not touched.** The interval itself, the learned interval, every other field. A learned interval without a
recorded base counts only while it is not shorter than the interval it replaces, so none has to be deleted.

**Consistent against a live writer.** The update re-checks the empty field and the interval it was derived from.
**Idempotent (M-3).** A second run finds only the unknown rows and derives the same.
**Dry run (M-5).** The same counts, nothing written.
**Reversible (M-6).** ``down`` removes the two fields; the code before this version does not know them. Sources recorded
by later edits are derived again on the next ``up``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from typing import Any, ClassVar, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase
from pydantic import ValidationError

from app.domain.engines.care_reminder_engine import CARE_STYLE_PRESETS, CareReminderEngine
from app.domain.models.care_reminder import CareProfile
from app.domain.services.care_reminder_service import resolve_care_inputs
from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport
from app.migrations.support.care_profile_recompute import CareProfileRecompute

logger = structlog.get_logger(__name__)


class WateringIntervalSourceMigration(Migration):
    version = "0118"
    name = "watering_interval_source"
    description = (
        "#3465: a care profile records whether its watering interval was set by the user or generated from the species "
        "or the care template; one that cannot be told stays empty and is counted."
    )
    reversible = True

    #: Frozen (M-7).
    PROFILES = "care_profiles"
    REQUIRED: ClassVar[tuple[str, ...]] = (
        "care_profiles",
        "plant_instances",
        "species",
        "cultivars",
        "botanical_families",
    )
    FIELDS: ClassVar[tuple[str, ...]] = ("watering_interval_source", "watering_interval_learned_base")
    BATCH_SIZE = 500
    #: What every plant got whose family was not resolved (#1489) or not mapped (#1505).
    FORMER_FALLBACK_DAYS = 7

    SCAN = "FOR p IN @@profiles FILTER p.watering_interval_source == null SORT p._key RETURN p._key"

    #: Writes the source of each row whose interval is still the one it was derived from; returns the written keys.
    APPLY = """
    FOR row IN @rows
      FOR p IN @@profiles
        FILTER p._key == row.key AND p.watering_interval_source == null
        FILTER p.watering_interval_days == row.days
        UPDATE p WITH { watering_interval_source: row.source } IN @@profiles
        RETURN p._key
    """

    REMOVE = """
    FOR p IN @@profiles
      FILTER HAS(p, @source) OR HAS(p, @base)
      REPLACE p WITH UNSET(p, @source, @base) IN @@profiles
      RETURN 1
    """
    COUNT = "FOR p IN @@profiles FILTER HAS(p, @source) OR HAS(p, @base) RETURN 1"

    @staticmethod
    def source_of(
        stored: CareProfile, generated: CareProfile, *, from_guide: bool, former_defaults: Collection[int] = ()
    ) -> str | None:
        """Where the stored interval comes from, ``None`` when it cannot be told."""
        if stored.watering_interval_days == generated.watering_interval_days:
            return "species" if from_guide else "template"
        if stored.auto_generated or stored.watering_interval_days in former_defaults:
            return None
        return "user"

    def _derive(self, db: StandardDatabase, keys: list[str]) -> tuple[list[dict[str, Any]], Counter[str]]:
        """The rows to write for one batch, and how many got which answer."""
        read = CareProfileRecompute
        documents = read._profiles(db, keys)
        plants = read._plants(db, sorted({str(d.get("plant_key") or "") for d in documents}))
        species, _ = read._species_index(db, sorted({str(p["species"]) for p in plants.values() if p.get("species")}))
        cultivars, _ = read._cultivar_index(
            db, sorted({str(p["cultivar"]) for p in plants.values() if p.get("cultivar")})
        )
        families = read._family_names(db, sorted({s.family_key for s in species.values() if s.family_key}))
        engine = CareReminderEngine()

        rows: list[dict[str, Any]] = []
        counts: Counter[str] = Counter()
        for document in documents:
            plant = plants.get(str(document.get("plant_key") or ""))
            if plant is None:
                counts["plant_missing"] += 1
                continue
            species_key, cultivar_key = str(plant.get("species") or ""), str(plant.get("cultivar") or "")
            if (species_key and species_key not in species) or (cultivar_key and cultivar_key not in cultivars):
                counts["unreadable"] += 1
                continue
            inputs = resolve_care_inputs(
                species.get(species_key), cultivars.get(cultivar_key), resolve_family_name=families.get
            )
            try:
                stored = CareProfile(**document)
                generated = engine.auto_generate_profile(
                    botanical_family=inputs.family_name,
                    plant_key=stored.plant_key,
                    watering_guide=inputs.watering_guide,
                )
            except ValidationError:
                counts["unreadable"] += 1
                continue
            former_defaults = {
                self.FORMER_FALLBACK_DAYS,
                CARE_STYLE_PRESETS[stored.care_style]["watering_interval_days"],
                CARE_STYLE_PRESETS[generated.care_style]["watering_interval_days"],
            }
            source = self.source_of(
                stored,
                generated,
                from_guide=inputs.watering_guide is not None,
                former_defaults=former_defaults,
            )
            counts[source or "unknown"] += 1
            if source is not None:
                rows.append({"key": document["_key"], "days": stored.watering_interval_days, "source": source})
        return rows, counts

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        missing = [name for name in self.REQUIRED if not db.has_collection(name)]
        if missing:
            return MigrationReport(
                version=self.version,
                name=self.name,
                scanned=0,
                changed=0,
                dry_run=dry_run,
                precondition_unmet=True,
                details={"missing_collections": missing},
            )
        keys = [str(key) for key in cast(Cursor, db.aql.execute(self.SCAN, bind_vars={"@profiles": self.PROFILES}))]
        counts: Counter[str] = Counter()
        planned = written = 0
        for start in range(0, len(keys), self.BATCH_SIZE):
            rows, batch = self._derive(db, keys[start : start + self.BATCH_SIZE])
            counts += batch
            planned += len(rows)
            if rows and not dry_run:
                cursor = cast(Cursor, db.aql.execute(self.APPLY, bind_vars={"@profiles": self.PROFILES, "rows": rows}))
                written += len(list(cursor))
        details: dict[str, Any] = {"by_answer": dict(sorted(counts.items()))}
        if dry_run:
            details["will_write"] = planned
        else:
            details["skipped_changed_since_scan"] = planned - written
        logger.info("watering_interval_source", scanned=len(keys), written=written, dry_run=dry_run, **counts)
        return MigrationReport(
            version=self.version, name=self.name, scanned=len(keys), changed=written, dry_run=dry_run, details=details
        )

    def down(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        changed = 0
        if db.has_collection(self.PROFILES):
            bind: dict[str, Any] = {"@profiles": self.PROFILES, "source": self.FIELDS[0], "base": self.FIELDS[1]}
            query = self.COUNT if dry_run else self.REMOVE
            changed = len(list(cast(Cursor, db.aql.execute(query, bind_vars=bind))))
        return MigrationReport(
            version=self.version,
            name=self.name,
            scanned=changed,
            changed=0 if dry_run else changed,
            dry_run=dry_run,
            details={"will_remove": changed} if dry_run else {},
        )


migration = WateringIntervalSourceMigration()
