from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.mapping import as_strict_as
from app.common.enums import SiteType
from app.domain.models.geometry import Geometry
from app.domain.models.site import (
    MAX_SOIL_WATER_CAPACITY_MM_PER_DM,
    MIN_SOIL_WATER_CAPACITY_MM_PER_DM,
    FrostDateSource,
    HardinessZoneSource,
    ReachThresholds,
    Site,
    SunClassThresholds,
    WindowThresholds,
    hardiness_zone_label,
)

# ── Water config schemas ──────────────────────────────────────────────


class TapWaterProfileSchema(BaseModel):
    ec_ms: float = Field(ge=0, le=2.0)
    ph: float = Field(ge=3.0, le=10.0)
    alkalinity_ppm: float = Field(default=0, ge=0, le=500)
    gh_ppm: float = Field(default=0, ge=0, le=1000)
    calcium_ppm: float = Field(default=0, ge=0, le=500)
    magnesium_ppm: float = Field(default=0, ge=0, le=200)
    chlorine_ppm: float = Field(default=0, ge=0, le=5)
    chloramine_ppm: float = Field(default=0, ge=0, le=5)
    measurement_date: date | None = None
    source_note: str | None = None


class RoWaterProfileSchema(BaseModel):
    ec_ms: float = Field(default=0.02, ge=0, le=0.5)
    ph: float = Field(default=6.5, ge=3.0, le=10.0)


class SiteWaterConfigSchema(BaseModel):
    has_ro_system: bool = False
    tap_water_profile: TapWaterProfileSchema | None = None
    ro_water_profile: RoWaterProfileSchema | None = None


class WaterSourceWarningSchema(BaseModel):
    code: str
    message: str
    severity: str


# ── Garden plan (REQ-053 §20.2, WP 1.7) ───────────────────────────────────────


class SitePlanSchema(BaseModel):
    """The garden plan of a site as the API returns it; written only by the plan routes (WP 1.8).

    ``plan_updated_by`` (an account key) stays server-side: the plan response
    names the last editor by display name, never by key (§22.1, SR-013).
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"north_angle_deg": 15.0, "default_grid_m": 0.3, "adjacency_factor": 1.0, "plan_revision": 3}]
        }
    )

    boundary: Geometry | None = None
    north_angle_deg: float = 0.0
    default_grid_m: float
    adjacency_factor: float
    plan_revision: int = 0
    plan_updated_at: datetime | None = None


# ── Site schemas ──────────────────────────────────────────────────────


class SunClassThresholdsIn(SunClassThresholds):
    """The request form: a misspelt key is a 422 instead of a silently dropped value that resets the stored one."""

    model_config = ConfigDict(extra="forbid")


class ReachThresholdsIn(ReachThresholds):
    """The request form: a misspelt key is a 422 instead of a silently dropped value that resets the stored one."""

    model_config = ConfigDict(extra="forbid")


class WindowThresholdsIn(WindowThresholds):
    """The request form: a misspelt key is a 422 instead of a silently dropped value that resets the stored one."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"suggestion_radius_m": 1.5}]})


class SiteCreate(BaseModel):
    name: str
    type: SiteType = SiteType.INDOOR
    gps_coordinates: tuple[float, float] | None = None
    climate_zone: str = ""
    total_area_m2: float = Field(default=0.0, ge=0)
    timezone: str = "UTC"
    water_config: SiteWaterConfigSchema | None = None
    hardiness_zone: str | None = Field(
        default=None,
        description=(
            "REQ-039: USDA hardiness zone, `1a` to `13b`. A zone other than the stored one is stored with the source "
            "`manual` and is not overwritten by the automatic refresh. Leave it out to keep the stored zone, or to "
            "have it derived."
        ),
    )
    last_frost_date_avg: date | None = None
    first_frost_date_avg: date | None = None
    eisheilige_date: date | None = None
    # REQ-053 GP-FR-164/166 (WP 8.24) — the domain models themselves, so the request refuses (422) exactly what
    # the model refuses: a bound <= 0, sun-class bounds that are not strictly descending, a one-side reach above
    # the two-side one. Omitted (``null``) = keep the stored value on an edit, the defaults on create.
    sun_class_thresholds: SunClassThresholdsIn | None = None
    reach_thresholds: ReachThresholdsIn | None = None
    # REQ-053 GP-FR-181 (WP 10.7): the radius around a window for the sun-window suggestion; same rules as above.
    window_thresholds: WindowThresholdsIn | None = None
    soil_water_capacity_default_mm_per_dm: float | None = Field(
        default=None,
        ge=MIN_SOIL_WATER_CAPACITY_MM_PER_DM,
        le=MAX_SOIL_WATER_CAPACITY_MM_PER_DM,
        allow_inf_nan=False,
        strict=True,
        description=(
            "REQ-037 v1.6 (F-29): usable field capacity in mm per dm of root zone for every bed of the site whose "
            "substrate and soil texture give no value; 1 to 30, no preset. **Lead only**: a body that sets, changes "
            "or clears it (`null`) without the lead role is 403; sending the stored value is not refused. Leave the "
            "key out to keep the stored value."
        ),
    )

    _model_rules = as_strict_as(Site)

    @field_validator("hardiness_zone")
    @classmethod
    def _known_zone(cls, value: str | None) -> str | None:
        """Stricter than the model, which still has to read what was stored before this rule (#3517)."""
        if value is None:
            return None
        label = hardiness_zone_label(value)
        if label is None:
            raise ValueError("Hardiness zone must be one of '1a' to '13b' (e.g. '7a')")
        return label


class SiteResponse(BaseModel):
    key: str
    name: str
    type: SiteType
    gps_coordinates: tuple[float, float] | None
    climate_zone: str
    total_area_m2: float
    timezone: str = "UTC"
    water_config: SiteWaterConfigSchema | None = None
    water_config_warnings: list[WaterSourceWarningSchema] = []
    # REQ-039 hardiness zone (structured, provenance-tracked)
    hardiness_zone: str | None = None
    hardiness_zone_source: HardinessZoneSource = "manual"
    hardiness_zone_resolved_at: datetime | None = None
    mean_annual_minimum_c: float | None = None
    last_frost_date_avg: date | None = None
    first_frost_date_avg: date | None = None
    eisheilige_date: date | None = None
    #: REQ-015-A §4 (#3467): `manual` = entered, `zone` = value of the hardiness zone, `null` = no date or unknown.
    last_frost_date_source: FrostDateSource | None = None
    first_frost_date_source: FrostDateSource | None = None
    #: ``None`` is a site without a garden plan (REQ-053 §20.2).
    plan: SitePlanSchema | None = None
    #: The effective values: what is stored, the defaults where nothing is (GP-FR-164/166).
    sun_class_thresholds: SunClassThresholds = Field(default_factory=SunClassThresholds)
    reach_thresholds: ReachThresholds = Field(default_factory=ReachThresholds)
    window_thresholds: WindowThresholds = Field(default_factory=WindowThresholds)
    #: REQ-037 v1.6 (F-29): the site default of the soil-water store capacity in mm per dm; `null` = none set.
    soil_water_capacity_default_mm_per_dm: float | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
