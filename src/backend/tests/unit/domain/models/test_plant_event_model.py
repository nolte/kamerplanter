"""REQ-055 PS-EVT-010/-014, F-25 acceptance-4 — an event has a known type, and every payload field a class."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.common.enums import EventOrigin, PlantEventType
from app.domain.models.plant_event import PAYLOAD_MODELS, FieldClass, PlantEvent


def _event(**fields: Any) -> PlantEvent:
    now = "2026-05-04T09:30:00Z"
    data = {
        "tenant_key": "t",
        "plant_instance_key": "p",
        "event_type": "watered",
        "occurred_at": now,
        "recorded_at": now,
        "origin": "user",
        "actor": {"kind": "user", "user_key": "u"},
        "source_ref": {"collection": "watering_logs", "key": "w"},
    }
    return PlantEvent(**(data | fields))


def test_every_type_has_a_payload_model() -> None:
    assert PAYLOAD_MODELS.keys() == set(PlantEventType)


@pytest.mark.parametrize("kind", PlantEventType)
def test_every_field_of_every_type_has_a_class(kind: PlantEventType) -> None:
    model = PAYLOAD_MODELS[kind]
    assert model.FIELD_CLASSES.keys() == model.model_fields.keys()
    assert set(model.FIELD_CLASSES.values()) <= set(FieldClass)


def test_the_later_types_of_the_specification_are_not_accepted_yet() -> None:
    later = {"identity_created", "digest", "sensor_threshold", "weather_event", "germinated", "flowering_started"}
    assert later.isdisjoint(set(PlantEventType))


@pytest.mark.parametrize("kind", ["germinated", "digest", "anything", ""])
def test_an_unknown_type_is_refused(kind: str) -> None:
    with pytest.raises(ValidationError):
        _event(event_type=kind)


def test_a_payload_field_the_type_does_not_have_is_refused() -> None:
    assert _event(payload={"total_volume_liters": 2.0}).payload == {"total_volume_liters": 2.0}
    with pytest.raises(ValidationError):
        _event(payload={"notes": "free text"})


@pytest.mark.parametrize("missing", ["tenant_key", "plant_instance_key"])
def test_an_event_names_its_tenant_and_its_plant(missing: str) -> None:
    with pytest.raises(ValidationError):
        _event(**{missing: ""})


@pytest.mark.parametrize("origin", list(EventOrigin))
@pytest.mark.parametrize("recovered", [True, False])
def test_an_event_told_after_the_fact_never_posts(origin: EventOrigin, recovered: bool) -> None:
    """PS-SOC-023, F-26 acceptance-5 (operator decision 2026-11-17): never, not even as a draft."""
    event = _event(origin=origin, recovered_by_reconcile=recovered)
    assert event.never_posts is (recovered or origin in ("backfill", "import"))
