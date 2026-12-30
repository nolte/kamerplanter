"""Every shipped nutrient plan keeps the one week convention: adjacent weeks, both bounds inclusive (#3399).

The seeds drifted into two conventions because nothing ran them through the validator. This walks every
``nutrient_plans`` list under ``seed_data`` - a new file is covered without a change here - builds the
model the loaders build and expects no finding.

``_CONTRADICTORY`` holds the plans whose intended weeks are not known. No seeder loads them; each is pinned with
its exact findings, so one more finding fails, and so does a repaired plan whose entry was left behind.
"""

from __future__ import annotations

import pytest

from app.domain.engines.nutrient_plan_engine import NutrientPlanValidator
from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry
from app.migrations.yaml_loader import SEED_DATA_DIR, load_yaml_path

#: The text of the plan contradicts the weeks of its entries, so their length is not known.
_CONTRADICTORY = {
    "Cannabis Coco DTW — Canna Coco (8W Blüte)": ["Shared boundary week W10"],
    "Cannabis DWC Rezirkulierend — TriPart (GHE)": ["Shared boundary week W11"],
    "Cannabis Autoflower Coco — Canna Coco (10 Wochen)": ["Shared boundary week W3", "Shared boundary week W5"],
    "Microgreens — Minimal (TriPart)": ["Overlapping weeks: germination (W1-1)", "Shared boundary week W2"],
}


def _seeded_plans() -> dict[str, list[dict]]:
    plans: dict[str, list[dict]] = {}
    for path in sorted(SEED_DATA_DIR.glob("*.yaml")):
        data = load_yaml_path(path)
        for plan in data.get("nutrient_plans", []) if isinstance(data, dict) else []:
            assert plan["name"] not in plans, f"two seed plans are named {plan['name']!r}"
            plans[plan["name"]] = plan["phase_entries"]
    return plans


_PLANS = _seeded_plans()


def _issues(raw_entries: list[dict]) -> list[str]:
    entries = [
        NutrientPlanPhaseEntry(
            plan_key="seed",
            **{k: raw[k] for k in ("phase_name", "sequence_order", "week_start", "week_end", "time_base") if k in raw},
        )
        for raw in raw_entries
    ]
    return NutrientPlanValidator().validate_completeness(entries)["issues"]


def test_the_walk_reaches_every_plan_file() -> None:
    assert len(_PLANS) > 40
    assert set(_CONTRADICTORY) <= set(_PLANS)


@pytest.mark.parametrize("name", _PLANS)
def test_the_validator_has_no_finding(name: str) -> None:
    issues = _issues(_PLANS[name])
    expected = _CONTRADICTORY.get(name, [])

    assert len(issues) == len(expected), issues
    for issue, start in zip(issues, expected, strict=True):
        assert issue.startswith(start), issues


def test_no_contradictory_plan_is_loaded() -> None:
    """#3427: a plan with open findings lives only in the file no seeder names, and that file holds nothing else."""
    unverified = {
        p["name"] for p in load_yaml_path(SEED_DATA_DIR / "nutrient_plans_hydro_unverified.yaml")["nutrient_plans"]
    }
    loaders = "".join(p.read_text(encoding="utf-8") for p in SEED_DATA_DIR.parent.glob("seed_*.py"))

    assert unverified == set(_CONTRADICTORY)
    assert 'load_yaml("nutrient_plans_hydro_unverified.yaml")' not in loaders
    assert 'load_yaml("nutrient_plans_hydro.yaml")' in loaders


@pytest.mark.parametrize("name", [n for n in _PLANS if "Gardol Grünpflanzendünger" in n and "Guzmania" not in n])
def test_a_houseplant_plan_states_the_count_of_every_entry(name: str) -> None:
    """The recurring entries are laid out over the year, the one-time entries from planting; both are said."""
    for entry in _PLANS[name]:
        assert entry["time_base"] == ("calendar_year" if entry["is_recurring"] else "from_planting")
