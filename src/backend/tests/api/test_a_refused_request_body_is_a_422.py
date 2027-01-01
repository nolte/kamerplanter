"""A body the schema takes and the domain model refuses answers 422, not 500 (#3496).

Against the whole application, because the handlers decide the status. Nothing is read or written.
``tests/unit/guards/test_request_schemas_refuse_what_their_model_refuses.py`` holds the rule for every schema.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.common.auth import get_current_tenant, get_current_user
from app.common.dependencies import (
    get_actuator_service,
    get_nutrient_plan_service,
)
from app.common.enums import TenantRole
from app.domain.models.tenant_context import TenantContext
from app.main import app


@pytest.fixture
def services() -> dict[object, MagicMock]:
    return {get: MagicMock() for get in (get_actuator_service, get_nutrient_plan_service)}


@pytest.fixture
def client(services: dict[object, MagicMock], monkeypatch: pytest.MonkeyPatch) -> TestClient:
    context = TenantContext(
        tenant_key="t1",
        tenant_slug="lisa",
        user_key="u1",
        role=TenantRole.LEAD,
        admin_scopes=["management", "technical"],
    )
    for dependency, answer in {
        **services,
        get_current_tenant: context,
        get_current_user: MagicMock(key="u1"),
    }.items():
        monkeypatch.setitem(app.dependency_overrides, dependency, lambda answer=answer: answer)
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("path", "body"),
    [
        pytest.param(
            "locations/l1/actuators",
            {"name": "Lamp", "actuator_type": "light", "protocol": "home_assistant"},
            id="actuator without the entity its protocol needs",
        ),
        pytest.param(
            "actuators/a1/override",
            {"expires_at": datetime(2020, 1, 1, tzinfo=UTC).isoformat(), "override_state": "on"},
            id="override that has ended",
        ),
        pytest.param(
            "actuators/a1/override",
            {"expires_at": "2999-01-01T00:00:00", "override_state": "on"},
            id="override that ends at a time without a zone",
        ),
        pytest.param(
            "nutrient-plans/p1/entries",
            {"phase_name": "no-such-phase", "sequence_order": 1, "week_start": 1, "week_end": 2},
            id="phase entry of no phase",
        ),
        pytest.param(
            "nutrient-plans/p1/entries",
            {"phase_name": "vegetative", "sequence_order": 1, "week_start": 5, "week_end": 2},
            id="phase entry that ends before it starts",
        ),
    ],
)
def test_the_answer_is_the_one_of_a_refused_schema(
    client: TestClient, services: dict[object, MagicMock], path: str, body: dict
) -> None:
    response = client.post(f"/api/v1/t/lisa/{path}", json=body)

    assert response.status_code == 422, response.text
    assert response.json()["error_code"] == "VALIDATION_ERROR"
    assert [detail["field"].partition(".")[0] for detail in response.json()["details"]] == ["body"]
    assert not any(service.method_calls for service in services.values())
