"""Doses, EC targets and water of every shipped nutrient plan fit together (#3450, REQ-004-A 5.6)."""

from __future__ import annotations

from typing import Any

import pytest

from app.domain.engines.delivery_channel_engine import DeliveryChannelValidator, ec_tolerance
from app.domain.engines.dosage_calculation_engine import DosageCalculationEngine, DosageCalculationInput
from app.domain.models.nutrient_plan import DeliveryChannel, NutrientPlanPhaseEntry
from app.domain.models.site import TapWaterProfile
from app.migrations import (
    seed_fertilizers,
    seed_gardol,
    seed_nutrient_plans_outdoor,
    seed_nutrient_plans_ro,
    seed_plagron,
)
from app.migrations.yaml_loader import load_yaml

BUILDERS = {
    "fertilizers.yaml": seed_fertilizers._build_phase_entries,
    "plagron.yaml": lambda plan, keys: seed_plagron._build_phase_entries(plan["phase_entries"], keys),
    "gardol.yaml": lambda plan, keys: seed_gardol._build_phase_entries(plan["phase_entries"], keys),
    "nutrient_plans_outdoor.yaml": lambda plan, keys: seed_nutrient_plans_outdoor._build_phase_entries(
        plan["phase_entries"], keys
    ),
    "nutrient_plans_ro.yaml": lambda plan, keys: seed_nutrient_plans_ro._build_phase_entries(
        plan["phase_entries"], keys
    ),
    # The hydro loader uses the RO loader's builders.
    "nutrient_plans_hydro.yaml": lambda plan, keys: seed_nutrient_plans_ro._build_phase_entries(
        plan["phase_entries"], keys
    ),
}
RAW = {name: load_yaml(name) for name in BUILDERS}
#: product name -> model; the product name stands in for the database key.
FERTILIZERS = {
    f["product_name"]: seed_fertilizers._build_fertilizer(f)
    for data in RAW.values()
    for f in data.get("fertilizers", [])
}
KEYS = {name: name for name in FERTILIZERS}

TERRA = "Plagron 100% Terra — Cannabis"
COCO = "Plagron 100% Coco — Cannabis"
TERRA_RO = "Plagron 100% Terra — Cannabis (Osmosewasser)"
TAP = 0.4  # mS/cm the manufacturer's tables assume for tap water

PLANS = [(raw, BUILDERS[file](raw, KEYS)) for file, data in RAW.items() for raw in data["nutrient_plans"]]
DOSED: list[tuple[dict[str, Any], NutrientPlanPhaseEntry, DeliveryChannel]] = [
    (raw, entry, channel)
    for raw, entries in PLANS
    for entry in entries
    for channel in entry.delivery_channels
    if channel.fertilizer_dosages
]
each_dosed_channel = pytest.mark.parametrize(
    ("raw", "entry", "channel"), DOSED, ids=[f"{r['name']}/{e.sequence_order}/{c.channel_id}" for r, e, c in DOSED]
)

#: The manufacturer's table counts the additives in its EC, its calculator gives nearly the same number for the base
#: fertilizer alone. Dose and target come from the table, the value per ml from the calculator, so these phases do not
#: add up within the tolerance. Nothing is bent to hide it; an entry that starts to fit must leave this set.
TABLE_AND_CALCULATOR_DISAGREE = {
    *((TERRA, sequence) for sequence in (2, 3, 4)),
    *((TERRA_RO, sequence) for sequence in (2, 3, 4, 5, 6, 7)),
}


def _recipe_ec(channel: DeliveryChannel) -> float:
    return sum(
        d.ml_per_liter * FERTILIZERS[d.fertilizer_key].ec_contribution_per_ml for d in channel.fertilizer_dosages
    )


def _brands(channel: DeliveryChannel) -> set[str]:
    return {FERTILIZERS[d.fertilizer_key].brand for d in channel.fertilizer_dosages}


def _calculate(raw: dict[str, Any], entry: NutrientPlanPhaseEntry, channel: DeliveryChannel):
    """The dosage calculator at a site whose water is the water the plan is written for."""
    substrate = raw.get("reference_substrate_type", "soil")
    return DosageCalculationEngine().calculate(
        DosageCalculationInput(
            phase_entry=entry,
            channel_id=channel.channel_id,
            volume_liters=10,
            tap_water=TapWaterProfile(ec_ms=entry.reference_base_ec, ph=7.0),
            substrate_type=substrate,
            plan_reference_substrate_type=substrate,
            fertilizer_lookup=FERTILIZERS,
        )
    )


def test_every_shipped_plan_is_in_the_corpus() -> None:
    assert len(PLANS) == 40
    assert len(DOSED) > 130


def test_products_carry_the_values_of_the_manufacturers_calculator() -> None:
    values = {
        name: (fert.ec_contribution_per_ml, fert.max_dose_ml_per_liter)
        for name, fert in FERTILIZERS.items()
        if fert.brand == "Plagron"
    }

    assert values == {
        "Terra Grow": (0.24, 5.0),
        "Terra Bloom": (0.24, 5.0),
        # The calculator gives 1.7 for 3.5 ml/L of each bottle; half per bottle is ours.
        "Cocos A": (0.243, 4.0),
        "Cocos B": (0.243, 4.0),
        "Power Roots": (0.10, None),
        "Pure Zym": (0.01, None),
        "Sugar Royal": (0.09, None),
        "Green Sensation": (0.40, None),
        "PK 13-14": (0.40, None),
    }


@each_dosed_channel
def test_no_dose_is_above_the_maximum_of_its_product(raw, entry, channel) -> None:
    for dosage in channel.fertilizer_dosages:
        limit = FERTILIZERS[dosage.fertilizer_key].max_dose_ml_per_liter
        assert limit is None or dosage.ml_per_liter <= limit


def test_the_plan_check_raises_no_ec_alert() -> None:
    alerts = {
        (raw["name"], entry.sequence_order)
        for raw, entries in PLANS
        for entry in entries
        for result in DeliveryChannelValidator().validate_channels(
            entry.delivery_channels, FERTILIZERS, base_water_ec=entry.reference_base_ec
        )["channel_results"]
        for issue in result["issues"]
        if issue.startswith("EC mismatch")
    }

    assert alerts == TABLE_AND_CALCULATOR_DISAGREE


@each_dosed_channel
def test_the_calculator_returns_the_dose_of_the_plan_for_the_water_of_the_plan(raw, entry, channel) -> None:
    result = _calculate(raw, entry, channel)
    planned = {d.fertilizer_key: d.ml_per_liter for d in channel.fertilizer_dosages}
    computed = {d.fertilizer_key: d.ml_per_liter for d in result.dosages}

    for key, dose in computed.items():
        limit = FERTILIZERS[key].max_dose_ml_per_liter
        assert limit is None or dose <= limit
    if channel.target_ec_ms is None:
        assert computed == planned
        assert result.scaling_factor == 1.0
    elif (raw["name"], entry.sequence_order) in TABLE_AND_CALCULATOR_DISAGREE:
        assert result.scaling_factor < 1.0  # too little rather than too much
    else:
        allowed = ec_tolerance(channel.target_ec_ms) + result.ec_budget.ec_ph_reserve
        assert result.scaling_factor == pytest.approx(1.0, abs=allowed / _recipe_ec(channel))


@each_dosed_channel
def test_computed_targets_are_water_plus_dose(raw, entry, channel) -> None:
    """Vegetables and ornamentals on Plagron: the target follows from the dose, so neither can drift."""
    if _brands(channel) != {"Plagron"} or raw["name"] in (TERRA, COCO) or channel.target_ec_ms is None:
        pytest.skip("target from the manufacturer's table, or none")

    assert entry.reference_base_ec == TAP
    assert channel.target_ec_ms == round(TAP + _recipe_ec(channel), 2)
    assert "Ziel-EC aus den Dosen berechnet" in raw["description"]
    assert _calculate(raw, entry, channel).scaling_factor > 0.9


@each_dosed_channel
def test_only_a_channel_without_a_published_ec_goes_without_a_target(raw, entry, channel) -> None:
    additives_only = all(FERTILIZERS[d.fertilizer_key].fertilizer_type != "base" for d in channel.fertilizer_dosages)
    unpublished = bool(_brands(channel) & {"Gardol", "Advanced Nutrients"}) or raw["name"].startswith("Advanced")

    assert (channel.target_ec_ms is None) == (additives_only or unpublished)
    if channel.target_ec_ms is None:
        assert (entry.target_ec_ms, entry.reference_ec_ms) == (None, None)


def test_a_phase_target_is_the_target_of_its_only_channel() -> None:
    """``reference_ec_ms`` beats the channel in the calculator, so a phase with two dosed channels carries none."""
    for raw, entries in PLANS:
        for entry in entries:
            targets = [c.target_ec_ms for c in entry.delivery_channels if c.fertilizer_dosages]
            if entry.reference_ec_ms is not None:
                assert targets == [entry.reference_ec_ms], (raw["name"], entry.sequence_order)


def test_every_plan_with_a_target_says_which_water_it_assumes() -> None:
    for data in RAW.values():
        for plan in data["nutrient_plans"]:
            for entry in plan["phase_entries"]:
                if any((c.get("target_ec_ms") or 0) > 0 for c in entry.get("delivery_channels", [])):
                    assert "reference_base_ec" in entry, (plan["name"], entry["sequence_order"])


def _table(name: str) -> dict:
    (entries,) = (entries for raw, entries in PLANS if raw["name"] == name)
    return {
        (e.week_start, e.week_end): (
            {d.fertilizer_key: d.ml_per_liter for d in e.delivery_channels[0].fertilizer_dosages},
            e.delivery_channels[0].target_ec_ms,
        )
        for e in entries
    }


ROOTS, ZYM, SUGAR, GREEN = {"Power Roots": 1.0}, {"Pure Zym": 1.0}, {"Sugar Royal": 1.0}, {"Green Sensation": 1.0}


def test_cannabis_on_soil_is_the_table_of_the_manufacturer() -> None:
    """Schedule 100% Terra, PL-23-083/04/EN: W1 -> plan weeks 2-3, W2 (repeatable) -> 4-5, W3-W11 -> 6-14."""
    young = ROOTS | ZYM | SUGAR
    assert _table(TERRA) == {
        (1, 1): ({}, 0.0),
        (2, 3): ({"Terra Grow": 2.5} | young, 1.0),
        (4, 5): ({"Terra Grow": 5.0} | young, 1.6),
        (6, 8): ({"Terra Bloom": 5.0} | young, 1.6),
        (9, 9): ({"Terra Bloom": 4.0} | ZYM | SUGAR | GREEN, 1.8),
        (10, 10): ({"Terra Bloom": 4.5} | SUGAR | GREEN, 1.9),
        (11, 13): ({"Terra Bloom": 5.0} | SUGAR | GREEN, 2.0),
        (14, 14): ({}, 0.0),
    }


def test_cannabis_on_coco_is_the_table_of_the_manufacturer() -> None:
    """Schedule 100% Coco, 2023-05-02, same weeks as on soil."""
    young = ROOTS | ZYM | SUGAR

    def base(ml: float) -> dict[str, float]:
        return {"Cocos A": ml, "Cocos B": ml}

    assert _table(COCO) == {
        (1, 1): ({}, 0.0),
        (2, 3): (base(1.5) | young, 1.3),
        (4, 5): (base(2.0) | young, 1.5),
        (6, 6): (base(2.5) | young, 1.7),
        (7, 7): (base(3.0) | young, 1.9),
        (8, 8): (base(3.5) | young, 2.1),
        (9, 9): (base(3.5) | ZYM | SUGAR | GREEN, 2.5),
        (10, 13): (base(3.5) | SUGAR | GREEN, 2.5),
        (14, 14): ({}, 0.0),
    }


def test_the_osmosis_plan_is_the_soil_plan_without_the_tap_water() -> None:
    soil, osmosis = _table(TERRA), _table(TERRA_RO)

    assert osmosis.keys() == soil.keys()
    for weeks, (doses, target) in soil.items():
        ro_doses, ro_target = osmosis[weeks]
        assert {k: v for k, v in ro_doses.items() if k != "CalMag"} == doses
        assert ro_target == (round(target - TAP, 2) if doses else 0.0)


@pytest.mark.parametrize(
    "module", [seed_gardol, seed_plagron, seed_nutrient_plans_ro, seed_nutrient_plans_outdoor], ids=lambda m: m.__name__
)
def test_every_field_by_field_loader_carries_the_water(module) -> None:
    raw = {
        "phase_name": "vegetative",
        "sequence_order": 1,
        "week_start": 1,
        "week_end": 8,
        "npk_ratio": [0.0, 0.0, 0.0],
        "delivery_channels": [],
    }
    stated, silent = module._build_phase_entries([{**raw, "reference_base_ec": 0.4}, raw], {})

    assert (stated.reference_base_ec, silent.reference_base_ec) == (0.4, 0.0)
