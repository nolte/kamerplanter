"""F-55: how a shared catalogue row is named, compared and found again after a rename."""

from __future__ import annotations

from typing import Any

import pytest

from app.common.enums import ActivityCategory
from app.domain.engines.activity_plan_engine import ActivityPlanEngine
from app.domain.engines.catalogue_identity import (
    NATURAL_KEYS,
    SeedRows,
    SpokenPart,
    comparison_key,
    describe,
    shared_identity,
    spoken_parts,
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
    assert describe(spoken_parts("growth_phases", first, _load)) == "Ocimum basilicum / seedling"


def test_a_substrate_is_described_without_the_enum_value_of_its_type() -> None:
    row = {"type": "soil", "brand": "Canna", "name_de": "Terra"}

    assert describe(spoken_parts("substrates", row, _load)) == "Canna / Terra"


def test_only_a_name_nobody_can_change_comes_with_its_display_names() -> None:
    ROWS["phase_sequences", "q1"] = {"name": "indoor_default", "display_name": "Indoor", "display_name_de": "Innen"}
    ROWS["phase_definitions", "d1"] = {"name": "flowering", "display_name": "Flowering", "display_name_de": "Blüte"}
    entry = {"phase_sequence_key": "q1", "phase_definition_key": "d1"}
    phase = {"name": "flowering", "display_name": "Flowering", "lifecycle_key": "l1"}

    assert spoken_parts("phase_sequence_entries", entry, _load) == [
        SpokenPart("indoor_default", "Indoor", "Innen"),
        SpokenPart("flowering", "Flowering", "Blüte"),
    ]
    assert spoken_parts("growth_phases", phase, _load) == [
        SpokenPart("Ocimum basilicum"),
        SpokenPart("flowering", "Flowering"),
    ]
    assert spoken_parts("phase_sequences", ROWS["phase_sequences", "q1"], _load) == [SpokenPart("indoor_default")]


def test_every_catalogue_states_how_a_duplicate_is_resolved() -> None:
    for collection, declared in NATURAL_KEYS.items():
        assert (declared.resolved_by == "rename") == (declared.name_field is not None), collection
        assert declared.name_field in (None, *(part.field for part in declared.parts)), collection


@pytest.mark.parametrize("name", ["Neu", "Indoor_Default"])
@pytest.mark.parametrize("taken_by", ["Indoor_Default", "indoor_default"])
def test_a_renamed_shipped_row_stays_linked_and_is_not_written_any_more(name: str, taken_by: str) -> None:
    renamed = PhaseSequence(_key="1", name=name, display_name="Neu", shipped_as="indoor_default")
    took_it = PhaseSequence(_key="2", name=taken_by, display_name="x")

    found = SeedRows([took_it, renamed])

    assert found.marked("indoor_default") is renamed
    assert found.linked("indoor_default") is renamed
    assert found.shipped("indoor_default") is None


def _sequence(name: str, shipped_as: str | None = None) -> PhaseSequence:
    return PhaseSequence(_key=name, name=name, display_name="x", shipped_as=shipped_as)


def test_a_row_from_before_the_mark_is_the_shipped_one_by_its_exact_name_only() -> None:
    variant, exact = _sequence("Indoor_Default"), _sequence("indoor_default")

    assert SeedRows([variant, exact]).shipped("indoor_default") is exact
    assert SeedRows([variant]).shipped("indoor_default") is None


@pytest.mark.parametrize("holder", [_sequence("Indoor_Default"), _sequence("indoor_default", shipped_as="other")])
def test_an_entry_that_only_holds_the_name_is_linked_and_never_the_shipped_one(holder: PhaseSequence) -> None:
    rows = SeedRows([holder])

    assert rows.linked("indoor_default") is holder
    assert rows.shipped("indoor_default") is None


def _plan_of(names: tuple[str, ...], *, shared: bool, phases: tuple[str, ...] = ("vegetative",)) -> list[str]:
    activities = [
        Activity(_key=str(n), name=name, category=ActivityCategory.PRUNING, sort_order=n)
        for n, name in enumerate(names)
    ]
    grown = [
        GrowthPhase(name=name, lifecycle_key="l1", typical_duration_days=60, sequence_order=n)
        for n, name in enumerate(phases)
    ]
    _plan, steps = ActivityPlanEngine().generate_plan(
        species_name="Basil", phases=grown, activities=activities, shared=shared
    )
    return [step.name for step in steps]


def test_a_gardens_own_plan_keeps_the_names_of_the_activities() -> None:
    names = ("Topping", "topping", "topping (2)")

    assert _plan_of(names, shared=False) == list(names)
    assert _plan_of(("Topping",), shared=False, phases=("same", "same")) == ["Topping", "Topping"]


def test_steps_of_a_shared_plan_differ_across_its_phases_because_they_name_none() -> None:
    """The workflow phase is part of what names a step, but a generated step has none."""
    assert _plan_of(("Topping",), shared=True, phases=("same", "same")) == ["Topping", "Topping (2)"]


def test_a_generated_shared_plan_names_each_step_once() -> None:
    """A shared plan holds a name once, so two activities that differ in letter case only must not end in a 409."""
    activities = [
        Activity(_key=str(n), name=name, category=ActivityCategory.PRUNING, sort_order=n)
        for n, name in enumerate(("Topping", "topping", "topping (2)"))
    ]
    phase = GrowthPhase(name="vegetative", lifecycle_key="l1", typical_duration_days=60, sequence_order=1)

    _plan, steps = ActivityPlanEngine().generate_plan(
        species_name="Basil", phases=[phase], activities=activities, shared=True
    )

    names = [comparison_key(step.name) for step in steps]
    assert len(steps) == 3
    assert len(set(names)) == 3
