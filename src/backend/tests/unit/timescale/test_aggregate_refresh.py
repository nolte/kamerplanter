"""#3172 -- a continuous-aggregate refresh never reaches beyond the retention of its source level."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest

from app.data_access.timescale import aggregate_refresh
from app.data_access.timescale.aggregate_refresh import (
    HOURLY_RETENTION,
    RAW_RETENTION,
    RefreshWindow,
    bounded_refresh_window,
    earliest_safe_start,
    refresh_aggregate_bounded,
)
from app.data_access.timescale.observation_repository import AGGREGATE_VIEWS

NOW = datetime(2026, 12, 5, 10, 17, 42, tzinfo=UTC)
_MIGRATIONS = Path(aggregate_refresh.__file__).parent / "migrations"


class TestEarliestSafeStart:
    def test_hourly_starts_at_the_first_full_hour_after_the_raw_cutoff(self) -> None:
        start = earliest_safe_start("sensor_hourly", now=NOW)

        assert start == datetime(2026, 9, 6, 11, 0, tzinfo=UTC)
        assert start >= NOW - RAW_RETENTION
        assert start - (NOW - RAW_RETENTION) < timedelta(hours=1)

    def test_daily_starts_at_the_first_full_day_after_the_hourly_cutoff(self) -> None:
        start = earliest_safe_start("sensor_daily", now=NOW)

        assert start == datetime(2024, 12, 6, 0, 0, tzinfo=UTC)
        assert start >= NOW - HOURLY_RETENTION

    def test_an_aligned_cutoff_is_kept(self) -> None:
        now = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)

        assert earliest_safe_start("sensor_hourly", now=now) == now - RAW_RETENTION

    def test_a_non_utc_now_is_aligned_in_utc(self) -> None:
        cet = datetime(2026, 12, 5, 11, 17, 42, tzinfo=UTC).astimezone(ZoneInfo("Europe/Berlin"))

        assert earliest_safe_start("sensor_daily", now=cet) == datetime(2024, 12, 6, 0, 0, tzinfo=UTC)

    def test_unknown_view_is_refused(self) -> None:
        with pytest.raises(ValueError, match="not a continuous aggregate"):
            earliest_safe_start("sensor_readings", now=NOW)

    def test_naive_now_is_refused(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            earliest_safe_start("sensor_hourly", now=datetime(2026, 12, 5, 10, 0))  # noqa: DTZ001


class TestBoundedRefreshWindow:
    def test_a_window_inside_the_retention_is_unchanged(self) -> None:
        start, end = NOW - timedelta(days=10), NOW - timedelta(days=9)

        assert bounded_refresh_window("sensor_hourly", start, end, now=NOW) == RefreshWindow(
            "sensor_hourly", start, end
        )

    def test_a_start_before_the_raw_retention_is_moved_forward(self) -> None:
        window = bounded_refresh_window("sensor_hourly", NOW - timedelta(days=200), NOW - timedelta(days=1), now=NOW)

        assert window is not None
        assert window.start == earliest_safe_start("sensor_hourly", now=NOW)
        assert window.end == NOW - timedelta(days=1)

    def test_a_daily_window_is_bounded_by_the_hourly_retention_not_the_raw_one(self) -> None:
        start = NOW - timedelta(days=400)
        window = bounded_refresh_window("sensor_daily", start, NOW - timedelta(days=300), now=NOW)

        assert window == RefreshWindow("sensor_daily", start, NOW - timedelta(days=300))

    def test_a_daily_start_before_the_hourly_retention_is_moved_forward(self) -> None:
        window = bounded_refresh_window("sensor_daily", NOW - timedelta(days=4000), NOW, now=NOW)

        assert window is not None
        assert window.start == earliest_safe_start("sensor_daily", now=NOW)

    def test_a_window_entirely_before_the_retention_is_dropped(self) -> None:
        assert (
            bounded_refresh_window("sensor_hourly", NOW - timedelta(days=200), NOW - timedelta(days=100), now=NOW)
            is None
        )

    def test_a_window_ending_at_the_safe_start_is_dropped(self) -> None:
        safe = earliest_safe_start("sensor_hourly", now=NOW)

        assert bounded_refresh_window("sensor_hourly", safe - timedelta(days=1), safe, now=NOW) is None

    @pytest.mark.parametrize(
        ("start", "end"),
        [(None, NOW), (NOW - timedelta(days=1), None), (None, None)],
    )
    def test_an_open_bound_is_refused(self, start: datetime | None, end: datetime | None) -> None:
        with pytest.raises(ValueError, match="closed window"):
            bounded_refresh_window("sensor_hourly", start, end, now=NOW)  # type: ignore[arg-type]

    def test_a_reversed_window_is_refused(self) -> None:
        with pytest.raises(ValueError, match="empty or reversed"):
            bounded_refresh_window("sensor_hourly", NOW, NOW - timedelta(hours=1), now=NOW)

    def test_a_naive_bound_is_refused(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            bounded_refresh_window(
                "sensor_hourly",
                datetime(2026, 12, 1),  # noqa: DTZ001
                NOW,
                now=NOW,
            )

    def test_every_aggregate_of_the_migrations_has_a_bound(self) -> None:
        for view in AGGREGATE_VIEWS:
            assert earliest_safe_start(view, now=NOW) <= NOW


class TestRefreshAggregateBounded:
    def test_calls_the_procedure_with_the_clamped_window(self) -> None:
        conn = MagicMock()

        window = refresh_aggregate_bounded(conn, "sensor_hourly", NOW - timedelta(days=365), NOW, now=NOW)

        assert window is not None
        conn.execute.assert_called_once()
        query, params = conn.execute.call_args.args
        assert "refresh_continuous_aggregate" in query
        assert params == {"view": "sensor_hourly", "start": window.start, "end": NOW}
        assert params["start"] >= NOW - RAW_RETENTION

    def test_a_window_beyond_the_retention_issues_no_call(self) -> None:
        conn = MagicMock()

        assert (
            refresh_aggregate_bounded(
                conn, "sensor_hourly", NOW - timedelta(days=300), NOW - timedelta(days=200), now=NOW
            )
            is None
        )
        conn.execute.assert_not_called()

    def test_an_open_start_issues_no_call(self) -> None:
        conn = MagicMock()

        with pytest.raises(ValueError, match="closed window"):
            refresh_aggregate_bounded(conn, "sensor_hourly", None, NOW, now=NOW)  # type: ignore[arg-type]
        conn.execute.assert_not_called()

    def test_now_defaults_to_the_current_time(self) -> None:
        conn = MagicMock()
        real_now = datetime.now(UTC)

        window = refresh_aggregate_bounded(conn, "sensor_hourly", real_now - timedelta(days=365), real_now)

        assert window is not None
        assert window.start >= real_now - RAW_RETENTION


def _retention_intervals() -> dict[str, str]:
    """``{relation: interval}`` of every ``add_retention_policy`` in the migrations, comments stripped."""
    found: dict[str, str] = {}
    for path in sorted(_MIGRATIONS.glob("*.sql")):
        code = "\n".join(line.split("--", 1)[0] for line in path.read_text(encoding="utf-8").splitlines())
        for m in re.finditer(r"add_retention_policy\(\s*'(\w+)'\s*,\s*INTERVAL\s*'([^']+)'", code, re.IGNORECASE):
            found[m.group(1)] = m.group(2)
    return found


def _calendar_floor(interval: str) -> timedelta:
    """The shortest duration a Postgres interval of days or years can mean (a year is at least 365 days)."""
    amount, unit = interval.split()
    if unit.startswith("day"):
        return timedelta(days=int(amount))
    if unit.startswith("year"):
        return timedelta(days=365 * int(amount))
    raise AssertionError(f"unexpected retention interval {interval!r}")


def test_the_bounds_match_the_retention_policies_of_the_migrations() -> None:
    intervals = _retention_intervals()

    assert {"sensor_readings", "sensor_hourly"} <= intervals.keys(), intervals
    # Never longer than the shortest duration the policy keeps (that would reach dropped rows),
    # and not shorter either (that would refuse a refresh the data still allows).
    assert _calendar_floor(intervals["sensor_readings"]) == RAW_RETENTION
    assert _calendar_floor(intervals["sensor_hourly"]) == HOURLY_RETENTION


class TestTheEffectiveRetention:
    """F-16 — the bound follows the retention policy the database enforces, not only the migration's constant."""

    def test_a_longer_policy_moves_the_safe_start_back(self) -> None:
        start = earliest_safe_start("sensor_hourly", now=NOW, source_retention=timedelta(days=180))

        assert start == datetime(2026, 6, 8, 11, 0, tzinfo=UTC)

    def test_a_shorter_policy_moves_it_forward(self) -> None:
        window = bounded_refresh_window(
            "sensor_hourly", NOW - timedelta(days=60), NOW, now=NOW, source_retention=timedelta(days=30)
        )

        assert window is not None and window.start == datetime(2026, 11, 5, 11, 0, tzinfo=UTC)

    def test_a_non_positive_retention_is_refused(self) -> None:
        with pytest.raises(ValueError, match="must be positive"):
            earliest_safe_start("sensor_daily", now=NOW, source_retention=timedelta(0))

    def test_the_policies_are_read_per_source_level_and_a_missing_one_keeps_the_constant(self) -> None:
        from app.data_access.timescale.aggregate_refresh import effective_source_retentions

        conn = MagicMock()
        conn.execute.return_value.fetchall.return_value = [("sensor_readings", 30 * 86400.0)]

        found = effective_source_retentions(conn, now=NOW)

        assert found == {"sensor_hourly": timedelta(days=30), "sensor_daily": HOURLY_RETENTION}
        sql, params = conn.execute.call_args.args
        assert "policy_retention" in sql and "drop_after" in sql
        assert params == {"now": NOW, "relations": ["sensor_readings", "sensor_hourly"]}
