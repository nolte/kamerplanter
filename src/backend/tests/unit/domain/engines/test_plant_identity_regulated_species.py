"""REQ-055 §17.5, PS-PRI-040 (F-39) — which species count as cannabis, however somebody wrote the name."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import app
from app.domain.engines.plant_identity_engine import PlantIdentityEngine

SEEDS = Path(app.__file__).parent / "migrations" / "seed_data"


@pytest.mark.parametrize(
    "name",
    [
        "Cannabis sativa",
        "C. sativa",
        "C. sativa L.",
        "c.indica",
        "C. ruderalis",
        "C. × sativa",
        "Cannabis-Hybride",
        "Cannabis.",
        "Cannabis_sativa",
        "cannabis/hybrid",
        "(Cannabis) x",
        "× Cannabis sativa",
        '"Cannabis sativa"',
        "\u200bCannabis sativa",
        "Can\u00adnabis sativa",
        "Ｃａｎｎａｂｉｓ sativa",
        "Cánnabis sativa",
        "Cannabis2 sativa",
        "Hybride (Cannabis sativa × indica)",
        "Hanf",
        "Hemp",
        "Marihuana",
        "marijuana",
        "Canabis sativa",
        "Kannabis",
        "CannabisSativa",
        "Can-nabis sativa",
        "\u0421annabis sativa",
        "C\u0430nn\u0430bis s\u0430tiv\u0430",
        "\u0421. sativa",
        "\u03f9annabis",
        "Nutzhanf",
        "Faserhanf",
        "Hanfpflanze",
        "Echter Hanf",
        "Gewöhnlicher Hanf",
        "Industrial hemp",
        "Hanf Finola",
        "",
        "???",
        None,
    ],
)
def test_a_scientific_name_that_is_or_may_be_cannabis(name) -> None:
    assert PlantIdentityEngine.is_regulated(name)


@pytest.mark.parametrize(
    "name",
    [
        "Castanea sativa",
        "Canna indica",
        "Crocus sativus",
        "Trachycarpus fortunei",
        "Avena sativa",
        "Eruca sativa",
        "Datisca cannabina",
        "Apocynum cannabinum",
        "C. sativus",
        "Hanfpalme",
        "Sunn Hemp",
        "Crotalaria juncea",
        "Protea africana bisulcata",
    ],
)
def test_a_scientific_name_that_only_looks_like_it(name) -> None:
    assert not PlantIdentityEngine.is_regulated(name)


@pytest.mark.parametrize(
    "common",
    ["Cannabis", "Hanf", " hemp ", "Marihuana", "Marijuana-Pflanze", "Medizinisches Cannabis"]
    + ["Canabis", "Kannabis", "CannabisSativa", "Can-nabis", "\u0421annabis", "C. sativa", "C. indica Lam."]
    + ["Nutzhanf", "Faserhanf", "Hanfpflanze", "Echter Hanf", "Gewöhnlicher Hanf", "Industrial hemp"],
)
def test_a_common_name_gives_an_invented_species_away(common) -> None:
    assert PlantIdentityEngine.is_regulated("Planta mea", ["Meine Pflanze", common])


@pytest.mark.parametrize(
    "common", ["Hanfpalme", "Bogenhanf", "Sunn hemp", "Manila hemp", "Hemp agrimony", "Canna", "Hanf-Palme"]
)
def test_plants_named_after_hemp_are_not_hemp(common) -> None:
    assert not PlantIdentityEngine.is_regulated("Planta mea", [common])


def test_in_the_seed_catalogue_exactly_cannabis_is_regulated() -> None:
    names: dict[str, set[str]] = {}

    def collect(node) -> None:
        if isinstance(node, dict):
            scientific = node.get("scientific_name")
            if isinstance(scientific, str):
                known = names.setdefault(scientific, set())
                known.update(node.get("common_names") or [], node.get("synonyms") or [])
                for translated in (node.get("common_names_i18n") or {}).values():
                    known.update(translated)
            for value in node.values():
                collect(value)
        elif isinstance(node, list):
            for value in node:
                collect(value)

    for path in sorted(SEEDS.glob("*.yaml")):
        collect(yaml.safe_load(path.read_text(encoding="utf-8")))
    assert len(names) > 200
    regulated = {name for name, common in names.items() if PlantIdentityEngine.is_regulated(name, sorted(common))}
    assert regulated == {"Cannabis sativa"}
