"""F-55: how a shared catalogue row is named, compared and found again after a rename."""

from __future__ import annotations

from typing import Any

import pytest

from app.common.enums import ActivityCategory
from app.domain.engines.activity_plan_engine import ActivityPlanEngine
from app.domain.engines.catalogue_identity import (
    NATURAL_KEYS,
    comparison_key,
    describe,
    rows_by_seed_name,
    shared_identity,
)
from app.domain.models.activity import Activity
from app.domain.models.lifecycle import GrowthPhase
from app.domain.models.phase_sequence import PhaseSequence

ROWS: dict[tuple[str, str], dict[str, Any]] = {
    ("species", "s1"): {"_key": "s1", "scientific_name": "Ocimum basilicum", "tenant_key": ""},
    ("species", "own"): {"_key": "own", "scientific_name": "Hortus proprius", "tenant_key": "garden"},
    ("lifecycle_configs", "l1"): {"_key": "l1", "species_key": "s1"},
    ("lifecycle_configs", "l_own"): {"_key": "l_own", "species_key": "own"},
    ("workflow_templates", "w1"): {"_key": "w1", "name": "Plan", "tenant_key": None},
    ("workflow_templates", "w_own"): {"_key": "w_own", "name": "Eigener Plan", "tenant_key": "garden"},
}


def _load(collection: str, key: str) -> dict[str, Any] | None:
    return ROWS.get((collection, key))


@pytest.mark.parametrize(
    ("one", "other"), [("Roma", " roma "), ("Grüne Zebra", "GRÜNE ZEBRA"), ("Ka\u0308fer", "K\u00e4fer")]
)
def test_letter_case_blanks_at_the_ends_and_encoding_do_not_count(one: str, other: str) -> None:
    assert comparison_key(one) == comparison_key(other)


def test_blanks_inside_a_name_count() -> None:
    assert comparison_key("Roma VF") != comparison_key("RomaVF")


@pytest.mark.parametrize(
    ("collection", "row"),
    [
        ("cultivars", {"name": "Roma", "species_key": "s1", "tenant_key": "garden"}),
        ("cultivars", {"name": "Roma", "species_key": "own"}),
        ("lifecycle_configs", {"species_key": "own"}),
        ("growth_phases", {"name": "seedling", "lifecycle_key": "l_own"}),
        ("workflow_phases", {"name": "Eins", "workflow_template_key": "w_own"}),
        ("task_templates", {"name": "Gießen", "workflow_template_key": "w_own"}),
        ("task_templates", {"name": "Gießen", "workflow_template_key": None}),
        ("nutrient_plans", {"name": "  "}),
        ("substrates", {"type": "soil", "brand": "", "name_de": None}),
    ],
)
def test_a_garden_row_and_a_row_nothing_names_have_no_identity(collection: str, row: dict[str, Any]) -> None:
    assert shared_identity(collection, row, _load) is None


def test_a_growth_phase_is_named_by_its_species_not_by_its_lifecycle() -> None:
    ROWS["lifecycle_configs", "l2"] = {"_key": "l2", "species_key": "s1"}
    first, second = ({"name": "seedling", "lifecycle_key": key} for key in ("l1", "l2"))

    assert shared_identity("growth_phases", first, _load) == shared_identity("growth_phases", second, _load)
    assert describe("growth_phases", first, _load) == "Ocimum basilicum / seedling"


def test_every_catalogue_states_how_a_duplicate_is_resolved() -> None:
    for collection, declared in NATURAL_KEYS.items():
        assert (declared.resolved_by == "rename") == (declared.name_field is not None), collection
        assert declared.name_field in (None, *(part.field for part in declared.parts)), collection


def test_a_shipped_row_is_found_by_its_first_name_and_wins_over_one_that_took_it() -> None:
    renamed = PhaseSequence(_key="1", name="Neu", display_name="Neu", shipped_as="indoor_default")
    took_it = PhaseSequence(_key="2", name="Indoor_Default", display_name="x")

    found = rows_by_seed_name([took_it, renamed])

    assert found["indoor_default"] is renamed
    assert found["neu"] is renamed


def test_a_generated_plan_names_each_step_once() -> None:
    """A shared plan holds a name once, so two activities that differ in letter case only must not end in a 409."""
    activities = [
        Activity(_key=str(n), name=name, category=ActivityCategory.PRUNING, sort_order=n)
        for n, name in enumerate(("Topping", "topping", "topping (2)"))
    ]
    phase = GrowthPhase(name="vegetative", lifecycle_key="l1", typical_duration_days=60, sequence_order=1)

    _plan, steps = ActivityPlanEngine().generate_plan(species_name="Basil", phases=[phase], activities=activities)

    names = [comparison_key(step.name) for step in steps]
    assert len(steps) == 3
    assert len(set(names)) == 3
