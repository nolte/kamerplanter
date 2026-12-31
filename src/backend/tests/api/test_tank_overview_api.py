"""F-54 — the HTTP side of the tank overview and of a maintenance step nobody ever performed."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.tanks.tenant_router import router
from app.common.auth import get_current_tenant
from app.common.dependencies import get_tank_service
from app.common.enums import MaintenanceType, TenantRole
from app.domain.engines.tank_engine import TankEngine
from app.domain.models.tank import MaintenanceSchedule, TankReading
from app.domain.models.tenant_context import TenantContext
from app.domain.services.tank_service import TankService

BASE = "/api/v1/t/garden/tanks"
AT = datetime(2026, 4, 28, 9, 0, tzinfo=UTC)
SCHEDULE = MaintenanceSchedule(
    _key="s1", tank_key="t1", maintenance_type=MaintenanceType.WATER_CHANGE, interval_days=7, reminder_days_before=2
)


def _client(service: object, role: TenantRole = TenantRole.VIEWER) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/t/garden")
    ctx = TenantContext(tenant_key="ten_a", tenant_slug="garden", user_key="u", role=role)
    app.dependency_overrides[get_current_tenant] = lambda: ctx
    app.dependency_overrides[get_tank_service] = lambda: service
    return TestClient(app)


def test_a_viewer_reads_level_and_step_of_every_tank() -> None:
    repo = MagicMock()
    repo.list_readings.return_value = [
        TankReading(
            tank_key="t1",
            tank_name="Zisterne",
            fill_level_percent=12,
            fill_percent_at=AT,
            fill_level_liters=30,
            fill_liters_at=AT,
            schedules=[SCHEDULE],
        ),
        TankReading(tank_key="t2", tank_name="Leer"),
    ]

    body = _client(TankService(repo, TankEngine())).get(f"{BASE}/overview").json()

    repo.list_readings.assert_called_once_with(tenant_key="ten_a")
    assert (body["total"], body["tanks_total"]) == (2, 2)
    first, second = body["items"]
    assert (first["tank_name"], first["is_low"], first["fill_level_percent"]) == ("Zisterne", True, 12)
    assert first["fill_percent_at"] == first["fill_liters_at"] == "2026-04-28T09:00:00Z"
    assert first["next_step"] == {
        "schedule_key": "s1",
        "maintenance_type": "water_change",
        "next_due": None,
        "status": "never_performed",
    }
    assert (second["fill_level_percent"], second["fill_level_liters"], second["next_step"]) == (None, None, None)


def test_the_setting_reaches_the_service() -> None:
    service = MagicMock()
    service.get_overview.return_value = MagicMock(items=[], total=0, tanks_total=0)
    assert _client(service).get(f"{BASE}/overview?only_conspicuous=true").status_code == 200
    service.get_overview.assert_called_once_with(tenant_key="ten_a", only_conspicuous=True, limit=10)


@pytest.mark.parametrize("query", ["limit=0", "limit=51", "only_conspicuous=perhaps"])
def test_a_setting_outside_its_range_is_refused(query: str) -> None:
    assert _client(MagicMock()).get(f"{BASE}/overview?{query}").status_code == 422


@pytest.mark.parametrize("path", ["maintenance/due", "t1/maintenance/due"])
def test_the_due_lists_answer_a_step_never_performed(path: str) -> None:
    """Both lists of the tank page read the same engine value; its missing date must not be a 500."""
    repo = MagicMock()
    repo.get_all.return_value = ([MagicMock(key="t1", tenant_key="ten_a")], 1)
    repo.get_all.return_value[0][0].name = "Zisterne"
    repo.get_or_raise.return_value = repo.get_all.return_value[0][0]
    repo.get_schedules.return_value = [SCHEDULE]
    repo.get_last_maintenance_by_type.return_value = None

    response = _client(TankService(repo, TankEngine())).get(f"{BASE}/{path}")

    assert response.status_code == 200
    (due,) = response.json()
    assert (due["status"], due["next_due"], due["days_until"]) == ("never_performed", None, None)
