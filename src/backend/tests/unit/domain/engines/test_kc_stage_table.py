"""REQ-037 §2.1 (F-36 acceptance-5) — the core-role -> season-stage table of the crop coefficient.

The table sits beside ``_CORE_TO_EC_PHASE`` in ``phase_role_map``. Its key set is ``CORE_PHASES`` and the
lookup has no default: a core phase added without a stage fails here, not silently in a demand value.
The equality with the spec table lives in ``tests/unit/guards/test_req037_kc_tables_match_spec.py``.
"""

from __future__ import annotations

import inspect

import pytest

from app.common.enums import KcPlantType, KcStage
from app.domain.engines import phase_role_map
from app.domain.engines.phase_role_map import _CORE_TO_KC_STAGE, CORE_PHASES, kc_stage

_ANNUAL = ("vegetable_leafy", "vegetable_fruit", "vegetable_root", "herb", "cannabis", "green_manure", "cucurbits")
_PERENNIAL = ("tree", "berry", "shrub", "lawn", "strawberry")


def test_the_table_has_exactly_one_entry_per_core_phase() -> None:
    assert set(_CORE_TO_KC_STAGE) == set(CORE_PHASES)
    assert len(CORE_PHASES) == 17


def test_the_lookup_has_no_default() -> None:
    # A ``.get(role, <stage>)`` would turn a forgotten core phase into a silent stage.
    source = inspect.getsource(kc_stage)
    assert "_CORE_TO_KC_STAGE.get(" not in source
    assert "_CORE_TO_KC_STAGE[role]" in source


@pytest.mark.parametrize(
    ("role", "stage"),
    [
        ("germination", KcStage.INITIAL),
        ("seedling", KcStage.INITIAL),
        ("rooting", KcStage.INITIAL),
        ("hardening_off", KcStage.INITIAL),
        ("acclimatization", KcStage.INITIAL),
        ("repotting_recovery", KcStage.INITIAL),
        ("bud_break", KcStage.INITIAL),
        ("vegetative", KcStage.MID),
        ("active_growth", KcStage.MID),
        ("maintenance", KcStage.MID),
        ("bolting", KcStage.MID),
        ("flowering", KcStage.MID),
        ("fruit_development", KcStage.MID),
        ("senescence", KcStage.LATE),
        ("flushing", KcStage.LATE),
    ],
)
def test_a_core_phase_with_one_stage_has_it_for_every_plant_type(role: str, stage: KcStage) -> None:
    assert {kc_stage(role, plant_type) for plant_type in KcPlantType} == {(stage, False)}


@pytest.mark.parametrize("plant_type", [*_ANNUAL, "legumes"])
def test_ripening_is_late_for_an_annual_type(plant_type: str) -> None:
    assert kc_stage("ripening", KcPlantType(plant_type)) == (KcStage.LATE, False)


@pytest.mark.parametrize("plant_type", _PERENNIAL)
def test_ripening_is_mid_for_a_perennial_type(plant_type: str) -> None:
    assert kc_stage("ripening", KcPlantType(plant_type)) == (KcStage.MID, False)


def test_ripening_names_every_plant_type_exactly_once() -> None:
    rule = _CORE_TO_KC_STAGE["ripening"]
    assert not isinstance(rule, KcStage) and rule is not None
    assert set(rule) == set(KcPlantType)
    assert not (phase_role_map._KC_ANNUAL_PLANT_TYPES & phase_role_map._KC_PERENNIAL_PLANT_TYPES)
    assert len(phase_role_map._KC_ANNUAL_PLANT_TYPES) + len(phase_role_map._KC_PERENNIAL_PLANT_TYPES) == 13


def test_the_table_names_no_plant_type_outside_the_enum() -> None:
    for rule in _CORE_TO_KC_STAGE.values():
        if rule is None or isinstance(rule, KcStage):
            continue
        assert all(isinstance(plant_type, KcPlantType) for plant_type in rule)


@pytest.mark.parametrize("name", ["dormancy", "winter_rest", "summer_rest", "rest_phase", "dry_storage"])
def test_a_rest_phase_has_no_stage(name: str) -> None:
    assert kc_stage(name, KcPlantType.BERRY) == (None, False)


@pytest.mark.parametrize(
    ("name", "stage"),
    [
        ("establishment", KcStage.INITIAL),
        ("sprouting", KcStage.INITIAL),
        ("tuber_formation", KcStage.MID),
        ("corm_ripening", KcStage.LATE),
        ("juvenile", KcStage.MID),
    ],
)
def test_an_extended_name_follows_its_core_role(name: str, stage: KcStage) -> None:
    assert kc_stage(name, KcPlantType.VEGETABLE_ROOT) == (stage, False)


@pytest.mark.parametrize("name", [None, "", "my_own_phase"])
def test_no_phase_and_an_unknown_phase_assume_mid(name: str | None) -> None:
    for plant_type in KcPlantType:
        assert kc_stage(name, plant_type) == (KcStage.MID, True)
