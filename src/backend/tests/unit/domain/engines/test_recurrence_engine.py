"""Tests for the shared RecurrenceEngine (#510).

Locks the single next-occurrence implementation now reused by both the generic
Task recurrence path (``TaskService.next_occurrence_of``) and the
fixed-interval care path (``CareReminderService.ensure_next_watering_task``).
"""

from datetime import UTC, date, datetime, tzinfo
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest

from app.common.exceptions import RecurrenceRuleRequiredError, ValidationError
from app.domain.engines import recurrence_engine
from app.domain.engines.recurrence_engine import RecurrenceEngine


class TestFixedIntervalRule:
    def test_positive_interval_becomes_daily_rrule(self) -> None:
        assert RecurrenceEngine.fixed_interval_rule(7) == "FREQ=DAILY;INTERVAL=7"

    def test_none_interval_yields_no_rule(self) -> None:
        assert RecurrenceEngine.fixed_interval_rule(None) is None

    def test_non_positive_interval_yields_no_rule(self) -> None:
        assert RecurrenceEngine.fixed_interval_rule(0) is None
        assert RecurrenceEngine.fixed_interval_rule(-3) is None

    def test_a_fraction_of_a_day_becomes_seconds(self) -> None:
        assert RecurrenceEngine.fixed_interval_rule(5.6) == "FREQ=SECONDLY;INTERVAL=483840"
        assert RecurrenceEngine.fixed_interval_rule(7.0) == "FREQ=DAILY;INTERVAL=7"

    def test_less_than_a_second_is_no_rule(self) -> None:
        """``INTERVAL=0`` would never end."""
        assert RecurrenceEngine.fixed_interval_rule(0.000001) is None


class TestWeeklyRule:
    def test_the_weekdays_are_named_once_and_in_order(self) -> None:
        assert RecurrenceEngine.weekly_rule_on([5, 0, 5]) == "FREQ=WEEKLY;BYDAY=MO,SA"

    def test_no_weekday_is_no_rule(self) -> None:
        assert RecurrenceEngine.weekly_rule_on([]) is None


class TestAfterInterval:
    def test_a_date_answers_a_date(self) -> None:
        following = RecurrenceEngine.after_interval(date(2028, 2, 28), 2)
        assert following == date(2028, 3, 1)
        assert not isinstance(following, datetime)

    def test_an_instant_keeps_its_time_of_day(self) -> None:
        start = datetime(2026, 12, 31, 23, 59, 59, 999_999, tzinfo=UTC)
        assert RecurrenceEngine.after_interval(start, 1) == start.replace(year=2027, month=1, day=1)

    def test_it_is_the_rule_of_the_interval(self) -> None:
        start = datetime(2026, 3, 28, 2, 30, tzinfo=UTC)
        rule = RecurrenceEngine.fixed_interval_rule(6)
        assert RecurrenceEngine.after_interval(start, 6) == RecurrenceEngine.next_occurrence(rule, start)

    @pytest.mark.parametrize("days", [1, 6, 7.0, 5.6, 400])
    @pytest.mark.parametrize("zone", [UTC, ZoneInfo("Europe/Berlin"), None])
    def test_a_step_is_the_same_as_the_parsed_rule(self, days: float, zone: tzinfo | None) -> None:
        """Across the change to summer time too: both count on the clock of the instant's own zone."""
        start = datetime(2026, 3, 28, 2, 30, tzinfo=zone)
        rule = RecurrenceEngine.fixed_interval_rule(days)
        assert RecurrenceEngine.after_interval(start, days) == RecurrenceEngine.next_occurrence(rule, start)

    def test_a_step_parses_no_rule(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A year of watering previews takes a step per watering and plant; parsing each cost seconds per tenant."""
        monkeypatch.setattr(recurrence_engine, "rrulestr", MagicMock(side_effect=AssertionError("a rule was parsed")))
        assert RecurrenceEngine.after_interval(date(2026, 1, 1), 6) == date(2026, 1, 7)

    def test_past_the_end_of_the_calendar(self) -> None:
        with pytest.raises(OverflowError):
            RecurrenceEngine.after_interval(date(9999, 12, 30), 7)


class TestOccurrences:
    def test_the_first_day_counts_and_the_end_does_not(self) -> None:
        dates = RecurrenceEngine.occurrences("FREQ=WEEKLY", date(2026, 1, 5), before=date(2026, 1, 19))
        assert dates == [date(2026, 1, 5), date(2026, 1, 12)]

    def test_a_first_day_the_rule_does_not_name_is_left_out(self) -> None:
        rule = RecurrenceEngine.weekly_rule_on([2])
        assert RecurrenceEngine.occurrences(rule, date(2026, 1, 5), before=date(2026, 1, 12)) == [date(2026, 1, 7)]

    def test_no_rule_and_no_window_name_no_date(self) -> None:
        assert RecurrenceEngine.occurrences(None, date(2026, 1, 5), before=date(2026, 2, 5)) == []
        assert RecurrenceEngine.occurrences("FREQ=DAILY", date(2026, 1, 5), before=date(2026, 1, 5)) == []

    @pytest.mark.parametrize("anchor", [date(2025, 12, 29), date(2026, 1, 5), date(2026, 1, 19)])
    def test_the_grid_reaches_both_sides_of_its_anchor(self, anchor: date) -> None:
        dates = RecurrenceEngine.interval_dates(anchor, 7, start=date(2026, 1, 3), before=date(2026, 1, 20))
        assert dates == [date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19)]

    def test_no_interval_names_no_date(self) -> None:
        assert (
            RecurrenceEngine.interval_dates(date(2026, 1, 1), 0, start=date(2026, 1, 1), before=date(2026, 2, 1)) == []
        )


class TestNextOccurrence:
    # Monday, 2026-01-05 at 12:00 UTC — reference point.
    _AFTER = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)

    def test_rrule_daily_advances_one_day(self) -> None:
        assert RecurrenceEngine.next_occurrence("FREQ=DAILY", self._AFTER) == datetime(2026, 1, 6, 12, 0, tzinfo=UTC)

    def test_fixed_interval_rule_advances_by_interval(self) -> None:
        rule = RecurrenceEngine.fixed_interval_rule(7)
        base = datetime(2026, 3, 5, 0, 0, tzinfo=UTC)

        assert RecurrenceEngine.next_occurrence(rule, base) == datetime(2026, 3, 12, 0, 0, tzinfo=UTC)

    def test_rrule_weekly_advances_seven_days(self) -> None:
        assert RecurrenceEngine.next_occurrence("FREQ=WEEKLY", self._AFTER) == datetime(2026, 1, 12, 12, 0, tzinfo=UTC)

    def test_rrule_byday_picks_next_matching_weekday(self) -> None:
        next_dt = RecurrenceEngine.next_occurrence("FREQ=WEEKLY;BYDAY=MO,WE", self._AFTER)

        assert next_dt == datetime(2026, 1, 7, 12, 0, tzinfo=UTC)

    def test_a_cron_string_is_no_longer_advanced(self) -> None:
        """M5 (#2325): the croniter fallback is gone — a stored cron rule cannot exist after v0097."""
        assert RecurrenceEngine.next_occurrence("0 9 * * *", self._AFTER) is None

    def test_empty_rule_returns_none(self) -> None:
        assert RecurrenceEngine.next_occurrence("", self._AFTER) is None

    def test_none_rule_returns_none(self) -> None:
        assert RecurrenceEngine.next_occurrence(None, self._AFTER) is None

    def test_garbage_rule_returns_none(self) -> None:
        assert RecurrenceEngine.next_occurrence("not-a-rule", self._AFTER) is None


class TestRequireRrule:
    """GP-ACC-038: the service boundary refuses anything that is not an RRULE with ``recurrence.rrule_required``."""

    @pytest.mark.parametrize(
        "rule", [None, "", "FREQ=DAILY", "FREQ=WEEKLY;BYDAY=MO;BYHOUR=8;BYMINUTE=0", "FREQ=DAILY;INTERVAL=3"]
    )
    def test_empty_or_rrule_passes_through(self, rule: str | None) -> None:
        assert RecurrenceEngine.require_rrule(rule) == rule

    @pytest.mark.parametrize("rule", ["0 8 * * 1", "*/15 * * * *", "weekly", "not-a-rule"])
    def test_cron_or_garbage_is_refused_with_the_code(self, rule: str) -> None:
        with pytest.raises(RecurrenceRuleRequiredError) as excinfo:
            RecurrenceEngine.require_rrule(rule)

        assert excinfo.value.status_code == 422
        assert excinfo.value.error_code == "recurrence.rrule_required"
        assert isinstance(excinfo.value, ValidationError), "existing handlers keep catching it"
