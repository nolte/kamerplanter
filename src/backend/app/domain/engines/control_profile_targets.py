"""The targets of a control profile, taken from the garden's phase targets (REQ-018 §2, F-60, #3460).

Pure logic: which value goes into which field, and what keeps a profile from being used. The limits themselves
belong to :class:`~app.domain.models.actuator.ControlTargets`; they are narrower than those of the garden's targets, so
a target the garden may set can be one a control profile does not accept.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from app.domain.models.actuator import (
    CONTROL_TARGET_FIELDS,
    MAX_DIF_C,
    MIN_DIF_C,
    OPTIONAL_CONTROL_TARGETS,
    ControlTargets,
    PhaseControlProfile,
    day_night_difference,
)

_DAY, _NIGHT = "target_temperature_day_c", "target_temperature_night_c"


class ControlProfileProblemCode(StrEnum):
    TARGET_MISSING = "target_missing"
    PHASE_DOUBLED = "phase_doubled"
    TARGET_OUT_OF_RANGE = "target_out_of_range"
    DAY_TOO_WARM = "day_too_warm"
    NIGHT_TOO_WARM = "night_too_warm"
    PHASE_NOT_FOUND = "phase_not_found"
    SPECIES_NOT_AVAILABLE = "species_not_available"
    TARGETS_UNREADABLE = "targets_unreadable"


@dataclass(frozen=True)
class ControlProfileProblem:
    """Why a linked profile cannot be used as it stands."""

    code: ControlProfileProblemCode
    field: str
    reason: str
    value: float | None = None

    def as_detail(self) -> dict[str, Any]:
        detail: dict[str, Any] = {"field": self.field, "reason": self.reason, "code": self.code.value}
        return detail if self.value is None else {**detail, "value": self.value}


@dataclass(frozen=True)
class AppliedControlProfile:
    """A profile with the targets that apply to it: the garden's for a linked one, its own for one that is not."""

    profile: PhaseControlProfile
    targets: dict[str, float | None]
    problems: tuple[ControlProfileProblem, ...] = ()

    @property
    def is_linked(self) -> bool:
        return self.profile.phase is not None


def with_stored_targets(profile: PhaseControlProfile) -> AppliedControlProfile:
    return AppliedControlProfile(profile, {name: getattr(profile, name) for name in CONTROL_TARGET_FIELDS})


def with_phase_targets(
    profile: PhaseControlProfile, values: Mapping[str, float | None], *, doubled_in_catalogue: bool = False
) -> AppliedControlProfile:
    """``values`` are the effective targets of the phase by the names of the garden's phase targets."""
    targets = {name: values[source] for name, source in CONTROL_TARGET_FIELDS.items()}
    return AppliedControlProfile(
        profile, targets, tuple(target_problems(targets, doubled_in_catalogue=doubled_in_catalogue))
    )


def without_targets(profile: PhaseControlProfile, problem: ControlProfileProblem) -> AppliedControlProfile:
    return AppliedControlProfile(profile, dict.fromkeys(CONTROL_TARGET_FIELDS), (problem,))


def target_problems(
    targets: Mapping[str, float | None], *, doubled_in_catalogue: bool = False
) -> Iterable[ControlProfileProblem]:
    """Every target a control profile does not accept, with its value."""
    code = ControlProfileProblemCode
    missing = (code.TARGET_MISSING, "Neither the garden nor the catalogue states this target.")
    if doubled_in_catalogue:
        missing = (
            code.PHASE_DOUBLED,
            "The catalogue has more than one phase of this name, so none of its values applies, and the garden states "
            "none of its own.",
        )
    for name in CONTROL_TARGET_FIELDS:
        if targets[name] is None and name not in OPTIONAL_CONTROL_TARGETS:
            yield ControlProfileProblem(missing[0], name, missing[1])
    try:
        ControlTargets.model_validate(dict(targets))
    except PydanticValidationError as exc:
        for error in exc.errors():
            name = str(error["loc"][0])
            value = targets[name]
            yield ControlProfileProblem(code.TARGET_OUT_OF_RANGE, name, f"{value:g}: {error['msg']}.", value)
    day, night = targets[_DAY], targets[_NIGHT]
    if day is None or night is None:
        return
    difference = day_night_difference(day, night)
    if difference > MAX_DIF_C:
        reason = f"The day ({day:g} °C) is more than {MAX_DIF_C:g} °C warmer than the night ({night:g} °C)."
        yield ControlProfileProblem(code.DAY_TOO_WARM, _DAY, reason, day)
    elif difference < MIN_DIF_C:
        reason = f"The night ({night:g} °C) is more than {-MIN_DIF_C:g} °C warmer than the day ({day:g} °C)."
        yield ControlProfileProblem(code.NIGHT_TOO_WARM, _NIGHT, reason, night)
