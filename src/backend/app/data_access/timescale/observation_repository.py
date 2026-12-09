from collections.abc import Generator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import psycopg
import structlog
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.common.datetimes import floor_utc, now_utc
from app.common.log_privacy import log_tenant
from app.data_access.timescale.aggregate_refresh import (
    effective_end_offsets,
    effective_source_retentions,
    refresh_aggregate_bounded,
)
from app.domain.interfaces.observation_repository import IObservationRepository
from app.domain.models.observation import AggregatedReading, ArchivedReading, SensorReading

logger = structlog.get_logger(__name__)

_INSERT_SQL = """
INSERT INTO sensor_readings
    (time, tenant_key, sensor_key, sensor_type, value, unit, source,
     quality_score, raw_value, metadata)
VALUES
    (%(time)s, %(tenant_key)s, %(sensor_key)s, %(sensor_type)s, %(value)s,
     %(unit)s, %(source)s, %(quality_score)s, %(raw_value)s, %(metadata)s)
"""

_QUERY_RAW_SQL = """
SELECT time, tenant_key, sensor_key, sensor_type, value, unit,
       source, quality_score, raw_value, metadata
FROM sensor_readings
WHERE sensor_key = %(sensor_key)s
  AND tenant_key = %(tenant_key)s
  AND time >= %(start)s
  AND time < %(end)s
ORDER BY time DESC
LIMIT %(limit)s
"""

_QUERY_HOURLY_SQL = """
SELECT bucket, tenant_key, sensor_key, sensor_type,
       avg_value, min_value, max_value, sample_count
FROM sensor_hourly
WHERE sensor_key = %(sensor_key)s
  AND tenant_key = %(tenant_key)s
  AND bucket >= %(start)s
  AND bucket < %(end)s
ORDER BY bucket DESC
"""

_QUERY_DAILY_SQL = """
SELECT bucket, tenant_key, sensor_key, sensor_type,
       avg_value, min_value, max_value, sample_count
FROM sensor_daily
WHERE sensor_key = %(sensor_key)s
  AND tenant_key = %(tenant_key)s
  AND bucket >= %(start)s
  AND bucket < %(end)s
ORDER BY bucket DESC
"""

_LATEST_SQL = """
SELECT time, tenant_key, sensor_key, sensor_type, value, unit,
       source, quality_score, raw_value, metadata
FROM sensor_readings
WHERE sensor_key = %(sensor_key)s
  AND tenant_key = %(tenant_key)s
ORDER BY time DESC
LIMIT 1
"""

#: The raw deletes report what they removed and its period: the period is what the aggregates must be
#: refreshed over afterwards (F-16 acceptance-9). Fixed text; the parameters are the keys.
_DELETE_BY_SENSOR_SQL = """
WITH deleted AS (
    DELETE FROM sensor_readings
    WHERE sensor_key = %(sensor_key)s
      AND tenant_key = %(tenant_key)s
    RETURNING time
)
SELECT count(*), min(time), max(time) FROM deleted
"""

_DELETE_BY_TENANT_SQL = """
WITH deleted AS (
    DELETE FROM sensor_readings
    WHERE tenant_key = %(tenant_key)s
    RETURNING time
)
SELECT count(*), min(time), max(time) FROM deleted
"""

#: The tenant export's reads (REQ-056 §8.3, #2138): every series NFR-011 still keeps, each bound to the
#: tenant by ``tenant_key`` in the statement itself. Fixed text — the only parameter is the tenant key.
_EXPORT_SERIES: tuple[tuple[str, str], ...] = (
    (
        "raw",
        """
SELECT time, sensor_key, sensor_type, value, unit, source, quality_score, raw_value, metadata
FROM sensor_readings
WHERE tenant_key = %(tenant_key)s
ORDER BY sensor_type, time, sensor_key
""",
    ),
    (
        "hourly",
        """
SELECT bucket AS time, sensor_key, sensor_type, avg_value, min_value, max_value, sample_count
FROM sensor_hourly
WHERE tenant_key = %(tenant_key)s
ORDER BY bucket, sensor_type, sensor_key
""",
    ),
    (
        "daily",
        """
SELECT bucket AS time, sensor_key, sensor_type, avg_value, min_value, max_value, sample_count
FROM sensor_daily
WHERE tenant_key = %(tenant_key)s
ORDER BY bucket, sensor_type, sensor_key
""",
    ),
)

#: The longest one statement of the export read may run — each ``FETCH`` of the server-side cursor
#: is one. Ends a hung read instead of holding the export run until the task's own limit.
EXPORT_STATEMENT_TIMEOUT = "120s"

#: The continuous aggregates (migration 002) that hold a derived copy of every
#: raw reading, and the only two names resolved to materialisation tables below.
AGGREGATE_VIEWS = ("sensor_hourly", "sensor_daily")

#: Where each aggregate keeps its buckets. A continuous aggregate is a read-only
#: view: ``DELETE FROM sensor_hourly`` is refused, the rows live in an internal
#: materialisation hypertable that TimescaleDB names itself.
_MATERIALIZATION_SQL = """
SELECT view_name, materialization_hypertable_schema, materialization_hypertable_name
FROM timescaledb_information.continuous_aggregates
WHERE view_name = ANY(%(views)s)
  AND view_schema = current_schema()
"""


def resolve_aggregate_tables(cur: psycopg.Cursor) -> dict[str, tuple[str, str]]:
    """The materialisation table of each continuous aggregate, ``{view: (schema, table)}``.

    Raises when one is missing: skipping would report an erasure that left the
    aggregated copy of the data behind (the failure #1793 is about).
    """
    cur.execute(_MATERIALIZATION_SQL, {"views": list(AGGREGATE_VIEWS)})
    found = {row[0]: (row[1], row[2]) for row in cur.fetchall()}  # one row per view: the schema is fixed above
    missing = set(AGGREGATE_VIEWS) - found.keys()
    if missing:
        msg = f"continuous aggregate(s) not found, cannot erase their buckets: {sorted(missing)}"
        raise RuntimeError(msg)
    return found


_HOUR = timedelta(hours=1)
_DAY = timedelta(days=1)


@dataclass(frozen=True)
class _Period:
    """The first and the last instant of the rows one statement touched (both inclusive)."""

    first: datetime
    last: datetime

    def union(self, other: _Period | None) -> _Period:
        if other is None:
            return self
        return _Period(first=min(self.first, other.first), last=max(self.last, other.last))


def _period(row: tuple[Any, ...] | None) -> tuple[int, _Period | None]:
    """``(count, period)`` of a ``SELECT count(*), min(…), max(…)`` row; no period when nothing was touched."""
    if row is None or not row[0]:
        return 0, None
    return int(row[0]), _Period(first=row[1], last=row[2])


def _prepare_params(reading: SensorReading) -> dict:
    params = reading.model_dump()
    if params.get("metadata") is not None:
        import psycopg.types.json

        params["metadata"] = psycopg.types.json.Jsonb(params["metadata"])
    return params


class TimescaleObservationRepository(IObservationRepository):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def insert(self, reading: SensorReading) -> None:
        params = _prepare_params(reading)
        with self._pool.connection() as conn:
            conn.execute(_INSERT_SQL, params)
            conn.commit()

    def insert_batch(self, readings: list[SensorReading]) -> int:
        if not readings:
            return 0

        params_list = [_prepare_params(r) for r in readings]
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.executemany(_INSERT_SQL, params_list)
            conn.commit()

        return len(readings)

    def query_raw(
        self,
        sensor_key: str,
        start: datetime,
        end: datetime,
        tenant_key: str,
        limit: int = 1000,
    ) -> list[SensorReading]:
        params = {
            "sensor_key": sensor_key,
            "tenant_key": tenant_key,
            "start": start,
            "end": end,
            "limit": limit,
        }
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(_QUERY_RAW_SQL, params).fetchall()
        return [SensorReading(**row) for row in rows]

    def query_hourly(
        self,
        sensor_key: str,
        start: datetime,
        end: datetime,
        tenant_key: str,
    ) -> list[AggregatedReading]:
        params = {
            "sensor_key": sensor_key,
            "tenant_key": tenant_key,
            "start": start,
            "end": end,
        }
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(_QUERY_HOURLY_SQL, params).fetchall()
        return [AggregatedReading(**row) for row in rows]

    def query_daily(
        self,
        sensor_key: str,
        start: datetime,
        end: datetime,
        tenant_key: str,
    ) -> list[AggregatedReading]:
        params = {
            "sensor_key": sensor_key,
            "tenant_key": tenant_key,
            "start": start,
            "end": end,
        }
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            rows = cur.execute(_QUERY_DAILY_SQL, params).fetchall()
        return [AggregatedReading(**row) for row in rows]

    def get_latest(
        self,
        sensor_key: str,
        tenant_key: str,
    ) -> SensorReading | None:
        params = {"sensor_key": sensor_key, "tenant_key": tenant_key}
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            row = cur.execute(_LATEST_SQL, params).fetchone()
        if row is None:
            return None
        return SensorReading(**row)

    def _purge_aggregates(
        self, cur: psycopg.Cursor, tenant_key: str, sensor_key: str | None = None
    ) -> tuple[int, _Period | None]:
        """Delete the tenant's (or one sensor's) buckets from the continuous aggregates (#1793).

        Deleting raw rows does not reach them: a bucket is only recomputed when a
        refresh covers its range, and the policies cover the last 3 hours /
        3 days. Buckets older than the raw retention (90 days) cannot be
        recomputed at all — the raw rows they were built from are gone. The
        buckets are therefore deleted explicitly from the materialisation tables,
        by the grouping columns (``tenant_key``, ``sensor_key``) the aggregates
        carry.

        Runs on the caller's cursor, so the raw delete and this one commit or
        roll back together. Returns the buckets removed and the period of the
        **hourly** ones: deleting an hourly bucket marks its day for
        ``sensor_daily`` (measured on TimescaleDB 2.32.1, F-16), so the caller
        refreshes the daily level over it (:meth:`_refresh_deleted`).
        """
        found = resolve_aggregate_tables(cur)
        total = 0
        hourly: _Period | None = None
        for view in AGGREGATE_VIEWS:
            schema, table = found[view]
            condition: sql.Composable = sql.SQL("tenant_key = %(tenant_key)s")
            params = {"tenant_key": tenant_key}
            if sensor_key is not None:
                condition = sql.SQL("{} AND sensor_key = %(sensor_key)s").format(condition)
                params["sensor_key"] = sensor_key
            query = sql.SQL(
                "WITH deleted AS (DELETE FROM {} WHERE {} RETURNING bucket) "
                "SELECT count(*), min(bucket), max(bucket) FROM deleted"
            ).format(sql.Identifier(schema, table), condition)
            count, period = _period(cur.execute(query, params).fetchone())
            total += count
            if view == "sensor_hourly":
                hourly = period
        return total, hourly

    def _refresh_deleted(self, raw: _Period | None, hourly: _Period | None) -> None:
        """Refresh what a raw delete left marked (F-16 acceptance-9) — the one place every delete goes through.

        A raw delete marks its period for ``sensor_hourly``; deleting hourly buckets marks their days for
        ``sensor_daily``. Left open, the next refresh over such a period rebuilds the buckets of **every**
        tenant there, and where the level below holds no rows any more it deletes them (measured, F-16 /
        #3172). So the delete refreshes its own period at once: ``sensor_hourly`` over the deleted raw rows'
        hours, then ``sensor_daily`` over the days of the deleted raw rows and hourly buckets — each
        clamped by :func:`refresh_aggregate_bounded` to the effective retention of its source level
        (hourly only inside the raw retention, daily only inside the hourly one), so no tenant's older
        history is rebuilt from nothing. Runs after the delete committed: a refresh cannot run in a
        transaction and must see the delete.
        """
        if raw is None and hourly is None:
            return
        self._refresh_periods(hourly_period=raw, daily_period=raw.union(hourly) if raw is not None else hourly)

    def _refresh_periods(self, *, hourly_period: _Period | None, daily_period: _Period | None) -> None:
        """``sensor_hourly`` over the hours of *hourly_period*, then ``sensor_daily`` over the days of *daily_period*.

        Each window is widened outward to whole buckets (a refresh refuses a window smaller than one bucket)
        and then clamped to the retention of its source level as the database enforces it now, and its end to the
        last bucket the refresh policy has already passed (``end_offset``): the still filling hour or day is the
        policy's (its start offset covers it on its next runs), never materialised early for every tenant.
        """
        now = now_utc()
        windows: list[tuple[str, datetime, datetime]] = []
        if hourly_period is not None:
            windows.append(
                ("sensor_hourly", floor_utc(hourly_period.first, _HOUR), floor_utc(hourly_period.last, _HOUR) + _HOUR)
            )
        if daily_period is not None:
            windows.append(
                ("sensor_daily", floor_utc(daily_period.first, _DAY), floor_utc(daily_period.last, _DAY) + _DAY)
            )
        with self._pool.connection() as conn:
            conn.autocommit = True
            try:
                for view, start, end in windows:
                    try:
                        retention = effective_source_retentions(conn, now=now)
                        end_offset = effective_end_offsets(conn, now=now)
                        refresh_aggregate_bounded(
                            conn,
                            view,
                            start,
                            end,
                            now=now,
                            source_retention=retention[view],
                            end_offset=end_offset[view],
                        )
                    except Exception:
                        # The period is lost once this returns (a repeated delete removes nothing): name it, so an
                        # operator can refresh it by hand inside the retention.
                        logger.error(
                            "aggregate_refresh_after_change_failed",
                            view=view,
                            start=start.isoformat(),
                            end=end.isoformat(),
                        )
                        raise
            finally:
                conn.autocommit = False

    def delete_by_sensor(
        self,
        sensor_key: str,
        tenant_key: str,
    ) -> int:
        """Delete one sensor's raw readings **and its hourly/daily buckets** (#1793).

        Both keys are required: ``_purge_aggregates`` reads a missing sensor key
        as "every sensor of the tenant", which must never be reachable from here.
        """
        if not sensor_key or not tenant_key:
            msg = "delete_by_sensor needs a sensor key and a tenant key"
            raise ValueError(msg)
        params = {"sensor_key": sensor_key, "tenant_key": tenant_key}
        with self._pool.connection() as conn, conn.cursor() as cur:
            count, raw = _period(cur.execute(_DELETE_BY_SENSOR_SQL, params).fetchone())
            aggregates, hourly = self._purge_aggregates(cur, tenant_key, sensor_key)
            conn.commit()
        logger.info("sensor_aggregates_deleted", sensor_key=sensor_key, buckets=aggregates)
        self._refresh_deleted(raw, hourly)
        return count

    def delete_by_tenant(self, tenant_key: str) -> int:
        """#1769 — every raw reading of a deleted tenant, and (#1793) its aggregate buckets.

        An empty key would match nothing here (``tenant_key`` is ``NOT NULL`` and
        stamped from the tenant context), but the caller validates it anyway.
        Returns the raw rows removed; the aggregate buckets are removed in the
        same transaction whether or not any raw row was left (a tenant whose raw
        data all aged out still has up to 5 years of daily buckets). After the
        commit the deleted period is refreshed (:meth:`_refresh_deleted`, F-16).
        Every tenant deletion, the rollback of a failed import and the sweep of an
        abandoned one come through here.
        """
        if not tenant_key:
            msg = "delete_by_tenant needs a tenant key"
            raise ValueError(msg)
        with self._pool.connection() as conn, conn.cursor() as cur:
            count, raw = _period(cur.execute(_DELETE_BY_TENANT_SQL, {"tenant_key": tenant_key}).fetchone())
            aggregates, hourly = self._purge_aggregates(cur, tenant_key)
            conn.commit()
        logger.info("tenant_aggregates_deleted", tenant=log_tenant(tenant_key), buckets=aggregates)
        self._refresh_deleted(raw, hourly)
        return count

    def raw_retention(self, *, now: datetime) -> timedelta:
        """The raw retention ``sensor_readings`` is kept under, as its effective policy says (F-16 acceptance-2)."""
        with self._pool.connection() as conn:
            conn.autocommit = True
            try:
                return effective_source_retentions(conn, now=now)["sensor_hourly"]
            finally:
                conn.autocommit = False

    def refresh_imported_period(self, first: datetime, last: datetime) -> None:
        """Build the hourly, then the daily buckets of raw rows just written into ``[first, last]`` (F-16 acceptance-4).

        The import writes raw rows only from its cut-off on — a UTC day start inside the raw retention — so
        every tenant still has its raw rows in this period, and rebuilding its buckets there changes nothing
        for anyone else (measured, feature file F-16). The windows are the period's hours and days, clamped
        like every refresh (:meth:`_refresh_periods`).
        """
        if last < first:
            msg = "refresh_imported_period needs first <= last"
            raise ValueError(msg)
        period = _Period(first=first, last=last)
        self._refresh_periods(hourly_period=period, daily_period=period)

    def iter_tenant_readings(self, tenant_key: str, *, page_size: int) -> Generator[list[ArchivedReading]]:
        """The tenant's raw rows, then its hourly and daily buckets, *page_size* rows at a time (#2138).

        One read-only ``REPEATABLE READ`` transaction: the three series are one snapshot, so a
        bucket materialised while the export runs cannot appear next to raw rows it was not built
        from. Server-side cursors stream the rows — nothing holds a tenant's whole history in memory.
        The ``WHERE tenant_key = …`` predicate is the ownership check (MT-010); the pre-#2076 rows
        without a tenant key are never matched (an empty key is refused).
        """
        if not tenant_key:
            msg = "iter_tenant_readings needs a tenant key"
            raise ValueError(msg)
        if page_size < 1:
            msg = "page_size must be positive"
            raise ValueError(msg)
        params = {"tenant_key": tenant_key}
        with self._pool.connection() as conn, conn.transaction():
            with conn.cursor() as setup:
                # Must be the transaction's first statement; ``is_local`` keeps the timeout off the
                # pooled connection's next user.
                setup.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                setup.execute("SELECT set_config('statement_timeout', %s, true)", (EXPORT_STATEMENT_TIMEOUT,))
            for series, query in _EXPORT_SERIES:
                with conn.cursor(name=f"tenant_export_{series}", row_factory=dict_row) as cur:
                    cur.execute(query, params)
                    while rows := cur.fetchmany(page_size):
                        yield [_archived(series, row) for row in rows]

    def is_available(self) -> bool:
        try:
            with self._pool.connection() as conn:
                conn.execute("SELECT 1")
            return True
        except Exception:
            return False


def _archived(series: str, row: dict[str, Any]) -> ArchivedReading:
    return ArchivedReading(**{**row, "series": series})
