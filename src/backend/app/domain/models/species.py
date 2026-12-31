import re
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

from app.common.enums import (
    ClimactericClass,
    DataOrigin,
    DtmReference,
    FrostTolerance,
    GrowthHabit,
    HarvestedPart,
    HarvestPattern,
    KcPlantType,
    LightGermination,
    NutrientDemand,
    NutrientDemandLevel,
    PlantCategory,
    PlantTrait,
    PropagationDifficulty,
    PropagationMethod,
    RootType,
    SeedPretreatment,
    SeedType,
    Suitability,
    ToxicitySeverity,
    WateringMethod,
    WoodStage,
)
from app.domain.calculators.scientific_name import normalize_scientific_name
from app.domain.models.botanical_family import PhRange
from app.domain.models.species_names import normalize_names_i18n

# ── Environmental-physiology literals (REQ-001 v4.2) ─────────────────
type PhotosynthesisType = Literal["c3", "c4", "cam"]
type ShadeTolerance = Literal["deep_shade", "shade", "partial_shade", "full_sun"]
type WaterloggingTolerance = Literal["sensitive", "moderate", "tolerant"]
type SaltToleranceClass = Literal[
    "sensitive",
    "moderately_sensitive",
    "moderately_tolerant",
    "tolerant",
]
# ── Bed-planning literals (REQ-001 v4.11 ← REQ-053 §16.3 / GP-FR-160, M6 #2325) ──
#: Confidence of ``nutrient_demand`` as judged from its sources (H-004).
type NutrientDemandConfidence = Literal["high", "medium", "low"]
#: Light REQUIREMENT — three levels only, a species never *requires* deep shade.
#: Distinct from ``ShadeTolerance`` (the tolerance) and never derived from it (E-05).
type LightRequirement = Literal["full_sun", "partial_shade", "shade"]
#: Range string like ``spacing_cm``: "80", "60--80", "25-30", "5–10" (seed schema
#: ``_defs.schema.yaml#/$defs/distance_cm_string``); the 5–1500 cm bound is the validator's.
DISTANCE_CM_STRING_PATTERN = r"^\d+(\.\d+)?(\s*[-–—]+\s*\d+(\.\d+)?)?$"

# ── Language-tagged vernacular names (REQ-001, #2902) ────────────────
# The language-code pattern and the key/empty/duplicate normalisation are shared with
# the IPM catalogue entities (#2936) and live in ``species_names``.


def _stripped(name: str) -> str:
    """``name`` without surrounding whitespace — a typed receiver for the write-route guard."""
    return name.strip()


def validate_common_names_i18n(common_names: list[str], names_i18n: dict[str, list[str]]) -> dict[str, list[str]]:
    """Check and normalize ``common_names_i18n`` against the flat ``common_names`` list.

    Keys must be lowercase language codes (``de``, ``en``, ...). Names are stripped;
    an empty name is rejected, a duplicate within one language is dropped and a
    language left with no name is dropped (a missing key and an empty list say the
    same: no sourced name in that language). Every name must also be in
    ``common_names``, which stays the flat all-language list search, forms and the
    CSV import read — the i18n map only says which of those names belongs to which
    language, it never introduces a name of its own.

    Raises:
        ValueError: on an invalid key, an empty name or a name not in ``common_names``.
    """
    known = {_stripped(name) for name in common_names}
    normalized = normalize_names_i18n(names_i18n)
    for language, names in normalized.items():
        for name in names:
            if name not in known:
                raise ValueError(f"common_names_i18n[{language!r}] name {name!r} is not in common_names")
    return normalized


def prune_common_names_i18n(common_names: list[str], names_i18n: dict[str, list[str]]) -> dict[str, list[str]]:
    """Drop every language-tagged name that is no longer in ``common_names``.

    The edit path's counterpart to :func:`validate_common_names_i18n`: an edit form
    that does not carry ``common_names_i18n`` keeps the stored map, and a name the
    user removed from ``common_names`` leaves the language lists with it instead of
    turning the save into a 422 the user cannot act on.
    """
    known = {_stripped(name) for name in common_names}
    pruned: dict[str, list[str]] = {}
    for language, names in names_i18n.items():
        kept = [name for name in names if _stripped(name) in known]
        if kept:
            pruned[language] = kept
    return pruned


# ── WateringGuide (embedded on Species/Cultivar) ─────────────────────


class SeasonalWateringAdjustment(BaseModel):
    """Seasonal adjustment to watering defaults."""

    months: list[int] = Field(default_factory=list)
    interval_days: int = Field(ge=0, le=90)
    volume_ml_min: int = Field(default=0, ge=0)
    volume_ml_max: int = Field(default=0, ge=0)
    label: str = ""

    @field_validator("months")
    @classmethod
    def validate_months(cls, v: list[int]) -> list[int]:
        for m in v:
            if m < 1 or m > 12:
                raise ValueError(f"Month must be between 1 and 12, got {m}")
        return v


class WateringGuide(BaseModel):
    """Structured watering defaults for a species or cultivar."""

    interval_days: int = Field(default=7, ge=1, le=90)
    volume_ml_min: int = Field(default=100, ge=0)
    volume_ml_max: int = Field(default=500, ge=0)
    watering_method: WateringMethod = WateringMethod.TOP_WATER
    water_quality_hint: str | None = None
    practical_tip: str | None = None
    seasonal_adjustments: list[SeasonalWateringAdjustment] = Field(default_factory=list)


class Cultivar(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    name: str
    species_key: str
    breeder: str | None = None
    breeding_year: int | None = None
    traits: list[PlantTrait] = Field(default_factory=list)
    patent_status: str = ""
    seed_type: SeedType | None = Field(
        default=None,
        description="Reproduction/propagation type of the cultivar (REQ-008/017, Plan WP-6f). "
        "Replaces the former free-text field; legacy values are tolerated on read.",
    )
    days_to_maturity: int | None = Field(default=None, ge=1, le=1095)
    # ── Ernte-Bezug (REQ-007, Plan WP-6) ──
    dtm_reference: DtmReference | None = Field(
        default=None,
        description="Reference point for days_to_maturity (direct_seed vs. transplant) — "
        "disambiguates the value, as the seed-industry convention differs.",
    )
    bearing_start_year_min: int | None = Field(
        default=None,
        ge=1,
        le=20,
        description="Earliest standing year with a usable yield (perennial harvest pattern); a corridor.",
    )
    bearing_start_year_max: int | None = Field(
        default=None,
        ge=1,
        le=20,
        description="Year of full yield (perennial harvest pattern) — rootstock/planting-stock dependent.",
    )
    disease_resistances: list[str] = Field(default_factory=list)
    watering_guide_override: WateringGuide | None = None
    phase_watering_overrides: dict[str, int] | None = Field(
        default=None,
        description="Per-phase watering interval overrides (phase_name → interval_days)",
    )
    # ── Tenant ownership (REQ-001 v4.0, #1090) ──
    # Which tenant owns this cultivar. An empty string ``""`` means the record is
    # part of the global/system catalogue that every tenant may read — the same
    # convention ``Species.tenant_key`` (and the hybrid Fertilizer/NutrientPlan
    # catalogues) use. Server-managed: the interactive create path stamps the
    # caller's tenant; every global write path (seed loaders via
    # ``cultivar_seed.build_cultivar``, the CSV import) leaves it empty. It is
    # NEVER accepted from a request body (#1000) — ``CultivarCreate`` carries no
    # such field — and never sourced from the seed YAML (the cultivar seed schema
    # has no ``tenant_key`` property, so a data file cannot claim ownership).
    # ``origin`` (below) is provenance, a different axis: ``origin`` says *where
    # the data came from*, ``tenant_key`` says *who owns it*.
    tenant_key: str = Field(
        default="",
        description="Owning tenant (REQ-001 v4.0). Empty '' = global/system catalogue visible to all "
        "tenants. Server-managed; never accepted from a request body.",
    )
    origin: DataOrigin = Field(
        default=DataOrigin.SYSTEM,
        description="Data provenance marker (REQ-001/REQ-011). Server-managed: seeded records default "
        "to 'system', user-created ones to 'tenant'. Never set from the edit form.",
    )
    #: The name the seed file ships this row under; it stays when the row is renamed, so the next start finds the row
    #: again (F-55). Written by the seed loaders, on shared rows only; never part of an answer or of a dump.
    shipped_as: str | None = Field(default=None, exclude=True)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @field_validator("seed_type", mode="before")
    @classmethod
    def coerce_legacy_seed_type(cls, v: object) -> SeedType | None:
        """Tolerate legacy free-text ``seed_type`` values on read (Plan WP-6f).

        Old persisted records (pre-enum) may carry an empty string, the legacy
        token ``cultivar`` (now folded onto ``CLONE``) or an unrecognised
        free-text value. None of these must crash the model load on old volumes,
        so unknown/empty input degrades gracefully to ``None`` instead of raising.
        """
        if v is None or isinstance(v, SeedType):
            return v
        if isinstance(v, str):
            token = v.strip().lower()
            if not token:
                return None
            if token == "cultivar":
                return SeedType.CLONE
            try:
                return SeedType(token)
            except ValueError:
                return None
        return None


class GrowingPeriod(BaseModel):
    """A self-contained growing period from sowing through harvest/bloom."""

    label: str = ""
    sowing_indoor_weeks_before_last_frost: int | None = Field(default=None, ge=1, le=26)
    sowing_outdoor_after_last_frost_days: int | None = Field(default=None, ge=-60, le=90)
    direct_sow_months: list[int] = Field(default_factory=list)
    growth_months: list[int] = Field(default_factory=list)
    harvest_months: list[int] = Field(default_factory=list)
    bloom_months: list[int] = Field(default_factory=list)
    harvest_from_year: int | None = Field(default=None, ge=1, le=10)
    bloom_from_year: int | None = Field(default=None, ge=1, le=10)

    @field_validator("direct_sow_months", "growth_months", "harvest_months", "bloom_months")
    @classmethod
    def validate_month_lists(cls, v: list[int]) -> list[int]:
        for m in v:
            if m < 1 or m > 12:
                raise ValueError(f"Month must be between 1 and 12, got {m}")
        return v


class PropagationConfig(BaseModel):
    """A single propagation method with its method-specific parameters (REQ-017).

    Replaces the former flat ``propagation_methods``/``propagation_months``/
    ``propagation_notes`` fields: a species may support several methods, and each
    method carries its own timing window, maturity stage and notes (e.g. softwood
    cuttings May–July vs. division in autumn on the same species).
    """

    method: PropagationMethod
    months: list[int] = Field(
        default_factory=list,
        description="Recommended months (1–12) for this method — independent of other methods.",
    )
    wood_stage: WoodStage | None = Field(
        default=None,
        description="Cutting maturity stage; only meaningful for cutting-type methods.",
    )
    difficulty: PropagationDifficulty | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("months")
    @classmethod
    def validate_months(cls, v: list[int]) -> list[int]:
        for m in v:
            if m < 1 or m > 12:
                raise ValueError(f"Month must be between 1 and 12, got {m}")
        return sorted(set(v))


class Toxicity(BaseModel):
    """Canonical toxicity profile of a species (REQ-001 — pet/child safety).

    Consumed by the Species model so that toxicity data is no longer lost on
    import. The flat ``Species.toxicity_severity`` field uses a *different* scale
    (low/moderate/high) and is intentionally kept separate — the two must not be
    conflated or auto-mapped.

    Each group is toxic (``True``), not toxic (``False``) or unknown (``None``, the
    default, #3456). ``False`` is a sourced claim, never a placeholder: a reader must
    not treat ``None`` as "not toxic", so test ``is False``, not falsiness.
    """

    is_toxic_cats: bool | None = Field(default=None, description="Toxic to cats; null = unknown, not 'not toxic'.")
    is_toxic_dogs: bool | None = Field(default=None, description="Toxic to dogs; null = unknown, not 'not toxic'.")
    is_toxic_children: bool | None = Field(
        default=None, description="Toxic to children; null = unknown, not 'not toxic'."
    )
    toxic_parts: list[str] = Field(default_factory=list)
    toxic_compounds: list[str] = Field(default_factory=list)
    #: ``none`` says nothing about a group whose own value is unknown.
    severity: ToxicitySeverity | None = None

    @property
    def states_nothing(self) -> bool:
        """Whether no group, part, compound or severity is recorded: the same as having no toxicity data."""
        groups = (self.is_toxic_cats, self.is_toxic_dogs, self.is_toxic_children)
        return self.severity is None and not self.toxic_parts and not self.toxic_compounds and groups == (None,) * 3


class AllergenInfo(BaseModel):
    """Allergen properties of a species (REQ-001 — contact / pollen allergens)."""

    #: ``None`` = unknown, never "no allergen" (#3456). No migration: every value ever seeded was stated.
    contact_allergen: bool | None = None
    pollen_allergen: bool | None = None


class SeedProfile(BaseModel):
    """Sowing / germination metadata for a species (REQ-001, REQ-006).

    Fills the seed-attribute gap (review finding B7): standard, documented seed
    parameters that drive sowing tasks and calendar hints. Every field is
    optional — an empty profile is valid and no values are ever invented when the
    source data lacks them.
    """

    germination_temp_min_c: float | None = Field(
        default=None, description="Minimum soil temperature for reliable germination (Celsius)."
    )
    germination_temp_max_c: float | None = Field(
        default=None, description="Maximum soil temperature for reliable germination (Celsius)."
    )
    sowing_depth_cm: float | None = Field(default=None, ge=0, description="Recommended sowing depth in cm.")
    days_to_germination: int | None = Field(
        default=None, ge=0, description="Typical number of days from sowing to emergence."
    )
    seed_viability_years: int | None = Field(
        default=None, ge=0, description="Years the seed stays viable under proper storage."
    )
    light_germination: LightGermination | None = Field(
        default=None, description="Light requirement for germination (light/dark/indifferent germinator)."
    )
    pretreatment: list[SeedPretreatment] = Field(
        default_factory=list,
        description="Pre-sowing dormancy-breaking treatments (stratification/scarification/presoak).",
    )
    thousand_seed_weight_g: float | None = Field(
        default=None, ge=0, description="Thousand-seed weight (TKG) in grams — for sowing-density conversion."
    )
    sowing_density_per_m2: float | None = Field(
        default=None, ge=0, description="Recommended sowing density in seeds per square metre."
    )


#: Phases premature bolting never starts from: bolting out of the rest is the planned one (REQ-003 D1), and a plant
#: that bolts already cannot start to.
_NOT_A_BOLTING_START: frozenset[str] = frozenset({"dormancy", "bolting"})


def validate_premature_bolting_phases(phases: list[str]) -> list[str]:
    """Check the form of ``premature_bolting_from_phases``; membership in the sequence is the service's (REQ-003 E6)."""
    names = list(map(str.strip, phases))
    if "" in names or len(set(names)) != len(names):
        raise ValueError("premature_bolting_from_phases must name each phase once")
    refused = sorted(_NOT_A_BOLTING_START & set(names))
    if refused:
        raise ValueError(f"premature bolting cannot start from {', '.join(refused)}")
    return names


class Species(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    scientific_name: str
    # ── Deduplication key (REQ-048 Stufe 1) ──
    # Canonical, casefold/hybrid-marker/whitespace-normalized form of
    # scientific_name. Always server-derived from scientific_name (see the
    # ``_derive_scientific_name_normalized`` validator below) — never accepted
    # from a request body and NEVER displayed. Backs the fast indexed equality
    # lookup that both dedup paths (identify + create) use.
    scientific_name_normalized: str = Field(
        default="",
        description="Internal canonical dedup key derived from scientific_name (REQ-048). "
        "Server-managed, never displayed; the human-facing scientific_name is left untouched.",
    )
    #: Flat, language-mixed list of every vernacular name — what search, the edit
    #: form and the CSV import read. Its order carries NO language meaning: a reader
    #: that shows "the first entry" shows whatever language the seed listed first.
    common_names: list[str] = Field(default_factory=list)
    #: Language code -> names in preference order (REQ-001, #2902). Says which of the
    #: ``common_names`` belong to which language; every name is also in
    #: ``common_names``. Display rule: UI language -> ``de`` -> scientific name.
    common_names_i18n: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Language code (de, en, ...) -> vernacular names in preference order; "
        "each name is also contained in common_names.",
    )
    family_key: str | None = None
    genus: str = ""
    hardiness_zones: list[str] = Field(default_factory=list)
    native_habitat: str = ""
    growth_habit: GrowthHabit = GrowthHabit.HERB
    root_type: RootType = RootType.FIBROUS
    allelopathy_score: float = Field(default=0.0, ge=-1.0, le=1.0)
    base_temp: float = Field(default=10.0, description="Base temperature for GDD calculation (Celsius)")
    # REQ-037 — species-level default crop coefficient (Kc), the middle tier of the
    # resolve_kc cascade (below phase-level, above the plant-category default).
    default_crop_coefficient_kc: float | None = Field(default=None, ge=0.1, le=1.5)
    #: REQ-037 §2.1 (F-36) - the row of the crop-coefficient table (``KC_DEFAULTS``) the species computes its
    #: irrigation demand with. ``None`` stands for "no type fits" as well as for "not maintained"; the species
    #: then falls back to the value of its plant category. The Steckbrief is the source (row "Pflanzentyp");
    #: never derived from ``plant_category``, ``growth_habit`` or ``harvested_part``.
    kc_plant_type: KcPlantType | None = None
    synonyms: list[str] = Field(default_factory=list)
    taxonomic_authority: str = ""
    taxonomic_status: str = ""
    description: str = ""
    # ── Growing periods (REQ-015-A) — preferred for multi-period species ──
    growing_periods: list[GrowingPeriod] = Field(default_factory=list)
    # ── Legacy flat sowing / harvest fields (REQ-015 §3.8) ──
    # Used when growing_periods is empty — auto-converted to single period by engine.
    sowing_indoor_weeks_before_last_frost: int | None = Field(default=None, ge=1, le=26)
    sowing_outdoor_after_last_frost_days: int | None = Field(default=None, ge=-60, le=90)
    direct_sow_months: list[int] = Field(default_factory=list)
    harvest_months: list[int] = Field(default_factory=list)
    bloom_months: list[int] = Field(default_factory=list)
    harvest_from_year: int | None = Field(default=None, ge=1, le=10)
    bloom_from_year: int | None = Field(default=None, ge=1, le=10)
    frost_sensitivity: FrostTolerance | None = None
    plant_category: PlantCategory | None = None
    #: LEGACY feeder class (four values incl. ``nitrogen_fixer``). Superseded by
    #: ``nutrient_demand`` + ``nitrogen_fixing`` (REQ-053 GP-FR-139, M6 #2325). It scales
    #: nothing (no EC scaling by feeder class, REQ-053 E-17 variant A); only migration M6
    #: (v0096) reads it to derive anything. Kept because a retirement crashes the start
    #: on an alt volume. Never a source for ``nutrient_demand``.
    nutrient_demand_level: NutrientDemandLevel | None = None
    green_manure_suitable: bool = False
    # ── Zehrerstufe / Fruchtfolge / Beetplanung (REQ-001 v4.11 ← REQ-053 §16.3, M6 #2325) ──
    # Every value is sourced or absent (E-10): nothing here is defaulted from
    # ``nutrient_demand_level``, from the family or from a neighbouring field.
    #: Feeder level heavy_feeder | medium_feeder | light_feeder (GP-FR-138); mandatory for
    #: crops in the Steckbrief, ``None`` only without a source.
    nutrient_demand: NutrientDemand | None = None
    #: Source (URL or citation) backing ``nutrient_demand`` (H-004).
    nutrient_demand_source: str | None = Field(default=None, max_length=2000)
    #: Confidence of ``nutrient_demand`` as judged from its sources.
    nutrient_demand_confidence: NutrientDemandConfidence | None = None
    #: Nitrogen fixation of the species (orthogonal to the feeder level, K-001).
    #: ``None`` = unsourced — ``False`` is a claim, not a placeholder (E-10). Not read by
    #: the rotation validator yet: the species-over-family fallback arrives with the
    #: rotation work of REQ-053 wave 2 (GP-FR-131/139).
    nitrogen_fixing: bool | None = None
    #: Years before the species may return to the same bed — overrides the family
    #: default ``BotanicalFamily.rotation_pause_years`` (GP-FR-131, K-004).
    rotation_pause_years: int | None = Field(default=None, ge=0, le=8)
    #: Row spacing in cm as a range string like ``spacing_cm`` ("80", "60--80"); the
    #: layout reads the lower value (GP-FR-061, O-11).
    row_spacing_cm: str | None = Field(default=None, pattern=DISTANCE_CM_STRING_PATTERN)
    #: Light REQUIREMENT (what the bed must offer) — the basis of ``site_fit``
    #: (GP-FR-160, E-05). ``shade_tolerance`` is the tolerance and never derives it.
    light_requirement: LightRequirement | None = None
    # ── Fakultative Kulturführung (REQ-001/REQ-003, ADR-006 E6) ──
    # Capability flag: True marks a species that can be genuinely grown EITHER as an
    # annual OR as a perennial (a frost-tender perennial overwintered indoors vs. re-
    # bought each year, a strawberry grown as an annual). It expresses the *capability*
    # to choose, not the value — the practised default still comes from the
    # cycle_type / cultivation_cycle_type axes (#297). Additive, defaults False, and
    # master-data-managed (seed lifecycle_overrides); the plant-instance create flow
    # reads it to gate the per-instance cultivation-cycle choice (ADR-006 E1/#539).
    cultivation_flexible: bool = Field(
        default=False,
        description="Species can be cultivated facultatively as annual OR perennial (ADR-006 E6). "
        "Capability flag; the practised default is still driven by cycle_type/cultivation_cycle_type.",
    )
    pruning_months: list[int] = Field(default_factory=list)
    pruning_type: str | None = None
    # ── Toxizität & Allergene (REQ-001) ──
    toxicity: Toxicity | None = Field(
        default=None,
        description="Canonical toxicity profile (pet/child safety). Consumed on import so the "
        "structured toxicity data is no longer lost. ``None`` = unknown (#3456).",
    )
    allergen_info: AllergenInfo | None = Field(
        default=None,
        description="Contact / pollen allergen properties.",
    )
    toxicity_severity: str | None = Field(
        default=None,
        description="Flat legacy toxicity severity (low/moderate/high) — a DIFFERENT scale from "
        "toxicity.severity. Kept as an un-mapped passthrough; do not conflate with toxicity.severity.",
    )
    # ── Saatgut / Keimung (REQ-001, REQ-006) ──
    seed_profile: SeedProfile | None = Field(
        default=None,
        description="Sowing / germination metadata (temperature, depth, viability, light/dark "
        "germination, dormancy pretreatment, TKG, density). Optional; empty when unresearched.",
    )
    # ── Vorzeitiges Schossen (REQ-003 E6, F-35) ──
    premature_bolting_from_phases: list[str] = Field(
        default_factory=list,
        description="Phase names premature bolting can start from (REQ-003 E6). Empty: the species knows none. "
        "Phases of the linear path of the species' own phase sequence, checked by SpeciesService.",
    )
    traits: list[str] = Field(default_factory=list)
    # ── Vermehrung (REQ-017) — structured per-method configs ──
    # Replaces the former flat propagation_methods/months/notes/difficulty fields
    # so that timing and notes attach to the method, not to the whole species.
    propagation_configs: list[PropagationConfig] = Field(default_factory=list)
    allows_harvest: bool = True
    # ── Ernteverhalten (REQ-007, Plan WP-6) — orthogonal axes ──
    harvest_pattern: HarvestPattern | None = Field(
        default=None,
        description="Lifetime harvest pattern (single/continuous/perennial). Distinct from the "
        "per-event HarvestType; orthogonal to harvested_part.",
    )
    harvested_part: HarvestedPart | None = Field(
        default=None,
        description="The plant part that is harvested. Orthogonal to harvest_pattern.",
    )
    climacteric: ClimactericClass | None = Field(
        default=None,
        description="Post-harvest ripening behaviour of fruit (climacteric/non/atypical) — drives "
        "ripen-after-harvest and storage logic.",
    )
    # ── Anbaubedingungen (cultivation conditions) ──
    container_suitable: Suitability | None = None
    recommended_container_volume_l: str | None = None
    min_container_depth_cm: int | None = Field(default=None, ge=0, le=200)
    mature_height_cm: str | None = None
    mature_width_cm: str | None = None
    spacing_cm: str | None = None
    indoor_suitable: Suitability | None = None
    balcony_suitable: Suitability | None = None
    greenhouse_recommended: bool = False
    support_required: bool = False
    watering_guide: WateringGuide | None = None
    default_nutrient_plan_key: str | None = Field(
        default=None,
        description="Default NutrientPlan for this species — used as fallback when no plant-specific plan is assigned",
    )
    # ── Umgebungs-Physiologie (REQ-001 v4.2) ──
    # Light compensation point (LCP) drives the site-suitability check; modelled as a
    # range because LCP is acclimation-plastic (shade- vs. sun-adapted).
    photosynthesis_type: PhotosynthesisType | None = Field(
        default=None,
        description="Photosynthesis pathway as a WUE/transpiration modifier for VPD/irrigation logic "
        "('cam' = inverted nocturnal stomata logic). Not a standalone drought predictor.",
    )
    light_compensation_point_ppfd_min: int | None = Field(
        default=None,
        ge=0,
        description="Lower LCP bound in µmol/m²/s (shade-adapted) — drives 'too dark' site warning.",
    )
    light_compensation_point_ppfd_max: int | None = Field(
        default=None,
        ge=0,
        description="Upper LCP bound in µmol/m²/s (sun-adapted).",
    )
    shade_tolerance: ShadeTolerance | None = Field(
        default=None,
        description="Qualitative shade/sun exposure for placement — complements LCP.",
    )
    effective_root_depth_cm: int | None = Field(
        default=None,
        ge=0,
        le=500,
        description="Typical effective rooting depth for irrigation depth / crop steering (plastic guideline).",
    )
    waterlogging_tolerance: WaterloggingTolerance | None = Field(
        default=None,
        description="Root-zone waterlogging/anoxia tolerance — drives drainage recommendation and watering cap.",
    )
    salt_tolerance_class: SaltToleranceClass | None = Field(
        default=None,
        description="Qualitative Maas-Hoffman salt tolerance class (S/MS/MT/T).",
    )
    salt_tolerance_ece_threshold_ds_m: float | None = Field(
        default=None,
        ge=0,
        description="Maas-Hoffman threshold ECe in dS/m (= mS/cm) above which yield declines (parameter 'a').",
    )
    salt_tolerance_slope_pct: float | None = Field(
        default=None,
        ge=0,
        description="Maas-Hoffman yield-loss slope in %/dS/m above threshold (parameter 'b').",
    )
    soil_ph_preference: PhRange | None = Field(
        default=None,
        description="Species-specific pH preference (min_ph, max_ph) — optional override of the "
        "BotanicalFamily default; gates pH-dependent micronutrient availability (REQ-004).",
    )
    # ── Representative reference image (REQ-029-A §4) ──
    # Set by the reference-image acquisition pipeline from the first accepted
    # CC0/CC-BY image. Only the URL + attribution is stored (no image bytes).
    # Attribution is mandatory for CC-BY display.
    representative_image_url: str | None = Field(
        default=None, description="Representative reference image URL (CC0/CC-BY)"
    )
    representative_image_attribution: str | None = Field(
        default=None, description="Attribution for the representative image (CC-BY)"
    )
    representative_image_license: str | None = Field(
        default=None, description="License of the representative image (CC0/CC-BY)"
    )
    # ── Tenant ownership (REQ-001 v4.0, #808) ──
    # Which tenant owns this species. An empty string ``""`` means the record is
    # part of the global/system catalogue that every tenant may read — exactly the
    # convention the hybrid Fertilizer/NutrientPlan catalogues use. Server-managed:
    # the interactive create path stamps the caller's tenant; every global write
    # path (seed, import, enrichment, the normalization UPSERT) leaves it empty.
    # It is NEVER accepted from a request body (#1000). The tenant-aware read
    # predicate that consumes this field is F-5; F-3 only establishes the field and
    # the write-side stamping. ``origin`` (below) is provenance, a different axis:
    # ``origin`` says *where the data came from*, ``tenant_key`` says *who owns it*.
    tenant_key: str = Field(
        default="",
        description="Owning tenant (REQ-001 v4.0). Empty '' = global/system catalogue visible to all "
        "tenants. Server-managed; never accepted from a request body.",
    )
    # ── Data provenance / ownership (REQ-001/REQ-011, UI-NFR-018) ──
    # Server-managed: seeded master data defaults to 'system', the external
    # enrichment engine promotes a record to 'enrichment' when it writes accepted
    # fields, and user-created species are marked 'tenant'. Preserved on update.
    origin: DataOrigin = Field(
        default=DataOrigin.SYSTEM,
        description="Data provenance marker driving read-only / deletion-protection logic.",
    )
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @field_validator("toxicity")
    @classmethod
    def _toxicity_without_a_statement_is_missing(cls, v: Toxicity | None) -> Toxicity | None:
        """One spelling of "unknown": an empty object would block the seeds, which fill only what is not stored."""
        return None if v is None or v.states_nothing else v

    @field_validator(
        "direct_sow_months",
        "harvest_months",
        "bloom_months",
        "pruning_months",
    )
    @classmethod
    def validate_month_lists(cls, v: list[int]) -> list[int]:
        for m in v:
            if m < 1 or m > 12:
                raise ValueError(f"Month must be between 1 and 12, got {m}")
        return sorted(set(v))

    @field_validator("premature_bolting_from_phases")
    @classmethod
    def _premature_bolting_start_phases(cls, v: list[str]) -> list[str]:
        return validate_premature_bolting_phases(v)

    @field_validator("scientific_name")
    @classmethod
    def validate_binomial(cls, v: str) -> str:
        parts = v.strip().split()
        if len(parts) < 2:
            raise ValueError("Scientific name must follow binomial nomenclature (e.g., 'Genus species')")
        return v.strip()

    @model_validator(mode="after")
    def _derive_scientific_name_normalized(self) -> Self:
        """Always derive the dedup key from the (stripped) scientific_name.

        Runs after ``validate_binomial`` so ``scientific_name`` is already
        trimmed. The key is recomputed on every create *and* update — and any
        client-supplied ``scientific_name_normalized`` is deliberately ignored —
        so it can never drift from ``scientific_name`` and is never influenced by
        request input (REQ-048 R2/R3).
        """
        self.scientific_name_normalized = normalize_scientific_name(self.scientific_name)
        return self

    @model_validator(mode="after")
    def _common_names_i18n_within_common_names(self) -> Self:
        """Every language-tagged name must be one of ``common_names`` (REQ-001, #2902)."""
        self.common_names_i18n = validate_common_names_i18n(self.common_names, self.common_names_i18n)
        return self

    @model_validator(mode="after")
    def _nitrogen_fixer_is_not_a_heavy_feeder(self) -> Self:
        """Mirror of the family rule (REQ-053 GP-FR-138): nitrogen fixers are light or medium feeders."""
        if self.nitrogen_fixing and self.nutrient_demand == NutrientDemand.HEAVY_FEEDER:
            raise ValueError("nitrogen_fixing=true ist inkompatibel mit nutrient_demand='heavy_feeder'")
        return self

    @field_validator("hardiness_zones")
    @classmethod
    def validate_hardiness_zones(cls, v: list[str]) -> list[str]:
        for zone in v:
            if not re.match(r"^\d{1,2}[ab]?$", zone):
                raise ValueError(f"Invalid USDA hardiness zone format: '{zone}'")
        return v
