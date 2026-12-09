"""#3243 — the refresh a delete of readings owes is stored with the delete and caught up by the beat.

Since F-16 a delete refreshed ``sensor_hourly`` and ``sensor_daily`` over its period right after its commit; a
failed refresh lost the period (a retry deletes nothing and derives none). Now the delete writes the windows into
``aggregate_refresh_outbox`` (migration 004) in its own transaction, and ``process_pending_refreshes`` (the beat
``catch_up_aggregate_refreshes``) runs them: oldest first, hourly before daily, clamped to the retention in force
when it runs, the row removed only after both succeeded.

Every expected window here is computed from the fixture's own rows with calendar arithmetic (whole UTC hours and
days, ``now - 90 days`` rounded up, the policies' end offsets of 1 hour / 1 day), never from the production helpers.
Only a real TimescaleDB holds the marks; locally::

    docker compose --profile timescaledb up -d timescaledb
    pytest tests/integration/test_timescale_delete_refresh_outbox.py -v
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from app.common.datetimes import now_utc
from app.data_access.timescale.observation_repository import TimescaleObservationRepository
from app.data_access.timescale.schema import ensure_timescale_schema
from tests.support import timescale_integration as ts

pytestmark = pytest.mark.usefixtures("timescale_server")

GONE, KEPT = "ten-out", "ten-stay"
GONE_A, GONE_B, KEPT_SENSOR = "out-a", "out-b", "stay-s"
_SERIES = ((GONE, GONE_A), (GONE, GONE_B), (KEPT, KEPT_SENSOR))

_HOUR, _DAY = timedelta(hours=1), timedelta(days=1)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _day(offset: int) -> datetime:
    today = now_utc().replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=offset)


def _floor(value: datetime, width: timedelta) -> datetime:
    return value - ((value - _EPOCH) % width)


def _ceil(value: datetime, width: timedelta) -> datetime:
    floor = _floor(value, width)
    return floor if floor == value else floor + width


@pytest.fixture
def installation():
    """Two tenants in the same hours, each with history older than the raw retention (the F-16 course R1–R2)."""
    name = ts.provision_database("f3243outbox")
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


@pytest.fixture
def failing_refresh(monkeypatch):
    """Every application refresh fails while the returned switch is on (the database goes away mid-refresh)."""
    from app.data_access.timescale import observation_repository

    real = observation_repository.refresh_aggregate_bounded
    switch = {"on": True}

    def refresh(*args, **kwargs):
        if switch["on"]:
            raise psycopg.OperationalError("the time-series database went away")
        return real(*args, **kwargs)

    monkeypatch.setattr(observation_repository, "refresh_aggregate_bounded", refresh)
    return switch


type OutboxRow = tuple[datetime | None, datetime | None, datetime | None, datetime | None, int, str | None]


def _outbox(name: str) -> list[OutboxRow]:
    with psycopg.connect(ts.conninfo(name)) as conn:
        return [
            (row[0], row[1], row[2], row[3], int(row[4]), row[5])
            for row in conn.execute(
                "SELECT hourly_start, hourly_end, daily_start, daily_end, attempt_count, last_error "
                "FROM aggregate_refresh_outbox ORDER BY id"
            ).fetchall()
        ]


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


def _of(snapshot: dict[str, list[ts.Bucket]], tenant: str):
    return {view: [b for b in buckets if b[1] == tenant] for view, buckets in snapshot.items()}


def _tenant_windows(now: datetime) -> tuple[datetime, datetime, datetime, datetime]:
    """What deleting ``GONE`` owes, from the fixture: raw rows days -3..-1 (00:05 .. 23:35), hourly buckets back to
    day -150 — whole hours / days, the ends moved back to ``now - 1 hour`` / ``now - 1 day`` (the policies' end
    offsets), the starts inside the raw (90 days) and hourly (2 years) retentions."""
    hourly_end = min(_day(0), _floor(now - _HOUR, _HOUR))
    daily_end = min(_day(0), _floor(now - _DAY, _DAY))
    return _day(-3), hourly_end, _day(-150), daily_end


def _bracketed(stored, expected, started: datetime):
    """The windows *expected* gives for the delete's clock: read at *started* or now, whichever the row matches.

    The delete reads ``now`` between the two; an hour or a day turning in between changes the windows (review N1).
    """
    candidates = [expected(started), expected(now_utc())]
    assert tuple(stored) in candidates, (stored, candidates)
    return tuple(stored)


# ── (a) the refresh fails after the committed delete: the windows stay until the catch-up closes them ──


def test_a_failed_refresh_keeps_the_windows_and_the_catch_up_closes_the_period_later(
    installation, failing_refresh
) -> None:
    repo, name = installation
    before = ts.aggregate_snapshot(name)
    marks = ts.open_marks(name)
    started = now_utc()

    assert repo.delete_by_tenant(GONE, abandoned_import=False) == 2 * 3 * 24 * 2

    # The delete committed with its windows, and did not wait for a refresh.
    assert _rows(name, GONE) == {"sensor_readings": 0, "sensor_hourly": 0, "sensor_daily": 0}
    [stored] = _outbox(name)
    # The delete read its clock between *started* and now: an hour or a day may have turned in between.
    hourly_start, hourly_end, daily_start, daily_end = _bracketed(stored[:4], _tenant_windows, started)
    assert stored == (hourly_start, hourly_end, daily_start, daily_end, 0, None)
    assert ts.new_marks(marks, ts.open_marks(name)) != []  # the period is still marked

    # The tenant erasure's retry: nothing left to delete, nothing new owed — the first delete's row still stands.
    assert repo.delete_by_tenant(GONE, abandoned_import=False) == 0
    assert len(_outbox(name)) == 1

    failed = repo.process_pending_refreshes(limit=10)

    assert (failed.refreshed, failed.failed) == (0, 1)
    [(h_start, h_end, d_start, d_end, attempts, error)] = _outbox(name)
    assert (h_start, h_end, d_start, d_end, attempts) == (hourly_start, hourly_end, daily_start, daily_end, 1)
    assert error is not None and "went away" in error
    assert ts.new_marks(marks, ts.open_marks(name)) != []

    failing_refresh["on"] = False
    caught_up = repo.process_pending_refreshes(limit=10)

    assert (caught_up.refreshed, caught_up.failed) == (1, 0)
    assert _outbox(name) == []
    assert ts.new_marks(marks, ts.open_marks(name)) == []
    after = ts.aggregate_snapshot(name)
    assert _of(after, KEPT) == _of(before, KEPT)  # the older history too
    ts.refresh_within_retention(name)
    assert ts.aggregate_snapshot(name) == after


def test_an_abandoned_import_whose_drain_fails_leaves_its_bounded_windows_to_the_catch_up(
    installation, failing_refresh
) -> None:
    """The half tenant of a failed import: the drain before the call returns fails, the row keeps the windows behind
    the import's cut-offs — the catch-up runs them later, not a window re-derived from rows that are gone."""
    repo, name = installation
    started = now_utc()

    repo.delete_by_tenant(GONE, abandoned_import=True)

    def windows(now: datetime) -> tuple[datetime, datetime, datetime, datetime]:
        # Raw cut-off: min(max(first day at or after now - 89 days, the day after the first raw row = day -2), today).
        raw_cutoff = min(max(_ceil(now - timedelta(days=89), _DAY), _day(-2)), _day(0))
        # Daily built-from day: max(first day at or after now - 729 days, min(the day after the first hourly bucket
        # = day -149, the raw cut-off)).
        daily_from = max(_ceil(now - timedelta(days=729), _DAY), min(_day(-149), raw_cutoff))
        _start, hourly_end, _daily_start, daily_end = _tenant_windows(now)
        return raw_cutoff, hourly_end, daily_from, daily_end

    [row] = _outbox(name)
    assert row[:5] == (*_bracketed(row[:4], windows, started), 1)

    failing_refresh["on"] = False
    assert repo.process_pending_refreshes(limit=10).refreshed == 1
    assert _outbox(name) == []


def test_an_abandoned_import_is_drained_before_the_call_returns(installation, recorded_refreshes) -> None:
    repo, name = installation

    repo.delete_by_tenant(GONE, abandoned_import=True)

    assert _outbox(name) == []
    assert [view for view, _start, _end in recorded_refreshes] == ["sensor_hourly", "sensor_daily"]


# ── (b) a delete that rolls back owes nothing ──


def test_a_delete_that_rolls_back_after_writing_its_row_leaves_neither_rows_deleted_nor_a_row(
    installation, monkeypatch
) -> None:
    from app.data_access.timescale import observation_repository

    repo, name = installation
    before = _rows(name, GONE)
    real = observation_repository._record_pending

    def written_then_failed(cur, windows):
        outbox_id = real(cur, windows)
        assert outbox_id is not None
        raise psycopg.OperationalError("the connection broke before the commit")

    monkeypatch.setattr(observation_repository, "_record_pending", written_then_failed)

    with pytest.raises(psycopg.OperationalError):
        repo.delete_by_tenant(GONE, abandoned_import=False)

    assert _outbox(name) == []
    assert _rows(name, GONE) == before


def test_a_delete_whose_row_cannot_be_written_deletes_nothing(installation) -> None:
    repo, name = installation
    before = _rows(name, GONE, GONE_A)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute("ALTER TABLE aggregate_refresh_outbox RENAME TO aggregate_refresh_outbox_away")

    with pytest.raises(psycopg.errors.UndefinedTable):
        repo.delete_by_sensor(GONE_A, GONE)

    assert _rows(name, GONE, GONE_A) == before


# ── (c) several rows, a second run, a second worker ──


def test_two_rows_are_caught_up_once_and_a_second_run_changes_nothing(installation, recorded_refreshes) -> None:
    repo, name = installation
    before = ts.aggregate_snapshot(name)
    marks = ts.open_marks(name)

    assert repo.delete_by_sensor(GONE_A, GONE) == 3 * 24 * 2
    assert repo.delete_by_sensor(GONE_B, GONE) == 3 * 24 * 2
    assert len(_outbox(name)) == 2
    assert recorded_refreshes == []  # a sensor delete does not wait for its refresh

    first = repo.process_pending_refreshes(limit=10)

    assert (first.refreshed, first.failed) == (2, 0)
    assert _outbox(name) == []
    # Oldest row first, each hourly before daily.
    assert [view for view, _s, _e in recorded_refreshes] == ["sensor_hourly", "sensor_daily"] * 2
    assert ts.new_marks(marks, ts.open_marks(name)) == []
    after = ts.aggregate_snapshot(name)
    assert _of(after, KEPT) == _of(before, KEPT)

    second = repo.process_pending_refreshes(limit=10)

    assert (second.refreshed, second.failed) == (0, 0)
    assert ts.aggregate_snapshot(name) == after


def test_a_row_another_worker_holds_is_skipped_and_taken_once_it_is_free(installation) -> None:
    repo, name = installation
    repo.delete_by_sensor(GONE_A, GONE)
    repo.delete_by_sensor(GONE_B, GONE)
    with psycopg.connect(ts.conninfo(name)) as conn:
        ids = [row[0] for row in conn.execute("SELECT id FROM aggregate_refresh_outbox ORDER BY id").fetchall()]

    with psycopg.connect(ts.conninfo(name)) as worker:
        # The other worker's claim: the first row, locked in its open transaction.
        worker.execute("SELECT id FROM aggregate_refresh_outbox WHERE id = %s FOR UPDATE", (ids[0],))

        busy = repo.process_pending_refreshes(limit=10)

        assert (busy.refreshed, busy.failed) == (1, 0)
        with psycopg.connect(ts.conninfo(name)) as probe:
            left = [row[0] for row in probe.execute("SELECT id FROM aggregate_refresh_outbox").fetchall()]
        assert left == [ids[0]]
        worker.rollback()

    free = repo.process_pending_refreshes(limit=10)

    assert (free.refreshed, free.failed) == (1, 0)
    assert _outbox(name) == []


# ── the windows are clamped again when they run ──


def test_a_row_older_than_the_retention_is_clamped_to_the_retention_in_force_when_it_runs(
    installation, recorded_refreshes
) -> None:
    """A row recorded long ago (here written directly, as a delete 100 days back would have) reaches before today's
    raw retention; refreshed as stored, it would rebuild the tenants' hours of day -150 from no raw rows and delete
    them (#3172). The catch-up clamps it to ``now - 90 days`` rounded up to the hour, and they stay."""
    repo, name = installation
    before = ts.aggregate_snapshot(name)
    old_hours = [b for b in before["sensor_hourly"] if b[0] < _day(-100)]  # type: ignore[operator]
    assert old_hours, "the fixture has no hour older than the raw retention"
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute(
            "INSERT INTO aggregate_refresh_outbox (hourly_start, hourly_end, daily_start, daily_end) "
            "VALUES (%s, %s, %s, %s)",
            (_day(-151), _day(-2), _day(-151), _day(-2)),
        )
    now = now_utc()

    assert repo.process_pending_refreshes(limit=10).refreshed == 1

    hourly = [start for view, start, _end in recorded_refreshes if view == "sensor_hourly"]
    assert hourly and min(hourly) >= _ceil(now - timedelta(days=90), _HOUR)
    after = ts.aggregate_snapshot(name)
    assert [b for b in after["sensor_hourly"] if b[0] < _day(-100)] == old_hours  # type: ignore[operator]
    assert after == before


def test_a_row_entirely_past_the_retentions_goes_without_any_refresh(installation, recorded_refreshes) -> None:
    """#3243 review S4 — both windows lie before the retention in force when the row runs (a delete long ago): the
    clamp leaves nothing to refresh, the row counts as done and goes, and no tenant's bucket changes."""
    repo, name = installation
    before = ts.aggregate_snapshot(name)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        conn.execute(
            "INSERT INTO aggregate_refresh_outbox (hourly_start, hourly_end, daily_start, daily_end) "
            "VALUES (%s, %s, %s, %s)",
            (_day(-150), _day(-140), _day(-1000), _day(-900)),
        )

    result = repo.process_pending_refreshes(limit=10)

    assert (result.refreshed, result.failed, result.deferred) == (1, 0, False)
    assert _outbox(name) == []
    assert recorded_refreshes == []
    assert ts.aggregate_snapshot(name) == before


# ── #3243 review S1: rows that keep failing do not starve newer ones ──

_BROKEN_DAY = -60  # a window inside the raw retention that the patched refresh refuses for ever


@pytest.fixture
def broken_windows(monkeypatch):
    """The application refresh fails for every window that starts on day -60, and works for all others."""
    from app.data_access.timescale import observation_repository

    real = observation_repository.refresh_aggregate_bounded

    def refresh(conn, view, start, end, **kwargs):
        if start == _day(_BROKEN_DAY):
            raise psycopg.OperationalError("this window keeps failing")
        return real(conn, view, start, end, **kwargs)

    monkeypatch.setattr(observation_repository, "refresh_aggregate_bounded", refresh)


def test_fifty_rows_that_keep_failing_do_not_keep_a_newer_row_from_its_refresh(installation, broken_windows) -> None:
    """55 rows ahead that fail on every attempt, then a sensor delete's row: a run takes at most 50 rows, each once.
    The fresh row is refreshed at the latest in the second run — before the fix every run began at the lowest id
    again and never reached it."""
    repo, name = installation
    broken = (_day(_BROKEN_DAY), _day(_BROKEN_DAY + 1), None, None)
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn, conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO aggregate_refresh_outbox (hourly_start, hourly_end, daily_start, daily_end) "
            "VALUES (%s, %s, %s, %s)",
            [broken] * 55,
        )
    repo.delete_by_sensor(GONE_A, GONE)
    with psycopg.connect(ts.conninfo(name)) as conn:
        row = conn.execute("SELECT max(id) FROM aggregate_refresh_outbox").fetchone()
    fresh = int(row[0]) if row else 0

    runs = [repo.process_pending_refreshes(limit=50) for _ in range(2)]

    assert sum(run.refreshed for run in runs) == 1
    with psycopg.connect(ts.conninfo(name)) as conn:
        left = conn.execute("SELECT id, attempt_count FROM aggregate_refresh_outbox ORDER BY id").fetchall()
    assert fresh not in [row_id for row_id, _attempts in left]
    assert len(left) == 55  # kept for ever, with their attempts — no dead-letter
    assert all(attempts >= 1 for _row_id, attempts in left)


# ── #3243 review S2: the readings write lock between a tenant import and the pending refreshes ──


def _no_beat() -> None:
    return None


def test_a_catch_up_and_a_drain_during_an_import_are_deferred(installation) -> None:
    repo, name = installation
    repo.delete_by_sensor(GONE_A, GONE)

    with repo.writing_readings(beat=_no_beat):
        assert repo.process_pending_refreshes(limit=10).deferred is True
        with psycopg.connect(ts.conninfo(name)) as conn:
            row = conn.execute("SELECT id FROM aggregate_refresh_outbox").fetchone()
        assert row is not None and repo._drain_pending_refresh(int(row[0])) == "deferred"
        assert len(_outbox(name)) == 1

    after = repo.process_pending_refreshes(limit=10)

    assert (after.refreshed, after.deferred) == (1, False)
    assert _outbox(name) == []


def test_two_imports_write_their_readings_one_after_the_other(installation, monkeypatch) -> None:
    """#3243 re-review S1 — import A's own refresh between two pages of import B left a partial hour (measured), so
    the readings phases exclude each other; the waiting import keeps its heartbeat going."""
    import threading

    from app.data_access.timescale import observation_repository

    monkeypatch.setattr(observation_repository, "READINGS_LOCK_BEAT_SECONDS", 0.2)
    monkeypatch.setattr(observation_repository, "READINGS_LOCK_POLL_SECONDS", 0.05)
    repo, _name = installation
    events: list[str] = []
    b_inside, release_b = threading.Event(), threading.Event()

    def import_b() -> None:
        with repo.writing_readings(beat=_no_beat):
            events.append("B writes")
            b_inside.set()
            release_b.wait(timeout=10)
            events.append("B done")

    worker = threading.Thread(target=import_b)
    worker.start()
    assert b_inside.wait(timeout=10)
    beats: list[str] = []
    threading.Timer(2.0, release_b.set).start()

    with repo.writing_readings(beat=lambda: beats.append("beat")):
        events.append("A writes")
    worker.join(timeout=10)

    assert events == ["B writes", "B done", "A writes"]
    assert len(beats) >= 3  # the stale sweep sees a living run while it waits


def test_an_import_that_waits_too_long_for_the_lock_fails(installation, monkeypatch) -> None:
    from app.data_access.timescale import observation_repository
    from app.domain.interfaces.observation_repository import ReadingsWriteLockError

    monkeypatch.setattr(observation_repository, "READINGS_LOCK_WAIT", timedelta(seconds=1))
    repo, _name = installation

    with (
        repo.writing_readings(beat=_no_beat),
        pytest.raises(ReadingsWriteLockError),
        repo.writing_readings(beat=_no_beat),
    ):
        pass


def _kill_the_write_lock(name: str) -> None:
    with psycopg.connect(ts.conninfo(name), autocommit=True) as admin:
        killed = admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_locks WHERE locktype = 'advisory' AND granted"
        ).fetchall()
    assert killed, "no backend held the write lock"


def test_an_import_whose_connection_dies_releases_the_write_lock(installation) -> None:
    """A worker killed mid-import: the server ends its session and with it the lock — nothing to clean up (and the
    phase, if it were still running, fails on leaving)."""
    from app.domain.interfaces.observation_repository import ReadingsWriteLockError

    repo, name = installation
    repo.delete_by_sensor(GONE_A, GONE)

    with pytest.raises(ReadingsWriteLockError), repo.writing_readings(beat=_no_beat):
        assert repo.process_pending_refreshes(limit=10).deferred is True  # the lock is really held
        _kill_the_write_lock(name)
        assert repo.process_pending_refreshes(limit=10).refreshed == 1


def test_a_lost_lock_connection_is_noticed_by_the_import(installation) -> None:
    """#3243 re-review S4 — the lock connection idles for the whole phase and can die unnoticed (an idle timeout, a
    pooler, a firewall): the import checks it, and a lost lock fails the import."""
    from app.domain.interfaces.observation_repository import ReadingsWriteLockError

    repo, name = installation

    with pytest.raises(ReadingsWriteLockError), repo.writing_readings(beat=_no_beat) as lock:
        lock.verify()
        _kill_the_write_lock(name)
        lock.verify()


def test_a_lock_lost_after_the_last_check_fails_the_phase_on_leaving(installation) -> None:
    from app.domain.interfaces.observation_repository import ReadingsWriteLockError

    repo, name = installation

    with pytest.raises(ReadingsWriteLockError), repo.writing_readings(beat=_no_beat):
        _kill_the_write_lock(name)


def test_an_import_starting_during_a_refresh_waits_for_it_and_a_refresh_never_waits_for_an_import(
    installation, monkeypatch
) -> None:
    """No deadlock: the catch-up only *tries* the lock (a busy lock defers it at once); an import waits at most for
    the one row being refreshed, and its own refresh takes no lock."""
    import threading

    from app.data_access.timescale import observation_repository

    repo, name = installation
    repo.delete_by_sensor(GONE_A, GONE)
    real = observation_repository.refresh_aggregate_bounded
    acquired = threading.Event()
    states: list[bool] = []

    def import_starts():
        with repo.writing_readings(beat=_no_beat):
            acquired.set()

    importer = threading.Thread(target=import_starts)

    def refresh(*args, **kwargs):
        if not importer.is_alive() and not acquired.is_set():
            importer.start()
        states.append(acquired.wait(timeout=1.0))  # the import must not get in while the refresh runs
        return real(*args, **kwargs)

    monkeypatch.setattr(observation_repository, "refresh_aggregate_bounded", refresh)

    assert repo.process_pending_refreshes(limit=10).refreshed == 1
    importer.join(timeout=10)

    assert states and not any(states)
    assert acquired.is_set()


# ── #3243 re-review B1: the soft time limit, raised by a signal inside the running refresh statement ──


class _SoftTimeLimit(Exception):  # noqa: N818 - stands for celery's SoftTimeLimitExceeded
    pass


def test_the_soft_time_limit_cancels_the_running_refresh_and_counts_no_failed_attempt(
    installation, monkeypatch
) -> None:
    """The limit arrives as a signal while the refresh statement runs (as Celery's prefork pool delivers it). The run
    ends with that exception, the statement is cancelled on the server before the locks go, the row counts an
    interruption — not a failed attempt — and its time moves it behind rows not tried since."""
    import signal
    import time

    from structlog.testing import capture_logs

    from app.data_access.timescale import observation_repository

    repo, name = installation
    repo.delete_by_sensor(GONE_A, GONE)
    real = observation_repository.refresh_aggregate_bounded

    def long_refresh(conn, *args, **kwargs):
        conn.execute("SELECT pg_sleep(20) /* a long refresh_continuous_aggregate */")
        return real(conn, *args, **kwargs)

    def soft_limit(_signum, _frame):
        raise _SoftTimeLimit

    monkeypatch.setattr(observation_repository, "refresh_aggregate_bounded", long_refresh)
    previous = signal.signal(signal.SIGALRM, soft_limit)
    started = time.monotonic()
    signal.setitimer(signal.ITIMER_REAL, 1.0)
    try:
        with capture_logs() as logs, pytest.raises(_SoftTimeLimit):
            repo.process_pending_refreshes(limit=10, stop_on=(_SoftTimeLimit,))
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)

    assert time.monotonic() - started < 10
    with psycopg.connect(ts.conninfo(name), autocommit=True) as conn:
        running = conn.execute(
            "SELECT state FROM pg_stat_activity WHERE query LIKE 'SELECT pg_sleep(20)%%' AND state = 'active'"
        ).fetchall()
        row = conn.execute(
            "SELECT attempt_count, interrupted_count, last_attempt_at IS NOT NULL, last_error "
            "FROM aggregate_refresh_outbox"
        ).fetchone()
    assert running == []
    assert row == (0, 1, True, None)
    events = [entry["event"] for entry in logs]
    assert "aggregate_refresh_after_change_failed" not in events
    assert "aggregate_refresh_pending_failed" not in events
    assert "aggregate_refresh_pending_interrupted" in events
