"""The calendar winter has ONE owner; every consumer agrees with it (#3193).

REQ-022 §1 defines the winter watering period as November–February (north) and
May–August (south). ``season_state_engine`` owned that rule correctly, while the
care reminder engine and the watering forecast engine each kept their own month
literal (December–February / June–August), so November and May were treated as
summer. This guard measures each consumer through the path production takes —
the interval it actually computes, not a helper it might stop calling — over all
12 months x both hemispheres, and compares it with the owner. That pins the two
known consumers; a NEW consumer that writes its own ``month in (12, 1, 2)`` in
another module would not be called here, so the class is closed structurally as
well: no comparison of a month against a winter-month literal may appear in
``app/`` outside the owner (parse tree, not source text — comments are no nodes).

Pure engine calls, no I/O.
"""

from __future__ import annotations

import ast
from datetime import date
from pathlib import Path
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


APP_DIR = Path(__file__).resolve().parents[3] / "app"
OWNER = APP_DIR / "domain" / "engines" / "season_state_engine.py"
#: Every month set a winter rule has been written with in this repository — the
#: REQ-022 sets and the Dec–Feb / Jun–Aug sets #3193 removed.
WINTER_MONTH_SETS = frozenset(
    {frozenset({12, 1, 2}), frozenset({6, 7, 8}), frozenset({11, 12, 1, 2}), frozenset({5, 6, 7, 8})}
)


def _int_literal_set(node: ast.expr) -> frozenset[int] | None:
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)) and node.elts:
        values = [elt.value for elt in node.elts if isinstance(elt, ast.Constant)]
        if len(values) == len(node.elts) and all(type(value) is int for value in values):
            return frozenset(values)
    return None


def _winter_literal_lines(path: Path) -> list[int]:
    """Line numbers of every ``x in <winter-month literal>`` comparison in *path*."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Compare)
        and any(
            isinstance(op, (ast.In, ast.NotIn)) and _int_literal_set(comparator) in WINTER_MONTH_SETS
            for op, comparator in zip(node.ops, node.comparators, strict=True)
        )
    ]


def test_no_module_besides_the_owner_compares_months_with_a_winter_literal() -> None:
    """A fourth copy of the winter rule — ``month in (12, 1, 2)`` anywhere in ``app/`` — fails here."""
    hits = [
        f"{path.relative_to(APP_DIR.parent)}:{line}"
        for path in sorted(APP_DIR.rglob("*.py"))
        if path != OWNER and "migrations" not in path.parts
        for line in _winter_literal_lines(path)
    ]
    assert not hits, (
        "winter-month literal compared outside season_state_engine — use is_calendar_winter(): " + ", ".join(hits)
    )


def test_the_structural_scan_sees_the_shape_it_refuses(tmp_path: Path) -> None:
    """The scan reports the #3193 shapes, so an empty result above is a measurement, not blindness."""
    sample = tmp_path / "sample.py"
    sample.write_text(
        "# month in (12, 1, 2) in a comment is no node\n"
        "def f(month, h):\n"
        "    return month in (6, 7, 8) if h == 'south' else month in (12, 1, 2)\n"
        "def g(adj):\n"
        "    return {11, 12, 1, 2} & set(adj)\n"
        "WINDOW = [5, 6, 7, 8]\n",
        encoding="utf-8",
    )
    assert _winter_literal_lines(sample) == [3, 3]
