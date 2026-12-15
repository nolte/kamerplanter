"""REQ-037 §2.1 declares the crop-coefficient tables the code implements (#3160).

The spec section "Kc-Default-Tabelle (`KC_DEFAULTS`)" is the contract:

* the plant-type table is row for row ``KC_DEFAULTS`` — same plant types (exactly the ``KcPlantType``
  values), the same ``initial`` / ``mid`` / ``late`` values, and the same source: ``unbelegter Default``
  in the spec is ``fao56_row is None`` in the code, otherwise the text inside „…“ after
  ``FAO-56 Tab. 12:`` is ``fao56_row``;
* its header names the ``KcStage`` values in order, then ``Quelle``;
* the category table is ``KC_CATEGORY_FALLBACK``, every row an unsourced default;
* ``KC_CATEGORY_FALLBACK`` covers every ``PlantCategory``, so no category falls through to the global default;
* the table "Zuordnung Kernrolle -> Saisonstufe" is ``_CORE_TO_KC_STAGE`` (F-36 acceptance-5): the same core
  phases, the same stage per plant type, ``keine`` for a rest phase, and no plant type outside ``KcPlantType``.

The self-tests at the bottom run the same parsers over texts that disagree with the code, so a parser
that stops matching cannot turn this module vacuously green.
"""

# ruff: noqa: E501 - the spec sample holds markdown table rows, which cannot wrap.

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.common.enums import KcPlantType, KcStage, PlantCategory
from app.domain.calculators.crop_coefficient import KC_CATEGORY_FALLBACK, KC_DEFAULTS
from app.domain.engines.phase_role_map import CORE_PHASES, kc_stage
from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
assert _REPO_ROOT is not None
_REQ_037 = next((_REPO_ROOT / "spec" / "req").glob("REQ-037_*.md"))

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_SECTION = re.compile(r"\*\*Kc-Default-Tabelle \(.*?(?=^### 2\.2)", re.S | re.M)
_FIRST_BACKTICKED = re.compile(r"`([a-z_]+)`")
_FAO56_SOURCE = re.compile(r"^FAO-56 Tab\. 12: „(.+)“$")
_SEPARATOR_CELL = re.compile(r"^:?-+:?$")

_UNSOURCED = "unbelegter Default"
_SOURCE_HEADER = "Quelle"
_MIN_PLANT_TYPE_ROWS = 13
_NO_STAGE = "keine"
_STAGE_GROUP = re.compile(r"^`([a-z]+)`: (.+)$")
_MIN_CATEGORY_ROWS = 9

#: (initial, mid, late, fao56_row) — the shape both sides are compared in.
type ProfileRow = tuple[float, float, float, str | None]


class UnreadableSourceError(ValueError):
    """A "Quelle" cell is neither an unsourced default nor an FAO-56 Table 12 row."""


class AmbiguousSpecError(ValueError):
    """The section declares a table or a key twice, so "the" spec value is not defined."""


def kc_section(text: str) -> str:
    match = _SECTION.search(_HTML_COMMENT.sub("", text))
    assert match is not None, "REQ-037 has no '**Kc-Default-Tabelle (' block followed by '### 2.2'"
    return match.group(0)


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def markdown_tables(section: str) -> dict[str, tuple[list[str], list[list[str]]]]:
    """Every table of the section, keyed by its first header cell without backticks: (header, body rows)."""
    tables: dict[str, tuple[list[str], list[list[str]]]] = {}
    block: list[list[str]] = []
    for line in [*section.splitlines(), ""]:
        if line.strip().startswith("|"):
            block.append(_cells(line))
            continue
        if block:
            header, *rest = block
            body = [row for row in rest if not all(_SEPARATOR_CELL.match(cell) for cell in row)]
            name = header[0].strip("`")
            if name in tables:
                raise AmbiguousSpecError(f"two tables headed {name!r}")
            tables[name] = (header, body)
            block = []
    return tables


def parse_source(cell: str) -> str | None:
    """``None`` for an unsourced default, else the FAO-56 Table 12 row named inside „…“."""
    if cell == _UNSOURCED:
        return None
    match = _FAO56_SOURCE.match(cell)
    if match is None:
        raise UnreadableSourceError(cell)
    return match.group(1)


def plant_type_header(section: str) -> list[str]:
    header, _ = markdown_tables(section)["plant_type"]
    return [cell.strip("`") for cell in header[1:]]


def plant_type_rows(section: str) -> dict[str, ProfileRow]:
    """Plant type -> (initial, mid, late, fao56_row) as the spec table states it."""
    _, body = markdown_tables(section)["plant_type"]
    rows: dict[str, ProfileRow] = {}
    for key_cell, initial, mid, late, source in body:
        key = _FIRST_BACKTICKED.match(key_cell)
        assert key is not None, f"plant-type row without a backticked key: {key_cell!r}"
        if key.group(1) in rows:
            raise AmbiguousSpecError(f"two rows for plant type {key.group(1)!r}")
        rows[key.group(1)] = (float(initial), float(mid), float(late), parse_source(source))
    return rows


def category_rows(section: str) -> dict[str, tuple[float, str]]:
    """Plant category -> (Kc, raw "Quelle" cell) as the spec table states it."""
    _, body = markdown_tables(section)["plant_category"]
    rows: dict[str, tuple[float, str]] = {}
    for key_cell, kc, source in body:
        key = _FIRST_BACKTICKED.match(key_cell)
        assert key is not None, f"category row without a backticked key: {key_cell!r}"
        if key.group(1) in rows:
            raise AmbiguousSpecError(f"two rows for plant category {key.group(1)!r}")
        rows[key.group(1)] = (float(kc), source)
    return rows


#: Core phase -> stage per plant type (``None``: no stage) - the shape both sides are compared in.
type StageRow = dict[str, str | None]


def stage_rows(section: str) -> dict[str, StageRow]:
    """Core phase -> {plant type: stage} as the spec table states it.

    The stage cell is one backticked stage (every plant type), ``keine`` (a rest phase), or groups
    ```late`: `a`, `b`; `mid`: `c```. A plant type named twice in a cell, or one outside ``KcPlantType``,
    is rejected; a cell that names only some plant types yields a row with fewer keys, which the comparison sees.
    """
    _, body = markdown_tables(section)["core_phase"]
    all_types = [plant_type.value for plant_type in KcPlantType]
    rows: dict[str, StageRow] = {}
    for key_cell, stage_cell, *_origin in body:
        key = _FIRST_BACKTICKED.fullmatch(key_cell)
        assert key is not None, f"stage row without a backticked core phase: {key_cell!r}"
        if key.group(1) in rows:
            raise AmbiguousSpecError(f"two rows for core phase {key.group(1)!r}")
        row: StageRow = {}
        if stage_cell == _NO_STAGE:
            row = dict.fromkeys(all_types)
        elif (single := _FIRST_BACKTICKED.fullmatch(stage_cell)) is not None:
            row = dict.fromkeys(all_types, KcStage(single.group(1)).value)
        else:
            for group in stage_cell.split(";"):
                match = _STAGE_GROUP.match(group.strip())
                assert match is not None, f"unreadable stage cell: {stage_cell!r}"
                stage = KcStage(match.group(1)).value
                for name in _FIRST_BACKTICKED.findall(match.group(2)):
                    if name in row:
                        raise AmbiguousSpecError(f"plant type {name!r} twice in the row of {key.group(1)!r}")
                    row[KcPlantType(name).value] = stage
        rows[key.group(1)] = row
    return rows


def code_stage_rows() -> dict[str, StageRow]:
    rows: dict[str, StageRow] = {}
    for role in CORE_PHASES:
        row: StageRow = {}
        for plant_type in KcPlantType:
            stage, assumed = kc_stage(role, plant_type)
            assert not assumed, f"core phase {role!r} has no entry in the stage table"
            row[plant_type.value] = stage.value if stage is not None else None
        rows[role] = row
    return rows


def code_plant_type_rows() -> dict[str, ProfileRow]:
    return {
        plant_type.value: (profile.initial, profile.mid, profile.late, profile.fao56_row)
        for plant_type, profile in KC_DEFAULTS.items()
    }


@pytest.fixture(scope="module")
def section() -> str:
    return kc_section(_REQ_037.read_text(encoding="utf-8"))


class TestKcTablesMatchTheSpec:
    def test_the_header_names_the_stages_then_the_source(self, section) -> None:
        assert plant_type_header(section) == [*(stage.value for stage in KcStage), _SOURCE_HEADER]

    def test_both_tables_were_parsed(self, section) -> None:
        assert len(plant_type_rows(section)) >= _MIN_PLANT_TYPE_ROWS
        assert len(category_rows(section)) >= _MIN_CATEGORY_ROWS

    def test_the_plant_types_are_exactly_the_enum(self, section) -> None:
        spec = set(plant_type_rows(section))
        enum = {member.value for member in KcPlantType}
        assert spec == enum, f"spec-only {sorted(spec - enum)}, enum-only {sorted(enum - spec)}"
        assert set(KC_DEFAULTS) == set(KcPlantType)

    def test_the_plant_type_table_is_kc_defaults(self, section) -> None:
        spec = plant_type_rows(section)
        code = code_plant_type_rows()
        divergent = [f"{key}: spec {spec.get(key)} <-> code {code[key]}" for key in code if spec.get(key) != code[key]]
        assert not divergent, "REQ-037 §2.1 plant-type table and KC_DEFAULTS disagree:\n  " + "\n  ".join(divergent)

    def test_the_stage_table_is_the_code_table(self, section) -> None:
        spec = stage_rows(section)
        code = code_stage_rows()
        assert set(spec) == set(CORE_PHASES), f"REQ-037 stage table rows {sorted(spec)} <-> CORE_PHASES"
        divergent = [f"{role}: spec {spec[role]} <-> code {code[role]}" for role in code if spec[role] != code[role]]
        assert not divergent, "REQ-037 §2.1 stage table and _CORE_TO_KC_STAGE disagree:\n  " + "\n  ".join(divergent)

    def test_juvenile_is_named_beside_the_stage_table_not_as_a_row(self, section) -> None:
        assert "juvenile" not in stage_rows(section)
        assert "`juvenile`" in section

    def test_the_category_table_is_the_fallback(self, section) -> None:
        spec = {key: kc for key, (kc, _) in category_rows(section).items()}
        code = {category.value: kc for category, kc in KC_CATEGORY_FALLBACK.items()}
        assert spec == code, f"REQ-037 §2.1 category table {spec} <-> KC_CATEGORY_FALLBACK {code}"

    def test_every_category_row_is_an_unsourced_default(self, section) -> None:
        sourced = {key: source for key, (_, source) in category_rows(section).items() if source != _UNSOURCED}
        assert not sourced, f"category rows that claim a source: {sourced}"

    def test_the_category_fallback_covers_every_category(self) -> None:
        unmapped = set(PlantCategory) - set(KC_CATEGORY_FALLBACK)
        assert not unmapped, f"categories without a fallback Kc: {sorted(unmapped)}"


_SPEC_SAMPLE = """
**Kc-Default-Tabelle (`KC_DEFAULTS`)** — x

| `plant_type` | `initial` | `mid` | `late` | Quelle |
|--------------|-----------|-------|--------|--------|
| `vegetable_leafy` (Salat, Kohl) | 0.70 | 1.05 | 0.95 | FAO-56 Tab. 12: „a. Small Vegetables“ |
| `vegetable_fruit` (Tomate) | 0.60 | 1.15 | 0.80 | FAO-56 Tab. 12: „b. Vegetables - Solanum Family (Solanaceae)“ |
| `vegetable_root` (Rübe) | 0.50 | 1.10 | 0.95 | FAO-56 Tab. 12: „d. Roots and Tubers“ |
| `herb` (Kräuter) | 0.50 | 0.95 | 0.90 | unbelegter Default |
| `cannabis` | 0.40 | 1.10 | 0.90 | unbelegter Default |
| `berry` | 0.30 | 1.05 | 0.50 | FAO-56 Tab. 12: „m. Grapes and Berries: Berries (bushes)“ |
| `shrub` | 0.50 | 1.05 | 0.85 | unbelegter Default |
|`tree`|0.50|1.20|0.95|FAO-56 Tab. 12: „n. Fruit Trees: Apples, Cherries, Pears - active ground cover, killing frost“|
| `lawn` (Rasen) | 0.90 | 0.95 | 0.95 | FAO-56 Tab. 12: „j. Forages: Turf grass - cool season“ |
| `green_manure` | 0.90 | 1.00 | 0.95 | unbelegter Default |
| `cucurbits` (Gurke) | 0.50 | 1.00 | 0.80 | FAO-56 Tab. 12: „c. Vegetables - Cucumber Family (Cucurbitaceae)“ |
| `legumes` (Bohne) | 0.50 | 1.05 | 0.90 | FAO-56 Tab. 12: „e. Legumes (Leguminosae): Beans, green“ |
| `strawberry` | 0.40 | 0.85 | 0.75 | FAO-56 Tab. 12: „f. Perennial Vegetables (with winter dormancy and initially bare or mulched soil): Strawberries“ |

- note

| `core_phase` | Saisonstufe | Herkunft |
|--------------|-------------|----------|
| `germination` | `initial` | x |
| `seedling` | `initial` | x |
| `rooting` | `initial` | x |
| `hardening_off` | `initial` | x |
| `acclimatization` | `initial` | x |
| `repotting_recovery` | `initial` | x |
| `bud_break` | `initial` | x |
| `vegetative` | `mid` | x |
| `active_growth` | `mid` | x |
| `maintenance` | `mid` | x |
| `bolting` | `mid` | x |
| `flowering` | `mid` | x |
| `fruit_development` | `mid` | x |
| `senescence` | `late` | x |
| `flushing` | `late` | x |
| `ripening` | `late`: `vegetable_leafy`, `vegetable_fruit`, `vegetable_root`, `herb`, `cannabis`, `green_manure`, `cucurbits`, `legumes`; `mid`: `tree`, `berry`, `shrub`, `lawn`, `strawberry` | x |
| `dormancy` | keine | x |

- `juvenile` note

| `plant_category` | Kc | Quelle |
|------------------|----|--------|
| `outdoor_vegetable` | 1.05 | unbelegter Default |
| `outdoor_ornamental` | 0.90 | unbelegter Default |
| `balcony_plant` | 0.90 | unbelegter Default |
| `herb` | 0.90 | unbelegter Default |
| `bulb_tuber` | 0.85 | unbelegter Default |
| `tropical_foliage` | 0.80 | unbelegter Default |
| `indoor_houseplant` | 0.75 | unbelegter Default |
| `orchid` | 0.70 | unbelegter Default |
| `succulent_cactus` | 0.40 | unbelegter Default |

### 2.2 next
"""


class TestTheParsersDiscriminate:
    """Falsification: the same parsers over texts that disagree with the code."""

    def test_the_sample_agrees_with_the_code(self) -> None:
        section = kc_section(_SPEC_SAMPLE)
        assert plant_type_rows(section) == code_plant_type_rows()
        assert {key: kc for key, (kc, _) in category_rows(section).items()} == {
            category.value: kc for category, kc in KC_CATEGORY_FALLBACK.items()
        }
        assert plant_type_header(section) == ["initial", "mid", "late", "Quelle"]

    def test_a_changed_stage_value_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("| `cannabis` | 0.40 | 1.10 | 0.90 |", "| `cannabis` | 0.40 | 1.15 | 0.90 |")
        assert drifted != _SPEC_SAMPLE
        assert plant_type_rows(kc_section(drifted))["cannabis"] != code_plant_type_rows()["cannabis"]

    def test_a_changed_tree_sub_row_is_seen(self) -> None:
        # The sub-row without ground cover (0.45 / 0.95 / 0.70) the table held up to REQ-037 v1.3.
        drifted = _SPEC_SAMPLE.replace("|`tree`|0.50|1.20|0.95|", "|`tree`|0.45|0.95|0.70|").replace(
            "Pears - active ground cover, killing frost", "Pears - no ground cover, killing frost"
        )
        assert drifted != _SPEC_SAMPLE
        assert plant_type_rows(kc_section(drifted))["tree"] != code_plant_type_rows()["tree"]

    def test_a_changed_fao56_row_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("„d. Roots and Tubers“", "„d. Roots and Tubers (beets)“")
        assert drifted != _SPEC_SAMPLE
        assert plant_type_rows(kc_section(drifted))["vegetable_root"] != code_plant_type_rows()["vegetable_root"]

    def test_a_sourced_row_turned_unsourced_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("FAO-56 Tab. 12: „a. Small Vegetables“", "unbelegter Default")
        assert plant_type_rows(kc_section(drifted))["vegetable_leafy"][3] is None

    def test_an_unreadable_source_fails_loudly(self) -> None:
        drifted = _SPEC_SAMPLE.replace("FAO-56 Tab. 12: „a. Small Vegetables“", "FAO-56: Small Vegetables")
        with pytest.raises(UnreadableSourceError):
            plant_type_rows(kc_section(drifted))

    def test_the_sample_stage_table_agrees_with_the_code(self) -> None:
        assert stage_rows(kc_section(_SPEC_SAMPLE)) == code_stage_rows()

    def test_a_changed_stage_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("| `bolting` | `mid` | x |", "| `bolting` | `late` | x |")
        assert drifted != _SPEC_SAMPLE
        assert stage_rows(kc_section(drifted)) != code_stage_rows()

    def test_a_plant_type_moved_between_the_ripening_groups_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace(
            "`cucurbits`, `legumes`; `mid`: `tree`,", "`cucurbits`; `mid`: `legumes`, `tree`,"
        )
        assert drifted != _SPEC_SAMPLE
        assert stage_rows(kc_section(drifted))["ripening"] != code_stage_rows()["ripening"]

    def test_a_plant_type_missing_from_ripening_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace(", `strawberry` | x |", " | x |")
        assert drifted != _SPEC_SAMPLE
        assert stage_rows(kc_section(drifted))["ripening"] != code_stage_rows()["ripening"]

    def test_a_rest_phase_given_a_stage_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("| `dormancy` | keine | x |", "| `dormancy` | `initial` | x |")
        assert drifted != _SPEC_SAMPLE
        assert stage_rows(kc_section(drifted)) != code_stage_rows()

    def test_a_missing_core_phase_row_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("| `flushing` | `late` | x |\n", "")
        assert drifted != _SPEC_SAMPLE
        assert "flushing" not in stage_rows(kc_section(drifted))

    def test_a_plant_type_outside_the_enum_is_rejected(self) -> None:
        drifted = _SPEC_SAMPLE.replace("`mid`: `tree`,", "`mid`: `palm`, `tree`,")
        assert drifted != _SPEC_SAMPLE
        with pytest.raises(ValueError, match="palm"):
            stage_rows(kc_section(drifted))

    def test_a_plant_type_named_twice_is_rejected(self) -> None:
        drifted = _SPEC_SAMPLE.replace("`mid`: `tree`,", "`mid`: `herb`, `tree`,")
        assert drifted != _SPEC_SAMPLE
        with pytest.raises(AmbiguousSpecError):
            stage_rows(kc_section(drifted))

    def test_a_missing_plant_type_row_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("| `shrub` | 0.50 | 1.05 | 0.85 | unbelegter Default |\n", "")
        assert drifted != _SPEC_SAMPLE
        assert "shrub" not in plant_type_rows(kc_section(drifted))

    def test_a_commented_out_row_declares_nothing(self) -> None:
        commented = _SPEC_SAMPLE.replace(
            "| `lawn` (Rasen) | 0.90 | 0.95 | 0.95 | FAO-56 Tab. 12: „j. Forages: Turf grass - cool season“ |",
            "<!-- | `lawn` (Rasen) | 0.90 | 0.95 | 0.95 | FAO-56 Tab. 12: „j. Forages: Turf grass - cool season“ | -->",
        )
        assert commented != _SPEC_SAMPLE
        assert "lawn" not in plant_type_rows(kc_section(commented))

    def test_reordered_stage_columns_are_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("| `initial` | `mid` | `late` |", "| `mid` | `initial` | `late` |")
        assert plant_type_header(kc_section(drifted)) != [*(stage.value for stage in KcStage), _SOURCE_HEADER]

    def test_a_changed_category_value_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace("| `orchid` | 0.70 |", "| `orchid` | 0.75 |")
        assert category_rows(kc_section(drifted))["orchid"][0] != KC_CATEGORY_FALLBACK[PlantCategory.ORCHID]

    def test_a_category_row_claiming_a_source_is_seen(self) -> None:
        drifted = _SPEC_SAMPLE.replace(
            "| `orchid` | 0.70 | unbelegter Default |", "| `orchid` | 0.70 | FAO-56 Tab. 12: „x“ |"
        )
        assert category_rows(kc_section(drifted))["orchid"][1] != _UNSOURCED

    def test_a_second_row_for_a_plant_type_is_rejected(self) -> None:
        # Placed BEFORE the real row: a dict would let the later, code-conforming row win silently.
        real = "| `herb` (Kräuter) | 0.50 | 0.95 | 0.90 | unbelegter Default |"
        doubled = _SPEC_SAMPLE.replace(real, "| `herb` (Minze) | 0.60 | 1.15 | 1.10 | unbelegter Default |\n" + real)
        assert doubled != _SPEC_SAMPLE
        with pytest.raises(AmbiguousSpecError):
            plant_type_rows(kc_section(doubled))

    def test_a_second_row_for_a_category_is_rejected(self) -> None:
        real = "| `orchid` | 0.70 | unbelegter Default |"
        doubled = _SPEC_SAMPLE.replace(real, "| `orchid` | 0.90 | unbelegter Default |\n" + real)
        assert doubled != _SPEC_SAMPLE
        with pytest.raises(AmbiguousSpecError):
            category_rows(kc_section(doubled))

    def test_a_second_table_with_the_same_header_is_rejected(self) -> None:
        header = "| `plant_category` | Kc | Quelle |\n|------------------|----|--------|\n"
        assert header in _SPEC_SAMPLE
        doubled = _SPEC_SAMPLE.replace(header, header + "| `orchid` | 0.10 | unbelegter Default |\n\nx\n\n" + header)
        with pytest.raises(AmbiguousSpecError):
            markdown_tables(kc_section(doubled))

    def test_a_section_without_the_end_heading_is_rejected(self) -> None:
        with pytest.raises(AssertionError):
            kc_section(_SPEC_SAMPLE.replace("### 2.2 next", "### 9.9 next"))
