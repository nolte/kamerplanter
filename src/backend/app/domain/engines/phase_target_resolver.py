"""The climate and light targets that apply in a garden: its own values over the catalogue's (REQ-003 §3a, #3460).

Pure logic, the one owner of the rule. Every reader of a target goes through it - the plant page, the light hints of
the garden planner, the watering suggestion; ``tests/unit/guards/test_phase_targets_are_read_through_the_resolver.py``
fails on one that does not. The catalogue maintenance is the only reader of the bare catalogue value.

Per field the garden's value wins. The VPD target depends on temperature and humidity, so it has rules of its own:

* The garden's own VPD target (or its "no target") always applies. If it does not fit the climate, a note says so.
* The garden changed only the day temperature or humidity: the lower one of the catalogue's target and the VPD that
  climate gives applies. Too dry an air harms more than too humid a one, so the lower one wins.
* No VPD target, from either side: nothing is computed.
* The garden set nothing: the catalogue applies as it is, without a note, even if it does not fit itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from app.common.enums import PhotoperiodSource
from app.domain.calculators.vpd_calculator import calculate_svp, calculate_vpd, target_humidity_for_vpd
from app.domain.models.garden_phase_targets import TARGET_FIELDS, GardenPhaseTargets
from app.domain.models.phase import RequirementProfile

#: How far the VPD of the day climate may be from the target before a note names both (kPa).
VPD_MISMATCH_KPA = 0.2

#: An own value this far from the catalogue's gets a note. Set by the planning, not taken from a source (R10); tighter
#: upwards where too much harms more than too little.
_FAR_RATIO_ABOVE = 1.25
_FAR_RATIO_BELOW = 0.5
_FAR_BY_RATIO = frozenset({"light_ppfd_target", "co2_ppm"})
_FAR_DISTANCE: dict[str, float] = {
    "photoperiod_hours": 2.0,
    "temperature_day_c": 5.0,
    "temperature_night_c": 5.0,
    "humidity_day_percent": 15.0,
    "humidity_night_percent": 15.0,
    "vpd_target_kpa": 0.4,
}
#: Hides binary rounding (1.4 - 1.0 = 0.39999…) from the thresholds.
_DIGITS = 6


class TargetSource(StrEnum):
    """Where an effective target comes from."""

    GARDEN = "garden"
    CATALOGUE = "catalogue"
    #: The VPD the garden's own temperature or humidity gives, because it is lower than the catalogue's target.
    CLIMATE = "climate"
    #: Neither the garden nor the catalogue states one.
    NONE = "none"


class TargetNoteCode(StrEnum):
    FAR_FROM_CATALOGUE = "far_from_catalogue"
    NIGHT_NOT_COOLER = "night_not_cooler"
    VPD_MISMATCH = "vpd_mismatch"


@dataclass(frozen=True)
class EffectiveTarget:
    """One target as it applies, with the catalogue's value beside it."""

    value: float | None
    catalogue_value: float | None
    source: TargetSource


@dataclass(frozen=True)
class TargetNote:
    """Something the garden should know about its targets; the client words it by ``code``.

    * ``far_from_catalogue`` - ``field``, ``value`` (own) and ``reference_value`` (catalogue).
    * ``night_not_cooler`` - ``value`` (night) and ``reference_value`` (day).
    * ``vpd_mismatch`` - ``value`` (the VPD target), ``reference_value`` (the VPD of the day climate) and the
      ``matching_humidity_percent`` that reaches the target at the day temperature; ``None`` when no humidity does.
    """

    code: TargetNoteCode
    field: str
    value: float
    reference_value: float
    matching_humidity_percent: int | None = None


@dataclass(frozen=True)
class ResolvedPhaseTargets:
    """All targets of one phase of a species in one garden."""

    targets: dict[str, EffectiveTarget]
    notes: tuple[TargetNote, ...] = ()
    #: The catalogue's profile with the effective values laid on top; ``None`` when the catalogue has none.
    requirement: RequirementProfile | None = None
    own: GardenPhaseTargets | None = field(default=None, repr=False)

    def value(self, name: str) -> float | None:
        return self.targets[name].value


def effective_photoperiod(
    own_hours: float | None, catalogue_hours: float | None, catalogue_source: PhotoperiodSource | None
) -> tuple[float | None, PhotoperiodSource | None]:
    """The light hours that apply and their origin; a garden's own value was entered by a person, so ``sourced``."""
    if own_hours is None:
        return catalogue_hours, catalogue_source
    return own_hours, PhotoperiodSource.SOURCED


def resolve_phase_targets(own: GardenPhaseTargets | None, catalogue: RequirementProfile | None) -> ResolvedPhaseTargets:
    """The effective targets of a phase. ``catalogue`` is ``None`` when it has no unambiguous profile for the phase."""
    targets = {name: _own_or_catalogue(name, own, catalogue) for name in TARGET_FIELDS}
    computed = _computed_vpd(targets, own)
    vpd = targets["vpd_target_kpa"]
    if computed is not None and vpd.source is TargetSource.CATALOGUE and vpd.value is not None and computed < vpd.value:
        targets["vpd_target_kpa"] = EffectiveTarget(computed, vpd.catalogue_value, TargetSource.CLIMATE)
    return ResolvedPhaseTargets(
        targets=targets,
        notes=(*_far_notes(own, catalogue), *_night_notes(targets, own), *_vpd_notes(targets, vpd.value, computed)),
        requirement=_laid_over(catalogue, targets) if own is not None and catalogue is not None else catalogue,
        own=own,
    )


def night_cooler_violation(resolved: ResolvedPhaseTargets) -> tuple[EffectiveTarget, EffectiveTarget] | None:
    """The effective ``(day, night)`` pair when the night is not cooler than the day, else ``None``."""
    day, night = resolved.targets["temperature_day_c"], resolved.targets["temperature_night_c"]
    if day.value is None or night.value is None or night.value < day.value:
        return None
    return day, night


def _own_or_catalogue(
    name: str, own: GardenPhaseTargets | None, catalogue: RequirementProfile | None
) -> EffectiveTarget:
    catalogue_value = getattr(catalogue, name) if catalogue is not None else None
    own_value = getattr(own, name) if own is not None else None
    if own_value is not None or (name == "vpd_target_kpa" and own is not None and own.no_vpd_target):
        return EffectiveTarget(own_value, catalogue_value, TargetSource.GARDEN)
    return EffectiveTarget(
        catalogue_value, catalogue_value, TargetSource.NONE if catalogue is None else TargetSource.CATALOGUE
    )


def _computed_vpd(targets: dict[str, EffectiveTarget], own: GardenPhaseTargets | None) -> float | None:
    """The VPD of the effective day climate, when the garden set part of it or the target and there is a target."""
    concerned = ("temperature_day_c", "humidity_day_percent", "vpd_target_kpa")
    if own is None or all(getattr(own, name) is None for name in concerned):
        return None
    temperature, humidity = targets["temperature_day_c"].value, targets["humidity_day_percent"].value
    if targets["vpd_target_kpa"].value is None or temperature is None or humidity is None:
        return None
    return round(calculate_vpd(temperature, humidity), 2)


def _vpd_notes(targets: dict[str, EffectiveTarget], stated: float | None, computed: float | None) -> list[TargetNote]:
    """``stated`` is the target the garden or the catalogue names, before a lower computed value replaced it."""
    temperature = targets["temperature_day_c"].value
    if computed is None or stated is None or temperature is None:
        return []
    if round(abs(computed - stated), _DIGITS) <= VPD_MISMATCH_KPA:
        return []
    reachable = stated <= calculate_svp(temperature)
    return [
        TargetNote(
            TargetNoteCode.VPD_MISMATCH,
            "vpd_target_kpa",
            value=stated,
            reference_value=computed,
            matching_humidity_percent=round(target_humidity_for_vpd(temperature, stated)) if reachable else None,
        )
    ]


def _far_notes(own: GardenPhaseTargets | None, catalogue: RequirementProfile | None) -> list[TargetNote]:
    if own is None or catalogue is None:
        return []
    return [
        TargetNote(TargetNoteCode.FAR_FROM_CATALOGUE, name, value=value, reference_value=reference)
        for name in TARGET_FIELDS
        if (value := getattr(own, name)) is not None
        and (reference := getattr(catalogue, name)) is not None
        and _is_far(name, value, reference)
    ]


def _is_far(name: str, value: float, reference: float) -> bool:
    if name in _FAR_BY_RATIO:
        return value > reference * _FAR_RATIO_ABOVE or value < reference * _FAR_RATIO_BELOW
    return round(abs(value - reference), _DIGITS) >= _FAR_DISTANCE[name]


def _night_notes(targets: dict[str, EffectiveTarget], own: GardenPhaseTargets | None) -> list[TargetNote]:
    """Saving refuses such a pair; it appears when the catalogue changed afterwards or two members saved at once."""
    pair = night_cooler_violation(ResolvedPhaseTargets(targets)) if own is not None else None
    if pair is None or pair[0].value is None or pair[1].value is None:
        return []
    return [
        TargetNote(
            TargetNoteCode.NIGHT_NOT_COOLER,
            "temperature_night_c",
            value=pair[1].value,
            reference_value=pair[0].value,
        )
    ]


def _laid_over(catalogue: RequirementProfile, targets: dict[str, EffectiveTarget]) -> RequirementProfile:
    """The catalogue's profile carrying the effective values.

    ``model_copy`` does not validate: a pair that became invalid after it was saved must stay readable.
    """
    update: dict[str, Any] = {name: target.value for name, target in targets.items()}
    hours = targets["photoperiod_hours"]
    _hours, update["photoperiod_source"] = effective_photoperiod(
        hours.value if hours.source is TargetSource.GARDEN else None,
        catalogue.photoperiod_hours,
        catalogue.photoperiod_source,
    )
    return catalogue.model_copy(update=update)
