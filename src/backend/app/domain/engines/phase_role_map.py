"""D8 engine-role mapping (REQ-003 Lifecycle-Vollständigkeits-Audit).

The seed data uses 36 archetype-specific phase names in addition to the 17
engine-core phases. Each extended phase behaves — for state-machine purposes —
like one of the core phases. This module is the single source of that mapping so
every engine (transition, resource resolver, cyclic) resolves an extended phase
to the same core role instead of re-deriving it.

Per-record ``is_recurring`` / ``is_terminal`` / ``allows_harvest`` on the
``GrowthPhase`` always win; this map only supplies the default core role and the
coarse classifications (rest / productive / establishment) used when a phase has
no explicit flags.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from app.common.enums import KcPlantType, KcStage

# Extended phase name -> core engine phase it behaves like (REQ-003 §D8 table).
# Core phases map to themselves and are omitted for brevity (see CORE_PHASES).
_EXTENDED_TO_CORE: dict[str, str] = {
    # Reproduction / flowering fine-phases
    "pre_bloom": "flowering",
    "bud_formation": "flowering",
    "budding": "flowering",
    "growth_bloom": "flowering",
    "flowering_fruit": "flowering",
    "fruiting": "fruit_development",
    "autumn_growth_bloom": "flowering",
    "rest_after_bloom": "dormancy",
    "bract_coloring": "flowering",
    "short_day_induction": "flowering",
    # CAM / succulent rest
    "winter_rest": "dormancy",
    "summer_rest": "dormancy",
    "cool_rest": "dormancy",
    "rest_phase": "dormancy",
    "rest": "dormancy",
    "winter_dormancy": "dormancy",
    "summer_dormancy": "dormancy",
    "winter_hull_change": "dormancy",
    # Geophyte fine-phases
    "sprouting": "bud_break",
    "sprout_formation": "bud_break",
    "corm_ripening": "senescence",
    "tuber_formation": "fruit_development",
    "bulbil_establishment": "seedling",
    "dry_storage": "dormancy",
    # Establishment / maturity / special culture
    "establishment": "seedling",
    "pup_establishment": "seedling",
    "young_palm": "vegetative",
    "shaft_growth": "vegetative",
    "leaf_phase": "active_growth",
    "juvenile": "vegetative",
    "climbing": "vegetative",
    "mature": "vegetative",
    "recovery": "repotting_recovery",
    "spring_growth": "active_growth",
    "autumn_ripening": "ripening",
}

CORE_PHASES: frozenset[str] = frozenset(
    {
        "germination",
        "rooting",
        "seedling",
        "vegetative",
        "bolting",
        "flowering",
        "ripening",
        "dormancy",
        "flushing",
        "bud_break",
        "fruit_development",
        "senescence",
        "hardening_off",
        "acclimatization",
        "active_growth",
        "maintenance",
        "repotting_recovery",
    }
)

# Core phases whose role is "a rest / no-feed / minimal-water period".
_REST_CORE: frozenset[str] = frozenset({"dormancy"})
# Core phases whose role is "productive — harvest may occur".
_PRODUCTIVE_CORE: frozenset[str] = frozenset({"ripening", "fruit_development", "flowering"})

# Core engine phase -> the coarse EC/nutrient-plan phase vocabulary (``PhaseName``)
# the EC-budget engine keys its EC_MAX table on. That table distinguishes only
# seedling / vegetative / flowering / flushing (every other value falls to a
# neutral range), so the 17 core phases collapse onto the seven-value nutrient
# vocabulary here. Built on top of ``core_phase`` so a fine-typed phase from the
# v0027 phase-definition catalogue (``active_growth``, ``establishment``,
# ``bract_coloring``, ``tuber_formation``, …) resolves through the same single
# source every other engine already uses, instead of the pre-#576 ``PhaseName``
# enum the catalogue replaced. Every core phase is mapped explicitly so a new
# core phase fails the ``test_ec_phase_covers_every_core_phase`` guard rather
# than silently defaulting.
_CORE_TO_EC_PHASE: dict[str, str] = {
    # Establishment: young/recovering roots feed gently.
    "germination": "germination",
    "rooting": "seedling",
    "seedling": "seedling",
    "hardening_off": "seedling",
    "acclimatization": "seedling",
    "repotting_recovery": "seedling",
    # Vegetative growth: the steady-state feeding band.
    "vegetative": "vegetative",
    "active_growth": "vegetative",
    "maintenance": "vegetative",
    "bud_break": "vegetative",
    # Reproductive / high-demand: flowering-band EC.
    "bolting": "flowering",
    "flowering": "flowering",
    "fruit_development": "flowering",
    # Winding down.
    "ripening": "ripening",
    "senescence": "ripening",
    # Rest and flush keep their own regimes.
    "dormancy": "dormancy",
    "flushing": "flushing",
}


#: Plant types whose crop ends with ripening: the canopy winds down, so ``ripening`` is the late season.
_KC_ANNUAL_PLANT_TYPES: frozenset[KcPlantType] = frozenset(
    {
        KcPlantType.VEGETABLE_LEAFY,
        KcPlantType.VEGETABLE_FRUIT,
        KcPlantType.VEGETABLE_ROOT,
        KcPlantType.HERB,
        KcPlantType.CANNABIS,
        KcPlantType.GREEN_MANURE,
        KcPlantType.CUCURBITS,
        KcPlantType.LEGUMES,
    }
)
#: Plant types whose fruit ripens on a fully leafed stand that keeps transpiring: ``ripening`` stays mid-season.
_KC_PERENNIAL_PLANT_TYPES: frozenset[KcPlantType] = frozenset(
    {KcPlantType.TREE, KcPlantType.BERRY, KcPlantType.SHRUB, KcPlantType.LAWN, KcPlantType.STRAWBERRY}
)

#: What a core phase says about the season stage: one stage for every plant type, a stage per plant type
#: (``ripening`` only), or ``None`` - a rest phase has no stage and no plant-type Kc.
type KcStageRule = KcStage | Mapping[KcPlantType, KcStage] | None

# Core engine phase -> season stage of the crop-coefficient table (REQ-037 §2.1, "Zuordnung Kernrolle ->
# Saisonstufe"; F-36 acceptance-5). Keyed by the core role, not by phase names, so every extended name follows
# through ``core_phase``. Every core phase is listed explicitly and the lookup has no default:
# ``tests/unit/domain/engines/test_kc_stage_table.py`` fails when ``CORE_PHASES`` grows without an entry here,
# and ``tests/unit/guards/test_req037_kc_tables_match_spec.py`` keeps the table equal to the spec.
_CORE_TO_KC_STAGE: dict[str, KcStageRule] = {
    # Establishment: little ground cover, evaporation from the soil dominates.
    "germination": KcStage.INITIAL,
    "seedling": KcStage.INITIAL,
    "rooting": KcStage.INITIAL,
    "hardening_off": KcStage.INITIAL,
    "acclimatization": KcStage.INITIAL,
    "repotting_recovery": KcStage.INITIAL,
    "bud_break": KcStage.INITIAL,
    # Growth and reproduction: the developed canopy.
    "vegetative": KcStage.MID,
    "active_growth": KcStage.MID,
    "maintenance": KcStage.MID,
    "bolting": KcStage.MID,
    "flowering": KcStage.MID,
    "fruit_development": KcStage.MID,
    # Winding down.
    "senescence": KcStage.LATE,
    "flushing": KcStage.LATE,
    "ripening": {
        **dict.fromkeys(_KC_ANNUAL_PLANT_TYPES, KcStage.LATE),
        **dict.fromkeys(_KC_PERENNIAL_PLANT_TYPES, KcStage.MID),
    },
    # Rest: no stage, the plant-type table does not apply.
    "dormancy": None,
}


def core_phase(name: str) -> str:
    """Resolve an (extended or core) phase name to its core engine phase."""
    if name in CORE_PHASES:
        return name
    return _EXTENDED_TO_CORE.get(name, name)


def kc_stage(phase_name: str | None, plant_type: KcPlantType) -> tuple[KcStage | None, bool]:
    """The season stage of ``phase_name`` for ``plant_type`` and whether it was assumed (REQ-037 §2.1).

    Returns ``(stage, assumed)``:

    * a phase whose core role the table knows -> ``(its stage, False)``;
    * a rest phase (core role ``dormancy``) -> ``(None, False)``: no stage, no plant-type Kc;
    * no phase, an empty name (a key that resolved to nothing, a sequence entry without a definition) or a
      name whose core role the table does not know (a self-made phase) -> ``(KcStage.MID, True)``. ``mid`` is
      never below ``initial`` or ``late`` in a row, so the assumption cannot lower a recommendation.
    """
    role = core_phase(phase_name) if phase_name else ""
    if role not in _CORE_TO_KC_STAGE:
        return KcStage.MID, True
    rule = _CORE_TO_KC_STAGE[role]
    if rule is None or isinstance(rule, KcStage):
        return rule, False
    return rule[KcPlantType(plant_type)], False


def ec_phase(name: str) -> str:
    """Resolve any (fine, extended or core) phase name to the coarse EC-budget phase.

    Returns one of the ``PhaseName`` values the EC-budget engine understands. An
    unknown name resolves to ``vegetative`` — the engine's own neutral default —
    so a caller passing a phase this map has never seen still gets a sane feeding
    band rather than an error. Runs the name through :func:`core_phase` first, so
    the whole extended/fine-typed vocabulary is covered via one mapping.
    """
    return _CORE_TO_EC_PHASE.get(core_phase(name), "vegetative")


def is_rest_phase(name: str) -> bool:
    """True if the phase is a dormancy/rest period (no feed, minimal water)."""
    return core_phase(name) in _REST_CORE


def is_productive_phase(name: str) -> bool:
    """True if the phase is a productive/harvestable period."""
    return core_phase(name) in _PRODUCTIVE_CORE


# Core phases of a young plant that is still establishing: a seed germinating, a seedling, a cutting or offset
# rooting. Such a plant is not triggered by day length and is not yet in its final pot (W-016.5/6, #2832).
_YOUNG_CORE: frozenset[str] = frozenset({"germination", "rooting", "seedling"})

#: Every phase name (core and extended) whose core role is a young, establishing plant: ``germination``,
#: ``seedling``, ``rooting`` and the extended ``establishment`` (rooting of a runner, division or cutting),
#: ``pup_establishment`` (a rooting offset) and ``bulbil_establishment``. The tent photoperiod hint leaves these plants
#: out (they are not light-triggered), and so does the pot-volume warning (they are potted up later). The frontend's
#: ``YOUNG_PHASE_NAMES`` in ``features/gardenPlanner/planting/plantingLogic.ts`` is the same list.
YOUNG_PHASE_NAMES: frozenset[str] = frozenset(
    {name for name in CORE_PHASES if name in _YOUNG_CORE}
    | {name for name, core in _EXTENDED_TO_CORE.items() if core in _YOUNG_CORE}
)


def is_young_phase(name: str | None) -> bool:
    """True for the phase of a young, establishing plant (:data:`YOUNG_PHASE_NAMES`); ``None`` is not young."""
    return name is not None and core_phase(name) in _YOUNG_CORE


def is_flowering_phase(name: str | None) -> bool:
    """True for a phase whose core role is ``flowering`` (``flowering``, ``pre_bloom``, ``bud_formation``, ``budding``,
    ``growth_bloom``, ``flowering_fruit``, ``autumn_growth_bloom``, ``bract_coloring``, ``short_day_induction``);
    ``None`` is not. Ripening and fruit development are not flowering.
    """
    return name is not None and core_phase(name) == "flowering"


def thinned_start_index(names: list[str]) -> int | None:
    """The phase a thinned seedling starts in (REQ-053 §11.3, W-015), as an index into ``names`` (sequence order).

    Thinning happens after emergence, so the plant does not start in germination: the first phase whose core role is
    ``seedling``; without one, the first phase that is not ``germination``; with germination only, that phase.
    ``None`` for an empty list.
    """
    if not names:
        return None
    roles = [core_phase(name) for name in names]
    if "seedling" in roles:
        return roles.index("seedling")
    return next((index for index, role in enumerate(roles) if role != "germination"), 0)


def growing_restart_order(phases: Iterable[tuple[int, str]], anchor: int) -> int | None:
    """The ``sequence_order`` of the phase a perennial grows on in once its rest is over (#3446).

    ``phases`` are the ``(sequence_order, name)`` pairs of the linear path, ``anchor`` is the restart entry of the
    sequence. An anchor that is itself a rest phase opens the cycle with the rest: growth goes on in the next phase
    that is none, from the front again where the rest closes the sequence. ``None`` when the anchor is no phase of the
    path or every phase rests.
    """
    ordered = sorted(phases)
    start = next((i for i, (order, _) in enumerate(ordered) if order == anchor), None)
    if start is None:
        return None
    return next((order for order, name in ordered[start:] + ordered[:start] if not is_rest_phase(name)), None)


def closing_rest_name(phases: Iterable[tuple[int, str]], anchor: int) -> str | None:
    """The rest phase whose end begins a new cycle: the restart entry itself, or the first rest of the path (#3446).

    The first rest is the one the season signal leads into. A further rest inside the cycle (``summer_rest`` of
    ``cam_double_rest``) closes nothing. ``None`` for a path without a rest phase.
    """
    rests = [(order, name) for order, name in sorted(phases) if is_rest_phase(name)]
    return next((name for order, name in rests if order == anchor), rests[0][1] if rests else None)
