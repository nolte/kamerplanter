"""AQL fragments that read a plant's phases, and the mapping of the rows they return (#3433).

A phase key lives in one of two key spaces: ``phase_sequence_entries`` for a species bound to a phase sequence,
``growth_phases`` for one that is not. The sequence leads, the order of ``PhaseKeyResolver`` (#579). A query that knows
only ``growth_phases`` finds nothing for a sequence-driven plant and says so with an empty name, not with an error.
"""

from __future__ import annotations

from typing import Any

from app.data_access.arango import collections as col
from app.data_access.arango.tenant_scope import readable_or_null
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


def _readable_species(species_key: str) -> str:
    """AQL ``LET``s: ``species`` - the species document behind ``species_key`` when the tenant may read it."""
    return f"""LET stored_species = ({species_key} == null OR {species_key} == "")
                        ? null
                        : DOCUMENT("{col.SPECIES}", {species_key})
                    LET species = {readable_or_null(doc_var="stored_species")}"""


def _two_phases_of_species(condition: str) -> str:
    """AQL: the first two growth phases of ``species``' lifecycles that meet ``condition`` (on ``candidate``)."""
    return f"""(
                        FOR lifecycle IN 1..1 OUTBOUND species {col.HAS_LIFECYCLE}
                            FOR candidate IN 1..1 OUTBOUND lifecycle {col.CONSISTS_OF}
                                FILTER {condition}
                                LIMIT 2
                                RETURN candidate
                    )"""


def growth_phase_named(phase_name: str, species_key: str) -> str:
    """AQL ``LET``s: ``growth_phase`` - the one phase of that name in the species' lifecycles, else ``null``.

    The same rule as :func:`growth_phase_of` for a caller that knows the phase by name instead of a plant's key: two
    or none are never guessed, and a species the tenant may not read gives nothing. The query binds ``@tenant_key``.
    """
    return f"""
                    {_readable_species(species_key)}
                    LET candidates = species == null ? [] : {_two_phases_of_species(f"candidate.name == {phase_name}")}
                    LET growth_phase = LENGTH(candidates) == 1 ? FIRST(candidates) : null"""


def phase_names_of_species(species_key: str) -> str:
    """AQL ``LET``s: ``phase_names`` - the names of the species' growth phases and of its phase sequence's entries.

    The query binds ``@tenant_key``; a species the tenant may not read gives an empty list.
    """
    return f"""
                    {_readable_species(species_key)}
                    {PHASE_NAMES}"""


#: AQL ``LET``: ``phase_names`` of ``species``, for a query that already holds the gated document (``growth_phase_of``).
PHASE_NAMES = f"""LET phase_names = species == null ? [] : UNION_DISTINCT(
                        (
                            FOR lifecycle IN 1..1 OUTBOUND species {col.HAS_LIFECYCLE}
                                FOR phase IN 1..1 OUTBOUND lifecycle {col.CONSISTS_OF}
                                    RETURN phase.name
                        ),
                        (
                            FOR binding IN {col.HAS_PHASE_SEQUENCE}
                                FILTER binding._from == species._id
                                FOR step IN {col.PHASE_SEQUENCE_ENTRIES}
                                    FILTER step.phase_sequence_key == PARSE_IDENTIFIER(binding._to).key
                                    LET step_definition = DOCUMENT("{col.PHASE_DEFINITIONS}", step.phase_definition_key)
                                    RETURN step_definition == null ? null : step_definition.name
                        )
                    )"""


def growth_phase_of(phase_key: str, species_key: str) -> str:
    """AQL ``LET``s: the growth phase whose catalogue targets apply to a plant in phase ``phase_key`` (#3477).

    The one owner of that rule; the garden planner and the plant page both read it. ``phase_key`` and ``species_key``
    are AQL expressions (``p.current_phase_key``, ``@phase_key``); the query binds ``@tenant_key``. It leaves:

    * ``entry`` / ``definition`` - the phase-sequence entry behind the key and its definition, else ``null``;
    * ``legacy`` - the growth phase the key names itself, only when no entry has that key: the two key spaces may
      share a key, and an entry's key must not reach the targets of an unrelated growth phase;
    * ``phase_code`` - the phase's name;
    * ``species`` - the species document when the tenant may read it, else ``null``;
    * ``growth_phase`` - a phase of ``species``' lifecycles, else ``null``: ``legacy`` when it is one of them, for an
      entry the one of its name, and only when exactly one has it. Two or none are never guessed.

    Neither stored key is proof of anything (#3274): a plant may name another tenant's private species, and after its
    species was changed its phase key names a phase of the former one. Both are reached by the walk from the gated
    document. ``legacy`` keeps naming the phase the plant stands in; only its targets need the walk.
    """
    own_phase = "(legacy != null ? candidate._id == legacy._id : candidate.name == phase_code)"
    return f"""
                    LET entry = {phase_key} == null ? null : DOCUMENT("{col.PHASE_SEQUENCE_ENTRIES}", {phase_key})
                    LET definition = entry == null
                        ? null
                        : DOCUMENT("{col.PHASE_DEFINITIONS}", entry.phase_definition_key)
                    LET legacy = ({phase_key} == null OR entry != null)
                        ? null
                        : DOCUMENT("{col.GROWTH_PHASES}", {phase_key})
                    LET phase_code = entry != null
                        ? (definition == null ? null : definition.name)
                        : (legacy == null ? null : legacy.name)
                    {_readable_species(species_key)}
                    LET candidates = (species == null OR (legacy == null AND phase_code == null))
                        ? []
                        : {_two_phases_of_species(own_phase)}
                    LET growth_phase = (legacy != null OR LENGTH(candidates) == 1) ? FIRST(candidates) : null"""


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
