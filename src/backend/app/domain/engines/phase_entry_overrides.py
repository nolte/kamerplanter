"""The effective sequence entry of a species: the template's entry with the deviations of the species' binding (#3402).

Several species share one phase sequence. Where one of them takes other times, its ``has_phase_sequence`` edge carries
``entry_overrides`` (REQ-003 "Artabweichungen an der Bindung"), read as :attr:`PhaseSequence.entry_overrides` of the
sequence :meth:`get_sequence_by_species` returns. This module is the one owner of how they are laid over the template:
whoever reads a duration or a harvest permission *of a species* goes through :func:`entries_of_species` (or, with a row
already joined in AQL, :func:`effective_entry_values`). ``get_entries_for_sequence`` stays the template itself: right
for editing a sequence and for its order and keys, which an override never changes.

``allows_harvest`` says whether a phase has a harvest at all. Whether a plant may be harvested *today* is
:func:`harvest_opens_on`: a species can state a ``harvest_from_day`` inside the phase.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import TYPE_CHECKING, NamedTuple

from app.common.exceptions import ValidationError
from app.domain.models.phase_sequence import PhaseDefinition, PhaseEntryOverride, PhaseSequence, PhaseSequenceEntry

if TYPE_CHECKING:
    from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository


class EffectiveEntry(NamedTuple):
    """The values of an entry as they apply to one species."""

    duration_days: int | None
    allows_harvest: bool
    #: Whole days in the phase before harvest opens; ``None`` = from its first day, or no harvest at all.
    harvest_from_day: int | None = None


def effective_entry_values(
    duration_days: int | None, allows_harvest: bool, override: PhaseEntryOverride | None
) -> EffectiveEntry:
    """The template's duration and harvest permission under ``override``; a value it leaves open is the template's."""
    if override is None:
        return EffectiveEntry(duration_days, allows_harvest)
    harvest = allows_harvest if override.allows_harvest is None else override.allows_harvest
    return EffectiveEntry(
        duration_days if override.duration_days is None else override.duration_days,
        harvest,
        override.harvest_from_day if harvest else None,
    )


def harvest_opens_on(phase_started_on: date, allows_harvest: bool, harvest_from_day: int | None) -> date | None:
    """The day harvest opens in a phase entered on ``phase_started_on``; ``None`` when the phase permits none.

    Days count like the days in the phase everywhere else: the day the phase starts is day 0.
    """
    if not allows_harvest:
        return None
    return phase_started_on + timedelta(days=harvest_from_day or 0)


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
        own = effective_entry_values(entry.override_duration_days, entry.allows_harvest, override)
        effective.append(
            entry.model_copy(update={"override_duration_days": own.duration_days, "allows_harvest": own.allows_harvest})
        )
    return effective


def validate_entry_overrides(
    overrides: Mapping[str, PhaseEntryOverride], phases: Iterable[tuple[PhaseDefinition, PhaseSequenceEntry]]
) -> None:
    """Refuse overrides that do not fit the sequence; ``phases`` are its entries with their phase definitions.

    An unknown phase name would be stored and never apply. An entry off the linear path permits no harvest (REQ-003
    E6), so no override may grant one there. A harvest start needs an entry that permits harvest for the species, and
    lies before the end of the phase: later the next phase is due before the harvest has opened.
    """
    by_name = {definition.name: (definition, entry) for definition, entry in phases}
    unknown = sorted(set(overrides) - set(by_name))
    if unknown:
        raise ValidationError(f"The phase sequence has no phase {', '.join(repr(name) for name in unknown)}.")
    for name, override in overrides.items():
        definition, entry = by_name[name]
        if override.allows_harvest and entry.is_off_path:
            raise ValidationError(f"The phase '{name}' is outside the linear path and allows no harvest (REQ-003 E6).")
        if override.harvest_from_day is None:
            continue
        own = effective_entry_values(entry.override_duration_days, entry.allows_harvest, override)
        if not own.allows_harvest:
            raise ValidationError(f"The phase '{name}' allows no harvest, so harvest_from_day does not apply.")
        days = own.duration_days or definition.typical_duration_days
        if override.harvest_from_day >= days:
            raise ValidationError(
                f"harvest_from_day {override.harvest_from_day} of the phase '{name}' is not below its {days} days."
            )
