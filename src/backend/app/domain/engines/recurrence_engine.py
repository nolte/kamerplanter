from collections.abc import Collection
from datetime import date, datetime, timedelta
from typing import cast

import structlog
from dateutil.rrule import rrulestr

from app.common.exceptions import RecurrenceRuleRequiredError

logger = structlog.get_logger(__name__)

#: The RRULE names of ``date.weekday()`` 0-6.
_WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


class RecurrenceEngine:
    """Single source of truth for turning a recurrence cadence into the next date.

    Pure domain logic (no I/O). Every path with a cadence asks here: recurring tasks, care
    reminders, inspections, tank maintenance, succession sowing, watering plans and their
    forecast (ADR-008 boundary 1, F-7). The domain engines stay the *interval authority*
    ("every 6 days"); this engine expresses the interval as a rule and says which day that is.

    * :meth:`next_occurrence` - the next date of a stored rule.
    * :meth:`after_interval` - the date one interval after a given one, for a date or an instant.
    * :meth:`occurrences` / :meth:`interval_dates` - every date of a window, its first day included.

    ``scripts/check_recurrence_boundary.py`` refuses a cadence advanced anywhere else.

    The only recurrence format is an RFC 5545 RRULE (ADR-008, REQ-006 v3.5). The
    croniter fallback that once tolerated legacy cron strings is gone: migration M5
    (v0097, #2325) converted every stored cron rule, and the service boundary
    refuses a new one with ``recurrence.rrule_required`` (:meth:`require_rrule`).
    """

    @staticmethod
    def fixed_interval_rule(interval_days: float | None) -> str | None:
        """Express a fixed day interval as the canonical iCal RRULE.

        ``FREQ=DAILY;INTERVAL=n`` is the same token the generic recurrence path
        consumes, so a care reminder that recurs "every n days" is advanced by the
        exact same machinery as a hand-authored recurring task. A fraction of a day (a
        scaled inspection interval) becomes ``FREQ=SECONDLY``, because ``INTERVAL`` is a
        whole number. Returns ``None`` for a missing or non-positive interval (no
        meaningful recurrence).
        """
        if interval_days is None or interval_days <= 0:
            return None
        if interval_days == int(interval_days):
            return f"FREQ=DAILY;INTERVAL={int(interval_days)}"
        seconds = timedelta(days=interval_days) // timedelta(seconds=1)
        return f"FREQ=SECONDLY;INTERVAL={seconds}" if seconds else None

    @staticmethod
    def weekly_rule_on(weekdays: Collection[int]) -> str | None:
        """Express "every week on these days" (``date.weekday()`` numbers) as an RRULE; ``None`` without a day."""
        if not weekdays:
            return None
        return f"FREQ=WEEKLY;BYDAY={','.join(_WEEKDAYS[day] for day in sorted(set(weekdays)))}"

    @staticmethod
    def yearly_rule_on(day: date) -> str:
        """Express "every year on this calendar day" as the canonical iCal RRULE (REQ-053 GP-FR-087).

        The month and the day are pinned, so a task completed late still falls due on the same day next year
        instead of drifting with its completion. 29 February is pinned to the 28th: as ``BYMONTHDAY=29`` the rule
        would skip three years out of four.
        """
        month_day = min(day.day, 28) if day.month == 2 else day.day
        return f"FREQ=YEARLY;BYMONTH={day.month};BYMONTHDAY={month_day}"

    @staticmethod
    def parses_as_rrule(rule: str) -> bool:
        """Whether ``dateutil.rrule`` accepts ``rule`` as an RRULE (a cron string never does)."""
        try:
            rrulestr(rule, dtstart=datetime(2000, 1, 1))
        except (ValueError, TypeError) as exc:  # noqa: F841 — parens kept vs ruff-format tuple strip
            return False
        return True

    @classmethod
    def require_rrule(cls, rule: str | None) -> str | None:
        """Return ``rule`` when it is empty or a parseable RRULE; refuse anything else (GP-ACC-038).

        Raises :class:`RecurrenceRuleRequiredError` (422, ``recurrence.rrule_required``)
        for a cron expression or any other unparseable string. Called where a rule
        is persisted — the task create and update paths — so no new non-RRULE rule
        reaches storage after M5.
        """
        if not rule:
            return rule
        if not cls.parses_as_rrule(rule):
            raise RecurrenceRuleRequiredError(rule)
        return rule

    @staticmethod
    def next_occurrence(rule: str | None, after: datetime) -> datetime | None:
        """Return the next occurrence of a recurrence rule strictly after ``after``.

        The canonical recurrence format is an iCal RRULE string as emitted by the
        frontend (e.g. ``FREQ=DAILY``, ``FREQ=WEEKLY;INTERVAL=2``,
        ``FREQ=WEEKLY;BYDAY=MO,WE``), parsed via ``dateutil.rrule``. This aligns
        with the REQ-015 iCal token so a single format spans task recurrence and
        calendar export. An empty or unparseable rule yields ``None`` — a stored
        rule that is not an RRULE cannot exist after M5, and a reader never guesses.
        """
        if not rule:
            return None

        # dtstart=after makes the rule relative to "now"; inc=False returns the
        # first occurrence *after* it.
        try:
            rule_set = rrulestr(rule, dtstart=after)
        except (ValueError, TypeError) as exc:  # noqa: F841 — parens kept vs ruff-format tuple strip
            # A stored non-RRULE rule means M5 (v0097) refused or has not run; say so
            # instead of silently ending the recurrence.
            logger.warning("recurrence_rule_unparseable", rule=rule)
            return None
        return cast("datetime | None", rule_set.after(after, inc=False))

    @classmethod
    def after_interval[Moment: date](cls, start: Moment, interval_days: float) -> Moment:
        """The date *interval_days* after *start*; a date answers a date, an instant an instant.

        The time of day and the time zone of an instant stay, down to the microsecond an RRULE does not carry.
        An interval that is no cadence (zero or less, possible in old documents only) shifts by that many days.

        Raises:
            OverflowError: the result is later than the calendar reaches.
        """
        rule = cls.fixed_interval_rule(interval_days)
        if rule is None:
            return start + timedelta(days=interval_days)
        if not isinstance(start, datetime):
            return cast("Moment", cls.after_interval(_midnight(start), interval_days).date())
        following = cls.next_occurrence(rule, start)
        if following is None:
            raise OverflowError("date value out of range")
        below_a_second = timedelta(microseconds=start.microsecond + timedelta(days=interval_days).microseconds)
        return cast("Moment", following.replace(microsecond=0) + below_a_second)

    @staticmethod
    def occurrences(rule: str | None, start: date, *, before: date) -> list[date]:
        """Every date of *rule* from *start* on, *start* itself included when the rule names it, up to *before*."""
        if not rule or before <= start:
            return []
        dates = []
        for moment in rrulestr(rule, dtstart=_midnight(start)):
            if moment.date() >= before:
                break
            dates.append(moment.date())
        return dates

    @classmethod
    def interval_dates(cls, anchor: date, interval_days: int, *, start: date, before: date) -> list[date]:
        """Every date in *start* .. *before* (exclusive) that lies whole intervals away from *anchor*.

        The anchor may lie on either side of the window; the days in between are not walked.
        """
        rule = cls.fixed_interval_rule(interval_days)
        if rule is None:
            return []
        into_the_interval = (start - anchor).days % interval_days
        first = start if into_the_interval == 0 else start + timedelta(days=interval_days - into_the_interval)
        return cls.occurrences(rule, first, before=before)


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day)
