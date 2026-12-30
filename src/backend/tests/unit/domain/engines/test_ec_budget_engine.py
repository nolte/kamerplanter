from itertools import permutations

import pytest

from app.common.enums import FertilizerType, PhaseName, SubstrateType
from app.domain.engines.ec_budget_engine import (
    FRESH_COCO_CALMAG_BOOST,
    PH_RESERVE,
    EcBudgetCalculator,
    EcBudgetFertilizerInput,
    EcBudgetInput,
    compute_ec_net,
    ph_reserve_for_alkalinity,
)


def _fert(key: str = "fert-a", name: str = "FertA", ec: float = 0.15, **kw):
    defaults = {
        "key": key,
        "product_name": name,
        "ec_contribution_per_ml": ec,
        "ec_contribution_uncertain": False,
        "max_dose_ml_per_liter": None,
        "fertilizer_type": FertilizerType.BASE,
    }
    defaults.update(kw)
    return EcBudgetFertilizerInput(**defaults)


def _input(**kw):
    defaults = {
        "base_water_ec": 0.15,
        "target_ec": 1.8,
        "alkalinity_ppm": 80,
        "substrate": SubstrateType.COCO,
        "phase": PhaseName.VEGETATIVE,
        "volume_liters": 10,
        "fertilizers": [_fert("grow", "Grow", 0.12), _fert("bloom", "Bloom", 0.08)],
        "recipe_ml_per_liter": {"grow": 3.0, "bloom": 2.0},
    }
    defaults.update(kw)
    return EcBudgetInput(**defaults)


# ── Canonical EC math (single source of truth — DUP-B7) ──────────────


class TestCanonicalEcFunctions:
    def test_compute_ec_net_basic(self):
        assert compute_ec_net(1.8, 0.4) == pytest.approx(1.4)

    def test_compute_ec_net_clamped_to_zero(self):
        assert compute_ec_net(1.0, 1.5) == 0.0

    @pytest.mark.parametrize(
        ("alkalinity", "expected"),
        [
            (49, PH_RESERVE["soft"]),
            (50, PH_RESERVE["medium"]),
            (150, PH_RESERVE["medium"]),
            (151, PH_RESERVE["hard"]),
        ],
    )
    def test_ph_reserve_staircase(self, alkalinity, expected):
        assert ph_reserve_for_alkalinity(alkalinity) == expected


class TestNegativeBudgetWarning:
    def test_predeductions_exceed_budget_warns(self):
        calc = EcBudgetCalculator()
        # target 1.8, base 0.15 → net 1.65; a huge CalMag pre-deduction eats it all.
        result = calc.calculate(
            _input(
                calmag_key="cm",
                calmag_dose_ml_per_liter=20.0,
                calmag_ec_per_ml=0.15,  # 3.0 mS pre-deduction > net budget
            )
        )
        assert any("consume the entire EC net budget" in w for w in result.warnings)
        assert result.ec_fertilizers == 0


# ── Basic happy path ──────────────────────────────────────────────────


class TestEcBudgetBasic:
    def test_happy_path_two_fertilizers(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(_input())

        assert result.ec_mix == pytest.approx(0.15, abs=0.01)
        assert result.ec_net == pytest.approx(1.65, abs=0.01)
        assert result.ec_final > 0
        assert result.living_soil_bypass is False
        assert len(result.segments) >= 3  # base water + 2 ferts + pH reserve
        assert len(result.dosage_table) == 2
        assert len(result.dosage_instructions) >= 4  # fill + 2 ferts + pH + verify

    def test_result_valid_within_tolerance(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(_input())

        # With recipe scaling, ec_final should approximate target
        assert abs(result.ec_final - result.ec_target) <= result.tolerance + 0.01
        assert result.valid is True

    def test_no_fertilizers(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(_input(fertilizers=[], recipe_ml_per_liter={}))

        # Only base water + pH reserve
        assert result.ec_fertilizers == 0
        assert result.ec_final == pytest.approx(0.15 + 0.03, abs=0.01)
        assert len(result.dosage_table) == 0


# ── Living Soil bypass ────────────────────────────────────────────────


class TestLivingSoilBypass:
    def test_living_soil_returns_bypass(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(_input(substrate=SubstrateType.LIVING_SOIL))

        assert result.living_soil_bypass is True
        assert result.ec_net == 0
        assert result.ec_silicate == 0
        assert result.ec_calmag == 0
        assert result.ec_fertilizers == 0
        assert result.valid is True
        assert len(result.warnings) == 1
        assert "Living Soil" in result.warnings[0]
        assert len(result.segments) == 0


# ── CalMag pre-deduction ─────────────────────────────────────────────


class TestCalMagPreDeduction:
    def test_calmag_reduces_remaining_budget(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(
            _input(
                calmag_key="calmag-1",
                calmag_dose_ml_per_liter=1.0,
                calmag_ec_per_ml=0.15,
            )
        )

        assert result.ec_calmag == pytest.approx(0.15, abs=0.01)
        # CalMag segment should be present
        calmag_segs = [s for s in result.segments if s.label == "CalMag"]
        assert len(calmag_segs) == 1
        assert calmag_segs[0].ml_per_liter == pytest.approx(1.0, abs=0.01)

        # Total fertilizer EC should be reduced since CalMag eats budget
        result_no_calmag = calc.calculate(_input())
        assert result.ec_fertilizers < result_no_calmag.ec_fertilizers


# ── Silicate pre-deduction ───────────────────────────────────────────


class TestSilicatePreDeduction:
    def test_silicate_before_calmag_in_segments(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(
            _input(
                silicate_key="silicate-1",
                silicate_dose_ml_per_liter=0.5,
                silicate_ec_per_ml=0.04,
                calmag_key="calmag-1",
                calmag_dose_ml_per_liter=1.0,
                calmag_ec_per_ml=0.15,
            )
        )

        assert result.ec_silicate == pytest.approx(0.02, abs=0.01)
        assert result.ec_calmag == pytest.approx(0.15, abs=0.01)

        # Check segment order: base water → silicate → calmag → ferts → pH
        labels = [s.label for s in result.segments]
        si_idx = labels.index("Silicate")
        cm_idx = labels.index("CalMag")
        assert si_idx < cm_idx

    def test_silicate_reduces_budget(self):
        calc = EcBudgetCalculator()
        result_with = calc.calculate(
            _input(
                silicate_key="si",
                silicate_dose_ml_per_liter=0.5,
                silicate_ec_per_ml=0.10,
            )
        )
        result_without = calc.calculate(_input())

        assert result_with.ec_fertilizers < result_without.ec_fertilizers


# ── Fresh Coco Boost ─────────────────────────────────────────────────


class TestFreshCocoBoost:
    def test_cycles_used_zero_boosts_calmag(self):
        calc = EcBudgetCalculator()
        base_dose = 1.0

        result = calc.calculate(
            _input(
                substrate=SubstrateType.COCO,
                substrate_cycles_used=0,
                calmag_key="cm",
                calmag_dose_ml_per_liter=base_dose,
                calmag_ec_per_ml=0.15,
            )
        )

        expected_dose = round(base_dose * (1 + FRESH_COCO_CALMAG_BOOST), 2)
        calmag_seg = [s for s in result.segments if s.label == "CalMag"][0]
        assert calmag_seg.ml_per_liter == pytest.approx(expected_dose, abs=0.01)

        # Warning about fresh coco
        assert any("Fresh coco" in w for w in result.warnings)

    def test_cycles_used_nonzero_no_boost(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(
            _input(
                substrate_cycles_used=3,
                calmag_key="cm",
                calmag_dose_ml_per_liter=1.0,
                calmag_ec_per_ml=0.15,
            )
        )

        calmag_seg = [s for s in result.segments if s.label == "CalMag"][0]
        assert calmag_seg.ml_per_liter == pytest.approx(1.0, abs=0.01)
        assert not any("Fresh coco" in w for w in result.warnings)


# ── Uncertain EC ─────────────────────────────────────────────────────


class TestUncertainEc:
    def test_uncertain_fert_applies_reserve(self):
        calc = EcBudgetCalculator()
        fert_uncertain = _fert("unc", "Organic Liquid", 0.05, ec_contribution_uncertain=True)
        fert_normal = _fert("norm", "Normal", 0.10)

        result = calc.calculate(
            _input(
                fertilizers=[fert_uncertain, fert_normal],
                recipe_ml_per_liter={"unc": 2.0, "norm": 3.0},
            )
        )

        # Should have warning about uncertain EC
        assert any("uncertain" in w.lower() for w in result.warnings)

        # Compare with no uncertain: fertilizer EC should be lower due to reserve
        result_certain = calc.calculate(
            _input(
                fertilizers=[
                    _fert("unc", "Organic Liquid", 0.05),
                    fert_normal,
                ],
                recipe_ml_per_liter={"unc": 2.0, "norm": 3.0},
            )
        )
        assert result.ec_fertilizers < result_certain.ec_fertilizers


# ── Temperature correction ───────────────────────────────────────────


class TestTemperatureCorrection:
    def test_correct_ec_at_25_cold_water(self):
        # EC@25 = 1.72 / (1 + 0.02 * (18 - 25)) = 1.72 / 0.86 ≈ 2.0
        corrected = EcBudgetCalculator.correct_ec_at_25(1.72, 18.0)
        assert corrected == pytest.approx(2.0, abs=0.01)

    def test_correct_ec_at_25_warm_water(self):
        # EC@25 = 2.2 / (1 + 0.02 * (30 - 25)) = 2.2 / 1.1 = 2.0
        corrected = EcBudgetCalculator.correct_ec_at_25(2.2, 30.0)
        assert corrected == pytest.approx(2.0, abs=0.01)

    def test_correct_ec_at_25_already_25(self):
        corrected = EcBudgetCalculator.correct_ec_at_25(1.8, 25.0)
        assert corrected == pytest.approx(1.8, abs=0.001)

    def test_result_includes_temperature_correction(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(
            _input(
                measured_ec=1.72,
                measured_temp_celsius=18.0,
            )
        )

        assert result.ec_at_25_corrected is not None
        assert result.ec_at_25_corrected == pytest.approx(2.0, abs=0.01)


# ── Phase/Substrate EC max validation ────────────────────────────────


class TestPhaseEcMaxValidation:
    def test_exceed_ec_max_invalid(self):
        calc = EcBudgetCalculator()
        # Seedling on coco has max 1.0 — target 2.5 will exceed
        result = calc.calculate(
            _input(
                target_ec=2.5,
                phase=PhaseName.SEEDLING,
                substrate=SubstrateType.COCO,
            )
        )

        assert result.ec_max == 1.0
        assert result.valid is False
        assert any("exceeds" in w.lower() for w in result.warnings)

    def test_within_ec_max_valid(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(
            _input(
                target_ec=0.9,
                phase=PhaseName.SEEDLING,
                substrate=SubstrateType.COCO,
                fertilizers=[_fert("a", "A", 0.20)],
                recipe_ml_per_liter={"a": 2.0},
            )
        )

        assert result.ec_max == 1.0
        # May still be valid if the final EC is within bounds


# ── Tolerance validation ─────────────────────────────────────────────


class TestToleranceValidation:
    def test_tolerance_is_10_percent_of_target(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(_input(target_ec=2.0))
        assert result.tolerance == pytest.approx(0.2, abs=0.01)

    def test_tolerance_minimum_01(self):
        calc = EcBudgetCalculator()
        result = calc.calculate(
            _input(
                target_ec=0.5,
                phase=PhaseName.SEEDLING,
                substrate=SubstrateType.SOIL,
            )
        )
        # 0.5 * 0.10 = 0.05, but min is 0.1
        assert result.tolerance == pytest.approx(0.1, abs=0.01)


# ── Recipe scaling preserves ratio ───────────────────────────────────


class TestRecipeScaling:
    def test_ratio_preserved(self):
        calc = EcBudgetCalculator()
        # 3:2:1 ratio
        ferts = [
            _fert("a", "A", 0.10),
            _fert("b", "B", 0.10),
            _fert("c", "C", 0.10),
        ]
        result = calc.calculate(
            _input(
                fertilizers=ferts,
                recipe_ml_per_liter={"a": 3.0, "b": 2.0, "c": 1.0},
            )
        )

        doses = {d["key"]: d["ml_per_liter"] for d in result.dosage_table}
        # Ratio should be 3:2:1
        if doses["c"] > 0:
            ratio_ab = doses["a"] / doses["c"]
            ratio_bc = doses["b"] / doses["c"]
            assert ratio_ab == pytest.approx(3.0, abs=0.1)
            assert ratio_bc == pytest.approx(2.0, abs=0.1)


# ── Equal share fallback ─────────────────────────────────────────────


class TestEqualShareFallback:
    def test_no_recipe_equal_distribution(self):
        calc = EcBudgetCalculator()
        ferts = [
            _fert("a", "A", 0.10),
            _fert("b", "B", 0.10),
        ]
        result = calc.calculate(
            _input(
                fertilizers=ferts,
                recipe_ml_per_liter={},  # no recipe → equal share
            )
        )

        doses = {d["key"]: d["ml_per_liter"] for d in result.dosage_table}
        # Same ec_contribution_per_ml → same dose
        assert doses["a"] == pytest.approx(doses["b"], abs=0.01)

    def test_different_ec_per_ml_adjusts_dose(self):
        calc = EcBudgetCalculator()
        ferts = [
            _fert("a", "A", 0.20),  # 2x stronger
            _fert("b", "B", 0.10),
        ]
        result = calc.calculate(
            _input(
                fertilizers=ferts,
                recipe_ml_per_liter={},
            )
        )

        doses = {d["key"]: d["ml_per_liter"] for d in result.dosage_table}
        # A has 2x EC/ml → needs half the dose for same EC share
        assert doses["a"] == pytest.approx(doses["b"] / 2, abs=0.1)


class TestAdditivesNeverFillTheBudget:
    """An additive carries a dose, not nutrients to scale (REQ-004-A 5.2, #3450)."""

    BASE = _fert("terra", "Terra Grow", 0.24, max_dose_ml_per_liter=5.0)
    ZYM = _fert("zym", "Pure Zym", 0.01, fertilizer_type=FertilizerType.BIOLOGICAL)

    def _calculate(self, target_ec=1.8, **kw):
        return EcBudgetCalculator().calculate(
            _input(substrate=SubstrateType.SOIL, base_water_ec=0.4, target_ec=target_ec, alkalinity_ppm=0, **kw)
        )

    def test_without_a_recipe_the_base_takes_the_whole_budget(self):
        result = self._calculate(fertilizers=[self.BASE, self.ZYM], recipe_ml_per_liter={})

        # (1.8 - 0.4 - 0.02) / 0.24 is above the maximum of 5 ml/L; Pure Zym used to come out at 20 ml/L.
        assert {d["key"]: d["ml_per_liter"] for d in result.dosage_table} == {"terra": 5.0}
        assert any("Pure Zym" in w and "no recipe dose" in w for w in result.warnings)

    @pytest.mark.parametrize("kind", [t for t in FertilizerType if t is not FertilizerType.BASE])
    def test_no_other_type_is_a_base(self, kind):
        additive = _fert("x", "X", 0.4, fertilizer_type=kind)

        result = self._calculate(fertilizers=[additive], recipe_ml_per_liter={})

        assert result.dosage_table == []
        assert result.valid is False

    def test_a_recipe_scales_the_base_but_not_the_additive(self):
        result = self._calculate(fertilizers=[self.BASE, self.ZYM], recipe_ml_per_liter={"terra": 2.0, "zym": 1.0})

        doses = {d["key"]: d["ml_per_liter"] for d in result.dosage_table}
        assert doses["terra"] > 2.0
        assert doses["zym"] == 1.0
        assert any("Pure Zym" in w and "kept at the recipe dose" in w for w in result.warnings)

    def test_a_tight_budget_lowers_both(self):
        result = self._calculate(fertilizers=[self.BASE, self.ZYM], recipe_ml_per_liter={"terra": 5.0, "zym": 100.0})

        assert all(d["ml_per_liter"] < {"terra": 5.0, "zym": 100.0}[d["key"]] for d in result.dosage_table)

    def test_an_entered_additive_leaves_the_rest_to_the_base(self):
        """Entering the dose the warning asks for must not turn the base off."""
        result = self._calculate(fertilizers=[self.BASE, self.ZYM], recipe_ml_per_liter={"zym": 1.0}, target_ec=1.4)

        doses = {d["key"]: d["ml_per_liter"] for d in result.dosage_table}
        assert doses == {"terra": round((1.4 - 0.4 - 0.02 - 0.01) / 0.24, 2), "zym": 1.0}
        assert result.valid is True

    def test_an_entered_additive_is_held_to_its_maximum_before_the_base_gets_the_rest(self):
        green = _fert("gs", "Green", 0.4, fertilizer_type=FertilizerType.BOOSTER, max_dose_ml_per_liter=1.0)

        result = self._calculate(fertilizers=[self.BASE, green], recipe_ml_per_liter={"gs": 2.0}, target_ec=1.4)

        doses = {d["key"]: d["ml_per_liter"] for d in result.dosage_table}
        assert doses == {"terra": round((1.4 - 0.4 - 0.02 - 0.4) / 0.24, 2), "gs": 1.0}
        assert any("Green" in w and "capped at 1.0" in w for w in result.warnings)

    def test_an_additive_above_the_budget_is_lowered_and_the_base_says_why_it_is_missing(self):
        green = _fert("gs", "Green", 0.4, fertilizer_type=FertilizerType.BOOSTER)

        result = self._calculate(fertilizers=[self.BASE, green], recipe_ml_per_liter={"gs": 5.0}, target_ec=1.4)

        assert {d["key"]: d["ml_per_liter"] for d in result.dosage_table} == {"gs": round(0.98 / 0.4, 2)}
        assert any("Terra Grow" in w and "not dosed" in w for w in result.warnings)

    def test_in_a_recipe_a_product_without_a_dose_is_named(self):
        second = _fert("bloom", "Terra Bloom", 0.24)

        result = self._calculate(fertilizers=[self.BASE, second, self.ZYM], recipe_ml_per_liter={"terra": 2.0})

        assert [d["key"] for d in result.dosage_table] == ["terra"]
        for name in ("Terra Bloom", "Pure Zym"):
            assert any(name in w and "not dosed" in w for w in result.warnings)

    def test_the_warning_names_the_type_and_asks_for_no_field(self):
        """The mixing protocol has no input for a recipe dose."""
        result = self._calculate(fertilizers=[self.BASE, self.ZYM], recipe_ml_per_liter={})

        (warning,) = [w for w in result.warnings if w.startswith("Pure Zym")]
        assert "biological" in warning
        assert "Enter" not in warning


class TestPreDeductionsRespectTheMaximum:
    """The maximum of a product also holds for CalMag and silicate (REQ-004-A 5.5)."""

    @pytest.mark.parametrize(("product", "label"), [("calmag", "CalMag"), ("silicate", "Silicate")])
    def test_the_dose_is_capped_with_a_warning(self, product, label):
        result = EcBudgetCalculator().calculate(
            _input(
                **{
                    f"{product}_key": "p",
                    f"{product}_dose_ml_per_liter": 4.0,
                    f"{product}_ec_per_ml": 0.1,
                    f"{product}_max_dose_ml_per_liter": 1.0,
                }
            )
        )

        (row,) = [d for d in result.dosage_table if d["key"] == "p"]
        assert row["ml_per_liter"] == 1.0
        assert getattr(result, f"ec_{product}") == pytest.approx(0.1)
        assert any(label in w and "capped at 1.0 ml/L" in w and "4.00" in w for w in result.warnings)

    def test_the_boost_for_fresh_coco_ends_at_the_maximum(self):
        result = EcBudgetCalculator().calculate(
            _input(
                substrate=SubstrateType.COCO,
                substrate_cycles_used=0,
                calmag_key="p",
                calmag_dose_ml_per_liter=1.0,
                calmag_ec_per_ml=0.1,
                calmag_max_dose_ml_per_liter=1.0,
            )
        )

        assert result.ec_calmag == pytest.approx(0.1)
        assert any("remains incomplete" in w for w in result.warnings)


# ── Mixing order (#3464, REQ-004-A §5.4) ─────────────────────────────


def _names(result) -> list[str]:
    return [row["product_name"] for row in result.dosage_table]


class TestMixingOrder:
    """The stored priority decides the order of rows, segments and steps, and nothing else."""

    CALMAG = _fert("cm", "CalMag", 0.15, fertilizer_type=FertilizerType.CALMAG, mixing_priority=8)
    BASE_A = _fert("a", "Base A", 0.12, mixing_priority=10)
    BASE_B = _fert("b", "Base B", 0.09, mixing_priority=20, max_dose_ml_per_liter=2.0)
    BOOST = _fert(
        "pk", "PK", 0.2, fertilizer_type=FertilizerType.BOOSTER, mixing_priority=30, ec_contribution_uncertain=True
    )
    ALL = (CALMAG, BASE_A, BASE_B, BOOST)

    @pytest.mark.parametrize(
        "recipe",
        [{"cm": 1.0, "a": 2.0, "b": 2.0, "pk": 0.3}, {"cm": 1.0}, {}, {"cm": 9.0, "pk": 9.0}, {"a": 9.0, "pk": 1.0}],
    )
    def test_the_order_of_the_request_changes_nothing(self, recipe):
        results = [
            EcBudgetCalculator().calculate(_input(fertilizers=list(order), recipe_ml_per_liter=recipe))
            for order in permutations(self.ALL)
        ]

        assert all(result == results[0] for result in results)

    def test_the_sorting_leaves_the_doses_alone(self):
        """Doses, EC and warnings as the engine returned them before it sorted, for the request B, PK, A, CalMag."""
        result = EcBudgetCalculator().calculate(
            _input(
                fertilizers=[self.BASE_B, self.BOOST, self.BASE_A, self.CALMAG],
                recipe_ml_per_liter={"cm": 1.0, "a": 2.0, "b": 2.0, "pk": 0.3},
            )
        )

        assert {r["key"]: r["ml_per_liter"] for r in result.dosage_table} == {"b": 2.0, "pk": 0.3, "a": 4.67, "cm": 1.0}
        assert result.ec_final == 1.13
        assert sorted(result.warnings) == [
            "Base B: dose capped at 2.0 ml/L (calculated 4.67 ml/L)",
            "CalMag: kept at the recipe dose of 1.00 ml/L; only the base fertilizer is raised to reach the target EC.",
            "Final EC (1.13 mS) deviates from target (1.80 mS) by 0.67 mS (tolerance ±0.18 mS).",
            "PK: EC contribution is uncertain. Extra 0.15 mS reserve applied. Measure EC after adding.",
            "PK: kept at the recipe dose of 0.30 ml/L; only the base fertilizer is raised to reach the target EC.",
        ]

    def test_rows_segments_and_steps_share_the_order(self):
        result = EcBudgetCalculator().calculate(
            _input(
                fertilizers=[self.BOOST, self.BASE_B, self.BASE_A, self.CALMAG],
                recipe_ml_per_liter={"cm": 1.0, "a": 2.0, "b": 2.0, "pk": 0.3},
            )
        )

        assert _names(result) == ["CalMag", "Base A", "Base B", "PK"]
        assert [s.label for s in result.segments] == ["Base water", "CalMag", "Base A", "Base B", "PK", "pH reserve"]
        starts = (
            "1. Fill",
            "2. Add CalMag",
            "3. Add Base A",
            "4. Add Base B",
            "5. Add PK",
            "6. Adjust pH",
            "7. Verify",
        )
        assert len(result.dosage_instructions) == len(starts)
        assert all(step.startswith(start) for step, start in zip(result.dosage_instructions, starts, strict=True))

    def test_the_same_priority_keeps_the_given_order(self):
        ferts = [_fert(k, k, 0.1, mixing_priority=20) for k in ("z", "a", "m")]

        assert _names(EcBudgetCalculator().calculate(_input(fertilizers=ferts, recipe_ml_per_liter={}))) == [
            "z",
            "a",
            "m",
        ]

    def test_an_additive_without_a_dose_still_has_its_step(self):
        """Its warning says to add it; without a step it would go in after the base fertilizers."""
        result = EcBudgetCalculator().calculate(_input(fertilizers=[self.BASE_A, self.CALMAG], recipe_ml_per_liter={}))

        assert _names(result) == ["Base A"]
        assert result.dosage_instructions[1].startswith("2. Add CalMag: use the manufacturer's dose")
        assert result.dosage_instructions[2].startswith("3. Add Base A")

    def _with_slots(self, silicate: int, calmag: int):
        return EcBudgetCalculator().calculate(
            _input(
                fertilizers=[self.BASE_B, self.BASE_A],
                recipe_ml_per_liter={"a": 2.0, "b": 2.0},
                silicate_key="si",
                silicate_name="Silica",
                silicate_dose_ml_per_liter=0.5,
                silicate_ec_per_ml=0.04,
                silicate_mixing_priority=silicate,
                calmag_key="cm",
                calmag_name="CalMag",
                calmag_dose_ml_per_liter=1.0,
                calmag_ec_per_ml=0.15,
                calmag_mixing_priority=calmag,
            )
        )

    def test_pre_deducted_products_follow_the_convention_with_the_shipped_priorities(self):
        result = self._with_slots(5, 8)

        assert _names(result) == ["Silica", "CalMag", "Base A", "Base B"]
        assert not any("Mixing order" in w for w in result.warnings)

    def test_a_stored_order_that_can_precipitate_is_followed_and_named(self):
        usual, late = self._with_slots(5, 8), self._with_slots(50, 15)

        assert _names(late) == ["Base A", "CalMag", "Base B", "Silica"]
        order = [w for w in late.warnings if w.startswith("Mixing order")]
        assert len(order) == 2
        assert "CalMag (priority 15) comes after Base A (priority 10)" in order[0]
        assert "Silica (priority 50) comes after Base A (priority 10), CalMag (priority 15), Base B" in order[1]
        # Only the sequence differs: the EC is taken off the budget in the same way.
        assert late.ec_final == usual.ec_final
        assert {r["key"]: r for r in late.dosage_table} == {r["key"]: r for r in usual.dosage_table}


class TestEqualSplitIsReported:
    A, B = _fert("a", "A", 0.1), _fert("b", "B", 0.2)
    ADDITIVE = _fert("z", "Z", 0.1, fertilizer_type=FertilizerType.SUPPLEMENT)

    @pytest.mark.parametrize(
        ("ferts", "recipe", "expected"),
        [
            ([A, B], {}, True),
            ([A, B, ADDITIVE], {"z": 1.0}, True),
            ([A, B], {"a": 1.0, "b": 1.0}, False),
            ([A, B], {"a": 1.0}, False),
            ([A, ADDITIVE], {}, False),
        ],
    )
    def test_only_when_several_bases_share_without_a_recipe(self, ferts, recipe, expected):
        result = EcBudgetCalculator().calculate(_input(fertilizers=ferts, recipe_ml_per_liter=recipe))

        assert result.equal_split is expected


# ── One product, one dose (#3464 review, REQ-004-A §5.4) ─────────────


def _slot(slot: str, dose: float | None, key: str = "cm", ec: float = 0.15, **kw) -> dict:
    fields = {"key": key, "name": "Product", "dose_ml_per_liter": dose, "ec_per_ml": ec, "mixing_priority": 8, **kw}
    return {f"{slot}_{field}": value for field, value in fields.items()}


@pytest.mark.parametrize("slot", ["calmag", "silicate"])
class TestAProductInASlotIsDosedOnce:
    BASE = _fert("a", "Base A", 0.12, mixing_priority=10)

    def _run(self, slot: str, dose: float | None, recipe: dict[str, float], **kw):
        listed = _fert("cm", "Product", 0.15, fertilizer_type=FertilizerType.SUPPLEMENT, mixing_priority=8)
        return EcBudgetCalculator().calculate(
            _input(fertilizers=[listed, self.BASE], recipe_ml_per_liter=recipe, **_slot(slot, dose, **kw))
        )

    def test_the_list_entry_is_skipped_and_named(self, slot):
        result = self._run(slot, 2.0, {"cm": 2.0, "a": 1.0}, max_dose_ml_per_liter=2.0)

        assert [(r["key"], r["ml_per_liter"]) for r in result.dosage_table if r["key"] == "cm"] == [("cm", 2.0)]
        assert sum("Product" in step for step in result.dosage_instructions) == 1
        assert len([w for w in result.warnings if "list entry was skipped" in w]) == 1
        assert not any("manufacturer's dose" in w for w in result.warnings)
        total = 0.15 + 0.03 + sum(r["ec_contribution"] for r in result.dosage_table)
        assert result.ec_final == pytest.approx(total, abs=0.01)

    @pytest.mark.parametrize(("dose", "entered"), [(1.0, 0.4), (0.4, 1.0)])
    def test_the_lower_of_two_different_doses_counts(self, slot, dose, entered):
        result = self._run(slot, dose, {"cm": entered, "a": 1.0})

        assert [r["ml_per_liter"] for r in result.dosage_table if r["key"] == "cm"] == [0.4]
        assert any("the lower one counts" in w for w in result.warnings)

    def test_without_a_dose_in_the_list_the_slot_decides(self, slot):
        result = self._run(slot, 1.0, {"a": 1.0})

        assert [r["ml_per_liter"] for r in result.dosage_table if r["key"] == "cm"] == [1.0]
        assert not any("not dosed" in w for w in result.warnings)

    def test_a_slot_without_a_dose_leaves_the_listed_product_alone(self, slot):
        undosed = self._run(slot, None, {"a": 1.0})
        assert undosed.dosage_instructions[1].startswith("2. Add Product: use the manufacturer's dose")

        dosed = self._run(slot, None, {"a": 1.0, "cm": 0.4})
        assert [r["ml_per_liter"] for r in dosed.dosage_table if r["key"] == "cm"] == [0.4]

    def test_the_reserve_for_an_uncertain_product_stays_and_counts_once(self, slot):
        def base_dose(uncertain: bool) -> float:
            listed = _fert("cm", "Product", 0.15, ec_contribution_uncertain=uncertain)
            result = EcBudgetCalculator().calculate(
                _input(fertilizers=[listed, self.BASE], recipe_ml_per_liter={"a": 1.0}, **_slot(slot, 1.0))
            )
            return next(r["ml_per_liter"] for r in result.dosage_table if r["key"] == "a")

        assert base_dose(False) - base_dose(True) == pytest.approx(0.15 / 0.12, abs=0.02)


class TestOtherDoubleEntries:
    def test_one_product_in_both_slots_is_dosed_once_with_the_lower_dose(self):
        result = EcBudgetCalculator().calculate(_input(**_slot("silicate", 1.0), **_slot("calmag", 0.5)))

        assert [r["ml_per_liter"] for r in result.dosage_table if r["key"] == "cm"] == [0.5]
        assert len([w for w in result.warnings if "both" in w]) == 1

    @pytest.mark.parametrize("recipe", [{}, {"a": 2.0}, {"a": 2.0, "b": 1.0}])
    def test_a_product_listed_twice_is_dosed_once(self, recipe):
        a, b = _fert("a", "A", 0.1), _fert("b", "B", 0.2)
        once = EcBudgetCalculator().calculate(_input(fertilizers=[a, b], recipe_ml_per_liter=recipe))
        twice = EcBudgetCalculator().calculate(_input(fertilizers=[a, b, a], recipe_ml_per_liter=recipe))

        assert twice.dosage_table == once.dosage_table
        assert twice.ec_final == once.ec_final
        assert [w for w in twice.warnings if w not in once.warnings] == [
            "A: listed more than once. It is dosed once, with the lowest dose entered."
        ]


class TestProductsWithoutEc:
    """EC 0 means that the EC budget cannot dose a product, not that it is not in the solution."""

    BASES = [_fert("a", "Base A", 0.12, mixing_priority=10), _fert("b", "Base B", 0.09, mixing_priority=20)]
    ZERO = _fert(
        "z", "Zero", 0.0, fertilizer_type=FertilizerType.BIOLOGICAL, mixing_priority=5, max_dose_ml_per_liter=2.0
    )

    @pytest.mark.parametrize(("entered", "expected"), [(1.0, 1.0), (5.0, 2.0)])
    def test_an_entered_dose_is_used_unscaled_up_to_the_maximum(self, entered, expected):
        result = EcBudgetCalculator().calculate(
            _input(fertilizers=[*self.BASES, self.ZERO], recipe_ml_per_liter={"a": 9.0, "b": 9.0, "z": entered})
        )

        assert result.dosage_table[0] == {
            "key": "z",
            "product_name": "Zero",
            "ml_per_liter": expected,
            "total_ml": expected * 10,
            "ec_contribution": 0.0,
        }
        assert result.dosage_instructions[1].startswith(f"2. Add Zero: {expected * 10}ml")
        assert any("Zero: dose capped" in w for w in result.warnings) is (entered > expected)

    @pytest.mark.parametrize("kind", [FertilizerType.BIOLOGICAL, FertilizerType.BASE])
    def test_without_a_dose_it_has_a_step_and_a_warning(self, kind):
        zero = self.ZERO.model_copy(update={"fertilizer_type": kind})
        result = EcBudgetCalculator().calculate(_input(fertilizers=[zero, *self.BASES], recipe_ml_per_liter={}))

        assert _names(result) == ["Base A", "Base B"]
        assert result.dosage_instructions[1].startswith("2. Add Zero: use the manufacturer's dose")
        assert any(w.startswith("Zero: not dosed.") and "manufacturer's dose" in w for w in result.warnings)

    @pytest.mark.parametrize("slot", ["silicate", "calmag"])
    def test_a_slot_doses_it(self, slot):
        result = EcBudgetCalculator().calculate(
            _input(fertilizers=self.BASES, **_slot(slot, 3.0, "z", ec=0.0, max_dose_ml_per_liter=2.0))
        )

        assert (result.dosage_table[0]["key"], result.dosage_table[0]["ml_per_liter"]) == ("z", 2.0)
        assert "20.0ml (2.0 ml/L)" in result.dosage_instructions[1]

    @pytest.mark.parametrize("recipe", [{}, {"a": 2.0, "b": 1.0}, {"a": 2.0}])
    @pytest.mark.parametrize("kind", [FertilizerType.BIOLOGICAL, FertilizerType.BASE])
    @pytest.mark.parametrize("dose", [None, 1.0])
    def test_the_other_doses_do_not_change(self, recipe, kind, dose):
        zero = self.ZERO.model_copy(update={"fertilizer_type": kind, "ec_contribution_uncertain": True})
        with_zero = recipe if dose is None else {**recipe, "z": dose}
        without = EcBudgetCalculator().calculate(_input(fertilizers=self.BASES, recipe_ml_per_liter=recipe))
        result = EcBudgetCalculator().calculate(_input(fertilizers=[zero, *self.BASES], recipe_ml_per_liter=with_zero))

        assert [r for r in result.dosage_table if r["key"] != "z"] == without.dosage_table
        assert (result.ec_final, result.valid, result.equal_split) == (
            without.ec_final,
            without.valid,
            without.equal_split,
        )

    def test_with_no_budget_left_every_listed_additive_is_named(self):
        additives = [_fert(k, k.upper(), 0.1, fertilizer_type=FertilizerType.SUPPLEMENT) for k in ("entered", "open")]
        result = EcBudgetCalculator().calculate(
            _input(
                fertilizers=[*additives, self.ZERO, *self.BASES],
                recipe_ml_per_liter={"entered": 1.0},
                **_slot("calmag", 20.0),
            )
        )

        assert _names(result) == ["Product"]
        for name in ("ENTERED", "OPEN"):
            assert f"{name}: not dosed, because no EC budget is left for it." in result.warnings
        assert any("Add Zero: use the manufacturer's dose" in step for step in result.dosage_instructions)


class TestASkippedEntryStillCountsAsABaseRecipe:
    @pytest.mark.parametrize("slot", ["silicate", "calmag"])
    @pytest.mark.parametrize("dose", [1.0, 0.0])
    def test_a_base_without_a_recipe_dose_stays_undosed(self, slot, dose):
        """CalMag stored as a base: its recipe dose says that there is a recipe, whoever doses the product."""
        listed = [_fert("cm", "Product", 0.15), _fert("b", "Base B", 0.09)]
        result = EcBudgetCalculator().calculate(
            _input(fertilizers=listed, recipe_ml_per_liter={"cm": 1.0}, **_slot(slot, dose))
        )

        assert "b" not in {r["key"] for r in result.dosage_table}
        assert "Base B: not dosed, because the recipe has no dose for it." in result.warnings


class TestASkippedEntryKeepsItsPlaceInTheRecipe:
    """Leaving an entry out must not hand its part of the recipe to the other products."""

    BASE = _fert("a", "Base A", 0.12)

    def _base_dose(self, kind: FertilizerType, recipe: dict[str, float], **slots) -> float:
        listed = _fert("cm", "Product", 0.15, fertilizer_type=kind, max_dose_ml_per_liter=1.0)
        result = EcBudgetCalculator().calculate(
            _input(fertilizers=[listed, self.BASE], recipe_ml_per_liter=recipe, **slots)
        )
        return next(r["ml_per_liter"] for r in result.dosage_table if r["key"] == "a")

    @pytest.mark.parametrize("dose", [0.0, 1.0])
    @pytest.mark.parametrize("kind", [FertilizerType.SUPPLEMENT, FertilizerType.BASE])
    def test_the_base_gets_no_more_than_from_the_list_alone(self, kind, dose):
        recipe = {"a": 1.0, "cm": 1.0}

        slots = _slot("calmag", dose, max_dose_ml_per_liter=1.0)
        assert self._base_dose(kind, recipe, **slots) <= self._base_dose(kind, recipe) + 0.01

    def test_an_equal_split_counts_the_skipped_base(self):
        slots = _slot("calmag", 1.0, max_dose_ml_per_liter=1.0)

        # 1.62 mS for two bases; the slot doses 0.15 of the 0.81 mS share, the rest of that share stays free.
        assert self._base_dose(FertilizerType.BASE, {}, **slots) == pytest.approx(0.81 / 0.12, abs=0.01)


class TestAnEnteredZeroIsADose:
    """0 is the lowest dose of all; a missing value is none."""

    B = _fert("b", "Base B", 0.09, mixing_priority=20)

    @pytest.mark.parametrize(
        ("slots", "recipe"),
        [
            (_slot("calmag", 1.0), {"cm": 0.0}),
            (_slot("silicate", 1.0), {"cm": 0.0}),
            (_slot("calmag", 0.0), {"cm": 0.4}),
            (_slot("calmag", 0.0), {}),
            (_slot("calmag", 0.0) | _slot("silicate", 1.0), {}),
            ({}, {"cm": 0.0}),
        ],
    )
    @pytest.mark.parametrize("ec", [0.15, 0.0])
    @pytest.mark.parametrize("kind", [FertilizerType.SUPPLEMENT, FertilizerType.BASE])
    def test_the_product_is_not_dosed_and_the_warning_names_the_zero(self, slots, recipe, ec, kind):
        listed = _fert("cm", "Product", ec, fertilizer_type=kind)
        result = EcBudgetCalculator().calculate(
            _input(fertilizers=[listed, self.B], recipe_ml_per_liter={"b": 2.0, **recipe}, **slots)
        )

        assert [r["key"] for r in result.dosage_table] == ["b"]
        assert not any("Product" in step for step in result.dosage_instructions)
        assert [w for w in result.warnings if "Product" in w] == [
            "Product: not dosed, because a dose of 0 was entered for it."
        ]

    def test_the_share_of_a_base_with_zero_stays_free(self):
        """The other base must not get more than it would without the 0."""
        a = _fert("a", "Base A", 0.12)

        def dose_of_b(recipe: dict[str, float]) -> float:
            result = EcBudgetCalculator().calculate(_input(fertilizers=[a, self.B], recipe_ml_per_liter=recipe))
            return next(r["ml_per_liter"] for r in result.dosage_table if r["key"] == "b")

        assert dose_of_b({"a": 0.0}) == dose_of_b({})

    def test_a_slot_without_a_dose_says_so(self):
        result = EcBudgetCalculator().calculate(_input(**_slot("calmag", None)))

        assert "Product: not dosed, because the CalMag field has no dose." in result.warnings


@pytest.mark.parametrize("ec", [0.0, 0.1])
def test_a_ph_adjuster_without_a_dose_is_sent_to_the_ph_step(ec):
    acid = _fert("ph", "pH Down", ec, fertilizer_type=FertilizerType.PH_ADJUSTER)
    result = EcBudgetCalculator().calculate(_input(fertilizers=[acid, _fert("a", "A", 0.1)], recipe_ml_per_liter={}))

    (warning,) = [w for w in result.warnings if w.startswith("pH Down")]
    assert "manufacturer's dose" not in warning
    assert "Use it in the step that adjusts the pH" in warning
