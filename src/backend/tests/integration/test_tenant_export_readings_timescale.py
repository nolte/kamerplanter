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
import math
import zipfile
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
import pytest
from psycopg import sql

from app.common.async_bridge import run_async
from app.common.datetimes import now_utc
from app.data_access.timescale.observation_repository import TimescaleObservationRepository
from app.data_access.timescale.schema import ensure_timescale_schema
from app.domain.services.tenant_export_service import StepUpFactors
from tests.integration.test_tenant_export_roundtrip import (
    LEAD,
    _database,
    _export,
    _grant,
    _person,
    _put,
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


def _seed_sensors(db, tenant: str = GARDEN) -> None:
    for sensor in ("s1", "s2"):
        db.collection("sensors").insert(
            {
                "_key": f"{tenant}-{sensor}",
                "name": f"Thermometer {sensor}",
                "metric_type": "temperature",
                "site_key": f"{tenant}-site",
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
    # acceptance-1: every raw row of an archived sensor inside the raw retention, under the new tenant and sensor
    # keys — since the F-34 review also those of the first, partial day before the cut-off (the overlap: a later
    # refresh of those hours finds them and rebuilds the archived hourly values written there).
    with psycopg.connect(ts.conninfo(name)) as conn:
        written = conn.execute(
            "SELECT sensor_key, time, value FROM sensor_readings WHERE tenant_key = %s ORDER BY sensor_key, time",
            (new_tenant,),
        ).fetchall()
    expected = sorted(
        ({f"{GARDEN}-s1": s1, f"{GARDEN}-s2": s2}[key], time, value)
        for time, tenant, key, value in _garden_rows()
        if tenant == GARDEN and key != GONE_SENSOR
    )
    assert sorted((key, time, value) for key, time, value in written) == expected
    assert len(written) == 152
    # acceptance-2 and -6: the report counts each reason. Since F-34 the archive's buckets are no longer "not
    # imported": the first, partial day's hourly buckets lie before the raw cut-off and are written as archived,
    # every later one is rebuilt from the raw rows, the GONE sensor's are skipped.
    report = finished.report
    assert report["readings:raw"] == 152
    assert report["skipped:readings:raw:before_cutoff"] == 0
    assert report["skipped:readings:raw:unknown_sensor"] == 2
    hourly_rows = [row for row in part if row["series"] == "hourly"]
    gone = sum(1 for row in hourly_rows if row["sensor_key"] == GONE_SENSOR)
    assert report["readings:hourly"] == 2
    assert report["skipped:readings:hourly:unknown_sensor"] == gone == 2
    assert report["rebuilt:readings:hourly"] == len(hourly_rows) - 2 - gone > 0
    # The first day's daily bucket is written as archived — its hourly rows begin that day, so it is the last day
    # without a complete hourly day to build from (F-34 review S2); every later one is rebuilt.
    assert report["readings:daily"] == 1
    assert report["rebuilt:readings:daily"] + report["skipped:readings:daily:unknown_sensor"] + 1 == sum(
        1 for row in part if row["series"] == "daily"
    )
    assert not any(key.startswith("not_imported:readings") for key in report)
    # acceptance-4: hourly and daily values of the new tenant, built from its raw rows, for the imported period.
    hourly = repo.query_hourly(s1, cutoff, _day(-1), tenant_key=new_tenant)
    assert len(hourly) == 24 and {bucket.sample_count for bucket in hourly} == {6}
    [daily] = repo.query_daily(s1, cutoff, _day(-1), tenant_key=new_tenant)
    assert daily.sample_count == 144
    # F-34: before the raw cut-off the archive's own hourly buckets, and the day built from them.
    first_day = repo.query_hourly(s1, _day(-3), cutoff, tenant_key=new_tenant)
    assert sorted((b.avg_value, b.sample_count) for b in first_day) == [(1.0, 1), (2.0, 1)]
    [first_daily] = repo.query_daily(s1, _day(-3), cutoff, tenant_key=new_tenant)
    assert (first_daily.avg_value, first_daily.sample_count) == (1.5, 2)
    assert len(repo.query_hourly(s2, _day(-1), _day(0), tenant_key=new_tenant)) == 6
    # The import refreshed both levels only from the cut-off on (the first day's buckets are the archive's: the day
    # after the first hourly row's day is where the days are built, F-34 review S2) — nothing outside.
    assert recorded_refreshes, "the import built no buckets"
    last_day_end = _day(0)
    for view, start, end in recorded_refreshes:
        assert start >= cutoff, (view, start)
        assert end <= last_day_end, (view, end)
    # The only marks the import leaves open lie in the overlap — the first, partial day, whose raw rows and archived
    # hourly buckets it wrote without a refresh; a refresh there rebuilds the very values written (below).
    left = ts.new_marks(marks, ts.open_marks(name))
    assert all(_day(-3) <= low and high <= cutoff for _view, low, high in left), left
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
    # Raw rows are written from the first whole hour inside the two days on (the overlap, F-34 review S1); the
    # cut-off from which hours are built is today's start (now - 2 days + 1 day lies in yesterday).
    first_hour = (now - timedelta(days=2)).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    eligible = [row for row in _garden_rows() if row[1] == GARDEN and row[2] != GONE_SENSOR]
    kept = sorted([row[0] for row in eligible if row[0] >= first_hour] + today)
    assert finished.report["readings:raw"] == len(kept)
    assert finished.report["skipped:readings:raw:before_cutoff"] == len(eligible) + len(today) - len(kept) > 0
    with psycopg.connect(ts.conninfo(name)) as conn:
        written = conn.execute(
            "SELECT time FROM sensor_readings WHERE tenant_key = %s ORDER BY time", (finished.target_tenant_key,)
        ).fetchall()
    assert [row[0] for row in written] == kept


def _failing_refresh(repo):
    def refuse(**_periods):
        raise RuntimeError("the time-series database went away")

    repo.refresh_imported_periods = refuse  # type: ignore[method-assign]


def test_a_failed_import_leaves_no_reading_and_no_mark(installation, arango_pair, tmp_path) -> None:
    """acceptance-5 (a) — the failure after the raw rows were written is rolled back at once (tenant erasure); no
    mark is left from the raw cut-off on."""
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
    # The rollback refreshes no earlier than the import would have (F-34 review 2, SF2): the marks of the overlap —
    # the first, partial day before the raw cut-off (day -2) — stay open, as after a successful import.
    assert all(high <= _day(-2) for _view, _low, high in ts.new_marks(marks, ts.open_marks(name)))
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
    # The rollback refreshes no earlier than the import would have (F-34 review 2, SF2): the marks of the overlap —
    # the first, partial day before the raw cut-off (day -2) — stay open, as after a successful import.
    assert all(high <= _day(-2) for _view, _low, high in ts.new_marks(marks, ts.open_marks(name)))
    assert ts.aggregate_snapshot(name) == before
    ts.refresh_within_retention(name)
    assert ts.aggregate_snapshot(name) == before


# ── F-34 (#3140): the archived hourly and daily buckets are restored inside the target's retentions ──
#
# The source is its own installation (its own TimescaleDB database), fully refreshed while its raw rows existed and
# then aged by the raw retention — so its archive carries every layer. The target is another database. Every
# expectation below is computed here, from the archive and from literal retentions with calendar arithmetic (as
# PostgreSQL does it for ``'2 years'``), never from the production helpers (``effective_*``, ``*_cutoff``).

F34_GARDEN, NEIGHBOUR, THIRD = "ten-f34g", "ten-f34n", "ten-f34c"
F34_GONE = "f34g-gone"  # buckets of the garden under a key that is no sensor of the archive
REL = 1e-9

#: ``(days ago, sensor, hours)`` of the garden's history whose raw rows the source's retention has removed.
_AGED = (
    (1900, "s1", 2),  # older than the daily retention: skipped
    (900, "s1", 4),  # daily only inside the retention: written as archived
    (735, "s1", 2),  # hourly before the hourly cut-off (skipped), daily written as archived
    (700, "s1", 3),  # hourly written as archived, daily rebuilt from it
    (300, "s2", 3),
    (200, "s1", 6),
    (200, "gone", 1),
)


def _value(days: int, hour: int, minute: int) -> float:
    return 10.0 + hour + minute / 7 + days / 1000


def _margin_days() -> int:
    """Days ago of the first UTC day inside the hourly retention ('2 years', calendar): the day of overlap."""
    return (_day(0) - _day_start_after(_years_ago(now_utc(), 2))).days


def _f34_history() -> list[tuple[datetime, str, str, float]]:
    """The garden's raw rows: aged history, a partial first day 40 days ago, two full recent days.

    The aged history includes the first day inside the hourly retention (the day of overlap, F-34 review S1): its
    hourly rows are written beside its archived daily bucket.
    """
    rows: list[tuple[datetime, str, str, float]] = []
    for days, sensor, hours in (*_AGED, (_margin_days(), "s1", 3)):
        key = F34_GONE if sensor == "gone" else f"{F34_GARDEN}-{sensor}"
        for hour in range(hours):
            for minute in (5, 35):
                rows.append(
                    (_day(-days) + timedelta(hours=hour, minutes=minute), F34_GARDEN, key, _value(days, hour, minute))
                )
    s1, s2 = f"{F34_GARDEN}-s1", f"{F34_GARDEN}-s2"
    rows += [(_day(-40) + timedelta(hours=10, minutes=m), F34_GARDEN, s1, 3.0 + m / 9) for m in (0, 30, 60)]
    rows += [(_day(-5) + timedelta(minutes=10 * i), F34_GARDEN, s1, 10.0 + i / 7) for i in range(144)]
    rows += [(_day(-4) + timedelta(hours=h, minutes=30), F34_GARDEN, s2, 30.0 + h / 3) for h in range(6)]
    rows += [(_day(-5) + timedelta(hours=2), F34_GARDEN, F34_GONE, 99.0)]
    return rows


def _years_ago(now: datetime, years: int) -> datetime:
    try:
        return now.replace(year=now.year - years)
    except ValueError:  # 29 February
        return now.replace(year=now.year - years, day=28)


def _day_start_after(edge: datetime) -> datetime:
    start = edge.replace(hour=0, minute=0, second=0, microsecond=0)
    return start if start == edge else start + timedelta(days=1)


def _floor_day(instant: datetime) -> datetime:
    return instant.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def _oracle_cutoffs(
    now: datetime,
    first_raw: datetime | None,
    *,
    raw: timedelta,
    hourly: datetime,
    daily: datetime,
) -> dict[str, datetime | None]:
    """Where each level is written from and where hourly buckets are built from, restated from REQ-056 §8.4 with
    calendar arithmetic. Where the daily buckets are built from is not restated: :func:`_expected_layers` observes it
    from the hourly buckets the garden has after the import (F-34 review 2, SF1).

    *hourly* and *daily* are the instants the retention ends at (``now - '2 years'`` etc.), given by the caller.
    """
    day, hour = timedelta(days=1), timedelta(hours=1)
    edge = now - raw
    raw_from = edge.replace(minute=0, second=0, microsecond=0)
    raw_from = raw_from if raw_from == edge else raw_from + hour
    hourly_from = _day_start_after(hourly)
    hourly_cut = _day_start_after(hourly + day)
    raw_cut = None
    if first_raw is not None:
        raw_cut = max(min(max(_day_start_after(edge + day), _floor_day(first_raw) + day), _floor_day(now)), hourly_from)
    return {
        "raw_from": raw_from,
        "raw": raw_cut,
        "hourly_from": hourly_from,
        "hourly": hourly_cut,
        "daily": _day_start_after(daily + day),
    }


def _first_whole_hourly_day(rows: list[dict[str, str]], cuts: dict[str, datetime | None]):
    """The first day from which the garden has whole days of hourly buckets after the import — observed from the
    archive's rows, not from the production rule (F-34 review 2, SF1).

    Hourly buckets after the import come from two places only: the archive's hourly rows (written, or built where
    raw rows are) — whole from the day after the first day of those rows, which the source's retention may have cut
    — and the raw rows from the raw cut-off on, which the import builds into hourly buckets (raw rows before it
    build none). The first day of those built ones is whole: the raw cut-off is a day start inside the archive's raw
    history. Never before the hourly cut-off (the daily refresh is clamped there); ``None`` without either.
    """
    day = timedelta(days=1)
    hourly = [_when(row) for row in rows if row["series"] == "hourly"]
    built = [
        _when(row) for row in rows if row["series"] == "raw" and cuts["raw"] is not None and _when(row) >= cuts["raw"]
    ]
    starts = [_floor_day(min(hourly)) + day] if hourly else []
    if built:
        starts.append(_floor_day(min(built)))
    return max(cuts["hourly"], min(starts)) if starts else None


def _archive_rows(archive: bytes) -> list[dict[str, str]]:
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        return list(csv.DictReader(io.StringIO(z.read("timeseries/readings.csv").decode("utf-8"))))


def _when(row: dict[str, str]) -> datetime:
    return datetime.fromisoformat(row["time"])


def _bucket_values(row: dict[str, str]) -> tuple[float, float, float, int]:
    return float(row["avg_value"]), float(row["min_value"]), float(row["max_value"]), int(row["sample_count"])


def _close(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return len(a) == len(b) and all(math.isclose(x, y, rel_tol=REL, abs_tol=0.0) for x, y in zip(a, b, strict=True))


_TABLE_SQL = {
    "raw": "SELECT time, tenant_key, sensor_key, sensor_type, value, unit, source, quality_score, raw_value, metadata "
    "FROM sensor_readings",
    "hourly": "SELECT bucket, tenant_key, sensor_key, sensor_type, avg_value, min_value, max_value, sample_count "
    "FROM sensor_hourly",
    "daily": "SELECT bucket, tenant_key, sensor_key, sensor_type, avg_value, min_value, max_value, sample_count "
    "FROM sensor_daily",
}


def _rows(name: str, series: str, *, only: set[str] | None = None, other_than: set[str] | None = None) -> list[tuple]:
    """Every row of one series — read through the views, with the test's own SQL — of some tenants."""
    with psycopg.connect(ts.conninfo(name)) as conn:
        rows = conn.execute(_TABLE_SQL[series]).fetchall()  # noqa: S608 - fixed text
    rows = [tuple(int(v) if isinstance(v, Decimal) else v for v in row) for row in rows]
    if only is not None:
        rows = [row for row in rows if row[1] in only]
    if other_than is not None:
        rows = [row for row in rows if row[1] not in other_than]
    return sorted(rows, key=lambda row: (row[0], row[1], row[2], row[3]))


def _all_tables(name: str, **select: set[str]) -> dict[str, list[tuple]]:
    return {series: _rows(name, series, **select) for series in ("raw", "hourly", "daily")}


def _young_history() -> list[tuple[datetime, str, str, float]]:
    """A garden that began five hours ago (today, or late yesterday): a raw row every ten minutes until 20 min ago."""
    now = now_utc()
    start = (now - timedelta(hours=5)).replace(second=0, microsecond=0)
    start -= timedelta(minutes=start.minute % 10)
    count = int((now - timedelta(minutes=20) - start) / timedelta(minutes=10)) + 1
    return [(start + timedelta(minutes=10 * i), F34_GARDEN, f"{F34_GARDEN}-s1", 20.0 + i / 7) for i in range(count)]


def _two_day_history() -> list[tuple[datetime, str, str, float]]:
    """A garden whose first reading is two days old (#3243 re-review S2): two raw rows in each of two hours of the day
    before yesterday, one row yesterday. Its raw cut-off is yesterday, so the import writes the hours of the day
    before yesterday as archived buckets — and that day lies inside the daily policy's window."""
    first = _day(-2) + timedelta(hours=10)
    s1 = f"{F34_GARDEN}-s1"
    rows = [
        (first + timedelta(hours=h, minutes=m), F34_GARDEN, s1, 10.0 + 10 * h + m / 7) for h in (0, 1) for m in (5, 35)
    ]
    return [*rows, (_day(-1) + timedelta(hours=4), F34_GARDEN, s1, 50.0)]


def _materialisation_table(conn: psycopg.Connection, view: str) -> sql.Composable:
    """The table TimescaleDB keeps *view*'s buckets in — read with the test's own query."""
    row = conn.execute(
        "SELECT materialization_hypertable_schema, materialization_hypertable_name "
        "FROM timescaledb_information.continuous_aggregates WHERE view_name = %s",
        (view,),
    ).fetchone()
    assert row is not None, view
    return sql.Identifier(row[0], row[1])


@pytest.fixture(params=["aged"])
def f34_source(request, arango_pair, tmp_path):
    """The source installation: the garden with documents, sensors and its full history, and its archive.

    * ``aged`` — raw rows of the last 90 days, hourly buckets of two years, daily ones of five (its retentions ran);
    * ``short_hourly`` — the same, but the source kept its hourly buckets only 250 days (F-34 review S2 (b));
    * ``long_raw`` — the same, but the source never dropped a raw row (S2 (a), with a target keeping 800 days);
    * ``young`` — a garden that began five hours ago (S3);
    * ``no_hourly`` — ``aged`` plus four hours 35 days ago, then every hourly bucket gone (review 2, SF1 (1): raw and
      daily rows, no hourly row);
    * ``hourly_late`` — the same, but only the hourly buckets older than 10 days gone (SF1 (2): the first raw row
      older than the first hourly one);
    * ``young_no_raw`` — ``young``, its raw rows gone after the buckets were built (review 2, N2: hourly buckets up to
      the last hour without a raw row below them).
    """
    source, _target = arango_pair
    name = ts.provision_database(f"f34source{request.param}")
    pool = ts.open_pool(name)
    ensure_timescale_schema(pool)
    ts.stop_background_jobs(name)
    history = (
        _young_history()
        if request.param in ("young", "young_no_raw")
        else _two_day_history()
        if request.param == "two_days"
        else _f34_history()
    )
    if request.param in ("no_hourly", "hourly_late"):
        history += [
            (_day(-35) + timedelta(hours=h, minutes=15), F34_GARDEN, f"{F34_GARDEN}-s1", 50.0 + h) for h in range(4)
        ]
    _insert(name, history)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        # Test-only: the source materialised every bucket while its raw rows still existed (a full refresh), then
        # its raw retention dropped the old chunks.
        conn.execute("CALL refresh_continuous_aggregate('sensor_hourly', NULL, NULL)")
        conn.execute("CALL refresh_continuous_aggregate('sensor_daily', NULL, NULL)")
        if request.param in ("aged", "short_hourly", "no_hourly", "hourly_late"):
            conn.execute("SELECT drop_chunks('sensor_readings', older_than => now() - interval '90 days')")
        if request.param == "young_no_raw":
            conn.execute("DELETE FROM sensor_readings")  # test-only: the export reads the materialised buckets
        if request.param in ("no_hourly", "hourly_late"):
            # Test-only: a source without hourly buckets (or only the last 10 days of them).
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE bucket < %s").format(_materialisation_table(conn, "sensor_hourly")),
                (_day(1) if request.param == "no_hourly" else _day(-10),),
            )
        if request.param == "short_hourly":
            # Test-only: what a hourly retention of 250 days leaves (its chunk boundaries aside).
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE bucket < %s").format(_materialisation_table(conn, "sensor_hourly")),
                (_day(-250),),
            )
    repo = TimescaleObservationRepository(pool)
    _seed_tenant(source, F34_GARDEN)
    _seed_sensors(source, F34_GARDEN)
    service = _service(source, tmp_path / "f34-src", readings=repo)
    run_async(_put(service._storage, f"t/{F34_GARDEN}/plant/2026/10/{F34_GARDEN}-att.jpg", b"JPEG"))
    archive = _export(service, source, F34_GARDEN)
    yield archive, service
    pool.close()


def _neighbour_history(name: str, *, with_raw: bool = True) -> None:
    """Another tenant of the target: history past the raw retention (R1-R2) on the garden's days, and raw rows."""
    for days, hours in ((900, 3), (700, 2), (200, 4)):
        ts.age_out_raw_rows(
            name,
            [(_day(-days) + timedelta(hours=h, minutes=20), NEIGHBOUR, "n-sensor", 1.0 + h / 3) for h in range(hours)],
        )
    if with_raw:
        _insert(name, [(_day(-5) + timedelta(hours=h, minutes=20), NEIGHBOUR, "n-sensor", 5.0 + h) for h in range(24)])


def _policy_windows(name: str) -> None:
    """What the two refresh policies do on their next runs (migration 002): their windows, and the jobs themselves."""
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute(
            "CALL refresh_continuous_aggregate('sensor_hourly', now() - interval '3 hours', now() - interval '1 hour')"
        )
        conn.execute(
            "CALL refresh_continuous_aggregate('sensor_daily', now() - interval '3 days', now() - interval '1 day')"
        )
        jobs = conn.execute(
            "SELECT job_id FROM timescaledb_information.jobs WHERE proc_name = 'policy_refresh_continuous_aggregate' "
            "ORDER BY job_id"
        ).fetchall()
        for (job,) in jobs:
            conn.execute("CALL run_job(%s)", (job,))


@pytest.fixture(params=["aged"])
def f34_target(request):
    """The target installation's TimescaleDB in one of the measured states (feature file F-34, I-III, R1-R2, VI).

    * ``aged`` — a neighbour with history past the raw retention, raw rows refreshed within the retentions;
    * ``policy_only`` — the aggregates were never refreshed over a whole range, only the policy windows: a third
      tenant's rows of the last hours, then the neighbour's aged history;
    * ``no_raw`` — only the neighbour's aged history, no raw row at all;
    * ``empty`` — a time-series database without a single row, never refreshed.
    """
    name = ts.provision_database(f"f34target{request.param}")
    pool = ts.open_pool(name)
    ensure_timescale_schema(pool)
    ts.stop_background_jobs(name)
    if request.param == "aged":
        _neighbour_history(name)
        ts.refresh_within_retention(name)
    elif request.param == "policy_only":
        _insert(name, [(now_utc() - timedelta(minutes=m), THIRD, "c-sensor", 2.0 + m / 60) for m in (100, 130, 150)])
        _policy_windows(name)
        # No raw row of the neighbour: such rows would be materialised by the policy runs of their days, which a
        # test cannot replay — the import's own refresh of the raw period would build them and read as a change.
        _neighbour_history(name, with_raw=False)
    elif request.param == "no_raw":
        for days, hours in ((900, 3), (700, 2), (200, 4)):
            ts.age_out_raw_rows(
                name,
                [(_day(-days) + timedelta(hours=h, minutes=20), NEIGHBOUR, "n-sensor", 1.0 + h) for h in range(hours)],
            )
    yield TimescaleObservationRepository(pool), name, request.param
    pool.close()


def _f34_import(arango_pair, tmp_path, repo, archive: bytes):
    _source, target = arango_pair
    _target_with_lead(target)
    return _request_and_run(
        _service(target, tmp_path / "f34-dst", readings=repo),
        archive,
        {f"{F34_GARDEN}-{LEAD}": _grant("new-lead@example.com")},
    )


def _expected_layers(archive: bytes, now: datetime, **retentions: Any):
    """Per series the archived rows the target must show (with how: ``exact`` or ``rebuilt``), the counts, cut-offs."""
    rows = _archive_rows(archive)
    firsts = {
        series: min((_when(row) for row in rows if row["series"] == series), default=None)
        for series in ("raw", "hourly")
    }
    cuts = _oracle_cutoffs(
        now,
        firsts["raw"],
        raw=retentions.get("raw", timedelta(days=90)),
        hourly=retentions.get("hourly_edge", _years_ago(now, 2)),
        daily=retentions.get("daily_edge", _years_ago(now, 5)),
    )
    known = {f"{F34_GARDEN}-s1", f"{F34_GARDEN}-s2"}
    cuts["daily_built_from"] = _first_whole_hourly_day(rows, cuts)
    layers: dict[str, dict[tuple[str, datetime], tuple[str, tuple]]] = {"hourly": {}, "daily": {}}
    counts: dict[str, int] = {}
    for row in rows:
        series = row["series"]
        if series == "raw":
            continue
        when = _when(row)
        start, built = (
            (cuts["hourly_from"], cuts["raw"]) if series == "hourly" else (cuts["daily"], cuts["daily_built_from"])
        )
        assert start is not None
        if row["sensor_key"] not in known:
            reason = f"skipped:readings:{series}:unknown_sensor"
        elif when < start:
            reason = f"skipped:readings:{series}:before_cutoff"
        elif built is not None and when >= built:
            reason = f"rebuilt:readings:{series}"
        else:
            reason = f"readings:{series}"
        counts[reason] = counts.get(reason, 0) + 1
        if row["sensor_key"] in known and when >= start:
            layers[series][(row["sensor_key"], when)] = (
                "rebuilt" if built is not None and when >= built else "exact",
                _bucket_values(row),
            )
    return layers, counts, cuts


def _imported(name: str, tenant: str, series: str, sensors: dict[str, str]) -> dict[tuple[str, datetime], tuple]:
    back = {new: old for old, new in sensors.items()}
    found: dict[tuple[str, datetime], tuple] = {}
    for row in _rows(name, series, only={tenant}):
        key = (back[row[2]], row[0])
        assert key not in found, f"{series} bucket {key} shows twice"
        found[key] = tuple(row[4:8])
    return found


def _sensor_map(target) -> dict[str, str]:
    names = _new_sensor_keys(target)
    return {f"{F34_GARDEN}-s1": names["Thermometer s1"], f"{F34_GARDEN}-s2": names["Thermometer s2"]}


def _assert_layers(expected, found) -> None:
    assert set(found) == set(expected), (sorted(set(expected) - set(found)), sorted(set(found) - set(expected)))
    for key, (how, values) in expected.items():
        if how == "exact":
            assert found[key] == values, (key, found[key], values)
        else:
            assert _close(found[key], values), (key, found[key], values)


def test_the_import_restores_every_archived_bucket_inside_the_retentions_exactly_once(
    f34_source, f34_target, arango_pair, tmp_path, recorded_refreshes
) -> None:
    """acceptance-1, -2 — four layers, each from where the cut-offs say; the report counts every reason."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    recorded_refreshes.clear()
    now = now_utc()

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    layers, counts, cuts = _expected_layers(archive, now)
    sensors = _sensor_map(arango_pair[1])
    tenant = finished.target_tenant_key or ""
    for series in ("hourly", "daily"):
        _assert_layers(layers[series], _imported(name, tenant, series, sensors))
    # Every layer is present in the seed, so each rule was exercised.
    assert (
        {how for how, _v in layers["hourly"].values()}
        == {how for how, _v in layers["daily"].values()}
        == {
            "exact",
            "rebuilt",
        }
    )
    for reason, count in counts.items():
        assert finished.report[reason] == count, reason
    assert counts["skipped:readings:hourly:before_cutoff"] > 0 and counts["skipped:readings:daily:before_cutoff"] > 0
    assert counts["skipped:readings:hourly:unknown_sensor"] > 0
    # The day of overlap: hourly rows written beside the archived daily bucket.
    margin = _day(-_margin_days())
    assert layers["hourly"][(f"{F34_GARDEN}-s1", margin)][0] == "exact"
    assert layers["daily"][(f"{F34_GARDEN}-s1", margin)][0] == "exact"
    # One refresh: sensor_hourly only from the raw cut-off on, sensor_daily only from the daily built-from day on.
    views = [view for view, _s, _e in recorded_refreshes]
    assert views == ["sensor_hourly", "sensor_daily"], recorded_refreshes
    for view, start, _end in recorded_refreshes:
        assert start >= (cuts["raw"] if view == "sensor_hourly" else cuts["daily_built_from"]), (view, start)


def test_the_cut_offs_follow_the_targets_hourly_and_daily_retention_policies(
    f34_source, f34_target, arango_pair, tmp_path
) -> None:
    """acceptance-2 — 400 hourly and 1000 daily days: the 700-day hours are skipped, their day written as archived."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        # The jobs are not scheduled (fixture): changing their config moves no row.
        for relation, interval in (("sensor_hourly", "400 days"), ("sensor_daily", "1000 days")):
            conn.execute(
                "SELECT alter_job(job_id, config => jsonb_set(config, '{drop_after}', to_jsonb(%s::text))) "
                "FROM timescaledb_information.jobs WHERE proc_name = 'policy_retention' AND hypertable_name = %s",
                (interval, relation),
            )
    now = now_utc()

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    layers, counts, _cuts = _expected_layers(
        archive, now, hourly_edge=now - timedelta(days=400), daily_edge=now - timedelta(days=1000)
    )
    sensors = _sensor_map(arango_pair[1])
    tenant = finished.target_tenant_key or ""
    for series in ("hourly", "daily"):
        _assert_layers(layers[series], _imported(name, tenant, series, sensors))
    for reason, count in counts.items():
        assert finished.report[reason] == count, reason
    # The 700-day hours lie before the hourly cut-off now; their day is written as archived instead of rebuilt.
    assert not any(when < _day(-399) for _s, when in layers["hourly"])
    assert any(how == "exact" and when == _day(-700) for (_s, when), (how, _v) in layers["daily"].items())


def _daily_from_hourly(hourly: list[tuple]) -> dict[tuple[str, str, datetime], tuple]:
    """The daily values a tenant's hourly rows yield (migration 002: avg of avg, min, max, sum of counts)."""
    groups: dict[tuple[str, str, datetime], list[tuple]] = {}
    for bucket, tenant, sensor, _type, avg, low, high, count in hourly:
        day = bucket.replace(hour=0, minute=0, second=0, microsecond=0)
        groups.setdefault((tenant, sensor, day), []).append((avg, low, high, count))
    return {
        key: (
            sum(v[0] for v in values) / len(values),
            min(v[1] for v in values),
            max(v[2] for v in values),
            sum(v[3] for v in values),
        )
        for key, values in groups.items()
    }


def _imported_hourly_days(name: str, tenant: str) -> tuple[datetime, datetime]:
    days = [row[0].replace(hour=0, minute=0, second=0, microsecond=0) for row in _rows(name, "hourly", only={tenant})]
    return min(days), max(days) + timedelta(days=1)


def _assert_others_kept(name: str, before: dict[str, list[tuple]], window: tuple[datetime, datetime] | None) -> None:
    """acceptance-3: no row of another tenant missing; raw and hourly identical; daily identical outside the imported
    hourly period and inside it what their own hourly rows yield (and within 1e-9 of before)."""
    tenants = {row[1] for rows in before.values() for row in rows}
    after = _all_tables(name, only=tenants)
    assert after["raw"] == before["raw"]
    assert after["hourly"] == before["hourly"]
    assert [row[:4] for row in after["daily"]] == [row[:4] for row in before["daily"]]
    built = _daily_from_hourly(after["hourly"])
    for old, new in zip(before["daily"], after["daily"], strict=True):
        if window is not None and window[0] <= new[0] < window[1]:
            assert _close(tuple(new[4:8]), tuple(old[4:8])), (old, new)
            assert _close(tuple(new[4:8]), built[(new[1], new[2], new[0])]), new
        else:
            assert new == old


EXPOSED = "ten-f34x"  # a tenant imported before: buckets written directly, without the rows below them


def _write_directly(name: str, view: str, rows: list[tuple[datetime, str, str, float]]) -> None:
    """Buckets as an earlier import wrote them — straight into the materialisation table, no row below them."""
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        table = _materialisation_table(conn, view)
        for bucket, tenant, sensor, value in rows:
            conn.execute(
                sql.SQL(
                    "INSERT INTO {} (bucket, tenant_key, sensor_key, sensor_type, avg_value, min_value, max_value, "
                    "sample_count) VALUES (%s, %s, %s, 'temperature', %s, %s, %s, 3)"
                ).format(table),
                (bucket, tenant, sensor, value, value - 1, value + 1),
            )


def _exposed_neighbour(name: str) -> None:
    """Hourly buckets inside the raw retention but before the garden's raw cut-off, and a daily bucket on the first
    day inside the hourly retention — each without the rows below it. Any refresh of sensor_hourly there, or of
    sensor_daily from that day instead of the hourly cut-off, deletes them (measured, R3)."""
    hours_in = (now_utc() - timedelta(days=90)).replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
    hours = [
        (hours_in, EXPOSED, "x-sensor", 4.0),
        (_day(-60) + timedelta(hours=5), EXPOSED, "x-sensor", 5.0),
        (_day(-40) + timedelta(hours=12), EXPOSED, "x-sensor", 6.0),  # the garden's first raw day
    ]
    _write_directly(name, "sensor_hourly", hours)
    # Its days as its hours make them (one hour each), and the exposed day without any hour.
    days = [(_floor_day(bucket), tenant, sensor, value) for bucket, tenant, sensor, value in hours]
    _write_directly(name, "sensor_daily", [*days, (_day(-_margin_days()), EXPOSED, "x-sensor", 7.0)])


def test_no_value_of_another_tenant_is_lost_and_their_days_still_match_their_hours(
    f34_source, f34_target, arango_pair, tmp_path
) -> None:
    """acceptance-3 — the neighbour's old buckets stand without raw rows (R1-R2) on the very days the garden writes;
    a tenant imported before has buckets without the rows below them right where any wider refresh would reach."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    _exposed_neighbour(name)
    before = _all_tables(name, only={NEIGHBOUR, EXPOSED})
    assert any(row[0] == _day(-200) + timedelta(hours=0) for row in before["hourly"]), "no aged neighbour bucket"
    assert not any(row[0] < _day(-90) for row in before["raw"])
    now = now_utc()

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    _layers, _counts, cuts = _expected_layers(archive, now)
    window = _imported_hourly_days(name, finished.target_tenant_key or "")
    assert window[0] <= _day(-700) and window[1] > _day(-200)  # the neighbour's aged days lie inside it
    # The days the import may rebuild: from the daily built-from day on — the exposed day before it stays as it was.
    built_from = cuts["daily_built_from"]
    assert built_from is not None and built_from > _day(-_margin_days())
    _assert_others_kept(name, before, (built_from, window[1]))


def _failing_hourly_refresh(repo) -> None:
    def refuse(**_periods):
        raise RuntimeError("the time-series database went away")

    repo.refresh_imported_periods = refuse  # type: ignore[method-assign]


@pytest.mark.parametrize("through", ["rollback", "sweep"])
def test_a_failed_import_after_the_buckets_were_written_leaves_none_and_keeps_the_others(
    f34_source, f34_target, arango_pair, tmp_path, through
) -> None:
    """acceptance-3 — the rollback (and the sweep of a rollback that failed) removes every written bucket of the new
    tenant, those older than the raw retention included; nobody else's value changes — also not the buckets of a
    tenant imported before that stand without the level below them in the import's overlap (F-34 review 2, SF2:
    the rollback's refresh stays behind the import's cut-offs)."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    _source, target = arango_pair
    _target_with_lead(target)
    _exposed_neighbour(name)
    before = _all_tables(name, only={NEIGHBOUR, EXPOSED})
    dst = _service(target, tmp_path / "f34-dst", readings=repo)
    written: list[int] = []
    real_insert = repo.insert_archived_buckets

    def counting(series, buckets):
        count = real_insert(series, buckets)
        written.append(count)
        return count

    repo.insert_archived_buckets = counting  # type: ignore[method-assign]
    _failing_hourly_refresh(repo)  # raw rows and archived buckets written, the daily level not yet built
    if through == "sweep":
        real_erase = dst._tenant_service.erase_abandoned_import

        def unreachable(tenant_key: str, *, now: datetime) -> bool:
            raise RuntimeError("connection lost")

        dst._tenant_service.erase_abandoned_import = unreachable  # type: ignore[method-assign]

    finished = _request_and_run(dst, archive, {f"{F34_GARDEN}-{LEAD}": _grant("new-lead@example.com")})

    assert sum(written) > 0, "the failure came before any bucket was written"
    if through == "sweep":
        assert finished.status == "cleanup_pending", finished
        dst._tenant_service.erase_abandoned_import = real_erase  # type: ignore[method-assign]
        assert _all_tables(name, other_than={NEIGHBOUR, EXPOSED})["hourly"], (
            "the half tenant's buckets wait for the sweep"
        )
        assert run_async(dst.expire())["abandoned_imports"] == 1
    else:
        assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
    assert _all_tables(name, other_than={NEIGHBOUR, EXPOSED}) == {"raw": [], "hourly": [], "daily": []}
    assert _all_tables(name, only={EXPOSED}) == {
        level: [row for row in rows if row[1] == EXPOSED] for level, rows in before.items()
    }
    # The rollback rebuilt the days of the deleted hourly buckets from the day the import would have built them.
    _layers, _counts, cuts = _expected_layers(archive, now_utc())
    assert cuts["daily_built_from"] is not None
    _assert_others_kept(name, before, (cuts["daily_built_from"], _day(0)))


def test_a_failure_between_the_hourly_and_the_daily_refresh_leaves_none_and_keeps_the_others(
    f34_source, f34_target, arango_pair, tmp_path, monkeypatch
) -> None:
    """F-34 review 2 N3 — the import's one refresh call builds sensor_hourly, then sensor_daily; the database goes
    away in between (the hourly buckets of the raw period are built, the days not). The rollback removes every
    reading of the new tenant and refreshes behind the cut-offs; nobody else's value changes."""
    from app.data_access.timescale import observation_repository

    archive, _src = f34_source
    repo, name, _state = f34_target
    _exposed_neighbour(name)
    before = _all_tables(name, only={NEIGHBOUR, EXPOSED})
    real = observation_repository.refresh_aggregate_bounded
    calls: list[str] = []

    def daily_fails_once(conn, view, *args, **kwargs):
        calls.append(view)
        if view == "sensor_daily" and calls.count("sensor_daily") == 1:
            raise RuntimeError("the time-series database went away")
        return real(conn, view, *args, **kwargs)

    monkeypatch.setattr(observation_repository, "refresh_aggregate_bounded", daily_fails_once)

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
    assert calls[:2] == ["sensor_hourly", "sensor_daily"], calls  # the hourly refresh ran before the failure
    assert _all_tables(name, other_than={NEIGHBOUR, EXPOSED}) == {"raw": [], "hourly": [], "daily": []}
    assert _all_tables(name, only={EXPOSED}) == {
        level: [row for row in rows if row[1] == EXPOSED] for level, rows in before.items()
    }
    _layers, _counts, cuts = _expected_layers(archive, now_utc())
    assert cuts["daily_built_from"] is not None
    _assert_others_kept(name, before, (cuts["daily_built_from"], _day(0)))


OTHER_F34 = "ten-f34o"  # a tenant with raw rows in the garden's overlap


def _close_tables(found: dict[str, list[tuple]], expected: dict[str, list[tuple]]) -> None:
    for series in ("hourly", "daily"):
        assert [row[:4] for row in found[series]] == [row[:4] for row in expected[series]], series
        for new, old in zip(found[series], expected[series], strict=True):
            assert _close(tuple(new[4:7]), tuple(old[4:7])) and new[7] == old[7], (series, old, new)


def test_a_later_refresh_in_the_overlap_rebuilds_the_imported_values(f34_source, f34_target, arango_pair, tmp_path):
    """F-34 review S1 — after the import, another tenant's sensor with raw rows in the garden's overlap is deleted
    (its refresh reaches the garden's first raw day), then the widest windows any later refresh may use — a second
    import with an earlier raw cut-off, a delete there — run: the garden's hourly AND daily values are still there."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    _insert(
        name,
        [
            (_day(-60) + timedelta(hours=5, minutes=20), OTHER_F34, "o-sensor", 1.0),
            (_day(-40) + timedelta(hours=10, minutes=20), OTHER_F34, "o-sensor", 2.0),
        ],
    )
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        for day in (-60, -40):  # inside the raw retention: as the policy built them when they were young
            conn.execute("CALL refresh_continuous_aggregate('sensor_hourly', %s, %s)", (_day(day), _day(day + 1)))
            conn.execute("CALL refresh_continuous_aggregate('sensor_daily', %s, %s)", (_day(day), _day(day + 1)))
    finished = _f34_import(arango_pair, tmp_path, repo, archive)
    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    tenant = finished.target_tenant_key or ""
    imported = _all_tables(name, only={tenant})
    first_raw_day = [row for row in imported["hourly"] if _day(-40) <= row[0] < _day(-39)]
    assert len(first_raw_day) == 2, "the garden's first raw day has no archived hourly bucket"
    neighbour = _all_tables(name, only={NEIGHBOUR})

    repo.delete_by_sensor("o-sensor", OTHER_F34)
    # #3243: the delete's refresh runs in the catch-up; it is the refresh this test means.
    assert repo.process_pending_refreshes(limit=10).refreshed == 1
    now = now_utc()
    widest_hourly = (now - timedelta(days=90)).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        # Test-only: the earliest any bounded refresh may start, up to where the policies take over.
        conn.execute(
            "CALL refresh_continuous_aggregate('sensor_hourly', %s, %s)",
            (widest_hourly, now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)),
        )
        conn.execute("CALL refresh_continuous_aggregate('sensor_daily', %s, %s)", (_day(-_margin_days()), _day(-1)))

    _close_tables(_all_tables(name, only={tenant}), imported)
    assert _all_tables(name, only={NEIGHBOUR}) == neighbour


def _keep_raw_rows(name: str, interval: str) -> None:
    """Test-only: the target's raw retention policy set to *interval* (its jobs are not scheduled, no row moves)."""
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute(
            "SELECT alter_job(job_id, config => jsonb_set(config, '{drop_after}', to_jsonb(%s::text))) "
            "FROM timescaledb_information.jobs WHERE proc_name = 'policy_retention' "
            "AND hypertable_name = 'sensor_readings'",
            (interval,),
        )


@pytest.mark.parametrize(
    ("f34_source", "f34_target"), [("no_hourly", "empty"), ("hourly_late", "empty")], indirect=True
)
def test_raw_rows_before_the_raw_cut_off_build_no_day(f34_source, f34_target, arango_pair, tmp_path) -> None:
    """F-34 review 2 SF1 — a target keeping raw rows 30 days (as a backup imported long after its export): the raw
    rows 35 and 40 days back are not written and build no hour. Their days' archived daily buckets are written,
    not counted rebuilt — (1) an archive without hourly rows, (2) one whose hourly rows begin after its raw rows."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    _keep_raw_rows(name, "30 days")
    now = now_utc()

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    layers, counts, _cuts = _expected_layers(archive, now, raw=timedelta(days=30))
    tenant = finished.target_tenant_key or ""
    _assert_layers(layers["daily"], _imported(name, tenant, "daily", _sensor_map(arango_pair[1])))
    for reason, count in counts.items():
        assert finished.report[reason] == count, reason
    # The case is present: the day 35 days back has an archived daily bucket and, after the import, no hourly one.
    s1 = f"{F34_GARDEN}-s1"
    assert layers["daily"][(s1, _day(-35))][0] == "exact"
    assert not [row for row in _rows(name, "hourly", only={tenant}) if _day(-35) <= row[0] < _day(-34)]


@pytest.mark.parametrize(("f34_source", "f34_target"), [("short_hourly", "aged"), ("long_raw", "empty")], indirect=True)
def test_no_day_is_counted_rebuilt_that_nothing_builds(f34_source, f34_target, arango_pair, tmp_path) -> None:
    """F-34 review S2 — (b) a source that kept its hourly rows 250 days: the days between the hourly cut-off and
    its first hourly row are written as archived; (a) a target keeping raw rows 800 days, longer than its hourly
    ones: the days up to the hourly cut-off are written, not left to a refresh the hourly retention clamps away."""
    archive, _src = f34_source
    repo, name, state = f34_target
    retentions: dict[str, Any] = {}
    if state == "empty":  # the long_raw source
        with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
            conn.execute(
                "SELECT alter_job(job_id, config => jsonb_set(config, '{drop_after}', '\"800 days\"')) "
                "FROM timescaledb_information.jobs WHERE proc_name = 'policy_retention' "
                "AND hypertable_name = 'sensor_readings'"
            )
        retentions["raw"] = timedelta(days=800)
    now = now_utc()

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    layers, counts, cuts = _expected_layers(archive, now, **retentions)
    sensors = _sensor_map(arango_pair[1])
    tenant = finished.target_tenant_key or ""
    for series in ("hourly", "daily"):
        _assert_layers(layers[series], _imported(name, tenant, series, sensors))
    for reason, count in counts.items():
        assert finished.report[reason] == count, reason
    # The case is present. (b): days written as archived between the hourly cut-off and the day after the first
    # hourly row (-250); (a): a day before the hourly cut-off but after the raw one, written as archived.
    exact_days = {when for (_s, when), (how, _v) in layers["daily"].items() if how == "exact"}
    if state == "aged":
        assert {_day(-700), _day(-300)} <= exact_days and cuts["daily_built_from"] > _day(-300)
    else:
        assert cuts["raw"] is not None and _day(-735) in exact_days


@pytest.mark.parametrize(("f34_source", "f34_target"), [("young", "policy_only")], indirect=True)
def test_a_young_gardens_hours_outlast_a_policy_run_after_a_new_reading(
    f34_source, f34_target, arango_pair, tmp_path
) -> None:
    """F-34 review S3 — a garden that began hours ago: another tenant's new reading in the refresh policy's window,
    then the policy runs. Every archived hour the policy has passed is there with its value, none deleted for lack
    of raw rows (measured on 2.32.2: a written bucket without raw rows in a refreshed hour is deleted)."""
    archive, _src = f34_source
    repo, name, _state = f34_target

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    now = now_utc()
    _insert(
        name,
        [(now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=2, minutes=-15), THIRD, "c-sensor", 9.0)],
    )
    _policy_windows(name)
    passed = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    expected = {
        _when(row): _bucket_values(row)
        for row in _archive_rows(archive)
        if row["series"] == "hourly" and _when(row) + timedelta(hours=1) <= passed
    }
    assert expected, "no archived hour the policy has passed"
    found = {row[0]: tuple(row[4:8]) for row in _rows(name, "hourly", only={finished.target_tenant_key or ""})}
    for bucket, values in expected.items():
        assert bucket in found, (bucket, sorted(found))
        assert _close(found[bucket], values), (bucket, found[bucket], values)


@pytest.mark.parametrize(("f34_source", "f34_target"), [("young_no_raw", "policy_only")], indirect=True)
def test_no_bucket_is_written_where_a_refresh_policy_rebuilds_it_from_nothing(
    f34_source, f34_target, arango_pair, tmp_path
) -> None:
    """F-34 review 2 N2 — hourly buckets of the last hours, no raw row below them. Measured on 2.32.2: the refresh
    policy deletes such a bucket on its next run that covers it (above the invalidation threshold) or once another
    tenant's reading marks its hour. Every archived bucket a run may still cover (from ``now - 3 hours``, the policy's
    start_offset, rounded up to the hour) is counted ``in_refresh_window``, not written; every written one outlasts
    the policy's runs."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    now = now_utc()

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    archived = sorted(_when(row) for row in _archive_rows(archive) if row["series"] == "hourly")
    # A run covers the hours from now - 3 hours rounded up to the hour on (measured).
    reach = now - timedelta(hours=3)
    first_reached = reach.replace(minute=0, second=0, microsecond=0)
    first_reached += timedelta(hours=1) if first_reached < reach else timedelta(0)
    reached = [bucket for bucket in archived if bucket >= first_reached]
    assert reached and len(reached) < len(archived), archived  # both kinds are present
    assert finished.report.get("skipped:readings:hourly:in_refresh_window", 0) == len(reached)
    tenant = finished.target_tenant_key or ""
    written = _rows(name, "hourly", only={tenant})
    assert [row[0] for row in written] == [bucket for bucket in archived if bucket not in reached]
    # Another tenant's readings in every hour of the policy's reach, then the policy's runs — and the windows its
    # next runs cover (from the hour its reach begins in, up to now).
    hour = now.replace(minute=0, second=0, microsecond=0)
    reached_hours = int((hour - first_reached) / timedelta(hours=1)) + 1
    _insert(
        name, [(first_reached + timedelta(hours=h, minutes=10), THIRD, "c-sensor", 9.0) for h in range(reached_hours)]
    )
    _policy_windows(name)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute("CALL refresh_continuous_aggregate('sensor_hourly', %s, %s)", (first_reached, hour))
    assert _rows(name, "hourly", only={tenant}) == written


def test_a_daily_retention_policy_without_drop_after_does_not_block_a_delete(f34_target) -> None:
    """F-34 review S4 — ``drop_created_before`` on sensor_daily (TimescaleDB 2.32 accepts it): a delete refreshes
    only from the levels its aggregates are built from, so it reads only their policies and completes."""
    repo, name, _state = f34_target
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute("SELECT remove_retention_policy('sensor_daily')")
        conn.execute("SELECT add_retention_policy('sensor_daily', drop_created_before => INTERVAL '5 years')")
    assert _rows(name, "raw", only={NEIGHBOUR})

    assert repo.delete_by_sensor("n-sensor", NEIGHBOUR) == 24
    # #3243: the delete's refresh runs in the catch-up, which reads the same two policies — and completes too.
    caught_up = repo.process_pending_refreshes(limit=10)
    assert (caught_up.refreshed, caught_up.failed) == (1, 0)

    assert _all_tables(name, only={NEIGHBOUR}) == {"raw": [], "hourly": [], "daily": []}


def test_control_a_refresh_of_sensor_hourly_past_the_raw_retention_deletes_the_neighbours_hours(f34_target) -> None:
    """acceptance-3 control (measured R3) — why the import never refreshes sensor_hourly before the raw cut-off."""
    _repo, name, _state = f34_target
    assert _rows(name, "hourly", only={NEIGHBOUR}), "no aged neighbour bucket"
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        # Test-only: the very call no application code may make (#3172).
        conn.execute("CALL refresh_continuous_aggregate('sensor_hourly', %s, %s)", (_day(-200), _day(-199)))

    assert not any(row[0].date() == _day(-200).date() for row in _rows(name, "hourly", only={NEIGHBOUR}))


@pytest.mark.parametrize("f34_target", ["policy_only", "no_raw", "empty"], indirect=True)
def test_imported_buckets_outlast_the_policy_runs_of_an_installation_never_refreshed_in_full(
    f34_source, f34_target, arango_pair, tmp_path, recorded_refreshes
) -> None:
    """acceptance-4 — the policy windows and jobs after the import change no value; every refresh stays inside the
    retention of its level and after its cut-off (so the guard of #3172 would admit it)."""
    archive, _src = f34_source
    repo, name, state = f34_target
    others = {NEIGHBOUR, THIRD}
    before_others = _all_tables(name, only=others)
    recorded_refreshes.clear()
    now = now_utc()

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    tenant = finished.target_tenant_key or ""
    imported = _all_tables(name, only={tenant})
    assert any(row[0] < _day(-700) for row in imported["daily"]), state
    _layers, _counts, cuts = _expected_layers(archive, now)

    _policy_windows(name)

    assert _all_tables(name, only={tenant}) == imported
    assert _all_tables(name, only=others) == before_others
    for view, start, _end in recorded_refreshes:
        if view == "sensor_hourly":
            assert start >= cuts["raw"] and start >= now - timedelta(days=90), (view, start)
        else:
            assert start >= cuts["daily_built_from"] and start > _years_ago(now, 2) + timedelta(days=1), (view, start)


@pytest.mark.parametrize(
    ("change", "statement"),
    [
        ("materialized_only", "ALTER MATERIALIZED VIEW sensor_daily SET (timescaledb.materialized_only = false)"),
        # A materialisation table cannot be altered ("operation not supported on materialization tables"): a
        # changed layout comes from a changed aggregate — here sensor_daily rebuilt with one column more.
        (
            "column",
            "DROP MATERIALIZED VIEW sensor_daily; "
            "CREATE MATERIALIZED VIEW sensor_daily WITH (timescaledb.continuous, timescaledb.materialized_only = true) "
            "AS SELECT time_bucket('1 day', bucket) AS bucket, tenant_key, sensor_key, sensor_type, "
            "AVG(avg_value) AS avg_value, MIN(min_value) AS min_value, MAX(max_value) AS max_value, "
            "SUM(sample_count) AS sample_count, COUNT(*) AS hours "
            "FROM sensor_hourly GROUP BY time_bucket('1 day', bucket), tenant_key, sensor_key, sensor_type "
            "WITH NO DATA",
        ),
    ],
)
def test_an_aggregate_layout_the_import_does_not_know_fails_it_before_any_reading_is_written(
    f34_source, f34_target, arango_pair, tmp_path, change, statement
) -> None:
    """acceptance-5 — the layout pin (``resolve_aggregate_tables`` and the written columns) and materialized_only."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    _source, target = arango_pair
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        for part in statement.split("; "):
            conn.execute(part)
    before = _all_tables(name, only={NEIGHBOUR})
    writes: list[str] = []
    for method in ("insert_batch", "insert_archived_buckets"):
        real = getattr(repo, method)

        def spy(*args, _real=real, _method=method):
            writes.append(_method)
            return _real(*args)

        setattr(repo, method, spy)

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED"), change
    assert writes == [], change
    assert _all_tables(name, other_than={NEIGHBOUR}) == {"raw": [], "hourly": [], "daily": []}
    assert _all_tables(name, only={NEIGHBOUR}) == before
    # The garden was rolled back: only the installation's platform tenant is left.
    assert [tenant["_key"] for tenant in target.collection("tenants").all()] == ["platform"]


def test_a_missing_aggregate_fails_the_import_before_any_reading_is_written(
    f34_source, f34_target, arango_pair, tmp_path
) -> None:
    """acceptance-5 — without sensor_daily nothing is written and the garden is rolled back; the erasure's readings
    step refuses too (#1793) and stays open for its retry."""
    archive, _src = f34_source
    repo, name, _state = f34_target
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute("DROP MATERIALIZED VIEW sensor_daily")
    before = {"raw": _rows(name, "raw"), "hourly": _rows(name, "hourly")}

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
    assert [tenant["_key"] for tenant in arango_pair[1].collection("tenants").all()] == ["platform"]
    assert {"raw": _rows(name, "raw"), "hourly": _rows(name, "hourly")} == before
    # The erasure's readings step refuses without the aggregate (#1793): its record stays open for the retry beat.
    [record] = arango_pair[1].collection("tenant_erasure_records").all()
    assert record["status"] == "partially_completed"


def _parts_of(archive: bytes) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for part in z.namelist():
            if part.endswith(".jsonl"):
                out[part] = [json.loads(line) for line in z.read(part).splitlines() if line.strip()]
    return out


def test_the_round_trip_restores_the_garden_with_its_sensor_history_inside_the_retentions(
    f34_source, f34_target, arango_pair, tmp_path
) -> None:
    """acceptance-6 (the sprint's value proof) — export, upload, pre-check, e-mail mapping, start from the
    pre-check, re-export: the same data but keys, import time and instance id, the readings within the retentions."""
    from tests.integration.test_tenant_export_roundtrip import GROWER, _prechecked, _start, _substitute

    first, _src = f34_source
    repo, name, _state = f34_target
    _source, target = arango_pair
    _target_with_lead(target)
    dst = _service(target, tmp_path / "f34-dst", readings=repo)
    now = now_utc()

    checked = _prechecked(dst, first)
    assert (checked.status, checked.verified) == ("awaiting_start", True)
    started = _start(dst, checked.key or "", {f"{F34_GARDEN}-{LEAD}": _grant("new-lead@example.com")})
    finished = run_async(dst.run_import(started.key or ""))
    assert finished is not None and finished.status == "completed", finished
    new_tenant = finished.target_tenant_key or ""
    request = dst.request_export(
        requester=_person("new-lead"),
        authenticated_with_api_key=False,
        origin="tenant_management",
        factors=StepUpFactors(password="pw"),
        client_ip=None,
        slug=target.collection("tenants").get(new_tenant)["slug"],
    )
    done = run_async(dst.run_export(request.key or ""))
    assert done is not None and done.status == "completed"
    stream = run_async(dst.open_download(done))

    async def read() -> bytes:
        return b"".join([chunk async for chunk in stream])

    second = run_async(read())

    # Documents: the same rows but their keys (the roundtrip module's comparison), the sensors matched by name.
    one, two = _parts_of(first), _parts_of(second)
    sensors = _sensor_map(target)
    table: dict[str, str] = {
        F34_GARDEN: new_tenant,
        f"t/{F34_GARDEN}/": f"t/{new_tenant}/",
        f"{F34_GARDEN}-{LEAD}": "new-lead",
        f"{F34_GARDEN}-{GROWER}": "_anonymized",
        **sensors,
    }
    for part, rows in one.items():
        if part.startswith("collections/") and part != "collections/sensors.jsonl":
            assert len(rows) == len(two.get(part, [])), part
            for old_row, new_row in zip(sorted(rows, key=lambda r: r["_key"]), two[part], strict=True):
                table[old_row["_key"]] = new_row["_key"]
    for part, rows in one.items():
        if part == "members.jsonl":
            continue
        expected = sorted(
            json.dumps(_substitute({k: v for k, v in row.items() if k != "_key"}, table), sort_keys=True)
            for row in rows
        )
        actual = sorted(json.dumps({k: v for k, v in row.items() if k != "_key"}, sort_keys=True) for row in two[part])
        if part == "collections/plant_instances.jsonl":
            expected = [e.replace('"mother_key": "dangling-plant-of-nobody"', '"mother_key": null') for e in expected]
        assert actual == expected, part
    assert [m["user_key"] for m in two["members.jsonl"]] == ["new-lead"]
    with zipfile.ZipFile(io.BytesIO(second)) as z:
        assert z.read(f"objects/plant/2026/10/{F34_GARDEN}-att.jpg") == b"JPEG"

    # Readings: raw rows inside the raw retention exactly; hourly and daily buckets inside the retentions, the archived
    # layers exactly and the rebuilt ones within 1e-9 — nothing more, nothing less.
    layers, _counts, cuts = _expected_layers(first, now)
    rows_two = _archive_rows(second)
    back = {new: old for old, new in sensors.items()}

    def raw_cells(row: dict[str, str], key: str) -> tuple:
        return (
            key,
            row["time"],
            row["sensor_type"],
            row["value"],
            row["unit"],
            row["source"],
            row["quality_score"],
            row["raw_value"],
            row["metadata"],
        )

    expected_raw = sorted(
        raw_cells(row, row["sensor_key"])
        for row in _archive_rows(first)
        if row["series"] == "raw" and row["sensor_key"] in sensors and _when(row) >= cuts["raw_from"]
    )
    actual_raw = sorted(raw_cells(row, back[row["sensor_key"]]) for row in rows_two if row["series"] == "raw")
    assert actual_raw == expected_raw and len(actual_raw) > 100
    for series in ("hourly", "daily"):
        found = {
            (back[row["sensor_key"]], _when(row)): _bucket_values(row) for row in rows_two if row["series"] == series
        }
        assert len(found) == sum(1 for row in rows_two if row["series"] == series)  # exactly once
        _assert_layers(layers[series], found)


# ── #3243: a refresh the deletes left pending never runs while an import writes readings ──


def _pending_refresh_over(name: str, first: datetime, end: datetime) -> None:
    """Test-only: an outbox row as a delete of another tenant's readings over [first, end) would have left it."""
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute(
            "INSERT INTO aggregate_refresh_outbox (hourly_start, hourly_end, daily_start, daily_end) "
            "VALUES (%s, %s, %s, %s)",
            (first, end, first, end),
        )


def _pending_rows(name: str) -> int:
    with psycopg.connect(ts.conninfo(name)) as conn:
        row = conn.execute("SELECT count(*) FROM aggregate_refresh_outbox").fetchone()
    return int(row[0]) if row else 0


def test_a_catch_up_during_the_import_waits_and_the_overlap_keeps_the_archived_hour(
    f34_source, f34_target, arango_pair, tmp_path, monkeypatch
) -> None:
    """#3243 S2 — the import writes its raw rows page by page; the garden's first raw hour (day -40, 10:00: rows at
    10:00 and 10:30) lies in the overlap, before the raw cut-off, where the import writes the archived hourly bucket
    directly (``NOT EXISTS``) and never refreshes. A catch-up that ran between the page with 10:00 and the page with
    10:30 built that hour from one raw row, the archived bucket was then skipped, and nothing rebuilt it (measured).
    The import's readings phase now holds a lock the catch-up only tries: the catch-up is deferred and runs after the
    import — delete, import, catch-up — and rebuilds the hour from both rows, the archive's own value."""
    from app.domain.services import tenant_export_service

    archive, _src = f34_source
    repo, name, _state = f34_target
    first_hour = _day(-40) + timedelta(hours=10)
    archived = [
        row
        for row in _archive_rows(archive)
        if row["series"] == "hourly" and row["sensor_key"] == f"{F34_GARDEN}-s1" and _when(row) == first_hour
    ]
    assert len(archived) == 1 and _bucket_values(archived[0])[3] == 2, "the fixture's first raw hour has two rows"
    # A delete of another tenant over these days, its refresh still pending.
    _pending_refresh_over(name, _day(-41), _day(-38))
    monkeypatch.setattr(tenant_export_service, "READINGS_PAGE_SIZE", 1)  # one raw row per page: the hour is split
    runs: list[tuple[int, int, bool]] = []
    real_insert = repo.insert_batch

    def insert_then_catch_up(rows):
        written = real_insert(rows)
        if any(row.time == first_hour for row in rows):
            result = repo.process_pending_refreshes(limit=10)
            runs.append((result.refreshed, result.failed, result.deferred))
        return written

    monkeypatch.setattr(repo, "insert_batch", insert_then_catch_up)

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    assert runs == [(0, 0, True)]  # the catch-up found the import writing and left its row
    assert _pending_rows(name) == 1
    tenant = finished.target_tenant_key or ""
    sensors = _sensor_map(arango_pair[1])
    hourly = _imported(name, tenant, "hourly", sensors)
    assert _close(hourly[(f"{F34_GARDEN}-s1", first_hour)], _bucket_values(archived[0]))
    before = _all_tables(name, only={tenant})

    caught_up = repo.process_pending_refreshes(limit=10)

    # After the import the late refresh rebuilds the same values (delete -> import -> catch-up).
    assert (caught_up.refreshed, caught_up.failed, caught_up.deferred) == (1, 0, False)
    assert _pending_rows(name) == 0
    _close_tables(_all_tables(name, only={tenant}), before)


def _run_daily_policy_job(name: str) -> None:
    """TimescaleDB's own daily refresh policy job, as its scheduler would run it."""
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        row = conn.execute(
            "SELECT job_id FROM timescaledb_information.jobs "
            "WHERE proc_name = 'policy_refresh_continuous_aggregate' AND hypertable_name = 'sensor_daily'"
        ).fetchone()
        assert row is not None
        conn.execute("CALL run_job(%s)", (row[0],))


@pytest.mark.parametrize(("f34_source", "f34_target"), [("two_days", "aged")], indirect=True)
def test_a_policy_job_between_two_pages_does_not_leave_a_partial_day(
    f34_source, f34_target, arango_pair, tmp_path, monkeypatch
) -> None:
    """#3243 re-review S2 — the daily policy job takes no lock. Run between the pages of the two archived hours of
    the day before yesterday, it builds that day from one hour; the import then skips the archived day (``NOT
    EXISTS``), and the policy's next run may come after the day has left its window. The import rebuilds its data
    inside the policy windows at its end: the day equals the archive's."""
    from app.domain.services import tenant_export_service

    archive, _src = f34_source
    repo, name, _state = f34_target
    day = _day(-2)
    archived_day = [
        row
        for row in _archive_rows(archive)
        if row["series"] == "daily" and row["sensor_key"] == f"{F34_GARDEN}-s1" and _when(row) == day
    ]
    assert len(archived_day) == 1 and _bucket_values(archived_day[0])[3] == 4
    monkeypatch.setattr(tenant_export_service, "READINGS_PAGE_SIZE", 1)
    real = repo.insert_archived_buckets
    ran: list[datetime] = []

    def write_then_policy(series, batch):
        written = real(series, batch)
        if series == "hourly" and any(bucket.bucket == day + timedelta(hours=10) for bucket in batch):
            _run_daily_policy_job(name)
            ran.append(day)
        return written

    monkeypatch.setattr(repo, "insert_archived_buckets", write_then_policy)

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
    assert ran == [day]
    tenant = finished.target_tenant_key or ""
    daily = _imported(name, tenant, "daily", _sensor_map(arango_pair[1]))
    assert _close(daily[(f"{F34_GARDEN}-s1", day)], _bucket_values(archived_day[0]))


def test_a_lost_readings_write_lock_fails_the_import_and_leaves_no_reading(
    f34_source, f34_target, arango_pair, tmp_path, monkeypatch
) -> None:
    """#3243 re-review S4 — the lock's connection dies mid-import (an idle timeout, a pooler): the import notices it
    at its next page and fails; the rollback removes what it wrote."""
    from app.domain.services import tenant_export_service

    archive, _src = f34_source
    repo, name, _state = f34_target
    monkeypatch.setattr(tenant_export_service, "READINGS_PAGE_SIZE", 50)
    real = repo.insert_batch
    killed: list[int] = []

    def write_then_lose_the_lock(rows):
        written = real(rows)
        if not killed:
            with psycopg.connect(ts.conninfo(name), autocommit=True) as admin:
                pids = [
                    row[0]
                    for row in admin.execute(
                        "SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted"
                    ).fetchall()
                ]
                for pid in pids:
                    admin.execute("SELECT pg_terminate_backend(%s)", (pid,))
                killed.extend(pids)
        return written

    monkeypatch.setattr(repo, "insert_batch", write_then_lose_the_lock)
    before = _tenants_with_readings(name)

    finished = _f34_import(arango_pair, tmp_path, repo, archive)

    assert killed, "no backend held the write lock"
    assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
    assert _tenants_with_readings(name) == before


def _tenants_with_readings(name: str) -> set[str]:
    with psycopg.connect(ts.conninfo(name)) as conn:
        return {
            row[0]
            for table in ("sensor_readings", "sensor_hourly", "sensor_daily")
            for row in conn.execute(f"SELECT DISTINCT tenant_key FROM {table}").fetchall()  # noqa: S608 - fixed names
        }
