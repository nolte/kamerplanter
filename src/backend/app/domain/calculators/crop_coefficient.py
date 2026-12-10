"""REQ-037 — crop-coefficient (Kc) resolution cascade (§2.1, §3.2).

The crop coefficient Kc scales reference evapotranspiration ET₀ into the
crop-specific ETc (``ETc = ET₀ × Kc``). Kc is resolved through a deterministic
five-tier cascade so a precise value always wins over a coarse default:

1. **Growth phase** — ``GrowthPhase.crop_coefficient_kc`` (source ``phase``).
2. **Species** — ``Species.default_crop_coefficient_kc`` (source ``species``).
3. **Plant-type table** — :data:`KC_DEFAULTS` at the season ``stage`` (source
   ``plant_type_default``). The plant type is passed by the caller or, for the
   category ``herb``, bridged through :data:`PLANT_TYPE_BY_CATEGORY`.
4. **Plant-category fallback** — :data:`KC_CATEGORY_FALLBACK`, one value per
   category (source ``category_default``).
5. **Global default** — :data:`GLOBAL_DEFAULT_KC` (0.8) (source ``global_default``).

``stage`` defaults to ``mid`` because no caller can derive a season stage yet:
which growth phase maps to which stage is not decided (REQ-037 §3.2).

Every table value is either read from a row of FAO-56 Table 12 (named in
:attr:`KcProfile.fao56_row`) or an unsourced default. The tables mirror the
spec row for row; ``tests/unit/guards/test_req037_kc_tables_match_spec.py``
keeps them equal.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.common.enums import KcPlantType, KcStage, PlantCategory
from app.domain.calculators.evapotranspiration_calculator import GLOBAL_DEFAULT_KC

#: Where a resolved Kc originated (surfaced to the API/UI).
KcSource = Literal["phase", "species", "plant_type_default", "category_default", "global_default"]


@dataclass(frozen=True, slots=True)
class KcProfile:
    """Kc of one plant type across the three FAO-56 season stages.

    ``fao56_row`` names the FAO-56 Table 12 row the three values are read from;
    ``None`` marks an unsourced default (no citation exists).
    """

    initial: float
    mid: float
    late: float
    fao56_row: str | None = None

    def for_stage(self, stage: KcStage) -> float:
        """The Kc of this profile at ``stage``.

        A stage given as its plain value (``"late"``) reads the same row; an unknown
        stage raises ``ValueError`` instead of silently answering with ``mid``.
        """
        value: float = getattr(self, KcStage(stage).value)
        return value


#: Kc per plant type and season stage (REQ-037 §2.1, "Kc-Default-Tabelle").
KC_DEFAULTS: dict[KcPlantType, KcProfile] = {
    KcPlantType.VEGETABLE_LEAFY: KcProfile(0.70, 1.05, 0.95, "a. Small Vegetables"),
    KcPlantType.VEGETABLE_FRUIT: KcProfile(0.60, 1.15, 0.80, "b. Vegetables - Solanum Family (Solanaceae)"),
    KcPlantType.VEGETABLE_ROOT: KcProfile(0.50, 1.10, 0.95, "d. Roots and Tubers"),
    KcPlantType.HERB: KcProfile(0.50, 0.95, 0.90),
    KcPlantType.CANNABIS: KcProfile(0.40, 1.10, 0.90),
    KcPlantType.BERRY: KcProfile(0.30, 1.05, 0.50, "m. Grapes and Berries: Berries (bushes)"),
    KcPlantType.SHRUB: KcProfile(0.50, 1.05, 0.85),
    KcPlantType.TREE: KcProfile(
        0.45, 0.95, 0.70, "n. Fruit Trees: Apples, Cherries, Pears - no ground cover, killing frost"
    ),
    KcPlantType.LAWN: KcProfile(0.90, 0.95, 0.95, "j. Forages: Turf grass - cool season"),
    KcPlantType.GREEN_MANURE: KcProfile(0.90, 1.00, 0.95),
}

#: Single mid-season Kc per plant category for species without a plant type
#: (REQ-037 §2.1, "Rückfall je Pflanzenkategorie"). All values are unsourced
#: defaults: FAO-56 has no such categories. ``herb`` is absent on purpose — it
#: reads the ``herb`` row of :data:`KC_DEFAULTS` via :data:`PLANT_TYPE_BY_CATEGORY`.
KC_CATEGORY_FALLBACK: dict[PlantCategory, float] = {
    PlantCategory.OUTDOOR_VEGETABLE: 1.05,
    PlantCategory.OUTDOOR_ORNAMENTAL: 0.9,
    PlantCategory.BALCONY_PLANT: 0.9,
    PlantCategory.BULB_TUBER: 0.85,
    PlantCategory.TROPICAL_FOLIAGE: 0.8,
    PlantCategory.INDOOR_HOUSEPLANT: 0.75,
    PlantCategory.ORCHID: 0.7,
    PlantCategory.SUCCULENT_CACTUS: 0.4,
}

#: The only unambiguous category -> plant-type bridge. Other categories have no
#: single plant type (``outdoor_vegetable`` spans leafy, fruit and root vegetables).
PLANT_TYPE_BY_CATEGORY: dict[PlantCategory, KcPlantType] = {
    PlantCategory.HERB: KcPlantType.HERB,
}

#: Valid Kc range (FAO-56): bare/dormant surfaces sit near the low end, dense
#: fully-developed canopies with advection can exceed 1.2.
_KC_MIN = 0.1
_KC_MAX = 1.5


def resolve_kc(
    *,
    phase_kc: float | None = None,
    species_kc: float | None = None,
    plant_type: KcPlantType | None = None,
    stage: KcStage = KcStage.MID,
    plant_category: PlantCategory | None = None,
) -> tuple[float, KcSource]:
    """Resolve the effective crop coefficient and its provenance.

    Applies the phase → species → plant type (at ``stage``) → category → global
    cascade and clamps the result to the FAO-56 range ``[0.1, 1.5]``. An explicit
    ``plant_type`` wins over the type bridged from ``plant_category``.
    """
    if phase_kc is not None:
        return _clamp(phase_kc), "phase"
    if species_kc is not None:
        return _clamp(species_kc), "species"
    effective_type = plant_type
    if effective_type is None and plant_category is not None:
        effective_type = PLANT_TYPE_BY_CATEGORY.get(plant_category)
    if effective_type is not None:
        return _clamp(KC_DEFAULTS[effective_type].for_stage(stage)), "plant_type_default"
    if plant_category is not None and plant_category in KC_CATEGORY_FALLBACK:
        return _clamp(KC_CATEGORY_FALLBACK[plant_category]), "category_default"
    return GLOBAL_DEFAULT_KC, "global_default"


def _clamp(value: float) -> float:
    return round(max(_KC_MIN, min(_KC_MAX, value)), 3)
