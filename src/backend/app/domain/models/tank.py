from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, model_validator

from app.common.enums import (
    FillType,
    MaintenancePriority,
    MaintenanceType,
    TankMaterial,
    TankType,
    WaterSource,
)
from app.domain.models.privacy import PERSON_LABEL_MAX_LENGTH


def maintenance_schedule_violation(*, interval_days: int, reminder_days_before: int) -> str | None:
    """Return why a reminder lead and an interval do not fit together, or ``None``.

    The single statement of the rule: the domain model raises on it, and the
    request schema reads it to answer 422 before the model is built (#3396).
    """
    if reminder_days_before >= interval_days:
        return f"reminder_days_before ({reminder_days_before}) must be less than interval_days ({interval_days})"
    return None


def tank_fill_violation(*, fill_type: FillType, target_ec_ms: float | None, target_ph: float | None) -> str | None:
    """Return why a fill's type and targets do not fit together, or ``None``.

    The single statement of the rule, shared like
    :func:`maintenance_schedule_violation`.
    """
    if fill_type == FillType.ADJUSTMENT and target_ec_ms is None and target_ph is None:
        return "Adjustment fill type requires at least target_ec_ms or target_ph"
    return None


class Tank(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = ""
    name: str = Field(min_length=1, max_length=200)
    tank_type: TankType
    volume_liters: float = Field(gt=0)
    material: TankMaterial = TankMaterial.PLASTIC
    has_lid: bool = False
    has_air_pump: bool = False
    has_circulation_pump: bool = False
    has_heater: bool = False
    is_light_proof: bool = False
    has_uv_sterilizer: bool = False
    has_ozone_generator: bool = False
    # REQ-009 / REQ-014: per-tank low-fill threshold driving the dashboard
    # "tanks low" tile. A tank counts as low when its most recent
    # TankState.fill_level_percent falls below this value.
    low_threshold_percent: float = Field(default=20.0, ge=0, le=100)
    installed_on: date | None = None
    location_key: str | None = None
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class TankState(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tank_key: str = ""
    recorded_at: datetime | None = None
    fill_level_liters: float | None = Field(default=None, ge=0)
    fill_level_percent: float | None = Field(default=None, ge=0, le=100)
    ph: float | None = Field(default=None, ge=0, le=14)
    ec_ms: float | None = Field(default=None, ge=0)
    water_temp_celsius: float | None = Field(default=None, ge=0, le=50)
    tds_ppm: float | None = Field(default=None, ge=0)
    dissolved_oxygen_mgl: float | None = Field(default=None, ge=0, le=20)
    orp_mv: int | None = Field(default=None, ge=-500, le=1000)
    source: str = "manual"
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class MaintenanceLog(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tank_key: str = ""
    maintenance_type: MaintenanceType
    performed_at: datetime | None = None
    performed_by: str = ""
    #: The account that did the work (spec/privacy ``08`` §3.4, PRIV-E13): set by the server only, never
    #: from a request body (PRIV-705). ``None`` until E13 stamps it; v0111 wrote an explicit ``null`` on
    #: every older row of an active tenant. ``performed_by`` is deprecated for one release — v0111 copied
    #: it into the label.
    performed_by_user_key: str | None = None
    #: A third party who did the work: free text, never an account key (SR-006).
    performed_by_label: str | None = Field(default=None, max_length=PERSON_LABEL_MAX_LENGTH)
    duration_minutes: int | None = Field(default=None, ge=0)
    products_used: list[str] = Field(default_factory=list)
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class MaintenanceSchedule(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tank_key: str = ""
    maintenance_type: MaintenanceType
    interval_days: int = Field(gt=0)
    reminder_days_before: int = Field(default=3, ge=0)
    is_active: bool = True
    priority: MaintenancePriority = MaintenancePriority.MEDIUM
    auto_create_task: bool = False
    instructions: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def check_reminder_before_interval(self) -> MaintenanceSchedule:
        violation = maintenance_schedule_violation(
            interval_days=self.interval_days, reminder_days_before=self.reminder_days_before
        )
        if violation:
            raise ValueError(violation)
        return self


class FertilizerSnapshot(BaseModel):
    """Lightweight snapshot of a fertilizer used in a fill event."""

    product_key: str | None = None
    product_name: str
    ml_per_liter: float = Field(gt=0)


class TankFillEvent(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tank_key: str = ""
    filled_at: datetime | None = None
    fill_type: FillType
    volume_liters: float = Field(gt=0)
    mixing_result_key: str | None = None
    nutrient_plan_key: str | None = None
    target_ec_ms: float | None = Field(default=None, ge=0)
    target_ph: float | None = Field(default=None, ge=0, le=14)
    measured_ec_ms: float | None = Field(default=None, ge=0)
    measured_ph: float | None = Field(default=None, ge=0, le=14)
    water_source: WaterSource | None = None
    water_mix_ratio_ro_percent: float | None = Field(default=None, ge=0, le=100)
    source_tank_key: str | None = None
    fertilizers_used: list[FertilizerSnapshot] = Field(default_factory=list)
    base_water_ec_ms: float | None = Field(default=None, ge=0)
    chlorine_ppm: float | None = Field(default=None, ge=0)
    chloramine_ppm: float | None = Field(default=None, ge=0)
    alkalinity_ppm: float | None = Field(default=None, ge=0)
    is_organic_fertilizers: bool = False
    performed_by: str | None = None
    #: The account that did the work (spec/privacy ``08`` §3.4, PRIV-E13): set by the server only, never
    #: from a request body (PRIV-705). ``None`` until E13 stamps it; v0111 wrote an explicit ``null`` on
    #: every older row of an active tenant. ``performed_by`` is deprecated for one release — v0111 copied
    #: it into the label.
    performed_by_user_key: str | None = None
    #: A third party who did the work: free text, never an account key (SR-006).
    performed_by_label: str | None = Field(default=None, max_length=PERSON_LABEL_MAX_LENGTH)
    notes: str | None = None
    water_defaults_source: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def check_adjustment_requires_target(self) -> TankFillEvent:
        violation = tank_fill_violation(
            fill_type=self.fill_type, target_ec_ms=self.target_ec_ms, target_ph=self.target_ph
        )
        if violation:
            raise ValueError(violation)
        return self
