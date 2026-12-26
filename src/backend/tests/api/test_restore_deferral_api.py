"""F-30 acceptance-2 — ``POST /tasks/{key}/restore-deferral`` over HTTP.

The real router and the real :class:`WateringDeferralService`; the task double carries the predicate of the
conditional write that ``tests/integration/test_rain_deferral_chain.py`` measures on ArangoDB.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.api.v1.tasks.tenant_router import router as tasks_router
from app.common.auth import get_current_tenant, get_current_user
from app.common.dependencies import get_task_service, get_watering_deferral_service
from app.common.enums import TaskCategory, TaskStatus, TenantRole
from app.common.exceptions import KamerplanterError
from app.domain.models.task import Task, WateringDeferral
from app.domain.models.tenant_context import TenantContext
from app.domain.services.watering_deferral_service import WateringDeferralService
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo

BASE = "/api/v1/t/anna/tasks"
ORIGINAL = datetime(2026, 7, 6, tzinfo=UTC)


def _task(key: str, *, tenant_key: str = "t1", deferred: bool = True, status: TaskStatus = TaskStatus.PENDING) -> Task:
    return Task(
        key=key,
        name="Tomate — watering",
        category=TaskCategory.CARE_REMINDER,
        entity_key="p1",
        entity_type="plant_instance",
        tenant_key=tenant_key,
        status=status,
        due_date=datetime(2026, 7, 9, tzinfo=UTC),
        watering_deferral=(
            WateringDeferral(original_due_date=ORIGINAL, rain_mm=12.0, rain_day=ORIGINAL.date()) if deferred else None
        ),
    )


def _client(role: TenantRole = TenantRole.GROWER, *, plan_task: bool = False) -> TestClient:
    tasks = FakeTaskRepo(
        [_task("deferred"), _task("plain", deferred=False), _task("foreign", tenant_key="t2")],
    )
    if plan_task:
        fields = {
            "name": "watering:run1:tap:2026-07-06",
            "category": TaskCategory.FEEDING,
            "entity_key": None,
            "entity_type": None,
            "planting_run_key": "run1",
        }
        tasks.store.append(_task("plan").model_copy(update=fields))
    plants = MagicMock()
    plants.get_by_key.return_value = SimpleNamespace(plant_name="Tomate", instance_id="TOM-1", tenant_key="t1")
    service = WateringDeferralService(tasks, MagicMock(), MagicMock(), plants, MagicMock(), MagicMock())  # type: ignore[arg-type]
    reader = MagicMock()
    reader.get_task.side_effect = lambda key, *, tenant_key: tasks.get_task(key)  # noqa: ARG005

    async def _error(_request: Request, exc: KamerplanterError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error_code": exc.error_code})

    app = FastAPI()
    app.include_router(tasks_router, prefix="/api/v1/t/{tenant_slug}")
    app.add_exception_handler(KamerplanterError, _error)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
        tenant_key="t1", tenant_slug="anna", user_key="u1", role=role
    )
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(key="u1", account_type="human")
    app.dependency_overrides[get_watering_deferral_service] = lambda: service
    app.dependency_overrides[get_task_service] = lambda: reader
    return TestClient(app)


def test_the_task_shows_its_deferral_and_goes_back_to_the_original_date() -> None:
    client = _client()

    shown = client.get(f"{BASE}/deferred").json()["watering_deferral"]
    restored = client.post(f"{BASE}/deferred/restore-deferral")

    assert (shown["rain_mm"], shown["rain_day"]) == (12.0, "2026-07-06")
    assert restored.status_code == 200
    assert restored.json()["watering_deferral"] is None
    assert datetime.fromisoformat(restored.json()["due_date"]) == ORIGINAL


@pytest.mark.parametrize(
    ("key", "status", "code"), [("plain", 409, "task.not_deferred"), ("foreign", 404, None), ("unknown", 404, None)]
)
def test_what_cannot_be_taken_back(key: str, status: int, code: str | None) -> None:
    response = _client().post(f"{BASE}/{key}/restore-deferral")

    assert response.status_code == status
    if code is not None:
        assert response.json()["error_code"] == code


def test_a_viewer_may_not() -> None:
    assert _client(TenantRole.VIEWER).post(f"{BASE}/deferred/restore-deferral").status_code == 403


def test_a_deferred_task_from_a_watering_plan_is_taken_back_the_same_way() -> None:
    """F-30 acceptance-8: the route does not ask for a plant or a care reminder."""
    client = _client(plan_task=True)

    restored = client.post(f"{BASE}/plan/restore-deferral")

    assert restored.status_code == 200
    assert restored.json()["watering_deferral"] is None
    assert datetime.fromisoformat(restored.json()["due_date"]) == ORIGINAL
