"""Which readings of a tenant archive an import writes, and from when (F-16, F-34, REQ-056 §8.4, #3140).

**Raw rows** (F-16, :class:`RawReadingsImport`).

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

**Hourly and daily buckets** (F-34, :class:`ArchivedBucketsImport`). The archive's buckets are layered by three
cut-offs (:func:`layer_cutoffs`), each the start of a UTC day at least one day inside the retention of its level on
this installation (:func:`retention_cutoff`; the raw one is :func:`readings_cutoff`):

==========================================  ====================================  ======================================
period                                      hourly bucket                         daily bucket
==========================================  ====================================  ======================================
from the raw cut-off on                     built from the imported raw rows      built from the hourly buckets
from the hourly cut-off on                  written as archived                   built from the written hourly buckets
from the daily cut-off on                   skipped (before the hourly cut-off)   written as archived
older                                       skipped                               skipped (before the daily cut-off)
==========================================  ====================================  ======================================

"Built" buckets are not written from the archive; the import has them built by a refresh — ``sensor_hourly`` only
from the raw cut-off on (F-16), ``sensor_daily`` only from the hourly cut-off on — and counts the archived ones as
rebuilt. A refresh further back would rebuild other tenants' buckets from a level whose rows the retention has
removed, and delete them (measured, feature file F-34, #3172). Skipped and counted per reason, in this order: a
level without a cut-off (its retention is shorter than two days: no bucket is written at all), a sensor not in the
archive, a value that is not a finite number, a bucket later than the run's now, a bucket before the cut-off of its
level.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.common.datetimes import ceil_utc, floor_utc
from app.domain.models.observation import AggregatedReading, ArchivedReading, ReadingRetentions, SensorReading

#: The report entries of the readings (REQ-056 §8.4, F-16 acceptance-6) — counts, never keys or values.
REPORT_RAW_IMPORTED = "readings:raw"
REPORT_SKIPPED_UNKNOWN_SENSOR = "skipped:readings:raw:unknown_sensor"
REPORT_SKIPPED_BEFORE_CUTOFF = "skipped:readings:raw:before_cutoff"
REPORT_SKIPPED_NOT_FINITE = "skipped:readings:raw:not_finite"
REPORT_SKIPPED_IN_FUTURE = "skipped:readings:raw:in_future"
REPORT_SKIPPED_RETENTION_TOO_SHORT = "skipped:readings:raw:retention_too_short"
#: The report entries of the archived buckets (F-34): written, rebuilt instead of written, skipped per reason.
REPORT_HOURLY_IMPORTED = "readings:hourly"
REPORT_DAILY_IMPORTED = "readings:daily"
REPORT_HOURLY_REBUILT = "rebuilt:readings:hourly"
REPORT_DAILY_REBUILT = "rebuilt:readings:daily"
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
    inside_retention = retention_cutoff(raw_retention, now=now)
    if inside_retention is None:
        return None
    after_first_day = floor_utc(min(first_raw, now), _DAY) + _DAY
    return max(inside_retention, after_first_day)


def retention_cutoff(retention: timedelta, *, now: datetime) -> datetime | None:
    """The first UTC day start at or after ``now - retention + 1 day``; ``None`` below :data:`MIN_RAW_RETENTION`.

    The day of distance keeps a written row or bucket clear of the next retention run and of the refreshes bounded
    by that retention (``aggregate_refresh.earliest_safe_start``). A retention shorter than two days leaves no full
    day inside it.

    Raises:
        ValueError: a naive *now*.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        msg = "now must be timezone-aware"
        raise ValueError(msg)
    if retention < MIN_RAW_RETENTION:
        return None
    return ceil_utc(now - retention + _DAY, _DAY)


@dataclass(frozen=True)
class LayerCutoffs:
    """Where each level of the archive's readings is taken from (module docstring, the table)."""

    #: From here on hourly buckets are built from the imported raw rows (F-16's cut-off).
    raw: datetime
    #: From here on hourly buckets are written as archived (until :attr:`raw`), daily ones built from them.
    hourly: datetime
    #: From here on daily buckets are written as archived (until :attr:`hourly` or :attr:`raw`).
    daily: datetime

    @property
    def daily_end(self) -> datetime:
        """Where the written daily buckets end: from here on the daily buckets are built."""
        return min(self.hourly, self.raw)


def layer_cutoffs(first_raw: datetime | None, *, retentions: ReadingRetentions, now: datetime) -> LayerCutoffs | None:
    """The three cut-offs of an import, or ``None`` when a level's retention leaves no full day (F-34 acceptance-2).

    The raw cut-off is :func:`readings_cutoff` (an archive without raw rows: the retention's own cut-off, so no
    hourly bucket inside the raw retention is written where no raw row could rebuild it); the hourly and daily
    cut-offs are :func:`retention_cutoff` of their level's retention.
    """
    raw = (
        readings_cutoff(first_raw, raw_retention=retentions.raw, now=now)
        if first_raw is not None
        else retention_cutoff(retentions.raw, now=now)
    )
    hourly = retention_cutoff(retentions.hourly, now=now)
    daily = retention_cutoff(retentions.daily, now=now)
    if raw is None or hourly is None or daily is None:
        return None
    return LayerCutoffs(raw=raw, hourly=hourly, daily=daily)


class RawReadingsImport:
    """Maps the archive's raw rows onto the new tenant and counts what it leaves out (module docstring).

    One instance per import: :meth:`rows_to_write` is called page by page, the counters and the written period
    grow with it. Hourly and daily rows are :class:`ArchivedBucketsImport`'s; they pass here unseen.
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
        self.first_written: datetime | None = None
        self.last_written: datetime | None = None

    def rows_to_write(self, page: list[ArchivedReading]) -> list[SensorReading]:
        """The raw rows of *page* this import writes, stamped with the new tenant and the new sensor key.

        A row of an unknown sensor counts under that reason even when it is also older than the cut-off: the
        sensor decides first, because such a row could not be written at any time.
        """
        rows: list[SensorReading] = []
        for reading in page:
            if reading.series != "raw":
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
        """The report entries (F-16 acceptance-6): imported raw rows and each skip reason.

        The reasons of the review (retention too short, not finite, in the future) only when they counted a row.
        """
        report = {
            REPORT_RAW_IMPORTED: self.imported,
            REPORT_SKIPPED_UNKNOWN_SENSOR: self.unknown_sensor,
            REPORT_SKIPPED_BEFORE_CUTOFF: self.before_cutoff,
        }
        for key, count in (
            (REPORT_SKIPPED_RETENTION_TOO_SHORT, self.retention_too_short),
            (REPORT_SKIPPED_NOT_FINITE, self.not_finite),
            (REPORT_SKIPPED_IN_FUTURE, self.in_future),
        ):
            if count:
                report[key] = count
        return report


type BucketSeries = Literal["hourly", "daily"]

_SERIES: tuple[BucketSeries, ...] = ("hourly", "daily")
#: The reasons every report names for each series, and those it names only when they counted a bucket.
_ALWAYS_REPORTED = ("unknown_sensor", "before_cutoff")
_REPORTED_WHEN_COUNTED = ("not_finite", "in_future", "retention_too_short", "duplicate")
_IMPORTED_KEY: dict[BucketSeries, str] = {"hourly": REPORT_HOURLY_IMPORTED, "daily": REPORT_DAILY_IMPORTED}
_REBUILT_KEY: dict[BucketSeries, str] = {"hourly": REPORT_HOURLY_REBUILT, "daily": REPORT_DAILY_REBUILT}


class ArchivedBucketsImport:
    """Maps the archive's hourly and daily buckets onto the new tenant and counts what it leaves out (F-34).

    One instance per import: :meth:`buckets_to_write` is called page by page; the caller writes what it returns
    and hands back how many were written (:meth:`record_written`) — a bucket the archive names twice is written
    once and counted as ``duplicate``. ``first_hourly`` / ``last_hourly`` span the hourly buckets handed out: the
    period over which the daily buckets are built afterwards.
    """

    def __init__(
        self,
        *,
        target_tenant_key: str,
        sensor_keys: dict[str, str],
        cutoffs: LayerCutoffs | None,
        now: datetime,
    ) -> None:
        if not target_tenant_key:
            msg = "the import of readings needs the target tenant's key"
            raise ValueError(msg)
        self._tenant = target_tenant_key
        self._sensors = dict(sensor_keys)
        self.cutoffs = cutoffs
        self._latest = now + FUTURE_TOLERANCE
        self.imported: dict[BucketSeries, int] = dict.fromkeys(_SERIES, 0)
        self.rebuilt: dict[BucketSeries, int] = dict.fromkeys(_SERIES, 0)
        self.skipped: dict[BucketSeries, dict[str, int]] = {
            series: dict.fromkeys(_ALWAYS_REPORTED + _REPORTED_WHEN_COUNTED, 0) for series in _SERIES
        }
        self.first_hourly: datetime | None = None
        self.last_hourly: datetime | None = None

    def buckets_to_write(self, page: list[ArchivedReading]) -> dict[BucketSeries, list[AggregatedReading]]:
        """The hourly and the daily buckets of *page* this import writes, stamped with the new tenant and sensor."""
        out: dict[BucketSeries, list[AggregatedReading]] = {series: [] for series in _SERIES}
        for reading in page:
            if reading.series == "raw":
                continue
            series: BucketSeries = reading.series
            reason = self._skip_reason(series, reading)
            if reason == "rebuilt":
                self.rebuilt[series] += 1
                continue
            if reason is not None:
                self.skipped[series][reason] += 1
                continue
            out[series].append(
                AggregatedReading(
                    bucket=reading.time,
                    tenant_key=self._tenant,
                    sensor_key=self._sensors[reading.sensor_key],
                    sensor_type=reading.sensor_type,
                    avg_value=reading.avg_value,  # the reader requires all four
                    min_value=reading.min_value,
                    max_value=reading.max_value,
                    sample_count=reading.sample_count,
                )
            )
            if series == "hourly":
                if self.first_hourly is None or reading.time < self.first_hourly:
                    self.first_hourly = reading.time
                if self.last_hourly is None or reading.time > self.last_hourly:
                    self.last_hourly = reading.time
        return out

    def record_written(self, series: BucketSeries, handed_out: int, written: int) -> None:
        """Count what the caller wrote of the *handed_out* buckets; the rest the tenant already had (``duplicate``)."""
        if not 0 <= written <= handed_out:
            msg = f"written {written} of {handed_out} {series} buckets is not possible"
            raise ValueError(msg)
        self.imported[series] += written
        self.skipped[series]["duplicate"] += handed_out - written

    def _skip_reason(self, series: BucketSeries, reading: ArchivedReading) -> str | None:
        """Why the bucket is not written (module docstring, the order), ``"rebuilt"``, or ``None`` to write it."""
        values = (reading.avg_value, reading.min_value, reading.max_value, reading.sample_count)
        if any(value is None for value in values):
            # The reader refuses such a row (``parse_readings_csv``); a caller that skipped it gets no guess.
            msg = f"an archived {series} bucket without its values reached the import"
            raise ValueError(msg)
        if self.cutoffs is None:
            return "retention_too_short"
        if reading.sensor_key not in self._sensors:
            return "unknown_sensor"
        if not all(math.isfinite(value) for value in values[:3]):  # type: ignore[arg-type]
            return "not_finite"
        if reading.time > self._latest:
            return "in_future"
        start, end = (
            (self.cutoffs.hourly, self.cutoffs.raw)
            if series == "hourly"
            else (self.cutoffs.daily, self.cutoffs.daily_end)
        )
        if reading.time < start:
            return "before_cutoff"
        if reading.time >= end:
            return "rebuilt"
        return None

    def report(self) -> dict[str, int]:
        """The report entries (F-34 acceptance-2): written and rebuilt buckets, each skip reason, per series.

        The reasons of :data:`_REPORTED_WHEN_COUNTED` only when they counted a bucket.
        """
        report: dict[str, int] = {}
        for series in _SERIES:
            report[_IMPORTED_KEY[series]] = self.imported[series]
            report[_REBUILT_KEY[series]] = self.rebuilt[series]
            for reason, count in self.skipped[series].items():
                if reason in _ALWAYS_REPORTED or count:
                    report[f"skipped:readings:{series}:{reason}"] = count
        return report
