from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from app.data_access.timescale.observation_repository import TimescaleObservationRepository
from app.domain.models.observation import SensorReading


@pytest.fixture
def mock_pool():
    return MagicMock()


@pytest.fixture
def repo(mock_pool):
    return TimescaleObservationRepository(mock_pool)


def _make_reading(**kwargs) -> SensorReading:
    defaults = {
        "time": datetime(2026, 3, 28, 12, 0, 0, tzinfo=UTC),
        "tenant_key": "t1",
        "sensor_key": "s1",
        "sensor_type": "temperature",
        "value": 22.5,
        "unit": "°C",
        "source": "ha_auto",
    }
    defaults.update(kwargs)
    return SensorReading(**defaults)


class TestTimescaleInsert:
    def test_insert_executes_sql(self, repo, mock_pool):
        reading = _make_reading()
        mock_conn = MagicMock()
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)

        repo.insert(reading)

        mock_conn.execute.assert_called_once()
        mock_conn.commit.assert_called_once()

    def test_insert_batch_empty(self, repo):
        assert repo.insert_batch([]) == 0


class TestTimescaleQuery:
    def test_query_raw_returns_readings(self, repo, mock_pool):
        now = datetime.now(tz=UTC)
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.execute.return_value = mock_cursor
        mock_cursor.fetchall.return_value = [
            {
                "time": now,
                "tenant_key": "t1",
                "sensor_key": "s1",
                "sensor_type": "temperature",
                "value": 22.5,
                "unit": "°C",
                "source": "ha_auto",
                "quality_score": 1.0,
                "raw_value": None,
                "metadata": None,
            }
        ]
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)

        result = repo.query_raw("s1", now, now, "t1")
        assert len(result) == 1
        assert result[0].value == 22.5

    def test_get_latest_returns_none_when_empty(self, repo, mock_pool):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.execute.return_value = mock_cursor
        mock_cursor.fetchone.return_value = None
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)

        result = repo.get_latest("s1", "t1")
        assert result is None


class TestTimescaleAvailability:
    def test_is_available_true(self, repo, mock_pool):
        mock_conn = MagicMock()
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)

        assert repo.is_available() is True

    def test_is_available_false_on_error(self, repo, mock_pool):
        mock_pool.connection.return_value.__enter__ = MagicMock(side_effect=Exception("connection refused"))

        assert repo.is_available() is False


#: The instant every delete test runs at, and the policies it reads (migration 002/003 values, literal).
_NOW = datetime(2026, 11, 10, 12, 30, tzinfo=UTC)
_RETENTIONS = {"sensor_readings": timedelta(days=90), "sensor_hourly": timedelta(days=730)}
_END_OFFSETS = {"sensor_hourly": timedelta(hours=1), "sensor_daily": timedelta(days=1)}
_MATERIALIZATION = [
    ("sensor_hourly", "_timescaledb_internal", "_materialized_hypertable_2"),
    ("sensor_daily", "_timescaledb_internal", "_materialized_hypertable_3"),
]


@pytest.fixture
def delete_on(mock_pool, monkeypatch):
    """A delete's connection whose cursor answers *results* in order; the policies and now are fixed above.

    Returns ``(conn, cursor, statements)`` — *statements* lists each executed SQL text, and ``"COMMIT"`` where the
    connection committed, so a test reads the order.
    """
    from app.data_access.timescale import observation_repository

    monkeypatch.setattr(observation_repository, "now_utc", lambda: _NOW)
    monkeypatch.setattr(
        observation_repository,
        "effective_retentions",
        lambda conn, now, relations: {r: _RETENTIONS[r] for r in relations},
    )
    monkeypatch.setattr(observation_repository, "effective_end_offsets", lambda conn, now: dict(_END_OFFSETS))

    def make(results: list[tuple[object, ...]]) -> tuple[MagicMock, MagicMock, list[str]]:
        statements: list[str] = []
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        answers = iter(results)

        def execute(query, params=None):
            text = query.as_string(None) if hasattr(query, "as_string") else str(query)
            statements.append(text)
            mock_cursor.fetchone.return_value = next(answers) if "RETURNING" in text else None
            return mock_cursor

        mock_cursor.execute.side_effect = execute
        mock_cursor.fetchall.return_value = _MATERIALIZATION
        mock_conn.commit.side_effect = lambda: statements.append("COMMIT")
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)
        return mock_conn, mock_cursor, statements

    return make


def _outbox_rows(cursor: MagicMock) -> list[dict[str, object]]:
    return [call.args[1] for call in cursor.execute.call_args_list if "aggregate_refresh_outbox" in str(call.args[0])]


class TestTimescaleDeleteByTenant:
    """#1769 review GDPR-001 — tenant deletion removes the tenant's raw readings; #3243 — and records its refresh."""

    def test_deletes_by_tenant_key_only_and_records_the_refresh_before_the_commit(self, repo, delete_on, monkeypatch):
        first, last = datetime(2026, 11, 1, 10, 5, tzinfo=UTC), datetime(2026, 11, 3, 8, 0, tzinfo=UTC)
        hour = datetime(2026, 10, 30, 7, 0, tzinfo=UTC)
        # Raw delete, then the hourly and the daily bucket deletes (each ``count, min, max``), then the outbox id.
        _conn, cursor, statements = delete_on([(7, first, last), (3, hour, last), (1, hour, hour), (41,)])
        monkeypatch.setattr(repo, "_run_refreshes", MagicMock(side_effect=AssertionError("a deletion does not wait")))

        assert repo.delete_by_tenant("t-1", abandoned_import=False) == 7

        sql, params = cursor.execute.call_args_list[0].args
        assert "DELETE FROM sensor_readings" in sql
        assert "tenant_key = %(tenant_key)s" in sql
        assert "sensor_key" not in sql
        assert params == {"tenant_key": "t-1"}
        # F-16 acceptance-9 as stored windows: the raw period's whole hours for the hourly level, the whole days of
        # raw rows plus deleted hourly buckets for the daily one — inside both retentions and the end offsets.
        assert _outbox_rows(cursor) == [
            {
                "hourly_start": datetime(2026, 11, 1, 10, tzinfo=UTC),
                "hourly_end": datetime(2026, 11, 3, 9, tzinfo=UTC),
                "daily_start": datetime(2026, 10, 30, tzinfo=UTC),
                "daily_end": datetime(2026, 11, 4, tzinfo=UTC),
            }
        ]
        # The outbox row is written in the delete's transaction: before its one commit.
        assert [s for s in statements if "aggregate_refresh_outbox" in s or s == "COMMIT"][-1] == "COMMIT"
        assert statements.count("COMMIT") == 1
        assert "INSERT INTO aggregate_refresh_outbox" in statements[-2]

    def test_the_windows_are_clipped_to_the_retentions_and_end_offsets_at_the_delete(
        self, repo, delete_on, monkeypatch
    ):
        # Raw rows from 120 days back up to a minute ago; hourly buckets from 800 days back.
        first, last = _NOW - timedelta(days=120), _NOW - timedelta(minutes=1)
        hour = _NOW - timedelta(days=800)
        _conn, cursor, _statements = delete_on([(9, first, last), (5, hour, last), (2, hour, hour), (42,)])
        monkeypatch.setattr(repo, "_run_refreshes", MagicMock(side_effect=AssertionError("a deletion does not wait")))

        repo.delete_by_tenant("t-1", abandoned_import=False)

        # 2026-11-10 12:30 - 90 days = 2026-08-12 12:30, the next whole hour 13:00; now - 1 hour, floored: 11:00.
        # 2026-11-10 12:30 - 730 days = 2024-11-10 12:30, the next whole day 2024-11-11; now - 1 day, floored: 11-09.
        assert _outbox_rows(cursor) == [
            {
                "hourly_start": datetime(2026, 8, 12, 13, tzinfo=UTC),
                "hourly_end": datetime(2026, 11, 10, 11, tzinfo=UTC),
                "daily_start": datetime(2024, 11, 11, tzinfo=UTC),
                "daily_end": datetime(2026, 11, 9, tzinfo=UTC),
            }
        ]

    def test_a_delete_that_removed_nothing_records_nothing(self, repo, delete_on, monkeypatch):
        _conn, cursor, statements = delete_on([(0, None, None), (0, None, None), (0, None, None)])
        monkeypatch.setattr(repo, "_run_refreshes", MagicMock(side_effect=AssertionError("nothing to refresh")))

        assert repo.delete_by_tenant("t-1", abandoned_import=False) == 0

        assert _outbox_rows(cursor) == []
        assert statements.count("COMMIT") == 1

    def test_an_unreadable_source_retention_stores_the_whole_buckets_for_the_catch_up_to_clip(
        self, repo, delete_on, monkeypatch
    ):
        from app.data_access.timescale import observation_repository

        first, last = _NOW - timedelta(days=120), datetime(2026, 11, 3, 8, 0, tzinfo=UTC)
        _conn, cursor, _statements = delete_on([(9, first, last), (0, None, None), (0, None, None), (43,)])

        def unreadable(conn, now, relations):
            raise RuntimeError("the retention policy of sensor_readings has no drop_after")

        monkeypatch.setattr(observation_repository, "effective_retentions", unreadable)

        repo.delete_by_tenant("t-1", abandoned_import=False)

        # 2026-11-10 12:30 - 120 days = 2026-07-13 12:30 -> hour 12:00, day 07-13; last 11-03 08:00 -> 09:00, 11-04.
        assert _outbox_rows(cursor) == [
            {
                "hourly_start": datetime(2026, 7, 13, 12, tzinfo=UTC),
                "hourly_end": datetime(2026, 11, 3, 9, tzinfo=UTC),
                "daily_start": datetime(2026, 7, 13, tzinfo=UTC),
                "daily_end": datetime(2026, 11, 4, tzinfo=UTC),
            }
        ]

    def test_refuses_an_empty_key(self, repo, mock_pool):
        with pytest.raises(ValueError):
            repo.delete_by_tenant("", abandoned_import=False)
        mock_pool.connection.assert_not_called()


class TestTheAbandonedImportDelete:
    """F-34 review 2 SF2 + #3243 — the half tenant of a failed import: windows behind the cut-offs, drained at once."""

    def test_the_windows_start_at_the_cut_offs_and_the_row_is_drained_before_the_call_returns(
        self, repo, delete_on, monkeypatch
    ):
        # The import's raw rows begin in the first hour inside the raw retention; its hourly buckets 300 days back.
        first, last = datetime(2026, 8, 12, 13, 10, tzinfo=UTC), datetime(2026, 11, 9, 20, 0, tzinfo=UTC)
        hour = datetime(2026, 1, 14, 5, tzinfo=UTC)
        _conn, cursor, _statements = delete_on([(9, first, last), (5, hour, last), (2, hour, hour), (44,)])
        drained: list[int] = []
        monkeypatch.setattr(repo, "_drain_pending_refresh", lambda outbox_id, *_: drained.append(outbox_id) or True)

        repo.delete_by_tenant("t-import", abandoned_import=True)

        # Raw cut-off: the first UTC day at or after now - 90 days + 1 day = 2026-08-13 12:30 -> 2026-08-14.
        # The daily built-from day: max(hourly cut-off, first complete day) = max(2024-11-12 (now - 730 days + 1 day
        # = 2024-11-11 12:30, rounded up), min(2026-01-15 (the day after the first hourly bucket), 2026-08-14))
        # = 2026-01-15. The daily end: the day after the last row (11-10), clipped to now - 1 day, floored: 11-09.
        assert _outbox_rows(cursor) == [
            {
                "hourly_start": datetime(2026, 8, 14, tzinfo=UTC),
                "hourly_end": datetime(2026, 11, 9, 21, tzinfo=UTC),
                "daily_start": datetime(2026, 1, 15, tzinfo=UTC),
                "daily_end": datetime(2026, 11, 9, tzinfo=UTC),
            }
        ]
        assert drained == [44]

    def test_an_unreadable_retention_fails_before_anything_is_deleted(self, repo, delete_on, monkeypatch):
        from app.data_access.timescale import observation_repository

        _conn, cursor, statements = delete_on([])

        def unreadable(conn, now, relations):
            raise RuntimeError("the retention policy of sensor_readings has no drop_after")

        monkeypatch.setattr(observation_repository, "effective_retentions", unreadable)

        with pytest.raises(RuntimeError, match="drop_after"):
            repo.delete_by_tenant("t-import", abandoned_import=True)

        assert statements == []
        cursor.execute.assert_not_called()

    def test_a_failed_drain_leaves_the_row_and_does_not_fail_the_delete(self, repo, delete_on, monkeypatch):
        first, last = datetime(2026, 8, 12, 13, 10, tzinfo=UTC), datetime(2026, 11, 9, 20, 0, tzinfo=UTC)
        delete_on([(9, first, last), (0, None, None), (0, None, None), (45,)])
        monkeypatch.setattr(repo, "_drain_pending_refresh", lambda outbox_id, *_: False)

        assert repo.delete_by_tenant("t-import", abandoned_import=True) == 9

    def test_the_time_limit_during_the_drain_counts_an_interruption_and_travels_on(
        self, repo, mock_pool, delete_on, monkeypatch
    ):
        """#3243 — the drain handles the task's soft time limit as the catch-up does: not a failed attempt, re-raised.

        Before, the drain claimed without *stop_on*: the time limit fell into the refresh's failure branch, counted an
        attempt on the row, and the delete returned as if the refresh had merely failed — the limit was swallowed.
        """
        from app.data_access.timescale import observation_repository

        class TimeLimitError(Exception):
            pass

        first, last = datetime(2026, 8, 12, 13, 10, tzinfo=UTC), datetime(2026, 11, 9, 20, 0, tzinfo=UTC)
        delete_conn, _cursor, statements = delete_on([(9, first, last), (0, None, None), (0, None, None), (48,)])
        outbox = _Outbox([_row(48)])
        refresh_conn = MagicMock()
        # The delete's connection, then the drain's claiming one, then the refresh's own (autocommit) one.
        mock_pool.connection.return_value.__enter__ = MagicMock(side_effect=[delete_conn, outbox, refresh_conn])
        monkeypatch.setattr(
            observation_repository,
            "effective_source_retentions",
            lambda conn, now: {"sensor_hourly": timedelta(days=90), "sensor_daily": timedelta(days=730)},
        )

        def cut_short(conn, view, start, end, **_):
            raise TimeLimitError

        monkeypatch.setattr(observation_repository, "refresh_aggregate_bounded", cut_short)

        with pytest.raises(TimeLimitError):
            repo.delete_by_tenant("t-import", abandoned_import=True, stop_on=(TimeLimitError,))

        # The delete committed with its row before the drain began; the row counts an interruption, no attempt.
        assert statements.count("COMMIT") == 1
        [row] = outbox.rows
        assert (row[0], row[5], row[6], row[8]) == (48, 0, None, 1)
        assert outbox.commits == 1

    def test_a_tenant_deletion_and_a_sensor_delete_are_not_drained(self, repo, delete_on, monkeypatch):
        first, last = datetime(2026, 11, 1, 10, 5, tzinfo=UTC), datetime(2026, 11, 3, 8, 0, tzinfo=UTC)
        monkeypatch.setattr(repo, "_drain_pending_refresh", MagicMock(side_effect=AssertionError("not drained")))
        monkeypatch.setattr(repo, "_run_refreshes", MagicMock(side_effect=AssertionError("not refreshed")))

        delete_on([(4, first, last), (0, None, None), (0, None, None), (46,)])
        assert repo.delete_by_tenant("t-1", abandoned_import=False) == 4
        _conn, cursor, _statements = delete_on([(4, first, last), (0, None, None), (0, None, None), (47,)])
        assert repo.delete_by_sensor("s-1", "t-1") == 4
        assert len(_outbox_rows(cursor)) == 1


class _Outbox:
    """A claiming connection over an in-memory outbox: answers the repository's outbox statements.

    Rows are ``[id, hourly_start, hourly_end, daily_start, daily_end, attempt_count, last_error, last_attempt_at,
    interrupted_count]``;
    *locked* ids are held by another worker (``SKIP LOCKED`` passes them by); *busy* is the readings write lock held
    by an import (``pg_try_advisory_xact_lock`` answers false).
    """

    def __init__(self, rows: list[list[object]], locked: frozenset[int] = frozenset(), *, busy: bool = False) -> None:
        self.rows = rows
        self.locked = locked
        self.busy = busy
        self.commits = 0
        self.rollbacks = 0
        self.settings: list[object] = []
        self.lock_tries = 0
        self._clock = 1000
        self._answer: tuple[object, ...] | None = None

    def execute(self, sql: str, params: dict[str, object] | tuple[object, ...]) -> _Outbox:
        if "set_config" in sql:
            self.settings.append(params)
            self._answer = None
            return self
        if "pg_try_advisory_xact_lock" in sql:
            self.lock_tries += 1
            self._answer = (not self.busy,)
            return self
        assert isinstance(params, dict)
        by_id = {row[0]: row for row in self.rows}
        if "SKIP LOCKED" in sql:
            seen = set(params["seen"])  # type: ignore[call-overload]
            free = sorted(
                (row for row in self.rows if row[0] not in seen and row[0] not in self.locked),
                key=lambda r: (r[7] is not None, r[7] or 0, r[0]),
            )
            self._answer = tuple(free[0][:6]) if free else None
        elif "FOR UPDATE" in sql:
            row = by_id.get(params["id"])
            self._answer = tuple(row[:6]) if row is not None else None
        elif sql.startswith("DELETE FROM aggregate_refresh_outbox"):
            self.rows.remove(by_id[params["id"]])
            self._answer = None
        elif "interrupted_count = interrupted_count + 1" in sql:
            row = by_id[params["id"]]
            row[8] = int(row[8]) + 1
            self._clock += 1
            row[7] = self._clock
            self._answer = (row[8],)
        elif "UPDATE aggregate_refresh_outbox" in sql:
            row = by_id[params["id"]]
            row[5] = int(row[5]) + 1
            row[6] = params["error"]
            self._clock += 1
            row[7] = self._clock
            self._answer = (row[5],)
        else:
            raise AssertionError(sql)
        return self

    def fetchone(self) -> tuple[object, ...] | None:
        return self._answer

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def _row(row_id: int, *, hourly: bool = True, daily: bool = True, tried_at: int | None = None) -> list[object]:
    day = datetime(2026, 11, 1, tzinfo=UTC)
    return [
        row_id,
        day if hourly else None,
        day + timedelta(hours=row_id) if hourly else None,
        day if daily else None,
        day + timedelta(days=row_id) if daily else None,
        0 if tried_at is None else 3,
        None,
        tried_at,
        0,
    ]


@pytest.fixture
def outbox_repo(repo, mock_pool):
    def make(outbox: _Outbox) -> list[list[tuple[str, datetime, datetime]]]:
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=outbox)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)
        runs: list[list[tuple[str, datetime, datetime]]] = []
        repo._run_refreshes = lambda windows, *_: runs.append([(w.view, w.start, w.end) for w in windows])  # type: ignore[method-assign]
        return runs

    return make


class TestTheCatchUp:
    """#3243 — the outbox rows are refreshed oldest first, hourly before daily, and removed only when done."""

    def test_each_row_is_refreshed_hourly_first_and_removed(self, repo, outbox_repo):
        outbox = _Outbox([_row(2), _row(1, daily=False), _row(3, hourly=False)])
        runs = outbox_repo(outbox)

        result = repo.process_pending_refreshes(limit=10)

        assert (result.refreshed, result.failed) == (3, 0)
        assert outbox.rows == []
        day = datetime(2026, 11, 1, tzinfo=UTC)
        assert runs == [
            [("sensor_hourly", day, day + timedelta(hours=1))],
            [("sensor_hourly", day, day + timedelta(hours=2)), ("sensor_daily", day, day + timedelta(days=2))],
            [("sensor_daily", day, day + timedelta(days=3))],
        ]
        assert outbox.commits == 3

    def test_a_failed_row_keeps_its_windows_counts_the_attempt_and_the_run_goes_on(self, repo, outbox_repo):
        outbox = _Outbox([_row(1), _row(2)])
        runs = outbox_repo(outbox)
        failing = {1}

        def refresh(windows, *_):
            runs.append([(w.view, w.start, w.end) for w in windows])
            if windows[0].end == datetime(2026, 11, 1, 1, tzinfo=UTC) and 1 in failing:
                raise RuntimeError("the time-series database went away")

        repo._run_refreshes = refresh  # type: ignore[method-assign]

        result = repo.process_pending_refreshes(limit=10)

        assert (result.refreshed, result.failed) == (1, 1)
        assert len(runs) == 2  # the failed row is not taken twice in one run
        [kept] = outbox.rows
        assert kept[:5] == _row(1)[:5]
        assert kept[5] == 1
        assert "went away" in str(kept[6])

        failing.clear()
        again = repo.process_pending_refreshes(limit=10)

        assert (again.refreshed, again.failed) == (1, 0)
        assert outbox.rows == []

    def test_a_row_another_worker_holds_is_skipped(self, repo, outbox_repo):
        outbox = _Outbox([_row(1), _row(2)], locked=frozenset({1}))
        runs = outbox_repo(outbox)

        result = repo.process_pending_refreshes(limit=10)

        assert (result.refreshed, result.failed) == (1, 0)
        assert [row[0] for row in outbox.rows] == [1]
        assert len(runs) == 1

    def test_the_limit_bounds_one_run(self, repo, outbox_repo):
        outbox = _Outbox([_row(1), _row(2), _row(3)])
        outbox_repo(outbox)

        assert repo.process_pending_refreshes(limit=2).refreshed == 2
        assert [row[0] for row in outbox.rows] == [3]

    def test_an_empty_outbox_refreshes_nothing(self, repo, outbox_repo):
        outbox = _Outbox([])
        runs = outbox_repo(outbox)

        result = repo.process_pending_refreshes(limit=5)

        assert (result.refreshed, result.failed) == (0, 0)
        assert runs == []
        assert outbox.rollbacks == 1

    def test_a_limit_below_one_is_refused(self, repo):
        with pytest.raises(ValueError):
            repo.process_pending_refreshes(limit=0)

    def test_the_drain_takes_its_own_row_by_id_and_bounds_its_wait(self, repo, outbox_repo):
        outbox = _Outbox([_row(1), _row(2)])
        runs = outbox_repo(outbox)

        assert repo._drain_pending_refresh(2) == "done"

        assert [row[0] for row in outbox.rows] == [1]
        assert len(runs) == 1
        assert outbox.settings == [("300s",)]  # a lock_timeout local to the claiming transaction

    def test_the_catch_up_does_not_wait_for_a_lock(self, repo, outbox_repo):
        outbox = _Outbox([_row(1)])
        outbox_repo(outbox)

        repo.process_pending_refreshes(limit=1)

        assert outbox.settings == []

    def test_rows_that_keep_failing_do_not_starve_a_newer_one(self, repo, outbox_repo):
        """#3243 review S1 — 60 failing rows ahead of a fresh one: the fresh one is taken first, in the same run."""
        outbox = _Outbox([*(_row(i, tried_at=i) for i in range(1, 61)), _row(61)])
        runs = outbox_repo(outbox)

        def refresh(windows, *_):
            runs.append([(w.view, w.start, w.end) for w in windows])
            if windows[0].end != datetime(2026, 11, 1, tzinfo=UTC) + timedelta(hours=61):
                raise RuntimeError("still broken")

        repo._run_refreshes = refresh  # type: ignore[method-assign]

        result = repo.process_pending_refreshes(limit=50)

        assert (result.refreshed, result.failed) == (1, 49)
        assert 61 not in [row[0] for row in outbox.rows]

    def test_a_failed_row_goes_behind_the_rows_not_tried_since(self, repo, outbox_repo):
        """The next run starts with the rows the last one did not reach, then the longest-waiting failed one."""
        outbox = _Outbox([_row(i, tried_at=i) for i in range(1, 6)])
        runs = outbox_repo(outbox)

        def refuse(windows, *_):
            runs.append([(w.view, w.start, w.end) for w in windows])
            raise RuntimeError("still broken")

        repo._run_refreshes = refuse  # type: ignore[method-assign]

        repo.process_pending_refreshes(limit=2)  # takes 1 and 2
        runs.clear()
        repo.process_pending_refreshes(limit=3)

        hours = [int((run[0][2] - datetime(2026, 11, 1, tzinfo=UTC)).total_seconds() // 3600) for run in runs]
        assert hours == [3, 4, 5]

    def test_while_an_import_writes_readings_the_run_is_deferred_and_touches_no_row(self, repo, outbox_repo):
        outbox = _Outbox([_row(1)], busy=True)
        runs = outbox_repo(outbox)

        result = repo.process_pending_refreshes(limit=10)

        assert (result.refreshed, result.failed, result.deferred) == (0, 0, True)
        assert runs == [] and outbox.rows[0][5] == 0
        assert outbox.rollbacks == 1

    def test_the_drain_during_an_import_leaves_the_row_to_the_catch_up(self, repo, outbox_repo):
        outbox = _Outbox([_row(1)], busy=True)
        runs = outbox_repo(outbox)

        assert repo._drain_pending_refresh(1) == "deferred"
        assert runs == [] and len(outbox.rows) == 1

    def test_every_claim_tries_the_write_lock_first(self, repo, outbox_repo):
        outbox = _Outbox([_row(1), _row(2)])
        outbox_repo(outbox)

        repo.process_pending_refreshes(limit=10)

        assert outbox.lock_tries == 3  # two rows, then the empty claim

    def test_the_time_limit_ends_the_run_without_counting_an_attempt(self, repo, outbox_repo):
        class TimeLimitError(Exception):
            pass

        outbox = _Outbox([_row(1), _row(2)])
        runs = outbox_repo(outbox)

        def slow(windows, *_):
            runs.append(windows)
            raise TimeLimitError

        repo._run_refreshes = slow  # type: ignore[method-assign]

        with pytest.raises(TimeLimitError):
            repo.process_pending_refreshes(limit=10, stop_on=(TimeLimitError,))

        assert len(runs) == 1
        # Row 1 counts an interruption and its time (not a failed attempt); row 2 was not reached.
        assert [(row[0], row[5], row[7] is not None, row[8]) for row in outbox.rows] == [
            (1, 0, True, 1),
            (2, 0, False, 0),
        ]
        assert outbox.commits == 1

    def test_a_row_the_time_limit_keeps_interrupting_is_reported_as_stuck(self, repo, outbox_repo):
        """A refresh longer than the task's limit is cut short on every run: from the second time on it is stuck."""
        from structlog.testing import capture_logs

        from app.data_access.timescale.observation_repository import STUCK_AFTER_INTERRUPTIONS

        class TimeLimitError(Exception):
            pass

        outbox = _Outbox([_row(1)])
        outbox_repo(outbox)

        def slow(windows, *_):
            raise TimeLimitError

        repo._run_refreshes = slow  # type: ignore[method-assign]

        with capture_logs() as logs:
            for _ in range(STUCK_AFTER_INTERRUPTIONS):
                with pytest.raises(TimeLimitError):
                    repo.process_pending_refreshes(limit=1, stop_on=(TimeLimitError,))

        stuck = [entry for entry in logs if entry["event"] == "aggregate_refresh_pending_stuck"]
        found = [(entry["reason"], entry["interrupted"]) for entry in stuck]
        assert found == [("time_limit", STUCK_AFTER_INTERRUPTIONS)]
        assert outbox.rows[0][5] == 0

    def test_a_row_failing_again_and_again_is_reported_as_stuck(self, repo, outbox_repo):
        from structlog.testing import capture_logs

        from app.data_access.timescale.observation_repository import STUCK_AFTER_ATTEMPTS

        outbox = _Outbox([_row(1)])
        outbox_repo(outbox)

        def refuse(windows, *_):
            raise RuntimeError("still broken")

        repo._run_refreshes = refuse  # type: ignore[method-assign]

        with capture_logs() as logs:
            for _ in range(STUCK_AFTER_ATTEMPTS):
                repo.process_pending_refreshes(limit=1)

        stuck = [entry for entry in logs if entry["event"] == "aggregate_refresh_pending_stuck"]
        assert [entry["attempt"] for entry in stuck] == [STUCK_AFTER_ATTEMPTS]
        assert stuck[0]["log_level"] == "warning"

    def test_an_outbox_connection_that_fails_during_the_drain_leaves_the_delete_standing(self, repo, mock_pool):
        import psycopg

        mock_pool.connection.return_value.__enter__ = MagicMock(side_effect=psycopg.OperationalError("gone"))
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)

        assert repo._drain_pending_refresh(3) == "failed"

    def test_a_drained_row_a_worker_already_removed_counts_as_done(self, repo, outbox_repo):
        outbox = _Outbox([])
        runs = outbox_repo(outbox)

        assert repo._drain_pending_refresh(7) == "done"
        assert runs == []

    def test_a_failed_drain_reports_it_and_keeps_the_row(self, repo, outbox_repo):
        outbox = _Outbox([_row(1)])
        outbox_repo(outbox)

        def refuse(windows, *_):
            raise RuntimeError("the time-series database went away")

        repo._run_refreshes = refuse  # type: ignore[method-assign]

        assert repo._drain_pending_refresh(1) == "failed"
        assert outbox.rows[0][5] == 1


class TestTheRefreshWindowsAreUtcBuckets:
    """F-16 review — the import and delete windows floor to UTC hour and day boundaries, also for a zoned instant
    across a daylight-saving change (wall-clock ``timedelta`` arithmetic was an hour off there)."""

    def test_a_zoned_period_across_the_spring_change_refreshes_whole_utc_buckets(self, repo, mock_pool, monkeypatch):
        from zoneinfo import ZoneInfo

        from app.data_access.timescale import observation_repository

        berlin = ZoneInfo("Europe/Berlin")
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=MagicMock())
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)
        monkeypatch.setattr(
            observation_repository,
            "effective_source_retentions",
            lambda conn, now: {"sensor_hourly": timedelta(days=90), "sensor_daily": timedelta(days=730)},
        )
        monkeypatch.setattr(
            observation_repository,
            "effective_end_offsets",
            lambda conn, now: {"sensor_hourly": timedelta(hours=1), "sensor_daily": timedelta(days=1)},
        )
        calls: list[tuple[str, datetime, datetime]] = []
        monkeypatch.setattr(
            observation_repository,
            "refresh_aggregate_bounded",
            lambda conn, view, start, end, **_: calls.append((view, start, end)),
        )

        # 03:30 CEST = 01:30 UTC, right after the change; 10:10 CEST = 08:10 UTC.
        period = (datetime(2026, 3, 29, 3, 30, tzinfo=berlin), datetime(2026, 3, 29, 10, 10, tzinfo=berlin))
        repo.refresh_imported_periods(hourly=period, daily=period)

        assert calls == [
            ("sensor_hourly", datetime(2026, 3, 29, 1, tzinfo=UTC), datetime(2026, 3, 29, 9, tzinfo=UTC)),
            ("sensor_daily", datetime(2026, 3, 29, tzinfo=UTC), datetime(2026, 3, 30, tzinfo=UTC)),
        ]


# ── F-34 (#3140): the import writes archived buckets ──


def _cursor_on(mock_pool) -> tuple[MagicMock, MagicMock]:
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.execute.return_value = mock_cursor
    mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
    mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
    mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
    mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)
    return mock_conn, mock_cursor


_TABLES = [
    ("sensor_hourly", "_timescaledb_internal", "_materialized_hypertable_2"),
    ("sensor_daily", "_timescaledb_internal", "_materialized_hypertable_3"),
]


class TestTheArchivedBucketWrite:
    def test_buckets_go_into_the_resolved_table_once_and_the_written_count_comes_back(self, repo, mock_pool):
        from app.domain.models.observation import AggregatedReading

        mock_conn, mock_cursor = _cursor_on(mock_pool)
        mock_cursor.fetchall.return_value = _TABLES
        mock_cursor.rowcount = 1
        bucket = AggregatedReading(
            bucket=datetime(2025, 3, 2, 7, tzinfo=UTC),
            tenant_key="t-new",
            sensor_key="s-new",
            sensor_type="temperature",
            avg_value=12.0,
            min_value=11.0,
            max_value=13.0,
            sample_count=6,
        )

        assert repo.insert_archived_buckets("daily", [bucket, bucket]) == 1

        query, params = mock_cursor.executemany.call_args.args
        text = query.as_string(None) if hasattr(query, "as_string") else str(query)
        assert '"_timescaledb_internal"."_materialized_hypertable_3"' in text
        assert "WHERE NOT EXISTS" in text and "tenant_key = %(tenant_key)s" in text
        assert params[0]["tenant_key"] == "t-new" and params[0]["sample_count"] == 6
        mock_conn.commit.assert_called_once()

    def test_nothing_to_write_touches_no_connection(self, repo, mock_pool):
        assert repo.insert_archived_buckets("hourly", []) == 0
        mock_pool.connection.assert_not_called()

    def test_each_level_is_refreshed_over_its_own_period_only(self, repo, monkeypatch):
        """The import passes the hourly and the daily period apart: sensor_hourly never over the days it wrote
        directly (R3 of the feature file, #3172)."""
        first, last = datetime(2025, 3, 2, 7, tzinfo=UTC), datetime(2026, 5, 1, 13, tzinfo=UTC)
        calls: list[tuple[object, object]] = []
        monkeypatch.setattr(
            repo, "_refresh_periods", lambda *, hourly_period, daily_period: calls.append((hourly_period, daily_period))
        )

        repo.refresh_imported_periods(hourly=None, daily=(first, last))
        repo.refresh_imported_periods(hourly=None, daily=None)

        [(hourly, daily)] = calls
        assert hourly is None
        assert (daily.first, daily.last) == (first, last)
        with pytest.raises(ValueError, match="first <= last for the hourly period"):
            repo.refresh_imported_periods(hourly=(last, first), daily=None)


class TestTheAggregateLayout:
    #: What TimescaleDB 2.32.2 reports for migration 002 (measured): one hour and one day, no origin/offset/zone.
    BUCKETS = [
        ("sensor_hourly", timedelta(hours=1), None, None, None),
        ("sensor_daily", timedelta(days=1), None, None, None),
    ]

    def _layout(self, mock_cursor, *, flags, columns, buckets=None) -> str | None:
        from app.data_access.timescale.observation_repository import aggregate_layout_problem

        mock_cursor.fetchall.side_effect = [_TABLES, flags, self.BUCKETS if buckets is None else buckets, *columns]
        return aggregate_layout_problem(mock_cursor)

    @pytest.mark.parametrize(
        "changed",
        [
            ("sensor_daily", timedelta(days=7), None, None, None),
            ("sensor_hourly", timedelta(hours=1), None, None, "Europe/Berlin"),
            ("sensor_hourly", timedelta(hours=1), None, timedelta(minutes=30), None),
        ],
        ids=["width", "timezone", "offset"],
    )
    def test_an_aggregate_that_buckets_otherwise_fails(self, mock_pool, changed):
        """F-34 review N3 — the written buckets start on whole UTC hours and days; an aggregate that does not would
        hold them beside its own."""
        _conn, cursor = _cursor_on(mock_pool)
        flags = [("sensor_hourly", True), ("sensor_daily", True)]
        buckets = [row for row in self.BUCKETS if row[0] != changed[0]] + [changed]

        problem = self._layout(
            cursor, flags=flags, columns=[self._columns("bigint"), self._columns("numeric")], buckets=buckets
        )

        assert problem is not None and changed[0] in problem and "bucket" in problem

    def test_an_unreadable_bucket_catalogue_fails(self, mock_pool):
        import psycopg

        from app.data_access.timescale.observation_repository import aggregate_layout_problem

        _conn, cursor = _cursor_on(mock_pool)
        cursor.fetchall.side_effect = [_TABLES, [("sensor_hourly", True), ("sensor_daily", True)]]
        cursor.execute.side_effect = [cursor, cursor, psycopg.errors.UndefinedTable("gone")]

        problem = aggregate_layout_problem(cursor)

        assert problem is not None and "catalogue" in problem

    def _columns(self, count_type: str) -> list[tuple[str, str]]:
        return [
            ("bucket", "timestamp with time zone"),
            ("tenant_key", "character varying"),
            ("sensor_key", "character varying"),
            ("sensor_type", "character varying"),
            ("avg_value", "double precision"),
            ("min_value", "double precision"),
            ("max_value", "double precision"),
            ("sample_count", count_type),
        ]

    def test_the_measured_layout_passes(self, mock_pool):
        _conn, cursor = _cursor_on(mock_pool)
        flags = [("sensor_hourly", True), ("sensor_daily", True)]

        assert self._layout(cursor, flags=flags, columns=[self._columns("bigint"), self._columns("numeric")]) is None

    def test_an_aggregate_that_reads_raw_rows_at_query_time_fails(self, mock_pool):
        _conn, cursor = _cursor_on(mock_pool)
        flags = [("sensor_hourly", True), ("sensor_daily", False)]

        problem = self._layout(cursor, flags=flags, columns=[self._columns("bigint"), self._columns("numeric")])

        assert problem is not None and "sensor_daily" in problem and "materialized_only" in problem

    def test_a_changed_column_fails(self, mock_pool):
        _conn, cursor = _cursor_on(mock_pool)
        flags = [("sensor_hourly", True), ("sensor_daily", True)]

        problem = self._layout(cursor, flags=flags, columns=[self._columns("numeric"), self._columns("numeric")])

        assert problem is not None and "sensor_hourly" in problem

    def test_a_missing_aggregate_fails(self, mock_pool):
        from app.data_access.timescale.observation_repository import aggregate_layout_problem

        _conn, cursor = _cursor_on(mock_pool)
        cursor.fetchall.side_effect = [_TABLES[:1]]

        problem = aggregate_layout_problem(cursor)

        assert problem is not None and "sensor_daily" in problem

    def test_the_repository_raises_the_layout_error(self, repo, mock_pool, monkeypatch):
        from app.data_access.timescale import observation_repository
        from app.domain.interfaces.observation_repository import AggregateLayoutError

        _cursor_on(mock_pool)
        monkeypatch.setattr(observation_repository, "aggregate_layout_problem", lambda cur: "changed")

        with pytest.raises(AggregateLayoutError, match="changed"):
            repo.require_aggregate_layout()


class _LostConnection:
    """A refresh connection the server dropped mid-refresh: like psycopg, it refuses to change ``autocommit``."""

    def __init__(self) -> None:
        self.closed = False
        self._autocommit = False

    @property
    def info(self):
        from types import SimpleNamespace

        from psycopg.pq import TransactionStatus

        return SimpleNamespace(transaction_status=TransactionStatus.UNKNOWN if self.closed else TransactionStatus.IDLE)

    @property
    def autocommit(self) -> bool:
        return self._autocommit

    @autocommit.setter
    def autocommit(self, value: bool) -> None:
        import psycopg

        if self.closed:
            raise psycopg.OperationalError("the connection is lost")
        self._autocommit = value


def test_a_refresh_that_loses_its_connection_reports_its_own_error(repo, mock_pool, monkeypatch):
    """#3243 review N2 — the reset of ``autocommit`` after a lost connection must not replace the refresh's error
    (it would be stored as the row's ``last_error``)."""
    import psycopg

    from app.data_access.timescale import observation_repository
    from app.data_access.timescale.aggregate_refresh import RefreshWindow

    conn = _LostConnection()
    mock_pool.connection.return_value.__enter__ = MagicMock(return_value=conn)
    mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)

    def server_gone(*_args, **_kwargs):
        conn.closed = True
        raise psycopg.OperationalError("server closed the connection unexpectedly")

    monkeypatch.setattr(observation_repository, "effective_source_retentions", server_gone)
    day = datetime(2026, 11, 1, tzinfo=UTC)

    with pytest.raises(psycopg.OperationalError, match="server closed the connection"):
        repo._run_refreshes([RefreshWindow("sensor_hourly", day, day + timedelta(hours=1))])
