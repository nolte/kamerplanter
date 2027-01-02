from enum import StrEnum


class DataOrigin(StrEnum):
    """Data-provenance / ownership marker for master-data records (REQ-001 / REQ-011).

    Drives the read-only / deletion-protection logic in the frontend
    (UI-NFR-018): ``system`` and ``enrichment`` records are curated and
    read-only, ``tenant`` records are user-owned and editable. Values mirror the
    frontend ``DataOrigin`` union in ``OriginChip.tsx`` exactly.
    """

    SYSTEM = "system"
    ENRICHMENT = "enrichment"
    IMPORT = "import"
    TENANT = "tenant"


class PlantCategory(StrEnum):
    INDOOR_HOUSEPLANT = "indoor_houseplant"
    OUTDOOR_ORNAMENTAL = "outdoor_ornamental"
    OUTDOOR_VEGETABLE = "outdoor_vegetable"
    BALCONY_PLANT = "balcony_plant"
    SUCCULENT_CACTUS = "succulent_cactus"
    TROPICAL_FOLIAGE = "tropical_foliage"
    ORCHID = "orchid"
    HERB = "herb"
    BULB_TUBER = "bulb_tuber"


# Plant type and season stage of the crop-coefficient table (REQ-037 §2.1, KC_DEFAULTS).
class KcPlantType(StrEnum):
    VEGETABLE_LEAFY = "vegetable_leafy"
    VEGETABLE_FRUIT = "vegetable_fruit"
    VEGETABLE_ROOT = "vegetable_root"
    HERB = "herb"
    CANNABIS = "cannabis"
    BERRY = "berry"
    SHRUB = "shrub"
    TREE = "tree"
    LAWN = "lawn"
    GREEN_MANURE = "green_manure"
    CUCURBITS = "cucurbits"
    LEGUMES = "legumes"
    STRAWBERRY = "strawberry"


class KcStage(StrEnum):
    INITIAL = "initial"
    MID = "mid"
    LATE = "late"


class GrowthHabit(StrEnum):
    HERB = "herb"
    SHRUB = "shrub"
    SUBSHRUB = "subshrub"
    TREE = "tree"
    VINE = "vine"
    GROUNDCOVER = "groundcover"
    GRASS = "grass"
    SUCCULENT = "succulent"
    BULB_GEOPHYTE = "bulb_geophyte"
    FERN = "fern"
    AQUATIC = "aquatic"
    EPIPHYTE = "epiphyte"


class RootType(StrEnum):
    FIBROUS = "fibrous"
    TAPROOT = "taproot"
    TUBEROUS = "tuberous"
    BULBOUS = "bulbous"
    CORM = "corm"


class PropagationMethod(StrEnum):
    SEED = "seed"
    CUTTING = "cutting"
    LEAF_CUTTING = "leaf_cutting"
    DIVISION = "division"
    RHIZOME_DIVISION = "rhizome_division"
    BULB = "bulb"
    BULBIL = "bulbil"
    TUBER = "tuber"
    OFFSET = "offset"
    RUNNER = "runner"
    GRAFTING = "grafting"
    LAYERING = "layering"
    AIR_LAYERING = "air_layering"
    WATER_PROPAGATION = "water_propagation"
    TISSUE_CULTURE = "tissue_culture"
    SPORE = "spore"
    SELF_SEEDING = "self_seeding"


class GraftType(StrEnum):
    """Graft union technique (REQ-017 §2 GraftType)."""

    WHIP = "whip"  # Kopulationsschnitt
    CLEFT = "cleft"  # Spaltpfropfen
    APPROACH = "approach"  # Annäherungspfropfen
    BUD = "bud"  # Okulation


class GraftCompatibilityLevel(StrEnum):
    """Taxonomy-derived graft-compatibility verdict (REQ-017 §3)."""

    COMPATIBLE = "compatible"  # same genus
    POSSIBLY_COMPATIBLE = "possibly_compatible"  # same family, different genus
    INCOMPATIBLE = "incompatible"  # different family


class PropagationEventStatus(StrEnum):
    """Lifecycle status of a single propagation attempt (REQ-017)."""

    IN_PROGRESS = "in_progress"
    ROOTED = "rooted"
    TRANSPLANTED = "transplanted"
    COMPLETED = "completed"
    FAILED = "failed"


class PropagationBatchStatus(StrEnum):
    """Lifecycle status of a propagation batch (REQ-017 §2 BatchStatus)."""

    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class PhenotypeCategory(StrEnum):
    """Phenotype-note category (REQ-017 §2 PhenotypeCategory)."""

    MORPHOLOGY = "morphology"
    AROMA = "aroma"
    FLAVOR = "flavor"
    VIGOR = "vigor"
    RESISTANCE = "resistance"
    YIELD = "yield"
    POTENCY = "potency"
    OTHER = "other"


class WoodStage(StrEnum):
    """Cutting maturity stage — drives the propagation time-window per method (REQ-017)."""

    SOFTWOOD = "softwood"
    SEMI_HARDWOOD = "semi_hardwood"
    HARDWOOD = "hardwood"
    HERBACEOUS = "herbaceous"


class PropagationDifficulty(StrEnum):
    EASY = "easy"
    MODERATE = "moderate"
    DIFFICULT = "difficult"


class PhotoperiodType(StrEnum):
    """How day length triggers a species' flowering (REQ-001 ``LifecycleConfig.photoperiod_type``, REQ-003).

    ``unspecified`` (#2857, additive, M-9) is the default: nobody classified the species from a source (E-10). It is
    not ``day_neutral`` - that is a statement about the plant ("flowers regardless of day length") which the tent rule
    acts on (REQ-053 §9.2a: a day-neutral plant takes no part in the photoperiod conflict). Before #2857
    ``day_neutral`` was the default, so a stored ``day_neutral`` could not be told from "never classified"; v0113
    converted the stored defaults.
    """

    SHORT_DAY = "short_day"
    LONG_DAY = "long_day"
    DAY_NEUTRAL = "day_neutral"
    UNSPECIFIED = "unspecified"


class CycleType(StrEnum):
    ANNUAL = "annual"
    BIENNIAL = "biennial"
    PERENNIAL = "perennial"


class FloweringStrategy(StrEnum):
    """Reproductive strategy — orthogonal to lifespan (REQ-003, Plan WP-4)."""

    MONOCARPIC = "monocarpic"  # flowers once, then dies (e.g. agave, many bamboos)
    POLYCARPIC = "polycarpic"  # flowers repeatedly over years (default for most perennials)


class HarvestPattern(StrEnum):
    """Lifetime harvest pattern of a species (REQ-007, Plan WP-6a).

    Distinct from HarvestType, which describes a single harvest *event*.
    """

    SINGLE = "single"  # one (or few) concentrated harvests, often the whole plant
    CONTINUOUS = "continuous"  # repeated pick-over within one season (indeterminate)
    PERENNIAL = "perennial"  # recurring harvests across years, after a juvenile phase


class HarvestedPart(StrEnum):
    """The plant part that is harvested (REQ-007, Plan WP-6b)."""

    FRUIT = "fruit"
    SEED = "seed"
    LEAF = "leaf"
    ROOT = "root"
    TUBER = "tuber"
    BULB = "bulb"
    FLOWER_BUD = "flower_bud"
    FLOWER = "flower"
    STEM = "stem"
    WHOLE_PLANT = "whole_plant"


class ClimactericClass(StrEnum):
    """Post-harvest ripening behaviour of fruit (REQ-008, Plan WP-6d).

    The third value is required: several species are genuine borderline cases.
    """

    CLIMACTERIC = "climacteric"  # ripens after harvest (apple, banana, tomato)
    NON_CLIMACTERIC = "non_climacteric"  # does not ripen further (strawberry, citrus)
    ATYPICAL = "atypical"  # contested / borderline (honeydew, blueberry, fig, pepper)


class DtmReference(StrEnum):
    """Reference point for days_to_maturity (REQ-007, Plan WP-6c).

    ``FROM_FLIP`` covers photoperiod cannabis, where days_to_maturity is counted
    from the switch to the flowering photoperiod (the "flip") rather than from
    sowing or transplant.
    """

    DIRECT_SEED = "direct_seed"
    TRANSPLANT = "transplant"
    FROM_FLIP = "from_flip"  # from the switch to flowering photoperiod (photoperiod cannabis)


class SeedType(StrEnum):
    """Reproduction / propagation type of a cultivar (REQ-008/REQ-017, Plan WP-6f).

    Replaces the former free-text ``Cultivar.seed_type``. Values are derived from
    the reproduction types actually present in the seed data (``open_pollinated``,
    ``f1_hybrid``, ``clone``) plus botanically sensible additions (``f2``,
    ``landrace``). The legacy free-text value ``cultivar`` is folded onto
    ``CLONE`` by the model validator for backward compatibility with old volumes.
    """

    OPEN_POLLINATED = "open_pollinated"  # samenfest / sortenecht
    F1_HYBRID = "f1_hybrid"  # F1-Hybride (nicht sortenecht)
    F2 = "f2"  # F2-Generation aus F1-Aussaat (aufspaltend)
    LANDRACE = "landrace"  # Landsorte / regional angepasste Population
    CLONE = "clone"  # vegetativ vermehrt (Steckling, Teilung, Meristem)


class ToxicitySeverity(StrEnum):
    """Severity of a species' toxicity (REQ-001 — toxicity object).

    Distinct from the flat ``Species.toxicity_severity`` passthrough, which uses a
    different scale (low/moderate/high) and is intentionally not auto-mapped onto
    this canonical enum.
    """

    NONE = "none"
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class LightGermination(StrEnum):
    """Light requirement for seed germination (REQ-001 seed_profile, REQ-006 sowing)."""

    LIGHT = "light"  # light germinator (Lichtkeimer) — do not cover the seed
    DARK = "dark"  # dark germinator (Dunkelkeimer) — cover the seed
    INDIFFERENT = "indifferent"


class SeedPretreatment(StrEnum):
    """Pre-sowing seed treatment to break dormancy (REQ-001 seed_profile)."""

    COLD_STRATIFICATION = "cold_stratification"
    WARM_STRATIFICATION = "warm_stratification"
    SCARIFICATION = "scarification"
    PRESOAK = "presoak"


class StressTolerance(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TransitionTriggerType(StrEnum):
    TIME_BASED = "time_based"
    MANUAL = "manual"
    EVENT_BASED = "event_based"
    CONDITIONAL = "conditional"
    GDD_BASED = "gdd_based"
    # ── REQ-003 Lifecycle-Audit II (E1/E2) ──
    PHOTOPERIOD_BASED = "photoperiod_based"
    VERNALIZATION_BASED = "vernalization_based"


class TransitionTrigger(StrEnum):
    """How a phase transition was initiated.

    ``AUTO`` — the Celery ``check_auto_transitions`` scan advanced the plant on a
    time/photoperiod/vernalization trigger. ``MANUAL`` — a user drove the change
    through the API. REQ-003 D10 clonal continuation only spawns a pup on an
    ``AUTO`` transition (Q1): a manual correction into the terminal phase must not
    create a clonal descendant.
    """

    AUTO = "auto"
    MANUAL = "manual"


class GrowthDeterminacy(StrEnum):
    """Whether a species finishes at a terminal phase or keeps a stable
    productive phase with concurrent growth/flower/fruit (REQ-003 E4)."""

    DETERMINATE = "determinate"
    INDETERMINATE = "indeterminate"
    SEMI_DETERMINATE = "semi_determinate"


class TerminationType(StrEnum):
    """How a plant instance's lifecycle ended (REQ-003 E5). Distinguishes the
    planned end (harvested/senesced) from an unplanned loss (died) and a user
    cancellation."""

    HARVESTED = "harvested"
    SENESCED = "senesced"
    DIED = "died"
    CANCELLED = "cancelled"


class MaturityStage(StrEnum):
    """Maturity stage of a perennial across its productive life (REQ-003 D-series).

    Drives the juvenile-skip of reproductive phases and yield expectations.
    """

    JUVENILE = "juvenile"  # too young to bear (age < first_bearing_year)
    PRODUCTIVE = "productive"
    DECLINING = "declining"  # past the expected productive span


class TerminationCause(StrEnum):
    """Cause of an unplanned plant loss — only set when termination_type='died'
    (REQ-003 E5). Feeds survival-rate / failure-cause analytics."""

    DISEASE = "disease"
    PEST = "pest"
    FROST = "frost"
    HEAT = "heat"
    DROUGHT = "drought"
    WATERLOGGING = "waterlogging"
    NEGLECT = "neglect"
    MECHANICAL = "mechanical"
    #: Premature bolting (REQ-003 E5 v2.23, #2888): a physiological reaction to day length, cold, heat or drought,
    #: no disease - abiotic, no replant hint. Pre-filled when the plant went into a premature bolting phase (E6).
    BOLTING = "bolting"
    UNKNOWN = "unknown"


class FailureCauseClass(StrEnum):
    """Where the cause of an unplanned loss sat (REQ-003 E5 v2.23, REQ-053 §11.3a, #2888).

    ``termination_cause`` stays what the gardener observed; the class is derived from it or
    refined by the gardener (table ``FAILURE_CAUSE_TABLE`` in ``app/domain/models/failure_cause.py``)
    and will be read by the replant hint (F-21) and the soil hazards (F-20); today no rule reads it.
    Only set when ``termination_type='died'``.
    """

    ABIOTIC = "abiotic"
    PEST_FOLIAR = "pest_foliar"
    PEST_SOIL = "pest_soil"
    DISEASE_SOIL = "disease_soil"
    DISEASE_FOLIAR = "disease_foliar"
    MECHANICAL = "mechanical"
    UNKNOWN = "unknown"


class WiltFollowUp(StrEnum):
    """When the termination dialog asks the wilt follow-up question for a cause (REQ-053 §11.3a Nr. 1, #2888)."""

    NEVER = "never"
    ALWAYS = "always"
    WILT_PRONE_FAMILY = "wilt_prone_family"


class PathogenConfirmationSource(StrEnum):
    """Who confirmed the pathogen of a soil-borne loss (REQ-053 §11.3a Nr. 5, research §5, #2888).

    A category, not a free-text name: the three ways the research names (lab result, advice,
    an unmistakable symptom such as clubroot galls) without storing who the person was.
    """

    LAB_TEST = "lab_test"
    ADVISORY_SERVICE = "advisory_service"
    CLEAR_SYMPTOMS = "clear_symptoms"


class SoilHazard(StrEnum):
    """Persistent soil hazard of a bed (REQ-054 §5.2, knowledge table §5.2a).

    Keys the soil-hazard knowledge table; a bed's ``soil_hazards[]`` entry stores
    only this key, its hosts and durations resolve from the table.
    """

    CLUBROOT = "clubroot"
    CYST_NEMATODE = "cyst_nematode"
    ROOT_KNOT_NEMATODE = "root_knot_nematode"
    WHITE_ROT = "white_rot"
    PEA_ROOT_ROT = "pea_root_rot"
    SCLEROTINIA = "sclerotinia"
    VERTICILLIUM = "verticillium"
    JUGLONE = "juglone"


class SoilHazardRefusal(StrEnum):
    """Why a location carries no soil hazard (REQ-053 §11.3a Nr. 5, #2888 F-20); the value is the 422 code."""

    CONTAINER = "soil_hazard.container"
    NOT_A_BED = "soil_hazard.not_a_bed"
    HYDROPONIC = "soil_hazard.hydroponic"


class SoilHazardScope(StrEnum):
    """Which soil hazards a location takes (AP-API-012, REQ-053 §11.3a Nr. 5 v1.60, #2888 O3/O5).

    ``all`` a bed with soil, ``juglone_only`` an area that is no bed and no vessel (garden, zone, greenhouse on grown
    soil), ``container`` a vessel, ``hydroponic`` a location whose effective irrigation system has no soil.
    """

    ALL = "all"
    JUGLONE_ONLY = "juglone_only"
    CONTAINER = "container"
    HYDROPONIC = "hydroponic"


class SoilHazardFollowUpKind(StrEnum):
    """What the app proposes after a soil-borne loss (REQ-053 §11.3a Nr. 5, #2888 F-20)."""

    #: Offer to take the confirmed pathogen over into the bed; nothing is written until the user confirms.
    OFFER = "offer"
    #: Hydroponics: no soil hazard, the hint "System reinigen und desinfizieren, bevor du nachpflanzt".
    CLEAN_SYSTEM = "clean_system"


class EvidenceStatus(StrEnum):
    """How well a knowledge-table value is backed (REQ-054 §5.2a, method E-10).

    Only ``EVIDENCED`` (three independent full-text sources, 3/3) may carry a
    time statement or a block.
    """

    EVIDENCED = "evidenced"
    INSUFFICIENT = "insufficient"
    CONTRADICTORY = "contradictory"
    NOT_FOUND = "not_found"


class EvidenceKind(StrEnum):
    """Shape of the agreement behind an evidenced duration (REQ-054 §5.2a).

    ``RANGE``: the sources give differing ranges and the value lies in each of
    them — counts as 3/3 (operator decision 2026-11-22).
    """

    NUMBER = "number"
    LOWER_BOUND = "lower_bound"
    RANGE = "range"


class HostLevel(StrEnum):
    """Taxonomic level of a soil-hazard host entry; the finest level wins."""

    FAMILY = "family"
    GENUS = "genus"
    SPECIES = "species"


class SiteType(StrEnum):
    OUTDOOR = "outdoor"
    GREENHOUSE = "greenhouse"
    INDOOR = "indoor"
    WINDOWSILL = "windowsill"
    BALCONY = "balcony"
    GROW_TENT = "grow_tent"


#: REQ-047 §3.4/§3.6 — single source of truth for the frost-/overwintering-relevant
#: site types. A site of one of these types is exposed to outdoor winter frost, so a
#: plant on it carries a winter season and (when not winter-hardy) an overwintering
#: profile: season materialisation, the eager create/move trigger, the move-indoors
#: profile removal and the per-plant hardiness status all key off this ONE set.
#: BALCONY is included — a balcony is a frost-exposed outdoor location and its
#: container/balcony plants need winter protection just like ground/greenhouse ones.
#: INDOOR / WINDOWSILL / GROW_TENT stay excluded (climate-controlled, no winter).
#: Defining it once here structurally prevents the drift between the two services
#: that previously caused a bug.
OVERWINTERING_SITE_TYPES = frozenset({SiteType.OUTDOOR, SiteType.GREENHOUSE, SiteType.BALCONY})


#: REQ-002/REQ-046 — single source of truth for the "outdoor / weather-relevant"
#: site types, i.e. the types for which GPS coordinates, weather sources and
#: frost warnings make sense. It deliberately mirrors ``OVERWINTERING_SITE_TYPES``:
#: a site exposed to outdoor winter frost is, by the same token, a site whose
#: local weather (temperature, precipitation, frost) drives its plant care.
#: BALCONY is included — a balcony is a frost-exposed outdoor location, so its
#: plants benefit from GPS-based weather data and frost warnings just like
#: ground/greenhouse ones. Previously the frontend only unlocked GPS/weather for
#: OUTDOOR/GREENHOUSE, contradicting the frost classification above; keeping this
#: set aligned with ``OVERWINTERING_SITE_TYPES`` structurally prevents that drift.
#: INDOOR / WINDOWSILL / GROW_TENT stay excluded (climate-controlled, no weather).
WEATHER_RELEVANT_SITE_TYPES = frozenset({SiteType.OUTDOOR, SiteType.GREENHOUSE, SiteType.BALCONY})

#: REQ-053 §9.8 (GP-FR-182, WP 10.8) - the site types whose garden plan is an indoor plan: a flat, a windowsill,
#: a grow tent. Derived from ``WEATHER_RELEVANT_SITE_TYPES`` rather than listed a second time: a site without
#: outdoor weather is exactly one whose plan hides weather, frost and wind and starts on the finer indoor grid.
INDOOR_PLAN_SITE_TYPES = frozenset(SiteType) - WEATHER_RELEVANT_SITE_TYPES

#: REQ-015-A §3.2 (#3467) - the site types whose plants stand in the open, so the frost rule of the sowing calendar
#: applies. A greenhouse is weather-relevant but protected cultivation: it is left out here on purpose.
FROST_RULE_SITE_TYPES = frozenset({SiteType.OUTDOOR, SiteType.BALCONY})


class LightType(StrEnum):
    NATURAL = "natural"
    LED = "led"
    HPS = "hps"
    CMH = "cmh"
    MIXED = "mixed"


class IrrigationSystem(StrEnum):
    MANUAL = "manual"
    DRIP = "drip"
    HYDRO = "hydro"
    MIST = "mist"
    NFT = "nft"
    EBB_FLOW = "ebb_flow"


class SubstrateType(StrEnum):
    SOIL = "soil"
    COCO = "coco"
    CLAY_PEBBLES = "clay_pebbles"
    PERLITE = "perlite"
    LIVING_SOIL = "living_soil"
    PEAT = "peat"
    ROCKWOOL_SLAB = "rockwool_slab"
    ROCKWOOL_PLUG = "rockwool_plug"
    VERMICULITE = "vermiculite"
    NONE = "none"
    ORCHID_BARK = "orchid_bark"
    PON_MINERAL = "pon_mineral"
    SPHAGNUM = "sphagnum"
    HYDRO_SOLUTION = "hydro_solution"


class IrrigationStrategy(StrEnum):
    INFREQUENT = "infrequent"
    MODERATE = "moderate"
    FREQUENT = "frequent"
    CONTINUOUS = "continuous"


class NutrientDemand(StrEnum):
    """Feeder level (Zehrerstufe) — REQ-053 GP-FR-138, REQ-001 v4.12, REQ-002 v4.6.

    Carried by ``Species.nutrient_demand``, ``BotanicalFamily.typical_nutrient_demand``
    and ``CropRotationPlan.nutrient_demand``. Until migration M6 (v0096, #2325) the
    values were ``light`` / ``medium`` / ``heavy``; M6 rewrites the stored family rows
    and the seeds in the same change (``light → light_feeder`` …). Nitrogen fixation is
    **not** a level (K-001) — it is the boolean ``nitrogen_fixing`` next to it.
    """

    HEAVY_FEEDER = "heavy_feeder"
    MEDIUM_FEEDER = "medium_feeder"
    LIGHT_FEEDER = "light_feeder"


class PlanRole(StrEnum):
    """Role of a planting run or a rotation-plan year — REQ-053 GP-FR-138.

    ``PlantingRun.plan_role`` (REQ-013) and ``CropRotationPlan.plan_role`` (REQ-002).
    ``fallow`` is the only value without a planting run; ``green_manure`` on a run
    requires ``Species.green_manure_suitable``. Never carried by a species or a family.
    """

    MAIN_CROP = "main_crop"
    GREEN_MANURE = "green_manure"
    FALLOW = "fallow"


class RootDepth(StrEnum):
    SHALLOW = "shallow"
    MEDIUM = "medium"
    DEEP = "deep"


class FrostTolerance(StrEnum):
    SENSITIVE = "sensitive"
    MODERATE = "moderate"
    HARDY = "hardy"
    VERY_HARDY = "very_hardy"


class Suitability(StrEnum):
    YES = "yes"
    LIMITED = "limited"
    NO = "no"


class NutrientDemandLevel(StrEnum):
    """Legacy four-value feeder class (REQ-053 GP-FR-139: superseded on ``Species`` by
    ``nutrient_demand`` + ``nitrogen_fixing`` since M6, v0096). It scales nothing: the
    EC target is not scaled by feeder class (REQ-053 E-17 variant A), and the only
    code that derives anything from ``Species.nutrient_demand_level`` is migration M6
    (v0096). The value is still stored and passed through (species edit, MCP
    readout), and ``nitrogen_fixer`` is accepted as the deprecated ``demand_level``
    input of the area-dosing request. Kept because a retirement would crash the start
    on an alt volume. Never a source for ``nutrient_demand`` (E-10)."""

    HEAVY_FEEDER = "heavy_feeder"
    MEDIUM_FEEDER = "medium_feeder"
    LIGHT_FEEDER = "light_feeder"
    NITROGEN_FIXER = "nitrogen_fixer"


class PollinationType(StrEnum):
    INSECT = "insect"
    WIND = "wind"
    SELF = "self"


class WaterRetention(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class BufferCapacity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Orientation(StrEnum):
    """Compass orientation of a location; the four intercardinal values are additive (REQ-053 GP-FR-168, #2667)."""

    NORTH = "north"
    SOUTH = "south"
    EAST = "east"
    WEST = "west"
    NORTHEAST = "northeast"
    SOUTHEAST = "southeast"
    SOUTHWEST = "southwest"
    NORTHWEST = "northwest"


class SyncStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class AuthType(StrEnum):
    NONE = "none"
    API_KEY = "api_key"


class SyncTrigger(StrEnum):
    MANUAL = "manual"
    CELERY_SCHEDULE = "celery_schedule"


class PlantTrait(StrEnum):
    DISEASE_RESISTANT = "disease_resistant"
    PEST_RESISTANT = "pest_resistant"
    HIGH_YIELD = "high_yield"
    COMPACT = "compact"
    DROUGHT_TOLERANT = "drought_tolerant"
    COLD_HARDY = "cold_hardy"
    HEAT_TOLERANT = "heat_tolerant"
    EARLY_MATURING = "early_maturing"
    LONG_SEASON = "long_season"
    ORNAMENTAL = "ornamental"
    HEIRLOOM = "heirloom"
    HYBRID = "hybrid"
    F1 = "f1"


class PlantingRunType(StrEnum):
    MONOCULTURE = "monoculture"
    CLONE = "clone"


class PlantingRunStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    HARVESTING = "harvesting"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class LayoutStrategy(StrEnum):
    """REQ-053 GP-FR-060 — how planting positions are laid out inside a bed.

    ``grid`` sets ``row_spacing = spacing``; ``rows`` carries its own row spacing;
    ``triangular`` derives ``row_spacing = spacing × 0.866`` (staggered rows);
    ``zone`` is one area with a capacity (direct sowing); ``free`` is manually
    placed positions (woody plants). The capacity calculator (GP-FR-073) knows the
    first three; ``zone``/``free`` carry no per-plant geometry of their own.
    """

    GRID = "grid"
    ROWS = "rows"
    TRIANGULAR = "triangular"
    ZONE = "zone"
    FREE = "free"


class RowDirection(StrEnum):
    """REQ-053 GP-FR-060 — which side of the bed the planting rows run along.

    ``along_length`` follows the **longer** side of the bed's bounding box in the
    bed frame, ``along_width`` the shorter one (a square bed: ``along_length`` is
    the bed-frame x axis). Additive — a stored value is never retired.
    """

    ALONG_LENGTH = "along_length"
    ALONG_WIDTH = "along_width"


class DepthKind(StrEnum):
    """REQ-053 GP-FR-060 — what ``depth_cm`` of a planting-run entry measures."""

    SOWING = "sowing"
    PLANTING = "planting"


class PlacementHint(StrEnum):
    """REQ-053 GP-FR-071 (COULD) — where in the bed an entry prefers to stand."""

    INTERIOR = "interior"
    EDGE = "edge"
    CORNER = "corner"


class SuccessionPlanStatus(StrEnum):
    """REQ-013 §2 — lifecycle state of a succession (staggered sowing) plan."""

    PLANNED = "planned"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class DiaryEntryType(StrEnum):
    OBSERVATION = "observation"
    PROBLEM = "problem"
    MILESTONE = "milestone"
    MEASUREMENT = "measurement"
    PHOTO = "photo"
    NOTE = "note"


class MilestoneKind(StrEnum):
    """What a diary entry of type ``milestone`` is about (REQ-051 v1.3, REQ-055 PS-EVT-013)."""

    NEW_LEAF = "new_leaf"
    FLOWER = "flower"
    FRUIT = "fruit"
    RECOVERED = "recovered"
    FIRST_ROOT = "first_root"
    GERMINATION = "germination"
    REPOT = "repot"
    OTHER = "other"


class DiaryAnalysisState(StrEnum):
    """REQ-050 §2.2 — analysis state of a single plant diary entry.

    The state machine is driven from two sides: the user marks an entry
    (``none → requested``) and may un-mark it while it is still unclaimed, while
    an *external* agent claims it (``requested → in_progress``) and reports the
    outcome (``→ completed`` / ``→ failed``). ``in_progress`` additionally falls
    back to ``requested`` once the lease expires, so an agent that crashed mid-run
    does not pin an entry forever.

    ``NONE`` is a real, stored value rather than the absence of the attribute —
    but entries written before REQ-050 carry no attribute at all and are read as
    ``NONE`` (AK-26). Any AQL that filters for this value must therefore match
    ``null`` as well; see
    :mod:`app.migrations.versions.v0033_diary_analysis_state_index`.
    """

    NONE = "none"
    REQUESTED = "requested"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class DiaryEnvironmentOrigin(StrEnum):
    """Which level of the REQ-005 fallback chain answered a snapshot reading.

    Not the same thing as the reading's ``source`` (REQ-005 §2 provenance:
    ``ha_auto``, ``mqtt_auto``, ``manual``, …). ``source`` says *how* the value
    was produced, ``origin`` says *how close to the plant* it was measured — a
    ``manual`` entry on the location's own sensor is better evidence for this
    plant than an ``ha_auto`` reading from a sensor at the far end of the site.
    Both are needed to read the record honestly, so both are stored.

    There is deliberately no ``slot`` level: :class:`~app.domain.models.sensor.Sensor`
    attaches to a tank, a site or a location — never to a slot — so the chain
    starts at the location even though a plant may name a ``slot_key``.
    """

    LOCATION = "location"
    SITE = "site"
    WEATHER = "weather"


class DiaryEnvironmentStatus(StrEnum):
    """Outcome of the environment capture on a diary entry (REQ-013 §2.3a).

    An empty ``environment`` list on its own is ambiguous — it could mean "no
    sensor covers this plant", "Home Assistant was down", or "this entry predates
    the feature". Those are three different statements about the same document,
    and only one of them is a reason to distrust the *absence* of numbers. This
    enum is what tells them apart; the readings list alone never can.

    ``NOT_ATTEMPTED`` is the default, which is exactly what a document written
    before the feature means: nothing was tried when it was written.
    """

    #: No capture ran — an entry written before the feature existed, or an
    #: installation with the capture switched off.
    NOT_ATTEMPTED = "not_attempted"
    #: The author declined the snapshot on the create dialog.
    OPTED_OUT = "opted_out"
    #: The chain ran cleanly and produced at least one reading.
    CAPTURED = "captured"
    #: The chain ran cleanly and found nothing — no sensor and no current
    #: weather record covers this plant. ``environment`` is ``[]``, and that is
    #: the *truth* rather than a failure.
    NO_SOURCE = "no_source"
    #: The chain was cut short: a source errored, or the capture ran out of its
    #: latency budget. ``environment`` holds whatever answered before that — a
    #: non-empty list here means a **partial** snapshot, an empty one means
    #: nothing got through. Never a reason to reject the entry.
    UNAVAILABLE = "unavailable"


class TankType(StrEnum):
    NUTRIENT = "nutrient"
    IRRIGATION = "irrigation"
    RESERVOIR = "reservoir"
    RECIRCULATION = "recirculation"
    STOCK_SOLUTION = "stock_solution"


class FillType(StrEnum):
    FULL_CHANGE = "full_change"
    TOP_UP = "top_up"
    ADJUSTMENT = "adjustment"


class TankMaterial(StrEnum):
    PLASTIC = "plastic"
    STAINLESS_STEEL = "stainless_steel"
    GLASS = "glass"
    IBC = "ibc"


class MaintenanceType(StrEnum):
    WATER_CHANGE = "water_change"
    CLEANING = "cleaning"
    SANITIZATION = "sanitization"
    CALIBRATION = "calibration"
    FILTER_CHANGE = "filter_change"
    PUMP_INSPECTION = "pump_inspection"


class MaintenancePriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MaintenanceStatus(StrEnum):
    OK = "ok"
    DUE_SOON = "due_soon"
    OVERDUE = "overdue"
    #: Nobody has done the step yet: it has no due date, and it counts as conspicuous (F-54).
    NEVER_PERFORMED = "never_performed"


class FertilizerType(StrEnum):
    BASE = "base"
    SUPPLEMENT = "supplement"
    BOOSTER = "booster"
    BIOLOGICAL = "biological"
    PH_ADJUSTER = "ph_adjuster"
    ORGANIC = "organic"
    SILICATE = "silicate"
    CALMAG = "calmag"


class NutrientReleaseSpeed(StrEnum):
    """Nutrient release speed for organic/area-based fertilizers (REQ-004 W-013)."""

    IMMEDIATE = "immediate"
    WEEKS = "weeks"
    MONTHS = "months"
    SEASON_LONG = "season_long"


class PhEffect(StrEnum):
    ACIDIC = "acidic"
    ALKALINE = "alkaline"
    NEUTRAL = "neutral"


class ApplicationMethod(StrEnum):
    FERTIGATION = "fertigation"
    DRENCH = "drench"
    FOLIAR = "foliar"
    TOP_DRESS = "top_dress"
    ANY = "any"


class Bioavailability(StrEnum):
    IMMEDIATE = "immediate"
    SLOW_RELEASE = "slow_release"
    MICROBIAL_DEPENDENT = "microbial_dependent"


class IncompatibilitySeverity(StrEnum):
    CRITICAL = "critical"
    WARNING = "warning"
    MINOR = "minor"


class WaterSource(StrEnum):
    TANK = "tank"
    TAP = "tap"
    OSMOSE = "osmose"
    RAINWATER = "rainwater"
    DISTILLED = "distilled"
    WELL = "well"
    MIXED = "mixed"


class PhaseName(StrEnum):
    # Nutrient-plan / EC phase vocabulary. `harvest` was retired as a phase
    # (issue #306): feeding harvest phases → `ripening`, 0-0-0 flush → `flushing`.
    # `harvest` survives only as an activity/task category, not a phase.
    GERMINATION = "germination"
    SEEDLING = "seedling"
    VEGETATIVE = "vegetative"
    FLOWERING = "flowering"
    RIPENING = "ripening"
    FLUSHING = "flushing"
    DORMANCY = "dormancy"


#: Every growth phase the application itself names, as a code the frontend translates (``enums.phaseName``). A garden
#: can have phases of its own; their names are free text and not in here.
SYSTEM_PHASE_NAMES: frozenset[str] = frozenset(
    {
        "active_growth",
        "bolting",
        "bract_coloring",
        "budding",
        "climbing",
        "cloning",
        "corm_ripening",
        "curing",
        "dormancy",
        "dry_storage",
        "drying",
        "establishment",
        "flowering",
        "flushing",
        "fruiting",
        "germination",
        "hardening_off",
        "harvest",
        "juvenile",
        "leaf_phase",
        "maintenance",
        "mature",
        "pre_bloom",
        "pup_establishment",
        "recovery",
        "rest_phase",
        "ripening",
        "seedling",
        "senescence",
        "shaft_growth",
        "short_day_induction",
        "sprout_formation",
        "sprouting",
        "summer_rest",
        "tuber_formation",
        "vegetative",
        "winter_hull_change",
        "winter_rest",
        "young_palm",
    }
)


class PlanTimeBase(StrEnum):
    """What the weeks of a nutrient-plan phase entry are counted from (REQ-004 v3.11, #3427)."""

    FROM_PLANTING = "from_planting"
    CALENDAR_YEAR = "calendar_year"


# ── REQ-010 IPM ──


class PestPressureLevel(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TreatmentType(StrEnum):
    CULTURAL = "cultural"
    BIOLOGICAL = "biological"
    CHEMICAL = "chemical"
    MECHANICAL = "mechanical"


class PathogenType(StrEnum):
    FUNGAL = "fungal"
    BACTERIAL = "bacterial"
    VIRAL = "viral"
    PHYSIOLOGICAL = "physiological"
    OOMYCETE = "oomycete"
    PROTIST = "protist"


class PlantPart(StrEnum):
    LEAF = "leaf"
    STEM = "stem"
    ROOT = "root"
    FLOWER = "flower"
    FRUIT = "fruit"


class TreatmentApplicationMethod(StrEnum):
    SPRAY = "spray"
    DRENCH = "drench"
    GRANULAR = "granular"
    RELEASE = "release"
    CULTURAL = "cultural"


class EfficacyRating(StrEnum):
    EFFECTIVE = "effective"
    PARTIAL = "partial"
    INEFFECTIVE = "ineffective"


class PestSeverity(StrEnum):
    """Schadpotenzial eines Schädlings (REQ-010 — Detailseite)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# ── REQ-007 Harvest ──


class HarvestType(StrEnum):
    PARTIAL = "partial"
    FINAL = "final"
    CONTINUOUS = "continuous"


class QualityGrade(StrEnum):
    A_PLUS = "a_plus"
    A = "a"
    B = "b"
    C = "c"
    D = "d"


class HarvestIndicatorType(StrEnum):
    TRICHOME = "trichome"
    COLOR = "color"
    BRIX = "brix"
    SIZE = "size"
    DAYS_SINCE_FLOWERING = "days_since_flowering"
    DAYS_SINCE_SOWING = "days_since_sowing"
    AROMA = "aroma"
    TEXTURE = "texture"
    FOLIAGE = "foliage"


class RipenessStage(StrEnum):
    IMMATURE = "immature"
    APPROACHING = "approaching"
    PEAK = "peak"
    OVERRIPE = "overripe"


# ── REQ-008 Post-Harvest ──


class PostHarvestStage(StrEnum):
    """REQ-008 §5 (U-006) — per-batch post-harvest state machine.

    Forward-only lifecycle: a batch dries, then cures, is put into storage and
    finally released for consumption/sale. Backward transitions are rejected by
    the stage engine (a batch cannot become wetter again).
    """

    DRYING = "drying"
    CURING = "curing"
    STORED = "stored"
    RELEASED = "released"


class DryingMethod(StrEnum):
    """REQ-008 §3 — how a batch is being dried (drives duration estimates)."""

    HANG_DRY = "hang_dry"
    RACK_DRY = "rack_dry"
    DEHYDRATOR = "dehydrator"
    AIR_CURE = "air_cure"


class PostHarvestSpeciesType(StrEnum):
    """REQ-008 §3 — coarse produce class steering drying/curing behaviour."""

    FLOWER = "flower"
    HERB = "herb"
    ROOT = "root"
    FRUIT = "fruit"
    MUSHROOM = "mushroom"


class MoldAlertSeverity(StrEnum):
    """REQ-008 §2 — severity of an automatically raised mold warning."""

    WARNING = "warning"
    CRITICAL = "critical"


class StorageVisualCondition(StrEnum):
    """REQ-008 §2 — visual grading of a stored/curing batch."""

    EXCELLENT = "excellent"
    GOOD = "good"
    ACCEPTABLE = "acceptable"
    CONCERNING = "concerning"
    CRITICAL = "critical"


class StorageAromaQuality(StrEnum):
    """REQ-008 §2 — aroma grading; ``moldy``/``off`` signal spoilage."""

    EXCELLENT = "excellent"
    GOOD = "good"
    ACCEPTABLE = "acceptable"
    OFF = "off"
    MOLDY = "moldy"


class PesticideResidueStatus(StrEnum):
    """REQ-008 §5 / REQ-010 — residue clearance state carried on a batch."""

    UNTESTED = "untested"
    CLEAN = "clean"
    WITHIN_LIMITS = "within_limits"
    RESIDUE_DETECTED = "residue_detected"


# ── REQ-006 Tasks ──


class WorkflowTargetType(StrEnum):
    PLANT_INSTANCE = "plant_instance"
    PLANTING_RUN = "planting_run"
    LOCATION = "location"
    TANK = "tank"


class TaskStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"
    DORMANT = "dormant"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TaskOrigin(StrEnum):
    """Who produced a task — orthogonal to :class:`TaskCategory` (REQ-006, #1082).

    Provenance, not semantics: a machine producer that already knows a task's
    domain category (e.g. IPM) keeps that category and additionally records that a
    machine created it. ``USER`` is the additive default, so every task that
    predates this field and every interactive create reads back as user-authored.

    * ``USER`` — created by an interactive user through the UI/API.
    * ``SYSTEM`` — created by an internal scheduler/beat producer.
    * ``PIPELINE`` — created by an external machine producer (a Goose analysis
      pipeline surfacing derived work through a service account, REQ-023 M2M).

    ``origin`` is server-decided from the authenticated principal, never trusted
    from the request body (#1000-class spoofing): interactive callers are forced
    to ``USER``, service accounts may set a machine origin.
    """

    USER = "user"
    SYSTEM = "system"
    PIPELINE = "pipeline"


class TaskCategory(StrEnum):
    TRAINING = "training"
    PRUNING = "pruning"
    AUSGEIZEN = "ausgeizen"
    TRANSPLANT = "transplant"
    FEEDING = "feeding"
    IPM = "ipm"
    HARVEST = "harvest"
    OBSERVATION = "observation"
    MAINTENANCE = "maintenance"
    CARE_REMINDER = "care_reminder"
    SEASONAL = "seasonal"
    PHENOLOGICAL = "phenological"
    # Categories emitted by the task-template editor (TaskTemplateDialog.tsx).
    # Added additively — no existing value is removed (alt-volume seed-read
    # crash trap). i18n keys under enums.taskCategory.* already exist for all.
    WATERING = "watering"
    PEST_CONTROL = "pest_control"
    MONITORING = "monitoring"
    CLEANING = "cleaning"
    # REQ-053 §12.1 bed-care catalogue (migration M3, #2325). Additive — an enum
    # retirement crashes startup on an alt volume. i18n keys enums.taskCategory.*
    # exist for each in DE and EN; the spec Literal lives in REQ-006 §Datenmodell.
    MULCHING = "mulching"
    WEEDING = "weeding"
    SOIL_LOOSENING = "soil_loosening"
    SOWING = "sowing"
    PRICKING_OUT = "pricking_out"
    SOIL_AMENDMENT = "soil_amendment"
    LIMING = "liming"
    PH_ADJUSTMENT = "ph_adjustment"
    EC_CHECK = "ec_check"
    FLUSH = "flush"
    THINNING = "thinning"
    HILLING = "hilling"
    TILLAGE = "tillage"
    COVERING = "covering"
    UNCOVERING = "uncovering"
    VENTILATING = "ventilating"
    CLEARING = "clearing"
    SOIL_ANALYSIS = "soil_analysis"
    RAINFALL = "rainfall"
    POLLINATING = "pollinating"


class ActivityCategory(StrEnum):
    TRAINING_HST = "training_hst"
    TRAINING_LST = "training_lst"
    PRUNING = "pruning"
    AUSGEIZEN = "ausgeizen"
    TRANSPLANT = "transplant"
    HARVEST_PREP = "harvest_prep"
    PROPAGATION = "propagation"
    INSPECTION = "inspection"
    GENERAL = "general"


class TaskTriggerType(StrEnum):
    PHASE_ENTRY = "phase_entry"
    DAYS_AFTER_PHASE = "days_after_phase"
    DAYS_AFTER_PLANTING = "days_after_planting"
    ABSOLUTE_DATE = "absolute_date"
    MANUAL = "manual"
    CONDITIONAL = "conditional"
    GDD_THRESHOLD = "gdd_threshold"
    SEASONAL_MONTH = "seasonal_month"
    PHENOLOGICAL = "phenological"


class StressLevel(StrEnum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class DependencyType(StrEnum):
    BLOCKS = "blocks"
    REQUIRES = "requires"
    RECOMMENDED_AFTER = "recommended_after"


class SkillLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class TimeOfDay(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    LIGHTS_OFF = "lights_off"


# ── REQ-023 Auth ──


class AuthProviderType(StrEnum):
    LOCAL = "local"
    GOOGLE = "google"
    GITHUB = "github"
    APPLE = "apple"
    OIDC = "oidc"


class OidcProviderType(StrEnum):
    """The provider kinds ``/admin/oidc-providers`` accepts (#1497).

    The single source for the spelling: ``_PROVIDER_ENDPOINTS`` is keyed from it
    and ``OAuthEngine.extract_user_info`` dispatches on its members, so a value
    outside it is served by the generic OIDC branch — no well-known endpoints, no
    GitHub address-list request, and no complaint anywhere. That is why the
    request schemas validate against this enum rather than against ``str``.

    Deliberately NOT ``AuthProviderType``, which carries ``LOCAL``: a federated
    provider registered as ``local`` would take the generic branch while naming
    the one authentication kind that has no federation at all.
    """

    GOOGLE = "google"
    GITHUB = "github"
    APPLE = "apple"
    OIDC = "oidc"


class EmailVerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"


# ── REQ-024 Tenants ──


class TenantType(StrEnum):
    PERSONAL = "personal"
    ORGANIZATION = "organization"


class TenantStatus(StrEnum):
    """Lifecycle state of a tenant (REQ-024 AK-65, AK-52, MT-027 #2123).

    Replaces the ``is_active`` bool (migration v0085). Only ``ACTIVE`` resolves
    into an authorization context; every other state answers like a slug that
    names no tenant (#2105) — ``Tenant.is_active`` is derived from this value.

    * ``ACTIVE`` — in use.
    * ``SUSPENDED`` — a platform admin switched it off (REQ-024 AK-56); reversible
      by the same admin, nothing is scheduled.
    * ``PENDING_DELETION`` — its management (or a platform admin) asked for the
      deletion; the erasure runs once ``deletion_scheduled_at`` has passed
      (``RETENTION_TENANT_ERASURE_GRACE_DAYS``) and can be cancelled until then.
    * ``ORPHANED`` — the account erasure of its last member (or of its last
      ``management`` holder with no ``lead`` left to take over) left nobody who
      can administer it (MT-038 #2134); it runs into the same deletion grace.
    * ``DELETED`` — the grace has passed and the erasure has claimed it; no
      longer cancellable. The tenant document itself is removed by the erasure,
      so the state is seen only while the inventory runs (or is retried).
    * ``IMPORTING`` — founded by a tenant import (REQ-056 §8.4, #2138) and still being
      written; resolves for nobody and its memberships are inactive until the import
      activates it. An import whose run died is erased by the hourly sweep.
    """

    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING_DELETION = "pending_deletion"
    ORPHANED = "orphaned"
    DELETED = "deleted"
    IMPORTING = "importing"


class RecordKeeping(StrEnum):
    """Which statutory record-keeping duty a tenant declares (spec/privacy/06 PRIV-401, PRIV-409; ``08`` §3.2).

    Stored as ``Tenant.settings.record_keeping``; ``None`` there is the state ``undeclared``
    (DEC-30: no model default — a new tenant stays undeclared until its creation path asks).

    * ``LEGACY`` — only for tenants that existed before the classification (stamped by v0110);
      retention behaves as it did before (every legal rule for every tenant).
    * ``NONE`` — no statutory record keeping; the value of a personal tenant (L-07: private
      home growing carries no documentation duty).
    * ``PFLSCHG_PROFESSIONAL`` — professional user under PflSchG § 11 (L-01, L-02).
    * ``KCANG_ASSOCIATION`` — cultivation association under KCanG § 26 (L-05).
    * ``BOTH`` — both duties.
    """

    LEGACY = "legacy"
    NONE = "none"
    PFLSCHG_PROFESSIONAL = "pflschg_professional"
    KCANG_ASSOCIATION = "kcang_association"
    BOTH = "both"


class OrganizationKind(StrEnum):
    """What kind of organisation an ``organization`` tenant is (spec/privacy/06 PRIV-409; ``08`` §3.2).

    Stored as ``Tenant.settings.organization_kind``; it classifies organisation tenants only — a
    personal tenant carries none. ``UNKNOWN_LEGACY`` marks an organisation tenant that existed
    before the classification (stamped by v0110); it is never a choice at creation.
    """

    ASSOCIATION = "association"
    COMMERCIAL = "commercial"
    COMMUNITY = "community"
    OTHER = "other"
    UNKNOWN_LEGACY = "unknown_legacy"


class EntitlementDimension(StrEnum):
    """A quota a plan can set for a tenant (REQ-056 §7.2, #2142).

    Every dimension is decided by :class:`~app.domain.services.entitlement_service.EntitlementService`
    and nothing else (REQ-056 AK-19). A plan's ``null`` for a dimension means "the instance setting".
    Each dimension keeps the refusal it had before plans existed (code and status, REQ-056 E-06).

    * ``MEMBERS`` — active memberships of a tenant, service accounts included (``TENANT_MAX_MEMBERS_CEILING``,
      ``422 MEMBER_LIMIT_REACHED``); also bounded by the tenant's own ``max_members`` and the ceiling.
    * ``SERVICE_ACCOUNTS`` — active service accounts of a tenant (``TENANT_MAX_SERVICE_ACCOUNTS``,
      ``422 SERVICE_ACCOUNT_LIMIT_REACHED``).
    * ``STORAGE_MB`` — attachment bytes of a tenant (``STORAGE_TENANT_QUOTA_MB``, ``0`` = unlimited,
      ``409 STORAGE_QUOTA_EXCEEDED``).
    * ``PHOTOS_PER_INSTANCE`` — gallery photos of one plant (``STORAGE_MAX_PHOTOS_PER_INSTANCE``,
      ``0`` = unlimited, ``409 PHOTO_QUOTA_EXCEEDED``).
    * ``PLANT_IDENTITIES`` — plant profiles of a tenant that are not deleted
      (``SOCIAL_MAX_IDENTITIES_PER_TENANT``, ``422 PLANT_IDENTITY_LIMIT_REACHED``).
    * ``AI_CALLS_PER_USER_DAY`` / ``AI_CALLS_PER_TENANT_DAY`` / ``AI_TOKENS_PER_TENANT_DAY`` — the daily
      KI budgets of REQ-031 §3 (``AI_BUDGET_*``, ``0`` = budget off, ``429 AI_BUDGET_EXCEEDED``).
    """

    MEMBERS = "members"
    SERVICE_ACCOUNTS = "service_accounts"
    STORAGE_MB = "storage_mb"
    PHOTOS_PER_INSTANCE = "photos_per_instance"
    PLANT_IDENTITIES = "plant_identities"
    AI_CALLS_PER_USER_DAY = "ai_calls_per_user_day"
    AI_CALLS_PER_TENANT_DAY = "ai_calls_per_tenant_day"
    AI_TOKENS_PER_TENANT_DAY = "ai_tokens_per_tenant_day"


class TenantRole(StrEnum):
    """Axis 1 of the REQ-049 role model: the domain role, exactly one per membership.

    Ranked — ``LEAD`` includes ``GROWER`` includes ``VIEWER``. The boundary
    between grower and lead runs along *irreversibility*: a grower corrects a
    mistake by overwriting a value, a lead can destroy history. Deleting is
    therefore lead-only (REQ-049 §2.3).

    ``admin`` was retired here in favour of ``lead`` plus the administrative
    scopes on axis 2 (:class:`AdminScope`). It had come to mean two unrelated
    things — "may delete domain records" and "administers the tenant" — and in
    roughly 30 of 45 permission-table rows it was only ever the former. Migration
    ``v0032`` maps every stored ``admin`` to ``lead`` + both scopes, which is
    exactly the set of rights the old value conveyed.
    """

    VIEWER = "viewer"
    GROWER = "grower"
    LEAD = "lead"


class AdminScope(StrEnum):
    """Axis 2 of the REQ-049 role model: administrative scopes, none to both.

    Granted *in addition* to the domain role and independent of its rank — a
    viewer may hold ``MANAGEMENT``. The two are deliberately separate because
    authority over people and access to technology come apart in practice:
    merging them would force every club to open its member list to whoever
    maintains the sensors (REQ-049 §2.4).
    """

    MANAGEMENT = "management"
    TECHNICAL = "technical"


class RegistrationMode(StrEnum):
    """Who may create an account on an installation (REQ-023 §3.2d, #2132; ``REGISTRATION_MODE``).

    ``open`` - anybody (the default; with ``REGISTRATION_ALLOWED_DOMAINS``, the listed domains);
    ``invite_only`` - only an address a pending e-mail invitation was issued for;
    ``closed`` - nobody, an invitation included. Existing accounts sign in in every mode.
    """

    OPEN = "open"
    INVITE_ONLY = "invite_only"
    CLOSED = "closed"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    REVOKED = "revoked"


class InvitationType(StrEnum):
    EMAIL = "email"
    LINK = "link"


# ── REQ-022 Care Reminders ──


class CareStyleType(StrEnum):
    TROPICAL = "tropical"
    SUCCULENT = "succulent"
    ORCHID = "orchid"
    CALATHEA = "calathea"
    HERB_TROPICAL = "herb_tropical"
    MEDITERRANEAN = "mediterranean"
    FERN = "fern"
    CACTUS = "cactus"
    # Outdoor presets — REQ-022 v2.5 §3.1
    OUTDOOR_ANNUAL_VEG = "outdoor_annual_veg"
    OUTDOOR_ANNUAL_ORNAMENTAL = "outdoor_annual_ornamental"
    OUTDOOR_PERENNIAL = "outdoor_perennial"
    FRUIT_TREE = "fruit_tree"
    BERRY_SHRUB = "berry_shrub"
    ROSE = "rose"
    FROST_TENDER_TUBER = "frost_tender_tuber"
    FROST_TENDER_CONTAINER = "frost_tender_container"
    WINTER_VEGETABLE = "winter_vegetable"
    SPRING_BULB = "spring_bulb"
    # Presets for the two seeded families no houseplant/outdoor preset fits (#1505)
    BROMELIAD = "bromeliad"
    AQUATIC = "aquatic"
    CUSTOM = "custom"


class ReminderType(StrEnum):
    WATERING = "watering"
    FERTILIZING = "fertilizing"
    REPOTTING = "repotting"
    PEST_CHECK = "pest_check"
    LOCATION_CHECK = "location_check"
    HUMIDITY_CHECK = "humidity_check"
    # REQ-022 v2.5 outdoor + overwintering reminder types §3.2
    DEADHEADING = "deadheading"
    TUBER_DIG = "tuber_dig"
    STORAGE_CHECK = "storage_check"
    SPRING_UNCOVER = "spring_uncover"
    WINTER_PROTECTION = "winter_protection"
    # REQ-047 §2.5 season-/dormancy-driven control reminders
    DORMANCY_HEALTH_CHECK = "dormancy_health_check"
    QUARTER_CLIMATE_CHECK = "quarter_climate_check"


# ── REQ-022 v2.5 Overwintering / Winter hardiness ──


class HardinessRating(StrEnum):
    """REQ-022 §OverwinteringProfile — overwintering strategy for a plant."""

    HARDY = "hardy"  # stays outdoors without protection
    NEEDS_PROTECTION = "needs_protection"  # fleece / mulch / earthing up
    FROST_FREE = "frost_free"  # move into a frost-free winter quarter (5-12 C)
    DIG_AND_STORE = "dig_and_store"  # dig tubers/bulbs up and store them


class WinterAction(StrEnum):
    """REQ-022 §OverwinteringProfile — concrete winter protection measure."""

    NONE = "none"
    MULCH = "mulch"
    FLEECE = "fleece"
    EARTH_UP = "earth_up"
    MOVE_INDOORS = "move_indoors"
    DIG_STORE = "dig_store"
    WRAP = "wrap"


class SpringAction(StrEnum):
    """REQ-022 §OverwinteringProfile — spring uncovering/reactivation action."""

    UNCOVER = "uncover"
    MOVE_OUTDOORS = "move_outdoors"
    REPLANT = "replant"
    PRUNE = "prune"
    HARDEN_OFF = "harden_off"


class TuberStatus(StrEnum):
    """REQ-022 §Knollen-/Zwiebel-Zyklus — tuber/bulb annual lifecycle status."""

    PLANTED = "planted"
    GROWING = "growing"
    DIG_PENDING = "dig_pending"
    DRYING = "drying"
    STORED = "stored"
    PRE_SPROUTING = "pre_sprouting"


class WinterQuarterLight(StrEnum):
    """REQ-022 §OverwinteringProfile — light level in the winter quarter."""

    BRIGHT = "bright"
    SEMI_BRIGHT = "semi_bright"
    DARK = "dark"


class WinterWatering(StrEnum):
    """REQ-022 §OverwinteringProfile — watering regime during overwintering."""

    NONE = "none"
    MINIMAL = "minimal"
    REDUCED = "reduced"
    NORMAL = "normal"


class WinterHardinessLight(StrEnum):
    """REQ-022 §Winterhärte-Ampel / REQ-039 — hardiness traffic light."""

    GREEN = "green"  # winter hardy in situ
    YELLOW = "yellow"  # needs protection in situ
    RED = "red"  # must be relocated / dug up


class SeasonPhase(StrEnum):
    """REQ-047 §2.2 — season state machine of an outdoor/greenhouse site.

    Directed cycle (one per ``season_year``):
    growing → pre_winter → winter_dormancy → pre_spring → growing.
    """

    GROWING = "growing"  # vegetation period — no winter activity
    PRE_WINTER = "pre_winter"  # winter approaching: preparation / action window
    WINTER_DORMANCY = "winter_dormancy"  # protected rest / in-situ dormancy (dormancy care mode)
    PRE_SPRING = "pre_spring"  # late winter / spring: reactivation window


class SeasonTriggerTier(StrEnum):
    """REQ-047 §1 — which cascade tier produced the current season state.

    Best-source-wins cascade: live weather → climatological (site frost dates) →
    calendar (hemisphere presets). Surfaced for UI transparency.
    """

    LIVE = "live"
    CLIMATOLOGICAL = "climatological"
    CALENDAR = "calendar"


class ConfirmAction(StrEnum):
    CONFIRMED = "confirmed"
    SNOOZED = "snoozed"
    SKIPPED = "skipped"


class WateringMethod(StrEnum):
    SOAK = "soak"
    DRENCH_AND_DRAIN = "drench_and_drain"
    TOP_WATER = "top_water"
    BOTTOM_WATER = "bottom_water"


# ── REQ-020 Onboarding ──


class ExperienceLevel(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    EXPERT = "expert"


class ModuleVisibilityState(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    # Note: 'default' is NOT stored — absence of a key means 'default'.


class StarterKitDifficulty(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


# ── Watering Schedule ──


class ScheduleMode(StrEnum):
    WEEKDAYS = "weekdays"
    INTERVAL = "interval"


# ── REQ-012 Import ──


class EntityType(StrEnum):
    SPECIES = "species"
    CULTIVAR = "cultivar"
    BOTANICAL_FAMILY = "botanical_family"


class DuplicateStrategy(StrEnum):
    SKIP = "skip"
    UPDATE = "update"
    FAIL = "fail"


class ImportJobStatus(StrEnum):
    UPLOADED = "uploaded"
    VALIDATING = "validating"
    PREVIEW_READY = "preview_ready"
    CONFIRMED = "confirmed"
    IMPORTING = "importing"
    COMPLETED = "completed"
    FAILED = "failed"


class RowStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    DUPLICATE = "duplicate"


# ── REQ-015 Calendar ──


class CalendarEventCategory(StrEnum):
    TRAINING = "training"
    PRUNING = "pruning"
    TRANSPLANTING = "transplanting"
    FEEDING = "feeding"
    IPM = "ipm"
    HARVEST = "harvest"
    MAINTENANCE = "maintenance"
    PHASE_TRANSITION = "phase_transition"
    TANK_MAINTENANCE = "tank_maintenance"
    WATERING_FORECAST = "watering_forecast"
    CUSTOM = "custom"


class CalendarEventSource(StrEnum):
    TASK = "task"
    PHASE_TRANSITION = "phase_transition"
    MAINTENANCE_LOG = "maintenance_log"
    WATERING = "watering"
    WATERING_FORECAST = "watering_forecast"


class AttachmentCategory(StrEnum):
    """NFR-013 §2.2 — logical category an attachment belongs to.

    Drives the storage key prefix and the DSGVO erasure scope mapping.
    """

    DIARY = "diary"
    IPM = "ipm"
    HARVEST = "harvest"
    POST_HARVEST = "post_harvest"
    TASK = "task"
    IMPORT = "import"
    EXPORT = "export"
    ID_RECOGNITION = "id_recognition"
    TENANT_EXPORT = "tenant_export"
    PLANT = "plant"
    # REQ-010 — user-contributed reference photos for a global pest (Phase 1:
    # tenant-private gallery; Phase 2 may promote selected images globally).
    PEST_REFERENCE = "pest_reference"
    # REQ-053 GP-FR-033 - the background picture (photo, sketch, aerial view) a garden plan is traced over.
    # One per site; never part of the plan's JSON export. An aerial view can reveal where someone lives,
    # so the EXIF strip applies and the erasure treats it like the other tenant-record photos.
    GARDEN_PLAN_UNDERLAY = "garden_plan_underlay"
    # REQ-053 GP-FR-051 (WP 8.18) - the photos of a bed (``Location.photo_refs``, ``cover_photo_ref``). A garden photo
    # can show people or a home, so the EXIF strip applies and the erasure treats it like the other tenant-record
    # photos; never part of the plan's JSON export.
    LOCATION = "location"


class PestImageStatus(StrEnum):
    """REQ-010 — lifecycle state of a user-contributed pest reference image.

    Phase 1 only ever uses ``PRIVATE`` (the image stays inside the contributing
    tenant). ``PROMOTED`` is reserved for the later global-curation phase, where
    an admin may surface a tenant image as a global reference — the model field
    exists now so no migration is needed when that phase ships.
    """

    PRIVATE = "private"
    PROMOTED = "promoted"


class PestFindingCategory(StrEnum):
    """REQ-044 §4.2 — what kind of thing a pest-detection finding represents.

    ``BENEFICIAL`` findings are never presented as a pest to fight (§9.1).
    ``UNKNOWN`` is the open-set reject/abstention class (WP-4.3 / WP-5).
    """

    PEST = "pest"
    BENEFICIAL = "beneficial"
    SYMPTOM = "symptom"
    UNKNOWN = "unknown"


class DiagnosisCategory(StrEnum):
    """REQ-038 — what kind of condition a CV disease-diagnosis class represents.

    ``DEFICIENCY`` has no REQ-010 stammdaten collection yet, so a deficiency
    finding keeps ``matched_disease_key``/``matched_pest_key`` null and is matched
    via REQ-036 symptom slugs instead. ``HEALTHY`` is the negative class.
    """

    DISEASE = "disease"
    DEFICIENCY = "deficiency"
    PEST = "pest"
    HEALTHY = "healthy"


class PestFindingMode(StrEnum):
    """REQ-044 — detection mode a finding originates from.

    ``DIRECT`` = the pest/beneficial itself is visible (Mode 1, with box).
    ``SYMPTOM`` = inferred from damage pattern without a visible insect (Mode 2).
    """

    DIRECT = "direct"
    SYMPTOM = "symptom"


class PestDetectionSource(StrEnum):
    """REQ-044 §5.1 — which backend produced a detection result."""

    CLOUD_KINDWISE = "cloud_kindwise"
    LOCAL_DETECTOR = "local_detector"
    LOCAL_SYMPTOM = "local_symptom"


class PestDetectionTrigger(StrEnum):
    """REQ-044 §5.1 — what initiated a detection."""

    USER_PHOTO = "user_photo"
    SCHEDULED = "scheduled"
    MANUAL = "manual"


class CaptureDevice(StrEnum):
    """Which physical device produced an image (#1137).

    A third axis, orthogonal to the two that already exist:
    :class:`PestDetectionSource` says which *engine* produced a result and
    :class:`PestDetectionTrigger` says what *initiated* the detection. Neither can
    express "captured with a USB microscope", and that distinction is not
    cosmetic — a microscope frame is millimetres away under a ring light at high
    magnification, a phone frame is a whole leaf at arm's length in ambient light.
    They favour opposite detection modes.

    **Declared by the client, never inferred.** EXIF is stripped before processing
    (twice, for cloud transmission), so any device hint the file carried is gone by
    the time the backend sees it: if the client does not state the provenance, it
    is lost permanently rather than merely unread.

    **Untrusted metadata.** It exists for HITL feedback quality and per-source
    accuracy analysis. It must never become an authorization, routing or safety
    input — a wrong value may skew a statistic, and must not be able to do more.
    """

    UNKNOWN = "unknown"
    PHONE_CAMERA = "phone_camera"
    USB_MICROSCOPE = "usb_microscope"
    WEBCAM = "webcam"
    FILE_UPLOAD = "file_upload"


# ── REQ-026 Aquaponics ──────────────────────────────────────────────────


class AquaponicSystemType(StrEnum):
    """REQ-026 §3 — coupled fish/plant loop configuration."""

    MEDIA_BED = "media_bed"  # clay-pebble grow bed (integrated biofilter)
    DWC = "dwc"  # deep water culture
    NFT = "nft"  # nutrient film technique
    HYBRID = "hybrid"  # media bed combined with DWC/NFT
    WICKING_BED = "wicking_bed"  # wicking irrigation from reservoir


class CyclingStatus(StrEnum):
    """REQ-026 §3 — biofilter nitrification maturity state."""

    NEW = "new"  # freshly filled, no bacteria
    CYCLING = "cycling"  # colonisation in progress, ammonia/nitrite spikes
    CYCLED = "cycled"  # stable nitrification
    DORMANT = "dormant"  # winter dormancy below 10 C


class TemperatureZone(StrEnum):
    """REQ-026 §3 — fish/plant temperature compatibility band."""

    COLDWATER = "coldwater"  # 8-18 C
    TEMPERATE = "temperate"  # 18-24 C
    WARMWATER = "warmwater"  # 24-30 C


class BiofilterType(StrEnum):
    """REQ-026 §3 — nitrification filter media type."""

    MEDIA_BED_INTEGRATED = "media_bed_integrated"  # clay pebbles as biofilter
    MBBR = "mbbr"  # moving bed biofilm reactor (K1)
    TRICKLE = "trickle"  # trickle filter (lava, bioballs)
    FLUIDIZED_BED = "fluidized_bed"  # fluidized sand bed


class ClarifierType(StrEnum):
    """REQ-026 §3 — solids separation device type."""

    SWIRL = "swirl"
    SETTLING = "settling"
    DRUM = "drum"
    SCREEN = "screen"


class FishFeedType(StrEnum):
    """REQ-026 §3 — physical form of the fish feed used in a feeding event."""

    PELLET = "pellet"
    FLAKE = "flake"
    LIVE = "live"
    FROZEN = "frozen"
    PASTE = "paste"


class FishFeedingResponse(StrEnum):
    """REQ-026 §3 — observed feeding behaviour (refused is a health warning)."""

    EAGER = "eager"
    NORMAL = "normal"
    REDUCED = "reduced"
    REFUSED = "refused"


class FishFeedCategory(StrEnum):
    """REQ-026 §3 — trophic category of a fish species (drives protein default)."""

    CARNIVORE = "carnivore"
    OMNIVORE = "omnivore"
    HERBIVORE = "herbivore"


class AquaponicSupplementType(StrEnum):
    """REQ-026 §3 — fish-safe nutrient supplements allowed in aquaponics."""

    FE_DTPA = "fe_dtpa"  # iron chelate, stable up to pH 7.5
    FE_EDDHA = "fe_eddha"  # iron chelate, stable up to pH 9.0
    KOH = "koh"  # potassium hydroxide (K + pH up)
    K2CO3 = "k2co3"  # potassium carbonate (K + pH up)
    CA_OH_2 = "ca_oh_2"  # calcium hydroxide (Ca + pH up)
    MGSO4 = "mgso4"  # epsom salt (Mg, pH neutral)
    MNSO4 = "mnso4"  # manganese sulfate
    H3BO3 = "h3bo3"  # boric acid (narrow toxicity window)
    ZNSO4 = "znso4"  # zinc sulfate (narrow toxicity window)


class WaterTestSource(StrEnum):
    """REQ-026 §2 — provenance of a water-test measurement."""

    MANUAL = "manual"
    SENSOR = "sensor"
    TEST_KIT = "test_kit"


class TankRole(StrEnum):
    """REQ-026 §2 — role a tank plays inside an aquaponic system."""

    FISH_TANK = "fish_tank"
    BIOFILTER = "biofilter"
    SUMP = "sump"
    CLARIFIER = "clarifier"
    MINERALIZATION = "mineralization"
    GROWBED_RESERVOIR = "growbed_reservoir"


class PestDetectionNextStep(StrEnum):
    """REQ-044 §5.1 — suggested follow-up. Never an automatic treatment (§0)."""

    IPM_INSPECTION = "ipm_inspection"
    NONE = "none"


# ── REQ-018 Environment control / actuator system ──────────────────────


class ActuatorType(StrEnum):
    """REQ-018 §3 — controllable device category (19 types)."""

    LIGHT = "light"
    EXHAUST_FAN = "exhaust_fan"
    CIRCULATION_FAN = "circulation_fan"
    HEATER = "heater"
    COOLER = "cooler"
    HUMIDIFIER = "humidifier"
    DEHUMIDIFIER = "dehumidifier"
    CO2_DOSER = "co2_doser"
    IRRIGATION_VALVE = "irrigation_valve"
    PUMP = "pump"
    DOSING_PUMP = "dosing_pump"
    CHILLER = "chiller"
    AIR_PUMP = "air_pump"
    UV_STERILIZER = "uv_sterilizer"
    SHADE_SCREEN = "shade_screen"
    ROOF_VENT = "roof_vent"
    ENERGY_SCREEN = "energy_screen"
    FOGGER = "fogger"
    GENERIC_SWITCH = "generic_switch"


class ActuatorCapability(StrEnum):
    """REQ-018 §3 — capability an actuator exposes."""

    ON_OFF = "on_off"
    DIMMABLE = "dimmable"
    SPEED_CONTROL = "speed_control"
    TEMPERATURE_SETPOINT = "temperature_setpoint"
    TIMER = "timer"
    SPECTRUM_CONTROL = "spectrum_control"
    VOLUME_DOSING = "volume_dosing"


class ActuatorProtocol(StrEnum):
    """REQ-018 §1 — transport used to reach the physical device."""

    HOME_ASSISTANT = "home_assistant"
    MQTT = "mqtt"
    MANUAL = "manual"


class ScheduleType(StrEnum):
    """REQ-018 §2 — recurrence model of a control schedule."""

    DAILY = "daily"
    WEEKLY = "weekly"
    INTERVAL = "interval"
    SUNRISE_SUNSET = "sunrise_sunset"


class RuleType(StrEnum):
    """REQ-018 §2 — automation-rule evaluation model."""

    THRESHOLD = "threshold"
    RANGE = "range"
    DELTA = "delta"
    COMPOUND = "compound"


class ConditionOperator(StrEnum):
    """REQ-018 §3 — comparison operator of a rule condition."""

    GT = "gt"
    LT = "lt"
    GTE = "gte"
    LTE = "lte"
    BETWEEN = "between"
    OUTSIDE = "outside"


class ActionCommand(StrEnum):
    """REQ-018 §3 — command issued when a rule fires."""

    TURN_ON = "turn_on"
    TURN_OFF = "turn_off"
    SET_VALUE = "set_value"
    INCREASE = "increase"
    DECREASE = "decrease"


class ControlEventSource(StrEnum):
    """REQ-018 §2 — origin of a logged control action."""

    SCHEDULE = "schedule"
    RULE = "rule"
    PHASE_CHANGE = "phase_change"
    MANUAL = "manual"
    SAFETY = "safety"
    FALLBACK_TASK = "fallback_task"


class EmergencyStopScenario(StrEnum):
    """REQ-018 §1 — predefined emergency-stop scenario."""

    WATER_LEAK = "water_leak"
    CO2_LEAK = "co2_leak"
    FIRE_ALARM = "fire_alarm"


class EquipmentType(StrEnum):
    """REQ-016 §3.1 — type of an operating resource (equipment)."""

    TOOL = "tool"
    CONSUMABLE = "consumable"
    SENSOR = "sensor"
    LIGHTING = "lighting"
    PUMP = "pump"
    FILTER = "filter"
    CONTAINER = "container"
    CLEANING_AGENT = "cleaning_agent"
    OTHER = "other"


class EquipmentStatus(StrEnum):
    """REQ-016 §3.1 — lifecycle status of an equipment item."""

    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    STORED = "stored"
    DEFECTIVE = "defective"
    RETIRED = "retired"


class StockTransactionType(StrEnum):
    """REQ-016 §3.1 — kind of an InvenTree stock adjustment."""

    REMOVE = "remove"
    ADD = "add"
    COUNT = "count"


class StockTransactionStatus(StrEnum):
    """REQ-016 §3.1 — sync status of a stock transaction."""

    PENDING = "pending"
    SYNCED = "synced"
    FAILED = "failed"


class LinkableEntityCollection(StrEnum):
    """REQ-016 §3.2 — collections that may be linked to an InvenTree part.

    Mirrors the ``has_inventree_ref`` graph edge domain
    (``fertilizers | tanks | equipment → inventree_references``). Constraining the
    reference-link request to this allowlist (SEC/IT-003) prevents an arbitrary
    collection name from being pointed at InvenTree; a value outside the allowlist
    is rejected with HTTP 422.
    """

    FERTILIZERS = "fertilizers"
    TANKS = "tanks"
    EQUIPMENT = "equipment"


# ── REQ-033 MCP server (Model Context Protocol) ──────────────────────────────
class McpPermission(StrEnum):
    """The three MCP tool-permission classes (REQ-033 §4.4).

    Assigned to a service account *indirectly* through its tenant role: a
    read-only diagnose bot is a ``viewer``, a day-to-day bot is a ``grower`` and a
    one-off onboarding agent is an ``admin``. ``mcp.setup`` is the most
    destructive class (site/location deletion) and is therefore admin-only, so a
    diary bot can never delete a location — not even through a macro tool
    (AC-S6).
    """

    READ = "mcp.read"
    WRITE = "mcp.write"
    SETUP = "mcp.setup"


class McpToolStatus(StrEnum):
    """Audit-log outcome of a single MCP tool invocation (REQ-033 §3, §4.6)."""

    OK = "ok"
    DENIED = "denied"
    ERROR = "error"
    DRY_RUN = "dry_run"


class SecurityAuditAction(StrEnum):
    """What a persistent security-audit row records (MT-014, #2111, NFR-011 R-38)."""

    MEMBERSHIP_ADDED = "membership_added"
    MEMBERSHIP_ROLE_CHANGED = "membership_role_changed"
    MEMBERSHIP_SCOPES_CHANGED = "membership_scopes_changed"
    MEMBERSHIP_REMOVED = "membership_removed"
    MEMBERSHIP_LEFT = "membership_left"
    #: #2137 — a service account's API key was replaced; the previous keys were revoked or given an end.
    SERVICE_ACCOUNT_KEY_ROTATED = "service_account_key_rotated"
    # #2111 — a platform admin changed a trust flag of an account (``UserService.admin_update_user``).
    # One row per flag that really changed; the row names the account, no tenant.
    ACCOUNT_DEACTIVATED = "account_deactivated"
    ACCOUNT_REACTIVATED = "account_reactivated"
    ACCOUNT_EMAIL_VERIFIED = "account_email_verified"
    ACCOUNT_EMAIL_UNVERIFIED = "account_email_unverified"
    # #2111 — the lifecycle of a whole tenant: suspended or reactivated by a platform admin
    # (``TenantService.admin_update_tenant``), its deletion accepted or withdrawn
    # (``TenantService.delete_tenant`` / ``cancel_tenant_erasure``). The row names the tenant, no target account.
    TENANT_SUSPENDED = "tenant_suspended"
    TENANT_REACTIVATED = "tenant_reactivated"
    TENANT_DELETION_REQUESTED = "tenant_deletion_requested"
    TENANT_DELETION_CANCELLED = "tenant_deletion_cancelled"
    # REQ-056 §7.6 (#2142) — the plan catalogue: a tenant was given another plan (``old_plan_key`` →
    # ``plan_key``), or a plan was created, changed (``changed_fields`` names what, never the values of
    # other fields) or deleted. A plan row names no tenant; a tenant's plan row names no target account.
    TENANT_PLAN_CHANGED = "tenant_plan_changed"
    PLAN_CREATED = "plan_created"
    PLAN_CHANGED = "plan_changed"
    PLAN_DELETED = "plan_deleted"
    # REQ-056 §8 / §12.4 (#2138) — a tenant export was requested (by its management or a platform admin)
    # and a platform admin imported an archive as a new tenant. The rows name the tenant, no target account.
    TENANT_EXPORT_REQUESTED = "tenant_export_requested"
    TENANT_EXPORT_DOWNLOADED = "tenant_export_downloaded"
    TENANT_IMPORT_REQUESTED = "tenant_import_requested"
    TENANT_IMPORTED = "tenant_imported"
    # REQ-027 §7a.2 (#1855) — after the switch from light to full mode an account took the light-mode
    # system tenant over: the row names the tenant and the account that now owns it.
    TENANT_TAKEN_OVER = "tenant_taken_over"
    # REQ-055 §9.5 (F-42) — a platform admin blocked a plant profile or lifted the block. The row names the garden and
    # the profile, with a reason from a fixed list.
    PLANT_PROFILE_BLOCKED = "plant_profile_blocked"
    PLANT_PROFILE_RELEASED = "plant_profile_released"
    # #1855 SEC-005 — the decision itself: who accepted or declined the take-over of which tenant and whether
    # it made them the first platform admin (``platform_admin_granted``); a decision undone after a failure.
    TAKEOVER_ACCEPTED = "takeover_accepted"
    TAKEOVER_DECLINED = "takeover_declined"
    TAKEOVER_REVERTED = "takeover_reverted"
    # #1855 R2 review — a refused decision (API key, not eligible, nothing open, claimed by another) and a
    # failed decision whose writes could not be undone (``reason``; the receipt is kept on the take-over).
    TAKEOVER_REFUSED = "takeover_refused"
    TAKEOVER_UNDO_FAILED = "takeover_undo_failed"
    # #1855 SEC-005 — one aggregate row per start that sealed the light-mode system account in full mode:
    # how many API keys, sessions and calendar feeds it revoked (``revoked_counts``).
    SYSTEM_ACCOUNT_SEALED = "system_account_sealed"


class SecurityAuditVia(StrEnum):
    """The door a recorded change came through - who acted in what capacity."""

    PLATFORM_ADMIN = "platform_admin"
    TENANT_ADMIN = "tenant_admin"
    INVITATION = "invitation"
    SELF = "self"
    REGISTRATION = "registration"
    TENANT_CREATION = "tenant_creation"
    #: The account erasure of a tenant's last ``management`` holder handed the scope to the
    #: longest-serving remaining ``lead`` (MT-038, #2134).
    ACCOUNT_ERASURE = "account_erasure"
    #: A new account's first sign-in through an OIDC provider with ``default_tenant_key`` placed
    #: it in that tenant (REQ-024 AK-09, #2182). The platform admin who configured it is the decision.
    OIDC_AUTO_JOIN = "oidc_auto_join"
    #: REQ-027 §7a (#1855): the backend start found the deployment mode switched and sealed or restored
    #: the light-mode system account. No person acted; the row names the system account as actor.
    MODE_SWITCH = "mode_switch"
    #: REQ-027 §7a.2 (#1855): the first account of a full-mode instance took the light-mode data over
    #: (or declined it) through ``POST /system/takeover``.
    LIGHT_MODE_TAKEOVER = "light_mode_takeover"


class GeometryKind(StrEnum):
    """Shape of a garden-plan geometry (REQ-053 §20.1, GP-FR-005).

    Area shapes (``rect``, ``circle``, ``polygon``) carry an ``area_m2``; line
    objects (``polyline``) and positions (``point``) do not.
    """

    RECT = "rect"
    CIRCLE = "circle"
    POLYGON = "polygon"
    POLYLINE = "polyline"
    POINT = "point"


class GeometrySource(StrEnum):
    """Where a slot's geometry came from (REQ-053 §20.5, R-08).

    ``migrated_grid`` marks a point migration M1 (v0093) derived from the legacy
    ``(row, col)`` grid cell — removed in WP 1.5 (#2324) — with the ``pitch_m``
    assumption; the editor shows
    it as *estimated* until the location is saved once. ``season_copy`` marks a slot the
    "new season from the previous year" action re-created from an archived slot of that
    year (GP-FR-171, WP 7.16). Additive — a stored value is never retired (M-9).
    """

    EDITOR = "editor"
    LAYOUT = "layout"
    MIGRATED_GRID = "migrated_grid"
    SEASON_COPY = "season_copy"


class SlotRole(StrEnum):
    """What a slot's geometry stands for (REQ-053 §20.5).

    ``position`` is a single plant place (``point``), ``row`` a sowing row
    (``polyline``), ``zone`` a broadcast-sown area (``polygon``).
    """

    POSITION = "position"
    ROW = "row"
    ZONE = "zone"


class BedStatus(StrEnum):
    """Lifecycle of a bed location (REQ-053 §7.4, W-014); ``active`` is the default."""

    PLANNED = "planned"
    ACTIVE = "active"
    RETIRED = "retired"


class SunExposure(StrEnum):
    """Coarse sun exposure of a location (REQ-053 §10.1, GP-FR-157).

    Five values so that the scale matches ``Species.shade_tolerance`` (O-16);
    ``unknown`` is the default for a location nobody has classified yet.
    """

    FULL_SUN = "full_sun"
    PARTIAL_SHADE = "partial_shade"
    SHADE = "shade"
    DEEP_SHADE = "deep_shade"
    UNKNOWN = "unknown"


class SunWindow(StrEnum):
    """When the direct sun reaches a bed (REQ-053 §10.2, GP-FR-158)."""

    MORNING = "morning"
    MIDDAY = "midday"
    AFTERNOON = "afternoon"
    ALL_DAY = "all_day"
    MIXED = "mixed"
    UNKNOWN = "unknown"


class SunProfileSource(StrEnum):
    """Where a sun profile comes from (§10.2); ``computed`` arrives with the shading work of §29."""

    MANUAL = "manual"
    COMPUTED = "computed"


class FrostRisk(StrEnum):
    """Frost risk of one bed (REQ-053 §10.2, GP-FR-162); replaces the boolean ``Location.frost_exposed``."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    UNKNOWN = "unknown"


class HeatRetention(StrEnum):
    """Stored heat at a bed: a wall or a building gives it back at night (REQ-053 §10.2)."""

    NONE = "none"
    WALL = "wall"
    BUILDING = "building"
    UNKNOWN = "unknown"


class WindExposure(StrEnum):
    """Wind load on a bed (REQ-053 §10.2, GP-FR-163); entered by hand, nothing is derived yet."""

    SHELTERED = "sheltered"
    NORMAL = "normal"
    EXPOSED = "exposed"
    UNKNOWN = "unknown"


class AccessSide(StrEnum):
    """Side of a bed from which it is tended (REQ-053 §10.2)."""

    NORTH = "N"
    EAST = "E"
    SOUTH = "S"
    WEST = "W"


class SiteFlag(StrEnum):
    """Competition hints for a bed under woody plants (REQ-053 §10.2, GP-FR-165); no calculation."""

    ROOT_COMPETITION = "root_competition"
    ALLELOPATHY_RISK = "allelopathy_risk"


class SiteFit(StrEnum):
    """Traffic light of a bed against a species' light requirement (REQ-053 GP-FR-160)."""

    OK = "ok"
    MARGINAL = "marginal"
    POOR = "poor"
    UNKNOWN = "unknown"


class GrowingMediumKind(StrEnum):
    """What fills a bed (REQ-053 §15.1, K-002) — one of three soil axes."""

    NATIVE_SOIL = "native_soil"
    RAISED_BED_MIX = "raised_bed_mix"
    POTTING_MIX = "potting_mix"
    MINERAL_SUBSTRATE = "mineral_substrate"
    OTHER = "other"


class SoilTexture(StrEnum):
    """Grain-size class of a bed's soil (REQ-053 §15.1, K-002)."""

    SAND = "sand"
    LOAMY_SAND = "loamy_sand"
    SANDY_LOAM = "sandy_loam"
    LOAM = "loam"
    SILT_LOAM = "silt_loam"
    CLAY_LOAM = "clay_loam"
    CLAY = "clay"
    UNKNOWN = "unknown"


class SoilDrainage(StrEnum):
    """How well a bed drains (REQ-053 §15.1)."""

    POOR = "poor"
    MODERATE = "moderate"
    GOOD = "good"
    UNKNOWN = "unknown"


class SiteWaterRegime(StrEnum):
    """Site-level moisture class of a bed — a site description, not a sensor state (REQ-053 §15.1, H-002)."""

    DRY = "dry"
    FRESH = "fresh"
    MOIST = "moist"
    WET = "wet"
    UNKNOWN = "unknown"


class SoilConditionFlag(StrEnum):
    """Observed soil condition of a bed (REQ-053 §15.1 ``conditions[]``)."""

    COMPACTED = "compacted"
    DEPLETED = "depleted"
    WATERLOGGED = "waterlogged"
    CRUSTING = "crusting"
    STONY = "stony"


class PhMethod(StrEnum):
    """How a stored soil pH was measured (REQ-053 §15.1)."""

    CACL2 = "cacl2"
    H2O = "h2o"
    PROBE_UNKNOWN = "probe_unknown"


class EcMethod(StrEnum):
    """How a stored soil electrical conductivity was measured (REQ-053 §15.1, U-002).

    A conductivity is only readable with its extraction method: salt thresholds hold for the saturated paste (ECe),
    hobby values are mostly 1:2, 1:5 or a probe, and no lossless conversion exists. ``unknown`` is comparable with
    nothing, not even with itself across measurements.
    """

    SATURATED_PASTE = "saturated_paste"
    RATIO_1_2 = "ratio_1_2"
    RATIO_1_5 = "ratio_1_5"
    SENSOR = "sensor"
    UNKNOWN = "unknown"


class StoneContentClass(StrEnum):
    """How stony a bed is (REQ-053 §15.1 v2 field; stored as stated, never derived)."""

    NONE = "none"
    FEW = "few"
    MANY = "many"
    UNKNOWN = "unknown"


class GardenObjectType(StrEnum):
    """Class of a non-plantable plan object (REQ-053 §20.4, §9.5, §9.8).

    The outdoor classes come from §9.5, the indoor classes (``window``, ``door``,
    ``furniture``, ``lamp``) from §9.8, ``text_label`` from GP-UX-071 (a caption, no
    physical object). The value selects the ``props`` model of a
    :class:`~app.domain.models.garden_object.GardenObject`. Additive (M-9).
    """

    PATH = "path"
    LAWN = "lawn"
    TREE = "tree"
    SHRUB = "shrub"
    BUILDING = "building"
    WALL = "wall"
    FENCE = "fence"
    TRELLIS = "trellis"
    WATER_SOURCE = "water_source"
    COMPOST = "compost"
    STORAGE = "storage"
    OTHER = "other"
    WINDOW = "window"
    DOOR = "door"
    FURNITURE = "furniture"
    LAMP = "lamp"
    #: A free caption on the plan (GP-UX-071, #2913): its text is ``label``, its box the rect geometry. Not a physical
    #: object - no height, no shade, no task, no legend entry.
    TEXT_LABEL = "text_label"


class WaterSourceKind(StrEnum):
    """Kind of a ``water_source`` garden object (REQ-053 §9.5)."""

    TAP = "tap"
    RAIN_BARREL = "rain_barrel"
    WELL = "well"
    POND = "pond"
    CISTERN = "cistern"
    HOSE_REEL = "hose_reel"


class IrrigationZoneType(StrEnum):
    """How the beds of an irrigation zone are watered (REQ-053 §14.1, §20.11). Additive (M-9).

    A separate value set from :class:`IrrigationSystem` (a bed's own property, §14.1): the zone groups
    beds for one watering round, the bed keeps how it is equipped. Only ``manual`` and ``drip`` occur in
    both; the conflict hint between the two (GP-FR-119) is WP 7.5.
    """

    MANUAL = "manual"
    DRIP = "drip"
    SPRINKLER = "sprinkler"
    SOAKER_HOSE = "soaker_hose"
    SUB_IRRIGATION = "sub_irrigation"


class CareEventAllocation(StrEnum):
    """How the quantity of a care event came about (REQ-053 GP-FR-117, WP 7.3). Additive (M-9).

    ``measured`` is the default: the person measured what this bed received. ``by_area``, ``equal`` and
    ``by_demand`` mark a quantity that a zone round divided over its beds - an allocated value is never shown as a
    measured one. ``by_demand`` (WP 9.13, #2753) divides by each bed's REQ-037 net demand of the round's day.
    """

    MEASURED = "measured"
    BY_AREA = "by_area"
    EQUAL = "equal"
    BY_DEMAND = "by_demand"


class FlowRateSource(StrEnum):
    """Where an irrigation zone's flow rate comes from (REQ-053 §14.1, O-13). Additive (M-9).

    ``ha_entity`` is written from WP 7.4 on (SR-014: Technik scope, granted entity); until then only
    ``manual`` is accepted.
    """

    MANUAL = "manual"
    HA_ENTITY = "ha_entity"


class PhotoperiodSource(StrEnum):
    """Where a requirement profile's ``photoperiod_hours`` came from (REQ-003, REQ-053 §9.2a, #2857). Additive (M-9).

    ``sourced``: the value comes from a Steckbrief / species seed profile, or a person entered it in the profile
    editor. ``generated``: the resource-profile generator took it from its phase-name table (one table for every
    species). ``default``: nobody chose it - the generator found no value for the phase and the model fallback
    (18.0 h) stands. A stored profile without the field predates this provenance; its origin is unknown. Only a
    ``sourced`` value is a statement about the plant: the tent rule (V-23) groups no other value.
    """

    SOURCED = "sourced"
    GENERATED = "generated"
    DEFAULT = "default"


class PathSurface(StrEnum):
    """Surface of a ``path`` garden object (REQ-053 §20.4)."""

    GRAVEL = "gravel"
    PAVING = "paving"
    BARK = "bark"
    GRASS = "grass"
    OTHER = "other"


class FoliageType(StrEnum):
    """Foliage of a ``tree`` garden object — the shade preparation of §29 (REQ-053 §9.5)."""

    DECIDUOUS = "deciduous"
    EVERGREEN = "evergreen"


class ObstacleOpacity(StrEnum):
    """How much a wall, fence or shrub blocks light and wind (REQ-053 §9.5, GP-FR-163)."""

    OPAQUE = "opaque"
    SEMI = "semi"
    OPEN = "open"


class WindowGlazing(StrEnum):
    """Glazing of a ``window`` garden object (REQ-053 §9.8)."""

    SINGLE = "single"
    DOUBLE = "double"
    UNKNOWN = "unknown"


class LampKind(StrEnum):
    """Kind of a ``lamp`` garden object (REQ-053 §9.8)."""

    GROW_LIGHT = "grow_light"
    CEILING = "ceiling"
    FLOOR = "floor"


class WeatherFetchTrigger(StrEnum):
    """What started a weather fetch run (REQ-046 §3.6a, #2934)."""

    SCHEDULED = "scheduled"
    MANUAL = "manual"


CATEGORY_COLORS: dict[CalendarEventCategory, str] = {
    CalendarEventCategory.TRAINING: "#4CAF50",
    CalendarEventCategory.PRUNING: "#8BC34A",
    CalendarEventCategory.TRANSPLANTING: "#795548",
    CalendarEventCategory.FEEDING: "#2196F3",
    CalendarEventCategory.IPM: "#FF9800",
    CalendarEventCategory.HARVEST: "#F44336",
    CalendarEventCategory.MAINTENANCE: "#9E9E9E",
    CalendarEventCategory.PHASE_TRANSITION: "#9C27B0",
    CalendarEventCategory.TANK_MAINTENANCE: "#00BCD4",
    CalendarEventCategory.WATERING_FORECAST: "#42A5F5",
    CalendarEventCategory.CUSTOM: "#607D8B",
}


# ── REQ-055 plant events ──


class PlantEventType(StrEnum):
    """REQ-055 §11.2 — what a plant event says happened. Only the types an existing source can produce (wave 1)."""

    PLANTED = "planted"
    PHASE_CHANGED = "phase_changed"
    WATERED = "watered"
    FERTILIZED = "fertilized"
    CARE_DONE = "care_done"
    REPOTTED = "repotted"
    PRUNED = "pruned"
    MOVED = "moved"
    NEW_LEAF = "new_leaf"
    FLOWER = "flower"
    FRUIT = "fruit"
    RECOVERED = "recovered"
    MILESTONE = "milestone"
    MEASUREMENT = "measurement"
    PHOTO_ADDED = "photo_added"
    JOURNAL_ENTRY = "journal_entry"
    PROBLEM_NOTED = "problem_noted"
    PEST_DETECTED = "pest_detected"
    DISEASE_DETECTED = "disease_detected"
    TREATMENT_APPLIED = "treatment_applied"
    HARVESTED = "harvested"
    PROPAGATED = "propagated"
    REMOVED = "removed"


class PhaseEventLabel(StrEnum):
    """REQ-055 PS-EVT-019 — how a phase change reads when its target phase has a name people use."""

    GERMINATED = "germinated"
    FLOWERING_STARTED = "flowering_started"


class EventOrigin(StrEnum):
    """REQ-055 §11.3 — who or what caused the event; ``UNKNOWN`` when the source does not say (never guessed)."""

    USER = "user"
    SYSTEM = "system"
    SENSOR = "sensor"
    HOME_ASSISTANT = "home_assistant"
    AUTOMATION = "automation"
    AI = "ai"
    IMPORT = "import"
    BACKFILL = "backfill"
    UNKNOWN = "unknown"


class EventActorKind(StrEnum):
    """REQ-055 §11.1 — ``actor.kind`` of a plant event."""

    USER = "user"
    SYSTEM = "system"
    SENSOR = "sensor"
    INTEGRATION = "integration"
    AI = "ai"
    IMPORT = "import"
    UNKNOWN = "unknown"


class EventVisibility(StrEnum):
    """REQ-055 §11.1 — who may see an event; everything starts ``INTERNAL``."""

    INTERNAL = "internal"
    #: Stored, and of effect with a linked account (R-25); until then like ``INTERNAL``.
    FOLLOWERS = "followers"
    PUBLIC = "public"


class EventMode(StrEnum):
    """REQ-055 §12.2 — what a profile tells by itself of one kind of event. "Once a week" follows with F-51."""

    NONE = "none"
    REVIEW = "review"
    AUTO = "auto"


class EventHiddenReason(StrEnum):
    """REQ-055 §10.1 — why an event that may be seen by everybody is not on the profile."""

    #: There is no profile, or nobody outside the garden sees it.
    PROFILE = "profile"
    #: The profile does not say since when, or until when, the plant was there, and this event would (PS-PRI-003).
    DATE = "date"
    #: It was recorded while the profile was paused, blocked or in the archive: it waits until somebody releases it.
    WAITING = "waiting"


class PropagationRole(StrEnum):
    """REQ-055 — which side of a propagation the plant of the event is on."""

    PARENT = "parent"
    CHILD = "child"


class SharedCatalogue(StrEnum):
    """F-55 (#3393) — the catalogues whose shared rows have a natural key (``NATURAL_KEYS``), by collection name."""

    CULTIVARS = "cultivars"
    SUBSTRATES = "substrates"
    PHASE_SEQUENCES = "phase_sequences"
    PHASE_SEQUENCE_ENTRIES = "phase_sequence_entries"
    LIFECYCLE_CONFIGS = "lifecycle_configs"
    GROWTH_PHASES = "growth_phases"
    NUTRIENT_PLANS = "nutrient_plans"
    WORKFLOW_PHASES = "workflow_phases"
    TASK_TEMPLATES = "task_templates"


class IdentityStatus(StrEnum):
    """REQ-055 §9.5 — the life of a plant profile. ``DELETED`` is a tombstone that only blocks its addresses."""

    ACTIVE = "active"
    PAUSED = "paused"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"
    DELETED = "deleted"


class IdentityStatusReason(StrEnum):
    """Why a plant profile has its status; ``OPERATOR`` is the platform's block."""

    USER = "user"
    PLANT_REMOVED = "plant_removed"
    OPERATOR = "operator"


class IdentityVisibility(StrEnum):
    """REQ-055 §17.1 — who may see a plant profile; every profile starts ``INTERNAL``."""

    INTERNAL = "internal"
    UNLISTED = "unlisted"
    PUBLIC = "public"


class VisibilityRestriction(StrEnum):
    """Why a plant profile cannot be seen outside its garden, whatever level was chosen."""

    REGULATED_SPECIES = "regulated_species"
    PUBLIC_PROFILES_DISABLED = "public_profiles_disabled"
    #: The level was chosen before the operator last turned public profiles on; choosing it again ends this.
    NOT_CONFIRMED = "not_confirmed"
    #: Before there is a profile: a deleted one of this plant was blocked, and a new one starts blocked. A profile that
    #: exists says it with its status instead.
    OPERATOR_BLOCKED = "operator_blocked"


class TextHint(StrEnum):
    """REQ-055 PS-SOC-072 — what a text other people will read may contain without its author meaning it."""

    ADDRESS = "address"
    PERSON_NAME = "person_name"
    OUTSIDE_LINK = "outside_link"
    BLOCKED_TERM = "blocked_term"


class PreviewHiddenReason(StrEnum):
    """Why the public page of a plant profile would show nothing."""

    INTERNAL = "internal"
    SUSPENDED = "suspended"
    REGULATED_SPECIES = "regulated_species"


class ProfileReportReason(StrEnum):
    """REQ-055 PS-SOC-064 — what is wrong with a public plant profile, in the words of the report form."""

    ILLEGAL_CONTENT = "illegal_content"
    PERSONAL_DATA = "personal_data"
    HARASSMENT = "harassment"
    SPAM = "spam"
    COPYRIGHT = "copyright"
    OTHER = "other"


class ProfileBlockReason(StrEnum):
    """REQ-055 PS-NFR-045 — why the operator blocks a plant profile."""

    ILLEGAL_CONTENT = "illegal_content"
    PERSONAL_DATA = "personal_data"
    HARASSMENT = "harassment"
    SPAM = "spam"
    COPYRIGHT = "copyright"
    OTHER = "other"


class ProfileReleaseReason(StrEnum):
    """REQ-055 PS-NFR-045 — why the operator lifts the block of a plant profile."""

    RESOLVED = "resolved"
    MISTAKE = "mistake"
    OTHER = "other"


class SlugEntryMode(StrEnum):
    """REQ-055 PS-PI-011 — what an earlier address of a plant profile does until it is free again."""

    REDIRECT = "redirect"
    BLOCKED = "blocked"


class OldSlugMode(StrEnum):
    """REQ-055 PS-PI-016 — what a change of address does with the old one."""

    REDIRECT = "redirect"
    INVALIDATE = "invalidate"


class PersonalityPreset(StrEnum):
    """REQ-055 PS-AI-001 — how a plant profile talks: as the plant itself, or about it. More with their templates."""

    FRIENDLY = "friendly"
    MINIMALIST = "minimalist"


class LocationDisclosure(StrEnum):
    """REQ-055 §9.2 — how closely a plant profile says where the plant lives."""

    NONE = "none"
    COUNTRY = "country"
    REGION = "region"
    CITY = "city"


class DatePrecision(StrEnum):
    """REQ-055 §9.2 — how exactly the "since" date of a plant profile is meant."""

    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class SocialAuditAction(StrEnum):
    """REQ-055 §22.8 — what a row of ``social_audit_events`` records."""

    IDENTITY_CREATED = "identity.created"
    IDENTITY_CHANGED = "identity.changed"
    IDENTITY_STATUS_CHANGED = "identity.status_changed"
    IDENTITY_DELETED = "identity.deleted"
    IDENTITY_LINK_ROTATED = "identity.link_rotated"
    #: ``details.fields`` names the kinds of event whose rule changed.
    POLICY_CHANGED = "policy.changed"
    #: The platform admin blocked a profile or lifted the block; ``details.operator_reason`` says why.
    OPERATOR_SUSPEND = "operator.suspend"
    CONNECTION_CREATED = "connection.created"
    CONNECTION_PAUSED = "connection.paused"
    CONNECTION_RESUMED = "connection.resumed"
    CONNECTION_REVOKED = "connection.revoked"


class SocialConnectionScope(StrEnum):
    """REQ-055 §12.1 — whose account it is: one plant's, or the whole garden's."""

    IDENTITY = "identity"
    TENANT = "tenant"


class SocialConnectionStatus(StrEnum):
    """REQ-055 PS-MAS-025."""

    PENDING_CONFIRMATION = "pending_confirmation"
    PENDING = "pending"
    ACTIVE = "active"
    PAUSED = "paused"
    ERROR = "error"
    SUSPENDED_REMOTE = "suspended_remote"
    REVOKED_REMOTE = "revoked_remote"
    REVOKED = "revoked"


class SocialConnectionReason(StrEnum):
    """REQ-055 PS-MAS-024, PS-MAS-025 — why a connection has its status."""

    USER = "user"
    OWNER_LEFT = "owner_left"
    OWNER_WITHDREW_CONSENT = "owner_withdrew_consent"
    OPERATOR = "operator"
    BOT_FLAG_REQUIRED = "bot_flag_required"
    #: Disconnected here, but the service was not told: the person withdraws the permission there.
    REMOTE_REVOKE_FAILED = "remote_revoke_failed"


class SocialActorKind(StrEnum):
    """REQ-055 §22.8 — who acted: a person of the garden, the platform admin, or the application itself (the plant
    left, the import)."""

    USER = "user"
    OPERATOR = "operator"
    SYSTEM = "system"
