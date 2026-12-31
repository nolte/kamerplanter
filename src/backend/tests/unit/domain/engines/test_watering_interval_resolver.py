"""#3465 — the order of the sources of a watering interval, and what counts as a species value."""

from __future__ import annotations

from typing import Any

import pytest

from app.domain.engines.watering_interval_resolver import (
    DEFAULT_PHASE_INTERVALS,
    PhaseWatering,
    phase_watering,
    resolve_watering_interval,
)
from app.domain.models.care_reminder import CareProfile
from app.migrations.yaml_loader import load_yaml


def _interval(phase: PhaseWatering, **profile: Any) -> int:
    return resolve_watering_interval(CareProfile(watering_interval_days=10, **profile), phase)


ALL = PhaseWatering("vegetative", species_days=17, phase_days=5)
PHASE_ONLY = PhaseWatering("vegetative", phase_days=5)
LEARNED = {"watering_interval_learned": 12, "watering_interval_learned_base": 17}


@pytest.mark.parametrize(
    ("phase", "profile", "days"),
    [
        (ALL, {"watering_interval_source": "user", **LEARNED}, 10),
        (ALL, {"watering_interval_source": "template", **LEARNED}, 12),
        (ALL, {"watering_interval_source": "template"}, 17),
        (PHASE_ONLY, {"watering_interval_source": "species"}, 10),
        (PHASE_ONLY, {"watering_interval_source": "template"}, 5),
        (PhaseWatering("vegetative"), {"watering_interval_source": "template"}, 10),
    ],
    ids=["user", "learned", "species, for the phase", "species, general", "phase", "template"],
)
def test_the_first_source_with_a_value_decides(phase: PhaseWatering, profile: dict[str, Any], days: int) -> None:
    assert _interval(phase, **profile) == days


@pytest.mark.parametrize(("phase_days", "days"), [(5, 10), (14, 14)])
def test_an_interval_of_unknown_origin_waters_less_often(phase_days: int, days: int) -> None:
    assert _interval(PhaseWatering("vegetative", phase_days=phase_days)) == days


@pytest.mark.parametrize(("learned", "days"), [(11, 17), (20, 20)])
def test_a_learned_interval_without_a_base_never_shortens(learned: int, days: int) -> None:
    """It may have been learned from the reminders of a five-day phase."""
    assert _interval(ALL, watering_interval_source="template", watering_interval_learned=learned) == days


def test_an_interval_learned_in_one_phase_is_not_used_in_the_next() -> None:
    profile = {
        "watering_interval_source": "template",
        "watering_interval_learned": 4,
        "watering_interval_learned_base": 5,
    }
    assert _interval(PHASE_ONLY, **profile) == 4
    assert _interval(PhaseWatering("ripening", phase_days=7), **profile) == 7


def test_a_rest_phase_goes_before_every_source() -> None:
    rest = PhaseWatering("winter_rest", phase_days=30)
    assert _interval(rest, watering_interval_source="user") == 30
    learned = {"watering_interval_learned": 28, "watering_interval_learned_base": 30}
    assert _interval(rest, watering_interval_source="template", **learned) == 30


# ── what the species says ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("phase", "own", "days"),
    [
        ("flowering", [("vegetative", 7), ("flowering", 10)], 10),
        ("active_growth", [("vegetative", 17), ("dormancy", 35)], 17),
        ("active_growth", [("vegetative", 5), ("mature", 7)], 7),
        ("flowering", [("vegetative", 17), ("dormancy", 35)], 17),
        (None, [("vegetative", 17), ("dormancy", 35)], 17),
        ("flowering", [("vegetative", 7), ("flowering", 2)], None),
        ("winter_rest", [("vegetative", 17), ("winter_rest", 35)], None),
        ("active_growth", [("winter_rest", 35)], None),
        ("vegetative", [("flowering", 9)], None),
        ("fruiting", list(DEFAULT_PHASE_INTERVALS.items()), None),
    ],
    ids=[
        "same name",
        "same kind",
        "longest of a kind",
        "the ordinary rhythm",
        "no phase",
        "the default of this phase",
        "a rest takes none",
        "a rest gives none",
        "a flowering gives none to other phases",
        "only defaults",
    ],
)
def test_the_interval_of_the_species_own_phases(
    phase: str | None, own: list[tuple[str, int | None]], days: int | None
) -> None:
    assert phase_watering(phase, None, own_phases=own).species_days == days


def test_the_defaults_are_the_ones_the_seed_gives_every_species() -> None:
    seeded = {p["name"]: p["watering_interval_days"] for p in load_yaml("species.yaml")["default_phases"]}
    assert seeded == DEFAULT_PHASE_INTERVALS
