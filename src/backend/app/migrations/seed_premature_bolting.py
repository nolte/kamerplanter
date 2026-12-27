"""Apply the start phases of premature bolting to the species (REQ-003 E6, F-35 acceptance-3).

The source is the ``premature_bolting_from_phases`` map in ``species.yaml``, which follows the Steckbrief section
"Vorzeitiges Schossen". The pass runs last, after the reconcile job bound every species: a declaration names phases of
the species' own sequence, so it is written only where the bound sequence has them on its linear path and carries the
off-path ``bolting`` entry they lead to. An installation whose species still hangs on ``indoor_default`` is skipped with
a warning until the F-35 migration has rebound it; the next seed run then writes the declaration.

Idempotent, catalogue rows only (a tenant's own species is never touched). Nothing here triggers a phase change.
"""

from __future__ import annotations

from typing import Any

import structlog

from app.common.dependencies import get_phase_sequence_repo, get_species_repo
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.migrations.seed_catalogue_species import catalogue_species
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()

_BOLTING = "bolting"


def _load_declarations() -> dict[str, list[str]]:
    """Return ``{scientific name: start phases}`` from ``species.yaml``."""
    data: dict[str, Any] = load_yaml("species.yaml")
    declarations: dict[str, list[str]] = data.get("premature_bolting_from_phases") or {}
    return declarations


def _sequence_carries(repo: IPhaseSequenceRepository, species_key: str, phases: list[str]) -> bool:
    """Whether the bound sequence has ``phases`` on its linear path and ``bolting`` off it."""
    sequence = repo.get_sequence_by_species(species_key)
    if sequence is None:
        return False
    on_path: set[str] = set()
    off_path: set[str] = set()
    for entry in repo.get_entries_for_sequence(sequence.key or ""):
        definition = repo.get_definition_by_key(entry.phase_definition_key)
        if definition is not None:
            (off_path if entry.is_off_path else on_path).add(definition.name)
    return _BOLTING in off_path and on_path.issuperset(phases)


def run_seed_premature_bolting() -> None:
    """Write ``Species.premature_bolting_from_phases`` for the species the seed declares."""
    species_repo = get_species_repo()
    sequence_repo = get_phase_sequence_repo()
    updated = 0
    skipped: list[str] = []
    for scientific_name, phases in _load_declarations().items():
        species = catalogue_species(species_repo, scientific_name)
        if species is None or not _sequence_carries(sequence_repo, species.key or "", phases):
            skipped.append(scientific_name)
            continue
        if species.premature_bolting_from_phases != phases:
            species_repo.update_field(species.key or "", "premature_bolting_from_phases", phases)
            updated += 1

    if skipped:
        logger.warning(
            "premature_bolting_seed_skipped",
            species=skipped,
            reason="no catalogue row, or the bound phase sequence has no off-path bolting entry",
        )
    logger.info("premature_bolting_seed_done", updated=updated, skipped=len(skipped))


if __name__ == "__main__":
    run_seed_premature_bolting()
