"""#3456: a shipped toxicity value reaches the species of an existing installation, and keeps what is stored there.

The seeders run over the shipped file and one stored species. Both ways into a stored row are covered: an entry under
``new_species`` writes the whole species on every start, one under ``species_enrichment`` fills what is empty.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ToxicitySeverity
from app.domain.models.species import Species, Toxicity
from app.migrations import seed_plant_info, seed_plant_info_extended
from app.migrations.yaml_loader import load_yaml


class _SpeciesRepo:
    """The stored catalogue: one species, merged on write as the database does it (``None`` never replaces a value)."""

    def __init__(self, stored: Species) -> None:
        self.stored = stored
        self.writes = 0

    def get_global_by_scientific_name(self, name: str) -> Species | None:
        return self.stored.model_copy(deep=True) if name == self.stored.scientific_name else None

    def update(self, _key: str, species: Species) -> Species:
        old, new = self.stored.model_dump(by_alias=True), species.model_dump(by_alias=True, exclude_none=True)
        nested = {"toxicity": {**(old["toxicity"] or {}), **new["toxicity"]}} if "toxicity" in new else {}
        self.stored = Species.model_validate({**old, **new, "_key": self.stored.key, **nested})
        self.writes += 1
        return self.stored


def _only(filename: str, name: str) -> dict[str, Any]:
    """The shipped file, cut down to the toxicity-bearing entries of *name*."""
    data = load_yaml(filename)
    return {
        "new_species": [entry for entry in data.get("new_species") or [] if entry["scientific_name"] == name],
        "species_enrichment": {k: v for k, v in (data.get("species_enrichment") or {}).items() if k == name},
    }


def _start(
    monkeypatch: pytest.MonkeyPatch, module: Any, filename: str, stored: Species, **shipped: Any
) -> Toxicity | None:
    """One start of the backend over *stored*; returns the toxicity stored afterwards.

    *shipped* replaces the file's value.
    """
    repo, data = _SpeciesRepo(stored), _only(filename, stored.scientific_name)
    if shipped:
        data["new_species"] = [{**entry, "toxicity": shipped} for entry in data["new_species"]]
    monkeypatch.setattr(module, "get_species_repo", lambda: repo)
    others = MagicMock()
    others.get_by_name.return_value = None
    for read in ("get_all_pests", "get_all_diseases", "get_all_treatments"):
        getattr(others, read).return_value = ([], 0)
    for name in ("get_family_repo", "get_lifecycle_repo", "get_graph_repo", "get_ipm_repo"):
        monkeypatch.setattr(module, name, lambda: others)
    run: Callable[[], None]
    if module is seed_plant_info:
        monkeypatch.setattr(module, "_load_yaml", lambda: data)
        run = module.run_seed_plant_info
    else:
        monkeypatch.setattr(module, "load_yaml", lambda file: data if file == filename else {})
        run = lambda: module._seed_yaml_file(filename)  # noqa: E731
    run()
    assert repo.writes, f"{stored.scientific_name} was not written"
    return repo.stored.toxicity


_ALL = {"is_toxic_cats": True, "is_toxic_dogs": True, "is_toxic_children": True}

_STORED = [
    pytest.param(seed_plant_info_extended, "plant_info_indoor_2.yaml", "Hedera helix", "moderate", id="new_species"),
    pytest.param(seed_plant_info_extended, "plant_info_indoor_2.yaml", "Epipremnum aureum", "moderate", id="enriched"),
    pytest.param(seed_plant_info, "plant_info.yaml", "Monstera deliciosa", "mild", id="plant_info"),
]


@pytest.mark.parametrize(("module", "filename", "name", "severity"), _STORED)
def test_a_stored_species_without_data_gets_the_shipped_value(
    monkeypatch: pytest.MonkeyPatch, module: Any, filename: str, name: str, severity: str
) -> None:
    stored = Species(_key="sp_1", scientific_name=name)
    assert _start(monkeypatch, module, filename, stored) == Toxicity(**_ALL, severity=severity)


@pytest.mark.parametrize(("module", "filename", "name", "severity"), _STORED)
def test_what_an_operator_entered_stays(
    monkeypatch: pytest.MonkeyPatch, module: Any, filename: str, name: str, severity: str
) -> None:
    entered = Toxicity(is_toxic_dogs=False, toxic_parts=["berries"], severity="severe")
    stored = Species(_key="sp_1", scientific_name=name, toxicity=entered)
    assert _start(monkeypatch, module, filename, stored) == Toxicity(
        is_toxic_cats=True,
        is_toxic_dogs=False,
        is_toxic_children=True,
        toxic_parts=["berries"],
        severity=ToxicitySeverity.SEVERE,
    )


def test_a_shipped_value_never_replaces_a_stored_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither an all-clear over a warning nor a correction: that one needs a migration (see ``seed_enrichment``)."""
    known = Toxicity(is_toxic_cats=False, is_toxic_children=True, severity="mild")
    stored = Species(_key="sp_1", scientific_name="Fatsia japonica", toxicity=known)
    shipped = {"is_toxic_cats": True, "is_toxic_children": False, "severity": "severe"}
    assert _start(monkeypatch, seed_plant_info_extended, "plant_info_indoor_2.yaml", stored, **shipped) == known
