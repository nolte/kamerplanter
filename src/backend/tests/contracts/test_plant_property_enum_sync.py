"""CI gates for the manual 3-way plant-property enum sync (Plan WP-9-rest).

The plant-property enums (``SeedType``, ``GrowthHabit``, ``FloweringStrategy``,
``RootType``, ``CycleType``, …) are duplicated across three artefacts with **no
code-gen** between them:

1. the canonical Python ``StrEnum`` in ``app.common.enums``,
2. the JSON-Schema enum def in
   ``src/backend/app/migrations/seed_data/schemas/_defs.schema.yaml`` (validates
   the seed data), and
3. the TypeScript union in ``src/frontend/src/api/types.ts`` (the frontend
   contract).

A drift between any two of these silently breaks either the seed load (backend)
or the frontend rendering. These tests make that drift a hard failure before
merge. A fourth artefact — the ``enums.*`` i18n keys (de + en) — is covered by
the i18n-completeness gate below so a new enum value can never render as a raw
token in the UI.

Both gates are generalizable over ``_ENUM_SYNC`` / ``_I18N_ENUMS``; adding a new
plant-property enum to those registries wires it into the gate automatically.
"""

from __future__ import annotations

import json
import re
from enum import StrEnum
from pathlib import Path

import pytest
import yaml

from app.common.enums import (
    CareStyleType,
    ClimactericClass,
    CycleType,
    DtmReference,
    FailureCauseClass,
    FloweringStrategy,
    GrowthHabit,
    HarvestedPart,
    HarvestPattern,
    KcPlantType,
    Orientation,
    PathogenConfirmationSource,
    PhotoperiodSource,
    PhotoperiodType,
    RootType,
    SeedType,
    SkillLevel,
    SoilHazard,
    TerminationCause,
    TimeOfDay,
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
_DEFS_SCHEMA = _REPO_ROOT / "src" / "backend" / "app" / "migrations" / "seed_data" / "schemas" / "_defs.schema.yaml"
_TYPES_TS = _REPO_ROOT / "src" / "frontend" / "src" / "api" / "types.ts"
_CARE_PROFILE_FORM = _REPO_ROOT / "src" / "frontend" / "src" / "pages" / "pflege" / "components" / "CareProfileForm.tsx"
_TASK_TEMPLATE_DIALOG = _REPO_ROOT / "src" / "frontend" / "src" / "pages" / "aufgaben" / "TaskTemplateDialog.tsx"
_PHASE_SEQUENCES = _DEFS_SCHEMA.parents[1] / "phase_sequences.yaml"
_LOCALES = _REPO_ROOT / "src" / "frontend" / "src" / "i18n" / "locales"

# (python enum, _defs.schema.yaml def key, types.ts type name) — every entry is
# validated to be identical across all three artefacts.
_ENUM_SYNC: list[tuple[type[StrEnum], str, str]] = [
    (SeedType, "seed_type", "SeedType"),
    (GrowthHabit, "growth_habit", "GrowthHabit"),
    (FloweringStrategy, "flowering_strategy", "FloweringStrategy"),
    (RootType, "root_type", "RootType"),
    (CycleType, "cycle_type", "CycleType"),
    # F-36: the plant type of the crop-coefficient table, set per species from its Steckbrief.
    (KcPlantType, "kc_plant_type", "KcPlantType"),
]

# (python enum, types.ts type name) — enums that exist in Python and TypeScript but
# have no seed-data schema def, so the 3-way gate above has nothing to compare them
# against. ``CareStyleType`` is here because it drifted exactly this way: the
# backend grew ten outdoor presets in REQ-022 v2.5 and the union kept the original
# nine houseplant styles, so a profile the backend generated as
# ``outdoor_annual_veg`` was not assignable in the frontend and the care-profile
# form's Select rendered empty for it (#1505).
_TS_ONLY_ENUM_SYNC: list[tuple[type[StrEnum], str]] = [
    (CareStyleType, "CareStyleType"),
    # REQ-053 WP 8.24 (#2667): widened additively from four to eight compass values.
    (Orientation, "Orientation"),
    # #2857: the origin of a requirement profile's light hours, shown next to them in the profile view.
    (PhotoperiodSource, "PhotoperiodSource"),
    # #2857 part B: ``unspecified`` was added. Not in the 3-way gate: the seed schema's ``photoperiod_type`` lists only
    # the stated types on purpose - a seed file states a type or leaves the key out, it never writes ``unspecified``.
    (PhotoperiodType, "PhotoperiodType"),
    # #2888 F-19: the termination dialog and the survival statistics render these; ``bolting`` is new.
    (TerminationCause, "TerminationCause"),
    (FailureCauseClass, "FailureCauseClass"),
    (SoilHazard, "SoilHazard"),
    (PathogenConfirmationSource, "PathogenConfirmationSource"),
]

# (python enum, enums.* i18n key) — every value must resolve in de AND en.
_I18N_ENUMS: list[tuple[type[StrEnum], str]] = [
    (CareStyleType, "careStyle"),
    (SeedType, "seedType"),
    (GrowthHabit, "growthHabit"),
    (FloweringStrategy, "floweringStrategy"),
    (RootType, "rootType"),
    (CycleType, "cycleType"),
    (HarvestPattern, "harvestPattern"),
    (HarvestedPart, "harvestedPart"),
    (KcPlantType, "kcPlantType"),
    (ClimactericClass, "climacteric"),
    (DtmReference, "dtmReference"),
    (Orientation, "orientation"),
    (PhotoperiodSource, "photoperiodSource"),
    (PhotoperiodType, "photoperiodType"),
    # #3025: the task-template dialog labels both; it offered ``night``/``expert``, which the backend refuses.
    (TimeOfDay, "timeOfDay"),
    (SkillLevel, "skillLevel"),
    # #2888 F-19 (acceptance-6): every cause, class, pathogen and confirmation source is labelled in DE and EN.
    (TerminationCause, "terminationCause"),
    (FailureCauseClass, "failureCauseClass"),
    (SoilHazard, "soilHazard"),
    (PathogenConfirmationSource, "pathogenConfirmationSource"),
]

# (python enum, ``const <name> = [...] as const`` in TaskTemplateDialog.tsx) — the dialog's
# Select offers exactly the backend values (#3025: it offered ``night`` instead of
# ``lights_off`` and ``expert`` instead of ``advanced``; a stored backend value rendered empty).
_TASK_TEMPLATE_OPTIONS: list[tuple[type[StrEnum], str]] = [
    (TimeOfDay, "timesOfDay"),
    (SkillLevel, "skillLevels"),
]


def _enum_values(enum: type[StrEnum]) -> set[str]:
    return {member.value for member in enum}


def _schema_enum_values(defs_key: str) -> set[str]:
    defs = yaml.safe_load(_DEFS_SCHEMA.read_text(encoding="utf-8"))["$defs"]
    assert defs_key in defs, f"_defs.schema.yaml has no '$defs.{defs_key}'"
    return set(defs[defs_key]["enum"])


#: ``//`` line comments and ``/* … */`` blocks, stripped before the members are read.
_TS_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)


def _ts_union_values(type_name: str) -> set[str]:
    """Parse ``export type <type_name> = 'a' | 'b' | …;`` from types.ts.

    The declaration may span multiple lines and is terminated by ``;``.

    Comments are removed first, because the member regex pairs single quotes and an
    apostrophe in a comment shifts every pair after it — the union then reads as a
    handful of garbage strings and the drift report becomes unreadable. That was
    measured on this very gate while #1505 was being written; the first fix was a
    note asking future comments to avoid apostrophes, which is a rule nobody can
    enforce (review finding SCR-009).
    """
    text = _TYPES_TS.read_text(encoding="utf-8")
    match = re.search(rf"export type {re.escape(type_name)}\s*=\s*(.*?);", text, re.DOTALL)
    assert match is not None, f"types.ts has no 'export type {type_name}'"
    return set(re.findall(r"'([^']+)'", _TS_COMMENT.sub("", match.group(1))))


def _locale_enum_block(locale: str, i18n_key: str) -> dict[str, str]:
    data = json.loads((_LOCALES / locale / "enums.json").read_text(encoding="utf-8"))
    return data.get("enums", {}).get(i18n_key, {})


class TestPlantPropertyEnumSync:
    @pytest.mark.parametrize("enum,defs_key,ts_type", _ENUM_SYNC, ids=lambda v: getattr(v, "__name__", v))
    def test_enum_matches_schema_and_types(self, enum: type[StrEnum], defs_key: str, ts_type: str) -> None:
        py = _enum_values(enum)
        schema = _schema_enum_values(defs_key)
        ts = _ts_union_values(ts_type)
        assert py == schema, (
            f"{enum.__name__} drift enums.py vs _defs.schema.yaml['{defs_key}']: "
            f"only-in-python={sorted(py - schema)} only-in-schema={sorted(schema - py)}"
        )
        assert py == ts, (
            f"{enum.__name__} drift enums.py vs types.ts['{ts_type}']: "
            f"only-in-python={sorted(py - ts)} only-in-types={sorted(ts - py)}"
        )

    def test_new_seed_type_is_covered(self) -> None:
        # Regression guard: the enum this lane introduced must stay in the registry.
        assert any(enum is SeedType for enum, _, _ in _ENUM_SYNC)

    def test_gate_detects_injected_schema_drift(self) -> None:
        # Proof the gate bites: run the exact equality check the gate uses against a
        # deliberately drifted schema view (a value dropped) and confirm it fails.
        py = _enum_values(SeedType)
        drifted_schema = py - {"clone"}
        with pytest.raises(AssertionError):
            assert py == drifted_schema, "injected schema drift must fail the gate"

    def test_gate_detects_injected_types_drift(self) -> None:
        # Proof the gate bites on the TypeScript side too (an extra frontend value).
        py = _enum_values(SeedType)
        drifted_ts = py | {"ghost_value"}
        with pytest.raises(AssertionError):
            assert py == drifted_ts, "injected types.ts drift must fail the gate"


class TestTypeScriptOnlyEnumSync:
    """Enums with no seed-data schema def — Python against types.ts alone."""

    @pytest.mark.parametrize("enum,ts_type", _TS_ONLY_ENUM_SYNC, ids=lambda v: getattr(v, "__name__", v))
    def test_enum_matches_types_ts(self, enum: type[StrEnum], ts_type: str) -> None:
        py = _enum_values(enum)
        ts = _ts_union_values(ts_type)
        assert py == ts, (
            f"{enum.__name__} drift enums.py vs types.ts['{ts_type}']: "
            f"only-in-python={sorted(py - ts)} only-in-types={sorted(ts - py)}"
        )

    def test_the_care_style_select_offers_every_style(self) -> None:
        """The rendering surface, not just the type.

        A style can be in the union and still be unreachable: ``CareProfileForm``
        builds its MUI ``Select`` from a hand-written ``CARE_STYLES`` array, and a
        stored value that matches no ``MenuItem`` renders as an empty field —
        saving the form then replaces the style the backend chose.
        """
        text = _CARE_PROFILE_FORM.read_text(encoding="utf-8")
        match = re.search(r"const CARE_STYLES: CareStyleType\[\]\s*=\s*\[(.*?)\];", text, re.DOTALL)
        assert match is not None, "CareProfileForm.tsx has no 'const CARE_STYLES: CareStyleType[]' array"
        offered = set(re.findall(r"'([^']+)'", _TS_COMMENT.sub("", match.group(1))))
        py = _enum_values(CareStyleType)
        assert py == offered, (
            "CareProfileForm CARE_STYLES drift: "
            f"not-offered={sorted(py - offered)} offered-but-unknown={sorted(offered - py)}"
        )


def _const_array_values(path: Path, name: str) -> set[str]:
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"const {re.escape(name)}\s*=\s*\[(.*?)\]\s*as const;", text, re.DOTALL)
    assert match is not None, f"{path.name} has no 'const {name} = [...] as const'"
    return set(re.findall(r"'([^']+)'", _TS_COMMENT.sub("", match.group(1))))


class TestTaskTemplateDialogOptions:
    @pytest.mark.parametrize("enum,const_name", _TASK_TEMPLATE_OPTIONS, ids=lambda v: getattr(v, "__name__", v))
    def test_dialog_offers_exactly_the_backend_values(self, enum: type[StrEnum], const_name: str) -> None:
        py = _enum_values(enum)
        offered = _const_array_values(_TASK_TEMPLATE_DIALOG, const_name)
        assert py == offered, (
            f"TaskTemplateDialog {const_name} drift: "
            f"not-offered={sorted(py - offered)} offered-but-unknown={sorted(offered - py)}"
        )

    def test_gate_detects_an_unknown_option(self) -> None:
        offered = _enum_values(TimeOfDay) - {"lights_off"} | {"night"}
        with pytest.raises(AssertionError):
            assert _enum_values(TimeOfDay) == offered, "an option the backend refuses must fail the gate"


class TestPlantPropertyEnumI18n:
    @pytest.mark.parametrize("enum,i18n_key", _I18N_ENUMS, ids=lambda v: getattr(v, "__name__", v))
    def test_every_value_has_de_and_en_label(self, enum: type[StrEnum], i18n_key: str) -> None:
        de = _locale_enum_block("de", i18n_key)
        en = _locale_enum_block("en", i18n_key)
        for member in enum:
            assert member.value in de, f"enums.{i18n_key}.{member.value} missing in de/enums.json"
            assert member.value in en, f"enums.{i18n_key}.{member.value} missing in en/enums.json"

    def test_gate_detects_injected_i18n_gap(self) -> None:
        # Proof the gate bites: dropping a key from a copy of the de block makes the
        # membership assertion (the exact check the gate runs) fail, while the live
        # block stays complete.
        de = dict(_locale_enum_block("de", "seedType"))
        de.pop("clone", None)
        with pytest.raises(AssertionError):
            assert "clone" in de, "injected i18n gap must fail the gate"
        assert "clone" in _locale_enum_block("de", "seedType"), "live de block must still be complete"


@pytest.mark.parametrize("locale", ["de", "en"])
def test_every_seeded_phase_has_a_label(locale: str) -> None:
    """#3403: a phase name is seed data, no enum; the UI prints it raw when ``enums.phaseName`` lacks it."""
    seeded = {row["name"] for row in yaml.safe_load(_PHASE_SEQUENCES.read_text(encoding="utf-8"))["phase_definitions"]}
    assert seeded, "the seed file declares no phase definitions"
    missing = sorted(seeded - _locale_enum_block(locale, "phaseName").keys())
    assert not missing, f"enums.phaseName in {locale}/enums.json lacks {missing}"
