"""In-memory doubles for the garden's own phase targets (REQ-003 §3a, #3460)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from app.common.types import PhaseKey
from app.domain.interfaces.garden_phase_target_repository import IGardenPhaseTargetRepository
from app.domain.models.garden_phase_targets import GardenPhaseTargets
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase import RequirementProfile


class FakeGardenPhaseTargetRepository(IGardenPhaseTargetRepository):
    def __init__(self) -> None:
        self.records: dict[tuple[str, str, str], GardenPhaseTargets] = {}
        self.writes = 0

    def get_for_phase(self, species_key: str, phase_name: str, *, tenant_key: str) -> GardenPhaseTargets | None:
        return self.records.get((tenant_key, species_key, phase_name))

    def get_readable_for_phase(
        self, species_key: str, phase_name: str, *, tenant_key: str
    ) -> tuple[GardenPhaseTargets | None, frozenset[str]]:
        return self.get_for_phase(species_key, phase_name, tenant_key=tenant_key), frozenset()

    def list_for_species(self, species_key: str, *, tenant_key: str) -> list[GardenPhaseTargets]:
        return [r for (t, s, _p), r in sorted(self.records.items()) if (t, s) == (tenant_key, species_key)]

    def change(
        self, species_key: str, phase_name: str, changes: dict[str, Any], *, tenant_key: str
    ) -> GardenPhaseTargets | None:
        self.writes += 1
        slot = (tenant_key, species_key, phase_name)
        before = self.records.get(slot) or GardenPhaseTargets(
            tenant_key=tenant_key, species_key=species_key, phase_name=phase_name
        )
        after = before.with_changes(changes)
        if after.is_empty:
            self.records.pop(slot, None)
            return None
        self.records[slot] = after
        return after

    def delete_for_species(self, species_key: str) -> int:
        gone = [slot for slot in self.records if slot[1] == species_key]
        for slot in gone:
            del self.records[slot]
        return len(gone)


class FakePhaseCatalogue:
    """The phase repository as the target service asks it: one profile per ``(species, phase name)``."""

    def __init__(self) -> None:
        self.profiles: dict[tuple[str, str], RequirementProfile] = {}
        #: Phases without a growth phase of their name, e.g. of a phase sequence.
        self.names: dict[str, set[str]] = {}
        #: Phases the species has twice: named, but none of them is found by its name.
        self.doubled: set[tuple[str, str]] = set()

    def add(self, species_key: str, phase_name: str, **values: Any) -> RequirementProfile:
        profile = RequirementProfile(phase_key=f"{species_key}|{phase_name}", **values)
        self.profiles[(species_key, phase_name)] = profile
        return profile

    def get_growth_phase_by_name(self, phase_name: str, *, species_key: str, tenant_key: str) -> GrowthPhase | None:
        if (species_key, phase_name) not in self.profiles or (species_key, phase_name) in self.doubled:
            return None
        return GrowthPhase(
            _key=f"{species_key}|{phase_name}",
            name=phase_name,
            lifecycle_key="lc",
            typical_duration_days=30,
            sequence_order=1,
        )

    def has_two_growth_phases_named(self, phase_name: str, *, species_key: str, tenant_key: str) -> bool:
        return (species_key, phase_name) in self.doubled

    def get_phase_names_of_species(self, species_key: str, *, tenant_key: str) -> frozenset[str]:
        return frozenset({p for s, p in self.profiles if s == species_key} | self.names.get(species_key, set()))

    def get_requirement_profile(self, phase_key: PhaseKey) -> RequirementProfile | None:
        species_key, _, phase_name = phase_key.partition("|")
        return self.profiles.get((species_key, phase_name))


class FakeSpeciesOwners:
    """``species key -> owning tenant`` (``""`` = global), as :func:`readable_species` asks for it."""

    def __init__(self, **owners: str) -> None:
        self.owners = owners
        self.read: list[str] = []

    def get_by_key(self, key: str) -> Any:
        self.read.append(key)
        return SimpleNamespace(key=key, tenant_key=self.owners[key]) if key in self.owners else None

    def is_granted_to(self, _species_key: str, _tenant_key: str) -> bool:
        return False
