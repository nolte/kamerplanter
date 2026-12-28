"""Enforce Steckbrief <-> seed consistency for lifecycle-driving attributes.

Source-of-truth contract (Issue #680, master-data-capture-audit-2026-07 UR-2)
============================================================================

There is **no generator** that derives the seed YAMLs from the Steckbriefe.
The two sides are maintained by hand and had silently drifted (the audit found
14 ``growth_habit`` mismatches; the short-day ornamental cohort carried
``photoperiod_type`` only in the Steckbrief). This module makes the contract
explicit and machine-checked:

    **Seed-YAML = Source of Truth. Steckbrief (spec/knowledge/plants/*.md) =
    documentation that must follow the seed.**

The seed values drive the lifecycle resolver (REQ-003 §D14) and the migration
cohorts (v0027), so they are authoritative. When a Steckbrief disagrees, the
Steckbrief is the side that must be corrected -- never the seed -- unless the
disagreement is a *deliberate, documented* one (see ``ALLOWED_DISCREPANCIES``).

Five lifecycle-driving attributes are wired for comparison between the
KA-field-anchored tables in every ``spec/knowledge/plants/*.md`` and the seed
YAMLs:

    growth_habit         species.yaml:species[] / plant_info*.yaml:new_species[]
    photosynthesis_type  species.yaml:species[] / plant_info*.yaml:new_species[]
    photoperiod_type     plant_info*.yaml:lifecycle_configs[<name>]
    flowering_strategy   species.yaml:lifecycle_overrides[<name>] / lifecycle_configs
    growth_determinacy   species.yaml:lifecycle_overrides[<name>] / lifecycle_configs

Since #2857 the check also compares ``species.yaml:steckbrief_phase_photoperiods`` -- the light hours a Steckbrief
states for the default phases of a species -- with the ``requirement_profiles.photoperiod_hours`` row under the cited
``#### Phase:`` heading (:func:`find_phase_photoperiod_drifts`). There a missing Steckbrief row *is* a drift: the seed
may carry no light hours the Steckbrief does not state (E-10).

A comparison only fires when *both* sides carry a value. ``growth_determinacy``
is wired but currently **latent**: no Steckbrief yet exposes the
``lifecycle_configs.growth_determinacy`` anchor (0/210), so the seed side is
never compared for it today. The check activates automatically -- and would
catch a drift -- the moment a Steckbrief starts carrying that anchor; the anchor
is kept in place now so no wiring change is needed then (no over-claim of
current coverage).

Parsing is anchored on the backtick KA-field reference in the third table
column (e.g. ``| Photoperiode | day_neutral | ``lifecycle_configs.photoperiod_type`` |``)
so it ignores the stale ``§8.1`` CSV import blocks and reads HTML-comment
annotations (``<!-- Quelle: ... -->``, ``<!-- KORREKTUR: ... -->``) out of the
value. ``DATEN FEHLEN`` / ``—`` cells count as "no value" (not a drift).

Multiple Steckbriefe may map onto one seeded species (``spp.`` aggregates,
cultivar sheets -- the intended 210->207 delta, audit §6); a Steckbrief whose
scientific name has no seed counterpart is skipped, never a false positive.

The plant type of the crop coefficient: the Steckbrief leads (F-36)
-------------------------------------------------------------------
``species.kc_plant_type`` (REQ-037 §2.1) runs in the **opposite direction** to the five attributes above:

    **Steckbrief row "Pflanzentyp" = Source of Truth. The seed carries exactly that value.**

The type is decided botanically per species and is not derived from another field, so the document a person
reads and reviews holds it, and the seed follows. :func:`find_plant_type_drifts` therefore differs from
:func:`find_drifts` in four ways:

* **the row is mandatory** in every Steckbrief of the base set - a missing row is a drift;
* **empty is a value**: ``—`` means "no type fits", and the seed must then carry none (both sides are always
  compared, not only when both carry a value);
* **every occurrence** of a species in the seed files is compared, not the first one;
* **name pairs**: a Steckbrief pairs with the seed species of the same scientific name, plus the pairs listed
  in :data:`EXPLICIT_NAME_PAIRS` (Steckbrief and seed spell the name differently there). The pairs apply to
  the plant type only; the five lifecycle attributes keep pairing by name.

The row "Phasensequenz" (REQ-003, F-35 acceptance-10) leads the same way, with the same name pairs, but it is not
mandatory: :func:`find_phase_sequence_drifts` compares every Steckbrief that carries it, and a species listed under
``species.yaml:phase_sequence_bindings`` must have it. The row "Beginn aus Phasen" of the section "Vorzeitiges
Schossen" (REQ-003 E6, F-35 acceptance-3) and ``species.yaml:premature_bolting_from_phases`` run the same way
(:func:`find_premature_bolting_drifts`).

The base set is every Steckbrief with a seed species. Collective and cultivar documents without a seed species
of their name stay outside. Seed species without a Steckbrief are listed (``--verbose``), never a failure.

Usage
-----
As a standalone gate (exit code != 0 on any non-allowlisted drift)::

    python src/backend/app/migrations/seed_steckbrief_consistency.py
    python -m app.migrations.seed_steckbrief_consistency --verbose

The module has **no** intra-app imports (only stdlib + PyYAML) so it runs both
inside the backend test environment and in an isolated pre-commit venv.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

# Attribute -> the backtick-quoted KA-field reference that anchors its row in a
# Steckbrief table. Anchoring on the KA field (not a German label) is robust
# against label wording and skips the stale CSV import block entirely.
ATTR_ANCHORS: dict[str, str] = {
    "growth_habit": "species.growth_habit",
    "photoperiod_type": "lifecycle_configs.photoperiod_type",
    "photosynthesis_type": "species.photosynthesis_type",
    "flowering_strategy": "lifecycle_configs.flowering_strategy",
    "growth_determinacy": "lifecycle_configs.growth_determinacy",
}

_SCIENTIFIC_NAME_ANCHOR = "species.scientific_name"

#: KA-field anchor of the Steckbrief row "Pflanzentyp" (REQ-037 §2.1, F-36).
KC_PLANT_TYPE_ATTRIBUTE = "kc_plant_type"
KC_PLANT_TYPE_ANCHOR = "species.kc_plant_type"

#: The values the row may carry - the rows of the crop-coefficient table. A literal copy of ``KcPlantType``
#: because this module imports nothing from the app; ``tests/unit/migrations/test_steckbrief_seed_plant_type.py``
#: keeps the two equal.
KC_PLANT_TYPES: frozenset[str] = frozenset(
    {
        "vegetable_leafy",
        "vegetable_fruit",
        "vegetable_root",
        "herb",
        "cannabis",
        "berry",
        "shrub",
        "tree",
        "lawn",
        "green_manure",
        "cucurbits",
        "legumes",
        "strawberry",
    }
)

#: Steckbrief file -> scientific name of its seed species, where the two spell the name differently
#: (operator decision 2026-12-11, F-36 acceptance-4). A further name variant counts as a pair only once it is
#: listed here. Used for the plant type and the phase sequence, not for the five lifecycle attributes.
EXPLICIT_NAME_PAIRS: dict[str, str] = {
    "daucus_carota.md": "Daucus carota",
    "foeniculum_vulgare.md": "Foeniculum vulgare",
    "raphanus_sativus_var_sativus.md": "Raphanus sativus",
    "mentha_x_piperita.md": "Mentha piperita",
    "brassica_oleracea_var_capitata.md": "Brassica oleracea var. capitata",
    "phalaenopsis_spp.md": "Phalaenopsis hybrida",
}

#: KA-field anchor of the Steckbrief row "Phasensequenz" (REQ-003, F-35 acceptance-10).
PHASE_SEQUENCE_ATTRIBUTE = "phase_sequence"
PHASE_SEQUENCE_ANCHOR = "phase_sequences.name"

#: KA-field anchor of the row "Beginn aus Phasen" in the section "Vorzeitiges Schossen" (REQ-003 E6, F-35 acceptance-3).
BOLTING_ATTRIBUTE = "premature_bolting_from_phases"
BOLTING_ANCHOR = "species.premature_bolting_from_phases"

#: Attributes whose Steckbrief row leads and whose seed entry follows (against the module's default direction).
STECKBRIEF_LEADS: dict[str, str] = {
    KC_PLANT_TYPE_ATTRIBUTE: KC_PLANT_TYPE_ANCHOR,
    PHASE_SEQUENCE_ATTRIBUTE: PHASE_SEQUENCE_ANCHOR,
    BOLTING_ATTRIBUTE: BOLTING_ANCHOR,
}

#: How a drift shows a side that carries no plant type / a Steckbrief without the row.
NO_PLANT_TYPE = "(none)"
ROW_MISSING = "(row missing)"

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)

# Value cells that mean "no value recorded" -- these never count as a drift.
_MISSING_TOKENS = frozenset({"", "—", "-", "–", "n/a", "na", "df", "tbd", "?"})


@dataclass(frozen=True)
class AllowedDiscrepancy:
    """A deliberate, documented Steckbrief<->seed divergence that must not fail.

    Each entry pins the exact (name, attribute, both values) so the allowlist
    can never silently absorb a *different* future drift on the same attribute.
    """

    scientific_name: str
    attribute: str
    steckbrief_value: str
    seed_value: str
    reason: str
    source: str


# --------------------------------------------------------------------------- #
# Allowlist -- deliberate, documented divergences (do NOT break the build)
# --------------------------------------------------------------------------- #
#
# Every entry here is a case where the Steckbrief value is *documented biology*
# that intentionally differs from a *deliberate seed choice* (cohort binding /
# resolver routing). Aligning the doc to the seed would fight sourced botany, so
# the divergence is recorded transparently instead. Entries flagged
# "SEED-FIX PENDING" additionally propose a seed correction that is deferred
# because it needs botanical confirmation and/or would re-route the lifecycle
# resolver -- they are green here only so the gate is not blocked while the
# question is open (see the module report and Issue #680).
ALLOWED_DISCREPANCIES: tuple[AllowedDiscrepancy, ...] = (
    # -- photoperiod_type: short-day ornamental cohort (v0027 / PR #692) ------ #
    AllowedDiscrepancy(
        scientific_name="Stephanotis floribunda",
        attribute="photoperiod_type",
        steckbrief_value="day_neutral",
        seed_value="short_day",
        reason=(
            "Seed carries short_day to reproduce the v0027 photoperiodic_ornamental "
            "cohort binding; the Steckbrief documents day_neutral (bloom is driven by "
            "cool nights ~13-16 C, not day length). Deliberate cohort-vs-biology "
            "divergence -- do not fail. See PR #692 / Issue #676."
        ),
        source="NC State Extension Gardener Plant Toolbox; ourhouseplants; lifetips/Alibaba",
    ),
    AllowedDiscrepancy(
        scientific_name="Aphelandra squarrosa",
        attribute="photoperiod_type",
        steckbrief_value="day_neutral",
        seed_value="short_day",
        reason=(
            "Seed carries short_day for the v0027/PR #692 photoperiodic_ornamental "
            "cohort; the Steckbrief was corrected to day_neutral (bloom triggered by "
            "light intensity / ~3 months bright light, not day length). Same "
            "cohort-vs-documented-biology pattern as Stephanotis."
        ),
        source="aphelandra_squarrosa.md §1.1 Nachtrag (Steckbrief-Erweiterung 2026-06)",
    ),
    AllowedDiscrepancy(
        scientific_name="Jasminum polyanthum",
        attribute="photoperiod_type",
        steckbrief_value="day_neutral",
        seed_value="short_day",
        reason=(
            "Seed carries short_day for the v0027/PR #692 photoperiodic_ornamental "
            "cohort; the Steckbrief documents day_neutral (flower induction is "
            "temperature/cold driven, not photoperiodic). Cohort-vs-biology divergence."
        ),
        source="jasminum_polyanthum.md §1.1 (Steckbrief-Erweiterung 2026-06)",
    ),
    # -- photoperiod_type: CAM succulent routed by photosynthesis_type -------- #
    AllowedDiscrepancy(
        scientific_name="Crassula ovata",
        attribute="photoperiod_type",
        steckbrief_value="short_day",
        seed_value="day_neutral",
        reason=(
            "Crassula ovata is a CAM succulent routed via cam_succulent_rest by "
            "photosynthesis_type=cam, so the seed deliberately keeps photoperiod_type "
            "day_neutral (it is not part of the photoperiodic_ornamental cohort). The "
            "Steckbrief notes a short-day flowering *preference* in its requirement "
            "profiles; the lifecycle axis stays day_neutral by seed design."
        ),
        source="crassula_ovata.md §2.2; seed routing via photosynthesis_type=cam",
    ),
    # -- photoperiod_type: documented long-day nuance vs simplified seed ------ #
    AllowedDiscrepancy(
        scientific_name="Petunia x hybrida",
        attribute="photoperiod_type",
        steckbrief_value="long_day",
        seed_value="day_neutral",
        reason=(
            "The Steckbrief documents Petunia as a facultative long-day plant (flowers "
            "under all day lengths, accelerated by long days; effectively day-neutral "
            "under cool culture), while the seed carries the simplified day_neutral that "
            "fits the free-flowering cultivated F1 hybrid. Documented-biology-vs-seed "
            "nuance; both values are resolver-inert (neither triggers the short_day rule)."
        ),
        source="petunia_x_hybrida.md §1.1 (facultative long-day plant)",
    ),
    # -- photosynthesis_type: documented CAM vs seed c3 (SEED-FIX PENDING) ---- #
    AllowedDiscrepancy(
        scientific_name="Platycerium bifurcatum",
        attribute="photosynthesis_type",
        steckbrief_value="cam",
        seed_value="c3",
        reason=(
            "SEED-FIX PENDING: the Steckbrief documents facultative/weak CAM (and its "
            "note explicitly states the field is set to cam because the CAM component "
            "drives care behaviour), while the seed carries c3. A seed correction to cam "
            "would re-route the resolver; deferred for confirmation. Allowlisted, not "
            "endorsed."
        ),
        source="platycerium_bifurcatum.md §1.1 Hinweis; Rut et al. 2008; Wai et al. 2023",
    ),
)


# --------------------------------------------------------------------------- #
# Result types
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Drift:
    """A single attribute value that differs between Steckbrief and seed."""

    scientific_name: str
    attribute: str
    steckbrief_value: str
    seed_value: str
    steckbrief_file: str
    seed_source: str


@dataclass
class CheckResult:
    """Outcome of a full consistency check."""

    violations: list[Drift]
    allowlisted: list[Drift]
    unmatched_steckbriefe: list[str]
    obsolete_allowlist: list[AllowedDiscrepancy]
    #: Seed species no Steckbrief pairs with (plant-type pairing, F-36). Listed, never a failure.
    seed_without_steckbrief: list[str] = field(default_factory=list)
    #: ``(Steckbrief file, seed scientific name)`` of every pair of the plant-type base set.
    plant_type_pairs: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations


# --------------------------------------------------------------------------- #
# Path resolution
# --------------------------------------------------------------------------- #


def repo_root(start: Path | None = None) -> Path:
    """Walk up from ``start`` (default: this file) to the repository root.

    The root is the first ancestor that contains both the Steckbrief corpus and
    the seed data, so the tool works from a checkout regardless of cwd.
    """

    here = (start or Path(__file__)).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "spec" / "knowledge" / "plants").is_dir() and (
            candidate / "src" / "backend" / "app" / "migrations" / "seed_data"
        ).is_dir():
            return candidate
    raise RuntimeError("could not locate repository root (spec/ + seed_data/ not found)")


def _plants_dir(root: Path) -> Path:
    return root / "spec" / "knowledge" / "plants"


def _seed_dir(root: Path) -> Path:
    return root / "src" / "backend" / "app" / "migrations" / "seed_data"


# --------------------------------------------------------------------------- #
# Steckbrief parsing
# --------------------------------------------------------------------------- #


def _normalize_name(name: str) -> str:
    """Normalize a scientific name for cross-source matching."""

    return re.sub(r"\s+", " ", name.replace("×", "x")).strip()


def _clean_value(raw: str) -> str | None:
    """Extract the enum token from a Steckbrief value cell, or ``None``."""

    raw = _HTML_COMMENT.sub("", raw).strip()
    if not raw:
        return None
    if "daten" in raw.lower() and "fehlen" in raw.lower():
        return None
    # Drop any parenthetical / trailing prose after the enum token.
    head = re.split(r"[(,;/]", raw, maxsplit=1)[0].strip()
    tokens = head.split()
    if not tokens:
        return None
    token = tokens[0].strip("`*").lower()
    if token in _MISSING_TOKENS:
        return None
    return token


def _row_cells(line: str) -> list[str] | None:
    """Return the trimmed cells of a Markdown table row, or ``None``."""

    stripped = line.strip()
    if not stripped.startswith("|"):
        return None
    return [c.strip() for c in stripped.strip("|").split("|")]


def parse_steckbrief(path: Path) -> dict[str, str]:
    """Extract scientific name + the five lifecycle attributes from a Steckbrief.

    Values are read from the KA-field-anchored table rows only; the stale CSV
    import block (§8.1) is intentionally ignored.
    """

    text = path.read_text(encoding="utf-8")
    result: dict[str, str] = {}

    for line in text.splitlines():
        if f"`{_SCIENTIFIC_NAME_ANCHOR}`" not in line:
            continue
        cells = _row_cells(line)
        if cells and len(cells) >= 2:
            name = _HTML_COMMENT.sub("", cells[1]).strip()
            # Drop any synonym / parenthetical suffix, e.g.
            # "Salvia rosmarinus (Syn. Rosmarinus officinalis)" -> "Salvia rosmarinus",
            # so the name matches the plain seed key (analogous to _clean_value).
            name = re.split(r"\s*\(", name, maxsplit=1)[0].strip()
            if name:
                result["scientific_name"] = _normalize_name(name)
        break

    for attr, anchor in ATTR_ANCHORS.items():
        for line in text.splitlines():
            if f"`{anchor}`" not in line:
                continue
            cells = _row_cells(line)
            if cells and len(cells) >= 2:
                value = _clean_value(cells[1])
                if value is not None:
                    result[attr] = value
            break

    return result


# --------------------------------------------------------------------------- #
# Seed parsing
# --------------------------------------------------------------------------- #


def _load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _record(
    seed: dict[str, dict[str, tuple[str, str]]],
    name: str | None,
    attr: str,
    value: Any,
    source: str,
) -> None:
    if not name or value is None:
        return
    normalized = _normalize_name(str(name))
    seed.setdefault(normalized, {}).setdefault(attr, (str(value).strip().lower(), source))


def load_seed_attributes(seed_dir: Path) -> dict[str, dict[str, tuple[str, str]]]:
    """Build ``{scientific_name: {attribute: (value, source)}}`` from the seed YAMLs."""

    seed: dict[str, dict[str, tuple[str, str]]] = {}

    species_doc = _load_yaml(seed_dir / "species.yaml")
    for entry in species_doc.get("species", []) or []:
        if not isinstance(entry, dict):
            continue
        name = entry.get("scientific_name")
        _record(seed, name, "growth_habit", entry.get("growth_habit"), "species.yaml:species")
        _record(seed, name, "photosynthesis_type", entry.get("photosynthesis_type"), "species.yaml:species")
    override_src = "species.yaml:lifecycle_overrides"
    for name, override in (species_doc.get("lifecycle_overrides") or {}).items():
        if not isinstance(override, dict):
            continue
        _record(seed, name, "flowering_strategy", override.get("flowering_strategy"), override_src)
        _record(seed, name, "growth_determinacy", override.get("growth_determinacy"), override_src)

    for path in sorted(seed_dir.glob("plant_info*.yaml")):
        doc = _load_yaml(path)
        source = path.name
        for entry in doc.get("new_species", []) or []:
            if not isinstance(entry, dict):
                continue
            name = entry.get("scientific_name")
            _record(seed, name, "growth_habit", entry.get("growth_habit"), f"{source}:new_species")
            _record(seed, name, "photosynthesis_type", entry.get("photosynthesis_type"), f"{source}:new_species")
        lifecycle_configs = doc.get("lifecycle_configs") or {}
        if isinstance(lifecycle_configs, dict):
            config_src = f"{source}:lifecycle_configs"
            for name, config in lifecycle_configs.items():
                if not isinstance(config, dict):
                    continue
                _record(seed, name, "photoperiod_type", config.get("photoperiod_type"), config_src)
                _record(seed, name, "flowering_strategy", config.get("flowering_strategy"), config_src)
                _record(seed, name, "growth_determinacy", config.get("growth_determinacy"), config_src)

    return seed


# --------------------------------------------------------------------------- #
# Comparison
# --------------------------------------------------------------------------- #


def find_drifts(
    plants_dir: Path,
    seed: dict[str, dict[str, tuple[str, str]]],
) -> tuple[list[Drift], list[str]]:
    """Compare every Steckbrief against the seed map.

    Returns ``(drifts, unmatched_steckbriefe)``. A Steckbrief whose scientific
    name has no seed counterpart is reported as unmatched, never as a drift.
    """

    drifts: list[Drift] = []
    unmatched: list[str] = []

    for path in sorted(plants_dir.glob("*.md")):
        parsed = parse_steckbrief(path)
        name = parsed.get("scientific_name")
        if not name:
            continue
        seed_attrs = seed.get(name)
        if seed_attrs is None:
            unmatched.append(f"{path.name} ({name})")
            continue
        for attr in ATTR_ANCHORS:
            steckbrief_value = parsed.get(attr)
            seed_pair = seed_attrs.get(attr)
            if steckbrief_value is None or seed_pair is None:
                continue
            seed_value, seed_source = seed_pair
            if steckbrief_value != seed_value:
                drifts.append(
                    Drift(
                        scientific_name=name,
                        attribute=attr,
                        steckbrief_value=steckbrief_value,
                        seed_value=seed_value,
                        steckbrief_file=path.name,
                        seed_source=seed_source,
                    )
                )

    return drifts, unmatched


#: The KA anchor of a Steckbrief phase's light hours (``requirement_profiles.photoperiod_hours``).
_PHOTOPERIOD_ANCHOR = "requirement_profiles.photoperiod_hours"
_PHASE_HEADING = re.compile(r"^\s*#{4}\s+Phase:\s*(?P<name>.+?)\s*$")
_ANY_HEADING = re.compile(r"^\s*#")
_FIRST_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _stated_phase_hours(steckbrief: Path, heading: str) -> str | None:
    """The photoperiod-type figure of the light-hours row under ``#### Phase: <heading>``; ``None`` when absent.

    The first number of the value cell is the figure for the photoperiod type ("18/6 (Photoperiod); 18-20
    (Autoflower)" -> ``18``, "12/12" -> ``12``); the variants after it are not compared.
    """
    in_phase = False
    lines: list[str] = steckbrief.read_text(encoding="utf-8").splitlines()
    for line in lines:
        match = _PHASE_HEADING.match(line)
        if match is not None:
            in_phase = match.group("name") == heading
            continue
        if in_phase and _ANY_HEADING.match(line):
            in_phase = False
        if not in_phase:
            continue
        cells = _row_cells(line)
        if cells is None or len(cells) < 3 or f"`{_PHOTOPERIOD_ANCHOR}`" not in cells[2]:
            continue
        number = _FIRST_NUMBER.search(_HTML_COMMENT.sub("", cells[1]))
        if number is None:
            return None
        figure: str = number.group(0)
        return figure.replace(",", ".")
    return None


def find_phase_photoperiod_drifts(root: Path) -> list[Drift]:
    """``species.yaml`` ``steckbrief_phase_photoperiods`` against the Steckbrief rows it cites (#2857).

    Every listed phase must name a Steckbrief heading whose light-hours row states the same figure; a missing file,
    heading or row is a drift too, so the seed can never carry hours the Steckbrief does not state (E-10).
    """
    species_yaml = _seed_dir(root) / "species.yaml"
    block: dict[str, Any] = _load_yaml(species_yaml).get("steckbrief_phase_photoperiods") or {}
    drifts: list[Drift] = []
    for scientific_name, entry in block.items():
        steckbrief: Path = _plants_dir(root) / str(entry["steckbrief"])
        phases: dict[str, dict[str, Any]] = entry["phases"]
        for phase_name, row in phases.items():
            seed_value = f"{float(row['hours']):g}"
            stated = _stated_phase_hours(steckbrief, str(row["steckbrief_phase"])) if steckbrief.is_file() else None
            if stated is not None and f"{float(stated):g}" == seed_value:
                continue
            drifts += [
                Drift(
                    scientific_name=str(scientific_name),
                    attribute=f"photoperiod_hours[{phase_name}]",
                    steckbrief_value=f"{float(stated):g}" if stated is not None else "<no row>",
                    seed_value=seed_value,
                    steckbrief_file=steckbrief.name,
                    seed_source="species.yaml:steckbrief_phase_photoperiods",
                )
            ]
    return drifts


# --------------------------------------------------------------------------- #
# Plant type of the crop coefficient (F-36): the Steckbrief leads
# --------------------------------------------------------------------------- #


@dataclass
class PlantTypeCheck:
    """Outcome of the plant-type comparison."""

    drifts: list[Drift]
    #: ``(Steckbrief file, seed scientific name)`` - the base set.
    pairs: list[tuple[str, str]]
    seed_without_steckbrief: list[str]


def steckbrief_plant_type(path: Path) -> tuple[bool, str | None]:
    """``(row present, value)`` of the Steckbrief row anchored on ``species.kc_plant_type``.

    ``value`` is ``None`` for an empty cell (``—``): no type fits. A Steckbrief with several such rows
    (a collective document) answers its first.
    """
    for line in path.read_text(encoding="utf-8").splitlines():
        if f"`{KC_PLANT_TYPE_ANCHOR}`" not in line:
            continue
        cells = _row_cells(line)
        if cells and len(cells) >= 2:
            return True, _clean_value(cells[1])
    return False, None


def load_seed_plant_types(seed_dir: Path) -> dict[str, list[tuple[str, str | None, str]]]:
    """``{normalized name: [(scientific name as written, plant type or None, source), ...]}``.

    Every occurrence of a species is kept: a species seeded from two files must carry the type in both.
    """
    seed: dict[str, list[tuple[str, str | None, str]]] = {}
    sources = [(seed_dir / "species.yaml", "species")]
    sources += [(path, "new_species") for path in sorted(seed_dir.glob("plant_info*.yaml"))]
    sources.append((seed_dir / "adventskalender.yaml", "new_species"))
    for path, section in sources:
        if not path.exists():
            continue
        for entry in _load_yaml(path).get(section, []) or []:
            if not isinstance(entry, dict) or not entry.get("scientific_name"):
                continue
            name = str(entry["scientific_name"])
            value = entry.get(KC_PLANT_TYPE_ATTRIBUTE)
            seed.setdefault(_normalize_name(name), []).append(
                (name, None if value is None else str(value).strip().lower(), f"{path.name}:{section}")
            )
    return seed


def find_plant_type_drifts(root: Path) -> PlantTypeCheck:
    """Compare the Steckbrief row "Pflanzentyp" with every seed occurrence of the paired species."""
    seed = load_seed_plant_types(_seed_dir(root))
    drifts: list[Drift] = []
    pairs: list[tuple[str, str]] = []
    paired: set[str] = set()

    def drift(name: str, steckbrief_value: str, seed_value: str, file: str, source: str) -> None:
        drifts.append(
            Drift(
                scientific_name=name,
                attribute=KC_PLANT_TYPE_ATTRIBUTE,
                steckbrief_value=steckbrief_value,
                seed_value=seed_value,
                steckbrief_file=file,
                seed_source=source,
            )
        )

    for path in sorted(_plants_dir(root).glob("*.md")):
        explicit = EXPLICIT_NAME_PAIRS.get(path.name)
        key = _normalize_name(explicit) if explicit else parse_steckbrief(path).get("scientific_name")
        occurrences = seed.get(key) if key else None
        if not occurrences:
            if explicit:
                # A listed pair whose seed species is gone is a broken pair, not a document outside the set.
                drift(explicit, ROW_MISSING, "(no seed species of this name)", path.name, "seed files")
            continue
        assert key is not None
        paired.add(key)
        seed_name = occurrences[0][0]
        pairs.append((path.name, seed_name))
        present, value = steckbrief_plant_type(path)
        if not present:
            drift(seed_name, ROW_MISSING, occurrences[0][1] or NO_PLANT_TYPE, path.name, occurrences[0][2])
            continue
        if value is not None and value not in KC_PLANT_TYPES:
            drift(seed_name, value, "(not a row of the Kc table)", path.name, "KC_PLANT_TYPES")
            continue
        for _, seed_value, source in occurrences:
            if seed_value != value:
                drift(seed_name, value or NO_PLANT_TYPE, seed_value or NO_PLANT_TYPE, path.name, source)

    # A seed species no Steckbrief pairs with stays without a type: nothing decided it.
    for key, occurrences in seed.items():
        if key in paired:
            continue
        for name, seed_value, source in occurrences:
            if seed_value is not None:
                drift(name, "(no Steckbrief)", seed_value, "-", source)

    without = sorted(occurrences[0][0] for key, occurrences in seed.items() if key not in paired)
    return PlantTypeCheck(drifts=drifts, pairs=pairs, seed_without_steckbrief=without)


# --------------------------------------------------------------------------- #
# Phase sequence (F-35): the Steckbrief leads
# --------------------------------------------------------------------------- #


def steckbrief_list(path: Path, anchor: str) -> tuple[bool, list[str]]:
    """``(row present, values)`` of the first Steckbrief row anchored on ``anchor``.

    The values are the lower-case identifiers of the cell, without parenthetical prose.
    """
    for line in path.read_text(encoding="utf-8").splitlines():
        if f"`{anchor}`" not in line:
            continue
        cells = _row_cells(line)
        if cells and len(cells) >= 2:
            text = re.sub(r"\([^)]*\)", "", _HTML_COMMENT.sub("", cells[1]))
            return True, re.findall(r"[a-z][a-z0-9_]*", text)
    return False, []


@dataclass(frozen=True)
class SeedStatement:
    """What the seed states for one species: the name as written, the values, the source, and whether a row is due."""

    name: str
    values: list[str]
    source: str
    row_required: bool = True


def load_seed_phase_sequences(seed_dir: Path) -> dict[str, SeedStatement]:
    """``{normalized name: statement}`` - ``species.yaml:phase_sequence_bindings`` and ``lifecycles_outdoor.yaml``.

    The outdoor lifecycles predate the row, so a species stated only there needs none; a row it has is compared.
    """
    seed: dict[str, SeedStatement] = {}
    lifecycles: list[dict[str, Any]] = (
        _load_yaml_if_present(seed_dir / "lifecycles_outdoor.yaml").get("lifecycles") or []
    )
    for entry in lifecycles:
        if "phase_sequence" in entry:
            name = str(entry["scientific_name"])
            seed[_normalize_name(name)] = SeedStatement(
                name, [str(entry["phase_sequence"])], "lifecycles_outdoor.yaml:lifecycles", row_required=False
            )
    bindings = _load_yaml_if_present(seed_dir / "species.yaml").get("phase_sequence_bindings") or {}
    for name, sequence in bindings.items():
        seed[_normalize_name(str(name))] = SeedStatement(
            str(name), [str(sequence)], "species.yaml:phase_sequence_bindings"
        )
    return seed


def _load_yaml_if_present(path: Path) -> dict[str, Any]:
    return _load_yaml(path) if path.exists() else {}


def find_leading_row_drifts(
    root: Path, attribute: str, anchor: str, seed: dict[str, SeedStatement]
) -> tuple[list[Drift], dict[str, list[str]]]:
    """Compare a Steckbrief row that leads with the seed statements; also return ``{seed name: Steckbrief values}``."""
    drifts: list[Drift] = []
    stated: dict[str, list[str]] = {}
    paired: set[str] = set()
    for path in sorted(_plants_dir(root).glob("*.md")):
        present, values = steckbrief_list(path, anchor)
        if path.name in EXPLICIT_NAME_PAIRS:
            key: str | None = _normalize_name(EXPLICIT_NAME_PAIRS[path.name])
        else:
            key = parse_steckbrief(path).get("scientific_name")
        statement = seed.get(key) if key else None
        if key and statement:
            paired.add(key)
        if not present and (statement is None or not statement.row_required):
            continue
        name = statement.name if statement else (key or path.stem)
        if present:
            stated[name] = values
        if not present or statement is None or values != statement.values:
            drifts += [
                Drift(
                    scientific_name=name,
                    attribute=attribute,
                    steckbrief_value=(", ".join(values) or NO_PLANT_TYPE) if present else ROW_MISSING,
                    seed_value=", ".join(statement.values) if statement else NO_PLANT_TYPE,
                    steckbrief_file=path.name,
                    seed_source=statement.source if statement else "seed files",
                )
            ]
    drifts += [
        Drift(s.name, attribute, "(no Steckbrief)", ", ".join(s.values), "-", s.source)
        for key, s in seed.items()
        if s.row_required and key not in paired
    ]
    return drifts, stated


def find_phase_sequence_drifts(root: Path) -> tuple[list[Drift], dict[str, list[str]]]:
    """Compare the Steckbrief row "Phasensequenz" with the seed binding of the paired species."""
    seed = load_seed_phase_sequences(_seed_dir(root))
    return find_leading_row_drifts(root, PHASE_SEQUENCE_ATTRIBUTE, PHASE_SEQUENCE_ANCHOR, seed)


def find_premature_bolting_drifts(root: Path) -> tuple[list[Drift], dict[str, list[str]]]:
    """Compare the Steckbrief row "Beginn aus Phasen" with ``species.yaml:premature_bolting_from_phases``."""
    block = _load_yaml_if_present(_seed_dir(root) / "species.yaml").get(BOLTING_ATTRIBUTE) or {}
    seed = {
        _normalize_name(str(name)): SeedStatement(
            str(name), [str(p) for p in phases], f"species.yaml:{BOLTING_ATTRIBUTE}"
        )
        for name, phases in block.items()
    }
    return find_leading_row_drifts(root, BOLTING_ATTRIBUTE, BOLTING_ANCHOR, seed)


def _allowlist_index() -> dict[tuple[str, str], AllowedDiscrepancy]:
    return {(_normalize_name(a.scientific_name), a.attribute): a for a in ALLOWED_DISCREPANCIES}


def check(root: Path | None = None) -> CheckResult:
    """Run the full Steckbrief<->seed consistency check."""

    root = root or repo_root()
    seed = load_seed_attributes(_seed_dir(root))
    drifts, unmatched = find_drifts(_plants_dir(root), seed)
    drifts += find_phase_photoperiod_drifts(root)
    plant_types = find_plant_type_drifts(root)
    drifts += plant_types.drifts
    drifts += find_phase_sequence_drifts(root)[0]
    drifts += find_premature_bolting_drifts(root)[0]

    allow = _allowlist_index()
    matched_keys: set[tuple[str, str]] = set()
    violations: list[Drift] = []
    allowlisted: list[Drift] = []

    for drift in drifts:
        key = (_normalize_name(drift.scientific_name), drift.attribute)
        entry = allow.get(key)
        if (
            entry is not None
            and entry.steckbrief_value.lower() == drift.steckbrief_value
            and entry.seed_value.lower() == drift.seed_value
        ):
            allowlisted.append(drift)
            matched_keys.add(key)
        else:
            violations.append(drift)

    obsolete = [
        a for a in ALLOWED_DISCREPANCIES if (_normalize_name(a.scientific_name), a.attribute) not in matched_keys
    ]

    return CheckResult(
        violations=sorted(violations, key=lambda d: (d.attribute, d.scientific_name)),
        allowlisted=sorted(allowlisted, key=lambda d: (d.attribute, d.scientific_name)),
        unmatched_steckbriefe=unmatched,
        obsolete_allowlist=obsolete,
        seed_without_steckbrief=plant_types.seed_without_steckbrief,
        plant_type_pairs=plant_types.pairs,
    )


# --------------------------------------------------------------------------- #
# Reporting / CLI
# --------------------------------------------------------------------------- #


def format_report(result: CheckResult, *, verbose: bool = False) -> str:
    """Render a human-readable report of the check outcome."""

    lines: list[str] = []
    lines.append("Steckbrief <-> seed consistency (Issue #680)")
    lines.append("SSOT: seed YAML = source of truth, Steckbrief = documentation that follows it.")
    lines.append(f"Exception [{', '.join(STECKBRIEF_LEADS)}]: the Steckbrief row leads, the seed follows it.")
    lines.append("")

    if result.violations:
        lines.append(f"DRIFT -- {len(result.violations)} non-allowlisted mismatch(es):")
        for d in result.violations:
            lines.append(
                f"  [{d.attribute}] {d.scientific_name}: steckbrief={d.steckbrief_value!r} "
                f"!= seed={d.seed_value!r} (seed: {d.seed_source}, doc: {d.steckbrief_file})"
            )
        lines.append("")
        if any(d.attribute not in STECKBRIEF_LEADS for d in result.violations):
            lines.append("Fix: align the Steckbrief to the seed value, or add a documented")
            lines.append("ALLOWED_DISCREPANCIES entry in seed_steckbrief_consistency.py.")
        if any(d.attribute == KC_PLANT_TYPE_ATTRIBUTE for d in result.violations):
            lines.append(f"Fix [{KC_PLANT_TYPE_ATTRIBUTE}]: the Steckbrief leads - give it the row")
            lines.append(f"'| Pflanzentyp | <type or —> | `{KC_PLANT_TYPE_ANCHOR}` |' and set every seed entry of the")
            lines.append("species to exactly that value (no key when the row is empty).")
        drifted = {d.attribute for d in result.violations}
        for attribute in STECKBRIEF_LEADS:
            if attribute == KC_PLANT_TYPE_ATTRIBUTE or attribute not in drifted:
                continue
            anchor = STECKBRIEF_LEADS[attribute]
            lines.append(f"Fix [{attribute}]: the Steckbrief leads - correct its `{anchor}` row if")
            lines.append("it is wrong, then set the seed entry of the species to exactly that value.")
    else:
        lines.append("OK -- no non-allowlisted drift.")

    if result.allowlisted:
        lines.append("")
        lines.append(f"Allowlisted (deliberate, documented) -- {len(result.allowlisted)}:")
        for d in result.allowlisted:
            lines.append(
                f"  [{d.attribute}] {d.scientific_name}: steckbrief={d.steckbrief_value!r} vs seed={d.seed_value!r}"
            )

    if result.obsolete_allowlist:
        lines.append("")
        lines.append(f"WARNING -- {len(result.obsolete_allowlist)} allowlist entr(y/ies) no longer match a drift:")
        for a in result.obsolete_allowlist:
            lines.append(f"  [{a.attribute}] {a.scientific_name} (remove or update this entry)")

    if verbose and result.unmatched_steckbriefe:
        count = len(result.unmatched_steckbriefe)
        lines.append("")
        lines.append(f"Steckbriefe without a seed counterpart (expected -- spp./cultivar sheets) -- {count}:")
        for item in result.unmatched_steckbriefe:
            lines.append(f"  {item}")

    if verbose and result.seed_without_steckbrief:
        lines.append("")
        lines.append(
            f"Seed species without a Steckbrief (listed, not a failure) -- {len(result.seed_without_steckbrief)}:"
        )
        for item in result.seed_without_steckbrief:
            lines.append(f"  {item}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns non-zero on any non-allowlisted drift."""

    parser = argparse.ArgumentParser(description="Enforce Steckbrief<->seed consistency (Issue #680).")
    parser.add_argument("--verbose", "-v", action="store_true", help="also list Steckbriefe without a seed counterpart")
    args = parser.parse_args(argv)

    result = check()
    print(format_report(result, verbose=args.verbose))
    return 1 if result.violations else 0


if __name__ == "__main__":
    sys.exit(main())
