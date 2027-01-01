from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.api.mapping import as_strict_as
from app.common.enums import (
    FrostTolerance,
    HardinessRating,
    SpringAction,
    TuberStatus,
    WinterAction,
    WinterQuarterLight,
    WinterWatering,
)
from app.domain.models.overwintering_profile import OverwinteringProfile


class OverwinteringProfileCreate(BaseModel):
    plant_key: str | None = None
    planting_run_key: str | None = None
    hardiness_zone_min: str | None = Field(default=None, max_length=10)
    hardiness_rating: HardinessRating
    winter_action: WinterAction
    winter_action_month: int = Field(ge=1, le=12)
    spring_action: SpringAction | None = None
    spring_action_month: int | None = Field(default=None, ge=1, le=12)
    winter_quarter_key: str | None = None
    winter_quarter_temp_min: float | None = None
    winter_quarter_temp_max: float | None = None
    winter_quarter_light: WinterQuarterLight | None = None
    winter_watering: WinterWatering | None = None
    storage_medium: str | None = Field(default=None, max_length=200)
    storage_check_interval_days: int | None = Field(default=None, ge=1, le=365)
    tuber_status: TuberStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _validate_tuber_status(self) -> OverwinteringProfileCreate:
        """Mirror the domain rule: ``tuber_status`` only for the dig-and-store
        rating. Enforcing it on the request schema turns an invalid combination
        into a 422 (``RequestValidationError``) instead of a 500 raised by the
        domain model constructor downstream (B2)."""
        if self.tuber_status is not None and self.hardiness_rating != HardinessRating.DIG_AND_STORE:
            raise ValueError("tuber_status is only valid when hardiness_rating is 'dig_and_store'.")
        return self

    _model_rules = as_strict_as(OverwinteringProfile)


class OverwinteringProfileUpdate(BaseModel):
    hardiness_zone_min: str | None = Field(default=None, max_length=10)
    hardiness_rating: HardinessRating | None = None
    winter_action: WinterAction | None = None
    winter_action_month: int | None = Field(default=None, ge=1, le=12)
    spring_action: SpringAction | None = None
    spring_action_month: int | None = Field(default=None, ge=1, le=12)
    winter_quarter_key: str | None = None
    winter_quarter_temp_min: float | None = None
    winter_quarter_temp_max: float | None = None
    winter_quarter_light: WinterQuarterLight | None = None
    winter_watering: WinterWatering | None = None
    storage_medium: str | None = Field(default=None, max_length=200)
    storage_check_interval_days: int | None = Field(default=None, ge=1, le=365)
    tuber_status: TuberStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)


class OverwinteringProfileAutoGenerate(BaseModel):
    plant_key: str | None = None
    planting_run_key: str | None = None
    species_key: str | None = None
    site_key: str | None = None
    frost_sensitivity: FrostTolerance | None = None
    species_zone: str | None = Field(default=None, max_length=10)
    site_zone: str | None = Field(default=None, max_length=10)
    winter_action_month: int = Field(default=10, ge=1, le=12)
    spring_action_month: int = Field(default=3, ge=1, le=12)
    winter_quarter_key: str | None = None


class OverwinteringProfileResponse(BaseModel):
    key: str
    plant_key: str | None = None
    planting_run_key: str | None = None
    hardiness_zone_min: str | None = None
    hardiness_rating: HardinessRating
    winter_action: WinterAction
    winter_action_month: int
    spring_action: SpringAction | None = None
    spring_action_month: int | None = None
    winter_quarter_key: str | None = None
    winter_quarter_temp_min: float | None = None
    winter_quarter_temp_max: float | None = None
    winter_quarter_light: WinterQuarterLight | None = None
    winter_watering: WinterWatering | None = None
    storage_medium: str | None = None
    storage_check_interval_days: int | None = None
    tuber_status: TuberStatus | None = None
    notes: str | None = None
    auto_generated: bool = False
    # REQ-047 §2.3 auto-materialisation fields.
    user_overridden: bool = False
    derived_path: str | None = None
    dormancy_care_active: bool = False
    materialized_at: datetime | None = None
    source_template_key: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class OverwinteringOverrideRequest(BaseModel):
    """REQ-047 §4.3 — override individual fields of an auto-materialised profile."""

    hardiness_rating: HardinessRating | None = None
    winter_action: WinterAction | None = None
    winter_action_month: int | None = Field(default=None, ge=1, le=12)
    spring_action: SpringAction | None = None
    spring_action_month: int | None = Field(default=None, ge=1, le=12)
    winter_quarter_key: str | None = None
    winter_quarter_temp_min: float | None = None
    winter_quarter_temp_max: float | None = None
    winter_quarter_light: WinterQuarterLight | None = None
    winter_watering: WinterWatering | None = None
    storage_medium: str | None = Field(default=None, max_length=200)
    storage_check_interval_days: int | None = Field(default=None, ge=1, le=365)
    tuber_status: TuberStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)


class WinterHardinessOverviewEntryResponse(BaseModel):
    profile_key: str
    plant_key: str | None = None
    planting_run_key: str | None = None
    hardiness_rating: HardinessRating
    winter_action: WinterAction
    plant_name: str | None = None
    instance_id: str | None = None
    species_common_name: str | None = None
    species_scientific_name: str | None = None
    location_name: str | None = None


class WinterHardinessOverviewResponse(BaseModel):
    green: int
    yellow: int
    red: int
    total: int
    red_plants: list[WinterHardinessOverviewEntryResponse]


class LinkSharedTemplateRequest(BaseModel):
    """Point a subject at the shared, reusable species-level overwintering template."""

    plant_key: str | None = None
    planting_run_key: str | None = None
    template_key: str | None = None
    species_key: str | None = None
    scientific_name: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _validate(self) -> LinkSharedTemplateRequest:
        if bool(self.plant_key) == bool(self.planting_run_key):
            raise ValueError("Exactly one of plant_key / planting_run_key must be given.")
        if not self.template_key and not self.species_key and not self.scientific_name:
            raise ValueError("One of template_key / species_key / scientific_name must be given.")
        return self


class OverwinteringTemplateResponse(BaseModel):
    """A reusable species-level overwintering template (shared across instances)."""

    key: str | None = None
    species_scientific_name: str
    species_key: str | None = None
    hardiness_zone_min: str | None = None
    hardiness_rating: HardinessRating
    winter_action: WinterAction
    winter_action_month: int | None = None
    spring_action: SpringAction | None = None
    spring_action_month: int | None = None
    winter_quarter_temp_min: float | None = None
    winter_quarter_temp_max: float | None = None
    winter_quarter_light: WinterQuarterLight | None = None
    winter_watering: WinterWatering | None = None
    storage_medium: str | None = None
    storage_check_interval_days: int | None = None
    tuber_status: TuberStatus | None = None
    notes: str | None = None
    source: str = "steckbrief"
