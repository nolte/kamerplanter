"""Which seed file owns a species' growth phases (#2002).

Three loaders write species-specific growth phases — ``seed_adventskalender``,
``seed_plant_info`` and ``seed_plant_info_extended`` — and each replaces the phases
it finds on a species' lifecycle when they are not its own. A file may carry a
species' ``lifecycle_configs`` entry without carrying its ``growth_phases``; the
loader then deleted the existing phases and wrote none. Where *another* file carries
the phases, that made two loaders trade them on every start: measured on a real
ArangoDB, ``adventskalender`` created the five phases of *Cichorium intybus* and
``plant_info_extended`` (which lists the species' lifecycle but no phases) deleted
them again, every boot.

The rule the three loaders share: a loader that carries no phases for a species
leaves the species' phases alone when some seed file carries them — that file owns
them. A species no seed file gives phases keeps the loaders' previous behaviour.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from functools import cache
from typing import Any

from app.domain.engines.catalogue_identity import SeedRows
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.models.lifecycle import GrowthPhase
from app.migrations.shipped_rows import mark_shipped
from app.migrations.yaml_loader import load_yaml

#: The single-file phase sources besides ``seed_plant_info_extended.YAML_FILES``.
_PHASE_FILES = ("adventskalender.yaml", "plant_info.yaml")


@cache
def species_with_seeded_phases() -> frozenset[str]:
    """Scientific names some seed file lists ``growth_phases`` for (read once per process)."""
    from app.migrations.seed_plant_info_extended import YAML_FILES

    names: set[str] = set()
    for filename in (*_PHASE_FILES, *YAML_FILES):
        try:
            data = load_yaml(filename) or {}
        except FileNotFoundError:
            continue  # the loaders skip a missing file the same way
        names.update(name for name, phases in (data.get("growth_phases") or {}).items() if phases)
    return frozenset(names)


def phases_owned_elsewhere(scientific_name: str, own_phase_data: Mapping[str, object]) -> bool:
    """Whether a loader whose file carries ``own_phase_data`` must leave the species' phases alone."""
    return scientific_name not in own_phase_data and scientific_name in species_with_seeded_phases()


def replaceable_phases(phases: Iterable[GrowthPhase]) -> bool:
    """Whether a loader may replace all ``phases`` of a species by the ones of its file.

    It replaces the generic phases ``seed_data`` gives every new species, and phases a seed file shipped. One phase
    that is neither is someone's own, and plants stand on it: then the species keeps its phases (F-55). Someone's own
    is a phase a person renamed, and one without the mark that does not say exactly what ``seed_data`` writes - its
    name alone proves nothing, a person's phase may be called "flowering" as well.
    """
    return all(_is_shipped(phase) for phase in phases)


def _is_shipped(phase: GrowthPhase) -> bool:
    if phase.shipped_as is not None:
        return phase.name == phase.shipped_as
    generic = _generic_phases().get(phase.name)
    stored = phase.model_dump(mode="json")
    return generic is not None and not phase.description and all(stored[k] == v for k, v in generic.items())


@cache
def _generic_phases() -> dict[str, dict[str, Any]]:
    """``name -> the fields seed_data writes`` of the phases every new species gets."""
    defaults: list[dict[str, Any]] = load_yaml("species.yaml")["default_phases"]
    return {phase["name"]: {k: phase[k] for k in phase if k in GrowthPhase.model_fields} for phase in defaults}


def mark_default_phases(repo: IPhaseRepository, species_keys: Iterable[str]) -> int:
    """Mark the phases an earlier version of ``seed_data`` gave the species; return how many.

    ``seed_data`` leaves the phases of a species it finds alone, so on an installation from before the mark they would
    stay without it and a later release could not tell them from a person's own. Only a phase that still says exactly
    what the seed file says is marked.
    """
    changed = 0
    for species_key in species_keys:
        lifecycle = repo.get_lifecycle_by_species(species_key)
        if lifecycle is None or not lifecycle.key:
            continue
        stored = SeedRows(repo.get_phases_by_lifecycle(lifecycle.key))
        for name in _generic_phases():
            phase = stored.shipped(name)
            if phase is not None and phase.shipped_as is None and _is_shipped(phase):
                mark_shipped(phase, name, repo.update_phase)
                changed += 1
    return changed


def only_patches_phases(phase_entries: Sequence[Mapping[str, Any]]) -> bool:
    """Whether a file only patches phases another seed file creates (``patches_existing_phase``, #3417).

    Such an entry leaves out what its Steckbrief does not state, so it cannot create a phase. Without this a loader
    would delete the phases it finds and then abort the file on the first missing key. The schema refuses a species
    that marks only some of its phases, so one marked entry speaks for all.
    """
    return any(entry["phase"].get("patches_existing_phase") for entry in phase_entries)
