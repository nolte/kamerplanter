"""Write the phase deviations of the catalogue species onto their sequence bindings (REQ-003, #3402).

The source is the ``phase_entry_overrides`` map in ``species.yaml``. The pass runs after the reconcile job bound every
species, on every start and under the migration lock like every seed, so it serves a fresh installation and one whose
bindings exist since v0116 alike; a versioned migration would write the same values a second time.

Written only where the values belong: on a catalogue species (a tenant's own species is never touched) that is still
bound to the sequence the values were researched for. A species an administrator bound to another sequence is skipped
with a warning, a binding marked ``manual`` is left alone by the repository. Overrides have no other writer, so
replacing them loses no one's edit.

Idempotent. No plant changes its phase here; its progress, next phase date and harvest readiness follow the new values
the next time they are read. A catalogue species dropped from the map loses its overrides and has the values of the
shared sequence again.

A species whose overrides no longer fit its sequence (a platform admin can edit an entry) is logged and left as it is;
the others are still written, and the job is reported as failed at the end (#3417).
"""

from __future__ import annotations

from typing import Any

import structlog

from app.common.dependencies import get_phase_sequence_repo, get_species_repo
from app.domain.engines.phase_entry_overrides import validate_entry_overrides
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.models.phase_sequence import PhaseDefinition, PhaseEntryOverride, PhaseSequenceEntry
from app.migrations.framework.report import SeedFilesAbortedError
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


def _defined_entries(
    repo: IPhaseSequenceRepository, sequence_key: str
) -> list[tuple[PhaseDefinition, PhaseSequenceEntry]]:
    defined = []
    for entry in repo.get_entries_for_sequence(sequence_key):
        definition = repo.get_definition_by_key(entry.phase_definition_key)
        if definition is not None:
            defined.append((definition, entry))
    return defined


def run_seed_phase_entry_overrides() -> dict[str, int]:
    """Write the overrides; returns how many bindings were ``updated``, ``unchanged``, ``skipped`` and ``cleared``.

    Raises:
        SeedFilesAbortedError: If the overrides of at least one species could not be written; names the species.
    """
    species_repo = get_species_repo()
    sequence_repo = get_phase_sequence_repo()
    counts = {"updated": 0, "unchanged": 0, "skipped": 0}
    stated = _load_overrides()
    skipped: list[str] = []
    failed: list[str] = []
    for scientific_name, (sequence_name, overrides) in stated.items():
        try:
            species = catalogue_species(species_repo, scientific_name)
            sequence = sequence_repo.get_sequence_by_species(species.key) if species and species.key else None
            if species is None or sequence is None or (sequence.shipped_as or sequence.name) != sequence_name:
                skipped.append(scientific_name)
                continue
            sequence_key = sequence.key or ""
            validate_entry_overrides(overrides, _defined_entries(sequence_repo, sequence_key))
            written = sequence_repo.set_entry_overrides(species.key or "", sequence_key, overrides)
            counts["updated" if written else "unchanged"] += 1
        except Exception:
            logger.exception("phase_entry_overrides_failed", species=scientific_name)
            failed.append(scientific_name)

    counts["skipped"] = len(skipped)
    counts["cleared"] = sequence_repo.clear_entry_overrides_except(stated)
    if skipped:
        logger.warning(
            "phase_entry_overrides_skipped",
            species=skipped,
            reason="no catalogue row, or the species is bound to another phase sequence",
        )
    logger.info("phase_entry_overrides_done", **counts, failed=len(failed))
    if failed:
        raise SeedFilesAbortedError([f"species.yaml ({name})" for name in failed])
    return counts


if __name__ == "__main__":
    run_seed_phase_entry_overrides()
