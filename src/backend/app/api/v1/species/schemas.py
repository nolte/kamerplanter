from datetime import datetime
from typing import Self

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.mapping import as_strict_as
from app.common.enums import (
    ClimactericClass,
    DataOrigin,
    FrostTolerance,
    GrowthHabit,
    HarvestedPart,
    HarvestPattern,
    KcPlantType,
    PlantCategory,
    RootType,
    Suitability,
)
from app.domain.models.species import (
    GrowingPeriod,
    LightRequirement,
    PhotosynthesisType,
    PropagationConfig,
    ShadeTolerance,
    Species,
    Toxicity,
    WateringGuide,
    WaterloggingTolerance,
    validate_common_names_i18n,
    validate_premature_bolting_phases,
)


class SpeciesCreate(BaseModel):
    scientific_name: str
    common_names: list[str] = Field(default_factory=list)
    #: Language code -> names in preference order (REQ-001, #2902). ``None`` = not
    #: sent: a create stores no language map, an edit keeps the stored one (minus any
    #: name removed from ``common_names``). Sent, every name must be in
    #: ``common_names`` — otherwise 422, never a silent append.
    common_names_i18n: dict[str, list[str]] | None = Field(
        default=None,
        description="Language code (de, en, ...) -> vernacular names in preference order. "
        "Each name must also be contained in common_names. Omit to keep the stored map on update.",
    )
    family_key: str | None = None
    genus: str = ""
    hardiness_zones: list[str] = Field(default_factory=list)
    native_habitat: str = ""
    growth_habit: GrowthHabit = GrowthHabit.HERB
    photosynthesis_type: PhotosynthesisType | None = None
    root_type: RootType = RootType.FIBROUS
    allelopathy_score: float = Field(default=0.0, ge=-1.0, le=1.0)
    base_temp: float = 10.0
    synonyms: list[str] = Field(default_factory=list)
    taxonomic_authority: str = ""
    taxonomic_status: str = ""
    description: str = ""
    sowing_indoor_weeks_before_last_frost: int | None = None
    sowing_outdoor_after_last_frost_days: int | None = None
    direct_sow_months: list[int] = Field(default_factory=list)
    harvest_months: list[int] = Field(default_factory=list)
    bloom_months: list[int] = Field(default_factory=list)
    harvest_from_year: int | None = None
    bloom_from_year: int | None = None
    frost_sensitivity: FrostTolerance | None = None
    plant_category: PlantCategory | None = None
    #: Row of the crop-coefficient table the irrigation demand uses (REQ-037 §2.1, F-36). On an update the
    #: field is three-valued: **omitted** keeps the stored type, an explicit ``null`` clears it, a value sets
    #: it. An unknown value is a 422.
    kc_plant_type: KcPlantType | None = Field(
        default=None,
        description="Plant type of the crop-coefficient table (REQ-037). On update: omit to keep the stored "
        "value, send null to clear it.",
    )
    #: Phase names premature bolting can start from (REQ-003 E6, F-35). On an update the field is optional: omitted
    #: (or ``null``) keeps the stored list, ``[]`` clears it. A phase outside the species' sequence is a 422.
    premature_bolting_from_phases: list[str] | None = Field(
        default=None,
        description="Names of the phases premature bolting can start from. Each must be on the linear path of the "
        "species' phase sequence and not its rest phase. Omit to keep the stored list, send [] to clear it.",
    )
    propagation_configs: list[PropagationConfig] = Field(default_factory=list)
    allows_harvest: bool = True
    harvest_pattern: HarvestPattern | None = None
    harvested_part: HarvestedPart | None = None
    climacteric: ClimactericClass | None = None
    growing_periods: list[GrowingPeriod] = Field(default_factory=list)
    container_suitable: Suitability | None = None
    recommended_container_volume_l: str | None = None
    min_container_depth_cm: int | None = None
    mature_height_cm: str | None = None
    mature_width_cm: str | None = None
    spacing_cm: str | None = None
    indoor_suitable: Suitability | None = None
    balcony_suitable: Suitability | None = None
    greenhouse_recommended: bool = False
    support_required: bool = False
    watering_guide: WateringGuide | None = None
    default_nutrient_plan_key: str | None = None

    @field_validator("premature_bolting_from_phases")
    @classmethod
    def _premature_bolting_start_phases(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else validate_premature_bolting_phases(v)

    @model_validator(mode="after")
    def _common_names_i18n_within_common_names(self) -> Self:
        """Reject a language-tagged name that is not in ``common_names`` as 422 (BACKEND.md §5.4).

        The domain ``Species`` model enforces the same rule; checking it here turns a
        bad request into a ``RequestValidationError`` instead of a bare pydantic
        error raised inside the handler, which would surface as a 500.
        """
        if self.common_names_i18n is not None:
            self.common_names_i18n = validate_common_names_i18n(self.common_names, self.common_names_i18n)
        return self

    _model_rules = as_strict_as(Species)


class SpeciesResponse(BaseModel):
    key: str
    scientific_name: str
    common_names: list[str]
    #: Language code -> names in preference order (REQ-001, #2902); display rule:
    #: UI language -> ``de`` -> scientific name, never "first entry of common_names".
    common_names_i18n: dict[str, list[str]] = Field(default_factory=dict)
    family_key: str | None
    family_name: str | None = None
    genus: str
    hardiness_zones: list[str]
    native_habitat: str
    growth_habit: GrowthHabit
    photosynthesis_type: PhotosynthesisType | None = None
    root_type: RootType
    allelopathy_score: float
    base_temp: float
    synonyms: list[str] = Field(default_factory=list)
    taxonomic_authority: str = ""
    taxonomic_status: str = ""
    description: str = ""
    sowing_indoor_weeks_before_last_frost: int | None = None
    sowing_outdoor_after_last_frost_days: int | None = None
    direct_sow_months: list[int] = Field(default_factory=list)
    harvest_months: list[int] = Field(default_factory=list)
    bloom_months: list[int] = Field(default_factory=list)
    harvest_from_year: int | None = None
    bloom_from_year: int | None = None
    frost_sensitivity: FrostTolerance | None = None
    plant_category: PlantCategory | None = None
    #: Row of the crop-coefficient table the irrigation demand uses (REQ-037 §2.1, F-36); ``None`` = none.
    kc_plant_type: KcPlantType | None = None
    #: Phase names premature bolting can start from (REQ-003 E6); empty = the species knows none.
    premature_bolting_from_phases: list[str] = Field(default_factory=list)
    propagation_configs: list[PropagationConfig] = Field(default_factory=list)
    allows_harvest: bool = True
    harvest_pattern: HarvestPattern | None = None
    harvested_part: HarvestedPart | None = None
    climacteric: ClimactericClass | None = None
    growing_periods: list[GrowingPeriod] = Field(default_factory=list)
    container_suitable: Suitability | None = None
    recommended_container_volume_l: str | None = None
    min_container_depth_cm: int | None = None
    mature_height_cm: str | None = None
    mature_width_cm: str | None = None
    spacing_cm: str | None = None
    #: REQ-053 GP-FR-061: the Steckbrief row spacing (range string) the planting dialog prefills from.
    row_spacing_cm: str | None = None
    #: What a bed must offer (GP-FR-160, E-05) — the demand side of ``site_fit``.
    light_requirement: LightRequirement | None = None
    #: How far down the sun ladder the species still grows (the yellow zone of ``site_fit``).
    shade_tolerance: ShadeTolerance | None = None
    #: With the bed's drainage it gives the planting dialog's ``waterlogging_risk`` hint (GP-FR-161).
    waterlogging_tolerance: WaterloggingTolerance | None = None
    #: The species detail page's pet/child toxicity warning (REQ-001, ``ToxicityBadge``).
    toxicity: Toxicity | None = None
    indoor_suitable: Suitability | None = None
    balcony_suitable: Suitability | None = None
    greenhouse_recommended: bool = False
    support_required: bool = False
    watering_guide: WateringGuide | None = None
    default_nutrient_plan_key: str | None = None
    # ADR-006 E6: exposes whether the plant-instance create flow may offer the
    # per-instance cultivation-cycle choice (annual OR perennial) for this species.
    cultivation_flexible: bool = False
    representative_image_url: str | None = None
    representative_image_attribution: str | None = None
    representative_image_license: str | None = None
    origin: DataOrigin = DataOrigin.SYSTEM
    created_at: datetime | None = None
    updated_at: datetime | None = None


class SpeciesListResponse(BaseModel):
    items: list[SpeciesResponse]
    total: int
    offset: int
    limit: int


class ReferenceImageEntry(BaseModel):
    """One reference image (URL + license/attribution) for the gallery."""

    source_url: str
    license: str | None = None
    attribution: str | None = None
    organ: str | None = None
    source: str | None = None


class SpeciesReferenceImagesResponse(BaseModel):
    """Reference-image gallery for a species (REQ-029-A §4)."""

    species_key: str
    count: int
    images: list[ReferenceImageEntry]
