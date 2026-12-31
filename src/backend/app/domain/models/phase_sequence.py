from collections.abc import Iterable
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.common.enums import CycleType, PhotoperiodType, StressTolerance


class PhaseDefinition(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    name: str = Field(min_length=1, max_length=100)
    display_name: str = ""
    display_name_de: str = ""
    description: str = ""
    description_de: str = ""
    typical_duration_days: int = Field(ge=1, default=1)
    stress_tolerance: StressTolerance = StressTolerance.MEDIUM
    watering_interval_days: int | None = Field(default=None, ge=1, le=90)
    illustration: str = ""
    tags: list[str] = Field(default_factory=list)
    is_system: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class PhaseEntryOverride(BaseModel):
    """What one species does differently in one phase of its sequence (#3402); ``None`` means as the sequence says."""

    duration_days: int | None = Field(default=None, ge=1)
    allows_harvest: bool | None = None
    #: Harvest is permitted once the plant has been in the phase for this many days, not from the phase's first day.
    #: Needs an entry that permits harvest; ``None`` means from the first day.
    harvest_from_day: int | None = Field(default=None, ge=1)

    model_config = {"extra": "forbid", "frozen": True}

    @model_validator(mode="after")
    def _a_start_needs_a_harvest(self) -> PhaseEntryOverride:
        if self.harvest_from_day is not None and self.allows_harvest is False:
            raise ValueError("harvest_from_day needs a phase that allows harvest")
        return self


class PhaseSequence(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    name: str = Field(min_length=1, max_length=200)
    display_name: str = ""
    display_name_de: str = ""
    description: str = ""
    description_de: str = ""
    species_key: str = ""
    cycle_type: CycleType = CycleType.ANNUAL
    is_repeating: bool = False
    cycle_restart_entry_order: int | None = None
    typical_lifespan_years: int | None = None
    dormancy_required: bool = False
    vernalization_required: bool = False
    vernalization_min_days: int | None = Field(default=None, ge=1)
    photoperiod_type: PhotoperiodType = PhotoperiodType.UNSPECIFIED
    critical_day_length_hours: float | None = Field(default=None, ge=0, le=24)
    is_system: bool = False
    tags: list[str] = Field(default_factory=list)
    #: Phase name -> deviation of the species this sequence was resolved for (#3402). Stored on the species' binding,
    #: set by ``get_sequence_by_species`` only and never written with the sequence. Applied in one place:
    #: :mod:`app.domain.engines.phase_entry_overrides`.
    entry_overrides: dict[str, PhaseEntryOverride] = Field(default_factory=dict, exclude=True)
    #: The name the seed file ships this row under; it stays when the row is renamed, so the next start finds the row
    #: again (F-55). Written by the seed loaders, on shared rows only; never part of an answer or of a dump.
    shipped_as: str | None = Field(default=None, exclude=True)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class PhaseSequenceEntry(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    phase_sequence_key: str = ""
    phase_definition_key: str = ""
    sequence_order: int = Field(default=0, ge=0)
    override_duration_days: int | None = Field(default=None, ge=1)
    is_terminal: bool = False
    allows_harvest: bool = False
    is_recurring: bool = False
    #: A phase the plant can be moved into by hand but never advances into (REQ-003 E6: premature ``bolting``). It is
    #: not the next phase, not the last phase and no projection of the sequence; see :func:`linear_path`.
    is_off_path: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


def linear_path(entries: Iterable[PhaseSequenceEntry]) -> list[PhaseSequenceEntry]:
    """The entries a plant runs through on its own, in order: every entry that is not off the path (REQ-003 E6)."""
    return sorted((entry for entry in entries if not entry.is_off_path), key=lambda entry: entry.sequence_order)
