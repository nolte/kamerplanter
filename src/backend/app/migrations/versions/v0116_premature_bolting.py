"""v0116 - F-35: vegetable sequences, the ``bolting`` entry and the end of spinach's legacy bolting (REQ-003 E6).

**Why.** Premature bolting is an off-path entry of a species' phase sequence. Before this version most of the thirteen
species it is declared for hang on the blanket ``indoor_default``, their plants stand on its entries or on legacy
growth phases, and spinach carries a rule ``vegetative -> bolting`` into a legacy phase no sequence knows.

**Steps, in this order** (issue #3152, feature ``premature-bolting-phase-sequence``, acceptance-7 and -10):

1. *Templates.* The phase ``bolting`` and the three vegetable sequences exist with their off-path entry. Migrations run
   before the seeds, so this version cannot wait for them: what is missing is created from the frozen tables below,
   through the repository and without fixed keys. The seed run of the same boot finds the documents by name and fills
   in their texts. No entry of an existing sequence is removed.
2. *Bindings.* Every species row of the thirteen names has exactly one ``has_phase_sequence`` edge, to its vegetable
   sequence. A ``manual`` binding is an override and stays, with everything that hangs on that species.
3. *Declarations.* The global rows get ``premature_bolting_from_phases`` where it is empty. A tenant's own species is
   not declared: a catalogue value is not written onto a tenant's row.
4. *Plants* whose current phase is no entry of the bound sequence move there - by phase name, else by the days since
   planting (``phase_placement``), never onto the off-path entry. The name comes from the open history entry; without
   one, from the phase the plant stands on. An ended plant (``removed_on``) is placed by that name only, never by days.
5. *Spinach on the legacy* ``bolting`` moves to the new entry, marked premature. Then every transition rule into the
   legacy phase goes. The legacy phase document stays: closed history entries, the tenant export and the API resolve it.

**History.** Unlike v0040, nothing is rewritten or backdated. The open entry is closed the way every transition closes
it (end, duration, reason) and a new entry starts at the same instant, also when the phase name is the same. A live
plant without an open entry gets the new one all the same; it carries on the plant's cycle number. An ended plant only
has its ``current_phase_key`` rewritten. Entries this version writes carry :attr:`REASON`.

**Planting runs** carry a phase of their own, and detaching a plant copies it onto that plant. A run whose phase is no
entry of its species' sequence moves by the same rule (its species is that of its first entry, as when the run got the
phase; elapsed days count from its start; a completed or cancelled run counts as ended). A run never moves onto the
off-path entry: premature bolting is a change of the single plant.

**Left alone and counted** (``left``, ``runs_left``): a plant or run the rule cannot place, and a plant of another
species that stands on a legacy ``bolting`` phase. The reachability report at startup lists the plants. A plant without
any phase has nothing to move and is only counted (``plants_without_phase``).

**Recoverable by hand.** ``rebound`` in the report and the log names each rebound species with its previous sequences.

**Consistent against a live writer.** Each plant or run moves in one transaction that re-checks the phase and
the end it was planned from and reads the open history entries itself.
**Idempotent (M-3).** A second run finds one right edge, filled declarations, every plant on its sequence and no rule.
**Dry run (M-5).** The same plan and counts, nothing written.
**Not reversible (M-6).** The previous bindings and phases are not kept per row.
**Frozen (M-7).** Names, sequences, durations and declarations are literals of this version.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, ClassVar, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase, TransactionDatabase

from app.common.enums import CycleType, StressTolerance
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.domain.calculators.scientific_name import normalize_scientific_name
from app.domain.engines.phase_placement import Placement, PlacementCandidate, place_plant_in_sequence
from app.domain.models.phase_sequence import PhaseDefinition, PhaseSequence, PhaseSequenceEntry
from app.migrations.framework.base import Migration
from app.migrations.framework.report import MigrationReport

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class EntryTemplate:
    """One entry of a frozen sequence; its position in the tuple is its order."""

    phase: str
    duration_days: int | None = None
    is_terminal: bool = False
    allows_harvest: bool = False
    is_off_path: bool = False


@dataclass
class Target:
    """A vegetable sequence as the plan needs it; the keys are placeholders when a dry run finds it missing."""

    sequence_key: str
    entry_keys: set[str] = field(default_factory=set)
    #: The linear path only: the off-path entry is no candidate, neither by name nor by days.
    candidates: list[PlacementCandidate] = field(default_factory=list)
    bolting_key: str = ""


@dataclass
class Move:
    """One plant or planting run and where it goes."""

    key: str
    from_key: str
    entry_key: str
    phase_name: str
    ended: bool
    is_premature: bool
    anchored_by: str
    cycle_number: int
    started_at: str | None
    is_run: bool = False


class PrematureBoltingMigration(Migration):
    version = "0116"
    name = "premature_bolting"
    description = (
        "F-35: thirteen vegetables move to a vegetable phase sequence with an off-path bolting entry, "
        "with their plants; spinach's legacy bolting rule goes (REQ-003 E6)."
    )
    reversible = False

    #: Written as ``transition_reason`` of every history entry this version closes or opens.
    REASON = "migration:v0116"
    #: ``bound_by`` of every edge it writes (the convention of v0040).
    BOUND_BY = "migration:v0116"
    MANUAL = "manual"
    BOLTING = "bolting"
    SPINACH = "spinacia oleracea"
    #: Plant keys a report lists before it only counts.
    LISTED = 25

    #: Phase name -> (typical days, stress tolerance, watering interval): what a missing definition is created with.
    DEFINITIONS: ClassVar[dict[str, tuple[int, str, int]]] = {
        "germination": (7, "low", 1),
        "seedling": (14, "low", 2),
        "vegetative": (45, "medium", 3),
        "dormancy": (120, "high", 14),
        "sprouting": (21, "low", 3),
        "flowering": (30, "medium", 2),
        "ripening": (14, "high", 2),
        "senescence": (21, "high", 7),
        "bolting": (21, "low", 2),
    }

    SEQUENCES: ClassVar[dict[str, tuple[str, tuple[EntryTemplate, ...]]]] = {
        "annual_harvest": (
            "annual",
            (
                EntryTemplate("germination"),
                EntryTemplate("seedling"),
                EntryTemplate("vegetative", 30),
                EntryTemplate("ripening", 30, allows_harvest=True),
                EntryTemplate("senescence", 14, is_terminal=True),
                EntryTemplate("bolting", is_terminal=True, is_off_path=True),
            ),
        ),
        "biennial_vernalization": (
            "biennial",
            (
                EntryTemplate("germination"),
                EntryTemplate("seedling"),
                EntryTemplate("vegetative"),
                EntryTemplate("dormancy", 90),
                EntryTemplate("flowering"),
                EntryTemplate("ripening", is_terminal=True, allows_harvest=True),
                EntryTemplate("bolting", is_terminal=True, is_off_path=True),
            ),
        ),
        "biennial_first_year_harvest": (
            "biennial",
            (
                EntryTemplate("germination", 14),
                EntryTemplate("seedling", 21),
                EntryTemplate("vegetative", 90, allows_harvest=True),
                EntryTemplate("dormancy", 90),
                EntryTemplate("sprouting", 14),
                EntryTemplate("flowering", 30),
                EntryTemplate("ripening", 45, allows_harvest=True),
                EntryTemplate("senescence", 14, is_terminal=True),
                EntryTemplate("bolting", is_terminal=True, is_off_path=True),
            ),
        ),
    }

    #: Normalised scientific name -> (sequence, phases premature bolting can start from).
    SPECIES: ClassVar[dict[str, tuple[str, tuple[str, ...]]]] = {
        "spinacia oleracea": ("annual_harvest", ("vegetative", "ripening")),
        "lactuca sativa": ("annual_harvest", ("vegetative", "ripening")),
        "raphanus sativus": ("annual_harvest", ("vegetative", "ripening")),
        "coriandrum sativum": ("annual_harvest", ("vegetative", "ripening")),
        "eruca vesicaria": ("annual_harvest", ("vegetative", "ripening")),
        "foeniculum vulgare": ("annual_harvest", ("vegetative", "ripening")),
        "beta vulgaris subsp. vulgaris": ("biennial_first_year_harvest", ("vegetative",)),
        "apium graveolens": ("biennial_first_year_harvest", ("vegetative",)),
        "apium graveolens var. rapaceum": ("biennial_first_year_harvest", ("vegetative",)),
        "allium cepa": ("biennial_vernalization", ("vegetative",)),
        "daucus carota": ("biennial_first_year_harvest", ("vegetative",)),
        "brassica oleracea var. gongylodes": ("biennial_first_year_harvest", ("vegetative",)),
        "brassica oleracea var. capitata": ("biennial_first_year_harvest", ("vegetative",)),
    }

    @staticmethod
    def _rows(
        db: StandardDatabase | TransactionDatabase, query: str, bind_vars: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return list(cast(Cursor, db.aql.execute(query, bind_vars=bind_vars or {})))

    @staticmethod
    def _as_datetime(value: object) -> datetime | None:
        """A stored timestamp or date as an aware datetime; ``None`` when there is none or it cannot be read."""
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(str(value))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)

    # -- 1. templates -------------------------------------------------------------

    def _ensure_templates(
        self, db: StandardDatabase, needed: set[str], created: Counter[str], *, dry_run: bool
    ) -> dict[str, Target]:
        """The needed sequences by name, with whatever was missing created (in a dry run: planned)."""
        repo = ArangoPhaseSequenceRepository(db)
        definitions = {
            str(d["name"]): (str(d["key"]), int(d["days"]))
            for d in self._rows(
                db, "FOR d IN phase_definitions RETURN {key: d._key, name: d.name, days: d.typical_duration_days || 1}"
            )
        }
        targets: dict[str, Target] = {}
        for name in sorted(needed):
            cycle_type, templates = self.SEQUENCES[name]
            for template in templates:
                if template.phase in definitions:
                    continue
                days, stress, watering = self.DEFINITIONS[template.phase]
                created["definitions"] += 1
                key = f"new:{template.phase}"
                if not dry_run:
                    definition = PhaseDefinition(
                        name=template.phase,
                        typical_duration_days=days,
                        stress_tolerance=StressTolerance(stress),
                        watering_interval_days=watering,
                        is_system=True,
                    )
                    key = repo.create_definition(definition).key or ""
                definitions[template.phase] = (key, days)

            stored = self._rows(
                db, "FOR s IN phase_sequences FILTER s.name == @n SORT s._key RETURN {key: s._key}", {"n": name}
            )
            sequence_key = str(stored[0]["key"]) if stored else f"new:{name}"
            if not stored:
                created["sequences"] += 1
                if not dry_run:
                    sequence = PhaseSequence(name=name, cycle_type=CycleType(cycle_type), is_system=True)
                    sequence_key = repo.create_sequence(sequence).key or ""
            targets[name] = self._ensure_entries(
                db, repo, Target(sequence_key), templates, definitions, created, dry_run=dry_run
            )
        return targets

    def _ensure_entries(
        self,
        db: StandardDatabase,
        repo: ArangoPhaseSequenceRepository,
        target: Target,
        templates: tuple[EntryTemplate, ...],
        definitions: dict[str, tuple[str, int]],
        created: Counter[str],
        *,
        dry_run: bool,
    ) -> Target:
        phase_by_definition = {key: (name, days) for name, (key, days) in definitions.items()}
        entries = self._rows(
            db,
            """
            FOR e IN phase_sequence_entries FILTER e.phase_sequence_key == @sequence
              RETURN {
                key: e._key, definition: e.phase_definition_key, order: e.sequence_order || 0,
                days: e.override_duration_days, off_path: e.is_off_path == true
              }
            """,
            {"sequence": target.sequence_key},
        )
        present = {entry["definition"] for entry in entries}
        for order, template in enumerate(templates):
            definition_key = definitions[template.phase][0]
            if definition_key in present:
                continue
            taken = {int(row["order"]) for row in entries}
            position = max(taken) + 1 if order in taken else order
            entry = PhaseSequenceEntry(
                phase_sequence_key=target.sequence_key,
                phase_definition_key=definition_key,
                sequence_order=position,
                override_duration_days=template.duration_days,
                is_terminal=template.is_terminal,
                allows_harvest=template.allows_harvest,
                is_off_path=template.is_off_path,
            )
            created["entries"] += 1
            key = f"new:{target.sequence_key}:{template.phase}" if dry_run else (repo.create_entry(entry).key or "")
            entries += [
                {
                    "key": key,
                    "definition": definition_key,
                    "order": position,
                    "days": template.duration_days,
                    "off_path": template.is_off_path,
                }
            ]
        for row in entries:
            key = str(row["key"])
            name, days = phase_by_definition.get(str(row["definition"]), ("", 1))
            target.entry_keys.add(key)
            if row["off_path"]:
                if name == self.BOLTING:
                    target.bolting_key = key
                continue
            target.candidates += [
                PlacementCandidate(
                    entry_key=key,
                    phase_name=name,
                    duration_days=int(row["days"] or days),
                    sequence_order=int(row["order"]),
                )
            ]
        return target

    # -- 2. bindings, 3. declarations ----------------------------------------------

    def _species(self, db: StandardDatabase) -> tuple[list[dict[str, Any]], int]:
        """The species rows of the thirteen names with their edges, and how many a person bound (left alone)."""
        rows = self._rows(
            db,
            """
            FOR s IN species
              LET edges = (
                FOR e IN has_phase_sequence FILTER e._from == s._id
                  LET sequence = DOCUMENT(e._to)
                  SORT e._to
                  RETURN {to: PARSE_IDENTIFIER(e._to).key, name: sequence.name, bound_by: e.bound_by}
              )
              SORT s._key
              RETURN {
                key: s._key, name: s.scientific_name, edges: edges,
                is_global: s.tenant_key == null OR s.tenant_key == "",
                declared: s.premature_bolting_from_phases
              }
            """,
        )
        known: list[dict[str, Any]] = []
        manual = 0
        for row in rows:
            row["name"] = normalize_scientific_name(str(row["name"] or ""))
            if row["name"] not in self.SPECIES:
                continue
            if any(edge["bound_by"] == self.MANUAL for edge in row["edges"]):
                manual += 1
                continue
            known += [row]
        return known, manual

    def _bind(
        self, db: StandardDatabase, species: list[dict[str, Any]], targets: dict[str, Target], *, dry_run: bool
    ) -> tuple[list[dict[str, Any]], int]:
        """Leave exactly one edge per species, to its sequence.

        Returns the species that changed, each with its previous bindings, and how many lifecycle configs were brought
        in line. The two are checked independently: an abort between the writes leaves a right edge and a stale field.
        """
        rebound: list[dict[str, Any]] = []
        aligned = 0
        for row in species:
            sequence_name = self.SPECIES[row["name"]][0]
            sequence_key = targets[sequence_name].sequence_key
            if [edge["to"] for edge in row["edges"]] != [sequence_key]:
                change = {
                    "species_key": str(row["key"]),
                    "species": row["name"],
                    "previous": [
                        {"key": edge["to"], "name": edge["name"], "bound_by": edge["bound_by"]} for edge in row["edges"]
                    ],
                    "sequence": sequence_name,
                }
                rebound += [change]
                if not dry_run:
                    # Before the write: after an abort the repeated run finds the new binding and reports nothing.
                    logger.info("premature_bolting_species_rebound", **change)
                    repo = ArangoPhaseSequenceRepository(db)
                    repo.set_species_sequence(row["key"], sequence_key, bound_by=self.BOUND_BY)
            # The field every lifecycle response reports; a species without one keeps it empty.
            stale = self._rows(
                db,
                """
                FOR l IN lifecycle_configs
                  FILTER l.species_key == @species AND l.phase_sequence_key NOT IN [null, "", @sequence]
                  RETURN {key: l._key}
                """,
                {"species": row["key"], "sequence": sequence_key},
            )
            aligned += len(stale)
            if stale and not dry_run:
                self._rows(
                    db,
                    "FOR k IN @keys UPDATE k WITH {phase_sequence_key: @sequence} IN lifecycle_configs",
                    {"keys": [config["key"] for config in stale], "sequence": sequence_key},
                )
        return rebound, aligned

    def _declare(self, db: StandardDatabase, species: list[dict[str, Any]], *, dry_run: bool) -> int:
        """Write the start phases onto global rows that carry none; returns how many it wrote."""
        written = 0
        for row in species:
            if not row["is_global"] or row["declared"]:
                continue
            written += 1
            if not dry_run:
                self._rows(
                    db,
                    "UPDATE @key WITH {premature_bolting_from_phases: @phases} IN species",
                    {"key": row["key"], "phases": list(self.SPECIES[row["name"]][1])},
                )
        return written

    # -- 4. plants, 5. the legacy phase ---------------------------------------------

    def _legacy_bolting(self, db: StandardDatabase, species: list[dict[str, Any]]) -> set[str]:
        """Keys of the growth phase ``bolting`` in the lifecycle of the catalogue's spinach."""
        spinach = [row["key"] for row in species if row["name"] == self.SPINACH and row["is_global"]]
        phases = self._rows(
            db,
            """
            FOR l IN lifecycle_configs FILTER l.species_key IN @species
              FOR g IN growth_phases FILTER g.lifecycle_key == l._key AND g.name == @bolting
                RETURN {key: g._key}
            """,
            {"species": spinach, "bolting": self.BOLTING},
        )
        return {str(phase["key"]) for phase in phases}

    def _plan_moves(
        self,
        db: StandardDatabase,
        species: list[dict[str, Any]],
        targets: dict[str, Target],
        legacy: set[str],
        today: date,
    ) -> tuple[list[Move], list[dict[str, Any]], int]:
        """``(moves, plants left alone, plants without a phase)`` of the species' plants off their bound sequence."""
        by_species = {str(row["key"]): row for row in species}
        plants = self._rows(
            db,
            """
            FOR p IN plant_instances
              FILTER p.species_key IN @species
              LET entry = DOCUMENT("phase_sequence_entries", p.current_phase_key)
              LET growth = entry == null ? DOCUMENT("growth_phases", p.current_phase_key) : null
              LET definition = entry == null ? null : DOCUMENT("phase_definitions", entry.phase_definition_key)
              LET history = (FOR h IN 1..1 OUTBOUND p phase_history_edge FILTER h != null SORT h.entered_at RETURN h)
              SORT p._key
              RETURN {
                key: p._key, species_key: p.species_key, current: p.current_phase_key, planted_on: p.planted_on,
                started_at: p.current_phase_started_at, ended: p.removed_on != null,
                stands_on: entry == null ? growth.name : definition.name, in_growth_phases: growth != null,
                cycle_number: MAX(history[*].cycle_number) || 1,
                open_entries: (
                  FOR h IN history FILTER h.exited_at == null
                    RETURN {key: h._key, phase_name: h.phase_name, entered_at: h.entered_at}
                )
              }
            """,
            {"species": sorted(by_species)},
        )
        moves: list[Move] = []
        left: list[dict[str, Any]] = []
        without_phase = 0
        for plant in plants:
            if not plant["current"]:
                without_phase += 1
                continue
            row = by_species[str(plant["species_key"])]
            target = targets[self.SPECIES[row["name"]][0]]
            if plant["current"] in target.entry_keys:
                continue
            is_spinach = row["name"] == self.SPINACH and row["is_global"]
            premature = is_spinach and plant["current"] in legacy
            placement: Placement | None
            if premature:
                # The key is empty when the sequence carries a bolting step of its own: then the plant stays.
                placement = Placement(target.bolting_key, self.BOLTING, today, "legacy_bolting")
            elif plant["in_growth_phases"] and plant["stands_on"] == self.BOLTING:
                placement = None
            else:
                placement = self._place(plant, target, today)
            if placement is None or not placement.entry_key:
                left += [plant]
                continue
            moves += [
                Move(
                    key=str(plant["key"]),
                    from_key=str(plant["current"]),
                    entry_key=placement.entry_key,
                    phase_name=placement.phase_name,
                    ended=bool(plant["ended"]),
                    is_premature=premature,
                    anchored_by=placement.anchored_by,
                    cycle_number=int(plant["cycle_number"]),
                    started_at=plant["started_at"],
                )
            ]
        return moves, left, without_phase

    def _plan_runs(
        self, db: StandardDatabase, species: list[dict[str, Any]], targets: dict[str, Target], today: date
    ) -> tuple[list[Move], list[str]]:
        """``(moves, keys of runs left alone)`` for every planting run whose phase is off its species' sequence."""
        by_species = {str(row["key"]): row for row in species}
        runs = self._rows(
            db,
            """
            FOR r IN planting_runs FILTER r.current_phase_key != null AND r.current_phase_key != ""
              LET species_key = FIRST(
                FOR e IN planting_run_entries FILTER e.run_key == r._key SORT TO_NUMBER(e._key), e._key LIMIT 1
                  RETURN e.species_key
              )
              FILTER species_key IN @species
              LET entry = DOCUMENT("phase_sequence_entries", r.current_phase_key)
              LET growth = entry == null ? DOCUMENT("growth_phases", r.current_phase_key) : null
              LET definition = entry == null ? null : DOCUMENT("phase_definitions", entry.phase_definition_key)
              LET history = (
                FOR e IN phase_history_edge FILTER e._from == CONCAT("plant_instances/", r._key)
                  LET h = DOCUMENT(e._to) FILTER h != null SORT h.entered_at RETURN h
              )
              SORT r._key
              RETURN {
                key: r._key, species_key: species_key, current: r.current_phase_key,
                planted_on: r.started_at || r.current_phase_started_at, started_at: r.current_phase_started_at,
                ended: r.status IN ["completed", "cancelled"],
                stands_on: entry == null ? growth.name : definition.name,
                cycle_number: MAX(history[*].cycle_number) || 1,
                open_entries: (FOR h IN history FILTER h.exited_at == null RETURN {phase_name: h.phase_name})
              }
            """,
            {"species": sorted(by_species)},
        )
        moves: list[Move] = []
        left: list[str] = []
        for run in runs:
            target = targets[self.SPECIES[by_species[str(run["species_key"])]["name"]][0]]
            if run["current"] in target.entry_keys:
                continue
            placement = None if run["stands_on"] == self.BOLTING else self._place(run, target, today)
            if placement is None or not placement.entry_key:
                left += [str(run["key"])]
                continue
            moves += [
                Move(
                    key=str(run["key"]),
                    from_key=str(run["current"]),
                    entry_key=placement.entry_key,
                    phase_name=placement.phase_name,
                    ended=bool(run["ended"]),
                    is_premature=False,
                    anchored_by=placement.anchored_by,
                    cycle_number=int(run["cycle_number"]),
                    started_at=run["started_at"],
                    is_run=True,
                )
            ]
        return moves, left

    def _place(self, plant: dict[str, Any], target: Target, today: date) -> Placement | None:
        """The rule of v0040 with the name anchors of planning rule 9 (issue #3152, 2026-12-27)."""
        name = plant["stands_on"]
        planted_on = self._as_datetime(plant["planted_on"])
        if plant["ended"]:
            # By name only: an early loss would otherwise be placed by days into a phase it never reached.
            planted_on = None
        elif plant["open_entries"]:
            name = plant["open_entries"][-1]["phase_name"] or name
        return place_plant_in_sequence(
            current_phase_name=name,
            planted_on=planted_on.date() if planted_on else None,
            today=today,
            candidates=target.candidates,
        )

    def _move(self, db: StandardDatabase, move: Move, now: datetime) -> bool:
        """Move one plant or run in one transaction; ``False`` when it changed its phase or ended since the plan."""
        at = now.isoformat()
        changes: dict[str, Any] = {"current_phase_key": move.entry_key}
        if not move.ended:
            changes["current_phase_started_at"] = at
        collection = "planting_runs" if move.is_run else "plant_instances"
        ended = 'd.status IN ["completed", "cancelled"]' if move.is_run else "d.removed_on != null"
        transaction = db.begin_transaction(write=[collection, "phase_histories", "phase_history_edge"])
        try:
            moved = self._rows(
                transaction,
                f"""
                FOR d IN @@collection
                  FILTER d._key == @key AND d.current_phase_key == @from AND ({ended}) == @ended
                  UPDATE d WITH @changes IN @@collection RETURN {{key: d._key}}
                """,
                {
                    "@collection": collection,
                    "key": move.key,
                    "from": move.from_key,
                    "ended": move.ended,
                    "changes": changes,
                },
            )
            if moved and not move.ended:
                self._write_history(transaction, move, now)
            transaction.commit_transaction()
        except Exception:
            transaction.abort_transaction()
            raise
        return bool(moved)

    def _write_history(self, transaction: TransactionDatabase, move: Move, now: datetime) -> None:
        """Close the open entries as a transition does and open the new one at the same instant."""
        at = now.isoformat()
        open_entries = self._rows(
            transaction,
            """
            FOR e IN phase_history_edge FILTER e._from == CONCAT("plant_instances/", @key)
              LET h = DOCUMENT(e._to) FILTER h != null AND h.exited_at == null
              SORT h.entered_at RETURN {key: h._key, entered_at: h.entered_at}
            """,
            {"key": move.key},
        )
        if move.is_run and not open_entries:
            return  # a run taken over from existing plants has no history of its own; none is invented for it
        for entry in open_entries:
            started = self._as_datetime(move.started_at) or self._as_datetime(entry["entered_at"])
            closing = {
                "exited_at": at,
                "actual_duration_days": (now - started).days if started else None,
                "transition_reason": self.REASON,
            }
            self._rows(
                transaction,
                "UPDATE @key WITH @closing IN phase_histories",
                {"key": entry["key"], "closing": closing},
            )
        self._rows(
            transaction,
            """
            INSERT @doc INTO phase_histories
            LET created = NEW
            INSERT {_from: CONCAT("plant_instances/", @plant), _to: created._id, created_at: @at}
              INTO phase_history_edge
            """,
            {
                "plant": move.key,
                "at": at,
                "doc": {
                    "plant_instance_key": move.key,
                    "phase_key": move.entry_key,
                    "phase_name": move.phase_name,
                    "entered_at": at,
                    "exited_at": None,
                    "actual_duration_days": None,
                    "cycle_number": move.cycle_number,
                    "transition_reason": self.REASON,
                    "is_premature": move.is_premature,
                    "performance_score": None,
                    "created_at": at,
                    "updated_at": at,
                },
            },
        )

    def _drop_rules(self, db: StandardDatabase, legacy: set[str], *, dry_run: bool) -> int:
        """Remove every transition rule into the legacy phase with its edges; the phase document stays."""
        found = self._rows(
            db,
            "FOR r IN phase_transition_rules FILTER r.to_phase_key IN @keys RETURN {key: r._key}",
            {"keys": sorted(legacy)},
        )
        rules = [str(rule["key"]) for rule in found]
        if rules and not dry_run:
            ids = [f"phase_transition_rules/{key}" for key in rules]
            self._rows(db, "FOR e IN governed_by FILTER e._to IN @ids REMOVE e IN governed_by", {"ids": ids})
            self._rows(
                db, "FOR e IN next_phase FILTER e.transition_rule_key IN @keys REMOVE e IN next_phase", {"keys": rules}
            )
            self._rows(
                db,
                "FOR r IN phase_transition_rules FILTER r._key IN @keys REMOVE r IN phase_transition_rules",
                {"keys": rules},
            )
        return len(rules)

    # -- entry point ------------------------------------------------------------------

    def up(self, db: StandardDatabase, *, dry_run: bool = False) -> MigrationReport:
        species, manual = self._species(db)
        created: Counter[str] = Counter()
        now = datetime.now(UTC)
        targets = self._ensure_templates(
            db, {self.SPECIES[row["name"]][0] for row in species}, created, dry_run=dry_run
        )
        legacy = self._legacy_bolting(db, species) if species else set()
        moves, left, without_phase = (
            self._plan_moves(db, species, targets, legacy, now.date()) if species else ([], [], 0)
        )
        run_moves, runs_left = self._plan_runs(db, species, targets, now.date()) if species else ([], [])

        rebound, configs_aligned = self._bind(db, species, targets, dry_run=dry_run)
        declared = self._declare(db, species, dry_run=dry_run)
        # The vegetables first, then spinach's legacy phase.
        ordered = sorted(moves, key=lambda move: move.is_premature)
        done = ordered if dry_run else [move for move in ordered if self._move(db, move, now)]
        runs_done = run_moves if dry_run else [move for move in run_moves if self._move(db, move, now)]
        rules = self._drop_rules(db, legacy, dry_run=dry_run) if legacy else 0

        changed = sum(created.values()) + len(rebound) + configs_aligned + declared + len(done) + len(runs_done) + rules
        details: dict[str, Any] = {
            "created": dict(created),
            "species_rebound": len(rebound),
            "rebound": rebound,
            "lifecycle_configs_aligned": configs_aligned,
            "species_kept_manual": manual,
            "species_declared": declared,
            "plants_moved": sum(not move.ended for move in done),
            "ended_plants_rewritten": sum(move.ended for move in done),
            "moved_by": dict(Counter(move.anchored_by for move in done)),
            "plants_marked_premature": sum(move.is_premature and not move.ended for move in done),
            "plants_changed_since_scan": len(ordered) - len(done),
            "plants_without_phase": without_phase,
            "runs_moved": sum(not move.ended for move in runs_done),
            "ended_runs_rewritten": sum(move.ended for move in runs_done),
            "runs_changed_since_scan": len(run_moves) - len(runs_done),
            "runs_left": {"count": len(runs_left), "listed": runs_left[: self.LISTED]},
            "left": {
                "count": len(left),
                "ended": sum(bool(plant["ended"]) for plant in left),
                "listed": [str(plant["key"]) for plant in left[: self.LISTED]],
            },
            "legacy_rules_removed": rules,
        }
        logger.info("premature_bolting_migration", dry_run=dry_run, **details)
        return MigrationReport(
            version=self.version,
            name=self.name,
            scanned=len(species) + manual + len(moves) + len(left) + len(run_moves) + len(runs_left),
            changed=0 if dry_run else changed,
            dry_run=dry_run,
            details=details,
        )


migration = PrematureBoltingMigration()
