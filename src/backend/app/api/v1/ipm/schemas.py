from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.api.mapping import as_strict_as
from app.common.enums import DataOrigin, PestImageStatus, PestSeverity, PlantPart
from app.domain.models.ipm import Disease, Inspection, Pest, Treatment, TreatmentApplication
from app.domain.models.species_names import normalize_names_i18n


class PestCreate(BaseModel):
    scientific_name: str = Field(min_length=1, max_length=200)
    common_name: str = Field(min_length=1, max_length=200)
    #: Language code -> names (REQ-010 v1.9, #2955), the shape diseases use.
    common_names_i18n: dict[str, list[str]] = Field(default_factory=dict)
    #: Compatibility: becomes the map's ``de`` entry when the map names no German one.
    common_name_de: str | None = None
    pest_type: str = "insect"
    lifecycle_days: int | None = None
    optimal_temp_min: float | None = None
    optimal_temp_max: float | None = None
    detection_difficulty: str = "medium"
    description: str | None = None
    description_de: str | None = None
    damage_symptoms: str | None = None
    damage_symptoms_de: str | None = None
    affected_plant_parts: list[PlantPart] = Field(default_factory=list)
    host_plants: list[str] = Field(default_factory=list)
    host_plants_de: list[str] = Field(default_factory=list)
    prevention_tips: str | None = None
    prevention_tips_de: str | None = None
    monitoring_hints: str | None = None
    monitoring_hints_de: str | None = None
    severity: PestSeverity | None = None
    optimal_humidity_min: float | None = None
    optimal_humidity_max: float | None = None
    detection_slug: str | None = None
    reference_image_refs: list[str] = Field(default_factory=list)

    @field_validator("common_names_i18n")
    @classmethod
    def _normalize_common_names_i18n(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        """An invalid language key or an empty name is a 422 here, not a 500 in the model."""
        return normalize_names_i18n(value)

    _model_rules = as_strict_as(Pest)


class PestUpdate(BaseModel):
    scientific_name: str | None = None
    common_name: str | None = None
    #: ``None`` (absent) keeps the stored map; ``{}`` clears it. Sent, it wins over
    #: ``common_name_de`` (which is then derived from its ``de`` entry, #2955).
    common_names_i18n: dict[str, list[str]] | None = None
    #: Compatibility: sent without the map, it replaces the map's ``de`` entry.
    common_name_de: str | None = None
    pest_type: str | None = None
    lifecycle_days: int | None = None
    optimal_temp_min: float | None = None
    optimal_temp_max: float | None = None
    detection_difficulty: str | None = None
    description: str | None = None
    description_de: str | None = None
    damage_symptoms: str | None = None
    damage_symptoms_de: str | None = None
    affected_plant_parts: list[PlantPart] | None = None
    host_plants: list[str] | None = None
    host_plants_de: list[str] | None = None
    prevention_tips: str | None = None
    prevention_tips_de: str | None = None
    monitoring_hints: str | None = None
    monitoring_hints_de: str | None = None
    severity: PestSeverity | None = None
    optimal_humidity_min: float | None = None
    optimal_humidity_max: float | None = None
    detection_slug: str | None = None
    reference_image_refs: list[str] | None = None

    @field_validator("common_names_i18n")
    @classmethod
    def _normalize_common_names_i18n(cls, value: dict[str, list[str]] | None) -> dict[str, list[str]] | None:
        """An invalid language key or an empty name is a 422 here, not a 500 in the model."""
        return None if value is None else normalize_names_i18n(value)


class PestResponse(BaseModel):
    key: str
    scientific_name: str
    common_name: str
    common_names_i18n: dict[str, list[str]] = Field(default_factory=dict)
    #: Compatibility read: the first name of ``common_names_i18n["de"]`` (#2955).
    common_name_de: str | None = None
    pest_type: str
    lifecycle_days: int | None = None
    optimal_temp_min: float | None = None
    optimal_temp_max: float | None = None
    detection_difficulty: str
    description: str | None = None
    description_de: str | None = None
    damage_symptoms: str | None = None
    damage_symptoms_de: str | None = None
    affected_plant_parts: list[PlantPart] = Field(default_factory=list)
    host_plants: list[str] = Field(default_factory=list)
    host_plants_de: list[str] = Field(default_factory=list)
    prevention_tips: str | None = None
    prevention_tips_de: str | None = None
    monitoring_hints: str | None = None
    monitoring_hints_de: str | None = None
    severity: PestSeverity | None = None
    optimal_humidity_min: float | None = None
    optimal_humidity_max: float | None = None
    detection_slug: str | None = None
    reference_image_refs: list[str] = Field(default_factory=list)
    # REQ-044 — whether the pest's recognition class (``detection_slug``) has
    # usable few-shot reference images indexed. Always ``False`` while pest
    # detection is disabled (Default-Privacy master switch ``pest_detection_enabled``)
    # or when the pest carries no ``detection_slug``. ``reference_image_count`` is
    # the number of *active* indexed prototypes (0 when none / feature off).
    has_reference_images: bool = False
    reference_image_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DiseaseCreate(BaseModel):
    scientific_name: str = Field(min_length=1, max_length=200)
    common_name: str = Field(min_length=1, max_length=200)
    #: Language code -> names (REQ-010 v1.8, #2936).
    common_names_i18n: dict[str, list[str]] = Field(default_factory=dict)
    pathogen_type: str
    incubation_period_days: int | None = None
    environmental_triggers: list[str] = Field(default_factory=list)
    affected_plant_parts: list[str] = Field(default_factory=list)
    description: str | None = None

    @field_validator("common_names_i18n")
    @classmethod
    def _normalize_common_names_i18n(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        """An invalid language key or an empty name is a 422 here, not a 500 in the model."""
        return normalize_names_i18n(value)

    _model_rules = as_strict_as(Disease)


class DiseaseUpdate(BaseModel):
    scientific_name: str | None = None
    common_name: str | None = None
    #: ``None`` (absent) keeps the stored map; ``{}`` clears it.
    common_names_i18n: dict[str, list[str]] | None = None
    pathogen_type: str | None = None
    incubation_period_days: int | None = None
    environmental_triggers: list[str] | None = None
    affected_plant_parts: list[str] | None = None
    description: str | None = None

    @field_validator("common_names_i18n")
    @classmethod
    def _normalize_common_names_i18n(cls, value: dict[str, list[str]] | None) -> dict[str, list[str]] | None:
        """An invalid language key or an empty name is a 422 here, not a 500 in the model."""
        return None if value is None else normalize_names_i18n(value)


class DiseaseResponse(BaseModel):
    key: str
    scientific_name: str
    common_name: str
    common_names_i18n: dict[str, list[str]] = Field(default_factory=dict)
    pathogen_type: str
    incubation_period_days: int | None = None
    environmental_triggers: list[str]
    affected_plant_parts: list[str]
    description: str | None = None
    origin: DataOrigin = DataOrigin.SYSTEM
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TreatmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    name_de: str | None = None
    treatment_type: str
    active_ingredient: str | None = None
    application_method: str = "spray"
    safety_interval_days: int = 0
    dosage_per_liter: float | None = None
    protective_equipment: list[str] = Field(default_factory=list)
    description: str | None = None
    description_de: str | None = None
    how_to_apply: str | None = None
    how_to_apply_de: str | None = None
    mode_of_action: str | None = None
    mode_of_action_de: str | None = None
    precautions: str | None = None
    precautions_de: str | None = None

    _model_rules = as_strict_as(Treatment)


class TreatmentUpdate(BaseModel):
    name: str | None = None
    name_de: str | None = None
    treatment_type: str | None = None
    active_ingredient: str | None = None
    application_method: str | None = None
    safety_interval_days: int | None = None
    dosage_per_liter: float | None = None
    protective_equipment: list[str] | None = None
    description: str | None = None
    description_de: str | None = None
    how_to_apply: str | None = None
    how_to_apply_de: str | None = None
    mode_of_action: str | None = None
    mode_of_action_de: str | None = None
    precautions: str | None = None
    precautions_de: str | None = None


class TreatmentResponse(BaseModel):
    key: str
    name: str
    name_de: str | None = None
    treatment_type: str
    active_ingredient: str | None = None
    application_method: str
    safety_interval_days: int
    dosage_per_liter: float | None = None
    protective_equipment: list[str]
    description: str | None = None
    description_de: str | None = None
    how_to_apply: str | None = None
    how_to_apply_de: str | None = None
    mode_of_action: str | None = None
    mode_of_action_de: str | None = None
    precautions: str | None = None
    precautions_de: str | None = None
    origin: DataOrigin = DataOrigin.SYSTEM
    created_at: datetime | None = None
    updated_at: datetime | None = None


class InspectionFindingSchema(BaseModel):
    """One structured observation inside an inspection — symptom plus what is known about it.

    Mirrors :class:`~app.domain.models.ipm.InspectionFinding`. It exists next to
    the flat ``symptoms_observed`` list rather than replacing it: a form-filling
    human produces bare strings, while an image-analysis agent also knows a
    confidence and a plant part, and squeezing those into the string would force
    the next reader to parse them back out.
    """

    symptom: str = Field(min_length=1, max_length=500)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    affected_plant_part: PlantPart | None = None
    pest_key: str | None = None
    disease_key: str | None = None
    rationale: str | None = Field(default=None, max_length=2000)

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "symptom": "Feine Gespinste an den Blattunterseiten",
                    "confidence": 0.82,
                    "affected_plant_part": "leaf",
                    "pest_key": "tetranychus-urticae",
                    "rationale": "Sprenkelung plus Gespinst deutet auf Spinnmilben.",
                }
            ]
        }
    }


class InspectionCreate(BaseModel):
    inspector: str = ""
    pressure_level: str = "none"
    detected_pest_keys: list[str] = Field(default_factory=list)
    detected_disease_keys: list[str] = Field(default_factory=list)
    symptoms_observed: list[str] = Field(default_factory=list)
    findings: list[InspectionFindingSchema] = Field(default_factory=list)
    environmental_conditions: dict | None = None
    photo_refs: list[str] = Field(default_factory=list)
    notes: str | None = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "inspector": "Maren",
                    "pressure_level": "low",
                    "detected_pest_keys": ["tetranychus-urticae"],
                    "symptoms_observed": ["Feine Gespinste an den Blattunterseiten"],
                    "findings": [
                        {
                            "symptom": "Feine Gespinste an den Blattunterseiten",
                            "confidence": 0.82,
                            "affected_plant_part": "leaf",
                        }
                    ],
                    "notes": "Nur an der Sudseite der Pflanze.",
                }
            ]
        }
    }

    _model_rules = as_strict_as(Inspection)


class InspectionResponse(BaseModel):
    key: str
    plant_key: str
    inspector: str
    inspected_at: datetime | None = None
    pressure_level: str
    detected_pest_keys: list[str]
    detected_disease_keys: list[str]
    symptoms_observed: list[str]
    findings: list[InspectionFindingSchema] = Field(default_factory=list)
    environmental_conditions: dict | None = None
    photo_refs: list[str]
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "key": "4471102",
                    "plant_key": "5512099",
                    "inspector": "Maren",
                    "inspected_at": "2026-08-06T07:15:00Z",
                    "pressure_level": "low",
                    "detected_pest_keys": ["tetranychus-urticae"],
                    "detected_disease_keys": [],
                    "symptoms_observed": ["Feine Gespinste an den Blattunterseiten"],
                    "findings": [
                        {
                            "symptom": "Feine Gespinste an den Blattunterseiten",
                            "confidence": 0.82,
                            "affected_plant_part": "leaf",
                        }
                    ],
                    "photo_refs": [],
                    "notes": "Nur an der Sudseite der Pflanze.",
                }
            ]
        }
    }


class TreatmentApplicationCreate(BaseModel):
    treatment_key: str
    dosage: float | None = None
    water_volume_liters: float | None = None
    efficacy_rating: str | None = None
    applied_by: str = ""
    notes: str | None = None

    _model_rules = as_strict_as(TreatmentApplication)


class TreatmentApplicationResponse(BaseModel):
    key: str
    treatment_key: str
    plant_key: str
    applied_at: datetime | None = None
    dosage: float | None = None
    water_volume_liters: float | None = None
    efficacy_rating: str | None = None
    applied_by: str
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class BeneficialResponse(BaseModel):
    key: str
    slug: str
    common_name: str
    common_names_i18n: dict[str, list[str]] = Field(default_factory=dict)
    scientific_name: str
    description: str | None = None
    preys_on: list[str] = Field(default_factory=list)


class PestDetailResponse(BaseModel):
    """Aggregierte Schädlings-Detailseite (REQ-010).

    Bündelt Stammdaten + Gegenmaßnahmen (nach IPM-Hierarchie sortiert:
    cultural → biological → mechanical → chemical) + passende Nützlinge +
    den Schadbild-Hinweis aus der Erkennungs-Taxonomie (REQ-044).
    """

    pest: PestResponse
    treatments: list[TreatmentResponse] = Field(default_factory=list)
    beneficials: list[BeneficialResponse] = Field(default_factory=list)
    detection_symptom_hint: str | None = None


class TreatmentTargetRef(BaseModel):
    """Schlanke Referenz auf einen behandelten Schädling/eine Krankheit."""

    key: str
    common_name: str
    #: Compatibility read for pests (the first German name, #2955); ``None`` for diseases.
    common_name_de: str | None = None
    #: Pests and diseases name their languages here (REQ-010 v1.8 #2936, v1.9 #2955).
    common_names_i18n: dict[str, list[str]] = Field(default_factory=dict)
    scientific_name: str


class TreatmentDetailResponse(BaseModel):
    """Aggregierte Behandlungs-Detailseite (REQ-010) — Stammdaten der Maßnahme
    plus die Schädlinge und Krankheiten, gegen die sie eingesetzt wird."""

    treatment: TreatmentResponse
    targeted_pests: list[TreatmentTargetRef] = Field(default_factory=list)
    targeted_diseases: list[TreatmentTargetRef] = Field(default_factory=list)


class KarenzPeriodResponse(BaseModel):
    active_ingredient: str | None = None
    treatment_name: str | None = None
    applied_at: str | None = None
    safety_interval_days: int | None = None
    safe_date: str | None = None


class HarvestSafetyResponse(BaseModel):
    can_harvest: bool
    blocking_treatments: list[dict] = Field(default_factory=list)


class PestImageResponse(BaseModel):
    """REQ-010 — a user-contributed pest reference image.

    ``uri`` / ``thumbnail_uri`` are fully-qualified content URLs whose shape
    depends on ``is_own``:

    * ``is_own=True`` (the caller's own tenant) → tenant-scoped attachment URIs
      (``/api/v1/t/{slug}/attachments/{id}[/thumbnails/{size}]``);
    * ``is_own=False`` (a *promoted* image of another tenant) → the global,
      read-only content endpoint
      (``/api/v1/ipm/pest-images/{id}[/thumbnails/{size}]``).

    ``thumbnail_uri`` is ``None`` for non-renderable attachments. Foreign images
    are only ever returned when ``status == promoted`` (strict isolation for
    private images).
    """

    id: str
    pest_key: str
    attachment_id: str
    uri: str
    thumbnail_uri: str | None = None
    # ``status`` only applies to curated contributions. Inspection- and
    # recognition-sourced photos carry no contribution lifecycle, so it is
    # ``None`` there.
    status: PestImageStatus | None = None
    caption: str | None = None
    # SEC-002 — only set for the caller's own contributions (``is_own=True``).
    # For foreign promoted images it is ``None``: a contributor's identity is PII
    # and must not be disclosed to other tenants' members. Full provenance stays
    # in the platform-admin moderation response.
    contributed_by: str | None = None
    created_at: datetime | None = None
    is_own: bool
    # REQ-010 curation state. ``True`` for every tile returned in the default
    # gallery; only the platform-admin "show deselected" view (``include_inactive``)
    # ever returns ``False`` tiles, which the UI dims with a "deselected" badge.
    # ``inspection`` photos are always ``True`` (they belong to an inspection and
    # are never curated); ``recognition`` / ``contribution`` reflect their source.
    is_active: bool = True
    # Provenance of the gallery tile:
    #   * ``"contribution"`` — a curated, deletable/promotable user upload;
    #   * ``"inspection"``   — a read-only photo of one of the tenant's own
    #     inspections in which this pest was detected (no delete/promote);
    #   * ``"recognition"``  — a read-only, GLOBAL reference image of the pest's
    #     few-shot recognition index (REQ-044). ``uri`` is the external,
    #     CC-licensed ``source_url`` (no pixel is stored), ``thumbnail_uri`` is
    #     ``None``, ``is_own`` is ``False`` and the tile is never deletable.
    source: Literal["contribution", "inspection", "recognition"] = "contribution"
    # Only set for ``source == "recognition"`` (CC-BY attribution / license must
    # be surfaced next to the externally-hosted image). ``None`` otherwise.
    attribution: str | None = None
    license: str | None = None
