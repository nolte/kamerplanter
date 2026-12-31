"""Cross-references of the garden-care seed files (project/requirements/garden-shrub-care.md §6).

Categories, target types, interventions and hint topics are data, so no enum refuses a misspelt slug. The
directory-wide ``seed-schema-conformance`` hook checks each file's shape; this module checks what a per-file schema
cannot: that every reference resolves. An unresolved topic would drop a legal hint without any error.
"""

from __future__ import annotations

from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml

SEED_DIR = Path(__file__).resolve().parents[3] / "app" / "migrations" / "seed_data"


@cache
def _load(name: str) -> Any:
    return yaml.safe_load((SEED_DIR / name).read_text(encoding="utf-8"))


def _slugs(name: str, section: str, key: str = "slug") -> set[str]:
    return {row[key] for row in _load(name)[section]}


@pytest.mark.parametrize(
    ("name", "section", "key"),
    [
        ("activities_garden.yaml", "categories", "slug"),
        ("activities_garden.yaml", "target_types", "slug"),
        ("activities_garden.yaml", "interventions", "slug"),
        ("activities_garden.yaml", "activities", "slug"),
        ("activities_garden.yaml", "activities", "catalog_ref"),
        ("care_hints.yaml", "topics", "slug"),
        ("care_hints.yaml", "hints", "slug"),
        ("jurisdictions.yaml", "jurisdictions", "code"),
        ("pruning_profiles.yaml", "profiles", "scientific_name"),
    ],
)
def test_identities_are_unique(name: str, section: str, key: str) -> None:
    rows = _load(name)[section]
    assert len(_slugs(name, section, key)) == len(rows)


@pytest.mark.parametrize("activity", _load("activities_garden.yaml")["activities"], ids=lambda a: a["slug"])
def test_activity_references_resolve(activity: dict[str, Any]) -> None:
    garden = "activities_garden.yaml"
    assert activity["category"] in _slugs(garden, "categories")
    assert set(activity["target_types"]) <= _slugs(garden, "target_types")
    assert activity.get("intervention") in _slugs(garden, "interventions") | {None}
    assert set(activity["hint_topics"]) <= _slugs("care_hints.yaml", "topics")
    assert activity.get("overlaps_activity") in _slugs("activities.yaml", "activities", "name") | {None}


@pytest.mark.parametrize("hint", _load("care_hints.yaml")["hints"], ids=lambda h: h["slug"])
def test_hint_references_resolve(hint: dict[str, Any]) -> None:
    garden = "activities_garden.yaml"
    assert hint["topic"] in _slugs("care_hints.yaml", "topics")
    assert hint.get("jurisdiction") in _slugs("jurisdictions.yaml", "jurisdictions", "code") | {None}
    assert hint.get("replaces") in _slugs("care_hints.yaml", "hints") | {None}
    assert set(hint["applies_to"].get("target_types", [])) <= _slugs(garden, "target_types")
    assert set(hint["applies_to"].get("interventions", [])) <= _slugs(garden, "interventions")
    for month_day in hint.get("period", {}).values():
        date.fromisoformat(f"2028-{month_day}")  # leap year: 02-29 is a legal day


def test_every_topic_carries_a_hint() -> None:
    used = {hint["topic"] for hint in _load("care_hints.yaml")["hints"]}
    assert used == _slugs("care_hints.yaml", "topics")


def test_parent_jurisdictions_exist_and_match_the_code() -> None:
    codes = _slugs("jurisdictions.yaml", "jurisdictions", "code")
    for row in _load("jurisdictions.yaml")["jurisdictions"]:
        if "parent" in row:
            assert row["parent"] in codes
            assert row["code"].startswith(f"{row['parent']}-")


@pytest.mark.parametrize("profile", _load("pruning_profiles.yaml")["profiles"], ids=lambda p: p["scientific_name"])
def test_profile_references_resolve(profile: dict[str, Any]) -> None:
    seeded = {
        species["scientific_name"]
        for path in SEED_DIR.glob("*.yaml")
        if path.name != "pruning_profiles.yaml"
        for section in ("species", "new_species")
        for species in (_load(path.name) or {}).get(section, [])
        if isinstance(species, dict) and "scientific_name" in species
    }
    assert profile["scientific_name"] in seeded
    garden = "activities_garden.yaml"
    avoided = set(profile.get("avoid", {}).get("months", []))
    excluded = {row["activity"] for row in profile.get("exclude", [])}
    assert excluded <= _slugs(garden, "activities")
    for cut in profile["cuts"]:
        assert cut["activity"] in _slugs(garden, "activities") - excluded
        assert cut.get("intervention") in _slugs(garden, "interventions") | {None}
        assert not avoided & set(cut["timing"]["fallback_months"])
    fact_sheet = SEED_DIR.parents[4] / profile["evidence"]["ref"]
    assert fact_sheet.is_file(), fact_sheet


def _hard_cuts() -> list[tuple[str, list[int]]]:
    """Every seeded cut that fells, coppices or rejuvenates, with its fallback months.

    A profile cut inherits the intervention of its activity unless it sets its own.
    """
    activities = {row["slug"]: row for row in _load("activities_garden.yaml")["activities"]}
    cuts = [(slug, slug, row.get("intervention"), row["timing"]) for slug, row in activities.items() if "timing" in row]
    for profile in _load("pruning_profiles.yaml")["profiles"]:
        for cut in profile["cuts"]:
            slug = cut["activity"]
            intervention = cut.get("intervention", activities[slug].get("intervention"))
            cuts.append((f"{profile['scientific_name']}: {slug}", slug, intervention, [cut["timing"]]))
    return [
        (label, window["fallback_months"])
        for label, slug, intervention, windows in cuts
        if intervention in {"coppice", "remove"} or "rejuvenation" in slug
        for window in windows
        if "fallback_months" in window
    ]


def test_hard_cuts_exist() -> None:
    """The guard below must not pass because its selection is empty."""
    labels = {label for label, _ in _hard_cuts()}
    assert {"hedge-rejuvenation", "shrub-rejuvenation", "tree-felling", "hedge-removal"} <= labels
    assert "Rubus idaeus: berry-shrub-cut" in labels


@pytest.mark.parametrize(("label", "months"), _hard_cuts(), ids=lambda value: value if isinstance(value, str) else "")
def test_hard_cuts_stay_out_of_the_prohibited_period(label: str, months: list[int]) -> None:
    """§ 39 (5) no. 2 BNatSchG: no cutting down, coppicing or removing from 1 March to 30 September."""
    assert not set(months) & set(range(3, 10)), label
