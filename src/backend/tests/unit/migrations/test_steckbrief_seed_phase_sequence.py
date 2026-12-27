"""F-35 acceptance-10: thirteen vegetables hang on a vegetable sequence, stated by their Steckbrief.

Steckbrief row "Phasensequenz" -> seed binding -> resolver (runtime binder, ``report_binding_divergence``) must be one
answer. The existing sequences keep every entry: the seeder deletes what the YAML drops, and plants, phase histories
and the tenant export point at those keys.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

import app.migrations
from app.domain.calculators.scientific_name import normalize_scientific_name
from app.domain.engines.phase_role_map import _CORE_TO_KC_STAGE, core_phase
from app.domain.engines.phase_sequence_resolver import (
    INDOOR_DEFAULT_SEQUENCE,
    VEGETABLE_SEQUENCES,
    resolve_phase_sequence_name,
)
from app.migrations import seed_steckbrief_consistency as ssc
from app.migrations.seed_data import _load_phase_sequence_bindings

_SEED = Path(app.migrations.__file__).parent / "seed_data"

ANNUALS = {
    "Spinacia oleracea",
    "Lactuca sativa",
    "Raphanus sativus",
    "Coriandrum sativum",
    "Eruca vesicaria",
    "Foeniculum vulgare",
}
BIENNIALS = {
    "Beta vulgaris subsp. vulgaris",
    "Apium graveolens",
    "Apium graveolens var. rapaceum",
    "Allium cepa",
    "Daucus carota",
    "Brassica oleracea var. gongylodes",
    "Brassica oleracea var. capitata",
}
THIRTEEN = ANNUALS | BIENNIALS

#: The linear path of the sequences that existed before F-35, as (phase, order).
_BEFORE_F35 = {
    "annual_harvest": ["germination", "seedling", "vegetative", "ripening", "senescence"],
    "biennial_vernalization": ["germination", "seedling", "vegetative", "dormancy", "flowering", "ripening"],
    "indoor_default": ["seedling", "vegetative", "flowering", "flushing", "ripening"],
}


def _sequences() -> dict[str, dict[str, Any]]:
    data = yaml.safe_load((_SEED / "phase_sequences.yaml").read_text(encoding="utf-8"))
    return {sequence["name"]: sequence for sequence in data["phase_sequences"]}


def _seed_bindings() -> dict[str, str]:
    return {s.name: s.values[0] for s in ssc.load_seed_phase_sequences(_SEED).values()}


def test_the_steckbrief_row_and_the_seed_binding_agree() -> None:
    drifts, stated = ssc.find_phase_sequence_drifts(ssc.repo_root())
    assert drifts == []
    assert set(stated) == THIRTEEN


@pytest.mark.parametrize("name", sorted(THIRTEEN))
def test_every_species_resolves_to_its_stated_vegetable_sequence(name: str) -> None:
    bound = _seed_bindings()[name]
    # Attributes that would send the species elsewhere: the name decides.
    resolved = resolve_phase_sequence_name(
        name,
        cycle_type="annual",
        flowering_strategy=None,
        photosynthesis_type="c3",
        photoperiod_type="long_day",
        growth_habit="bulb_geophyte" if name == "Allium cepa" else "herb",
    )
    assert resolved == bound != INDOOR_DEFAULT_SEQUENCE
    assert _sequences()[bound]["cycle_type"] == ("annual" if name in ANNUALS else "biennial")


def test_the_resolver_names_exactly_the_thirteen() -> None:
    assert set(VEGETABLE_SEQUENCES) == {normalize_scientific_name(name) for name in THIRTEEN}


def test_the_linker_reads_the_seed_block() -> None:
    bindings = _load_phase_sequence_bindings()
    assert len(bindings) == 11
    assert all(VEGETABLE_SEQUENCES[name] == sequence for name, sequence in bindings.items())


@pytest.mark.parametrize("name", sorted(BIENNIALS))
def test_a_biennial_sequence_separates_the_first_year_from_rest_and_bloom(name: str) -> None:
    order = {e["phase_name"]: e["sequence_order"] for e in _sequences()[_seed_bindings()[name]]["entries"]}
    assert order["vegetative"] < order["dormancy"] < order["flowering"] < order["ripening"]


def test_the_new_biennial_template_harvests_before_the_rest() -> None:
    entries = _sequences()["biennial_first_year_harvest"]["entries"]
    first_year = [e for e in entries if e["sequence_order"] < 3]
    assert [e["phase_name"] for e in first_year if e.get("allows_harvest")] == ["vegetative"]
    assert [e["phase_name"] for e in entries if e.get("is_terminal")][0] == "senescence"


@pytest.mark.parametrize("sequence", sorted(_sequences()))
def test_every_phase_resolves_to_a_crop_coefficient_stage(sequence: str) -> None:
    for entry in _sequences()[sequence]["entries"]:
        assert core_phase(entry["phase_name"]) in _CORE_TO_KC_STAGE, entry["phase_name"]


@pytest.mark.parametrize("sequence", sorted(_BEFORE_F35))
def test_no_entry_of_an_existing_sequence_is_removed(sequence: str) -> None:
    names = [e["phase_name"] for e in sorted(_sequences()[sequence]["entries"], key=lambda e: e["sequence_order"])]
    assert names[: len(_BEFORE_F35[sequence])] == _BEFORE_F35[sequence]


# -- each rule of the gate, broken once ------------------------------------


def _tree(tmp_path: Path, *, row: str | None, seed: str | None, outdoor: str | None = None) -> Path:
    plants = tmp_path / "spec/knowledge/plants"
    seeds = tmp_path / "src/backend/app/migrations/seed_data"
    plants.mkdir(parents=True)
    seeds.mkdir(parents=True)
    lines = ["| Name | Lactuca sativa | `species.scientific_name` |"]
    if row is not None:
        lines.append(f"| Phasensequenz | {row} | `phase_sequences.name` |")
    (plants / "lactuca_sativa.md").write_text("\n".join(lines), encoding="utf-8")
    block = f"phase_sequence_bindings:\n  Lactuca sativa: {seed}\n" if seed else "species: []\n"
    (seeds / "species.yaml").write_text(block, encoding="utf-8")
    if outdoor:
        (seeds / "lifecycles_outdoor.yaml").write_text(
            f"lifecycles:\n  - scientific_name: Lactuca sativa\n    phase_sequence: {outdoor}\n", encoding="utf-8"
        )
    return tmp_path


@pytest.mark.parametrize(
    ("row", "seed", "outdoor", "expected"),
    [
        ("annual_harvest (Blattnutzung)", "annual_harvest", None, []),
        ("annual_harvest", "indoor_default", None, [("annual_harvest", "indoor_default")]),
        (None, "annual_harvest", None, [(ssc.ROW_MISSING, "annual_harvest")]),
        ("annual_harvest", None, None, [("annual_harvest", ssc.NO_PLANT_TYPE)]),
        (None, None, "annual_harvest", []),
        ("annual_flower", None, "annual_harvest", [("annual_flower", "annual_harvest")]),
    ],
)
def test_the_gate_compares_row_and_seed(
    tmp_path: Path, row: str | None, seed: str | None, outdoor: str | None, expected: list[tuple[str, str]]
) -> None:
    drifts, _ = ssc.find_phase_sequence_drifts(_tree(tmp_path, row=row, seed=seed, outdoor=outdoor))
    assert [(d.steckbrief_value, d.seed_value) for d in drifts] == expected


def test_a_drift_fails_the_check_and_names_the_direction(tmp_path: Path) -> None:
    result = ssc.check(_tree(tmp_path, row="annual_harvest", seed="indoor_default"))
    assert not result.ok
    assert "Fix [phase_sequence]: the Steckbrief leads" in ssc.format_report(result)
