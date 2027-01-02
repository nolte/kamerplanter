// Enums (mirrors src/backend/app/common/enums.py)

/**
 * `entity_type` of a task linked to a plant instance.
 *
 * Both the queries that scope a task list to a plant and the readers that pull
 * the plant key back out of a task compare against this discriminator. Spelling
 * it at each site is how one of them gets corrected and the others do not, so
 * the string lives here once, beside the `entity_type` field it describes.
 */
export const PLANT_INSTANCE_ENTITY_TYPE = 'plant_instance';

/**
 * Data-provenance / ownership marker (REQ-001/REQ-011, mirrors backend
 * `DataOrigin`). Drives read-only / deletion-protection logic (UI-NFR-018).
 */
export type DataOrigin = 'system' | 'enrichment' | 'import' | 'tenant';

export type GrowthHabit =
  | 'herb'
  | 'shrub'
  | 'subshrub'
  | 'tree'
  | 'vine'
  | 'groundcover'
  | 'grass'
  | 'succulent'
  | 'bulb_geophyte'
  | 'fern'
  | 'aquatic'
  | 'epiphyte';
export type HarvestPattern = 'single' | 'continuous' | 'perennial';
export type HarvestedPart =
  | 'fruit'
  | 'seed'
  | 'leaf'
  | 'root'
  | 'tuber'
  | 'bulb'
  | 'flower_bud'
  | 'flower'
  | 'stem'
  | 'whole_plant';
export type ClimactericClass = 'climacteric' | 'non_climacteric' | 'atypical';
/** Row of the crop-coefficient table the irrigation demand uses (REQ-037 §2.1). */
export type KcPlantType =
  | 'vegetable_leafy'
  | 'vegetable_fruit'
  | 'vegetable_root'
  | 'herb'
  | 'cannabis'
  | 'berry'
  | 'shrub'
  | 'tree'
  | 'lawn'
  | 'green_manure'
  | 'cucurbits'
  | 'legumes'
  | 'strawberry';
export type DtmReference = 'direct_seed' | 'transplant' | 'from_flip';
export type SeedType = 'open_pollinated' | 'f1_hybrid' | 'f2' | 'landrace' | 'clone';
export type FloweringStrategy = 'monocarpic' | 'polycarpic';
export type PhotosynthesisType = 'c3' | 'c4' | 'cam';
export type GrowthDeterminacy = 'determinate' | 'indeterminate' | 'semi_determinate';
export type RootType = 'fibrous' | 'taproot' | 'tuberous' | 'bulbous' | 'corm';
export type PropagationMethod =
  | 'seed'
  | 'cutting'
  | 'leaf_cutting'
  | 'division'
  | 'rhizome_division'
  | 'bulb'
  | 'bulbil'
  | 'tuber'
  | 'offset'
  | 'runner'
  | 'grafting'
  | 'layering'
  | 'air_layering'
  | 'water_propagation'
  | 'tissue_culture'
  | 'spore'
  | 'self_seeding';
export type WoodStage = 'softwood' | 'semi_hardwood' | 'hardwood' | 'herbaceous';
export type PropagationDifficulty = 'easy' | 'moderate' | 'difficult';
/** #2857: `unspecified` = nobody classified the species (the default); `day_neutral` is a statement. */
export type PhotoperiodType = 'short_day' | 'long_day' | 'day_neutral' | 'unspecified';
export type CycleType = 'annual' | 'biennial' | 'perennial';
export type StressTolerance = 'low' | 'medium' | 'high';
export type TransitionTriggerType = 'time_based' | 'manual' | 'event_based' | 'conditional';
export type SiteType = 'outdoor' | 'greenhouse' | 'indoor' | 'windowsill' | 'balcony' | 'grow_tent';
export type LightType = 'natural' | 'led' | 'hps' | 'cmh' | 'mixed';
export type IrrigationSystem = 'manual' | 'drip' | 'hydro' | 'mist' | 'nft' | 'ebb_flow';
export type SubstrateType =
  | 'soil'
  | 'coco'
  | 'clay_pebbles'
  | 'perlite'
  | 'living_soil'
  | 'peat'
  | 'rockwool_slab'
  | 'rockwool_plug'
  | 'vermiculite'
  | 'none'
  | 'orchid_bark'
  | 'pon_mineral'
  | 'sphagnum'
  | 'hydro_solution';
/** Feeder level — mirrors `app.common.enums.NutrientDemand` since REQ-053 M6 (#2325). */
export type NutrientDemand = 'heavy_feeder' | 'medium_feeder' | 'light_feeder';
export type RootDepth = 'shallow' | 'medium' | 'deep';
export type FrostTolerance = 'sensitive' | 'moderate' | 'hardy' | 'very_hardy';
export type Suitability = 'yes' | 'limited' | 'no';
export type PollinationType = 'insect' | 'wind' | 'self';
export type WaterRetention = 'low' | 'medium' | 'high';
export type BufferCapacity = 'low' | 'medium' | 'high';
/** Compass orientation of a location; the intercardinal values are additive (REQ-053 GP-FR-168). */
export type Orientation =
  'north' | 'south' | 'east' | 'west' | 'northeast' | 'southeast' | 'southwest' | 'northwest';
export type PlantTrait =
  | 'disease_resistant'
  | 'pest_resistant'
  | 'high_yield'
  | 'compact'
  | 'drought_tolerant'
  | 'cold_hardy'
  | 'heat_tolerant'
  | 'early_maturing'
  | 'long_season'
  | 'ornamental'
  | 'heirloom'
  | 'hybrid'
  | 'f1';
export type PlantingRunType = 'monoculture' | 'clone';
export type PlantingRunStatus = 'planned' | 'active' | 'harvesting' | 'completed' | 'cancelled';

// REQ-013 §2 — Staffelanbau / succession-plan lifecycle state.
export type SuccessionPlanStatus = 'planned' | 'active' | 'completed' | 'cancelled';
export type DiaryEntryType =
  'observation' | 'problem' | 'milestone' | 'measurement' | 'photo' | 'note';
/** What can happen to a plant (REQ-055 §11.2). */
export type PlantEventType =
  | 'planted'
  | 'phase_changed'
  | 'watered'
  | 'fertilized'
  | 'care_done'
  | 'repotted'
  | 'pruned'
  | 'moved'
  | 'new_leaf'
  | 'flower'
  | 'fruit'
  | 'recovered'
  | 'milestone'
  | 'measurement'
  | 'photo_added'
  | 'journal_entry'
  | 'problem_noted'
  | 'pest_detected'
  | 'disease_detected'
  | 'treatment_applied'
  | 'harvested'
  | 'propagated'
  | 'removed';
/** Who or what caused a plant event (REQ-055 §11.3); `unknown` when its source does not say. */
export type EventOrigin =
  | 'user'
  | 'system'
  | 'sensor'
  | 'home_assistant'
  | 'automation'
  | 'ai'
  | 'import'
  | 'backfill'
  | 'unknown';
export type EventVisibility = 'internal' | 'followers' | 'public';

/** One thing that happened to a plant, as `GET …/timeline` sends it. */
export interface PlantTimelineEvent {
  key: string;
  event_type: PlantEventType;
  /** A source that knows only the day is midnight UTC of that day. */
  occurred_at: string;
  origin: EventOrigin;
  actor: {
    kind: 'user' | 'system' | 'sensor' | 'integration' | 'ai' | 'import' | 'unknown';
    is_me: boolean;
    /** `null` when nobody is named or the reader may not see who it was. */
    name: string | null;
  };
  /** The level of the event itself: chosen by hand, or what the rules of the profile say. */
  visibility: EventVisibility;
  /** Somebody chose the level for this one event; no rule changes it. */
  visibility_set_by_hand: boolean;
  /** `public` exactly when the profile shows the event, also to people with the link only. */
  effective_visibility: 'internal' | 'public';
  /**
   * Why an event with the level `public` is not shown: nobody outside sees the profile, or not this date. `waiting`,
   * with the level `internal`: its rule would show it, but it was recorded while the profile rested.
   */
  hidden_because: 'profile' | 'date' | 'waiting' | null;
  /** `null` when the record is gone. */
  source_ref: { collection: string; key: string } | null;
  /** Title of the diary entry. */
  title: string | null;
  /** Details by event type; a field without a value is absent. */
  payload: Record<string, unknown>;
}

/** One event read or changed alone. */
export interface PlantTimelineEventDetail extends PlantTimelineEvent {
  /** Released texts the profile leaves out, because nobody answered for a hint in them. */
  withheld_texts: string[];
}

export interface PlantTimelinePage {
  items: PlantTimelineEvent[];
  /** `null` on the last page. */
  next_cursor: string | null;
}

/** What a run would add to a timeline (REQ-055 §23.3, F-26). */
export interface TimelineBackfillPreview {
  total: number;
  by_type: Partial<Record<PlantEventType, number>>;
  /** Records that cannot be told to concern this plant, or to be an event. */
  left_out: number;
}

/** What a diary entry of type `milestone` is about (REQ-051 v1.3). */
export type MilestoneKind =
  'new_leaf' | 'flower' | 'fruit' | 'recovered' | 'first_root' | 'germination' | 'repot' | 'other';
export type FertilizerType =
  | 'base'
  | 'supplement'
  | 'booster'
  | 'biological'
  | 'ph_adjuster'
  | 'organic'
  | 'silicate'
  | 'calmag';
export type NutrientReleaseSpeed = 'immediate' | 'weeks' | 'months' | 'season_long';
export type NutrientDemandLevel =
  'heavy_feeder' | 'medium_feeder' | 'light_feeder' | 'nitrogen_fixer';
export type PhEffect = 'acidic' | 'alkaline' | 'neutral';
export type ApplicationMethod = 'fertigation' | 'drench' | 'foliar' | 'top_dress' | 'any';
export type Bioavailability = 'immediate' | 'slow_release' | 'microbial_dependent';
export type IncompatibilitySeverity = 'critical' | 'warning' | 'minor';
export type PhaseName =
  'germination' | 'seedling' | 'vegetative' | 'flowering' | 'ripening' | 'flushing' | 'dormancy';
/** What the weeks of a nutrient-plan phase entry count (REQ-004 v3.11, #3427). */
export type PlanTimeBase = 'from_planting' | 'calendar_year';
export type ActivityCategory =
  | 'training_hst'
  | 'training_lst'
  | 'pruning'
  | 'ausgeizen'
  | 'transplant'
  | 'harvest_prep'
  | 'propagation'
  | 'general';
export type StressLevel = 'none' | 'low' | 'medium' | 'high';

// Pagination

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

// Error response (NFR-006)

export interface ApiErrorResponse {
  error_id: string;
  error_code: string;
  message: string;
  details: ApiErrorDetail[];
  timestamp: string;
  path: string;
  method: string;
}

export interface ApiErrorDetail {
  field: string;
  reason: string;
  code: string;
  /**
   * Which resource is missing, in the backend's normalised `snake_case`
   * spelling — `task`, `attachment`, `plant_instance` (NFR-006 §2.2a).
   *
   * Set by every `NotFoundError`, absent everywhere else, which is why it is
   * optional. A route that resolves a parent and then a child answers the same
   * `ENTITY_NOT_FOUND` and the same 404 for both, differing only in the English
   * `message` a German UI may not parse — so this is the only thing a caller can
   * branch on when the two cases mean different things (#1437).
   */
  entity?: string;
  /**
   * Minutes until a throttled step-up may be retried, as a **string** (e.g.
   * `"15"`). Set only on the `STEP_UP_LOCKED` detail of a 429 (#1816).
   */
  retry_after_minutes?: string;
  /**
   * The consent purpose a `403 CONSENT_REQUIRED` refusal names, e.g.
   * `ai_knowledge_question` (field `consent`). Machine-readable, so a caller
   * need not parse the English `message`; absent on older servers and on every
   * other error.
   */
  purpose?: string | null;
  /** The day a care reminder is due (`YYYY-MM-DD`); set on the `reminder_not_due` detail of a 422 (REQ-030 §7). */
  due_date?: string | null;
  /** How many entries refer to a shared catalogue entry; set on the `catalogue_entry_in_use` detail (F-55). */
  references?: number | null;
  /**
   * Kinds of the garden's own rows that name its species, e.g. `plants`; set on the `catalogue_entry_in_use` detail
   * of a refused deletion, missing when only another garden uses it (#3505).
   */
  used_by?: string[] | null;
  /** Set by `DUPLICATE_ENTRY` in a shared catalogue (F-55): the entry that holds the name. */
  existing?: string | null;
  /** The same names one by one, to be shown in the reader's language. */
  existing_parts?: CatalogueNamePart[] | null;
  /** The planting run that owns the plant's phase; set on the `phase.run_owned` detail of a 409 (REQ-003 §3 1a). */
  run_key?: string;
  /** What a text of a plant profile may give away, and the text it is about; set by `identity.text_hints` (409). */
  hint?: string;
  digest?: string;
  /** Free addresses; set by `identity.slug_taken` (409). */
  suggestions?: string[];
  /** The refused value and the one it was compared with; set on the `NIGHT_NOT_COOLER` detail of a 422 (REQ-003 §3a). */
  value?: number | null;
  reference_value?: number | null;
}

// Botanical Families

export interface PhRange {
  min_ph: number;
  max_ph: number;
}

export interface BotanicalFamily {
  key: string;
  name: string;
  common_name_de: string;
  common_name_en: string;
  order: string | null;
  description: string;
  typical_nutrient_demand: NutrientDemand;
  nitrogen_fixing: boolean;
  /** REQ-053 GP-FR-131 (M6): years before the family may return to a bed; null = unsourced. */
  rotation_pause_years: number | null;
  typical_root_depth: RootDepth;
  soil_ph_preference: PhRange | null;
  frost_tolerance: FrostTolerance;
  typical_growth_forms: GrowthHabit[];
  common_pests: string[];
  common_diseases: string[];
  pollination_type: PollinationType[];
  rotation_category: string;
  species_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface BotanicalFamilyCreate {
  name: string;
  common_name_de?: string;
  common_name_en?: string;
  order?: string | null;
  description?: string;
  typical_nutrient_demand?: NutrientDemand;
  nitrogen_fixing?: boolean;
  rotation_pause_years?: number | null;
  typical_root_depth?: RootDepth;
  soil_ph_preference?: PhRange | null;
  frost_tolerance?: FrostTolerance;
  typical_growth_forms?: GrowthHabit[];
  common_pests?: string[];
  common_diseases?: string[];
  pollination_type?: PollinationType[];
  rotation_category?: string;
}

// Watering Guide (embedded on Species/Cultivar)

export interface SeasonalWateringAdjustment {
  months: number[];
  interval_days: number;
  volume_ml_min: number;
  volume_ml_max: number;
  label: string;
}

export interface WateringGuide {
  interval_days: number;
  volume_ml_min: number;
  volume_ml_max: number;
  watering_method: WateringMethod;
  water_quality_hint: string | null;
  practical_tip: string | null;
  seasonal_adjustments: SeasonalWateringAdjustment[];
}

// Species

export interface GrowingPeriod {
  label: string;
  sowing_indoor_weeks_before_last_frost: number | null;
  sowing_outdoor_after_last_frost_days: number | null;
  direct_sow_months: number[];
  growth_months: number[];
  harvest_months: number[];
  bloom_months: number[];
  harvest_from_year: number | null;
  bloom_from_year: number | null;
}

export interface PropagationConfig {
  method: PropagationMethod;
  months: number[];
  wood_stage?: WoodStage | null;
  difficulty?: PropagationDifficulty | null;
  notes?: string | null;
}

/**
 * Canonical toxicity severity (REQ-001 — `Toxicity.severity`).
 *
 * Distinct from the flat legacy `Species.toxicity_severity` passthrough
 * (low/moderate/high), which uses a different scale and is intentionally not
 * mapped onto this enum.
 */
export type ToxicitySeverity = 'none' | 'mild' | 'moderate' | 'severe';

/**
 * Structured toxicity profile of a species (REQ-001 — pet/child safety).
 * Per group: `true` = toxic, `false` = confirmed not toxic, `null` = unknown.
 * Never read `null` as "not toxic" — compare with `=== false`, not falsiness.
 * Rendered level-independently by the detail page so the warning is never
 * hidden behind an expertise-level gate.
 */
export interface Toxicity {
  is_toxic_cats: boolean | null;
  is_toxic_dogs: boolean | null;
  is_toxic_children: boolean | null;
  toxic_parts: string[];
  toxic_compounds: string[];
  severity: ToxicitySeverity | null;
}

/**
 * Language code (`de`, `en`, ...) -> vernacular names in preference order (REQ-001,
 * #2902). Every name is also in the flat `common_names`. A missing key or `{}` means
 * "no sourced name in that language" / "names not language-tagged".
 */
export type CommonNamesI18n = Partial<Record<string, string[]>>;

export interface Species {
  key: string;
  origin?: DataOrigin;
  scientific_name: string;
  /** Flat all-language name list (search, forms, CSV import); its order carries no language. */
  common_names: string[];
  /** Language code -> names in preference order (REQ-001, #2902). Display via
   * `getLocalizedCommonName` (UI language -> `de` -> scientific name), never `common_names[0]`. */
  common_names_i18n?: CommonNamesI18n;
  family_key: string | null;
  family_name: string | null;
  genus: string;
  hardiness_zones: string[];
  native_habitat: string;
  growth_habit: GrowthHabit;
  /** REQ-001 v4.2 — photosynthesis pathway (WUE/transpiration modifier). Optional
   * for backward compatibility with pre-field API responses. */
  photosynthesis_type?: PhotosynthesisType | null;
  root_type: RootType;
  allelopathy_score: number;
  base_temp: number;
  synonyms: string[];
  taxonomic_authority: string;
  taxonomic_status: string;
  description: string;
  sowing_indoor_weeks_before_last_frost: number | null;
  sowing_outdoor_after_last_frost_days: number | null;
  direct_sow_months: number[];
  harvest_months: number[];
  bloom_months: number[];
  harvest_from_year: number | null;
  bloom_from_year: number | null;
  frost_sensitivity: FrostTolerance | null;
  plant_category: string | null;
  kc_plant_type: KcPlantType | null;
  harvest_pattern: HarvestPattern | null;
  harvested_part: HarvestedPart | null;
  climacteric: ClimactericClass | null;
  toxicity?: Toxicity | null;
  propagation_configs: PropagationConfig[];
  allows_harvest: boolean;
  growing_periods: GrowingPeriod[];
  container_suitable: Suitability | null;
  recommended_container_volume_l: string | null;
  min_container_depth_cm: number | null;
  mature_height_cm: string | null;
  mature_width_cm: string | null;
  spacing_cm: string | null;
  /** REQ-053 GP-FR-061 - range string like `spacing_cm`; the lower bound is the default. */
  row_spacing_cm?: string | null;
  /** REQ-053 GP-FR-160 (E-05) - what a bed must offer; the demand side of `site_fit`. */
  light_requirement?: 'full_sun' | 'partial_shade' | 'shade' | null;
  /** How far down the sun ladder the species still grows; widens the yellow zone of `site_fit`. */
  shade_tolerance?: 'full_sun' | 'partial_shade' | 'shade' | 'deep_shade' | null;
  indoor_suitable: Suitability | null;
  balcony_suitable: Suitability | null;
  greenhouse_recommended: boolean;
  support_required: boolean;
  /** Root-zone waterlogging tolerance; with the bed's drainage it gives the `waterlogging_risk` hint (GP-FR-161). */
  waterlogging_tolerance?: 'sensitive' | 'moderate' | 'tolerant' | null;
  watering_guide: WateringGuide | null;
  default_nutrient_plan_key: string | null;
  /**
   * ADR-006 E6: the species can be grown facultatively as annual OR perennial.
   * Gates whether the plant-create flow offers the per-instance cultivation-cycle
   * choice. Optional for backward compatibility with pre-flag API responses.
   */
  cultivation_flexible?: boolean;
  /** REQ-003 E6: names of the phases of the bound sequence a premature bolting can start from; empty = none. */
  premature_bolting_from_phases?: string[];
  representative_image_url: string | null;
  representative_image_attribution: string | null;
  representative_image_license: string | null;
  created_at: string | null;
  updated_at: string | null;
}

/** A single reference image for a species (REQ-029-A). External CC0/CC-BY URL. */
export interface ReferenceImage {
  source_url: string;
  license?: string | null;
  attribution?: string | null;
  organ?: string | null;
  source?: string | null;
}

/** Reference-image gallery response for a species (REQ-029-A). */
export interface SpeciesReferenceImages {
  species_key: string;
  count: number;
  images: ReferenceImage[];
}

/** Reason an admin can give when deselecting a reference image (REQ-029-A). */
export type ReferenceExclusionReason =
  'blurry' | 'wrong_organ' | 'wrong_species' | 'duplicate' | 'irrelevant' | 'manual';

/** One reference image in the admin curation view (includes deselected ones). */
export interface CurationImage extends ReferenceImage {
  id: number;
  is_active: boolean;
  exclusion_reason?: string | null;
}

/** Admin curation listing for a species (all images, incl. deselected). */
export interface CurationImageList {
  species_key: string;
  count: number;
  active_count: number;
  images: CurationImage[];
}

/** Payload to deselect or re-include a reference image. */
export interface SetImageActiveRequest {
  is_active: boolean;
  reason?: ReferenceExclusionReason | null;
}

/** Result of toggling a reference image's active flag. */
export interface SetImageActiveResponse {
  species_key: string;
  id: number;
  is_active: boolean;
}

export interface SpeciesCreate {
  scientific_name: string;
  common_names?: string[];
  family_key?: string | null;
  genus?: string;
  hardiness_zones?: string[];
  native_habitat?: string;
  growth_habit?: GrowthHabit;
  photosynthesis_type?: PhotosynthesisType | null;
  root_type?: RootType;
  allelopathy_score?: number;
  base_temp?: number;
  synonyms?: string[];
  taxonomic_authority?: string;
  taxonomic_status?: string;
  description?: string;
  sowing_indoor_weeks_before_last_frost?: number | null;
  sowing_outdoor_after_last_frost_days?: number | null;
  direct_sow_months?: number[];
  harvest_months?: number[];
  bloom_months?: number[];
  harvest_from_year?: number | null;
  bloom_from_year?: number | null;
  frost_sensitivity?: FrostTolerance | null;
  plant_category?: string | null;
  /** On update: omit to keep the stored plant type, send `null` to clear it. */
  kc_plant_type?: KcPlantType | null;
  harvest_pattern?: HarvestPattern | null;
  harvested_part?: HarvestedPart | null;
  climacteric?: ClimactericClass | null;
  propagation_configs?: PropagationConfig[];
  allows_harvest?: boolean;
  growing_periods?: GrowingPeriod[];
  container_suitable?: Suitability | null;
  recommended_container_volume_l?: string | null;
  min_container_depth_cm?: number | null;
  mature_height_cm?: string | null;
  mature_width_cm?: string | null;
  spacing_cm?: string | null;
  indoor_suitable?: Suitability | null;
  balcony_suitable?: Suitability | null;
  greenhouse_recommended?: boolean;
  support_required?: boolean;
  watering_guide?: WateringGuide | null;
  default_nutrient_plan_key?: string | null;
}

// Cultivars

export interface Cultivar {
  key: string;
  origin?: DataOrigin;
  name: string;
  species_key: string;
  breeder: string | null;
  breeding_year: number | null;
  traits: PlantTrait[];
  patent_status: string;
  seed_type: SeedType | null;
  days_to_maturity: number | null;
  dtm_reference: DtmReference | null;
  bearing_start_year_min: number | null;
  bearing_start_year_max: number | null;
  disease_resistances: string[];
  phase_watering_overrides: Record<string, number> | null;
  created_at: string | null;
  updated_at: string | null;
}

// Mirrors the backend `CultivarCreate`, which carries no `species_key` (#1114):
// the parent species is the URL path segment on every cultivar route.
export interface CultivarCreate {
  name: string;
  breeder?: string | null;
  breeding_year?: number | null;
  traits?: PlantTrait[];
  patent_status?: string;
  seed_type?: SeedType | null;
  days_to_maturity?: number | null;
  dtm_reference?: DtmReference | null;
  bearing_start_year_min?: number | null;
  bearing_start_year_max?: number | null;
  disease_resistances?: string[];
  phase_watering_overrides?: Record<string, number> | null;
}

// Sites

// Water config types

export interface TapWaterProfile {
  ec_ms: number;
  ph: number;
  alkalinity_ppm: number;
  gh_ppm: number;
  calcium_ppm: number;
  magnesium_ppm: number;
  chlorine_ppm: number;
  chloramine_ppm: number;
  measurement_date: string | null;
  source_note: string | null;
}

export interface RoWaterProfile {
  ec_ms: number;
  ph: number;
}

export interface SiteWaterConfig {
  has_ro_system: boolean;
  tap_water_profile?: TapWaterProfile | null;
  ro_water_profile?: RoWaterProfile | null;
}

export interface WaterSourceWarning {
  code: string;
  message: string;
  severity: string;
}

export type HardinessZoneSource = 'manual' | 'derived_gps' | 'derived_postal' | 'frostline_us';

/**
 * Where the sun classes of a site begin (REQ-053 GP-FR-164): the lower bound of each class in hours of direct
 * sun on the reference day; `deep_shade` is everything below `shade_min_hours`. Strictly descending, all > 0.
 */
export interface SunClassThresholds {
  full_sun_min_hours: number;
  partial_shade_min_hours: number;
  shade_min_hours: number;
  reference_month: number;
  reference_day: number;
}

/** How wide a bed may be before it is out of reach, metres (REQ-053 GP-FR-166); one side never above both. */
export interface ReachThresholds {
  both_sides_m: number;
  one_side_m: number;
  /** How close a `path` object must come to a bed edge to make that side reachable, 0-1 m (#2703; default 0.3). */
  path_access_max_distance_m: number;
}

/** How close a window must be to a location for "Aus Fenster vorschlagen", metres (GP-FR-181); > 0, at most 10. */
export interface WindowThresholds {
  suggestion_radius_m: number;
}

/** The plan part of `GET /sites/{key}` (`SitePlanSchema`); the boundary and the editor read the plan route. */
export interface SitePlanSettings {
  north_angle_deg: number;
  /** The plan's snap grid in metres (GP-FR-011). */
  default_grid_m: number;
  adjacency_factor: number;
  plan_revision: number;
  plan_updated_at?: string | null;
}

/** `manual` = entered on the site, `zone` = reference value of its hardiness zone. */
export type FrostDateSource = 'manual' | 'zone';

export interface Site {
  key: string;
  name: string;
  type: SiteType;
  gps_coordinates: [number, number] | null;
  climate_zone: string;
  total_area_m2: number;
  timezone: string;
  water_config?: SiteWaterConfig | null;
  water_config_warnings?: WaterSourceWarning[];
  last_frost_date_avg: string | null;
  first_frost_date_avg: string | null;
  eisheilige_date: string | null;
  /** Origin of the two dates above; `null` = no date, or stored before origins were recorded (#3467). */
  last_frost_date_source?: FrostDateSource | null;
  first_frost_date_source?: FrostDateSource | null;
  hardiness_zone?: string | null;
  hardiness_zone_source?: HardinessZoneSource;
  hardiness_zone_resolved_at?: string | null;
  mean_annual_minimum_c?: number | null;
  /** The effective values: stored ones, else the defaults (WP 8.24). Absent from an older backend. */
  sun_class_thresholds?: SunClassThresholds;
  reach_thresholds?: ReachThresholds;
  /** The effective window radius (WP 10.7); absent from an older backend. */
  window_thresholds?: WindowThresholds;
  /** The garden plan's settings (REQ-053 §20.2); `null`/absent = a site without a garden plan. */
  plan?: SitePlanSettings | null;
  /**
   * REQ-037 v1.6 (F-29): the site default of the soil-water store capacity in mm per dm of root zone (1-30);
   * `null` = none set. Absent from an older backend.
   */
  soil_water_capacity_default_mm_per_dm?: number | null;
  created_at: string | null;
  updated_at: string | null;
}

/** One canonical USDA hardiness zone (global reference data). */
export interface HardinessZoneCatalogEntry {
  zone: string;
  zone_number: number;
  subzone: string;
  temp_min_c: number;
  temp_max_c: number;
  temp_min_f: number;
  temp_max_f: number;
  description_de: string;
  representative_regions_de: string[];
  typical_last_frost_md?: string | null;
  typical_first_frost_md?: string | null;
}

/** A site's resolved hardiness zone plus the matching catalog entry (REQ-039/041). */
export interface SiteHardinessResponse {
  site_key: string;
  hardiness_zone: string | null;
  hardiness_zone_source: HardinessZoneSource;
  hardiness_zone_resolved_at: string | null;
  mean_annual_minimum_c: number | null;
  last_frost_date_avg: string | null;
  first_frost_date_avg: string | null;
  zone: HardinessZoneCatalogEntry | null;
}

export interface SiteCreate {
  name: string;
  type?: SiteType;
  gps_coordinates?: [number, number] | null;
  /**
   * On an edit an omitted key keeps the stored text. `''` clears the zone when it is a change or comes with
   * `hardiness_zone: null`; free text never becomes a zone (#3517).
   */
  climate_zone?: string;
  /** A chosen zone: stored with the source `manual`. Omitted keeps the stored one (#3517). */
  hardiness_zone?: string | null;
  total_area_m2?: number;
  timezone?: string;
  water_config?: SiteWaterConfig | null;
  /** Frost dates: day and month count. An omitted key keeps the stored date, `null` clears it (#3467). */
  last_frost_date_avg?: string | null;
  first_frost_date_avg?: string | null;
  eisheilige_date?: string | null;
  /** Omitted or `null` keeps the stored values on an edit (WP 8.24). */
  sun_class_thresholds?: SunClassThresholds | null;
  reach_thresholds?: ReachThresholds | null;
  window_thresholds?: WindowThresholds | null;
  /**
   * REQ-037 v1.6 (F-29), lead only: a number sets the default, `null` clears it, an omitted key keeps the stored
   * value. A non-lead body that changes it answers 403.
   */
  soil_water_capacity_default_mm_per_dm?: number | null;
}

// Locations

export interface Location {
  key: string;
  name: string;
  site_key: string;
  parent_location_key: string | null;
  location_type_key: string;
  depth: number;
  path: string;
  area_m2: number;
  orientation: Orientation | null;
  light_type: LightType;
  irrigation_system: IrrigationSystem;
  lights_on: string | null;
  lights_off: string | null;
  use_dynamic_sunrise: boolean;
  frost_exposed: boolean | null;
  /**
   * REQ-037 v1.6 (F-29): whether rain counts here in the irrigation demand; `null` = the default of the site
   * type (outdoor counts, every other type does not). Absent from an older backend.
   */
  rain_exposed?: boolean | null;
  tank_key: string | null;
  /** W-016.8: the location's own neighbourhood factor; `null` = the site's applies. Absent from an older backend. */
  adjacency_factor?: number | null;
  /** W-016.2/3: lamp height, canopy distance, fixture footprint - stored for a later light model. */
  lighting?: LocationLighting | null;
  created_at: string | null;
  updated_at: string | null;
}

/** The artificial light of a tent or shelf level (W-016.2/3); every value optional, nothing computed from it yet. */
export interface LocationLighting {
  lamp_height_cm?: number | null;
  canopy_distance_cm?: number | null;
  /** The fixture's footprint in the location's bed frame (rect, circle or polygon); set through the API only. */
  fixture_geometry?: Record<string, unknown> | null;
}

export interface LocationCreate {
  name: string;
  site_key: string;
  parent_location_key?: string | null;
  location_type_key?: string;
  area_m2: number;
  orientation?: Orientation | null;
  light_type?: LightType;
  irrigation_system?: IrrigationSystem;
  lights_on?: string | null;
  lights_off?: string | null;
  use_dynamic_sunrise?: boolean;
  frost_exposed?: boolean | null;
  /** REQ-037 v1.6 (F-29), lead only: `null` = the site type's default; an omitted key keeps the stored value. */
  rain_exposed?: boolean | null;
  tank_key?: string | null;
}

export interface LocationTreeNode {
  key: string;
  name: string;
  location_type_key: string;
  depth: number;
  parent_location_key: string | null;
  slot_count: number;
  active_plant_count: number;
  tank_name: string | null;
  children: LocationTreeNode[];
}

export interface LocationType {
  key: string;
  name: string;
  name_en: string | null;
  icon: string | null;
  is_indoor: boolean;
  /** REQ-053 GP-FR-040: a bed type (bed, raised_bed, planter, greenhouse_bed, cold_frame). */
  is_bed: boolean;
  /** REQ-053 §9.2a: may carry a geometry with slot layout (every bed type plus tent, shelf). */
  supports_layout: boolean;
  is_system: boolean;
  sort_order: number;
  description: string | null;
}

// Slots

export interface Slot {
  key: string;
  slot_id: string;
  location_key: string;
  capacity_plants: number;
  currently_occupied: boolean;
  last_sanitization: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SlotCreate {
  slot_id: string;
  location_key: string;
  capacity_plants?: number;
}

// Substrates

export interface MixComponent {
  substrate_key: string;
  fraction: number;
}

export interface Substrate {
  key: string;
  type: SubstrateType;
  brand: string | null;
  name_de: string;
  name_en: string;
  is_mix: boolean;
  mix_components: MixComponent[];
  ph_base: number;
  ec_base_ms: number;
  water_retention: WaterRetention;
  /**
   * Air-filled porosity at container capacity, or `null` where the field does not
   * apply — `Hydrokultur (kein Substrat)` has no pore space to describe (#1175).
   * `null` is "not applicable", never "unknown" and never zero.
   */
  air_porosity_percent: number | null;
  composition: Record<string, number>;
  /**
   * Amendments the product contains, named without a quantity (#1175). Lime and
   * trace elements are dosed at single-digit kg/m³ and cannot sit in the
   * normalised `composition` vector, where they read as real volume proportions.
   */
  additives: string[];
  /** A soil conditioner rather than a growing medium — not something to plant in. */
  is_amendment: boolean;
  buffer_capacity: BufferCapacity;
  reusable: boolean;
  max_reuse_cycles: number;
  water_holding_capacity_percent: number | null;
  easily_available_water_percent: number | null;
  cec_meq_per_100cm3: number | null;
  particle_size_mm: number | null;
  bulk_density_g_per_l: number | null;
  irrigation_strategy: IrrigationStrategy | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SubstrateMixRequest {
  name_de: string;
  name_en: string;
  components: MixComponent[];
}

export interface SubstrateCreate {
  type?: SubstrateType;
  brand?: string | null;
  name_de?: string;
  name_en?: string;
  ph_base?: number;
  ec_base_ms?: number;
  water_retention?: WaterRetention;
  air_porosity_percent?: number | null;
  composition?: Record<string, number>;
  additives?: string[];
  is_amendment?: boolean;
  buffer_capacity?: BufferCapacity;
  reusable?: boolean;
  max_reuse_cycles?: number;
}

// Batches

export interface Batch {
  key: string;
  batch_id: string;
  substrate_key: string;
  volume_liters: number;
  mixed_on: string;
  last_amended: string | null;
  cycles_used: number;
  ph_current: number | null;
  ec_current_ms: number | null;
  temperature_c: number | null;
  ph_history: number[];
  ec_history: number[];
  created_at: string | null;
  updated_at: string | null;
}

export interface BatchCreate {
  batch_id: string;
  substrate_key: string;
  volume_liters: number;
  mixed_on: string;
}

export interface ReusabilityResponse {
  can_reuse: boolean;
  treatments: string[];
}

// Plant Instances

/** Denormalized species fields embedded in plant responses for readable labels. */
export interface PlantSpeciesSummary {
  scientific_name: string;
  common_names: string[];
  /** Language code -> names in preference order (REQ-001, #2902). Display via
   * `getLocalizedCommonName` (UI language -> `de` -> scientific name), never `common_names[0]`. */
  common_names_i18n?: CommonNamesI18n;
}

/** Denormalized cultivar fields embedded in plant responses for readable labels. */
export interface PlantCultivarSummary {
  name: string;
}

/** The slot fields a plant row is labelled with (`SlotSummary`, #3015). */
export interface PlantSlotSummary {
  slot_id: string;
  location_key: string;
}

export interface PlantInstance {
  key: string;
  instance_id: string;
  species_key: string;
  cultivar_key: string | null;
  site_key: string | null;
  location_key: string | null;
  slot_key: string | null;
  substrate_batch_key: string | null;
  substrate_key: string | null;
  plant_name: string | null;
  planted_on: string;
  removed_on: string | null;
  termination_type: TerminationType | null;
  termination_cause: TerminationCause | null;
  /** Where the cause of a `died` loss sat (#2888); null = no class (legacy data, bulk bed clear). */
  failure_cause_class?: FailureCauseClass | null;
  /** Pathogen named for a soil-borne loss, from the soil-hazard list. */
  failure_pathogen?: SoilHazard | null;
  /** Whether the named pathogen was confirmed; null when none was named. */
  failure_pathogen_confirmed?: boolean | null;
  /** Who confirmed the pathogen; null unless confirmed. */
  failure_pathogen_source?: PathogenConfirmationSource | null;
  current_phase: string;
  current_phase_key: string | null;
  current_phase_started_at: string | null;
  container_volume_liters: number | null;
  substrate_type_override: SubstrateType | null;
  /**
   * Per-instance cultivation cycle override (ADR-006 E1, #565). null/absent = "same as
   * the species". The practised cycle axis (#297): overrides the species default for the
   * season/overwintering and cycle-restart decisions; the botanical cycle stays species-fixed.
   */
  cultivation_cycle_type?: CycleType | null;
  species: PlantSpeciesSummary | null;
  cultivar: PlantCultivarSummary | null;
  /** Key of the mother instance this pup descended from via clonal continuation (D10, REQ-017). */
  mother_key: string | null;
  /**
   * The slot `slot_key` names (#3015). Sent by the list route only, for a slot of the tenant; `null` or absent
   * means "no slot, or not resolved here" - `getSlot` answers it for one plant.
   */
  slot?: PlantSlotSummary | null;
  /**
   * The planting runs the plant is attached to, newest first (#3015). Sent by the list route only; `null` or
   * absent elsewhere means "not resolved here", not "no run".
   */
  planting_runs?: PlantRunSummary[] | null;
  created_at: string | null;
  updated_at: string | null;
}

/** One location of the tenant for a picker or a name map (`GET /locations/options`, #3015). */
export interface LocationOption {
  key: string;
  name: string;
  site_key: string;
  parent_location_key: string | null;
  area_m2: number | null;
}

/** A compact reference to a planting run a plant belongs to (`PlantRunSummaryResponse`). */
export interface PlantRunSummary {
  key: string;
  name: string;
  status: string;
}

/** How a plant instance's lifecycle ended (REQ-003 E5). */
export type TerminationType = 'harvested' | 'senesced' | 'died' | 'cancelled';

/** Cause of an unplanned loss — only valid together with type='died' (REQ-003 E5). */
export type TerminationCause =
  | 'disease'
  | 'pest'
  | 'frost'
  | 'heat'
  | 'drought'
  | 'waterlogging'
  | 'neglect'
  | 'mechanical'
  | 'bolting'
  | 'unknown';

/** Where the cause of an unplanned loss sat (REQ-003 E5 v2.23, #2888). */
export type FailureCauseClass =
  | 'abiotic'
  | 'pest_foliar'
  | 'pest_soil'
  | 'disease_soil'
  | 'disease_foliar'
  | 'mechanical'
  | 'unknown';

/** Persistent soil hazard of a bed (REQ-054 §5.2); also the pathogens a soil-borne loss may name. */
export type SoilHazard =
  | 'clubroot'
  | 'cyst_nematode'
  | 'root_knot_nematode'
  | 'white_rot'
  | 'pea_root_rot'
  | 'sclerotinia'
  | 'verticillium'
  | 'juglone';

/** Who confirmed the pathogen of a soil-borne loss (REQ-053 §11.3a). */
export type PathogenConfirmationSource = 'lab_test' | 'advisory_service' | 'clear_symptoms';

/**
 * The answer of `POST /plant-instances/{key}/remove` (#2888 F-20): the ended plant plus what the app proposes after a
 * soil-borne loss - `offer` (take the confirmed pathogen over into the bed, written only on confirmation) or
 * `clean_system` (hydroponics); `null` otherwise.
 */
export interface RemovedPlantInstance extends PlantInstance {
  soil_hazard_follow_up?: {
    kind: 'offer' | 'clean_system';
    location_key: string;
    hazard?: SoilHazard | null;
    confirmed_at?: string | null;
    source?: PathogenConfirmationSource | null;
  } | null;
}

/** Optional body for POST /{key}/remove — classifies how the lifecycle ended. */
export interface RemovePlantRequest {
  termination_type?: TerminationType | null;
  termination_cause?: TerminationCause | null;
  failure_cause_class?: FailureCauseClass | null;
  failure_pathogen?: SoilHazard | null;
  failure_pathogen_confirmed?: boolean | null;
  failure_pathogen_source?: PathogenConfirmationSource | null;
}

/** One row of the cause-class pre-fill table, resolved for one plant (`GET /{key}/termination-options`). */
export interface FailureCauseRule {
  termination_cause: TerminationCause;
  /** null = no pre-fill, the gardener must choose (disease, pest). */
  prefill: FailureCauseClass | null;
  choices: FailureCauseClass[];
  asks_wilt_follow_up: boolean;
}

/** What the termination dialog offers for one plant (REQ-003 E5/E6, REQ-053 §11.3a, #2888). */
export interface TerminationOptions {
  suggested_cause: TerminationCause | null;
  wilt_prone_family: boolean;
  rules: FailureCauseRule[];
  wilt_follow_up_class: FailureCauseClass;
  pathogen_classes: FailureCauseClass[];
  pathogens: SoilHazard[];
  confirmation_sources: PathogenConfirmationSource[];
}

export interface TerminationTypeCount {
  termination_type: TerminationType;
  count: number;
}

export interface TerminationCauseCount {
  termination_cause: TerminationCause;
  count: number;
}

export interface PhaseLossCount {
  phase_name: string;
  count: number;
}

/** Survival-rate / failure-cause analytics for the tenant (REQ-003 G1). */
export interface SurvivalStats {
  total: number;
  terminated: number;
  active: number;
  died: number;
  survived: number;
  survival_rate: number;
  by_termination_type: TerminationTypeCount[];
  by_termination_cause: TerminationCauseCount[];
  loss_by_phase: PhaseLossCount[];
}

export interface PlantInstanceCreate {
  instance_id: string;
  species_key: string;
  cultivar_key?: string | null;
  site_key?: string | null;
  location_key?: string | null;
  slot_key?: string | null;
  substrate_batch_key?: string | null;
  substrate_key?: string | null;
  plant_name?: string | null;
  planted_on: string;
  current_phase_key?: string | null;
  container_volume_liters?: number | null;
  substrate_type_override?: SubstrateType | null;
  /** Per-instance cultivation cycle override (ADR-006 E1, #565). null/omitted = "same as the species". */
  cultivation_cycle_type?: CycleType | null;
}

export interface ValidatePlantingResponse {
  valid: boolean;
  warnings: string[];
  benefits: string[];
}

// Phase Control

export interface CurrentPhaseResponse {
  phase: string;
  phase_key: string | null;
  days_in_phase: number;
  next_phase: string | null;
  cycle_type: CycleType | null;
  cycle_number: number;
  has_harvest_phase: boolean;
  /** The plant stands off the linear path (premature bolting, REQ-003 E6). */
  is_off_path?: boolean;
  /** The day the harvest is expected to open (`YYYY-MM-DD`, #3433); `null` when there is no single day to name. */
  expected_harvest_date?: string | null;
  /** The plant stands in a phase whose harvest has opened. `false` with a past date: the phase change is due. */
  is_harvest_open?: boolean;
}

export interface PhaseHistoryEntry {
  key: string;
  phase_name: string;
  entered_at: string;
  exited_at: string | null;
  actual_duration_days: number | null;
  transition_reason: string;
  performance_score: number | null;
  /** Set on the entry of an undone planting-run transition (REQ-013 §4.3b); listed only on request. */
  undone_at?: string | null;
}

export interface TransitionRequest {
  target_phase_key: string;
  reason?: string;
  force?: boolean;
}

// Growth Phases

export interface GrowthPhase {
  key: string;
  name: string;
  display_name: string;
  description: string;
  lifecycle_key: string;
  typical_duration_days: number;
  sequence_order: number;
  is_terminal: boolean;
  allows_harvest: boolean;
  stress_tolerance: StressTolerance;
  watering_interval_days: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface GrowthPhaseCreate {
  name: string;
  display_name?: string;
  description?: string;
  lifecycle_key: string;
  typical_duration_days: number;
  sequence_order: number;
  is_terminal?: boolean;
  allows_harvest?: boolean;
  stress_tolerance?: StressTolerance;
  watering_interval_days?: number | null;
}

// Lifecycle Config

export interface LifecycleConfig {
  key: string;
  species_key: string;
  cycle_type: CycleType;
  cultivation_cycle_type: CycleType | null;
  flowering_strategy: FloweringStrategy | null;
  /** REQ-003 E4 — growth determinacy (orthogonal to lifespan/flowering). Optional
   * for backward compatibility with pre-field API responses. */
  growth_determinacy?: GrowthDeterminacy | null;
  typical_lifespan_years: number | null;
  dormancy_required: boolean;
  vernalization_required: boolean;
  vernalization_min_days: number | null;
  photoperiod_type: PhotoperiodType;
  critical_day_length_hours: number | null;
  phase_sequence_key: string | null;
  /** Derived read-only flag — species is cultivated as a (tender) annual
   * (cultivation_cycle_type === 'annual' while the botanical cycle_type is not).
   * Computed server-side; never sent on create/update. */
  grown_as_annual: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface LifecycleConfigCreate {
  species_key: string;
  cycle_type?: CycleType;
  cultivation_cycle_type?: CycleType | null;
  flowering_strategy?: FloweringStrategy | null;
  growth_determinacy?: GrowthDeterminacy | null;
  typical_lifespan_years?: number | null;
  dormancy_required?: boolean;
  vernalization_required?: boolean;
  vernalization_min_days?: number | null;
  photoperiod_type?: PhotoperiodType;
  critical_day_length_hours?: number | null;
}

// Profiles

/**
 * Where a profile's `photoperiod_hours` came from (#2857, REQ-003): `sourced` = Steckbrief or entered by a person,
 * `generated` = the generator's phase-name table, `default` = fallback nobody chose. Set by the server only.
 */
export type PhotoperiodSource = 'sourced' | 'generated' | 'default';

export interface RequirementProfile {
  key: string;
  phase_key: string;
  light_ppfd_target: number;
  photoperiod_hours: number;
  /** `null` = stored before the provenance existed (origin unknown). Absent from create/update bodies. */
  photoperiod_source?: PhotoperiodSource | null;
  light_spectrum: Record<string, number>;
  temperature_day_c: number;
  temperature_night_c: number;
  humidity_day_percent: number;
  humidity_night_percent: number;
  /** `null` = the phase has no VPD target (e.g. a dormant tuber, #3417) — not 0 and not the default. */
  vpd_target_kpa: number | null;
  co2_ppm: number | null;
  /** `null` = the phase is not watered (e.g. dry storage). */
  irrigation_frequency_days: number | null;
  irrigation_volume_ml_per_plant: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface RequirementProfileCreate {
  phase_key: string;
  light_ppfd_target?: number;
  photoperiod_hours?: number;
  light_spectrum?: Record<string, number>;
  temperature_day_c?: number;
  temperature_night_c?: number;
  humidity_day_percent?: number;
  humidity_night_percent?: number;
  vpd_target_kpa?: number | null;
  co2_ppm?: number | null;
  irrigation_frequency_days?: number | null;
  irrigation_volume_ml_per_plant?: number;
}

export interface NutrientProfile {
  key: string;
  phase_key: string;
  npk_ratio: [number, number, number];
  target_ec_ms: number;
  target_ph: number;
  calcium_ppm: number | null;
  magnesium_ppm: number | null;
  micro_nutrients: Record<string, number>;
  /** REQ-003 E8: whether this phase is fed at all (false for flush/rest — 0:0:0). */
  feed?: boolean;
  /** REQ-003 E8: whether the phase target pH keeps micronutrients available (pH gating). */
  micros_available?: boolean;
  /** Human-readable pH / micronutrient-availability guidance from the resolver. */
  ph_note?: string;
  created_at: string | null;
  updated_at: string | null;
}

/** The climate and light targets a garden can set itself, in display order (REQ-003 §3a, #3460). */
export type PhaseTargetName =
  | 'light_ppfd_target'
  | 'photoperiod_hours'
  | 'temperature_day_c'
  | 'temperature_night_c'
  | 'humidity_day_percent'
  | 'humidity_night_percent'
  | 'vpd_target_kpa'
  | 'co2_ppm';

/**
 * Where a target comes from: `garden` = own value, `climate` = the VPD the garden's own temperature or humidity gives
 * because it is lower than the catalogue's target, `none` = nobody states one.
 */
export type PhaseTargetSource = 'garden' | 'catalogue' | 'climate' | 'none';

export interface PhaseTarget {
  /** The value that applies; `null` = there is no target. */
  value: number | null;
  catalogue_value: number | null;
  source: PhaseTargetSource;
}

export interface PhaseTargetNote {
  code: 'far_from_catalogue' | 'night_not_cooler' | 'vpd_mismatch';
  field: PhaseTargetName;
  value: number;
  reference_value: number;
  /** `vpd_mismatch` only: the day humidity that reaches the target; `null` = none does. */
  matching_humidity_percent: number | null;
}

/** The targets of one phase of a species as they apply in the garden. */
export interface GardenPhaseTargets {
  species_key: string;
  phase_name: string;
  /** `false` = the species no longer has the phase: own values have no effect and can only be reset. */
  phase_exists: boolean;
  has_catalogue_profile: boolean;
  has_own_values: boolean;
  targets: Record<PhaseTargetName, PhaseTarget>;
  notes: PhaseTargetNote[];
}

/** Own targets to change: a field left out keeps its state, `null` resets it to the catalogue. */
export type GardenPhaseTargetsUpdate = Partial<Record<PhaseTargetName, number | null>> & {
  no_vpd_target?: true | null;
};

/**
 * The targets for the phase a plant stands in (#3477), the garden's own values applied; a `null` profile = the
 * catalogue has no value. `climate` is `null` when the plant has no phase.
 */
export interface PhaseTargets {
  phase: string;
  phase_key: string | null;
  growth_phase_key: string | null;
  requirement_profile: RequirementProfile | null;
  climate: GardenPhaseTargets | null;
  nutrient_profile: NutrientProfile | null;
}

export interface NutrientProfileCreate {
  phase_key: string;
  npk_ratio?: [number, number, number];
  target_ec_ms?: number;
  target_ph?: number;
  calcium_ppm?: number | null;
  magnesium_ppm?: number | null;
  micro_nutrients?: Record<string, number>;
}

// Companion Planting

export interface CompatibleSpecies {
  species_key: string;
  scientific_name: string | null;
  /** Flat all-language common-name list; its order carries no language meaning. */
  common_names: string[];
  /** Language code -> names in preference order (REQ-001, #2902). Display via
   * `getLocalizedCommonName` (UI language -> `de` -> scientific name), never `common_names[0]`. */
  common_names_i18n?: CommonNamesI18n;
  score: number;
}

export interface IncompatibleSpecies {
  species_key: string;
  scientific_name: string | null;
  /** Flat all-language common-name list; its order carries no language meaning. */
  common_names: string[];
  /** Language code -> names in preference order (REQ-001, #2902). Display via
   * `getLocalizedCommonName` (UI language -> `de` -> scientific name), never `common_names[0]`. */
  common_names_i18n?: CommonNamesI18n;
  reason: string;
}

export interface SpeciesCompanionCounts {
  compatible: number;
  incompatible: number;
}

/** Whole-catalogue aggregate keyed by species_key (GET /companion-planting/counts). */
export type CompanionCountsMap = Record<string, SpeciesCompanionCounts>;

export interface CompatibilitySet {
  from_species_key: string;
  to_species_key: string;
  score?: number;
}

export interface IncompatibilitySet {
  from_species_key: string;
  to_species_key: string;
  reason?: string;
}

// Crop Rotation

export interface RotationSuccessor {
  family_key: string;
  name: string | null;
  /** German family common name (e.g. "Nachtschattengewächse"); UI leads with it. */
  common_name_de: string;
  common_name_en: string;
  /** Raw rotation-category code (e.g. "legume"); UI maps it to a translated label. */
  rotation_category: string;
  wait_years: number;
  benefit_score: number;
  benefit_reason: string;
}

export interface RotationSuccessorSet {
  from_family_key: string;
  to_family_key: string;
  wait_years?: number;
  benefit_score?: number;
  benefit_reason?: string;
}

/** Whole-catalogue aggregate keyed by family_key (GET /crop-rotation/counts):
 *  the number of curated rotation successors per botanical family. */
export type RotationCountsMap = Record<string, number>;

// Family Relationships

export interface PestRisk {
  family_key: string;
  name: string | null;
  shared_pests: string[];
  shared_diseases: string[];
  risk_level: string;
}

export interface FamilyCompatible {
  family_key: string;
  name: string | null;
  benefit_type: string;
  compatibility_score: number;
  notes: string;
}

export interface FamilyIncompatible {
  family_key: string;
  name: string | null;
  reason: string;
  severity: string;
}

// Companion Planting Recommendations

export interface CompanionRecommendation {
  species_key: string;
  scientific_name: string | null;
  score: number;
  match_level: 'species' | 'family';
  benefit_type?: string;
}

export interface CompanionRecommendationResponse {
  matches: CompanionRecommendation[];
  match_level: 'species' | 'family';
}

// Vernalization

export interface VernalizationRequest {
  cold_days_accumulated: number;
  required_min_days: number;
}

export interface VernalizationResponse {
  progress_percent: number;
  days_remaining: number;
  is_complete: boolean;
}

// Calculations

export interface VPDRequest {
  temp_c: number;
  humidity_percent: number;
  phase?: string;
}

export interface VPDResponse {
  vpd_kpa: number;
  status: string;
  recommendation: string;
}

export interface GDDRequest {
  daily_temps: [number, number][];
  base_temp_c?: number;
}

export interface GDDResponse {
  accumulated_gdd: number;
  days_counted: number;
}

export interface PhotoperiodTransitionRequest {
  current_hours: number;
  target_hours: number;
  transition_days?: number;
  ppfd?: number;
  lights_on_time?: string;
}

export interface PhotoperiodScheduleEntry {
  day: number;
  photoperiod_hours: number;
  lights_on: string;
  lights_off: string;
  dli: number;
}

export interface SunTimesRequest {
  latitude: number;
  longitude: number;
  date: string;
  timezone?: string;
}

export interface SunTimesResponse {
  date: string;
  sunrise: string;
  sunset: string;
  dawn: string;
  dusk: string;
  day_length_hours: number;
}

export interface SlotCapacityRequest {
  area_m2: number;
  plant_spacing_cm: number;
}

export interface SlotCapacityResponse {
  max_capacity: number;
  optimal_range: [number, number];
  plants_per_m2: number;
}

// Planting Runs (REQ-013)

export interface PlantingRunEntry {
  key: string;
  run_key: string;
  species_key: string;
  cultivar_key: string | null;
  quantity: number;
  id_prefix: string;
  spacing_cm: number | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface PlantingRunEntryCreate {
  species_key: string;
  cultivar_key?: string | null;
  quantity: number;
  id_prefix: string;
  spacing_cm?: number | null;
  notes?: string | null;
  // REQ-053 GP-FR-060 - the layout of the entry in the bed.
  row_spacing_cm?: number | null;
  row_direction?: 'along_length' | 'along_width' | null;
  edge_margin_along_cm?: number | null;
  edge_margin_across_cm?: number | null;
  layout_strategy?: 'grid' | 'rows' | 'triangular' | 'zone' | 'free' | null;
  row_assignment?: number[] | null;
}

/**
 * REQ-050 §2.2 — analysis state of a single diary entry.
 *
 * `none` is a real, stored value; entries written before REQ-050 carry no
 * attribute at all and the backend reads those as `none` (AK-26), so the client
 * never has to treat "missing" as a sixth case.
 */
export type DiaryAnalysisState = 'none' | 'requested' | 'in_progress' | 'completed' | 'failed';

/** REQ-050 §5 — one finding of an AI analysis. */
export interface DiaryFinding {
  label: string;
  /** Model confidence, 0.0–1.0. Never rendered as a bare percentage (AK-30). */
  confidence: number;
  rationale: string;
}

/** REQ-050 §5 — the single, most recent analysis result stored on an entry. */
export interface DiaryAnalysis {
  summary: string;
  findings: DiaryFinding[];
  recommended_actions: string[];
  /** Which photos actually went into the analysis (subset of `photo_refs`). */
  analyzed_photo_ids: string[];
  model: string;
  recipe_version: string;
  analyzed_at: string;
  /** Set server-side, never by the agent (§4.5). Always displayed (AK-20). */
  disclaimer: string;
}

/**
 * REQ-013 §2.3a — which level of the REQ-005 fallback chain answered a reading.
 *
 * Not the same question as `source`: `origin` says how *close to the plant* the
 * value was measured, `source` says how it was produced. There is no `slot`
 * level — a sensor cannot be attached to a slot.
 */
export type DiaryEnvironmentOrigin = 'location' | 'site' | 'weather';

/**
 * REQ-013 §2.3a — what an empty `environment` list *means*.
 *
 * The list alone is ambiguous, and the four empty cases are different
 * statements: only `no_source` says something about the garden.
 */
export type DiaryEnvironmentStatus =
  /** No capture ran — an entry from before the feature, or the switch is off. */
  | 'not_attempted'
  /** The author declined the snapshot when creating the entry. */
  | 'opted_out'
  /** The chain ran cleanly and produced at least one reading. */
  | 'captured'
  /** The chain ran cleanly; nothing measures this plant. */
  | 'no_source'
  /** The chain was cut short. A non-empty list here is a *partial* snapshot. */
  | 'unavailable';

/**
 * REQ-013 §2.3a — one machine-read value of an entry's environment snapshot.
 *
 * Read-only everywhere. Editing an automatic value is deliberately not offered:
 * a corrected sensor reading is a manual measurement and belongs in
 * `measurements`, which is the field that carries no provenance precisely
 * because a human wrote it.
 */
export interface DiaryEnvironmentReading {
  metric_type: string;
  value: number;
  unit: string | null;
  /** REQ-005 §2 provenance, or the weather adapter's name for `origin: weather`. */
  source: string;
  /** When the reading was **measured** — regularly older than `created_at`. */
  measured_at: string;
  sensor_key: string | null;
  origin: DiaryEnvironmentOrigin;
}

/** Response of `GET /plant-instances/{key}/environment` — the create preview. */
export interface PlantEnvironmentPreview {
  plant_key: string;
  readings: DiaryEnvironmentReading[];
  captured_at: string | null;
  environment_status: DiaryEnvironmentStatus;
}

/**
 * A plant diary entry as returned by the standalone diary endpoints
 * (`/t/{slug}/plant-instances/{key}/diary`, REQ-013 §4.7 + REQ-050 §5).
 *
 * Mirrors `DiaryEntryResponse` in
 * `src/backend/app/api/v1/planting_runs/diary_schemas.py` field for field.
 * The previous shape of this (never-used) interface carried a `tenant_key` the
 * response does not expose, made `created_at`/`updated_at` nullable although the
 * response requires them, and predated all eight REQ-050 analysis fields.
 */
export interface PlantDiaryEntry {
  key: string;
  plant_key: string;
  entry_type: DiaryEntryType;
  /** Only a milestone carries one. */
  milestone_kind?: MilestoneKind | null;
  title: string | null;
  text: string;
  photo_refs: string[];
  tags: string[];
  measurements: Record<string, unknown> | null;
  created_by: string;
  created_at: string;
  updated_at: string;

  /**
   * REQ-013 §2.3a — the machine-read conditions at the moment the entry was
   * created, resolved server-side from the plant's location.
   *
   * Strictly separate from {@link PlantDiaryEntry.measurements}: that dict is
   * the grower's own, free-form and unprovenanced. Merging the two would make it
   * impossible to tell afterwards what a human measured and what a machine
   * reported — which is the only thing that makes either readable as evidence.
   */
  environment: DiaryEnvironmentReading[];
  /** When the capture ran. `null` when none ran (`not_attempted`/`opted_out`). */
  environment_captured_at: string | null;
  /** What an empty `environment` means — never derive it from the list length. */
  environment_status: DiaryEnvironmentStatus;

  // REQ-050 §5 — read-only projection of the analysis state machine. None of
  // these may be sent back through create/update; every transition has its own
  // guarded endpoint.

  /**
   * The state to **display**, corrected server-side: an entry whose agent lease
   * ran out reads as `requested`, not `in_progress`, because it is back in the
   * work queue (AK-06). The same correction the overview row carries — the two
   * views of one entry answer identically, so the client never re-derives it
   * from `analysis_lease_expires_at`.
   */
  analysis_state: DiaryAnalysisState;
  analysis_requested_at: string | null;
  analysis_requested_by: string | null;
  analysis_claimed_at: string | null;
  analysis_claimed_by: string | null;
  analysis_lease_expires_at: string | null;
  analysis: DiaryAnalysis | null;
  analysis_error: string | null;

  /**
   * §7.2 evaluated server-side from role, authorship, consent and operating
   * mode (AK-18a) — for the user of *this* request and *this* entry, so one
   * listing legitimately mixes `true` and `false` rows.
   *
   * A display aid only: marking re-evaluates the identical rule and answers 403
   * regardless of what the client believed.
   */
  can_request_analysis: boolean;
}

/** POST body for a new diary entry (`DiaryEntryCreateRequest`). */
export interface PlantDiaryEntryCreate {
  entry_type: DiaryEntryType;
  /** Only with `entry_type: 'milestone'`; the server answers 422 otherwise. */
  milestone_kind?: MilestoneKind | null;
  title?: string | null;
  text: string;
  photo_refs?: string[];
  tags?: string[];
  measurements?: Record<string, unknown> | null;
  /**
   * REQ-013 §2.3a — whether the server should capture the environment snapshot.
   * Defaults to `true` server-side.
   *
   * The readings themselves are **not** part of this body and never will be: a
   * value the client can write is a value the client can invent, and this one is
   * meant to be evidence. This flag says whether to look, not what to store.
   */
  capture_environment?: boolean;
}

/** PUT body for an existing diary entry (`DiaryEntryUpdateRequest`). */
export interface PlantDiaryEntryUpdate {
  entry_type?: DiaryEntryType;
  /** `null` clears it; the server clears it itself when the entry stops being a milestone. */
  milestone_kind?: MilestoneKind | null;
  title?: string | null;
  text?: string;
  photo_refs?: string[];
  tags?: string[];
  measurements?: Record<string, unknown> | null;
}

/**
 * REQ-051 §6.2 — one row of the tenant-wide diary overview.
 *
 * Deliberately slimmer than {@link PlantDiaryEntry}: it carries the analysis
 * *summary* but never `findings` or `recommended_actions` (AK-18). Both views
 * publish `can_request_analysis` and the lease-corrected `analysis_state`, from
 * the same server-side functions — a row and a full entry never disagree about
 * the same document.
 */
export interface DiaryOverviewItem {
  key: string;
  created_at: string | null;
  entry_type: DiaryEntryType;
  title: string | null;
  /** Server-side truncated beginning of `text` (max 200 chars). */
  excerpt: string;
  tags: string[];

  plant_key: string;
  plant_name: string | null;
  instance_id: string;
  species_name: string | null;

  photo_count: number;
  preview_photo_id: string | null;

  /**
   * The state to *display*: an entry whose agent lease ran out reads as
   * `requested` here even though it is stored as `in_progress`.
   */
  analysis_state: DiaryAnalysisState;
  analysis_summary: string | null;
  analysis_error: string | null;
  /**
   * When an agent claimed the entry — the *start* of the lease, not the end of
   * the run (`analyzed_at`). It belongs to the run this row's `analysis_state`
   * describes: a row whose lease ran out reads as `requested` and carries
   * `null` here, so a moment of claiming never appears next to "waiting for
   * analysis". The full lease (`analysis_claimed_by`,
   * `analysis_lease_expires_at`) is on the single-entry read.
   */
  analysis_claimed_at: string | null;
  analyzed_at: string | null;

  /**
   * §7.2 evaluated server-side from role, authorship, consent and operating
   * mode (AK-18a). A display aid only — marking re-evaluates the same rule and
   * answers 403 regardless of what the client believed.
   */
  can_request_analysis: boolean;
}

/** A page of the tenant-wide diary overview (REQ-051 §6.2). */
export interface DiaryOverviewResponse {
  items: DiaryOverviewItem[];
  /** Matches across all pages, independent of `limit`. */
  total: number;
  limit: number;
  offset: number;
}

export interface PhaseSummary {
  dominant_phase: string | null;
  dominant_phase_count: number;
  total_plant_count: number;
  all_phases: Record<string, number>;
}

export interface PhaseTimelineEntry {
  phase_key: string;
  phase_name: string;
  display_name: string;
  description?: string;
  sequence_order: number;
  typical_duration_days: number;
  status: 'completed' | 'current' | 'projected';
  actual_entered_at: string | null;
  actual_exited_at: string | null;
  actual_duration_days: number | null;
  projected_start: string | null;
  projected_end: string | null;
}

export interface SpeciesPhaseTimeline {
  species_key: string;
  species_name: string | null;
  lifecycle_key: string;
  cycle_type: CycleType | null;
  plant_count: number;
  phases: PhaseTimelineEntry[];
}

export interface PhaseHistoryDateUpdate {
  entered_at?: string;
  exited_at?: string;
}

/** Why the last phase change of a run cannot be undone; `run.undo_<reason>` is the error code (REQ-013 §4.3b). */
export type RunPhaseUndoRefusal =
  | 'run_ended'
  | 'nothing_to_undo'
  | 'already_undone'
  | 'not_recorded'
  | 'expired'
  | 'phase_changed'
  | 'plant_left'
  | 'task_changed'
  | 'data_recorded';

/** Independent of the caller's role; only a lead may undo. */
export interface RunPhaseUndoStatus {
  available: boolean;
  available_until: string | null;
  unavailable_reason: RunPhaseUndoRefusal | null;
  undoes_phase_name: string | null;
  restores_phase_name: string | null;
  moved_plant_count: number;
  last_undo: { undone_at: string; undone_by: string | null; undone_phase_name: string } | null;
}

export interface RunPhaseUndoResponse {
  run_key: string;
  undone_phase_name: string;
  restored_phase_key: string | null;
  restored_phase_name: string;
  restored_phase_started_at: string | null;
  undone_at: string;
  restored_plant_keys: string[];
  returned_task_keys: string[];
}

export interface PlantingRun {
  key: string;
  name: string;
  run_type: PlantingRunType;
  status: PlantingRunStatus;
  planned_quantity: number;
  actual_quantity: number;
  current_phase_key: string | null;
  current_phase_started_at: string | null;
  lifecycle_config_key: string | null;
  location_key: string | null;
  substrate_batch_key: string | null;
  planned_start_date: string | null;
  started_at: string | null;
  completed_at: string | null;
  source_plant_key: string | null;
  notes: string | null;
  phase_summary?: PhaseSummary | null;
  /** Undo of the last phase change; only on the detail read (REQ-013 §4.3b). */
  phase_undo?: RunPhaseUndoStatus | null;
  // REQ-013 §2 — set when the run was generated by a succession plan.
  succession_plan_key?: string | null;
  succession_sequence?: number | null;
  succession_total?: number | null;
  clone_from_run_key?: string | null;
  // REQ-053 GP-FR-065/132 - the planning window and the reason a crop-rotation hint was overridden.
  plan_role?: 'main_crop' | 'green_manure' | 'fallow';
  rotation_override_reason?: string | null;
  planned_from?: string | null;
  planned_until?: string | null;
  source?: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface PlantingRunCreate {
  name: string;
  run_type: PlantingRunType;
  location_key?: string | null;
  substrate_batch_key?: string | null;
  planned_start_date?: string | null;
  source_plant_key?: string | null;
  notes?: string | null;
  entries?: PlantingRunEntryCreate[];
  // REQ-053 GP-FR-065/132
  plan_role?: 'main_crop' | 'green_manure';
  rotation_override_reason?: string | null;
  planned_from?: string | null;
  planned_until?: string | null;
  source?: string | null;
}

/** #2463 - one species of a mixed culture: its run's name, its single entry and, for `free`, its points. */
export interface MixedCultureRunCreate {
  name: string;
  notes?: string | null;
  entry: PlantingRunEntryCreate;
  /** Bed-frame points (m) of a `free` entry; each becomes a reserved position of the run. */
  free_points?: [number, number][];
  container_volume_l?: number | null;
}

/** `POST /planting-runs/mixed-culture`: every run of a mixed culture on one bed, written atomically. */
export interface MixedCultureCreate {
  location_key: string;
  runs: MixedCultureRunCreate[];
  planned_start_date?: string | null;
  planned_from?: string | null;
  planned_until?: string | null;
  plan_role?: 'main_crop' | 'green_manure';
  rotation_override_reason?: string | null;
  source?: string | null;
}

/** W-016.5: a run whose pot lies below its species' recommended volume - created anyway. */
export interface ContainerVolumeWarning {
  code: 'container.volume_below_recommendation';
  run_index: number;
  species_key: string;
  container_volume_l: number;
  recommended_container_volume_l: number;
}

export interface MixedCultureResponse {
  runs: PlantingRun[];
  /** Absent from an older backend. */
  warnings?: ContainerVolumeWarning[];
}

export interface PlantingRunUpdate {
  name?: string;
  location_key?: string | null;
  notes?: string | null;
  planned_start_date?: string | null;
}

// ── REQ-013 §2 Succession plans (Staffelanbau) ────────────────────────

export interface SuccessionPlan {
  key: string;
  name: string;
  species_key: string;
  cultivar_key: string | null;
  interval_days: number;
  start_date: string;
  end_date: string;
  plants_per_batch: number;
  total_batches: number;
  completed_batches: number;
  status: SuccessionPlanStatus;
  reminder_days_before: number;
  /** Days one batch holds its slots of the bed (GP-FR-074); `null` = open end. */
  batch_duration_days?: number | null;
  location_key: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SuccessionPlanCreate {
  name: string;
  species_key: string;
  cultivar_key?: string | null;
  interval_days: number;
  start_date: string;
  end_date: string;
  plants_per_batch: number;
  reminder_days_before?: number;
  batch_duration_days?: number | null;
  location_key?: string | null;
  notes?: string | null;
}

export interface SuccessionPlanUpdate {
  name?: string;
  cultivar_key?: string | null;
  interval_days?: number;
  start_date?: string;
  end_date?: string;
  plants_per_batch?: number;
  reminder_days_before?: number;
  batch_duration_days?: number | null;
  location_key?: string | null;
  notes?: string | null;
  status?: SuccessionPlanStatus;
}

export interface GenerateRunSummary {
  run_key: string;
  name: string;
  succession_sequence: number | null;
  succession_total: number | null;
  planned_start_date: string | null;
}

export interface GenerateRunsResponse {
  plan: SuccessionPlan;
  generated_count: number;
  runs: GenerateRunSummary[];
}

export interface GenerateNextRunResponse {
  plan: SuccessionPlan;
  generated: boolean;
  run: GenerateRunSummary | null;
}

export interface BatchCreatePlantsResponse {
  run_key: string;
  created_count: number;
  plant_keys: string[];
  instance_ids: string[];
  slots_assigned: number;
}

export interface AdoptPlantsRequest {
  plant_keys: string[];
}

export interface AdoptPlantsResponse {
  run_key: string;
  adopted_count: number;
  adopted_keys: string[];
  skipped: Array<{ key: string; reason: string }>;
  run_status: string;
  run_phase: string | null;
}

/**
 * The run-level phase transition (#1334).
 *
 * Named for what the server serves. The previous pair described a *batch* over
 * plants — counts, per-plant key lists, an `exclude_keys` filter — and no such
 * operation exists: REQ-013 v2.0 moved the phase onto the PlantingRun, so a run
 * has one phase and there is nothing to count, skip or exclude. Those fields
 * were a survivor of the pre-v2.0 model and read `undefined` at runtime.
 */
export interface RunTransitionRequest {
  target_phase_key: string;
  target_phase_name?: string;
  override_reason?: string;
}

export interface RunTransitionResponse {
  run_key: string;
  previous_phase: string | null;
  new_phase: string;
  new_phase_name: string;
  transitioned_at: string;
  moved_plant_keys: string[];
  /** The plants that stayed on their phase; absent on a server older than REQ-013 v2.11. */
  skipped?: { plant_key: string; reason: 'bolted' | 'phase_not_in_sequence' | 'ahead_of_run' }[];
}

export interface BatchRemoveRequest {
  reason?: string;
  target_status?: 'completed' | 'cancelled';
}

export interface BatchRemoveResponse {
  run_key: string;
  removed_count: number;
  removed_keys: string[];
  final_status: string;
}

export interface PlantInRun {
  key: string;
  instance_id: string;
  species_key: string;
  cultivar_key: string | null;
  plant_name: string | null;
  planted_on: string;
  removed_on: string | null;
  current_phase: string;
  species: PlantSpeciesSummary | null;
  cultivar: PlantCultivarSummary | null;
  detached_at: string | null;
  detach_reason: string | null;
}

// Tank enums (REQ-014)

export type TankType = 'nutrient' | 'irrigation' | 'reservoir' | 'recirculation' | 'stock_solution';
export type FillType = 'full_change' | 'top_up' | 'adjustment';
export type TankMaterial = 'plastic' | 'stainless_steel' | 'glass' | 'ibc';
export type MaintenanceType =
  | 'water_change'
  | 'cleaning'
  | 'sanitization'
  | 'calibration'
  | 'filter_change'
  | 'pump_inspection';
export type MaintenancePriority = 'low' | 'medium' | 'high' | 'critical';
export type MaintenanceStatus = 'ok' | 'due_soon' | 'overdue' | 'never_performed';

// Tanks (REQ-014)

export interface Tank {
  key: string;
  name: string;
  tank_type: TankType;
  volume_liters: number;
  material: TankMaterial;
  has_lid: boolean;
  has_air_pump: boolean;
  has_circulation_pump: boolean;
  has_heater: boolean;
  is_light_proof: boolean;
  has_uv_sterilizer: boolean;
  has_ozone_generator: boolean;
  installed_on: string | null;
  location_key: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TankCreate {
  name: string;
  tank_type: TankType;
  volume_liters: number;
  material?: TankMaterial;
  has_lid?: boolean;
  has_air_pump?: boolean;
  has_circulation_pump?: boolean;
  has_heater?: boolean;
  is_light_proof?: boolean;
  has_uv_sterilizer?: boolean;
  has_ozone_generator?: boolean;
  installed_on?: string | null;
  location_key?: string | null;
  notes?: string | null;
}

export interface TankUpdate {
  name?: string;
  tank_type?: TankType;
  volume_liters?: number;
  material?: TankMaterial;
  has_lid?: boolean;
  has_air_pump?: boolean;
  has_circulation_pump?: boolean;
  has_heater?: boolean;
  is_light_proof?: boolean;
  has_uv_sterilizer?: boolean;
  has_ozone_generator?: boolean;
  installed_on?: string | null;
  location_key?: string | null;
  notes?: string | null;
}

export interface TankState {
  key: string;
  tank_key: string;
  recorded_at: string | null;
  fill_level_liters: number | null;
  fill_level_percent: number | null;
  ph: number | null;
  ec_ms: number | null;
  water_temp_celsius: number | null;
  tds_ppm: number | null;
  dissolved_oxygen_mgl: number | null;
  orp_mv: number | null;
  source: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface TankStateCreate {
  fill_level_liters?: number | null;
  fill_level_percent?: number | null;
  ph?: number | null;
  ec_ms?: number | null;
  water_temp_celsius?: number | null;
  tds_ppm?: number | null;
  dissolved_oxygen_mgl?: number | null;
  orp_mv?: number | null;
  source?: string;
}

export interface MaintenanceLog {
  key: string;
  tank_key: string;
  maintenance_type: MaintenanceType;
  performed_at: string | null;
  performed_by: string;
  duration_minutes: number | null;
  products_used: string[];
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface MaintenanceLogCreate {
  maintenance_type: MaintenanceType;
  performed_by?: string;
  duration_minutes?: number | null;
  products_used?: string[];
  notes?: string | null;
}

export interface MaintenanceSchedule {
  key: string;
  tank_key: string;
  maintenance_type: MaintenanceType;
  interval_days: number;
  reminder_days_before: number;
  is_active: boolean;
  priority: MaintenancePriority;
  auto_create_task: boolean;
  instructions: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface MaintenanceScheduleCreate {
  maintenance_type: MaintenanceType;
  interval_days: number;
  reminder_days_before?: number;
  is_active?: boolean;
  priority?: MaintenancePriority;
  auto_create_task?: boolean;
  instructions?: string | null;
}

export interface MaintenanceScheduleUpdate {
  interval_days?: number;
  reminder_days_before?: number;
  is_active?: boolean;
  priority?: MaintenancePriority;
  auto_create_task?: boolean;
  instructions?: string | null;
}

export interface TankAlert {
  type: string;
  severity: string;
  message: string;
  value: number;
  limit?: number;
  limit_min?: number;
  limit_max?: number;
  factors?: string[];
  temp?: number;
}

// ── TankFillEvent types ──────────────────────────────────────────────

export interface FertilizerSnapshotData {
  product_key?: string | null;
  product_name: string;
  ml_per_liter: number;
}

export interface TankFillEvent {
  key: string;
  tank_key: string;
  filled_at: string | null;
  fill_type: FillType;
  volume_liters: number;
  mixing_result_key: string | null;
  nutrient_plan_key: string | null;
  target_ec_ms: number | null;
  target_ph: number | null;
  measured_ec_ms: number | null;
  measured_ph: number | null;
  water_source: string | null;
  water_mix_ratio_ro_percent: number | null;
  source_tank_key: string | null;
  fertilizers_used: FertilizerSnapshotData[];
  base_water_ec_ms: number | null;
  chlorine_ppm: number | null;
  chloramine_ppm: number | null;
  alkalinity_ppm: number | null;
  is_organic_fertilizers: boolean;
  performed_by: string | null;
  notes: string | null;
  water_defaults_source: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TankFillEventCreate {
  fill_type: FillType;
  volume_liters: number;
  mixing_result_key?: string | null;
  nutrient_plan_key?: string | null;
  target_ec_ms?: number | null;
  target_ph?: number | null;
  measured_ec_ms?: number | null;
  measured_ph?: number | null;
  water_source?: string | null;
  water_mix_ratio_ro_percent?: number | null;
  source_tank_key?: string | null;
  fertilizers_used?: FertilizerSnapshotData[];
  base_water_ec_ms?: number | null;
  chlorine_ppm?: number | null;
  chloramine_ppm?: number | null;
  alkalinity_ppm?: number | null;
  is_organic_fertilizers?: boolean;
  performed_by?: string | null;
  notes?: string | null;
}

export interface TankFillEventStats {
  fill_type_counts: Record<string, number>;
  total_volume_liters: number;
  total_count: number;
  avg_ec_deviation_ms: number | null;
}

export interface FillEventResult {
  fill_event: TankFillEvent;
  tank_state: TankState | null;
  warnings: string[];
  water_defaults_source: string | null;
}

export interface DueMaintenance {
  tank_key: string;
  tank_name: string | null;
  schedule_key: string | null;
  maintenance_type: MaintenanceType;
  /** `null` for a step never performed. */
  next_due: string | null;
  days_until: number | null;
  status: MaintenanceStatus;
  priority: MaintenancePriority;
}

/** One tank as the dashboard shows it (F-54). Percent and litres each have the time of their own reading. */
export interface TankOverviewItem {
  tank_key: string;
  tank_name: string;
  is_low: boolean;
  fill_level_percent: number | null;
  fill_percent_at: string | null;
  fill_level_liters: number | null;
  fill_liters_at: string | null;
  /** `null` without an active maintenance schedule. */
  next_step: Pick<
    DueMaintenance,
    'schedule_key' | 'maintenance_type' | 'next_due' | 'status'
  > | null;
}

export interface TankOverview {
  items: TankOverviewItem[];
  /** The tanks that match, also those beyond `items`. */
  total: number;
  tanks_total: number;
}

// ── REQ-005 Sensor types ────────────────────────────────────────────

export interface Sensor {
  key: string;
  name: string;
  metric_type: string;
  ha_entity_id: string | null;
  unit_of_measurement: string | null;
  mqtt_topic: string | null;
  tank_key: string | null;
  site_key: string | null;
  location_key: string | null;
  is_active: boolean;
}

export interface SensorCreate {
  name: string;
  metric_type: string;
  ha_entity_id?: string | null;
  unit_of_measurement?: string | null;
  mqtt_topic?: string | null;
  tank_key?: string | null;
}

/**
 * Editable fields of a sensor.
 *
 * `is_active` is deliberately absent, although `Sensor` carries it: every read
 * filters `is_active == true` and there is no get-by-key or `include_inactive`
 * route, so writing `false` would make the sensor vanish from the only surfaces
 * that list it, with no way back through the API (#1339 review). Mirrors
 * `SensorUpdate` in `app/api/v1/tanks/schemas.py`.
 *
 * An explicit `null` clears a value; an omitted key leaves it untouched (the
 * routes dump with `exclude_unset`).
 */
export interface SensorUpdate {
  name?: string;
  metric_type?: string;
  ha_entity_id?: string | null;
  unit_of_measurement?: string | null;
  mqtt_topic?: string | null;
}

/**
 * One live reading, from one sensor.
 *
 * Keyed by sensor in `LiveStateResponse.readings`, because a reading belongs to
 * a sensor and not to a metric: two thermometers at opposite ends of one tent
 * are two readings, and neither may disappear.
 */
export interface LiveReadingEntry {
  /** Document key of the sensor. Null only for a sensor that was never persisted. */
  sensor_key: string | null;
  sensor_name: string | null;
  metric_type: string | null;
  value: number;
  last_changed: string | null;
  last_updated: string | null;
  /** When the entity last reported — the most reliable measurement instant. */
  last_reported: string | null;
  entity_id: string | null;
  unit: string | null;
}

/**
 * The one reading a metric is represented by in the derived single-value view.
 *
 * The freshest reading of the metric wins (ties break on the sensor key), and
 * the entry always says how many readings there were — a view that shows one
 * number must never pretend that one number was all there was.
 */
export interface LiveValueEntry extends LiveReadingEntry {
  /** How many sensors answered this metric. 1 means nothing was left out. */
  sensor_count: number;
  /** Keys of the readings this view does not show — look them up in `readings`. */
  superseded_sensor_keys: string[];
}

export interface LiveStateResponse {
  /** Every sensor that answered, keyed by its document key. The complete answer. */
  readings: Record<string, LiveReadingEntry>;
  /** Derived single-value view, keyed by metric type. Never more complete than `readings`. */
  values: Record<string, LiveValueEntry>;
  errors: Array<{ entity_id: string; error: string }>;
  source: string;
  message?: string | null;
}

// ── Observations / Sensor Readings (TimescaleDB) ───────────────────

export interface SensorReadingResponse {
  time: string;
  sensor_key: string;
  sensor_type: string;
  value: number;
  unit: string | null;
  source: string;
  quality_score: number | null;
  raw_value: number | null;
  metadata: Record<string, unknown> | null;
}

export interface AggregatedReadingResponse {
  bucket: string;
  sensor_key: string;
  sensor_type: string;
  avg_value: number;
  min_value: number;
  max_value: number;
  sample_count: number;
}

export type SensorReadingItem = SensorReadingResponse | AggregatedReadingResponse;

export interface ReadingsListResponse {
  items: SensorReadingItem[];
  total: number;
  resolution: string;
}

export interface TimeseriesStatusResponse {
  available: boolean;
}

// ── REQ-004 Fertilizer types ────────────────────────────────────────

export interface Fertilizer {
  key: string;
  origin?: DataOrigin;
  product_name: string;
  brand: string;
  fertilizer_type: FertilizerType;
  is_organic: boolean;
  tank_safe: boolean;
  recommended_application: ApplicationMethod;
  npk_ratio: [number, number, number];
  ec_contribution_per_ml: number;
  ec_contribution_uncertain: boolean;
  max_dose_ml_per_liter: number | null;
  mixing_priority: number;
  ph_effect: PhEffect;
  bioavailability: Bioavailability;
  shelf_life_days: number | null;
  storage_temp_min: number | null;
  storage_temp_max: number | null;
  // ── Area-based dosing fields (REQ-004 W-013, outdoor organic fertilization) ──
  application_rate_g_per_m2: number | null;
  application_rate_l_per_m2: number | null;
  dilution_ratio: string | null;
  nutrient_release_speed: NutrientReleaseSpeed | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface FertilizerCreate {
  product_name: string;
  brand?: string;
  fertilizer_type: FertilizerType;
  is_organic?: boolean;
  tank_safe?: boolean;
  recommended_application?: ApplicationMethod;
  npk_ratio?: [number, number, number];
  ec_contribution_per_ml?: number;
  ec_contribution_uncertain?: boolean;
  max_dose_ml_per_liter?: number | null;
  mixing_priority?: number;
  ph_effect?: PhEffect;
  bioavailability?: Bioavailability;
  shelf_life_days?: number | null;
  storage_temp_min?: number | null;
  storage_temp_max?: number | null;
  application_rate_g_per_m2?: number | null;
  application_rate_l_per_m2?: number | null;
  dilution_ratio?: string | null;
  nutrient_release_speed?: NutrientReleaseSpeed | null;
  notes?: string | null;
}

export interface FertilizerUpdate {
  product_name?: string;
  brand?: string;
  fertilizer_type?: FertilizerType;
  is_organic?: boolean;
  tank_safe?: boolean;
  recommended_application?: ApplicationMethod;
  npk_ratio?: [number, number, number];
  ec_contribution_per_ml?: number;
  ec_contribution_uncertain?: boolean;
  max_dose_ml_per_liter?: number | null;
  mixing_priority?: number;
  ph_effect?: PhEffect;
  bioavailability?: Bioavailability;
  shelf_life_days?: number | null;
  storage_temp_min?: number | null;
  storage_temp_max?: number | null;
  application_rate_g_per_m2?: number | null;
  application_rate_l_per_m2?: number | null;
  dilution_ratio?: string | null;
  nutrient_release_speed?: NutrientReleaseSpeed | null;
  notes?: string | null;
}

export interface FertilizerStock {
  key: string;
  fertilizer_key: string;
  current_volume_ml: number;
  purchase_date: string | null;
  expiry_date: string | null;
  batch_number: string;
  cost_per_liter: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface FertilizerStockCreate {
  current_volume_ml: number;
  purchase_date?: string | null;
  expiry_date?: string | null;
  batch_number?: string;
  cost_per_liter?: number | null;
}

export interface Incompatibility {
  fertilizer_key: string;
  product_name: string | null;
  reason: string;
  severity: IncompatibilitySeverity;
}

export interface FertilizerChannelUsage {
  channel_id: string;
  label: string;
  application_method: string;
  ml_per_liter: number;
}

export interface FertilizerPhaseUsage {
  phase_name: string;
  time_base: PlanTimeBase;
  week_start: number;
  week_end: number;
  channels: FertilizerChannelUsage[];
}

export interface NutrientPlanUsage {
  key: string;
  name: string;
  phase_entries: FertilizerPhaseUsage[];
}

// ── REQ-004 Nutrient Plan types ─────────────────────────────────────

export interface NutrientPlan {
  key: string;
  origin?: DataOrigin;
  name: string;
  description: string;
  recommended_substrate_type: SubstrateType | null;
  reference_substrate_type: SubstrateType;
  author: string;
  is_template: boolean;
  version: string;
  tags: string[];
  /** Species this plan is written for (#1618); empty = linked to no species. */
  species_keys: string[];
  cloned_from_key: string | null;
  watering_schedule: WateringSchedule | null;
  water_mix_ratio_ro_percent: number | null;
  cycle_restart_from_sequence: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface NutrientPlanCreate {
  name: string;
  description?: string;
  recommended_substrate_type?: SubstrateType | null;
  reference_substrate_type?: SubstrateType;
  author?: string;
  is_template?: boolean;
  version?: string;
  tags?: string[];
  species_keys?: string[];
  watering_schedule?: WateringSchedule | null;
  water_mix_ratio_ro_percent?: number | null;
  cycle_restart_from_sequence?: number | null;
}

export interface NutrientPlanUpdate {
  name?: string;
  description?: string;
  recommended_substrate_type?: SubstrateType | null;
  reference_substrate_type?: SubstrateType;
  author?: string;
  is_template?: boolean;
  version?: string;
  tags?: string[];
  /** Replaces the species relation; `[]` clears it, omitted leaves it (#1618). */
  species_keys?: string[];
  watering_schedule?: WateringSchedule | null;
  water_mix_ratio_ro_percent?: number | null;
  cycle_restart_from_sequence?: number | null;
}

export interface FertilizerDosage {
  fertilizer_key: string;
  ml_per_liter: number;
  optional: boolean;
  mixing_order: number;
}

// ── REQ-004 Multi-Channel Delivery types ──────────────────────────────

export interface FertigationParams {
  method: 'fertigation';
  runs_per_day: number;
  duration_seconds: number;
  flow_rate_ml_min: number | null;
}

export interface DrenchParams {
  method: 'drench';
  volume_per_feeding_liters: number;
}

export interface FoliarParams {
  method: 'foliar';
  volume_per_spray_liters: number;
}

export interface TopDressParams {
  method: 'top_dress';
  grams_per_plant: number | null;
  grams_per_m2: number | null;
}

export type MethodParams = FertigationParams | DrenchParams | FoliarParams | TopDressParams;

export interface DeliveryChannel {
  channel_id: string;
  label: string;
  application_method: ApplicationMethod;
  enabled: boolean;
  notes: string | null;
  schedule: WateringSchedule | null;
  target_ec_ms: number | null;
  target_ph: number | null;
  fertilizer_dosages: FertilizerDosage[];
  method_params: MethodParams | null;
}

/** One fertilizer of an active channel, ordered by the fertilizer's `mixing_priority` (server-sorted). */
export interface ActiveChannelDosage {
  fertilizer_key: string;
  product_name: string;
  ml_per_liter: number;
  optional: boolean;
  mixing_priority: number;
}

/** The phase entry the server selected for a plant or run, and how (REQ-004 v3.10, #3399/#3401). */
export interface PlanWeek {
  plan_key: string;
  plan_name: string;
  entry_key: string | null;
  phase_name: PhaseName;
  /** First and last plan week of the entry, both inclusive. */
  week_start: number;
  week_end: number;
  /** What `week_start`, `week_end` and `plan_week` count. */
  time_base: PlanTimeBase;
  /** 1-based week of the plan: since planting, or the calendar week for a `calendar_year` entry. */
  plan_week: number;
  /** `week`: the entry covers the week but belongs to another phase than the current one. */
  matched_by: 'phase' | 'week';
  /** The current phase outlasted the plan; its last entry stays in effect. */
  phase_overrun: boolean;
  overrun_weeks: number;
}

/** An enabled delivery channel of the phase entry the server applies. */
export interface CurrentDosageChannel {
  channel_id: string;
  label: string;
  application_method: ApplicationMethod;
  target_ec_ms: number | null;
  target_ph: number | null;
  dosages: ActiveChannelDosage[];
}

/** What applies to a plant or run now; `channels` is empty for an entry that feeds nothing. */
export interface CurrentDosages extends PlanWeek {
  channels: CurrentDosageChannel[];
}

/** The answer when no phase entry applies; only this one carries `message`. */
export interface NoCurrentDosages {
  message: string;
  reason: 'no_plan' | 'no_matching_entry';
}

export interface DeliveryChannelCreate {
  channel_id: string;
  label?: string;
  application_method: ApplicationMethod;
  enabled?: boolean;
  notes?: string | null;
  schedule?: WateringSchedule | null;
  target_ec_ms?: number | null;
  target_ph?: number | null;
  fertilizer_dosages?: FertilizerDosage[];
  method_params?: MethodParams | null;
}

export interface ChannelValidation {
  channel_id: string;
  label: string;
  issues: string[];
  ec_budget: {
    target: number;
    base_water: number;
    calculated: number;
    delta: number;
    tolerance: number;
  } | null;
}

export interface NutrientPlanPhaseEntry {
  key: string;
  plan_key: string;
  phase_name: PhaseName;
  sequence_order: number;
  week_start: number;
  week_end: number;
  time_base: PlanTimeBase;
  is_recurring: boolean;
  npk_ratio: [number, number, number];
  calcium_ppm: number | null;
  magnesium_ppm: number | null;
  target_ec_ms: number | null;
  reference_ec_ms: number | null;
  target_calcium_ppm: number | null;
  target_magnesium_ppm: number | null;
  reference_base_ec: number;
  notes: string | null;
  delivery_channels: DeliveryChannel[];
  watering_schedule_override: WateringSchedule | null;
  water_mix_ratio_ro_percent: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface PhaseEntryCreate {
  phase_name: PhaseName;
  sequence_order: number;
  week_start: number;
  week_end: number;
  time_base?: PlanTimeBase;
  is_recurring?: boolean;
  npk_ratio?: [number, number, number];
  calcium_ppm?: number | null;
  magnesium_ppm?: number | null;
  target_ec_ms?: number | null;
  reference_ec_ms?: number | null;
  target_calcium_ppm?: number | null;
  target_magnesium_ppm?: number | null;
  reference_base_ec?: number;
  notes?: string | null;
  delivery_channels?: DeliveryChannelCreate[];
  watering_schedule_override?: WateringSchedule | null;
  water_mix_ratio_ro_percent?: number | null;
}

export interface PhaseEntryUpdate {
  phase_name?: PhaseName;
  sequence_order?: number;
  week_start?: number;
  week_end?: number;
  time_base?: PlanTimeBase;
  is_recurring?: boolean;
  npk_ratio?: [number, number, number];
  calcium_ppm?: number | null;
  magnesium_ppm?: number | null;
  target_ec_ms?: number | null;
  reference_ec_ms?: number | null;
  target_calcium_ppm?: number | null;
  target_magnesium_ppm?: number | null;
  reference_base_ec?: number;
  notes?: string | null;
  delivery_channels?: DeliveryChannelCreate[];
  watering_schedule_override?: WateringSchedule | null;
  water_mix_ratio_ro_percent?: number | null;
}

// ── REQ-004 Feeding Event types ─────────────────────────────────────

// @deprecated — use WateringLogFertilizer
export interface FeedingEventFertilizer {
  fertilizer_key: string;
  ml_applied: number;
}

// @deprecated — use WateringLog
export interface FeedingEvent {
  key: string;
  plant_key: string;
  timestamp: string | null;
  application_method: ApplicationMethod;
  is_supplemental: boolean;
  tank_fill_event_key: string | null;
  volume_applied_liters: number;
  fertilizers_used: FeedingEventFertilizer[];
  measured_ec_before: number | null;
  measured_ec_after: number | null;
  measured_ph_before: number | null;
  measured_ph_after: number | null;
  runoff_ec: number | null;
  runoff_ph: number | null;
  runoff_volume_liters: number | null;
  channel_id: string | null;
  notes: string | null;
  /**
   * REQ-053: a dose logged in the care log or by a bed task (#2903). A top dress (compost, a dry
   * fertiliser) has no volume - `volume_applied_liters` is `0` then - and carries the dose here.
   */
  location_key?: string | null;
  /** Every plant of the dose; empty when only `plant_key` names it (a feeding from the REQ-004 form). */
  plant_keys?: string[];
  task_key?: string | null;
  product_key?: string | null;
  /** The product as named in free text (no catalogue entry). */
  product_label?: string | null;
  /** Code of `enums.careMaterial` or free text. */
  material?: string | null;
  dose_quantity?: number | null;
  /** Code of `enums.careUnit`. */
  dose_unit?: string | null;
  /** For a dose per m², the total for the bed. */
  quantity_total?: number | null;
  quantity_total_unit?: string | null;
  created_at: string | null;
  updated_at: string | null;
}

// @deprecated — use WateringLogCreate
export interface FeedingEventCreate {
  plant_key: string;
  application_method?: ApplicationMethod;
  is_supplemental?: boolean;
  volume_applied_liters: number;
  fertilizers_used?: FeedingEventFertilizer[];
  measured_ec_before?: number | null;
  measured_ec_after?: number | null;
  measured_ph_before?: number | null;
  measured_ph_after?: number | null;
  runoff_ec?: number | null;
  runoff_ph?: number | null;
  runoff_volume_liters?: number | null;
  notes?: string | null;
}

// @deprecated — use WateringLogUpdate
export interface FeedingEventUpdate {
  application_method?: ApplicationMethod;
  is_supplemental?: boolean;
  volume_applied_liters?: number;
  measured_ec_before?: number | null;
  measured_ec_after?: number | null;
  measured_ph_before?: number | null;
  measured_ph_after?: number | null;
  runoff_ec?: number | null;
  runoff_ph?: number | null;
  runoff_volume_liters?: number | null;
  notes?: string | null;
}

// ── WateringLog types (unified, replaces WateringEvent + FeedingEvent) ──

export type WaterSource = 'tank' | 'tap' | 'osmose' | 'rainwater' | 'distilled' | 'well' | 'mixed';

export interface WateringLogFertilizer {
  fertilizer_key: string;
  ml_per_liter: number;
}

export interface ResolvedPlant {
  key: string;
  name: string;
}

export interface ResolvedFertilizer {
  key: string;
  name: string;
  ml_per_liter: number;
}

export interface WateringLog {
  key: string;
  logged_at: string | null;
  application_method: ApplicationMethod;
  is_supplemental: boolean;
  volume_liters: number;
  plant_keys: string[];
  slot_keys: string[];
  tank_fill_event_key: string | null;
  nutrient_plan_key: string | null;
  task_key: string | null;
  channel_id: string | null;
  fertilizers_used: WateringLogFertilizer[];
  ec_before: number | null;
  ec_after: number | null;
  ph_before: number | null;
  ph_after: number | null;
  runoff_ec: number | null;
  runoff_ph: number | null;
  runoff_volume_liters: number | null;
  water_source: WaterSource | null;
  performed_by: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
  resolved_plants: ResolvedPlant[];
  resolved_fertilizers: ResolvedFertilizer[];
}

export interface WateringLogCreate {
  application_method?: ApplicationMethod;
  is_supplemental?: boolean;
  volume_liters: number;
  plant_keys?: string[];
  slot_keys?: string[];
  tank_fill_event_key?: string | null;
  nutrient_plan_key?: string | null;
  channel_id?: string | null;
  fertilizers_used?: WateringLogFertilizer[];
  ec_before?: number | null;
  ec_after?: number | null;
  ph_before?: number | null;
  ph_after?: number | null;
  runoff_ec?: number | null;
  runoff_ph?: number | null;
  runoff_volume_liters?: number | null;
  water_source?: WaterSource | null;
  performed_by?: string | null;
  notes?: string | null;
}

export interface WateringLogUpdate {
  application_method?: ApplicationMethod;
  is_supplemental?: boolean;
  volume_liters?: number;
  ec_before?: number | null;
  ec_after?: number | null;
  ph_before?: number | null;
  ph_after?: number | null;
  runoff_ec?: number | null;
  runoff_ph?: number | null;
  runoff_volume_liters?: number | null;
  water_source?: WaterSource | null;
  performed_by?: string | null;
  notes?: string | null;
}

// ── WateringEvent types (deprecated) ────────────────────────────────
// @deprecated — use WateringLog

// @deprecated — use WateringLogFertilizer
export interface FertilizerSnapshot {
  product_key: string | null;
  product_name: string;
  ml_per_liter: number;
}

// @deprecated — use WateringLog
export interface WateringEvent {
  key: string;
  watered_at: string | null;
  application_method: ApplicationMethod;
  is_supplemental: boolean;
  volume_liters: number;
  plant_keys: string[];
  tank_fill_event_key: string | null;
  nutrient_plan_key: string | null;
  fertilizers_used: FertilizerSnapshot[];
  target_ec: number | null;
  target_ph: number | null;
  measured_ec: number | null;
  measured_ph: number | null;
  runoff_ec: number | null;
  runoff_ph: number | null;
  water_source: WaterSource | null;
  performed_by: string | null;
  channel_id: string | null;
  notes: string | null;
  created_at: string | null;
}

// @deprecated — use WateringLogCreate
export interface WateringEventCreate {
  application_method?: ApplicationMethod;
  is_supplemental?: boolean;
  volume_liters: number;
  plant_keys: string[];
  tank_fill_event_key?: string | null;
  nutrient_plan_key?: string | null;
  fertilizers_used?: FertilizerSnapshot[];
  target_ec?: number | null;
  target_ph?: number | null;
  measured_ec?: number | null;
  measured_ph?: number | null;
  runoff_ec?: number | null;
  runoff_ph?: number | null;
  water_source?: WaterSource | null;
  performed_by?: string | null;
  notes?: string | null;
}

export interface WateringEventWithWarnings {
  event: WateringEvent;
  warnings: Array<{ type: string; message: string }>;
}

export interface WateringMethodStats {
  method: string;
  count: number;
  total_volume: number;
}

export interface WateringStats {
  total_events: number;
  total_volume: number;
  by_method: WateringMethodStats[];
}

// ── REQ-004 Calculation types ───────────────────────────────────────

export interface MixingProtocolRequest {
  target_volume_liters: number;
  target_ec_ms: number;
  target_ph: number;
  base_water_ec: number;
  base_water_ph: number;
  fertilizer_keys: string[];
  substrate_type?: SubstrateType;
  // ── Additive REQ-004-A fields (AP-10) ──
  alkalinity_ppm?: number;
  phase?: PhaseName;
  recipe_ml_per_liter?: Record<string, number> | null;
}

export interface MixingDosage {
  fertilizer_key: string;
  product_name: string;
  ml_per_liter: number;
  total_ml: number;
  ec_contribution: number;
}

export interface MixingProtocolResponse {
  dosages: MixingDosage[];
  calculated_ec: number;
  ph_adjustment: { needed: boolean; direction: string; delta: number };
  warnings: string[];
  instructions: string[];
  // ── Additive REQ-004-A transparency fields (AP-10) ──
  ec_net: number;
  ec_ph_reserve: number;
  valid: boolean;
  /** No recipe dose: several base fertilizers got equal shares of the EC budget. */
  equal_split: boolean;
}

// ── Area-based dosing (REQ-004 W-013, AP-11) ────────────────────────

export interface AreaDosingRequest {
  fertilizer_keys: string[];
  area_m2?: number | null;
  location_key?: string | null;
  /** The species the bed is dosed for; its `nitrogen_fixing` flag drives the N warning (REQ-053 E-17). */
  species_key?: string | null;
  /** @deprecated Use `species_key`. Only `nitrogen_fixer` has an effect (enables the N warning). */
  demand_level?: NutrientDemandLevel | null;
}

export interface AreaDosingItem {
  fertilizer_key: string | null;
  product_name: string;
  rate_g_per_m2: number | null;
  rate_l_per_m2: number | null;
  total_grams: number | null;
  total_liters: number | null;
  dilution_ratio: string | null;
  nutrient_release_speed: NutrientReleaseSpeed | null;
  note: string | null;
}

export interface AreaDosingResponse {
  area_m2: number;
  items: AreaDosingItem[];
  warnings: string[];
  instructions: string[];
}

export interface FlushingRequest {
  current_ec_ms: number;
  days_until_harvest: number;
  substrate_type?: SubstrateType;
}

export interface FlushingScheduleDay {
  day: number;
  absolute_day: number;
  target_ec_ms: number;
  action: string;
  dosage_percent: number;
}

export interface FlushingResponse {
  substrate_type: string;
  recommended_flush_days: number;
  flush_start_day: number;
  current_ec_ms: number;
  schedule: FlushingScheduleDay[];
}

export interface RunoffRequest {
  input_ec_ms: number;
  runoff_ec_ms: number;
  input_ph: number;
  runoff_ph: number;
  input_volume_liters: number;
  runoff_volume_liters: number;
}

export interface RunoffResponse {
  ec_delta: number;
  ec_status: string;
  ec_message: string;
  ph_delta: number;
  ph_status: string;
  ph_message: string;
  runoff_percent: number;
  volume_status: string;
  volume_message: string;
  overall_health: string;
}

export interface MixingSafetyRequest {
  fertilizer_keys: string[];
}

export interface MixingSafetyResponse {
  safe: boolean;
  warnings: string[];
}

// ── REQ-004-A Water mix reverse + EC budget ─────────────────────────

export interface WaterMixReverseRequest {
  tap_profile: {
    ec_ms: number;
    ph: number;
    alkalinity_ppm?: number;
    gh_ppm?: number;
    calcium_ppm?: number;
    magnesium_ppm?: number;
    chlorine_ppm?: number;
    chloramine_ppm?: number;
  };
  ro_profile?: { ec_ms?: number; ph?: number };
  target_base_ec_ms: number;
}

export interface WaterMixReverseResponse {
  ro_percent: number;
  effective_profile: {
    ec_ms: number;
    ph: number;
    alkalinity_ppm: number;
    calcium_ppm: number;
    magnesium_ppm: number;
    chlorine_ppm: number;
    chloramine_ppm: number;
  };
}

export interface EcBudgetFertilizerRequest {
  key: string;
  recipe_ml_per_liter?: number;
}

export interface EcBudgetRequest {
  base_water_ec: number;
  alkalinity_ppm?: number;
  target_ec: number;
  substrate: SubstrateType;
  phase: PhaseName;
  volume_liters: number;
  fertilizer_keys: EcBudgetFertilizerRequest[];
  calmag_key?: string;
  calmag_dose_ml_per_liter?: number;
  silicate_key?: string;
  silicate_dose_ml_per_liter?: number;
  substrate_cycles_used?: number;
  measured_ec?: number;
  measured_temp_celsius?: number;
}

export interface EcSegment {
  label: string;
  ec_contribution: number;
  color_hint: string;
  ml_per_liter: number;
  total_ml: number;
  warning: string | null;
}

export interface EcBudgetResponse {
  ec_mix: number;
  ec_net: number;
  ec_silicate: number;
  ec_calmag: number;
  ec_fertilizers: number;
  ec_ph_reserve: number;
  ec_final: number;
  ec_max: number;
  ec_target: number;
  ec_at_25_corrected: number | null;
  tolerance: number;
  valid: boolean;
  living_soil_bypass: boolean;
  /** No recipe dose: several base fertilizers got equal shares of the EC budget. */
  equal_split: boolean;
  segments: EcSegment[];
  warnings: string[];
  dosage_table: Array<{
    key: string;
    product_name: string;
    ml_per_liter: number;
    total_ml: number;
    ec_contribution: number;
  }>;
  dosage_instructions: string[];
}

export interface PlanValidationResult {
  completeness: { complete: boolean; issues: string[] };
  channel_validations: Array<{
    entry_key: string;
    phase_name: string;
    valid: boolean;
    channel_results: ChannelValidation[];
  }>;
  valid: boolean;
}

// ── REQ-010 IPM types ─────────────────────────────────────────────────

export type PestType = 'insect' | 'mite' | 'nematode' | 'mollusk';
export type PathogenType = 'fungal' | 'bacterial' | 'viral' | 'physiological';
export type TreatmentType = 'cultural' | 'biological' | 'chemical' | 'mechanical';
export type IpmApplicationMethod = 'spray' | 'drench' | 'granular' | 'release' | 'cultural';
export type DetectionDifficulty = 'easy' | 'medium' | 'hard';
export type PressureLevel = 'none' | 'low' | 'medium' | 'high' | 'critical';
export type PestSeverity = 'low' | 'medium' | 'high';
export type PlantPart = 'leaf' | 'stem' | 'root' | 'flower' | 'fruit';

export interface Pest {
  key: string;
  scientific_name: string;
  /** The stored (English) name; display via `getLocalizedCatalogName` (#2955). */
  common_name: string;
  common_names_i18n?: CommonNamesI18n;
  /** Compatibility read: the first name of `common_names_i18n.de` (#2955). */
  common_name_de: string | null;
  pest_type: string;
  lifecycle_days: number | null;
  optimal_temp_min: number | null;
  optimal_temp_max: number | null;
  detection_difficulty: string;
  description: string | null;
  description_de: string | null;
  damage_symptoms: string | null;
  damage_symptoms_de: string | null;
  affected_plant_parts: PlantPart[];
  host_plants: string[];
  host_plants_de: string[];
  prevention_tips: string | null;
  prevention_tips_de: string | null;
  monitoring_hints: string | null;
  monitoring_hints_de: string | null;
  severity: PestSeverity | null;
  optimal_humidity_min: number | null;
  optimal_humidity_max: number | null;
  detection_slug: string | null;
  reference_image_refs: string[];
  /**
   * REQ-044 — whether the pest's recognition class has usable few-shot
   * reference images indexed. Always `false` while pest detection is disabled.
   */
  has_reference_images: boolean;
  /** REQ-044 — number of active indexed reference prototypes (0 when none). */
  reference_image_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface PestCreate {
  scientific_name: string;
  common_name: string;
  common_names_i18n?: CommonNamesI18n;
  pest_type?: string;
  lifecycle_days?: number | null;
  optimal_temp_min?: number | null;
  optimal_temp_max?: number | null;
  detection_difficulty?: string;
  description?: string | null;
  damage_symptoms?: string | null;
  affected_plant_parts?: PlantPart[];
  host_plants?: string[];
  prevention_tips?: string | null;
  monitoring_hints?: string | null;
  severity?: PestSeverity | null;
  optimal_humidity_min?: number | null;
  optimal_humidity_max?: number | null;
  detection_slug?: string | null;
  reference_image_refs?: string[];
}

export interface PestUpdate {
  scientific_name?: string;
  common_name?: string;
  common_names_i18n?: CommonNamesI18n;
  pest_type?: string;
  lifecycle_days?: number | null;
  optimal_temp_min?: number | null;
  optimal_temp_max?: number | null;
  detection_difficulty?: string;
  description?: string | null;
  damage_symptoms?: string | null;
  affected_plant_parts?: PlantPart[];
  host_plants?: string[];
  prevention_tips?: string | null;
  monitoring_hints?: string | null;
  severity?: PestSeverity | null;
  optimal_humidity_min?: number | null;
  optimal_humidity_max?: number | null;
  detection_slug?: string | null;
  reference_image_refs?: string[];
}

export interface Beneficial {
  key: string;
  slug: string;
  /** The stored (German) name; display via `getLocalizedCatalogName` (#2936). */
  common_name: string;
  common_names_i18n?: CommonNamesI18n;
  scientific_name: string;
  description: string | null;
  preys_on: string[];
}

export interface PestDetail {
  pest: Pest;
  treatments: Treatment[];
  beneficials: Beneficial[];
  detection_symptom_hint: string | null;
}

export type PestImageStatus = 'private' | 'promoted';

/**
 * Provenance of a pest detail gallery tile:
 * - `contribution` — a curated, deletable/promotable user upload;
 * - `inspection`   — a read-only photo of one of the tenant's own inspections
 *   in which this pest was detected (no delete/promote);
 * - `recognition`  — a read-only, GLOBAL reference image of the pest's few-shot
 *   recognition index (REQ-044). The `uri` is the external, CC-licensed
 *   `source_url` (no local pixel); render it via a native `<img>` and show the
 *   `attribution` / `license` next to it (CC-BY obligation).
 */
export type PestImageSource = 'contribution' | 'inspection' | 'recognition';

export interface PestImage {
  id: string;
  pest_key: string;
  attachment_id: string;
  uri: string;
  thumbnail_uri: string | null;
  // null for inspection- and recognition-sourced photos (no contribution lifecycle).
  status: PestImageStatus | null;
  caption: string | null;
  // SEC-002 — only set for the caller's own contributions. For foreign promoted
  // images the backend returns null (a contributor's identity is PII).
  contributed_by: string | null;
  created_at: string | null;
  is_own: boolean;
  // REQ-010 curation state. Always true for tiles in the default gallery; only
  // the platform-admin "show deselected" view ever returns false tiles (dimmed
  // with a "deselected" badge). Defaults to true for back-compat with older
  // payloads that predate the field.
  is_active?: boolean;
  // Defaults to 'contribution' for back-compat with older payloads.
  source?: PestImageSource;
  // Only set for `source === 'recognition'` — the CC-BY attribution / license of
  // the externally-hosted image, surfaced as a caption (null otherwise).
  attribution?: string | null;
  license?: string | null;
}

export interface Disease {
  key: string;
  origin?: DataOrigin;
  scientific_name: string;
  /** The stored (English) name; display via `getLocalizedCatalogName` (#2936). */
  common_name: string;
  common_names_i18n?: CommonNamesI18n;
  pathogen_type: string;
  incubation_period_days: number | null;
  environmental_triggers: string[];
  affected_plant_parts: string[];
  description: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface DiseaseCreate {
  scientific_name: string;
  common_name: string;
  common_names_i18n?: CommonNamesI18n;
  pathogen_type: string;
  incubation_period_days?: number | null;
  environmental_triggers?: string[];
  affected_plant_parts?: string[];
  description?: string | null;
}

export interface DiseaseUpdate {
  scientific_name?: string;
  common_name?: string;
  common_names_i18n?: CommonNamesI18n;
  pathogen_type?: string;
  incubation_period_days?: number | null;
  environmental_triggers?: string[];
  affected_plant_parts?: string[];
  description?: string | null;
}

export interface Treatment {
  key: string;
  origin?: DataOrigin;
  name: string;
  name_de: string | null;
  treatment_type: string;
  active_ingredient: string | null;
  application_method: string;
  safety_interval_days: number;
  dosage_per_liter: number | null;
  protective_equipment: string[];
  description: string | null;
  description_de: string | null;
  how_to_apply: string | null;
  how_to_apply_de: string | null;
  mode_of_action: string | null;
  mode_of_action_de: string | null;
  precautions: string | null;
  precautions_de: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TreatmentCreate {
  name: string;
  name_de?: string | null;
  treatment_type: string;
  active_ingredient?: string | null;
  application_method?: string;
  safety_interval_days?: number;
  dosage_per_liter?: number | null;
  protective_equipment?: string[];
  description?: string | null;
  description_de?: string | null;
  how_to_apply?: string | null;
  how_to_apply_de?: string | null;
  mode_of_action?: string | null;
  mode_of_action_de?: string | null;
  precautions?: string | null;
  precautions_de?: string | null;
}

export interface TreatmentUpdate {
  name?: string;
  name_de?: string | null;
  treatment_type?: string;
  active_ingredient?: string | null;
  application_method?: string;
  safety_interval_days?: number;
  dosage_per_liter?: number | null;
  protective_equipment?: string[];
  description?: string | null;
  description_de?: string | null;
  how_to_apply?: string | null;
  how_to_apply_de?: string | null;
  mode_of_action?: string | null;
  mode_of_action_de?: string | null;
  precautions?: string | null;
  precautions_de?: string | null;
}

export interface TreatmentTargetRef {
  key: string;
  common_name: string;
  /** Compatibility read for pests (the first German name, #2955); `null` for diseases. */
  common_name_de: string | null;
  /** Pests and diseases name their languages here (#2936, #2955); display via `getLocalizedCatalogName`. */
  common_names_i18n?: CommonNamesI18n;
  scientific_name: string;
}

export interface TreatmentDetail {
  treatment: Treatment;
  targeted_pests: TreatmentTargetRef[];
  targeted_diseases: TreatmentTargetRef[];
}

export interface Inspection {
  key: string;
  plant_key: string;
  inspector: string;
  inspected_at: string | null;
  pressure_level: string;
  detected_pest_keys: string[];
  detected_disease_keys: string[];
  symptoms_observed: string[];
  environmental_conditions: Record<string, number> | null;
  photo_refs: string[];
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface InspectionCreate {
  inspector?: string;
  pressure_level?: string;
  detected_pest_keys?: string[];
  detected_disease_keys?: string[];
  symptoms_observed?: string[];
  environmental_conditions?: Record<string, number> | null;
  photo_refs?: string[];
  notes?: string | null;
}

export interface TreatmentApplication {
  key: string;
  treatment_key: string;
  plant_key: string;
  applied_at: string | null;
  dosage: number | null;
  water_volume_liters: number | null;
  efficacy_rating: string | null;
  applied_by: string;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TreatmentApplicationCreate {
  treatment_key: string;
  dosage?: number | null;
  water_volume_liters?: number | null;
  efficacy_rating?: string | null;
  applied_by?: string;
  notes?: string | null;
}

export interface KarenzPeriod {
  active_ingredient: string | null;
  treatment_name: string | null;
  applied_at: string | null;
  safety_interval_days: number | null;
  safe_date: string | null;
}

export interface HarvestSafety {
  can_harvest: boolean;
  blocking_treatments: Array<Record<string, unknown>>;
}

// ── REQ-007 Harvest enums ─────────────────────────────────────────────

export type HarvestType = 'partial' | 'final' | 'continuous';
export type QualityGrade = 'a_plus' | 'a' | 'b' | 'c' | 'd';
export type HarvestIndicatorType =
  'trichome' | 'color' | 'brix' | 'size' | 'days_since_flowering' | 'aroma' | 'texture' | 'foliage';
export type RipenessStage = 'immature' | 'approaching' | 'peak' | 'overripe';

// ── REQ-007 Harvest types ─────────────────────────────────────────────

export interface HarvestIndicator {
  key: string;
  indicator_type: HarvestIndicatorType;
  measurement_unit: string;
  measurement_method: string;
  observation_frequency: string;
  reliability_score: number;
  species_key: string | null;
  description: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface HarvestIndicatorCreate {
  indicator_type: HarvestIndicatorType;
  measurement_unit?: string;
  measurement_method?: string;
  observation_frequency?: string;
  reliability_score?: number;
  species_key?: string | null;
  description?: string | null;
}

export interface HarvestObservation {
  key: string;
  plant_key: string;
  observed_at: string | null;
  observer: string;
  indicator_key: string;
  measurements: Record<string, unknown>;
  ripeness_assessment: RipenessStage;
  days_to_harvest_estimate: number | null;
  photo_refs: string[];
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface HarvestObservationCreate {
  indicator_key?: string;
  observer?: string;
  measurements?: Record<string, unknown>;
  ripeness_assessment?: RipenessStage;
  days_to_harvest_estimate?: number | null;
  photo_refs?: string[];
  notes?: string | null;
}

export interface HarvestBatch {
  key: string;
  batch_id: string | null;
  plant_key: string;
  harvest_date: string | null;
  harvest_type: HarvestType;
  wet_weight_g: number | null;
  estimated_dry_weight_g: number | null;
  actual_dry_weight_g: number | null;
  quality_grade: QualityGrade | null;
  harvester: string;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface HarvestBatchCreate {
  batch_id?: string;
  harvest_type?: HarvestType;
  harvest_date?: string;
  wet_weight_g?: number | null;
  estimated_dry_weight_g?: number | null;
  harvester?: string;
  notes?: string | null;
}

export interface HarvestBatchUpdate {
  harvest_type?: HarvestType;
  wet_weight_g?: number | null;
  estimated_dry_weight_g?: number | null;
  actual_dry_weight_g?: number | null;
  quality_grade?: QualityGrade | null;
  harvester?: string;
  notes?: string | null;
}

export interface QualityAssessment {
  key: string;
  batch_key: string;
  assessed_at: string | null;
  assessed_by: string;
  appearance_score: number;
  aroma_score: number;
  color_score: number;
  defects: string[];
  overall_score: number;
  grade: QualityGrade | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface QualityAssessmentCreate {
  assessed_by?: string;
  appearance_score?: number;
  aroma_score?: number;
  color_score?: number;
  defects?: string[];
  notes?: string | null;
}

export interface YieldMetric {
  key: string;
  batch_key: string;
  yield_per_plant_g: number;
  yield_per_m2_g: number;
  total_yield_g: number;
  trim_waste_percent: number;
  usable_yield_g: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface YieldMetricCreate {
  yield_per_plant_g?: number;
  yield_per_m2_g?: number;
  total_yield_g?: number;
  trim_waste_percent?: number;
  usable_yield_g?: number;
}

export interface ReadinessIndicatorBreakdown {
  indicator_key: string;
  stage: string;
  score: number;
  reliability: number;
  weighted_contribution: number;
}

export interface ReadinessAssessment {
  overall_score: number;
  recommendation: string;
  estimated_days: number | null;
  indicators: ReadinessIndicatorBreakdown[];
}

export interface YieldStats {
  species_key: string;
  total_batches: number;
  avg_yield_per_plant_g: number;
  avg_yield_per_m2_g: number;
  total_yield_g: number;
  avg_trim_waste_percent: number;
}

// ── REQ-008 Post-Harvest types ────────────────────────────────────────

export type PostHarvestStage = 'drying' | 'curing' | 'stored' | 'released';

export type DryingMethod = 'hang_dry' | 'rack_dry' | 'dehydrator' | 'air_cure';

export type PostHarvestSpeciesType = 'flower' | 'herb' | 'root' | 'fruit' | 'mushroom';

export type MoldAlertSeverity = 'warning' | 'critical';

export type StorageVisualCondition =
  'excellent' | 'good' | 'acceptable' | 'concerning' | 'critical';

export type StorageAromaQuality = 'excellent' | 'good' | 'acceptable' | 'off' | 'moldy';

export type PesticideResidueStatus = 'untested' | 'clean' | 'within_limits' | 'residue_detected';

export interface PostHarvestBatch {
  key: string;
  harvest_batch_key: string;
  plant_key: string;
  stage: PostHarvestStage;
  species_type: PostHarvestSpeciesType;
  drying_method: DryingMethod;
  start_weight_g: number | null;
  current_weight_g: number | null;
  target_moisture_percent: number;
  dryness_progress_percent: number;
  ready_for_curing: boolean;
  snap_test_passed: boolean | null;
  water_activity: number | null;
  storage_location: string | null;
  pesticide_residue_status: PesticideResidueStatus;
  started_at: string | null;
  drying_started_at: string | null;
  curing_started_at: string | null;
  stored_at: string | null;
  released_at: string | null;
  completed_at: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface StartDryingRequest {
  harvest_batch_key: string;
  species_type?: PostHarvestSpeciesType;
  drying_method?: DryingMethod;
  start_weight_g?: number | null;
  target_moisture_percent?: number;
  notes?: string | null;
}

export interface DryingProgress {
  key: string;
  batch_key: string;
  start_weight_g: number;
  current_weight_g: number;
  target_weight_g: number;
  weight_loss_percent: number;
  dryness_progress_percent: number;
  snap_test_ready: boolean;
  snap_test_passed: boolean | null;
  over_dried: boolean;
  estimated_days_remaining: number;
  next_action: string;
  water_activity: number | null;
  co2_ppm_current: number | null;
  recorded_at: string | null;
  notes: string | null;
}

export interface DryingProgressCreate {
  current_weight_g: number;
  water_activity?: number | null;
  co2_ppm?: number | null;
  snap_test_passed?: boolean | null;
  notes?: string | null;
}

export interface StorageObservation {
  key: string;
  batch_key: string;
  weight_g: number | null;
  temperature_c: number | null;
  rh_percent: number | null;
  water_activity: number | null;
  co2_ppm: number | null;
  visual_condition: StorageVisualCondition;
  aroma_quality: StorageAromaQuality;
  defects_observed: string[];
  observer: string;
  notes: string | null;
  observed_at: string | null;
}

export interface StorageObservationCreate {
  weight_g?: number | null;
  temperature_c?: number | null;
  rh_percent?: number | null;
  water_activity?: number | null;
  co2_ppm?: number | null;
  visual_condition?: StorageVisualCondition;
  aroma_quality?: StorageAromaQuality;
  defects_observed?: string[];
  observer?: string;
  notes?: string | null;
}

export interface MoldAlert {
  key: string;
  batch_key: string;
  severity: MoldAlertSeverity;
  trigger_reason: string;
  affected_location: string;
  action_taken: string | null;
  triggered_at: string | null;
  resolved_at: string | null;
}

export interface PostHarvestBatchDetail {
  batch: PostHarvestBatch;
  latest_drying_progress: DryingProgress | null;
  open_mold_alerts: number;
}

// ── REQ-006 Task & Workflow types ─────────────────────────────────────

export type TaskStatus = 'pending' | 'in_progress' | 'completed' | 'skipped' | 'cancelled';
export type TaskPriority = 'low' | 'medium' | 'high' | 'critical';
/** Mirrors `app.common.enums.TaskCategory` (36 values; REQ-053 §12.1 added the bed-care set, #2325). */
export type TaskCategory =
  | 'maintenance'
  | 'watering'
  | 'feeding'
  | 'training'
  | 'pest_control'
  | 'harvest'
  | 'pruning'
  | 'ausgeizen'
  | 'transplant'
  | 'ipm'
  | 'observation'
  | 'monitoring'
  | 'cleaning'
  | 'care_reminder'
  | 'seasonal'
  | 'phenological'
  // REQ-053 §12.1 bed care
  | 'mulching'
  | 'weeding'
  | 'soil_loosening'
  | 'sowing'
  | 'pricking_out'
  | 'soil_amendment'
  | 'liming'
  | 'ph_adjustment'
  | 'ec_check'
  | 'flush'
  | 'thinning'
  | 'hilling'
  | 'tillage'
  | 'covering'
  | 'uncovering'
  | 'ventilating'
  | 'clearing'
  | 'soil_analysis'
  | 'rainfall'
  | 'pollinating';
export type TriggerType = 'manual' | 'time_based' | 'event_based' | 'conditional';
export type SkillLevel = 'beginner' | 'intermediate' | 'advanced' | 'expert';
export type DifficultyLevel = 'beginner' | 'intermediate' | 'advanced' | 'expert';
export type WorkflowTargetType = 'plant_instance' | 'planting_run' | 'location' | 'tank';

export interface WorkflowTemplate {
  key: string;
  name: string;
  description: string | null;
  created_by: string;
  version: string;
  species_compatible: string[];
  growth_system: string | null;
  difficulty_level: string;
  category: string;
  tags: string[];
  is_system: boolean;
  auto_generated: boolean;
  species_key: string | null;
  species_name: string;
  total_duration_days: number;
  assigned_entity_count: number;
  target_entity_types: WorkflowTargetType[];
  phase_sequence_key: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkflowTemplateCreate {
  name: string;
  description?: string | null;
  created_by?: string;
  version?: string;
  species_compatible?: string[];
  species_key?: string | null;
  growth_system?: string | null;
  difficulty_level?: string;
  category?: string;
  tags?: string[];
  is_system?: boolean;
  target_entity_types?: WorkflowTargetType[];
}

export interface WorkflowTemplateUpdate {
  name?: string;
  description?: string | null;
  version?: string;
  species_compatible?: string[];
  growth_system?: string | null;
  difficulty_level?: string;
  category?: string;
  tags?: string[];
  target_entity_types?: WorkflowTargetType[];
}

export interface ChecklistItem {
  text: string;
  done: boolean;
  order: number;
}

// Phase Definitions & Sequences

export interface PhaseDefinition {
  key: string;
  name: string;
  display_name: string;
  display_name_de: string;
  description: string;
  description_de: string;
  typical_duration_days: number;
  stress_tolerance: string;
  watering_interval_days: number | null;
  illustration: string;
  tags: string[];
  is_system: boolean;
  usage_count: number;
  created_at: string | null;
  updated_at: string | null;
}

/**
 * A species that traverses a phase definition, with the phase's typical duration
 * (FIX-01 List 2, from GET /phase-definitions/{key}/species).
 */
export interface PhaseDefinitionSpecies {
  key: string;
  scientific_name: string;
  common_names: string[];
  /** Language code -> names in preference order (REQ-001, #2902). Display via
   * `getLocalizedCommonName` (UI language -> `de` -> scientific name), never `common_names[0]`. */
  common_names_i18n?: CommonNamesI18n;
  typical_duration_days: number;
  illustration: string;
}

/**
 * A tenant's active plant instance currently in a given phase definition
 * (FIX-01 List 1, from GET /t/{slug}/plant-instances/by-phase-definition/{key}).
 * ``days_in_phase`` is derived on the client from ``current_phase_started_at``.
 */
export interface PlantInstanceInPhase {
  key: string;
  instance_id: string;
  plant_name: string | null;
  species_key: string;
  species_scientific_name: string | null;
  species_common_names: string[];
  /** Language map of the species' common names (REQ-001, #2902). */
  species_common_names_i18n?: CommonNamesI18n;
  location_key: string | null;
  location_name: string | null;
  slot_key: string | null;
  slot_label: string | null;
  current_phase_key: string | null;
  current_phase_started_at: string | null;
}

/** List-1 payload: the tenant's active instances in a phase definition + total count (R3). */
export interface PlantInstancesInPhase {
  total: number;
  items: PlantInstanceInPhase[];
}

export interface PhaseDefinitionCreate {
  name: string;
  display_name?: string;
  display_name_de?: string;
  description?: string;
  description_de?: string;
  typical_duration_days: number;
  stress_tolerance?: string;
  watering_interval_days?: number | null;
  tags?: string[];
}

export interface PhaseDefinitionUpdate {
  name?: string;
  display_name?: string;
  display_name_de?: string;
  description?: string;
  description_de?: string;
  typical_duration_days?: number;
  stress_tolerance?: string;
  watering_interval_days?: number | null;
  tags?: string[];
}

/** What a species does differently in one phase of its shared sequence (#3402); `null` = as the sequence says. */
export interface PhaseEntryOverride {
  duration_days: number | null;
  allows_harvest: boolean | null;
  /** Days in the phase before harvest opens; `null` = from its first day. */
  harvest_from_day: number | null;
}

export interface PhaseSequenceEntry {
  key: string;
  phase_sequence_key: string;
  phase_definition_key: string;
  sequence_order: number;
  override_duration_days: number | null;
  effective_duration_days: number;
  is_terminal: boolean;
  allows_harvest: boolean;
  is_recurring: boolean;
  /** Off the linear path (premature bolting, REQ-003 E6): only a manual change leads here, none leads on. */
  is_off_path?: boolean;
  /** Read-only, only on the entries of a species; duration and harvest above already contain it. */
  species_override?: PhaseEntryOverride | null;
  phase_definition: PhaseDefinition | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface PhaseSequenceEntryCreate {
  phase_definition_key: string;
  sequence_order?: number;
  override_duration_days?: number | null;
  is_terminal?: boolean;
  allows_harvest?: boolean;
  is_recurring?: boolean;
}

export interface PhaseSequenceEntryUpdate {
  phase_definition_key?: string;
  sequence_order?: number;
  override_duration_days?: number | null;
  is_terminal?: boolean;
  allows_harvest?: boolean;
  is_recurring?: boolean;
}

export interface PhaseSequence {
  key: string;
  name: string;
  display_name: string;
  display_name_de: string;
  description: string;
  description_de: string;
  species_key: string;
  cycle_type: CycleType;
  is_repeating: boolean;
  cycle_restart_entry_order: number | null;
  typical_lifespan_years: number | null;
  dormancy_required: boolean;
  vernalization_required: boolean;
  vernalization_min_days: number | null;
  photoperiod_type: PhotoperiodType;
  critical_day_length_hours: number | null;
  is_system: boolean;
  tags: string[];
  entries: PhaseSequenceEntry[];
  created_at: string | null;
  updated_at: string | null;
}

export interface PhaseSequenceCreate {
  name: string;
  display_name?: string;
  display_name_de?: string;
  description?: string;
  description_de?: string;
  cycle_type?: string;
  is_repeating?: boolean;
  cycle_restart_entry_order?: number | null;
  tags?: string[];
}

export interface PhaseSequenceUpdate {
  name?: string;
  display_name?: string;
  display_name_de?: string;
  description?: string;
  description_de?: string;
  cycle_type?: string;
  is_repeating?: boolean;
  cycle_restart_entry_order?: number | null;
  tags?: string[];
}

export interface WorkflowPhase {
  key: string;
  workflow_template_key: string;
  name: string;
  description: string;
  phase_order: number;
  duration_days: number;
  stress_tolerance: string;
  trigger_phase: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkflowPhaseCreate {
  name: string;
  description?: string;
  phase_order?: number;
  duration_days?: number;
  stress_tolerance?: string;
  trigger_phase?: string | null;
}

export interface WorkflowPhaseUpdate {
  name?: string;
  description?: string;
  phase_order?: number;
  duration_days?: number;
  stress_tolerance?: string;
  trigger_phase?: string | null;
}

export interface WorkflowPhaseSuggestion {
  name: string;
  duration_days: number;
  stress_tolerance: string;
  trigger_phase: string | null;
  used_by_species: string[];
  usage_count: number;
}

export interface TaskTemplate {
  key: string;
  name: string;
  name_de: string;
  instruction: string;
  instruction_de: string;
  description: string;
  description_de: string;
  rationale: string;
  rationale_de: string;
  category: string;
  trigger_type: string;
  trigger_phase: string | null;
  phase_display_name: string;
  phase_duration_days: number;
  phase_stress_tolerance: string;
  days_offset: number;
  stress_level: string;
  estimated_duration_minutes: number | null;
  requires_photo: boolean;
  timer_duration_seconds: number | null;
  timer_label: string | null;
  tools_required: string[];
  skill_level: string;
  optimal_time_of_day: string | null;
  workflow_template_key: string | null;
  workflow_phase_key: string | null;
  phase_definition_key: string | null;
  activity_key: string | null;
  sequence_order: number;
  recovery_days: number;
  is_optional: boolean;
  enabled: boolean;
  default_checklist: ChecklistItem[];
  require_all_checklist_items: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface TaskTemplateCreate {
  name: string;
  instruction?: string;
  category?: string;
  trigger_type?: string;
  trigger_phase?: string | null;
  days_offset?: number;
  stress_level?: string;
  estimated_duration_minutes?: number | null;
  requires_photo?: boolean;
  timer_duration_seconds?: number | null;
  timer_label?: string | null;
  tools_required?: string[];
  skill_level?: string;
  optimal_time_of_day?: string | null;
  workflow_template_key?: string | null;
  workflow_phase_key?: string | null;
  sequence_order?: number;
  default_checklist?: ChecklistItem[];
  require_all_checklist_items?: boolean;
}

export interface TaskTemplateUpdate {
  name?: string;
  instruction?: string;
  category?: string;
  trigger_type?: string;
  trigger_phase?: string | null;
  days_offset?: number;
  stress_level?: string;
  estimated_duration_minutes?: number | null;
  requires_photo?: boolean;
  timer_duration_seconds?: number | null;
  timer_label?: string | null;
  tools_required?: string[];
  skill_level?: string;
  optimal_time_of_day?: string | null;
  workflow_phase_key?: string | null;
  sequence_order?: number;
  default_checklist?: ChecklistItem[];
  require_all_checklist_items?: boolean;
}

/** REQ-006 FreeStyle task origin (#1082). Orthogonal to `TaskCategory`. */
export type TaskOrigin = 'user' | 'system' | 'pipeline';

/**
 * The origins a *machine* produced — the "machine-generated" half of the task
 * queue's provenance filter, which the server is asked for as a repeated
 * `origin` parameter (#1503).
 *
 * `satisfies` rather than a plain annotation on purpose: every entry has to be a
 * non-user origin, so a typo or a `'user'` slipping in is a compile error. That
 * the list is also *complete* — the direction that matters when a fourth origin
 * is added to {@link TaskOrigin} and the machine filter silently stops returning
 * it — cannot be expressed in the same `satisfies`, and is asserted instead by
 * `src/test/guards/queueScopeIsAskedOfTheServer.test.ts`, which reads the union
 * members out of this file.
 */
export const MACHINE_TASK_ORIGINS = ['system', 'pipeline'] as const satisfies readonly Exclude<
  TaskOrigin,
  'user'
>[];

/** Why and from when a watering reminder was deferred (REQ-037 §3.4, F-30). */
export interface WateringDeferral {
  /** Due date before the first deferral; restoring goes back to it. */
  original_due_date: string;
  /** Measured rain that contributed, in mm; `null` when the soil is moist for another reason. */
  rain_mm: number | null;
  /** Latest day (`YYYY-MM-DD`) that rain was measured on; `null` together with `rain_mm`. */
  rain_day: string | null;
}

export interface TaskItem {
  key: string;
  name: string;
  name_de: string;
  instruction: string;
  instruction_de: string;
  category: string;
  /** What a `care_reminder` task reminds of; `null` for every other task. The name is a label, never parse it. */
  reminder_type: ReminderType | null;
  /** REQ-006 FreeStyle provenance (#1082) — who produced the task, orthogonal to
   *  `category`. `'user'` for interactive tasks; `'system'`/`'pipeline'` mark a
   *  machine producer. Drives the machine-generated badge and filter. */
  origin: TaskOrigin;
  /** Free-form producer id, e.g. `'goose/leaf-analysis'` (empty for user tasks). */
  source: string;
  /** Optional producer run reference, shown on the task detail page. */
  source_run_ref: string | null;
  /** Optional producer dedupe key (idempotent machine creation). */
  external_ref: string | null;
  entity_key: string | null;
  /** Kind of the linked entity; {@link PLANT_INSTANCE_ENTITY_TYPE} for a plant. */
  entity_type: string | null;
  due_date: string | null;
  /** Set on a watering reminder or plain-water plan task that was deferred because the soil is still moist enough. */
  watering_deferral?: WateringDeferral | null;
  scheduled_time: string | null;
  status: string;
  priority: string;
  skill_level: string;
  stress_level: string;
  estimated_duration_minutes: number | null;
  actual_duration_minutes: number | null;
  requires_photo: boolean;
  photo_refs: string[];
  timer_duration_seconds: number | null;
  timer_label: string | null;
  completion_notes: string | null;
  difficulty_rating: number | null;
  quality_rating: number | null;
  tags: string[];
  checklist: ChecklistItem[];
  assigned_to_user_key: string | null;
  recurrence_rule: string | null;
  recurrence_end_date: string | null;
  parent_recurring_task_key: string | null;
  trigger_phase: string | null;
  trigger_phase_override: string | null;
  reopened_at: string | null;
  reopened_from_status: string | null;
  started_at: string | null;
  completed_at: string | null;
  activity_key: string | null;
  template_key: string | null;
  workflow_execution_key: string | null;
  watering_event_key: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TaskItemCreate {
  name: string;
  name_de?: string;
  instruction?: string;
  instruction_de?: string;
  category?: string;
  entity_key?: string | null;
  entity_type?: string | null;
  due_date?: string | null;
  scheduled_time?: string | null;
  priority?: string;
  skill_level?: string;
  stress_level?: string;
  estimated_duration_minutes?: number | null;
  requires_photo?: boolean;
  timer_duration_seconds?: number | null;
  timer_label?: string | null;
  tags?: string[];
  checklist?: ChecklistItem[];
  assigned_to_user_key?: string | null;
  recurrence_rule?: string | null;
  recurrence_end_date?: string | null;
  trigger_phase?: string | null;
}

export interface TaskItemUpdate {
  name?: string;
  instruction?: string;
  category?: string;
  due_date?: string | null;
  scheduled_time?: string | null;
  priority?: string;
  skill_level?: string;
  stress_level?: string;
  estimated_duration_minutes?: number | null;
  requires_photo?: boolean;
  timer_duration_seconds?: number | null;
  timer_label?: string | null;
  tags?: string[];
  checklist?: ChecklistItem[];
  assigned_to_user_key?: string | null;
  recurrence_rule?: string | null;
  recurrence_end_date?: string | null;
  trigger_phase_override?: string | null;
}

/** Thumbnail renditions of a task photo, or `null` while they generate. */
export interface TaskPhotoThumbnailUris {
  small: string;
  medium: string;
  large: string;
}

/**
 * One uploaded task photo (REQ-006), addressed by its NFR-013 attachment.
 *
 * Replaces the `{ url, filename, size_bytes }` shape the client used to declare:
 * that described an unauthenticated static file under `/uploads/tasks`, which
 * no endpoint ever wrote and which #1339 removed. `uri` is permission-gated, so
 * it must be fetched through the authenticated client (`AuthImage`) rather than
 * handed to an `<img src>`.
 */
export interface TaskPhoto {
  attachment_id: string;
  /** Stable, tenant-scoped download URI for the original object. */
  uri: string;
  thumbnail_uris: TaskPhotoThumbnailUris | null;
  mime_type: string;
  byte_size: number;
  original_filename: string;
}

export interface TaskCompleteRequest {
  completion_notes?: string | null;
  actual_duration_minutes?: number | null;
  photo_refs?: string[];
  difficulty_rating?: number | null;
  quality_rating?: number | null;
}

export interface TaskCloneRequest {
  target_entity_key?: string | null;
  target_entity_type?: string | null;
  due_date_offset_days?: number | null;
}

export interface TaskComment {
  key: string;
  task_key: string;
  comment_text: string;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface TaskAuditEntry {
  key: string;
  task_key: string;
  changed_at: string | null;
  changed_by: string;
  action: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
}

export interface BatchResponse {
  succeeded: string[];
  failed: { key: string; error: string }[];
}

export interface WorkflowAddTaskRequest {
  name: string;
  instruction?: string;
  category?: string;
  due_date?: string | null;
  priority?: string;
  trigger_phase?: string | null;
  estimated_duration_minutes?: number | null;
  tags?: string[];
  checklist?: ChecklistItem[];
}

export interface WorkflowExecution {
  key: string;
  workflow_template_key: string;
  entity_key: string;
  entity_type: string;
  started_at: string | null;
  completed_at: string | null;
  completion_percentage: number;
  on_schedule: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkflowInstantiateRequest {
  entity_key: string;
  entity_type: WorkflowTargetType;
}

export interface HSTValidationResult {
  can_perform: boolean;
  reason: string;
  recovery_status: string;
}

// ── REQ-023 Auth types ──────────────────────────────────────────────

export type AuthProviderType = 'local' | 'google' | 'github' | 'apple' | 'oidc';
/**
 * REQ-049 axis 1 — the ranked domain role, exactly one per membership.
 * `lead` replaced `admin`: the old value conflated "may delete domain records"
 * with "administers the tenant", and the latter moved to `AdminScope`.
 */
export type TenantRole = 'viewer' | 'grower' | 'lead';

/**
 * REQ-049 axis 2 — administrative scopes, granted in addition to the domain
 * role and independent of its rank. A viewer may hold `management`.
 */
export type AdminScope = 'management' | 'technical';
export type TenantType = 'personal' | 'organization';
export type InvitationStatus = 'pending' | 'accepted' | 'expired' | 'revoked';
export type InvitationType = 'email' | 'link';

export interface LoginRequest {
  email: string;
  password: string;
  remember_me?: boolean;
}

export interface RegisterRequest {
  email: string;
  password: string;
  display_name: string;
  /**
   * The token of a pending **e-mail** invitation for this address (#2132). Required
   * when the registration mode is `invite_only`; with a domain allowlist it admits an
   * address outside the list. A link invitation unlocks no registration.
   */
  invitation_token?: string;
}

/** Who may create an account (#2132, REQ-023 §3.2d). `closed` admits nobody, not even with an invitation. */
export type RegistrationMode = 'open' | 'invite_only' | 'closed';

/** Size of the light-mode garden shown in the take-over dialog (REQ-027 §7a.4, #1855). */
export interface TakeoverResourceCounts {
  plants: number;
  sites: number;
  planting_runs: number;
  nutrient_plans: number;
  tasks: number;
}

/**
 * `GET /system/takeover-status` (REQ-027 §7a.4, #1855) — whether the data of a former light-mode
 * installation wait to be taken over. Tenant and counts only when `eligible`.
 */
export interface TakeoverStatus {
  pending: boolean;
  eligible: boolean;
  /** The key the decision's step-up factor is bound to (`light_mode_takeover`). */
  tenant_key: string | null;
  tenant_name: string | null;
  tenant_slug: string | null;
  resource_counts: TakeoverResourceCounts | null;
}

/** `POST /system/takeover` (REQ-027 §7a.2, #1855) — the decided take-over. */
export interface TakeoverResult {
  accepted: boolean;
  tenant_slug: string | null;
  platform_admin_granted: boolean;
}

/** `GET /mode` (REQ-027) — the deployment mode, its feature flags and the registration mode (#2132). */
export interface ModeResponse {
  mode: 'light' | 'full';
  features: {
    auth: boolean;
    multi_tenant: boolean;
    privacy_consent: boolean;
  };
  registration: {
    mode: RegistrationMode;
    /** An allowlist of e-mail domains applies; the list itself is not published. */
    domain_restricted: boolean;
  };
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface UserProfile {
  key: string;
  email: string;
  display_name: string;
  email_verified: boolean;
  is_active: boolean;
  avatar_url: string | null;
  locale: string;
  timezone: string;
  last_login_at: string | null;
  created_at: string | null;
  /** Global platform-admin flag — gates admin-only UI (e.g. reference-image curation). */
  is_platform_admin: boolean;
}

export interface UserProfileUpdate {
  display_name?: string;
  avatar_url?: string | null;
  locale?: string;
  timezone?: string;
}

export interface AuthProviderInfo {
  key: string;
  provider: AuthProviderType;
  provider_email: string | null;
  provider_display_name: string | null;
  linked_at: string | null;
  last_used_at: string | null;
}

export interface SessionInfo {
  key: string;
  user_agent: string | null;
  /**
   * Self-chosen label of a device paired via QR code (#1118), capped at 64
   * characters by the backend. `null` for browser and OAuth sessions — and for
   * sessions stored before the field existed — in which case the session list
   * falls back to `user_agent`.
   */
  device_name: string | null;
  ip_address: string | null;
  created_at: string | null;
  expires_at: string;
  is_current: boolean;
  is_persistent: boolean;
}

export interface OAuthProviderListItem {
  slug: string;
  display_name: string;
  icon_url: string | null;
}

/** The network controls a key is minted with (#2137); enforced on REST and MCP alike. */
export interface ApiKeyControls {
  /** CIDR ranges; no host bits, nothing wider than /8 (IPv4) or /32 (IPv6), at most 32. */
  ip_allowlist?: string[] | null;
  /** 1..10000 requests per minute. */
  rate_limit_per_minute?: number | null;
  /** ISO timestamp with a timezone, in the future, at most 730 days ahead. */
  expires_at?: string | null;
}

export interface ApiKeyCreate extends CredentialStepUp, ApiKeyControls {
  label: string;
  tenant_scope?: string | null;
}

export interface ApiKeyCreated {
  key: string;
  label: string;
  raw_key: string;
  key_prefix: string;
  tenant_scope: string | null;
  created_at: string | null;
  ip_allowlist?: string[] | null;
  rate_limit_per_minute?: number | null;
  expires_at?: string | null;
}

export interface ApiKeySummary {
  key: string;
  label: string;
  key_prefix: string;
  tenant_scope: string | null;
  revoked: boolean;
  last_used_at: string | null;
  created_at: string | null;
  ip_allowlist?: string[] | null;
  rate_limit_per_minute?: number | null;
  expires_at?: string | null;
}

/**
 * One freshly minted QR pairing code (#1118) — the response of
 * `POST /auth/device-pairing` (201).
 *
 * `payload_version`, `server_url` and `code` are exactly the three fields the
 * scanner reads, encoded as `{"v": …, "url": …, "code": …}`; nothing else from
 * this object belongs in the QR.
 *
 * The code is a one-time credential with a lifetime of well under two minutes.
 * It must never be persisted (Redux, `localStorage`, a URL) and never rendered
 * as readable text — a bystander who reads it off the screen can pair their own
 * device. It lives in the dialog's component state and dies with it.
 */
export interface DevicePairingCreated {
  /** Version of the QR payload contract; stamped into the payload as `v`. */
  payload_version: number;
  /**
   * Base URL the paired app must call. Comes from the server's configured
   * `app_base_url` (REQ-032 QR SSOT), *not* from `window.location`: the browser
   * generating the code and the phone scanning it are not necessarily on the
   * same network path.
   */
  server_url: string;
  code: string;
  expires_at: string;
  /**
   * Seconds left at the moment the response was produced — already relative, so
   * the countdown seeds from this directly. Recomputing it from `expires_at`
   * would make the display depend on the browser's clock being correct.
   */
  expires_in: number;
}

// ── REQ-024 Tenant types ────────────────────────────────────────────

export interface Tenant {
  key: string;
  name: string;
  slug: string;
  tenant_type: TenantType;
  description: string | null;
  avatar_url: string | null;
  owner_key: string;
  max_members: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface TenantWithRole extends Tenant {
  role: TenantRole;
  admin_scopes: AdminScope[];
  /** Whether the tenant resolves for its members (`status === 'active'`). */
  is_active?: boolean;
  /**
   * Lifecycle state (#2166). Always `active` in the default listing; `pending_deletion` /
   * `orphaned` only in the answer of `listMyTenantsWithScheduledDeletion` (`api/endpoints/tenants.ts`).
   */
  status?: TenantStatus;
  /** End of the cancellable grace of a scheduled deletion; `null` otherwise. */
  deletion_scheduled_at?: string | null;
}

export interface TenantCreate {
  name: string;
  description?: string | null;
  tenant_type?: TenantType;
}

export interface TenantUpdate {
  name?: string;
  description?: string | null;
  avatar_url?: string | null;
}

export interface Membership {
  key: string;
  user_key: string;
  tenant_key: string;
  role: TenantRole;
  admin_scopes: AdminScope[];
  display_name: string;
  email: string;
  joined_at: string | null;
}

export interface Invitation {
  key: string;
  tenant_key: string;
  email: string | null;
  role: TenantRole;
  invitation_type: InvitationType;
  status: InvitationStatus;
  created_by: string;
  expires_at: string;
  created_at: string | null;
  /** How many accounts may join with it (REQ-024 AK-07, #2182); `1` for an e-mail invitation. */
  max_uses: number;
  /** Uses consumed so far; the invitation turns `accepted` with the one that reaches `max_uses`. */
  use_count: number;
}

export interface InvitationCreate {
  email: string;
  role: TenantRole;
}

/**
 * What creating an invitation answers (#2162). `accept_url` is the accept page's link with the
 * token — the one an e-mail invitation mails and the one the inviter shares. `delivered` says
 * whether the e-mail invitation's mail left (`null` for a link invitation): when it is `false`
 * the invitation exists, but nobody received it.
 */
export interface InvitationCreated {
  invitation_key: string;
  token: string;
  expires_at: string;
  accept_url: string;
  delivered: boolean | null;
  /** How many accounts may join with it (REQ-024 AK-07, #2182). */
  max_uses: number;
}

/** Bounds of `max_uses` — the backend's `INVITATION_MAX_USES_LIMIT` (REQ-024 AK-07, #2182). */
export const INVITATION_MAX_USES_LIMIT = 100;

export interface InvitationLinkCreate {
  role: TenantRole;
  /** How many accounts may join with the link, `1`..`INVITATION_MAX_USES_LIMIT`; omitted: `1`. */
  max_uses?: number;
}

export interface LocationAssignment {
  key: string;
  membership_key: string;
  location_key: string;
  tenant_key: string;
  created_at: string | null;
}

// ── REQ-019 Substrate extensions ────────────────────────────────────

export type IrrigationStrategy = 'infrequent' | 'moderate' | 'frequent' | 'continuous';

// ── REQ-022 Care Reminders ──────────────────────────────────────────

export type CareStyleType =
  | 'tropical'
  | 'succulent'
  | 'orchid'
  | 'calathea'
  | 'herb_tropical'
  | 'mediterranean'
  | 'fern'
  | 'cactus'
  // REQ-022 v2.5 outdoor presets (§3.1). The union carried only the nine
  // houseplant styles until #1505, so a profile the backend generated as
  // `outdoor_annual_veg` was not assignable here and the form's Select had no
  // option to show it. Kept in sync with the backend enum by
  // tests/contracts/test_plant_property_enum_sync.py.
  | 'outdoor_annual_veg'
  | 'outdoor_annual_ornamental'
  | 'outdoor_perennial'
  | 'fruit_tree'
  | 'berry_shrub'
  | 'rose'
  | 'frost_tender_tuber'
  | 'frost_tender_container'
  | 'winter_vegetable'
  | 'spring_bulb'
  // #1505 — the two seeded families no other preset fits
  | 'bromeliad'
  | 'aquatic'
  | 'custom';
export type ReminderType =
  | 'watering'
  | 'fertilizing'
  | 'repotting'
  | 'pest_check'
  | 'location_check'
  | 'humidity_check'
  // REQ-022 v2.5 outdoor + overwintering reminder types (§3.2)
  | 'deadheading'
  | 'tuber_dig'
  | 'storage_check'
  | 'spring_uncover'
  | 'winter_protection'
  // REQ-047 §2.5 season-/dormancy-driven control reminders
  | 'dormancy_health_check'
  | 'quarter_climate_check';
export type ConfirmAction = 'confirmed' | 'snoozed' | 'skipped';
export type WateringMethod = 'soak' | 'drench_and_drain' | 'top_water' | 'bottom_water';

/** Which source decides the watering interval of a plant (REQ-022 §3). */
export type WateringIntervalSource =
  'rest' | 'user' | 'learned' | 'species' | 'phase' | 'template' | 'unknown';

export interface CareProfileUpdate extends Partial<CareProfile> {
  /** true: the interval is the user's own, also when it equals the stored one; false: back to the generated one. */
  use_own_watering_interval?: boolean;
}

export interface CareProfile {
  key: string;
  care_style: CareStyleType;
  watering_interval_days: number;
  winter_watering_multiplier: number;
  watering_method: WateringMethod;
  water_quality_hint: string | null;
  fertilizing_interval_days: number;
  fertilizing_active_months: number[];
  repotting_interval_months: number;
  pest_check_interval_days: number;
  location_check_enabled: boolean;
  location_check_months: number[];
  humidity_check_enabled: boolean;
  humidity_check_interval_days: number;
  adaptive_learning_enabled: boolean;
  auto_create_watering_task: boolean;
  auto_create_fertilizing_task: boolean;
  auto_create_repotting_task: boolean;
  auto_create_pest_check_task: boolean;
  watering_interval_learned: number | null;
  fertilizing_interval_learned: number | null;
  /** Origin of the stored `watering_interval_days`; null when it is not known. */
  watering_interval_source?: 'user' | 'species' | 'template' | null;
  /** Interval the watering reminders use now, before season and winter care (#3465). Absent on an older server. */
  effective_watering_interval_days?: number;
  effective_watering_interval_source?: WateringIntervalSource;
  /** The effective interval with season and winter care; null while winter care or the phase stops the watering, or a plan waters. */
  watering_interval_days_now?: number | null;
  /** A nutrient plan waters the plant today and sets the dates instead of the interval. */
  watered_by_nutrient_plan?: boolean;
  /** The day (`YYYY-MM-DD`) the watering reminder is due; null whenever `watering_interval_days_now` is. */
  next_watering_on?: string | null;
  notes: string | null;
  auto_generated: boolean;
  plant_key: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface CareConfirmation {
  key: string;
  plant_key: string;
  care_profile_key: string;
  reminder_type: ReminderType;
  action: ConfirmAction;
  confirmed_at: string;
  snooze_days: number | null;
  watering_log_key: string | null;
  notes: string | null;
  interval_at_time: number | null;
}

export interface CareDashboardEntry {
  plant_key: string;
  plant_name: string;
  species_name: string | null;
  reminder_type: ReminderType;
  urgency: 'overdue' | 'due_today' | 'upcoming' | 'not_due';
  due_date: string | null;
  care_profile_key: string;
  /** The open care task: confirming the reminder means completing it. */
  task_key: string | null;
  location_key?: string | null;
  location_name?: string | null;
  photo_uri?: string | null;
  /** Moved by the soil-water balance to a day that is still ahead. */
  rain_deferred?: boolean;
  /** Names the reminder; sent back with the answer, a second one is a 409. */
  occurrence?: string;
}

/** What `GET /care-reminders/dashboard` can be limited to (REQ-022 §4). */
export interface CareDashboardFilter {
  location_key?: string;
  reminder_type?: ReminderType[];
  range_days?: number;
}

/** Settings of the `tasks_today` widget as `GET /dashboard/tasks-due` takes them. */
export interface DueTasksFilter {
  location_key?: string;
  limit: number;
  include_overdue: boolean;
}

export interface DashboardDueTask {
  key: string;
  name: string;
  name_de: string | null;
  due_date: string;
  urgency: 'overdue' | 'due_today';
  plant_key: string | null;
  plant_name: string | null;
  /** `null` without a location and with several; `location_name` then lists them. */
  location_key: string | null;
  location_name: string | null;
  /** A watering of a run's nutrient plan; its `name` is a technical key. */
  is_planned_watering?: boolean;
  planned_run?: string | null;
  planned_channel?: string | null;
}

export interface DashboardDueTasks {
  items: DashboardDueTask[];
  has_more: boolean;
}

export type PlantGrouping = 'phase' | 'location';

export interface DashboardPlantsOverview {
  plants_active: number;
  /** `key`: the phase's name or the location's key; `null` for plants without one. */
  groups: { key: string | null; name: string | null; count: number }[];
  attention_total: number;
  attention: {
    plant_key: string;
    plant_name: string;
    overdue_tasks: number;
    overdue_care: ReminderType[];
  }[];
}

// ── REQ-020 Onboarding ──────────────────────────────────────────────

export type ExperienceLevel = 'beginner' | 'intermediate' | 'expert';
export type StarterKitDifficulty = 'beginner' | 'intermediate' | 'advanced';

// ── REQ-042 Module visibility ────────────────────────────────────────
export type ModuleVisibilityState = 'enabled' | 'disabled';

export interface StarterKit {
  key: string;
  kit_id: string;
  name_i18n: Record<string, string>;
  description_i18n: Record<string, string>;
  difficulty: StarterKitDifficulty;
  icon: string;
  plant_count_suggestion: number;
  site_type: SiteType;
  species_keys: string[];
  cultivar_keys: string[];
  toxicity_warning: boolean;
  workflow_template_keys: string[];
  includes_nutrient_plan: boolean;
  nutrient_plan_keys: string[];
  tags: string[];
  sort_order: number;
}

export interface SpeciesAvailability {
  species_key: string;
  available: boolean;
}

export interface StarterKitWithAvailability extends StarterKit {
  species_availability: SpeciesAvailability[];
}

export interface PlantConfig {
  species_key: string;
  count: number;
  initial_phase: PhaseName;
}

export interface OnboardingState {
  key: string;
  user_key: string;
  completed: boolean;
  skipped: boolean;
  completed_at: string | null;
  selected_kit_id: string | null;
  selected_experience_level: ExperienceLevel | null;
  wizard_step: number;
  created_entities: Record<string, string[]>;
  site_name: string;
  site_type: string | null;
  selected_site_key: string | null;
  plant_count: number | null;
  plant_configs: PlantConfig[];
  favorite_species_keys: string[];
  favorite_nutrient_plan_keys: string[];
}

// ── REQ-020 Favorites ───────────────────────────────────────────────

export interface FavoriteEntry {
  key: string;
  target_key: string;
  target_type: string;
  source: string;
  cascade_from_key: string | null;
  favorited_at: string;
}

export interface NutrientPlanFertilizerInfo {
  key: string;
  product_name: string;
  brand: string | null;
}

export interface NutrientPlanMatch {
  plan_key: string;
  name: string;
  description: string | null;
  substrate_type: string | null;
  /** Every species the plan is linked to (#1618). */
  species_keys: string[];
  /** The requested species this plan matched, in request order (#1618). */
  matched_species: string[];
  fertilizer_count: number;
  fertilizers: NutrientPlanFertilizerInfo[];
}

// ── REQ-021 User Preferences ────────────────────────────────────────

export interface UserPreference {
  key: string;
  user_key: string;
  experience_level: ExperienceLevel;
  onboarding_completed: boolean;
  locale: string;
  theme: string;
  watering_can_liters: number;
  smart_home_enabled: boolean;
  /** UI-NFR-019 — touch-optimized kiosk shell active. */
  kiosk_enabled?: boolean;
  /** UI-NFR-019 — WCAG-AAA high-contrast theme (R-005 kiosk default, R-045 standalone). */
  high_contrast?: boolean;
  module_visibility?: Record<string, ModuleVisibilityState>;
  /** The one layout of before REQ-045 v2.0. The server derives the first dashboard from it; not read here. */
  dashboard_layout?: DashboardLayout | null;
}

// ── REQ-045 Individualisierbares Dashboard ───────────────────────────
export type DashboardBreakpoint = 'lg' | 'md' | 'sm';

export interface DashboardWidgetInstance {
  instance_id: string;
  widget_key: string;
  config?: Record<string, unknown>;
  /** Chosen with a template: the experience level does not hide it (REQ-042 §1.1). */
  shown_at_every_level?: boolean;
}

export interface WidgetPlacement {
  instance_id: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface DashboardLayout {
  schema_version: number;
  widgets: DashboardWidgetInstance[];
  placements: Partial<Record<DashboardBreakpoint, WidgetPlacement[]>>;
}

/** One view of a dashboard. `layout: null` follows the experience level (REQ-045 §3.5). */
export interface DashboardView {
  view_id: string;
  name: string | null;
  /** Counts the writes of the view; 0 while it was never stored (REQ-045 §3.2). */
  revision: number;
  layout: DashboardLayout | null;
}

/** A personal dashboard of the user in the active tenant (REQ-045 §2.1). */
export interface UserDashboard {
  key: string;
  schema_version: number;
  name: string | null;
  order: number;
  is_default: boolean;
  views: DashboardView[];
  created_at: string | null;
  updated_at: string | null;
}

export interface DashboardWidgetCatalogEntry {
  widget_key: string;
  category: string;
  default_level: ExperienceLevel;
  default_size: { w: number; h: number };
  min_size: { w: number; h: number };
  max_size: { w: number; h: number };
  required_module: string | null;
  available: boolean;
  unavailable_reason: string | null;
}

export interface DashboardWidgetCatalogResponse {
  widgets: DashboardWidgetCatalogEntry[];
}

export interface DashboardAggregatedResponse {
  generated_at: string;
  tenant_key: string;
  widgets: Record<string, unknown>;
}

// ── Watering Schedule types ──────────────────────────────────────────

export type ScheduleMode = 'weekdays' | 'interval';

export interface WateringSchedule {
  schedule_mode: ScheduleMode;
  weekday_schedule: number[];
  interval_days: number | null;
  preferred_time: string | null;
  application_method: string;
  reminder_hours_before: number;
  times_per_day: number;
}

export interface ChannelCalendarEntry {
  channel_id: string;
  label: string;
  application_method: string;
  phase_name: string;
  dates: string[];
  times_per_day: number;
}

export interface WateringScheduleCalendarResponse {
  run_key: string;
  has_schedule: boolean;
  plan_key?: string;
  plan_name?: string;
  schedule?: WateringSchedule;
  dates: string[];
  channel_calendars?: ChannelCalendarEntry[];
  times_per_day?: number;
}

export interface NutrientPlanAssignRequest {
  plan_key: string;
  assigned_by?: string;
}

export interface NutrientPlanAssignResponse {
  run_key: string;
  plan_key: string;
  edge_key: string;
}

// ── REQ-015 Calendar Types ───────────────────────────────────────────

export type CalendarEventCategory =
  | 'training'
  | 'pruning'
  | 'transplanting'
  | 'feeding'
  | 'ipm'
  | 'harvest'
  | 'maintenance'
  | 'phase_transition'
  | 'tank_maintenance'
  | 'watering_forecast'
  | 'custom';
export type CalendarEventSource =
  'task' | 'phase_transition' | 'maintenance_log' | 'watering' | 'watering_forecast';

export interface CalendarEvent {
  id: string;
  title: string;
  description: string;
  category: CalendarEventCategory;
  source: CalendarEventSource;
  color: string;
  start: string | null;
  end: string | null;
  all_day: boolean;
  plant_key: string | null;
  task_key: string | null;
  site_key: string | null;
  location_key: string | null;
  metadata: Record<string, unknown>;
}

export interface CalendarEventsResponse {
  events: CalendarEvent[];
  total: number;
}

/**
 * What a feed narrows the tenant's calendar to: event categories. A site
 * filter was stored but never applied and was removed (#2226 review SEC-003).
 */
export interface CalendarFeedFilters {
  categories: string[];
}

/**
 * A calendar feed as every read returns it. It carries no token and no
 * subscription URL: the server keeps only a hash of the token (#2171).
 */
export interface CalendarFeed {
  key: string;
  name: string;
  user_key: string;
  filters: CalendarFeedFilters;
  is_active: boolean;
  created_at: string | null;
  updated_at: string | null;
}

/**
 * Response of creating a feed or rotating its token — the only place the token
 * and its subscription URL appear. Shown once, never kept in the store.
 */
export interface CalendarFeedIssued extends CalendarFeed {
  token: string;
  ical_url: string;
}

// Sowing Calendar (REQ-015 §3.8)

export type SowingPhase =
  | 'indoor_sowing'
  | 'outdoor_planting'
  | 'growth'
  | 'harvest'
  | 'flowering'
  | 'germination'
  | 'seedling'
  | 'vegetative'
  | 'flushing'
  | 'ripening';

export interface SowingBar {
  phase: SowingPhase;
  color: string;
  start_date: string;
  end_date: string;
  label: string;
}

export interface SowingCalendarEntry {
  species_key: string;
  species_name: string;
  common_name: string;
  link_species_key: string;
  plant_category: string | null;
  bars: SowingBar[];
  /** Codes for a missing bar, e.g. `sowing_months_before_frost_end`; absent from an older backend. */
  notes?: string[];
}

export interface FrostConfig {
  last_frost_date: string;
  first_frost_date: string | null;
  eisheilige_date: string;
  /** `default` = nothing stored, the date is assumed. Absent from an older backend. */
  last_frost_source?: FrostDateSource | 'unknown' | 'default';
  eisheilige_assumed?: boolean;
  /** Greenhouse, room, tent, windowsill: frost-sensitive species are not held back. */
  protected_site?: boolean;
}

export interface SowingCalendarResponse {
  entries: SowingCalendarEntry[];
  frost_config: FrostConfig;
  year: number;
  total: number;
}

// Season Overview (REQ-015 §3.9)

export interface MonthSummary {
  month: number;
  month_name: string;
  sowing_count: number;
  harvest_count: number;
  bloom_count: number;
  task_count: number;
  top_tasks: string[];
  is_current: boolean;
}

export interface SeasonOverviewResponse {
  site_key: string;
  site_name: string;
  year: number;
  months: MonthSummary[];
}

export interface WateringConfirmRequest {
  run_key: string;
  task_key: string;
  channel_id?: string;
  /** One id per watering, kept over repeats: the server stores it once (#3493). */
  client_event_id?: string;
  measured_ec?: number;
  measured_ph?: number;
  volume_liters?: number;
  overrides?: Record<string, unknown>;
}

export interface WateringQuickConfirmRequest {
  run_key: string;
  task_key: string;
  channel_id?: string;
  /** One id per watering, kept over repeats: the server stores it once (#3493). */
  client_event_id?: string;
}

export interface WateringConfirmResponse {
  watering_event_key: string;
  feeding_events_created: number;
  task_completed: boolean;
  warnings: Record<string, unknown>[];
}

// ── Watering Volume Suggestion ────────────────────────────────────────

export interface VolumeSuggestion {
  volume_ml: number;
  volume_ml_min: number;
  volume_ml_max: number;
  source: string;
  adjustments: string[];
  /** REQ-003 E7: phase is watered without nutrients (flush/rest regime). */
  water_only?: boolean;
  /** Human-readable phase-regime note from the resolver (e.g. flush/rest/standard). */
  regime_note?: string;
}

// ── REQ-012 Import Types ─────────────────────────────────────────────

export type EntityType = 'species' | 'cultivar' | 'botanical_family';
export type DuplicateStrategy = 'skip' | 'update' | 'fail';
export type ImportJobStatus =
  'uploaded' | 'validating' | 'preview_ready' | 'confirmed' | 'importing' | 'completed' | 'failed';
export type RowStatus = 'valid' | 'invalid' | 'duplicate';

export interface RowValidationError {
  field: string;
  message: string;
  value: string;
}

export interface PreviewRow {
  row_number: number;
  data: Record<string, string>;
  status: RowStatus;
  errors: RowValidationError[];
  duplicate_key: string | null;
}

export interface ImportResult {
  created: number;
  updated: number;
  skipped: number;
  failed: number;
  errors: string[];
}

export interface ImportJob {
  key: string;
  entity_type: EntityType;
  status: ImportJobStatus;
  filename: string;
  row_count: number;
  duplicate_strategy: DuplicateStrategy;
  preview_rows: PreviewRow[];
  result: ImportResult | null;
  error_message: string | null;
  created_at: string | null;
}

// Activities (Stammdaten)

export interface Activity {
  key: string;
  tenant_key: string;
  name: string;
  name_de: string;
  description: string;
  description_de: string;
  category: ActivityCategory;
  stress_level: StressLevel;
  skill_level: SkillLevel;
  recovery_days_default: number;
  recovery_days_by_species: Record<string, number>;
  forbidden_phases: string[];
  restricted_sub_phases: string[];
  tools_required: string[];
  estimated_duration_minutes: number | null;
  requires_photo: boolean;
  species_compatible: string[];
  is_system: boolean;
  sort_order: number;
  tags: string[];
  created_at: string | null;
  updated_at: string | null;
}

export interface ActivityCreate {
  name: string;
  name_de?: string;
  description?: string;
  description_de?: string;
  category?: ActivityCategory;
  stress_level?: StressLevel;
  skill_level?: SkillLevel;
  recovery_days_default?: number;
  recovery_days_by_species?: Record<string, number>;
  forbidden_phases?: string[];
  restricted_sub_phases?: string[];
  tools_required?: string[];
  estimated_duration_minutes?: number | null;
  requires_photo?: boolean;
  species_compatible?: string[];
  sort_order?: number;
  tags?: string[];
}

// ── Activity Plans ──

export interface TaskTemplateResponse {
  key: string;
  name: string;
  name_de: string;
  instruction: string;
  instruction_de: string;
  trigger_phase: string | null;
  phase_display_name: string;
  phase_duration_days: number;
  phase_stress_tolerance: string;
  days_offset: number;
  rationale: string;
  rationale_de: string;
  category: string;
  stress_level: string;
  skill_level: string;
  estimated_duration_minutes: number | null;
  tools_required: string[];
  recovery_days: number;
  is_optional: boolean;
  enabled: boolean;
  activity_key: string | null;
  description: string;
  description_de: string;
}

export interface ActivityPlanResponse {
  workflow_template_key: string;
  name: string;
  species_name: string;
  species_key: string | null;
  auto_generated: boolean;
  growth_system: string | null;
  skill_level_filter: string | null;
  total_activities: number;
  total_duration_days: number;
  /**
   * True while this plan is still the globally generated shared template every
   * tenant reads (#1003). The first edit materialises a private copy owned by
   * this tenant, after which it is false. Nothing else distinguishes the two.
   */
  is_shared_template: boolean;
  templates: TaskTemplateResponse[];
}

export interface ActivityPlanGenerateRequest {
  species_key: string;
  lifecycle_key?: string | null;
  growth_system?: string | null;
  skill_level?: string | null;
  force_regenerate?: boolean;
}

export interface ActivityPlanApplyRequest {
  workflow_template_key: string;
  plant_key?: string | null;
  run_key?: string | null;
}

export interface ActivityPlanApplyResponse {
  created_count: number;
  task_keys: string[];
  plant_count: number | null;
  total_tasks: number | null;
}

export interface TaskTemplateUpdateRequest {
  enabled?: boolean | null;
  days_offset?: number | null;
  trigger_phase?: string | null;
}

// ── Admin Platform Types ──────────────────────────────────────────────

/**
 * Lifecycle state of a tenant (REQ-024 AK-65, #2123) — mirrors `TenantStatus` in the
 * backend. Only `active` resolves for its members; `orphaned` marks an organization an
 * account deletion left without anybody who can administer it (#2134); `importing` is a tenant a
 * platform admin's import is still writing (#2138).
 */
export type TenantStatus =
  'active' | 'suspended' | 'pending_deletion' | 'orphaned' | 'deleted' | 'importing';

/**
 * Response of `DELETE /tenants/{slug}` and `DELETE /admin/platform/tenants/{key}`.
 * Since #1792 both answer `202 Accepted` with this body. Since #2123 a deletion with a
 * grace period is `scheduled` (until `scheduled_for`, cancellable); with a grace of 0 the
 * deletion is recorded and the tenant frozen, the erasure itself runs afterwards in a worker.
 */
export interface TenantDeletionAccepted {
  tenant_key: string;
  /** `scheduled` inside the grace; `in_progress` for a deletion just recorded; `partially_completed` for one an earlier run left open. */
  status: 'scheduled' | 'in_progress' | 'partially_completed' | 'completed';
  requested_at: string | null;
  /** End of the cancellable grace (#2123); `null` when the erasure runs at once. */
  scheduled_for?: string | null;
  message: string;
}

/**
 * The step-up every tenant deletion carries (#1791) — `DELETE /tenants/{slug}`
 * and `DELETE /admin/platform/tenants/{key}` alike. `confirm_slug` is the
 * tenant's slug typed back; `password` is the requester's current password,
 * omitted only by an account that signs in through a federated provider alone.
 * The answer is a {@link TenantDeletionAccepted} (202, #1792).
 */
export interface TenantDeleteRequest {
  confirm_slug: string;
  password?: string;
  /** E-mailed one-time code of a requester without a local password (#1815). */
  step_up_code?: string;
  /**
   * One-time token of a fresh sign-in at the requester's identity provider
   * (#1815): 5 minutes, single use, bound to the account and the act.
   */
  step_up_token?: string;
}

export interface ErasurePreviewTenant {
  /** The caller's own tenant name — never another member's. */
  name: string;
  /** How many other active members lose the tenant with it; a count only. */
  other_member_count: number;
}

/**
 * What an account erasure does to an organization the account is a member of (#2134):
 * the last `management` holder hands it to the longest-serving lead, or the organization
 * is left without anybody who can administer it and becomes `orphaned`.
 */
export interface ErasurePreviewOrganization {
  /** The organization's name — the subject is a member of it. */
  name: string;
  outcome: 'management_passes_to_lead' | 'orphaned';
}

/** GET /privacy/erasure-preview (REQ-025 AK-FK-06, #1824; organizations since #2134). */
export interface ErasurePreview {
  personal_tenants: ErasurePreviewTenant[];
  /** Only the organizations the erasure changes; absent from a backend older than #2134. */
  organizations?: ErasurePreviewOrganization[];
}

/**
 * The 202 body of `DELETE /admin/platform/users/{key}` (#1949): the erasure is recorded, the
 * account closed and the other members told; the erasure itself runs afterwards in a worker.
 */
export interface AccountDeletionAccepted {
  /** Key of the erasure request: poll `GET /admin/platform/erasures/{erasure_key}` for the outcome. */
  erasure_key: string;
  /** `scheduled`/`in_progress` for a run just recorded; `partially_completed` for one an earlier run left open. */
  status: 'scheduled' | 'in_progress' | 'completed' | 'partially_completed';
  requested_at: string | null;
  message: string;
}

/** `GET /admin/platform/erasures/{erasure_key}` (#1949) — an account erasure's progress; names no account. */
export interface ErasureStatus {
  key: string;
  status: 'scheduled' | 'in_progress' | 'completed' | 'partially_completed';
  requested_at: string | null;
  completed_at?: string | null;
  retained_reason?: string | null;
}

/**
 * Step-up body of the three account-erasure routes (#1813, #1814):
 * `DELETE /users/me`, `POST /privacy/erasure`, `DELETE /admin/platform/users/{key}`
 * (which answers an {@link AccountDeletionAccepted}, 202, #1949).
 * `confirm_email` is the e-mail of the account being erased; `password` is the
 * *requester's* current password, omitted by a federated-only account.
 */
export interface AccountErasureRequest {
  confirm_email: string;
  password?: string;
  /** E-mailed one-time code of a requester without a local password (#1815). */
  step_up_code?: string;
  /**
   * One-time token of a fresh sign-in at the requester's identity provider
   * (#1815): 5 minutes, single use, bound to the account and the act.
   */
  step_up_token?: string;
}

/**
 * The act an e-mailed step-up code confirms (review SEC-003). A code requested
 * for one act does not confirm another — mirrors `StepUpAction` in the backend's
 * `step_up_service.py`.
 */
export type StepUpAction =
  | 'account_erasure'
  | 'admin_account_erasure'
  | 'tenant_deletion'
  | 'password_change'
  | 'email_change'
  // #1847 — minting or removing a sign-in credential of the own account.
  | 'api_key_creation'
  | 'device_pairing'
  | 'provider_unlink'
  // #1857 — a platform admin raising another account's trust (email_verified, is_active).
  | 'admin_account_update'
  // #1883 — a platform admin creating, repointing or deleting an OIDC provider configuration.
  | 'oidc_provider_change'
  // #2009 — a platform admin deactivating (or reactivating) a whole tenant.
  | 'admin_tenant_update'
  // #2009 — a platform admin removing a member from a tenant.
  | 'admin_membership_removal'
  // #2032 — a platform admin changing a member's role (demoting a tenant's last lead).
  | 'admin_membership_role_change'
  // #2032 — a tenant's member administrator (the `management` scope) removing a member.
  | 'tenant_member_removal'
  // #2032 — a tenant's member administrator changing a member's role.
  | 'tenant_member_role_change'
  // #2106 — a platform admin adding an account to a tenant (bound to `<tenant_key>|<user_key>`).
  | 'admin_membership_add'
  // #2123 — cancelling a scheduled tenant deletion (bound to the tenant's key).
  | 'tenant_erasure_cancel'
  // #2137 — a tenant's lead (technical scope) creating, re-keying or removing a service account
  // (bound to the tenant's key, or to `<tenant_key>|<service_account_key>`).
  | 'service_account_change'
  // #2138 — a tenant's management (or a platform admin) exporting a tenant (bound to the tenant's key).
  | 'tenant_export'
  // #2138 — a platform admin importing a tenant archive as a new tenant
  // (bound to `archive:<first 32 hex of the upload's SHA-256>`).
  | 'tenant_import'
  // #1855 — deciding the take-over of the former light-mode garden (bound to its key).
  | 'light_mode_takeover'
  // REQ-055 PS-SEC-014 (F-42) — a platform admin blocking or releasing a plant profile (bound to its key).
  | 'plant_identity_moderation'
  // REQ-055 F-43 — deleting a plant's profile (bound to the profile's key).
  | 'plant_identity_deletion'
  // REQ-055 PS-SEC-014 (F-46) — linking an account for the whole garden (bound to the tenant's key) and
  // disconnecting one (bound to the connection's key).
  | 'social_connection_create'
  | 'social_connection_disconnect';

/**
 * The step-up a credential change carries in its body (#1847, #1857, REQ-023
 * §3.9) — mirrors `CredentialStepUp` in the backend's `auth/schemas.py`.
 *
 * Which field is needed is the backend's rule: `current_password` for an
 * account with a local password; for one without, `step_up_token` from a fresh
 * sign-in at its identity provider or `step_up_code` from
 * `POST /users/me/step-up-code`. Only the supplied fields are sent.
 */
export interface CredentialStepUp {
  current_password?: string;
  step_up_code?: string;
  step_up_token?: string;
}

/** Body of `POST /users/me/step-up-code`. */
export interface StepUpCodeRequest {
  action: StepUpAction;
  /** What the act acts on (#1884) — required for a targeted act, absent for any other. */
  target?: string;
}

/**
 * `POST /users/me/step-up-code` (#1815): a one-time code was e-mailed to the
 * requester, who has no local password to confirm a step-up with.
 */
export interface StepUpCodeSent {
  /** ISO-8601 instant after which the code is rejected. */
  expires_at: string;
  /** Lifetime of the code in seconds. */
  expires_in: number;
}

/** Body of `POST /users/me/step-up/oidc` (#1815). */
export interface StepUpReauthRequest {
  action: StepUpAction;
  /** What the act acts on (#1884) — required for a targeted act, absent for any other. */
  target?: string;
  /** Key of one of the account's linked providers; omitted: the backend picks the first capable one. */
  provider_key?: string;
  /** 32 hex characters; returned unchanged beside the token or error on the callback (SEC-005). */
  client_nonce?: string;
}

/** `POST /users/me/step-up/oidc` (#1815): where to send the browser for the fresh sign-in. */
export interface StepUpReauthStart {
  authorization_url: string;
}

/** Body of `POST /users/me/password`. */
export interface PasswordChangeRequest {
  /** `null` for an account without a local password (setting the first one). */
  current_password: string | null;
  new_password: string;
  /** E-mailed one-time code, required when the account has no local password (#1815). */
  step_up_code?: string;
  /**
   * One-time token of a fresh sign-in at the requester's identity provider
   * (#1815): 5 minutes, single use, bound to the account and the act.
   */
  step_up_token?: string;
}

export interface AdminTenant {
  key: string;
  name: string;
  slug: string;
  tenant_type: TenantType;
  description: string | null;
  owner_user_key: string;
  /** Derived from `status` — `true` only for `active`. */
  is_active: boolean;
  /** Lifecycle state (#2123); absent only from a backend older than #2123. */
  status?: TenantStatus;
  /** When a `pending_deletion` / `orphaned` tenant is erased (#2123). */
  deletion_scheduled_at?: string | null;
  is_platform: boolean;
  max_members: number;
  member_count: number;
  created_at: string | null;
  updated_at: string | null;
  /** REQ-056 §7.1 (#2142) — the plan whose quotas apply; absent only from a backend older than #2142. */
  plan_key?: string;
}

/**
 * `GET /admin/platform/tenants/{key}` (REQ-056 §7.7, #2142): one tenant with its plan and, per quota
 * dimension, the effective limit and the usage — the lead-only dimensions included.
 */
export interface AdminTenantDetail extends AdminTenant {
  entitlements: TenantEntitlements;
}

// ── Plan catalogue and quotas (REQ-056 §7) ──────────────────────────

/** A quota a plan can set for a tenant (REQ-056 §7.2), mirrors the backend `EntitlementDimension`. */
export type EntitlementDimension =
  | 'members'
  | 'service_accounts'
  | 'storage_mb'
  | 'photos_per_instance'
  | 'plant_identities'
  | 'ai_calls_per_user_day'
  | 'ai_calls_per_tenant_day'
  | 'ai_tokens_per_tenant_day';

/**
 * The limits of a plan. `null` (or absent) = **the instance setting**; `0` = **unlimited** for
 * `storage_mb` / `photos_per_instance` and **budget off** (no limit) for the three AI budgets —
 * never "nothing allowed". `members`, `service_accounts` and `plant_identities` are at least 1.
 */
export type PlanLimits = Partial<Record<EntitlementDimension, number | null>>;

/** `GET/POST/PATCH /admin/platform/plans` (REQ-056 §7.6). */
export interface Plan {
  key: string;
  name: string;
  description: string | null;
  limits: PlanLimits;
  /** The dimensions this plan sets to `0` — unlimited (storage, photos) or budget off (AI). */
  unlimited: EntitlementDimension[];
  is_default: boolean;
  /** How many tenants point at the plan; a plan in use cannot be deleted (409). */
  tenant_count: number;
  created_at: string | null;
  updated_at: string | null;
}

/** `POST /admin/platform/plans`. A new plan is never the default; mark it with `PATCH` afterwards. */
export interface PlanCreate {
  key: string;
  name: string;
  description?: string | null;
  limits?: PlanLimits;
}

/** `PATCH /admin/platform/plans/{plan_key}` — only the fields sent change; `is_default: false` is refused. */
export interface PlanUpdate {
  name?: string;
  description?: string | null;
  limits?: PlanLimits;
  is_default?: true;
}

/** One dimension of a tenant's quotas: `limit: null` = unlimited, `used: null` = not counted per tenant. */
export interface EntitlementUsage {
  dimension: EntitlementDimension;
  limit: number | null;
  used: number | null;
}

/** `GET /tenants/{slug}/entitlements` (REQ-056 §7.7). */
export interface TenantEntitlements {
  plan: { key: string; name: string };
  limits: EntitlementUsage[];
}

/**
 * State of a tenant export (REQ-056 §8, #2138) — mirrors `TenantExportStatus` in the backend's
 * `domain/models/tenant_export.py`: `pending` → `running` → `completed` / `failed` → `expired`.
 */
export type TenantExportStatus = 'pending' | 'running' | 'completed' | 'failed' | 'expired';

/** Who asked for the export (REQ-056 §8.2). */
export type TenantExportOrigin = 'tenant_management' | 'platform_admin';

/**
 * The only failure reasons the backend puts on the record — never an exception text. `too_large`:
 * past the export limit (quota + 10 %, at most the import limit); `not_importable`: the import of
 * this installation would refuse the archive (REQ-056 §8.3 v1.9, #3140).
 */
export type TenantExportFailureReason =
  | 'too_large'
  | 'not_importable'
  | 'tenant_not_exportable'
  | 'storage_unavailable'
  | 'internal_error';

/** Why an import has no place for a shared catalogue entry of an archive (REQ-056 §8.4, F-56). */
export type CatalogueRefusalReason =
  | 'missing'
  | 'ambiguous'
  | 'ambiguous_in_source'
  | 'name_reused'
  | 'own_species'
  | 'unnamed'
  // F-62: a species the garden brings whose scientific name is taken here; never says by whom.
  | 'already_exists';

/** A shared catalogue entry an archive names, as `CatalogueRefusalResponse` of the backend. */
export interface CatalogueRefusal {
  /** The collection, e.g. `species`. */
  catalogue: string;
  /** The entry as the archive names it; its key in the archive when it has no name. */
  name: string;
  reason: CatalogueRefusalReason;
  /** `false`: `name` is only a key, never to be shown. Missing on a record from before F-57. */
  named?: boolean;
  /** How many records of the archived garden refer to the entry; `null` when nobody counted. */
  affected_records?: number | null;
  /** The shared care plan the entry is or belongs to, when {@link ImportCarePlanResult} can be asked for. */
  care_plan?: string | null;
}

/** One shared care plan of a refused import (F-57) — `TenantImportCarePlanResponse`. */
export interface ImportCarePlanResult {
  name: string;
  /** `postponed`: one call generates a limited number; the same call again generates the next ones. */
  outcome: 'created' | 'exists' | 'unavailable' | 'postponed';
}

/**
 * One tenant export request — `TenantExportResponse` of `POST/GET /tenants/{slug}/exports`.
 * The archive itself is read through the download route.
 */
export interface TenantExport {
  key: string;
  status: TenantExportStatus;
  origin: TenantExportOrigin;
  failure_reason: TenantExportFailureReason | null;
  /** `not_importable`: the import's limit the archive violated (part names and numbers, no content). */
  failure_detail: string | null;
  /** `not_importable`: at most 200 affected entries (part and object paths). */
  failure_entries: string[];
  /** `completed`: catalogue entries an import of this archive refuses until they are settled (F-56). */
  catalogue_notes?: CatalogueRefusal[];
  /** How many such entries there are; `catalogue_notes` holds at most 200. */
  catalogue_notes_total?: number | null;
  /** The archive has a format no import takes any more. */
  format_outdated?: boolean;
  size_bytes: number | null;
  /** Rows per archive part (`collections/<name>.jsonl`, …). */
  counts: Record<string, number>;
  requested_at: string;
  completed_at: string | null;
  /** When the archive is removed (NFR-011 R-05, 72 h); the download answers 404 after. */
  expires_at: string | null;
}

/**
 * State of a tenant import (REQ-056 §8.4, #2138, F-17) — mirrors `TenantImportStatus` in the
 * backend's `domain/models/tenant_export.py`: `pending` → `validating` (the pre-check) →
 * `awaiting_start` (the preview, nothing founded yet) → `queued` → `running` → `completed`;
 * `failed` when the pre-check refused the archive; `cleanup_pending` when a failed run left rows
 * the hourly sweep still has to remove. A started run that fails returns to `awaiting_start`
 * with its `failure_reason` and can be started again without a new upload. `expired` (F-33): nobody
 * started the pre-checked archive within 24 hours of its upload — the archive is deleted, the
 * member preview emptied, a start refused.
 */
export type TenantImportStatus =
  | 'pending'
  | 'validating'
  | 'awaiting_start'
  | 'queued'
  | 'running'
  | 'completed'
  | 'failed'
  | 'cleanup_pending'
  | 'expired';

/**
 * Phase of a running import (F-33) — `TenantImportPhase`: `validating` while the stored archive is
 * read and verified again, `writing` while the garden is founded and its rows are written,
 * `readings` while the archive's raw readings are written and their hourly and daily values built (F-16).
 */
export type TenantImportPhase = 'validating' | 'writing' | 'readings';

/**
 * One member of the archive as the pre-check found it (F-17) — `TenantImportMemberResponse`.
 * The role and scopes are the archive's and only a pre-selection; never a grant.
 */
export interface TenantImportMember {
  /** The member's account key **in the archive** — the key of its `member_mapping` entry. */
  user_key: string;
  display_name: string | null;
  role: string;
  admin_scopes: string[];
}

/**
 * One tenant import — `TenantImportResponse` of `POST /admin/platform/tenant-imports` and
 * `GET /admin/platform/tenant-imports/{import_key}`. The report holds counts only, no contents.
 */
export interface TenantImport {
  key: string;
  status: TenantImportStatus;
  /** The archive's format, e.g. `kamerplanter-tenant-export/2`. */
  source_format: string;
  /** The new tenant's key, once the run founded it. */
  target_tenant_key: string | null;
  plan_key: string | null;
  /**
   * This installation signed the archive; `false` = foreign, unsigned or changed; `null` until the
   * background run has read the archive — the upload answer no longer opens it (REQ-056 §8.4 v1.9).
   */
  verified: boolean | null;
  /**
   * What the confirmation and an e-mailed code for `tenant_import` are bound to
   * (`archive:<first 32 hex of the SHA-256>`); `null` only for a record without a stored upload.
   */
  step_up_target: string | null;
  /** Name and short name of the archived garden, once the pre-check has read `tenant.json`. */
  source_name: string | null;
  source_slug: string | null;
  /** How many members the archive holds — shown to every platform admin. */
  member_count: number;
  /** The caller holds an own confirmation of this archive (≤ 1 hour): names and start are open. */
  members_visible: boolean;
  /** When the caller's own confirmation expires; `null` without one. */
  confirmed_until: string | null;
  /** The archive's members — empty unless `members_visible`. */
  members: TenantImportMember[];
  /** Who uploaded the archive, and who started the import last (account keys). */
  requested_by_user_key: string;
  started_by_user_key: string | null;
  started_at: string | null;
  /** The phase while `running`; `null` otherwise (F-33). */
  phase: TenantImportPhase | null;
  /** Rows written per collection. */
  report: Record<string, number>;
  /**
   * An `IMPORT_*` or quota code; never an exception text. On `failed` the pre-check's refusal; on
   * `awaiting_start` the failure of the last started run (the import can be started again).
   */
  failure_reason: string | null;
  /** At most 200 entries the failure names, for every code — identifiers, never a content. */
  failure_entries: string[];
  /** The `IMPORT_MISSING_CATALOG_ENTRIES` subset of `failure_entries` (older records carry only this). */
  missing_catalog_entries: string[];
  /** The catalogue entries the failure names, each with its reason (F-56). */
  catalogue_refusals?: CatalogueRefusal[];
  /** How many entries there are, listed or not; `null` when that is not known. */
  failure_entries_total?: number | null;
  /**
   * Shared templates and nutrient plans this installation lacks and only records of the garden's past refer to: those
   * records stay, without the link (#3510). Before the start what will happen, after the run what happened; at most 200.
   */
  emptied_catalogue_entries?: CatalogueRefusal[];
  /** How many such entries there are, listed or not; `null` before the pre-check and on older records. */
  emptied_catalogue_entries_total?: number | null;
  /** How many records lose a link, each counted once. */
  emptied_records?: number | null;
  requested_at: string;
  completed_at: string | null;
}

/**
 * One pre-check or import in the platform admin's list (F-33) — `TenantImportListEntryResponse` of
 * `GET /admin/platform/tenant-imports`. Never a member name: those stay behind the admin's own
 * confirmation of the record. Names of admins and of the target garden are read when the list is
 * read; `null` for an account or a garden that is gone.
 */
export interface TenantImportListEntry {
  key: string;
  status: TenantImportStatus;
  phase: TenantImportPhase | null;
  verified: boolean | null;
  requested_at: string;
  started_at: string | null;
  completed_at: string | null;
  /** Name and short name of the archived garden, once the pre-check has read `tenant.json`. */
  source_name: string | null;
  source_slug: string | null;
  target_tenant_key: string | null;
  target_tenant_name: string | null;
  target_tenant_slug: string | null;
  requested_by_user_key: string;
  requested_by_name: string | null;
  started_by_user_key: string | null;
  started_by_name: string | null;
  /** The pre-check's refusal (`failed`) or the failure of the last started run. */
  failure_reason: string | null;
  /** At most 200 entries the failure names — identifiers, never a content. */
  failure_entries: string[];
  failure_entries_total?: number | null;
  /** The catalogue entries among them with reason and number of records, as on the import itself. */
  catalogue_refusals?: CatalogueRefusal[];
}

/**
 * What the importing admin confirms for one member of the archive (REQ-056 §8.4 step 4) — the
 * value of one `member_mapping` entry, keyed by the member's user key **in the archive**. The role
 * and scopes are the admin's, never the archive's; the address must belong to an existing account.
 */
export interface TenantImportMemberGrant {
  email: string;
  role: TenantRole;
  admin_scopes: AdminScope[];
}

/** Body of `POST /admin/platform/tenant-imports/{import_key}/start` (F-17). */
export interface TenantImportStartRequest {
  /** Archive user key (`members[].user_key`) → account and confirmed role; unmapped = pseudonymised. */
  member_mapping: Record<string, TenantImportMemberGrant>;
  /** Plan of the new garden; omitted = the installation's default plan. */
  plan_key?: string;
}

export interface AdminUserTenantRole {
  tenant_key: string;
  tenant_name: string;
  tenant_slug: string;
  role: TenantRole;
}

export interface AdminUser {
  key: string;
  email: string;
  display_name: string;
  is_active: boolean;
  email_verified: boolean;
  last_login_at: string | null;
  created_at: string | null;
  tenant_count: number;
  roles: AdminUserTenantRole[];
}

export interface AdminPlatformStats {
  total_users: number;
  active_users: number;
  total_tenants: number;
  active_tenants: number;
  total_memberships: number;
}

/**
 * `PATCH /admin/platform/tenants/{key}`. The step-up fields are the **admin's
 * own** (#2009) and are needed only when `is_active` changes — deactivating
 * locks every member out; they are never written to the tenant.
 */
export interface AdminTenantUpdate extends CredentialStepUp {
  name?: string;
  description?: string;
  max_members?: number;
  is_active?: boolean;
  /** REQ-056 §7.6 (#2142) — assign another plan; no step-up. 422 for the platform tenant or an unknown plan. */
  plan_key?: string;
}

/**
 * `PATCH /admin/platform/users/{key}`. The step-up fields are the **admin's
 * own** (#1857) and are needed only when `email_verified` or `is_active` turns
 * true; they are never written to the user.
 */
export interface AdminUserUpdate extends CredentialStepUp {
  display_name?: string;
  is_active?: boolean;
  email_verified?: boolean;
}

export interface AdminTenantMember {
  membership_key: string;
  user_key: string;
  display_name: string;
  email: string;
  role: TenantRole;
  is_active: boolean;
  joined_at: string | null;
}

export interface AdminAddMemberRequest {
  user_key: string;
  role: TenantRole;
}

export interface AdminUserMembership {
  membership_key: string;
  tenant_key: string;
  tenant_name: string;
  tenant_slug: string;
  role: TenantRole;
  is_active: boolean;
  joined_at: string | null;
}

export interface AdminAddUserToTenantRequest {
  tenant_key: string;
  role: TenantRole;
}

// ── Notifications (REQ-030) ──────────────────────────────────────────

export type NotificationUrgency = 'low' | 'normal' | 'high' | 'critical';
export type NotificationStatusValue = 'pending' | 'delivered' | 'failed';

export interface NotificationAction {
  action_id: string;
  title: string;
  uri: string | null;
}

export interface NotificationResponse {
  key: string;
  tenant_key: string;
  user_key: string;
  notification_type: string;
  title: string;
  body: string;
  urgency: NotificationUrgency;
  data: Record<string, unknown>;
  actions: NotificationAction[];
  image_url: string | null;
  group_key: string | null;
  channels_sent: string[];
  channels_failed: string[];
  status: NotificationStatusValue;
  read_at: string | null;
  acted_at: string | null;
  /** The action taken (`confirm`, `dismiss`, …); `null` when the source was completed elsewhere. */
  acted_action_id: string | null;
  escalation_level: number;
  parent_notification_key: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface NotificationListResponse {
  items: NotificationResponse[];
  total: number;
  unread_count: number;
}

export interface UnreadCountResponse {
  unread_count: number;
}

export interface ChannelPreference {
  enabled: boolean;
  priority: number;
  config: Record<string, unknown>;
}

export interface QuietHoursPreference {
  enabled: boolean;
  start: string;
  end: string;
  timezone: string;
}

export interface BatchingPreference {
  enabled: boolean;
  window_minutes: number;
  max_batch_size: number;
}

export interface EscalationPreference {
  watering_enabled: boolean;
  escalation_days: number[];
}

export interface TypeOverride {
  channels: string[];
  ignore_quiet_hours: boolean;
}

export interface DailySummaryPreference {
  enabled: boolean;
  time: string;
  channel: string;
}

export interface NotificationPreferencesResponse {
  key: string | null;
  user_key: string;
  channels: Record<string, ChannelPreference>;
  quiet_hours: QuietHoursPreference;
  batching: BatchingPreference;
  escalation: EscalationPreference;
  type_overrides: Record<string, TypeOverride>;
  daily_summary: DailySummaryPreference;
  created_at: string | null;
  updated_at: string | null;
}

export interface NotificationPreferencesRequest {
  channels: Record<string, ChannelPreference>;
  quiet_hours: QuietHoursPreference;
  batching: BatchingPreference;
  escalation: EscalationPreference;
  type_overrides: Record<string, TypeOverride>;
  daily_summary: DailySummaryPreference;
}

export interface ChannelStatusResponse {
  channel_key: string;
  healthy: boolean;
  supports_actions: boolean;
  supports_batching: boolean;
}

export interface TestNotificationResponse {
  status: string;
  channel_key: string;
  success: boolean;
  error: string | null;
}

// Web Push (PWA notification channel)

export interface PwaVapidPublicKeyResponse {
  vapid_public_key: string;
}

export interface PwaSubscribeRequest {
  endpoint: string;
  p256dh: string;
  auth: string;
  user_agent: string;
}

export interface PwaSubscribeResponse {
  endpoint: string;
}

export interface PwaUnsubscribeRequest {
  endpoint: string;
}

// REQ-025 — Privacy / consent (Art. 7 DSGVO)

export interface ConsentRecord {
  purpose: string;
  label: string;
  description: string;
  legal_basis: string;
  required: boolean;
  granted: boolean;
  granted_at: string | null;
  revoked_at: string | null;
  /** Text version the record was granted or revoked under (REQ-025 v1.41); `null` without a record. */
  consent_version: string | null;
  /** Current text version of the purpose; a grant counts only when both are equal. */
  purpose_version: string;
}

// REQ-025 Art. 16 — e-mail change (#1841, #1848)

/**
 * Body of `POST /privacy/email-change` — the new address and the shared step-up
 * (REQ-023 §3.9). Only one factor is sent: `password` for an account with a
 * local password (the field is `password` here, not `current_password`), else
 * `step_up_token` of a fresh sign-in or `step_up_code` e-mailed for the act
 * `email_change`.
 */
export interface EmailChangeCreateRequest {
  new_email: string;
  password?: string;
  step_up_code?: string;
  step_up_token?: string;
}

export type EmailChangeStatus = 'pending' | 'confirmed' | 'expired' | 'cancelled';

/** `201` of `POST /privacy/email-change`: the request waits for the link sent to `new_email`. */
export interface EmailChangeResponse {
  key: string;
  new_email: string;
  status: EmailChangeStatus;
  requested_at: string | null;
  expires_at: string;
  confirmed_at?: string | null;
}

/** `200` of the public token routes `/privacy/email-change/confirm` and `/revert`. */
export interface PrivacyMessageResponse {
  message: string;
}

// REQ-029 / REQ-029-A — AI plant identification (Phase 1: Pl@ntNet-first)

/** Plant organ shown in the photo — improves identification accuracy. */
export type PlantOrgan = 'leaf' | 'flower' | 'fruit' | 'bark' | 'habit' | 'auto';

/** Per-adapter configuration/health state from GET /recognition/status. */
export interface IdentificationAdapterStatus {
  configured: boolean;
  supports_health: boolean;
  rate_limit_per_day: number | null;
}

/** Feature availability payload used to toggle the camera UI. */
export interface IdentificationStatus {
  available: boolean;
  primary_adapter: string;
  active_adapter: string | null;
  supports_health: boolean;
  adapters: Record<string, IdentificationAdapterStatus>;
}

// REQ-029-A — self-hosted DINOv2 recognition (admin status view)

/** Inference-service health/model info from GET /admin/recognition/status. */
export interface RecognitionInferenceService {
  enabled: boolean;
  url: string | null;
  ready: boolean;
  model: string | null;
  dim: number | null;
  license: string | null;
}

/** Reference-image coverage across the species catalogue. */
export interface RecognitionCoverage {
  total_species: number;
  /** Species already handled by an acquisition run (one job each) — grows during a run. */
  processed_species: number;
  usable_species: number;
}

/** Read-only recognition configuration sourced from server env/settings. */
export interface RecognitionConfig {
  primary_adapter: string;
  confidence_auto_accept: number;
  confidence_min_show: number;
  reference_image_min_usable: number;
  use_wikimedia: boolean;
}

/** Platform-admin status payload from GET /admin/recognition/status. */
export interface RecognitionStatus {
  feature_enabled: boolean;
  local_adapter_available: boolean;
  inference_service: RecognitionInferenceService;
  coverage: RecognitionCoverage;
  config: RecognitionConfig;
}

/** A single identification candidate returned by /identify. */
export interface IdentificationSuggestion {
  rank: number;
  scientific_name: string;
  common_names: string[];
  family: string | null;
  genus: string | null;
  confidence: number;
  external_id: string;
  image_url: string | null;
  gbif_id: number | null;
  matched_species_key: string | null;
  species_in_database: boolean;
  auto_accept: boolean;
}

/** Result of an /identify call. */
export interface IdentifyResult {
  request_key: string | null;
  is_plant: boolean;
  suggestions: IdentificationSuggestion[];
  message: string | null;
}

/** Result of a /{request_key}/select call — drives the "create plant" step. */
export interface IdentificationSelection {
  request_key: string;
  selected_rank: number;
  matched_species_key: string | null;
  scientific_name: string;
  common_names: string[];
  family: string | null;
  genus: string | null;
  gbif_id: number | null;
  confidence: number;
  species_in_database: boolean;
}

/** A single entry in the identification history. */
export interface IdentificationHistoryEntry {
  key: string | null;
  adapter_key: string;
  request_type: string;
  image_organ: string;
  status: string;
  results: IdentificationSuggestion[];
  selected_result_rank: number | null;
  /**
   * Key of the plant instance created from this identification result (#630).
   * `null` until the grower turned a suggestion into an actual plant; once set,
   * the history surfaces a link to the instance's detail page.
   */
  plant_instance_key: string | null;
  created_at: string | null;
}

/** Result of linking an identification request to a created plant instance (#630). */
export interface IdentificationInstanceLink {
  request_key: string;
  plant_instance_key: string;
}

// ── REQ-044 Bildbasierte Schädlingserkennung ──────────────────────────

export type PestFindingCategory = 'pest' | 'beneficial' | 'symptom' | 'unknown';
export type PestFindingMode = 'direct' | 'symptom';

export interface PestBoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface PestFinding {
  label: string;
  category: PestFindingCategory;
  /** The taxon's German name, or the adapter's own label outside the taxonomy. */
  common_name: string;
  /** Language code -> names (REQ-010 v1.9, #2955); absent on findings stored before it. */
  common_names_i18n?: Partial<Record<string, string[]>>;
  confidence: number;
  mode: PestFindingMode;
  bounding_box: PestBoundingBox | null;
  matched_pest_key: string | null;
  matched_beneficial_key: string | null;
}

export interface PestDetectionResult {
  key: string | null;
  plant_instance_key: string | null;
  source: string;
  adapter_key: string;
  is_confident: boolean;
  trigger: string;
  findings: PestFinding[];
  tiles_processed: number;
  suggested_next_step: 'ipm_inspection' | 'none';
  image_hash: string;
  disclaimer: string;
  created_at: string | null;
}

export interface PestAdapterStatus {
  configured: boolean;
  is_external: boolean;
  requires_consent: string | null;
  supports_modes: string[];
}

export interface PestDetectionStatus {
  available: boolean;
  feature_enabled: boolean;
  primary_adapter: string;
  active_adapter: string | null;
  adapters: Record<string, PestAdapterStatus>;
}

export interface PestCreateInspectionResult {
  inspection_key: string | null;
  detected_pest_keys: string[];
}

// ── REQ-044 Pest few-shot index admin ─────────────────────────────────

export interface PestCoverageEntry {
  label: string;
  /** The taxon's German name. */
  common_name: string;
  /** Language code -> names (REQ-010 v1.9, #2955). */
  common_names_i18n?: Partial<Record<string, string[]>>;
  category: string;
  scientific_name: string;
  gbif_taxon_key: string | null;
  total: number;
  active: number;
  target: number;
  usable: boolean;
}

export interface PestRecognitionStatus {
  feature_enabled: boolean;
  service_ready: boolean;
  index_count: number;
  target_per_class: number;
  classes: PestCoverageEntry[];
}

export interface PestAcquireResponse {
  status: string;
  task_id: string | null;
}

export interface PestCurationImage {
  id: number;
  source_url: string;
  license: string | null;
  attribution: string | null;
  source: string | null;
  source_record_id: string | null;
  is_active: boolean;
  exclusion_reason: string | null;
}

export interface PestCurationImageList {
  label: string;
  count: number;
  active_count: number;
  images: PestCurationImage[];
}

// ── REQ-010 — user-contributed pest image moderation (global promotion) ──

/**
 * A single user-contributed pest image as seen by a platform admin for
 * cross-tenant moderation. `content_uri` / `thumbnail_uri` point at the global
 * content endpoint so the admin can preview the pixels regardless of which
 * tenant owns them. Mirrors the backend `PestContributionModerationItem`.
 */
export interface PestContribution {
  id: string;
  pest_key: string;
  attachment_id: string;
  content_uri: string;
  thumbnail_uri: string | null;
  status: PestImageStatus;
  caption: string | null;
  tenant_key: string;
  contributed_by: string;
  created_at: string | null;
  promoted_at: string | null;
  promoted_by: string | null;
}

export interface PestContributionList {
  pest_key: string;
  count: number;
  promoted_count: number;
  images: PestContribution[];
}

export interface PromotePestContributionResponse {
  id: string;
  pest_key: string;
  status: PestImageStatus;
  // REQ-010 curation state — false once a platform admin deselects the image.
  is_active: boolean;
  promoted_at: string | null;
  promoted_by: string | null;
}

// ── REQ-022 — Overwintering profiles & winter-hardiness traffic light ──

export type HardinessRating = 'hardy' | 'needs_protection' | 'frost_free' | 'dig_and_store';

export type WinterAction =
  'none' | 'mulch' | 'fleece' | 'earth_up' | 'move_indoors' | 'dig_store' | 'wrap';

export type SpringAction = 'uncover' | 'move_outdoors' | 'replant' | 'prune' | 'harden_off';

export type TuberStatus =
  'planted' | 'growing' | 'dig_pending' | 'drying' | 'stored' | 'pre_sprouting';

export type WinterQuarterLight = 'bright' | 'semi_bright' | 'dark';

export type WinterWatering = 'none' | 'minimal' | 'reduced' | 'normal';

/** REQ-022 winter-hardiness traffic light — dashboard aggregate colour. */
export type WinterHardinessLight = 'green' | 'yellow' | 'red';

/**
 * REQ-022 §OverwinteringProfile — overwintering configuration for a single
 * plant instance or planting run (mirrors the backend response schema).
 */
export interface OverwinteringProfile {
  key: string;
  plant_key: string | null;
  planting_run_key: string | null;
  hardiness_zone_min: string | null;
  hardiness_rating: HardinessRating;
  winter_action: WinterAction;
  winter_action_month: number;
  spring_action: SpringAction | null;
  spring_action_month: number | null;
  winter_quarter_key: string | null;
  winter_quarter_temp_min: number | null;
  winter_quarter_temp_max: number | null;
  winter_quarter_light: WinterQuarterLight | null;
  winter_watering: WinterWatering | null;
  storage_medium: string | null;
  storage_check_interval_days: number | null;
  tuber_status: TuberStatus | null;
  notes: string | null;
  auto_generated: boolean;
  // REQ-047 §2.3 — auto-materialisation metadata.
  user_overridden: boolean;
  derived_path: OverwinteringPath | null;
  dormancy_care_active: boolean;
  materialized_at: string | null;
  source_template_key: string | null;
  created_at: string | null;
  updated_at: string | null;
}

/**
 * REQ-047 §2.3 — winter path derived from the hardiness traffic light
 * (invariant D5): `A` = in-situ dormancy with protection, `B` = relocated to a
 * winter quarter / tuber storage.
 */
export type OverwinteringPath = 'A' | 'B';

/**
 * REQ-047 §4.3 — winter-hardiness status of a plant instance (always HTTP 200,
 * mirrors the backend `PlantOverwinteringStatus`). Additive companion to the
 * profile read so the detail page can tell three states apart:
 *  - `has_profile=true` — a profile is materialised.
 *  - `has_profile=false` + `will_materialize=true` — no profile yet, but the
 *    ampel is yellow/red so one is auto-created at the autumn season transition.
 *  - `has_profile=false` + `hardiness_light='green'` — genuinely winter-hardy.
 * `hardiness_light=null` means the context is unknown (show a neutral text).
 * `site_overwinterable=false` means the plant sits on an indoor/protected site
 * (not in `OVERWINTERING_SITE_TYPES`): it is never materialised, so
 * `will_materialize` stays `false` regardless of the ampel and the UI explains
 * that no outdoor overwintering is due.
 */
export interface PlantOverwinteringStatus {
  has_profile: boolean;
  hardiness_light: WinterHardinessLight | null;
  will_materialize: boolean;
  site_overwinterable: boolean;
}

/**
 * REQ-047 §4.3 — partial override of an auto-materialised overwintering profile.
 * Any field the user sets flips `user_overridden` to `true` on the backend, so
 * the automation only fills remaining gaps afterwards.
 */
export type OverwinteringOverride = Partial<
  Omit<OverwinteringProfileCreate, 'plant_key' | 'planting_run_key'>
>;

export interface OverwinteringProfileCreate {
  plant_key?: string | null;
  planting_run_key?: string | null;
  hardiness_zone_min?: string | null;
  hardiness_rating: HardinessRating;
  winter_action: WinterAction;
  winter_action_month: number;
  spring_action?: SpringAction | null;
  spring_action_month?: number | null;
  winter_quarter_key?: string | null;
  winter_quarter_temp_min?: number | null;
  winter_quarter_temp_max?: number | null;
  winter_quarter_light?: WinterQuarterLight | null;
  winter_watering?: WinterWatering | null;
  storage_medium?: string | null;
  storage_check_interval_days?: number | null;
  tuber_status?: TuberStatus | null;
  notes?: string | null;
}

export type OverwinteringProfileUpdate = Partial<
  Omit<OverwinteringProfileCreate, 'plant_key' | 'planting_run_key'>
>;

export interface OverwinteringProfileAutoGenerate {
  plant_key?: string | null;
  planting_run_key?: string | null;
  species_key?: string | null;
  site_key?: string | null;
  frost_sensitivity?: FrostTolerance | null;
  species_zone?: string | null;
  site_zone?: string | null;
  winter_action_month?: number;
  spring_action_month?: number;
  winter_quarter_key?: string | null;
}

/** One red (must-relocate) plant in the dashboard hardiness overview. */
export interface WinterHardinessOverviewEntry {
  profile_key: string;
  plant_key: string | null;
  planting_run_key: string | null;
  hardiness_rating: HardinessRating;
  winter_action: WinterAction;
  /** Server-enriched, human-readable labels (#631) — all best-effort / nullable. */
  plant_name?: string | null;
  instance_id?: string | null;
  species_common_name?: string | null;
  species_scientific_name?: string | null;
  location_name?: string | null;
}

/**
 * REQ-022 §Dashboard-Widget "Winterschutz-Übersicht" — aggregate counts per
 * traffic-light colour plus the actionable red-plant list.
 */
export interface WinterHardinessOverview {
  green: number;
  yellow: number;
  red: number;
  total: number;
  red_plants: WinterHardinessOverviewEntry[];
}

// ── REQ-047 Season & overwintering automation ─────────────────────────────

/**
 * REQ-047 §2.2 — season state machine of an outdoor/greenhouse site.
 * Directed cycle: growing → pre_winter → winter_dormancy → pre_spring → growing.
 */
export type SeasonPhase = 'growing' | 'pre_winter' | 'winter_dormancy' | 'pre_spring';

/**
 * REQ-047 §1 — which cascade tier produced the current season state
 * (best-source-wins: live weather → climatological → calendar). Surfaced so the
 * dashboard can show whether a warning rests on real data or an estimate.
 */
export type SeasonTriggerTier = 'live' | 'climatological' | 'calendar';

/**
 * REQ-047 §2.1 — the per-site season state (mirrors `SeasonStateResponse`).
 */
export interface SeasonState {
  site_key: string;
  season_state_id: string;
  phase: SeasonPhase;
  trigger_tier: SeasonTriggerTier;
  /** i18n key for the natural-language trigger reason, e.g. `pages.season.trigger.frostForecast`. */
  trigger_reason_i18n_key: string;
  season_year: number | null;
  entered_phase_at: string | null;
  last_min_temp_c: number | null;
  /** ISO date of the next forecast frost (live tier only). */
  forecast_first_frost_date: string | null;
  /** Climatological frost termini (tier 2/3), format `MM-DD`. */
  estimated_first_frost_md: string | null;
  estimated_last_frost_md: string | null;
  evaluated_at: string | null;
}

/** REQ-047 §4.4 — aggregated season states across all outdoor sites of a tenant. */
export interface SeasonOverview {
  states: SeasonState[];
}

// ── REQ-046 Weather sources ───────────────────────────────────────────────

/** Coarse class used for the two-way UI switch (public service vs. HA). */
export type WeatherSourceKind = 'public' | 'home_assistant';

/** The two confirmed Home-Assistant weather modes. */
export type HaWeatherMode = 'weather_entity' | 'sensor_mapping';

/** Provenance classification of a produced weather record. */
export type WeatherDataKind = 'forecast' | 'observed' | 'reanalysis';

/** HA `sensor.*` field mapping (mode B). All fields optional; unmapped stays null. */
export interface HaSensorMapping {
  temp_min_entity?: string | null;
  temp_max_entity?: string | null;
  temp_current_entity?: string | null;
  humidity_entity?: string | null;
  /** F-28: rain total of the current local day in mm (resets at local midnight). */
  precipitation_entity?: string | null;
  /** F-28: optional rain total of the closed previous day in mm; only together with `precipitation_entity`. */
  precipitation_yesterday_entity?: string | null;
  wind_speed_entity?: string | null;
  wind_gust_entity?: string | null;
  pressure_entity?: string | null;
}

/** Home-Assistant source configuration (mode A / mode B). */
export interface WeatherSourceHaConfig {
  mode: HaWeatherMode;
  weather_entity_id?: string | null;
  sensor_mapping?: HaSensorMapping | null;
}

/** Public-service source configuration in a request (plaintext api_key in). */
export interface WeatherSourcePublicConfigRequest {
  /** Plaintext OWM key. Empty / null / masked ("••••") means "unchanged". */
  api_key?: string | null;
  units_hint?: string | null;
}

/** Public-service source configuration in a response (masked out, AC-8). */
export interface WeatherSourcePublicConfigResponse {
  api_key_set: boolean;
  units_hint?: string | null;
}

/** One prioritised source entry in the request body. */
export interface WeatherSourceEntryRequest {
  source_name: string;
  kind: WeatherSourceKind;
  enabled: boolean;
  public_config?: WeatherSourcePublicConfigRequest | null;
  ha_config?: WeatherSourceHaConfig | null;
}

/** Home-Assistant source configuration in a response. */
export interface WeatherSourceHaConfigResponse extends WeatherSourceHaConfig {
  /**
   * F-28: dotted field names (e.g. `sensor_mapping.precipitation_entity`) whose bound
   * entity is not granted to the tenant ("Freigabe fehlt") — names only, never an id.
   */
  ungranted_fields?: string[];
}

/** One prioritised source entry in the response body (masked). */
export interface WeatherSourceEntryResponse {
  source_name: string;
  kind: WeatherSourceKind;
  enabled: boolean;
  public_config?: WeatherSourcePublicConfigResponse | null;
  ha_config?: WeatherSourceHaConfigResponse | null;
}

/** F-28: a non-blocking note on a saved rain helper (the binding was accepted). */
export type WeatherSourceHintCode =
  'unit_not_determinable' | 'unit_missing_counts_as_millimetre' | 'device_class_not_precipitation';

export interface WeatherSourceHint {
  /** Index of the entry in `sources`. */
  source_index: number;
  /** Dotted field name, e.g. `sensor_mapping.precipitation_entity`. */
  field: string;
  code: WeatherSourceHintCode;
}

/** PUT body — the full prioritised source list for a site. */
export interface WeatherSourceConfigRequest {
  enabled: boolean;
  sources: WeatherSourceEntryRequest[];
}

/** GET response — the persisted, masked weather-source configuration. */
export interface WeatherSourceConfigResponse {
  site_key: string;
  enabled: boolean;
  sources: WeatherSourceEntryResponse[];
  updated_at?: string | null;
  updated_by?: string;
  /** F-28: notes from the save just made (empty on GET). */
  hints?: WeatherSourceHint[];
}

/** One selectable source advertised by the registry. */
export interface AvailableSourceItem {
  source_name: string;
  kind: string;
  requires_api_key: boolean;
}

/** `GET /weather-sources/available` response. */
export interface AvailableSourcesResponse {
  sources: AvailableSourceItem[];
  ha_token_set: boolean;
}

/** One preview row returned by the connection test. */
export interface WeatherTestPreviewItem {
  forecast_date: string;
  temp_min_c?: number | null;
  temp_max_c?: number | null;
  precipitation_mm?: number | null;
  wind_speed_kmh?: number | null;
  humidity_percent?: number | null;
  source: string;
  data_kind: string;
  is_current_conditions: boolean;
}

/** `POST /weather-sources/test` response (reachability + preview, AC-7). */
export interface WeatherTestResponse {
  reachable: boolean;
  preview: WeatherTestPreviewItem[];
  error?: string | null;
}

// ── Admin weather providers (REQ-046 follow-up, platform-admin) ───────────

/** Effective, masked config of one central public weather provider. */
export interface WeatherProviderInfo {
  source_name: string;
  enabled: boolean;
  base_url: string;
  attribution: string;
}

/** `GET /admin/weather-providers` — masked instance-wide provider config. */
export interface WeatherProvidersResponse {
  providers: WeatherProviderInfo[];
  openweathermap_global_api_key_set: boolean;
  fetch_timeout_s: number;
  /** Hours between two successful scheduled fetches (REQ-046 §3.6a, 6–168). */
  fetch_interval_hours: number;
  default_public_source: string;
}

/**
 * `PUT /admin/weather-providers` payload. A `null`/omitted field is left
 * unchanged; the global OWM key follows the "unchanged on empty/masked" rule.
 */
export interface WeatherProvidersUpdate {
  open_meteo_enabled?: boolean | null;
  open_meteo_base_url?: string | null;
  dwd_enabled?: boolean | null;
  dwd_base_url?: string | null;
  openweathermap_enabled?: boolean | null;
  openweathermap_base_url?: string | null;
  openweathermap_global_api_key?: string | null;
  fetch_timeout_s?: number | null;
  /** Below 6 or above 168 the backend answers 422. */
  fetch_interval_hours?: number | null;
  default_public_source?: 'open-meteo' | 'dwd' | 'openweathermap' | null;
}

/** What started a weather fetch run (backend `WeatherFetchTrigger`). */
export type WeatherFetchTrigger = 'scheduled' | 'manual';

/** One finished weather fetch run, scheduled or manual (REQ-046 §3.6a). */
export interface WeatherFetchRun {
  trigger: WeatherFetchTrigger;
  started_at: string;
  finished_at: string;
  success: boolean;
  /** Sites the run was meant to fetch (enabled config, GPS, active tenant). */
  sites: number;
  /** Sites that stored at least one forecast. */
  sites_written: number;
  /** Sites whose source chain raised. */
  sites_failed: number;
  sites_skipped: number;
  forecasts_written: number;
  /** Class name of a runtime error that aborted the whole run — never its message. */
  error_type?: string | null;
}

/** `POST /admin/weather-providers/fetch` — 202, the fetch is queued. */
export interface WeatherFetchTriggerResponse {
  status: 'queued';
  task_id?: string | null;
}

/** `GET /admin/weather-providers/fetch-status`. */
export interface WeatherFetchStatusResponse {
  interval_hours: number;
  last_run?: WeatherFetchRun | null;
  last_success?: WeatherFetchRun | null;
  /** `null` while the weather fetch is switched off (`WEATHER_ENABLED=false`). */
  next_scheduled_at?: string | null;
  /** `null` while the lock store cannot be reached. */
  running?: boolean | null;
  /** `0` when a manual fetch may start now; `null` while the lock store cannot be reached. */
  manual_fetch_available_in_s?: number | null;
}

/** `POST /admin/weather-providers/{source_name}/test` response. */
export interface WeatherProviderTestResponse {
  reachable: boolean;
  preview: WeatherTestPreviewItem[];
  error?: string | null;
}

/**
 * One in-horizon daily forecast row for the per-site forecast widget
 * (Issue #392 — `GET /sites/{siteKey}/weather-forecast`). Carries the REQ-046
 * provenance (`source` / `data_kind`) so the widget can render the
 * `WeatherProvenanceBadge`.
 */
export interface SiteWeatherForecastDay {
  forecast_date: string;
  temp_min_c?: number | null;
  temp_max_c?: number | null;
  precipitation_mm?: number | null;
  wind_speed_kmh?: number | null;
  humidity_percent?: number | null;
  weather_code?: string | null;
  source: string;
  data_kind: string;
  /** F-28: where `precipitation_mm` comes from — a fresh measurement or the forecast. */
  precipitation_source?: string | null;
  precipitation_data_kind?: string | null;
}

/**
 * `GET /sites/{siteKey}/weather-forecast` response — per-site daily forecast plus
 * the proactive frost early-warning summary (Issue #392). Graceful: when no
 * forecast source is available `forecasts` is empty and every `forecast_*`
 * summary field is `null` (never a 500).
 */
export interface SiteWeatherForecastResponse {
  site_key: string;
  forecasts: SiteWeatherForecastDay[];
  forecast_frost_warning?: boolean | null;
  forecast_min_temperature?: number | null;
  forecast_expected_date?: string | null;
  forecast_source?: string | null;
}

/**
 * REQ-041 — one long-term climate-normal record for a site (one per source).
 * `GET /sites/{siteKey}/climate-normals`. The twelve `monthly_*` arrays are
 * January…December (empty when the source did not report that series). Each
 * record carries its source's CC-BY `attribution` string for UI visibility.
 */
export interface ClimateNormal {
  source: string;
  attribution: string;
  period_start_year?: number | null;
  period_end_year?: number | null;
  monthly_temp_min_c: number[];
  monthly_temp_max_c: number[];
  monthly_temp_avg_c: number[];
  monthly_precip_mm: number[];
  monthly_solar_mj_m2: number[];
  coldest_month_min_c?: number | null;
  annual_temp_avg_c?: number | null;
  annual_precip_mm?: number | null;
  fetched_at: string;
}

/**
 * `GET /sites/{siteKey}/climate-normals` response — the site's climate normals
 * for the "Klima am Standort" section. Graceful: an empty `normals` list means
 * no source has populated normals for the site yet (never a 500).
 */
export interface SiteClimateResponse {
  site_key: string;
  normals: ClimateNormal[];
}

// ── REQ-037 §4 Wasserbilanz ─────────────────────────────────────────

export type EtMethod = 'fao56_penman_monteith' | 'hargreaves';
export type EtQuality = 'high' | 'medium' | 'low';
export type WaterBalanceTier = 'substrate_volume' | 'soil_texture' | 'site_default' | 'fallback';
export type WaterBalanceFallbackReason = 'vessel' | 'soilless' | 'no_capacity';
export type RainOrigin = 'measured' | 'forecast' | 'gap';

/** One rain amount that went into a day's balance, uncut; `credited` = rain counts at the run's location. */
export interface WaterBalanceRainInput {
  day: string;
  amount_mm: number;
  origin: RainOrigin;
  credited: boolean;
}

/** The balance of one run on one (UTC) day; both store levels are `null` for a location without a store. */
export interface WaterBalanceDay {
  demand_date: string;
  is_lookahead: boolean;
  et0_mm: number;
  etc_mm: number;
  et_method: EtMethod;
  quality: EtQuality;
  rain_inputs: WaterBalanceRainInput[];
  store_start_mm: number | null;
  store_end_mm: number | null;
  net_demand_mm: number;
  recommended_volume_liters: number;
  computed_at: string | null;
}

/** The balance of one planting run: today first, then the following days of the look-ahead. */
export interface RunWaterBalance {
  run_key: string;
  run_name: string;
  run_status: PlantingRunStatus;
  location_key: string | null;
  location_name: string | null;
  balance_tier: WaterBalanceTier | null;
  fallback_reason: WaterBalanceFallbackReason | null;
  capacity_mm: number | null;
  days: WaterBalanceDay[];
}

/** Measured and forecast rain of the site's last completed local day; a missing value is `null`. */
export interface PreviousDayRain {
  day: string;
  measured_mm: number | null;
  measured_source: string | null;
  forecast_mm: number | null;
  forecast_source: string | null;
  forecast_fetched_at: string | null;
}

/** `GET /sites/{siteKey}/water-balance`. `runs` is empty when no run has a demand record of today. */
export interface SiteWaterBalanceResponse {
  site_key: string;
  timezone: string;
  today: string;
  runs: RunWaterBalance[];
  previous_day: PreviousDayRain;
}

/** One HA entity offered by the HA entity pickers. */
export interface HaEntityItem {
  entity_id: string;
  friendly_name: string;
  state?: string | null;
  unit_of_measurement?: string | null;
  device_class?: string | null;
}

// ── REQ-031 KI-Assistent ────────────────────────────────────────────

/** ADR-002 confidence marker for how well a species maps onto the KB. */
export type AiConfidence = 'high' | 'medium' | 'low' | 'none';

/** A cited knowledge chunk attached to a KI answer (Quellenpflicht). */
export interface AiSourceRef {
  source_key: string;
  source_type: string;
  title: string;
  score: number;
  language: string;
}

/** The common KI answer envelope rendered by `<AIResponse>` (§5.5). */
/**
 * Issue #685 — public KI-Assistent availability payload.
 *
 * Mirrors the backend operator flag (`AI_FEATURES_ENABLED`). Used to hide the
 * KI-Assistent nav entry and degrade its page when AI is off cluster-wide.
 */
export interface AiStatus {
  available: boolean;
}

export interface AiResponse {
  answer_text: string;
  sources: AiSourceRef[];
  language: string;
  language_mismatch_warning: boolean;
  uses_tenant_data: boolean;
  uses_cloud_provider: boolean;
  confidence: AiConfidence;
  fallback_species?: string | null;
  cultivar_hint?: string | null;
  model_name: string;
  provider_type: string;
  kb_version?: string | null;
  generated_at?: string | null;
}

/**
 * Request of `POST /t/{slug}/ai/knowledge/ask` (#2175) — the Full-mode
 * knowledge question. `context` would additionally need the consent
 * `ai_tenant_data_access`; the KI page sends none.
 */
export interface KnowledgeAskRequest {
  question: string;
  top_k?: number;
  doc_language?: 'de' | 'en' | 'all';
  prompt_language?: 'de' | 'en';
  context?: {
    species?: string;
    phase?: string;
    substrate?: string;
    ec?: number;
    ph?: number;
  };
}

/** One retrieved knowledge chunk of a {@link KnowledgeAskResponse}. */
export interface KnowledgeChunk {
  source_key: string;
  source_type: string;
  title: string;
  content: string;
  score: number;
  metadata: Record<string, unknown>;
  language: string;
}

/** Response of `POST /t/{slug}/ai/knowledge/ask`. */
export interface KnowledgeAskResponse {
  answer: string;
  question_type: string;
  model: string;
  usage: Record<string, number>;
  sources: KnowledgeChunk[];
  /**
   * Provider type of the platform's system default provider (`ollama`,
   * `anthropic`, …) — the Knowledge Service answers with that model, not the
   * garden's. Optional: older servers do not send it.
   */
  provider_type?: string | null;
  /**
   * Whether the answer counts as produced by a cloud LLM (classified like the
   * glossary cache). `null`/absent on older servers — then no cloud label is
   * claimed.
   */
  uses_cloud_provider?: boolean | null;
}

/** A single tip card. */
export interface AiTipCard {
  key?: string | null;
  context_type: string;
  context_key: string;
  tip_type: string;
  priority: string;
  title: string;
  body: string;
  action_url?: string | null;
  sources: AiSourceRef[];
  language: string;
  language_mismatch_warning: boolean;
  uses_tenant_data: boolean;
  confidence: AiConfidence;
  model_name: string;
  generated_at?: string | null;
}

export interface AiTipListResponse {
  tips: AiTipCard[];
  /**
   * REQ-031 / #1461 — whether this caller may (re)generate the tips through
   * `POST /ai/tips/refresh`. Since the read stopped generating on a cache miss,
   * an empty `tips` means "nothing generated yet", and the server is the
   * authority on who can do something about it (grower or lead).
   */
  refresh_available?: boolean;
}

export interface AiExplainRequest {
  subject_type: 'task' | 'reminder' | 'phase_transition' | 'feeding_event';
  subject_key: string;
  question_template_id: string;
  language?: 'de' | 'en';
}

export interface AiConversationSummary {
  key?: string | null;
  title?: string | null;
  context_type: string;
  context_key?: string | null;
  message_count: number;
  updated_at?: string | null;
}

// ── REQ-035 KI terminology glossary ─────────────────────────────────────

export type GlossaryExpertiseLevel = 'beginner' | 'intermediate' | 'expert';

/** A single row of the glossary term browser (§3.1 `/terms`). */
export interface GlossaryTermSummary {
  slug: string;
  label: string;
  category: string;
}

/** A related-term reference rendered as a clickable chip (§3.4). */
export interface GlossaryRelatedTerm {
  slug: string;
  label: string;
}

/** The full `get_term` response envelope (§3.4). */
export interface GlossaryTermAnswer {
  slug: string;
  label: string;
  long_label: string;
  category: string;
  answer_text: string;
  expertise_level: GlossaryExpertiseLevel;
  language: string;
  language_mismatch_warning: boolean;
  sources: AiSourceRef[];
  related_terms: GlossaryRelatedTerm[];
  is_fallback: boolean;
  model_name: string;
  provider_type: string;
  uses_tenant_data: boolean;
  uses_cloud_provider: boolean;
  kb_version?: string | null;
  generated_at?: string | null;
}

// ── REQ-036 KI-Diagnose-Assistent ───────────────────────────────────────

/** One curated symptom offered by the diagnosis wizard's first step. */
export interface DiagnosisSymptom {
  slug: string;
  category: string;
  label: string;
  common_causes_hint: string;
  applicable_phases: string[];
}

export interface DiagnosisSymptomListResponse {
  symptoms: DiagnosisSymptom[];
}

/** A REQ-010 treatment suggested for a matched pest (bridge, read-only). */
export interface DiagnosisMatchedTreatment {
  key: string;
  name: string;
  name_de?: string | null;
  treatment_type: string;
  safety_interval_days: number;
  has_karenz: boolean;
  detail_url: string;
}

/** An enriched top-N diagnosis candidate (IPM-bridged). */
export interface DiagnosisCandidate {
  rank: number;
  name: string;
  scientific_name?: string | null;
  category: string;
  confidence: number;
  confidence_level: AiConfidence;
  explanation: string;
  recommended_actions: string[];
  matched_pest_key?: string | null;
  matched_pest_detail_url?: string | null;
  matched_disease_key?: string | null;
  matched_disease_detail_url?: string | null;
  matched_treatments: DiagnosisMatchedTreatment[];
}

/** The top-3 diagnosis envelope rendered inside `<AIResponse>`. */
export interface DiagnosisResult {
  candidates: DiagnosisCandidate[];
  answer_summary: string;
  sources: AiSourceRef[];
  language: string;
  uses_tenant_data: boolean;
  uses_cloud_provider: boolean;
  confidence: AiConfidence;
  model_name: string;
  provider_type: string;
  kb_version?: string | null;
  status: 'ok' | 'knowledge_service_error' | 'error';
  error_class?: string | null;
}

export interface DiagnoseRequest {
  symptom_slugs: string[];
  extra_notes?: string | null;
  plant_instance_key?: string | null;
  photo_ref?: string | null;
  language?: 'de' | 'en';
}

// ── REQ-026 Aquaponics ──────────────────────────────────────────────────

export type AquaponicSystemType = 'media_bed' | 'dwc' | 'nft' | 'hybrid' | 'wicking_bed';

export type CyclingStatus = 'new' | 'cycling' | 'cycled' | 'dormant';

export type TemperatureZone = 'coldwater' | 'temperate' | 'warmwater';

export type BiofilterType = 'media_bed_integrated' | 'mbbr' | 'trickle' | 'fluidized_bed';

export type ClarifierType = 'swirl' | 'settling' | 'drum' | 'screen';

export type FishFeedType = 'pellet' | 'flake' | 'live' | 'frozen' | 'paste';

export type FishFeedingResponse = 'eager' | 'normal' | 'reduced' | 'refused';

export type FishFeedCategory = 'carnivore' | 'omnivore' | 'herbivore';

export type AquaponicSupplementType =
  'fe_dtpa' | 'fe_eddha' | 'koh' | 'k2co3' | 'ca_oh_2' | 'mgso4' | 'mnso4' | 'h3bo3' | 'znso4';

export type WaterTestSource = 'manual' | 'sensor' | 'test_kit';

export type WaterQualitySeverity = 'ok' | 'info' | 'warning' | 'critical';

export interface AquaponicSystem {
  key: string;
  name: string;
  system_type: AquaponicSystemType;
  total_volume_liters: number;
  grow_area_m2: number;
  cycling_status: CyclingStatus;
  cycling_start_date?: string | null;
  cycled_since?: string | null;
  biofilter_type?: BiofilterType | null;
  biofilter_volume_liters?: number | null;
  has_clarifier: boolean;
  clarifier_type?: ClarifierType | null;
  has_mineralization: boolean;
  has_vermicompost: boolean;
  daily_feed_target_g: number;
  turnover_rate_per_hour?: number | null;
  outdoor: boolean;
  backup_power: boolean;
  ph_target_min: number;
  ph_target_max: number;
  notes?: string | null;
}

export interface AquaponicSystemCreate {
  name: string;
  system_type: AquaponicSystemType;
  total_volume_liters: number;
  grow_area_m2: number;
  biofilter_type?: BiofilterType | null;
  biofilter_volume_liters?: number | null;
  has_clarifier?: boolean;
  clarifier_type?: ClarifierType | null;
  has_mineralization?: boolean;
  has_vermicompost?: boolean;
  daily_feed_target_g?: number;
  outdoor?: boolean;
  backup_power?: boolean;
  ph_target_min?: number;
  ph_target_max?: number;
  notes?: string | null;
}

export type AquaponicSystemUpdate = Partial<AquaponicSystemCreate>;

export interface FishStock {
  key: string;
  system_key: string;
  name: string;
  species_key: string;
  count: number;
  initial_count: number;
  avg_weight_g: number;
  total_biomass_kg: number;
  stocking_date: string;
  mortality_count: number;
  last_weighed_at?: string | null;
  notes?: string | null;
}

export interface FishStockCreate {
  name: string;
  species_key: string;
  count: number;
  avg_weight_g: number;
  stocking_date: string;
  notes?: string | null;
}

export interface WaterTest {
  key: string;
  system_key: string;
  tested_at?: string | null;
  ph: number;
  ammonia_tan_mgl: number;
  nitrite_mgl: number;
  nitrate_mgl: number;
  temperature_c: number;
  dissolved_oxygen_mgl?: number | null;
  kh_dh?: number | null;
  gh_dh?: number | null;
  iron_ppm?: number | null;
  potassium_ppm?: number | null;
  calcium_ppm?: number | null;
  magnesium_ppm?: number | null;
  phosphate_ppm?: number | null;
  free_ammonia_mgl: number;
  source: WaterTestSource;
  notes?: string | null;
}

export interface WaterTestCreate {
  ph: number;
  ammonia_tan_mgl: number;
  nitrite_mgl: number;
  nitrate_mgl: number;
  temperature_c: number;
  dissolved_oxygen_mgl?: number | null;
  kh_dh?: number | null;
  gh_dh?: number | null;
  iron_ppm?: number | null;
  potassium_ppm?: number | null;
  calcium_ppm?: number | null;
  magnesium_ppm?: number | null;
  phosphate_ppm?: number | null;
  source?: WaterTestSource;
  notes?: string | null;
}

export interface WaterQualityEvaluation {
  parameter: string;
  value: number;
  limit: number;
  severity: WaterQualitySeverity;
  message_de: string;
  message_en: string;
}

export interface CyclingProgress {
  status: CyclingStatus;
  progress_percent: number;
  stable_days: number;
  days_required: number;
  estimated_completion?: string | null;
  phase_description_de: string;
  phase_description_en: string;
}

export interface FeedingRecommendation {
  recommended_g: number;
  base_rate_percent: number;
  temperature_factor: number;
  cycling_factor: number;
  species_name: string;
  biomass_kg: number;
  water_temp_c: number;
  notes: string[];
}

export interface NitrogenCyclePoint {
  tested_at?: string | null;
  ammonia_tan_mgl: number;
  free_ammonia_mgl: number;
  nitrite_mgl: number;
  nitrate_mgl: number;
  ph: number;
  temperature_c: number;
}

export interface FishSpecies {
  key: string;
  scientific_name: string;
  common_name_de: string;
  common_name_en: string;
  temperature_zone: TemperatureZone;
  temperature_optimal_min_c: number;
  temperature_optimal_max_c: number;
  max_tan_mgl: number;
  max_nitrite_mgl: number;
  max_nitrate_mgl: number;
  feed_type: FishFeedCategory;
  max_stocking_density_kg_per_1000l: number;
  notes_de?: string | null;
}

// ── REQ-018 Environment control / actuators ──────────────────────────────

export type ActuatorType =
  | 'light'
  | 'exhaust_fan'
  | 'circulation_fan'
  | 'heater'
  | 'cooler'
  | 'humidifier'
  | 'dehumidifier'
  | 'co2_doser'
  | 'irrigation_valve'
  | 'pump'
  | 'dosing_pump'
  | 'chiller'
  | 'air_pump'
  | 'uv_sterilizer'
  | 'shade_screen'
  | 'roof_vent'
  | 'energy_screen'
  | 'fogger'
  | 'generic_switch';

export type ActuatorCapability =
  | 'on_off'
  | 'dimmable'
  | 'speed_control'
  | 'temperature_setpoint'
  | 'timer'
  | 'spectrum_control'
  | 'volume_dosing';

export type ActuatorProtocol = 'home_assistant' | 'mqtt' | 'manual';

export type ControlEventSource =
  'schedule' | 'rule' | 'phase_change' | 'manual' | 'safety' | 'fallback_task';

export type EmergencyStopScenario = 'water_leak' | 'co2_leak' | 'fire_alarm';

export interface Actuator {
  key: string;
  tenant_key: string;
  location_key: string;
  name: string;
  actuator_type: ActuatorType;
  protocol: ActuatorProtocol;
  ha_entity_id: string | null;
  mqtt_command_topic: string | null;
  mqtt_state_topic: string | null;
  capabilities: ActuatorCapability[];
  min_value: number | null;
  max_value: number | null;
  unit: string | null;
  current_state: string | null;
  current_value: number | null;
  last_state_change: string | null;
  is_online: boolean;
  last_seen: string | null;
  power_watts: number | null;
  fail_safe_state: string | null;
  fail_safe_value: number | null;
  conflict_group: string | null;
  installed_on: string | null;
  notes: string | null;
}

export interface ActuatorCreate {
  name: string;
  actuator_type: ActuatorType;
  protocol: ActuatorProtocol;
  ha_entity_id?: string | null;
  mqtt_command_topic?: string | null;
  power_watts?: number | null;
  notes?: string | null;
}

export interface ControlEvent {
  key: string;
  actuator_key: string;
  location_key: string;
  timestamp: string | null;
  event_source: ControlEventSource;
  command: string;
  value: number | null;
  previous_state: string | null;
  new_state: string;
  success: boolean;
  error_message: string | null;
  sensor_reading_at_trigger: number | null;
}

export interface ActuatorState {
  actuator_key: string;
  current_state: string | null;
  current_value: number | null;
  is_online: boolean;
  last_state_change: string | null;
  has_override: boolean;
}

export interface EmergencyStopResult {
  scenario: string;
  stopped: string[];
  forced_on: string[];
  /** Actuators the backend could not stop/force (per-device isolation — one
   * dispatch failure never aborts the rest of the emergency stop). The UI
   * MUST surface these instead of silently reporting a full success. */
  failed: string[];
  /** The subset of `failed` for which a manual task was created (#3463); absent on an older backend. */
  task_created?: string[];
  /** `false`: the stop could not be stored, so the automation may switch the devices back on (#3471). */
  automation_locked?: boolean;
}

/** What an active emergency stop asks of a device; `hold` locks it without moving it. */
export type StopDemand = 'off' | 'on' | 'hold';

export interface LockedDevice {
  actuator_key: string;
  name: string;
  demand: StopDemand;
  /** `false`: nobody confirmed the demand since the stop; somebody has to check the device. */
  fulfilled: boolean;
}

/** The active emergency stops of the tenant and the devices they lock for the automation (#3471). */
export interface EmergencyStopStatus {
  active: boolean;
  stops: { key: string; scenario: EmergencyStopScenario; triggered_at: string }[];
  devices: LockedDevice[];
}

// ── REQ-016 InvenTree integration (optional) ────────────────────────────

export type EquipmentType =
  | 'tool'
  | 'consumable'
  | 'sensor'
  | 'lighting'
  | 'pump'
  | 'filter'
  | 'container'
  | 'cleaning_agent'
  | 'other';

export type EquipmentStatus = 'active' | 'maintenance' | 'stored' | 'defective' | 'retired';

export type StockTransactionType = 'remove' | 'add' | 'count';

export type StockTransactionStatus = 'pending' | 'synced' | 'failed';

export interface Equipment {
  key: string;
  name: string;
  equipment_type: EquipmentType;
  status: EquipmentStatus;
  brand?: string | null;
  model?: string | null;
  serial_number?: string | null;
  purchase_date?: string | null;
  warranty_until?: string | null;
  location_key?: string | null;
  inventree_part_id?: number | null;
  notes?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface EquipmentCreate {
  name: string;
  equipment_type: EquipmentType;
  status?: EquipmentStatus;
  brand?: string | null;
  model?: string | null;
  serial_number?: string | null;
  location_key?: string | null;
  inventree_part_id?: number | null;
  notes?: string | null;
}

export type EquipmentUpdate = Partial<EquipmentCreate>;

export interface InvenTreeConnection {
  key: string;
  name: string;
  base_url: string;
  is_active: boolean;
  verify_ssl: boolean;
  api_token_set: boolean;
  sync_interval_minutes: number;
  push_interval_minutes: number;
  last_health_check_at?: string | null;
  last_health_check_ok?: boolean | null;
  last_stock_sync_at?: string | null;
  last_push_at?: string | null;
}

export interface InvenTreeConnectionCreate {
  name: string;
  base_url: string;
  api_token: string;
  is_active?: boolean;
  verify_ssl?: boolean;
}

export interface InvenTreeReference {
  key: string;
  entity_collection: string;
  entity_key: string;
  inventree_part_id: number;
  inventree_part_name?: string | null;
  cached_stock?: number | null;
  cached_stock_unit?: string | null;
  auto_deduct: boolean;
}

export interface StockTransaction {
  key: string;
  reference_key: string;
  inventree_part_id: number;
  transaction_type: StockTransactionType;
  quantity: number;
  unit: string;
  reason: string;
  status: StockTransactionStatus;
  retry_count: number;
  synced_at?: string | null;
  created_at?: string | null;
}

// ── REQ-017 Propagation / lineage ────────────────────────────────────────────

/** Event-level propagation method (REQ-017), distinct from the species-level
 *  `PropagationMethod` vocabulary above. */
export type PropagationEventMethod =
  'clone' | 'seed' | 'cutting' | 'graft' | 'division' | 'layering' | 'offset' | 'other';

export type PropagationEventStatus =
  'in_progress' | 'rooted' | 'transplanted' | 'completed' | 'failed';

export type GraftCompatibilityLevel = 'compatible' | 'possibly_compatible' | 'incompatible';

export interface PropagationEvent {
  _key?: string;
  method: PropagationEventMethod;
  status: PropagationEventStatus;
  parent_plant_keys: string[];
  child_plant_keys: string[];
  species_key?: string | null;
  cultivar_key?: string | null;
  protocol_key?: string | null;
  batch_key?: string | null;
  quantity: number;
  survived_count?: number | null;
  success_rate?: number | null;
  callus_observed_at?: string | null;
  roots_observed_at?: string | null;
  transplant_ready_at?: string | null;
  failure_reasons: string[];
  happened_at?: string | null;
  notes?: string | null;
}

export interface PropagationEventCreate {
  method: PropagationEventMethod;
  parent_plant_keys: string[];
  child_plant_keys: string[];
  species_key?: string | null;
  quantity: number;
  notes?: string | null;
}

export interface LineageNode {
  key?: string | null;
  instance_id?: string | null;
  plant_name?: string | null;
  species_key?: string | null;
}

export interface LineageResponse {
  plant_key: string;
  paths: string[][];
  ancestors: LineageNode[];
}

export interface DescendantsResponse {
  plant_key: string;
  descendants: LineageNode[];
}

export interface GraftCompatibilityResponse {
  scion_key: string;
  rootstock_key: string;
  scion_species_key: string;
  rootstock_species_key: string;
  compatible: boolean;
  level: GraftCompatibilityLevel;
  same_genus: boolean;
  same_family: boolean;
  message: string;
}

// ── Admin: OIDC / OAuth provider configurations (#1906, REQ-023 §3.9) ───────

/** The closed provider-type vocabulary of `OidcProviderType` in the backend; lower-case. */
export type OidcProviderType = 'google' | 'github' | 'apple' | 'oidc';

/**
 * `OidcProviderResponse` of `GET /admin/oidc-providers`. The client secret is
 * write-only: the API never returns it (or its ciphertext), and neither do
 * the endpoint URL overrides — those can be set on create (and on update
 * through the API) but not read back. The default tenant is returned since
 * #2182 (security review SEC-002).
 */
export interface OidcProvider {
  key: string;
  slug: string;
  display_name: string;
  /** Stays `string` on the way out: a record stored before the write gate may carry any spelling (#1497). */
  provider_type: string;
  issuer_url: string;
  client_id: string;
  scopes: string[];
  enabled: boolean;
  icon_url: string | null;
  auto_discover: boolean;
  /** The tenant every new account of this provider joins as viewer (REQ-024 AK-09, #2182); `null` when none. */
  default_tenant_key: string | null;
  discovery_refreshed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

/** `POST /admin/oidc-providers`; carries the admin's step-up for `oidc_provider_change` / `new:<slug>`. */
export interface OidcProviderCreate extends CredentialStepUp {
  slug: string;
  display_name: string;
  provider_type: OidcProviderType;
  issuer_url: string;
  client_id: string;
  client_secret: string;
  scopes: string[];
  authorization_url?: string;
  token_url?: string;
  userinfo_url?: string;
  jwks_url?: string;
  auto_discover?: boolean;
  enabled?: boolean;
  icon_url?: string;
  default_tenant_key?: string;
}

/** `PUT /admin/oidc-providers/{key}` — partial; only sent fields change. Step-up unless it is presentation only. */
export interface OidcProviderUpdate extends CredentialStepUp {
  display_name?: string;
  provider_type?: OidcProviderType;
  issuer_url?: string;
  client_id?: string;
  client_secret?: string;
  scopes?: string[];
  authorization_url?: string;
  token_url?: string;
  userinfo_url?: string;
  jwks_url?: string;
  auto_discover?: boolean;
  enabled?: boolean;
  icon_url?: string;
  /** `null` or `''` clears it (#2182 SEC-002); generic `oidc` providers only, an existing organisation. */
  default_tenant_key?: string | null;
}

export interface OidcScopeCheck {
  ok: boolean;
  provider_type: string;
  configured_scopes: string[];
  missing_scopes: string[];
  detail: string;
}

export interface OidcProviderTypeCheck {
  ok: boolean;
  provider_type: string;
  known_provider_types: string[];
  detail: string;
}

export interface OidcJwksCheck {
  ok: boolean;
  applicable: boolean;
  jwks_url: string | null;
  key_count: number;
  skipped_key_count: number;
  key_ids: string[];
  detail: string;
}

export interface OidcIssuerCheck {
  ok: boolean;
  applicable: boolean;
  configured_issuer: string;
  accepted_issuers: string[];
  discovery_issuer: string | null;
  detail: string;
}

/** `POST /admin/oidc-providers/{key}/test` — four verdicts plus the discovery message. */
export interface OidcProviderTestResult {
  message: string;
  scope_check: OidcScopeCheck;
  provider_type_check: OidcProviderTypeCheck;
  jwks_check: OidcJwksCheck;
  issuer_check: OidcIssuerCheck;
}

// ── Shared catalogue entries that carry one name (F-55) ──────────────

export type SharedCatalogue =
  | 'cultivars'
  | 'substrates'
  | 'phase_sequences'
  | 'phase_sequence_entries'
  | 'lifecycle_configs'
  | 'growth_phases'
  | 'nutrient_plans'
  | 'workflow_phases'
  | 'task_templates';

export interface CatalogueDuplicateRow {
  key: string;
  /** The name to change; `null` where the entry is removed instead. */
  name: string | null;
  created_at: string | null;
  /** Catalogue entries hanging on this one; `null` where none can. */
  dependents: number | null;
  /** The fields in which the entries differ, with this entry's values. */
  differences: Record<string, unknown>;
}

/** One name of a shared catalogue entry; a display name is empty where the catalogue holds none. */
export interface CatalogueNamePart {
  code: string;
  display_name: string;
  display_name_de: string;
}

export interface CatalogueDuplicateGroup {
  catalogue: SharedCatalogue;
  /** The stored names, joined; shown is `catalogueEntryLabel(label_parts)`. */
  label: string;
  label_parts: CatalogueNamePart[];
  resolved_by: 'rename' | 'remove';
  rows: CatalogueDuplicateRow[];
}

// ── REQ-055: public plant profiles (F-42) ──────────────────────────

export interface PublicPlantLink {
  label: string;
  url: string;
}

/** What everybody sees of a plant. `null` where the garden shows nothing. */
export interface PublicPlantProfile {
  display_name: string;
  scientific_name: string | null;
  common_name: string | null;
  cultivar: string | null;
  bio: string | null;
  ambience_text: string | null;
  origin_text: string | null;
  /** `2024`, `2024-03` or `2024-03-14`. */
  since: string | null;
  location_label: string | null;
  links: PublicPlantLink[];
  avatar_url: string | null;
  header_url: string | null;
  /** Of a plant that left its garden. */
  lifespan: { since: string | null; until: string } | null;
}

export interface PublicPlant {
  /** The current address, without a secret part. */
  slug: string;
  /** The language the garden wrote in. */
  language: string;
  allow_indexing: boolean;
  can_report: boolean;
  shows_footer: boolean;
  profile: PublicPlantProfile;
  /** Of the last whole year. Missing: not switched on, or nothing to tell. */
  year_review?: PlantYearReview;
  /** Missing: not switched on, or no two photos of different days. */
  before_after?: { before: PublicComparedPhoto; after: PublicComparedPhoto };
}

/** What happened to a plant in one year, as numbers and nothing else. */
export interface PlantYearReview {
  year: number;
  watering_count: number;
  new_leaf_count: number;
  photo_count: number;
}

export interface PublicComparedPhoto {
  /** `2024`, `2024-03` or `2024-03-14`. */
  occurred_on: string;
  url: string;
  thumbnail_url: string;
  alt_text: string;
}

/** What a public event says besides its sentence. `null`: nothing, or not released. */
export interface PublicEventDetails {
  to_phase_label: string | null;
  /** Of a phase change a `PhaseEventLabel`, of a disease its name. */
  label: string | null;
  care_category: string | null;
  height_cm: number | null;
  leaf_count: number | null;
  leaf_length_cm: number | null;
  stem_diameter_mm: number | null;
  count: number | null;
  milestone_kind: string | null;
  pest_name: string | null;
  harvest_type: string | null;
  quantity: number | null;
  unit: string | null;
  method: string | null;
  role: string | null;
  termination_type: string | null;
}

export interface PublicPlantEvent {
  /** Opaque; not the key of the event in its garden. */
  id: string;
  event_type: PlantEventType;
  /** `2024`, `2024-03` or `2024-03-14`. */
  occurred_on: string;
  is_automatic: boolean;
  /** A fixed sentence in the language of the profile. */
  text: string;
  title: string | null;
  caption: string | null;
  details: Partial<PublicEventDetails> | null;
  photos: { url: string; thumbnail_url: string; alt_text: string }[];
}

export interface PublicPlantEventPage {
  slug: string;
  language: string;
  items: PublicPlantEvent[];
  /** `null` on the last page. */
  next_cursor: string | null;
}

export const PROFILE_REPORT_REASONS = [
  'illegal_content',
  'personal_data',
  'harassment',
  'spam',
  'copyright',
  'other',
] as const;
/** Why somebody reports a profile, and why the operator blocks one. */
export type ProfileReportReason = (typeof PROFILE_REPORT_REASONS)[number];

export const PROFILE_RELEASE_REASONS = ['resolved', 'mistake', 'other'] as const;
export type ProfileReleaseReason = (typeof PROFILE_RELEASE_REASONS)[number];

export interface ProfileReportCreate {
  reason: ProfileReportReason;
  message: string;
}

/** A profile as the platform admin sees it: no text of it, and not whose it is. */
export interface ModeratedProfile {
  key: string;
  /** `null` when a deleted profile no longer holds its address. */
  public_slug: string | null;
  status: 'active' | 'paused' | 'archived' | 'suspended' | 'deleted';
  is_blocked: boolean;
  is_deleted: boolean;
  updated_at: string | null;
}

export interface ProfileModeration {
  reason: ProfileReportReason | ProfileReleaseReason;
  current_password?: string;
  step_up_code?: string;
  step_up_token?: string;
}

// ── REQ-055 F-43: the profile of a plant, as its garden manages it ──────────

export const IDENTITY_VISIBILITIES = ['internal', 'unlisted', 'public'] as const;
/** Who may see a plant's profile. */
export type IdentityVisibility = (typeof IDENTITY_VISIBILITIES)[number];

/** Why a profile is not seen outside its garden although another level was chosen. */
export type VisibilityRestriction =
  | 'regulated_species'
  | 'public_profiles_disabled'
  | 'not_confirmed'
  /** Before there is a profile only: a deleted one of this plant was blocked. */
  | 'operator_blocked';

export const PERSONALITY_PRESETS = ['friendly', 'minimalist'] as const;
export type PersonalityPreset = (typeof PERSONALITY_PRESETS)[number];

export const SINCE_PRECISIONS = ['day', 'month', 'year'] as const;
export type SincePrecision = (typeof SINCE_PRECISIONS)[number];

export const LOCATION_DISCLOSURES = ['none', 'country', 'region', 'city'] as const;
export type LocationDisclosure = (typeof LOCATION_DISCLOSURES)[number];

/** The fields somebody writes; only those sent are changed. */
export interface PlantIdentityFields {
  display_name: string;
  bio: string | null;
  ambience_text: string | null;
  origin_text: string | null;
  since_date: string | null;
  since_precision: SincePrecision;
  show_cultivar: boolean;
  age_display: boolean;
  show_lifespan: boolean;
  location_disclosure: LocationDisclosure;
  location_label: string | null;
  avatar_attachment_id: string | null;
  header_attachment_id: string | null;
  links: PublicPlantLink[];
  language: string;
  personality_preset: PersonalityPreset;
  og_preview_enabled: boolean;
  show_year_review: boolean;
  show_before_after: boolean;
}

export interface PlantIdentity extends PlantIdentityFields {
  key: string;
  plant_instance_key: string;
  public_slug: string;
  /** The level that was chosen. */
  visibility: IdentityVisibility;
  /** The level that holds now. */
  effective_visibility: IdentityVisibility;
  visibility_restriction: VisibilityRestriction | null;
  allow_indexing: boolean;
  status: 'active' | 'paused' | 'suspended' | 'archived';
  status_reason: 'user' | 'plant_removed' | 'operator' | null;
  created_at: string;
  updated_at: string;
  /** When somebody outside the garden could see it for the first time. */
  published_at: string | null;
}

/** What a plant without a profile starts with. */
export interface PlantIdentityStart {
  display_name: string;
  since: string;
  /** `null`: could not be counted now. */
  photo_count: number | null;
  watering_count: number | null;
  visibility_restriction: VisibilityRestriction | null;
}

export interface PlantIdentityPreview {
  visibility: IdentityVisibility;
  hidden_because: 'internal' | 'suspended' | 'regulated_species' | null;
  profile: PublicPlantProfile | null;
  /** The pictures for the garden; those in `profile` work for the public page only. */
  member_avatar_url: string | null;
  member_header_url: string | null;
  /** Names the garden gave its species or cultivar, left out until somebody answers for them. */
  withheld_names: string[];
  /** The description a new photo of the plant gets. */
  photo_alt_text: string | null;
}

/** How often a profile was looked at; nothing about who did. */
export interface PlantProfileViews {
  total: number;
  days: { day: string; count: number }[];
}

export interface PlantYearReviewAnswer {
  year: number;
  is_running: boolean;
  /** The only year other people can see: the last whole one. */
  public_year: number;
  /** `null`: nothing happened, or the profile rests. */
  review: PlantYearReview | null;
}

export interface ComparedPhoto {
  /** `2024`, `2024-03` or `2024-03-14`. */
  occurred_on: string;
  alt_text: string;
  member_photo_url: string;
}

/** The oldest and the newest photo on the profile. */
export interface PhotoPair {
  before: ComparedPhoto;
  after: ComparedPhoto;
}

export interface PlantIdentityEventPreview {
  items: {
    event: PublicPlantEvent;
    event_key: string;
    /** The photos for the garden, in the order of `event.photos`; those work for the public page only. */
    member_photo_urls: string[];
  }[];
  next_cursor: string | null;
}

export const EVENT_MODES = ['none', 'review', 'auto'] as const;
/** What a profile does with a kind of event by itself. */
export type EventMode = (typeof EVENT_MODES)[number];

export interface EventRule {
  mode: EventMode;
  /** The details shown in addition; of each kind only those in `disclosable`. */
  disclose: string[];
}

/** The whole set of rules, as it is sent. */
export interface EventPolicyUpdate {
  rules: Record<PlantEventType, EventRule>;
  /** A new photo or milestone of one's own appears at once, whatever its rule says. */
  show_own_actions_immediately: boolean;
}

export interface EventPolicy extends EventPolicyUpdate {
  /** Counts the changes; a change names the one it was made on, or nothing is stored. */
  revision: number;
  is_default: boolean;
  defaults: Record<PlantEventType, EventMode>;
  disclosable: Record<PlantEventType, string[]>;
}

export interface PlantShareLink {
  url: string | null;
  og_preview_enabled: boolean;
}

/** What a text may contain without its author meaning it. */
export type TextHint = 'address' | 'person_name' | 'outside_link' | 'blocked_term';

/** One finding of a 409 `identity.text_hints`; sent back, it keeps exactly this text. */
export interface ConfirmedTextHint {
  field: string;
  hint: TextHint;
  digest: string;
}
