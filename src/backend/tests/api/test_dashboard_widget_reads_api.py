"""F-24 — the HTTP side of the dashboard widgets: settings in, tenant from the path, and a second answer refused."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.care_reminders.router import router as care_router
from app.api.v1.care_reminders.tenant_router import router as care_tenant_router
from app.api.v1.dashboard.tenant_router import router as dashboard_router
from app.common.auth import get_active_tenant_context, get_current_tenant, get_current_user
from app.common.dependencies import get_care_reminder_service, get_dashboard_widget_service
from app.common.enums import ReminderType, TenantRole
from app.common.error_handlers import app_error_handler
from app.common.exceptions import CareReminderAnsweredError, KamerplanterError, NotFoundError
from app.common.plant_ownership import require_owned_plant
from app.domain.models.care_reminder import CareDashboardEntry
from app.domain.models.tenant_context import TenantContext
from app.domain.services.dashboard_widget_service import DueTasks, PlantAttention, PlantsOverview

BASE = "/api/v1/t/garden"


def _client(service: MagicMock, role: TenantRole = TenantRole.GROWER) -> TestClient:
    app = FastAPI()
    app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
    app.include_router(dashboard_router, prefix=BASE)
    app.include_router(care_tenant_router, prefix=BASE)
    app.include_router(care_router, prefix="/api/v1")
    ctx = TenantContext(tenant_key="t-1", tenant_slug="garden", user_key="u", role=role)
    app.dependency_overrides[get_current_tenant] = lambda: ctx
    app.dependency_overrides[get_active_tenant_context] = lambda: ctx
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(key="u", account_type="human")
    app.dependency_overrides[require_owned_plant] = lambda: None
    app.dependency_overrides[get_care_reminder_service] = lambda: service
    app.dependency_overrides[get_dashboard_widget_service] = lambda: service
    return TestClient(app, raise_server_exceptions=False)


def _entry(**fields: Any) -> CareDashboardEntry:
    return CareDashboardEntry(
        plant_key="p1",
        plant_name="Aloe",
        reminder_type=ReminderType.WATERING,
        urgency="overdue",
        care_profile_key="cp",
        **fields,
    )


def test_the_care_settings_reach_the_service_and_the_photo_becomes_a_link() -> None:
    service = MagicMock()
    service.get_care_dashboard_for_tenant.return_value = [_entry(photo_ref="ph1", occurrence="watering:first")]

    response = _client(service).get(
        f"{BASE}/care-reminders/dashboard?location_key=bed&reminder_type=watering&reminder_type=repotting&range_days=7"
    )

    assert response.status_code == 200
    (entry,) = response.json()
    assert entry["photo_uri"] == f"{BASE}/attachments/ph1/thumbnails/128"
    assert "photo_ref" not in entry
    asked = service.get_care_dashboard_for_tenant.call_args.kwargs
    assert (asked["tenant_key"], asked["location_key"], asked["range_days"]) == ("t-1", "bed", 7)
    assert asked["reminder_types"] == [ReminderType.WATERING, ReminderType.REPOTTING]


def test_without_settings_the_care_dashboard_is_asked_as_before() -> None:
    """The task list calls it like this."""
    service = MagicMock()
    service.get_care_dashboard_for_tenant.return_value = [_entry()]

    (entry,) = _client(service).get(f"{BASE}/care-reminders/dashboard").json()

    asked = service.get_care_dashboard_for_tenant.call_args.kwargs
    assert (asked["location_key"], asked["reminder_types"], asked["range_days"]) == (None, None, None)
    assert entry["photo_uri"] is None


@pytest.mark.parametrize(
    "query",
    ["care-reminders/dashboard?range_days=8", "care-reminders/dashboard?reminder_type=x", "dashboard/tasks-due?limit=0",
     "dashboard/plants-overview?group_by=species"],
)  # fmt: skip
def test_a_setting_outside_its_range_is_refused(query: str) -> None:
    assert _client(MagicMock()).get(f"{BASE}/{query}").status_code == 422


def test_due_tasks_carry_their_names() -> None:
    service = MagicMock()
    row = {"key": "t", "name": "Prune", "due_date": "2026-04-20", "urgency": "overdue", "plant_name": "Aloe"}
    service.get_due_tasks.return_value = DueTasks(items=[row], has_more=True)

    body = _client(service).get(f"{BASE}/dashboard/tasks-due?location_key=bed&include_overdue=false&limit=3").json()

    assert (body["has_more"], body["items"][0]["plant_name"]) == (True, "Aloe")
    service.get_due_tasks.assert_called_once_with(tenant_key="t-1", location_key="bed", include_overdue=False, limit=3)


def test_a_location_that_is_gone_is_404() -> None:
    service = MagicMock()
    service.get_due_tasks.side_effect = NotFoundError("Location", "bed")

    assert _client(service).get(f"{BASE}/dashboard/tasks-due?location_key=bed").status_code == 404


def test_the_overview_names_why_a_plant_needs_attention() -> None:
    service = MagicMock()
    service.get_plants_overview.return_value = PlantsOverview(
        plants_active=1,
        groups=[{"key": None, "name": None, "count": 1}],
        attention_total=1,
        attention=[PlantAttention("p1", "Aloe", 0, [ReminderType.WATERING])],
    )

    body = _client(service).get(f"{BASE}/dashboard/plants-overview").json()

    assert body["attention"] == [
        {"plant_key": "p1", "plant_name": "Aloe", "overdue_tasks": 0, "overdue_care": ["watering"]}
    ]


@pytest.mark.parametrize("answer", ["confirm", "snooze"])
def test_a_reminder_answered_since_is_409(answer: str) -> None:
    service = MagicMock()
    getattr(service, f"{answer}_reminder").side_effect = CareReminderAnsweredError()

    response = _client(service).post(
        f"/api/v1/care-reminders/plants/p1/{answer}",
        json={"reminder_type": "watering", "occurrence": "watering:first"},
    )

    assert response.status_code == 409
    assert response.json()["error_code"] == "care_reminder.already_answered"
    assert getattr(service, f"{answer}_reminder").call_args.kwargs["occurrence"] == "watering:first"


@pytest.mark.parametrize("answer", ["confirm", "snooze"])
def test_a_viewer_is_refused_by_the_server_too(answer: str) -> None:
    service = MagicMock()

    response = _client(service, TenantRole.VIEWER).post(
        f"/api/v1/care-reminders/plants/p1/{answer}", json={"reminder_type": "watering"}
    )

    assert response.status_code == 403
    getattr(service, f"{answer}_reminder").assert_not_called()
