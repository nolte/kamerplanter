"""#3456: a sourced value reaches a stored species group by group, and never replaces what is known."""

from __future__ import annotations

from pathlib import Path

import pytest

import app.migrations
from app.domain.models.species import Species, Toxicity
from app.migrations.seed_enrichment import fill_empty_fields, fill_unknown_toxicity


def _species(toxicity: Toxicity | None) -> Species:
    return Species(scientific_name="Aloe vera", toxicity=toxicity)


def test_an_unknown_group_is_filled_and_a_known_one_stays() -> None:
    species = _species(Toxicity(is_toxic_cats=True, is_toxic_dogs=False, toxic_parts=["leaves"]))

    changed = fill_unknown_toxicity(
        species, Toxicity(is_toxic_cats=False, is_toxic_dogs=True, is_toxic_children=True, toxic_parts=["all"])
    )

    assert changed
    assert species.toxicity == Toxicity(
        is_toxic_cats=True, is_toxic_dogs=False, is_toxic_children=True, toxic_parts=["leaves"]
    )


def test_missing_data_takes_the_whole_value() -> None:
    species, shipped = _species(None), Toxicity(is_toxic_cats=True, severity="mild")
    assert fill_unknown_toxicity(species, shipped)
    assert species.toxicity == shipped


def test_the_raw_form_of_a_seed_file_is_read_too() -> None:
    species = _species(None)
    assert fill_unknown_toxicity(species, {"is_toxic_cats": True})
    assert species.toxicity == Toxicity(is_toxic_cats=True)


@pytest.mark.parametrize("shipped", [None, Toxicity(), Toxicity(is_toxic_cats=False)])
def test_nothing_new_is_no_write(shipped: Toxicity | None) -> None:
    species = _species(Toxicity(is_toxic_cats=True))
    assert not fill_unknown_toxicity(species, shipped)
    assert species.toxicity == Toxicity(is_toxic_cats=True)


def test_severity_none_does_not_join_a_toxic_group() -> None:
    species = _species(Toxicity(is_toxic_cats=True))
    assert not fill_unknown_toxicity(species, Toxicity(is_toxic_cats=False, severity="none"))


def test_the_enrichment_fills_empty_fields_and_single_groups() -> None:
    species = Species(scientific_name="Aloe vera", genus="Aloe", toxicity=Toxicity(is_toxic_cats=True))

    changed = fill_empty_fields(
        species, {"genus": "Other", "description": "A succulent", "toxicity": Toxicity(is_toxic_children=True)}
    )

    assert changed
    assert (species.genus, species.description) == ("Aloe", "A succulent")
    assert species.toxicity == Toxicity(is_toxic_cats=True, is_toxic_children=True)


@pytest.mark.parametrize("seeder", ["seed_plant_info", "seed_plant_info_extended", "seed_adventskalender"])
def test_every_enriching_seeder_fills_through_it(seeder: str) -> None:
    """A fill loop of its own would skip a stored species whose toxicity is known for one group only."""
    source = (Path(app.migrations.__file__).parent / f"{seeder}.py").read_text(encoding="utf-8")
    assert source.count("if fill_empty_fields(enriched, ") == 1
    assert "setattr(enriched" not in source and "setattr(existing" not in source
