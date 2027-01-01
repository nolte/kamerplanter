from datetime import datetime

from pydantic import BaseModel, Field

from app.api.mapping import as_strict_as
from app.common.enums import PhotoperiodSource
from app.domain.models.phase import NutrientProfile, RequirementProfile


class RequirementProfileCreate(BaseModel):
    phase_key: str
    light_ppfd_target: int = Field(default=400, ge=0)
    photoperiod_hours: float = Field(default=18.0, ge=0, le=24)
    light_spectrum: dict[str, float] = Field(default_factory=lambda: {"red": 0.6, "blue": 0.3, "far_red": 0.1})
    temperature_day_c: float = 25.0
    temperature_night_c: float = 20.0
    humidity_day_percent: int = Field(default=60, ge=0, le=100)
    humidity_night_percent: int = Field(default=65, ge=0, le=100)
    vpd_target_kpa: float | None = Field(
        default=1.0,
        ge=0,
        description="VPD target in kPa; null = the phase has no target (e.g. a dormant tuber). Left out: 1.0.",
    )
    co2_ppm: int | None = Field(default=None, ge=0)
    irrigation_frequency_days: float | None = Field(
        default=1.0,
        gt=0,
        description="Days between waterings; null = the phase is not watered (e.g. dry storage). Left out: 1.0.",
    )
    irrigation_volume_ml_per_plant: int = Field(default=250, ge=0)

    _model_rules = as_strict_as(RequirementProfile)


class RequirementProfileResponse(RequirementProfileCreate):
    key: str
    #: Where `photoperiod_hours` came from (#2857). Read-only: a create or update through this API is a person's
    #: entry and the server stores `sourced`; a client cannot set it. `null` = stored before the field existed.
    photoperiod_source: PhotoperiodSource | None = Field(
        default=None,
        description="Origin of photoperiod_hours: `sourced` (Steckbrief/species seed profile or entered by a person), "
        "`generated` (phase-name table of the profile generator), `default` (fallback, nobody chose it); "
        "null = stored before the provenance existed. Set by the server, never by the client.",
    )
    created_at: datetime | None = None
    updated_at: datetime | None = None


class NutrientProfileCreate(BaseModel):
    phase_key: str
    npk_ratio: tuple[int, int, int] = (3, 1, 2)
    target_ec_ms: float = Field(default=1.5, ge=0)
    target_ph: float = Field(default=6.0, ge=0, le=14)
    calcium_ppm: int | None = Field(default=None, ge=0)
    magnesium_ppm: int | None = Field(default=None, ge=0)
    micro_nutrients: dict[str, int] = Field(default_factory=dict)

    _model_rules = as_strict_as(NutrientProfile)


class NutrientProfileResponse(NutrientProfileCreate):
    key: str
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # ── Computed E8 guidance (REQ-003) — surfaced from the phase resource resolver ──
    feed: bool = Field(
        default=True,
        description="Whether this phase is fed at all (False for flush/rest — 0:0:0).",
    )
    micros_available: bool = Field(
        default=True,
        description="Whether the phase target pH keeps micronutrients available (pH gating).",
    )
    ph_note: str = Field(
        default="",
        description="Human-readable pH / micronutrient-availability guidance.",
    )


class GenerateDefaultProfilesResponse(BaseModel):
    """The default requirement + nutrient profiles generated for a phase."""

    requirement_profile: RequirementProfileResponse
    nutrient_profile: NutrientProfileResponse
