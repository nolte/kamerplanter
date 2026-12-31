"""The "Sow now" filter of the species list and the sowing calendar follow one frost rule (REQ-015-A §3.2, #3467).

The filter runs in the browser (``src/frontend/src/utils/frostRule.ts``) and repeats the rule and the assumed dates of
``sowing_calendar_engine.py``. Both sides are held against ``src/frontend/src/contracts/sowing-frost-rule.json``; the
frontend half is ``src/frontend/src/test/contracts/sowingFrostRule.contract.test.ts``. It lives here because this
directory runs on every pull request, also on one that changes only the frontend.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.domain.engines.sowing_calendar_engine import (
    DEFAULT_EISHEILIGE,
    DEFAULT_LAST_FROST,
    DEFAULT_LAST_FROST_PROTECTED,
    FrostConfig,
    SowingCalendarEngine,
    SpeciesData,
)

_CONTRACT = json.loads(
    (Path(__file__).resolve().parents[4] / "frontend" / "src" / "contracts" / "sowing-frost-rule.json").read_text(
        encoding="utf-8"
    )
)


def test_the_assumed_dates_are_the_shared_ones() -> None:
    assert _CONTRACT["assumed"] == {
        "last_frost": f"{DEFAULT_LAST_FROST:%m-%d}",
        "last_frost_protected": f"{DEFAULT_LAST_FROST_PROTECTED:%m-%d}",
        "eisheilige": f"{DEFAULT_EISHEILIGE:%m-%d}",
    }


@pytest.mark.parametrize("case", _CONTRACT["cases"], ids=lambda case: case["id"])
def test_the_calendar_draws_a_planting_bar_where_the_filter_says_sow_now(case: dict[str, Any]) -> None:
    day = date.fromisoformat(case["date"])
    species = SpeciesData(
        key="sp",
        scientific_name="Testus communis",
        frost_sensitivity=case["frost_sensitivity"],
        sowing_outdoor_after_last_frost_days=case["offset_days"],
        direct_sow_months=case["months"],
    )

    bars = SowingCalendarEngine().calculate_bars(species, FrostConfig(), day.year)

    planted = any(bar.phase == "outdoor_planting" and bar.start_date <= day <= bar.end_date for bar in bars)
    assert planted is case["sowable"]
