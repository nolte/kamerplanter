"""Which raw readings of a tenant archive an import writes, and from when (F-16, REQ-056 §8.4, #3140).

The import writes the archive's ``raw`` rows (``timeseries/readings.csv``) into the new tenant. These rows are
skipped and counted per reason, never written (in this order — the first reason that applies counts):

* **a raw retention shorter than two days** on this installation — no full day lies inside it, so there is no
  cut-off and no raw row is written (:func:`readings_cutoff` returns ``None``);
* **a sensor that is not in the archive** — ``sensor_key`` is a reference into the archive's ``sensors``
  (``tenant_export_engine.py``, ``"sensor_key": _internal("sensors")``); a reading cannot be "cleared" like a
  document reference, so the row is left out (operator decision 2026-11-28);
* **a value that is not a finite number** (``NaN``, ``±inf`` in ``value`` or ``raw_value``) — the ingest path
  stores what a sensor reports (``float("nan")`` parses), so the reader admits such a row and a tenant's export
  never fails on it; writing it would turn every hourly and daily value of its bucket into ``NaN``;
* **a row later than the run's now** (plus :data:`FUTURE_TOLERANCE` for clocks apart) — it would mark a future
  period and lie beyond every bucket the refresh may build;
* **a row before the cut-off** (:func:`readings_cutoff`).

The two reasons the review added (F-16) appear in the report only when they counted a row.

**The cut-off** is the earliest start of a UTC day (a boundary of the daily bucket, ``time_bucket('1 day', …)``)
that lies after the archive's first raw row **and** at least one day inside the raw retention of this
installation (read from its effective policy). Why both:

* inside the retention with a day to spare — a raw row older than the retention would be dropped by the next
  retention run anyway, and writing it marks a period for the aggregates in which other tenants no longer have
  their raw rows: refreshing it would delete their hourly values (measured, feature file F-16);
* after the first raw row — the first day of the archive is only partly covered (the source's retention cut it,
  or the garden started that day); its hourly and daily values would be rebuilt from a part of the rows. A young
  garden therefore loses the raw rows of its first, partial day; the report counts them.

Archived hourly and daily values are not written here (F-34); the report names their counts as not imported.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from app.common.datetimes import ceil_utc, floor_utc
from app.domain.models.observation import ArchivedReading, SensorReading

#: The report entries of the readings (REQ-056 §8.4, F-16 acceptance-6) — counts, never keys or values.
REPORT_RAW_IMPORTED = "readings:raw"
REPORT_SKIPPED_UNKNOWN_SENSOR = "skipped:readings:raw:unknown_sensor"
REPORT_SKIPPED_BEFORE_CUTOFF = "skipped:readings:raw:before_cutoff"
REPORT_SKIPPED_NOT_FINITE = "skipped:readings:raw:not_finite"
REPORT_SKIPPED_IN_FUTURE = "skipped:readings:raw:in_future"
REPORT_SKIPPED_RETENTION_TOO_SHORT = "skipped:readings:raw:retention_too_short"
REPORT_HOURLY_NOT_IMPORTED = "not_imported:readings:hourly"
REPORT_DAILY_NOT_IMPORTED = "not_imported:readings:daily"
#: Without a time-series database nothing of the part is written; the entry carries the part's rows.
REPORT_SKIPPED_NO_DATABASE = "skipped:no_timeseries_database:timeseries/readings.csv"

_DAY = timedelta(days=1)

#: How far a raw row may lie after the run's now and still be written — two installations' clocks apart.
FUTURE_TOLERANCE = timedelta(minutes=5)

#: The shortest raw retention that leaves a full day to import into.
MIN_RAW_RETENTION = 2 * _DAY


def readings_cutoff(first_raw: datetime, *, raw_retention: timedelta, now: datetime) -> datetime | None:
    """The first instant from which the import writes raw rows (module docstring, "The cut-off").

    ``max(first UTC day start at or after now - retention + 1 day, UTC day start after the first raw row's day)``;
    a first raw row after *now* counts as *now* (such rows are skipped anyway, and a year-9999 instant plus a day
    does not exist). ``None`` when the retention is shorter than :data:`MIN_RAW_RETENTION`: no full day lies inside
    it, nothing is written.

    Raises:
        ValueError: a naive instant.
    """
    for name, value in (("first_raw", first_raw), ("now", now)):
        if value.tzinfo is None or value.utcoffset() is None:
            msg = f"{name} must be timezone-aware"
            raise ValueError(msg)
    if raw_retention < MIN_RAW_RETENTION:
        return None
    inside_retention = ceil_utc(now - raw_retention + _DAY, _DAY)
    after_first_day = floor_utc(min(first_raw, now), _DAY) + _DAY
    return max(inside_retention, after_first_day)


class RawReadingsImport:
    """Maps the archive's raw rows onto the new tenant and counts what it leaves out (module docstring).

    One instance per import: :meth:`rows_to_write` is called page by page, the counters and the written period
    grow with it. Hourly and daily rows are counted as not imported (F-34).
    """

    def __init__(
        self, *, target_tenant_key: str, sensor_keys: dict[str, str], cutoff: datetime | None, now: datetime
    ) -> None:
        if not target_tenant_key:
            msg = "the import of readings needs the target tenant's key"
            raise ValueError(msg)
        self._tenant = target_tenant_key
        self._sensors = dict(sensor_keys)
        self.cutoff = cutoff
        self._latest = now + FUTURE_TOLERANCE
        self.imported = 0
        self.retention_too_short = 0
        self.unknown_sensor = 0
        self.not_finite = 0
        self.in_future = 0
        self.before_cutoff = 0
        self.hourly = 0
        self.daily = 0
        self.first_written: datetime | None = None
        self.last_written: datetime | None = None

    def rows_to_write(self, page: list[ArchivedReading]) -> list[SensorReading]:
        """The raw rows of *page* this import writes, stamped with the new tenant and the new sensor key.

        A row of an unknown sensor counts under that reason even when it is also older than the cut-off: the
        sensor decides first, because such a row could not be written at any time.
        """
        rows: list[SensorReading] = []
        for reading in page:
            if reading.series == "hourly":
                self.hourly += 1
                continue
            if reading.series == "daily":
                self.daily += 1
                continue
            if reading.value is None:
                # The reader refuses such a row (``parse_readings_csv``); a caller that skipped it gets no guess.
                msg = "a raw reading without a value reached the import"
                raise ValueError(msg)
            if self.cutoff is None:
                self.retention_too_short += 1
                continue
            sensor = self._sensors.get(reading.sensor_key)
            if sensor is None:
                self.unknown_sensor += 1
                continue
            if not math.isfinite(reading.value) or (
                reading.raw_value is not None and not math.isfinite(reading.raw_value)
            ):
                self.not_finite += 1
                continue
            if reading.time > self._latest:
                self.in_future += 1
                continue
            if reading.time < self.cutoff:
                self.before_cutoff += 1
                continue
            rows.append(
                SensorReading(
                    time=reading.time,
                    tenant_key=self._tenant,
                    sensor_key=sensor,
                    sensor_type=reading.sensor_type,
                    value=reading.value,
                    unit=reading.unit,
                    source=reading.source or "manual",
                    quality_score=reading.quality_score,
                    raw_value=reading.raw_value,
                    metadata=reading.metadata,
                )
            )
            if self.first_written is None or reading.time < self.first_written:
                self.first_written = reading.time
            if self.last_written is None or reading.time > self.last_written:
                self.last_written = reading.time
        self.imported += len(rows)
        return rows

    def report(self) -> dict[str, int]:
        """The report entries (F-16 acceptance-6): imported raw rows, each skip reason, the aggregates not imported.

        The reasons of the review (retention too short, not finite, in the future) only when they counted a row.
        """
        report = {
            REPORT_RAW_IMPORTED: self.imported,
            REPORT_SKIPPED_UNKNOWN_SENSOR: self.unknown_sensor,
            REPORT_SKIPPED_BEFORE_CUTOFF: self.before_cutoff,
            REPORT_HOURLY_NOT_IMPORTED: self.hourly,
            REPORT_DAILY_NOT_IMPORTED: self.daily,
        }
        for key, count in (
            (REPORT_SKIPPED_RETENTION_TOO_SHORT, self.retention_too_short),
            (REPORT_SKIPPED_NOT_FINITE, self.not_finite),
            (REPORT_SKIPPED_IN_FUTURE, self.in_future),
        ):
            if count:
                report[key] = count
        return report
