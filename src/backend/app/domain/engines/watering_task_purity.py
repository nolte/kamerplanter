"""F-30 acceptance-8 — whether a task from a run's watering plan is a plain water application (REQ-037 §3.4).

The generator marks every such task ``FEEDING`` (``app.tasks.watering_tasks``), so the category says nothing. The run's
nutrient plan decides, and what the dosing engine would put into the water counts, not a label: a channel without
dosages of its own still gets CalMag automatically when its phase entry has an EC target and a calcium or magnesium
target, and is a fertilizer application then (operator decision 2026-12-26, #3266).

The rule is stricter than the engine where the plan is unfinished: a phase entry with a nutrient target and no recipe
yet (no enabled channel with a dosage) is meant to feed, although nothing would be dosed today. It is never laxer.

A task can outlast a change of phase, so **every** phase entry of the plan is asked. In doubt a task is a
fertilizer application: it stays due. A phase entry that does not carry the channel says nothing about it: the
dosing engine then answers with **another** channel's recipe and names that channel, it does not feed this one.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from app.common.enums import ApplicationMethod
from app.domain.engines.dosage_calculation_engine import DosageCalculationEngine
from app.domain.models.nutrient_plan import DeliveryChannel, NutrientPlanPhaseEntry, WateringSchedule
from app.domain.models.task import Task

#: Applications that rain does not replace, whatever they carry.
_NEVER_PLAIN_WATER = frozenset({ApplicationMethod.TOP_DRESS, ApplicationMethod.FOLIAR})

#: Every nutrient amount a phase entry can ask for (Ca, Mg, S and the micronutrients), read off the model, so a
#: nutrient added there counts here as well.
_NUTRIENT_PPM_FIELDS = tuple(name for name in NutrientPlanPhaseEntry.model_fields if name.endswith("_ppm"))

_DATE_LENGTH = len("2026-01-01")


def plan_task_channel(task: Task) -> tuple[bool, str | None]:
    """``(is a watering-plan task, its channel)`` from the name the generator gave it.

    ``watering:{run}:{date}`` has no channel (``None``), ``watering:{run}:{channel}:{date}`` names it; a channel id
    may itself contain colons.
    """
    prefix = f"watering:{task.planting_run_key}:"
    if not task.planting_run_key or not task.name.startswith(prefix):
        return False, None
    rest = task.name[len(prefix) :]
    channel, day = rest[:-_DATE_LENGTH], rest[-_DATE_LENGTH:]
    try:
        date.fromisoformat(day)
    except ValueError:
        return False, None
    if not channel:
        return True, None
    return (True, channel[:-1]) if len(channel) > 1 and channel.endswith(":") else (False, None)


def plan_task_name_for_run(name: str, run_key: str, new_run_key: str) -> str:
    """The generator's task *name* with *run_key* replaced: a restored garden's runs have new keys (F-61)."""
    prefix = f"watering:{run_key}:"
    return f"watering:{new_run_key}:{name[len(prefix) :]}" if name.startswith(prefix) else name


def plan_task_day(task: Task) -> date | None:
    """The day the generator made a watering-plan task for; its due date moves with a deferral, its name does not."""
    return date.fromisoformat(task.name[-_DATE_LENGTH:]) if plan_task_channel(task)[0] else None


def applications_of_the_same_kind(method: ApplicationMethod) -> list[ApplicationMethod]:
    """The applications that answer a task for ``method``: any watering a watering, others only themselves."""
    if method in _NEVER_PLAIN_WATER:
        return [method]
    return [other for other in ApplicationMethod if other not in _NEVER_PLAIN_WATER]


def channels_of_another_kind(entries: Sequence[NutrientPlanPhaseEntry], method: ApplicationMethod) -> set[str]:
    """The channels of the plan that never apply what ``method`` does: a leaf spray for a watering."""
    same_kind = applications_of_the_same_kind(method)
    channels = [channel for entry in entries for channel in entry.delivery_channels]
    return {c.channel_id for c in channels} - {c.channel_id for c in channels if c.application_method in same_kind}


def is_plain_watering(
    channel_id: str | None, entries: Sequence[NutrientPlanPhaseEntry], *, schedule: WateringSchedule | None
) -> bool:
    """Whether no phase entry of the plan gives this task any fertilizer.

    Args:
        channel_id: The channel of the task; ``None`` for the one task of a whole run.
        entries: All phase entries of the run's plan.
        schedule: The plan-level schedule, which the task of a whole run follows unless its entry overrides it.
    """
    if channel_id is None:
        schedules = [schedule, *(entry.watering_schedule_override for entry in entries)]
        if any(s is not None and s.application_method in _NEVER_PLAIN_WATER for s in schedules):
            return False
        return not any(_entry_feeds(entry) for entry in entries)
    carrying = [
        (entry, channel) for entry in entries for channel in entry.delivery_channels if channel.channel_id == channel_id
    ]
    # A channel the plan does not carry (any more) cannot be judged.
    return bool(carrying) and not any(_channel_feeds(entry, channel) for entry, channel in carrying)


def _has_nutrient_target(entry: NutrientPlanPhaseEntry) -> bool:
    return (
        any(share > 0 for share in entry.npk_ratio)
        or (entry.target_ec_ms or 0.0) > 0
        or (entry.reference_ec_ms or 0.0) > 0
        or any((getattr(entry, name) or 0.0) > 0 for name in _NUTRIENT_PPM_FIELDS)
    )


def _recipe_is_missing(entry: NutrientPlanPhaseEntry) -> bool:
    """The entry asks for nutrients, but no enabled channel says yet which one brings them: it may be any."""
    return _has_nutrient_target(entry) and not any(
        channel.enabled and channel.fertilizer_dosages for channel in entry.delivery_channels
    )


def _entry_feeds(entry: NutrientPlanPhaseEntry) -> bool:
    return _has_nutrient_target(entry) or any(_channel_feeds(entry, channel) for channel in entry.delivery_channels)


def _channel_feeds(entry: NutrientPlanPhaseEntry, channel: DeliveryChannel) -> bool:
    return (
        channel.application_method in _NEVER_PLAIN_WATER
        or (channel.target_ec_ms or 0.0) > 0
        or _recipe_is_missing(entry)
        or DosageCalculationEngine().may_dose(entry, channel)
    )
