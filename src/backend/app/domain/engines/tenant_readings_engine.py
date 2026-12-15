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
* **a row before the first hour inside the raw retention** (:func:`retained_from`, ``before_cutoff``).

The two reasons the review added (F-16) appear in the report only when they counted a row.

**The raw cut-off** (:func:`readings_cutoff`) is where the import starts to have hourly buckets *built* from the raw
rows it wrote: the earliest start of a UTC day (a boundary of the daily bucket) that lies after the archive's first
raw row's day **and** at least one day inside the raw retention of this installation (read from its effective
policy), but not after today. Why both:

* inside the retention with a day to spare — the refresh it starts must find every tenant's raw rows (a refresh
  where the retention has dropped them deletes their hourly values, measured, feature file F-16), also while the
  run's now moves on;
* after the first raw day — that day is only partly covered (the source's retention cut it, or the garden started
  that day): its hourly buckets come from the archive, which built them from the whole day.

**Hourly and daily buckets** (F-34, :class:`ArchivedBucketsImport`). The archive's buckets are layered by these
cut-offs (:func:`layer_cutoffs`), each read from the effective retention of its level on this installation:

==========================================  ====================================  ======================================
period                                      hourly bucket                         daily bucket
==========================================  ====================================  ======================================
from the raw cut-off on                     built from the imported raw rows      built from the hourly buckets
from the daily built-from day on            written as archived                   built from the hourly buckets
from the first day inside the hourly        written as archived                   written as archived
retention on
from the daily cut-off on                   skipped (``before_cutoff``)           written as archived
older                                       skipped                               skipped (``before_cutoff``)
==========================================  ====================================  ======================================

(With the default retentions, newest first; a raw retention longer than the hourly one moves the raw cut-off before
the hourly rows, and only the raw cut-off and the daily built-from day decide what is built.) The daily built-from
day is the first day on which the garden has a complete day of hourly buckets after the import: those come from the
archive's hourly rows (from the day after their first day — that day may be cut) and from the raw cut-off on (built
from the raw rows; raw rows before it build no hourly bucket in the import), so the earlier of the two — but never
before the hourly cut-off, the day after the first day inside the hourly retention. Before it the archived daily
bucket is written (F-34 review 2, SF1: following the first raw row instead counted days as rebuilt that nothing
built when the archive's raw rows reach further back than its hourly rows or the raw cut-off).

"Built" buckets are not written from the archive; the import has them built by a refresh — ``sensor_hourly`` only
from the raw cut-off on, ``sensor_daily`` only from the daily built-from day on — and counts the archived ones as
rebuilt (the last hour and the current day by the refresh policies, as for fresh readings). A refresh further back
would rebuild other tenants' buckets from a level whose rows the retention has removed, and delete them (measured,
feature file F-34, #3172).

**Overlap** (F-34 review). Any later refresh of ``sensor_hourly`` — a deleted sensor or tenant, another import —
may rebuild every hour from the first hour inside the raw retention on, for every tenant, from the raw rows it finds
(``aggregate_refresh.earliest_safe_start``); likewise ``sensor_daily`` from the first day inside the hourly
retention on. A bucket written there without the rows below it would be deleted by such a refresh. So the import
writes the level below from that point on too: raw rows from the first hour inside the raw retention
(:attr:`LayerCutoffs.raw_from`), hourly buckets from the first day inside the hourly retention
(:attr:`LayerCutoffs.hourly_from`). A later refresh then rebuilds the very values written (measured on TimescaleDB
2.32.2: the refresh replaces the written bucket, never adds a second one). What stays exposed is a bucket whose
rows below the archive does not carry — hours before the first raw row when the source kept raw rows for a shorter
time than this installation (or every hour inside the raw retention of an archive without raw rows), days before the
daily built-from day without archived hourly rows (a source that kept hourly rows for a shorter time: up to the
difference of the two retentions, each day until it leaves this installation's hourly retention). A later refresh
there — a deleted sensor or tenant of anyone with buckets in that period, another import — removes them (REQ-056
§8.4 "Grenze").

**The refresh policies' reach** (F-34 review 2, N2, :class:`~app.domain.models.observation.RefreshReach`). A run of
a refresh policy covers the buckets that start at or after ``now - start_offset`` rounded up to the bucket (a bucket
the window's start cuts is left alone — measured on 2.32.2), and its window only moves later. A bucket it may still
cover is rebuilt from the level below on such a run: above the invalidation threshold on the next run that covers
it, below it once any tenant's change marks it (measured). Where the archive has no level below — no raw rows for an
hourly bucket, neither hourly nor raw rows for a daily one — the import writes no such bucket; it is skipped as
``in_refresh_window`` (a written one would be built from nothing and deleted). Where the level below is imported,
the bucket is written: a run that covers it rebuilds the same value (the overlap, below).

Skipped and counted per reason, in this order: a level without a cut-off (its retention is shorter than two days:
no bucket is written at all), a sensor not in the archive, a bucket later than the run's now, a bucket before the
first instant its level is written from, a bucket rebuilt (from the cut-off of its level on), a bucket a refresh
policy may still cover without the level below (``in_refresh_window``), then — only for a bucket that is written —
a value that is not a finite number.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.common.datetimes import ceil_utc, floor_utc
from app.domain.models.observation import (
    AggregatedReading,
    ArchivedReading,
    ReadingRetentions,
    RefreshReach,
    SensorReading,
)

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

_HOUR = timedelta(hours=1)
_DAY = timedelta(days=1)

#: How far a raw row may lie after the run's now and still be written — two installations' clocks apart.
FUTURE_TOLERANCE = timedelta(minutes=5)

#: The shortest raw retention that leaves a full day to import into.
MIN_RAW_RETENTION = 2 * _DAY


def readings_cutoff(first_raw: datetime, *, raw_retention: timedelta, now: datetime) -> datetime | None:
    """The raw cut-off: from here on the hourly buckets are built from the imported raw rows (module docstring).

    ``min(max(first UTC day start at or after now - retention + 1 day, UTC day start after the first raw row's
    day), today's UTC day start)``; a first raw row after *now* counts as *now* (such rows are skipped anyway, and a
    year-9999 instant plus a day does not exist). ``None`` when the retention is shorter than
    :data:`MIN_RAW_RETENTION`: no full day lies inside it, nothing is written.

    The cap at today (F-34 review): a garden whose first raw row is today would otherwise have its cut-off tomorrow,
    so none of its hours would be built from its raw rows.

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
    return min(max(inside_retention, after_first_day), floor_utc(now, _DAY))


def retention_cutoff(retention: timedelta, *, now: datetime) -> datetime | None:
    """The first UTC day start at or after ``now - retention + 1 day``; ``None`` below :data:`MIN_RAW_RETENTION`.

    The day of distance keeps a bucket built by a refresh of this import clear of the next retention run and of
    the refreshes bounded by that retention (``aggregate_refresh.earliest_safe_start``). A retention shorter than
    two days leaves no full day inside it.

    Raises:
        ValueError: a naive *now*.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        msg = "now must be timezone-aware"
        raise ValueError(msg)
    if retention < MIN_RAW_RETENTION:
        return None
    return ceil_utc(now - retention + _DAY, _DAY)


def retained_from(retention: timedelta, width: timedelta, *, now: datetime) -> datetime | None:
    """The start of the first bucket of *width* that lies wholly inside *retention*: ``ceil(now - retention)``.

    The earliest bucket any refresh of the level built from this one may rebuild (``aggregate_refresh.
    earliest_safe_start`` with this retention as the source retention) — so the import writes the rows of this
    level from here on (module docstring, "Overlap"). ``None`` below :data:`MIN_RAW_RETENTION`, as the cut-offs.

    Raises:
        ValueError: a naive *now*.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        msg = "now must be timezone-aware"
        raise ValueError(msg)
    if retention < MIN_RAW_RETENTION:
        return None
    return ceil_utc(now - retention, width)


@dataclass(frozen=True)
class LayerCutoffs:
    """Where each level of the archive's readings is taken from (module docstring, the table)."""

    #: From here on raw rows are written: the first hour inside the raw retention.
    raw_from: datetime
    #: From here on hourly buckets are built from the imported raw rows (:func:`readings_cutoff`, not before
    #: :attr:`hourly_from`); before it they are written as archived. ``None``: the archive has no raw row, every
    #: hourly bucket is written.
    raw: datetime | None
    #: From here on hourly buckets are written: the first day inside the hourly retention.
    hourly_from: datetime
    #: The hourly cut-off (:func:`retention_cutoff`): daily buckets are never built before it.
    hourly: datetime
    #: From here on daily buckets are written as archived. ``None``: the daily retention was not read (an archive
    #: without daily rows, :class:`~app.domain.models.observation.ReadingRetentions`).
    daily: datetime | None
    #: From here on daily buckets are built from the hourly ones — the first day with a complete day of hourly
    #: buckets after the import: ``max(hourly cut-off, min(the day after the first archived hourly row's day, raw
    #: cut-off))``. ``None``: the archive has neither hourly nor raw rows, every daily bucket is written.
    daily_built_from: datetime | None


def layer_cutoffs(
    first_raw: datetime | None,
    first_hourly: datetime | None,
    *,
    retentions: ReadingRetentions,
    now: datetime,
) -> LayerCutoffs | None:
    """The cut-offs of an import, or ``None`` when a level's retention leaves no full day (F-34 acceptance-2).

    Raises:
        ValueError: a naive instant.
    """
    raw_from = retained_from(retentions.raw, _HOUR, now=now)
    hourly_from = retained_from(retentions.hourly, _DAY, now=now)
    hourly = retention_cutoff(retentions.hourly, now=now)
    daily = retention_cutoff(retentions.daily, now=now) if retentions.daily is not None else None
    if raw_from is None or hourly_from is None or hourly is None:
        return None
    if retentions.daily is not None and daily is None:
        return None
    raw = readings_cutoff(first_raw, raw_retention=retentions.raw, now=now) if first_raw is not None else None
    if raw is not None:
        # A raw retention longer than the hourly one: no hour before the hourly retention is built either.
        raw = max(raw, hourly_from)
    # The first complete day of hourly buckets after the import: from the archive's hourly rows, or built from the
    # raw rows from the raw cut-off on — never from raw rows before it (F-34 review 2, SF1).
    complete_hours = [floor_utc(min(first_hourly, now), _DAY) + _DAY] if first_hourly is not None else []
    if raw is not None:
        complete_hours.append(raw)
    daily_built_from = max(hourly, min(complete_hours)) if complete_hours else None
    return LayerCutoffs(
        raw_from=raw_from,
        raw=raw,
        hourly_from=hourly_from,
        hourly=hourly,
        daily=daily,
        daily_built_from=daily_built_from,
    )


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
_REPORTED_WHEN_COUNTED = ("not_finite", "in_future", "retention_too_short", "duplicate", "in_refresh_window")
_WIDTH: dict[BucketSeries, timedelta] = {"hourly": _HOUR, "daily": _DAY}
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
        reach: RefreshReach,
        now: datetime,
    ) -> None:
        if not target_tenant_key:
            msg = "the import of readings needs the target tenant's key"
            raise ValueError(msg)
        self._tenant = target_tenant_key
        self._sensors = dict(sensor_keys)
        self.cutoffs = cutoffs
        self._reach: dict[BucketSeries, datetime | None] = {"hourly": reach.hourly, "daily": reach.daily}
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
        if reading.time > self._latest:
            return "in_future"
        start, end, below = (
            (self.cutoffs.hourly_from, self.cutoffs.raw, self.cutoffs.raw is not None)
            if series == "hourly"
            else (self.cutoffs.daily, self.cutoffs.daily_built_from, self.cutoffs.daily_built_from is not None)
        )
        if start is None:
            # The caller reads the daily retention whenever the archive has daily rows (ReadingRetentions).
            msg = f"an archived {series} bucket reached an import that did not read its level's retention"
            raise ValueError(msg)
        if reading.time < start:
            return "before_cutoff"
        if end is not None and reading.time >= end:
            return "rebuilt"
        reach = self._reach[series]
        if not below and (reach is None or reading.time >= ceil_utc(reach, _WIDTH[series])):
            # A refresh policy run may still cover this bucket and would build it from nothing (module docstring).
            return "in_refresh_window"
        # Only a bucket the import writes needs finite values: a rebuilt one is built from the level below.
        if not all(math.isfinite(value) for value in values[:3]):  # type: ignore[arg-type]
            return "not_finite"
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


type Period = tuple[datetime, datetime]


def imported_refresh_periods(
    raw: RawReadingsImport,
    buckets: ArchivedBucketsImport,
    *,
    raw_cut: datetime | None,
    daily_from: datetime | None,
) -> tuple[Period | None, Period | None]:
    """``(hourly, daily)``: what the import has refreshed after writing — never before its cut-offs (F-34 review).

    ``sensor_hourly`` over the raw rows written from the raw cut-off on; ``sensor_daily`` over the days of the raw
    rows and hourly buckets written, from *daily_from* (the daily built-from day) on. A refresh further back would
    rebuild every tenant's buckets there, also those whose rows below no longer exist (module docstring); the rows
    written there (the overlap) are for a later refresh to find, not for this one. ``None`` for a level with
    nothing to refresh.
    """
    hourly: Period | None = None
    if (
        raw_cut is not None
        and raw.first_written is not None
        and raw.last_written is not None
        and raw.last_written >= raw_cut
    ):
        hourly = (max(raw.first_written, raw_cut), raw.last_written)
    daily: Period | None = None
    spans = [
        (first, last)
        for first, last in ((raw.first_written, raw.last_written), (buckets.first_hourly, buckets.last_hourly))
        if first is not None and last is not None
    ]
    if daily_from is not None and spans:
        last = max(span[1] for span in spans)
        first = max(min(span[0] for span in spans), daily_from)
        if last >= first:
            daily = (first, last)
    return hourly, daily


def policy_window_refresh_periods(
    raw: RawReadingsImport, buckets: ArchivedBucketsImport, *, reach: RefreshReach
) -> tuple[Period | None, Period | None]:
    """``(hourly, daily)``: the import's own data inside the refresh policies' windows, rebuilt once more (#3243).

    TimescaleDB's own policy jobs cannot take the readings write lock: a run between two pages of the import builds a
    bucket of its window from part of the rows below it, and the import then skips its archived bucket there (``NOT
    EXISTS``) — measured for a garden whose first hourly bucket lay two days back, the daily job between two pages.
    The policy's next run may come after the bucket has left its window. So the import, at its end, refreshes what a
    policy run does: ``sensor_hourly`` over the raw rows it wrote from the hourly policy's reach on, ``sensor_daily``
    over the raw rows and hourly buckets it wrote from the daily policy's reach on — each from the first bucket wholly
    inside the reach (``ceil``, as a policy run rounds), so nothing beyond what the policy itself rebuilds. ``None``
    for a level whose policy has no start offset (it reaches every bucket) or where the import wrote nothing there.
    """
    hourly: Period | None = None
    if reach.hourly is not None and raw.first_written is not None and raw.last_written is not None:
        start = max(floor_utc(raw.first_written, _HOUR), ceil_utc(reach.hourly, _HOUR))
        if raw.last_written >= start:
            hourly = (start, raw.last_written)
    daily: Period | None = None
    spans = [
        (first, last)
        for first, last in ((raw.first_written, raw.last_written), (buckets.first_hourly, buckets.last_hourly))
        if first is not None and last is not None
    ]
    if reach.daily is not None and spans:
        last = max(span[1] for span in spans)
        start = max(floor_utc(min(span[0] for span in spans), _DAY), ceil_utc(reach.daily, _DAY))
        if last >= start:
            daily = (start, last)
    return hourly, daily
