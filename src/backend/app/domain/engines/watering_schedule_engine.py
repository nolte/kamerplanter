from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.common.enums import ScheduleMode
from app.domain.engines.nutrient_plan_engine import PlanPosition, resolve_plan_entry
from app.domain.engines.phase_role_map import is_rest_phase
from app.domain.engines.watering_task_purity import is_plain_watering
from app.domain.models.nutrient_plan import DeliveryChannel, NutrientPlanPhaseEntry, WateringSchedule


@dataclass(frozen=True)
class AppliedWatering:
    """What a nutrient plan waters today: channels with a schedule of their own, or one schedule for the run."""

    channels: list[DeliveryChannel] = field(default_factory=list)
    schedule: WateringSchedule | None = None
    #: Phase of the entry that applies; empty for a plan without entries.
    phase_name: str = ""
    #: What gives fertilizer today, also where it is dropped because nobody may be fed: channel ids, ``None`` for the
    #: one task of the whole run.
    feeds: frozenset[str | None] = frozenset()

    def task_feeds(
        self,
        channel_id: str | None,
        entries: Sequence[NutrientPlanPhaseEntry],
        plan_schedule: WateringSchedule | None,
    ) -> bool:
        """Whether the task gives fertilizer; one of another phase is judged by all entries, in doubt it does."""
        if channel_id in self._tasks():
            return channel_id in self.feeds
        return not is_plain_watering(channel_id, entries, schedule=plan_schedule)

    def left_to_reminders(self, rest: RunRest) -> set[str]:
        """The plants that keep the care reminders of their phase, because the plan does not water them as intended.

        One feeding task is enough: a rare flush beside it does not replace the water the plant misses.
        """
        return set(rest.left_out(feeds=bool(self.feeds)))

    def _tasks(self) -> set[str | None]:
        whole_run: set[str | None] = {None} if self.schedule is not None else set()
        return whole_run | {channel.channel_id for channel in self.channels}


@dataclass(frozen=True)
class RunRest:
    """The plants of a run its plan must not serve as usual, by the rule of their care reminders (REQ-022).

    Both maps lead from the plant key to the name a user knows the plant by.
    """

    #: Get no water: phase and winter care silence the watering.
    dry: Mapping[str, str] = field(default_factory=dict)
    #: Every plant in the phase that selects the plan entry rests dry: the plan waters nobody today.
    stops_the_plan: bool = False
    #: Get water, but no fertilizer: the phase silences the fertilizing.
    unfed: Mapping[str, str] = field(default_factory=dict)
    #: No plant in a phase may be fed: the plan gives no fertilizer today.
    nobody_to_feed: bool = False

    def left_out(self, *, feeds: bool) -> Mapping[str, str]:
        """The plants a task does not serve: those at dry rest and, if it gives fertilizer, those without any."""
        return {**self.dry, **self.unfed} if feeds else self.dry


def applied_watering(
    entries: Sequence[NutrientPlanPhaseEntry],
    position: PlanPosition | None,
    plan_schedule: WateringSchedule | None,
    cycle_restart_from_sequence: int | None,
    *,
    today: date,
    rest: RunRest,
) -> AppliedWatering | None:
    """The watering of the entry that applies today (REQ-004 §4.7, #3450); ``None`` when the plan waters nothing.

    The entry comes from :func:`resolve_plan_entry`, the rule of the dosages. One thing is stricter here: a resting
    plant is not watered by a growing entry that only the week selected. Its care reminders know the winter care.
    Whatever the plan says, it waters nothing while ``rest`` stops it, and it feeds nothing while nobody may be fed.
    """
    if rest.stops_the_plan:
        return None
    if not entries:
        return _for_the_whole_run(plan_schedule, None, rest)
    match = (
        resolve_plan_entry(entries, position, cycle_restart_from_sequence, today=today)
        if position is not None
        else None
    )
    if position is None or match is None:
        return None
    entry = match.entry
    if is_rest_phase(position.phase_name) and match.matched_by == "week" and not is_rest_phase(entry.phase_name):
        return None
    enabled = [channel for channel in entry.delivery_channels if channel.enabled]
    if entry.delivery_channels and not enabled:
        return None
    if scheduled := [channel for channel in enabled if channel.schedule is not None]:
        ids = [channel.channel_id for channel in scheduled]
        feeds = frozenset(name for name in ids if not is_plain_watering(name, [entry], schedule=None))
        if rest.nobody_to_feed:
            scheduled = [channel for channel in scheduled if channel.channel_id not in feeds]
        return AppliedWatering(scheduled, phase_name=entry.phase_name.value, feeds=feeds) if scheduled else None
    return _for_the_whole_run(entry.watering_schedule_override or plan_schedule, entry, rest)


def _for_the_whole_run(
    schedule: WateringSchedule | None, entry: NutrientPlanPhaseEntry | None, rest: RunRest
) -> AppliedWatering | None:
    if schedule is None:
        return None
    feeds = not is_plain_watering(None, [entry] if entry is not None else [], schedule=schedule)
    if feeds and rest.nobody_to_feed:
        return None
    phase_name = entry.phase_name.value if entry is not None else ""
    return AppliedWatering(schedule=schedule, phase_name=phase_name, feeds=frozenset({None}) if feeds else frozenset())


def watering_of_an_unreadable_plan(schedule: WateringSchedule, rest: RunRest) -> AppliedWatering | None:
    """The plan-level schedule for a plan whose entries cannot be read; it counts as feeding."""
    if rest.stops_the_plan or rest.nobody_to_feed:
        return None
    return AppliedWatering(schedule=schedule, feeds=frozenset({None}))


class WateringScheduleEngine:
    """Pure domain logic for watering schedule calculations."""

    @staticmethod
    def is_watering_due(
        schedule: WateringSchedule,
        check_date: date,
        last_watering_date: date | None = None,
    ) -> bool:
        """Check whether watering is due on the given date."""
        if schedule.schedule_mode == ScheduleMode.WEEKDAYS:
            return check_date.weekday() in schedule.weekday_schedule

        # INTERVAL mode
        if schedule.interval_days is None:
            return False
        if last_watering_date is None:
            return True
        days_since = (check_date - last_watering_date).days
        return days_since >= schedule.interval_days

    @staticmethod
    def get_next_watering_dates(
        schedule: WateringSchedule,
        from_date: date,
        days_ahead: int = 14,
        last_watering_date: date | None = None,
    ) -> list[date]:
        """Return upcoming watering dates within the look-ahead window."""
        dates: list[date] = []

        if schedule.schedule_mode == ScheduleMode.WEEKDAYS:
            for offset in range(days_ahead):
                d = from_date + timedelta(days=offset)
                if d.weekday() in schedule.weekday_schedule:
                    dates.append(d)
            return dates

        # INTERVAL mode
        if schedule.interval_days is None:
            return dates
        if last_watering_date is None:
            next_date = from_date
        else:
            days_since = (from_date - last_watering_date).days
            remaining = schedule.interval_days - (days_since % schedule.interval_days)
            if remaining == schedule.interval_days and days_since > 0:
                next_date = from_date
            else:
                next_date = from_date + timedelta(days=remaining)

        # recurrence-owner-ok: `days_ahead` is the look-ahead horizon of this query — it
        # bounds how far the enumeration below runs. The cadence is `interval_days`, one
        # line down; this is the wall it stops at.
        end = from_date + timedelta(days=days_ahead)
        while next_date < end:
            dates.append(next_date)
            next_date += timedelta(days=schedule.interval_days)
        return dates

    @staticmethod
    def get_due_channels(
        entry: NutrientPlanPhaseEntry,
        check_date: date,
        last_dates_per_channel: dict[str, date | None] | None = None,
    ) -> list[DeliveryChannel]:
        """Return channels that are due on check_date.

        Channels with no schedule are always returned (defers to caller).
        Disabled channels are skipped.
        """
        if last_dates_per_channel is None:
            last_dates_per_channel = {}

        channels = entry.delivery_channels
        due: list[DeliveryChannel] = []

        for ch in channels:
            if not ch.enabled:
                continue
            if ch.schedule is None:
                due.append(ch)
                continue
            last_date = last_dates_per_channel.get(ch.channel_id)
            if WateringScheduleEngine.is_watering_due(ch.schedule, check_date, last_date):
                due.append(ch)

        return due

    @staticmethod
    def resolve_dosages_for_run(
        plan_entries: list[dict],
        plants_by_phase: dict[str, list[str]],
    ) -> dict[str, dict]:
        """Map phase → channels + plant_keys from plan entries and plant phases.

        Returns: {phase_name: {"channels": [...], "plant_keys": [...]}}
        """
        result: dict[str, dict] = {}
        for entry in plan_entries:
            phase = entry.get("phase_name", "")
            if phase in plants_by_phase:
                result[phase] = {
                    "channels": entry.get("delivery_channels", []),
                    "plant_keys": plants_by_phase[phase],
                }
        return result
