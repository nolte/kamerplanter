"""#3433 — phase bars and watering preview of the calendar follow the species' phase sequence.

The driver double answers the two plant queries with rows of the shape their AQL projects; the repository's mapping,
the service and the engine are the real ones. The AQL runs in ``tests/integration/test_sequence_phase_readers.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.datetimes import today_utc
from app.common.enums import CalendarEventCategory
from app.data_access.arango.calendar_source_repository import ArangoCalendarSourceRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.domain.engines.calendar_aggregation_engine import CalendarAggregationEngine
from app.domain.models.calendar import CalendarEvent, CalendarEventsQuery
from app.domain.services.calendar_service import CalendarService

TENANT = "tenant1"


def _entry(key: str, name: str, order: int, days: int, **extra: Any) -> dict[str, Any]:
    return {
        "_key": key,
        "name": name,
        "sequence_order": order,
        "override_duration_days": None,
        "definition_duration_days": days,
        "allows_harvest": False,
        "is_off_path": False,
        "watering_interval_days": None,
        **extra,
    }


#: Rocket on ``annual_harvest``: its own 14 days of ``vegetative`` over the 30 of the shared entry.
_ENTRIES = [
    _entry("e1", "vegetative", 1, 45, override_duration_days=30, watering_interval_days=2),
    _entry("e2", "ripening", 2, 30, allows_harvest=True, watering_interval_days=5),
    _entry("e3", "bolting", 3, 21, is_off_path=True, watering_interval_days=1),
]
_OVERRIDES = {"vegetative": {"duration_days": 14}}
#: The old growth phases of the same species, which nothing may show any more.
_OLD = [{"_key": "gp1", "name": "flowering", "typical_duration_days": 63, "watering_interval_days": 9}]


def _row(phase_key: str, histories: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {
        "plant_key": "p1",
        "instance_id": "P1",
        "plant_name": "Rucola",
        "current_phase": next(e["name"] for e in _ENTRIES if e["_key"] == phase_key),
        "current_phase_key": phase_key,
        "growth_phases": _OLD,
        "sequence_phases": _ENTRIES,
        "phase_overrides": _OVERRIDES,
        "phase_histories": histories,
        **extra,
    }


def _history(key: str, entered: date, exited: date | None = None) -> dict[str, Any]:
    def at(day: date) -> str:
        return datetime(day.year, day.month, day.day, tzinfo=UTC).isoformat()

    name = next(e["name"] for e in _ENTRIES if e["_key"] == key)
    return {
        "_key": f"h-{key}",
        "phase_key": key,
        "phase_name": name,
        "entered_at": at(entered),
        "exited_at": at(exited) if exited else None,
    }


def _events(*, timeline: list[dict] | None = None, forecast: list[dict] | None = None) -> list[CalendarEvent]:
    db = MagicMock()
    db.aql.execute.side_effect = [iter([]), iter(timeline or []), iter([]), iter([]), iter(forecast or [])]
    service = CalendarService(MagicMock(), CalendarAggregationEngine(), ArangoCalendarSourceRepository(db))
    today = today_utc()
    events = service.get_events(
        CalendarEventsQuery(
            start_date=today - timedelta(days=60), end_date=today + timedelta(days=60), tenant_key=TENANT
        )
    )
    # One statement per source, however many plants or phases there are.
    assert db.aql.execute.call_count == 5
    return events


def _bars(row: dict[str, Any]) -> list[tuple[str, str, date, date]]:
    return [
        (e.metadata["phase_name"], e.metadata["status"], e.start.date(), e.end.date())
        for e in _events(timeline=[row])
        if e.start and e.end
    ]


def test_the_bars_are_the_sequences_phases_with_the_species_own_durations() -> None:
    today = today_utc()
    entered = today - timedelta(days=4)
    ripe = entered + timedelta(days=14)
    assert _bars(_row("e1", [_history("e1", entered)])) == [
        ("vegetative", "current", entered, ripe),
        ("ripening", "projected", ripe, ripe + timedelta(days=30)),
    ]


def test_a_bolted_plant_shows_the_bolting_and_no_phase_ahead() -> None:
    today = today_utc()
    entered, bolted = today - timedelta(days=20), today - timedelta(days=5)
    assert _bars(_row("e3", [_history("e1", entered, bolted), _history("e3", bolted)])) == [
        ("vegetative", "completed", entered, bolted),
        ("bolting", "current", bolted, bolted + timedelta(days=21)),
    ]


def test_a_species_without_a_sequence_keeps_its_growth_phases() -> None:
    entered = today_utc() - timedelta(days=4)
    row = {
        **_row("e1", []),
        "current_phase": "flowering",
        "current_phase_key": "gp1",
        "sequence_phases": [],
        "phase_overrides": None,
        "phase_histories": [{**_history("e1", entered), "phase_key": "gp1", "phase_name": "flowering"}],
    }
    assert _bars(row) == [("flowering", "current", entered, entered + timedelta(days=63))]


def test_the_watering_preview_takes_the_interval_of_the_phase_the_plant_will_be_in() -> None:
    today = today_utc()
    row = _row(
        "e1",
        [_history("e1", today - timedelta(days=4))],
        care_profile={
            "plant_key": "p1",
            "watering_interval_days": 11,
            "watering_interval_source": "template",
            "winter_watering_multiplier": 1.0,
        },
        last_watering=datetime(today.year, today.month, today.day, tzinfo=UTC).isoformat(),
        planted_on=(today - timedelta(days=10)).isoformat(),
    )
    days = [
        (e.start.date() - today).days
        for e in _events(forecast=[row])
        if e.start and e.category == CalendarEventCategory.WATERING_FORECAST
    ]
    gaps = {day: after - day for day, after in zip(days, days[1:], strict=False)}
    assert days, "the plant has a care profile, so a preview is due"
    assert {gap for day, gap in gaps.items() if day <= 6} == {2}
    assert {gap for day, gap in gaps.items() if 12 <= day <= 30} == {5}


def test_the_phase_name_of_a_label_or_an_ai_question_is_found_for_a_sequence_entry() -> None:
    """``resolve_phase_name`` serves the printed plant card and the diagnosis context."""
    stored = {
        "phase_sequence_entries": {"e1": {"_key": "e1", "phase_definition_key": "d1"}},
        "phase_definitions": {"d1": {"_key": "d1", "name": "vegetative"}},
        "growth_phases": {"gp1": {"_key": "gp1", "name": "flowering"}},
    }
    db = MagicMock()
    db.collection.side_effect = lambda name: MagicMock(get=lambda key: stored.get(name, {}).get(key))
    repo = ArangoPlantInstanceRepository(db)
    assert [repo.resolve_phase_name(key) for key in ("e1", "gp1", "gone", "")] == ["vegetative", "flowering", "", ""]


def test_the_watering_preview_names_no_day_of_a_plant_in_dry_storage() -> None:
    """#3446 — the preview follows the reminders: no watering while the phase silences it, again afterwards."""
    today = today_utc()
    stored_since = today - timedelta(days=5)
    row = _row(
        "e1",
        [{**_history("e1", stored_since), "phase_name": "dry_storage"}],
        current_phase="dry_storage",
        sequence_phases=[
            _entry("e1", "dry_storage", 1, 20, watering_interval_days=3),
            _entry("e2", "sprouting", 2, 21, watering_interval_days=3),
        ],
        phase_overrides=None,
        care_profile={"_key": "cp", "plant_key": "p1", "winter_watering_multiplier": 1.0},
        last_watering=datetime.combine(stored_since, datetime.min.time(), tzinfo=UTC).isoformat(),
    )

    days = [e.start.date() for e in _events(forecast=[row]) if e.category == CalendarEventCategory.WATERING_FORECAST]

    assert days
    assert min(days) > stored_since + timedelta(days=20)


def test_the_watering_preview_is_empty_for_a_plant_in_dry_storage_without_dated_phases() -> None:
    row = _row(
        "e1",
        [],
        current_phase="dry_storage",
        sequence_phases=[],
        growth_phases=[],
        care_profile={"_key": "cp", "plant_key": "p1"},
    )

    assert _events(forecast=[row]) == []


def test_a_storage_longer_than_usual_keeps_the_watering_preview_empty() -> None:
    since = today_utc() - timedelta(days=50)
    row = _row(
        "e1",
        [{**_history("e1", since), "phase_name": "dry_storage"}],
        current_phase="dry_storage",
        sequence_phases=[_entry("e1", "dry_storage", 1, 20), _entry("e2", "sprouting", 2, 21)],
        phase_overrides=None,
        care_profile={"_key": "cp", "plant_key": "p1"},
        last_watering=datetime.combine(since, datetime.min.time(), tzinfo=UTC).isoformat(),
    )

    assert not [e for e in _events(forecast=[row]) if e.category == CalendarEventCategory.WATERING_FORECAST]


@pytest.mark.parametrize(
    ("winter_care", "first_day"),
    [
        ({}, 3),
        ({"dormancy_care_mode": True}, 3),
        ({"dormancy_care_mode": True, "dormancy_watering": "minimal"}, 38),
        ({"dormancy_care_mode": True, "dormancy_watering": "reduced"}, 4),
        ({"dormancy_care_mode": True, "dormancy_watering": "none"}, None),
    ],
    ids=["no winter care", "no setting", "minimal", "reduced", "none"],
)
def test_the_watering_preview_of_a_dormant_plant_follows_its_winter_care(
    winter_care: dict[str, Any], first_day: int | None
) -> None:
    """The first previewed day is the day the reminder is due; ``none`` previews nothing while the plant is dormant."""
    since = today_utc()
    row = _row(
        "e1",
        [{**_history("e1", since), "phase_name": "dormancy"}],
        current_phase="dormancy",
        sequence_phases=[
            _entry("e1", "dormancy", 1, 50, watering_interval_days=3),
            _entry("e2", "sprouting", 2, 21, watering_interval_days=3),
        ],
        phase_overrides=None,
        care_profile={"_key": "cp", "plant_key": "p1", "winter_watering_multiplier": 1.0, **winter_care},
        last_watering=datetime.combine(since, datetime.min.time(), tzinfo=UTC).isoformat(),
    )

    days = [e.start.date() for e in _events(forecast=[row]) if e.category == CalendarEventCategory.WATERING_FORECAST]

    if first_day is None:
        assert days and min(days) >= since + timedelta(days=50)
    else:
        assert min(days) == since + timedelta(days=first_day)


def _no_watering_preview(*phases: tuple[str, int]) -> list[int]:
    """Days from today the preview names for a plant that enters the first phase today, winter care saying ``none``."""
    since = today_utc()
    row = _row(
        "e1",
        [{**_history("e1", since), "phase_name": phases[0][0]}],
        current_phase=phases[0][0],
        sequence_phases=[
            _entry(f"e{number}", name, number, days, watering_interval_days=3)
            for number, (name, days) in enumerate(phases, start=1)
        ],
        phase_overrides=None,
        care_profile={
            "_key": "cp",
            "plant_key": "p1",
            "winter_watering_multiplier": 1.0,
            "dormancy_care_mode": True,
            "dormancy_watering": "none",
        },
        last_watering=datetime.combine(since, datetime.min.time(), tzinfo=UTC).isoformat(),
    )
    events = _events(forecast=[row])
    return [(e.start.date() - since).days for e in events if e.category == CalendarEventCategory.WATERING_FORECAST]


def test_the_winter_care_of_today_does_not_dry_out_the_summer_rest_in_the_preview() -> None:
    days = _no_watering_preview(("winter_rest", 10), ("vegetative", 10), ("summer_rest", 30))

    assert min(days) >= 10
    assert [day for day in days if 20 <= day < 50]


def test_the_rest_that_follows_under_winter_care_stays_dry_in_the_preview() -> None:
    days = _no_watering_preview(("senescence", 10), ("winter_rest", 20), ("vegetative", 30))

    assert min(days) >= 30


# ── #3465: the preview uses the interval the reminder uses ───────────────────


def _previewed(row: dict[str, Any]) -> tuple[list[int], set[int]]:
    """Days from today the preview names, and the interval it states."""
    events = [e for e in _events(forecast=[row]) if e.category == CalendarEventCategory.WATERING_FORECAST]
    return [(e.start.date() - today_utc()).days for e in events], {e.metadata["interval_days"] for e in events}


def _forecast_row(entered: date, **extra: Any) -> dict[str, Any]:
    row = _row(
        "e1",
        [{**_history("e1", entered), "phase_name": "active_growth"}],
        current_phase="active_growth",
        sequence_phases=[_entry("e1", "active_growth", 1, 180, watering_interval_days=5)],
        phase_overrides=None,
        last_watering=datetime.combine(today_utc(), datetime.min.time(), tzinfo=UTC).isoformat(),
        care_profile={
            "_key": "cp",
            "plant_key": "p1",
            "winter_watering_multiplier": 1.0,
            "watering_interval_source": "template",
        },
    )
    growth_phases = [{"_key": "gp1", "name": "vegetative", "watering_interval_days": 17}]
    return row | {"growth_phases": growth_phases} | extra


def test_the_preview_uses_the_species_interval_before_the_shared_phase() -> None:
    assert _previewed(_forecast_row(today_utc())) == ([17, 34, 51], {17})


def test_the_preview_uses_the_interval_the_user_set() -> None:
    row = _forecast_row(today_utc())
    row["care_profile"] |= {"watering_interval_days": 25, "watering_interval_source": "user"}
    assert _previewed(row) == ([25, 50], {25})


def test_a_phase_that_outlasts_its_duration_keeps_its_interval_in_the_preview() -> None:
    row = _forecast_row(today_utc() - timedelta(days=200), growth_phases=[])
    row["care_profile"]["watering_interval_days"] = 7
    days, stated = _previewed(row)
    assert days[:3] == [5, 10, 15]
    assert stated == {5}


def test_the_preview_uses_the_watering_guide_before_the_shared_phase() -> None:
    """#3465 — a species without growth phases of its own states its interval in the guide alone."""
    assert _previewed(_forecast_row(today_utc(), growth_phases=[], watering_guide_days=9))[1] == {9}


def test_the_preview_of_a_cactus_without_a_value_keeps_its_template() -> None:
    row = _forecast_row(today_utc(), growth_phases=[])
    row["care_profile"] |= {"care_style": "cactus", "watering_interval_days": 21}
    assert _previewed(row) == ([21, 42], {21})
