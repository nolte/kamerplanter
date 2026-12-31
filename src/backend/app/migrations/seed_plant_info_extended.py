"""Seed extended plant-info data from spec/knowledge/plants/*.md and spec/knowledge/plants/*.md.

Loads 7 additional YAML files (plant_info_indoor_1/2/3/4, plant_info_outdoor_1/2/3)
and seeds them using the same logic as seed_plant_info.py.

All hardcoded data lives in seed_data/plant_info_indoor_*.yaml and
seed_data/plant_info_outdoor_*.yaml — this module contains only the loading,
construction and seeding logic (reusing patterns from seed_plant_info).

Sources: spec/knowledge/plants/*.md (185 plant-info documents)
"""

import contextlib
import time
from typing import Any

import structlog
from arango.exceptions import AQLQueryExecuteError

from app.common.dependencies import (
    get_family_repo,
    get_graph_repo,
    get_ipm_repo,
    get_lifecycle_repo,
    get_species_repo,
)
from app.common.enums import (
    CycleType,
    FloweringStrategy,
    FrostTolerance,
    GrowthDeterminacy,
    GrowthHabit,
    NutrientDemand,
    NutrientDemandLevel,
    PhotoperiodSource,
    PhotoperiodType,
    PlantCategory,
    PropagationDifficulty,
    PropagationMethod,
    RootType,
    StressTolerance,
    Suitability,
    WateringMethod,
    WoodStage,
)
from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import SeedRows
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.models.botanical_family import BotanicalFamily, PhRange
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import NutrientProfile, RequirementProfile
from app.domain.models.species import (
    AllergenInfo,
    GrowingPeriod,
    PropagationConfig,
    SeasonalWateringAdjustment,
    SeedProfile,
    Species,
    Toxicity,
    WateringGuide,
)
from app.migrations.cultivar_seed import build_cultivar, global_cultivars
from app.migrations.framework.report import SeedFilesAbortedError
from app.migrations.seed_catalogue_species import catalogue_species, name_held_by_tenant
from app.migrations.seed_enrichment import fill_empty_fields, keep_known_toxicity
from app.migrations.seed_phase_ownership import only_patches_phases, phases_owned_elsewhere, replaceable_phases
from app.migrations.seed_photoperiod_source import resolve_lifecycle_config_species, stamp_steckbrief_photoperiod
from app.migrations.shipped_rows import left_alone, mark_shipped, ship
from app.migrations.yaml_loader import load_yaml

logger = structlog.get_logger()

# YAML files to process (order matters: indoor first, then outdoor)
YAML_FILES = [
    "plant_info_indoor_1.yaml",
    "plant_info_indoor_2.yaml",
    "plant_info_indoor_3.yaml",
    "plant_info_indoor_4.yaml",
    "plant_info_outdoor_1.yaml",
    "plant_info_outdoor_2.yaml",
    "plant_info_outdoor_3.yaml",
    "plant_info_supplement_1.yaml",
]


# ══════════════════════════════════════════════════════════════════════════════
# DATA LOADING & MODEL CONSTRUCTION (same patterns as seed_plant_info.py)
# ══════════════════════════════════════════════════════════════════════════════


def _build_families(data: dict[str, Any]) -> list[BotanicalFamily]:
    """Construct BotanicalFamily models from YAML data."""
    families: list[BotanicalFamily] = []
    entry: dict[str, Any]
    for entry in data.get("new_families", []):
        ph_pref = None
        if "soil_ph_preference" in entry and entry["soil_ph_preference"] is not None:
            ph_pref = PhRange(**entry["soil_ph_preference"])

        families.append(
            BotanicalFamily(
                name=entry["name"],
                common_name_de=entry.get("common_name_de", ""),
                common_name_en=entry.get("common_name_en", ""),
                order=entry.get("order"),
                typical_nutrient_demand=entry.get("typical_nutrient_demand", "medium_feeder"),
                # REQ-053 GP-FR-138 (M6, #2325): sourced values only (E-10); absent keys keep the
                # model defaults (nitrogen_fixing False, rotation_pause_years None).
                nitrogen_fixing=entry.get("nitrogen_fixing", False),
                rotation_pause_years=entry.get("rotation_pause_years"),
                frost_tolerance=FrostTolerance(entry.get("frost_tolerance", "moderate")),
                typical_root_depth=entry.get("typical_root_depth", "medium"),
                typical_growth_forms=[GrowthHabit(g) for g in entry.get("typical_growth_forms", ["herb"])],
                common_pests=entry.get("common_pests", []),
                common_diseases=entry.get("common_diseases", []),
                pollination_type=entry.get("pollination_type", ["insect"]),
                soil_ph_preference=ph_pref,
                description=entry.get("description", ""),
                rotation_category=entry.get("rotation_category", ""),
            )
        )
    return families


def _to_list(value: Any) -> list[str]:
    """Convert semicolon-separated string to list, or pass through if already a list."""
    if isinstance(value, str):
        return [v.strip() for v in value.split(";") if v.strip()]
    return value or []


def _build_propagation_configs(source: dict[str, Any]) -> list[PropagationConfig]:
    """Build structured propagation configs from a YAML entry (native or legacy flat).

    Accepts the native ``propagation_configs`` list, or adapts the legacy flat trio
    (``propagation_methods`` may be a semicolon-separated string here): one config per
    method sharing the timing window, notes on the first method.
    """
    native = source.get("propagation_configs")
    if native:
        configs: list[PropagationConfig] = []
        for item in native:
            ws = item.get("wood_stage")
            diff = item.get("difficulty")
            configs.append(
                PropagationConfig(
                    method=PropagationMethod(item["method"]),
                    months=item.get("months", []),
                    wood_stage=WoodStage(ws) if ws else None,
                    difficulty=PropagationDifficulty(diff) if diff else None,
                    notes=item.get("notes"),
                )
            )
        return configs

    methods = [PropagationMethod(m) for m in _to_list(source.get("propagation_methods", []))]
    if not methods:
        return []
    months = source.get("propagation_months") or []
    notes = source.get("propagation_notes")
    diff_raw = source.get("propagation_difficulty")
    difficulty = PropagationDifficulty(diff_raw) if diff_raw in ("easy", "moderate", "difficult") else None
    return [
        PropagationConfig(method=method, months=months, difficulty=difficulty, notes=notes if i == 0 else None)
        for i, method in enumerate(methods)
    ]


def _build_toxicity(source: dict[str, Any]) -> Toxicity | None:
    """Build a Toxicity model from a YAML ``toxicity`` object (or None)."""
    tox = source.get("toxicity")
    return Toxicity(**tox) if tox else None


def _build_allergen_info(source: dict[str, Any]) -> AllergenInfo | None:
    """Build an AllergenInfo model from a YAML ``allergen_info`` object (or None)."""
    allergen = source.get("allergen_info")
    return AllergenInfo(**allergen) if allergen else None


def _build_seed_profile(source: dict[str, Any]) -> SeedProfile | None:
    """Build a SeedProfile model from a YAML ``seed_profile`` object (or None).

    Currently empty in the seed data — no values are invented; a missing block
    maps to ``None`` (review finding B7 is a schema/model gap, not a data gap yet).
    """
    seed_prof = source.get("seed_profile")
    return SeedProfile(**seed_prof) if seed_prof else None


def _build_species(data: dict[str, Any]) -> list[Species]:
    """Construct Species models from YAML data."""
    species_list: list[Species] = []
    entry: dict[str, Any]
    for entry in data.get("new_species", []):
        frost = entry.get("frost_sensitivity")
        ndl = entry.get("nutrient_demand_level")
        pc = entry.get("plant_category")
        ph_pref = entry.get("soil_ph_preference")
        species_list.append(
            Species(
                scientific_name=entry["scientific_name"],
                common_names=_to_list(entry.get("common_names", [])),
                # Language map of the names above (REQ-001, #2902) — carried explicitly
                # because this loader is whitelist-driven.
                common_names_i18n=entry.get("common_names_i18n") or {},
                genus=entry.get("genus", ""),
                plant_category=PlantCategory(pc) if pc else None,
                growth_habit=GrowthHabit(entry.get("growth_habit", "herb")),
                root_type=RootType(entry.get("root_type", "fibrous")),
                hardiness_zones=_to_list(entry.get("hardiness_zones", [])),
                native_habitat=entry.get("native_habitat", ""),
                allelopathy_score=entry.get("allelopathy_score", 0.0),
                base_temp=entry.get("base_temp", 10.0),
                frost_sensitivity=FrostTolerance(frost) if frost else None,
                nutrient_demand_level=NutrientDemandLevel(ndl) if ndl else None,
                propagation_configs=_build_propagation_configs(entry),
                allows_harvest=entry.get("allows_harvest", True),
                harvest_pattern=entry.get("harvest_pattern"),
                harvested_part=entry.get("harvested_part"),
                # Row of the crop-coefficient table (REQ-037 §2.1, F-36), taken from the Steckbrief row
                # "Pflanzentyp". Carried explicitly: this loader is whitelist-driven.
                kc_plant_type=entry.get("kc_plant_type"),
                climacteric=entry.get("climacteric"),
                # ── Kulturfenster (REQ-015-A) ──
                # Whitelist-driven loader: a field not named here is dropped on
                # import without a word. See the same carry in ``seed_plant_info``.
                growing_periods=entry.get("growing_periods", []),
                sowing_indoor_weeks_before_last_frost=entry.get("sowing_indoor_weeks_before_last_frost"),
                sowing_outdoor_after_last_frost_days=entry.get("sowing_outdoor_after_last_frost_days"),
                direct_sow_months=entry.get("direct_sow_months", []),
                harvest_months=entry.get("harvest_months", []),
                bloom_months=entry.get("bloom_months", []),
                container_suitable=(
                    Suitability(entry["container_suitable"]) if entry.get("container_suitable") else None
                ),
                recommended_container_volume_l=entry.get("recommended_container_volume_l"),
                min_container_depth_cm=entry.get("min_container_depth_cm"),
                mature_height_cm=entry.get("mature_height_cm"),
                mature_width_cm=entry.get("mature_width_cm"),
                spacing_cm=entry.get("spacing_cm"),
                indoor_suitable=(Suitability(entry["indoor_suitable"]) if entry.get("indoor_suitable") else None),
                balcony_suitable=(Suitability(entry["balcony_suitable"]) if entry.get("balcony_suitable") else None),
                green_manure_suitable=entry.get("green_manure_suitable", False),
                pruning_months=entry.get("pruning_months", []),
                pruning_type=entry.get("pruning_type"),
                greenhouse_recommended=entry.get("greenhouse_recommended", False),
                support_required=entry.get("support_required", False),
                # ── Toxizität, Allergene & Saatgut (REQ-001) ──
                toxicity=_build_toxicity(entry),
                allergen_info=_build_allergen_info(entry),
                toxicity_severity=entry.get("toxicity_severity"),
                seed_profile=_build_seed_profile(entry),
                # ── Umgebungs-Physiologie (REQ-001 v4.2) ──
                photosynthesis_type=entry.get("photosynthesis_type"),
                light_compensation_point_ppfd_min=entry.get("light_compensation_point_ppfd_min"),
                light_compensation_point_ppfd_max=entry.get("light_compensation_point_ppfd_max"),
                shade_tolerance=entry.get("shade_tolerance"),
                # ── Beetplanung (REQ-053 §16.3 / GP-FR-061 / E-05, M6 #2325) — sourced only (E-10) ──
                nutrient_demand=entry.get("nutrient_demand"),
                nutrient_demand_source=entry.get("nutrient_demand_source"),
                nutrient_demand_confidence=entry.get("nutrient_demand_confidence"),
                nitrogen_fixing=entry.get("nitrogen_fixing"),
                rotation_pause_years=entry.get("rotation_pause_years"),
                row_spacing_cm=entry.get("row_spacing_cm"),
                light_requirement=entry.get("light_requirement"),
                effective_root_depth_cm=entry.get("effective_root_depth_cm"),
                waterlogging_tolerance=entry.get("waterlogging_tolerance"),
                salt_tolerance_class=entry.get("salt_tolerance_class"),
                salt_tolerance_ece_threshold_ds_m=entry.get("salt_tolerance_ece_threshold_ds_m"),
                salt_tolerance_slope_pct=entry.get("salt_tolerance_slope_pct"),
                soil_ph_preference=PhRange(**ph_pref) if ph_pref else None,
            )
        )
    return species_list


# Flat toxicity convention keys (only plant_info_indoor_1.yaml). Folded into a
# structured Toxicity model; never passed through as standalone Species fields.
_FLAT_TOXICITY_KEYS = frozenset({"is_toxic", "toxic_to", "toxic_parts", "toxin"})


def _flat_toxicity_to_model(source: dict[str, Any]) -> Toxicity:
    """Fold the flat toxicity convention of one enrichment entry into a ``Toxicity``.

    ``is_toxic: false`` (no ``toxic_to``) becomes a verified-non-toxic profile with
    all booleans False and empty lists. ``toxic_to`` names the groups known to be
    affected; a group it leaves out is unknown, not cleared (#3456). ``toxicity_severity`` is deliberately NOT
    mapped onto ``Toxicity.severity`` — the two use different scales (see
    ``Species.toxicity_severity`` / ``ToxicitySeverity``), so ``severity`` stays None.
    """
    is_toxic = source.get("is_toxic")
    if is_toxic is False:
        return Toxicity(is_toxic_cats=False, is_toxic_dogs=False, is_toxic_children=False)
    if is_toxic is None:
        return Toxicity()

    toxic_to = source.get("toxic_to") or []
    toxin = source.get("toxin")
    return Toxicity(
        is_toxic_cats="cats" in toxic_to or None,
        is_toxic_dogs="dogs" in toxic_to or None,
        is_toxic_children="humans" in toxic_to or "children" in toxic_to or None,
        toxic_parts=source.get("toxic_parts") or [],
        toxic_compounds=[toxin] if toxin else [],
        severity=None,
    )


def _build_enrichment(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Build enrichment map with proper enum conversions."""
    enum_field_map: dict[str, type] = {
        "container_suitable": Suitability,
        "indoor_suitable": Suitability,
        "balcony_suitable": Suitability,
        "frost_sensitivity": FrostTolerance,
        "nutrient_demand_level": NutrientDemandLevel,
        "nutrient_demand": NutrientDemand,
    }

    propagation_keys = {
        "propagation_configs",
        "propagation_methods",
        "propagation_months",
        "propagation_notes",
        "propagation_difficulty",
    }
    result: dict[str, dict[str, Any]] = {}
    for sci_name, fields in data.get("species_enrichment", {}).items():
        converted: dict[str, Any] = {}
        for field, value in fields.items():
            if field in propagation_keys:
                continue
            if field in _FLAT_TOXICITY_KEYS:
                # Consumed below into a structured Toxicity — never passed through.
                continue
            if field == "watering_guide" and value is not None:
                converted[field] = _build_watering_guide(value)
            elif field == "toxicity" and value is not None:
                converted[field] = Toxicity(**value)
            elif field == "allergen_info" and value is not None:
                converted[field] = AllergenInfo(**value)
            elif field == "seed_profile" and value is not None:
                converted[field] = SeedProfile(**value)
            elif field == "growing_periods" and value:
                # Enrichment lands via a bare ``setattr`` (fill-if-empty), which runs
                # no Pydantic validation — coerce here or raw dicts get persisted.
                converted[field] = [GrowingPeriod(**period) for period in value]
            elif field in enum_field_map and value is not None:
                converted[field] = enum_field_map[field](value)
            else:
                converted[field] = value
        # Flat toxicity convention → structured Toxicity, unless a nested
        # ``toxicity:`` block was already provided for this entry.
        if "toxicity" not in converted and "is_toxic" in fields:
            converted["toxicity"] = _flat_toxicity_to_model(fields)
        configs = _build_propagation_configs(fields)
        if configs:
            converted["propagation_configs"] = configs
        result[sci_name] = converted
    return result


def _build_watering_guide(data: dict[str, Any]) -> WateringGuide:
    """Construct a WateringGuide from YAML data."""
    adjustments = [SeasonalWateringAdjustment(**adj) for adj in data.get("seasonal_adjustments", [])]
    return WateringGuide(
        interval_days=data.get("interval_days", 7),
        volume_ml_min=data.get("volume_ml_min", 100),
        volume_ml_max=data.get("volume_ml_max", 500),
        watering_method=WateringMethod(data.get("watering_method", "top_water")),
        water_quality_hint=data.get("water_quality_hint"),
        practical_tip=data.get("practical_tip"),
        seasonal_adjustments=adjustments,
    )


def _build_lifecycle_configs(
    data: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build lifecycle config dict with enum conversions."""
    result: dict[str, dict[str, Any]] = {}
    for sci_name, lc in data.get("lifecycle_configs", {}).items():
        result[sci_name] = {
            "cycle_type": CycleType(lc["cycle_type"]),
            "photoperiod_type": PhotoperiodType(lc["photoperiod_type"]),
            "typical_lifespan_years": lc.get("typical_lifespan_years"),
            "dormancy_required": lc.get("dormancy_required", False),
            "vernalization_required": lc.get("vernalization_required", False),
            "vernalization_min_days": lc.get("vernalization_min_days"),
            "critical_day_length_hours": lc.get("critical_day_length_hours"),
            "cycle_restart_phase_order": lc.get("cycle_restart_phase_order"),
        }
    return result


def _build_phase_data(
    data: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    """Build growth phase data dict from YAML."""
    result: dict[str, list[dict[str, Any]]] = {}
    for sci_name, phases in data.get("growth_phases", {}).items():
        result[sci_name] = []
        for phase in phases:
            result[sci_name].append(
                {
                    "phase": phase,
                    "requirement": phase.get("requirement_profile", {}),
                    "nutrient": phase.get("nutrient_profile", {}),
                }
            )
    return result


def _create_missing_profiles(lifecycle_repo: IPhaseRepository, phase_key: str, phase_entry: dict[str, Any]) -> None:
    """Create the requirement and nutrient profile of a phase, each only when the phase has none."""
    req = phase_entry["requirement"]
    nut = phase_entry["nutrient"]

    if lifecycle_repo.get_requirement_profile(phase_key) is None:
        requirement = RequirementProfile(
            phase_key=phase_key,
            light_ppfd_target=req["light_ppfd_target"],
            photoperiod_hours=req["photoperiod_hours"],
            # The Steckbrief states the hours of this phase (#2857).
            photoperiod_source=PhotoperiodSource.SOURCED,
            temperature_day_c=req["temperature_day_c"],
            temperature_night_c=req["temperature_night_c"],
            humidity_day_percent=req["humidity_day_percent"],
            humidity_night_percent=req["humidity_night_percent"],
            # Indexed, not ``.get``: the key is mandatory, ``null`` says the Steckbrief states no target (#3417).
            vpd_target_kpa=req["vpd_target_kpa"],
            # ── Umgebungs-Physiologie (REQ-003 v2.6) ──
            vpd_threshold_kpa=req.get("vpd_threshold_kpa"),
            vpd_sensitivity=req.get("vpd_sensitivity"),
            photosynthesis_temp_opt_c=req.get("photosynthesis_temp_opt_c"),
            far_red_fraction=req.get("far_red_fraction"),
            co2_ppm=req.get("co2_ppm"),
            irrigation_frequency_days=req.get("irrigation_frequency_days"),
            irrigation_volume_ml_per_plant=req["irrigation_volume_ml_per_plant"],
        )
        lifecycle_repo.create_requirement_profile(requirement)

    if lifecycle_repo.get_nutrient_profile(phase_key) is None:
        npk_raw = nut.get("npk_ratio", (1, 1, 1))
        npk = tuple(float(x) for x in npk_raw.split("-")) if isinstance(npk_raw, str) else tuple(npk_raw)
        nutrient = NutrientProfile(
            phase_key=phase_key,
            npk_ratio=npk,
            target_ec_ms=nut.get("target_ec_ms", 0.0) or nut.get("ec_min", 0.0),
            target_ph=nut.get("target_ph", 6.0) or nut.get("ph_min", 6.0),
            calcium_ppm=nut.get("calcium_ppm"),
            magnesium_ppm=nut.get("magnesium_ppm"),
            # ── Mikronährstoffe (REQ-004 v3.5) ──
            manganese_ppm=nut.get("manganese_ppm"),
            zinc_ppm=nut.get("zinc_ppm"),
            copper_ppm=nut.get("copper_ppm"),
            molybdenum_ppm=nut.get("molybdenum_ppm"),
            micro_nutrients=nut.get("micro_nutrients", {}),
        )
        lifecycle_repo.create_nutrient_profile(nutrient)


def _create_phase_with_profiles(
    lifecycle_repo: IPhaseRepository, sci_name: str, lifecycle_key: str, phase_entry: dict[str, Any]
) -> GrowthPhase:
    """Create one art-specific phase of the file with its two profiles."""
    p = phase_entry["phase"]
    req = phase_entry["requirement"]

    watering_interval = p.get("watering_interval_days")
    if watering_interval is None and req.get("irrigation_frequency_days"):
        watering_interval = int(req["irrigation_frequency_days"])
    created_phase = lifecycle_repo.create_phase(
        GrowthPhase(
            name=p["name"],
            display_name=p.get("display_name", p["name"].replace("_", " ").title()),
            description=p.get("description", ""),
            lifecycle_key=lifecycle_key,
            typical_duration_days=p.get("duration_days") or p.get("duration_days_min", 30),
            sequence_order=p.get("sequence_order") or p.get("order", 1),
            is_terminal=p.get("is_terminal", False),
            allows_harvest=p.get("allows_harvest", p.get("is_harvest_allowed", False)),
            is_recurring=p.get("is_recurring", False),
            stress_tolerance=StressTolerance(p.get("stress_tolerance", "medium")),
            watering_interval_days=watering_interval,
            shipped_as=p["name"],
        )
    )
    _create_missing_profiles(lifecycle_repo, created_phase.key or "", phase_entry)
    logger.info("phase_created", species=sci_name, phase=p["name"])
    return created_phase


def _resume_interrupted_phase_creation(
    lifecycle_repo: IPhaseRepository,
    sci_name: str,
    lifecycle_key: str,
    existing_phases: list[GrowthPhase],
    phase_entries: list[dict[str, Any]],
) -> list[GrowthPhase]:
    """Finish the phases of a species whose creation an earlier run aborted (#3417); return the phases created now.

    A run that died between a phase and its profiles leaves exactly this: the first *n* phases of the file, the last
    of them without a requirement or nutrient profile. Every later run found the first phase, took the patch branch
    and never came back to the rest. Any other gap is left alone - a phase someone deleted, or phases another seed
    file owns, do not match, because their remaining phases all have their profiles.
    """
    if only_patches_phases(phase_entries):
        return []
    # In file order, the order of creation - a file may list its phases out of ``sequence_order`` (Curio rowleyanus).
    started, missing = phase_entries[: len(existing_phases)], phase_entries[len(existing_phases) :]
    if sorted(phase.shipped_as or phase.name for phase in existing_phases) != sorted(
        entry["phase"]["name"] for entry in started
    ):
        return []
    last_name = started[-1]["phase"]["name"]
    last = next(phase for phase in existing_phases if (phase.shipped_as or phase.name) == last_name)
    last_key = last.key or ""
    if lifecycle_repo.get_requirement_profile(last_key) and lifecycle_repo.get_nutrient_profile(last_key):
        return []

    if last.name == last_name:  # else a person renamed it, and its profiles are theirs to add (F-55)
        _create_missing_profiles(lifecycle_repo, last_key, started[-1])
    created = [_create_phase_with_profiles(lifecycle_repo, sci_name, lifecycle_key, entry) for entry in missing]
    logger.info(
        "seed_phase_creation_resumed",
        species=sci_name,
        profiles_completed=last_name,
        phases_created=[phase.name for phase in created],
    )
    return created


# ══════════════════════════════════════════════════════════════════════════════
# SEED ONE YAML FILE
# ══════════════════════════════════════════════════════════════════════════════


def _seed_yaml_file(yaml_filename: str) -> None:  # noqa: C901, PLR0912, PLR0915
    """Seed one plant-info YAML file (idempotent)."""
    yaml_data = load_yaml(yaml_filename)

    family_repo = get_family_repo()
    species_repo = get_species_repo()
    lifecycle_repo = get_lifecycle_repo()
    graph_repo = get_graph_repo()
    get_ipm_repo()

    new_families = _build_families(yaml_data)
    new_species = _build_species(yaml_data)
    new_species_family_map: dict[str, str] = yaml_data.get("new_species_family_map", {})
    species_enrichment = _build_enrichment(yaml_data)
    lifecycle_configs = _build_lifecycle_configs(yaml_data)
    # flowering_strategy / cultivation_cycle_type live in species.yaml/lifecycle_overrides
    # (authoritative, applied first by seed_data.py). Preserve/apply them here so this
    # loader never resets them to None (see seed_plant_info.py for the same guard).
    lifecycle_overrides: dict[str, dict[str, Any]] = load_yaml("species.yaml").get("lifecycle_overrides", {}) or {}
    phase_data = _build_phase_data(yaml_data)
    cultivar_data: dict[str, list[dict[str, Any]]] = yaml_data.get("cultivars", {})
    companion_compatible: list[dict[str, Any]] = yaml_data.get("companion_planting", {}).get("compatible", [])
    companion_incompatible: list[dict[str, Any]] = yaml_data.get("companion_planting", {}).get("incompatible", [])

    # ── S1: Seed new families ────────────────────────────────────────────
    family_map: dict[str, str] = {}

    for family in new_families:
        existing = family_repo.get_by_name(family.name)
        if existing:
            family_map[family.name] = existing.key or ""
            logger.info("family_exists", name=family.name, source=yaml_filename)
        else:
            created = family_repo.create_family(family)
            family_map[family.name] = created.key or ""
            logger.info("family_created", name=family.name, source=yaml_filename)

    # Load all existing families referenced by species
    all_family_names: set[str] = set()
    for name in new_species_family_map.values():
        all_family_names.add(name)
    for name in all_family_names:
        if name not in family_map:
            existing = family_repo.get_by_name(name)
            if existing:
                family_map[name] = existing.key or ""

    # ── S2: Create new species ───────────────────────────────────────────
    species_key_map: dict[str, str] = {}

    for sp in new_species:
        family_name = new_species_family_map.get(sp.scientific_name, "")
        sp.family_key = family_map.get(family_name, "")

        stored = catalogue_species(species_repo, sp.scientific_name)
        if stored:
            species_key_map[sp.scientific_name] = stored.key or ""
            # Update phase-relevant fields from YAML (idempotent)
            sp.family_key = sp.family_key or stored.family_key
            # Declared in species.yaml, not here: the model default would empty a stored value on every boot.
            sp.premature_bolting_from_phases = sp.premature_bolting_from_phases or stored.premature_bolting_from_phases
            keep_known_toxicity(sp, stored)
            species_repo.update(stored.key or "", sp)
            logger.info("species_updated", name=sp.scientific_name, source=yaml_filename)
            continue

        if name_held_by_tenant(species_repo, sp.scientific_name):
            # A tenant's own species holds the name and there is no catalogue row of it: the seed neither writes onto
            # the tenant's row nor can it create one (unique name, #2857 SEC-001).
            logger.warning("seed_species_name_held_by_tenant", name=sp.scientific_name)
            continue
        # REQ-048 Stufe 1 / SEC-003: the exact-name lookup above misses a stored
        # normalized-duplicate that differs only by the hybrid marker (× vs x),
        # casing or whitespace. Route the insert through the atomic dedup UPSERT
        # so such a variant resolves onto the existing record (returned unchanged,
        # preserving its server-managed origin) instead of minting a second row.
        created = species_repo.upsert_by_normalized_scientific_name(sp)
        species_key_map[sp.scientific_name] = created.key or ""
        logger.info("species_created", name=sp.scientific_name, source=yaml_filename)

    # ── S3: Enrich existing species ──────────────────────────────────────
    for sci_name, updates in species_enrichment.items():
        enriched = catalogue_species(species_repo, sci_name)
        if not enriched:
            logger.info("enrichment_species_not_found", name=sci_name)
            continue

        species_key_map[sci_name] = enriched.key or ""
        known: dict[str, Any] = {}

        for field, value in updates.items():
            if field not in type(enriched).model_fields:
                # Defense-in-depth against field drift: a single unknown field must
                # not crash the whole file's enrichment. Skip it, keep the rest.
                logger.warning(
                    "enrichment_unknown_field",
                    name=sci_name,
                    field=field,
                    source=yaml_filename,
                )
                continue
            known[field] = value

        if fill_empty_fields(enriched, known):
            species_repo.update(enriched.key or "", enriched)
            logger.info("species_enriched", name=sci_name, source=yaml_filename)

    # Resolve species keys for companion/cultivar references
    all_referenced_species: set[str] = set()
    for sci in cultivar_data:
        all_referenced_species.add(sci)
    for edge in companion_compatible:
        all_referenced_species.add(edge.get("species_a") or edge.get("source", ""))
        all_referenced_species.add(edge.get("species_b") or edge.get("target", ""))
    for edge in companion_incompatible:
        all_referenced_species.add(edge.get("species_a") or edge.get("source", ""))
        all_referenced_species.add(edge.get("species_b") or edge.get("target", ""))

    for sci_name in all_referenced_species:
        if sci_name not in species_key_map:
            existing = catalogue_species(species_repo, sci_name)
            if existing:
                species_key_map[sci_name] = existing.key or ""
    # A species the file lists only under lifecycle_configs (hemp in plant_info.yaml, #2857).
    lifecycle_only = resolve_lifecycle_config_species(species_repo, lifecycle_configs, species_key_map)

    # ── S4: Lifecycle configs + art-specific phases ──────────────────────
    for sci_name, lc_cfg in lifecycle_configs.items():
        sp_key = species_key_map.get(sci_name, "")
        if not sp_key:
            logger.info("lifecycle_species_not_found", name=sci_name)
            continue

        cycle = lc_cfg["cycle_type"]
        photo = lc_cfg["photoperiod_type"]
        lifespan = lc_cfg.get("typical_lifespan_years")
        dormancy = lc_cfg.get("dormancy_required", False)
        vernal = lc_cfg.get("vernalization_required", False)
        vernal_days = lc_cfg.get("vernalization_min_days")
        critical = lc_cfg.get("critical_day_length_hours")
        restart_order = lc_cfg.get("cycle_restart_phase_order")
        _ov = lifecycle_overrides.get(sci_name, {})
        _ov_cult = _ov.get("cultivation_cycle_type")
        _ov_flower = _ov.get("flowering_strategy")
        _ov_determinacy = _ov.get("growth_determinacy")

        existing_lc = lifecycle_repo.get_lifecycle_by_species(sp_key)
        if existing_lc:
            lc_key = existing_lc.key or ""

            _override_determinacy = GrowthDeterminacy(_ov_determinacy) if _ov_determinacy else None
            lc_needs_update = (
                existing_lc.cycle_type != cycle
                or existing_lc.photoperiod_type != photo
                or existing_lc.dormancy_required != dormancy
                or existing_lc.vernalization_required != vernal
                or (_override_determinacy is not None and existing_lc.growth_determinacy != _override_determinacy)
            )
            if lc_needs_update:
                updated_lc = LifecycleConfig(
                    species_key=sp_key,
                    cycle_type=cycle,
                    photoperiod_type=photo,
                    typical_lifespan_years=lifespan,
                    dormancy_required=dormancy,
                    vernalization_required=vernal,
                    vernalization_min_days=vernal_days,
                    critical_day_length_hours=critical,
                    cycle_restart_phase_order=restart_order,
                    cultivation_cycle_type=(CycleType(_ov_cult) if _ov_cult else existing_lc.cultivation_cycle_type),
                    flowering_strategy=(
                        FloweringStrategy(_ov_flower) if _ov_flower else existing_lc.flowering_strategy
                    ),
                    growth_determinacy=(_override_determinacy or existing_lc.growth_determinacy),
                )
                lifecycle_repo.update_lifecycle(lc_key, updated_lc)
                logger.info("lifecycle_updated", species=sci_name, cycle=cycle.value)

            if sci_name in lifecycle_only:
                # Listed here only under lifecycle_configs (#2857): the file states the lifecycle, not the phases.
                # The species' phases are no file's to replace from here - the generic-phase deletion below would
                # leave it with none (and its plants on deleted phases).
                continue

            existing_phases = lifecycle_repo.get_phases_by_lifecycle(lc_key)

            if sci_name in phase_data:
                first_phase_name = phase_data[sci_name][0]["phase"]["name"]
                if SeedRows(existing_phases).linked(first_phase_name) is not None or not replaceable_phases(
                    existing_phases
                ):
                    existing_phases += _resume_interrupted_phase_creation(
                        lifecycle_repo, sci_name, lc_key, existing_phases, phase_data[sci_name]
                    )
                    stored_phases = SeedRows(existing_phases)
                    # Update existing art-specific phases
                    updated_count = 0
                    for phase_entry in phase_data[sci_name]:
                        p = phase_entry["phase"]
                        req = phase_entry["requirement"]
                        nut = phase_entry["nutrient"]
                        ep = stored_phases.shipped(p["name"])
                        if ep is None:
                            if (holder := stored_phases.linked(p["name"])) is not None:
                                left_alone(col.GROWTH_PHASES, p["name"], holder)
                            continue
                        changed = ep.shipped_as is None
                        ep.shipped_as = ep.shipped_as or p["name"]
                        new_desc = p.get("description", "")
                        if ep.description != new_desc:
                            ep.description = new_desc
                            changed = True
                        dur = p.get("duration_days") or p.get("duration_days_min")
                        if dur and ep.typical_duration_days != dur:
                            ep.typical_duration_days = dur
                            changed = True
                        ah = p.get("allows_harvest", p.get("is_harvest_allowed"))
                        if ah is not None and ep.allows_harvest != ah:
                            ep.allows_harvest = ah
                            changed = True
                        it = p.get("is_terminal")
                        if it is not None and ep.is_terminal != it:
                            ep.is_terminal = it
                            changed = True
                        new_display = p.get("display_name", ep.display_name)
                        if ep.display_name != new_display:
                            ep.display_name = new_display
                            changed = True
                        new_watering = p.get("watering_interval_days")
                        if new_watering is None and req.get("irrigation_frequency_days"):
                            new_watering = int(req["irrigation_frequency_days"])
                        if ep.watering_interval_days != new_watering:
                            ep.watering_interval_days = new_watering
                            changed = True
                        if changed:
                            lifecycle_repo.update_phase(ep.key or "", ep)
                            updated_count += 1

                        # Patch requirement profile
                        req_profile = lifecycle_repo.get_requirement_profile(ep.key or "")
                        if req_profile and req_profile.key:
                            req_changed = False
                            for field in (
                                "light_ppfd_target",
                                "temperature_day_c",
                                "temperature_night_c",
                                "humidity_day_percent",
                                "humidity_night_percent",
                                "vpd_target_kpa",
                                "photoperiod_hours",
                                "co2_ppm",
                                "irrigation_frequency_days",
                                "irrigation_volume_ml_per_plant",
                            ):
                                if field not in req or not hasattr(req_profile, field):
                                    continue
                                if getattr(req_profile, field) != req[field]:
                                    setattr(req_profile, field, req[field])
                                    req_changed = True
                            # Stated hours are sourced; a value the phase leaves out keeps its origin (#2857).
                            if stamp_steckbrief_photoperiod(req_profile, req):
                                req_changed = True
                            if req_changed:
                                lifecycle_repo.update_requirement_profile(req_profile.key, req_profile)
                                updated_count += 1

                        # Patch nutrient profile
                        nut_profile = lifecycle_repo.get_nutrient_profile(ep.key or "")
                        if nut_profile and nut_profile.key:
                            nut_changed = False
                            for field in ("target_ec_ms", "target_ph", "calcium_ppm", "magnesium_ppm"):
                                if field not in nut or not hasattr(nut_profile, field):
                                    continue
                                if getattr(nut_profile, field) != nut[field]:
                                    setattr(nut_profile, field, nut[field])
                                    nut_changed = True
                            if "npk_ratio" in nut:
                                npk_raw = nut["npk_ratio"]
                                yaml_npk = (
                                    tuple(float(x) for x in npk_raw.split("-"))
                                    if isinstance(npk_raw, str)
                                    else tuple(npk_raw)
                                )
                                if nut_profile.npk_ratio != yaml_npk:
                                    nut_profile.npk_ratio = yaml_npk
                                    nut_changed = True
                            if nut_changed:
                                lifecycle_repo.update_nutrient_profile(nut_profile.key, nut_profile)
                                updated_count += 1

                    if updated_count:
                        logger.info("phases_updated", species=sci_name, count=updated_count)
                    continue

            if only_patches_phases(phase_data.get(sci_name, [])):
                logger.warning("seed_phase_patch_without_phases", species=sci_name, source=yaml_filename)
                continue

            if phases_owned_elsewhere(sci_name, phase_data):
                # This file carries no phases for the species and another seed file does:
                # those phases are that file's, and stay (#2002). Deleting them made two
                # loaders trade one species' phases on every boot.
                continue

            if not replaceable_phases(existing_phases):
                continue

            # Delete generic phases (retry on write-write conflict)
            for phase in existing_phases:
                for attempt in range(3):
                    try:
                        lifecycle_repo.delete_phase(phase.key or "")
                        break
                    except AQLQueryExecuteError:
                        if attempt < 2:
                            time.sleep(0.1 * (attempt + 1))
                        else:
                            raise
            if existing_phases:
                logger.info(
                    "generic_phases_deleted",
                    species=sci_name,
                    count=len(existing_phases),
                )
        else:
            # Create new lifecycle
            new_lc = LifecycleConfig(
                species_key=sp_key,
                cycle_type=cycle,
                photoperiod_type=photo,
                typical_lifespan_years=lifespan,
                dormancy_required=dormancy,
                vernalization_required=vernal,
                vernalization_min_days=vernal_days,
                critical_day_length_hours=critical,
                cycle_restart_phase_order=restart_order,
                cultivation_cycle_type=CycleType(_ov_cult) if _ov_cult else None,
                flowering_strategy=FloweringStrategy(_ov_flower) if _ov_flower else None,
                growth_determinacy=GrowthDeterminacy(_ov_determinacy) if _ov_determinacy else None,
            )
            created_lc = lifecycle_repo.create_lifecycle(new_lc)
            lc_key = created_lc.key or ""
            logger.info("lifecycle_created", species=sci_name, cycle=cycle.value)

        # Create art-specific phases with profiles
        if sci_name not in phase_data:
            continue
        if only_patches_phases(phase_data[sci_name]):
            logger.warning("seed_phase_patch_without_phases", species=sci_name, source=yaml_filename)
            continue

        for phase_entry in phase_data[sci_name]:
            _create_phase_with_profiles(lifecycle_repo, sci_name, lc_key, phase_entry)

    # ── S5: Seed cultivars ───────────────────────────────────────────────
    for sci_name, cv_list in cultivar_data.items():
        sp_key = species_key_map.get(sci_name, "")
        if not sp_key:
            logger.info("cultivar_species_not_found", species=sci_name)
            continue

        # Only *global* rows are seed-match candidates (SEC-002, #1090): a
        # tenant-owned cultivar of the same name must not suppress the shared
        # catalogue entry for everyone else.
        existing_cultivars = SeedRows(global_cultivars(species_repo, sp_key))

        for cv_entry in cv_list:
            cv_name = cv_entry["name"]
            stored_cultivar = existing_cultivars.shipped(cv_name)
            if stored_cultivar is not None:
                mark_shipped(stored_cultivar, cv_name, species_repo.update_cultivar)
                continue

            holder = existing_cultivars.linked(cv_name)
            if holder is not None:
                left_alone(col.CULTIVARS, cv_name, holder)
                continue

            cultivar = build_cultivar(cv_entry, sp_key)
            ship(cultivar)
            existing_cultivars.add(species_repo.create_cultivar(cultivar))
            logger.info(
                "cultivar_created",
                species=sci_name,
                cultivar=cv_name,
                source=yaml_filename,
            )

    # ── S6: Companion planting edges ─────────────────────────────────────
    for edge in companion_compatible:
        a_key = species_key_map.get(edge.get("species_a") or edge.get("source", ""), "")
        b_key = species_key_map.get(edge.get("species_b") or edge.get("target", ""), "")
        if a_key and b_key:
            with contextlib.suppress(Exception):
                graph_repo.set_compatibility(a_key, b_key, edge.get("score", 0.5))

    for edge in companion_incompatible:
        a_key = species_key_map.get(edge.get("species_a") or edge.get("source", ""), "")
        b_key = species_key_map.get(edge.get("species_b") or edge.get("target", ""), "")
        if a_key and b_key:
            with contextlib.suppress(Exception):
                graph_repo.set_incompatibility(a_key, b_key, edge.get("reason", ""))

    logger.info("yaml_seed_complete", source=yaml_filename)


# ══════════════════════════════════════════════════════════════════════════════
# PUBLIC ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════


def run_seed_plant_info_extended() -> None:
    """Seed all extended plant-info YAML files (idempotent).

    A file that aborts does not keep the remaining files from being seeded, but the job is then not a completed seed
    (#3417): after the last file it raises, so the registry logs ``seed_failed``, records the job in ``failed_jobs``
    and the startup goes on (NFR-016 S-2) instead of reporting ``seed_completed``.

    Raises:
        SeedFilesAbortedError: If at least one file was missing or aborted; names the files.
    """
    aborted: list[str] = []
    for yaml_file in YAML_FILES:
        try:
            _seed_yaml_file(yaml_file)
        except FileNotFoundError:
            logger.warning("yaml_file_not_found", file=yaml_file)
            aborted.append(yaml_file)
        except Exception:
            logger.exception("yaml_seed_error", file=yaml_file)
            aborted.append(yaml_file)
    if aborted:
        logger.error("seed_files_aborted", files=aborted, total=len(YAML_FILES))
        raise SeedFilesAbortedError(aborted)
