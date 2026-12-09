"""The one way application code refreshes a continuous aggregate (#3172).

A refresh rebuilds every bucket of its window from the level below. Where the
level below no longer has rows, it rebuilds them from nothing: TimescaleDB keeps
the range of every chunk the retention dropped as an open invalidation, and a
refresh over that range deletes the buckets there -- for **every tenant**, not
just the caller's (measured on TimescaleDB 2.32.1, issue #3172). The same holds
one level up: ``sensor_daily`` is built from ``sensor_hourly``, so refreshing it
before the hourly retention deletes the daily history of every tenant there.

The safe window of each aggregate is therefore bounded by the retention of the
level it is built from:

* ``sensor_hourly`` from ``sensor_readings`` -- raw retention, 90 days
  (``migrations/003_retention_policies.sql``);
* ``sensor_daily`` from ``sensor_hourly`` -- hourly retention, 2 years.

:func:`refresh_aggregate_bounded` is the single owner of the
``refresh_continuous_aggregate`` call. It clamps the window start to the first
full bucket after ``now - source retention`` and refuses an open start, so no
caller can reach the dropped range. ``tests/unit/guards/
test_aggregate_refreshes_go_through_the_bounded_helper.py`` holds that no other
module under ``app/`` issues the call.

The constants below are the retention the migrations set. An operator can change a
policy (``remove_retention_policy`` / ``add_retention_policy``); the callers in
``observation_repository.py`` therefore read the **effective** policies
(:func:`effective_source_retentions`) and pass them as ``source_retention``, so the
clamp follows what the database actually drops (F-16, #3140). Without a policy the
constant applies.

When both aggregates are refreshed, refresh ``sensor_hourly`` first: the daily
buckets are computed from the hourly ones.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg
import structlog

from app.common.datetimes import now_utc

logger = structlog.get_logger(__name__)

#: Raw readings are dropped after 90 days (``add_retention_policy('sensor_readings', INTERVAL '90 days')``).
RAW_RETENTION = timedelta(days=90)

#: Hourly buckets are dropped after ``INTERVAL '2 years'``. Two calendar years are 730 or 731 days;
#: 730 days is never longer than the policy keeps, so the bound errs on the safe side.
HOURLY_RETENTION = timedelta(days=730)

#: Per aggregate: the retention of the level it is built from, and its bucket width (migration 002).
_SOURCE_RETENTION: dict[str, timedelta] = {
    "sensor_hourly": RAW_RETENTION,
    "sensor_daily": HOURLY_RETENTION,
}
_BUCKET_WIDTH: dict[str, timedelta] = {
    "sensor_hourly": timedelta(hours=1),
    "sensor_daily": timedelta(days=1),
}

#: ``refresh_continuous_aggregate`` is a procedure and refuses to run inside a transaction block;
#: the connection passed in must be in autocommit mode.
_REFRESH_SQL = "CALL refresh_continuous_aggregate(%(view)s::regclass, %(start)s::timestamptz, %(end)s::timestamptz)"

#: The relation each aggregate is built from: its retention bounds the aggregate's refresh window.
SOURCE_RELATION: dict[str, str] = {
    "sensor_hourly": "sensor_readings",
    "sensor_daily": "sensor_hourly",
}

#: The effective ``drop_after`` of every retention policy on a source relation, as a duration at ``now``:
#: ``now - (now - interval)`` lets Postgres do the calendar arithmetic of ``'2 years'`` the way the policy
#: does. Fixed text; the only parameters are the instant and the relation names.
_RETENTION_SQL = """
SELECT hypertable_name,
       EXTRACT(EPOCH FROM (%(now)s::timestamptz - (%(now)s::timestamptz - (config->>'drop_after')::interval)))
FROM timescaledb_information.jobs
WHERE proc_name = 'policy_retention'
  AND hypertable_schema = current_schema()
  AND hypertable_name = ANY(%(relations)s)
  AND config ? 'drop_after'
"""

#: ``time_bucket`` aligns hour and day buckets of a ``timestamptz`` column to UTC midnight; so does the epoch.
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class RefreshWindow:
    """A refresh window that stays inside the retention of the aggregate's source level."""

    view: str
    start: datetime
    end: datetime


def effective_source_retentions(conn: psycopg.Connection, *, now: datetime) -> dict[str, timedelta]:
    """The retention of each aggregate's source level as the database enforces it, ``{view: duration}``.

    Read from the ``policy_retention`` jobs (``timescaledb_information.jobs``); a source without a
    retention policy keeps the module's constant (the bound never widens on a guess). Several policies
    on one relation cannot exist (``add_retention_policy`` refuses a second); the shortest is taken anyway.
    """
    _require_aware("now", now)
    found: dict[str, timedelta] = {}
    rows = conn.execute(_RETENTION_SQL, {"now": now, "relations": list(SOURCE_RELATION.values())}).fetchall()
    for relation, seconds in rows:
        duration = timedelta(seconds=float(seconds))
        found[relation] = min(found.get(relation, duration), duration)
    return {view: found.get(relation, _SOURCE_RETENTION[view]) for view, relation in SOURCE_RELATION.items()}


def earliest_safe_start(view: str, *, now: datetime, source_retention: timedelta | None = None) -> datetime:
    """The start of the first full bucket of ``view`` whose source rows are still kept.

    ``now - source retention`` rounded **up** to the bucket width (buckets are aligned to the
    UTC epoch, as ``time_bucket`` aligns hours and days). A bucket that begins before the
    cut-off may have lost part of its source rows, so it is never refreshed.

    ``source_retention`` is the effective retention of the source level
    (:func:`effective_source_retentions`); ``None`` means the module's constant.

    Raises:
        ValueError: ``view`` is not a continuous aggregate of migration 002, ``now`` is naive, or
            ``source_retention`` is not positive.
    """
    retention = _source_retention(view, source_retention)
    _require_aware("now", now)
    cutoff = now - retention
    width = _BUCKET_WIDTH[view]
    offset = (cutoff - _EPOCH) % width
    return cutoff if not offset else cutoff + (width - offset)


def bounded_refresh_window(
    view: str, start: datetime, end: datetime, *, now: datetime, source_retention: timedelta | None = None
) -> RefreshWindow | None:
    """Clamp ``[start, end)`` to the range ``view`` can be rebuilt from.

    Returns ``None`` when nothing of the window is safe to refresh (it lies entirely before the
    source retention). A start before the safe start is moved forward, never the other way.

    Raises:
        ValueError: an unknown view, an open (``None``) or naive bound, or ``end <= start``.
            An open start is what ``refresh_continuous_aggregate(view, NULL, NULL)`` means -- the
            full refresh that wipes the history before the retention -- so it is refused rather
            than guessed.
    """
    _source_retention(view, source_retention)
    if start is None or end is None:
        msg = f"refreshing {view} needs a closed window; an open bound reaches beyond the retention (#3172)"
        raise ValueError(msg)
    _require_aware("start", start)
    _require_aware("end", end)
    if end <= start:
        msg = f"refresh window of {view} is empty or reversed: {start.isoformat()} .. {end.isoformat()}"
        raise ValueError(msg)
    safe_start = earliest_safe_start(view, now=now, source_retention=source_retention)
    clamped_start = max(start, safe_start)
    if end <= clamped_start:
        return None
    return RefreshWindow(view=view, start=clamped_start, end=end)


def refresh_aggregate_bounded(
    conn: psycopg.Connection,
    view: str,
    start: datetime,
    end: datetime,
    *,
    now: datetime | None = None,
    source_retention: timedelta | None = None,
) -> RefreshWindow | None:
    """Refresh ``view`` over ``[start, end)``, clamped to the retention of its source level.

    Args:
        conn: An **autocommit** connection (the procedure refuses a transaction block).
        view: ``sensor_hourly`` or ``sensor_daily``.
        start: Window start, timezone-aware; moved forward to :func:`earliest_safe_start`.
        end: Window end (exclusive), timezone-aware.
        now: The reference instant for the retention cut-off; defaults to the current UTC time.
        source_retention: The effective retention of the source level (:func:`effective_source_retentions`);
            ``None`` uses the module's constant.

    Returns:
        The window actually refreshed, or ``None`` when no part of it was safe to refresh.

    Raises:
        ValueError: As :func:`bounded_refresh_window`.
    """
    window = bounded_refresh_window(
        view, start, end, now=now if now is not None else now_utc(), source_retention=source_retention
    )
    if window is None:
        logger.warning(
            "aggregate_refresh_skipped_beyond_retention",
            view=view,
            requested_start=start.isoformat(),
            requested_end=end.isoformat(),
        )
        return None
    if window.start != start:
        logger.info(
            "aggregate_refresh_window_clamped",
            view=view,
            requested_start=start.isoformat(),
            clamped_start=window.start.isoformat(),
        )
    conn.execute(_REFRESH_SQL, {"view": window.view, "start": window.start, "end": window.end})
    logger.info(
        "aggregate_refreshed",
        view=window.view,
        start=window.start.isoformat(),
        end=window.end.isoformat(),
    )
    return window


def _source_retention(view: str, override: timedelta | None = None) -> timedelta:
    try:
        default = _SOURCE_RETENTION[view]
    except KeyError:
        msg = f"not a continuous aggregate with a known source retention: {view!r}"
        raise ValueError(msg) from None
    if override is None:
        return default
    if override <= timedelta(0):
        msg = f"the source retention of {view} must be positive, got {override}"
        raise ValueError(msg)
    return override


def _require_aware(name: str, value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        msg = f"{name} must be timezone-aware"
        raise ValueError(msg)
