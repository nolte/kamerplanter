from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.common.enums import ScheduleMode
from app.domain.engines.nutrient_plan_engine import PlanPosition, resolve_plan_entry
from app.domain.engines.phase_role_map import is_rest_phase
from app.domain.models.nutrient_plan import DeliveryChannel, NutrientPlanPhaseEntry, WateringSchedule


@dataclass(frozen=True)
class AppliedWatering:
    """What a nutrient plan waters today: channels with a schedule of their own, or one schedule for the run."""

    channels: list[DeliveryChannel] = field(default_factory=list)
    schedule: WateringSchedule | None = None
    #: Phase of the entry that applies; empty for a plan without entries.
    phase_name: str = ""


@dataclass(frozen=True)
class DryRest:
    """The plants of a run that get no water now: their phase and winter care silence the watering (REQ-022)."""

    #: Plant key -> the name a user knows the plant by.
    plants: Mapping[str, str] = field(default_factory=dict)
    #: Every plant in the phase that selects the plan entry rests dry: the plan waters nobody today.
    stops_the_plan: bool = False


def applied_watering(
    entries: Sequence[NutrientPlanPhaseEntry],
    position: PlanPosition | None,
    plan_schedule: WateringSchedule | None,
    cycle_restart_from_sequence: int | None,
    *,
    today: date,
    dry_rest: DryRest,
) -> AppliedWatering | None:
    """The watering of the entry that applies today (REQ-004 §4.7, #3450); ``None`` when the plan waters nothing.

    The entry comes from :func:`resolve_plan_entry`, the rule of the dosages. One thing is stricter here: a resting
    plant is not watered by a growing entry that only the week selected. Its care reminders know the winter care.
    Whatever the plan says, it waters nothing while ``dry_rest`` stops it.
    """
    if dry_rest.stops_the_plan:
        return None
    if not entries:
        return AppliedWatering(schedule=plan_schedule) if plan_schedule is not None else None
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
        return AppliedWatering(channels=scheduled, phase_name=entry.phase_name.value)
    schedule = entry.watering_schedule_override or plan_schedule
    return AppliedWatering(schedule=schedule, phase_name=entry.phase_name.value) if schedule is not None else None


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
