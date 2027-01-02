"""Which beneficial the catalogue names for which pest (#3501, REQ-010 v1.11).

``get_pest`` reads the beneficials of a pest with ``@detection_slug IN b.preys_on``: an exact
comparison with the slug of ONE species. ``preys_on`` named only the slug of the first aphid,
whitefly and mealybug, and the pests of ``plant_info.yaml`` had no slug at all, so seven pests
returned no beneficial, whatever the biology. Two of them listed a release of lacewings and
ladybirds under ``treatments[]`` at the same time.

Pinned here over the committed seed data:

(a) every value of ``preys_on`` is the ``detection_slug`` of exactly one seeded pest;
(b) every seeded ``detection_slug`` is a pest taxon of the recognition taxonomy, same species;
(c) the seven pests return the beneficials two independent sources name, and not the pairs
    that were checked and left out;
(d) every release of a beneficial the catalogue has (``treatments[]``) has its link, and every
    release is classified in :data:`BENEFICIAL_OF_RELEASE`;
(e) every pair added since #3501 sits under its sources in ``pest_taxonomy.py``.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from app.domain.models import pest_taxonomy
from app.domain.models.ipm import Pest
from app.domain.models.pest_taxonomy import beneficial_taxa, pest_taxa
from app.migrations.seed_ipm_rows import build_pests, build_target_edges, build_treatments
from app.migrations.yaml_loader import load_yaml

#: The plant-info files whose IPM rows are seeded (``test_seed_ipm_rows.py`` pins the list).
_IPM_ROW_FILES = ("adventskalender.yaml", "plant_info.yaml")

#: Release treatment -> slug of its beneficial; ``None``: the catalogue has no such beneficial.
BENEFICIAL_OF_RELEASE: dict[str, str | None] = {
    "Phytoseiulus persimilis": "predatory_mite",
    "Amblyseius swirskii": "predatory_mite",
    "Amblyseius cucumeris": "predatory_mite",
    "Encarsia formosa": "parasitoid_wasp",
    "Chrysoperla carnea (Lacewing Larvae)": "lacewing",
    "Adalia bipunctata (Two-Spot Ladybird)": "ladybird",
    "Trichogramma spp. (Egg Parasitoids)": None,
}

#: The pests of #3501 and the beneficials their sources support.
EXPECTED: dict[str, set[str]] = {
    "Myzus persicae": {"ladybird", "lacewing", "hoverfly"},
    "Macrosiphum euphorbiae": {"ladybird", "lacewing", "hoverfly"},
    "Chaetosiphon fragaefolii": {"ladybird", "lacewing", "hoverfly"},
    "Rhopalosiphum nymphaeae": {"ladybird"},
    "Bemisia tabaci": {"predatory_mite"},
    "Aleyrodes proletella": set(),  # checked: none the sources agree on
    "Planococcus citri": {"ladybird", "lacewing"},
}

#: Pairs from before #3501, carried without a source. May only shrink.
PAIRS_WITHOUT_A_RECORDED_SOURCE: frozenset[tuple[str, str]] = frozenset(
    {
        ("ladybird", "aphid"),
        ("ladybird", "spider_mite"),
        ("ladybird", "mealybug"),
        ("lacewing", "aphid"),
        ("lacewing", "spider_mite"),
        ("lacewing", "thrips_frankliniella"),
        ("hoverfly", "aphid"),
        ("predatory_mite", "spider_mite"),
        ("predatory_mite", "thrips_frankliniella"),
        ("predatory_mite", "thrips_echinothrips"),
        ("parasitoid_wasp", "whitefly"),
    }
)


def _seeded_pests() -> dict[str, Pest]:
    """Every pest a fresh installation holds, by scientific name; ``ipm.yaml`` wins like in the seed."""
    pests = {row["scientific_name"]: Pest.model_validate(row) for row in load_yaml("ipm.yaml")["pests"]}
    for name in _IPM_ROW_FILES:
        for pest in build_pests(load_yaml(name), source=name):
            pests.setdefault(pest.scientific_name, pest)
    return pests


def _releases() -> tuple[set[str], list[tuple[str, str]]]:
    """``(release treatments, (release treatment, scientific name of the pest))``."""
    ipm = load_yaml("ipm.yaml")
    treatments: list[dict[str, Any]] = list(ipm["treatments"])
    edges = [(ipm["pests"], [tuple(pair) for pair in ipm["pest_treatments"]])]
    for name in _IPM_ROW_FILES:
        data = load_yaml(name)
        treatments += [t.model_dump(mode="json") for t in build_treatments(data, source=name)]
        edges.append(([*ipm["pests"], *data["new_pests"]], build_target_edges(data, source=name)[0]))
    released = {t["name"] for t in treatments if t.get("application_method") == "release"}
    pairs: list[tuple[str, str]] = []
    for pests, rows in edges:
        scientific = {pest["common_name"]: pest["scientific_name"] for pest in pests}
        pairs += [(t, scientific[p]) for t, p in rows if t in released and p in scientific]
    return released, pairs


def _beneficials_of(pest: Pest) -> set[str]:
    """What ``ArangoIpmRepository.get_beneficials_for_pest_slug`` selects for the pest."""
    return {b.slug for b in beneficial_taxa() if pest.detection_slug and pest.detection_slug in b.preys_on}


def test_every_prey_is_the_slug_of_exactly_one_seeded_pest() -> None:
    slugs = Counter(pest.detection_slug for pest in _seeded_pests().values() if pest.detection_slug)
    dangling = [(b.slug, prey) for b in beneficial_taxa() for prey in b.preys_on if slugs[prey] != 1]

    assert sum(len(b.preys_on) for b in beneficial_taxa()) >= len(PAIRS_WITHOUT_A_RECORDED_SOURCE)
    assert dangling == [], f"preys_on values that name no seeded pest, or several: {dangling}"


def test_every_seeded_slug_is_a_pest_taxon() -> None:
    taxa = {taxon.slug for taxon in pest_taxa()}
    unknown = {pest.detection_slug for pest in _seeded_pests().values() if pest.detection_slug} - taxa

    assert unknown == set()


@pytest.mark.parametrize("scientific_name", list(EXPECTED))
def test_a_pest_returns_the_beneficials_its_sources_support(scientific_name: str) -> None:
    assert _beneficials_of(_seeded_pests()[scientific_name]) == EXPECTED[scientific_name]


@pytest.mark.parametrize("scientific_name", ["Bemisia tabaci", "Planococcus citri", "Chaetosiphon fragaefolii"])
def test_a_pest_of_plant_info_maps_to_the_taxon_of_its_own_species(scientific_name: str) -> None:
    slug = _seeded_pests()[scientific_name].detection_slug

    assert [t.scientific_name for t in pest_taxa() if t.slug == slug] == [scientific_name]


def test_every_release_is_classified() -> None:
    released, _ = _releases()

    assert released == set(BENEFICIAL_OF_RELEASE)


def test_a_release_names_no_beneficial_the_pest_does_not_list() -> None:
    _, pairs = _releases()
    pests = _seeded_pests()
    missing = [
        (treatment, name)
        for treatment, name in pairs
        if (slug := BENEFICIAL_OF_RELEASE[treatment]) is not None and slug not in _beneficials_of(pests[name])
    ]

    assert len(pairs) >= 15  # a scan that finds no release is broken, not clean
    assert missing == [], f"treatments[] releases a beneficial that beneficials[] does not name: {missing}"


def test_every_added_pair_sits_under_its_sources() -> None:
    """In ``preys_on`` each prey is a line of its own, its ``# Source:`` comments directly above it."""
    lines = Path(pest_taxonomy.__file__).read_text(encoding="utf-8").splitlines()
    sources: dict[tuple[str, str], set[str]] = {}
    beneficial, inside = "", False
    above: set[str] = set()
    for line in (raw.strip() for raw in lines):
        if found := re.fullmatch(r'slug="(\w+)",', line):
            beneficial = found[1]
        elif line == "preys_on=[":
            inside, above = True, set()
        elif inside and line == "],":
            inside = False
        elif inside and (found := re.match(r"# Source: (https://\S+)", line)):
            above.add(found[1])
        elif inside and (found := re.fullmatch(r'"(\w+)",', line)):
            sources[(beneficial, found[1])] = above
            above = set()

    assert set(sources) == {(b.slug, prey) for b in beneficial_taxa() for prey in b.preys_on}
    assert {pair for pair, urls in sources.items() if len(urls) < 2} == PAIRS_WITHOUT_A_RECORDED_SOURCE
