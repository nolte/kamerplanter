"""F-30 — whether and to which day the soil-water balance moves an open watering reminder (REQ-037 §3.4).

Pure rules over one task and today's demand records of the runs its plant stands in. The records' ``deferral_*``
fields hold the balance computed **without forecast rain** (``compute_irrigation_demand``), so a forecast never
reaches a decision made here:

* demand today → a task that is not deferred stays as it is; a deferred one is due again today;
* no demand → the task moves to the first day of the look-ahead with demand, or to tomorrow when there is none
  (no store at the location, or no such day within the horizon);
* never earlier than the due date before the first deferral.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from app.domain.models.irrigation_demand import IrrigationDemand
from app.domain.models.task import Task, WateringDeferral


@dataclass(frozen=True, slots=True)
class DeferralDecision:
    """The due date and the deferral state a task gets."""

    due_date: datetime
    deferral: WateringDeferral


def _on_day(day: date, original: datetime) -> datetime:
    """*day* at the UTC time of day of *original*: a watering-plan task keeps its preferred time."""
    moment = original.replace(tzinfo=UTC) if original.tzinfo is None else original.astimezone(UTC)
    return datetime.combine(day, moment.time(), tzinfo=UTC)


def _utc_day(moment: datetime) -> date:
    """The UTC calendar day of a stored due date; one stored without an offset is read as UTC."""
    return moment.date() if moment.tzinfo is None else moment.astimezone(UTC).date()


def _usable(demands: Sequence[IrrigationDemand], today: date) -> list[IrrigationDemand]:
    """Today's own records that carry the computation without a forecast — an older one says nothing about today."""
    return [
        demand
        for demand in demands
        if demand.demand_date == today and not demand.is_lookahead and demand.deferral_net_demand_mm is not None
    ]


def is_covered_today(demands: Sequence[IrrigationDemand], *, today: date) -> bool:
    """Whether today's records say that the soil needs no water; without a usable record nothing is said."""
    usable = _usable(demands, today)
    return bool(usable) and not any((demand.deferral_net_demand_mm or 0.0) > 0 for demand in usable)


def _rain_note(demand: IrrigationDemand, current: WateringDeferral | None) -> tuple[float | None, date | None]:
    """The amount and day the note names: the credited measured rain of yesterday and today, on its latest day.

    Rain that is older than those two days but still in the store keeps the note it already has, so a deferral over
    several days does not lose its reason halfway. In the fallback nothing is stored, so nothing is kept.
    """
    rain = [item for item in demand.deferral_rain_inputs if item.credited and item.amount_mm > 0]
    if rain:
        return round(sum(item.amount_mm for item in rain), 1) or None, max(item.day for item in rain)
    if current is not None and demand.balance_tier != "fallback":
        return current.rain_mm, current.rain_day
    return None, None


def decide_deferral(task: Task, demands: Sequence[IrrigationDemand], *, today: date) -> DeferralDecision | None:
    """What today's balance does with the open watering reminder or plan task *task*; ``None`` leaves it untouched.

    Args:
        task: An open watering reminder that is due by *today* or already deferred.
        demands: The demand records of the runs the plant stands in, or of the run a plan task belongs to.
            A plant in several runs is deferred only when none of them shows demand, and to the earliest of their days.
        today: The balance day (UTC), which is also the day a restore protects.
    """
    usable = _usable(demands, today)
    if task.due_date is None or not usable or task.deferral_restored_on == today:
        return None
    current = task.watering_deferral
    original = current.original_due_date if current is not None else task.due_date

    if not is_covered_today(demands, today=today):
        if current is None:
            return None
        target, deferral = today, current
    else:
        following_day = today + timedelta(days=1)
        target, deciding = min(
            ((demand.deferral_first_demand_date or following_day, demand) for demand in usable),
            key=lambda pair: pair[0],
        )
        rain_mm, rain_day = _rain_note(deciding, current)
        deferral = WateringDeferral(
            original_due_date=original, rain_mm=rain_mm, rain_day=rain_day if rain_mm is not None else None
        )

    due_date = _on_day(target, original) if target > _utc_day(original) else original
    if _utc_day(due_date) == _utc_day(task.due_date) and deferral == current:
        return None
    if target == today and _utc_day(task.due_date) <= today:
        return None  # already due: demand today changes nothing about it
    return DeferralDecision(due_date=due_date, deferral=deferral)
