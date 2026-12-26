"""Unit tests for the datetime normalization helpers."""

from datetime import UTC, datetime, timedelta, timezone

from app.common.datetimes import ensure_aware_utc, now_utc


class TestNowUtc:
    def test_returns_aware_utc(self):
        """now_utc() returns a timezone-aware datetime in UTC."""
        value = now_utc()
        assert value.tzinfo is not None
        assert value.utcoffset() == timedelta(0)


class TestEnsureAwareUtc:
    def test_none_returns_none(self):
        """None passes through unchanged."""
        assert ensure_aware_utc(None) is None

    def test_naive_datetime_interpreted_as_utc(self):
        """A naive datetime (legacy data) is interpreted as UTC."""
        naive = datetime(2026, 7, 3, 12, 0, 0)
        result = ensure_aware_utc(naive)
        assert result == datetime(2026, 7, 3, 12, 0, 0, tzinfo=UTC)
        assert result.tzinfo == UTC

    def test_aware_non_utc_converted_to_utc(self):
        """An aware non-UTC datetime is converted to UTC (same instant)."""
        berlin = timezone(timedelta(hours=2))
        aware = datetime(2026, 7, 3, 14, 0, 0, tzinfo=berlin)
        result = ensure_aware_utc(aware)
        assert result == datetime(2026, 7, 3, 12, 0, 0, tzinfo=UTC)
        assert result.utcoffset() == timedelta(0)

    def test_aware_utc_unchanged(self):
        """An already-UTC datetime is returned equivalently in UTC."""
        aware = datetime(2026, 7, 3, 12, 0, 0, tzinfo=UTC)
        result = ensure_aware_utc(aware)
        assert result == aware
        assert result.utcoffset() == timedelta(0)

    def test_iso_string_with_offset(self):
        """An ISO string carrying an offset is parsed and normalized to UTC."""
        result = ensure_aware_utc("2026-07-03T14:00:00+02:00")
        assert result == datetime(2026, 7, 3, 12, 0, 0, tzinfo=UTC)

    def test_iso_string_without_offset_interpreted_as_utc(self):
        """An ISO string without offset (naive) is interpreted as UTC."""
        result = ensure_aware_utc("2026-07-03T12:00:00")
        assert result == datetime(2026, 7, 3, 12, 0, 0, tzinfo=UTC)
        assert result.tzinfo == UTC


class TestTheBucketFloorIsUtc:
    """F-16 review — one floor for every hour and day bucket (import cut-off, delete and import refresh windows,
    the refresh clamp); a zoned instant is normalised to UTC before the arithmetic."""

    def test_an_instant_just_after_the_spring_change_floors_to_its_utc_day_and_hour(self) -> None:
        from datetime import timedelta
        from zoneinfo import ZoneInfo

        from app.common.datetimes import floor_utc

        # 2026-03-29 03:30 CEST = 01:30 UTC; wall-clock arithmetic would land on the non-existent 02:00 local.
        value = datetime(2026, 3, 29, 3, 30, tzinfo=ZoneInfo("Europe/Berlin"))

        assert floor_utc(value, timedelta(days=1)) == datetime(2026, 3, 29, tzinfo=UTC)
        assert floor_utc(value, timedelta(hours=1)) == datetime(2026, 3, 29, 1, tzinfo=UTC)
        assert floor_utc(value, timedelta(days=1)).tzinfo is UTC

    def test_an_instant_in_the_autumn_fold_floors_by_its_offset(self) -> None:
        from datetime import timedelta
        from zoneinfo import ZoneInfo

        from app.common.datetimes import ceil_utc, floor_utc

        berlin = ZoneInfo("Europe/Berlin")
        first = datetime(2026, 10, 25, 2, 30, tzinfo=berlin, fold=0)  # 00:30 UTC
        second = datetime(2026, 10, 25, 2, 30, tzinfo=berlin, fold=1)  # 01:30 UTC

        assert floor_utc(first, timedelta(hours=1)) == datetime(2026, 10, 25, 0, tzinfo=UTC)
        assert floor_utc(second, timedelta(hours=1)) == datetime(2026, 10, 25, 1, tzinfo=UTC)
        assert ceil_utc(second, timedelta(days=1)) == datetime(2026, 10, 26, tzinfo=UTC)

    def test_a_naive_instant_and_a_non_positive_width_are_refused(self) -> None:
        from datetime import timedelta

        import pytest

        from app.common.datetimes import floor_utc

        with pytest.raises(ValueError, match="timezone-aware"):
            floor_utc(datetime(2026, 1, 1), timedelta(hours=1))  # noqa: DTZ001
        with pytest.raises(ValueError, match="positive"):
            floor_utc(datetime(2026, 1, 1, tzinfo=UTC), timedelta(0))
