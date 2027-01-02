import contextlib
from typing import Any, cast

from arango.collection import StandardCollection
from arango.database import StandardDatabase
from arango.exceptions import IndexCreateError

from app.common.enums import TaskCategory, TaskStatus
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS

# Document collections
SPECIES = "species"
CULTIVARS = "cultivars"
BOTANICAL_FAMILIES = "botanical_families"
LIFECYCLE_CONFIGS = "lifecycle_configs"
GROWTH_PHASES = "growth_phases"
SITES = "sites"
LOCATIONS = "locations"
SLOTS = "slots"
SUBSTRATES = "substrates"
SUBSTRATE_BATCHES = "substrate_batches"
PLANT_INSTANCES = "plant_instances"
REQUIREMENT_PROFILES = "requirement_profiles"
NUTRIENT_PROFILES = "nutrient_profiles"
PHASE_TRANSITION_RULES = "phase_transition_rules"
PHASE_HISTORIES = "phase_histories"
EXTERNAL_SOURCES = "external_sources"
EXTERNAL_MAPPINGS = "external_mappings"
SYNC_RUNS = "sync_runs"
PLANTING_RUNS = "planting_runs"
PLANTING_RUN_ENTRIES = "planting_run_entries"
SUCCESSION_PLANS = "succession_plans"
TANKS = "tanks"
TANK_STATES = "tank_states"
MAINTENANCE_LOGS = "maintenance_logs"
MAINTENANCE_SCHEDULES = "maintenance_schedules"
FERTILIZERS = "fertilizers"
FERTILIZER_STOCKS = "fertilizer_stocks"
NUTRIENT_PLANS = "nutrient_plans"
NUTRIENT_PLAN_PHASE_ENTRIES = "nutrient_plan_phase_entries"
FEEDING_EVENTS = "feeding_events"
WATERING_EVENTS = "watering_events"
TANK_FILL_EVENTS = "tank_fill_events"

# REQ-010 IPM
PESTS = "pests"
DISEASES = "diseases"
TREATMENTS = "treatments"
INSPECTIONS = "inspections"
TREATMENT_APPLICATIONS = "treatment_applications"

# REQ-007 Harvest
HARVEST_INDICATORS = "harvest_indicators"
HARVEST_OBSERVATIONS = "harvest_observations"
HARVEST_BATCHES = "harvest_batches"
QUALITY_ASSESSMENTS = "quality_assessments"
YIELD_METRICS = "yield_metrics"

# REQ-008 Post-Harvest
POST_HARVEST_BATCHES = "post_harvest_batches"
DRYING_PROGRESS = "drying_progress"
STORAGE_OBSERVATIONS = "storage_observations"
MOLD_ALERTS = "mold_alerts"
BURPING_EVENTS = "burping_events"

# REQ-006 Tasks
WORKFLOW_TEMPLATES = "workflow_templates"
WORKFLOW_PHASES = "workflow_phases"
TASK_TEMPLATES = "task_templates"
TASKS = "tasks"
WORKFLOW_EXECUTIONS = "workflow_executions"
TASK_COMMENTS = "task_comments"
TASK_AUDIT_ENTRIES = "task_audit_entries"

# REQ-023 Auth
USERS = "users"
AUTH_PROVIDERS = "auth_providers"
REFRESH_TOKENS = "refresh_tokens"
OIDC_PROVIDER_CONFIGS = "oidc_provider_configs"
#: The unique key of a provider link (#1869) — see ``ensure_collections``.
AUTH_PROVIDER_UNIQUE_FIELDS = ["provider", "oidc_config_slug", "provider_user_id"]
API_KEYS = "api_keys"

# REQ-024 Tenants
TENANTS = "tenants"
MEMBERSHIPS = "memberships"
INVITATIONS = "invitations"
LOCATION_ASSIGNMENTS = "location_assignments"

# REQ-022 Care Reminders
CARE_PROFILES = "care_profiles"
CARE_CONFIRMATIONS = "care_confirmations"

# REQ-022 Overwintering (G-002)
OVERWINTERING_PROFILES = "overwintering_profiles"
#: Species-level overwintering *templates* curated from the plant Steckbriefe
#: (§4.3), distinct from the per-instance ``OVERWINTERING_PROFILES``.
OVERWINTERING_PROFILE_TEMPLATES = "overwintering_profile_templates"

# REQ-047 Season & overwintering automation
SEASON_STATES = "season_states"

# REQ-020 Onboarding
STARTER_KITS = "starter_kits"
ONBOARDING_STATES = "onboarding_states"
USER_PREFERENCES = "user_preferences"
USER_FAVORITES = "user_favorites"
# REQ-045 v2.0 — personal dashboards, one document per dashboard, bound to a user in a tenant
DASHBOARDS = "dashboards"

# REQ-003 §3a — a garden's own climate and light targets per species and phase name (#3460)
GARDEN_PHASE_TARGETS = "garden_phase_targets"

# REQ-012 Import
IMPORT_JOBS = "import_jobs"

# REQ-015 Calendar
CALENDAR_FEEDS = "calendar_feeds"

# REQ-005 Sensors
SENSORS = "sensors"

# REQ-046 Weather data sources
WEATHER_FORECASTS = "weather_forecasts"
WEATHER_SOURCE_CONFIGS = "weather_source_configs"

# REQ-026 Aquaponics
FISH_SPECIES = "fish_species"
FISH_STOCKS = "fish_stocks"
AQUAPONIC_SYSTEMS = "aquaponic_systems"
WATER_TESTS = "water_tests"
FISH_FEEDING_EVENTS = "fish_feeding_events"
SUPPLEMENTATION_EVENTS = "supplementation_events"

# REQ-018 Environment control / actuators
ACTUATORS = "actuators"
CONTROL_SCHEDULES = "control_schedules"
CONTROL_RULES = "control_rules"
CONTROL_EVENTS = "control_events"
MANUAL_OVERRIDES = "manual_overrides"
EMERGENCY_STOPS = "emergency_stops"  # #3471: an active one locks the automation
PHASE_CONTROL_PROFILES = "phase_control_profiles"

# REQ-016 InvenTree integration (optional)
INVENTREE_CONNECTIONS = "inventree_connections"
INVENTREE_REFERENCES = "inventree_references"
STOCK_TRANSACTIONS = "stock_transactions"
EQUIPMENT = "equipment"

# REQ-041 NASA POWER — long-term monthly climate normals per site
CLIMATE_NORMALS = "climate_normals"

# REQ-039 — canonical plant hardiness-zone reference catalog (global, 1a…13b)
HARDINESS_ZONES = "hardiness_zones"

# REQ-037 — materialised daily irrigation demand (ET₀ → ETc → net demand) per site/run
IRRIGATION_DEMANDS = "irrigation_demands"

# REQ-002 Location Types
LOCATION_TYPES = "location_types"

# System Settings (singleton)
SYSTEM_SETTINGS = "system_settings"

# NFR-016 Schema-migration tracking (versioned migration framework)
SCHEMA_MIGRATIONS = "schema_migrations"

# spec/privacy/09 §2 (PRIV-701) — the redacted report of every privacy migration run, dry run and real
# run: the operator's proof of a migration run. Counts, collection/field names, tenant and row keys only;
# no personal data (``app.migrations.framework.report_store``).
MIGRATION_REPORTS = "migration_reports"

# REQ-027 §7a (#1855) — installation-wide bookkeeping of the deployment mode: the mode the last
# start ran in (``deployment_mode``) and an open light-to-full take-over (``pending_takeover``).
# Also the installation's own id (``instance_id``, #3400).
SYSTEM_META = "system_meta"

# Home Assistant publish selection (per-tenant, per-entity opt-in)
HA_PUBLISH_SETTINGS = "ha_publish_settings"

# Unified Watering Log (replaces WateringEvents + FeedingEvents)
WATERING_LOGS = "watering_logs"

# Activities (Stammdaten)
ACTIVITIES = "activities"

# REQ-013 v2.0 Plant Diary
PLANT_DIARY_ENTRIES = "plant_diary_entries"

# REQ-030 Notifications
NOTIFICATIONS = "notifications"
NOTIFICATION_PREFERENCES = "notification_preferences"

# Phase Sequences
PHASE_DEFINITIONS = "phase_definitions"
PHASE_SEQUENCES = "phase_sequences"
PHASE_SEQUENCE_ENTRIES = "phase_sequence_entries"

# REQ-029 Plant identification (Phase 1 — Pl@ntNet-first)
IDENTIFICATION_REQUESTS = "identification_requests"

# REQ-025 Privacy & GDPR
DATA_EXPORT_REQUESTS = "data_export_requests"
CONSENT_RECORDS = "consent_records"
PROCESSING_RESTRICTIONS = "processing_restrictions"
ERASURE_REQUESTS = "erasure_requests"
EMAIL_CHANGE_REQUESTS = "email_change_requests"
# REQ-024 / REQ-025 (#1769) — proof and retry state of a tenant deletion
TENANT_ERASURE_RECORDS = "tenant_erasure_records"

# REQ-029-A DINOv2 — diagnosis (task B, backlog) + reference-image acquisition
DIAGNOSIS_REQUESTS = "diagnosis_requests"
REFERENCE_IMAGE_JOBS = "reference_image_jobs"

# NFR-013 Object storage — attachment catalog
ATTACHMENTS = "attachments"

# REQ-044 Bildbasierte Schädlingserkennung
PEST_DETECTIONS = "pest_detections"
BENEFICIALS = "beneficials"  # WP-8 — Nützlings-Stammdaten

# REQ-010 User-contributed pest reference images (tenant-private gallery)
PEST_IMAGE_CONTRIBUTIONS = "pest_image_contributions"

# REQ-038 CV disease diagnosis — one document per diagnosis request. Only the
# classifications / phenotype metrics / provenance are kept; the original image
# is never persisted (``image_deleted_at`` set, §4.4).
PLANT_DIAGNOSIS_REQUESTS = "plant_diagnosis_requests"

# REQ-017 Propagation / lineage — one document per propagation event (clone /
# seed cross / graft / division). D10 persists the monocarpic-mother→pup clone
# event; the full propagation surface enriches the same document.
PROPAGATION_EVENTS = "propagation_events"
#: Groups propagation events started together (REQ-017 §2 propagation_batches).
PROPAGATION_BATCHES = "propagation_batches"
#: Reusable rooting / propagation protocol templates (REQ-017 §2 rooting_protocols).
#: ``tenant_key == ""`` marks a global system template.
ROOTING_PROTOCOLS = "rooting_protocols"
#: Free-text phenotype observations recorded against a plant instance (REQ-017 §2).
PHENOTYPE_NOTES = "phenotype_notes"

# REQ-031 KI-Assistent (AI assistant) — tenant/user KI data; vectors live in the
# Knowledge-Service microservice, never in the backend (§3.3).
AI_PROVIDER_CONFIGS = "ai_provider_configs"
AI_CONVERSATIONS = "ai_conversations"
AI_TIP_CACHE = "ai_tip_cache"
AI_AUDIT_LOG = "ai_audit_log"

# REQ-035 KI terminology glossary — curated term skeleton + RAG answer cache.
# Both are global (not tenant-scoped): the glossary is knowledge, not tenant
# data (§6, no PII). The RAG answer text lives in ``glossary_term_cache``; the
# vectors stay in the Knowledge-Service microservice.
GLOSSARY_TERMS = "glossary_terms"
GLOSSARY_TERM_CACHE = "glossary_term_cache"

# REQ-033 MCP server — adapter-layer collections only (no own domain data, §3).
# ``mcp_audit_log`` records one entry per tool call (no PII, only hashes/sizes,
# retention 90d via NFR-011). ``mcp_idempotency_record`` de-duplicates write
# tools by idempotency key (retention 24h).
MCP_AUDIT_LOG = "mcp_audit_log"
MCP_IDEMPOTENCY_RECORD = "mcp_idempotency_record"
#: REQ-053 WP 9.3: the ids of deleted objects a buffered write created, so a late replay does not re-create them.
CLIENT_EVENT_TOMBSTONES = "client_event_tombstones"
#: #2630 — stored objects whose delete failed after their last record was removed; retried by the reconciliation run.
STORAGE_RELEASE_RETRIES = "storage_release_retries"

# MT-014 (#2111) — the persistent security audit: who changed whose membership,
# role or scopes, in which tenant, when. Append-only; retention in NFR-011 R-38.
SECURITY_AUDIT_LOG = "security_audit_log"

# MT-015 (#2112) — which entities of the operator's one Home Assistant instance a
# tenant may use. Maintained by the platform admin; unique per (tenant, entity).
TENANT_HA_ENTITY_GRANTS = "tenant_ha_entity_grants"
#: The identity of a grant — enforced unique, so a re-grant is a no-op.
HA_ENTITY_GRANT_IDENTITY_FIELDS = ["tenant_key", "entity_id"]

# REQ-056 §7 (#2142) — the plan catalogue: named quota sets every tenant points at with
# ``plan_key``. Global (not tenant-scoped), kept by the platform admin; ``standard`` is seeded.
PLANS = "plans"
#: Counting a plan's tenants (listing, refusing to delete a plan in use) reads by this field.
TENANT_PLAN_INDEX_FIELDS = ["plan_key"]

# REQ-056 §8 (#2138) — tenant export requests (tenant-scoped, deleted with the tenant) and tenant
# import requests (global: the target tenant only comes into being during the run).
TENANT_EXPORT_REQUESTS = "tenant_export_requests"
TENANT_IMPORT_REQUESTS = "tenant_import_requests"

# REQ-053 garden plan (migration M1 = v0093, #2323). ``garden_objects`` follow the
# location pattern — ``site_key`` only, the site is the tenant anchor (E-01, #2107);
# the other four carry ``tenant_key`` because they are listed tenant-wide (GP-FR-107)
# or are tenant-scoped master data (§20.13).
GARDEN_OBJECTS = "garden_objects"
CARE_EVENTS = "care_events"
IRRIGATION_ZONES = "irrigation_zones"
GARDEN_PLAN_AUDIT = "garden_plan_audit"
BED_TEMPLATES = "bed_templates"

# REQ-055 §11 — the plant event index, derived from the documents that record what happened (F-25).
PLANT_EVENTS = "plant_events"

#: REQ-055 PS-EVT-018 — one event per source, type and plant. ``changed_at`` is ``null`` except on ``moved``, whose
#: source is the plant itself: going back to a former slot is a second event.
PLANT_EVENT_SOURCE_INDEX_FIELDS = [
    "source_ref.collection",
    "source_ref.key",
    "event_type",
    "plant_instance_key",
    "source_ref.changed_at",
]
#: The timeline of a plant (also its delete), the tenant's events, the digest, the aggregator (REQ-055 §22.3).
PLANT_EVENT_READ_INDEXES = (
    ["plant_instance_key", "occurred_at"],
    ["tenant_key"],
    ["aggregated_into"],
    ["event_type", "occurred_at"],
)

#: How the backfill finds the sources of one plant (REQ-055 PS-EVT-006), where no index did yet. Not unique: the
#: bootstrap creates them, no migration. An array index has no entry for a missing array, so only the others are sparse.
PLANT_EVENT_LOOKUP_INDEXES = (
    (CARE_CONFIRMATIONS, "plant_key"),
    (CARE_CONFIRMATIONS, "watering_log_key"),
    (CARE_EVENTS, "plant_keys[*]"),
    (FEEDING_EVENTS, "plant_keys[*]"),
    (FEEDING_EVENTS, "location_key"),
    (PROPAGATION_EVENTS, "parent_plant_keys[*]"),
    (PROPAGATION_EVENTS, "child_plant_keys[*]"),
    (WATERING_EVENTS, "plant_keys[*]"),
    (WATERING_EVENTS, "slot_keys[*]"),
)

#: REQ-055 §22.2 (F-39) - the profile a garden gives one of its plants, and the tombstone of a deleted one.
PLANT_IDENTITIES = "plant_identities"
#: ``(fields, unique, sparse)``. ``held_slugs`` lists every address a profile holds, the current one and the earlier
#: ones: the unique index over its entries is what keeps an address unique across the installation.
PLANT_IDENTITY_INDEXES: tuple[tuple[tuple[str, ...], bool, bool], ...] = (
    (("held_slugs[*]",), True, False),
    (("public_slug",), True, True),
    (("plant_instance_key",), True, True),
    (("former_plant_instance_key",), False, True),
    (("tenant_key", "status"), False, False),
    (("status", "deleted_at"), False, False),
)

#: REQ-055 PS-PI-018 (F-42) - addresses of erased gardens that nobody gets for 90 days: a keyed digest and an end.
PLANT_ADDRESS_LOCKS = "plant_address_locks"

#: REQ-055 §22.8 (F-39) - who changed what on a profile; keys, field names and levels, never a text.
SOCIAL_AUDIT_EVENTS = "social_audit_events"
SOCIAL_AUDIT_INDEXES: tuple[tuple[tuple[str, ...], bool, bool], ...] = (
    (("tenant_key", "occurred_at"), False, False),
    (("actor.user_key",), False, True),
    (("occurred_at",), False, False),
)

#: REQ-055 §22.4 (F-46) - what Kamerplanter identifies itself with at a server of a foreign service. Of the operator,
#: no garden's.
SOCIAL_PROVIDER_APPS = "social_provider_apps"
#: REQ-055 §22.5 (F-46) - the linked accounts of plants and gardens, each with its encrypted permission.
SOCIAL_CONNECTIONS = "social_connections"
SOCIAL_PROVIDER_APP_INDEXES: tuple[tuple[tuple[str, ...], bool, bool], ...] = (
    (("provider_key", "instance_domain", "app_version"), True, False),
)
#: A disconnected account gives ``identity_key`` up: the unique index binds the live ones only.
SOCIAL_CONNECTION_INDEXES: tuple[tuple[tuple[str, ...], bool, bool], ...] = (
    (("identity_key", "provider_key"), True, True),
    (("tenant_key", "scope", "provider_key"), False, False),
    (("created_by",), False, False),
    (("provider_app_key",), False, False),
    (("status", "revoked_at"), False, False),
)

DOCUMENT_COLLECTIONS = [
    SPECIES,
    CULTIVARS,
    BOTANICAL_FAMILIES,
    LIFECYCLE_CONFIGS,
    GROWTH_PHASES,
    SITES,
    LOCATIONS,
    SLOTS,
    SUBSTRATES,
    SUBSTRATE_BATCHES,
    PLANT_INSTANCES,
    REQUIREMENT_PROFILES,
    GARDEN_PHASE_TARGETS,
    NUTRIENT_PROFILES,
    PHASE_TRANSITION_RULES,
    PHASE_HISTORIES,
    EXTERNAL_SOURCES,
    EXTERNAL_MAPPINGS,
    SYNC_RUNS,
    PLANTING_RUNS,
    PLANTING_RUN_ENTRIES,
    SUCCESSION_PLANS,
    TANKS,
    TANK_STATES,
    MAINTENANCE_LOGS,
    MAINTENANCE_SCHEDULES,
    FERTILIZERS,
    FERTILIZER_STOCKS,
    NUTRIENT_PLANS,
    NUTRIENT_PLAN_PHASE_ENTRIES,
    FEEDING_EVENTS,
    WATERING_EVENTS,
    PESTS,
    DISEASES,
    TREATMENTS,
    INSPECTIONS,
    TREATMENT_APPLICATIONS,
    HARVEST_INDICATORS,
    HARVEST_OBSERVATIONS,
    HARVEST_BATCHES,
    QUALITY_ASSESSMENTS,
    YIELD_METRICS,
    POST_HARVEST_BATCHES,
    DRYING_PROGRESS,
    STORAGE_OBSERVATIONS,
    MOLD_ALERTS,
    BURPING_EVENTS,
    WORKFLOW_TEMPLATES,
    WORKFLOW_PHASES,
    TASK_TEMPLATES,
    TASKS,
    WORKFLOW_EXECUTIONS,
    TASK_COMMENTS,
    TASK_AUDIT_ENTRIES,
    USERS,
    AUTH_PROVIDERS,
    REFRESH_TOKENS,
    OIDC_PROVIDER_CONFIGS,
    TENANTS,
    MEMBERSHIPS,
    INVITATIONS,
    LOCATION_ASSIGNMENTS,
    CARE_PROFILES,
    CARE_CONFIRMATIONS,
    OVERWINTERING_PROFILES,
    OVERWINTERING_PROFILE_TEMPLATES,
    SEASON_STATES,
    STARTER_KITS,
    ONBOARDING_STATES,
    USER_PREFERENCES,
    DASHBOARDS,
    IMPORT_JOBS,
    CALENDAR_FEEDS,
    API_KEYS,
    TANK_FILL_EVENTS,
    SENSORS,
    SYSTEM_SETTINGS,
    SCHEMA_MIGRATIONS,
    MIGRATION_REPORTS,
    SYSTEM_META,
    HA_PUBLISH_SETTINGS,
    LOCATION_TYPES,
    WATERING_LOGS,
    ACTIVITIES,
    NOTIFICATIONS,
    NOTIFICATION_PREFERENCES,
    PLANT_DIARY_ENTRIES,
    PHASE_DEFINITIONS,
    PHASE_SEQUENCES,
    PHASE_SEQUENCE_ENTRIES,
    DATA_EXPORT_REQUESTS,
    CONSENT_RECORDS,
    PROCESSING_RESTRICTIONS,
    ERASURE_REQUESTS,
    EMAIL_CHANGE_REQUESTS,
    TENANT_ERASURE_RECORDS,
    IDENTIFICATION_REQUESTS,
    PLANT_DIAGNOSIS_REQUESTS,
    DIAGNOSIS_REQUESTS,
    REFERENCE_IMAGE_JOBS,
    ATTACHMENTS,
    PEST_DETECTIONS,
    BENEFICIALS,
    PEST_IMAGE_CONTRIBUTIONS,
    PROPAGATION_EVENTS,
    PROPAGATION_BATCHES,
    ROOTING_PROTOCOLS,
    PHENOTYPE_NOTES,
    # REQ-046 Weather data sources
    WEATHER_FORECASTS,
    WEATHER_SOURCE_CONFIGS,
    # REQ-031 KI-Assistent
    AI_PROVIDER_CONFIGS,
    AI_CONVERSATIONS,
    AI_TIP_CACHE,
    AI_AUDIT_LOG,
    # REQ-035 KI terminology glossary
    GLOSSARY_TERMS,
    GLOSSARY_TERM_CACHE,
    # REQ-033 MCP server (adapter-layer only)
    MCP_AUDIT_LOG,
    MCP_IDEMPOTENCY_RECORD,
    # REQ-053 WP 9.3 buffered-write tombstones
    CLIENT_EVENT_TOMBSTONES,
    # #2630 failed object releases, retried
    STORAGE_RELEASE_RETRIES,
    # MT-014 security audit (#2111)
    SECURITY_AUDIT_LOG,
    # MT-015 Home Assistant entity allowlist (#2112)
    TENANT_HA_ENTITY_GRANTS,
    # REQ-056 plan catalogue (#2142)
    PLANS,
    # REQ-056 tenant export / import (#2138)
    TENANT_EXPORT_REQUESTS,
    TENANT_IMPORT_REQUESTS,
    # REQ-026 Aquaponics
    FISH_SPECIES,
    FISH_STOCKS,
    AQUAPONIC_SYSTEMS,
    WATER_TESTS,
    FISH_FEEDING_EVENTS,
    SUPPLEMENTATION_EVENTS,
    # REQ-016 InvenTree integration
    INVENTREE_CONNECTIONS,
    INVENTREE_REFERENCES,
    STOCK_TRANSACTIONS,
    EQUIPMENT,
    # REQ-041 NASA POWER climate normals
    CLIMATE_NORMALS,
    # REQ-039 hardiness-zone reference catalog
    HARDINESS_ZONES,
    # REQ-037 irrigation demands
    IRRIGATION_DEMANDS,
    # REQ-018 Environment control / actuators
    ACTUATORS,
    CONTROL_SCHEDULES,
    CONTROL_RULES,
    CONTROL_EVENTS,
    MANUAL_OVERRIDES,
    EMERGENCY_STOPS,
    PHASE_CONTROL_PROFILES,
    # REQ-053 garden plan (M1, #2323)
    GARDEN_OBJECTS,
    CARE_EVENTS,
    IRRIGATION_ZONES,
    GARDEN_PLAN_AUDIT,
    BED_TEMPLATES,
    # REQ-055 plant event index (F-25): additive, so bootstrap-only (no migration)
    PLANT_EVENTS,
    PLANT_IDENTITIES,
    PLANT_ADDRESS_LOCKS,
    SOCIAL_AUDIT_EVENTS,
    SOCIAL_PROVIDER_APPS,
    SOCIAL_CONNECTIONS,
]

# Edge collections
BELONGS_TO_FAMILY = "belongs_to_family"
HAS_CULTIVAR = "has_cultivar"
HAS_LIFECYCLE = "has_lifecycle"
CONSISTS_OF = "consists_of"
COMPATIBLE_WITH = "compatible_with"
INCOMPATIBLE_WITH = "incompatible_with"
ROTATION_AFTER = "rotation_after"
CONTAINS = "contains"
HAS_SLOT = "has_slot"
FILLED_WITH = "filled_with"
PLACED_IN = "placed_in"
GROWN_IN = "grown_in"
ADJACENT_TO = "adjacent_to"
NEXT_PHASE = "next_phase"
GOVERNED_BY = "governed_by"
REQUIRES_PROFILE = "requires_profile"
USES_NUTRIENTS = "uses_nutrients"
CURRENT_PHASE = "current_phase"
PHASE_HISTORY_EDGE = "phase_history_edge"
ENRICHED_BY = "enriched_by"
RUN_CONTAINS = "run_contains"
RUN_AT_LOCATION = "run_at_location"
RUN_USES_SUBSTRATE = "run_uses_substrate"
HAS_ENTRY = "has_entry"
ENTRY_FOR_SPECIES = "entry_for_species"
# REQ-013 §2 Succession (staggered sowing)
HAS_SUCCESSION_PLAN = "has_succession_plan"
SUCCESSION_AT = "succession_at"
HAS_TANK = "has_tank"
SUPPLIES = "supplies"
FEEDS_FROM = "feeds_from"
HAS_STATE = "has_state"
HAS_MAINTENANCE = "has_maintenance"
HAS_SCHEDULE = "has_schedule"
HAS_COMPONENT = "has_component"
FERT_INCOMPATIBLE = "fert_incompatible"
HAS_STOCK = "has_stock"
FED_BY = "fed_by"
FEEDING_USED = "feeding_used"
HAS_PHASE_ENTRY = "has_phase_entry"
PLAN_USES_FERTILIZER = "plan_uses_fertilizer"
FOLLOWS_PLAN = "follows_plan"
CLONED_FROM = "cloned_from"
# REQ-017 genetic lineage — child (descendant) → parent (ancestor). D10 links a
# monocarpic mother's clonal pup back to the mother instance.
DESCENDED_FROM = "descended_from"
WATERED_PLANT = "watered_plant"
SHARES_PEST_RISK = "shares_pest_risk"
FAMILY_COMPATIBLE_WITH = "family_compatible_with"
FAMILY_INCOMPATIBLE_WITH = "family_incompatible_with"

# REQ-010 IPM edges
INSPECTED_BY = "inspected_by"
DETECTED_PEST = "detected_pest"
DETECTED_DISEASE = "detected_disease"
APPLIED_TO_PLANT = "applied_to_plant"
TREATMENT_USES = "treatment_uses"
TARGETS_PEST = "targets_pest"
TARGETS_DISEASE = "targets_disease"
CONTRAINDICATED_WITH = "contraindicated_with"
VULNERABLE_IN_PHASE = "vulnerable_in_phase"

# REQ-007 Harvest edges
HAS_HARVEST_INDICATOR = "has_harvest_indicator"
OBSERVED_FOR_HARVEST = "observed_for_harvest"
USES_INDICATOR = "uses_indicator"
HARVESTED_AS = "harvested_as"
ASSESSED_BY_QUALITY = "assessed_by_quality"
HAS_YIELD_METRIC = "has_yield_metric"

# REQ-008 Post-Harvest edges
POST_HARVEST_OF = "post_harvest_of"
HAS_DRYING_PROGRESS = "has_drying_progress"
HAS_STORAGE_OBSERVATION = "has_storage_observation"
TRIGGERED_MOLD_ALERT = "triggered_mold_alert"
HAS_BURPING_EVENT = "has_burping_event"

# REQ-006 Task edges
WF_CONTAINS = "wf_contains"
WF_HAS_PHASE = "wf_has_phase"
REQUIRES_PHASE = "requires_phase"
HAS_TASK = "has_task"
TASK_BLOCKS = "task_blocks"
INSTANCE_OF = "instance_of"
WF_EXECUTING = "wf_executing"
WF_GENERATED = "wf_generated"
FOLLOWS_WORKFLOW = "follows_workflow"
TASK_HAS_COMMENT = "task_has_comment"
TASK_HAS_AUDIT = "task_has_audit"
TASK_CLONED_FROM = "task_cloned_from"
TASK_RECURS_FROM = "task_recurs_from"
TASK_ASSIGNED_TO = "task_assigned_to"

# REQ-023 Auth edges
HAS_AUTH_PROVIDER = "has_auth_provider"
HAS_SESSION = "has_session"
HAS_API_KEY = "has_api_key"

# REQ-024 Tenant edges
HAS_MEMBERSHIP = "has_membership"
MEMBERSHIP_IN = "membership_in"
HAS_INVITATION = "has_invitation"
BELONGS_TO_TENANT = "belongs_to_tenant"
ASSIGNED_TO_LOCATION = "assigned_to_location"
ASSIGNMENT_FOR = "assignment_for"
ASSIGNMENT_IN_TENANT = "assignment_in_tenant"

# REQ-019 Substrate edges
USES_TYPE = "uses_type"

# REQ-022 Care Reminder edges
HAS_CARE_PROFILE = "has_care_profile"
CONFIRMS_CARE = "confirms_care"
CARE_EVENT_FOR = "care_event_for"

# REQ-022 Overwintering edges (G-002)
HAS_OVERWINTERING_PROFILE = "has_overwintering_profile"
OVERWINTERS_AT = "overwinters_at"
#: Links a subject (plant instance / planting run) to a *shared, reusable*
#: species-level overwintering template (N subjects → 1 template). Unique on
#: ``_from`` so each subject references at most one shared template.
USES_OVERWINTERING_TEMPLATE = "uses_overwintering_template"

# REQ-047 Season & overwintering automation edge
HAS_SEASON_STATE = "has_season_state"  # sites → season_states (1:1)

# REQ-014 Tank Fill edges
HAS_FILL_EVENT = "has_fill_event"
MIXED_INTO = "mixed_into"
WATERING_FROM = "watering_from"
GENERATED_TASK = "generated_task"

# REQ-005 Sensor edges
MONITORS_TANK = "monitors_tank"
LOCATED_AT = "located_at"

# REQ-046 Weather data sources edges
HAS_FORECAST = "has_forecast"  # sites → weather_forecasts (all source values)
HAS_WEATHER_SOURCE_CONFIG = "has_weather_source_config"  # sites → weather_source_configs (1:1)

# REQ-026 Aquaponics edges
HAS_FISH_STOCK = "has_fish_stock"  # aquaponic_systems → fish_stocks
STOCK_OF_SPECIES = "stock_of_species"  # fish_stocks → fish_species
SYSTEM_HAS_TANK = "system_has_tank"  # aquaponic_systems → tanks (edge prop tank_role)
SYSTEM_HAS_GROWBED = "system_has_growbed"  # aquaponic_systems → slots
WATER_TEST_FOR = "water_test_for"  # water_tests → aquaponic_systems
FEEDING_FOR_STOCK = "feeding_for_stock"  # fish_feeding_events → fish_stocks
SUPPLEMENTATION_FOR = "supplementation_for"  # supplementation_events → aquaponic_systems
COMPATIBLE_FISH_PLANT = "compatible_fish_plant"  # fish_species → species
INCOMPATIBLE_FISH_PLANT = "incompatible_fish_plant"  # fish_species → species

# REQ-018 Environment control / actuator edges
HAS_ACTUATOR = "has_actuator"  # locations → actuators
ACTUATOR_CONTROLS_LOCATION = "actuator_controls_location"  # actuators → locations
ACTUATOR_HAS_SCHEDULE = "actuator_has_schedule"  # actuators → control_schedules
ACTUATOR_HAS_RULE = "actuator_has_rule"  # actuators → control_rules
ACTUATOR_HAS_OVERRIDE = "actuator_has_override"  # actuators → manual_overrides
ACTUATOR_EVENT = "actuator_event"  # actuators → control_events
PHASE_PROFILE = "phase_profile"  # growth_phases → phase_control_profiles
LOCATION_PROFILE = "location_profile"  # locations → phase_control_profiles
RULE_MONITORS = "rule_monitors"  # control_rules → sensors

# REQ-016 InvenTree integration edges
HAS_INVENTREE_REF = "has_inventree_ref"  # fertilizers | tanks | equipment → inventree_references
HAS_STOCK_TRANSACTION = "has_stock_transaction"  # inventree_references → stock_transactions
EQUIPMENT_AT = "equipment_at"  # equipment → locations

# REQ-041 NASA POWER climate-normal edge
HAS_CLIMATE_NORMAL = "has_climate_normal"  # sites → climate_normals (1 per source)

# REQ-039 hardiness-zone assignment edge
LOCATED_IN_ZONE = "located_in_zone"  # sites → hardiness_zones (1 per site)

# REQ-037 irrigation-demand edges
HAS_IRRIGATION_DEMAND = "has_irrigation_demand"  # sites → irrigation_demands
DEMAND_FOR_RUN = "demand_for_run"  # planting_runs → irrigation_demands

# Watering Log edges
LOG_SLOT = "log_slot"
LOG_PLANT = "log_plant"
LOG_FERTILIZER = "log_fertilizer"

# Activity edges
TASK_USES_ACTIVITY = "task_uses_activity"

# REQ-030 Notification edges
NOTIFIED_ABOUT_TASK = "notified_about_task"
NOTIFIED_ABOUT_PLANT = "notified_about_plant"

# REQ-013 v2.0 Plant Diary / Run-level edges
HAS_DIARY_ENTRY = "has_diary_entry"
TO_RUN = "to_run"
NOTIFICATION_FOR_RUN = "notification_for_run"

# Phase Sequence edges
SEQ_HAS_ENTRY = "seq_has_entry"
ENTRY_USES_DEFINITION = "entry_uses_definition"
HAS_PHASE_SEQUENCE = "has_phase_sequence"

# REQ-001 v4.0 — explicit masterdata grants beyond ownership (#1092).
#
# A tenant may share one of *its own* masterdata rows with another tenant without
# making it global. Named here rather than only as a string in
# ``starter_kit_service`` — which was the only reader, and referred to a collection
# nothing created, so its "graceful" fallback was the whole behaviour.
#
# Read-only by construction: the edge widens *visibility*, never write rights. The
# owner keeps update and delete (REQ-049 §2.3).
TENANT_HAS_ACCESS = "tenant_has_access"

# REQ-025 Privacy edges
REQUESTED_EXPORT = "requested_export"
HAS_CONSENT = "has_consent"
HAS_RESTRICTION = "has_restriction"
REQUESTED_ERASURE = "requested_erasure"
REQUESTED_EMAIL_CHANGE = "requested_email_change"

# Watering Schedule edges
RUN_FOLLOWS_PLAN = "run_follows_plan"

# REQ-020 Onboarding edges
INCLUDES_SPECIES = "includes_species"
INCLUDES_CULTIVAR = "includes_cultivar"
INCLUDES_TEMPLATE = "includes_template"
INCLUDES_NUTRIENT_PLAN = "includes_nutrient_plan"
CREATED_BY_WIZARD = "created_by_wizard"

# REQ-044 Pest detection edges (§5.2)
PEST_DETECTION_OF = "pest_detection_of"  # pest_detections → plant_instances/planting_runs
PEST_DETECTION_FLAGGED = "pest_detection_flagged"  # pest_detections → pests
PEST_DETECTION_SUGGESTED_INSPECTION = "pest_detection_suggested_inspection"  # → inspections

# REQ-031 KI-Assistent edges (§3.2)
AI_TIP_REFERENCES_PLANT = "ai_tip_references_plant"  # ai_tip_cache → plant_instances
AI_TIP_REFERENCES_RUN = "ai_tip_references_run"  # ai_tip_cache → planting_runs
AI_CONVERSATION_ABOUT = "ai_conversation_about"  # ai_conversations → plant_instances/planting_runs
AI_AUDIT_ABOUT = "ai_audit_about"  # ai_audit_log → plant_instances/planting_runs

# REQ-038 CV disease diagnosis edges
CV_DIAGNOSED_FOR = "cv_diagnosed_for"  # plant_diagnosis_requests → plant_instances/planting_runs
CV_DIAGNOSIS_FOUND = "cv_diagnosis_found"  # plant_diagnosis_requests → diseases/pests
CV_ATTACHED_TO_INSPECTION = "cv_attached_to_inspection"  # → inspections
CV_PHENOTYPE_OF = "cv_phenotype_of"  # plant_diagnosis_requests → harvest_observations

# REQ-053 garden plan edges (§20.14, M1 #2323)
HAS_GARDEN_OBJECT = "has_garden_object"  # sites → garden_objects
RUN_PLANNED_AT = "run_planned_at"  # planting_runs → slots (planned occupancy with a time window, GP-FR-065)
CARE_EVENT_AT = "care_event_at"  # care_events → locations
TASK_LOGGED_AS = "task_logged_as"  # tasks → care_events
HAS_IRRIGATION_ZONE = "has_irrigation_zone"  # sites → irrigation_zones
ZONE_COVERS = "zone_covers"  # irrigation_zones → locations
ZONE_SUPPLIED_BY = "zone_supplied_by"  # irrigation_zones → garden_objects (water source)
ZONE_ACTUATED_BY = "zone_actuated_by"  # irrigation_zones → actuators

EDGE_COLLECTIONS = [
    TENANT_HAS_ACCESS,
    BELONGS_TO_FAMILY,
    HAS_CULTIVAR,
    HAS_LIFECYCLE,
    CONSISTS_OF,
    COMPATIBLE_WITH,
    INCOMPATIBLE_WITH,
    ROTATION_AFTER,
    CONTAINS,
    HAS_SLOT,
    FILLED_WITH,
    PLACED_IN,
    GROWN_IN,
    ADJACENT_TO,
    NEXT_PHASE,
    GOVERNED_BY,
    REQUIRES_PROFILE,
    USES_NUTRIENTS,
    CURRENT_PHASE,
    PHASE_HISTORY_EDGE,
    ENRICHED_BY,
    RUN_CONTAINS,
    RUN_AT_LOCATION,
    RUN_USES_SUBSTRATE,
    HAS_ENTRY,
    ENTRY_FOR_SPECIES,
    HAS_SUCCESSION_PLAN,
    SUCCESSION_AT,
    HAS_TANK,
    SUPPLIES,
    FEEDS_FROM,
    HAS_STATE,
    HAS_MAINTENANCE,
    HAS_SCHEDULE,
    HAS_COMPONENT,
    FERT_INCOMPATIBLE,
    HAS_STOCK,
    FED_BY,
    FEEDING_USED,
    HAS_PHASE_ENTRY,
    PLAN_USES_FERTILIZER,
    FOLLOWS_PLAN,
    CLONED_FROM,
    DESCENDED_FROM,
    WATERED_PLANT,
    SHARES_PEST_RISK,
    FAMILY_COMPATIBLE_WITH,
    FAMILY_INCOMPATIBLE_WITH,
    INSPECTED_BY,
    DETECTED_PEST,
    DETECTED_DISEASE,
    APPLIED_TO_PLANT,
    TREATMENT_USES,
    TARGETS_PEST,
    TARGETS_DISEASE,
    CONTRAINDICATED_WITH,
    VULNERABLE_IN_PHASE,
    HAS_HARVEST_INDICATOR,
    OBSERVED_FOR_HARVEST,
    USES_INDICATOR,
    HARVESTED_AS,
    ASSESSED_BY_QUALITY,
    HAS_YIELD_METRIC,
    POST_HARVEST_OF,
    HAS_DRYING_PROGRESS,
    HAS_STORAGE_OBSERVATION,
    TRIGGERED_MOLD_ALERT,
    HAS_BURPING_EVENT,
    WF_CONTAINS,
    WF_HAS_PHASE,
    REQUIRES_PHASE,
    HAS_TASK,
    TASK_BLOCKS,
    INSTANCE_OF,
    WF_EXECUTING,
    WF_GENERATED,
    FOLLOWS_WORKFLOW,
    TASK_HAS_COMMENT,
    TASK_HAS_AUDIT,
    TASK_CLONED_FROM,
    TASK_RECURS_FROM,
    TASK_ASSIGNED_TO,
    HAS_AUTH_PROVIDER,
    HAS_SESSION,
    HAS_API_KEY,
    HAS_MEMBERSHIP,
    MEMBERSHIP_IN,
    HAS_INVITATION,
    BELONGS_TO_TENANT,
    ASSIGNED_TO_LOCATION,
    ASSIGNMENT_FOR,
    ASSIGNMENT_IN_TENANT,
    USES_TYPE,
    HAS_CARE_PROFILE,
    CONFIRMS_CARE,
    CARE_EVENT_FOR,
    HAS_OVERWINTERING_PROFILE,
    OVERWINTERS_AT,
    USES_OVERWINTERING_TEMPLATE,
    HAS_SEASON_STATE,
    INCLUDES_SPECIES,
    INCLUDES_CULTIVAR,
    INCLUDES_TEMPLATE,
    INCLUDES_NUTRIENT_PLAN,
    CREATED_BY_WIZARD,
    USER_FAVORITES,
    RUN_FOLLOWS_PLAN,
    MONITORS_TANK,
    LOCATED_AT,
    LOG_SLOT,
    LOG_PLANT,
    LOG_FERTILIZER,
    HAS_FILL_EVENT,
    MIXED_INTO,
    WATERING_FROM,
    GENERATED_TASK,
    TASK_USES_ACTIVITY,
    NOTIFIED_ABOUT_TASK,
    NOTIFIED_ABOUT_PLANT,
    HAS_DIARY_ENTRY,
    TO_RUN,
    NOTIFICATION_FOR_RUN,
    SEQ_HAS_ENTRY,
    ENTRY_USES_DEFINITION,
    HAS_PHASE_SEQUENCE,
    REQUESTED_EXPORT,
    HAS_CONSENT,
    HAS_RESTRICTION,
    REQUESTED_ERASURE,
    REQUESTED_EMAIL_CHANGE,
    PEST_DETECTION_OF,
    PEST_DETECTION_FLAGGED,
    PEST_DETECTION_SUGGESTED_INSPECTION,
    # REQ-038 CV disease diagnosis
    CV_DIAGNOSED_FOR,
    CV_DIAGNOSIS_FOUND,
    CV_ATTACHED_TO_INSPECTION,
    CV_PHENOTYPE_OF,
    # REQ-046 Weather data sources
    HAS_FORECAST,
    HAS_WEATHER_SOURCE_CONFIG,
    # REQ-031 KI-Assistent
    AI_TIP_REFERENCES_PLANT,
    AI_TIP_REFERENCES_RUN,
    AI_CONVERSATION_ABOUT,
    AI_AUDIT_ABOUT,
    # REQ-026 Aquaponics
    HAS_FISH_STOCK,
    STOCK_OF_SPECIES,
    SYSTEM_HAS_TANK,
    SYSTEM_HAS_GROWBED,
    WATER_TEST_FOR,
    FEEDING_FOR_STOCK,
    SUPPLEMENTATION_FOR,
    COMPATIBLE_FISH_PLANT,
    INCOMPATIBLE_FISH_PLANT,
    # REQ-016 InvenTree integration
    HAS_INVENTREE_REF,
    HAS_STOCK_TRANSACTION,
    EQUIPMENT_AT,
    # REQ-041 NASA POWER climate normals
    HAS_CLIMATE_NORMAL,
    # REQ-039 hardiness-zone assignment
    LOCATED_IN_ZONE,
    # REQ-037 irrigation demands
    HAS_IRRIGATION_DEMAND,
    DEMAND_FOR_RUN,
    # REQ-018 Environment control / actuators
    HAS_ACTUATOR,
    ACTUATOR_CONTROLS_LOCATION,
    ACTUATOR_HAS_SCHEDULE,
    ACTUATOR_HAS_RULE,
    ACTUATOR_HAS_OVERRIDE,
    ACTUATOR_EVENT,
    PHASE_PROFILE,
    LOCATION_PROFILE,
    RULE_MONITORS,
    # REQ-053 garden plan (M1, #2323)
    HAS_GARDEN_OBJECT,
    RUN_PLANNED_AT,
    CARE_EVENT_AT,
    TASK_LOGGED_AS,
    HAS_IRRIGATION_ZONE,
    ZONE_COVERS,
    ZONE_SUPPLIED_BY,
    ZONE_ACTUATED_BY,
]

#: The eight edge collections REQ-053 §20.14 adds (M1 = v0093 creates them on existing volumes).
GARDEN_PLAN_EDGE_COLLECTIONS = (
    HAS_GARDEN_OBJECT,
    RUN_PLANNED_AT,
    CARE_EVENT_AT,
    TASK_LOGGED_AS,
    HAS_IRRIGATION_ZONE,
    ZONE_COVERS,
    ZONE_SUPPLIED_BY,
    ZONE_ACTUATED_BY,
)

GRAPH_NAME = "kamerplanter_graph"

GRAPH_EDGE_DEFINITIONS = [
    {
        # tenants -> the masterdata rows they have been granted access to (#1092).
        # Species and cultivars only: those are the hybrid-catalogue entities an
        # owner can share. Adding a vertex collection here is a deliberate widening
        # of what may be granted, not a formality.
        "edge_collection": TENANT_HAS_ACCESS,
        "from_vertex_collections": [TENANTS],
        "to_vertex_collections": [SPECIES, CULTIVARS],
    },
    {
        "edge_collection": BELONGS_TO_FAMILY,
        "from_vertex_collections": [SPECIES],
        "to_vertex_collections": [BOTANICAL_FAMILIES],
    },
    {
        "edge_collection": HAS_CULTIVAR,
        "from_vertex_collections": [SPECIES],
        "to_vertex_collections": [CULTIVARS],
    },
    {
        "edge_collection": HAS_LIFECYCLE,
        "from_vertex_collections": [SPECIES],
        "to_vertex_collections": [LIFECYCLE_CONFIGS],
    },
    {
        "edge_collection": CONSISTS_OF,
        "from_vertex_collections": [LIFECYCLE_CONFIGS],
        "to_vertex_collections": [GROWTH_PHASES],
    },
    {
        "edge_collection": COMPATIBLE_WITH,
        "from_vertex_collections": [SPECIES],
        "to_vertex_collections": [SPECIES],
    },
    {
        "edge_collection": INCOMPATIBLE_WITH,
        "from_vertex_collections": [SPECIES],
        "to_vertex_collections": [SPECIES],
    },
    {
        "edge_collection": ROTATION_AFTER,
        "from_vertex_collections": [BOTANICAL_FAMILIES],
        "to_vertex_collections": [BOTANICAL_FAMILIES],
    },
    {
        "edge_collection": CONTAINS,
        "from_vertex_collections": [SITES, LOCATIONS],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": HAS_SLOT,
        "from_vertex_collections": [LOCATIONS],
        "to_vertex_collections": [SLOTS],
    },
    {
        "edge_collection": FILLED_WITH,
        "from_vertex_collections": [SLOTS],
        "to_vertex_collections": [SUBSTRATE_BATCHES],
    },
    {
        "edge_collection": PLACED_IN,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [SLOTS],
    },
    {
        "edge_collection": GROWN_IN,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [SUBSTRATE_BATCHES],
    },
    {
        "edge_collection": ADJACENT_TO,
        "from_vertex_collections": [SLOTS],
        "to_vertex_collections": [SLOTS],
    },
    {
        "edge_collection": NEXT_PHASE,
        "from_vertex_collections": [GROWTH_PHASES],
        "to_vertex_collections": [GROWTH_PHASES],
    },
    {
        "edge_collection": GOVERNED_BY,
        "from_vertex_collections": [GROWTH_PHASES],
        "to_vertex_collections": [PHASE_TRANSITION_RULES],
    },
    {
        "edge_collection": REQUIRES_PROFILE,
        "from_vertex_collections": [GROWTH_PHASES],
        "to_vertex_collections": [REQUIREMENT_PROFILES],
    },
    {
        "edge_collection": USES_NUTRIENTS,
        "from_vertex_collections": [GROWTH_PHASES],
        "to_vertex_collections": [NUTRIENT_PROFILES],
    },
    {
        "edge_collection": CURRENT_PHASE,
        "from_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS],
        "to_vertex_collections": [GROWTH_PHASES],
    },
    {
        "edge_collection": PHASE_HISTORY_EDGE,
        "from_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS],
        "to_vertex_collections": [PHASE_HISTORIES],
    },
    {
        "edge_collection": ENRICHED_BY,
        "from_vertex_collections": [SPECIES, CULTIVARS],
        "to_vertex_collections": [EXTERNAL_SOURCES],
    },
    {
        "edge_collection": RUN_CONTAINS,
        "from_vertex_collections": [PLANTING_RUNS],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    {
        "edge_collection": RUN_AT_LOCATION,
        "from_vertex_collections": [PLANTING_RUNS],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": RUN_USES_SUBSTRATE,
        "from_vertex_collections": [PLANTING_RUNS],
        "to_vertex_collections": [SUBSTRATE_BATCHES],
    },
    {
        "edge_collection": HAS_ENTRY,
        "from_vertex_collections": [PLANTING_RUNS],
        "to_vertex_collections": [PLANTING_RUN_ENTRIES],
    },
    {
        "edge_collection": ENTRY_FOR_SPECIES,
        "from_vertex_collections": [PLANTING_RUN_ENTRIES],
        "to_vertex_collections": [SPECIES],
    },
    # REQ-013 §2 Succession (staggered sowing)
    {
        "edge_collection": HAS_SUCCESSION_PLAN,
        "from_vertex_collections": [SUCCESSION_PLANS],
        "to_vertex_collections": [PLANTING_RUNS],
    },
    {
        "edge_collection": SUCCESSION_AT,
        "from_vertex_collections": [SUCCESSION_PLANS],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": HAS_TANK,
        "from_vertex_collections": [LOCATIONS],
        "to_vertex_collections": [TANKS],
    },
    {
        "edge_collection": SUPPLIES,
        "from_vertex_collections": [TANKS],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": FEEDS_FROM,
        "from_vertex_collections": [TANKS],
        "to_vertex_collections": [TANKS],
    },
    {
        "edge_collection": HAS_STATE,
        "from_vertex_collections": [TANKS],
        "to_vertex_collections": [TANK_STATES],
    },
    {
        "edge_collection": HAS_MAINTENANCE,
        "from_vertex_collections": [TANKS],
        "to_vertex_collections": [MAINTENANCE_LOGS],
    },
    {
        "edge_collection": HAS_SCHEDULE,
        "from_vertex_collections": [TANKS],
        "to_vertex_collections": [MAINTENANCE_SCHEDULES],
    },
    {
        "edge_collection": HAS_COMPONENT,
        "from_vertex_collections": [FERTILIZERS],
        "to_vertex_collections": [FERTILIZERS],
    },
    {
        "edge_collection": FERT_INCOMPATIBLE,
        "from_vertex_collections": [FERTILIZERS],
        "to_vertex_collections": [FERTILIZERS],
    },
    {
        "edge_collection": HAS_STOCK,
        "from_vertex_collections": [FERTILIZERS],
        "to_vertex_collections": [FERTILIZER_STOCKS],
    },
    {
        "edge_collection": FED_BY,
        "from_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS],
        "to_vertex_collections": [FEEDING_EVENTS],
    },
    {
        "edge_collection": FEEDING_USED,
        "from_vertex_collections": [FEEDING_EVENTS],
        "to_vertex_collections": [FERTILIZERS],
    },
    {
        "edge_collection": HAS_PHASE_ENTRY,
        "from_vertex_collections": [NUTRIENT_PLANS],
        "to_vertex_collections": [NUTRIENT_PLAN_PHASE_ENTRIES],
    },
    {
        "edge_collection": PLAN_USES_FERTILIZER,
        "from_vertex_collections": [NUTRIENT_PLAN_PHASE_ENTRIES],
        "to_vertex_collections": [FERTILIZERS],
    },
    {
        "edge_collection": FOLLOWS_PLAN,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [NUTRIENT_PLANS],
    },
    {
        "edge_collection": CLONED_FROM,
        "from_vertex_collections": [NUTRIENT_PLANS],
        "to_vertex_collections": [NUTRIENT_PLANS],
    },
    {
        # REQ-017 lineage: child (descendant) instance → parent (ancestor) instance.
        "edge_collection": DESCENDED_FROM,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    {
        "edge_collection": WATERED_PLANT,
        "from_vertex_collections": [WATERING_EVENTS],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    {
        "edge_collection": SHARES_PEST_RISK,
        "from_vertex_collections": [BOTANICAL_FAMILIES],
        "to_vertex_collections": [BOTANICAL_FAMILIES],
    },
    {
        "edge_collection": FAMILY_COMPATIBLE_WITH,
        "from_vertex_collections": [BOTANICAL_FAMILIES],
        "to_vertex_collections": [BOTANICAL_FAMILIES],
    },
    {
        "edge_collection": FAMILY_INCOMPATIBLE_WITH,
        "from_vertex_collections": [BOTANICAL_FAMILIES],
        "to_vertex_collections": [BOTANICAL_FAMILIES],
    },
    # REQ-010 IPM
    {
        "edge_collection": INSPECTED_BY,
        "from_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS],
        "to_vertex_collections": [INSPECTIONS],
    },
    {
        "edge_collection": DETECTED_PEST,
        "from_vertex_collections": [INSPECTIONS],
        "to_vertex_collections": [PESTS],
    },
    {
        "edge_collection": DETECTED_DISEASE,
        "from_vertex_collections": [INSPECTIONS],
        "to_vertex_collections": [DISEASES],
    },
    {
        "edge_collection": APPLIED_TO_PLANT,
        "from_vertex_collections": [TREATMENT_APPLICATIONS],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    {
        "edge_collection": TREATMENT_USES,
        "from_vertex_collections": [TREATMENT_APPLICATIONS],
        "to_vertex_collections": [TREATMENTS],
    },
    {
        "edge_collection": TARGETS_PEST,
        "from_vertex_collections": [TREATMENTS],
        "to_vertex_collections": [PESTS],
    },
    {
        "edge_collection": TARGETS_DISEASE,
        "from_vertex_collections": [TREATMENTS],
        "to_vertex_collections": [DISEASES],
    },
    {
        "edge_collection": CONTRAINDICATED_WITH,
        "from_vertex_collections": [TREATMENTS],
        "to_vertex_collections": [TREATMENTS],
    },
    {
        "edge_collection": VULNERABLE_IN_PHASE,
        "from_vertex_collections": [GROWTH_PHASES],
        "to_vertex_collections": [PESTS, DISEASES],
    },
    # REQ-007 Harvest
    {
        "edge_collection": HAS_HARVEST_INDICATOR,
        "from_vertex_collections": [SPECIES],
        "to_vertex_collections": [HARVEST_INDICATORS],
    },
    {
        "edge_collection": OBSERVED_FOR_HARVEST,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [HARVEST_OBSERVATIONS],
    },
    {
        "edge_collection": USES_INDICATOR,
        "from_vertex_collections": [HARVEST_OBSERVATIONS],
        "to_vertex_collections": [HARVEST_INDICATORS],
    },
    {
        "edge_collection": HARVESTED_AS,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [HARVEST_BATCHES],
    },
    {
        "edge_collection": ASSESSED_BY_QUALITY,
        "from_vertex_collections": [HARVEST_BATCHES],
        "to_vertex_collections": [QUALITY_ASSESSMENTS],
    },
    {
        "edge_collection": HAS_YIELD_METRIC,
        "from_vertex_collections": [HARVEST_BATCHES],
        "to_vertex_collections": [YIELD_METRICS],
    },
    # REQ-008 Post-Harvest
    {
        "edge_collection": POST_HARVEST_OF,
        "from_vertex_collections": [HARVEST_BATCHES],
        "to_vertex_collections": [POST_HARVEST_BATCHES],
    },
    {
        "edge_collection": HAS_DRYING_PROGRESS,
        "from_vertex_collections": [POST_HARVEST_BATCHES],
        "to_vertex_collections": [DRYING_PROGRESS],
    },
    {
        "edge_collection": HAS_STORAGE_OBSERVATION,
        "from_vertex_collections": [POST_HARVEST_BATCHES],
        "to_vertex_collections": [STORAGE_OBSERVATIONS],
    },
    {
        "edge_collection": TRIGGERED_MOLD_ALERT,
        "from_vertex_collections": [POST_HARVEST_BATCHES],
        "to_vertex_collections": [MOLD_ALERTS],
    },
    {
        "edge_collection": HAS_BURPING_EVENT,
        "from_vertex_collections": [POST_HARVEST_BATCHES],
        "to_vertex_collections": [BURPING_EVENTS],
    },
    # REQ-006 Tasks
    {
        "edge_collection": WF_CONTAINS,
        "from_vertex_collections": [WORKFLOW_TEMPLATES],
        "to_vertex_collections": [TASK_TEMPLATES],
    },
    {
        "edge_collection": WF_HAS_PHASE,
        "from_vertex_collections": [WORKFLOW_TEMPLATES],
        "to_vertex_collections": [WORKFLOW_PHASES],
    },
    {
        "edge_collection": REQUIRES_PHASE,
        "from_vertex_collections": [TASK_TEMPLATES],
        "to_vertex_collections": [GROWTH_PHASES],
    },
    {
        "edge_collection": HAS_TASK,
        # + garden_objects since M1 (REQ-053 §20.14): a tree or a water source carries tasks too.
        "from_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS, LOCATIONS, TANKS, GARDEN_OBJECTS],
        "to_vertex_collections": [TASKS],
    },
    {
        "edge_collection": TASK_BLOCKS,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [TASKS],
    },
    {
        "edge_collection": INSTANCE_OF,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [TASK_TEMPLATES],
    },
    {
        "edge_collection": WF_EXECUTING,
        "from_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS, LOCATIONS, TANKS],
        "to_vertex_collections": [WORKFLOW_EXECUTIONS],
    },
    {
        "edge_collection": WF_GENERATED,
        "from_vertex_collections": [WORKFLOW_EXECUTIONS],
        "to_vertex_collections": [TASKS],
    },
    {
        "edge_collection": FOLLOWS_WORKFLOW,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [WORKFLOW_TEMPLATES],
    },
    {
        "edge_collection": TASK_HAS_COMMENT,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [TASK_COMMENTS],
    },
    {
        "edge_collection": TASK_HAS_AUDIT,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [TASK_AUDIT_ENTRIES],
    },
    {
        "edge_collection": TASK_CLONED_FROM,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [TASKS],
    },
    {
        "edge_collection": TASK_RECURS_FROM,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [TASKS],
    },
    {
        "edge_collection": TASK_ASSIGNED_TO,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [USERS],
    },
    # REQ-023 Auth
    {
        "edge_collection": HAS_AUTH_PROVIDER,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [AUTH_PROVIDERS],
    },
    {
        "edge_collection": HAS_SESSION,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [REFRESH_TOKENS],
    },
    {
        "edge_collection": HAS_API_KEY,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [API_KEYS],
    },
    # REQ-024 Tenants
    # Both ends follow ``ArangoMembershipRepository``, which writes the chain
    # ``user -> membership -> tenant`` (#1574). The table previously declared
    # ``tenants -> memberships`` and ``users -> memberships``; the second of those
    # does not even name the collection its own edge is called after. No stored
    # edge had to move: ``create_edge`` inserts straight into the edge collection,
    # so the documents have always had the shape declared here.
    {
        "edge_collection": HAS_MEMBERSHIP,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [MEMBERSHIPS],
    },
    {
        "edge_collection": MEMBERSHIP_IN,
        "from_vertex_collections": [MEMBERSHIPS],
        "to_vertex_collections": [TENANTS],
    },
    {
        "edge_collection": HAS_INVITATION,
        "from_vertex_collections": [TENANTS],
        "to_vertex_collections": [INVITATIONS],
    },
    {
        "edge_collection": BELONGS_TO_TENANT,
        # + care_events, irrigation_zones, bed_templates since M1 (REQ-053 §20.14) —
        # NOT garden_objects: they hang off their site like locations do (E-01).
        "from_vertex_collections": [
            SITES,
            PLANT_INSTANCES,
            PLANTING_RUNS,
            TANKS,
            FERTILIZERS,
            NUTRIENT_PLANS,
            TASKS,
            CARE_EVENTS,
            IRRIGATION_ZONES,
            BED_TEMPLATES,
        ],
        "to_vertex_collections": [TENANTS],
    },
    {
        "edge_collection": ASSIGNED_TO_LOCATION,
        "from_vertex_collections": [LOCATION_ASSIGNMENTS],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": ASSIGNMENT_FOR,
        "from_vertex_collections": [LOCATION_ASSIGNMENTS],
        "to_vertex_collections": [MEMBERSHIPS],
    },
    {
        "edge_collection": ASSIGNMENT_IN_TENANT,
        "from_vertex_collections": [LOCATION_ASSIGNMENTS],
        "to_vertex_collections": [TENANTS],
    },
    # REQ-019 Substrate
    {
        "edge_collection": USES_TYPE,
        "from_vertex_collections": [SUBSTRATE_BATCHES],
        "to_vertex_collections": [SUBSTRATES],
    },
    # REQ-022 Care Reminders
    {
        "edge_collection": HAS_CARE_PROFILE,
        "from_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS],
        "to_vertex_collections": [CARE_PROFILES],
    },
    {
        "edge_collection": CONFIRMS_CARE,
        "from_vertex_collections": [CARE_CONFIRMATIONS],
        "to_vertex_collections": [CARE_PROFILES],
    },
    {
        "edge_collection": CARE_EVENT_FOR,
        # + care_events since M1 (REQ-053 §20.10): the care protocol names the plants it was for.
        "from_vertex_collections": [CARE_CONFIRMATIONS, CARE_EVENTS],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    # REQ-022 Overwintering (G-002)
    {
        "edge_collection": HAS_OVERWINTERING_PROFILE,
        "from_vertex_collections": [PLANTING_RUNS, PLANT_INSTANCES],
        "to_vertex_collections": [OVERWINTERING_PROFILES],
    },
    {
        "edge_collection": OVERWINTERS_AT,
        "from_vertex_collections": [OVERWINTERING_PROFILES],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": USES_OVERWINTERING_TEMPLATE,
        "from_vertex_collections": [PLANTING_RUNS, PLANT_INSTANCES],
        "to_vertex_collections": [OVERWINTERING_PROFILE_TEMPLATES],
    },
    # REQ-047 Season & overwintering automation
    {
        "edge_collection": HAS_SEASON_STATE,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [SEASON_STATES],
    },
    # REQ-020 Onboarding
    {
        "edge_collection": INCLUDES_SPECIES,
        "from_vertex_collections": [STARTER_KITS],
        "to_vertex_collections": [SPECIES],
    },
    {
        "edge_collection": INCLUDES_CULTIVAR,
        "from_vertex_collections": [STARTER_KITS],
        "to_vertex_collections": [CULTIVARS],
    },
    {
        "edge_collection": INCLUDES_TEMPLATE,
        "from_vertex_collections": [STARTER_KITS],
        "to_vertex_collections": [WORKFLOW_TEMPLATES],
    },
    {
        "edge_collection": INCLUDES_NUTRIENT_PLAN,
        "from_vertex_collections": [STARTER_KITS],
        "to_vertex_collections": [NUTRIENT_PLANS],
    },
    {
        "edge_collection": CREATED_BY_WIZARD,
        "from_vertex_collections": [ONBOARDING_STATES],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    {
        "edge_collection": USER_FAVORITES,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [SPECIES, NUTRIENT_PLANS, FERTILIZERS],
    },
    # Watering Schedule
    {
        "edge_collection": RUN_FOLLOWS_PLAN,
        "from_vertex_collections": [PLANTING_RUNS],
        "to_vertex_collections": [NUTRIENT_PLANS],
    },
    # REQ-005 Sensors
    {
        "edge_collection": MONITORS_TANK,
        "from_vertex_collections": [SENSORS],
        "to_vertex_collections": [TANKS],
    },
    {
        "edge_collection": LOCATED_AT,
        "from_vertex_collections": [SENSORS],
        "to_vertex_collections": [SITES, LOCATIONS],
    },
    # Watering Log edges
    {
        "edge_collection": LOG_SLOT,
        "from_vertex_collections": [WATERING_LOGS],
        "to_vertex_collections": [SLOTS],
    },
    {
        "edge_collection": LOG_PLANT,
        "from_vertex_collections": [WATERING_LOGS],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    {
        "edge_collection": LOG_FERTILIZER,
        "from_vertex_collections": [WATERING_LOGS],
        "to_vertex_collections": [FERTILIZERS],
    },
    # Activity edges
    {
        "edge_collection": TASK_USES_ACTIVITY,
        "from_vertex_collections": [TASKS, TASK_TEMPLATES],
        "to_vertex_collections": [ACTIVITIES],
    },
    # REQ-014 Tank Fill
    {
        "edge_collection": HAS_FILL_EVENT,
        "from_vertex_collections": [TANKS],
        "to_vertex_collections": [TANK_FILL_EVENTS],
    },
    {
        "edge_collection": MIXED_INTO,
        "from_vertex_collections": [NUTRIENT_PLANS],
        "to_vertex_collections": [TANK_FILL_EVENTS],
    },
    {
        "edge_collection": WATERING_FROM,
        "from_vertex_collections": [WATERING_EVENTS],
        "to_vertex_collections": [TANK_FILL_EVENTS],
    },
    {
        "edge_collection": GENERATED_TASK,
        "from_vertex_collections": [MAINTENANCE_SCHEDULES],
        "to_vertex_collections": [TASKS],
    },
    # REQ-030 Notifications
    {
        "edge_collection": NOTIFIED_ABOUT_TASK,
        "from_vertex_collections": [NOTIFICATIONS],
        "to_vertex_collections": [TASKS],
    },
    {
        "edge_collection": NOTIFIED_ABOUT_PLANT,
        "from_vertex_collections": [NOTIFICATIONS],
        "to_vertex_collections": [PLANT_INSTANCES],
    },
    # REQ-013 v2.0 Plant Diary / Run-level edges
    {
        "edge_collection": HAS_DIARY_ENTRY,
        "from_vertex_collections": [PLANT_INSTANCES],
        "to_vertex_collections": [PLANT_DIARY_ENTRIES],
    },
    {
        "edge_collection": TO_RUN,
        "from_vertex_collections": [TREATMENT_APPLICATIONS],
        "to_vertex_collections": [PLANTING_RUNS],
    },
    {
        "edge_collection": NOTIFICATION_FOR_RUN,
        "from_vertex_collections": [NOTIFICATIONS],
        "to_vertex_collections": [PLANTING_RUNS],
    },
    # Phase Sequences
    {
        "edge_collection": SEQ_HAS_ENTRY,
        "from_vertex_collections": [PHASE_SEQUENCES],
        "to_vertex_collections": [PHASE_SEQUENCE_ENTRIES],
    },
    {
        "edge_collection": ENTRY_USES_DEFINITION,
        "from_vertex_collections": [PHASE_SEQUENCE_ENTRIES],
        "to_vertex_collections": [PHASE_DEFINITIONS],
    },
    {
        "edge_collection": HAS_PHASE_SEQUENCE,
        "from_vertex_collections": [SPECIES],
        "to_vertex_collections": [PHASE_SEQUENCES],
    },
    # REQ-025 Privacy
    {
        "edge_collection": REQUESTED_EXPORT,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [DATA_EXPORT_REQUESTS],
    },
    {
        "edge_collection": HAS_CONSENT,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [CONSENT_RECORDS],
    },
    {
        "edge_collection": HAS_RESTRICTION,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [PROCESSING_RESTRICTIONS],
    },
    {
        "edge_collection": REQUESTED_ERASURE,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [ERASURE_REQUESTS],
    },
    {
        "edge_collection": REQUESTED_EMAIL_CHANGE,
        "from_vertex_collections": [USERS],
        "to_vertex_collections": [EMAIL_CHANGE_REQUESTS],
    },
    # REQ-044 Pest detection edges (§5.2)
    {
        "edge_collection": PEST_DETECTION_OF,
        "from_vertex_collections": [PEST_DETECTIONS],
        "to_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS],
    },
    {
        "edge_collection": PEST_DETECTION_FLAGGED,
        "from_vertex_collections": [PEST_DETECTIONS],
        "to_vertex_collections": [PESTS],
    },
    {
        "edge_collection": PEST_DETECTION_SUGGESTED_INSPECTION,
        "from_vertex_collections": [PEST_DETECTIONS],
        "to_vertex_collections": [INSPECTIONS],
    },
    # REQ-038 CV disease diagnosis edges
    {
        "edge_collection": CV_DIAGNOSED_FOR,
        "from_vertex_collections": [PLANT_DIAGNOSIS_REQUESTS],
        "to_vertex_collections": [PLANT_INSTANCES, PLANTING_RUNS],
    },
    {
        "edge_collection": CV_DIAGNOSIS_FOUND,
        "from_vertex_collections": [PLANT_DIAGNOSIS_REQUESTS],
        "to_vertex_collections": [DISEASES, PESTS],
    },
    {
        "edge_collection": CV_ATTACHED_TO_INSPECTION,
        "from_vertex_collections": [PLANT_DIAGNOSIS_REQUESTS],
        "to_vertex_collections": [INSPECTIONS],
    },
    {
        "edge_collection": CV_PHENOTYPE_OF,
        "from_vertex_collections": [PLANT_DIAGNOSIS_REQUESTS],
        "to_vertex_collections": [HARVEST_OBSERVATIONS],
    },
    # REQ-046 Weather data sources
    {
        "edge_collection": HAS_FORECAST,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [WEATHER_FORECASTS],
    },
    {
        "edge_collection": HAS_WEATHER_SOURCE_CONFIG,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [WEATHER_SOURCE_CONFIGS],
    },
    # REQ-026 Aquaponics
    {
        "edge_collection": HAS_FISH_STOCK,
        "from_vertex_collections": [AQUAPONIC_SYSTEMS],
        "to_vertex_collections": [FISH_STOCKS],
    },
    {
        "edge_collection": STOCK_OF_SPECIES,
        "from_vertex_collections": [FISH_STOCKS],
        "to_vertex_collections": [FISH_SPECIES],
    },
    {
        "edge_collection": SYSTEM_HAS_TANK,
        "from_vertex_collections": [AQUAPONIC_SYSTEMS],
        "to_vertex_collections": [TANKS],
    },
    {
        "edge_collection": SYSTEM_HAS_GROWBED,
        "from_vertex_collections": [AQUAPONIC_SYSTEMS],
        "to_vertex_collections": [SLOTS],
    },
    {
        "edge_collection": WATER_TEST_FOR,
        "from_vertex_collections": [WATER_TESTS],
        "to_vertex_collections": [AQUAPONIC_SYSTEMS],
    },
    {
        "edge_collection": FEEDING_FOR_STOCK,
        "from_vertex_collections": [FISH_FEEDING_EVENTS],
        "to_vertex_collections": [FISH_STOCKS],
    },
    {
        "edge_collection": SUPPLEMENTATION_FOR,
        "from_vertex_collections": [SUPPLEMENTATION_EVENTS],
        "to_vertex_collections": [AQUAPONIC_SYSTEMS],
    },
    {
        "edge_collection": COMPATIBLE_FISH_PLANT,
        "from_vertex_collections": [FISH_SPECIES],
        "to_vertex_collections": [SPECIES],
    },
    {
        "edge_collection": INCOMPATIBLE_FISH_PLANT,
        "from_vertex_collections": [FISH_SPECIES],
        "to_vertex_collections": [SPECIES],
    },
    # REQ-016 InvenTree integration
    {
        "edge_collection": HAS_INVENTREE_REF,
        "from_vertex_collections": [FERTILIZERS, TANKS, EQUIPMENT],
        "to_vertex_collections": [INVENTREE_REFERENCES],
    },
    {
        "edge_collection": HAS_STOCK_TRANSACTION,
        "from_vertex_collections": [INVENTREE_REFERENCES],
        "to_vertex_collections": [STOCK_TRANSACTIONS],
    },
    {
        "edge_collection": EQUIPMENT_AT,
        "from_vertex_collections": [EQUIPMENT],
        "to_vertex_collections": [LOCATIONS],
    },
    # REQ-041 NASA POWER climate normals
    {
        "edge_collection": HAS_CLIMATE_NORMAL,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [CLIMATE_NORMALS],
    },
    # REQ-039 hardiness-zone assignment
    {
        "edge_collection": LOCATED_IN_ZONE,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [HARDINESS_ZONES],
    },
    # REQ-037 irrigation demands
    {
        "edge_collection": HAS_IRRIGATION_DEMAND,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [IRRIGATION_DEMANDS],
    },
    {
        "edge_collection": DEMAND_FOR_RUN,
        "from_vertex_collections": [PLANTING_RUNS],
        "to_vertex_collections": [IRRIGATION_DEMANDS],
    },
    # REQ-018 Environment control / actuators
    {
        "edge_collection": HAS_ACTUATOR,
        "from_vertex_collections": [LOCATIONS],
        "to_vertex_collections": [ACTUATORS],
    },
    {
        "edge_collection": ACTUATOR_CONTROLS_LOCATION,
        "from_vertex_collections": [ACTUATORS],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": ACTUATOR_HAS_SCHEDULE,
        "from_vertex_collections": [ACTUATORS],
        "to_vertex_collections": [CONTROL_SCHEDULES],
    },
    {
        "edge_collection": ACTUATOR_HAS_RULE,
        "from_vertex_collections": [ACTUATORS],
        "to_vertex_collections": [CONTROL_RULES],
    },
    {
        "edge_collection": ACTUATOR_HAS_OVERRIDE,
        "from_vertex_collections": [ACTUATORS],
        "to_vertex_collections": [MANUAL_OVERRIDES],
    },
    {
        "edge_collection": ACTUATOR_EVENT,
        "from_vertex_collections": [ACTUATORS],
        "to_vertex_collections": [CONTROL_EVENTS],
    },
    {
        "edge_collection": PHASE_PROFILE,
        "from_vertex_collections": [GROWTH_PHASES],
        "to_vertex_collections": [PHASE_CONTROL_PROFILES],
    },
    {
        "edge_collection": LOCATION_PROFILE,
        "from_vertex_collections": [LOCATIONS],
        "to_vertex_collections": [PHASE_CONTROL_PROFILES],
    },
    {
        "edge_collection": RULE_MONITORS,
        "from_vertex_collections": [CONTROL_RULES],
        "to_vertex_collections": [SENSORS],
    },
    # REQ-053 garden plan (§20.14, M1 #2323)
    {
        "edge_collection": HAS_GARDEN_OBJECT,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [GARDEN_OBJECTS],
    },
    {
        "edge_collection": RUN_PLANNED_AT,
        "from_vertex_collections": [PLANTING_RUNS],
        "to_vertex_collections": [SLOTS],
    },
    {
        "edge_collection": CARE_EVENT_AT,
        "from_vertex_collections": [CARE_EVENTS],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": TASK_LOGGED_AS,
        "from_vertex_collections": [TASKS],
        "to_vertex_collections": [CARE_EVENTS],
    },
    {
        "edge_collection": HAS_IRRIGATION_ZONE,
        "from_vertex_collections": [SITES],
        "to_vertex_collections": [IRRIGATION_ZONES],
    },
    {
        "edge_collection": ZONE_COVERS,
        "from_vertex_collections": [IRRIGATION_ZONES],
        "to_vertex_collections": [LOCATIONS],
    },
    {
        "edge_collection": ZONE_SUPPLIED_BY,
        "from_vertex_collections": [IRRIGATION_ZONES],
        "to_vertex_collections": [GARDEN_OBJECTS],
    },
    {
        "edge_collection": ZONE_ACTUATED_BY,
        "from_vertex_collections": [IRRIGATION_ZONES],
        "to_vertex_collections": [ACTUATORS],
    },
]


# REQ-053 §20.14 garden-plan indexes (M1 = v0093, #2323). No ``tenant_key`` index on
# ``locations``/``slots``/``garden_objects`` (E-01): their tenant is their site's.
#: The bed list of a site filtered by status (GP-FR-052); ``site_key`` leads so a
#: site-only read uses the prefix.
LOCATION_BED_STATUS_INDEX_FIELDS = ["site_key", "bed_status"]
#: A site's garden objects by type (§20.4).
GARDEN_OBJECT_TYPE_INDEX_FIELDS = ["site_key", "object_type"]
#: The beds placed from a bed template; a template delete unsets them (``_unset_template_key``, #2562). Sparse: most
#: locations were not placed from a template, and a system-template delete would otherwise scan every tenant's.
LOCATION_TEMPLATE_INDEX_FIELDS = ["template_key"]
#: ``garden_plan_audit (site_key, revision)`` — the per-site change log, bootstrap-created (WP 1.8).
GARDEN_PLAN_AUDIT_SITE_INDEX_FIELDS = ["site_key", "revision"]
#: A location's slots by role (position / row / zone, §20.5).
SLOT_ROLE_INDEX_FIELDS = ["location_key", "slot_role"]
#: The care history of one bed, newest first (§20.10, GP-FR-107).
CARE_EVENT_LOCATION_HISTORY_INDEX_FIELDS = ["tenant_key", "location_key", "performed_at"]
#: The tenant-wide care history (§20.10).
CARE_EVENT_TENANT_HISTORY_INDEX_FIELDS = ["tenant_key", "performed_at"]
#: The protocol row a task completion wrote (``task_logged_as`` inverse lookup).
CARE_EVENT_TASK_INDEX_FIELDS = ["task_key"]
#: One protocol row per source event (a watering, a feeding, a treatment …), unique and
#: sparse so rows without a ``source_ref`` do not collide. ``tenant_key`` leads the pair
#: §20.10 names: a unique index on a tenant-bearing collection is scoped to the tenant
#: (#2029, ``test_tenant_unique_indexes_are_scoped``), and a source event belongs to
#: exactly one tenant, so the constraint is not weakened.
CARE_EVENT_SOURCE_REF_INDEX_FIELDS = ["tenant_key", "source_ref.collection", "source_ref.key"]
#: One object per buffered write (REQ-053 WP 9.3; v0106): the ``client_event_id`` a client sends with a care event,
#: a task completion or an upload is unique per tenant. Sparse, so the rows without an id (every write before
#: wave 9, every server-made one) do not collide; ``tenant_key`` leads (``test_tenant_unique_indexes_are_scoped``).
CARE_EVENT_CLIENT_EVENT_INDEX_FIELDS = ["tenant_key", "client_event_id"]
#: The events of one replayable zone round ("rain - skipped", REQ-053 WP 9.13) share the raw ``client_round_id``.
#: Not unique (n events per round), sparse (every other event carries none) - so it can never refuse a write and
#: needs no migration: the bootstrap creates it on every boot.
CARE_EVENT_CLIENT_ROUND_INDEX_FIELDS = ["tenant_key", "client_round_id"]
TASK_COMPLETION_CLIENT_EVENT_INDEX_FIELDS = ["tenant_key", "completion_client_event_id"]
ATTACHMENT_CLIENT_EVENT_INDEX_FIELDS = ["tenant_key", "client_event_id"]
#: The confirmed watering of a run (#3493), for ``watering_events`` and ``watering_logs``. The field came with the
#: index, so no stored row can block it and no migration is needed: the bootstrap creates it on the next start.
RUN_WATERING_CLIENT_EVENT_INDEX_FIELDS = ["tenant_key", "client_event_id"]
#: One tombstone per deleted object of a buffered write, per tenant; the TTL index ages it out.
CLIENT_EVENT_TOMBSTONE_INDEX_FIELDS = ["tenant_key", "client_event_id"]
CLIENT_EVENT_TOMBSTONE_TTL_FIELDS = ["deleted_at"]
#: ``CLIENT_EVENT_TOMBSTONE_DAYS`` (domain/models/client_event.py) in seconds; equal by unit test.
CLIENT_EVENT_TOMBSTONE_TTL_SECONDS = (365 + 30) * 86400
#: A care confirmation of a buffered task completion exists once (WP 9.3): the replay of a completion runs the
#: confirmation again only when the first attempt did not get to it. ``plant_key`` scopes it (the parent chain).
#: The id leads so a 1210 names it (``extract_unique_field`` reports the first field that is no scope).
CARE_CONFIRMATION_COMPLETION_INDEX_FIELDS = ["completion_client_event_id", "plant_key"]
#: A site's irrigation zones (GP-API-050, §20.11; v0099). ``tenant_key`` leads: the zone carries it (E-01).
IRRIGATION_ZONE_SITE_INDEX_FIELDS = ["tenant_key", "site_key"]
#: A bed is in at most one irrigation zone (§14.1, WP 7.1; v0099): ``zone_covers`` is unique on its target.
#: An edge collection carries no ``tenant_key``; the location it points at has exactly one site, so the
#: constraint holds per tenant as well.
ZONE_COVERS_TARGET_INDEX_FIELDS = ["_to"]
#: A tenant's bed templates by name (GP-FR-044, §20.12; v0101). ``tenant_key`` leads: the template carries it
#: (E-01); a system template has none and is read through the same index with ``tenant_key == null``.
BED_TEMPLATE_TENANT_INDEX_FIELDS = ["tenant_key", "name"]


#: Fields of the canonical species dedup index (REQ-048 Stufe 1 / SEC-003).
#:
#: Compound since #1162: the key is ``(tenant_key, scientific_name_normalized)``.
#: A tenant may hold its own row for a taxon another tenant also holds; the system
#: context (``tenant_key == ""``) still yields exactly one row per taxon in the
#: shared catalogue, which is what the global constraint was really protecting.
#:
#: ``tenant_key`` leads deliberately: an index is usable for a prefix of its
#: fields, and every scoped read filters on the tenant first.
SCIENTIFIC_NAME_NORMALIZED_INDEX_FIELDS = ["tenant_key", "scientific_name_normalized"]

#: The pre-#1162 global index. Named so the bootstrap and ``v0041`` can recognise
#: and retire it — leaving it in place would keep the *old, stricter* constraint
#: active and make the compound index cosmetic.
LEGACY_GLOBAL_NAME_INDEX_FIELDS = ["scientific_name_normalized"]


def ensure_species_normalized_index(species_col: StandardCollection) -> None:
    """Ensure the canonical dedup index on ``scientific_name_normalized``.

    Target state (REQ-048 Stufe 1 / SEC-003, Issue #624): a **unique** persistent
    index so the database itself enforces normalized-name uniqueness across every
    species-create path (service, import and seed).

    ``ensure_collections`` runs at startup *before* the migration runner
    (``run_pending_migrations``), so on an existing volume that still carries
    un-reconciled normalization duplicates a unique-index creation would fail.
    This helper therefore degrades gracefully: it creates the unique index when
    that is safe (a fresh/empty volume, or one already reconciled by v0010/v0025)
    and otherwise falls back to the non-unique bootstrap index — the v0025
    migration then de-duplicates every volume and promotes the index to unique.
    Once promoted, a re-run finds the unique index already present and is a no-op.
    """
    idx: dict[str, Any]
    for idx in species_col.indexes():
        if (
            isinstance(idx, dict)
            and idx.get("type") == "persistent"
            and idx.get("fields") == SCIENTIFIC_NAME_NORMALIZED_INDEX_FIELDS
            and idx.get("unique")
        ):
            return  # already the compound unique index — nothing to do
    try:
        species_col.add_persistent_index(fields=SCIENTIFIC_NAME_NORMALIZED_INDEX_FIELDS, unique=True)
    except IndexCreateError:
        # Duplicates still present (a pre-v0025 volume) — keep the non-unique
        # bootstrap index so startup never fails; v0025 reconciles and promotes.
        species_col.add_persistent_index(fields=SCIENTIFIC_NAME_NORMALIZED_INDEX_FIELDS, unique=False)


#: Field of the per-user singleton index (``user_preferences``/``onboarding_states``).
USER_SINGLETON_INDEX_FIELDS = ["user_key"]


def ensure_user_singleton_index(singleton_col: StandardCollection) -> None:
    """Ensure the per-user singleton index on ``user_key`` (REQ-020/REQ-021).

    Target state: a **unique, sparse** persistent index, so the storage layer
    rejects the auto-create race that used to mint two preferences/onboarding
    documents for one user. ``sparse`` mirrors v0030's ``batch_id`` index: legacy
    documents that carry no ``user_key`` at all stay out of the index, so they
    cannot block the constraint that protects every real user (v0031 deliberately
    spares them rather than deleting across users).

    ``ensure_collections`` runs at startup *before* the migration runner
    (``run_pending_migrations``), so on an existing volume that still carries
    duplicate singletons a unique-index creation would fail and take startup down
    *before* v0031 could repair it. This helper therefore degrades gracefully, in
    the same shape as :func:`ensure_species_normalized_index`: it creates the
    unique+sparse index when that is safe and otherwise falls back to a
    non-unique bootstrap index, leaving v0031 to dedup and promote. Once
    promoted, a re-run finds the target index present and is a no-op.
    """
    idx: dict[str, Any]
    for idx in singleton_col.indexes():
        if (
            isinstance(idx, dict)
            and idx.get("type") == "persistent"
            and idx.get("fields") == USER_SINGLETON_INDEX_FIELDS
            and idx.get("unique")
            and idx.get("sparse")
        ):
            return  # already unique+sparse — nothing to do
    try:
        singleton_col.add_persistent_index(fields=USER_SINGLETON_INDEX_FIELDS, unique=True, sparse=True)
    except IndexCreateError:
        # Duplicate singletons still present (a pre-v0031 volume) — keep a
        # non-unique index so startup never fails; v0031 dedups and promotes.
        singleton_col.add_persistent_index(fields=USER_SINGLETON_INDEX_FIELDS, unique=False)


#: Stored discriminator that carries the care-reminder dedup identity of a task
#: while — and only while — that task is OPEN. Maintained by ArangoDB itself (see
#: :data:`CARE_TASK_DEDUP_COMPUTED_VALUE`), never by application code, and not a
#: field of :class:`~app.domain.models.task.Task`: Pydantic's ``extra="ignore"``
#: drops it on the way back in, so no model, schema or API surface carries it.
CARE_TASK_DEDUP_FIELD = "care_dedup_key"

#: Fields of the sparse unique index over :data:`CARE_TASK_DEDUP_FIELD`.
CARE_TASK_DEDUP_INDEX_FIELDS = [CARE_TASK_DEDUP_FIELD]

#: Name of that index. Named explicitly so introspection (bootstrap, migration
#: v0045, the integration test) matches on an identity rather than on a
#: server-assigned id.
CARE_TASK_DEDUP_INDEX_NAME = "care_dedup_open_unique"

#: Task statuses under which a care reminder still blocks re-creation. Kept equal
#: to ``ArangoTaskRepository._CARE_OPEN_STATUSES`` by
#: ``tests/unit/data_access/test_care_task_dedup_index.py`` — the index and the
#: lookup predicate must agree on what "open" means or one of them is inert.
CARE_TASK_OPEN_STATUSES = [TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]

#: The ``"<plant label> — <reminder type>"`` separator ``build_care_reminder_task``
#: writes into a care task's name. Read only by v0045 and, for a row without a
#: ``reminder_type``, by :func:`care_task_type_aql`.
CARE_TASK_NAME_SEPARATOR = "— "


def care_task_type_aql(doc: str) -> str:
    """AQL for the reminder type of the care task *doc*: the field, else the name's tail (#3398).

    The one statement of "which reminder is this" in the database, shared by the
    dedup index below and by every lookup of :class:`ArangoTaskRepository`: if the
    two disagreed, a producer's lookup would miss a task its insert collides with.

    **The name decides only while the row has no field.** Three kinds of row still
    lack it: a volume older than v0045 (that migration builds this index before
    v0117 fills the field, and its re-run must find nothing left to stamp), a row
    a replica of the previous version writes while a deployment rolls, and a care
    task whose name spells no known type. A row with the field may be renamed freely.

    Args:
        doc: the AQL variable, a constant of the calling code (never input).
    """
    return (
        f"({doc}.reminder_type != null ? {doc}.reminder_type : LAST(SPLIT({doc}.name, '{CARE_TASK_NAME_SEPARATOR}')))"
    )


#: The AQL that derives :data:`CARE_TASK_DEDUP_FIELD` from the task document.
#:
#: Mirrors ``ITaskRepository.find_open_care_task``'s predicate exactly:
#: ``(tenant_key, entity_key, reminder type)`` for a ``care_reminder``-category
#: task that is ``pending``/``in_progress``. The type comes from
#: :func:`care_task_type_aql`, which the lookup uses as well.
#:
#: Anything else evaluates to ``null``, which with ``keepNull: false`` *removes*
#: the attribute, which a **sparse** index skips. That is how "unique among the
#: OPEN ones" is expressed without making completed tasks unique too — a
#: constraint that would break normal use, since a plant is watered many times
#: and each watering leaves another completed task with the same name.
CARE_TASK_DEDUP_EXPRESSION = (
    f"RETURN (@doc.category == '{TaskCategory.CARE_REMINDER.value}' "
    f"AND @doc.status IN {CARE_TASK_OPEN_STATUSES!r} "
    "AND @doc.entity_key != null AND @doc.entity_key != '' "
    "AND @doc.name != null) "
    f"? CONCAT_SEPARATOR('/', @doc.tenant_key, @doc.entity_key, {care_task_type_aql('@doc')}) "
    ": null"
)

#: ArangoDB *computed value* definition for :data:`CARE_TASK_DEDUP_FIELD`.
#:
#: ``computeOn`` covers ``insert``/``update``/``replace``, so the discriminator is
#: re-derived by the **database** on every write — a full-model ``update``, a
#: partial ``update_fields``, a raw AQL ``UPDATE``, a seed, a migration. No
#: application path can forget to set or to clear it, which is the whole reason
#: the field is a computed value rather than a model field maintained at each
#: call site (the "guard opt-in at the call site" drift class).
#:
#: ``overwrite: true`` makes a client-supplied value irrelevant, so the key can
#: never be forged from a request body. ``keepNull: false`` unsets the attribute
#: when a task leaves the open statuses, releasing the slot for the next
#: occurrence.
CARE_TASK_DEDUP_COMPUTED_VALUE = {
    "name": CARE_TASK_DEDUP_FIELD,
    "expression": CARE_TASK_DEDUP_EXPRESSION,
    "overwrite": True,
    "computeOn": ["insert", "update", "replace"],
    "keepNull": False,
    "failOnWarning": False,
}


def has_care_task_dedup_computed_value(tasks_col: StandardCollection) -> bool:
    """Return whether ``tasks`` already carries the *current* dedup computed value.

    Compares the parts that decide behaviour rather than the whole dict, because
    ArangoDB echoes the definition back with its own defaults filled in. A stale
    definition — an older expression, or one that stopped unsetting the attribute
    — reads as absent, so :func:`configure_care_task_dedup_computed_value`
    replaces it instead of leaving a constraint that indexes the wrong thing.
    """
    configured = tasks_col.properties().get("computedValues") or []
    return any(
        isinstance(cv, dict)
        and cv.get("name") == CARE_TASK_DEDUP_FIELD
        and cv.get("expression") == CARE_TASK_DEDUP_EXPRESSION
        and bool(cv.get("overwrite"))
        and not cv.get("keepNull", True)
        and sorted(cv.get("computeOn") or []) == sorted(CARE_TASK_DEDUP_COMPUTED_VALUE["computeOn"])
        for cv in configured
    )


def configure_care_task_dedup_computed_value(tasks_col: StandardCollection) -> None:
    """Install the dedup computed value on ``tasks``, keeping any unrelated ones.

    ``configure`` **replaces** the whole ``computedValues`` list, so this merges:
    every definition with a different ``name`` is carried over unchanged and only
    :data:`CARE_TASK_DEDUP_FIELD` is (re-)written. There is no other computed
    value on ``tasks`` today; the merge is here so that adding one later does not
    silently lose it on the next startup.
    """
    others = [
        cv
        for cv in (tasks_col.properties().get("computedValues") or [])
        if not (isinstance(cv, dict) and cv.get("name") == CARE_TASK_DEDUP_FIELD)
    ]
    tasks_col.configure(computed_values=[*others, CARE_TASK_DEDUP_COMPUTED_VALUE])


def ensure_care_task_dedup_index(tasks_col: StandardCollection) -> None:
    """Ensure "at most one OPEN care task per plant and reminder type" in storage (#1301).

    ``CareReminderService.ensure_next_watering_task`` promised exactly one pending
    watering task per plant and enforced it with a read-then-create. That holds
    sequentially and not concurrently: the 06:00 beat overlapping with a manual
    ``POST /t/{slug}/tasks/generate-care-reminders`` (or two E2E workers hitting
    it at once) both read "none open" and both insert. The loser of that race has
    to be rejected by the *storage layer*, because the two racers are different
    processes and no in-process lock spans them.

    Two parts, both idempotent:

    1. the :data:`CARE_TASK_DEDUP_COMPUTED_VALUE` on the collection, so ArangoDB
       derives the dedup discriminator on every write; and
    2. a **unique, sparse** persistent index over it.

    ``ensure_collections`` runs at startup *before* the migration runner, so on a
    volume that still carries duplicate open care tasks the unique-index creation
    would fail and take startup down before v0045 could repair it. This therefore
    degrades gracefully in the same shape as :func:`ensure_user_singleton_index`:
    it creates the unique+sparse index when that is safe and otherwise leaves the
    collection without it, letting v0045 reconcile and create it. Once created, a
    re-run finds it present and is a no-op.
    """
    if not has_care_task_dedup_computed_value(tasks_col):
        configure_care_task_dedup_computed_value(tasks_col)

    idx: dict[str, Any]
    for idx in tasks_col.indexes():
        if (
            isinstance(idx, dict)
            and idx.get("type") == "persistent"
            and idx.get("fields") == CARE_TASK_DEDUP_INDEX_FIELDS
            and idx.get("unique")
            and idx.get("sparse")
        ):
            return  # already unique+sparse — nothing to do
    # Duplicate open care tasks still present (a pre-v0045 volume) — leave the
    # collection unconstrained so startup never fails; v0045 reconciles the
    # duplicates, backfills the discriminator and creates the index.
    with contextlib.suppress(IndexCreateError):
        tasks_col.add_persistent_index(
            fields=CARE_TASK_DEDUP_INDEX_FIELDS,
            unique=True,
            sparse=True,
            name=CARE_TASK_DEDUP_INDEX_NAME,
        )


#: Fields of the fertilizer identity index (#2000).
#:
#: Compound, the same decision ``species`` took in #1162: ``(tenant_key,
#: product_name, brand)``. The pre-#2000 index was collection-wide on
#: ``(product_name, brand)``, so a tenant's private product and a global seed product
#: of the same name could not coexist: the seed loader found the tenant's row,
#: rewrote it as global and overwrote it — and a loader that only matches global rows
#: would have been refused by the index instead, denying the seed product to every
#: tenant. It also made a second tenant's create of a privately held name a ``409``,
#: which told that tenant the other one owns such a product. The shared catalogue
#: (``tenant_key == ""``) still holds exactly one row per pair.
FERTILIZER_IDENTITY_INDEX_FIELDS = ["tenant_key", "product_name", "brand"]

#: The pre-#2000 collection-wide index; ``v0069`` recognises and drops it. Left in
#: place it would keep the old, stricter constraint in force and make the compound
#: index cosmetic.
LEGACY_GLOBAL_FERTILIZER_INDEX_FIELDS = ["product_name", "brand"]

#: Fields of the tank name index (#2029): a tank name is unique **per tenant**.
#:
#: ``tanks`` is tenant-owned (every row carries its owner's ``tenant_key``; there is
#: no shared catalogue). The index used to be collection-wide on ``name``, so tenant
#: B was refused a tank name tenant A already used, and the ``409`` told B that some
#: other tenant holds a tank of that name. ``v0075`` creates this index on a legacy
#: volume and retires the old one.
TANK_NAME_INDEX_FIELDS = ["tenant_key", "name"]

#: The pre-#2029 collection-wide index; ``v0075`` recognises and drops it, whether
#: the server reports it as ``persistent`` or (pre-June volumes) ``hash``.
LEGACY_TANK_NAME_INDEX_FIELDS = ["name"]

#: Fields of the activity name index (#2027): a name is unique **per tenant**, the
#: global seed rows (``tenant_key`` empty) forming one scope of their own.
#:
#: ``activities`` is a hybrid catalogue (global seed rows plus, by the model, rows of
#: a tenant). The index used to be collection-wide on ``name``, so a global seed row
#: and a tenant's activity of the same name could not coexist, and the seed loader
#: resolved the clash by rewriting the tenant's row as the global one. ``v0076``
#: creates this index on a legacy volume and retires the old one.
ACTIVITY_NAME_INDEX_FIELDS = ["tenant_key", "name"]

#: The pre-#2027 collection-wide index; ``v0076`` recognises and drops it, whether
#: the server reports it as ``persistent`` or (pre-June volumes) ``hash``.
LEGACY_ACTIVITY_NAME_INDEX_FIELDS = ["name"]

#: Fields of the workflow template name index (#2027): a name is unique **per
#: tenant**, the global templates (``tenant_key`` empty) forming one scope of their own.
#:
#: Tenants create their own templates (``POST /t/{slug}/tasks/workflows``). The index used
#: to be collection-wide on ``name``: a tenant was refused a name another tenant (or
#: the seed) holds, and the seed loader rewrote a tenant's template named like a seed
#: as the global one. ``v0077`` creates this index on a legacy volume and retires the
#: old one.
WORKFLOW_TEMPLATE_NAME_INDEX_FIELDS = ["tenant_key", "name"]

#: The pre-#2027 collection-wide index; ``v0077`` recognises and drops it, whether
#: the server reports it as ``persistent`` or (pre-June volumes) ``hash``.
LEGACY_WORKFLOW_TEMPLATE_NAME_INDEX_FIELDS = ["name"]

#: Fields of the plant instance id index (#2065): an ``instance_id`` is unique **per
#: tenant**. Onboarding derives it from the global species (``onb-<species_key>-<n>``),
#: so with the collection-wide index the second tenant to onboard a species had its
#: plants refused, and a caller-chosen id another tenant used answered ``409`` — the
#: existence of another tenant's plant. ``v0079`` retires the legacy index.
PLANT_INSTANCE_ID_INDEX_FIELDS = ["tenant_key", "instance_id"]

#: The occupancy reads select a slot's plants by ``slot_key`` (#2774).
PLANT_INSTANCE_SLOT_INDEX_FIELDS = ["slot_key"]

#: The plant ownership fields the site delete and the bed readers select by (#2562): the delete's active-plant
#: refusal reads ``site_key OR location_key IN … OR slot_key IN …`` — one indexed branch each, else the whole
#: ``OR`` falls back to a full scan inside the delete transaction — and the bed readers select by ``location_key``.
#: Sparse: a plant written before v0100 carries no ``site_key``, an unplaced one no ``location_key``; every reader
#: compares against a bound key, never against ``null``.
PLANT_INSTANCE_SITE_INDEX_FIELDS = ["site_key"]
PLANT_INSTANCE_LOCATION_INDEX_FIELDS = ["location_key"]
#: The substrate delete counts the plants still naming it inside its transaction (D2, #2560); sparse — most plants
#: name no substrate.
PLANT_INSTANCE_SUBSTRATE_INDEX_FIELDS = ["substrate_key"]

#: The pre-#2065 collection-wide index; ``v0079`` drops it (``persistent`` or ``hash``).
LEGACY_PLANT_INSTANCE_ID_INDEX_FIELDS = ["instance_id"]

#: The keyset index of a tenant's ``_key``-ordered list (MT-035, #2131).
#: ``BaseArangoRepository.list_window`` reads ``FILTER doc.tenant_key == @t [AND
#: doc._key > @after] SORT doc._key LIMIT @n``. Without it the optimizer either
#: takes another ``tenant_key``-prefixed index and sorts every row of the tenant
#: (plant_instances: 50 000 index entries and ~170 ms for page 1, measured on
#: ArangoDB 3.12) or walks the primary index and filters out every other tenant's
#: rows on the way — cheap for one big tenant, a full scan for a small one among
#: many. With it, page 1 and a deep cursor page each read ``limit`` entries (~4 ms).
#: Non-unique and additive; ``ensure_collections`` builds it on the next start.
TENANT_KEY_ORDER_INDEX_FIELDS = ["tenant_key", "_key"]

#: The tenant's task queue (#1534, MT-021). ``GET /t/{slug}/tasks/queue``,
#: ``.../overdue`` and the status-filtered list read ``FILTER doc.tenant_key == @t
#: AND doc.status == @s``. With only the single-field ``status`` index the
#: optimizer took that and filtered the tenant afterwards, so every tenant's queue
#: read *all pending tasks of the installation*: measured on ArangoDB 3.12.12 at
#: 970 426 tasks / 3 406 tenants, a 277-task tenant scanned 533 680 index entries
#: and took ~1.4 s per query (two per queue call); with this index it reads 149
#: entries in ~2 ms (``spec/analysis/task-queue-index-measurement-2026-10.md``).
#: ``due_date`` as a third field changed no plan of the queries as written
#: (``DATE_TIMESTAMP`` sort, ``_key`` tie-breaker, orphan guard before the
#: ``SORT``), so it is left out. The single-field ``status`` index stays: a read
#: on status without a tenant (cross-tenant maintenance) cannot use this one, and
#: retiring it is not part of #1534. Non-unique and additive; v0092 builds it on
#: a volume that predates it.
TASK_TENANT_STATUS_INDEX_FIELDS = ["tenant_key", "status"]

#: The collections whose list route pages by keyset (``get_cursor_pagination``).
KEYSET_PAGED_COLLECTIONS = (PLANT_INSTANCES, WATERING_LOGS, WATERING_EVENTS, FEEDING_EVENTS)

#: The window of ``GET /tenants/{slug}/assignments`` (MT-035, #2131) reads
#: ``FILTER doc.tenant_key == @t SORT doc.created_at, doc._key LIMIT @o, @n``.
#: ``location_assignments`` had only its ``(membership_key, location_key)``
#: uniqueness index, so every page was a full collection scan (20 000 scanned
#: for one tenant's first page, measured on ArangoDB 3.12). Non-unique, additive.
LOCATION_ASSIGNMENT_TENANT_INDEX_FIELDS = ["tenant_key", "created_at"]

#: The window of ``GET /t/{slug}/tasks/workflows/{key}/executions`` (MT-035,
#: #2131) starts with ``FILTER we.workflow_template_key == @template_key``.
#: ``workflow_executions`` carried no index at all, so every page scanned every
#: execution of every template (20 000 scanned for one template's first page).
#: An execution has no ``tenant_key`` of its own (its entity owns it), so the
#: template key is the narrowest filter the query has. Non-unique, additive.
WORKFLOW_EXECUTION_TEMPLATE_INDEX_FIELDS = ["workflow_template_key"]

#: Fields of the slot id index (#2065): a ``slot_id`` is unique **per location**. A
#: slot carries no tenant of its own (``Slot.tenant_key`` stays empty, #1397); its
#: location is the parent that belongs to exactly one tenant, and the id itself names
#: a position in it (``TENT01_A1``). ``location_key`` is the scope, so it comes first,
#: like ``tenant_key`` in the other compound indexes.
SLOT_ID_INDEX_FIELDS = ["location_key", "slot_id"]

#: The pre-#2065 collection-wide index; ``v0079`` drops it (``persistent`` or ``hash``).
LEGACY_SLOT_ID_INDEX_FIELDS = ["slot_id"]

#: Fields of the harvest lot label index (#2065): a ``batch_id`` is unique **per
#: tenant**. **Sparse** as since #740: an unlabelled batch (``null``) stays outside the
#: constraint — a sparse compound index skips a row where any field is ``null``.
HARVEST_BATCH_ID_INDEX_FIELDS = ["tenant_key", "batch_id"]

#: The collection-wide label index (sparse since v0030, dense before); ``v0079``
#: drops the sparse one, v0030/v0073 dropped the dense one.
LEGACY_HARVEST_BATCH_ID_INDEX_FIELDS = ["batch_id"]

#: The calendar feed lookup index (#2171): the public iCal URL is resolved by the
#: SHA-256 digest of its token, globally (no tenant is known yet). **Sparse**, so a
#: feed written before v0090 hashed its plaintext token - no ``token_hash`` yet -
#: does not stop ``ensure_collections`` from creating the index on the boot that
#: runs that migration.
CALENDAR_FEED_TOKEN_HASH_INDEX_FIELDS = ["token_hash"]

#: The pre-#2171 index on the plaintext token; ``v0090`` drops it once the digests
#: are written. Dense and unique: left behind, it would refuse the second feed that
#: has no ``token`` attribute (two ``null`` values).
LEGACY_CALENDAR_FEED_TOKEN_INDEX_FIELDS = ["token"]

#: The identity a seed gives a harvest indicator (#1956, #2001):
#: ``(species, indicator_type, measurement_unit)`` — see
#: ``ArangoHarvestRepository.find_indicator``. **Sparse**, so a legacy species-less
#: row (written when the species was not yet resolvable) is outside the constraint;
#: the seed never writes one any more.
HARVEST_INDICATOR_IDENTITY_FIELDS = ["species_key", "indicator_type", "measurement_unit"]

#: The vertex pair of an IPM treatment edge — the identity
#: ``BaseArangoRepository.create_edge_if_absent`` gives it (#1956, #2001).
EDGE_PAIR_FIELDS = ["_from", "_to"]

#: The edge collections the seed writes create-if-absent by vertex pair. A unique
#: index on the pair makes the storage layer reject the loser of two replicas that
#: boot at the same time; the read-then-write check alone cannot.
UNIQUE_PAIR_EDGE_COLLECTIONS = (TARGETS_PEST, TARGETS_DISEASE, CONTRAINDICATED_WITH)


#: ArangoDB's ``ERROR_ARANGO_UNIQUE_CONSTRAINT_VIOLATED`` — what a unique index
#: creation over duplicate values fails with.
_UNIQUE_CONSTRAINT_VIOLATED = 1210


def has_unique_index(collection: StandardCollection, fields: list[str], *, sparse: bool = False) -> bool:
    """Whether ``collection`` carries a unique persistent index on exactly ``fields``."""
    return any(
        isinstance(idx, dict)
        and idx.get("type") == "persistent"
        and idx.get("fields") == fields
        and idx.get("unique")
        and bool(idx.get("sparse")) == sparse
        for idx in collection.indexes()
    )


def ensure_plant_identity_indexes(db: StandardDatabase) -> None:
    """The indexes of the plant profiles and their audit (REQ-055 §22); the start and v0125 share them."""
    for name, indexes in ((PLANT_IDENTITIES, PLANT_IDENTITY_INDEXES), (SOCIAL_AUDIT_EVENTS, SOCIAL_AUDIT_INDEXES)):
        for fields, unique, sparse in indexes:
            db.collection(name).add_persistent_index(fields=list(fields), unique=unique, sparse=sparse)


def ensure_social_connection_indexes(db: StandardDatabase) -> None:
    """The indexes of the linked accounts (REQ-055 §22.4, §22.5); the start and v0127 share them."""
    for name, indexes in (
        (SOCIAL_PROVIDER_APPS, SOCIAL_PROVIDER_APP_INDEXES),
        (SOCIAL_CONNECTIONS, SOCIAL_CONNECTION_INDEXES),
    ):
        for fields, unique, sparse in indexes:
            db.collection(name).add_persistent_index(fields=list(fields), unique=unique, sparse=sparse)


def ensure_unique_index_when_clean(collection: StandardCollection, fields: list[str], *, sparse: bool = False) -> bool:
    """Create a unique index on ``fields`` unless duplicates prevent it; ``True`` when present.

    ``ensure_collections`` runs at startup *before* the migration runner, so on a
    volume that still carries the duplicates a migration is about to remove, the
    creation fails — and must not take startup down. The collection is then left
    unconstrained (the shape of :func:`ensure_care_task_dedup_index`); the migration
    that removes the duplicates calls this again, and every later boot retries.

    Only the duplicate refusal is absorbed: ArangoDB answers it with ``1210`` (unique
    constraint violated; measured on 3.12). Any other ``IndexCreateError`` — a
    permission, a timeout, a server fault — is re-raised, like every other index
    creation in ``ensure_collections``: read as "duplicates" it would leave the
    collection unconstrained silently and send an operator after rows that do not exist.
    """
    if has_unique_index(collection, fields, sparse=sparse):
        return True
    try:
        collection.add_persistent_index(fields=fields, unique=True, sparse=sparse)
    except IndexCreateError as exc:
        if exc.error_code != _UNIQUE_CONSTRAINT_VIOLATED:
            raise
        return False
    return True


def ensure_seed_identity_indexes(db: StandardDatabase) -> None:
    """The unique identity indexes of the create-if-absent seed writes (#2001).

    ``harvest_indicators`` on :data:`HARVEST_INDICATOR_IDENTITY_FIELDS` (sparse) and
    the vertex pair of every :data:`UNIQUE_PAIR_EDGE_COLLECTIONS` edge. The seed
    registry runs on every replica without a lock; with these in place a second
    replica's insert of the same row is refused by the storage layer and read as
    "exists" (``create_edge_if_absent``, ``run_seed_harvest_indicators``).
    """
    ensure_unique_index_when_clean(db.collection(HARVEST_INDICATORS), HARVEST_INDICATOR_IDENTITY_FIELDS, sparse=True)
    for name in UNIQUE_PAIR_EDGE_COLLECTIONS:
        ensure_unique_index_when_clean(db.collection(name), EDGE_PAIR_FIELDS)


def ensure_catalogue_identity_indexes(db: StandardDatabase) -> list[str]:
    """One shared row per natural key (F-55); the catalogues left without the index because they hold duplicates.

    Sparse over a field only shared rows carry, because ArangoDB has no partial index. After the platform admin has
    resolved the duplicates, the next start creates the missing index.
    """
    return [
        name
        for name in NATURAL_KEYS
        if not ensure_unique_index_when_clean(db.collection(name), [IDENTITY_FIELD], sparse=True)
    ]


def has_ttl_index(collection: StandardCollection, fields: list[str]) -> bool:
    """Whether ``collection`` carries a TTL index on exactly ``fields``."""
    rows = cast("list[dict[str, Any]]", collection.indexes())  # a synchronous database answers a list
    return any("type" in idx and idx["type"] == "ttl" and "fields" in idx and idx["fields"] == fields for idx in rows)


def ensure_client_event_tombstone_indexes(db: StandardDatabase) -> None:
    """The unique ``(tenant_key, client_event_id)`` and the TTL index of ``client_event_tombstones`` (WP 9.3)."""
    tombstones = db.collection(CLIENT_EVENT_TOMBSTONES)
    ensure_unique_index_when_clean(tombstones, CLIENT_EVENT_TOMBSTONE_INDEX_FIELDS)
    if not has_ttl_index(tombstones, CLIENT_EVENT_TOMBSTONE_TTL_FIELDS):
        tombstones.add_index(
            {
                "type": "ttl",
                "fields": CLIENT_EVENT_TOMBSTONE_TTL_FIELDS,
                "expireAfter": CLIENT_EVENT_TOMBSTONE_TTL_SECONDS,
            }
        )


def ensure_collections(db: StandardDatabase) -> dict[str, bool]:
    """Create all collections and the graph if they don't exist.

    Returns, per collection, whether its client-event unique index is in place (REQ-053 WP 9.3): the caller sets
    the operator's gauge from it (the data layer does not depend on observability).
    """
    for name in DOCUMENT_COLLECTIONS:
        if not db.has_collection(name):
            db.create_collection(name)

    for name in EDGE_COLLECTIONS:
        if not db.has_collection(name):
            db.create_collection(name, edge=True)

    # Create indexes
    species_col = db.collection(SPECIES)
    species_col.add_persistent_index(fields=["scientific_name"], unique=True)
    # Canonical dedup key (REQ-048 Stufe 1 / SEC-003, Issue #624): a UNIQUE index
    # so the DB enforces normalized-name uniqueness across every create path. On a
    # not-yet-reconciled existing volume this degrades to the non-unique bootstrap
    # index (startup runs before migrations); v0025 then dedups and promotes it.
    ensure_species_normalized_index(species_col)

    families_col = db.collection(BOTANICAL_FAMILIES)
    families_col.add_persistent_index(fields=["name"], unique=True)

    slots_col = db.collection(SLOTS)
    # Per location since #2065; v0079 drops the legacy collection-wide index. Always
    # creatable on a legacy volume: the old, stricter index implies it holds.
    slots_col.add_persistent_index(fields=SLOT_ID_INDEX_FIELDS, unique=True)

    plants_col = db.collection(PLANT_INSTANCES)
    # A deletion asks who uses a row below a species (species_tree.NAMED_BY_FIELD, F-62).
    plants_col.add_persistent_index(fields=["current_phase_key"], unique=False)
    db.collection(PHASE_HISTORIES).add_persistent_index(fields=["phase_key"], unique=False)
    for previous in ("run_transition.previous_phase_key", "run_transition.plants[*].previous_phase_key"):
        db.collection(PHASE_HISTORIES).add_persistent_index(fields=[previous], unique=False, sparse=True)
    db.collection(PHASE_TRANSITION_RULES).add_persistent_index(fields=["to_phase_key"], unique=False)
    # The deletion of a species asks who names it and holds a lock meanwhile (species_use.SPECIES_FIELDS, #3505).
    plants_col.add_persistent_index(fields=["species_key"], unique=False)
    db.collection(PLANTING_RUN_ENTRIES).add_persistent_index(fields=["species_key"], unique=False)
    db.collection(CARE_EVENTS).add_persistent_index(fields=["rotation_entry.species_key"], unique=False, sparse=True)
    # Per tenant since #2065; v0079 drops the legacy collection-wide index.
    plants_col.add_persistent_index(fields=PLANT_INSTANCE_ID_INDEX_FIELDS, unique=True)
    # The plants standing in a slot are selected by their own ``slot_key`` (#2774); non-unique, so creating it on a
    # volume that predates it needs no migration. One of the fields #2562 lists.
    plants_col.add_persistent_index(fields=PLANT_INSTANCE_SLOT_INDEX_FIELDS, unique=False)
    # #2562: the rest of the plant's placement and its substrate; non-unique, so bootstrap-only (no migration).
    for plant_index_fields in (
        PLANT_INSTANCE_SITE_INDEX_FIELDS,
        PLANT_INSTANCE_LOCATION_INDEX_FIELDS,
        PLANT_INSTANCE_SUBSTRATE_INDEX_FIELDS,
    ):
        plants_col.add_persistent_index(fields=plant_index_fields, unique=False, sparse=True, in_background=True)

    # MT-035 (#2131): the keyset/offset window of each tenant's list reads `limit` entries.
    for keyset_collection in KEYSET_PAGED_COLLECTIONS:
        db.collection(keyset_collection).add_persistent_index(
            fields=TENANT_KEY_ORDER_INDEX_FIELDS, unique=False, in_background=True
        )

    mappings_col = db.collection(EXTERNAL_MAPPINGS)
    mappings_col.add_persistent_index(fields=["internal_collection", "internal_key", "source_key"], unique=True)

    sync_runs_col = db.collection(SYNC_RUNS)
    sync_runs_col.add_persistent_index(fields=["source_key"], unique=False)

    runs_col = db.collection(PLANTING_RUNS)
    runs_col.add_persistent_index(fields=["current_phase_key"], unique=False)
    runs_col.add_persistent_index(fields=["lifecycle_config_key"], unique=False)
    runs_col.add_persistent_index(fields=["name"], unique=False)
    # REQ-053 GP-FR-135: the rotation matrix reads the runs still planned at each bed of a page.
    runs_col.add_persistent_index(fields=["location_key", "status"], unique=False)

    # REQ-013 §2 Succession plans — list queries always filter by tenant.
    succession_plans_col = db.collection(SUCCESSION_PLANS)
    succession_plans_col.add_persistent_index(fields=["tenant_key"], unique=False)

    tanks_col = db.collection(TANKS)
    # Tenant-scoped since #2029; v0075 drops the legacy collection-wide index.
    # Always creatable on a legacy volume: the old, stricter index implies it holds.
    tanks_col.add_persistent_index(fields=TANK_NAME_INDEX_FIELDS, unique=True)

    tank_states_col = db.collection(TANK_STATES)
    tank_states_col.add_persistent_index(fields=["recorded_at"], unique=False)
    # The latest level of each tank (F-54), and whether it has one: ``tank_repository._latest_level``.
    for field in ("recorded_at", "fill_level_percent", "fill_level_liters"):
        tank_states_col.add_persistent_index(fields=["tank_key", field], unique=False)

    fertilizers_col = db.collection(FERTILIZERS)
    # Tenant-scoped identity since #2000; v0069 drops the legacy collection-wide index.
    # Always creatable on a legacy volume: the old, stricter index implies it holds.
    fertilizers_col.add_persistent_index(fields=FERTILIZER_IDENTITY_INDEX_FIELDS, unique=True)

    feeding_events_col = db.collection(FEEDING_EVENTS)
    feeding_events_col.add_persistent_index(fields=["plant_key"], unique=False)
    feeding_events_col.add_persistent_index(fields=["timestamp"], unique=False)

    plan_entries_col = db.collection(NUTRIENT_PLAN_PHASE_ENTRIES)
    plan_entries_col.add_persistent_index(fields=["plan_key"], unique=False)

    watering_events_col = db.collection(WATERING_EVENTS)
    watering_events_col.add_persistent_index(fields=["watered_at"], unique=False)

    # REQ-010 IPM indexes
    pests_col = db.collection(PESTS)
    pests_col.add_persistent_index(fields=["scientific_name"], unique=True)

    diseases_col = db.collection(DISEASES)
    diseases_col.add_persistent_index(fields=["scientific_name"], unique=True)

    treatments_col = db.collection(TREATMENTS)
    treatments_col.add_persistent_index(fields=["name"], unique=True)

    inspections_col = db.collection(INSPECTIONS)
    inspections_col.add_persistent_index(fields=["plant_key"], unique=False)

    treatment_apps_col = db.collection(TREATMENT_APPLICATIONS)
    treatment_apps_col.add_persistent_index(fields=["plant_key"], unique=False)
    treatment_apps_col.add_persistent_index(fields=["treatment_key"], unique=False)

    # #2001: seed identity of harvest indicators and IPM treatment edges.
    ensure_seed_identity_indexes(db)

    # REQ-007 Harvest indexes
    harvest_obs_col = db.collection(HARVEST_OBSERVATIONS)
    harvest_obs_col.add_persistent_index(fields=["indicator_key"], unique=False)
    harvest_obs_col.add_persistent_index(fields=["plant_key"], unique=False)

    harvest_batches_col = db.collection(HARVEST_BATCHES)
    harvest_batches_col.add_persistent_index(fields=["plant_key"], unique=False)
    # sparse: batch_id is an optional user-facing lot label; only real values must
    # be unique. Without sparse, a second unlabelled batch (null/absent) would
    # collide on the missing key (#740). Per tenant since #2065; v0079 drops the
    # collection-wide index (v0030 made it sparse, v0073 retired its hash twin).
    harvest_batches_col.add_persistent_index(fields=HARVEST_BATCH_ID_INDEX_FIELDS, unique=True, sparse=True)

    # REQ-008 Post-Harvest indexes
    post_harvest_batches_col = db.collection(POST_HARVEST_BATCHES)
    post_harvest_batches_col.add_persistent_index(fields=["tenant_key"], unique=False)
    post_harvest_batches_col.add_persistent_index(fields=["harvest_batch_key"], unique=False)
    drying_progress_col = db.collection(DRYING_PROGRESS)
    drying_progress_col.add_persistent_index(fields=["batch_key"], unique=False)
    storage_observations_col = db.collection(STORAGE_OBSERVATIONS)
    storage_observations_col.add_persistent_index(fields=["batch_key"], unique=False)
    mold_alerts_col = db.collection(MOLD_ALERTS)
    mold_alerts_col.add_persistent_index(fields=["batch_key"], unique=False)
    burping_events_col = db.collection(BURPING_EVENTS)
    burping_events_col.add_persistent_index(fields=["batch_key"], unique=False)

    # REQ-006 Task indexes
    tasks_col = db.collection(TASKS)
    tasks_col.add_persistent_index(fields=["plant_key"], unique=False)
    tasks_col.add_persistent_index(fields=["status"], unique=False)
    tasks_col.add_persistent_index(fields=["planting_run_key"], unique=False)
    # #1534: the tenant's queue reads its own pending tasks, not the installation's.
    tasks_col.add_persistent_index(fields=TASK_TENANT_STATUS_INDEX_FIELDS, unique=False, in_background=True)
    # "At most one OPEN care task per (tenant, plant, reminder type)" — the
    # storage-level half of the guarantee ``find_open_care_task`` used to make on
    # its own with a read-then-create (#1301).
    ensure_care_task_dedup_index(tasks_col)

    wf_templates_col = db.collection(WORKFLOW_TEMPLATES)
    wf_templates_col.add_persistent_index(fields=["lifecycle_key"], unique=False)
    wf_templates_col.add_persistent_index(fields=WORKFLOW_TEMPLATE_NAME_INDEX_FIELDS, unique=True)

    wf_phases_col = db.collection(WORKFLOW_PHASES)
    wf_phases_col.add_persistent_index(fields=["workflow_template_key"], unique=False)

    # REQ-023 Auth indexes
    users_col = db.collection(USERS)
    users_col.add_persistent_index(fields=["email"], unique=True)

    auth_providers_col = db.collection(AUTH_PROVIDERS)
    # A subject is unique per issuer, not per link type (#1869): two generic OIDC
    # configurations may each hold the same ``sub``. The unique key is therefore
    # (type, configuration, sub); v0064 drops the (type, sub) index of an existing
    # volume.
    auth_providers_col.add_persistent_index(fields=AUTH_PROVIDER_UNIQUE_FIELDS, unique=True)
    auth_providers_col.add_persistent_index(fields=["user_key"], unique=False)

    refresh_tokens_col = db.collection(REFRESH_TOKENS)
    refresh_tokens_col.add_persistent_index(fields=["token_hash"], unique=True)
    refresh_tokens_col.add_persistent_index(fields=["user_key"], unique=False)

    oidc_configs_col = db.collection(OIDC_PROVIDER_CONFIGS)
    oidc_configs_col.add_persistent_index(fields=["slug"], unique=True)

    api_keys_col = db.collection(API_KEYS)
    api_keys_col.add_persistent_index(fields=["key_hash"], unique=True)
    api_keys_col.add_persistent_index(fields=["user_key"], unique=False)

    # REQ-024 Tenant indexes
    tenants_col = db.collection(TENANTS)
    tenants_col.add_persistent_index(fields=["slug"], unique=True)
    # REQ-056 §13.2 (#2142) — how many tenants a plan has (listing, delete refusal).
    tenants_col.add_persistent_index(fields=TENANT_PLAN_INDEX_FIELDS, unique=False, in_background=True)

    memberships_col = db.collection(MEMBERSHIPS)
    memberships_col.add_persistent_index(fields=["user_key", "tenant_key"], unique=True)

    # REQ-056 §8.2 (#2138) — the daily limit and the one-running-export rule read a tenant's requests.
    db.collection(TENANT_EXPORT_REQUESTS).add_persistent_index(
        fields=["tenant_key", "requested_at"], unique=False, in_background=True
    )
    db.collection(TENANT_EXPORT_REQUESTS).add_persistent_index(
        fields=["status", "expires_at"], unique=False, in_background=True
    )
    db.collection(TENANT_IMPORT_REQUESTS).add_persistent_index(fields=["status"], unique=False, in_background=True)
    # REQ-049 INV-1: every write that removes or demotes a membership first counts
    # the tenant's remaining ``management`` holders. Without this index that is a
    # full collection scan on the hot path of member management.
    memberships_col.add_persistent_index(fields=["tenant_key", "admin_scopes[*]"], unique=False)

    invitations_col = db.collection(INVITATIONS)
    invitations_col.add_persistent_index(fields=["token_hash"], unique=True)
    invitations_col.add_persistent_index(fields=["tenant_key"], unique=False)

    location_assignments_col = db.collection(LOCATION_ASSIGNMENTS)
    location_assignments_col.add_persistent_index(fields=["membership_key", "location_key"], unique=True)
    location_assignments_col.add_persistent_index(
        fields=LOCATION_ASSIGNMENT_TENANT_INDEX_FIELDS, unique=False, in_background=True
    )
    db.collection(WORKFLOW_EXECUTIONS).add_persistent_index(
        fields=WORKFLOW_EXECUTION_TEMPLATE_INDEX_FIELDS, unique=False, in_background=True
    )

    # REQ-022 Care Reminder indexes
    care_confirmations_col = db.collection(CARE_CONFIRMATIONS)
    care_confirmations_col.add_persistent_index(fields=["reminder_type", "confirmed_at"], unique=False)

    has_care_profile_col = db.collection(HAS_CARE_PROFILE)
    has_care_profile_col.add_persistent_index(fields=["_from"], unique=True)

    # REQ-022 Overwintering indexes
    overwintering_profiles_col = db.collection(OVERWINTERING_PROFILES)
    overwintering_profiles_col.add_persistent_index(fields=["tenant_key"], unique=False)
    overwintering_profiles_col.add_persistent_index(fields=["plant_key"], unique=False)
    overwintering_profiles_col.add_persistent_index(fields=["planting_run_key"], unique=False)

    has_overwintering_profile_col = db.collection(HAS_OVERWINTERING_PROFILE)
    has_overwintering_profile_col.add_persistent_index(fields=["_from"], unique=True)

    # Shared reusable template link: one template per subject (unique _from),
    # while many subjects may point to the same template (N:1 reuse).
    uses_overwintering_template_col = db.collection(USES_OVERWINTERING_TEMPLATE)
    uses_overwintering_template_col.add_persistent_index(fields=["_from"], unique=True)
    uses_overwintering_template_col.add_persistent_index(fields=["_to"], unique=False)

    # REQ-003 §3a — one record per garden, species and phase name; the species index serves the species delete
    garden_phase_targets_col = db.collection(GARDEN_PHASE_TARGETS)
    garden_phase_targets_col.add_persistent_index(fields=["tenant_key", "species_key", "phase_name"], unique=True)
    garden_phase_targets_col.add_persistent_index(fields=["species_key"], unique=False)

    # REQ-047 Season state indexes — one state per site (unique site_key within a
    # tenant); the has_season_state edge is 1:1 on _from.
    season_states_col = db.collection(SEASON_STATES)
    season_states_col.add_persistent_index(fields=["tenant_key"], unique=False)
    season_states_col.add_persistent_index(fields=["tenant_key", "site_key"], unique=True)

    has_season_state_col = db.collection(HAS_SEASON_STATE)
    has_season_state_col.add_persistent_index(fields=["_from"], unique=True)

    # REQ-020/REQ-021 per-user singleton indexes — exactly one preferences
    # document and one onboarding state per user_key, so the storage layer
    # rejects the auto-create race that used to mint duplicate singletons under
    # concurrent cold reads (v0031 repairs legacy volumes).
    ensure_user_singleton_index(db.collection(USER_PREFERENCES))
    ensure_user_singleton_index(db.collection(ONBOARDING_STATES))

    # REQ-045 v2.0 — every read of the dashboards is one user's in one tenant
    db.collection(DASHBOARDS).add_index({"type": "persistent", "fields": ["tenant_key", "user_key"]})

    # REQ-020 Onboarding indexes
    starter_kits_col = db.collection(STARTER_KITS)
    starter_kits_col.add_persistent_index(fields=["kit_id"], unique=True)
    starter_kits_col.add_persistent_index(fields=["difficulty", "sort_order"], unique=False)

    # REQ-020 User Favorites indexes
    user_favorites_col = db.collection(USER_FAVORITES)
    user_favorites_col.add_persistent_index(fields=["_from", "_to"], unique=True)
    user_favorites_col.add_persistent_index(fields=["_from"], unique=False)

    # REQ-012 Import indexes
    import_jobs_col = db.collection(IMPORT_JOBS)
    import_jobs_col.add_persistent_index(fields=["entity_type"], unique=False)
    import_jobs_col.add_persistent_index(fields=["status"], unique=False)

    # REQ-014 Tank Fill indexes
    tank_fill_events_col = db.collection(TANK_FILL_EVENTS)
    tank_fill_events_col.add_persistent_index(fields=["tank_key", "filled_at"], unique=False)

    # REQ-005 Sensor indexes
    sensors_col = db.collection(SENSORS)
    sensors_col.add_persistent_index(fields=["tank_key"], unique=False)
    sensors_col.add_persistent_index(fields=["site_key"], unique=False)
    sensors_col.add_persistent_index(fields=["location_key"], unique=False)

    # Home Assistant publish selection indexes
    ha_publish_settings_col = db.collection(HA_PUBLISH_SETTINGS)
    ha_publish_settings_col.add_persistent_index(fields=["tenant_key", "entity_type", "entity_key"], unique=True)
    ha_publish_settings_col.add_persistent_index(fields=["tenant_key", "entity_type", "enabled"], unique=False)

    # Watering Log indexes
    watering_logs_col = db.collection(WATERING_LOGS)
    watering_logs_col.add_persistent_index(fields=["logged_at"], unique=False)
    watering_logs_col.add_persistent_index(fields=["plant_keys[*]"], unique=False)
    watering_logs_col.add_persistent_index(fields=["slot_keys[*]"], unique=False)

    # Activity indexes
    activities_col = db.collection(ACTIVITIES)
    activities_col.add_persistent_index(fields=ACTIVITY_NAME_INDEX_FIELDS, unique=True)

    # REQ-015 Calendar indexes
    calendar_feeds_col = db.collection(CALENDAR_FEEDS)
    calendar_feeds_col.add_persistent_index(fields=CALENDAR_FEED_TOKEN_HASH_INDEX_FIELDS, unique=True, sparse=True)

    # REQ-013 v2.0 Plant Diary indexes
    plant_diary_entries_col = db.collection(PLANT_DIARY_ENTRIES)
    plant_diary_entries_col.add_persistent_index(fields=["plant_key"], unique=False)
    plant_diary_entries_col.add_persistent_index(fields=["tenant_key"], unique=False)
    plant_diary_entries_col.add_persistent_index(fields=["entry_type"], unique=False)
    # REQ-050 §5 — backs both the MCP work queue (`list_pending_diary_analyses`,
    # §4.1) and the analysis-state filter of the tenant-wide diary overview
    # (§2.5.2). The field order is load-bearing: `tenant_key` first (every read is
    # tenant-scoped), then `analysis_state` (equality / IN), then
    # `analysis_requested_at` for the ascending "oldest first" sort. A query that
    # omits `tenant_key` cannot use this index at all.
    plant_diary_entries_col.add_persistent_index(
        fields=["tenant_key", "analysis_state", "analysis_requested_at"], unique=False
    )

    # REQ-030 Notification indexes
    notifications_col = db.collection(NOTIFICATIONS)
    notifications_col.add_persistent_index(fields=["user_key", "tenant_key"], unique=False)
    notifications_col.add_persistent_index(fields=["notification_type"], unique=False)
    notifications_col.add_persistent_index(fields=["created_at"], unique=False)
    # Issue #409 (F2) — backs the frost-forecast dedup / per-recipient top-up reads
    # (``exists_by_group_key`` / ``find_notified_user_keys``), tenant-scoped by the
    # (group_key, tenant_key) filter. Non-unique: many users share one group_key.
    notifications_col.add_persistent_index(fields=["group_key", "tenant_key"], unique=False)

    notification_prefs_col = db.collection(NOTIFICATION_PREFERENCES)
    notification_prefs_col.add_persistent_index(fields=["user_key"], unique=True)

    # Phase Sequence indexes
    phase_defs_col = db.collection(PHASE_DEFINITIONS)
    phase_defs_col.add_persistent_index(fields=["name"], unique=True)

    phase_seq_entries_col = db.collection(PHASE_SEQUENCE_ENTRIES)
    phase_seq_entries_col.add_persistent_index(fields=["phase_sequence_key", "sequence_order"], unique=True)

    ensure_catalogue_identity_indexes(db)

    # REQ-025 Privacy indexes
    data_export_requests_col = db.collection(DATA_EXPORT_REQUESTS)
    data_export_requests_col.add_persistent_index(fields=["user_key"], unique=False)
    data_export_requests_col.add_persistent_index(fields=["status"], unique=False)
    data_export_requests_col.add_persistent_index(fields=["expires_at"], unique=False)

    consent_records_col = db.collection(CONSENT_RECORDS)
    consent_records_col.add_persistent_index(fields=["user_key", "purpose"], unique=True)
    consent_records_col.add_persistent_index(fields=["user_key"], unique=False)

    processing_restrictions_col = db.collection(PROCESSING_RESTRICTIONS)
    processing_restrictions_col.add_persistent_index(fields=["user_key"], unique=False)
    processing_restrictions_col.add_persistent_index(fields=["user_key", "scope"], unique=True)

    erasure_requests_col = db.collection(ERASURE_REQUESTS)
    erasure_requests_col.add_persistent_index(fields=["user_key"], unique=False)
    erasure_requests_col.add_persistent_index(fields=["status"], unique=False)
    erasure_requests_col.add_persistent_index(fields=["hard_delete_scheduled_at"], unique=False)

    # #1769 — the retry run selects open tenant-erasure records by status.
    db.collection(TENANT_ERASURE_RECORDS).add_persistent_index(fields=["status"], unique=False)

    email_change_requests_col = db.collection(EMAIL_CHANGE_REQUESTS)
    email_change_requests_col.add_persistent_index(fields=["user_key"], unique=False)
    email_change_requests_col.add_persistent_index(fields=["verification_token_hash"], unique=True)
    # #1848: the public revert route looks a request up by this hash; sparse, since
    # only confirmed changes within their window carry one.
    email_change_requests_col.add_persistent_index(fields=["revert_token_hash"], unique=True, sparse=True)
    # #1848: registration and e-mail changes look up whether an address is held
    # for the revert of a confirmed change.
    email_change_requests_col.add_persistent_index(fields=["previous_email"], unique=False, sparse=True)

    # REQ-029 plant identification indexes
    identification_requests_col = db.collection(IDENTIFICATION_REQUESTS)
    identification_requests_col.add_persistent_index(fields=["tenant_key", "user_key"], unique=False)
    identification_requests_col.add_persistent_index(fields=["created_at"], unique=False)

    # REQ-029-A DINOv2 diagnosis + reference-image acquisition indexes
    diagnosis_requests_col = db.collection(DIAGNOSIS_REQUESTS)
    diagnosis_requests_col.add_persistent_index(fields=["tenant_key", "user_key"], unique=False)
    diagnosis_requests_col.add_persistent_index(fields=["plant_instance_key"], unique=False)
    diagnosis_requests_col.add_persistent_index(fields=["created_at"], unique=False)

    reference_image_jobs_col = db.collection(REFERENCE_IMAGE_JOBS)
    reference_image_jobs_col.add_persistent_index(fields=["species_key"], unique=True)
    reference_image_jobs_col.add_persistent_index(fields=["status"], unique=False)

    # REQ-044 Pest detection indexes (§5.1)
    pest_detections_col = db.collection(PEST_DETECTIONS)
    pest_detections_col.add_persistent_index(fields=["tenant_key"], unique=False)
    pest_detections_col.add_persistent_index(fields=["plant_instance_key"], unique=False)
    pest_detections_col.add_persistent_index(fields=["created_at"], unique=False)
    pest_detections_col.add_persistent_index(fields=["is_confident"], unique=False)

    beneficials_col = db.collection(BENEFICIALS)
    beneficials_col.add_persistent_index(fields=["slug"], unique=True)
    beneficials_col.add_persistent_index(fields=["scientific_name"], unique=True)

    # REQ-038 CV disease diagnosis index — the history query filters by
    # (tenant_key, user_key) and sorts by created_at.
    plant_diagnosis_requests_col = db.collection(PLANT_DIAGNOSIS_REQUESTS)
    plant_diagnosis_requests_col.add_persistent_index(fields=["tenant_key", "user_key", "created_at"], unique=False)

    # REQ-010 user-contributed pest reference image indexes — the gallery query
    # always filters by (tenant_key, pest_key); DSGVO lookup filters by tenant.
    pest_image_contributions_col = db.collection(PEST_IMAGE_CONTRIBUTIONS)
    pest_image_contributions_col.add_persistent_index(fields=["tenant_key", "pest_key"], unique=False)
    pest_image_contributions_col.add_persistent_index(fields=["tenant_key"], unique=False)
    pest_image_contributions_col.add_persistent_index(fields=["attachment_id"], unique=False)

    # NFR-013 Object storage — attachment catalog indexes
    attachments_col = db.collection(ATTACHMENTS)
    attachments_col.add_persistent_index(fields=["tenant_key", "created_by"], unique=False)
    attachments_col.add_persistent_index(fields=["tenant_key", "sha256"], unique=False)
    attachments_col.add_persistent_index(fields=["tenant_key", "category"], unique=False)
    # Not unique (#1770): deduplicated uploads give every uploader a record of
    # their own over one stored object, so several records share a storage key.
    # v0062 drops the unique index an existing volume still carries.
    attachments_col.add_persistent_index(fields=["storage_key"], unique=False)

    # REQ-046 Weather data sources indexes
    weather_forecasts_col = db.collection(WEATHER_FORECASTS)
    weather_forecasts_col.add_persistent_index(fields=["site_key", "forecast_date", "source"], unique=False)

    weather_source_configs_col = db.collection(WEATHER_SOURCE_CONFIGS)
    # 1:1 per site within a tenant (REQ-046 §2.1).
    weather_source_configs_col.add_persistent_index(fields=["tenant_key", "site_key"], unique=True)

    # REQ-031 KI-Assistent indexes (§3.1)
    ai_provider_configs_col = db.collection(AI_PROVIDER_CONFIGS)
    ai_provider_configs_col.add_persistent_index(fields=["tenant_key"], unique=False)

    ai_conversations_col = db.collection(AI_CONVERSATIONS)
    ai_conversations_col.add_persistent_index(fields=["tenant_key", "user_key"], unique=False)
    ai_conversations_col.add_persistent_index(fields=["expires_at"], unique=False)

    ai_tip_cache_col = db.collection(AI_TIP_CACHE)
    ai_tip_cache_col.add_persistent_index(fields=["tenant_key", "context_type", "context_key"], unique=False)
    ai_tip_cache_col.add_persistent_index(fields=["valid_until"], unique=False)

    ai_audit_log_col = db.collection(AI_AUDIT_LOG)
    ai_audit_log_col.add_persistent_index(fields=["tenant_key", "user_key"], unique=False)
    ai_audit_log_col.add_persistent_index(fields=["created_at"], unique=False)

    # REQ-035 KI terminology glossary indexes (§2.1, §2.2)
    glossary_terms_col = db.collection(GLOSSARY_TERMS)
    glossary_terms_col.add_persistent_index(fields=["slug"], unique=True)
    glossary_terms_col.add_persistent_index(fields=["category"], unique=False)
    glossary_terms_col.add_persistent_index(fields=["is_active"], unique=False)

    glossary_term_cache_col = db.collection(GLOSSARY_TERM_CACHE)
    glossary_term_cache_col.add_persistent_index(
        fields=["term_slug", "language", "expertise_level", "kb_version"], unique=True
    )
    glossary_term_cache_col.add_persistent_index(fields=["valid_until"], unique=False)

    # REQ-033 MCP server indexes (§3). Audit log queried by service account +
    # tenant (privacy self-service) and swept by created_at (90d retention).
    # Idempotency records keyed by (service_account_key, tenant_key, tool_name,
    # idempotency_key) — tenant_key is part of the unique scope (SEC-005) so a
    # multi-tenant service account cannot cross-replay — and swept by expires_at
    # (24h retention).
    mcp_audit_log_col = db.collection(MCP_AUDIT_LOG)
    mcp_audit_log_col.add_persistent_index(fields=["service_account_key"], unique=False)
    mcp_audit_log_col.add_persistent_index(fields=["tenant_key", "created_at"], unique=False)
    mcp_audit_log_col.add_persistent_index(fields=["created_at"], unique=False)

    # MT-014 (#2111) security audit: read by tenant (tenant's own history) and by
    # target account, swept by created_at (NFR-011 R-38).
    security_audit_log_col = db.collection(SECURITY_AUDIT_LOG)
    security_audit_log_col.add_persistent_index(fields=["tenant_key", "created_at"], unique=False)
    security_audit_log_col.add_persistent_index(fields=["target_user_key"], unique=False)
    security_audit_log_col.add_persistent_index(fields=["actor_user_key"], unique=False)
    security_audit_log_col.add_persistent_index(fields=["created_at"], unique=False)

    # MT-015 (#2112) Home Assistant entity allowlist: one row per (tenant, entity).
    db.collection(TENANT_HA_ENTITY_GRANTS).add_persistent_index(fields=HA_ENTITY_GRANT_IDENTITY_FIELDS, unique=True)

    mcp_idempotency_record_col = db.collection(MCP_IDEMPOTENCY_RECORD)
    mcp_idempotency_record_col.add_persistent_index(
        fields=["service_account_key", "tenant_key", "tool_name", "idempotency_key"], unique=True
    )
    mcp_idempotency_record_col.add_persistent_index(fields=["expires_at"], unique=False)

    # REQ-026 Aquaponics indexes
    fish_species_col = db.collection(FISH_SPECIES)
    fish_species_col.add_persistent_index(fields=["scientific_name"], unique=True)
    fish_species_col.add_persistent_index(fields=["temperature_zone"], unique=False)

    aquaponic_systems_col = db.collection(AQUAPONIC_SYSTEMS)
    aquaponic_systems_col.add_persistent_index(fields=["tenant_key"], unique=False)

    fish_stocks_col = db.collection(FISH_STOCKS)
    fish_stocks_col.add_persistent_index(fields=["tenant_key", "system_key"], unique=False)

    water_tests_col = db.collection(WATER_TESTS)
    water_tests_col.add_persistent_index(fields=["system_key", "tested_at"], unique=False)

    fish_feeding_events_col = db.collection(FISH_FEEDING_EVENTS)
    fish_feeding_events_col.add_persistent_index(fields=["system_key", "fed_at"], unique=False)
    fish_feeding_events_col.add_persistent_index(fields=["stock_key"], unique=False)

    supplementation_events_col = db.collection(SUPPLEMENTATION_EVENTS)
    supplementation_events_col.add_persistent_index(fields=["system_key", "applied_at"], unique=False)

    # REQ-016 InvenTree integration indexes (all tenant-scoped)
    inventree_connections_col = db.collection(INVENTREE_CONNECTIONS)
    inventree_connections_col.add_persistent_index(fields=["tenant_key"], unique=False)

    inventree_references_col = db.collection(INVENTREE_REFERENCES)
    inventree_references_col.add_persistent_index(
        fields=["tenant_key", "entity_collection", "entity_key"], unique=False
    )

    stock_transactions_col = db.collection(STOCK_TRANSACTIONS)
    stock_transactions_col.add_persistent_index(fields=["tenant_key", "status", "created_at"], unique=False)
    stock_transactions_col.add_persistent_index(fields=["reference_key"], unique=False)

    equipment_col = db.collection(EQUIPMENT)
    equipment_col.add_persistent_index(fields=["tenant_key", "equipment_type", "status"], unique=False)

    # REQ-041 NASA POWER climate normals — one record per (site, source) within a
    # tenant; upserts key off it, so the uniqueness is enforced at the storage layer.
    climate_normals_col = db.collection(CLIMATE_NORMALS)
    climate_normals_col.add_persistent_index(fields=["tenant_key", "site_key", "source"], unique=True)

    # REQ-039 hardiness zones — the label is also the ``_key``; the unique zone
    # index guards lookups and keeps the seed idempotent.
    hardiness_zones_col = db.collection(HARDINESS_ZONES)
    hardiness_zones_col.add_persistent_index(fields=["zone"], unique=True)

    # REQ-039 — one hardiness-zone assignment edge per site.
    located_in_zone_col = db.collection(LOCATED_IN_ZONE)
    located_in_zone_col.add_persistent_index(fields=["_from"], unique=False)

    # REQ-017 Propagation / lineage indexes — tenant-scoped event/batch/phenotype
    # reads and the global+tenant rooting-protocol union.
    propagation_events_col = db.collection(PROPAGATION_EVENTS)
    propagation_events_col.add_persistent_index(fields=["tenant_key"], unique=False)
    propagation_events_col.add_persistent_index(fields=["tenant_key", "batch_key"], unique=False)
    propagation_events_col.add_persistent_index(fields=["tenant_key", "species_key"], unique=False)

    propagation_batches_col = db.collection(PROPAGATION_BATCHES)
    propagation_batches_col.add_persistent_index(fields=["tenant_key"], unique=False)
    propagation_batches_col.add_persistent_index(fields=["tenant_key", "status"], unique=False)

    rooting_protocols_col = db.collection(ROOTING_PROTOCOLS)
    rooting_protocols_col.add_persistent_index(fields=["tenant_key"], unique=False)
    rooting_protocols_col.add_persistent_index(fields=["tenant_key", "method"], unique=False)

    phenotype_notes_col = db.collection(PHENOTYPE_NOTES)
    phenotype_notes_col.add_persistent_index(fields=["tenant_key", "plant_key"], unique=False)

    # REQ-037 irrigation demands — one record per (site, run, day) within a tenant;
    # the upsert keys off it, so uniqueness is enforced at the storage layer.
    irrigation_demands_col = db.collection(IRRIGATION_DEMANDS)
    irrigation_demands_col.add_persistent_index(
        fields=["tenant_key", "site_key", "run_key", "demand_date"], unique=True
    )

    # REQ-053 §20.14 garden plan (M1 = v0093, #2323). Built in the background: locations
    # and slots exist on every volume and stay writable while the index is built.
    db.collection(LOCATIONS).add_persistent_index(
        fields=LOCATION_BED_STATUS_INDEX_FIELDS, unique=False, in_background=True
    )
    db.collection(GARDEN_OBJECTS).add_persistent_index(
        fields=GARDEN_OBJECT_TYPE_INDEX_FIELDS, unique=False, in_background=True
    )
    db.collection(LOCATIONS).add_persistent_index(
        fields=LOCATION_TEMPLATE_INDEX_FIELDS, unique=False, sparse=True, in_background=True
    )
    db.collection(SLOTS).add_persistent_index(fields=SLOT_ROLE_INDEX_FIELDS, unique=False, in_background=True)
    # REQ-053 WP 1.8 (SR-011): the plan change log is read per site, newest revision first
    # (``GET /sites/{key}/plan/audit``). Bootstrap-only on purpose — an additive index needs no migration.
    db.collection(GARDEN_PLAN_AUDIT).add_persistent_index(
        fields=GARDEN_PLAN_AUDIT_SITE_INDEX_FIELDS, unique=False, in_background=True
    )
    plant_events_col = db.collection(PLANT_EVENTS)
    plant_events_col.add_persistent_index(fields=PLANT_EVENT_SOURCE_INDEX_FIELDS, unique=True)
    for plant_event_fields in PLANT_EVENT_READ_INDEXES:
        plant_events_col.add_persistent_index(fields=plant_event_fields, unique=False, in_background=True)
    for lookup_collection, lookup_field in PLANT_EVENT_LOOKUP_INDEXES:
        db.collection(lookup_collection).add_persistent_index(
            fields=[lookup_field], unique=False, sparse="[*]" not in lookup_field, in_background=True
        )
    ensure_plant_identity_indexes(db)
    ensure_social_connection_indexes(db)
    care_events_col = db.collection(CARE_EVENTS)
    care_events_col.add_persistent_index(
        fields=CARE_EVENT_LOCATION_HISTORY_INDEX_FIELDS, unique=False, in_background=True
    )
    care_events_col.add_persistent_index(
        fields=CARE_EVENT_TENANT_HISTORY_INDEX_FIELDS, unique=False, in_background=True
    )
    care_events_col.add_persistent_index(fields=CARE_EVENT_TASK_INDEX_FIELDS, unique=False, in_background=True)
    care_events_col.add_persistent_index(
        fields=CARE_EVENT_SOURCE_REF_INDEX_FIELDS, unique=True, sparse=True, in_background=True
    )
    care_events_col.add_persistent_index(
        fields=CARE_EVENT_CLIENT_ROUND_INDEX_FIELDS, unique=False, sparse=True, in_background=True
    )
    # REQ-053 WP 9.3 (v0106): one object per buffered write. Created only when clean - this runs before the
    # migrations, and v0106 reports a volume that cannot take the index instead of failing the boot.
    # Every boot retries a blocked index and reports it either way (the lifespan sets the operator's gauge), so a
    # restart neither hides a block nor leaves a cleared one raised.
    client_event_indexes: dict[str, bool] = {}
    for name, fields in (
        (CARE_EVENTS, CARE_EVENT_CLIENT_EVENT_INDEX_FIELDS),
        (TASKS, TASK_COMPLETION_CLIENT_EVENT_INDEX_FIELDS),
        (ATTACHMENTS, ATTACHMENT_CLIENT_EVENT_INDEX_FIELDS),
        (CARE_CONFIRMATIONS, CARE_CONFIRMATION_COMPLETION_INDEX_FIELDS),
        (WATERING_EVENTS, RUN_WATERING_CLIENT_EVENT_INDEX_FIELDS),
        (WATERING_LOGS, RUN_WATERING_CLIENT_EVENT_INDEX_FIELDS),
    ):
        client_event_indexes[name] = ensure_unique_index_when_clean(db.collection(name), fields, sparse=True)
    ensure_client_event_tombstone_indexes(db)
    # REQ-053 WP 7.1 (v0099): the zones of a site, and one zone per bed.
    db.collection(IRRIGATION_ZONES).add_persistent_index(
        fields=IRRIGATION_ZONE_SITE_INDEX_FIELDS, unique=False, in_background=True
    )
    # Unique: one zone per bed. Created only when clean — this runs before the migrations, and a volume with two
    # edges to one bed must still boot so v0099 can report them (the v0070 shape, ``ensure_unique_index_when_clean``).
    ensure_unique_index_when_clean(db.collection(ZONE_COVERS), ZONE_COVERS_TARGET_INDEX_FIELDS)
    # REQ-053 WP 7.8 (v0101): the bed-template catalogue by owner and name.
    db.collection(BED_TEMPLATES).add_persistent_index(
        fields=BED_TEMPLATE_TENANT_INDEX_FIELDS, unique=False, in_background=True
    )

    # Create or update named graph
    if not db.has_graph(GRAPH_NAME):
        db.create_graph(GRAPH_NAME, edge_definitions=GRAPH_EDGE_DEFINITIONS)
    else:
        graph = db.graph(GRAPH_NAME)
        existing_defs = {ed["edge_collection"]: ed for ed in graph.edge_definitions()}
        for ed in GRAPH_EDGE_DEFINITIONS:
            edge_col = ed["edge_collection"]
            if edge_col not in existing_defs:
                graph.create_edge_definition(**ed)
            else:
                # Update if from/to vertex collections changed
                old = existing_defs[edge_col]
                if set(old.get("from_vertex_collections", [])) != set(ed["from_vertex_collections"]) or set(
                    old.get("to_vertex_collections", [])
                ) != set(ed["to_vertex_collections"]):
                    graph.replace_edge_definition(**ed)
    return client_event_indexes
