"""REQ-037 §2.2/§3.2 (F-36 acceptance-6, -7, -8) — the Kc of one demand record, its source and its notes.

The task tests in ``tests/unit/tasks/test_irrigation_tasks.py`` drive the same rules through the Celery
task; these pin the engine's rule set case by case.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.common.enums import KcPlantType, PlantCategory
from app.domain.calculators.crop_coefficient import KC_DEFAULTS, KC_NOTES
from app.domain.engines.demand_kc_engine import (
    TENT_LOCATION_TYPES,
    VESSEL_LOCATION_TYPES,
    KcLocationScope,
    location_scope,
    resolve_demand_kc,
)


def _loc(type_key: str, parent: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(location_type_key=type_key, parent_location_key=parent)


def _resolve(**overrides):
    kwargs = {
        "phase_kc": None,
        "species_kc": None,
        "plant_type": None,
        "phase_name": "vegetative",
        "plant_category": None,
        "scope": KcLocationScope.OPEN,
    }
    return resolve_demand_kc(**(kwargs | overrides))


class TestLocationScope:
    def test_the_two_sets_are_named_and_disjoint(self) -> None:
        assert {"tent"} == TENT_LOCATION_TYPES
        assert {"planter", "shelf", "container"} == VESSEL_LOCATION_TYPES
        assert not (TENT_LOCATION_TYPES & VESSEL_LOCATION_TYPES)

    def test_a_tent_is_a_tent_location(self) -> None:
        assert location_scope(_loc("tent"), {}.get) is KcLocationScope.TENT

    def test_a_planter_in_a_tent_is_a_tent_location(self) -> None:
        tree = {"t": _loc("tent")}
        assert location_scope(_loc("planter", "t"), tree.get) is KcLocationScope.TENT

    def test_a_shelf_two_levels_below_a_tent_is_a_tent_location(self) -> None:
        tree = {"t": _loc("tent"), "r": _loc("room", "t")}
        assert location_scope(_loc("shelf", "r"), tree.get) is KcLocationScope.TENT

    def test_a_dangling_parent_is_no_tent(self) -> None:
        assert location_scope(_loc("planter", "gone"), {}.get) is KcLocationScope.VESSEL

    def test_a_cycle_ends_the_walk(self) -> None:
        tree = {"a": _loc("bed", "b"), "b": _loc("bed", "a")}
        assert location_scope(_loc("bed", "a"), tree.get) is KcLocationScope.OPEN

    @pytest.mark.parametrize("type_key", ["planter", "shelf", "container"])
    def test_a_vessel(self, type_key: str) -> None:
        assert location_scope(_loc(type_key), {}.get) is KcLocationScope.VESSEL

    @pytest.mark.parametrize("type_key", ["bed", "", "room", "building", "greenhouse_section"])
    def test_every_other_type_is_open(self, type_key: str) -> None:
        assert location_scope(_loc(type_key), {}.get) is KcLocationScope.OPEN

    def test_the_location_itself_decides_the_vessel_not_its_parent(self) -> None:
        tree = {"p": _loc("planter")}
        assert location_scope(_loc("bed", "p"), tree.get) is KcLocationScope.OPEN


class TestStageAndValue:
    def test_berry_in_initial(self) -> None:
        got = _resolve(plant_type=KcPlantType.BERRY, phase_name="bud_break")
        assert (got.kc, got.source, got.notes) == (0.30, "plant_type_default", ())

    def test_tree_in_mid(self) -> None:
        got = _resolve(plant_type=KcPlantType.TREE, phase_name="flowering")
        assert (got.kc, got.source, got.notes) == (1.20, "plant_type_default", ())

    def test_late_is_the_mean_of_mid_and_late(self) -> None:
        got = _resolve(plant_type=KcPlantType.LEGUMES, phase_name="ripening")
        assert got.kc == pytest.approx((1.05 + 0.90) / 2) == 0.975
        assert got.kc != KC_DEFAULTS[KcPlantType.LEGUMES].late

    def test_a_rest_phase_gets_the_species_kc(self) -> None:
        got = _resolve(plant_type=KcPlantType.BERRY, phase_name="winter_rest", species_kc=0.45)
        assert (got.kc, got.source, got.notes) == (0.45, "species", ())

    def test_a_rest_phase_without_species_kc_gets_the_category_value(self) -> None:
        got = _resolve(
            plant_type=KcPlantType.BERRY, phase_name="dormancy", plant_category=PlantCategory.OUTDOOR_VEGETABLE
        )
        assert (got.kc, got.source, got.notes) == (1.05, "category_default", ("unsourced",))

    @pytest.mark.parametrize("phase", ["germination", "vegetative", "ripening", "winter_rest", None, "custom"])
    def test_the_species_kc_wins_over_the_type_in_every_phase(self, phase: str | None) -> None:
        got = _resolve(plant_type=KcPlantType.TREE, phase_name=phase, species_kc=0.6)
        assert (got.kc, got.source, got.notes) == (0.6, "species", ())

    def test_the_phase_kc_branch_is_untouched(self) -> None:
        got = _resolve(plant_type=KcPlantType.TREE, phase_kc=1.3, species_kc=0.6)
        assert (got.kc, got.source, got.notes) == (1.3, "phase", ())

    @pytest.mark.parametrize(
        ("category", "kc"),
        [(PlantCategory.HERB, 0.90), (PlantCategory.OUTDOOR_VEGETABLE, 1.05), (PlantCategory.SUCCULENT_CACTUS, 0.40)],
    )
    def test_a_species_without_a_type_keeps_the_category_value(self, category: PlantCategory, kc: float) -> None:
        got = _resolve(plant_category=category, phase_name="ripening")
        assert (got.kc, got.source) == (kc, "category_default")

    def test_nothing_known_is_the_global_default(self) -> None:
        got = _resolve()
        assert (got.kc, got.source, got.notes) == (0.8, "global_default", ("unsourced",))


class TestNotes:
    @pytest.mark.parametrize("phase", [None, "", "my_own_phase"])
    def test_an_assumed_stage_is_mid_and_noted(self, phase: str | None) -> None:
        got = _resolve(plant_type=KcPlantType.BERRY, phase_name=phase)
        assert (got.kc, got.source, got.notes) == (1.05, "plant_type_default", ("stage_assumed",))

    def test_a_species_kc_below_the_types_mid_wins_without_the_note(self) -> None:
        got = _resolve(plant_type=KcPlantType.BERRY, phase_name=None, species_kc=0.5)
        assert (got.kc, got.source, got.notes) == (0.5, "species", ())

    def test_a_tent_location_carries_no_stage_note(self) -> None:
        got = _resolve(
            plant_type=KcPlantType.CANNABIS,
            phase_name=None,
            plant_category=PlantCategory.HERB,
            scope=KcLocationScope.TENT,
        )
        assert (got.kc, got.source, got.notes) == (0.90, "category_default", ("unsourced",))

    @pytest.mark.parametrize("plant_type", ["herb", "cannabis", "shrub", "green_manure"])
    def test_an_unsourced_type_row_is_noted(self, plant_type: str) -> None:
        got = _resolve(plant_type=KcPlantType(plant_type))
        assert got.source == "plant_type_default"
        assert got.notes == ("unsourced",)

    @pytest.mark.parametrize(
        "plant_type",
        ["vegetable_leafy", "vegetable_fruit", "vegetable_root", "berry", "tree", "lawn", "cucurbits", "legumes"],
    )
    def test_a_sourced_type_row_is_not(self, plant_type: str) -> None:
        assert _resolve(plant_type=KcPlantType(plant_type)).notes == ()

    def test_the_unsourced_rows_are_exactly_the_four(self) -> None:
        assert {t.value for t, row in KC_DEFAULTS.items() if row.fao56_row is None} == {
            "herb",
            "cannabis",
            "shrub",
            "green_manure",
        }

    def test_a_vessel_notes_the_open_field_kc(self) -> None:
        got = _resolve(plant_type=KcPlantType.STRAWBERRY, scope=KcLocationScope.VESSEL)
        assert (got.kc, got.source, got.notes) == (0.85, "plant_type_default", ("open_field_kc",))

    def test_a_vessel_without_a_type_kc_carries_no_open_field_note(self) -> None:
        got = _resolve(plant_category=PlantCategory.HERB, scope=KcLocationScope.VESSEL)
        assert got.notes == ("unsourced",)
        got = _resolve(plant_type=KcPlantType.TREE, species_kc=0.7, scope=KcLocationScope.VESSEL)
        assert got.notes == ()

    def test_all_three_notes_in_the_stored_order(self) -> None:
        got = _resolve(plant_type=KcPlantType.HERB, phase_name=None, scope=KcLocationScope.VESSEL)
        assert got.notes == KC_NOTES == ("stage_assumed", "unsourced", "open_field_kc")
