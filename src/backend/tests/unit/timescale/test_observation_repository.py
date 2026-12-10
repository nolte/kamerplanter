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


class TestTimescaleDeleteByTenant:
    """#1769 review GDPR-001 — tenant deletion removes the tenant's raw readings."""

    def test_deletes_by_tenant_key_only_and_commits(self, repo, mock_pool, monkeypatch):
        first, last = datetime(2026, 11, 1, 10, 5, tzinfo=UTC), datetime(2026, 11, 3, 8, 0, tzinfo=UTC)
        hour = datetime(2026, 10, 30, 7, 0, tzinfo=UTC)
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.execute.return_value = mock_cursor
        # Raw delete, then the hourly and the daily bucket deletes (each ``count, min, max`` of what it removed).
        mock_cursor.fetchone.side_effect = [(7, first, last), (3, hour, last), (1, hour, hour)]
        # The aggregate purge (#1793) resolves both materialisation tables first.
        mock_cursor.fetchall.return_value = [
            ("sensor_hourly", "_timescaledb_internal", "_materialized_hypertable_2"),
            ("sensor_daily", "_timescaledb_internal", "_materialized_hypertable_3"),
        ]
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)
        refreshed: list[tuple[object, object]] = []
        monkeypatch.setattr(
            repo,
            "_refresh_periods",
            lambda *, hourly_period, daily_period: refreshed.append((hourly_period, daily_period)),
        )

        assert repo.delete_by_tenant("t-1", abandoned_import=False) == 7

        sql, params = mock_cursor.execute.call_args_list[0].args
        assert "DELETE FROM sensor_readings" in sql
        assert "tenant_key = %(tenant_key)s" in sql
        assert "sensor_key" not in sql
        assert params == {"tenant_key": "t-1"}
        mock_conn.commit.assert_called_once()
        # F-16 acceptance-9: the raw period for the hourly level, raw plus deleted hourly buckets for the daily one.
        [(hourly, daily)] = refreshed
        assert (hourly.first, hourly.last) == (first, last)
        assert (daily.first, daily.last) == (hour, last)

    def test_a_delete_that_removed_nothing_refreshes_nothing(self, repo, mock_pool, monkeypatch):
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.execute.return_value = mock_cursor
        mock_cursor.fetchone.side_effect = [(0, None, None), (0, None, None), (0, None, None)]
        mock_cursor.fetchall.return_value = [
            ("sensor_hourly", "_timescaledb_internal", "_materialized_hypertable_2"),
            ("sensor_daily", "_timescaledb_internal", "_materialized_hypertable_3"),
        ]
        mock_conn.cursor.return_value.__enter__ = MagicMock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = MagicMock(return_value=False)
        mock_pool.connection.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_pool.connection.return_value.__exit__ = MagicMock(return_value=False)
        monkeypatch.setattr(repo, "_refresh_periods", MagicMock(side_effect=AssertionError("nothing to refresh")))

        assert repo.delete_by_tenant("t-1", abandoned_import=False) == 0

    def test_refuses_an_empty_key(self, repo, mock_pool):
        with pytest.raises(ValueError):
            repo.delete_by_tenant("", abandoned_import=False)
        mock_pool.connection.assert_not_called()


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
