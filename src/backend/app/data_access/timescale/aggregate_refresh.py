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

The window **end** is bounded too (F-16 review): a refresh materialises whatever bucket its
window covers, also the current, still filling hour or day -- of every tenant -- which the
refresh policy only does once ``end_offset`` has passed (``sensor_hourly`` 1 hour, ``sensor_daily``
1 day, migration 002; measured on 2.32.1: an explicit refresh does not cap its end at now). The
end is therefore moved back to the last bucket boundary before ``now - end_offset``, read from the
effective refresh policy (:func:`effective_end_offsets`); the rest is the policy's own window.

When both aggregates are refreshed, refresh ``sensor_hourly`` first: the daily
buckets are computed from the hourly ones.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg
import structlog

from app.common.datetimes import ceil_utc, floor_utc, now_utc

logger = structlog.get_logger(__name__)

#: Raw readings are dropped after 90 days (``add_retention_policy('sensor_readings', INTERVAL '90 days')``).
RAW_RETENTION = timedelta(days=90)

#: Hourly buckets are dropped after ``INTERVAL '2 years'``. Two calendar years are 730 or 731 days;
#: 730 days is never longer than the policy keeps, so the bound errs on the safe side.
HOURLY_RETENTION = timedelta(days=730)

#: Daily buckets are dropped after ``INTERVAL '5 years'`` — 1826 or 1827 days; 1825 days is never longer (F-34).
DAILY_RETENTION = timedelta(days=1825)

#: Per relation: the retention migration 003 gives it, the fallback when no policy is found.
RETENTION: dict[str, timedelta] = {
    "sensor_readings": RAW_RETENTION,
    "sensor_hourly": HOURLY_RETENTION,
    "sensor_daily": DAILY_RETENTION,
}

#: Per aggregate: the retention of the level it is built from, and its bucket width (migration 002).
_SOURCE_RETENTION: dict[str, timedelta] = {
    "sensor_hourly": RAW_RETENTION,
    "sensor_daily": HOURLY_RETENTION,
}
#: Per aggregate: the ``end_offset`` of its refresh policy (migration 002) -- the policy never refreshes a bucket
#: ending later than ``now - end_offset``; neither does an application refresh.
_END_OFFSET: dict[str, timedelta] = {
    "sensor_hourly": timedelta(hours=1),
    "sensor_daily": timedelta(days=1),
}
#: Per aggregate: the ``start_offset`` of its refresh policy (migration 002) -- how far back each run reaches.
_START_OFFSET: dict[str, timedelta] = {
    "sensor_hourly": timedelta(hours=3),
    "sensor_daily": timedelta(days=3),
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
       CASE WHEN config ? 'drop_after' THEN
           EXTRACT(EPOCH FROM (%(now)s::timestamptz - (%(now)s::timestamptz - (config->>'drop_after')::interval)))
       END
FROM timescaledb_information.jobs
WHERE proc_name = 'policy_retention'
  AND hypertable_schema = current_schema()
  AND hypertable_name = ANY(%(relations)s)
"""

#: The ``end_offset`` of the refresh policy of each aggregate — the only jobs whose config names a
#: ``mat_hypertable_id`` (the procedure's name is the guard's search word, so it is not spelled here). A continuous
#: aggregate's policy is listed under the view's own name in ``timescaledb_information.jobs`` (measured on 2.32.1,
#: like its retention policy). A ``NULL`` end_offset refreshes up to now.
_END_OFFSET_SQL = """
SELECT hypertable_name,
       CASE WHEN config ? 'end_offset' THEN
           COALESCE(EXTRACT(EPOCH FROM (%(now)s::timestamptz
                    - (%(now)s::timestamptz - (config->>'end_offset')::interval))), 0)
       END
FROM timescaledb_information.jobs
WHERE config ? 'mat_hypertable_id'
  AND hypertable_schema = current_schema()
  AND hypertable_name = ANY(%(views)s)
"""


#: The ``start_offset`` of the refresh policy of each aggregate, read like :data:`_END_OFFSET_SQL`. A ``NULL``
#: start_offset reaches back to the first bucket.
_START_OFFSET_SQL = """
SELECT hypertable_name,
       CASE WHEN config ? 'start_offset' AND config->>'start_offset' IS NOT NULL THEN
           EXTRACT(EPOCH FROM (%(now)s::timestamptz - (%(now)s::timestamptz - (config->>'start_offset')::interval)))
       END
FROM timescaledb_information.jobs
WHERE config ? 'mat_hypertable_id'
  AND hypertable_schema = current_schema()
  AND hypertable_name = ANY(%(views)s)
"""


@dataclass(frozen=True)
class RefreshWindow:
    """A refresh window that stays inside the retention of the aggregate's source level."""

    view: str
    start: datetime
    end: datetime


def effective_retentions(
    conn: psycopg.Connection, *, now: datetime, relations: tuple[str, ...] = tuple(RETENTION)
) -> dict[str, timedelta]:
    """The retention of each of *relations* as the database enforces it, ``{relation: duration}`` (F-34).

    By default ``sensor_readings`` (raw), ``sensor_hourly`` and ``sensor_daily``, read from the ``policy_retention``
    jobs (``timescaledb_information.jobs``; a retention policy on a continuous aggregate is listed under the view's
    name, measured on 2.32). A relation without a retention policy keeps the constant of :data:`RETENTION`.
    Several policies on one relation cannot exist (``add_retention_policy`` refuses a second); the shortest is
    taken anyway. Only *relations* are read: a policy elsewhere that has no readable age does not concern the
    caller (F-34 review: the refreshes after a delete need only the source levels).

    Raises:
        ValueError: a relation that is not one of :data:`RETENTION`.
        RuntimeError: a retention policy of one of *relations* has no ``drop_after`` (``drop_created_before`` drops
            by chunk creation time, which says nothing about the data's age; TimescaleDB 2.32 accepts it on a
            continuous aggregate, measured). The constant could be longer than what that policy keeps, and a
            refresh beyond the kept rows deletes other tenants' buckets -- so no refresh (and no import cut-off)
            is better than a guessed one; the caller logs and re-raises.
    """
    _require_aware("now", now)
    unknown = sorted(set(relations) - RETENTION.keys())
    if unknown:
        msg = f"no retention is known for {unknown}"
        raise ValueError(msg)
    found: dict[str, timedelta] = {}
    rows = conn.execute(_RETENTION_SQL, {"now": now, "relations": list(relations)}).fetchall()
    for relation, seconds in rows:
        if seconds is None:
            msg = f"the retention policy of {relation} has no drop_after; its kept range cannot be read"
            raise RuntimeError(msg)
        duration = timedelta(seconds=float(seconds))
        found[relation] = min(found.get(relation, duration), duration)
    return {relation: found.get(relation, RETENTION[relation]) for relation in relations}


def effective_source_retentions(conn: psycopg.Connection, *, now: datetime) -> dict[str, timedelta]:
    """The retention of each aggregate's source level as the database enforces it, ``{view: duration}``.

    :func:`effective_retentions` of the relation each aggregate is built from (:data:`SOURCE_RELATION`) -- only
    those: a retention policy on ``sensor_daily`` that the refresh cannot read never blocks a refresh (F-34 review).

    Raises:
        RuntimeError: As :func:`effective_retentions`.
    """
    retentions = effective_retentions(conn, now=now, relations=tuple(dict.fromkeys(SOURCE_RELATION.values())))
    return {view: retentions[relation] for view, relation in SOURCE_RELATION.items()}


def effective_end_offsets(conn: psycopg.Connection, *, now: datetime) -> dict[str, timedelta]:
    """The ``end_offset`` of each aggregate's refresh policy as the database runs it, ``{view: duration}``.

    A view without a refresh policy keeps the module's constant (migration 002); a policy without an end offset
    (``NULL``) refreshes up to now, so ``0``.
    """
    _require_aware("now", now)
    found = dict(_END_OFFSET)
    for view, seconds in conn.execute(_END_OFFSET_SQL, {"now": now, "views": list(_END_OFFSET)}).fetchall():
        found[view] = timedelta(seconds=float(seconds)) if seconds is not None else timedelta(0)
    return found


def effective_start_offsets(conn: psycopg.Connection, *, now: datetime) -> dict[str, timedelta | None]:
    """The ``start_offset`` of each aggregate's refresh policy as the database runs it, ``{view: duration}``.

    A view without a refresh policy keeps the module's constant (migration 002); a policy without a start offset
    (``NULL``) reaches back to the first bucket, so ``None`` (F-34 review 2, N2).
    """
    _require_aware("now", now)
    found: dict[str, timedelta | None] = dict(_START_OFFSET)
    for view, seconds in conn.execute(_START_OFFSET_SQL, {"now": now, "views": list(_START_OFFSET)}).fetchall():
        found[view] = timedelta(seconds=float(seconds)) if seconds is not None else None
    return found


def latest_safe_end(view: str, *, now: datetime, end_offset: timedelta | None = None) -> datetime:
    """The end of the last full bucket of ``view`` the refresh policy would already have materialised.

    ``now - end_offset`` rounded **down** to the bucket width; ``end_offset`` ``None`` is the module's constant.
    """
    _source_retention(view)
    _require_aware("now", now)
    offset = _END_OFFSET[view] if end_offset is None else end_offset
    if offset < timedelta(0):
        msg = f"the end offset of {view} must not be negative, got {offset}"
        raise ValueError(msg)
    return floor_utc(now - offset, _BUCKET_WIDTH[view])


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
    return ceil_utc(now.astimezone(UTC) - retention, _BUCKET_WIDTH[view])


def bounded_refresh_window(
    view: str,
    start: datetime,
    end: datetime,
    *,
    now: datetime,
    source_retention: timedelta | None = None,
    end_offset: timedelta | None = None,
) -> RefreshWindow | None:
    """Clamp ``[start, end)`` to the range ``view`` can be rebuilt from and the policy would have built.

    Returns ``None`` when nothing of the window is safe to refresh (it lies entirely before the
    source retention, or entirely after :func:`latest_safe_end`). A start before the safe start is
    moved forward and an end after the safe end back, never the other way.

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
    clamped_end = min(end, latest_safe_end(view, now=now, end_offset=end_offset))
    if clamped_end <= clamped_start:
        return None
    return RefreshWindow(view=view, start=clamped_start, end=clamped_end)


def refresh_aggregate_bounded(
    conn: psycopg.Connection,
    view: str,
    start: datetime,
    end: datetime,
    *,
    now: datetime | None = None,
    source_retention: timedelta | None = None,
    end_offset: timedelta | None = None,
) -> RefreshWindow | None:
    """Refresh ``view`` over ``[start, end)``, clamped to the retention of its source level and its policy's end.

    Args:
        conn: An **autocommit** connection (the procedure refuses a transaction block).
        view: ``sensor_hourly`` or ``sensor_daily``.
        start: Window start, timezone-aware; moved forward to :func:`earliest_safe_start`.
        end: Window end (exclusive), timezone-aware; moved back to :func:`latest_safe_end`.
        now: The reference instant for the retention cut-off; defaults to the current UTC time.
        source_retention: The effective retention of the source level (:func:`effective_source_retentions`);
            ``None`` uses the module's constant.
        end_offset: The ``end_offset`` of the view's refresh policy (:func:`effective_end_offsets`); ``None``
            uses the module's constant.

    Returns:
        The window actually refreshed, or ``None`` when no part of it was safe to refresh.

    Raises:
        ValueError: As :func:`bounded_refresh_window`.
    """
    window = bounded_refresh_window(
        view,
        start,
        end,
        now=now if now is not None else now_utc(),
        source_retention=source_retention,
        end_offset=end_offset,
    )
    if window is None:
        logger.info(
            "aggregate_refresh_skipped_outside_safe_window",
            view=view,
            requested_start=start.isoformat(),
            requested_end=end.isoformat(),
        )
        return None
    if window.start != start or window.end != end:
        logger.info(
            "aggregate_refresh_window_clamped",
            view=view,
            requested_start=start.isoformat(),
            requested_end=end.isoformat(),
            clamped_start=window.start.isoformat(),
            clamped_end=window.end.isoformat(),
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
