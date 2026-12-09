"""The TimescaleDB connection contract of the integration tier (#1793).

Mirrors :mod:`tests.support.arango_integration`: one address, one probe, and
run-scoped database names so two sessions on one server cannot drop each other's
database. The variable names are ``Settings``' own (``env_prefix: ""``), so the
tier and a real ``Settings(...)`` point at the same server.

Defaults match ``docker-compose.yml``'s ``timescaledb`` profile, so a developer
who ran ``docker compose --profile timescaledb up -d`` needs no environment.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from functools import cache

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool

from tests.support.arango_integration import (
    belongs_to_this_run,
    is_stale_run_database,
    run_database_name,
)

TIMESCALE_HOST = os.environ.get("TIMESCALEDB_HOST", "localhost")
TIMESCALE_PORT = os.environ.get("TIMESCALEDB_PORT", "5432")
TIMESCALE_USERNAME = os.environ.get("TIMESCALEDB_USERNAME", "postgres")
TIMESCALE_PASSWORD = os.environ.get("TIMESCALEDB_PASSWORD", "changeme")

#: The maintenance database every probe and every CREATE/DROP DATABASE runs on.
MAINTENANCE_DATABASE = "postgres"


def conninfo(database: str) -> str:
    """A libpq connection string for *database* on the tier's server."""
    return (
        f"host={TIMESCALE_HOST} port={TIMESCALE_PORT} dbname={database} "
        f"user={TIMESCALE_USERNAME} password={TIMESCALE_PASSWORD}"
    )


def connection_address() -> str:
    """The address and user the tier connects as, for a failure message."""
    return f"{TIMESCALE_HOST}:{TIMESCALE_PORT} (user {TIMESCALE_USERNAME!r})"


@cache
def probe_failure() -> str | None:
    """Why TimescaleDB is unreachable (or lacks the extension), ``None`` when it answers."""
    try:
        with psycopg.connect(conninfo(MAINTENANCE_DATABASE), connect_timeout=5) as conn:
            row = conn.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb'").fetchone()
    except Exception as exc:  # noqa: BLE001 - any failure means "this module cannot run"
        return f"{type(exc).__name__}: {exc}"
    if row is None:
        return "the server answers but offers no timescaledb extension (plain PostgreSQL?)"
    return None


def provision_database(base: str) -> str:
    """Create a run-scoped database with the extension installed; return its name."""
    name = run_database_name(base)
    with psycopg.connect(conninfo(MAINTENANCE_DATABASE), autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    with psycopg.connect(conninfo(name), autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
    return name


def drop_databases(select) -> list[str]:  # type: ignore[no-untyped-def]
    """Drop every run-scoped database *select* accepts; return the names dropped."""
    dropped = []
    with psycopg.connect(conninfo(MAINTENANCE_DATABASE), autocommit=True) as conn:
        names = [row[0] for row in conn.execute("SELECT datname FROM pg_database").fetchall()]
        for name in sorted(names):
            if select(name):
                conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
                dropped.append(name)
    return dropped


def drop_this_runs_databases() -> list[str]:
    return drop_databases(belongs_to_this_run)


def drop_stale_databases() -> list[str]:
    return drop_databases(is_stale_run_database)


def open_pool(database: str) -> ConnectionPool:
    return ConnectionPool(conninfo(database), min_size=1, max_size=4, open=True)


# ── F-16 (#3140): what the acceptance criteria hold the aggregates against ──

#: One materialised bucket as a comparable tuple: bucket, tenant, sensor, type, avg/min/max (rounded: a rebuilt
#: average may differ in the last bits), sample count.
type Bucket = tuple[object, str, str, str, float, float, float, int]

_SNAPSHOT_SQL = {
    "sensor_hourly": (
        "SELECT bucket, tenant_key, sensor_key, sensor_type, avg_value, min_value, max_value, sample_count "
        "FROM sensor_hourly ORDER BY bucket, tenant_key, sensor_key, sensor_type"
    ),
    "sensor_daily": (
        "SELECT bucket, tenant_key, sensor_key, sensor_type, avg_value, min_value, max_value, sample_count "
        "FROM sensor_daily ORDER BY bucket, tenant_key, sensor_key, sensor_type"
    ),
}


def aggregate_snapshot(database: str) -> dict[str, list[Bucket]]:
    """Every materialised hourly and daily bucket of every tenant (the aggregates are ``materialized_only``)."""
    snapshot: dict[str, list[Bucket]] = {}
    with psycopg.connect(conninfo(database)) as conn:
        for view, query in _SNAPSHOT_SQL.items():
            snapshot[view] = [
                (row[0], row[1], row[2], row[3], round(row[4], 9), round(row[5], 9), round(row[6], 9), int(row[7]))
                for row in conn.execute(query).fetchall()
            ]
    return snapshot


def refresh_within_retention(database: str):  # type: ignore[no-untyped-def]
    """The check refresh of F-16 acceptance-4/-5/-9: ``sensor_hourly`` over the raw retention, then ``sensor_daily``
    over the hourly retention, both up to now — through the bounded helper, with the effective policies (which ends
    each window where the refresh policy has passed, ``end_offset``).

    A refresh within the retentions of an installation that has no open mark of a change leaves every bucket as it
    is; a mark left open by a change is what it would act on. Returns the windows refreshed.
    """
    from app.common.datetimes import now_utc
    from app.data_access.timescale.aggregate_refresh import (
        earliest_safe_start,
        effective_source_retentions,
        refresh_aggregate_bounded,
    )

    now = now_utc()
    windows = []
    with psycopg.connect(conninfo(database), autocommit=True) as conn:
        retention = effective_source_retentions(conn, now=now)
        for view in ("sensor_hourly", "sensor_daily"):
            start = earliest_safe_start(view, now=now, source_retention=retention[view])
            windows.append(refresh_aggregate_bounded(conn, view, start, now, now=now, source_retention=retention[view]))
    return windows


def stop_background_jobs(database: str) -> None:
    """No policy refresh or retention run moves rows under the assertions."""
    with psycopg.connect(conninfo(database), autocommit=True) as conn:
        conn.execute(
            "SELECT alter_job(job_id, scheduled => false) FROM timescaledb_information.jobs WHERE job_id >= 1000"
        )


def age_out_raw_rows(database: str, rows: list[tuple[object, str, str, float]]) -> None:
    """The measured course R1–R2 of the feature file: raw rows old enough to be past the raw retention are written,
    their hourly and daily buckets built (as the policy windows did when they were young), then the raw rows are
    dropped by chunk as the retention does — the buckets stay without raw rows, and the drop leaves its mark open.

    *rows* are ``(time, tenant_key, sensor_key, value)``; the times must lie well beyond the raw retention, in
    chunks of their own (the default chunk interval is 7 days).
    """
    times = [row[0] for row in rows]
    with psycopg.connect(conninfo(database), autocommit=True) as conn:
        for time, tenant, sensor, value in rows:
            conn.execute(
                "INSERT INTO sensor_readings (time, tenant_key, sensor_key, sensor_type, value) "
                "VALUES (%s, %s, %s, 'temperature', %s)",
                (time, tenant, sensor, value),
            )
        start = conn.execute("SELECT date_trunc('day', min(t)) FROM unnest(%s::timestamptz[]) t", (times,)).fetchone()
        end = conn.execute(
            "SELECT date_trunc('day', max(t)) + interval '1 day' FROM unnest(%s::timestamptz[]) t", (times,)
        ).fetchone()
        assert start is not None and end is not None
        # Test-only: beyond the raw retention no application code may refresh (#3172), the policy once did.
        conn.execute("CALL refresh_continuous_aggregate('sensor_hourly', %s, %s)", (start[0], end[0]))
        conn.execute("CALL refresh_continuous_aggregate('sensor_daily', %s, %s)", (start[0], end[0]))
        conn.execute("SELECT drop_chunks('sensor_readings', older_than => now() - interval '90 days')")
        left = conn.execute("SELECT count(*) FROM sensor_readings WHERE time < now() - interval '90 days'").fetchone()
        assert left is not None and left[0] == 0, "the aged-out raw rows were not dropped"


#: The marks TimescaleDB keeps for a continuous aggregate (catalog of 2.32, the image of the tier): changes of the
#: level below not yet moved (``hypertable_invalidation_log``, by the source hypertable) and ranges a refresh must
#: still rebuild (``materialization_invalidation_log``). Values are microseconds since the epoch.
_OPEN_MARKS_SQL = """
SELECT ca.user_view_name, l.lowest_modified_value, l.greatest_modified_value
FROM _timescaledb_catalog.continuous_aggs_hypertable_invalidation_log l
JOIN _timescaledb_catalog.continuous_agg ca ON ca.raw_hypertable_id = l.hypertable_id
UNION ALL
SELECT ca.user_view_name, m.lowest_modified_value, m.greatest_modified_value
FROM _timescaledb_catalog.continuous_aggs_materialization_invalidation_log m
JOIN _timescaledb_catalog.continuous_agg ca ON ca.mat_hypertable_id = m.materialization_id
"""


def _instant(micros: int) -> datetime | None:
    """A mark's bound as an instant; ``None`` for the open ends TimescaleDB stores as the extreme int64 values."""
    if abs(micros) >= 2**62:
        return None
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=micros)


def open_marks(database: str) -> list[tuple[str, object, object]]:
    """Marks a refresh within the retentions would still act on — compare before and after a change.

    Per aggregate, the window of :func:`refresh_within_retention` (from the first safe bucket up to the last bucket
    the refresh policy has passed — ``end_offset`` 1 hour and 1 day of migration 002, literal here); a mark outside
    it (the retention's own marks, the policy's own recent window, the future) is not counted.
    A range inside it that no refresh materialised because no chunk holds data there is listed too (a refresh clamps
    its window to the data) — so a test compares the marks after a change with those before it. Returned as
    ``(view, first, last)`` instants, for a readable failure.
    """
    from app.common.datetimes import now_utc
    from app.data_access.timescale.aggregate_refresh import earliest_safe_start, effective_source_retentions

    now = now_utc()
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    width = {"sensor_hourly": timedelta(hours=1), "sensor_daily": timedelta(days=1)}
    end_offset = {"sensor_hourly": timedelta(hours=1), "sensor_daily": timedelta(days=1)}
    found: list[tuple[str, object, object]] = []
    with psycopg.connect(conninfo(database), autocommit=True) as conn:
        retention = effective_source_retentions(conn, now=now)
        for view, lowest, greatest in conn.execute(_OPEN_MARKS_SQL).fetchall():
            start = earliest_safe_start(view, now=now, source_retention=retention[view])
            edge = now - end_offset[view]
            end = edge - ((edge - epoch) % width[view])
            low_us = (start - epoch) // timedelta(microseconds=1)
            high_us = (end - epoch) // timedelta(microseconds=1)
            if int(greatest) >= low_us and int(lowest) < high_us:
                found.append((view, _instant(int(lowest)), _instant(int(greatest))))
    return found


def new_marks(
    before: list[tuple[str, object, object]], after: list[tuple[str, object, object]]
) -> list[tuple[str, object, object]]:
    """The marks of *after* that no mark of *before* (same aggregate) contains — what a change left open.

    A refresh may shrink a range no refresh had materialised (it covers part of it now), so *after* is compared by
    containment, not equality. ``None`` is an open end.
    """

    def contains(outer: tuple[str, object, object], inner: tuple[str, object, object]) -> bool:
        view, low, high = outer
        inner_view, inner_low, inner_high = inner
        if view != inner_view:
            return False
        low_ok = low is None or (inner_low is not None and inner_low >= low)  # type: ignore[operator]
        high_ok = high is None or (inner_high is not None and inner_high <= high)  # type: ignore[operator]
        return low_ok and high_ok

    return [mark for mark in after if not any(contains(old, mark) for old in before)]
