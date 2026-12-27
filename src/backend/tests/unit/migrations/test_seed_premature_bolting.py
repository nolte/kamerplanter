"""F-35 acceptance-3: exactly thirteen species declare from which phases premature bolting can start (REQ-003 E6)."""

from __future__ import annotations

import copy
from types import SimpleNamespace
from typing import Any

import jsonschema
import pytest

from app.domain.models.species import Species
from app.migrations import seed_premature_bolting
from app.migrations import seed_steckbrief_consistency as ssc
from app.migrations.yaml_loader import load_yaml
from tests.unit.migrations.test_steckbrief_seed_phase_sequence import (
    _SEED,
    ANNUALS,
    BIENNIALS,
    THIRTEEN,
    _seed_bindings,
    _sequences,
)

_DECLARED: dict[str, list[str]] = load_yaml("species.yaml")["premature_bolting_from_phases"]


def _linear(name: str) -> list[dict[str, Any]]:
    entries = _sequences()[_seed_bindings()[name]]["entries"]
    return sorted((e for e in entries if not e.get("is_off_path")), key=lambda e: e["sequence_order"])


def test_exactly_the_thirteen_species_declare() -> None:
    assert set(_DECLARED) == THIRTEEN
    assert len(THIRTEEN) == 13


@pytest.mark.parametrize("name", sorted(ANNUALS))
def test_an_annual_names_the_vegetative_and_every_harvest_phase(name: str) -> None:
    harvest = [e["phase_name"] for e in _linear(name) if e.get("allows_harvest")]
    assert harvest
    assert _DECLARED[name] == ["vegetative", *harvest]


@pytest.mark.parametrize("name", sorted(BIENNIALS))
def test_a_biennial_names_only_phases_before_the_rest(name: str) -> None:
    names = [e["phase_name"] for e in _linear(name)]
    assert _DECLARED[name]
    assert set(_DECLARED[name]) <= set(names[: names.index("dormancy")])


@pytest.mark.parametrize("name", sorted(THIRTEEN))
def test_the_bound_sequence_has_the_off_path_entry(name: str) -> None:
    off_path = [e["phase_name"] for e in _sequences()[_seed_bindings()[name]]["entries"] if e.get("is_off_path")]
    assert off_path == ["bolting"]
    assert Species(scientific_name=name, premature_bolting_from_phases=_DECLARED[name])


def test_steckbrief_and_seed_agree_and_every_section_names_triggers_and_evidence() -> None:
    drifts, stated = ssc.find_premature_bolting_drifts(ssc.repo_root())
    assert drifts == []
    assert set(stated) == THIRTEEN
    sections = 0
    for path in (ssc.repo_root() / "spec/knowledge/plants").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        if f"`{ssc.BOLTING_ANCHOR}`" not in text:
            continue
        section = text.split(" Vorzeitiges Schossen\n", 1)[1].split("\n## ", 1)[0]
        assert "| Auslöser | Belegklasse | Quellen |" in section, path.name
        assert "3/3" in section, path.name
        assert "https://" in section, path.name
        sections += 1
    assert sections == 13


# -- the seed schema refuses what the rules refuse ------------------------------


def _errors(block: dict[str, list[str]]) -> list[str]:
    schema = load_yaml("schemas/species.schema.yaml")
    part = {"$defs": schema["$defs"], **schema["properties"]["premature_bolting_from_phases"]}
    return [e.message for e in jsonschema.Draft202012Validator(part).iter_errors(block)]


def test_the_schema_accepts_the_seed() -> None:
    assert (_SEED / "schemas/species.schema.yaml").exists()
    assert _errors(_DECLARED) == []


@pytest.mark.parametrize(
    "change",
    [
        {"Lactuca sativa": ["vegetative"]},
        {"Lactuca sativa": ["vegetative", "flowering"]},
        {"Lactuca sativa": ["vegetative", "dormancy"]},
        {"Daucus carota": ["vegetative", "dormancy"]},
        {"Daucus carota": ["flowering"]},
        {"Daucus carota": []},
        {"Pastinaca sativa": ["vegetative"]},
        {"Allium cepa": None},
    ],
)
def test_the_schema_refuses_a_violating_entry(change: dict[str, list[str] | None]) -> None:
    block: dict[str, Any] = copy.deepcopy(_DECLARED) | change
    assert _errors({name: phases for name, phases in block.items() if phases is not None})


# -- the pass --------------------------------------------------------------------


class _SpeciesRepo:
    def __init__(self, species: Species) -> None:
        self.species = species
        self.updates: list[tuple[str, str, object]] = []

    def get_global_by_scientific_name(self, name: str) -> Species | None:
        return self.species if name == self.species.scientific_name and not self.species.tenant_key else None

    def update_field(self, key: str, field: str, value: object) -> None:
        self.updates.append((key, field, value))
        setattr(self.species, field, value)


class _SequenceRepo:
    def __init__(self, sequence: str) -> None:
        self._entries = _sequences()[sequence]["entries"]

    def get_sequence_by_species(self, species_key: str) -> SimpleNamespace:
        return SimpleNamespace(key="seq")

    def get_entries_for_sequence(self, key: str) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(phase_definition_key=e["phase_name"], is_off_path=e.get("is_off_path", False))
            for e in self._entries
        ]

    def get_definition_by_key(self, key: str) -> SimpleNamespace:
        return SimpleNamespace(name=key)


def _run(monkeypatch: pytest.MonkeyPatch, species: Species, sequence: str) -> _SpeciesRepo:
    repo = _SpeciesRepo(species)
    monkeypatch.setattr(seed_premature_bolting, "get_species_repo", lambda: repo)
    monkeypatch.setattr(seed_premature_bolting, "get_phase_sequence_repo", lambda: _SequenceRepo(sequence))
    seed_premature_bolting.run_seed_premature_bolting()
    seed_premature_bolting.run_seed_premature_bolting()
    return repo


def test_the_pass_writes_once(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _run(monkeypatch, Species(_key="sp", scientific_name="Lactuca sativa"), "annual_harvest")
    assert repo.updates == [("sp", "premature_bolting_from_phases", ["vegetative", "ripening"])]


def test_a_species_still_on_the_blanket_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    """``indoor_default`` has both phases but no bolting entry: declared there, they would lead nowhere."""
    assert _run(monkeypatch, Species(_key="sp", scientific_name="Lactuca sativa"), "indoor_default").updates == []


def test_a_tenants_own_species_is_not_touched(monkeypatch: pytest.MonkeyPatch) -> None:
    own = Species(_key="sp", scientific_name="Lactuca sativa", tenant_key="t1")
    assert _run(monkeypatch, own, "annual_harvest").updates == []
