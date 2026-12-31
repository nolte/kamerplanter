"""REQ-055 §23.3, F-27 — ``GET /t/{slug}/plant-instances/{key}/timeline`` at the HTTP boundary.

The query itself is measured in ``tests/integration/test_plant_timeline.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api.v1.plant_instances.timeline_router import router
from app.common.auth import get_current_tenant, get_current_user
from app.common.dependencies import get_plant_timeline_service
from app.common.enums import (
    EventActorKind,
    EventOrigin,
    EventVisibility,
    PlantEventType,
    TenantRole,
    TenantType,
)
from app.common.exceptions import KamerplanterError, NotFoundError
from app.domain.models.plant_event import PlantEventActor, PlantEventSource
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.plant_timeline import TimelineCursor, TimelineFilter, TimelineRow
from app.domain.models.tenant import Tenant
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.plant_timeline_service import PlantTimelineService

URL = "/api/v1/t/a/plant-instances/{}/timeline"
AT = datetime(2026, 5, 4, 9, 30, tzinfo=UTC)


def _row(key: str) -> TimelineRow:
    return TimelineRow(
        key=key,
        event_type=PlantEventType.WATERED,
        occurred_at=AT,
        origin=EventOrigin.USER,
        actor=PlantEventActor(kind=EventActorKind.USER, user_key="secret-account"),
        source_ref=PlantEventSource(collection="watering_logs", key="w1"),
        visibility=EventVisibility.INTERNAL,
        payload={"total_volume_liters": 3.0},
        member_name="Kai",
        source_exists=True,
        source_title=None,
    )


class _Events:
    def __init__(self, count: int) -> None:
        self.rows = [_row(f"e{n}") for n in range(count)]
        self.calls: list[dict[str, Any]] = []

    def list_timeline(
        self,
        plant_key: str,
        criteria: TimelineFilter,
        *,
        tenant_key: str,
        limit: int,
        after: TimelineCursor | None,
    ) -> list[TimelineRow]:
        self.calls.append(
            {"plant": plant_key, "tenant": tenant_key, "limit": limit, "after": after, "criteria": criteria}
        )
        return self.rows[:limit]


class _Plants:
    def get_or_raise(self, key: str) -> PlantInstance:
        if key == "absent":
            raise NotFoundError("PlantInstance", key)
        tenant_key = "ten_b" if key == "foreign" else "ten_a"
        return PlantInstance(
            _key=key, tenant_key=tenant_key, instance_id=key, species_key="sp", planted_on=date(2026, 3, 1)
        )


class _Tenants:
    def get_by_key(self, key: str) -> Tenant:
        return Tenant(_key=key, name="A", slug="a", owner_user_key="me", tenant_type=TenantType.PERSONAL)


def _client(role: TenantRole = TenantRole.VIEWER, count: int = 1, account_type: str = "human"):
    events = _Events(count)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/t/{tenant_slug}")

    @app.exception_handler(KamerplanterError)
    def _error(request: Request, exc: KamerplanterError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error_code": exc.error_code})

    app.dependency_overrides[get_current_tenant] = lambda: TenantContext(
        tenant_key="ten_a", tenant_slug="a", user_key="me", role=role
    )
    app.dependency_overrides[get_current_user] = lambda: User(
        _key="me", email="me@example.org", display_name="Lena", account_type=account_type
    )
    app.dependency_overrides[get_plant_timeline_service] = lambda: PlantTimelineService(events, _Plants(), _Tenants())
    return TestClient(app), events


@pytest.mark.parametrize("role", list(TenantRole))
def test_every_member_reads(role: TenantRole) -> None:
    client, events = _client(role)
    response = client.get(URL.format("p1"))
    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "key": "e0",
                "event_type": "watered",
                "occurred_at": "2026-05-04T09:30:00Z",
                "origin": "user",
                "actor": {"kind": "user", "is_me": False, "name": "Kai"},
                "visibility": "internal",
                "source_ref": {"collection": "watering_logs", "key": "w1"},
                "title": None,
                "payload": {},
            }
        ],
        "next_cursor": None,
    }
    assert "secret-account" not in response.text
    assert events.calls[0]["tenant"] == "ten_a"


@pytest.mark.parametrize("plant", ["foreign", "absent"])
def test_a_foreign_plant_answers_like_an_absent_one(plant: str) -> None:
    client, events = _client()
    response = client.get(URL.format(plant))
    assert response.status_code == 404
    assert events.calls == []


def test_a_service_account_reads_no_names() -> None:
    client, _ = _client(account_type="service")
    assert client.get(URL.format("p1")).json()["items"][0]["actor"]["name"] is None


def test_the_cursor_of_a_page_is_accepted_for_the_next() -> None:
    client, events = _client(count=4)
    first = client.get(URL.format("p1"), params={"limit": 2}).json()
    assert [row["key"] for row in first["items"]] == ["e0", "e1"]
    assert client.get(URL.format("p1"), params={"limit": 2, "cursor": first["next_cursor"]}).status_code == 200
    after = events.calls[1]["after"]
    assert (after.key, after.at_ms) == ("e1", int(AT.timestamp() * 1000))


def test_the_page_is_fifty_by_default() -> None:
    client, _ = _client(count=60)
    assert len(client.get(URL.format("p1")).json()["items"]) == 50


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 201},
        {"limit": 0},
        {"cursor": "nonsense"},
        {"cursor": "1.a b"},
        {"cursor": "99999999999999999999.k"},
        {"event_types": "gossip"},
        {"origins": "rumour"},
        {"from": "2026-05-05T00:00:00Z", "to": "2026-05-04T00:00:00Z"},
    ],
)
def test_a_wrong_parameter_is_refused(params: dict[str, Any]) -> None:
    client, _ = _client()
    assert client.get(URL.format("p1"), params=params).status_code == 422


def test_filters_reach_the_query() -> None:
    client, events = _client()
    client.get(
        URL.format("p1"),
        params={"event_types": ["watered", "flower"], "origins": ["ai"], "from": "2026-05-04T02:00:00+02:00"},
    )
    criteria = events.calls[0]["criteria"]
    assert criteria.event_types == [PlantEventType.WATERED, PlantEventType.FLOWER]
    assert criteria.origins == [EventOrigin.AI]
    assert criteria.occurred_from == datetime(2026, 5, 4, tzinfo=UTC)
    # Kept, not turned into UTC: the offset says which day the caller means.
    assert criteria.occurred_from.isoformat() == "2026-05-04T02:00:00+02:00"


def test_the_timeline_is_read_only() -> None:
    """acceptance-2: an event comes from its source, never from this router."""
    assert [route.methods for route in router.routes if isinstance(route, APIRoute)] == [{"GET"}]
