"""AQL fragments that read a plant's phases, and the mapping of the rows they return (#3433).

A phase key lives in one of two key spaces: ``phase_sequence_entries`` for a species bound to a phase sequence,
``growth_phases`` for one that is not. The sequence leads, the order of ``PhaseKeyResolver`` (#579). A query that knows
only ``growth_phases`` finds nothing for a sequence-driven plant and says so with an empty name, not with an error.
"""

from __future__ import annotations

from typing import Any

from app.data_access.arango import collections as col
from app.domain.engines.phase_entry_overrides import effective_entry_values
from app.domain.models.phase_sequence import PhaseEntryOverride


def phase_name_of(doc_var: str) -> str:
    """AQL: the phase name behind ``<doc_var>.current_phase_key``, in either key-space; ``''`` when unknown.

    A sequence entry first, a growth phase second - the order of ``PhaseKeyResolver``.
    """
    return f"""(
            LET phase_entry = DOCUMENT(CONCAT('{col.PHASE_SEQUENCE_ENTRIES}/', {doc_var}.current_phase_key))
            RETURN (phase_entry != null
              ? DOCUMENT(CONCAT('{col.PHASE_DEFINITIONS}/', phase_entry.phase_definition_key)).name
              : DOCUMENT(CONCAT('{col.GROWTH_PHASES}/', {doc_var}.current_phase_key)).name) || ''
          )[0]"""


#: The species' phases, joined into the row of one plant: ``phase_binding`` and ``sequence_phases`` (the sequence and
#: its entries), ``gps`` (the growth phases). Needs ``species``, already gated on the row's tenant: both walks start
#: from that document, never from a stored key. Project the three with :data:`SPECIES_PHASES_PROJECTION` and hand the
#: row to :func:`with_effective_phases`.
SPECIES_PHASES = f"""
          LET phase_binding = species != null ? FIRST(
            FOR b IN {col.HAS_PHASE_SEQUENCE}
              FILTER b._from == species._id
              FILTER DOCUMENT(b._to) != null
              RETURN b
          ) : null
          LET phase_sequence = phase_binding != null ? DOCUMENT(phase_binding._to) : null
          LET is_species_sequence = phase_sequence != null AND phase_sequence.is_system != true
            AND phase_sequence.species_key == species._key
          LET sequence_phases = phase_binding != null ? (
            FOR entry IN {col.PHASE_SEQUENCE_ENTRIES}
              FILTER entry.phase_sequence_key == PARSE_IDENTIFIER(phase_binding._to).key
              LET definition = DOCUMENT(CONCAT("{col.PHASE_DEFINITIONS}/", entry.phase_definition_key))
              FILTER definition != null
              SORT entry.sequence_order ASC
              RETURN {{
                _key: entry._key,
                name: definition.name,
                sequence_order: entry.sequence_order,
                override_duration_days: entry.override_duration_days,
                definition_duration_days: definition.typical_duration_days,
                allows_harvest: entry.allows_harvest,
                is_off_path: entry.is_off_path,
                watering_interval_days: definition.watering_interval_days,
                is_species_phase: is_species_sequence AND definition.is_system != true
              }}
          ) : []
          LET lc_edge = species != null ? FIRST(
            FOR e IN {col.HAS_LIFECYCLE}
              FILTER e._from == species._id
              RETURN e
          ) : null
          LET lc = lc_edge != null ? DOCUMENT(lc_edge._to) : null
          LET gps = lc != null ? (
            FOR e IN {col.CONSISTS_OF}
              FILTER e._from == lc._id
              LET gp = DOCUMENT(e._to)
              FILTER gp != null
              SORT gp.sequence_order ASC
              RETURN gp
          ) : []"""

SPECIES_PHASES_PROJECTION = """growth_phases: gps,
            sequence_phases: sequence_phases,
            phase_overrides: phase_binding.entry_overrides"""


def with_effective_phases(row: dict[str, Any]) -> dict[str, Any]:
    """The row with the phases its plant runs through under ``growth_phases``.

    The entries of the species' phase sequence with the species' own durations (#3402) when it has any, the growth
    phases otherwise. A row whose sequence leads keeps the growth phases under ``species_phases``: they still say
    how often the species is watered (#3465).
    """
    result = dict(row)
    entries = result.pop("sequence_phases", None) or []
    overrides = result.pop("phase_overrides", None) or {}
    if entries:
        result["species_phases"] = result.get("growth_phases") or []
        result["growth_phases"] = [_effective_phase(entry, overrides.get(entry["name"])) for entry in entries]
    return result


def _effective_phase(entry: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    own = effective_entry_values(
        entry["override_duration_days"],
        bool(entry["allows_harvest"]),
        PhaseEntryOverride(**override) if override else None,
    )
    return {
        "_key": entry["_key"],
        "name": entry["name"],
        "sequence_order": entry["sequence_order"],
        "typical_duration_days": own.duration_days or entry["definition_duration_days"] or 1,
        "allows_harvest": own.allows_harvest,
        "harvest_from_day": own.harvest_from_day,
        "is_off_path": bool(entry["is_off_path"]),
        "watering_interval_days": entry["watering_interval_days"],
        "is_species_phase": bool(entry.get("is_species_phase")),
    }
