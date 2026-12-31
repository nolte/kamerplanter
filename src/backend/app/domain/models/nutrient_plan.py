from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Discriminator, Field, field_validator, model_validator

from app.common.enums import ApplicationMethod, PhaseName, PlanTimeBase, ScheduleMode, SubstrateType
from app.domain.models.privacy import PERSON_LABEL_MAX_LENGTH

#: The longest interval a watering schedule can have.
MAX_WATERING_INTERVAL_DAYS = 90


class FertilizerDosage(BaseModel):
    fertilizer_key: str
    ml_per_liter: float = Field(gt=0, le=50)
    optional: bool = False
    mixing_order: int = Field(default=0, ge=0, description="Mixing sequence: 0 = first product to add to tank")


# ── Method-specific parameters for DeliveryChannel ───────────────────


class FertigationParams(BaseModel):
    method: Literal["fertigation"] = "fertigation"
    runs_per_day: int = Field(default=1, ge=1, le=24)
    duration_seconds: int = Field(default=300, ge=1, le=7200)
    flow_rate_ml_min: float | None = Field(default=None, gt=0)


class DrenchParams(BaseModel):
    method: Literal["drench"] = "drench"
    volume_per_feeding_liters: float = Field(default=1.0, gt=0, le=100)


class FoliarParams(BaseModel):
    method: Literal["foliar"] = "foliar"
    volume_per_spray_liters: float = Field(default=0.5, gt=0, le=10)


class TopDressParams(BaseModel):
    method: Literal["top_dress"] = "top_dress"
    grams_per_plant: float | None = Field(default=None, gt=0)
    grams_per_m2: float | None = Field(default=None, gt=0)


MethodParams = Annotated[
    FertigationParams | DrenchParams | FoliarParams | TopDressParams,
    Discriminator("method"),
]


# ── WateringSchedule ─────────────────────────────────────────────────


class WateringSchedule(BaseModel):
    schedule_mode: ScheduleMode
    weekday_schedule: list[int] = Field(default_factory=list)  # 0=Mo..6=Su
    interval_days: int | None = Field(default=None, ge=1, le=MAX_WATERING_INTERVAL_DAYS)
    preferred_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    application_method: ApplicationMethod = ApplicationMethod.DRENCH
    reminder_hours_before: int = Field(default=2, ge=0, le=24)
    times_per_day: int = Field(default=1, ge=1, le=6)

    @model_validator(mode="after")
    def validate_schedule_mode(self) -> Self:
        if self.schedule_mode == ScheduleMode.WEEKDAYS:
            if not self.weekday_schedule:
                raise ValueError("weekday_schedule required for WEEKDAYS mode")
            if any(d < 0 or d > 6 for d in self.weekday_schedule):
                raise ValueError("weekday_schedule values must be 0-6")
        if self.schedule_mode == ScheduleMode.INTERVAL and self.interval_days is None:
            raise ValueError("interval_days required for INTERVAL mode")
        return self


# ── DeliveryChannel ──────────────────────────────────────────────────


class DeliveryChannel(BaseModel):
    channel_id: str = Field(min_length=1, max_length=50)
    label: str = Field(default="", max_length=200)
    application_method: ApplicationMethod
    enabled: bool = True
    notes: str | None = None
    schedule: WateringSchedule | None = None
    target_ec_ms: float | None = Field(default=None, ge=0, le=10)
    target_ph: float | None = Field(default=None, ge=0, le=14)
    fertilizer_dosages: list[FertilizerDosage] = Field(default_factory=list)
    method_params: MethodParams | None = None


# ── NutrientPlanPhaseEntry ───────────────────────────────────────────


class NutrientPlanPhaseEntry(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    plan_key: str
    phase_name: PhaseName
    sequence_order: int = Field(ge=1)
    week_start: int = Field(ge=1)
    week_end: int = Field(ge=1)
    #: What ``week_start``/``week_end`` count from (#3427). A stored entry without the field counts from planting,
    #: as every entry did before; nothing guesses the calendar from a plan's shape.
    time_base: PlanTimeBase = PlanTimeBase.FROM_PLANTING
    is_recurring: bool = False
    npk_ratio: tuple[float, float, float] = (0.0, 0.0, 0.0)
    calcium_ppm: float | None = Field(default=None, ge=0)
    magnesium_ppm: float | None = Field(default=None, ge=0)
    sulfur_ppm: float | None = Field(default=None, ge=0)
    iron_ppm: float | None = Field(default=None, ge=0)
    boron_ppm: float | None = Field(default=None, ge=0)
    # ── Mikronährstoffe Mn/Zn/Cu/Mo (REQ-004 v3.5) — pH-gated availability (REQ-001) ──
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
    # REQ-004 §4b: Normalized EC dosing — phase-level targets
    target_ec_ms: float | None = Field(default=None, ge=0, le=10)
    reference_ec_ms: float | None = Field(
        default=None,
        ge=0,
        le=10,
        description="EC target in context of plan's reference_substrate_type. "
        "At runtime, converted to effective target via SubstrateEcAdapter.",
    )
    target_calcium_ppm: float | None = Field(default=None, ge=0)
    target_magnesium_ppm: float | None = Field(default=None, ge=0)
    reference_base_ec: float = Field(
        default=0.0,
        ge=0,
        le=5,
        description="EC (mS/cm) of the water this phase is written for; the EC target includes it. 0.0 = RO water or "
        "not stated. Used by the plan check; the dosage calculator takes the water of the site (REQ-004-A 5.6).",
    )
    notes: str | None = None
    delivery_channels: list[DeliveryChannel] = Field(default_factory=list)
    watering_schedule_override: WateringSchedule | None = None
    water_mix_ratio_ro_percent: int | None = Field(default=None, ge=0, le=100)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @field_validator("npk_ratio")
    @classmethod
    def validate_npk(cls, v: tuple[float, float, float]) -> tuple[float, float, float]:
        for val in v:
            if val < 0:
                raise ValueError("NPK values must be non-negative")
        return v

    @field_validator("week_end")
    @classmethod
    def validate_week_end(cls, v: int, info) -> int:
        if "week_start" in info.data and v < info.data["week_start"]:
            raise ValueError("week_end must be greater than or equal to week_start")
        return v

    @model_validator(mode="after")
    def validate_unique_channel_ids(self) -> Self:
        if not self.delivery_channels:
            return self
        ids = [ch.channel_id for ch in self.delivery_channels]
        if len(ids) != len(set(ids)):
            raise ValueError("delivery_channels must have unique channel_id values")
        return self


def normalize_species_keys(keys: list[str]) -> list[str]:
    """Strip, drop blanks and de-duplicate species keys, keeping the caller's order (#1618).

    Module-level so :meth:`NutrientPlanService.update_plan` applies the same rule
    as the model validator: it assigns onto an existing model, and Pydantic does
    not validate on assignment.
    """
    seen: dict[str, None] = {}
    for key in keys:
        stripped = key.strip()
        if stripped:
            seen.setdefault(stripped, None)
    return list(seen)


class NutrientPlan(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = ""
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    recommended_substrate_type: SubstrateType | None = None
    reference_substrate_type: SubstrateType = Field(
        default=SubstrateType.SOIL,
        description="Substrate type the reference_ec_ms values are calibrated for.",
    )
    author: str = ""
    #: The account that wrote the plan (spec/privacy ``08`` §3.4, PRIV-E13): set by the server only, never
    #: from a request body (PRIV-705). ``None`` until E13 stamps it; v0111 wrote an explicit ``null`` on
    #: every older plan of an active tenant. ``author`` is deprecated for one release — v0111 copied it
    #: into the label (the nutrient-plan PDF prints it).
    author_user_key: str | None = None
    #: A third party who wrote the plan: free text, never an account key (SR-006).
    author_label: str | None = Field(default=None, max_length=PERSON_LABEL_MAX_LENGTH)
    is_template: bool = False
    version: str = "1.0"
    tags: list[str] = Field(default_factory=list)
    # #1618: the species this plan is written for. The onboarding wizard's plan
    # match reads it (``list_template_plan_summaries``); an empty list is a plan
    # that is linked to no species and therefore matches none — never "all".
    species_keys: list[str] = Field(
        default_factory=list,
        description="Species keys this plan is intended for; an empty list matches no species.",
    )
    cloned_from_key: str | None = None
    watering_schedule: WateringSchedule | None = None
    water_mix_ratio_ro_percent: int | None = Field(default=None, ge=0, le=100)
    cycle_restart_from_sequence: int | None = Field(default=None, ge=1)
    #: The name the seed file ships this row under; it stays when the row is renamed, so the next start finds the row
    #: again (F-55). Written by the seed loaders, on shared rows only; never part of an answer or of a dump.
    shipped_as: str | None = Field(default=None, exclude=True)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @field_validator("species_keys")
    @classmethod
    def validate_species_keys(cls, v: list[str]) -> list[str]:
        return normalize_species_keys(v)

    @model_validator(mode="after")
    def validate_plan_schedule(self) -> Self:
        if (
            self.watering_schedule is not None
            and self.watering_schedule.application_method == ApplicationMethod.FERTIGATION
        ):
            raise ValueError(
                "FERTIGATION not allowed for plan-level watering schedule; "
                "use delivery channels with fertigation instead"
            )
        return self

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, v: list[str]) -> list[str]:
        return [tag.lower().strip() for tag in v]
