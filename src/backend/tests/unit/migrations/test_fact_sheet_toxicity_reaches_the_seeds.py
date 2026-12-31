"""#3456: what a fact sheet calls toxic is in the seeds, or on a list that only gets shorter.

A fact sheet (``spec/knowledge/plants``) is a starting point, not proof: a value is seeded only with three independent
sources (REQ-001, operator decision of 2026-12-31). Until then the species is *unknown* and its page says so. This
test keeps that debt visible per group. It fails when

* a sheet calls a group toxic and the seeds hold nothing, and :data:`AWAITING_SOURCES` does not name it;
* a listed gap is closed - the entry moves to :data:`CLOSED_SINCE`;
* the seeds call a group "not toxic" that the sheet calls toxic - no list excuses that;
* a gap is added or swapped: names and groups are pinned by :data:`GAPS_OF_2026_12_31`.

The seeds are read through the seeders' own builders, so both spellings of the YAML (``toxicity:`` and the flat
``is_toxic`` / ``toxic_to``) count.
"""

from __future__ import annotations

import hashlib
import re
from functools import cache
from pathlib import Path

import app.migrations
from app.domain.calculators.scientific_name import normalize_scientific_name
from app.domain.models.species import Toxicity
from app.migrations import seed_adventskalender, seed_plant_info, seed_plant_info_extended
from app.migrations.yaml_loader import load_yaml

_SHEETS = Path(app.migrations.__file__).resolve().parents[4] / "spec" / "knowledge" / "plants"
_GROUPS = ("cats", "dogs", "children")

#: Sheets whose name differs from the seeded one by more than an author or a synonym.
_SEEDED_AS = {"mentha x piperita": "mentha piperita", "phalaenopsis spp.": "phalaenopsis hybrida"}

#: Sheets of garden shrubs and trees whose species is not in the seeds yet (REQ-001 needs three sources per value
#: first). An entry leaves this list with the seed; its toxic groups are then checked like every other sheet's.
NOT_SEEDED_YET = frozenset(
    {
        "acer_campestre.md",
        "betula_pendula.md",
        "buddleja_davidii.md",
        "carpinus_betulus.md",
        "crataegus_monogyna.md",
        "fagus_sylvatica.md",
        "hydrangea_paniculata.md",
        "philadelphus_coronarius.md",
        "prunus_laurocerasus.md",
        "spiraea_japonica.md",
        "taxus_baccata.md",
        "thuja_occidentalis.md",
    }
)

#: Species -> what its sheet calls toxic and the seeds do not state. ``severity`` stands for a sheet that rates the
#: plant toxic without naming a group.
AWAITING_SOURCES: dict[str, frozenset[str]] = {
    "aglaonema commutatum": frozenset({"children"}),
    "allium porrum": frozenset({"cats", "dogs"}),
    "allium schoenoprasum": frozenset({"cats", "dogs"}),
    "aloe vera": frozenset({"children"}),
    "anthurium andraeanum": frozenset({"children"}),
    "apium graveolens": frozenset({"severity"}),
    "ardisia crenata": frozenset({"cats", "dogs", "children"}),
    "asparagus setaceus": frozenset({"children"}),
    "begonia rex-cultorum": frozenset({"children"}),
    "begonia semperflorens": frozenset({"children"}),
    "cannabis sativa": frozenset({"cats", "dogs", "children"}),
    "capsicum annuum": frozenset({"cats", "dogs"}),
    "clivia miniata": frozenset({"children"}),
    "coffea arabica": frozenset({"children"}),
    "crassula ovata": frozenset({"children"}),
    "cucurbita maxima": frozenset({"severity"}),
    "cucurbita pepo": frozenset({"severity"}),
    "cyclamen persicum": frozenset({"children"}),
    "dahlia pinnata": frozenset({"cats", "dogs"}),
    "dracaena angolensis": frozenset({"children"}),
    "dracaena marginata": frozenset({"children"}),
    "dracaena trifasciata": frozenset({"children"}),
    "euphorbia pulcherrima": frozenset({"children"}),
    "fatsia japonica": frozenset({"cats", "dogs", "children"}),
    "ficus benjamina": frozenset({"children"}),
    "ficus elastica": frozenset({"children"}),
    "ficus lyrata": frozenset({"children"}),
    "gardenia jasminoides": frozenset({"cats", "dogs", "children"}),
    "glycine max": frozenset({"severity"}),
    "hosta spp.": frozenset({"cats", "dogs"}),
    "humulus lupulus": frozenset({"cats", "dogs"}),
    "hydrangea macrophylla": frozenset({"cats"}),
    "impatiens walleriana": frozenset({"severity"}),
    "kalanchoe blossfeldiana": frozenset({"children"}),
    "kalanchoe daigremontiana": frozenset({"children"}),
    "lavandula angustifolia": frozenset({"cats", "dogs"}),
    "levisticum officinale": frozenset({"severity"}),
    "ligustrum vulgare": frozenset({"cats"}),
    "luffa aegyptiaca": frozenset({"severity"}),
    "lupinus polyphyllus": frozenset({"cats", "dogs"}),
    "mentha piperita": frozenset({"cats"}),
    "monstera adansonii": frozenset({"dogs", "children"}),
    "nicotiana tabacum": frozenset({"cats"}),
    "paeonia lactiflora": frozenset({"cats", "dogs", "children"}),
    "pastinaca sativa": frozenset({"severity"}),
    "petroselinum crispum": frozenset({"cats", "dogs"}),
    "phaseolus vulgaris": frozenset({"cats", "dogs", "children"}),
    "physalis peruviana": frozenset({"cats", "dogs", "children"}),
    "salvia rosmarinus": frozenset({"cats", "dogs"}),
    "sambucus nigra": frozenset({"cats", "dogs"}),
    "schefflera arboricola": frozenset({"children"}),
    "solanum lycopersicum": frozenset({"cats", "dogs", "children"}),
    "solanum melongena": frozenset({"cats", "dogs", "children"}),
    "solanum tuberosum": frozenset({"cats", "dogs"}),
    "sorghum bicolor": frozenset({"cats", "dogs"}),
    "spathiphyllum wallisii": frozenset({"cats", "dogs", "children"}),
    "stephanotis floribunda": frozenset({"cats", "dogs", "children"}),
    "strelitzia reginae": frozenset({"cats", "dogs", "children"}),
    "tagetes patula": frozenset({"cats", "dogs"}),
    "tigridia pavonia": frozenset({"severity"}),
    "tradescantia zebrina": frozenset({"children"}),
    "viburnum opulus": frozenset({"cats", "dogs"}),
    "vicia faba": frozenset({"severity"}),
    "vitis vinifera": frozenset({"cats"}),
    "yucca elephantipes": frozenset({"children"}),
    "zamioculcas zamiifolia": frozenset({"cats", "dogs"}),
}

#: Gaps of the list above that have a sourced value by now. Move an entry (or one of its groups) here when you seed it.
CLOSED_SINCE: dict[str, frozenset[str]] = {
    "dracaena trifasciata": frozenset({"cats", "dogs"}),
    "epipremnum aureum": frozenset({"cats", "dogs", "children"}),
    "euphorbia pulcherrima": frozenset({"cats", "dogs"}),
    "ficus benjamina": frozenset({"cats", "dogs"}),
    "ficus elastica": frozenset({"cats", "dogs"}),
    "ficus lyrata": frozenset({"cats", "dogs"}),
    "hedera helix": frozenset({"cats", "dogs", "children"}),
    "helleborus niger": frozenset({"cats", "dogs", "children"}),
    "hemerocallis spp.": frozenset({"cats"}),
    "hippeastrum hybridum": frozenset({"cats", "dogs", "children"}),
    "hydrangea macrophylla": frozenset({"dogs", "children"}),
    "kalanchoe blossfeldiana": frozenset({"cats", "dogs"}),
    "kalanchoe daigremontiana": frozenset({"cats", "dogs"}),
    "ligustrum vulgare": frozenset({"dogs", "children"}),
    "lupinus polyphyllus": frozenset({"children"}),
    "monstera adansonii": frozenset({"cats"}),
    "monstera deliciosa": frozenset({"cats", "dogs", "children"}),
    "nicotiana tabacum": frozenset({"dogs", "children"}),
    "oxalis triangularis": frozenset({"cats", "dogs"}),
    "pelargonium zonale": frozenset({"cats", "dogs"}),
    "philodendron hederaceum": frozenset({"cats", "dogs", "children"}),
    # The sheets of both now name the groups; the severity itself stays unknown.
    "prunus avium": frozenset({"severity"}),
    "prunus domestica": frozenset({"severity"}),
    "rheum rhabarbarum": frozenset({"cats", "dogs", "children"}),
    "rhododendron simsii": frozenset({"cats", "dogs", "children"}),
    "rhododendron spp.": frozenset({"cats", "dogs", "children"}),
    "sambucus nigra": frozenset({"children"}),
    "schefflera arboricola": frozenset({"cats", "dogs"}),
    "solanum tuberosum": frozenset({"children"}),
    "tradescantia zebrina": frozenset({"cats", "dogs"}),
    "viburnum opulus": frozenset({"children"}),
    "vitis vinifera": frozenset({"dogs"}),
    "yucca elephantipes": frozenset({"cats", "dogs"}),
    "zamioculcas zamiifolia": frozenset({"children"}),
    "zantedeschia aethiopica": frozenset({"cats", "dogs", "children"}),
}

#: SHA-256 over the names and groups of both lists together, taken on 2026-12-31. Moving a gap keeps it; adding,
#: swapping or dropping one breaks it. Never recompute it to let a new gap in.
GAPS_OF_2026_12_31 = "a06b59731d90ad5644aedd8f32b6b6c7aeadbc81504d7064c49fafa635ddc017"


@cache
def _seeded() -> tuple[set[str], dict[str, Toxicity]]:
    """Every seeded species, and the toxicity the seeders build for it."""
    sources = [
        ("plant_info.yaml", seed_plant_info),
        *((name, seed_plant_info_extended) for name in seed_plant_info_extended.YAML_FILES),
        ("adventskalender.yaml", seed_adventskalender),
    ]
    names = {normalize_scientific_name(entry["scientific_name"]) for entry in load_yaml("species.yaml")["species"]}
    stated: dict[str, Toxicity] = {}
    for filename, seeder in sources:
        data = load_yaml(filename)
        for species in seeder._build_species(data):
            names.add(species.scientific_name_normalized)
            if species.toxicity is not None:
                stated.setdefault(species.scientific_name_normalized, species.toxicity)
        for name, fields in seeder._build_enrichment(data).items():
            if fields.get("toxicity") is not None:
                stated.setdefault(normalize_scientific_name(name), fields["toxicity"])
    return names, stated


def _cell(sheet: str, field: str) -> str:
    """The value of the row that carries *field*, as the sheet writes it."""
    row = re.search(rf"^\|[^|\n]*\|([^|\n]*)\|\s*`{re.escape(field)}`", sheet, re.MULTILINE)
    return row.group(1).strip().strip("`").lower() if row else ""


def _called_toxic(sheet: str) -> set[str]:
    groups = {group for group in _GROUPS if _cell(sheet, f"species.toxicity.is_toxic_{group}").startswith("true")}
    if groups:
        return groups
    severity = re.match(r"[a-z_]*", _cell(sheet, "species.toxicity.severity"))
    return {"severity"} if severity and severity.group() not in ("", "none", "unknown") else set()


def _seed_name(sheet_name: str, names: set[str]) -> str | None:
    """The seeded species a sheet describes: its name, or the longest seeded name it starts with (author, synonym)."""
    name = normalize_scientific_name(sheet_name)
    if name in _SEEDED_AS:
        return _SEEDED_AS[name]
    starts = [known for known in names if name == known or name.startswith((f"{known} ", f"{known},"))]
    return max(starts, key=len, default=None)


@cache
def _sheets() -> dict[str, set[str]]:
    """Seeded species -> what its sheets call toxic; an unlisted sheet without a seeded species is an error."""
    names, _ = _seeded()
    called: dict[str, set[str]] = {}
    lost: list[str] = []
    for path in sorted(_SHEETS.glob("*.md")):
        sheet = path.read_text(encoding="utf-8")
        name = _seed_name(_cell(sheet, "species.scientific_name"), names)
        if name is None:
            if path.name not in NOT_SEEDED_YET:
                lost.append(path.name)
        else:
            called.setdefault(name, set()).update(_called_toxic(sheet))
    assert not lost, f"sheets that name no seeded species (see _SEEDED_AS and NOT_SEEDED_YET): {lost}"
    return called


def _stated(toxicity: Toxicity | None, item: str) -> object:
    if toxicity is None:
        return None
    return getattr(toxicity, item if item == "severity" else f"is_toxic_{item}")


def _gaps() -> dict[str, frozenset[str]]:
    _, stated = _seeded()
    open_items = {
        name: frozenset(item for item in items if _stated(stated.get(name), item) is None)
        for name, items in _sheets().items()
    }
    return {name: items for name, items in open_items.items() if items}


def test_the_sheets_and_the_seeds_are_read() -> None:
    """A broken reader would find no gap at all."""
    names, stated = _seeded()
    called = _sheets()
    assert len(names) > 200 and len(called) > 190
    assert called["helleborus niger"] == {"cats", "dogs", "children"}
    assert called["adiantum raddianum"] == set()
    assert stated["aloe vera"].is_toxic_cats is True and stated["allium cepa"].is_toxic_dogs is True


def test_a_sheet_listed_as_not_seeded_exists_and_has_no_seed() -> None:
    names, _ = _seeded()
    seeded = {
        file_name: name
        for file_name in sorted(NOT_SEEDED_YET)
        if (name := _seed_name(_cell((_SHEETS / file_name).read_text("utf-8"), "species.scientific_name"), names))
    }
    assert not seeded, f"These species are seeded by now; take their sheets off NOT_SEEDED_YET: {seeded}"


def test_what_a_sheet_calls_toxic_is_seeded_or_listed() -> None:
    listed = AWAITING_SOURCES
    missing = {name: sorted(items - listed.get(name, frozenset())) for name, items in _gaps().items()}
    missing = {name: items for name, items in missing.items() if items}
    assert not missing, (
        "The fact sheet calls these toxic and the seeds hold no value, so the app shows 'unknown'. Seed the value "
        f"with three independent sources (REQ-001):\n{missing}"
    )


def test_the_list_names_no_closed_gap() -> None:
    gaps = _gaps()
    closed = {name: sorted(items - gaps.get(name, frozenset())) for name, items in AWAITING_SOURCES.items()}
    closed = {name: items for name, items in closed.items() if items}
    assert not closed, f"These are seeded by now (or the sheet changed); move them to CLOSED_SINCE:\n{closed}"


def _pairs(listed: dict[str, frozenset[str]]) -> set[str]:
    return {f"{name}/{item}" for name, items in listed.items() for item in items}


def _digest(pairs: set[str]) -> str:
    return hashlib.sha256("\n".join(sorted(pairs)).encode()).hexdigest()


def test_the_list_only_gets_shorter() -> None:
    waiting, closed = _pairs(AWAITING_SOURCES), _pairs(CLOSED_SINCE)
    assert not waiting & closed
    assert _digest(waiting | closed) == GAPS_OF_2026_12_31, (
        "The gaps are fixed by name and group: move a sourced one to CLOSED_SINCE. A new one is not listed - seed "
        "the sourced value instead."
    )


def test_a_closed_gap_stays_closed() -> None:
    reopened = _pairs(CLOSED_SINCE) & _pairs(_gaps())
    assert not reopened, f"These had a sourced value and lost it: {sorted(reopened)}"


def test_a_swap_changes_the_digest() -> None:
    """A total would accept it: one gap closed, another one listed instead."""
    waiting = _pairs(AWAITING_SOURCES)
    swapped = (waiting - {min(waiting)}) | {"cornus mas/cats"}
    assert len(swapped) == len(waiting) and _digest(swapped) != _digest(waiting)


def test_the_seeds_never_clear_what_a_sheet_calls_toxic() -> None:
    _, stated = _seeded()
    cleared = {
        name: sorted(item for item in items if _stated(stated.get(name), item) in (False, "none"))
        for name, items in _sheets().items()
    }
    cleared = {name: items for name, items in cleared.items() if items}
    assert not cleared, f"The seeds say 'not toxic' where the fact sheet says toxic:\n{cleared}"
