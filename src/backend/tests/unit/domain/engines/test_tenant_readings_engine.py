"""F-16, F-34 (#3140) — the cut-offs and the mapping of an import's readings (REQ-056 §8.4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.engines.tenant_readings_engine import (
    ArchivedBucketsImport,
    LayerCutoffs,
    RawReadingsImport,
    imported_refresh_periods,
    layer_cutoffs,
    policy_window_refresh_periods,
    readings_cutoff,
    retained_from,
    retention_cutoff,
)
from app.domain.models.observation import ArchivedReading, ReadingRetentions, RefreshReach

NOW = datetime(2026, 12, 9, 10, 17, tzinfo=UTC)
RETENTION = timedelta(days=90)


def _raw(time: datetime, sensor: str = "old-sensor", **fields: object) -> ArchivedReading:
    base: dict[str, object] = {"series": "raw", "time": time, "sensor_key": sensor, "sensor_type": "temperature"}
    return ArchivedReading.model_validate({"value": 21.0, **base, **fields})


class TestTheCutOff:
    def test_a_young_garden_loses_its_first_partial_day(self) -> None:
        first = NOW - timedelta(days=3)  # 2026-12-06 10:17

        assert readings_cutoff(first, raw_retention=RETENTION, now=NOW) == datetime(2026, 12, 7, tzinfo=UTC)

    def test_a_first_row_at_midnight_still_starts_the_next_day(self) -> None:
        """ "after the first raw row": the boundary at the row itself is not after it."""
        first = datetime(2026, 12, 6, tzinfo=UTC)

        assert readings_cutoff(first, raw_retention=RETENTION, now=NOW) == datetime(2026, 12, 7, tzinfo=UTC)

    def test_an_old_archive_starts_a_day_inside_the_retention(self) -> None:
        first = NOW - timedelta(days=200)
        cutoff = readings_cutoff(first, raw_retention=RETENTION, now=NOW)

        # NOW - 90 d + 1 d = 2026-09-11 10:17 -> the next UTC day start.
        assert cutoff == datetime(2026, 9, 12, tzinfo=UTC)
        assert cutoff - (NOW - RETENTION) >= timedelta(days=1)

    @pytest.mark.parametrize("days", [30, 90, 180])
    def test_the_cut_off_moves_with_the_retention(self, days: int) -> None:
        """The retention is read from the installation's policy, never assumed (acceptance-2)."""
        cutoff = readings_cutoff(NOW - timedelta(days=400), raw_retention=timedelta(days=days), now=NOW)

        horizon = NOW - timedelta(days=days)
        assert cutoff.hour == cutoff.minute == cutoff.second == 0
        assert timedelta(days=1) <= cutoff - horizon < timedelta(days=2)

    def test_a_non_utc_first_row_is_cut_at_the_utc_day(self) -> None:
        from zoneinfo import ZoneInfo

        first = datetime(2026, 12, 7, 0, 30, tzinfo=ZoneInfo("Europe/Berlin"))  # 2026-12-06 23:30 UTC

        assert readings_cutoff(first, raw_retention=RETENTION, now=NOW) == datetime(2026, 12, 7, tzinfo=UTC)

    def test_naive_instants_are_refused(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            readings_cutoff(datetime(2026, 12, 1), raw_retention=RETENTION, now=NOW)  # noqa: DTZ001

    def test_a_retention_without_a_full_day_has_no_cut_off(self) -> None:
        """F-16 review — no raw row is written; the import of the records still succeeds (service test)."""
        assert readings_cutoff(NOW, raw_retention=timedelta(hours=36), now=NOW) is None

    def test_a_first_row_in_the_far_future_does_not_overflow(self) -> None:
        """F-16 review — year 9999 plus a day does not exist; such a row is skipped as in the future anyway."""
        first = datetime(9999, 12, 31, 23, 0, tzinfo=UTC)

        assert readings_cutoff(first, raw_retention=RETENTION, now=NOW) == datetime(2026, 12, 9, tzinfo=UTC)

    @pytest.mark.parametrize("hours_ago", [0, 9])
    def test_a_garden_that_began_today_has_its_hours_built_from_today_on(self, hours_ago: int) -> None:
        """F-34 review S3 — not tomorrow: the cut-off is where the import has the hours built from the raw rows."""
        first = NOW - timedelta(hours=hours_ago)  # 2026-12-09 10:17 and 01:17

        assert readings_cutoff(first, raw_retention=RETENTION, now=NOW) == datetime(2026, 12, 9, tzinfo=UTC)


class TestTheMapping:
    def _import(self) -> RawReadingsImport:
        return RawReadingsImport(
            target_tenant_key="t-new",
            sensor_keys={"old-sensor": "new-sensor"},
            cutoff=datetime(2026, 12, 7, tzinfo=UTC),
            now=NOW,
        )

    def test_raw_rows_are_stamped_with_the_new_tenant_and_sensor_and_the_rest_is_counted(self) -> None:
        plan = self._import()
        kept = _raw(datetime(2026, 12, 8, 6, tzinfo=UTC), unit="°C", metadata={"entity_id": "sensor.x"})
        page = [
            _raw(datetime(2026, 12, 6, 23, 59, tzinfo=UTC)),  # before the cut-off
            kept,
            _raw(datetime(2026, 12, 8, 7, tzinfo=UTC), sensor="gone"),  # not in the archive
            _raw(datetime(2026, 12, 1, tzinfo=UTC), sensor="gone"),  # both: the sensor decides first
            ArchivedReading.model_validate(
                {"series": "hourly", "time": NOW, "sensor_key": "old-sensor", "sensor_type": "t", "avg_value": 1.0}
            ),
            ArchivedReading.model_validate({"series": "daily", "time": NOW, "sensor_key": "x", "sensor_type": "t"}),
        ]

        [row] = plan.rows_to_write(page)

        assert (row.tenant_key, row.sensor_key, row.time, row.value) == ("t-new", "new-sensor", kept.time, 21.0)
        assert (row.unit, row.metadata) == ("°C", {"entity_id": "sensor.x"})
        assert plan.report() == {
            "readings:raw": 1,
            "skipped:readings:raw:unknown_sensor": 2,
            "skipped:readings:raw:before_cutoff": 1,
        }
        assert plan.first_written == plan.last_written == kept.time

    def test_the_written_period_spans_every_page(self) -> None:
        plan = self._import()
        plan.rows_to_write([_raw(datetime(2026, 12, 9, tzinfo=UTC))])
        plan.rows_to_write([_raw(datetime(2026, 12, 7, 1, tzinfo=UTC)), _raw(datetime(2026, 12, 8, tzinfo=UTC))])

        assert (plan.first_written, plan.last_written) == (
            datetime(2026, 12, 7, 1, tzinfo=UTC),
            datetime(2026, 12, 9, tzinfo=UTC),
        )

    def test_a_raw_row_without_a_value_is_never_guessed(self) -> None:
        plan = self._import()
        row = _raw(datetime(2026, 12, 8, tzinfo=UTC)).model_copy(update={"value": None})

        with pytest.raises(ValueError, match="without a value"):
            plan.rows_to_write([row])

    def test_rows_after_now_are_skipped_and_counted_and_never_widen_the_period(self) -> None:
        """F-16 review — a future row would mark a future period; year 9999 overflowed the window arithmetic."""
        plan = self._import()
        kept = _raw(NOW + timedelta(minutes=4))  # within the tolerance for two clocks apart
        page = [kept, _raw(NOW + timedelta(minutes=6)), _raw(datetime(9999, 12, 31, 23, 0, tzinfo=UTC))]

        written = plan.rows_to_write(page)

        assert [row.time for row in written] == [kept.time]
        assert plan.report()["skipped:readings:raw:in_future"] == 2
        assert plan.last_written == kept.time

    def test_non_finite_values_are_skipped_and_counted(self) -> None:
        """F-16 review — ``float("nan")`` passes the ingest; writing it turns its buckets into NaN."""
        plan = self._import()
        when = datetime(2026, 12, 8, 6, tzinfo=UTC)
        page = [
            _raw(when, value=float("nan")),
            _raw(when, value=float("inf")),
            _raw(when, raw_value=float("-inf")),
            _raw(when, value=1.0),
        ]

        written = plan.rows_to_write(page)

        assert [row.value for row in written] == [1.0]
        assert plan.report()["skipped:readings:raw:not_finite"] == 3

    def test_without_a_cut_off_every_raw_row_is_counted_as_retention_too_short(self) -> None:
        plan = RawReadingsImport(
            target_tenant_key="t-new", sensor_keys={"old-sensor": "new-sensor"}, cutoff=None, now=NOW
        )

        assert plan.rows_to_write([_raw(NOW), _raw(NOW, sensor="gone")]) == []
        assert plan.report()["skipped:readings:raw:retention_too_short"] == 2
        assert plan.report()["readings:raw"] == 0

    def test_the_review_reasons_appear_only_when_they_counted(self) -> None:
        plan = self._import()
        plan.rows_to_write([_raw(datetime(2026, 12, 8, tzinfo=UTC))])

        assert not any(key.endswith(("in_future", "not_finite", "retention_too_short")) for key in plan.report())


# ── F-34: the archived hourly and daily buckets ──

RETENTIONS = ReadingRetentions(raw=timedelta(days=90), hourly=timedelta(days=730), daily=timedelta(days=1825))
#: Migration 002's refresh policies: 3 hours and 3 days back.
REACH = RefreshReach(hourly=NOW - timedelta(hours=3), daily=NOW - timedelta(days=3))


def _bucket(series: str, time: datetime, sensor: str = "old-sensor", **fields: object) -> ArchivedReading:
    values: dict[str, object] = {"avg_value": 2.0, "min_value": 1.0, "max_value": 3.0, "sample_count": 6}
    base = {"series": series, "time": time, "sensor_key": sensor, "sensor_type": "temperature"}
    return ArchivedReading.model_validate({**values, **base, **fields})


class TestTheLayerCutOffs:
    def test_each_level_is_written_from_its_first_bucket_inside_its_retention_and_cut_a_day_later(self) -> None:
        """acceptance-2 — 2026-12-09 10:17 minus 730 days, rounded up to a day start, a day later the cut-off."""
        cutoffs = layer_cutoffs(NOW - timedelta(days=95), NOW - timedelta(days=800), retentions=RETENTIONS, now=NOW)

        assert cutoffs == LayerCutoffs(
            raw_from=datetime(2026, 9, 10, 11, tzinfo=UTC),  # 2026-09-10 10:17 rounded up to the hour
            raw=datetime(2026, 9, 12, tzinfo=UTC),  # 2026-09-10 10:17 + 1 day, rounded up to the day
            hourly_from=datetime(2024, 12, 10, tzinfo=UTC),  # 2024-12-09 10:17 rounded up to the day
            hourly=datetime(2024, 12, 11, tzinfo=UTC),  # + 1 day
            daily=datetime(2021, 12, 12, tzinfo=UTC),  # 2021-12-10 10:17 (1825 days) + 1 day, rounded up
            daily_built_from=datetime(2024, 12, 11, tzinfo=UTC),  # the hourly cut-off
        )

    def test_the_cut_offs_follow_the_retentions_they_are_given(self) -> None:
        short = ReadingRetentions(raw=timedelta(days=10), hourly=timedelta(days=40), daily=timedelta(days=100))

        cutoffs = layer_cutoffs(NOW - timedelta(days=95), NOW - timedelta(days=95), retentions=short, now=NOW)

        assert cutoffs is not None
        assert (cutoffs.raw_from, cutoffs.raw, cutoffs.hourly_from, cutoffs.hourly, cutoffs.daily) == (
            datetime(2026, 11, 29, 11, tzinfo=UTC),
            datetime(2026, 12, 1, tzinfo=UTC),
            datetime(2026, 10, 31, tzinfo=UTC),
            datetime(2026, 11, 1, tzinfo=UTC),
            datetime(2026, 9, 2, tzinfo=UTC),
        )

    def test_the_raw_cut_off_of_a_young_garden_is_the_day_after_its_first_raw_row(self) -> None:
        cutoffs = layer_cutoffs(NOW - timedelta(days=3), NOW - timedelta(days=3), retentions=RETENTIONS, now=NOW)

        assert cutoffs is not None and cutoffs.raw == datetime(2026, 12, 7, tzinfo=UTC)
        # Its first day's daily bucket is written as archived; from the next day on the days are built.
        assert cutoffs.daily_built_from == datetime(2026, 12, 7, tzinfo=UTC)

    def test_an_archive_without_raw_rows_builds_no_hour(self) -> None:
        """No raw row rebuilds an hour: every archived hourly bucket inside the hourly retention is written."""
        cutoffs = layer_cutoffs(None, NOW - timedelta(days=800), retentions=RETENTIONS, now=NOW)

        assert cutoffs is not None and cutoffs.raw is None
        assert cutoffs.daily_built_from == datetime(2024, 12, 11, tzinfo=UTC)

    def test_an_archive_with_daily_rows_only_builds_no_day(self) -> None:
        cutoffs = layer_cutoffs(None, None, retentions=RETENTIONS, now=NOW)

        assert cutoffs is not None and (cutoffs.raw, cutoffs.daily_built_from) == (None, None)

    def test_a_raw_retention_longer_than_the_hourly_one_does_not_end_the_written_days_early(self) -> None:
        """F-34 review S2 (a) — 800 raw days, 730 hourly: the days up to the hourly cut-off are written, not left
        to a refresh the hourly retention clamps away."""
        long_raw = RETENTIONS.model_copy(update={"raw": timedelta(days=800)})

        cutoffs = layer_cutoffs(NOW - timedelta(days=900), NOW - timedelta(days=900), retentions=long_raw, now=NOW)

        assert cutoffs is not None
        # The raw rule alone gives 2024-10-02; no hour before the hourly retention's first day is built.
        assert cutoffs.raw == cutoffs.hourly_from == datetime(2024, 12, 10, tzinfo=UTC)
        assert cutoffs.daily_built_from == datetime(2024, 12, 11, tzinfo=UTC)  # the hourly cut-off, not the raw one

    def test_hourly_rows_that_begin_after_the_hourly_cut_off_move_the_built_days_after_them(self) -> None:
        """F-34 review S2 (b) — a source that kept its hourly rows 300 days: no complete hourly day before."""
        cutoffs = layer_cutoffs(NOW - timedelta(days=95), NOW - timedelta(days=300), retentions=RETENTIONS, now=NOW)

        assert cutoffs is not None
        assert cutoffs.daily_built_from == datetime(2026, 2, 13, tzinfo=UTC)  # 2026-02-12 10:17, the next day

    def test_raw_rows_before_the_raw_cut_off_build_no_day_without_hourly_rows(self) -> None:
        """F-34 review 2 SF1 (1) — raw and daily rows, no hourly row, the first raw row 120 days back (a backup
        imported a month after its export). After the import the garden's first hourly bucket is the one built at
        the raw cut-off: 2026-12-09 10:17 - 90 days + 1 day, rounded up to a day — 2026-09-12. Before it no hourly
        bucket exists, so no day before it can be built."""
        cutoffs = layer_cutoffs(NOW - timedelta(days=120), None, retentions=RETENTIONS, now=NOW)

        assert cutoffs is not None
        assert cutoffs.daily_built_from == datetime(2026, 9, 12, tzinfo=UTC)

    def test_raw_rows_older_than_the_hourly_rows_do_not_move_the_built_days_before_them(self) -> None:
        """F-34 review 2 SF1 (2) — first raw row 120 days back, first hourly row 60 days back (2026-10-10 10:17):
        hourly buckets exist from the archive from 2026-10-10 and built from 2026-09-12 (raw cut-off) on — the
        first complete hourly day is 2026-09-12; with the raw cut-off later than the hourly rows' next day
        (first hourly 100 days back, 2026-08-31), it is 2026-09-01."""
        later = layer_cutoffs(NOW - timedelta(days=120), NOW - timedelta(days=60), retentions=RETENTIONS, now=NOW)
        earlier = layer_cutoffs(NOW - timedelta(days=120), NOW - timedelta(days=100), retentions=RETENTIONS, now=NOW)

        assert later is not None and later.daily_built_from == datetime(2026, 9, 12, tzinfo=UTC)
        assert earlier is not None and earlier.daily_built_from == datetime(2026, 9, 1, tzinfo=UTC)

    def test_without_the_daily_retention_the_cut_offs_stand_and_name_no_daily_one(self) -> None:
        """F-34 review 2 N1 — an archive without daily rows does not read the daily policy."""
        cutoffs = layer_cutoffs(
            NOW - timedelta(days=95), None, retentions=RETENTIONS.model_copy(update={"daily": None}), now=NOW
        )

        assert cutoffs is not None and cutoffs.daily is None
        assert cutoffs.raw == datetime(2026, 9, 12, tzinfo=UTC)

    @pytest.mark.parametrize("level", ["raw", "hourly", "daily"])
    def test_a_level_without_a_full_day_leaves_no_cut_off_at_all(self, level: str) -> None:
        retentions = RETENTIONS.model_copy(update={level: timedelta(hours=36)})

        assert layer_cutoffs(NOW - timedelta(days=5), None, retentions=retentions, now=NOW) is None
        assert (retained_from(timedelta(hours=36), timedelta(hours=1), now=NOW)) is None

    def test_a_naive_now_is_refused(self) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            retention_cutoff(RETENTION, now=datetime(2026, 12, 9))  # noqa: DTZ001
        with pytest.raises(ValueError, match="timezone-aware"):
            retained_from(RETENTION, timedelta(hours=1), now=datetime(2026, 12, 9))  # noqa: DTZ001


class TestTheArchivedBuckets:
    CUTOFFS = LayerCutoffs(
        raw_from=datetime(2026, 9, 10, 11, tzinfo=UTC),
        raw=datetime(2026, 9, 11, tzinfo=UTC),
        hourly_from=datetime(2024, 12, 10, tzinfo=UTC),
        hourly=datetime(2024, 12, 11, tzinfo=UTC),
        daily=datetime(2021, 12, 11, tzinfo=UTC),
        daily_built_from=datetime(2024, 12, 11, tzinfo=UTC),
    )

    def _import(self, cutoffs: LayerCutoffs | None = CUTOFFS) -> ArchivedBucketsImport:
        return ArchivedBucketsImport(
            target_tenant_key="t-new", sensor_keys={"old-sensor": "new-sensor"}, cutoffs=cutoffs, reach=REACH, now=NOW
        )

    def test_each_layer_is_written_rebuilt_or_skipped_as_the_table_says(self) -> None:
        """acceptance-1, -2 — the boundaries themselves included: a cut-off is the first instant of its layer."""
        plan = self._import()
        page = [
            _bucket("hourly", datetime(2024, 12, 9, 23, tzinfo=UTC)),  # before the hourly retention's first day
            _bucket("hourly", datetime(2024, 12, 10, tzinfo=UTC)),  # written: the day of overlap (F-34 review S1)
            _bucket("hourly", datetime(2024, 12, 11, tzinfo=UTC)),  # written
            _bucket("hourly", datetime(2026, 9, 10, 23, tzinfo=UTC)),  # written, last hour before the raw cut-off
            _bucket("hourly", datetime(2026, 9, 11, tzinfo=UTC)),  # rebuilt from the raw rows
            _bucket("daily", datetime(2021, 12, 10, tzinfo=UTC)),  # before the daily cut-off
            _bucket("daily", datetime(2021, 12, 11, tzinfo=UTC), sample_count=40),  # written
            _bucket("daily", datetime(2024, 12, 10, tzinfo=UTC)),  # written, last day before the hourly cut-off
            _bucket("daily", datetime(2024, 12, 11, tzinfo=UTC)),  # rebuilt from the written hourly buckets
            _bucket("daily", datetime(2026, 12, 8, tzinfo=UTC)),  # rebuilt from the raw rows' hourly buckets
            _bucket("hourly", datetime(2025, 1, 1, tzinfo=UTC), sensor="gone"),  # not in the archive
            _bucket("daily", datetime(2020, 1, 1, tzinfo=UTC), sensor="gone"),  # both: the sensor decides first
        ]

        out = plan.buckets_to_write(page)

        assert [b.bucket for b in out["hourly"]] == [
            datetime(2024, 12, 10, tzinfo=UTC),
            datetime(2024, 12, 11, tzinfo=UTC),
            datetime(2026, 9, 10, 23, tzinfo=UTC),
        ]
        assert [b.bucket for b in out["daily"]] == [
            datetime(2021, 12, 11, tzinfo=UTC),
            datetime(2024, 12, 10, tzinfo=UTC),
        ]
        written = out["daily"][0]
        assert (written.tenant_key, written.sensor_key, written.sensor_type) == ("t-new", "new-sensor", "temperature")
        assert (written.avg_value, written.min_value, written.max_value, written.sample_count) == (2.0, 1.0, 3.0, 40)
        plan.record_written("hourly", 3, 3)
        plan.record_written("daily", 2, 2)
        assert plan.report() == {
            "readings:hourly": 3,
            "rebuilt:readings:hourly": 1,
            "skipped:readings:hourly:unknown_sensor": 1,
            "skipped:readings:hourly:before_cutoff": 1,
            "readings:daily": 2,
            "rebuilt:readings:daily": 2,
            "skipped:readings:daily:unknown_sensor": 1,
            "skipped:readings:daily:before_cutoff": 1,
        }
        assert (plan.first_hourly, plan.last_hourly) == (
            datetime(2024, 12, 10, tzinfo=UTC),
            datetime(2026, 9, 10, 23, tzinfo=UTC),
        )

    def test_raw_rows_pass_unseen_and_raw_import_ignores_buckets(self) -> None:
        plan = self._import()
        raw = RawReadingsImport(
            target_tenant_key="t-new", sensor_keys={"old-sensor": "new-sensor"}, cutoff=self.CUTOFFS.raw_from, now=NOW
        )
        page = [_raw(datetime(2026, 12, 8, tzinfo=UTC)), _bucket("hourly", datetime(2025, 1, 1, tzinfo=UTC))]

        assert len(plan.buckets_to_write(page)["hourly"]) == 1
        assert len(raw.rows_to_write(page)) == 1
        assert set(raw.report()) == {
            "readings:raw",
            "skipped:readings:raw:unknown_sensor",
            "skipped:readings:raw:before_cutoff",
        }

    def test_with_the_raw_cut_off_before_the_hourly_one_the_days_until_the_hourly_cut_off_are_written(self) -> None:
        """F-34 review S2 (a) — raw retention longer than the hourly one: no day counted rebuilt that no refresh
        builds (the refresh of sensor_daily stops at the first day inside the hourly retention)."""
        cutoffs = LayerCutoffs(
            raw_from=datetime(2024, 9, 30, 11, tzinfo=UTC),
            raw=datetime(2024, 10, 2, tzinfo=UTC),
            hourly_from=datetime(2024, 12, 10, tzinfo=UTC),
            hourly=datetime(2024, 12, 11, tzinfo=UTC),
            daily=datetime(2021, 12, 11, tzinfo=UTC),
            daily_built_from=datetime(2024, 12, 11, tzinfo=UTC),
        )
        plan = self._import(cutoffs)

        out = plan.buckets_to_write(
            [
                _bucket("hourly", datetime(2024, 11, 1, tzinfo=UTC)),  # before the hourly retention: skipped
                _bucket("hourly", datetime(2024, 12, 20, tzinfo=UTC)),  # after the raw cut-off: rebuilt
                _bucket("daily", datetime(2024, 11, 1, tzinfo=UTC)),  # after the raw cut-off, before the hourly one
                _bucket("daily", datetime(2024, 12, 11, tzinfo=UTC)),  # rebuilt
            ]
        )

        assert out["hourly"] == []
        assert [b.bucket for b in out["daily"]] == [datetime(2024, 11, 1, tzinfo=UTC)]
        assert plan.report()["rebuilt:readings:daily"] == 1
        assert plan.report()["rebuilt:readings:hourly"] == 1

    def test_a_non_finite_bucket_that_is_rebuilt_counts_as_rebuilt(self) -> None:
        """F-34 review N1 — it is built from the finite rows below it, so it is not lost to ``not_finite``."""
        plan = self._import()

        out = plan.buckets_to_write(
            [
                _bucket("hourly", datetime(2026, 10, 1, tzinfo=UTC), avg_value=float("nan")),
                _bucket("daily", datetime(2026, 10, 1, tzinfo=UTC), max_value=float("inf")),
            ]
        )

        assert out == {"hourly": [], "daily": []}
        report = plan.report()
        assert (report["rebuilt:readings:hourly"], report["rebuilt:readings:daily"]) == (1, 1)
        assert "skipped:readings:hourly:not_finite" not in report

    def test_non_finite_future_and_duplicate_buckets_are_counted_only_when_they_occur(self) -> None:
        plan = self._import()
        when = datetime(2025, 6, 1, tzinfo=UTC)
        page = [
            _bucket("hourly", when, avg_value=float("nan")),
            _bucket("hourly", when, max_value=float("inf")),
            _bucket("daily", NOW + timedelta(minutes=6)),
            _bucket("hourly", when),
            _bucket("hourly", when),
        ]

        out = plan.buckets_to_write(page)
        plan.record_written("hourly", len(out["hourly"]), 1)

        report = plan.report()
        assert report["skipped:readings:hourly:not_finite"] == 2
        assert report["skipped:readings:daily:in_future"] == 1
        assert report["skipped:readings:hourly:duplicate"] == 1
        assert report["readings:hourly"] == 1
        assert not any(key.endswith(("in_future", "duplicate", "retention_too_short")) for key in self._clean_report())

    def _clean_report(self) -> dict[str, int]:
        plan = self._import()
        plan.record_written(
            "hourly", len(plan.buckets_to_write([_bucket("hourly", datetime(2025, 6, 1, tzinfo=UTC))])["hourly"]), 1
        )
        return plan.report()

    def test_without_cut_offs_every_bucket_is_counted_as_retention_too_short(self) -> None:
        plan = self._import(None)

        out = plan.buckets_to_write([_bucket("hourly", NOW), _bucket("daily", NOW, sensor="gone")])

        assert out == {"hourly": [], "daily": []}
        assert plan.report()["skipped:readings:hourly:retention_too_short"] == 1
        assert plan.report()["skipped:readings:daily:retention_too_short"] == 1
        assert plan.first_hourly is None

    def test_a_bucket_without_its_values_is_never_guessed(self) -> None:
        plan = self._import()
        bucket = _bucket("hourly", datetime(2025, 6, 1, tzinfo=UTC)).model_copy(update={"sample_count": None})

        with pytest.raises(ValueError, match="without its values"):
            plan.buckets_to_write([bucket])

    def test_more_written_than_handed_out_is_refused(self) -> None:
        with pytest.raises(ValueError, match="not possible"):
            self._import().record_written("daily", 1, 2)


class TestTheRefreshAfterTheImport:
    """F-34 review S1 — the import has buckets built only from its cut-offs on, never over the overlap it wrote."""

    def _raw(self, first: datetime, last: datetime) -> RawReadingsImport:
        plan = RawReadingsImport(
            target_tenant_key="t-new", sensor_keys={"old-sensor": "new-sensor"}, cutoff=first, now=NOW
        )
        plan.rows_to_write([_raw(first), _raw(last)])
        return plan

    def _buckets(self, *hours: datetime) -> ArchivedBucketsImport:
        plan = ArchivedBucketsImport(
            target_tenant_key="t-new",
            sensor_keys={"old-sensor": "new-sensor"},
            cutoffs=TestTheArchivedBuckets.CUTOFFS,
            reach=REACH,
            now=NOW,
        )
        plan.buckets_to_write([_bucket("hourly", hour) for hour in hours])
        return plan

    def test_hourly_from_the_raw_cut_off_and_daily_from_the_built_from_day(self) -> None:
        raw = self._raw(datetime(2026, 9, 10, 11, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))
        buckets = self._buckets(datetime(2024, 12, 10, tzinfo=UTC), datetime(2026, 9, 10, 23, tzinfo=UTC))

        hourly, daily = imported_refresh_periods(
            raw, buckets, raw_cut=datetime(2026, 9, 12, tzinfo=UTC), daily_from=datetime(2024, 12, 11, tzinfo=UTC)
        )

        assert hourly == (datetime(2026, 9, 12, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))
        assert daily == (datetime(2024, 12, 11, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))

    def test_raw_rows_only_in_the_overlap_build_no_hour(self) -> None:
        raw = self._raw(datetime(2026, 9, 10, 11, tzinfo=UTC), datetime(2026, 9, 11, 5, tzinfo=UTC))

        hourly, daily = imported_refresh_periods(
            raw,
            self._buckets(),
            raw_cut=datetime(2026, 9, 12, tzinfo=UTC),
            daily_from=datetime(2026, 9, 12, tzinfo=UTC),
        )

        assert (hourly, daily) == (None, None)

    def test_without_a_raw_cut_off_or_a_built_from_day_nothing_is_built(self) -> None:
        raw = self._raw(datetime(2026, 9, 10, 11, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))

        assert imported_refresh_periods(raw, self._buckets(), raw_cut=None, daily_from=None) == (None, None)


class TestThePolicyWindowsOnceMore:
    """#3243 re-review S2 — the import's own data inside the policy windows, from the first whole bucket there."""

    _reach = RefreshReach(hourly=NOW - timedelta(hours=3), daily=NOW - timedelta(days=3))

    def test_the_rows_inside_the_windows_are_refreshed_from_the_reach_rounded_up(self) -> None:
        raw = TestTheRefreshAfterTheImport()._raw(
            datetime(2026, 12, 1, 3, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC)
        )
        buckets = TestTheRefreshAfterTheImport()._buckets(datetime(2026, 12, 7, 10, tzinfo=UTC))

        hourly, daily = policy_window_refresh_periods(raw, buckets, reach=self._reach)

        # NOW - 3 hours = 07:17 -> 08:00; NOW - 3 days = 2026-12-06 10:17 -> 2026-12-07.
        assert hourly == (datetime(2026, 12, 9, 8, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))
        assert daily == (datetime(2026, 12, 7, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))

    def test_data_that_began_inside_a_window_is_refreshed_from_its_own_bucket(self) -> None:
        raw = TestTheRefreshAfterTheImport()._raw(
            datetime(2026, 12, 9, 8, 40, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC)
        )

        hourly, daily = policy_window_refresh_periods(raw, TestTheRefreshAfterTheImport()._buckets(), reach=self._reach)

        assert hourly == (datetime(2026, 12, 9, 8, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))
        assert daily == (datetime(2026, 12, 9, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC))

    def test_data_older_than_the_windows_refreshes_nothing(self) -> None:
        raw = TestTheRefreshAfterTheImport()._raw(
            datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 6, 23, tzinfo=UTC)
        )

        assert policy_window_refresh_periods(raw, TestTheRefreshAfterTheImport()._buckets(), reach=self._reach) == (
            None,
            None,
        )

    def test_a_policy_without_a_start_offset_gets_no_extra_refresh(self) -> None:
        raw = TestTheRefreshAfterTheImport()._raw(
            datetime(2026, 12, 9, 8, 40, tzinfo=UTC), datetime(2026, 12, 9, 9, tzinfo=UTC)
        )

        assert policy_window_refresh_periods(
            raw, TestTheRefreshAfterTheImport()._buckets(), reach=RefreshReach(hourly=None, daily=None)
        ) == (None, None)


class TestTheRefreshPoliciesReach:
    """F-34 review 2 N2 — no bucket is written where a refresh policy rebuilds it from the level below."""

    def _import(self, cutoffs: LayerCutoffs | None) -> ArchivedBucketsImport:
        return ArchivedBucketsImport(
            target_tenant_key="t-new", sensor_keys={"old-sensor": "new-sensor"}, cutoffs=cutoffs, reach=REACH, now=NOW
        )

    def test_without_raw_rows_the_hours_the_policy_reaches_are_skipped_and_counted(self) -> None:
        """NOW 10:17, policy back 3 hours to 07:17: a run covers the buckets from 08:00 on (the window's start cuts
        07:00, which it leaves alone — measured). With no raw row below, 08:00 would be built from nothing."""
        plan = self._import(layer_cutoffs(None, NOW - timedelta(days=5), retentions=RETENTIONS, now=NOW))
        page = [_bucket("hourly", datetime(2026, 12, 9, h, tzinfo=UTC)) for h in (6, 7, 8)]

        written = plan.buckets_to_write(page)

        assert [bucket.bucket.hour for bucket in written["hourly"]] == [6, 7]
        assert plan.report()["skipped:readings:hourly:in_refresh_window"] == 1

    def test_without_hourly_and_raw_rows_the_days_the_policy_reaches_are_skipped(self) -> None:
        """Policy back 3 days to 2026-12-06 10:17: a run covers the days from 2026-12-07 on."""
        plan = self._import(layer_cutoffs(None, None, retentions=RETENTIONS, now=NOW))
        page = [_bucket("daily", datetime(2026, 12, d, tzinfo=UTC)) for d in (6, 7)]

        written = plan.buckets_to_write(page)

        assert [bucket.bucket.day for bucket in written["daily"]] == [6]
        assert plan.report()["skipped:readings:daily:in_refresh_window"] == 1

    def test_with_the_level_below_imported_a_reached_bucket_is_written(self) -> None:
        """A garden that began yesterday 09:00 (raw cut-off today 00:00), run at 01:30: the hour 23:00 lies before
        the raw cut-off and inside the policy's reach (from 23:00) — its raw rows are imported, so a run that covers
        it rebuilds the value written."""
        now = datetime(2026, 12, 9, 1, 30, tzinfo=UTC)
        first = datetime(2026, 12, 8, 9, tzinfo=UTC)
        plan = ArchivedBucketsImport(
            target_tenant_key="t-new",
            sensor_keys={"old-sensor": "new-sensor"},
            cutoffs=layer_cutoffs(first, first, retentions=RETENTIONS, now=now),
            reach=RefreshReach(hourly=now - timedelta(hours=3), daily=now - timedelta(days=3)),
            now=now,
        )

        written = plan.buckets_to_write([_bucket("hourly", datetime(2026, 12, 8, 23, tzinfo=UTC))])

        assert [bucket.bucket for bucket in written["hourly"]] == [datetime(2026, 12, 8, 23, tzinfo=UTC)]
        assert "skipped:readings:hourly:in_refresh_window" not in plan.report()

    def test_a_policy_without_a_start_offset_leaves_nothing_to_write(self) -> None:
        plan = ArchivedBucketsImport(
            target_tenant_key="t-new",
            sensor_keys={"old-sensor": "new-sensor"},
            cutoffs=layer_cutoffs(None, NOW - timedelta(days=5), retentions=RETENTIONS, now=NOW),
            reach=RefreshReach(hourly=None, daily=None),
            now=NOW,
        )

        assert plan.buckets_to_write([_bucket("hourly", datetime(2026, 12, 1, tzinfo=UTC))])["hourly"] == []
        assert plan.report()["skipped:readings:hourly:in_refresh_window"] == 1

    def test_a_daily_row_without_the_daily_retention_is_refused(self) -> None:
        cutoffs = layer_cutoffs(None, None, retentions=RETENTIONS.model_copy(update={"daily": None}), now=NOW)
        plan = self._import(cutoffs)

        with pytest.raises(ValueError, match="did not read its level's retention"):
            plan.buckets_to_write([_bucket("daily", datetime(2026, 1, 1, tzinfo=UTC))])
