"""REQ-037 — unit tests for the crop-coefficient (Kc) resolution cascade (§3.2)."""

import pytest

from app.common.enums import KcPlantType, KcStage, PlantCategory
from app.domain.calculators.crop_coefficient import (
    GLOBAL_DEFAULT_KC,
    KC_CATEGORY_FALLBACK,
    KC_DEFAULTS,
    KcProfile,
    resolve_kc,
)


class TestKcProfile:
    def test_for_stage_reads_each_stage(self):
        profile = KcProfile(0.3, 1.0, 0.6)
        assert profile.for_stage(KcStage.INITIAL) == 0.3
        assert profile.for_stage(KcStage.MID) == 1.0
        assert profile.for_stage(KcStage.LATE) == 0.6

    def test_for_stage_reads_a_stage_given_as_its_plain_value(self):
        # A stage read back from storage is a plain string; it must not fall back to mid.
        profile = KcProfile(0.3, 1.0, 0.6)
        assert profile.for_stage("late") == 0.6  # type: ignore[arg-type]
        assert profile.for_stage("initial") == 0.3  # type: ignore[arg-type]

    def test_for_stage_rejects_an_unknown_stage(self):
        with pytest.raises(ValueError, match="development"):
            KcProfile(0.3, 1.0, 0.6).for_stage("development")  # type: ignore[arg-type]

    def test_fao56_row_defaults_to_unsourced(self):
        assert KcProfile(0.3, 1.0, 0.6).fao56_row is None

    def test_every_plant_type_has_a_profile(self):
        assert set(KC_DEFAULTS) == set(KcPlantType)

    @pytest.mark.parametrize("plant_type", list(KcPlantType))
    def test_every_profile_lies_within_the_fao56_range(self, plant_type):
        profile = KC_DEFAULTS[plant_type]
        for stage in KcStage:
            assert 0.1 <= profile.for_stage(stage) <= 1.5

    def test_every_category_fallback_lies_within_the_fao56_range(self):
        assert all(0.1 <= kc <= 1.5 for kc in KC_CATEGORY_FALLBACK.values())


class TestResolveKcCascade:
    def test_phase_wins_over_everything(self):
        kc, source = resolve_kc(
            phase_kc=1.1,
            species_kc=0.9,
            plant_type=KcPlantType.LAWN,
            plant_category=PlantCategory.OUTDOOR_VEGETABLE,
        )
        assert kc == 1.1
        assert source == "phase"

    def test_species_wins_over_plant_type_and_category(self):
        kc, source = resolve_kc(
            species_kc=0.85,
            plant_type=KcPlantType.LAWN,
            plant_category=PlantCategory.OUTDOOR_VEGETABLE,
        )
        assert kc == 0.85
        assert source == "species"

    @pytest.mark.parametrize(
        ("stage", "expected"),
        [(KcStage.INITIAL, 0.60), (KcStage.MID, 1.15), (KcStage.LATE, 0.975)],
    )
    def test_plant_type_resolves_at_each_stage(self, stage, expected):
        kc, source = resolve_kc(plant_type=KcPlantType.VEGETABLE_FRUIT, stage=stage)
        assert kc == expected
        assert source == "plant_type_default"

    def test_default_stage_is_mid(self):
        kc, source = resolve_kc(plant_type=KcPlantType.BERRY)
        assert kc == KC_DEFAULTS[KcPlantType.BERRY].mid == 1.05
        assert source == "plant_type_default"

    def test_explicit_plant_type_beats_category(self):
        kc, source = resolve_kc(
            plant_type=KcPlantType.CANNABIS,
            stage=KcStage.INITIAL,
            plant_category=PlantCategory.HERB,
        )
        assert kc == 0.40
        assert source == "plant_type_default"

    def test_explicit_plant_type_beats_category_fallback(self):
        kc, source = resolve_kc(plant_type=KcPlantType.TREE, plant_category=PlantCategory.OUTDOOR_VEGETABLE)
        assert kc == KC_DEFAULTS[KcPlantType.TREE].mid == 1.20
        assert source == "plant_type_default"

    def test_tree_reads_the_ground_cover_sub_row(self):
        # Operator decision 2026-12-10: home-garden fruit trees stand on lawn or meadow.
        profile = KC_DEFAULTS[KcPlantType.TREE]
        assert (profile.initial, profile.mid, profile.late) == (0.50, 1.20, 0.95)
        assert profile.fao56_row is not None
        assert "active ground cover, killing frost" in profile.fao56_row

    def test_herb_plant_type_resolves_through_the_table_when_passed(self):
        kc, source = resolve_kc(plant_type=KcPlantType.HERB, stage=KcStage.INITIAL, plant_category=PlantCategory.HERB)
        assert kc == KC_DEFAULTS[KcPlantType.HERB].initial == 0.50
        assert source == "plant_type_default"

    def test_herb_category_without_a_plant_type_uses_the_category_fallback(self):
        # No category -> plant-type bridge: the category alone never reaches the plant-type table.
        kc, source = resolve_kc(plant_category=PlantCategory.HERB)
        assert kc == KC_CATEGORY_FALLBACK[PlantCategory.HERB] == 0.9
        assert source == "category_default"

    def test_every_category_has_a_fallback(self):
        assert set(KC_CATEGORY_FALLBACK) == set(PlantCategory)

    @pytest.mark.parametrize("category", sorted(KC_CATEGORY_FALLBACK))
    def test_every_category_resolves_from_the_fallback(self, category):
        kc, source = resolve_kc(plant_category=category)
        assert kc == KC_CATEGORY_FALLBACK[category]
        assert source == "category_default"

    def test_category_fallback_ignores_the_stage(self):
        kc, _ = resolve_kc(plant_category=PlantCategory.OUTDOOR_VEGETABLE, stage=KcStage.INITIAL)
        assert kc == 1.05

    def test_global_default_when_nothing_resolves(self):
        kc, source = resolve_kc()
        assert kc == GLOBAL_DEFAULT_KC
        assert source == "global_default"

    def test_no_category_falls_through_to_global(self):
        kc, source = resolve_kc(plant_category=None, stage=KcStage.LATE)
        assert kc == GLOBAL_DEFAULT_KC
        assert source == "global_default"

    def test_phase_kc_is_clamped_to_range(self):
        kc, source = resolve_kc(phase_kc=9.9)
        assert kc == 1.5  # clamped to FAO-56 upper bound
        assert source == "phase"

    def test_low_phase_kc_is_clamped(self):
        kc, _ = resolve_kc(phase_kc=0.0)
        assert kc == 0.1

    def test_species_kc_is_clamped(self):
        kc, source = resolve_kc(species_kc=2.0)
        assert kc == 1.5
        assert source == "species"


class TestPlantTypeRowsOfF36:
    """F-36 acceptance-2/-3: every plant type has a row; the three new rows; the late-stage rule."""

    def test_every_plant_type_has_a_row(self) -> None:
        assert set(KC_DEFAULTS) == set(KcPlantType)
        assert len(KcPlantType) == 13

    @pytest.mark.parametrize(
        ("plant_type", "row", "fao56_row"),
        [
            ("cucurbits", (0.50, 1.00, 0.80), "c. Vegetables - Cucumber Family (Cucurbitaceae)"),
            ("legumes", (0.50, 1.05, 0.90), "e. Legumes (Leguminosae): Beans, green"),
            (
                "strawberry",
                (0.40, 0.85, 0.75),
                "f. Perennial Vegetables (with winter dormancy and initially bare or mulched soil): Strawberries",
            ),
        ],
    )
    def test_the_new_rows(self, plant_type: str, row: tuple[float, float, float], fao56_row: str) -> None:
        profile = KC_DEFAULTS[KcPlantType(plant_type)]
        assert (profile.initial, profile.mid, profile.late) == row
        assert profile.fao56_row == fao56_row

    @pytest.mark.parametrize("plant_type", list(KcPlantType))
    def test_late_is_the_mean_of_mid_and_late_and_the_table_keeps_the_end_value(self, plant_type) -> None:
        profile = KC_DEFAULTS[plant_type]
        kc, source = resolve_kc(
            phase_kc=None, species_kc=None, plant_type=plant_type, stage=KcStage.LATE, plant_category=None
        )
        assert source == "plant_type_default"
        assert kc == pytest.approx((profile.mid + profile.late) / 2, abs=5e-4)
        assert profile.for_stage(KcStage.LATE) == profile.late

    @pytest.mark.parametrize("stage", [KcStage.INITIAL, KcStage.MID])
    def test_initial_and_mid_are_the_table_values(self, stage) -> None:
        for plant_type, profile in KC_DEFAULTS.items():
            kc, _ = resolve_kc(phase_kc=None, species_kc=None, plant_type=plant_type, stage=stage, plant_category=None)
            assert kc == profile.for_stage(stage)

    def test_mid_is_never_below_initial_or_the_late_value_used(self) -> None:
        # The assumed stage (``mid``) must not lower a recommendation.
        for profile in KC_DEFAULTS.values():
            assert profile.mid >= profile.initial
            assert profile.mid >= profile.demand_kc(KcStage.LATE)


def test_the_late_stage_value_carries_no_float_noise() -> None:
    assert KC_DEFAULTS[KcPlantType.LEGUMES].demand_kc(KcStage.LATE) == 0.975
