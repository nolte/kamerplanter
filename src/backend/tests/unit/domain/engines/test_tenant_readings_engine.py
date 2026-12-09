"""F-16 (#3140) — the cut-off and the mapping of an import's raw readings (REQ-056 §8.4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.engines.tenant_readings_engine import RawReadingsImport, readings_cutoff
from app.domain.models.observation import ArchivedReading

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

        assert readings_cutoff(first, raw_retention=RETENTION, now=NOW) == datetime(2026, 12, 10, tzinfo=UTC)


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
            "not_imported:readings:hourly": 1,
            "not_imported:readings:daily": 1,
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
