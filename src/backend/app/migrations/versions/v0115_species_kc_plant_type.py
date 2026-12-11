"""v0115 — F-36: the catalogue species get the plant type of the crop-coefficient table (REQ-037 §2.1).

**Why.** The irrigation demand resolves a crop coefficient by plant type and season stage, and the plant type is a
field of the species (``kc_plant_type``). The Steckbrief row "Pflanzentyp" decides it per species and the seed carries
exactly that value. The seed loaders run on every start and write a type the seed names onto the global species, so
on most installations this migration finds little left to do; it makes the step explicit and recorded for an
installation that already holds the catalogue, instead of leaving it to the order of the boot.

**Step.** Every **global** species (``tenant_key`` empty) whose scientific name is in :attr:`PLANT_TYPES` and whose
``kc_plant_type`` is ``null`` or absent gets the frozen type. Nothing else is written:

* a species that already carries a type keeps it (``kept_typed``): the migration only fills gaps. For a global
  species the Steckbrief leads all the same - the next seed run writes the Steckbrief's type over a differing one;
* a tenant's own species is never touched, whatever its name: a catalogue value is not written onto a tenant's row
  (``skipped_tenant_species``);
* a catalogue species not in the table stays empty - no row of the table fits it.

**Consistent against a live writer.** The update re-checks ``kc_plant_type == null``; a species typed between scan
and write is skipped and counted (``skipped_changed_since_scan``).

**Idempotent (M-3).** A second run finds no empty species of the table and writes nothing.
**Dry run (M-5).** Counts per bucket, nothing written.
**Not reversible (M-6).** ``down`` cannot tell a type this migration wrote from one a person set afterwards.
A build before this one ignores the field.
**Frozen (M-7).** Collection name, field name and ``PLANT_TYPES`` are literals on the class, taken from the
Steckbrief rows as they stood on 2026-12-11 (81 species).
"""

from __future__ import annotations

from typing import Any, ClassVar, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


class SpeciesKcPlantTypeMigration(Migration):
    version = "0115"
    name = "species_kc_plant_type"
    description = (
        "F-36: a global catalogue species without a Kc plant type gets the type its Steckbrief states "
        "(REQ-037 §2.1); typed species and tenant species are left alone."
    )
    reversible = False

    #: Frozen collection and field name (M-7).
    SPECIES = "species"
    FIELD = "kc_plant_type"

    #: Species keys a report lists per bucket before it only counts.
    LISTED = 25
    #: Keys per update statement.
    BATCH_SIZE = 500

    #: The plant type per scientific name, frozen from the Steckbrief rows "Pflanzentyp" at this version.
    PLANT_TYPES: ClassVar[dict[str, str]] = {
        "Allium cepa": "vegetable_leafy",
        "Allium porrum": "vegetable_leafy",
        "Allium sativum": "vegetable_leafy",
        "Allium schoenoprasum": "herb",
        "Anethum graveolens": "herb",
        "Apium graveolens": "vegetable_leafy",
        "Apium graveolens var. rapaceum": "vegetable_root",
        "Artemisia dracunculus": "herb",
        "Beta vulgaris subsp. vulgaris": "vegetable_root",
        "Brassica oleracea var. botrytis": "vegetable_leafy",
        "Brassica oleracea var. capitata": "vegetable_leafy",
        "Brassica oleracea var. gemmifera": "vegetable_leafy",
        "Brassica oleracea var. gongylodes": "vegetable_leafy",
        "Brassica oleracea var. italica": "vegetable_leafy",
        "Brassica oleracea var. sabellica": "vegetable_leafy",
        "Buxus sempervirens": "shrub",
        "Calendula officinalis": "herb",
        "Cannabis sativa": "cannabis",
        "Capsicum annuum": "vegetable_fruit",
        "Cichorium intybus": "vegetable_leafy",
        "Citrullus lanatus": "cucurbits",
        "Coriandrum sativum": "herb",
        "Cornus mas": "shrub",
        "Cucumis melo": "cucurbits",
        "Cucumis sativus": "cucurbits",
        "Cucurbita maxima": "cucurbits",
        "Cucurbita pepo": "cucurbits",
        "Daucus carota": "vegetable_leafy",
        "Eruca vesicaria": "vegetable_leafy",
        "Foeniculum vulgare": "vegetable_leafy",
        "Forsythia x intermedia": "shrub",
        "Fragaria x ananassa": "strawberry",
        "Glycine max": "legumes",
        "Hydrangea macrophylla": "shrub",
        "Lactuca sativa": "vegetable_leafy",
        "Lavandula angustifolia": "herb",
        "Lens culinaris": "legumes",
        "Levisticum officinale": "herb",
        "Ligustrum vulgare": "shrub",
        "Luffa aegyptiaca": "cucurbits",
        "Lupinus polyphyllus": "green_manure",
        "Malus domestica": "tree",
        "Matricaria chamomilla": "herb",
        "Medicago sativa": "green_manure",
        "Melissa officinalis": "herb",
        "Mentha piperita": "herb",
        "Ocimum basilicum": "herb",
        "Origanum vulgare": "herb",
        "Pastinaca sativa": "vegetable_root",
        "Petroselinum crispum": "herb",
        "Phacelia tanacetifolia": "green_manure",
        "Phaseolus vulgaris": "legumes",
        "Physalis peruviana": "vegetable_fruit",
        "Pisum sativum": "legumes",
        "Prunus avium": "tree",
        "Prunus domestica": "tree",
        "Pyrus communis": "tree",
        "Raphanus sativus": "vegetable_leafy",
        "Rhododendron spp.": "shrub",
        "Ribes rubrum": "berry",
        "Ribes uva-crispa": "berry",
        "Rosa spp.": "shrub",
        "Rubus fruticosus agg.": "berry",
        "Rubus idaeus": "berry",
        "Salvia officinalis": "herb",
        "Salvia rosmarinus": "herb",
        "Sambucus nigra": "berry",
        "Satureja hortensis": "herb",
        "Sinapis alba": "green_manure",
        "Solanum lycopersicum": "vegetable_fruit",
        "Solanum melongena": "vegetable_fruit",
        "Solanum tuberosum": "vegetable_root",
        "Spinacia oleracea": "vegetable_leafy",
        "Syringa vulgaris": "shrub",
        "Thymus vulgaris": "herb",
        "Trifolium pratense": "green_manure",
        "Tropaeolum majus": "herb",
        "Vaccinium corymbosum": "berry",
        "Viburnum opulus": "shrub",
        "Vicia faba": "legumes",
        "Weigela florida": "shrub",
    }

    #: Every species whose name the table knows, with what decides its bucket.
    SCAN = """
    FOR sp IN @@species
      FILTER sp.scientific_name IN @names
      SORT sp._key
      RETURN {
        key: sp._key,
        scientific_name: sp.scientific_name,
        is_global: sp.tenant_key == null OR sp.tenant_key == "",
        typed: sp[@field] != null
      }
    """

    #: Writes ``@target`` on the listed species that still carry no type; returns how many it wrote.
    APPLY = """
    FOR sp IN @@species
      FILTER sp._key IN @keys AND sp[@field] == null
      FILTER sp.tenant_key == null OR sp.tenant_key == ""
      UPDATE sp WITH { [@field]: @target } IN @@species
      COLLECT WITH COUNT INTO written
      RETURN written
    """

    @classmethod
    def decide(cls, row: dict[str, Any]) -> tuple[str, str | None]:
        """The bucket of a scanned species and the type to write (``None`` = leave it)."""
        if not row.get("is_global"):
            return "skipped_tenant_species", None
        if row.get("typed"):
            return "kept_typed", None
        return "typed_from_steckbrief", cls.PLANT_TYPES[str(row["scientific_name"])]

    def _apply(self, db: StandardDatabase, keys: list[str], target: str) -> int:
        written = 0
        for start in range(0, len(keys), self.BATCH_SIZE):
            cursor = cast(
                Cursor,
                db.aql.execute(
                    self.APPLY,
                    bind_vars={
                        "@species": self.SPECIES,
                        "keys": keys[start : start + self.BATCH_SIZE],
                        "field": self.FIELD,
                        "target": target,
                    },
                ),
            )
            written += sum(int(n) for n in cursor)
        return written

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        if not db.has_collection(self.SPECIES):
            return MigrationReport(
                version=self.version, name=self.name, scanned=0, changed=0, dry_run=dry_run, details={}
            )
        rows = cast(
            Cursor,
            db.aql.execute(
                self.SCAN,
                bind_vars={"@species": self.SPECIES, "names": sorted(self.PLANT_TYPES), "field": self.FIELD},
            ),
        )
        scanned = 0
        buckets: dict[str, dict[str, Any]] = {}
        targets: dict[str, list[str]] = {}
        for row in rows:
            scanned += 1
            bucket, target = self.decide(row)
            entry = buckets.setdefault(bucket, {"count": 0, "listed": []})
            entry["count"] += 1
            if len(entry["listed"]) < self.LISTED:
                entry["listed"].append(str(row["key"]))
            if target is not None:
                targets.setdefault(target, []).append(str(row["key"]))
        planned = sum(len(keys) for keys in targets.values())
        details: dict[str, Any] = {"buckets": buckets, "per_type": {t: len(k) for t, k in sorted(targets.items())}}
        if dry_run:
            details["will_write"] = planned
            logger.info("species_kc_plant_type_dry_run", scanned=scanned, will_write=planned)
            return MigrationReport(
                version=self.version, name=self.name, scanned=scanned, changed=0, dry_run=True, details=details
            )
        written = sum(self._apply(db, keys, target) for target, keys in sorted(targets.items()))
        details["written"] = written
        details["skipped_changed_since_scan"] = planned - written
        logger.info("species_kc_plant_type_applied", scanned=scanned, written=written)
        return MigrationReport(
            version=self.version, name=self.name, scanned=scanned, changed=written, dry_run=False, details=details
        )


migration = SpeciesKcPlantTypeMigration()
