"""F-60 (#3460): which targets a control profile accepts from the garden, and what the stored profile may look like."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.domain.engines.control_profile_targets import ControlProfileProblemCode, target_problems
from app.domain.models.actuator import CONTROL_TARGET_FIELDS, PhaseControlProfile
from app.domain.models.garden_phase_targets import TARGET_FIELDS

_FITTING: dict[str, float | None] = {
    "target_photoperiod_hours": 18.0,
    "target_light_ppfd": 600,
    "target_temperature_day_c": 24.0,
    "target_temperature_night_c": 19.0,
    "target_humidity_day_percent": 65,
    "target_humidity_night_percent": 60,
    "target_vpd_kpa": 1.1,
    "co2_enrichment_ppm": 900,
}


def _found(**changed: float | None) -> list[tuple[str, str, float | None]]:
    return [(p.code.value, p.field, p.value) for p in target_problems({**_FITTING, **changed})]


def test_every_target_of_the_garden_reaches_the_profile() -> None:
    assert set(CONTROL_TARGET_FIELDS.values()) == set(TARGET_FIELDS)


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ({}, []),
        ({"target_vpd_kpa": None}, []),
        ({"co2_enrichment_ppm": None}, []),
        # The limits themselves are allowed.
        ({"target_temperature_day_c": 17.0, "target_temperature_night_c": 5.0}, []),
        ({"target_temperature_day_c": 20.0, "target_temperature_night_c": 24.0}, []),
        ({"target_light_ppfd": 2000, "co2_enrichment_ppm": 2000}, []),
        # 20.1 - 8.1 is a little more than 12 in binary.
        ({"target_temperature_day_c": 20.1, "target_temperature_night_c": 8.1}, []),
        # Chives at rest, as the catalogue has it.
        (
            {"target_temperature_day_c": 5.0, "target_temperature_night_c": 0.0},
            [("target_out_of_range", "target_temperature_night_c", 0.0)],
        ),
        ({"target_light_ppfd": 2001}, [("target_out_of_range", "target_light_ppfd", 2001)]),
        ({"co2_enrichment_ppm": 2001}, [("target_out_of_range", "co2_enrichment_ppm", 2001)]),
        (
            {"target_temperature_day_c": 30.0, "target_temperature_night_c": 17.0},
            [("day_too_warm", "target_temperature_day_c", 30.0)],
        ),
        (
            {"target_temperature_day_c": 20.0, "target_temperature_night_c": 25.0},
            [("night_too_warm", "target_temperature_night_c", 25.0)],
        ),
        ({"target_light_ppfd": None}, [("target_missing", "target_light_ppfd", None)]),
    ],
)
def test_a_target_the_profile_does_not_accept_is_named_with_its_value(
    changed: dict[str, float | None], expected: list[Any]
) -> None:
    assert _found(**changed) == expected


def test_nothing_known_names_every_required_target() -> None:
    codes = {code for code, _field, _value in _found(**dict.fromkeys(_FITTING))}
    assert codes == {ControlProfileProblemCode.TARGET_MISSING.value}
    assert len(_found(**dict.fromkeys(_FITTING))) == 6


def test_the_reason_holds_the_value() -> None:
    (problem,) = target_problems({**_FITTING, "target_light_ppfd": 2001})
    assert problem.reason.startswith("2001:") and "2000" in problem.reason


class TestTheStoredProfile:
    def test_both_kinds_are_readable(self) -> None:
        assert PhaseControlProfile(name="a", **_FITTING).phase is None
        assert PhaseControlProfile(name="a", species_key="s", phase_name="p").phase == ("s", "p")

    @pytest.mark.parametrize(
        "fields",
        [
            {"species_key": "s", **_FITTING},
            {"phase_name": "p", **_FITTING},
            {"species_key": "s", "phase_name": "p", "target_light_ppfd": 600},
            {"species_key": "s", "phase_name": "p", "co2_enrichment_ppm": 900},
            {k: v for k, v in _FITTING.items() if k != "target_light_ppfd"},
            {},
            {**_FITTING, "target_temperature_night_c": 5.0},
        ],
    )
    def test_nothing_in_between_is(self, fields: dict[str, Any]) -> None:
        with pytest.raises(ValidationError):
            PhaseControlProfile(name="a", **fields)
