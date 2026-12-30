"""The hydro loader (#3427): every reference resolves, nothing is dropped, and a second run writes nothing new."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.common.enums import PlanTimeBase
from app.domain.engines.delivery_channel_engine import DeliveryChannelValidator
from app.migrations import (
    seed_gardol,
    seed_nutrient_plans_hydro,
    seed_nutrient_plans_outdoor,
    seed_nutrient_plans_ro,
    seed_plagron,
)
from app.migrations.seed_fertilizers import _build_fertilizer
from app.migrations.seed_nutrient_plans_hydro import run_seed_nutrient_plans_hydro
from app.migrations.yaml_loader import load_yaml

RAW = load_yaml("nutrient_plans_hydro.yaml")
LETTUCE = "Salat & Kräuter NFT — TriPart (Low EC)"
COCO = "Cannabis Coco DTW — Canna Coco (9 Wochen ab 12/12)"


class _Rows:
    """The repository calls the upsert helpers make, over dictionaries."""

    def __init__(self) -> None:
        self.ferts: dict = {}
        self.plans: dict = {}
        self.entries: dict = {}

    # fertilizers
    def get_global_fertilizers(self):
        return [f for f in self.ferts.values() if not f.tenant_key]

    # plans
    def get_global_plans(self):
        return [p for p in self.plans.values() if not p.tenant_key]

    def get_phase_entries(self, plan_key):
        return [e for e in self.entries.values() if e.plan_key == plan_key]

    def create_phase_entry(self, entry):
        entry.key = f"e{len(self.entries)}"
        self.entries[entry.key] = entry
        return entry

    def update_phase_entry(self, key, entry):
        entry.key = key
        self.entries[key] = entry

    def delete_phase_entry(self, key):
        del self.entries[key]


def _store(rows: dict, prefix: str) -> dict:
    def create(model):
        model.key = f"{prefix}{len(rows)}"
        rows[model.key] = model
        return model

    return {"create": create, "update": lambda key, model: rows.__setitem__(key, model)}


@pytest.fixture
def rows(monkeypatch) -> _Rows:
    rows = _Rows()
    fert_repo = SimpleNamespace(get_global_fertilizers=rows.get_global_fertilizers, **_store(rows.ferts, "f"))
    plan_repo = SimpleNamespace(
        get_global_plans=rows.get_global_plans,
        get_phase_entries=rows.get_phase_entries,
        create_phase_entry=rows.create_phase_entry,
        update_phase_entry=rows.update_phase_entry,
        delete_phase_entry=rows.delete_phase_entry,
        **_store(rows.plans, "p"),
    )
    for raw in load_yaml("fertilizers.yaml")["fertilizers"]:
        fert_repo.create(_build_fertilizer(raw))
    monkeypatch.setattr(seed_nutrient_plans_hydro, "get_fertilizer_repo", lambda: fert_repo)
    monkeypatch.setattr(seed_nutrient_plans_hydro, "get_nutrient_plan_repo", lambda: plan_repo)
    monkeypatch.setattr(seed_nutrient_plans_hydro, "get_db", lambda: SimpleNamespace(has_collection=lambda _: False))
    return rows


def _written(rows: _Rows) -> dict:
    """Plan name -> (sequence, product, ml/L) of every dosage in the store."""
    out: dict = {}
    for plan in rows.plans.values():
        out[plan.name] = sorted(
            (e.sequence_order, rows.ferts[d.fertilizer_key].product_name, d.ml_per_liter)
            for e in rows.get_phase_entries(plan.key)
            for c in e.delivery_channels
            for d in c.fertilizer_dosages
        )
    return out


def _shipped() -> dict:
    return {
        plan["name"]: sorted(
            (e["sequence_order"], d["product_name"], d["ml_per_liter"])
            for e in plan["phase_entries"]
            for c in e["delivery_channels"]
            for d in c.get("fertilizer_dosages", [])
        )
        for plan in RAW["nutrient_plans"]
    }


def test_the_two_sourced_plans_arrive_with_every_dosage(rows) -> None:
    run_seed_nutrient_plans_hydro()

    assert {plan.name for plan in rows.plans.values()} == {LETTUCE, COCO}
    assert _written(rows) == _shipped()


def test_only_products_the_two_plans_dose_are_loaded() -> None:
    dosed = {product for dosages in _shipped().values() for _, product, _ in dosages}

    assert {f["product_name"] for f in RAW["fertilizers"]} == dosed


def test_the_coco_plan_is_the_table_of_the_manufacturer() -> None:
    """CANNA COCO schedule V26.02 (DE), single values from V25.01 (AU); week 1 is not in it, W15 is water only."""
    (plan,) = (p for p in RAW["nutrient_plans"] if p["name"] == COCO)
    products = ("Canna Coco A", "Canna Coco B", "Canna Rhizotonic", "Canna PK 13/14", "Canna CalMag Agent")
    table = {}
    for entry in plan["phase_entries"]:
        doses = {
            d["product_name"]: d["ml_per_liter"] for c in entry["delivery_channels"] for d in c["fertilizer_dosages"]
        }
        assert set(doses) <= set(products)
        table[entry["week_start"], entry["week_end"]] = tuple(doses.get(p, 0) for p in products)

    assert table == {
        (1, 1): (0, 0, 0, 0, 0),
        (2, 2): (2.9, 2.9, 4.0, 0, 0.7),
        (3, 6): (2.9, 2.9, 2.0, 0, 0.7),
        (7, 8): (3.3, 3.3, 2.0, 0, 0.7),
        (9, 11): (3.3, 3.3, 0.5, 0, 0.7),
        (12, 12): (3.3, 3.3, 0.5, 1.5, 0.7),
        (13, 13): (2.9, 2.9, 0.5, 0, 0.7),
        (14, 14): (2.9, 2.9, 0, 0, 0.7),
        (15, 15): (0, 0, 0, 0, 0),
    }


def _channel_issues(rows: _Rows, name: str) -> list[tuple[int, str]]:
    (plan,) = (p for p in rows.plans.values() if p.name == name)
    return [
        (entry.sequence_order, issue)
        for entry in rows.get_phase_entries(plan.key)
        for result in DeliveryChannelValidator().validate_channels(entry.delivery_channels, rows.ferts)[
            "channel_results"
        ]
        for issue in result["issues"]
    ]


def test_the_validation_tab_shows_no_alert_for_the_coco_plan(rows) -> None:
    run_seed_nutrient_plans_hydro()

    assert _channel_issues(rows, COCO) == []


def test_the_lettuce_plan_has_one_known_alert(rows) -> None:
    """The chart puts 4.0 ml/L TriPart at about EC 1.2, the plan aims at 0.9; no source says which of them is wrong."""
    run_seed_nutrient_plans_hydro()

    assert _channel_issues(rows, LETTUCE) == [
        (2, "EC mismatch: target 0.9 mS, calculated 1.16 mS (delta 0.26, tolerance 0.10)")
    ]


def test_a_second_boot_creates_nothing(rows) -> None:
    run_seed_nutrient_plans_hydro()
    before = (set(rows.ferts), set(rows.plans), set(rows.entries))
    run_seed_nutrient_plans_hydro()

    assert (set(rows.ferts), set(rows.plans), set(rows.entries)) == before
    assert _written(rows) == _shipped()


def test_a_missing_product_stops_the_plans_instead_of_dropping_a_dosage(rows, monkeypatch) -> None:
    without = {**RAW, "fertilizers": [f for f in RAW["fertilizers"] if f["product_name"] != "TriPart Grow"]}
    monkeypatch.setattr(seed_nutrient_plans_hydro, "load_yaml", lambda _: without)

    run_seed_nutrient_plans_hydro()

    assert rows.plans == {}


def test_every_volume_of_the_file_reaches_the_model(rows) -> None:
    """``fertigation_params`` with a volume built default run times and lost the litres."""
    run_seed_nutrient_plans_hydro()

    channels = [c for e in rows.entries.values() for c in e.delivery_channels]
    assert channels and all(c.method_params and c.method_params.volume_per_feeding_liters > 0 for c in channels)


@pytest.mark.parametrize(
    "module", [seed_gardol, seed_plagron, seed_nutrient_plans_ro, seed_nutrient_plans_outdoor], ids=lambda m: m.__name__
)
def test_every_field_by_field_loader_carries_the_time_base(module) -> None:
    raw = {
        "phase_name": "dormancy",
        "sequence_order": 1,
        "week_start": 1,
        "week_end": 8,
        "npk_ratio": [0.0, 0.0, 0.0],
        "delivery_channels": [],
    }
    marked, plain = module._build_phase_entries([{**raw, "time_base": "calendar_year"}, raw], {})

    assert (marked.time_base, plain.time_base) == (PlanTimeBase.CALENDAR_YEAR, PlanTimeBase.FROM_PLANTING)
