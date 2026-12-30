"""#3426 — the Art. 15 bundle says what was done with a notification, and names its task and plant only."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.domain.engines.data_export_engine import DataExportEngine

SOURCE = next(s for s in DataExportEngine.USER_DATA_MANIFEST if s.collection == "notifications")


def _exported(row: dict[str, Any]) -> dict[str, Any]:
    bundle = DataExportEngine().build_bundle(
        "u1", datetime(2026, 12, 30, tzinfo=UTC), [(SOURCE, [row])], controller_name="c", controller_email="c@x.org"
    )
    record: dict[str, Any] = bundle["sections"][0]["records"][0]
    return record


def test_the_action_and_its_time_are_read_from_the_database() -> None:
    assert {"acted_at", "acted_action_id", "data"} <= set(SOURCE.fields)


def test_a_care_notification_names_its_task_and_plant_and_nothing_else_of_its_payload() -> None:
    data = {"task_key": "t1", "plant_key": "p1", "reminder_type": "watering", "action_url": "/pflege", "due_date": "x"}
    row = {"title": "Monstera", "acted_at": "2026-12-01T08:00:00Z", "acted_action_id": "confirm", "data": data}

    assert _exported(row) == {**row, "data": {"task_key": "t1", "plant_key": "p1"}}
    assert row["data"] is data and len(data) == 5, "the collected row is not changed"


@pytest.mark.parametrize(
    ("data", "exported"),
    [
        (
            {"task_key": "t1", "entity_key": "p1", "entity_type": "plant_instance"},
            {"task_key": "t1", "plant_key": "p1"},
        ),
        ({"task_key": "t1", "entity_key": "tank1", "entity_type": "tank"}, {"task_key": "t1"}),
        ({"task_key": None, "plant_key": ""}, {}),
        ({"site_key": "s1", "min_temp": -2.0, "task_key": {"nested": "x"}}, {}),
        (None, {}),
        ("legacy text", {}),
    ],
)
def test_the_references_of_other_payloads(data: object, exported: dict[str, str]) -> None:
    assert _exported({"data": data})["data"] == exported
