"""Which source decides the watering interval of a plant (REQ-022 "Vorrang des Gießintervalls", #3465).

The one owner of the order: set by the user, learned, species or cultivar, phase, general template. Reminder, task,
dashboard, forecast and calendar all ask here. The seasonal factor and the winter care are applied to the result by
``care_reminder_engine.watering_interval_days``; whether a phase waters at all is ``silenced_reminder_types``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal, NamedTuple

from app.common.enums import CareStyleType
from app.domain.engines.phase_role_map import ec_phase, is_rest_phase
from app.domain.models.care_reminder import CareProfile

#: The intervals ``species.yaml`` ``default_phases`` gives every species without growth phases of its own. A growth
#: phase that still holds one says nothing about its species. ``test_watering_interval_resolver`` keeps both equal.
DEFAULT_PHASE_INTERVALS: Mapping[str, int] = {
    "seedling": 2,
    "vegetative": 3,
    "flowering": 2,
    "flushing": 1,
    "ripening": 2,
}

#: The coarse kind of the phases that show a plant's ordinary rhythm.
_ORDINARY = "vegetative"

#: Styles whose template is not shortened by a shared phase (operator decision 2026-12-30): without a value of its own
#: such a plant gets the longer of the two.
_DRY_STYLES = frozenset({CareStyleType.SUCCULENT, CareStyleType.CACTUS})

#: ``custom`` says nothing about the plant, which may well be a cactus: its template is not shortened either.
_TEMPLATE_AT_LEAST = _DRY_STYLES | {CareStyleType.CUSTOM}

#: Which source decided. ``unknown``: a stored value from before the origin was recorded that waters less often.
type IntervalSource = Literal["rest", "user", "learned", "species", "phase", "template", "unknown"]


class WateringInterval(NamedTuple):
    """An interval in days and where it comes from."""

    days: int
    source: IntervalSource


#: ``(phase name, watering interval)`` of a growth phase of the species' own lifecycle.
type OwnPhase = tuple[str, int | None]


@dataclass(frozen=True)
class PhaseWatering:
    """What the plant's phase and species say about the interval."""

    phase_name: str | None = None
    #: The value of the cultivar or species for this phase.
    species_days: int | None = None
    #: The value of the phase itself, shared by every species that runs through it.
    phase_days: int | None = None
    #: The general value of the cultivar's or species' watering guide, whatever the phase.
    guide_days: int | None = None


NO_PHASE = PhaseWatering()


def phase_watering(
    phase_name: str | None,
    phase_days: int | None,
    *,
    is_species_phase: bool = False,
    own_phases: Iterable[OwnPhase] = (),
    cultivar_overrides: Mapping[str, int] | None = None,
    guide_days: int | None = None,
) -> PhaseWatering:
    """Sort the values known for a phase into those of the species and the shared one.

    ``is_species_phase``: the phase is defined for this species alone, so its value is a species value.

    A rest phase takes only the cultivar's value: its interval already describes the rest, and the value of a growing
    phase must not shorten it.
    """
    name = phase_name or ""
    species_days = (cultivar_overrides or {}).get(name)
    if not is_rest_phase(name):
        species_days = species_days or (phase_days if is_species_phase else None) or _own_days(name, own_phases)
    return PhaseWatering(phase_name, species_days=species_days, phase_days=phase_days, guide_days=guide_days)


def _own_days(phase_name: str, own_phases: Iterable[OwnPhase]) -> int | None:
    """The interval the species' own lifecycle gives for a phase that is no rest, ``None`` when it gives none.

    A sequence often names the phase differently (``active_growth`` for the species' ``vegetative``): then the phases
    of the same coarse kind answer, and where the lifecycle has none of that kind, its vegetative ones do - they are
    the plant's ordinary rhythm. Of several candidates the longest interval counts: too much water does more harm than
    too little.
    """
    growing = [(name, days) for name, days in own_phases if days and not is_rest_phase(name)]
    candidates = [phase for phase in growing if phase[0] == phase_name]
    for kind in (ec_phase(phase_name) if phase_name else _ORDINARY, _ORDINARY):
        candidates = candidates or [phase for phase in growing if ec_phase(phase[0]) == kind]
    return max((days for name, days in candidates if DEFAULT_PHASE_INTERVALS.get(name) != days), default=None)


def rest_interval(phase: PhaseWatering) -> int | None:
    """The interval of a rest phase, which goes before every other source; ``None`` outside a rest or without one."""
    return (phase.species_days or phase.phase_days) if is_rest_phase(phase.phase_name or "") else None


def _template_days(profile: CareProfile) -> int:
    """The general template of the profile, at least the one of its care style.

    The stored value may still be the template of another style: the one of the family, from before the user changed the
    style. The longer of the two counts, for a dry style also where the origin of the stored value is not known.
    """
    # Imported here: the engine module imports this one.
    from app.domain.engines.care_reminder_engine import CARE_STYLE_PRESETS

    stored, style = profile.watering_interval_days, profile.care_style
    if style == CareStyleType.CUSTOM or not (profile.watering_interval_source == "template" or style in _DRY_STYLES):
        return stored
    return max(stored, CARE_STYLE_PRESETS[style]["watering_interval_days"])


def _unlearned(profile: CareProfile, phase: PhaseWatering) -> WateringInterval:
    stored, stored_source = profile.watering_interval_days, profile.watering_interval_source
    if (rest := rest_interval(phase)) is not None:
        return WateringInterval(rest, "rest")
    if stored_source == "user":
        return WateringInterval(stored, "user")
    species = phase.species_days or phase.guide_days or (stored if stored_source == "species" else None)
    if species:
        generated = WateringInterval(species, "species")
    else:
        template = _template_days(profile)
        if phase.phase_days and not (profile.care_style in _TEMPLATE_AT_LEAST and template > phase.phase_days):
            generated = WateringInterval(phase.phase_days, "phase")
        else:
            generated = WateringInterval(template, "template")
    # Nobody can say any more whether a person chose the stored value: take the one that waters less often.
    if stored_source is None and stored > generated.days:
        return WateringInterval(stored, "unknown")
    return generated


def unlearned_interval(profile: CareProfile, phase: PhaseWatering = NO_PHASE) -> int:
    """The interval without the learned one: the base adaptive learning starts from."""
    return _unlearned(profile, phase).days


def decide_watering_interval(profile: CareProfile, phase: PhaseWatering = NO_PHASE) -> WateringInterval:
    """The interval before season and winter care, from the first source that has a value, and that source."""
    base = _unlearned(profile, phase)
    learned, learned_base = profile.watering_interval_learned, profile.watering_interval_learned_base
    if not learned or base.source in ("user", "rest"):
        return base
    # Learned before the base was recorded, possibly from reminders that came too early (#3465): only if not shorter.
    counts = learned > base.days if learned_base is None else learned_base == base.days
    return WateringInterval(learned, "learned") if counts else base


def resolve_watering_interval(profile: CareProfile, phase: PhaseWatering = NO_PHASE) -> int:
    """The days of :func:`decide_watering_interval`."""
    return decide_watering_interval(profile, phase).days
