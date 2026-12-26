"""F-36 acceptance-3/-4: the Steckbrief row "Pflanzentyp" leads, every seed entry of the species follows it.

Runs the production check (``seed_steckbrief_consistency.find_plant_type_drifts``) over the real Steckbriefe and
seed files, and over small trees that each break one rule.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.common.enums import KcPlantType
from app.domain.calculators.crop_coefficient import KC_DEFAULTS
from app.migrations import seed_steckbrief_consistency as ssc

_OUTSIDE = (
    "drachenpalmen.md",
    "dahlia_embassy.md",
    "dahlia_hapet_daydream.md",
    "dahlia_pinnata_great_silence.md",
    "dahlia_x_hybrida_lavender_perfection.md",
)


@pytest.fixture(scope="module")
def real() -> ssc.PlantTypeCheck:
    return ssc.find_plant_type_drifts(ssc.repo_root())


def test_the_literal_value_set_is_the_enum_and_every_value_has_a_table_row() -> None:
    assert {member.value for member in KcPlantType} == ssc.KC_PLANT_TYPES
    assert set(KC_DEFAULTS) == set(KcPlantType)


def test_steckbriefe_and_seed_agree_on_the_plant_type(real: ssc.PlantTypeCheck) -> None:
    assert real.drifts == []


def test_the_base_set_is_every_named_pair_plus_the_six_explicit_ones(real: ssc.PlantTypeCheck) -> None:
    pairs = dict(real.pairs)
    assert len(real.pairs) == len(pairs) == 205
    for file, seed_name in ssc.EXPLICIT_NAME_PAIRS.items():
        assert pairs[file] == seed_name
    assert len(ssc.EXPLICIT_NAME_PAIRS) == 6
    assert pairs["dahlia_x_hybrida_armateras.md"] == "Dahlia pinnata"
    for file in _OUTSIDE:
        assert file not in pairs
        assert (ssc.repo_root() / "spec/knowledge/plants" / file).exists()


def test_every_base_set_steckbrief_carries_the_row_with_a_table_value_or_empty(real: ssc.PlantTypeCheck) -> None:
    plants = ssc.repo_root() / "spec/knowledge/plants"
    typed = 0
    for file, _ in real.pairs:
        present, value = ssc.steckbrief_plant_type(plants / file)
        assert present, file
        assert value is None or value in ssc.KC_PLANT_TYPES, (file, value)
        typed += value is not None
    assert typed == 81


def test_seed_species_without_a_steckbrief_are_listed_and_do_not_fail(real: ssc.PlantTypeCheck) -> None:
    print("seed species without a Steckbrief:", ", ".join(real.seed_without_steckbrief))
    assert real.seed_without_steckbrief == ["Dahlia x cultorum", "Dracaena fragrans"]
    assert "Seed species without a Steckbrief" in ssc.format_report(ssc.check(), verbose=True)


# ── each rule, broken once ───────────────────────────────────────────


def _tree(tmp_path: Path, *, row: str | None, seed_type: str | None, second: str | None = "same") -> Path:
    plants = tmp_path / "spec/knowledge/plants"
    seeds = tmp_path / "src/backend/app/migrations/seed_data"
    plants.mkdir(parents=True)
    seeds.mkdir(parents=True)
    lines = ["| Feld | Wert | KA-Feld |", "|---|---|---|", "| Name | Ribes rubrum | `species.scientific_name` |"]
    if row is not None:
        lines.append(f"| Pflanzentyp | {row} | `species.kc_plant_type` |")
    (plants / "ribes_rubrum.md").write_text("\n".join(lines), encoding="utf-8")

    def entry(value: str | None) -> str:
        return "  - scientific_name: Ribes rubrum\n" + (f"    kc_plant_type: {value}\n" if value else "")

    (seeds / "species.yaml").write_text("species:\n" + entry(seed_type), encoding="utf-8")
    if second is not None:
        (seeds / "adventskalender.yaml").write_text(
            "new_species:\n" + entry(seed_type if second == "same" else second or None), encoding="utf-8"
        )
    return tmp_path


def _values(root: Path) -> list[tuple[str, str]]:
    return [(d.steckbrief_value, d.seed_value) for d in ssc.find_plant_type_drifts(root).drifts]


def test_equal_values_and_both_empty_are_no_drift(tmp_path: Path) -> None:
    assert _values(_tree(tmp_path / "a", row="`berry`", seed_type="berry")) == []
    assert _values(_tree(tmp_path / "b", row="—", seed_type=None)) == []


def test_a_missing_row_is_a_drift(tmp_path: Path) -> None:
    assert _values(_tree(tmp_path, row=None, seed_type=None)) == [(ssc.ROW_MISSING, ssc.NO_PLANT_TYPE)] * 1


def test_a_value_outside_the_table_is_a_drift(tmp_path: Path) -> None:
    assert _values(_tree(tmp_path, row="`vine`", seed_type="vine"))[0][0] == "vine"


def test_a_seed_that_differs_is_a_drift_in_either_direction(tmp_path: Path) -> None:
    assert _values(_tree(tmp_path / "a", row="`berry`", seed_type="shrub")) == [("berry", "shrub")] * 2
    assert _values(_tree(tmp_path / "b", row="—", seed_type="berry")) == [(ssc.NO_PLANT_TYPE, "berry")] * 2
    assert _values(_tree(tmp_path / "c", row="`berry`", seed_type=None)) == [("berry", ssc.NO_PLANT_TYPE)] * 2


def test_every_seed_occurrence_is_compared_not_the_first(tmp_path: Path) -> None:
    assert _values(_tree(tmp_path, row="`berry`", seed_type="berry", second="")) == [("berry", ssc.NO_PLANT_TYPE)]


def test_a_seed_species_without_a_steckbrief_may_not_carry_a_type(tmp_path: Path) -> None:
    root = _tree(tmp_path, row="`berry`", seed_type="berry")
    seed = root / "src/backend/app/migrations/seed_data/plant_info.yaml"
    seed.write_text("new_species:\n  - scientific_name: Imaginaria nullius\n    kc_plant_type: herb\n")
    result = ssc.find_plant_type_drifts(root)
    assert [(d.scientific_name, d.seed_value) for d in result.drifts] == [("Imaginaria nullius", "herb")]
    assert result.seed_without_steckbrief == ["Imaginaria nullius"]


def test_an_explicit_pair_reaches_a_seed_species_of_another_name(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    root = _tree(tmp_path, row="`berry`", seed_type="shrub", second=None)
    seed = root / "src/backend/app/migrations/seed_data/species.yaml"
    seed.write_text(seed.read_text().replace("Ribes rubrum", "Ribes sativum"))
    assert ssc.find_plant_type_drifts(root).pairs == []  # no pair by name: outside the set
    monkeypatch.setitem(ssc.EXPLICIT_NAME_PAIRS, "ribes_rubrum.md", "Ribes sativum")
    result = ssc.find_plant_type_drifts(root)
    assert result.pairs == [("ribes_rubrum.md", "Ribes sativum")]
    assert [(d.steckbrief_value, d.seed_value) for d in result.drifts] == [("berry", "shrub")]


def test_the_report_names_the_direction_for_the_plant_type(tmp_path: Path) -> None:
    result = ssc.check(_tree(tmp_path, row="`berry`", seed_type="shrub"))
    report = ssc.format_report(result)
    assert not result.ok
    assert "the Steckbrief leads" in report
    assert "align the Steckbrief to the seed value" not in report
