"""The effective sequence entry of a species: the template's entry with the deviations of the species' binding (#3402).

Several species share one phase sequence. Where one of them takes other times, its ``has_phase_sequence`` edge carries
``entry_overrides`` (REQ-003 "Artabweichungen an der Bindung"), read as :attr:`PhaseSequence.entry_overrides` of the
sequence :meth:`get_sequence_by_species` returns. This module is the one owner of how they are laid over the template:
whoever reads a duration or a harvest permission *of a species* goes through :func:`entries_of_species` (or, with a row
already joined in AQL, :func:`effective_entry_values`). ``get_entries_for_sequence`` stays the template itself: right
for editing a sequence and for its order and keys, which an override never changes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

from app.common.exceptions import ValidationError
from app.domain.models.phase_sequence import PhaseEntryOverride, PhaseSequence, PhaseSequenceEntry

if TYPE_CHECKING:
    from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository


def effective_entry_values(
    duration_days: int | None, allows_harvest: bool, override: PhaseEntryOverride | None
) -> tuple[int | None, bool]:
    """``(duration, harvest permission)`` of an entry under ``override``; a value it leaves open is the template's."""
    if override is None:
        return duration_days, allows_harvest
    return (
        duration_days if override.duration_days is None else override.duration_days,
        allows_harvest if override.allows_harvest is None else override.allows_harvest,
    )


def entries_of_species(repo: IPhaseSequenceRepository, sequence: PhaseSequence) -> list[PhaseSequenceEntry]:
    """The entries of ``sequence`` as they apply to the species it was resolved for, in the repository's order.

    ``sequence`` comes from ``get_sequence_by_species``. The stored entries are not changed; a species without
    overrides gets them as they are.
    """
    entries = repo.get_entries_for_sequence(sequence.key or "")
    if not sequence.entry_overrides:
        return entries
    effective = []
    for entry in entries:
        definition = repo.get_definition_by_key(entry.phase_definition_key)
        override = sequence.entry_overrides.get(definition.name) if definition else None
        days, harvest = effective_entry_values(entry.override_duration_days, entry.allows_harvest, override)
        effective.append(entry.model_copy(update={"override_duration_days": days, "allows_harvest": harvest}))
    return effective


def validate_entry_overrides(
    overrides: Mapping[str, PhaseEntryOverride], phases: Iterable[tuple[str, PhaseSequenceEntry]]
) -> None:
    """Refuse overrides that do not fit the sequence; ``phases`` are its entries with their phase names.

    An unknown phase name would be stored and never apply. An entry off the linear path permits no harvest (REQ-003
    E6), so no override may grant one there.
    """
    by_name = dict(phases)
    unknown = sorted(set(overrides) - set(by_name))
    if unknown:
        raise ValidationError(f"The phase sequence has no phase {', '.join(repr(name) for name in unknown)}.")
    for name, override in overrides.items():
        if override.allows_harvest and by_name[name].is_off_path:
            raise ValidationError(f"The phase '{name}' is outside the linear path and allows no harvest (REQ-003 E6).")
