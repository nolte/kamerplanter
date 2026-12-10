"""Datetime helpers ensuring timezone-aware UTC comparisons.

These helpers exist so safety-critical gates (Karenz, resistance, HST) never
mix timezone-aware and naive datetimes, which would raise a ``TypeError`` and
surface as an HTTP 500 instead of the intended business-level HTTP 422.
"""

from datetime import UTC, date, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.common.exceptions import ValidationError

#: ``time_bucket`` aligns hour and day buckets of a ``timestamptz`` column to the UTC epoch.
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def floor_utc(value: datetime, width: timedelta) -> datetime:
    """The start of the UTC-epoch-aligned bucket of *width* holding *value*, as a UTC instant.

    The bucket arithmetic of ``time_bucket`` on a ``timestamptz``: hours and days begin at UTC boundaries. *value*
    is normalised to UTC **first** — subtracting a ``timedelta`` from a datetime in a zone with daylight saving
    time is wall-clock arithmetic in Python and lands an hour off across a change (F-16 review).

    Raises:
        ValueError: *value* is naive, or *width* is not positive.
    """
    if value.tzinfo is None or value.utcoffset() is None:
        msg = "a bucket boundary needs a timezone-aware instant"
        raise ValueError(msg)
    if width <= timedelta(0):
        msg = "a bucket width must be positive"
        raise ValueError(msg)
    utc = value.astimezone(UTC)
    return utc - ((utc - _EPOCH) % width)


def ceil_utc(value: datetime, width: timedelta) -> datetime:
    """The first UTC-epoch-aligned boundary of *width* at or after *value* (:func:`floor_utc`)."""
    floor = floor_utc(value, width)
    return floor if floor == value else floor + width


def now_utc() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def today_utc() -> date:
    """Return today's calendar date **in UTC**, never the local server date.

    Use this anywhere a calendar day is compared against a stored timestamp.
    Every timestamp this application persists is UTC, so ``date.today()`` — the
    *local* server date — silently disagrees with them for part of every day on
    any host that is not itself on UTC. On a UTC container the two are
    identical, which is exactly why the mistake survives review (#812, #772).

    The failure is not theoretical and not confined to one layer:

    * a dashboard response mixed two clocks — its counters came from
      ``datetime.now(UTC)`` while the per-plant "has an open task" flag came
      from a ``date.today()`` query, so the alert dot could mean a different day
      than the number above it;
    * the care-reminder producer stamped a *local* calendar date wearing a UTC
      label, while the dedup rule that reads it back had already moved to UTC —
      so producer and deduplicator ran on different days.

    Testing note: ``freezegun`` cannot express this divergence. Its ``tz_offset``
    shifts ``date.today()`` and ``datetime.now(UTC)`` by the same amount, so the
    gap never appears. The divergence is a property of the *process* timezone;
    tests must set ``TZ`` + ``time.tzset()`` for real. The shared harness in
    ``tests/support/timezones.py`` does that and picks a zone guaranteed to sit
    on the far side of midnight at any hour.
    """
    return datetime.now(UTC).date()


def local_date(timezone: str, *, now: datetime | None = None) -> date:
    """The calendar date at *now* (default: the current instant) in the IANA zone *timezone*.

    The local day of a site (``Site.timezone``): a measured daily rain sum counts for the day the
    garden lives in, not for the UTC day (F-28 acceptance-4). An unknown or empty zone falls back to
    UTC rather than raising, as ``sun_directions_today`` does; a naive *now* is read as UTC.
    """
    moment = now if now is not None else datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    try:
        zone: tzinfo = ZoneInfo(timezone) if timezone else UTC
    except (ZoneInfoNotFoundError, ValueError) as exc:  # noqa: F841 — ``as``: keeps ruff format off the tuple
        zone = UTC  # a broken zone is "UTC", never a crash
    return moment.astimezone(zone).date()


def ensure_aware_utc(value: datetime | str | None) -> datetime | None:
    """Normalize a datetime or ISO string to timezone-aware UTC.

    - ``None`` -> ``None``
    - ISO string -> parsed; naive values are interpreted as UTC
    - naive datetime -> interpreted as UTC (legacy data written before the
      persistence layer enforced offsets)
    - aware datetime -> converted to UTC

    Args:
        value: A datetime, an ISO-8601 string, or ``None``.

    Returns:
        A timezone-aware UTC datetime, or ``None`` if the input was ``None``.
    """
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def replace_year[T: (date, datetime)](value: T, year: int) -> T:
    """Return ``value`` moved to ``year``; 29 February lands on 28 February.

    ``value.replace(year=year)`` raises ``ValueError`` when ``value`` is
    29 February and ``year`` is not a leap year — once every four years, on
    exactly one day, which is why the crash survives every test run that does
    not pin the clock to that day (#1799). The earlier day is chosen, never
    1 March: a cutoff "N years back" that lands a day *earlier* keeps one more
    day of history, never one fewer, and a seasonal date (a frost date) stays in
    the month it was entered for.

    Every year shift in ``app/`` goes through here; the guard
    ``tests/unit/guards/test_year_shifts_survive_29_february.py`` refuses
    a bare ``.replace(year=...)`` anywhere else.
    """
    try:
        return value.replace(year=year)
    except ValueError:
        if value.month == 2 and value.day == 29:
            return value.replace(year=year, day=28)
        raise


def as_utc(moment: datetime | None) -> datetime | None:
    """A naive instant read as UTC, as ``performed_at`` is on the way in (REQ-053 §20.13); aware ones unchanged."""
    return moment.replace(tzinfo=UTC) if moment is not None and moment.tzinfo is None else moment


def utc_range(
    performed_from: datetime | None, performed_to: datetime | None
) -> tuple[datetime | None, datetime | None]:
    """Both bounds of a ``from`` / ``to`` query as aware UTC instants; ``to`` before ``from`` is a 422.

    Shared by the care log (``GET /care-events``) and the history of a bed so the two read a range alike. Comparing
    a naive with an aware bound raises ``TypeError`` (a 500), which is why both are normalised first.

    Raises:
        ValidationError: ``performed_to`` lies before ``performed_from``.
    """
    start, end = as_utc(performed_from), as_utc(performed_to)
    if start is not None and end is not None and end < start:
        raise ValidationError(
            "'to' lies before 'from'.", details=[{"field": "to", "message": "must not be before 'from'"}]
        )
    return start, end
