"""When the harvest of a plant is expected to open - the one owner of that date (#3433).

A pure function of the phase the plant is in, the day it entered it and the effective phases of its species (the
sequence's entries with the species' own durations, #3402). The plan it follows is the one REQ-003 states: every phase
ahead is changed on its due day. So the date is the first day of the projected bar of the harvest phase in the
calendar, plus the species' ``harvest_from_day``. It does not move while a phase overruns, because nothing changes a
phase on its own: a date in the past with :attr:`ExpectedHarvest.is_open` ``False`` means the phase change is due.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any, NamedTuple

from app.domain.engines.phase_entry_overrides import harvest_opens_on


class ExpectedHarvest(NamedTuple):
    """The day harvest opens and whether the plant has reached it."""

    on: date
    #: The plant stands in a phase whose harvest has opened. ``False`` while the day or the harvest phase lies ahead.
    is_open: bool


def expected_harvest_in_sequence(
    phases: Sequence[dict[str, Any]],
    *,
    phase_key: str | None,
    phase_name: str,
    phase_started_on: date | None,
    planted_on: date | None,
    today: date,
) -> ExpectedHarvest | None:
    """The harvest of a plant on a phase sequence; ``None`` when none lies ahead or the plant's position is unknown.

    ``phases`` are the species' effective phases as ``PhaseService`` resolves them. The plant's phase is found by its
    key, else by its name (a plant from before its species was bound carries a key of the old model). A plant without a
    phase starts with the first one on the day it was planted; a phase without a recorded start counts from that day
    too, as in the garden plan (``visual_state_of``). One off the linear path (premature bolting, REQ-003 E6)
    has no harvest ahead, even where the path has a planned phase of the same name.
    """
    path = sorted((p for p in phases if not p["is_off_path"]), key=lambda p: p["sequence_order"])
    if phase_key is None:
        index: int | None = 0 if path else None
    elif any(p["key"] == phase_key for p in phases):
        index = next((i for i, p in enumerate(path) if p["key"] == phase_key), None)
    else:
        index = next((i for i, p in enumerate(path) if phase_name and p["name"] == phase_name), None)
    starts = phase_started_on or planted_on
    if index is None or starts is None:
        return None
    for position, phase in enumerate(path[index:]):
        opens = harvest_opens_on(starts, phase["allows_harvest"], phase["harvest_from_day"])
        if opens is not None:
            return ExpectedHarvest(opens, is_open=position == 0 and phase_key is not None and today >= opens)
        starts += timedelta(days=phase["typical_duration_days"])
    return None


def expected_harvest_in_growth_phases(
    phases: Sequence[dict[str, Any]],
    *,
    phase_key: str | None,
    phase_started_on: date | None,
    planted_on: date | None,
) -> ExpectedHarvest | None:
    """The harvest of a plant whose species has no phase sequence.

    Planting day plus the length of all its phases; once the plant stands in a phase that allows harvest, the harvest
    is open since the day it entered it.
    """
    if any(p["key"] == phase_key and p["allows_harvest"] for p in phases):
        opened = phase_started_on or planted_on
        return ExpectedHarvest(opened, is_open=True) if opened else None
    total = sum(p["typical_duration_days"] for p in phases)
    if planted_on is None or not total or not any(p["allows_harvest"] for p in phases):
        return None
    return ExpectedHarvest(planted_on + timedelta(days=total), is_open=False)
