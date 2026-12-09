"""Which raw readings of a tenant archive an import writes, and from when (F-16, REQ-056 §8.4, #3140).

The import writes the archive's ``raw`` rows (``timeseries/readings.csv``) into the new tenant. Two kinds of
row are skipped and counted, never written:

* **a sensor that is not in the archive** — ``sensor_key`` is a reference into the archive's ``sensors``
  (``tenant_export_engine.py``, ``"sensor_key": _internal("sensors")``); a reading cannot be "cleared" like a
  document reference, so the row is left out (operator decision 2026-11-28);
* **a row before the cut-off** (:func:`readings_cutoff`).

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

from datetime import UTC, datetime, timedelta

from app.domain.models.observation import ArchivedReading, SensorReading

#: The report entries of the readings (REQ-056 §8.4, F-16 acceptance-6) — counts, never keys or values.
REPORT_RAW_IMPORTED = "readings:raw"
REPORT_SKIPPED_UNKNOWN_SENSOR = "skipped:readings:raw:unknown_sensor"
REPORT_SKIPPED_BEFORE_CUTOFF = "skipped:readings:raw:before_cutoff"
REPORT_HOURLY_NOT_IMPORTED = "not_imported:readings:hourly"
REPORT_DAILY_NOT_IMPORTED = "not_imported:readings:daily"
#: Without a time-series database nothing of the part is written; the entry carries the part's rows.
REPORT_SKIPPED_NO_DATABASE = "skipped:no_timeseries_database:timeseries/readings.csv"

_DAY = timedelta(days=1)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _floor_day(value: datetime) -> datetime:
    return (value - ((value - _EPOCH) % _DAY)).astimezone(UTC)


def _ceil_day(value: datetime) -> datetime:
    floor = _floor_day(value)
    return floor if floor == value else floor + _DAY


def readings_cutoff(first_raw: datetime, *, raw_retention: timedelta, now: datetime) -> datetime:
    """The first instant from which the import writes raw rows (module docstring, "The cut-off").

    ``max(first UTC day start at or after now - retention + 1 day, UTC day start after the first raw row's day)``.

    Raises:
        ValueError: a naive instant, or a retention shorter than two days (no full day would be left inside it).
    """
    for name, value in (("first_raw", first_raw), ("now", now)):
        if value.tzinfo is None or value.utcoffset() is None:
            msg = f"{name} must be timezone-aware"
            raise ValueError(msg)
    if raw_retention < 2 * _DAY:
        msg = f"a raw retention of {raw_retention} leaves no full day to import into"
        raise ValueError(msg)
    inside_retention = _ceil_day(now - raw_retention + _DAY)
    after_first_day = _floor_day(first_raw) + _DAY
    return max(inside_retention, after_first_day)


class RawReadingsImport:
    """Maps the archive's raw rows onto the new tenant and counts what it leaves out (module docstring).

    One instance per import: :meth:`rows_to_write` is called page by page, the counters and the written period
    grow with it. Hourly and daily rows are counted as not imported (F-34).
    """

    def __init__(self, *, target_tenant_key: str, sensor_keys: dict[str, str], cutoff: datetime) -> None:
        if not target_tenant_key:
            msg = "the import of readings needs the target tenant's key"
            raise ValueError(msg)
        self._tenant = target_tenant_key
        self._sensors = dict(sensor_keys)
        self.cutoff = cutoff
        self.imported = 0
        self.unknown_sensor = 0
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
            sensor = self._sensors.get(reading.sensor_key)
            if sensor is None:
                self.unknown_sensor += 1
                continue
            if reading.time < self.cutoff:
                self.before_cutoff += 1
                continue
            if reading.value is None:
                # The reader refuses such a row (``parse_readings_csv``); a caller that skipped it gets no guess.
                msg = "a raw reading without a value reached the import"
                raise ValueError(msg)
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
        """The report entries (F-16 acceptance-6): imported raw rows, each skip reason, the aggregates not imported."""
        return {
            REPORT_RAW_IMPORTED: self.imported,
            REPORT_SKIPPED_UNKNOWN_SENSOR: self.unknown_sensor,
            REPORT_SKIPPED_BEFORE_CUTOFF: self.before_cutoff,
            REPORT_HOURLY_NOT_IMPORTED: self.hourly,
            REPORT_DAILY_NOT_IMPORTED: self.daily,
        }
