"""REQ-045 v2.0 (F-22, #2502) — ``/t/{slug}/dashboards`` through the deployed app."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.common.auth import get_current_tenant
from app.common.dependencies import get_auth_provider, get_user_dashboard_service
from app.common.enums import TenantRole
from app.domain.models.tenant_context import TenantContext
from app.domain.services.user_dashboard_service import UserDashboardService
from tests.support.user_dashboard_fakes import FakePreferences, FakeUserDashboardRepository

_BASE = "/api/v1/t/garden/dashboards"


@pytest.fixture
def repo() -> FakeUserDashboardRepository:
    return FakeUserDashboardRepository()


@pytest.fixture
def client(repo: FakeUserDashboardRepository) -> Iterator[TestClient]:
    from app.main import app

    def _ctx(request: Request) -> TenantContext:
        return TenantContext(
            tenant_key=f"key-{request.path_params['tenant_slug']}",
            tenant_slug=request.path_params["tenant_slug"],
            user_key=request.headers.get("X-Test-User", "ana"),
            role=TenantRole(request.headers.get("X-Test-Role", "grower")),
        )

    app.dependency_overrides[get_current_tenant] = _ctx
    app.dependency_overrides[get_auth_provider] = lambda: SimpleNamespace()
    app.dependency_overrides[get_user_dashboard_service] = lambda: UserDashboardService(
        repo,
        FakePreferences(),  # type: ignore[arg-type]
    )
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def _widget(key: str, **config: Any) -> dict[str, Any]:
    return {"widgets": [{"instance_id": "w-1", "widget_key": key, "config": config}], "placements": {}}


def _patch(client: TestClient, dashboard: dict[str, Any], body: dict[str, Any], base: str = _BASE, **headers: str):
    view_id = dashboard["views"][0]["view_id"]
    return client.patch(f"{base}/{dashboard['key']}/views/{view_id}", json=body, headers=headers)


@pytest.mark.parametrize("role", ["viewer", "grower", "lead"])
def test_every_member_reads_and_writes_their_own(client: TestClient, role: str) -> None:
    headers = {"X-Test-Role": role}
    listed = client.get(_BASE, headers=headers)
    assert listed.status_code == 200
    (mine,) = listed.json()
    assert "user_key" not in mine
    assert "tenant_key" not in mine

    saved = _patch(client, mine, {"base_revision": 0, "layout": _widget("tasks_today")}, **headers)

    assert saved.status_code == 200, saved.text
    assert saved.json()["views"][0]["revision"] == 1
    assert client.get(f"{_BASE}/{mine['key']}", headers=headers).json() == saved.json()


def test_another_user_and_another_tenant_get_404(client: TestClient, repo: FakeUserDashboardRepository) -> None:
    (mine,) = client.get(_BASE).json()
    _patch(client, mine, {"base_revision": 0, "layout": None})
    other_tenant = _BASE.replace("garden", "club")
    body = {"base_revision": 1, "layout": _widget("tasks_today")}

    assert client.get(f"{_BASE}/{mine['key']}", headers={"X-Test-User": "ben"}).status_code == 404
    assert client.get(f"{other_tenant}/{mine['key']}").status_code == 404
    assert _patch(client, mine, body, **{"X-Test-User": "ben"}).status_code == 404
    assert _patch(client, mine, body, base=other_tenant).status_code == 404
    assert repo.writes == 1


def test_an_api_key_is_refused(client: TestClient) -> None:
    headers = {"Authorization": "Bearer kp_" + "k" * 32}

    assert client.get(_BASE, headers=headers).status_code == 403
    assert client.get(f"{_BASE}/x", headers=headers).status_code == 403
    assert client.patch(f"{_BASE}/x/views/y", json={"base_revision": 0}, headers=headers).status_code == 403


def test_a_stale_revision_is_409_with_the_current_one(client: TestClient) -> None:
    (mine,) = client.get(_BASE).json()
    _patch(client, mine, {"base_revision": 0, "layout": None})

    refused = _patch(client, mine, {"base_revision": 0, "layout": _widget("tasks_today")})

    assert refused.status_code == 409
    assert refused.json()["error_code"] == "DASHBOARD_REVISION_CONFLICT"
    assert refused.json()["details"][0]["current_revision"] == 1


@pytest.mark.parametrize(
    "body",
    [
        {"base_revision": 0, "layout": _widget("harvest_forecast", timeframe_days=0)},
        {"base_revision": -1, "layout": None},
        {"layout": None},
        {"base_revision": 0},
        {
            "base_revision": 0,
            "layout": {"widgets": [], "placements": {"lg": [{"instance_id": "x", "x": 0, "y": 0, "w": 1, "h": 1}]}},
        },
    ],
)
def test_an_invalid_body_is_422(client: TestClient, repo: FakeUserDashboardRepository, body: dict[str, Any]) -> None:
    (mine,) = client.get(_BASE).json()

    assert _patch(client, mine, body).status_code == 422
    assert repo.writes == 0
