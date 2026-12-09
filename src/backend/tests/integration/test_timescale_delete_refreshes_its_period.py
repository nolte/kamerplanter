"""F-16 acceptance-9 (#3140) — deleting readings refreshes the deleted period and leaves no mark open.

``delete_by_sensor`` and ``delete_by_tenant`` remove the raw rows and, directly from the materialisation tables,
the hourly and daily buckets (#1793). Both deletes leave marks: the raw delete for ``sensor_hourly``, the direct
delete of hourly buckets for ``sensor_daily`` (measured on 2.32.1). The data-access layer refreshes both levels over
the deleted period at once — hourly only inside the raw retention, daily only inside the hourly retention — so
nothing is left for a later refresh to rebuild other tenants' buckets from.

Only a real TimescaleDB holds the marks; locally::

    docker compose --profile timescaledb up -d timescaledb
    pytest tests/integration/test_timescale_delete_refreshes_its_period.py -v
"""

from __future__ import annotations

from datetime import datetime, timedelta

import psycopg
import pytest

from app.common.datetimes import now_utc
from app.data_access.timescale.aggregate_refresh import earliest_safe_start, effective_source_retentions
from app.data_access.timescale.observation_repository import TimescaleObservationRepository
from app.data_access.timescale.schema import ensure_timescale_schema
from tests.support import timescale_integration as ts

pytestmark = pytest.mark.usefixtures("timescale_server")

GONE, KEPT = "ten-del", "ten-kept"
GONE_A, GONE_B, KEPT_SENSOR = "del-a", "del-b", "kept-s"


def _day(offset: int) -> datetime:
    today = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=offset)


@pytest.fixture
def installation():
    """Two tenants in the same hours, each with history older than the raw retention (course R1–R2)."""
    name = ts.provision_database("f16delete")
    pool = ts.open_pool(name)
    ensure_timescale_schema(pool)
    ts.stop_background_jobs(name)
    old = _day(-150)
    ts.age_out_raw_rows(
        name,
        [(old + timedelta(hours=h), tenant, sensor, 1.0 + h) for h in range(4) for tenant, sensor in _SERIES],
    )
    rows = [
        (_day(d) + timedelta(hours=h, minutes=m), tenant, sensor, float(10 * d + h + m / 60))
        for d in (-3, -2, -1)
        for h in range(24)
        for m in (5, 35)
        for tenant, sensor in _SERIES
    ]
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO sensor_readings (time, tenant_key, sensor_key, sensor_type, value) "
            "VALUES (%s, %s, %s, 'temperature', %s)",
            rows,
        )
    ts.refresh_within_retention(name)
    yield TimescaleObservationRepository(pool), name
    pool.close()


_SERIES = ((GONE, GONE_A), (GONE, GONE_B), (KEPT, KEPT_SENSOR))


@pytest.fixture
def recorded_refreshes(monkeypatch):
    from app.data_access.timescale import observation_repository

    windows: list[tuple[str, datetime, datetime]] = []
    real = observation_repository.refresh_aggregate_bounded

    def recording(*args, **kwargs):
        window = real(*args, **kwargs)
        if window is not None:
            windows.append((window.view, window.start, window.end))
        return window

    monkeypatch.setattr(observation_repository, "refresh_aggregate_bounded", recording)
    return windows


def _rows(name: str, tenant: str, sensor: str | None = None) -> dict[str, int]:
    counts: dict[str, int] = {}
    with psycopg.connect(ts.conninfo(name)) as conn:
        for table in ("sensor_readings", "sensor_hourly", "sensor_daily"):
            query = f"SELECT count(*) FROM {table} WHERE tenant_key = %s"  # noqa: S608 - fixed table names
            params: tuple[str, ...] = (tenant,)
            if sensor is not None:
                query += " AND sensor_key = %s"
                params = (tenant, sensor)
            row = conn.execute(query, params).fetchone()
            counts[table] = int(row[0]) if row else 0
    return counts


def _of(snapshot: dict[str, list[ts.Bucket]], tenant: str, sensor: str | None = None):
    return {
        view: [b for b in buckets if b[1] == tenant and (sensor is None or b[2] == sensor)]
        for view, buckets in snapshot.items()
    }


def _daily_matches_hourly(name: str, tenant: str) -> None:
    """Every daily value of *tenant* equals what its hourly values of that day yield (migration 002)."""
    with psycopg.connect(ts.conninfo(name)) as conn:
        mismatched = conn.execute(
            """
            SELECT d.bucket, d.sensor_key
            FROM sensor_daily d
            JOIN (
                SELECT time_bucket('1 day', bucket) AS day, sensor_key,
                       AVG(avg_value) AS avg_value, SUM(sample_count) AS sample_count
                FROM sensor_hourly WHERE tenant_key = %(t)s
                GROUP BY 1, 2
            ) h ON h.day = d.bucket AND h.sensor_key = d.sensor_key
            WHERE d.tenant_key = %(t)s
              AND (abs(d.avg_value - h.avg_value) > 1e-9 OR d.sample_count <> h.sample_count)
            """,
            {"t": tenant},
        ).fetchall()
        daily = conn.execute("SELECT count(*) FROM sensor_daily WHERE tenant_key = %s", (tenant,)).fetchone()
    assert mismatched == []
    assert daily is not None and daily[0] > 0


def _inside_the_retention(name: str, windows: list[tuple[str, datetime, datetime]]) -> None:
    """No refresh left the retention of its level: the guard of #3172 admits every one."""
    now = now_utc()
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        retention = effective_source_retentions(conn, now=now)
    for view, start, _end in windows:
        assert start >= earliest_safe_start(view, now=now, source_retention=retention[view]), (view, start)


def test_deleting_a_tenant_refreshes_its_period_and_keeps_every_row_of_the_other(
    installation, recorded_refreshes
) -> None:
    repo, name = installation
    before = ts.aggregate_snapshot(name)
    kept_rows = _rows(name, KEPT)
    marks = ts.open_marks(name)
    assert _rows(name, GONE)["sensor_hourly"] > 0
    assert any(b[0] < _day(-100) for b in _of(before, GONE)["sensor_hourly"])  # older than the raw retention

    removed = repo.delete_by_tenant(GONE)

    assert removed == 2 * 3 * 24 * 2
    assert _rows(name, GONE) == {"sensor_readings": 0, "sensor_hourly": 0, "sensor_daily": 0}
    assert _rows(name, KEPT) == kept_rows
    after = ts.aggregate_snapshot(name)
    assert _of(after, KEPT) == _of(before, KEPT)  # the older history too
    _daily_matches_hourly(name, KEPT)
    # Both levels were refreshed — the daily one back to the deleted hourly buckets older than the raw retention —
    # and each stayed inside the retention of its level.
    views = {view for view, _start, _end in recorded_refreshes}
    assert views == {"sensor_hourly", "sensor_daily"}
    assert min(start for view, start, _ in recorded_refreshes if view == "sensor_daily") <= _day(-150)
    assert min(start for view, start, _ in recorded_refreshes if view == "sensor_hourly") >= _day(-3)
    _inside_the_retention(name, recorded_refreshes)
    # No mark of the deletion left open, and a refresh within the retentions changes nothing.
    assert ts.new_marks(marks, ts.open_marks(name)) == []
    ts.refresh_within_retention(name)
    assert ts.aggregate_snapshot(name) == after


def test_deleting_a_sensor_refreshes_its_period_and_keeps_every_other_series(installation, recorded_refreshes) -> None:
    repo, name = installation
    before = ts.aggregate_snapshot(name)
    marks = ts.open_marks(name)

    removed = repo.delete_by_sensor(GONE_A, GONE)

    assert removed == 3 * 24 * 2
    assert _rows(name, GONE, GONE_A) == {"sensor_readings": 0, "sensor_hourly": 0, "sensor_daily": 0}
    after = ts.aggregate_snapshot(name)
    assert _of(after, GONE, GONE_B) == _of(before, GONE, GONE_B)
    assert _of(after, KEPT) == _of(before, KEPT)
    _daily_matches_hourly(name, KEPT)
    _daily_matches_hourly(name, GONE)
    _inside_the_retention(name, recorded_refreshes)
    assert ts.new_marks(marks, ts.open_marks(name)) == []
    ts.refresh_within_retention(name)
    assert ts.aggregate_snapshot(name) == after


def test_a_delete_of_nothing_refreshes_nothing(installation, recorded_refreshes) -> None:
    repo, name = installation
    before = ts.aggregate_snapshot(name)

    assert repo.delete_by_tenant("ten-unknown") == 0

    assert recorded_refreshes == []
    assert ts.aggregate_snapshot(name) == before
