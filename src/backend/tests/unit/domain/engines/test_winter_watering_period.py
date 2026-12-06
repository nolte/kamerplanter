"""Winter watering period follows REQ-022 (#3193).

REQ-022 §1 defines the winter watering period as November–February in the
northern and May–August in the southern hemisphere. The care reminder engine and
the watering forecast engine used December–February / June–August, so November
(north) and May (south) were watered at the summer rhythm. These tests pin the
four boundary months through the real consumer paths: the care engine's
``calculate_due_date`` (which reads ``today_utc``) and the forecast engine's
``generate_forecast``. No I/O — pure engine calls.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest

from app.common.enums import ConfirmAction, ReminderType
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.engines.watering_forecast_engine import WateringForecastEngine
from app.domain.models.care_reminder import CareConfirmation, CareProfile

BASE_INTERVAL = 10
MULTIPLIER = 2.0
WINTER_INTERVAL = 20

BOUNDARY_CASES = [
    pytest.param(date(2026, 11, 15), "north", WINTER_INTERVAL, id="north-november-is-winter"),
    pytest.param(date(2026, 3, 15), "north", BASE_INTERVAL, id="north-march-is-not-winter"),
    pytest.param(date(2026, 5, 15), "south", WINTER_INTERVAL, id="south-may-is-winter"),
    pytest.param(date(2026, 9, 15), "south", BASE_INTERVAL, id="south-september-is-not-winter"),
]


def _profile() -> CareProfile:
    return CareProfile(
        watering_interval_days=BASE_INTERVAL,
        winter_watering_multiplier=MULTIPLIER,
        plant_key="plant-1",
    )


@pytest.mark.parametrize(("season_day", "hemisphere", "expected_interval"), BOUNDARY_CASES)
def test_care_engine_watering_interval_follows_the_req022_winter(
    season_day: date, hemisphere: str, expected_interval: int
) -> None:
    """The due date is ``last + base x multiplier`` exactly in REQ-022 winter months."""
    engine = CareReminderEngine()
    confirmed_at = datetime(season_day.year, season_day.month, 1, tzinfo=UTC)
    last = CareConfirmation(
        plant_key="plant-1",
        care_profile_key="prof-1",
        reminder_type=ReminderType.WATERING,
        action=ConfirmAction.CONFIRMED,
        confirmed_at=confirmed_at,
    )

    with patch("app.domain.engines.care_reminder_engine.today_utc", return_value=season_day):
        due = engine.calculate_due_date(_profile(), ReminderType.WATERING, last, hemisphere=hemisphere)

    assert (due - confirmed_at.date()).days == expected_interval


@pytest.mark.parametrize(("season_day", "hemisphere", "expected_interval"), BOUNDARY_CASES)
def test_forecast_engine_interval_follows_the_req022_winter(
    season_day: date, hemisphere: str, expected_interval: int
) -> None:
    """The forecast's first projected date lies ``interval`` days after the last watering.

    Driven through ``generate_forecast`` — the public path that hands
    ``hemisphere`` down to the interval — so a broken hand-down fails here too.
    """
    dates = WateringForecastEngine().generate_forecast(
        _profile(),
        last_watering_date=season_day,
        forecast_start=season_day,
        forecast_end=date(season_day.year + 1, season_day.month, 1),
        hemisphere=hemisphere,
    )

    assert (dates[0] - season_day).days == expected_interval
