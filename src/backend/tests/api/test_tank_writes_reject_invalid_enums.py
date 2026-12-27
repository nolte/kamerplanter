"""#3396 — an invalid tank write answers 422, not 500.

The request schemas typed their enum fields as ``str`` and the handlers built
the domain model from them. A value the model rejects raised
``pydantic.ValidationError`` inside the handler, which no handler maps, so the
client got ``INTERNAL_ERROR``. The schemas now carry the enums and the
adjustment rule themselves.

The routes run for real with only the service doubled; a 422 can therefore
only come from request validation, and the positive controls prove each route
reaches its service for a valid body.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.tanks.tenant_router import router as tank_router
from app.common.auth import get_current_tenant
from app.common.dependencies import get_tank_service
from app.common.enums import TenantRole
from app.domain.models.tenant_context import TenantContext

SLUG = "anna"
_BASE = f"/api/v1/t/{SLUG}/tanks"


@pytest.fixture
def service() -> MagicMock:
    return MagicMock()


@pytest.fixture
def client(service: MagicMock) -> TestClient:
    app = FastAPI()
    app.include_router(tank_router, prefix=f"/api/v1/t/{SLUG}")
    ctx = TenantContext(tenant_key="tenant_anna", tenant_slug=SLUG, user_key="u", role=TenantRole.LEAD)
    app.dependency_overrides[get_current_tenant] = lambda: ctx
    app.dependency_overrides[get_tank_service] = lambda: service
    return TestClient(app, raise_server_exceptions=True)


@pytest.mark.parametrize(
    ("path", "body", "field"),
    [
        pytest.param("/t1/fills", {"fill_type": "refill", "volume_liters": 5}, "fill_type", id="unknown_fill_type"),
        pytest.param(
            "/t1/fills",
            {"fill_type": "top_up", "volume_liters": 5, "water_source": "river"},
            "water_source",
            id="unknown_water_source",
        ),
        pytest.param(
            "", {"name": "T", "tank_type": "bathtub", "volume_liters": 5}, "tank_type", id="unknown_tank_type"
        ),
        pytest.param(
            "",
            {"name": "T", "tank_type": "nutrient", "volume_liters": 5, "material": "wood"},
            "material",
            id="unknown_material",
        ),
        pytest.param("/t1/maintenance", {"maintenance_type": "polish"}, "maintenance_type", id="unknown_log_type"),
        pytest.param(
            "/t1/schedules",
            {"maintenance_type": "polish", "interval_days": 7},
            "maintenance_type",
            id="unknown_schedule_type",
        ),
        pytest.param(
            "/t1/schedules",
            {"maintenance_type": "water_change", "interval_days": 7, "priority": "urgent"},
            "priority",
            id="unknown_priority",
        ),
    ],
)
def test_an_unknown_enum_value_is_a_422_that_names_the_field(
    client: TestClient, service: MagicMock, path: str, body: dict, field: str
) -> None:
    response = client.post(f"{_BASE}{path}", json=body)

    assert response.status_code == 422, response.text
    assert [error["loc"][-1] for error in response.json()["detail"]] == [field]
    assert service.method_calls == []


def test_an_adjustment_without_a_target_is_a_422(client: TestClient, service: MagicMock) -> None:
    response = client.post(f"{_BASE}/t1/fills", json={"fill_type": "adjustment", "volume_liters": 5})

    assert response.status_code == 422, response.text
    assert "target_ec_ms or target_ph" in response.json()["detail"][0]["msg"]
    assert service.method_calls == []


@pytest.mark.parametrize("target", [{"target_ec_ms": 1.4}, {"target_ph": 5.9}])
def test_an_adjustment_with_one_target_reaches_the_service(
    client: TestClient, service: MagicMock, target: dict
) -> None:
    service.record_fill_event.side_effect = lambda key, event, tenant_key: {
        "fill_event": event.model_copy(update={"key": "f1", "tank_key": key}),
        "tank_state": None,
        "warnings": [],
        "water_defaults_source": None,
    }

    response = client.post(f"{_BASE}/t1/fills", json={"fill_type": "adjustment", "volume_liters": 5, **target})

    assert response.status_code == 201, response.text
    event = service.record_fill_event.call_args.args[1]
    assert event.fill_type == "adjustment"
    assert {name: getattr(event, name) for name in target} == target


def test_a_cleared_water_source_is_stored_as_none(client: TestClient, service: MagicMock) -> None:
    """The web dialog sends an empty string once its selection was cleared."""
    service.record_fill_event.side_effect = lambda key, event, tenant_key: {
        "fill_event": event.model_copy(update={"key": "f1", "tank_key": key}),
        "tank_state": None,
        "warnings": [],
        "water_defaults_source": None,
    }

    response = client.post(f"{_BASE}/t1/fills", json={"fill_type": "top_up", "volume_liters": 5, "water_source": ""})

    assert response.status_code == 201, response.text
    assert service.record_fill_event.call_args.args[1].water_source is None


@pytest.mark.parametrize(
    "body",
    [
        # The default reminder lead is three days.
        {"maintenance_type": "cleaning", "interval_days": 3},
        {"maintenance_type": "cleaning", "interval_days": 2, "reminder_days_before": 5},
    ],
)
def test_a_reminder_not_shorter_than_the_interval_is_a_422(client: TestClient, service: MagicMock, body: dict) -> None:
    response = client.post(f"{_BASE}/t1/schedules", json=body)

    assert response.status_code == 422, response.text
    assert "must be less than interval_days" in response.json()["detail"][0]["msg"]
    assert service.method_calls == []


@pytest.mark.parametrize(
    ("method", "path", "body", "field"),
    [
        pytest.param("put", "/t1", {"tank_type": "bathtub"}, "tank_type", id="tank_type"),
        pytest.param("put", "/t1", {"material": "wood"}, "material", id="material"),
        pytest.param("put", "/t1/schedules/s1", {"priority": "urgent"}, "priority", id="priority"),
    ],
)
def test_an_unknown_enum_value_on_an_update_is_a_422_that_names_the_field(
    client: TestClient, service: MagicMock, method: str, path: str, body: dict, field: str
) -> None:
    response = client.request(method, f"{_BASE}{path}", json=body)

    assert response.status_code == 422, response.text
    assert [error["loc"][-1] for error in response.json()["detail"]] == [field]
    assert service.method_calls == []
