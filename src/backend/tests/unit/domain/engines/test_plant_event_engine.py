"""REQ-055 §11.2, F-25 — how one source document reads as an event.

The table over every source, with its real writer and database, is ``tests/integration/test_plant_event_sources.py``;
here are the cases that need no database.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.common.source_changes import SourceAction, SourceChange
from app.domain.engines.plant_event_engine import PlantEventEngine, fold_changes
from app.domain.models.plant_event import EventPlan

NOW = datetime(2026, 6, 1, tzinfo=UTC)
AT = "2026-05-04T09:30:00+00:00"


def _plan(*changes: SourceChange, documents: dict[tuple[str, str], dict[str, Any]] | None = None) -> EventPlan:
    return PlantEventEngine().plan(fold_changes(changes), documents or {}, now=NOW)


def _created(collection: str, **document: Any) -> SourceChange:
    return SourceChange(collection, "k", SourceAction.CREATED, {"_key": "k", "tenant_key": "t", **document})


def _edited(collection: str, before: dict[str, Any], after: dict[str, Any]) -> SourceChange:
    rows = [{"_key": "k", "tenant_key": "t", **row} for row in (after, before)]
    return SourceChange(collection, "k", SourceAction.EDITED, *rows)


@pytest.mark.parametrize(
    ("reason", "origin", "actor"),
    [
        ("manual", "user", "unknown"),
        ("auto_time_based", "system", "system"),
        ("season_change", "system", "system"),
        ("weil sie groß ist", "unknown", "unknown"),
        ("", "unknown", "unknown"),
    ],
)
def test_who_changed_a_phase_is_stated_or_unknown_never_guessed(reason: str, origin: str, actor: str) -> None:
    change = _created(
        "phase_histories", plant_instance_key="p", phase_name="vegetative", entered_at=AT, transition_reason=reason
    )
    (draft,) = _plan(change).drafts
    assert (draft.origin, draft.actor.kind, draft.actor.user_key) == (origin, actor, None)


@pytest.mark.parametrize("reason", ["initial", "initial_actual_state", "clonal_pup", "detach_from_run"])
def test_where_a_plant_begins_is_no_phase_change(reason: str) -> None:
    change = _created(
        "phase_histories", plant_instance_key="p", phase_name="seedling", entered_at=AT, transition_reason=reason
    )
    assert _plan(change).is_empty()


def test_a_source_without_a_readable_time_happened_when_it_was_stored() -> None:
    (stored,) = _plan(_created("feeding_events", plant_key="p", timestamp="gestern", created_at=AT)).drafts
    (undated,) = _plan(_created("feeding_events", plant_key="p")).drafts
    assert (stored.occurred_at.isoformat(), undated.occurred_at) == (AT, NOW)


def test_the_time_of_the_event_is_the_time_of_the_action_in_utc() -> None:
    (draft,) = _plan(_created("feeding_events", plant_key="p", timestamp="2026-05-04T11:30:00+02:00")).drafts
    assert draft.occurred_at == datetime(2026, 5, 4, 9, 30, tzinfo=UTC)


def test_a_write_that_changes_only_bookkeeping_is_no_edit() -> None:
    row = {"plant_key": "p", "timestamp": AT}
    assert _plan(_edited("feeding_events", {**row, "updated_at": "a"}, {**row, "updated_at": "b"})).is_empty()
    (draft,) = _plan(_edited("feeding_events", row, {**row, "volume_applied_liters": 2})).drafts
    assert draft.is_edit


def test_changes_of_one_document_in_one_action_are_one_event() -> None:
    row = {"plant_key": "p", "timestamp": AT}
    created, edited = _created("feeding_events", **row), _edited("feeding_events", row, {**row, "runoff_ec": 2.0})
    (draft,) = _plan(created, edited).drafts
    assert not draft.is_edit, "stored and completed in the same action: version 1"
    gone = SourceChange("feeding_events", "k", SourceAction.DELETED)
    assert _plan(created, gone).drafts == []


def test_no_text_of_a_source_reaches_a_draft() -> None:
    text = {name: "geheim" for name in ("title", "text", "notes", "summary", "description", "reason")}
    changes = [
        _created("plant_diary_entries", plant_key="p", entry_type="note", created_at=AT, tags=["geheim"], **text),
        _created("inspections", plant_key="p", inspected_at=AT, detected_pest_keys=["x"], symptoms=["geheim"], **text),
        _created("harvest_batches", plant_key="p", harvest_date=AT, batch_id="geheim", **text),
        _created("watering_logs", plant_keys=["p"], logged_at=AT, **text),
    ]
    drafts = [draft for change in changes for draft in _plan(change).drafts]
    assert len(drafts) == len(changes)
    assert "geheim" not in str([draft.model_dump() for draft in drafts])
