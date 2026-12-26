"""F-28 — measured rain beside the forecast: unit rule, freshness and the per-day choice.

Pure, side-effect-free rules shared by every reader and writer of the measured daily rain sum
(REQ-046 §3.5a):

* :func:`rain_unit_verdict` / :func:`rain_unit_counts_as_millimetre` — which units count as
  millimetres. ``mm``, ``l/m²`` and ``l/m2`` (1 l/m² = 1 mm), compared without regard to case
  and surrounding whitespace. A helper for which Home Assistant delivers **no** unit (absent or
  empty) also counts as millimetres (operator decision of 2026-12-10). Any other non-empty unit
  is another unit. The bind check (422 / hint) and every read of a rain helper (another unit →
  no precipitation written) ask the same functions.
* :func:`precipitation_is_fresh` — the 6-hour rule for the current day, measured at the
  precipitation's own read time (``precipitation_read_at``; ``fetched_at`` for legacy records).
* :func:`select_daily_weather` — the one choice per (site, day) that the irrigation demand and
  the forecast widget both make: rain from the measurement when it carries a value (and, for the
  current local day, is at most 6 hours old), otherwise from the forecast; temperature, humidity
  and wind from the forecast record of the highest-priority enabled source; records of a source
  that is no longer active are never chosen.
* :func:`measured_rain_of_day` — the measured rain of one day whatever the age of its reading; the deferral of
  a watering reminder decides on it (F-30).
* :func:`rain_of_completed_day` — the measured **and** the forecast rain of one completed day side by side,
  for the comparison the water-balance widget shows (F-31); it corrects neither value.
* :func:`active_source_entries` / :func:`active_source_priority` — which sources are active; the
  fetch and the per-day choice both ask it.
* :func:`rain_value_is_plausible` — a daily sum above :data:`MAX_PLAUSIBLE_DAILY_RAIN_MM` is no value.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from app.common.datetimes import ensure_aware_utc
from app.domain.models.water_balance import CompletedDayRain
from app.domain.models.weather import WeatherForecast, WeatherSourceConfig, WeatherSourceEntry

#: Units that count as millimetres of rain (F-28 acceptance-2), already normalised.
MILLIMETRE_UNITS: frozenset[str] = frozenset({"mm", "l/m²", "l/m2"})

#: The largest daily rain sum a helper may report and still be read (REQ-046 §3.5a). The highest
#: rain ever measured in one day is about 1,800 mm (La Réunion, 1952); a larger value is a broken
#: helper, not rain, and counts as no value.
MAX_PLAUSIBLE_DAILY_RAIN_MM = 2000.0

#: How old the current day's measured sum may be before the forecast takes over (operator
#: decision A2 of 2026-11-27: fixed, not configurable).
PRECIPITATION_MAX_AGE = timedelta(hours=6)

RainUnitVerdict = Literal["millimetre", "other", "missing"]


def rain_unit_verdict(unit: object) -> RainUnitVerdict:
    """``millimetre`` for a millimetre unit, ``other`` for any other non-empty unit, ``missing`` otherwise.

    ``missing`` keeps "Home Assistant delivered no unit" apart from a millimetre unit so the bind
    check can say so in its hint; it counts as millimetres all the same
    (:func:`rain_unit_counts_as_millimetre`).
    """
    if unit is None:
        return "missing"
    normalised = str(unit).strip().casefold()
    if not normalised:
        return "missing"
    return "millimetre" if normalised in MILLIMETRE_UNITS else "other"


def rain_unit_counts_as_millimetre(unit: object) -> bool:
    """Whether a rain helper's value is read as millimetres: a millimetre unit or no unit at all.

    Operator decision of 2026-12-10 (F-28 acceptance-2/-5): a helper for which Home Assistant
    delivers no unit counts as millimetres; only another unit keeps its value out.
    """
    return rain_unit_verdict(unit) != "other"


def precipitation_read_time(record: WeatherForecast) -> datetime | None:
    """When the record's precipitation was read: ``precipitation_read_at``, else ``fetched_at``."""
    return ensure_aware_utc(record.precipitation_read_at or record.fetched_at)


def precipitation_is_fresh(record: WeatherForecast, now: datetime) -> bool:
    """Whether the record's precipitation was read at most :data:`PRECIPITATION_MAX_AGE` before *now*."""
    read_at = precipitation_read_time(record)
    moment = ensure_aware_utc(now)
    if read_at is None or moment is None:
        return False
    return moment - read_at <= PRECIPITATION_MAX_AGE


def rain_value_is_plausible(value: float) -> bool:
    """Whether a rain helper's daily sum can be a real one: finite, not negative, at most the ceiling.

    A value above :data:`MAX_PLAUSIBLE_DAILY_RAIN_MM` is a broken helper (a counter that never
    resets, a unit HA misreports), not rain; it counts as no value.
    """
    return math.isfinite(value) and 0 <= value <= MAX_PLAUSIBLE_DAILY_RAIN_MM


def active_source_entries(
    config: WeatherSourceConfig | None, *, default_public_source: str
) -> list[WeatherSourceEntry]:
    """The sources a site's weather comes from, highest priority first — the one place that decides it.

    The fetch (``WeatherSourceResolver``) reads these entries and the per-day choice
    (:func:`active_source_priority`) accepts records of exactly their names, so the two cannot
    drift (F-28 review H2):

    * a **disabled** configuration has no active source;
    * an enabled configuration with enabled entries: those entries, in their order;
    * no configuration, or an enabled one without any enabled entry: the instance's default
      public source (REQ-046 §3.5, D5) — the fetch writes its records, so they count.
    """
    if config is not None and not config.enabled:
        return []
    entries = [entry for entry in config.sources if entry.enabled] if config is not None else []
    return entries or [WeatherSourceEntry(source_name=default_public_source, kind="public", enabled=True)]


def active_source_priority(config: WeatherSourceConfig | None, *, default_public_source: str) -> list[str] | None:
    """The active source names of a site's configuration, highest priority first.

    ``None`` when the site has no configuration at all: nothing can have become inactive, so no
    record is excluded (the legacy behaviour). Otherwise the names of
    :func:`active_source_entries`: a disabled configuration has none, an enabled one without an
    enabled entry has the default public source the fetch falls back to.
    """
    if config is None:
        return None
    return [entry.source_name for entry in active_source_entries(config, default_public_source=default_public_source)]


@dataclass(frozen=True)
class DailyWeather:
    """The weather of one (site, day) after the choice of :func:`select_daily_weather`.

    ``weather`` is the record the row and the demand take temperature, humidity and wind from —
    the chosen forecast, or the measurement when no forecast exists for the day — with
    ``precipitation_mm`` already set to the chosen rain. ``precipitation_source`` /
    ``precipitation_data_kind`` name where that rain came from (``None`` when there is none).
    """

    weather: WeatherForecast
    precipitation_source: str | None
    precipitation_data_kind: str | None


def _rank(source_priority: Sequence[str] | None, source: str) -> int:
    if source_priority is None:
        return 0
    return source_priority.index(source)


def _eligible(records: Sequence[WeatherForecast], source_priority: Sequence[str] | None) -> list[WeatherForecast]:
    if source_priority is None:
        return list(records)
    return [record for record in records if record.source in source_priority]


def _pick(candidates: list[WeatherForecast], source_priority: Sequence[str] | None) -> WeatherForecast | None:
    # ``min`` keeps the first of equal ranks, so without a priority list the stored order decides.
    return min(candidates, key=lambda record: _rank(source_priority, record.source)) if candidates else None


def select_daily_weather(
    records: Sequence[WeatherForecast],
    *,
    day: date,
    current_day: date,
    now: datetime,
    source_priority: Sequence[str] | None,
) -> DailyWeather | None:
    """The weather of *day* chosen from a site's stored records (F-28 acceptance-3/-4/-7).

    Args:
        records: The site's stored records (any day, any source).
        day: The calendar day to choose for. Measurement and forecast pair by date equality.
        current_day: The site's local calendar day; only for it the 6-hour rule applies.
        now: The current instant (the 6-hour rule).
        source_priority: Enabled sources, highest priority first (:func:`active_source_priority`);
            ``None`` means no configuration and no restriction.

    Returns:
        ``None`` when no record of an active source exists for *day*.
    """
    eligible = [record for record in _eligible(records, source_priority) if record.forecast_date == day]
    forecast = _pick([record for record in eligible if record.data_kind != "observed"], source_priority)
    observed_all = [record for record in eligible if record.data_kind == "observed"]
    rain_measurement = _pick(
        [
            record
            for record in observed_all
            if record.precipitation_mm is not None and (day != current_day or precipitation_is_fresh(record, now))
        ],
        source_priority,
    )
    base = forecast or _pick(observed_all, source_priority)
    if base is None:
        return None

    if rain_measurement is not None:
        rain_record: WeatherForecast | None = rain_measurement
    elif forecast is not None and forecast.precipitation_mm is not None:
        rain_record = forecast
    else:
        rain_record = None
    precipitation = rain_record.precipitation_mm if rain_record is not None else None
    return DailyWeather(
        weather=base.model_copy(update={"precipitation_mm": precipitation}),
        precipitation_source=rain_record.source if rain_record is not None else None,
        precipitation_data_kind=rain_record.data_kind if rain_record is not None else None,
    )


def _measured_record(
    of_day: Sequence[WeatherForecast], source_priority: Sequence[str] | None
) -> WeatherForecast | None:
    """The measurement among one day's eligible records: observed, with an amount, highest-priority source."""
    return _pick(
        [record for record in of_day if record.data_kind == "observed" and record.precipitation_mm is not None],
        source_priority,
    )


def measured_rain_of_day(
    records: Sequence[WeatherForecast], *, day: date, source_priority: Sequence[str] | None
) -> float | None:
    """The measured rain of *day* in mm, or ``None`` without a measurement (F-30 acceptance-3/-4).

    Unlike :func:`select_daily_weather` it never falls back to the forecast, and the 6-hour rule does not apply: rain
    that fell stays fallen, so a reading credited earlier today still counts for the deferral when it has aged.
    """
    record = _measured_record(
        [record for record in _eligible(records, source_priority) if record.forecast_date == day], source_priority
    )
    return record.precipitation_mm if record is not None else None


def rain_of_completed_day(
    records: Sequence[WeatherForecast], *, day: date, source_priority: Sequence[str] | None
) -> CompletedDayRain:
    """The measured and the forecast rain stored for the completed *day*, each from the highest-priority source.

    The forecast is the record dated *day* (date equality) in its last stored state, whenever that was written: a
    source whose fetch window starts at the UTC day (DWD) may have overwritten it after the local midnight, and
    then that state and its later ``fetched_at`` count (operator decision 2026-12-10). Records of a source that is
    not active and reanalysis records are no forecast. The source is chosen by priority before its amount is read,
    as in :func:`select_daily_weather`: a chosen forecast without an amount is "no forecast value", not a reason to
    fall back to a source further down.
    """
    of_day = [record for record in _eligible(records, source_priority) if record.forecast_date == day]
    measured = _measured_record(of_day, source_priority)
    forecast = _pick([record for record in of_day if record.is_daily_forecast], source_priority)
    if forecast is not None and forecast.precipitation_mm is None:
        forecast = None
    return CompletedDayRain(
        day=day,
        measured_mm=measured.precipitation_mm if measured is not None else None,
        measured_source=measured.source if measured is not None else None,
        forecast_mm=forecast.precipitation_mm if forecast is not None else None,
        forecast_source=forecast.source if forecast is not None else None,
        forecast_fetched_at=ensure_aware_utc(forecast.fetched_at) if forecast is not None else None,
    )


def demand_day(
    records: Sequence[WeatherForecast], *, current_day: date, source_priority: Sequence[str] | None
) -> date | None:
    """The day the irrigation demand takes its weather from: the site's local day, else the nearest one.

    Only days that carry a forecast-kind record compete for "nearest" while any exists, so a
    rain-only measurement on another day never wins over a real forecast (acceptance-3: a site
    whose measurement carries no temperature keeps its demand).
    """
    eligible = _eligible(records, source_priority)
    pool = [record for record in eligible if record.data_kind != "observed"] or eligible
    if not pool:
        return None
    if any(record.forecast_date == current_day for record in pool):
        return current_day
    return min(pool, key=lambda record: abs((record.forecast_date - current_day).days)).forecast_date
