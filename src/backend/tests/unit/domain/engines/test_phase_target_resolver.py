"""REQ-003 §3a (F-58, #3460) - a garden's own targets over the catalogue's."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.common.enums import PhotoperiodSource
from app.domain.engines.phase_target_resolver import (
    ResolvedPhaseTargets,
    TargetNote,
    TargetNoteCode,
    TargetSource,
    effective_photoperiod,
    resolve_phase_targets,
)
from app.domain.models.garden_phase_targets import TARGET_FIELDS, GardenPhaseTargets
from app.domain.models.phase import RequirementProfile


def _own(**values: Any) -> GardenPhaseTargets:
    return GardenPhaseTargets(tenant_key="t", species_key="sp", phase_name="vegetative", **values)


def _catalogue(**values: Any) -> RequirementProfile:
    stated = {
        "light_ppfd_target": 400,
        "photoperiod_hours": 18.0,
        "photoperiod_source": PhotoperiodSource.GENERATED,
        "temperature_day_c": 24.0,
        "temperature_night_c": 19.0,
        "humidity_day_percent": 65,
        "humidity_night_percent": 70,
        "vpd_target_kpa": 1.0,
        "co2_ppm": 800,
        "irrigation_volume_ml_per_plant": 333,
    }
    return RequirementProfile(**{**stated, **values})


def _notes(resolved: ResolvedPhaseTargets, code: TargetNoteCode) -> list[TargetNote]:
    return [note for note in resolved.notes if note.code is code]


def _applies(resolved: ResolvedPhaseTargets, name: str) -> tuple[float | None, float | None, str]:
    target = resolved.targets[name]
    return target.value, target.catalogue_value, target.source.value


class TestPerField:
    def test_only_the_set_field_leaves_the_catalogue(self) -> None:
        resolved = resolve_phase_targets(_own(photoperiod_hours=16), _catalogue())

        assert _applies(resolved, "photoperiod_hours") == (16, 18, "garden")
        assert all(resolved.targets[n].source is TargetSource.CATALOGUE for n in TARGET_FIELDS if n[:5] != "photo")

    def test_a_catalogue_correction_reaches_every_field_left_open(self) -> None:
        own = _own(photoperiod_hours=16)

        corrected = resolve_phase_targets(own, _catalogue(photoperiod_hours=17.0, light_ppfd_target=500))

        assert _applies(corrected, "photoperiod_hours") == (16, 17, "garden")
        assert _applies(corrected, "light_ppfd_target") == (500, 500, "catalogue")

    def test_an_own_value_applies_without_a_catalogue_value(self) -> None:
        resolved = resolve_phase_targets(_own(temperature_day_c=22), None)

        assert _applies(resolved, "temperature_day_c") == (22, None, "garden")
        assert _applies(resolved, "temperature_night_c") == (None, None, "none")
        assert resolved.requirement is None
        assert resolved.notes == ()

    def test_zero_is_a_value(self) -> None:
        resolved = resolve_phase_targets(_own(light_ppfd_target=0, photoperiod_hours=0), _catalogue())

        assert (resolved.value("light_ppfd_target"), resolved.value("photoperiod_hours")) == (0, 0)

    def test_the_laid_over_profile_carries_the_effective_values_and_the_rest_of_the_catalogue(self) -> None:
        catalogue = _catalogue()
        requirement = resolve_phase_targets(_own(photoperiod_hours=16), catalogue).requirement

        assert requirement is not None
        assert requirement.photoperiod_hours == 16
        assert requirement.photoperiod_source is PhotoperiodSource.SOURCED
        assert requirement.irrigation_volume_ml_per_plant == 333
        assert (catalogue.photoperiod_hours, catalogue.photoperiod_source) == (18, PhotoperiodSource.GENERATED)

    def test_the_origin_of_the_catalogues_hours_survives_another_own_value(self) -> None:
        requirement = resolve_phase_targets(_own(co2_ppm=700), _catalogue()).requirement

        assert requirement is not None
        assert requirement.photoperiod_source is PhotoperiodSource.GENERATED

    def test_own_hours_count_as_sourced(self) -> None:
        assert effective_photoperiod(16.0, None, None) == (16.0, PhotoperiodSource.SOURCED)
        assert effective_photoperiod(None, 18.0, PhotoperiodSource.DEFAULT) == (18.0, PhotoperiodSource.DEFAULT)


class TestVpd:
    def test_an_own_target_applies_against_the_climate_and_the_note_names_both(self) -> None:
        resolved = resolve_phase_targets(_own(vpd_target_kpa=1.4), _catalogue())

        assert _applies(resolved, "vpd_target_kpa") == (1.4, 1.0, "garden")
        (note,) = _notes(resolved, TargetNoteCode.VPD_MISMATCH)
        assert (note.value, note.reference_value, note.matching_humidity_percent) == (1.4, 1.04, 53)

    def test_a_deviation_up_to_the_threshold_is_no_contradiction(self) -> None:
        assert not _notes(resolve_phase_targets(_own(vpd_target_kpa=1.24), _catalogue()), TargetNoteCode.VPD_MISMATCH)
        assert _notes(resolve_phase_targets(_own(vpd_target_kpa=1.25), _catalogue()), TargetNoteCode.VPD_MISMATCH)

    def test_own_humidity_takes_the_lower_of_catalogue_and_computed(self) -> None:
        more_humid = resolve_phase_targets(_own(humidity_day_percent=75), _catalogue())
        assert _applies(more_humid, "vpd_target_kpa") == (0.75, 1.0, "climate")
        assert _notes(more_humid, TargetNoteCode.VPD_MISMATCH)

        drier = resolve_phase_targets(_own(humidity_day_percent=50), _catalogue())
        assert _applies(drier, "vpd_target_kpa") == (1.0, 1.0, "catalogue")
        (note,) = _notes(drier, TargetNoteCode.VPD_MISMATCH)
        assert (note.value, note.reference_value) == (1.0, 1.49)

    def test_own_day_temperature_does_the_same(self) -> None:
        cooler = resolve_phase_targets(_own(temperature_day_c=20), _catalogue())

        assert _applies(cooler, "vpd_target_kpa") == (0.82, 1.0, "climate")

    def test_the_night_changes_no_vpd(self) -> None:
        resolved = resolve_phase_targets(_own(humidity_night_percent=80), _catalogue(vpd_target_kpa=2.0))

        assert _applies(resolved, "vpd_target_kpa") == (2.0, 2.0, "catalogue")
        assert not _notes(resolved, TargetNoteCode.VPD_MISMATCH)

    def test_no_target_is_an_own_value_and_stops_the_computation(self) -> None:
        resolved = resolve_phase_targets(_own(no_vpd_target=True, humidity_day_percent=60), _catalogue())

        assert _applies(resolved, "vpd_target_kpa") == (None, 1.0, "garden")
        assert not _notes(resolved, TargetNoteCode.VPD_MISMATCH)
        assert resolved.requirement is not None
        assert resolved.requirement.vpd_target_kpa is None

    def test_a_catalogue_without_a_target_stays_without_one(self) -> None:
        resolved = resolve_phase_targets(_own(humidity_day_percent=60), _catalogue(vpd_target_kpa=None))

        assert _applies(resolved, "vpd_target_kpa") == (None, None, "catalogue")

    def test_without_an_own_value_the_catalogue_is_left_alone(self) -> None:
        contradicting = _catalogue(vpd_target_kpa=2.5)

        resolved = resolve_phase_targets(None, contradicting)

        assert resolved.requirement is contradicting
        assert _applies(resolved, "vpd_target_kpa") == (2.5, 2.5, "catalogue")
        assert resolved.notes == ()

    def test_a_target_no_humidity_reaches_names_none(self) -> None:
        (note,) = _notes(resolve_phase_targets(_own(vpd_target_kpa=4.5), _catalogue()), TargetNoteCode.VPD_MISMATCH)

        assert note.matching_humidity_percent is None


@pytest.mark.parametrize(
    ("name", "near", "far"),
    [
        ("light_ppfd_target", 500, 501),
        ("light_ppfd_target", 200, 199),
        ("co2_ppm", 1000, 1001),
        ("co2_ppm", 400, 399),
        ("photoperiod_hours", 19.9, 20),
        ("temperature_day_c", 28.9, 29),
        ("temperature_night_c", 14.1, 14),
        ("humidity_day_percent", 79, 80),
        ("humidity_night_percent", 56, 55),
        ("vpd_target_kpa", 1.39, 1.4),
    ],
)
def test_a_value_far_from_the_catalogue_gets_a_note(name: str, near: float, far: float) -> None:
    assert not _notes(resolve_phase_targets(_own(**{name: near}), _catalogue()), TargetNoteCode.FAR_FROM_CATALOGUE)

    (note,) = _notes(resolve_phase_targets(_own(**{name: far}), _catalogue()), TargetNoteCode.FAR_FROM_CATALOGUE)
    assert (note.field, note.value, note.reference_value) == (name, far, getattr(_catalogue(), name))


def test_a_pair_the_catalogue_made_invalid_stays_readable_with_a_note() -> None:
    resolved = resolve_phase_targets(_own(temperature_day_c=20), _catalogue(temperature_night_c=21))

    (note,) = _notes(resolved, TargetNoteCode.NIGHT_NOT_COOLER)
    assert (note.value, note.reference_value) == (21, 20)
    assert resolved.requirement is not None
    assert resolved.requirement.temperature_day_c == 20


class TestLimits:
    @pytest.mark.parametrize(
        ("name", "lowest", "highest", "step"),
        [
            ("light_ppfd_target", 0, 2000, 1),
            ("photoperiod_hours", 0, 24, 0.1),
            ("temperature_day_c", -10, 45, 0.1),
            ("temperature_night_c", -10, 45, 0.1),
            ("humidity_day_percent", 0, 100, 1),
            ("humidity_night_percent", 0, 100, 1),
            ("vpd_target_kpa", 0, 5, 0.1),
            ("co2_ppm", 0, 2000, 1),
        ],
    )
    def test_each_limit(self, name: str, lowest: float, highest: float, step: float) -> None:
        for accepted in (lowest, highest):
            assert getattr(_own(**{name: accepted}), name) == accepted
        for refused in (lowest - step, highest + step, float("nan")):
            with pytest.raises(ValidationError):
                _own(**{name: refused})

    def test_a_number_and_no_target_exclude_each_other(self) -> None:
        with pytest.raises(ValidationError):
            _own(vpd_target_kpa=1.0, no_vpd_target=True)

    def test_each_vpd_statement_replaces_the_other(self) -> None:
        none = _own(vpd_target_kpa=1.0).with_changes({"no_vpd_target": True})
        assert (none.vpd_target_kpa, none.no_vpd_target) == (None, True)

        number = none.with_changes({"vpd_target_kpa": 1.2})
        assert (number.vpd_target_kpa, number.no_vpd_target) == (1.2, None)
