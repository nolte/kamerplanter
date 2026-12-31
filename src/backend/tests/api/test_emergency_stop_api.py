"""REQ-018 §1 (#3471): reading and lifting an emergency stop over HTTP, through the real gates and service."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.api.v1.actuators.tenant_router import router
from app.common.auth import get_current_tenant
from app.common.dependencies import get_actuator_service
from app.common.enums import TenantRole
from app.common.exceptions import KamerplanterError
from app.domain.models.tenant_context import TenantContext
from tests.unit.domain.services.test_emergency_stop_lock import Garden, _device

_URL = "/api/v1/t/garten/emergency-stop"


@pytest.fixture
def garden() -> Garden:
    return Garden(_device("d"))


def _client(garden: Garden, role: TenantRole = TenantRole.GROWER, tenant: str = "t1") -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, _error)
    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
        tenant_key=tenant, tenant_slug="garten", user_key="u1", role=role, admin_scopes=[]
    )
    app.dependency_overrides[get_actuator_service] = lambda: garden.service
    return TestClient(app)


def _error(_request: Request, exc: KamerplanterError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error_code": exc.error_code})


def test_a_grower_triggers_reads_and_lifts(garden):
    client = _client(garden)
    triggered = client.post(_URL, json={"scenario": "water_leak"}).json()
    assert (triggered["stopped"], triggered["automation_locked"]) == (["d"], True)

    status = client.get(_URL).json()
    assert status["active"] is True
    assert status["devices"] == [{"actuator_key": "d", "name": "Device d", "demand": "off", "fulfilled": True}]
    # Who triggered it is not disclosed.
    assert set(status["stops"][0]) == {"key", "scenario", "triggered_at"}

    lifted = client.post(f"{_URL}/lift", json={"stop_keys": [status["stops"][0]["key"]]})
    assert (lifted.status_code, lifted.json()) == (200, {"active": False, "stops": [], "devices": []})


def test_a_viewer_reads_but_neither_triggers_nor_lifts(garden):
    garden.stop()
    client = _client(garden, TenantRole.VIEWER)

    status = client.get(_URL)
    assert status.status_code == 200
    keys = [stop["key"] for stop in status.json()["stops"]]
    assert client.post(_URL, json={"scenario": "water_leak"}).status_code == 403
    assert client.post(f"{_URL}/lift", json={"stop_keys": keys}).status_code == 403
    assert garden.status()["active"] is True


def test_another_tenant_sees_nothing_and_cannot_lift(garden):
    garden.stop()
    (key,) = garden.repo.stops
    client = _client(garden, TenantRole.LEAD, tenant="t2")

    assert client.get(_URL).json() == {"active": False, "stops": [], "devices": []}
    assert client.post(f"{_URL}/lift", json={"stop_keys": [key]}).status_code == 404
    assert garden.status()["active"] is True


def test_lifting_needs_to_name_a_stop(garden):
    assert _client(garden).post(f"{_URL}/lift", json={"stop_keys": []}).status_code == 422


def test_a_command_to_a_locked_device_needs_the_confirmation(garden):
    garden.stop()
    client = _client(garden)
    url = "/api/v1/t/garten/actuators/d/command"

    refused = client.post(url, json={"command": "turn_on"})
    assert (refused.status_code, refused.json()["error_code"]) == (409, "ACTUATOR_LOCKED")
    assert client.post(url, json={"command": "turn_on", "confirm_locked": True}).status_code == 201
    assert client.get("/api/v1/t/garten/actuators/d/state").json()["emergency_lock"] == "off"
