from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.common.enums import PhotoperiodSource, TransitionTriggerType

# ── Environmental-physiology literals (REQ-003 v2.6) ─────────────────
type VpdSensitivity = Literal["low", "medium", "high"]


class RequirementProfile(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    phase_key: str = ""
    light_ppfd_target: int = Field(default=400, ge=0)
    photoperiod_hours: float = Field(default=18.0, ge=0, le=24)
    photoperiod_source: PhotoperiodSource | None = Field(
        default=None,
        description="Where photoperiod_hours came from (#2857): sourced, generated or default; "
        "None = stored before the provenance existed, origin unknown.",
    )
    light_spectrum: dict[str, float] = Field(default_factory=lambda: {"red": 0.6, "blue": 0.3, "far_red": 0.1})
    temperature_day_c: float = Field(default=25.0)
    temperature_night_c: float = Field(default=20.0)
    humidity_day_percent: int = Field(default=60, ge=0, le=100)
    humidity_night_percent: int = Field(default=65, ge=0, le=100)
    vpd_target_kpa: float | None = Field(
        default=None,
        ge=0,
        description="VPD target of the phase from the species' Steckbrief. None = the Steckbrief states no target "
        "(a dormant tuber does not transpire, #3417) - never read it as 0. Unit: kPa. The default is None because "
        "the store drops a null on create: with another default the empty target read back as that number.",
    )
    # ── Umgebungs-Physiologie (REQ-003 v2.6) ──
    vpd_threshold_kpa: float | None = Field(
        default=None,
        ge=0,
        description="Species/phase-specific VPD upper bound at which stomatal conductance collapses — "
        "an individual automation trigger complementing vpd_target_kpa. Unit: kPa.",
    )
    vpd_sensitivity: VpdSensitivity | None = Field(
        default=None,
        description="Stomatal sensitivity to VPD swings — 'high' = narrow corridor, cautious dehumidification.",
    )
    photosynthesis_temp_opt_c: float | None = Field(
        default=None,
        description="Photosynthesis temperature optimum (T_opt) for this phase, separate from "
        "temperature_day_c. Acclimation-plastic. Unit: °C.",
    )
    far_red_fraction: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Far-red fraction FR/(R+FR), 0–1 — phytochrome-predictive shade-avoidance metric. "
        "Derivable from light_spectrum; open daylight ≈ 0.5.",
    )
    co2_ppm: int | None = Field(default=None, ge=0)
    irrigation_frequency_days: float | None = Field(
        default=None,
        gt=0,
        description="Days between waterings. None = the phase is not watered (dry storage). Default None for the "
        "reason given at vpd_target_kpa.",
    )
    irrigation_volume_ml_per_plant: int = Field(default=250, ge=0)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def validate_temp_night_lt_day(self) -> RequirementProfile:
        if self.temperature_night_c >= self.temperature_day_c:
            raise ValueError("Night temperature must be lower than day temperature")
        return self


class NutrientProfile(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    phase_key: str = ""
    npk_ratio: tuple[int, int, int] = (3, 1, 2)
    target_ec_ms: float = Field(default=1.5, ge=0)
    target_ph: float = Field(default=6.0, ge=0, le=14)
    calcium_ppm: int | None = Field(default=None, ge=0)
    magnesium_ppm: int | None = Field(default=None, ge=0)
    # ── Mikronährstoffe (REQ-004 v3.5) — explicit fields, analog to calcium/magnesium ──
    # pH-gated availability per Species/BotanicalFamily.soil_ph_preference (REQ-001).
    # float (not int): micronutrients in nutrient solution are typically < 1 ppm (e.g. Mo ~0.05).
    manganese_ppm: float | None = Field(
        default=None,
        ge=0,
        description="Mn — photosynthesis/enzyme activation; availability drops as pH rises.",
    )
    zinc_ppm: float | None = Field(
        default=None,
        ge=0,
        description="Zn — auxin synthesis/internodes; pH-dependent availability.",
    )
    copper_ppm: float | None = Field(
        default=None,
        ge=0,
        description="Cu — enzymes/lignification; narrow tolerance band, phytotoxic in excess.",
    )
    molybdenum_ppm: float | None = Field(
        default=None,
        ge=0,
        description="Mo — nitrate reductase/N-fixation; availability increases with rising pH.",
    )
    micro_nutrients: dict[str, int] = Field(
        default_factory=dict,
        description="Free-form additional micronutrients not covered by explicit fields above.",
    )
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def validate_npk(self) -> NutrientProfile:
        total = sum(self.npk_ratio)
        # Flushing phase allows (0,0,0)
        if total < 0:
            raise ValueError("NPK ratio values cannot be negative")
        return self


class PhaseTransitionRule(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    from_phase_key: str = ""
    to_phase_key: str = ""
    trigger_type: TransitionTriggerType = TransitionTriggerType.MANUAL
    auto_transition_after_days: int | None = Field(default=None, ge=1)
    required_conditions: dict[str, float | int | str | bool] | None = None
    notification_before_days: int = Field(default=3, ge=0)
    # ── REQ-003 Lifecycle-Audit II ──
    priority: int = Field(
        default=0,
        description="D4: higher priority is evaluated first when several outgoing transitions are "
        "possible (maturity-gated branching); the unconditional default edge should have priority 0.",
    )
    is_reversion: bool = Field(
        default=False,
        description="E3: allows a controlled backward transition (e.g. flowering → vegetative) WITHOUT "
        "cycle-restart semantics — cannabis re-vegging, mother-plant upkeep, stress recovery.",
    )
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class ClosedPhaseEntry(BaseModel):
    """A history entry a run transition closed, and the reason the closing overwrote."""

    history_key: str
    transition_reason: str = ""


class StartedTask(BaseModel):
    """A waiting task that a plant's change of phase started (REQ-006), with its due date before and after."""

    task_key: str
    previous_due_date: datetime | None = None
    started_due_date: datetime | None = None


class MovedPlant(BaseModel):
    """What a run transition changed on one plant: the state before it and what it created."""

    plant_key: str
    #: The entry the transition opened for the plant.
    history_key: str
    closed_entries: list[ClosedPhaseEntry] = Field(default_factory=list)
    previous_phase_key: str | None = None
    previous_phase_started_at: datetime | None = None
    previous_reversion_count: int = Field(default=0, ge=0)
    started_tasks: list[StartedTask] = Field(default_factory=list)


class RunTransitionRecord(BaseModel):
    """What a run transition changed, kept on the entry it opened for the run so that it can be undone (#3420)."""

    transitioned_at: datetime
    closed_entries: list[ClosedPhaseEntry] = Field(default_factory=list)
    previous_phase_key: str | None = None
    previous_phase_started_at: datetime | None = None
    plants: list[MovedPlant] = Field(default_factory=list)


class PhaseHistory(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    plant_instance_key: str = ""
    phase_key: str = ""
    phase_name: str = ""
    entered_at: datetime
    exited_at: datetime | None = None
    actual_duration_days: int | None = None
    cycle_number: int = Field(default=1, ge=1)
    transition_reason: str = ""
    is_premature: bool = Field(
        default=False,
        description="E6: the plant was moved by hand to the off-path `bolting` phase from a phase its species names in "
        "`premature_bolting_from_phases`. Distinguishes it in history/analytics from a planned bolting "
        "(biennial season 2).",
    )
    performance_score: float | None = Field(default=None, ge=0, le=100)
    #: Only on the entry a run transition opened for its run; ``None`` on every entry written before #3420 and on one
    #: whose transition could not be recorded as a whole (REQ-013 §4.3b).
    run_transition: RunTransitionRecord | None = None
    #: Set when the run transition that opened the entry was undone. The entry stays as a record; it is no phase the
    #: plant or run went through, so the regular reads leave it out.
    undone_at: datetime | None = None
    undone_by_user_key: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}
