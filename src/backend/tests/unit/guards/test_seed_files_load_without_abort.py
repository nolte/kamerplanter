"""Every plant seed file loads to its end through the real loader (#3417).

``plant_info_supplement_1.yaml`` aborted with ``KeyError('vpd_target_kpa')`` at the second-last block of its first
run: the error was logged, the job reported ``seed_completed``, and the skipped phases of *Dahlia x cultorum* never
arrived on any later start. Nothing in CI read the files through the loaders, only through the JSON schema, which
accepted a profile the loader indexes a missing key of.

The walk runs the production entry points in registry order (``adventskalender`` -> ``plant_info`` ->
``plant_info_extended``) over an in-memory repository in which every species exists, so no block is skipped as "species
not found". Each file is walked twice: a first boot creates the phases, a second one patches them - two code paths.
"""

from __future__ import annotations

from copy import deepcopy
from functools import cache
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

import app.migrations
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import NutrientProfile, RequirementProfile
from app.domain.models.species import Cultivar, Species
from app.migrations import seed_adventskalender, seed_plant_info, seed_plant_info_extended
from app.migrations.yaml_loader import load_yaml

_SEED_DATA = Path(app.migrations.__file__).parent / "seed_data"


class _SpeciesRepo:
    """A catalogue in which every name exists: no block of a seed file is skipped for a missing species."""

    def __init__(self) -> None:
        self.cultivars: list[Cultivar] = []

    def get_global_by_scientific_name(self, name: str) -> Species:
        return Species(_key=name, scientific_name=name)

    get_by_scientific_name = get_global_by_scientific_name

    def update(self, key: str, species: Species) -> Species:
        return species

    def get_cultivars(self, species_key: str) -> list[Cultivar]:
        return [c for c in self.cultivars if c.species_key == species_key]

    def create_cultivar(self, cultivar: Cultivar) -> Cultivar:
        self.cultivars.append(cultivar)
        return cultivar

    def update_cultivar(self, key: str, cultivar: Cultivar) -> Cultivar:
        """Marks the row as shipped (F-55); the loaders hold the row itself."""
        return cultivar


class _LifecycleRepo:
    """Lifecycles, phases and profiles by key, as the loaders create and patch them."""

    def __init__(self) -> None:
        self._last_key = 0
        self.lifecycles: dict[str, LifecycleConfig] = {}
        self.phases: dict[str, GrowthPhase] = {}
        self.requirements: dict[str, RequirementProfile] = {}
        self.nutrients: dict[str, NutrientProfile] = {}

    def _with_key(self, model: Any) -> Any:
        self._last_key += 1
        return model.model_copy(update={"key": str(self._last_key)})

    def get_lifecycle_by_species(self, species_key: str) -> LifecycleConfig | None:
        return self.lifecycles.get(species_key)

    def create_lifecycle(self, config: LifecycleConfig) -> LifecycleConfig:
        self.lifecycles[config.species_key] = self._with_key(config)
        return self.lifecycles[config.species_key]

    def update_lifecycle(self, key: str, config: LifecycleConfig) -> LifecycleConfig:
        self.lifecycles[config.species_key] = config.model_copy(update={"key": key})
        return self.lifecycles[config.species_key]

    def get_phases_by_lifecycle(self, lifecycle_key: str) -> list[GrowthPhase]:
        rows = [p for p in self.phases.values() if p.lifecycle_key == lifecycle_key]
        return sorted(rows, key=lambda p: p.sequence_order)

    def create_phase(self, phase: GrowthPhase) -> GrowthPhase:
        created = self._with_key(phase)
        self.phases[created.key] = created
        return created

    def update_phase(self, key: str, phase: GrowthPhase) -> GrowthPhase:
        self.phases[key] = phase
        return phase

    def delete_phase(self, key: str) -> bool:
        self.requirements.pop(key, None)
        self.nutrients.pop(key, None)
        return self.phases.pop(key, None) is not None

    def get_requirement_profile(self, phase_key: str) -> RequirementProfile | None:
        return self.requirements.get(phase_key)

    def create_requirement_profile(self, profile: RequirementProfile) -> RequirementProfile:
        # The store drops a ``None`` on create, so it reads back as the model default.
        profile = RequirementProfile(**profile.model_dump(exclude_none=True))
        self.requirements[profile.phase_key] = self._with_key(profile)
        return self.requirements[profile.phase_key]

    def update_requirement_profile(self, key: str, profile: RequirementProfile) -> RequirementProfile:
        # Re-validated: the loaders patch by ``setattr``, which would let an unreadable value through.
        self.requirements[profile.phase_key] = RequirementProfile(**profile.model_dump())
        return self.requirements[profile.phase_key]

    def get_nutrient_profile(self, phase_key: str) -> NutrientProfile | None:
        return self.nutrients.get(phase_key)

    def create_nutrient_profile(self, profile: NutrientProfile) -> NutrientProfile:
        self.nutrients[profile.phase_key] = self._with_key(profile)
        return self.nutrients[profile.phase_key]

    def update_nutrient_profile(self, key: str, profile: NutrientProfile) -> NutrientProfile:
        self.nutrients[profile.phase_key] = NutrientProfile(**profile.model_dump())
        return self.nutrients[profile.phase_key]


def _ipm_repo() -> MagicMock:
    repo = MagicMock()
    for listing in ("get_all_pests", "get_all_diseases", "get_all_treatments"):
        getattr(repo, listing).return_value = ([], 0)
    return repo


_parse = cache(load_yaml)


def _parsed_once(filename: str) -> dict[str, Any]:
    """``load_yaml`` without parsing a file again on every boot - most of this module's runtime."""
    return deepcopy(_parse(filename))


def _bind(monkeypatch: pytest.MonkeyPatch, species: _SpeciesRepo, lifecycle: _LifecycleRepo) -> None:
    """Point the three loaders at one in-memory store."""
    ipm = _ipm_repo()
    for module in (seed_adventskalender, seed_plant_info, seed_plant_info_extended):
        monkeypatch.setattr(module, "load_yaml", _parsed_once)
        monkeypatch.setattr(module, "get_family_repo", MagicMock)
        monkeypatch.setattr(module, "get_species_repo", lambda: species)
        monkeypatch.setattr(module, "get_lifecycle_repo", lambda: lifecycle)
        monkeypatch.setattr(module, "get_graph_repo", MagicMock)
        monkeypatch.setattr(module, "get_ipm_repo", lambda: ipm)


@pytest.fixture(scope="module")
def first_boot() -> tuple[_SpeciesRepo, _LifecycleRepo]:
    """What the seeds before ``plant_info_extended`` wrote. Loaded once; every test works on its own copy."""
    stores = _SpeciesRepo(), _LifecycleRepo()
    with pytest.MonkeyPatch.context() as monkeypatch:
        _bind(monkeypatch, *stores)
        seed_adventskalender.run_seed_adventskalender()
        seed_plant_info.run_seed_plant_info()
    return stores


@pytest.fixture
def lifecycle_repo(monkeypatch: pytest.MonkeyPatch, first_boot: tuple[_SpeciesRepo, _LifecycleRepo]) -> _LifecycleRepo:
    species, lifecycle = deepcopy(first_boot)
    _bind(monkeypatch, species, lifecycle)
    return lifecycle


def test_every_plant_info_file_on_disk_is_loaded() -> None:
    """A file no loader lists would be neither seeded nor walked below."""
    on_disk = {path.name for path in _SEED_DATA.glob("plant_info*.yaml")}

    assert on_disk == {"plant_info.yaml", *seed_plant_info_extended.YAML_FILES}


@pytest.mark.parametrize("filename", seed_plant_info_extended.YAML_FILES)
def test_a_seed_file_loads_to_its_end_on_a_first_and_a_second_boot(
    lifecycle_repo: _LifecycleRepo, filename: str
) -> None:
    earlier = {p.lifecycle_key for p in lifecycle_repo.phases.values()}
    earlier = {name for name, lifecycle in lifecycle_repo.lifecycles.items() if lifecycle.key in earlier}

    for _boot in (1, 2):
        # The function behind the per-file isolation: an abort surfaces here as the loader's own error.
        seed_plant_info_extended._seed_yaml_file(filename)

    assert set(lifecycle_repo.phases) == set(lifecycle_repo.requirements) == set(lifecycle_repo.nutrients)
    listed = load_yaml(filename).get("growth_phases") or {}
    for name, entries in listed.items():
        if name in earlier:
            continue  # an earlier file created the phases, this one patches those of the same name
        lifecycle = lifecycle_repo.lifecycles[name]
        stored = {p.name: p for p in lifecycle_repo.get_phases_by_lifecycle(lifecycle.key or "")}
        assert set(stored) == {entry["name"] for entry in entries}, f"{filename}: {name}"


def test_the_single_file_loaders_load_to_their_end_on_a_second_boot(lifecycle_repo: _LifecycleRepo) -> None:
    """Their first boot is the fixture; an abort there errors every test of this module."""
    seed_adventskalender.run_seed_adventskalender()
    seed_plant_info.run_seed_plant_info()

    assert lifecycle_repo.phases
    assert set(lifecycle_repo.phases) == set(lifecycle_repo.requirements) == set(lifecycle_repo.nutrients)


# ── an installation whose first boot aborted ──────────────────────────────────

_FILE = "plant_info_supplement_1.yaml"
_DAHLIA = "Dahlia x cultorum"


def _dahlia_phases(repo: _LifecycleRepo) -> list[GrowthPhase]:
    return repo.get_phases_by_lifecycle(repo.lifecycles[_DAHLIA].key or "")


def test_a_boot_finishes_the_phases_an_aborted_boot_left_out(lifecycle_repo: _LifecycleRepo) -> None:
    """The state measured on a real installation: the first phase stands without profiles, the other four miss."""
    seed_plant_info_extended._seed_yaml_file(_FILE)
    complete = [p.name for p in _dahlia_phases(lifecycle_repo)]
    first, *rest = _dahlia_phases(lifecycle_repo)
    for phase in rest:
        lifecycle_repo.delete_phase(phase.key or "")
    del lifecycle_repo.requirements[first.key or ""]
    del lifecycle_repo.nutrients[first.key or ""]

    seed_plant_info_extended._seed_yaml_file(_FILE)

    healed = _dahlia_phases(lifecycle_repo)
    assert [p.name for p in healed] == complete == ["dormancy", "sprouting", "vegetative", "flowering", "senescence"]
    assert healed[0].key == first.key, "the phase plants may already stand in must keep its key"
    assert [lifecycle_repo.requirements[p.key or ""].vpd_target_kpa for p in healed] == [None, 0.8, 1.2, 1.2, None]
    assert all(p.key in lifecycle_repo.nutrients for p in healed)


def test_a_phase_someone_deleted_does_not_come_back(lifecycle_repo: _LifecycleRepo) -> None:
    seed_plant_info_extended._seed_yaml_file(_FILE)
    lifecycle_repo.delete_phase(_dahlia_phases(lifecycle_repo)[-1].key or "")

    seed_plant_info_extended._seed_yaml_file(_FILE)

    assert [p.name for p in _dahlia_phases(lifecycle_repo)] == ["dormancy", "sprouting", "vegetative", "flowering"]


def test_a_patch_entry_leaves_the_phases_alone_when_there_is_nothing_to_patch(lifecycle_repo: _LifecycleRepo) -> None:
    """Without the phases ``adventskalender`` creates, the carrot's partial entries aborted ``plant_info_outdoor_1``."""
    carrot = lifecycle_repo.lifecycles["Daucus carota"].key or ""
    for phase in lifecycle_repo.get_phases_by_lifecycle(carrot):
        lifecycle_repo.delete_phase(phase.key or "")
    generic = lifecycle_repo.create_phase(
        GrowthPhase(name="establishment", lifecycle_key=carrot, typical_duration_days=10, sequence_order=1)
    )

    seed_plant_info_extended._seed_yaml_file("plant_info_outdoor_1.yaml")

    assert lifecycle_repo.get_phases_by_lifecycle(carrot) == [generic]


def test_plant_info_does_not_create_phases_from_patch_entries(
    monkeypatch: pytest.MonkeyPatch, lifecycle_repo: _LifecycleRepo
) -> None:
    """``plant_info.yaml`` shares the schema, so its loader has to honour the marker too."""
    data = deepcopy(seed_plant_info._load_yaml())
    name, entries = next(iter(data["growth_phases"].items()))
    for entry in entries:
        entry["patches_existing_phase"] = True
        del entry["requirement_profile"]["vpd_target_kpa"]
    monkeypatch.setattr(seed_plant_info, "_load_yaml", lambda: data)
    lifecycle_key = lifecycle_repo.lifecycles[name].key or ""
    for phase in lifecycle_repo.get_phases_by_lifecycle(lifecycle_key):
        lifecycle_repo.delete_phase(phase.key or "")

    seed_plant_info.run_seed_plant_info()

    assert lifecycle_repo.get_phases_by_lifecycle(lifecycle_key) == []
