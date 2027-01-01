from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.api.mapping import as_strict_as
from app.domain.models.feeding_event import FeedingEvent

# ── FeedingEvent schemas ────────────────────────────────────────────


class FeedingFertilizerSchema(BaseModel):
    fertilizer_key: str
    ml_applied: float = Field(gt=0)


class FeedingEventCreate(BaseModel):
    plant_key: str
    application_method: str = "fertigation"
    is_supplemental: bool = False
    tank_fill_event_key: str | None = None
    volume_applied_liters: float = Field(gt=0)
    fertilizers_used: list[FeedingFertilizerSchema] = Field(default_factory=list)
    measured_ec_before: float | None = Field(default=None, ge=0)
    measured_ec_after: float | None = Field(default=None, ge=0)
    measured_ph_before: float | None = Field(default=None, ge=0, le=14)
    measured_ph_after: float | None = Field(default=None, ge=0, le=14)
    runoff_ec: float | None = Field(default=None, ge=0)
    runoff_ph: float | None = Field(default=None, ge=0, le=14)
    runoff_volume_liters: float | None = Field(default=None, ge=0)
    notes: str | None = None

    _model_rules = as_strict_as(FeedingEvent)


class FeedingEventUpdate(BaseModel):
    application_method: str | None = None
    is_supplemental: bool | None = None
    volume_applied_liters: float | None = Field(default=None, gt=0)
    measured_ec_before: float | None = Field(default=None, ge=0)
    measured_ec_after: float | None = Field(default=None, ge=0)
    measured_ph_before: float | None = Field(default=None, ge=0, le=14)
    measured_ph_after: float | None = Field(default=None, ge=0, le=14)
    runoff_ec: float | None = Field(default=None, ge=0)
    runoff_ph: float | None = Field(default=None, ge=0, le=14)
    runoff_volume_liters: float | None = Field(default=None, ge=0)
    notes: str | None = None


class FeedingEventResponse(BaseModel):
    key: str
    plant_key: str
    timestamp: datetime | None
    application_method: str
    is_supplemental: bool
    tank_fill_event_key: str | None
    #: ``0`` for a dry dose (``g`` / ``kg`` / ``g_per_m2``) that a bed-task completion logged without a volume
    #: (REQ-053 WP 4.3): the clients treat the field as a number, and a dry dose applied no litres.
    volume_applied_liters: float
    fertilizers_used: list[FeedingFertilizerSchema]
    measured_ec_before: float | None
    measured_ec_after: float | None
    measured_ph_before: float | None
    measured_ph_after: float | None
    runoff_ec: float | None
    runoff_ph: float | None
    runoff_volume_liters: float | None
    notes: str | None
    # ── REQ-053: a dose logged in the care log or by a bed task (#2903) - the clients show it for a top dress ──
    location_key: str | None = None
    plant_keys: list[str] = Field(default_factory=list)
    task_key: str | None = None
    product_key: str | None = None
    product_label: str | None = None
    material: str | None = None
    dose_quantity: float | None = None
    dose_unit: str | None = None
    quantity_total: float | None = None
    quantity_total_unit: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("volume_applied_liters", mode="before")
    @classmethod
    def _dry_dose_applied_no_litres(cls, value: object) -> object:
        return 0.0 if value is None else value


class RunoffAnalysisResponse(BaseModel):
    """Drain-to-waste runoff analysis, or an ``error`` when runoff data is incomplete.

    All fields are optional so the successful analysis and the ``error`` fallback
    share one model; the endpoint uses ``response_model_exclude_unset`` so only the
    keys actually produced are serialized (the JSON stays identical to the raw dict).
    """

    error: str | None = None
    ec_delta: float | None = None
    ec_status: str | None = None
    ec_message: str | None = None
    ph_delta: float | None = None
    ph_status: str | None = None
    ph_message: str | None = None
    runoff_percent: float | None = None
    volume_status: str | None = None
    volume_message: str | None = None
    overall_health: str | None = None
