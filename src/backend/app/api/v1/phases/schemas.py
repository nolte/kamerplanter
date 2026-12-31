from datetime import date, datetime

from pydantic import BaseModel, Field

from app.api.v1.phase_targets.schemas import GardenPhaseTargetsResponse
from app.api.v1.profiles.schemas import NutrientProfileResponse, RequirementProfileResponse


class TransitionRequest(BaseModel):
    target_phase_key: str
    reason: str = "manual"
    force: bool = False


class CurrentPhaseResponse(BaseModel):
    phase: str
    phase_key: str | None
    days_in_phase: int
    next_phase: str | None
    cycle_type: str | None = None
    cycle_number: int = 1
    has_harvest_phase: bool = False
    is_off_path: bool = False
    #: The day the plant's harvest is expected to open (REQ-003, #3433); ``None`` = no single day to name.
    expected_harvest_date: date | None = None
    #: The plant stands in a phase whose harvest has opened. ``False`` with a past date: the phase change is due.
    is_harvest_open: bool = False


class PhaseTargetsResponse(BaseModel):
    """The targets for the phase a plant stands in (#3477), the garden's own values applied (#3460)."""

    phase: str = Field(description="Name of the plant's current phase; empty when it has none.")
    phase_key: str | None = Field(description="The plant's phase key: a phase-sequence entry or a growth phase.")
    growth_phase_key: str | None = Field(
        default=None,
        description="The growth phase the targets belong to; null = the species has none, or more than one, of the "
        "phase's name.",
    )
    requirement_profile: RequirementProfileResponse | None = Field(
        default=None,
        description="The catalogue's climate and light targets with the garden's own values laid over them; null = the "
        "catalogue has no value for this phase. Own values without a catalogue profile are in `climate` only.",
    )
    climate: GardenPhaseTargetsResponse | None = Field(
        default=None,
        description="Per climate and light target the value that applies, the catalogue's value and the origin; null = "
        "the plant has no phase.",
    )
    nutrient_profile: NutrientProfileResponse | None = Field(
        default=None, description="Nutrient targets; null = the catalogue has no value for this phase."
    )


class PhaseHistoryResponse(BaseModel):
    key: str
    phase_name: str
    entered_at: datetime
    exited_at: datetime | None
    actual_duration_days: int | None
    transition_reason: str
    performance_score: float | None
    undone_at: datetime | None = None


class PhaseHistoryDateUpdate(BaseModel):
    entered_at: datetime | None = None
    exited_at: datetime | None = None
