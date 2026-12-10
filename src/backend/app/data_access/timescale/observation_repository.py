import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

import psycopg
import structlog
from psycopg import sql
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.common.datetimes import floor_utc, now_utc
from app.common.log_privacy import log_tenant, loggable_error
from app.data_access.timescale.aggregate_refresh import (
    SOURCE_RELATION,
    RefreshWindow,
    bounded_refresh_window,
    effective_end_offsets,
    effective_retentions,
    effective_source_retentions,
    effective_start_offsets,
    refresh_aggregate_bounded,
)
from app.domain.engines.tenant_readings_engine import layer_cutoffs
from app.domain.interfaces.observation_repository import (
    AggregateLayoutError,
    IObservationRepository,
    ReadingsWriteLock,
    ReadingsWriteLockError,
)
from app.domain.models.observation import (
    AggregatedReading,
    ArchivedReading,
    PendingRefreshRun,
    ReadingRetentions,
    RefreshReach,
    SensorReading,
)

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


#: What the tenant import writes into each materialisation table, column by column with the type
#: ``information_schema.columns`` reports (F-34 acceptance-5; measured on TimescaleDB 2.32: ``SUM`` of a bigint
#: makes the daily ``sample_count`` numeric). The import writes only into exactly this layout: a TimescaleDB
#: upgrade that changes it fails the import before any reading is written, instead of writing buckets the
#: aggregates would read differently.
ARCHIVED_BUCKET_LAYOUT: dict[str, dict[str, str]] = {
    view: {
        "bucket": "timestamp with time zone",
        "tenant_key": "character varying",
        "sensor_key": "character varying",
        "sensor_type": "character varying",
        "avg_value": "double precision",
        "min_value": "double precision",
        "max_value": "double precision",
        "sample_count": count_type,
    }
    for view, count_type in (("sensor_hourly", "bigint"), ("sensor_daily", "numeric"))
}

_LAYOUT_COLUMNS_SQL = """
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_schema = %(schema)s AND table_name = %(table)s
"""

_MATERIALIZED_ONLY_SQL = """
SELECT view_name, materialized_only
FROM timescaledb_information.continuous_aggregates
WHERE view_name = ANY(%(views)s)
  AND view_schema = current_schema()
"""

#: How each aggregate buckets its rows (migration 002): ``time_bucket`` of one hour / one day, no origin, offset or
#: time zone — the boundaries the archived buckets are checked against (``tenant_export_engine``) and written on.
#: Read from TimescaleDB's catalogue (``continuous_aggs_bucket_function``, measured on 2.32); an upgrade that moves
#: it fails the check, and with it the import, before any reading is written (F-34 review).
_BUCKET_WIDTHS: dict[str, timedelta] = {"sensor_hourly": timedelta(hours=1), "sensor_daily": timedelta(days=1)}

_BUCKET_FUNCTION_SQL = """
SELECT ca.user_view_name, bf.bucket_width::interval, bf.bucket_origin, bf.bucket_offset, bf.bucket_timezone
FROM _timescaledb_catalog.continuous_agg ca
JOIN _timescaledb_catalog.continuous_aggs_bucket_function bf ON bf.mat_hypertable_id = ca.mat_hypertable_id
WHERE ca.user_view_name = ANY(%(views)s)
  AND ca.user_view_schema = current_schema()
"""

#: The series of an archive whose rows are written as buckets, and the aggregate each belongs to.
_SERIES_VIEW: dict[str, str] = {"hourly": "sensor_hourly", "daily": "sensor_daily"}

#: One archived bucket, written unless the tenant already has it (same instant, sensor and type) — the
#: materialisation tables carry no unique index (measured), so an archive naming a bucket twice would show it
#: twice. The table is composed from the resolved identifier; every value is a parameter, typed (a parameter
#: used twice is otherwise ambiguous to the server).
_INSERT_BUCKET_SQL = (
    "INSERT INTO {table} "
    "(bucket, tenant_key, sensor_key, sensor_type, avg_value, min_value, max_value, sample_count) "
    "SELECT %(bucket)s::timestamptz, %(tenant_key)s::varchar, %(sensor_key)s::varchar, %(sensor_type)s::varchar, "
    "%(avg_value)s::double precision, %(min_value)s::double precision, %(max_value)s::double precision, "
    "%(sample_count)s::bigint "
    "WHERE NOT EXISTS (SELECT 1 FROM {table} WHERE tenant_key = %(tenant_key)s::varchar "
    "AND bucket = %(bucket)s::timestamptz AND sensor_key = %(sensor_key)s::varchar "
    "AND sensor_type = %(sensor_type)s::varchar)"
)


def aggregate_layout_problem(cur: psycopg.Cursor) -> str | None:
    """Why the import cannot write buckets into the aggregates, or ``None`` (F-34 acceptance-5).

    A missing aggregate, one that does not read only materialised buckets (``materialized_only = false`` adds
    rows built at query time from raw rows, beside the written ones), one that does not bucket as
    :data:`_BUCKET_WIDTHS` says, or a materialisation table whose columns or types are not
    :data:`ARCHIVED_BUCKET_LAYOUT`.
    """
    try:
        found = resolve_aggregate_tables(cur)
    except RuntimeError as exc:
        return str(exc)
    flags: dict[str, bool] = dict(cur.execute(_MATERIALIZED_ONLY_SQL, {"views": list(AGGREGATE_VIEWS)}).fetchall())
    try:
        rows = cur.execute(_BUCKET_FUNCTION_SQL, {"views": list(AGGREGATE_VIEWS)}).fetchall()
        buckets = {row[0]: tuple(row[1:]) for row in rows}
    except psycopg.Error:
        return "the bucket function of the aggregates cannot be read from TimescaleDB's catalogue"
    for view in AGGREGATE_VIEWS:
        if flags.get(view) is not True:
            return f"{view} does not read only materialised buckets (materialized_only is not true)"
        if buckets.get(view) != (_BUCKET_WIDTHS[view], None, None, None):
            return f"{view} does not bucket by whole UTC {'hours' if view == 'sensor_hourly' else 'days'}"
        schema, table = found[view]
        columns: dict[str, str] = dict(cur.execute(_LAYOUT_COLUMNS_SQL, {"schema": schema, "table": table}).fetchall())
        if columns != ARCHIVED_BUCKET_LAYOUT[view]:
            return f"the materialisation table of {view} does not have the columns the import writes"
    return None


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

    def from_(self, start: datetime | None) -> _Period | None:
        """The part of the period from *start* on (``None`` if it ends before); ``None`` *start*: all of it."""
        if start is None or self.first >= start:
            return self
        return _Period(first=start, last=self.last) if self.last >= start else None


def _period(row: tuple[Any, ...] | None) -> tuple[int, _Period | None]:
    """``(count, period)`` of a ``SELECT count(*), min(…), max(…)`` row; no period when nothing was touched."""
    if row is None or not row[0]:
        return 0, None
    return int(row[0]), _Period(first=row[1], last=row[2])


# ── #3243: the refresh a delete owes, recorded in its transaction (migration 004) ──

#: One pending refresh: the windows a delete owes, already bucket-aligned and clipped at the delete. Fixed text.
_OUTBOX_INSERT_SQL = """
INSERT INTO aggregate_refresh_outbox (hourly_start, hourly_end, daily_start, daily_end)
VALUES (%(hourly_start)s, %(hourly_end)s, %(daily_start)s, %(daily_end)s)
RETURNING id
"""

_OUTBOX_COLUMNS = "id, hourly_start, hourly_end, daily_start, daily_end, attempt_count"

#: The next row no other worker holds and this run has not taken (*seen*): never tried first, then the one whose last
#: attempt lies furthest back, then the oldest. A failed row moves behind every row not yet tried — rows that keep
#: failing at the front cannot keep a newer row from its turn (#3243 review S1). The lock lasts until the claiming
#: transaction ends.
_OUTBOX_CLAIM_NEXT_SQL = f"""
SELECT {_OUTBOX_COLUMNS}
FROM aggregate_refresh_outbox
WHERE id <> ALL(%(seen)s::bigint[])
ORDER BY last_attempt_at NULLS FIRST, id
LIMIT 1
FOR UPDATE SKIP LOCKED
"""  # noqa: S608 - a module constant, no input

#: One row by its id; waits while a worker holds it (the drain of a delete's own row).
_OUTBOX_CLAIM_ONE_SQL = f"""
SELECT {_OUTBOX_COLUMNS}
FROM aggregate_refresh_outbox
WHERE id = %(id)s
FOR UPDATE
"""  # noqa: S608 - a module constant, no input

_OUTBOX_DONE_SQL = "DELETE FROM aggregate_refresh_outbox WHERE id = %(id)s"

#: The advisory lock between "a tenant import writes readings" and "a refresh runs" (#3243 review S2, re-review S1).
#: An import's readings phase holds it exclusively for its whole duration — imports write their readings one after
#: another, since one import's own refresh between two pages of another builds a partial hour too (measured). The
#: catch-up and the drain only *try* it, per claimed row, inside the claiming transaction — busy means a write or
#: another refresh is under way, and the row waits for the next run. A fixed key of this application; nothing else in
#: the database takes advisory locks.
READINGS_WRITE_LOCK = 3_243_000_001

_TRY_REFRESH_LOCK_SQL = "SELECT pg_try_advisory_xact_lock(%s)"
_TRY_WRITE_LOCK_SQL = "SELECT pg_try_advisory_lock(%s)"

#: How long an import waits for the readings write lock before it fails (another import's readings phase, or one
#: row's refresh): an import's readings phase of a large garden takes minutes; an hour of waiting means something hangs.
READINGS_LOCK_WAIT = timedelta(hours=1)
#: How often a waiting import tries the lock again, and how often it beats meanwhile (the stale sweep takes a run
#: whose heartbeat stopped for six hours; a blocking wait would stop it).
READINGS_LOCK_POLL_SECONDS = 1.0
READINGS_LOCK_BEAT_SECONDS = 30.0
#: The lock connection's connect timeout, as the pool's (psycopg_pool's default ``timeout``).
_LOCK_CONNECT_TIMEOUT_SECONDS = 30

#: From this many failed attempts on, each further failure of a row is logged as ``aggregate_refresh_pending_stuck``
#: (warning): a cause that does not go away by itself, for an operator to read in ``last_error``.
STUCK_AFTER_ATTEMPTS = 5
#: From this many soft-time-limit interruptions on, each further one is logged as ``aggregate_refresh_pending_stuck``
#: too: a refresh that does not finish within the task's limit never will, and it is taken again on every run.
STUCK_AFTER_INTERRUPTIONS = 2

#: How long the drain of a delete's own row waits for a worker that holds it; the worker's refresh is bounded by the
#: same windows, so this only ends a wait on a claim that hangs. The row then stays for the catch-up task.
_DRAIN_LOCK_TIMEOUT = "300s"

_OUTBOX_FAILED_SQL = """
UPDATE aggregate_refresh_outbox
SET attempt_count = attempt_count + 1, last_attempt_at = clock_timestamp(), last_error = %(error)s
WHERE id = %(id)s
RETURNING attempt_count
"""

#: A run the soft time limit cut short: not a failed attempt (nothing failed), but its time moves the row behind the
#: rows not tried since, and its count makes a refresh that never finishes visible.
_OUTBOX_INTERRUPTED_SQL = """
UPDATE aggregate_refresh_outbox
SET interrupted_count = interrupted_count + 1, last_attempt_at = clock_timestamp()
WHERE id = %(id)s
RETURNING interrupted_count
"""

#: The levels the two aggregates are built from: what a refresh window is clipped by (and an import's cut-offs).
_SOURCE_RELATIONS = tuple(dict.fromkeys(SOURCE_RELATION.values()))


@dataclass(frozen=True)
class _Bounds:
    """The source retentions and policy end offsets a delete clips its windows by, read at the delete."""

    retentions: dict[str, timedelta]
    end_offsets: dict[str, timedelta]

    def source_retention(self, view: str) -> timedelta:
        return self.retentions[SOURCE_RELATION[view]]


@dataclass(frozen=True)
class _PendingRefresh:
    """One outbox row: its id, its windows (hourly first) and the attempts made so far."""

    id: int
    windows: tuple[RefreshWindow, ...]
    attempt_count: int


def _pending(row: tuple[Any, ...]) -> _PendingRefresh:
    row_id, hourly_start, hourly_end, daily_start, daily_end, attempts = row
    windows: list[RefreshWindow] = []
    if hourly_start is not None:
        windows.append(RefreshWindow(view="sensor_hourly", start=hourly_start, end=hourly_end))
    if daily_start is not None:
        windows.append(RefreshWindow(view="sensor_daily", start=daily_start, end=daily_end))
    return _PendingRefresh(id=int(row_id), windows=tuple(windows), attempt_count=int(attempts))


def _bucket_windows(hourly_period: _Period | None, daily_period: _Period | None) -> list[RefreshWindow]:
    """``sensor_hourly`` over the whole UTC hours of *hourly_period*, then ``sensor_daily`` over the whole UTC days of
    *daily_period* — widened outward: a refresh refuses a window smaller than one bucket."""
    windows: list[RefreshWindow] = []
    if hourly_period is not None:
        start, end = floor_utc(hourly_period.first, _HOUR), floor_utc(hourly_period.last, _HOUR) + _HOUR
        windows.append(RefreshWindow(view="sensor_hourly", start=start, end=end))
    if daily_period is not None:
        start, end = floor_utc(daily_period.first, _DAY), floor_utc(daily_period.last, _DAY) + _DAY
        windows.append(RefreshWindow(view="sensor_daily", start=start, end=end))
    return windows


def _delete_bounds(conn: psycopg.Connection, *, now: datetime, required: bool) -> _Bounds | None:
    """The effective source retentions and end offsets at *now*, read on the delete's connection.

    ``None`` when a source level's retention policy has no readable age (``drop_created_before``) and *required* is
    false: the windows are then stored as the delete's period in whole buckets, and the catch-up clips them when it
    runs — it fails on the same policy and keeps the row until an operator fixes it. *required* (an abandoned import,
    whose cut-offs need the retentions) raises instead, before anything is deleted.
    """
    try:
        retentions = effective_retentions(conn, now=now, relations=_SOURCE_RELATIONS)
    except RuntimeError:
        if required:
            raise
        logger.warning("aggregate_refresh_bounds_unreadable_at_delete")
        return None
    return _Bounds(retentions=retentions, end_offsets=effective_end_offsets(conn, now=now))


def _owed_windows(
    raw: _Period | None,
    hourly: _Period | None,
    bounds: _Bounds | None,
    *,
    now: datetime,
    abandoned_import: bool,
) -> list[RefreshWindow]:
    """What a delete left marked (F-16 acceptance-9), as refresh windows clipped at *now* (#3243).

    A raw delete marks its period for ``sensor_hourly``; deleting hourly buckets marks their days for
    ``sensor_daily``. Left open, the next refresh over such a period rebuilds the buckets of **every** tenant there,
    and where the level below holds no rows any more it deletes them (measured, F-16 / #3172). So the delete owes a
    refresh of ``sensor_hourly`` over the deleted raw rows' hours, then of ``sensor_daily`` over the days of the
    deleted raw rows and hourly buckets — each clipped like :func:`refresh_aggregate_bounded` clips it (hourly only
    inside the raw retention, daily only inside the hourly one, neither past the policy's ``end_offset``), so no
    tenant's older history is rebuilt from nothing. An *abandoned_import* bounds both from below by the import's
    cut-offs (:meth:`TimescaleObservationRepository.delete_by_tenant`).
    """
    hourly_from: datetime | None = None
    daily_from: datetime | None = None
    if abandoned_import and bounds is not None:
        cutoffs = layer_cutoffs(
            raw.first if raw is not None else None,
            hourly.first if hourly is not None else None,
            retentions=ReadingRetentions(
                raw=bounds.retentions["sensor_readings"], hourly=bounds.retentions["sensor_hourly"], daily=None
            ),
            now=now,
        )
        # ``None``: a raw retention under two days — the import wrote no reading at all, and no bucket it could own.
        # Otherwise both bounds exist whenever there is a period to bound.
        if cutoffs is not None:
            hourly_from, daily_from = cutoffs.raw, cutoffs.daily_built_from
    if raw is None and hourly is None:
        return []
    daily = raw.union(hourly) if raw is not None else hourly
    hourly_period = raw.from_(hourly_from) if raw is not None else None
    daily_period = daily.from_(daily_from) if daily is not None else None
    windows = _bucket_windows(hourly_period, daily_period)
    if bounds is None:
        return windows
    clipped: list[RefreshWindow] = []
    for window in windows:
        kept = bounded_refresh_window(
            window.view,
            window.start,
            window.end,
            now=now,
            source_retention=bounds.source_retention(window.view),
            end_offset=bounds.end_offsets[window.view],
        )
        if kept is not None:
            clipped.append(kept)
    return clipped


def _record_pending(cur: psycopg.Cursor, windows: list[RefreshWindow]) -> int | None:
    """Write *windows* as one outbox row on the delete's cursor; its id, or ``None`` when nothing is owed."""
    if not windows:
        return None
    by_view = {window.view: window for window in windows}
    hourly, daily = by_view.get("sensor_hourly"), by_view.get("sensor_daily")
    row = cur.execute(
        _OUTBOX_INSERT_SQL,
        {
            "hourly_start": hourly.start if hourly is not None else None,
            "hourly_end": hourly.end if hourly is not None else None,
            "daily_start": daily.start if daily is not None else None,
            "daily_end": daily.end if daily is not None else None,
        },
    ).fetchone()
    if row is None:  # ``RETURNING`` always yields the row; a driver that did not would lose nothing silently here
        msg = "the outbox insert returned no id"
        raise RuntimeError(msg)
    return int(row[0])


def _prepare_params(reading: SensorReading) -> dict:
    params = reading.model_dump()
    if params.get("metadata") is not None:
        import psycopg.types.json

        params["metadata"] = psycopg.types.json.Jsonb(params["metadata"])
    return params


def _cancel_running_statement(conn: psycopg.Connection[Any]) -> None:
    """Cancel the statement *conn* is running and wait until the server reports it ended (#3243 re-review B1).

    Residual: when the cancel itself fails (the cancel request cannot reach the server within its timeout, or *conn*
    is lost while it waits), the failure is only logged — the statement may still run on the server. The caller's
    exception travels on regardless, and the claiming transaction (``_process_pending``) then ends — the interruption
    or the failure is committed, or the pool rolls it back —, which frees :data:`READINGS_WRITE_LOCK` under the still
    running refresh. Holding the lock instead would mean keeping the claim open until a statement this client can no
    longer reach has ended, which nothing here can observe; it is the same gap as the worker's death
    (``_process_pending``): an import that takes the lock meanwhile may have that refresh build a bucket between two
    of its pages — the case the lock exists for.
    """
    try:
        conn.cancel_safe(timeout=10)
        pgconn = conn.pgconn
        while pgconn.get_result() is not None:  # the cancelled statement's error: it has ended on the server
            pass
    except Exception as exc:  # noqa: BLE001 - the exception that interrupted the statement travels on
        logger.warning("aggregate_refresh_cancel_failed", error_type=type(exc).__name__)


class _HeldReadingsLock(ReadingsWriteLock):
    """The readings write lock, held by the session of *conn*: held as long as that session lives."""

    def __init__(self, conn: psycopg.Connection[Any]) -> None:
        self._conn = conn

    def verify(self) -> None:
        try:
            self._conn.execute("SELECT 1")
        except psycopg.Error as exc:
            logger.error("tenant_import.readings_lock_lost", error_type=type(exc).__name__)
            msg = "the connection holding the readings write lock was lost"
            raise ReadingsWriteLockError(msg) from exc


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
        owes a refresh of the daily level over it (:func:`_owed_windows`).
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

    def _delete_and_record(
        self,
        delete_sql: str,
        params: dict[str, str],
        *,
        tenant_key: str,
        sensor_key: str | None,
        abandoned_import: bool,
    ) -> tuple[int, int, int | None]:
        """Delete the raw rows and buckets and record the refresh they owe, in one transaction (F-16, #3243).

        Returns ``(raw rows, buckets, outbox id)``; no id when the delete owes no refresh. The delete and its
        outbox row commit or roll back together: a delete that is not committed owes nothing, one that is has its
        windows stored before anything can fail. The retentions and end offsets the windows are clipped by are read
        first, on the same connection: an abandoned import's cut-offs cannot be derived without them (they come
        from the deleted rows, which are gone afterwards), so there a policy without a readable age fails the
        delete before anything is removed — retryable, nothing lost.
        """
        now = now_utc()
        with self._pool.connection() as conn, conn.cursor() as cur:
            bounds = _delete_bounds(conn, now=now, required=abandoned_import)
            count, raw = _period(cur.execute(delete_sql, params).fetchone())
            aggregates, hourly = self._purge_aggregates(cur, tenant_key, sensor_key)
            windows = _owed_windows(raw, hourly, bounds, now=now, abandoned_import=abandoned_import)
            outbox_id = _record_pending(cur, windows)
            conn.commit()
        return count, aggregates, outbox_id

    def _refresh_periods(self, *, hourly_period: _Period | None, daily_period: _Period | None) -> None:
        """``sensor_hourly`` over the hours of *hourly_period*, then ``sensor_daily`` over the days of *daily_period*.

        Each window is widened outward to whole buckets (a refresh refuses a window smaller than one bucket) and
        refreshed by :meth:`_run_refreshes`.
        """
        self._run_refreshes(_bucket_windows(hourly_period, daily_period))

    def _run_refreshes(self, windows: list[RefreshWindow], stop_on: tuple[type[BaseException], ...] = ()) -> None:
        """Refresh each of *windows* in order — the one place an application refresh after a change runs.

        Each window is clamped to the retention of its source level as the database enforces it **now**, and its end
        to the last bucket the refresh policy has already passed (``end_offset``): the still filling hour or day is
        the policy's (its start offset covers it on its next runs), never materialised early for every tenant. A
        window recorded by a delete hours ago is clamped again here (#3243): the retention has moved on since, and a
        refresh before it deletes other tenants' history (#3172). Raises on the first failure.

        Any exception that arrives while a statement runs — *stop_on*, the task's soft time limit raised by a signal,
        is one — cancels that statement on the server and waits until the server has ended it, so no lock is given up
        under a refresh still running (measured: without the cancel the statement went on, and the write lock was
        free 0.01 s later). An exception of *stop_on* is not logged as a failed refresh.
        """
        if not windows:
            return
        now = now_utc()
        with self._pool.connection() as conn:
            # The procedure refuses a transaction block.
            conn.autocommit = True
            try:
                for window in windows:
                    try:
                        retention = effective_source_retentions(conn, now=now)
                        end_offset = effective_end_offsets(conn, now=now)
                        refresh_aggregate_bounded(
                            conn,
                            window.view,
                            window.start,
                            window.end,
                            now=now,
                            source_retention=retention[window.view],
                            end_offset=end_offset[window.view],
                        )
                    except stop_on:
                        raise
                    except Exception:
                        logger.error(
                            "aggregate_refresh_after_change_failed",
                            view=window.view,
                            start=window.start.isoformat(),
                            end=window.end.isoformat(),
                        )
                        raise
            except BaseException:
                if conn.info.transaction_status == TransactionStatus.ACTIVE:
                    _cancel_running_statement(conn)
                raise
            finally:
                # Only an idle connection takes the reset: a lost one refuses it ("the connection is lost"), one with a
                # statement still running too ("connection in transaction status ACTIVE", measured) — either would
                # replace the exception on its way out. The pool discards a connection that is not idle.
                if conn.info.transaction_status == TransactionStatus.IDLE:
                    conn.autocommit = False

    def _process_pending(
        self,
        claim_sql: str,
        params: dict[str, object],
        *,
        lock_timeout: str | None = None,
        stop_on: tuple[type[BaseException], ...] = (),
    ) -> tuple[int, bool] | Literal["none", "deferred"]:
        """Claim one outbox row by *claim_sql*, refresh its windows, then remove it or record the failure (#3243).

        ``(row id, refreshed)``; ``"none"`` when there is no row to claim; ``"deferred"`` when
        :data:`READINGS_WRITE_LOCK` is taken — a tenant import is writing readings, or another worker refreshes a row
        of the outbox — nothing is claimed then. Two connections: the claiming one first tries the write lock and then
        holds the row lock (``FOR UPDATE``), both until its transaction ends; the refresh runs on a second connection
        in autocommit mode — ``refresh_continuous_aggregate`` cannot run inside a transaction block. The claiming
        transaction ends after the refresh returned or raised; an exception during the refresh statement cancels the
        statement first (:meth:`_run_refreshes`). What the client cannot cover is the worker's death (the hard time
        limit, ``SIGKILL``, a lost node): the server ends the claiming transaction — and the locks — when it notices
        the closed connection, while the refresh statement on the other connection may still run until it finishes or
        next writes to the client. A second worker skips the locked row (``SKIP LOCKED``) or, draining it by id,
        waits for it. The row goes only after both windows were refreshed; a failure keeps its windows, adds an
        attempt, its time and the error, and a later run tries again. An exception of *stop_on* (the task's soft time
        limit) is not a failure of the row: the row counts an interruption and its time
        (:data:`_OUTBOX_INTERRUPTED_SQL`), and the exception ends the run.
        """
        with self._pool.connection() as claim:
            if lock_timeout is not None:
                # ``is_local``: the timeout ends with this transaction, the pooled connection's next user has none.
                claim.execute("SELECT set_config('lock_timeout', %s, true)", (lock_timeout,))
            free = claim.execute(_TRY_REFRESH_LOCK_SQL, (READINGS_WRITE_LOCK,)).fetchone()
            if free is None or not free[0]:
                claim.rollback()
                return "deferred"
            row = claim.execute(claim_sql, params).fetchone()
            if row is None:
                claim.rollback()
                return "none"
            pending = _pending(row)
            try:
                self._run_refreshes(list(pending.windows), stop_on)
            except stop_on:
                # The statement is cancelled (above); count the interruption in the claim's own transaction — it
                # still holds the row, so no other worker's claim can make this wait — then end it, and the locks.
                self._record_interruption(claim, pending.id)
                raise
            except Exception as exc:  # noqa: BLE001 - recorded on the row and retried by a later run
                failed = claim.execute(_OUTBOX_FAILED_SQL, {"id": pending.id, "error": loggable_error(exc)}).fetchone()
                claim.commit()
                attempt = int(failed[0]) if failed is not None else pending.attempt_count + 1
                logger.error(
                    "aggregate_refresh_pending_failed",
                    outbox_id=pending.id,
                    attempt=attempt,
                    error_type=type(exc).__name__,
                )
                if attempt >= STUCK_AFTER_ATTEMPTS:
                    logger.warning(
                        "aggregate_refresh_pending_stuck", outbox_id=pending.id, reason="failed", attempt=attempt
                    )
                return pending.id, False
            claim.execute(_OUTBOX_DONE_SQL, {"id": pending.id})
            claim.commit()
        logger.info("aggregate_refresh_pending_done", outbox_id=pending.id, attempts=pending.attempt_count + 1)
        return pending.id, True

    @staticmethod
    def _record_interruption(claim: psycopg.Connection[Any], outbox_id: int) -> None:
        try:
            row = claim.execute(_OUTBOX_INTERRUPTED_SQL, {"id": outbox_id}).fetchone()
            claim.commit()
        except Exception as exc:  # noqa: BLE001 - the time limit is the error that travels on
            logger.warning(
                "aggregate_refresh_interruption_not_recorded", outbox_id=outbox_id, error_type=type(exc).__name__
            )
            return
        interrupted = int(row[0]) if row is not None else 1
        logger.warning("aggregate_refresh_pending_interrupted", outbox_id=outbox_id, interrupted=interrupted)
        if interrupted >= STUCK_AFTER_INTERRUPTIONS:
            logger.warning(
                "aggregate_refresh_pending_stuck", outbox_id=outbox_id, reason="time_limit", interrupted=interrupted
            )

    def _drain_pending_refresh(
        self, outbox_id: int, stop_on: tuple[type[BaseException], ...] = ()
    ) -> Literal["done", "deferred", "failed"]:
        """Refresh the delete's own outbox row now: ``"done"`` when it is gone (refreshed here or by a worker).

        ``"deferred"`` when :data:`READINGS_WRITE_LOCK` is taken — a tenant import is writing readings, or *any*
        refresh of the outbox runs (the beat's, for whatever row: the lock is exclusive among refreshers too); the
        drain does not wait and leaves the row to the catch-up task. A row a claim still holds without that lock is
        waited for at most :data:`_DRAIN_LOCK_TIMEOUT`. ``"failed"`` when the refresh failed, or the outbox connection
        itself: the row stays for the catch-up task. The delete has committed with its row either way, so the caller's
        delete stands — and the catch-up, like the drain, never refreshes while an import writes readings. An
        exception of *stop_on* (the task's soft time limit) is the catch-up's case too (:meth:`_process_pending`):
        the row counts an interruption, not a failed attempt, and the exception travels on to the caller.
        """
        try:
            outcome = self._process_pending(
                _OUTBOX_CLAIM_ONE_SQL, {"id": outbox_id}, lock_timeout=_DRAIN_LOCK_TIMEOUT, stop_on=stop_on
            )
        except psycopg.Error as exc:
            logger.error("aggregate_refresh_drain_failed", outbox_id=outbox_id, error_type=type(exc).__name__)
            return "failed"
        if outcome == "deferred":
            return "deferred"
        if outcome == "none" or (isinstance(outcome, tuple) and outcome[1]):
            return "done"
        return "failed"

    def process_pending_refreshes(
        self, *, limit: int, stop_on: tuple[type[BaseException], ...] = ()
    ) -> PendingRefreshRun:
        """Refresh up to *limit* pending outbox rows, each at most once per run (#3243).

        Rows never tried come first, then the one tried longest ago (:data:`_OUTBOX_CLAIM_NEXT_SQL`), so failing rows
        cannot starve newer ones. Rows another worker holds are skipped; a row that fails stays for a later run and
        the run goes on with the next. The run stops early when a tenant import is writing readings (``deferred``) or
        on an exception of *stop_on*, which it re-raises after leaving its row untouched. The exclusive lock makes the
        refreshes of two workers run one after the other; the second one's run ends ``deferred``.
        """
        if limit < 1:
            msg = "process_pending_refreshes needs a positive limit"
            raise ValueError(msg)
        refreshed = failed = 0
        seen: list[int] = []
        for _ in range(limit):
            outcome = self._process_pending(_OUTBOX_CLAIM_NEXT_SQL, {"seen": seen}, stop_on=stop_on)
            if outcome == "deferred":
                logger.info("aggregate_refresh_catch_up_deferred", refreshed=refreshed, failed=failed)
                return PendingRefreshRun(refreshed=refreshed, failed=failed, deferred=True)
            if outcome == "none":
                break
            assert isinstance(outcome, tuple)  # the two literals are handled above
            row_id, done = outcome
            seen.append(row_id)
            if done:
                refreshed += 1
            else:
                failed += 1
        return PendingRefreshRun(refreshed=refreshed, failed=failed)

    @contextmanager
    def writing_readings(self, *, beat: Callable[[], object]) -> Generator[ReadingsWriteLock]:
        """Hold :data:`READINGS_WRITE_LOCK` exclusively while a tenant import writes and builds its readings (#3243).

        A session-level lock on a connection of its own, outside the pool (with the pool's connect timeout), closed on
        every way out — and by the server when the worker dies — so the lock never outlives the phase. While another
        import's readings phase or one row's refresh holds the lock, the import tries again every
        :data:`READINGS_LOCK_POLL_SECONDS` and calls *beat* every :data:`READINGS_LOCK_BEAT_SECONDS` (a blocking
        wait would stop its heartbeat); after :data:`READINGS_LOCK_WAIT` it fails. The connection idles for the whole
        phase and can die unnoticed (an idle timeout, a pooler, a firewall) — the lock with it: the import checks it
        with :meth:`ReadingsWriteLock.verify` and the phase checks it once more on leaving, so a lost lock fails the
        import rather than ending it ``completed``. The import's own refresh (:meth:`refresh_imported_periods`) does
        not take the lock, so it cannot wait on itself.
        """
        conninfo = self._pool.conninfo
        conn = psycopg.connect(
            conninfo() if callable(conninfo) else conninfo,
            autocommit=True,
            connect_timeout=_LOCK_CONNECT_TIMEOUT_SECONDS,
        )
        try:
            started = last_beat = time.monotonic()
            while True:
                taken = conn.execute(_TRY_WRITE_LOCK_SQL, (READINGS_WRITE_LOCK,)).fetchone()
                if taken is not None and taken[0]:
                    break
                waited = time.monotonic() - started
                if waited >= READINGS_LOCK_WAIT.total_seconds():
                    logger.error("tenant_import.readings_lock_wait_exceeded", waited_seconds=round(waited))
                    msg = "the readings write lock stayed taken; another import or a refresh holds it"
                    raise ReadingsWriteLockError(msg)
                if time.monotonic() - last_beat >= READINGS_LOCK_BEAT_SECONDS:
                    beat()
                    last_beat = time.monotonic()
                time.sleep(READINGS_LOCK_POLL_SECONDS)
            lock = _HeldReadingsLock(conn)
            yield lock
            lock.verify()
        finally:
            conn.close()

    def delete_by_sensor(
        self,
        sensor_key: str,
        tenant_key: str,
    ) -> int:
        """Delete one sensor's raw readings **and its hourly/daily buckets** (#1793).

        Both keys are required: ``_purge_aggregates`` reads a missing sensor key
        as "every sensor of the tenant", which must never be reachable from here.

        The refresh of the deleted period (F-16 acceptance-9) is recorded in the outbox in the delete's transaction
        and run by the catch-up task (#3243): the callers are request paths (the sensor delete, the ingest race of
        ``ObservationService``), which do not wait for a refresh over up to the whole raw retention.
        """
        if not sensor_key or not tenant_key:
            msg = "delete_by_sensor needs a sensor key and a tenant key"
            raise ValueError(msg)
        params = {"sensor_key": sensor_key, "tenant_key": tenant_key}
        count, aggregates, outbox_id = self._delete_and_record(
            _DELETE_BY_SENSOR_SQL, params, tenant_key=tenant_key, sensor_key=sensor_key, abandoned_import=False
        )
        logger.info(
            "sensor_aggregates_deleted",
            sensor_key=sensor_key,
            buckets=aggregates,
            refresh_pending=outbox_id is not None,
        )
        return count

    def delete_by_tenant(
        self, tenant_key: str, *, abandoned_import: bool, stop_on: tuple[type[BaseException], ...] = ()
    ) -> int:
        """#1769 — every raw reading of a deleted tenant, and (#1793) its aggregate buckets.

        An empty key would match nothing here (``tenant_key`` is ``NOT NULL`` and
        stamped from the tenant context), but the caller validates it anyway.
        Returns the raw rows removed; the aggregate buckets are removed in the
        same transaction whether or not any raw row was left (a tenant whose raw
        data all aged out still has up to 5 years of daily buckets). The refresh the
        delete owes (F-16) is written to the outbox in that transaction (#3243), so a
        retried erasure that deletes nothing more does not lose it. Every tenant
        deletion, the rollback of a failed import and the sweep of an abandoned one
        come through here.

        A tenant deletion leaves the refresh to the catch-up task. *abandoned_import* — the half tenant of a failed
        import (F-34 review 2, SF2): its raw rows begin at the first hour inside the raw retention (the import's
        overlap), so a refresh over the deleted period would rebuild every tenant's buckets there, also those
        written directly by an earlier import without the rows below them, and delete them. The windows are then
        bounded below like the import's own: ``sensor_hourly`` from the raw cut-off, ``sensor_daily`` from the daily
        built-from day — computed from the deleted rows' first instants and the delete's now, which never lies
        before the import's (each bound only moves later with a later first row or a later now). The marks before
        them stay open, as after a successful import. Its row is drained here, before the call returns: the
        rollback hands the import back for a new start, and that next import writes buckets into the same period,
        so the refresh runs before it rather than during it. A failed drain leaves the row to the catch-up task.
        An exception of *stop_on* (the calling task's soft time limit, #3243) during the drain cancels the refresh
        statement, counts an interruption on the row — not a failed attempt — and is re-raised: the delete and its
        row are committed by then, so nothing is half-recorded, and the catch-up task takes the row.
        """
        if not tenant_key:
            msg = "delete_by_tenant needs a tenant key"
            raise ValueError(msg)
        count, aggregates, outbox_id = self._delete_and_record(
            _DELETE_BY_TENANT_SQL,
            {"tenant_key": tenant_key},
            tenant_key=tenant_key,
            sensor_key=None,
            abandoned_import=abandoned_import,
        )
        logger.info(
            "tenant_aggregates_deleted",
            tenant=log_tenant(tenant_key),
            buckets=aggregates,
            refresh_pending=outbox_id is not None,
        )
        if abandoned_import and outbox_id is not None:
            drained = self._drain_pending_refresh(outbox_id, stop_on)
            if drained != "done":
                # ``aggregate_refresh_drain_deferred``: the lock was taken; ``…_left_after_failure``: the refresh
                # failed. Either way the row waits for the catch-up task.
                event = (
                    "aggregate_refresh_drain_deferred"
                    if drained == "deferred"
                    else "aggregate_refresh_drain_left_after_failure"
                )
                logger.warning(event, outbox_id=outbox_id, tenant=log_tenant(tenant_key))
        return count

    def refresh_imported_periods(
        self, *, hourly: tuple[datetime, datetime] | None, daily: tuple[datetime, datetime] | None
    ) -> None:
        """Build the buckets over what the tenant import just wrote (F-16 acceptance-4, F-34 acceptance-1).

        ``sensor_hourly`` over the hours of *hourly* (raw rows from the raw cut-off on), then ``sensor_daily`` over
        the days of *daily* (from the daily built-from day on), clamped like every refresh (:meth:`_refresh_periods`).
        The import's cut-offs lie a day inside the retention of the level each aggregate is built from, so every
        tenant still has its rows there and its buckets are rebuilt unchanged (measured, feature files F-16, F-34).
        """
        periods: list[_Period | None] = []
        for name, span in (("hourly", hourly), ("daily", daily)):
            if span is not None and span[1] < span[0]:
                msg = f"refresh_imported_periods needs first <= last for the {name} period"
                raise ValueError(msg)
            periods.append(_Period(first=span[0], last=span[1]) if span is not None else None)
        if periods[0] is None and periods[1] is None:
            return
        self._refresh_periods(hourly_period=periods[0], daily_period=periods[1])

    def retentions(self, *, now: datetime, with_daily: bool) -> ReadingRetentions:
        """Raw, hourly and — *with_daily* — daily retention as the effective policies say (F-16, F-34 acceptance-2).

        The daily policy is read only when asked for: a ``sensor_daily`` policy without a readable age fails only
        an import that writes daily buckets (F-34 review 2, N1).
        """
        relations = (
            ("sensor_readings", "sensor_hourly", "sensor_daily") if with_daily else ("sensor_readings", "sensor_hourly")
        )
        with self._pool.connection() as conn:
            conn.autocommit = True
            try:
                found = effective_retentions(conn, now=now, relations=relations)
            finally:
                conn.autocommit = False
        return ReadingRetentions(
            raw=found["sensor_readings"], hourly=found["sensor_hourly"], daily=found.get("sensor_daily")
        )

    def refresh_reach(self, *, now: datetime) -> RefreshReach:
        """``now - start_offset`` of each refresh policy as the database runs it (F-34 review 2, N2)."""
        with self._pool.connection() as conn:
            conn.autocommit = True
            try:
                offsets = effective_start_offsets(conn, now=now)
            finally:
                conn.autocommit = False
        hourly, daily = offsets["sensor_hourly"], offsets["sensor_daily"]
        return RefreshReach(
            hourly=now - hourly if hourly is not None else None, daily=now - daily if daily is not None else None
        )

    def require_aggregate_layout(self) -> None:
        """Raise :class:`AggregateLayoutError` unless the buckets can be written as the import writes them (F-34)."""
        with self._pool.connection() as conn, conn.cursor() as cur:
            problem = aggregate_layout_problem(cur)
            conn.rollback()
        if problem is not None:
            logger.error("timescale_aggregate_layout_mismatch", problem=problem)
            raise AggregateLayoutError(problem)

    def insert_archived_buckets(self, series: Literal["hourly", "daily"], buckets: list[AggregatedReading]) -> int:
        """Write archived buckets into the materialisation table of *series*; the number written (F-34).

        Written into the table :func:`resolve_aggregate_tables` names, the one :meth:`_purge_aggregates` deletes
        from, so the erasure of the tenant (rollback, sweep, deletion) removes them again. A direct write into the
        hourly table marks its days for ``sensor_daily`` (measured on 2.32): the caller refreshes the daily level
        over them (:meth:`refresh_imported_periods`). The daily table has no level above it.
        """
        if not buckets:
            return 0
        view = _SERIES_VIEW[series]
        with self._pool.connection() as conn, conn.cursor() as cur:
            schema, table = resolve_aggregate_tables(cur)[view]
            query = sql.SQL(_INSERT_BUCKET_SQL).format(table=sql.Identifier(schema, table))
            cur.executemany(query, [bucket.model_dump() for bucket in buckets])
            written = max(cur.rowcount, 0)
            conn.commit()
        return written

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
