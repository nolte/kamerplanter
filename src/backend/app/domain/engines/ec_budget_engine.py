"""EC-Budget calculation engine.

Implements REQ-004-A: 3-stage pipeline — water mix → EC budget → fertilizer dosing.
Calculates how to distribute available EC headroom among silicate, CalMag,
base fertilizers, and pH reserve.
"""

from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.common.enums import FertilizerType, PhaseName, SubstrateType
from app.domain.models.fertilizer import DEFAULT_MIXING_PRIORITY

# ── Constants ────────────────────────────────────────────────────────

# EC_MAX table: substrate × phase → (min, max) mS/cm
# Source: REQ-004-A §4.2
EC_MAX_TABLE: dict[SubstrateType, dict[PhaseName, tuple[float, float]]] = {
    SubstrateType.HYDRO_SOLUTION: {
        PhaseName.SEEDLING: (0.8, 1.2),
        PhaseName.VEGETATIVE: (1.6, 2.4),
        PhaseName.FLOWERING: (1.8, 2.8),
        PhaseName.FLUSHING: (0.0, 0.3),
    },
    SubstrateType.COCO: {
        PhaseName.SEEDLING: (0.8, 1.0),
        PhaseName.VEGETATIVE: (1.6, 2.0),
        PhaseName.FLOWERING: (1.8, 2.4),
        PhaseName.FLUSHING: (0.0, 0.3),
    },
    SubstrateType.SOIL: {
        PhaseName.SEEDLING: (0.4, 0.6),
        PhaseName.VEGETATIVE: (0.8, 1.4),
        PhaseName.FLOWERING: (1.0, 1.6),
        PhaseName.FLUSHING: (0.0, 0.3),
    },
}

# Alkalinity-based pH reserve (mS/cm)
PH_RESERVE: dict[str, float] = {
    "soft": 0.02,  # < 50 ppm alkalinity
    "medium": 0.03,  # 50–150 ppm
    "hard": 0.05,  # > 150 ppm
}

# Extra EC reserve per uncertain fertilizer
UNCERTAIN_EC_RESERVE = 0.15  # mS/cm

# Fresh coco CalMag boost (cycles_used == 0)
FRESH_COCO_CALMAG_BOOST = 0.20  # +20%

# Fallback max dose if not specified on product
SYSTEM_MAX_ML_PER_LITER = 20.0


# ── Canonical EC math (single source of truth — DUP-B7) ──────────────


def compute_ec_net(target_ec: float, base_water_ec: float) -> float:
    """EC_net = EC_target − EC_mix, clamped to ≥ 0 (REQ-004-A §4.1)."""
    return max(0.0, target_ec - base_water_ec)


def ph_reserve_for_alkalinity(alkalinity_ppm: float) -> float:
    """pH reserve staircase by water alkalinity (REQ-004-A §4.4).

    soft < 50 ppm → 0.02 mS, medium 50–150 ppm → 0.03 mS, hard > 150 ppm → 0.05 mS.
    """
    if alkalinity_ppm < 50:
        return PH_RESERVE["soft"]
    if alkalinity_ppm <= 150:
        return PH_RESERVE["medium"]
    return PH_RESERVE["hard"]


def scaling_factor_for(fertilizer_type: FertilizerType, factor: float) -> float:
    """The factor a product's recipe dose is scaled by (REQ-004-A §5.2).

    Only the base fertilizer follows the EC budget upwards. Every other type (additive, booster, CalMag, ...) has a
    dose of its own: it is lowered with the rest but never raised above the recipe. The base does not make up for it,
    so the solution then ends below the target - too little is the safer side.
    """
    return factor if fertilizer_type == FertilizerType.BASE else min(factor, 1.0)


def cap_dose(
    product_name: str, ml_per_liter: float, max_dose: float | None, warnings: list[str], *, origin: str = "calculated"
) -> float:
    """``ml_per_liter`` held to the maximum of the product, with a warning when it cuts (REQ-004-A §5.5)."""
    if max_dose is None or ml_per_liter <= max_dose:
        return ml_per_liter
    warnings.append(f"{product_name}: dose capped at {max_dose} ml/L ({origin} {ml_per_liter:.2f} ml/L)")
    return max_dose


# ── Input / output models ────────────────────────────────────────────


class EcBudgetFertilizerInput(BaseModel):
    """One fertilizer in the EC budget calculation."""

    key: str
    product_name: str
    ec_contribution_per_ml: float = Field(ge=0)
    ec_contribution_uncertain: bool = False
    max_dose_ml_per_liter: float | None = None
    fertilizer_type: FertilizerType = FertilizerType.BASE
    mixing_priority: int = DEFAULT_MIXING_PRIORITY


class EcBudgetInput(BaseModel):
    """All inputs for a single EC budget calculation."""

    base_water_ec: float = Field(ge=0, description="EC of blended water (mS/cm)")
    target_ec: float = Field(gt=0, description="Desired final EC (mS/cm)")
    alkalinity_ppm: float = Field(default=0, ge=0, description="Water alkalinity in ppm CaCO3")
    substrate: SubstrateType = SubstrateType.COCO
    phase: PhaseName = PhaseName.VEGETATIVE
    volume_liters: float = Field(gt=0, description="Target solution volume")
    fertilizers: list[EcBudgetFertilizerInput] = Field(default_factory=list)
    recipe_ml_per_liter: dict[str, float] = Field(
        default_factory=dict,
        description="Manufacturer recipe: fertilizer key → ml/L",
    )
    # Optional pre-deduction products
    calmag_key: str | None = None
    calmag_dose_ml_per_liter: float | None = Field(default=None, ge=0)
    calmag_ec_per_ml: float = Field(default=0, ge=0)
    calmag_max_dose_ml_per_liter: float | None = None
    calmag_name: str | None = None
    calmag_mixing_priority: int = DEFAULT_MIXING_PRIORITY
    silicate_key: str | None = None
    silicate_dose_ml_per_liter: float | None = Field(default=None, ge=0)
    silicate_ec_per_ml: float = Field(default=0, ge=0)
    silicate_max_dose_ml_per_liter: float | None = None
    silicate_name: str | None = None
    silicate_mixing_priority: int = DEFAULT_MIXING_PRIORITY
    # Substrate cycles
    substrate_cycles_used: int | None = None
    # Temperature correction
    measured_ec: float | None = Field(default=None, ge=0)
    measured_temp_celsius: float | None = None


class EcSegment(BaseModel):
    """One segment of the EC budget bar."""

    label: str
    ec_contribution: float
    color_hint: str
    ml_per_liter: float = 0
    total_ml: float = 0
    warning: str | None = None


class EcBudgetResult(BaseModel):
    """Complete EC budget calculation result."""

    ec_mix: float
    ec_net: float
    ec_silicate: float = 0
    ec_calmag: float = 0
    ec_fertilizers: float = 0
    ec_ph_reserve: float = 0
    ec_final: float = 0
    ec_max: float
    ec_target: float
    ec_at_25_corrected: float | None = None
    tolerance: float
    valid: bool = True
    living_soil_bypass: bool = False
    equal_split: bool = Field(default=False, description="No recipe: several base fertilizers got equal EC shares")
    segments: list[EcSegment] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    dosage_table: list[dict] = Field(default_factory=list)
    dosage_instructions: list[str] = Field(default_factory=list)


# ── Mixing order ─────────────────────────────────────────────────────

# Goes into the water before everything listed after it. Only used to WARN: the order itself comes from the stored
# priorities and nothing else (REQ-004).
EXPECTED_ORDER = (FertilizerType.SILICATE, FertilizerType.CALMAG, FertilizerType.BASE)
LATE_RISK = {
    FertilizerType.SILICATE: "Silicate can precipitate with calcium and magnesium",
    FertilizerType.CALMAG: "Calcium can precipitate with sulfate and phosphate",
}


@dataclass(frozen=True)
class _Addition:
    """One product that goes into the water. Without a dose it has no ``row``, without EC no ``segment``."""

    name: str
    fertilizer_type: FertilizerType
    mixing_priority: int
    instruction: str
    segment: EcSegment | None = None
    row: dict[str, object] | None = None


def mixing_order_warnings(additions: list[_Addition]) -> list[str]:
    """Name each silicate or CalMag whose stored priority puts it after a product it has to precede."""
    warnings: list[str] = []
    for position, late in enumerate(additions):
        if late.fertilizer_type not in LATE_RISK:
            continue
        rank = EXPECTED_ORDER.index(late.fertilizer_type)
        before = [a for a in additions[:position] if a.fertilizer_type in EXPECTED_ORDER[rank + 1 :]]
        if before:
            names = ", ".join(f"{a.name} (priority {a.mixing_priority})" for a in before)
            warnings.append(
                f"Mixing order: {late.name} (priority {late.mixing_priority}) comes after {names}. "
                f"{LATE_RISK[late.fertilizer_type]}. Check the mixing priorities of these products before you mix."
            )
    return warnings


# ── Engine ────────────────────────────────────────────────────────────


class EcBudgetCalculator:
    """EC budget calculation engine (REQ-004-A)."""

    @staticmethod
    def correct_ec_at_25(measured_ec: float, temp_celsius: float) -> float:
        """Temperature-correct an EC reading to reference 25 °C.

        Formula: EC@25 = EC_measured / (1 + 0.02 × (T - 25))
        """
        factor = 1 + 0.02 * (temp_celsius - 25)
        if factor <= 0:
            return measured_ec
        return round(measured_ec / factor, 4)

    def calculate(self, inp: EcBudgetInput) -> EcBudgetResult:
        """Run the full EC budget pipeline."""
        warnings: list[str] = []
        segments: list[EcSegment] = []
        additions: list[_Addition] = []

        # ── Living Soil bypass ────────────────────────────────────
        if inp.substrate == SubstrateType.LIVING_SOIL:
            warnings.append(
                "Living Soil: EC-based dosing is not applicable. "
                "Use organic amendments (compost tea, top dress, g/m²) "
                "as per REQ-004 organic fertilization guidelines."
            )
            return EcBudgetResult(
                ec_mix=inp.base_water_ec,
                ec_net=0,
                ec_max=0,
                ec_target=inp.target_ec,
                tolerance=0,
                valid=True,
                living_soil_bypass=True,
                warnings=warnings,
            )

        # ── Temperature correction ────────────────────────────────
        ec_at_25: float | None = None
        if inp.measured_ec is not None and inp.measured_temp_celsius is not None:
            ec_at_25 = self.correct_ec_at_25(inp.measured_ec, inp.measured_temp_celsius)

        # ── EC max lookup ─────────────────────────────────────────
        phase_table = EC_MAX_TABLE.get(inp.substrate, EC_MAX_TABLE[SubstrateType.SOIL])
        ec_range = phase_table.get(inp.phase, (0.8, 2.0))
        ec_max = ec_range[1]

        # ── Base water segment ────────────────────────────────────
        ec_mix = inp.base_water_ec
        segments.append(
            EcSegment(
                label="Base water",
                ec_contribution=ec_mix,
                color_hint="bluegrey",
            )
        )

        # ── EC net ────────────────────────────────────────────────
        ec_net = compute_ec_net(inp.target_ec, ec_mix)
        if ec_net <= 0:
            warnings.append(
                f"Base water EC ({ec_mix} mS) meets or exceeds target EC ({inp.target_ec} mS). "
                "Increase RO percentage or lower target EC."
            )

        remaining = ec_net

        # ── pH reserve ────────────────────────────────────────────
        ph_reserve = ph_reserve_for_alkalinity(inp.alkalinity_ppm)

        # ── One entry per product ─────────────────────────────────
        zeroed = self._entered_as_zero(inp, warnings)
        silicate_dose, calmag_dose = self._slot_doses(inp, zeroed, warnings)
        slot_keys = {
            key for key, dose in ((inp.silicate_key, silicate_dose), (inp.calmag_key, calmag_dose)) if key and dose > 0
        }
        settled = slot_keys | zeroed
        # Sorted before the split as well, so that doses and warnings do not depend on the order of the request.
        listed = sorted(self._listed_once(inp.fertilizers, zeroed, warnings), key=lambda f: f.mixing_priority)

        # ── Silicate pre-deduction ────────────────────────────────
        ec_silicate = 0.0
        if inp.silicate_key and silicate_dose > 0:
            dose = cap_dose(
                "Silicate",
                silicate_dose,
                inp.silicate_max_dose_ml_per_liter,
                warnings,
                origin="requested",
            )
            ec_silicate = dose * inp.silicate_ec_per_ml
            remaining -= ec_silicate

            name = inp.silicate_name or inp.silicate_key
            total_ml = round(dose * inp.volume_liters, 1)
            additions.append(
                _Addition(
                    name=name,
                    fertilizer_type=FertilizerType.SILICATE,
                    mixing_priority=inp.silicate_mixing_priority,
                    instruction=f"Add silicate ({name}): {total_ml}ml ({dose} ml/L) — stir well, wait 5 min",
                    segment=EcSegment(
                        label="Silicate",
                        ec_contribution=ec_silicate,
                        color_hint="teal",
                        ml_per_liter=dose,
                        total_ml=total_ml,
                    )
                    if ec_silicate > 0
                    else None,
                    row={
                        "key": inp.silicate_key,
                        "product_name": name,
                        "ml_per_liter": round(dose, 2),
                        "total_ml": total_ml,
                        "ec_contribution": round(ec_silicate, 3),
                    },
                )
            )

        # ── CalMag pre-deduction ──────────────────────────────────
        ec_calmag = 0.0
        if inp.calmag_key and calmag_dose > 0:
            dose = calmag_dose

            # Fresh coco boost
            if (
                inp.substrate == SubstrateType.COCO
                and inp.substrate_cycles_used is not None
                and inp.substrate_cycles_used == 0
            ):
                dose = round(dose * (1 + FRESH_COCO_CALMAG_BOOST), 2)
                warnings.append(
                    f"Fresh coco (first use): CalMag dose increased by {FRESH_COCO_CALMAG_BOOST:.0%} to {dose} ml/L"
                )

            wanted = dose
            dose = cap_dose("CalMag", wanted, inp.calmag_max_dose_ml_per_liter, warnings, origin="requested")
            if dose < wanted:
                warnings.append("CalMag: the calcium and magnesium correction remains incomplete at this dose.")

            ec_calmag = dose * inp.calmag_ec_per_ml
            remaining -= ec_calmag

            name = inp.calmag_name or inp.calmag_key
            total_ml = round(dose * inp.volume_liters, 1)
            additions.append(
                _Addition(
                    name=name,
                    fertilizer_type=FertilizerType.CALMAG,
                    mixing_priority=inp.calmag_mixing_priority,
                    instruction=f"Add CalMag ({name}): {total_ml}ml ({dose} ml/L) — mix thoroughly",
                    segment=EcSegment(
                        label="CalMag",
                        ec_contribution=ec_calmag,
                        color_hint="orange",
                        ml_per_liter=dose,
                        total_ml=total_ml,
                    )
                    if ec_calmag > 0
                    else None,
                    row={
                        "key": inp.calmag_key,
                        "product_name": name,
                        "ml_per_liter": round(dose, 2),
                        "total_ml": total_ml,
                        "ec_contribution": round(ec_calmag, 3),
                    },
                )
            )

        # ── Subtract pH reserve from remaining ────────────────────
        remaining -= ph_reserve

        # ── Fertilizer dosing (recipe scaling or equal share) ─────
        ec_fertilizers = 0.0
        with_ec = [f for f in listed if f.ec_contribution_per_ml > 0]
        ferts = [f for f in with_ec if f.key not in settled]
        slot_ec = {inp.silicate_key: ec_silicate} if ec_silicate > 0 else {}
        if ec_calmag > 0:
            slot_ec[inp.calmag_key] = ec_calmag
        skipped = [(f, slot_ec.get(f.key, 0.0)) for f in with_ec if f.key in settled]

        # Track uncertain fertilizers for reserve, including a listed product that is not dosed from the list
        uncertain_ferts = [f for f in with_ec if f.ec_contribution_uncertain]
        uncertain_reserve_total = UNCERTAIN_EC_RESERVE * len(uncertain_ferts)
        remaining -= uncertain_reserve_total

        if uncertain_ferts:
            for uf in uncertain_ferts:
                warnings.append(
                    f"{uf.product_name}: EC contribution is uncertain. "
                    f"Extra {UNCERTAIN_EC_RESERVE} mS reserve applied. Measure EC after adding."
                )

        # Pre-deductions (silicate + CalMag + reserves) may exceed the net budget.
        # Warn explicitly instead of silently skipping fertilizer dosing.
        if ec_net > 0 and remaining <= 0 and ferts:
            warnings.append(
                f"Pre-deductions (silicate/CalMag/reserves) consume the entire EC net budget "
                f"({ec_net:.2f} mS). No headroom left for base fertilizers — reduce CalMag/silicate "
                f"dose or raise target EC."
            )

        equal_split = False
        if remaining > 0 and ferts:
            doses, equal_split = self._distribute(ferts, skipped, inp.recipe_ml_per_liter, remaining, warnings)
            for f in ferts:
                if f.key in doses:
                    ml_per_liter = doses[f.key]
                    ec_contrib = ml_per_liter * f.ec_contribution_per_ml
                    ec_fertilizers += ec_contrib
                    additions.append(self._dosed(f, ml_per_liter, ec_contrib, inp.volume_liters))
                elif f.fertilizer_type != FertilizerType.BASE:
                    additions.extend(self._undosed(f))
        elif ferts:
            # The budget warnings above speak of the base fertilizers; an additive needs its own.
            warnings.extend(
                f"{f.product_name}: not dosed, because no EC budget is left for it."
                for f in ferts
                if f.fertilizer_type != FertilizerType.BASE
            )

        # ── Products without EC: the budget cannot dose them, but they are in the solution (§5.4) ──
        for f in listed:
            if f.ec_contribution_per_ml > 0 or f.key in settled:
                continue
            entered = inp.recipe_ml_per_liter.get(f.key, 0.0)
            if entered > 0:
                dose = cap_dose(f.product_name, entered, f.max_dose_ml_per_liter, warnings, origin="entered")
                additions.append(self._dosed(f, dose, 0.0, inp.volume_liters))
            else:
                warnings.append(
                    f"{f.product_name}: not dosed. Its stored EC contribution is 0, so no dose can be calculated. "
                    f"{self._how_to_add(f)}"
                )
                additions.extend(self._undosed(f))

        # ── Mixing order: the stored priority decides, for pre-deducted products too (REQ-004-A §5.4) ──
        # Stable: at the same priority silicate, CalMag and then the products in the given order.
        additions.sort(key=lambda a: a.mixing_priority)
        warnings.extend(mixing_order_warnings(additions))
        segments.extend(a.segment for a in additions if a.segment is not None)
        steps = [
            f"Fill container with {inp.volume_liters}L of blended water (EC {ec_mix} mS)",
            *(a.instruction for a in additions),
            "Adjust pH to target — stir and wait 5 min",
            "Verify final EC reading",
        ]

        # ── pH reserve segment ────────────────────────────────────
        segments.append(
            EcSegment(
                label="pH reserve",
                ec_contribution=ph_reserve,
                color_hint="grey",
            )
        )

        # ── Final EC ──────────────────────────────────────────────
        ec_final = ec_mix + ec_silicate + ec_calmag + ec_fertilizers + ph_reserve

        # ── Validation ────────────────────────────────────────────
        tolerance = max(0.1, inp.target_ec * 0.10)
        valid = True

        if ec_final > ec_max:
            valid = False
            warnings.append(
                f"Final EC ({ec_final:.2f} mS) exceeds phase/substrate maximum "
                f"({ec_max:.1f} mS) for {inp.phase.value} on {inp.substrate.value}."
            )

        if abs(ec_final - inp.target_ec) > tolerance:
            valid = False
            warnings.append(
                f"Final EC ({ec_final:.2f} mS) deviates from target ({inp.target_ec:.2f} mS) "
                f"by {abs(ec_final - inp.target_ec):.2f} mS (tolerance ±{tolerance:.2f} mS)."
            )

        return EcBudgetResult(
            ec_mix=round(ec_mix, 4),
            ec_net=round(ec_net, 4),
            ec_silicate=round(ec_silicate, 4),
            ec_calmag=round(ec_calmag, 4),
            ec_fertilizers=round(ec_fertilizers, 4),
            ec_ph_reserve=ph_reserve,
            ec_final=round(ec_final, 4),
            ec_max=ec_max,
            ec_target=inp.target_ec,
            ec_at_25_corrected=ec_at_25,
            tolerance=tolerance,
            valid=valid,
            living_soil_bypass=False,
            equal_split=equal_split,
            segments=segments,
            warnings=warnings,
            dosage_table=[a.row for a in additions if a.row is not None],
            dosage_instructions=[f"{number}. {step}" for number, step in enumerate(steps, start=1)],
        )

    @staticmethod
    def _entered_as_zero(inp: EcBudgetInput, warnings: list[str]) -> set[str]:
        """The products with a 0 in a slot or in the list. 0 is the lowest dose of all, ``None`` is no entry."""
        entries = [
            (inp.silicate_key, inp.silicate_name, inp.silicate_dose_ml_per_liter),
            (inp.calmag_key, inp.calmag_name, inp.calmag_dose_ml_per_liter),
            *((f.key, f.product_name, inp.recipe_ml_per_liter.get(f.key)) for f in inp.fertilizers),
        ]
        names = {key: name or key for key, name, dose in entries if key and dose == 0}
        warnings.extend(f"{name}: not dosed, because a dose of 0 was entered for it." for name in names.values())
        return set(names)

    @staticmethod
    def _slot_doses(inp: EcBudgetInput, zeroed: set[str], warnings: list[str]) -> tuple[float, float]:
        """The dose of the silicate and the CalMag slot, 0 for a slot that is not used.

        A product entered twice is dosed once, with the lower dose: too little is the safer side, and the form fills
        in a slot dose by itself, so the slot is not always what the user meant.
        """
        recipe = inp.recipe_ml_per_liter
        listed = {f.key for f in inp.fertilizers}

        def entered_in(label: str, key: str | None, name: str | None, dose: float | None) -> float:
            if key is None or key in zeroed:
                return 0.0
            if dose is None and key not in listed and inp.silicate_key != inp.calmag_key:
                warnings.append(f"{name or key}: not dosed, because the {label} field has no dose.")
            return dose or 0.0

        silicate = entered_in("silicate", inp.silicate_key, inp.silicate_name, inp.silicate_dose_ml_per_liter)
        calmag = entered_in("CalMag", inp.calmag_key, inp.calmag_name, inp.calmag_dose_ml_per_liter)

        if inp.silicate_key == inp.calmag_key and silicate > 0 and calmag > 0:
            name = inp.silicate_name or inp.silicate_key
            silicate, calmag = min(silicate, calmag), 0.0
            warnings.append(
                f"{name}: entered as both silicate and CalMag. It is dosed once, with the lower dose ({silicate} ml/L)."
            )

        def reconciled(label: str, key: str | None, name: str | None, dose: float) -> float:
            if key is None or dose <= 0 or key not in listed:
                return dose
            text = f"{name or key}: the list entry was skipped, because the {label} field already doses this product."
            entered = recipe.get(key, 0.0)
            if entered > 0 and entered != dose:
                text += f" The doses differ ({dose} and {entered} ml/L); the lower one counts."
                dose = min(dose, entered)
            warnings.append(text)
            return dose

        return (
            reconciled("silicate", inp.silicate_key, inp.silicate_name, silicate),
            reconciled("CalMag", inp.calmag_key, inp.calmag_name, calmag),
        )

    @staticmethod
    def _listed_once(
        ferts: list[EcBudgetFertilizerInput], zeroed: set[str], warnings: list[str]
    ) -> list[EcBudgetFertilizerInput]:
        """The listed products without repetitions; a repeated one would be dosed once per entry."""
        once: dict[str, EcBudgetFertilizerInput] = {}
        repeated: dict[str, str] = {}
        for f in ferts:
            if f.key in once:
                repeated[f.key] = f.product_name
            once.setdefault(f.key, f)
        warnings.extend(
            f"{name}: listed more than once. It is dosed once, with the lowest dose entered."
            for key, name in repeated.items()
            if key not in zeroed
        )
        return list(once.values())

    @staticmethod
    def _how_to_add(f: EcBudgetFertilizerInput) -> str:
        """What to do with a product that has no dose. A pH adjuster is added until the pH fits, not by dose."""
        if f.fertilizer_type == FertilizerType.PH_ADJUSTER:
            return "Use it in the step that adjusts the pH; its EC is not part of this result."
        return "Add it at the manufacturer's dose; its EC is not part of this result."

    @staticmethod
    def _undosed(f: EcBudgetFertilizerInput) -> list[_Addition]:
        """The step of a product without a dose: its warning asks to add it, the step says when it goes in.

        None for a pH adjuster, which belongs in the pH step.
        """
        if f.fertilizer_type == FertilizerType.PH_ADJUSTER:
            return []
        return [
            _Addition(
                name=f.product_name,
                fertilizer_type=f.fertilizer_type,
                mixing_priority=f.mixing_priority,
                instruction=f"Add {f.product_name}: use the manufacturer's dose (not calculated here) — mix thoroughly",
            )
        ]

    @staticmethod
    def _dosed(f: EcBudgetFertilizerInput, ml_per_liter: float, ec_contrib: float, volume_liters: float) -> _Addition:
        """The segment, table row and step of a product with a calculated dose."""
        total_ml = round(ml_per_liter * volume_liters, 1)
        return _Addition(
            name=f.product_name,
            fertilizer_type=f.fertilizer_type,
            mixing_priority=f.mixing_priority,
            instruction=f"Add {f.product_name}: {total_ml}ml ({round(ml_per_liter, 2)} ml/L) — mix thoroughly",
            segment=EcSegment(
                label=f.product_name,
                ec_contribution=round(ec_contrib, 3),
                color_hint="green",
                ml_per_liter=round(ml_per_liter, 2),
                total_ml=total_ml,
            )
            if ec_contrib > 0
            else None,
            row={
                "key": f.key,
                "product_name": f.product_name,
                "ml_per_liter": round(ml_per_liter, 2),
                "total_ml": total_ml,
                "ec_contribution": round(ec_contrib, 3),
            },
        )

    @staticmethod
    def _distribute(
        ferts: list[EcBudgetFertilizerInput],
        skipped: list[tuple[EcBudgetFertilizerInput, float]],
        recipe: dict[str, float],
        budget: float,
        warnings: list[str],
    ) -> tuple[dict[str, float], bool]:
        """Split the EC budget among the products (REQ-004-A §5.2), each dose held to its maximum.

        Returns the dose per product key, and whether several base fertilizers got equal shares for want of a recipe.

        A recipe that names a base fertilizer is scaled as a whole. Without one the base fertilizers share what the
        additives leave: an entered additive must not turn them off, and an additive never fills the budget itself.

        ``skipped`` are the listed products that a slot doses or that were entered with 0, with the EC they got from
        the slot. They keep their place in the recipe and among the equal shares, filled by that EC. Without this,
        leaving them out would hand their part to the other products and raise those by more than the EC it freed.
        """

        def capped(f: EcBudgetFertilizerInput, dose: float) -> float:
            return cap_dose(f.product_name, dose, f.max_dose_ml_per_liter or SYSTEM_MAX_ML_PER_LITER, warnings)

        dosed = [f for f in ferts if recipe.get(f.key, 0.0) > 0]
        bases = [f for f in ferts if f.fertilizer_type == FertilizerType.BASE]
        skipped_recipe = [(f, ec) for f, ec in skipped if recipe.get(f.key, 0.0) > 0]
        skipped_bases = [(f, ec) for f, ec in skipped if f.fertilizer_type == FertilizerType.BASE]
        scaled = any(f.fertilizer_type == FertilizerType.BASE for f in (*dosed, *(f for f, _ in skipped_recipe)))
        ec_recipe = sum(recipe[f.key] * f.ec_contribution_per_ml for f in dosed)
        k = budget / ec_recipe if ec_recipe > 0 else 0.0
        if ec_recipe > 0 and skipped_recipe:
            whole = ec_recipe + sum(recipe[f.key] * f.ec_contribution_per_ml for f, _ in skipped_recipe)
            k = min(k, (budget + sum(ec for _, ec in skipped_recipe)) / whole)

        doses: dict[str, float] = {}
        for f in dosed:
            entered = recipe[f.key]
            factor = scaling_factor_for(f.fertilizer_type, k)
            if scaled and factor < k:
                warnings.append(
                    f"{f.product_name}: kept at the recipe dose of {entered:.2f} ml/L; "
                    f"only the base fertilizer is raised to reach the target EC."
                )
            doses[f.key] = capped(f, factor * entered)

        shares = 0
        rest = budget - sum(doses[f.key] * f.ec_contribution_per_ml for f in dosed)
        share = rest / len(bases) if bases else 0.0
        if skipped_bases:
            share = min(share, (rest + sum(ec for _, ec in skipped_bases)) / (len(bases) + len(skipped_bases)))
        for f in ferts:
            if f.key in doses:
                continue
            if f.fertilizer_type != FertilizerType.BASE:
                warnings.append(
                    f"{f.product_name}: not dosed. Its type is '{f.fertilizer_type.value}', not 'base', and there is "
                    f"no recipe dose for it. {EcBudgetCalculator._how_to_add(f)}"
                )
            elif scaled:
                warnings.append(f"{f.product_name}: not dosed, because the recipe has no dose for it.")
            elif rest > 1e-9:
                doses[f.key] = capped(f, share / f.ec_contribution_per_ml)
                shares += 1
            else:
                warnings.append(f"{f.product_name}: not dosed, the additives already use the whole EC budget.")

        return doses, shares > 1
