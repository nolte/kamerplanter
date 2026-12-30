"""Doses, EC targets and water of every shipped nutrient plan fit together (#3450, REQ-004-A 5.6)."""

from __future__ import annotations

import json
from pathlib import Path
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

#: Phases in which water, additives and pH reserve use up the target, so the rule leaves no dose. They keep dose and
#: target from before #3450 until somebody decides; the plan check reports them. REQ-004-A 5.6 lists them.
NO_ROOM_FOR_A_DOSE = {
    ("Erdbeere (einmaltragend) — Plagron Terra", 2),
    ("Dill (Direktsaat) — Plagron Terra", 2),
    ("Mangold — Plagron Terra", 2),
}
#: No EC target, and the old calculator gave (almost) nothing at the plan's water. The plan's dose stays, also open.
OLD_CALCULATOR_GAVE_NOTHING = {
    ("Chlorophytum comosum — Gardol Grünpflanzendünger", 2),
    ("Yucca elephantipes — Gardol Grünpflanzendünger", 2),
    ("Yucca elephantipes — Gardol Grünpflanzendünger", 4),
    ("Advanced Nutrients pH Perfect Sensi — Cannabis", 2),
    ("Advanced Nutrients pH Perfect GMB — Cannabis", 2),
    ("Advanced Nutrients GMB + PK 13-14 — Cannabis (Tank + Gießkanne)", 2),
}

#: "plan|sequence_order|channel" -> base fertilizer in ml/L before #3450 (commit cbb627772): the plan's dose, and what
#: the dosage calculator returned at a water EC of 0.0, 0.4 and 0.8. Frozen: never regenerate it from current code.
BEFORE: dict[str, dict[str, dict[str, float]]] = json.loads(
    (Path(__file__).parent / "shipped_plan_doses_before_3450.json").read_text(encoding="utf-8")
)
#: The cannabis plans on Plagron grew from 12 to 14 weeks; new phase -> phase that fed the same stage before.
OLD_SEQUENCE = {
    TERRA: {2: 2, 3: 3, 4: 4, 5: 5, 6: 5, 7: 5},
    TERRA_RO: {2: 2, 3: 3, 4: 4, 5: 5, 6: 5, 7: 5},
    COCO: {2: 2, 3: 3, 4: 4, 5: 4, 6: 4, 7: 5, 8: 5},
}
READABLE = 0.05  # ml/L; below what a syringe resolves

GARDOL = "Gardol Grünpflanzendünger"
#: Water EC -> phases in which the calculator returns more base fertilizer than before. All but the two cannabis
#: seedling phases have no target: the calculator returns the plan's dose whatever the water, hence the note on hard
#: water. The two follow the manufacturer's target, which is above the one we had. Osmosis plans count from 0.4 on.
GIVES_MORE_THAN_BEFORE = {
    0.0: {
        ("Advanced Nutrients pH Perfect Sensi — Cannabis", 2),
        ("Advanced Nutrients pH Perfect GMB — Cannabis", 2),
    },
    0.4: OLD_CALCULATOR_GAVE_NOTHING
    | {
        (f"Guzmania lingulata — {GARDOL}", 2),
        (f"Guzmania lingulata — {GARDOL}", 3),
        (f"Chlorophytum comosum — {GARDOL} (Osmosewasser)", 2),
        (f"Spathiphyllum wallisii — {GARDOL} (Osmosewasser)", 3),
        (f"Spathiphyllum wallisii — {GARDOL} (Osmosewasser)", 4),
    },
    0.8: {
        (TERRA, 2),
        (COCO, 2),
        *(("Advanced Nutrients pH Perfect Sensi — Cannabis", phase) for phase in (2, 3, 4, 5)),
        *(("Advanced Nutrients pH Perfect GMB — Cannabis", phase) for phase in (2, 3, 4, 5)),
        *(("Advanced Nutrients GMB + PK 13-14 — Cannabis (Tank + Gießkanne)", phase) for phase in (2, 3, 4, 5)),
        *((f"Monstera deliciosa — {GARDOL}{water}", phase) for water in ("", " (Osmosewasser)") for phase in (2, 4)),
        *((f"Chlorophytum comosum — {GARDOL}{water}", phase) for water in ("", " (Osmosewasser)") for phase in (2, 4)),
        *(
            (f"Spathiphyllum wallisii — {GARDOL}{water}", phase)
            for water in ("", " (Osmosewasser)")
            for phase in (3, 4)
        ),
        *((f"Guzmania lingulata — {GARDOL}", phase) for phase in (2, 3)),
        *((f"Yucca elephantipes — {GARDOL}", phase) for phase in (2, 4)),
    },
}


def _recipe_ec(channel: DeliveryChannel) -> float:
    return sum(
        d.ml_per_liter * FERTILIZERS[d.fertilizer_key].ec_contribution_per_ml for d in channel.fertilizer_dosages
    )


def _brands(channel: DeliveryChannel) -> set[str]:
    return {FERTILIZERS[d.fertilizer_key].brand for d in channel.fertilizer_dosages}


def _base(channel: DeliveryChannel) -> dict[str, float]:
    return {
        d.fertilizer_key: d.ml_per_liter
        for d in channel.fertilizer_dosages
        if FERTILIZERS[d.fertilizer_key].fertilizer_type == "base"
    }


def _before(raw: dict[str, Any], entry: NutrientPlanPhaseEntry, channel: DeliveryChannel) -> dict[str, dict]:
    sequence = OLD_SEQUENCE.get(raw["name"], {}).get(entry.sequence_order, entry.sequence_order)
    return BEFORE[f"{raw['name']}|{sequence}|{channel.channel_id}"]


def _calculate(
    raw: dict[str, Any], entry: NutrientPlanPhaseEntry, channel: DeliveryChannel, water: float | None = None
):
    """The dosage calculator at a site with this water; by default the water the plan is written for."""
    substrate = raw.get("reference_substrate_type", "soil")
    return DosageCalculationEngine().calculate(
        DosageCalculationInput(
            phase_entry=entry,
            channel_id=channel.channel_id,
            volume_liters=10,
            tap_water=TapWaterProfile(ec_ms=entry.reference_base_ec if water is None else water, ph=7.0),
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
        # The upper end of what the calculator gives for A and B together; half per bottle is ours.
        "Cocos A": (0.275, 4.0),
        "Cocos B": (0.275, 4.0),
        # No maximum is published for the additives; 1 ml/L is the dose of the manufacturer's schedules.
        "Power Roots": (0.10, 1.0),
        "Pure Zym": (0.01, 1.0),
        "Sugar Royal": (0.09, 1.0),
        "Green Sensation": (0.40, 1.0),
        "PK 13-14": (0.40, 1.0),
    }


@each_dosed_channel
def test_no_dose_is_above_the_maximum_of_its_product(raw, entry, channel) -> None:
    for dosage in channel.fertilizer_dosages:
        limit = FERTILIZERS[dosage.fertilizer_key].max_dose_ml_per_liter
        assert limit is None or dosage.ml_per_liter <= limit


def test_the_plan_check_raises_no_alert_about_a_dose() -> None:
    alerts = {
        (raw["name"], entry.sequence_order)
        for raw, entries in PLANS
        for entry in entries
        for result in DeliveryChannelValidator().validate_channels(
            entry.delivery_channels, FERTILIZERS, base_water_ec=entry.reference_base_ec
        )["channel_results"]
        for issue in result["issues"]
        if issue.startswith("EC mismatch") or "maximum" in issue
    }

    assert alerts == NO_ROOM_FOR_A_DOSE


@each_dosed_channel
def test_the_calculator_returns_the_dose_of_the_plan_for_the_water_of_the_plan(raw, entry, channel) -> None:
    result = _calculate(raw, entry, channel)
    planned = {d.fertilizer_key: d.ml_per_liter for d in channel.fertilizer_dosages}
    computed = {d.fertilizer_key: d.ml_per_liter for d in result.dosages}

    if channel.target_ec_ms is None:
        assert computed == planned
        assert result.scaling_factor == 1.0
    elif (raw["name"], entry.sequence_order) in NO_ROOM_FOR_A_DOSE:
        assert result.scaling_factor < 0.2  # next to nothing rather than too much
    elif raw["name"] in OLD_SEQUENCE:
        assert computed == planned  # computed doses: plan and calculator show the same amount
    else:
        allowed = ec_tolerance(channel.target_ec_ms) + result.ec_budget.ec_ph_reserve
        assert result.scaling_factor == pytest.approx(1.0, abs=allowed / _recipe_ec(channel))


@each_dosed_channel
def test_targets_of_vegetables_and_ornamentals_are_water_plus_dose(raw, entry, channel) -> None:
    """Either the target follows from the dose, or a lowered dose from the target; neither can drift."""
    if _brands(channel) != {"Plagron"} or raw["name"] in (TERRA, COCO) or channel.target_ec_ms is None:
        pytest.skip("target from the manufacturer's table, or none")
    if (raw["name"], entry.sequence_order) in NO_ROOM_FOR_A_DOSE:
        pytest.skip("open phase")

    total = TAP + _recipe_ec(channel)
    lowered = _base(channel) != _before(raw, entry, channel)["plan"]
    assert entry.reference_base_ec == TAP
    assert "Ziel-EC und Dosis sind berechnet" in " ".join(raw["description"].split())
    if lowered:
        # target - water - pH reserve (0.02) - additives, rounded to 0.01 ml/L
        assert total + 0.02 == pytest.approx(channel.target_ec_ms, abs=0.005 * 0.24 + 1e-9)
        assert "Dosis berechnet (vorher" in " ".join(entry.notes.split())
        assert _base(channel) == {
            d.fertilizer_key: d.ml_per_liter
            for d in _calculate(raw, entry, channel).dosages
            if d.fertilizer_key in _base(channel)
        }
    else:
        assert channel.target_ec_ms == round(total, 2)


def _exceeded(raw, entry, channel, water: float, limits: dict[str, float]) -> bool:
    doses = {d.fertilizer_key: d.ml_per_liter for d in _calculate(raw, entry, channel, water).dosages}
    # Soil plans changed Terra Grow for Terra Bloom at other weeks; the single base of old and new correspond.
    return any(doses[key] > limits.get(key, max(limits.values())) + READABLE for key in _base(channel))


@each_dosed_channel
def test_at_the_plans_water_no_more_base_fertilizer_than_before(raw, entry, channel) -> None:
    """Too much fertilizer does more harm than too little (operator, 2026-12-30)."""
    if not _base(channel):
        pytest.skip("additives only")
    before, water = _before(raw, entry, channel), entry.reference_base_ec

    assert not _exceeded(raw, entry, channel, water, before["plan"])
    exceeds_calculator = _exceeded(raw, entry, channel, water, before[str(water)])
    assert exceeds_calculator == ((raw["name"], entry.sequence_order) in OLD_CALCULATOR_GAVE_NOTHING)


@pytest.mark.parametrize("water", [0.0, 0.4, 0.8])
def test_where_the_calculator_gives_more_than_before_is_listed(water) -> None:
    """A plan without a target cannot react to harder water. What that means is listed, not hidden."""
    more = {
        (raw["name"], entry.sequence_order)
        for raw, entry, channel in DOSED
        if _base(channel) and _exceeded(raw, entry, channel, water, _before(raw, entry, channel)[str(water)])
    }

    assert more == GIVES_MORE_THAN_BEFORE[water]


@pytest.mark.parametrize("raw", [raw for raw, _ in PLANS], ids=lambda raw: raw["name"])
def test_a_plan_without_a_target_says_that_hard_water_needs_less(raw) -> None:
    channels = [c for r, _, c in DOSED if r["name"] == raw["name"] and _base(c)]
    text = " ".join(raw["description"].split())

    assert ("Bei härterem Wasser weniger geben" in text) == any(c.target_ec_ms is None for c in channels)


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


def _assert_note_names_the_dose_of_the_manufacturer(name: str, published: dict[tuple[int, int], float]) -> None:
    (entries,) = (entries for raw, entries in PLANS if raw["name"] == name)
    for entry in entries:
        weeks = (entry.week_start, entry.week_end)
        if weeks in published:
            note = " ".join(entry.notes.split())
            (ours,) = set(_base(entry.delivery_channels[0]).values())
            assert ours < published[weeks]
            assert f"{ours:g} ml/L statt {published[weeks]:g} ml/L aus der Tabelle des Herstellers" in note


SOIL_DOSES = {(2, 3): 2.5, (4, 5): 5.0, (6, 8): 5.0, (9, 9): 4.0, (10, 10): 4.5, (11, 13): 5.0}
COCO_DOSES = {(2, 3): 1.5, (4, 5): 2.0, (6, 6): 2.5, (7, 7): 3.0, (8, 8): 3.5, (9, 9): 3.5, (10, 13): 3.5}


def test_cannabis_on_soil_meets_the_targets_of_the_manufacturer() -> None:
    """Schedule 100% Terra, PL-23-083/04/EN: W1 -> plan weeks 2-3, W2 (repeatable) -> 4-5, W3-W11 -> 6-14.

    Targets and additives are the table's. The base dose is lowered until it meets the target (operator, 2026-12-30).
    """
    young = ROOTS | ZYM | SUGAR
    assert _table(TERRA) == {
        (1, 1): ({}, 0.0),
        (2, 3): ({"Terra Grow": 1.58} | young, 1.0),
        (4, 5): ({"Terra Grow": 4.08} | young, 1.6),
        (6, 8): ({"Terra Bloom": 4.08} | young, 1.6),
        (9, 9): ({"Terra Bloom": 3.67} | ZYM | SUGAR | GREEN, 1.8),
        (10, 10): ({"Terra Bloom": 4.12} | SUGAR | GREEN, 1.9),
        (11, 13): ({"Terra Bloom": 4.54} | SUGAR | GREEN, 2.0),
        (14, 14): ({}, 0.0),
    }
    _assert_note_names_the_dose_of_the_manufacturer(TERRA, SOIL_DOSES)


def test_cannabis_on_coco_meets_the_targets_of_the_manufacturer() -> None:
    """Schedule 100% Coco, 2023-05-02, same weeks as on soil."""
    young = ROOTS | ZYM | SUGAR

    def base(ml: float) -> dict[str, float]:
        return {"Cocos A": ml, "Cocos B": ml}

    assert _table(COCO) == {
        (1, 1): ({}, 0.0),
        (2, 3): (base(1.24) | young, 1.3),
        (4, 5): (base(1.6) | young, 1.5),
        (6, 6): (base(1.96) | young, 1.7),
        (7, 7): (base(2.33) | young, 1.9),
        (8, 8): (base(2.69) | young, 2.1),
        (9, 9): (base(2.87) | ZYM | SUGAR | GREEN, 2.5),
        (10, 13): (base(2.89) | SUGAR | GREEN, 2.5),
        (14, 14): ({}, 0.0),
    }
    _assert_note_names_the_dose_of_the_manufacturer(COCO, COCO_DOSES)


def test_the_osmosis_plan_has_the_targets_of_the_soil_plan_without_the_tap_water() -> None:
    soil, osmosis = _table(TERRA), _table(TERRA_RO)

    assert osmosis.keys() == soil.keys()
    for weeks, (doses, target) in soil.items():
        ro_doses, ro_target = osmosis[weeks]
        assert ro_target == (round(target - TAP, 2) if doses else 0.0)
        assert ro_doses.keys() - {"CalMag"} == doses.keys()
        for key, dose in doses.items():
            if FERTILIZERS[key].fertilizer_type == "base":
                assert ro_doses[key] < dose  # CalMag takes part of the target
            else:
                assert ro_doses[key] == dose
    _assert_note_names_the_dose_of_the_manufacturer(TERRA_RO, SOIL_DOSES)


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
