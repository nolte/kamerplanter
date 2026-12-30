/**
 * Declarative field visibility configuration per dialog/page.
 * Each field is assigned a minimum ExperienceLevel required to see it.
 */
import type { ExperienceLevel } from '@/api/types';

export interface FieldMeta {
  level: ExperienceLevel;
}

// SpeciesCreateDialog field visibility
// NOTE (v1.1 / F-004): description + growth_habit moved from beginner → intermediate.
// Beginners use QuickAddPlantDialog (search-first), not SpeciesCreateDialog.
export const speciesFieldConfig: Record<string, FieldMeta> = {
  // intermediate (Stammdaten nav is intermediate+)
  common_names: { level: 'intermediate' },
  description: { level: 'intermediate' },
  growth_habit: { level: 'intermediate' },
  propagation_configs: { level: 'intermediate' },
  scientific_name: { level: 'intermediate' },
  family_key: { level: 'intermediate' },
  genus: { level: 'intermediate' },
  // intermediate — cultivation conditions (key info for plant selection)
  container_suitable: { level: 'intermediate' },
  indoor_suitable: { level: 'intermediate' },
  balcony_suitable: { level: 'intermediate' },
  // intermediate — harvest properties (Phase A / WP-7 tiering)
  harvest_pattern: { level: 'intermediate' },
  harvested_part: { level: 'intermediate' },
  cultivation_cycle_type: { level: 'intermediate' },
  bearing_start_year_min: { level: 'intermediate' },
  bearing_start_year_max: { level: 'intermediate' },
  seed_type: { level: 'intermediate' },
  // expert
  root_type: { level: 'expert' },
  photosynthesis_type: { level: 'expert' },
  // expert — Phase A advanced plant properties (WP-7 tiering)
  climacteric: { level: 'expert' },
  dtm_reference: { level: 'expert' },
  flowering_strategy: { level: 'expert' },
  allelopathy_score: { level: 'expert' },
  hardiness_zones: { level: 'expert' },
  native_habitat: { level: 'expert' },
  base_temp: { level: 'expert' },
  synonyms: { level: 'expert' },
  taxonomic_authority: { level: 'expert' },
  taxonomic_status: { level: 'expert' },
  // expert — cultivation conditions (detailed sizing/spacing)
  recommended_container_volume_l: { level: 'expert' },
  min_container_depth_cm: { level: 'expert' },
  mature_height_cm: { level: 'expert' },
  mature_width_cm: { level: 'expert' },
  spacing_cm: { level: 'expert' },
  greenhouse_recommended: { level: 'expert' },
  support_required: { level: 'expert' },
};

// PlantingRunCreateDialog field visibility
export const plantingRunFieldConfig: Record<string, FieldMeta> = {
  // beginner
  name: { level: 'beginner' },
  entries: { level: 'beginner' },
  planned_start_date: { level: 'beginner' },
  // intermediate
  run_type: { level: 'intermediate' },
  site_key: { level: 'intermediate' },
  location_key: { level: 'intermediate' },
  notes: { level: 'intermediate' },
  // expert
  substrate_batch_key: { level: 'expert' },
  source_plant_key: { level: 'expert' },
};

// SiteCreateDialog field visibility
export const siteFieldConfig: Record<string, FieldMeta> = {
  // beginner
  name: { level: 'beginner' },
  type: { level: 'beginner' },
  // intermediate
  gps: { level: 'intermediate' },
  climate_zone: { level: 'intermediate' },
  total_area_m2: { level: 'intermediate' },
  water_config: { level: 'intermediate' },
  frost_dates: { level: 'intermediate' },
  // expert
  // REQ-037 v1.6 (F-29): the site default of the soil-water store capacity (lead only).
  soil_water_capacity_default: { level: 'expert' },
  timezone: { level: 'expert' },
};

// WaterSourceSection detail field visibility
export const waterSourceFieldConfig: Record<string, FieldMeta> = {
  // intermediate (basic water params)
  ec_ms: { level: 'intermediate' },
  ph: { level: 'intermediate' },
  has_ro_system: { level: 'intermediate' },
  // expert (advanced water chemistry)
  alkalinity_ppm: { level: 'expert' },
  gh_ppm: { level: 'expert' },
  calcium_ppm: { level: 'expert' },
  magnesium_ppm: { level: 'expert' },
  chlorine_ppm: { level: 'expert' },
  chloramine_ppm: { level: 'expert' },
  measurement_date: { level: 'expert' },
  source_note: { level: 'expert' },
};




// Navigation items: which minimum level is required.
//
// #3250: the module's default level (`moduleCatalog`, REQ-042) is the authority —
// `ModuleGuard` decides from it whether the page opens at all, and the sidebar
// asks the guard's own question first (`isPathVisible`). A level here can
// therefore only hide an entry *longer* than its module does (REQ-021 §3.3); a
// level below the module's has no effect. One exception, by REQ-042 design: a
// personal `enabled` override shows every entry of that module, whatever its
// level here. Keep the two tables in step anyway, so this
// table says what the sidebar shows: `Sidebar.test.tsx` opens every offered
// entry through the guard at each level.
export const navItemConfig: Record<string, ExperienceLevel> = {
  // beginner. `/pflege` is gone (#3315): it is only a redirect to the task queue,
  // never a sidebar entry, so it has no level to carry.
  '/onboarding': 'beginner',
  '/dashboard': 'beginner',
  '/pflanzen/plant-instances': 'beginner',
  '/aufgaben/queue': 'beginner',
  // REQ-015 — module `calendar` is beginner and the bottom navigation carries
  // the calendar at every level (UI-NFR-005 R-024), so the drawer does too.
  '/kalender': 'beginner',
  // REQ-051 §6.2 / REQ-021 §3.3 — the tenant-wide diary overview is part of
  // the beginner set. Spelling it out instead of relying on the "absent = always
  // visible" default records the REQ-021 assignment where the other beginner
  // paths live; switching it off is the REQ-042 module's job (`diary`), not the
  // experience level's.
  '/tagebuch': 'beginner',
  // REQ-036 — the symptom-based diagnosis, module `ai_assistant` (beginner).
  '/diagnose': 'beginner',
  // REQ-021 §3.3 — sites are basic infrastructure: without a site a beginner has
  // no complete plant workflow (#3276). The other `standorte` entries (substrates,
  // tanks, watering events) stay expert.
  '/standorte/sites': 'beginner',
  // intermediate adds
  '/ueberwinterung/profile': 'intermediate',
  // Module `ai` (REQ-042 §1.3) is intermediate: photo identification opens from
  // that level on. The former `beginner` led a beginner onto the guard (#3250).
  '/pflanzen/identifikation': 'intermediate',
  '/duengung/fertilizers': 'intermediate',
  '/duengung/plans': 'intermediate',
  '/stammdaten/botanical-families': 'intermediate',
  '/stammdaten/species': 'intermediate',
  // expert (all others)
  '/stammdaten/companion-planting': 'expert',
  '/stammdaten/crop-rotation': 'expert',
  // REQ-021 §3.3: activities and import are expert master data (#3276).
  '/stammdaten/activities': 'expert',
  '/stammdaten/import': 'expert',
  '/standorte/substrates': 'expert',
  '/standorte/tanks': 'expert',
  '/aquaponik': 'expert',
  '/standorte/watering-events': 'expert',
  '/pflanzen/calculations': 'expert',
  '/duengung/feeding-events': 'expert',
  '/duengung/calculations': 'expert',
  '/pflanzenschutz/erkennung': 'expert',
  '/pflanzenschutz/pests': 'expert',
  '/pflanzenschutz/diseases': 'expert',
  '/pflanzenschutz/treatments': 'expert',
  '/ernte/batches': 'expert',
  '/aufgaben/workflows': 'expert',
  '/durchlaeufe/planting-runs': 'expert',
  // REQ-013 §2 Staffelanbau — module `runs` is expert, and so is this entry: the
  // former `intermediate` only led an intermediate user onto the guard (#3250).
  '/durchlaeufe/succession-plans': 'expert',
  // REQ-017 — module `propagation` is expert.
  '/vermehrung': 'expert',
  '/phasen/definitionen': 'expert',
  '/phasen/ablaeufe': 'expert',
};

// Section headers: the minimum level where the section appears
export const navSectionConfig: Record<string, ExperienceLevel> = {
  stammdaten: 'intermediate',
  // REQ-021 §3.3 — the section carries the beginner entry `/standorte/sites` (#3276).
  standorte: 'beginner',
  pflanzen: 'beginner',
  duengung: 'intermediate',
  pflanzenschutz: 'expert',
  aquaponik: 'expert',
  ernte: 'expert',
  aufgaben: 'beginner',
  phasen: 'expert',
  // Both entries belong to the expert module `runs` (#3250).
  durchlaeufe: 'expert',
};
