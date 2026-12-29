"""Write the phase deviations of the catalogue species onto their sequence bindings (REQ-003, #3402).

The source is the ``phase_entry_overrides`` map in ``species.yaml``. The pass runs after the reconcile job bound every
species, on every start and under the migration lock like every seed, so it serves a fresh installation and one whose
bindings exist since v0116 alike; a versioned migration would write the same values a second time.

Written only where the values belong: on a catalogue species (a tenant's own species is never touched) that is still
bound to the sequence the values were researched for. A species an administrator bound to another sequence is skipped
with a warning, a binding marked ``manual`` is left alone by the repository. Overrides have no other writer, so
replacing them loses no one's edit.

Idempotent. No plant changes its phase here; its progress, next phase date and harvest readiness follow the new values
the next time they are read. A species dropped from the map keeps what was written before - state the sequence's own
values for it instead of removing it.
"""

from __future__ import annotations

from typing import Any

import structlog

from app.common.dependencies import get_phase_sequence_repo, get_species_repo
from app.domain.engines.phase_entry_overrides import validate_entry_overrides
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.models.phase_sequence import PhaseEntryOverride, PhaseSequenceEntry
from app.migrations.seed_catalogue_species import catalogue_species
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()


def _load_overrides() -> dict[str, tuple[str, dict[str, PhaseEntryOverride]]]:
    """``{scientific name: (sequence name, {phase name: override})}`` from ``species.yaml``."""
    data: dict[str, Any] = load_yaml("species.yaml")
    return {
        name: (
            block["sequence"],
            {phase: PhaseEntryOverride(**values) for phase, values in block["entries"].items()},
        )
        for name, block in (data.get("phase_entry_overrides") or {}).items()
    }


def _named_entries(repo: IPhaseSequenceRepository, sequence_key: str) -> list[tuple[str, PhaseSequenceEntry]]:
    named = []
    for entry in repo.get_entries_for_sequence(sequence_key):
        definition = repo.get_definition_by_key(entry.phase_definition_key)
        if definition is not None:
            named.append((definition.name, entry))
    return named


def run_seed_phase_entry_overrides() -> dict[str, int]:
    """Write the overrides; returns how many bindings were ``updated``, ``unchanged`` and ``skipped``."""
    species_repo = get_species_repo()
    sequence_repo = get_phase_sequence_repo()
    counts = {"updated": 0, "unchanged": 0, "skipped": 0}
    skipped: list[str] = []
    for scientific_name, (sequence_name, overrides) in _load_overrides().items():
        species = catalogue_species(species_repo, scientific_name)
        sequence = sequence_repo.get_sequence_by_species(species.key) if species and species.key else None
        if species is None or sequence is None or sequence.name != sequence_name:
            skipped.append(scientific_name)
            continue
        sequence_key = sequence.key or ""
        validate_entry_overrides(overrides, _named_entries(sequence_repo, sequence_key))
        written = sequence_repo.set_entry_overrides(species.key or "", sequence_key, overrides)
        counts["updated" if written else "unchanged"] += 1

    counts["skipped"] = len(skipped)
    if skipped:
        logger.warning(
            "phase_entry_overrides_skipped",
            species=skipped,
            reason="no catalogue row, or the species is bound to another phase sequence",
        )
    logger.info("phase_entry_overrides_done", **counts)
    return counts


if __name__ == "__main__":
    run_seed_phase_entry_overrides()
