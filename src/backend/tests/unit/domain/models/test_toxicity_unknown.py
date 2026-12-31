"""#3456: a toxicity group nobody researched is unknown, never "not toxic" - on every way into and out of a species."""

from __future__ import annotations

import pytest

from app.api.mapping import to_response
from app.api.v1.species.schemas import SpeciesCreate, SpeciesResponse
from app.common.enums import ToxicitySeverity
from app.domain.models.species import Species, Toxicity
from app.migrations.seed_adventskalender import _build_species as build_adventskalender
from app.migrations.seed_plant_info import _build_enrichment as enrich
from app.migrations.seed_plant_info import _build_species as build
from app.migrations.seed_plant_info_extended import _build_enrichment as enrich_extended
from app.migrations.seed_plant_info_extended import _build_species as build_extended

GROUPS = ("is_toxic_cats", "is_toxic_dogs", "is_toxic_children")


def _groups(toxicity: Toxicity | None) -> tuple[bool | None, ...] | None:
    return None if toxicity is None else tuple(getattr(toxicity, group) for group in GROUPS)


def test_a_group_nobody_named_is_unknown() -> None:
    assert _groups(Toxicity(is_toxic_cats=True)) == (True, None, None)
    assert _groups(Toxicity(is_toxic_cats=False, is_toxic_dogs=None)) == (False, None, None)


@pytest.mark.parametrize("empty", [{}, {"severity": None}, {"is_toxic_cats": None, "toxic_parts": []}])
def test_an_object_that_states_nothing_is_missing_data(empty: dict[str, object]) -> None:
    """Otherwise it would block the seeds, which fill a value only where none is stored."""
    assert Species(scientific_name="Hedera helix", toxicity=empty).toxicity is None  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "stated", [{"is_toxic_dogs": False}, {"severity": "none"}, {"toxic_parts": ["leaf"]}, {"toxic_compounds": ["x"]}]
)
def test_an_object_that_states_something_is_kept(stated: dict[str, object]) -> None:
    assert Species(scientific_name="Hedera helix", toxicity=stated).toxicity is not None  # type: ignore[arg-type]


def test_the_response_serves_an_unknown_group_as_null() -> None:
    species = Species(scientific_name="Hedera helix", toxicity=Toxicity(is_toxic_cats=True, is_toxic_dogs=False))

    served = to_response(species, SpeciesResponse).model_dump(mode="json")["toxicity"]

    assert {group: served[group] for group in GROUPS} == {
        "is_toxic_cats": True,
        "is_toxic_dogs": False,
        "is_toxic_children": None,
    }


def test_a_created_species_has_unknown_toxicity() -> None:
    body = SpeciesCreate(scientific_name="Hedera helix")
    assert Species(**body.model_dump(exclude={"common_names_i18n", "premature_bolting_from_phases"})).toxicity is None


@pytest.mark.parametrize("builder", [build, build_extended, build_adventskalender])
def test_a_seeded_species_keeps_an_unnamed_group_unknown(builder) -> None:  # type: ignore[no-untyped-def]
    entry = {"scientific_name": "Hedera helix", "genus": "Hedera", "toxicity": {"is_toxic_cats": True}}
    assert _groups(builder({"new_species": [entry]})[0].toxicity) == (True, None, None)


@pytest.mark.parametrize("builder", [enrich, enrich_extended])
def test_an_enriched_species_keeps_an_unnamed_group_unknown(builder) -> None:  # type: ignore[no-untyped-def]
    data = {"species_enrichment": {"Hedera helix": {"toxicity": {"is_toxic_cats": True}}}}
    assert _groups(builder(data)["Hedera helix"]["toxicity"]) == (True, None, None)


@pytest.mark.parametrize(
    ("flat", "expected"),
    [
        ({"is_toxic": True, "toxic_to": ["cats", "dogs"]}, (True, True, None)),
        ({"is_toxic": True, "toxic_to": ["humans"]}, (None, None, True)),
        ({"is_toxic": True}, (None, None, None)),
        ({"is_toxic": None}, (None, None, None)),
        ({"is_toxic": False}, (False, False, False)),
    ],
)
def test_the_flat_seed_form_says_nothing_about_a_group_it_does_not_name(
    flat: dict[str, object], expected: tuple[bool | None, ...]
) -> None:
    built = enrich_extended({"species_enrichment": {"Aloe vera": flat}})["Aloe vera"]["toxicity"]
    assert _groups(built) == expected


def test_a_severity_does_not_decide_a_group() -> None:
    assert _groups(Toxicity(severity=ToxicitySeverity.NONE)) == (None, None, None)
