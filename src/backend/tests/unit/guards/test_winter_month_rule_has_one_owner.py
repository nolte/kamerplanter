"""The calendar winter has ONE owner; every consumer agrees with it (#3193).

REQ-022 §1 defines the winter watering period as November–February (north) and
May–August (south). ``season_state_engine`` owned that rule correctly, while the
care reminder engine and the watering forecast engine each kept their own month
literal (December–February / June–August), so November and May were treated as
summer. This guard measures each consumer through the path production takes —
the interval it actually computes, not a helper it might stop calling — over all
12 months x both hemispheres, and compares it with the owner. A future copy with
a different month set fails here.

Pure engine calls, no I/O.
"""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import pytest

from app.common.enums import ReminderType
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.season_state_engine import calendar_winter_months, is_calendar_winter
from app.domain.engines.watering_forecast_engine import WateringForecastEngine
from app.domain.models.care_reminder import CareProfile
from app.domain.models.species import SeasonalWateringAdjustment, WateringGuide

BASE_INTERVAL = 10
MULTIPLIER = 2.0

MONTH_HEMISPHERE = [
    pytest.param(month, hemisphere, id=f"{hemisphere}-{month:02d}")
    for hemisphere in ("north", "south")
    for month in range(1, 13)
]


def _profile() -> CareProfile:
    return CareProfile(
        watering_interval_days=BASE_INTERVAL,
        winter_watering_multiplier=MULTIPLIER,
        plant_key="plant-1",
    )


def test_owner_states_the_req022_winter() -> None:
    """The owner itself carries the REQ-022 months (Nov–Feb north, May–Aug south)."""
    assert calendar_winter_months("north") == frozenset({11, 12, 1, 2})
    assert calendar_winter_months("south") == frozenset({5, 6, 7, 8})
    # Unknown hemisphere keeps the historical fallback: anything not "south" is north.
    assert calendar_winter_months("unknown") == calendar_winter_months("north")


@pytest.mark.parametrize(("month", "hemisphere"), MONTH_HEMISPHERE)
def test_care_and_forecast_engines_agree_with_the_owner(month: int, hemisphere: str) -> None:
    """Care reminders, watering forecast and the season owner decide winter alike."""
    expected_winter = is_calendar_winter(month, hemisphere)
    season_day = date(2026, month, 15)

    with patch("app.domain.engines.care_reminder_engine.today_utc", return_value=season_day):
        care_interval = CareReminderEngine()._get_interval_days(
            _profile(), ReminderType.WATERING, hemisphere=hemisphere
        )
    forecast_interval = WateringForecastEngine._interval_for_date(_profile(), season_day, hemisphere)

    care_winter = care_interval != BASE_INTERVAL
    forecast_winter = forecast_interval != BASE_INTERVAL

    assert (care_winter, forecast_winter) == (expected_winter, expected_winter), (
        f"month {month} ({hemisphere}): owner says winter={expected_winter}, "
        f"care engine winter={care_winter}, forecast engine winter={forecast_winter}"
    )


@pytest.mark.parametrize("month", range(1, 13))
def test_watering_guide_winter_adjustment_follows_the_owner(month: int) -> None:
    """``_find_winter_adjustment`` selects an adjustment iff it covers a northern winter month."""
    adjustment = SeasonalWateringAdjustment(months=[month], interval_days=14)
    guide = WateringGuide(interval_days=7, seasonal_adjustments=[adjustment])

    found = CareReminderEngine._find_winter_adjustment(guide)

    assert (found is not None) == is_calendar_winter(month, "north")
