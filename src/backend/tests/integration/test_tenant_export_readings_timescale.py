"""#2138 (REQ-056 §8.3) — a tenant's TimescaleDB readings travel in its archive, and only its own.

``timeseries/readings.csv`` is the optional part of format 1: the raw readings and the hourly and
daily buckets NFR-011 still keeps. Only a real TimescaleDB can say whether the read is bound to the
tenant — the ``WHERE tenant_key = …`` predicate of ``iter_tenant_readings`` against rows of another
tenant on the **same sensor key** and against the pre-#2076 rows without a tenant key — whether the
continuous aggregates are read, and whether the server-side cursor pages. The export runs through
:class:`TenantExportService` over a real ArangoDB (the roundtrip module's wiring); the archive is
then imported into a second database, which lists the part and imports nothing from it.

Locally it needs both servers::

    docker compose --profile timescaledb up -d timescaledb
    docker run -d -p 127.0.0.1:8529:8529 -e ARANGO_ROOT_PASSWORD=rootpassword arangodb:3.12
    pytest tests/integration/test_tenant_export_readings_timescale.py -v
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import datetime, timedelta

import psycopg
import pytest

from app.common.async_bridge import run_async
from app.common.datetimes import now_utc
from app.data_access.timescale.observation_repository import TimescaleObservationRepository
from app.data_access.timescale.schema import ensure_timescale_schema
from tests.integration.test_tenant_export_roundtrip import (
    LEAD,
    _database,
    _export,
    _grant,
    _request_and_run,
    _seed_catalogue,
    _seed_tenant,
    _service,
)
from tests.support import timescale_integration as ts
from tests.support.arango_integration import run_database_name

pytestmark = pytest.mark.usefixtures("arango_db", "timescale_server")

A, B = "ten-ra", "ten-rb"
SHARED_SENSOR = "sensor-shared"  # both tenants report under this key: the tenant, not the sensor, decides
SOURCE_DB = run_database_name("tenant_readings_source")
TARGET_DB = run_database_name("tenant_readings_target")
#: Raw readings seeded for A (hours ago); one raw reading per hour, so each is its own hourly bucket.
A_HOURS = (1, 2, 3, 30)
B_MARKER = "B-ONLY-UNIT"  # a unit only B's rows carry
LEGACY_MARKER = "LEGACY-UNIT"  # a pre-#2076 row with an empty tenant key


@pytest.fixture(scope="module")
def readings():
    name = ts.provision_database("tenantreadings")
    pool = ts.open_pool(name)
    ensure_timescale_schema(pool)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        # No background refresh or retention moves rows under the assertions.
        conn.execute(
            "SELECT alter_job(job_id, scheduled => false) FROM timescaledb_information.jobs WHERE job_id >= 1000"
        )
        for hours in A_HOURS:
            conn.execute(
                "INSERT INTO sensor_readings "
                "(time, tenant_key, sensor_key, sensor_type, value, unit, source, metadata) "
                "VALUES (date_trunc('hour', now()) - make_interval(hours => %s), %s, %s, 'temperature', %s, '°C', "
                "'home_assistant', %s)",
                (hours, A, SHARED_SENSOR, 20.0 + hours, json.dumps({"entity_id": "sensor.a"})),
            )
        conn.execute(
            "INSERT INTO sensor_readings (time, tenant_key, sensor_key, sensor_type, value, unit) "
            "VALUES (now() - interval '2 hours', %s, %s, 'temperature', 99, %s)",
            (B, SHARED_SENSOR, B_MARKER),
        )
        conn.execute(
            "INSERT INTO sensor_readings (time, tenant_key, sensor_key, sensor_type, value, unit) "
            "VALUES (now() - interval '2 hours', '', %s, 'temperature', 77, %s)",
            (SHARED_SENSOR, LEGACY_MARKER),
        )
        conn.execute("CALL refresh_continuous_aggregate('sensor_hourly', NULL, NULL)")
        conn.execute("CALL refresh_continuous_aggregate('sensor_daily', NULL, NULL)")
    yield TimescaleObservationRepository(pool), name
    pool.close()


def _all(repo: TimescaleObservationRepository, tenant: str, page_size: int = 1000):
    pages = list(repo.iter_tenant_readings(tenant, page_size=page_size))
    return pages, [row for page in pages for row in page]


#: The aggregate views, by the series name the archive gives their rows (fixed text, no input).
_VIEW_COUNTS = {
    "hourly": "SELECT count(*) FROM sensor_hourly WHERE tenant_key = %s",
    "daily": "SELECT count(*) FROM sensor_daily WHERE tenant_key = %s",
}


def _buckets(name: str, series: str, tenant: str) -> int:
    with psycopg.connect(ts.conninfo(name)) as conn:
        row = conn.execute(_VIEW_COUNTS[series], (tenant,)).fetchone()
    return int(row[0]) if row else 0


def test_the_read_returns_the_tenants_raw_rows_and_buckets_and_nothing_else(readings) -> None:
    repo, name = readings
    _pages, rows = _all(repo, A)

    raw = [row for row in rows if row.series == "raw"]
    assert sorted(row.value for row in raw) == sorted(20.0 + hours for hours in A_HOURS)
    assert all(row.unit == "°C" and row.metadata == {"entity_id": "sensor.a"} for row in raw)
    # The aggregates are read from the continuous aggregates themselves, every bucket of A.
    assert sum(1 for row in rows if row.series == "hourly") == _buckets(name, "hourly", A) == len(A_HOURS)
    assert sum(1 for row in rows if row.series == "daily") == _buckets(name, "daily", A) >= 1
    # Same sensor key, other tenant / no tenant: never in A's read.
    assert not any(row.unit in (B_MARKER, LEGACY_MARKER) for row in rows)
    assert all(row.value not in (99, 77) for row in raw)
    assert [row.series for row in rows] == sorted((row.series for row in rows), key=["raw", "hourly", "daily"].index)


def test_the_read_pages_through_a_server_side_cursor(readings) -> None:
    repo, _name = readings
    pages, rows = _all(repo, A, page_size=2)

    assert len(pages) > 1 and all(len(page) <= 2 for page in pages)
    assert len(rows) == len(_all(repo, A)[1])


def test_an_empty_tenant_key_is_refused_and_never_matches_the_legacy_rows(readings) -> None:
    repo, _name = readings
    with pytest.raises(ValueError, match="tenant key"):
        _all(repo, "")


@pytest.fixture
def arango_pair():
    sys_src, src = _database(SOURCE_DB)
    sys_dst, dst = _database(TARGET_DB)
    _seed_catalogue(src)
    _seed_catalogue(dst)
    yield src, dst
    sys_src.delete_database(SOURCE_DB)
    sys_dst.delete_database(TARGET_DB)


def test_the_archive_carries_the_tenants_readings_and_an_import_without_timescale_skips_them(
    readings, arango_pair, tmp_path
) -> None:
    """acceptance-6 (F-16) — without a time-series database the import succeeds and says the readings were skipped."""
    source, target = arango_pair
    repo, _name = readings
    _seed_tenant(source, A)
    _seed_tenant(source, B)
    _pages, expected = _all(repo, A)

    archive = _export(_service(source, tmp_path / "src", readings=repo), source, A)

    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        manifest = json.loads(z.read("manifest.json"))
        data = z.read("timeseries/readings.csv").decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == len(expected) == manifest["files"]["timeseries/readings.csv"]["rows"]
    assert manifest["timeseries"]["readings"]["rows"] == len(expected)
    assert B_MARKER not in data and LEGACY_MARKER not in data
    assert not any(row["collection"].startswith("timescale:") for row in manifest["excluded"])

    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "New lead", "account_type": "human"}
    )
    dst = _service(target, tmp_path / "dst")  # readings=None: the wiring without TimescaleDB
    old_lead = f"{A}-{LEAD}"
    finished = _request_and_run(dst, archive, {old_lead: _grant("new-lead@example.com")})

    assert finished.status == "completed", finished
    assert finished.verified is True  # the signature covers the readings part's hash
    assert finished.report["skipped:no_timeseries_database:timeseries/readings.csv"] == len(expected)
    assert not any(key.startswith("readings:") for key in finished.report)


# ── F-16 (#3140): the import writes the raw readings and leaves no mark open ──

GARDEN, OTHER = "ten-f16a", "ten-f16b"
OTHER_SENSOR = "f16b-sensor"
GONE_SENSOR = "f16a-gone"  # readings of A under a key that is no sensor of the archive


def _day(offset: int) -> datetime:
    """The start of the UTC day *offset* days from today."""
    today = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=offset)


def _insert(name: str, rows: list[tuple[datetime, str, str, float]]) -> None:
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO sensor_readings (time, tenant_key, sensor_key, sensor_type, value, unit, source) "
            "VALUES (%s, %s, %s, 'temperature', %s, '°C', 'home_assistant')",
            rows,
        )


def _garden_rows() -> list[tuple[datetime, str, str, float]]:
    """A garden three days old (its first raw row on day -3), and its neighbour in the same hours."""
    s1, s2 = f"{GARDEN}-s1", f"{GARDEN}-s2"
    rows = [(_day(-3) + timedelta(hours=10), GARDEN, s1, 1.0), (_day(-3) + timedelta(hours=11), GARDEN, s1, 2.0)]
    rows += [(_day(-2) + timedelta(minutes=10 * i), GARDEN, s1, 10.0 + i / 7) for i in range(144)]
    rows += [(_day(-1) + timedelta(hours=h, minutes=30), GARDEN, s2, 30.0 + h) for h in range(6)]
    rows += [(_day(-2) + timedelta(hours=5, minutes=10), GARDEN, GONE_SENSOR, 99.0)]
    rows += [(_day(-1) + timedelta(hours=3, minutes=10), GARDEN, GONE_SENSOR, 98.0)]
    rows += [(_day(-2) + timedelta(hours=h, minutes=20), OTHER, OTHER_SENSOR, 5.0 + h) for h in range(24)]
    rows += [(_day(-1) + timedelta(hours=h, minutes=20), OTHER, OTHER_SENSOR, 7.0 + h) for h in range(6)]
    return rows


@pytest.fixture
def installation():
    """One TimescaleDB of one installation: the garden, its neighbour with history past the raw retention."""
    name = ts.provision_database("f16import")
    pool = ts.open_pool(name)
    ensure_timescale_schema(pool)
    ts.stop_background_jobs(name)
    # The neighbour's history older than the raw retention: buckets without raw rows (course R1-R2).
    old = _day(-200)
    ts.age_out_raw_rows(name, [(old + timedelta(hours=h), OTHER, OTHER_SENSOR, 1.0 + h) for h in range(6)])
    _insert(name, _garden_rows())
    # The target's aggregates once refreshed before the import, as the policies keep them.
    ts.refresh_within_retention(name)
    yield TimescaleObservationRepository(pool), name
    pool.close()


def _seed_sensors(db) -> None:
    for sensor in ("s1", "s2"):
        db.collection("sensors").insert(
            {
                "_key": f"{GARDEN}-{sensor}",
                "name": f"Thermometer {sensor}",
                "metric_type": "temperature",
                "site_key": f"{GARDEN}-site",
            }
        )


def _new_sensor_keys(db) -> dict[str, str]:
    return {doc["name"]: doc["_key"] for doc in db.collection("sensors").all()}


def _rows_of_others(name: str) -> dict[str, int]:
    """Rows in every series whose tenant is none of the installation's two gardens (a left-over import)."""
    counts: dict[str, int] = {}
    with psycopg.connect(ts.conninfo(name)) as conn:
        for table in ("sensor_readings", "sensor_hourly", "sensor_daily"):
            row = conn.execute(
                f"SELECT count(*) FROM {table} WHERE tenant_key NOT IN (%s, %s)",  # noqa: S608 - fixed names
                (GARDEN, OTHER),
            ).fetchone()
            counts[table] = int(row[0]) if row else 0
    return counts


def _of(snapshot: dict[str, list[ts.Bucket]], tenants: set[str]) -> dict[str, list[ts.Bucket]]:
    return {view: [b for b in buckets if b[1] in tenants] for view, buckets in snapshot.items()}


@pytest.fixture
def recorded_refreshes(monkeypatch):
    """Every window the data-access layer actually refreshed, as ``(view, start, end)``."""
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


def _exported(source, repo, tmp_path) -> bytes:
    _seed_tenant(source, GARDEN)
    _seed_sensors(source)
    return _export(_service(source, tmp_path / "src", readings=repo), source, GARDEN)


def _target_with_lead(target) -> None:
    target.collection("users").insert(
        {"_key": "new-lead", "email": "new-lead@example.com", "display_name": "New lead", "account_type": "human"}
    )


def test_the_import_restores_the_raw_readings_from_the_cut_off_to_the_new_sensors(
    installation, arango_pair, tmp_path, monkeypatch, recorded_refreshes
) -> None:
    """acceptance-1, -2, -4, -6 against TimescaleDB."""
    from app.domain.engines import tenant_export_engine

    source, target = arango_pair
    repo, name = installation
    archive = _exported(source, repo, tmp_path)
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        documents = sum(len(z.read(part).splitlines()) for part in z.namelist() if part.endswith(".jsonl"))
        part = list(csv.DictReader(io.StringIO(z.read("timeseries/readings.csv").decode("utf-8"))))
    # acceptance-1: the document row bound is no bound for readings — only the archive's size limit is.
    monkeypatch.setattr(tenant_export_engine, "MAX_ROWS", documents)
    monkeypatch.setattr(tenant_export_engine, "MAX_ROWS_PER_PART", documents)
    raw = [row for row in part if row["series"] == "raw"]
    assert len(raw) > documents
    _target_with_lead(target)
    before = ts.aggregate_snapshot(name)
    marks = ts.open_marks(name)  # the ranges no refresh materialised yet (no data there), not marks of a change
    recorded_refreshes.clear()

    finished = _request_and_run(
        _service(target, tmp_path / "dst", readings=repo), archive, {f"{GARDEN}-{LEAD}": _grant("new-lead@example.com")}
    )

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    new_tenant = finished.target_tenant_key or ""
    sensors = _new_sensor_keys(target)
    s1, s2 = sensors["Thermometer s1"], sensors["Thermometer s2"]
    cutoff = _day(-2)  # the first UTC day start after the first raw row (day -3, 10:00), well inside 90 days
    # acceptance-1: every raw row of an archived sensor from the cut-off on, under the new tenant and sensor keys.
    with psycopg.connect(ts.conninfo(name)) as conn:
        written = conn.execute(
            "SELECT sensor_key, time, value FROM sensor_readings WHERE tenant_key = %s ORDER BY sensor_key, time",
            (new_tenant,),
        ).fetchall()
    expected = sorted(
        ({f"{GARDEN}-s1": s1, f"{GARDEN}-s2": s2}[key], time, value)
        for time, tenant, key, value in _garden_rows()
        if tenant == GARDEN and key != GONE_SENSOR and time >= cutoff
    )
    assert sorted((key, time, value) for key, time, value in written) == expected
    assert len(written) == 150
    # acceptance-2 and -6: the report counts each reason and names the archive's aggregates as not imported.
    report = finished.report
    assert report["readings:raw"] == 150
    assert report["skipped:readings:raw:before_cutoff"] == 2  # the first, partial day
    assert report["skipped:readings:raw:unknown_sensor"] == 2
    assert report["not_imported:readings:hourly"] == sum(1 for row in part if row["series"] == "hourly") > 0
    assert report["not_imported:readings:daily"] == sum(1 for row in part if row["series"] == "daily") > 0
    # acceptance-4: hourly and daily values of the new tenant, built from its raw rows, for the imported period.
    hourly = repo.query_hourly(s1, cutoff, _day(-1), tenant_key=new_tenant)
    assert len(hourly) == 24 and {bucket.sample_count for bucket in hourly} == {6}
    [daily] = repo.query_daily(s1, cutoff, _day(-1), tenant_key=new_tenant)
    assert daily.sample_count == 144
    assert repo.query_hourly(s1, _day(-3), cutoff, tenant_key=new_tenant) == []  # nothing before the cut-off
    assert len(repo.query_hourly(s2, _day(-1), _day(0), tenant_key=new_tenant)) == 6
    # The import refreshed only the imported raw period: no hourly window before the cut-off, no daily one outside.
    assert recorded_refreshes, "the import built no buckets"
    last_day_end = _day(0)
    for view, start, end in recorded_refreshes:
        assert start >= cutoff, (view, start)
        assert end <= last_day_end, (view, end)
    # No mark of the import left open — read from TimescaleDB's own invalidation logs.
    assert ts.new_marks(marks, ts.open_marks(name)) == []
    after = ts.aggregate_snapshot(name)
    # Nobody else's bucket changed — the neighbour's history older than the raw retention included.
    assert _of(after, {GARDEN, OTHER}) == _of(before, {GARDEN, OTHER})
    assert any(bucket[0] < _day(-150) for bucket in _of(after, {OTHER})["sensor_hourly"])
    # No mark of the import left open: a refresh within the retentions changes no bucket of any tenant.
    ts.refresh_within_retention(name)
    assert ts.aggregate_snapshot(name) == after


def test_the_cut_off_follows_the_installations_raw_retention_policy(installation, arango_pair, tmp_path) -> None:
    """acceptance-2 — the retention is read from the effective policy: two days leave only today's rows."""
    source, target = arango_pair
    repo, name = installation
    # Rows of today, from its first instant on: the moved cut-off (today's start) must write them.
    now = now_utc()
    today = [_day(0), _day(0) + (now - _day(0)) / 2, now - timedelta(microseconds=1)]
    _insert(name, [(time, GARDEN, f"{GARDEN}-s1", 40.0 + i) for i, time in enumerate(today)])
    archive = _exported(source, repo, tmp_path)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        # The policy's job is not scheduled (fixture): changing its config moves no row.
        conn.execute(
            "SELECT alter_job(job_id, config => jsonb_set(config, '{drop_after}', '\"2 days\"')) "
            "FROM timescaledb_information.jobs WHERE proc_name = 'policy_retention' "
            "AND hypertable_name = 'sensor_readings'"
        )
    _target_with_lead(target)

    finished = _request_and_run(
        _service(target, tmp_path / "dst", readings=repo), archive, {f"{GARDEN}-{LEAD}": _grant("new-lead@example.com")}
    )

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    # now - 2 days + 1 day lies in yesterday (or exactly at today's start): the cut-off is today's start.
    eligible = [row for row in _garden_rows() if row[1] == GARDEN and row[2] != GONE_SENSOR and row[0] >= _day(-3)]
    assert finished.report["readings:raw"] == len(today) == 3
    assert finished.report["skipped:readings:raw:before_cutoff"] == len(eligible) == 152
    with psycopg.connect(ts.conninfo(name)) as conn:
        written = conn.execute(
            "SELECT time FROM sensor_readings WHERE tenant_key = %s ORDER BY time", (finished.target_tenant_key,)
        ).fetchall()
    assert [row[0] for row in written] == today


def _failing_refresh(repo):
    def refuse(first, last):
        raise RuntimeError("the time-series database went away")

    repo.refresh_imported_period = refuse  # type: ignore[method-assign]


def test_a_failed_import_leaves_no_reading_and_no_mark(installation, arango_pair, tmp_path) -> None:
    """acceptance-5 (a) — the failure after the raw rows were written is rolled back at once (tenant erasure)."""
    source, target = arango_pair
    repo, name = installation
    archive = _exported(source, repo, tmp_path)
    _target_with_lead(target)
    before = ts.aggregate_snapshot(name)
    marks = ts.open_marks(name)
    dst = _service(target, tmp_path / "dst", readings=repo)
    _failing_refresh(repo)  # raw rows written, buckets not yet built

    finished = _request_and_run(dst, archive, {f"{GARDEN}-{LEAD}": _grant("new-lead@example.com")})

    assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
    assert _rows_of_others(name) == {"sensor_readings": 0, "sensor_hourly": 0, "sensor_daily": 0}
    assert ts.new_marks(marks, ts.open_marks(name)) == []
    assert ts.aggregate_snapshot(name) == before
    ts.refresh_within_retention(name)
    assert ts.aggregate_snapshot(name) == before


def test_a_failed_import_the_sweep_removes_leaves_no_reading_and_no_mark(installation, arango_pair, tmp_path) -> None:
    """acceptance-5 (b) — the rollback fails, the record stays ``cleanup_pending``, the hourly sweep erases it."""
    source, target = arango_pair
    repo, name = installation
    archive = _exported(source, repo, tmp_path)
    _target_with_lead(target)
    before = ts.aggregate_snapshot(name)
    marks = ts.open_marks(name)
    dst = _service(target, tmp_path / "dst", readings=repo)
    _failing_refresh(repo)
    real_erase = dst._tenant_service.erase_abandoned_import

    def unreachable(tenant_key: str, *, now: datetime) -> bool:
        raise RuntimeError("connection lost")

    dst._tenant_service.erase_abandoned_import = unreachable  # type: ignore[method-assign]
    finished = _request_and_run(dst, archive, {f"{GARDEN}-{LEAD}": _grant("new-lead@example.com")})
    dst._tenant_service.erase_abandoned_import = real_erase  # type: ignore[method-assign]

    assert finished.status == "cleanup_pending", finished
    assert _rows_of_others(name)["sensor_readings"] > 0  # the half tenant's raw rows wait for the sweep

    result = run_async(dst.expire())

    assert result["abandoned_imports"] == 1
    assert _rows_of_others(name) == {"sensor_readings": 0, "sensor_hourly": 0, "sensor_daily": 0}
    assert ts.new_marks(marks, ts.open_marks(name)) == []
    assert ts.aggregate_snapshot(name) == before
    ts.refresh_within_retention(name)
    assert ts.aggregate_snapshot(name) == before
