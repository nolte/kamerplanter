"""REQ-055 §23.3, F-27 — ``GET /t/{slug}/plant-instances/{key}/timeline`` at the HTTP boundary.

The query itself is measured in ``tests/integration/test_plant_timeline.py``.
"""

from __future__ import annotations

import ast
import inspect
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded

from app.api.v1.plant_instances.timeline_router import router
from app.api.v1.plant_instances.timeline_schemas import EventVisibilityChange
from app.common.auth import get_current_tenant, get_current_user
from app.common.dependencies import get_plant_event_backfill_service, get_plant_timeline_service
from app.common.enums import (
    EventActorKind,
    EventOrigin,
    EventVisibility,
    PlantEventType,
    TenantRole,
    TenantType,
)
from app.common.exceptions import KamerplanterError, NotFoundError
from app.domain.engines.plant_event_engine import PlantEventEngine
from app.domain.engines.plant_event_recall_engine import PlantEventRecallEngine
from app.domain.interfaces.plant_event_run_lock import IPlantEventRunLock, RunLockUnavailableError
from app.domain.models.plant_event import PlantEventActor, PlantEventSource
from app.domain.models.plant_event_backfill import PlantHistory
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.plant_timeline import TimelineCursor, TimelineFilter, TimelineRow
from app.domain.models.tenant import Tenant
from app.domain.models.tenant_context import TenantContext
from app.domain.models.user import User
from app.domain.services.plant_event_backfill_service import PlantEventBackfillService
from app.domain.services.plant_timeline_service import PlantTimelineService

URL = "/api/v1/t/a/plant-instances/{}/timeline"
AT = datetime(2026, 5, 4, 9, 30, tzinfo=UTC)


def _row(key: str) -> TimelineRow:
    return TimelineRow(
        key=key,
        event_type=PlantEventType.WATERED,
        occurred_at=AT,
        recorded_at=AT,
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


class _Lock(IPlantEventRunLock):
    def __init__(self) -> None:
        self.held: dict[str, str] = {}
        self.is_down = False

    def hold(self, name: str, token: str, *, seconds: int) -> bool:
        if self.is_down:
            raise RunLockUnavailableError
        return self.held.setdefault(name, token) == token

    def release(self, name: str, token: str) -> None:
        self.held.pop(name, None)


class _Backfill:
    """The real service over a plant that has one watering and no timeline yet."""

    def __init__(self) -> None:
        self.lock = _Lock()
        self.queued: list[tuple[str, str]] = []
        self.is_complete = False
        self.broker_is_down = False
        self.service = PlantEventBackfillService(
            self,
            _Plants(),
            PlantEventRecallEngine(PlantEventEngine()),
            self.lock,
            dispatch_plant=self._dispatch,
            dispatch_tenant=lambda *args, **kwargs: None,
            tenant_is_active=lambda key: True,
        )

    def _dispatch(self, plant_key: str, tenant_key: str, token: str) -> None:
        if self.broker_is_down:
            raise ConnectionError("no broker")
        self.queued.append((plant_key, tenant_key))

    def has_complete_timeline(self, plant_key: str) -> bool:
        return self.is_complete

    def load_history(self, plant_key: str, **kwargs: Any) -> PlantHistory:
        plant = {"_key": plant_key, "tenant_key": "ten_a", "planted_on": "2026-03-01"}
        log = {"_key": "w1", "logged_at": AT.isoformat(), "plant_keys": [plant_key], "volume_liters": 1}
        by_slot = {**log, "_key": "w2", "plant_keys": [], "slot_keys": ["s1"]}
        return PlantHistory(
            {**plant, "slot_key": "s1"}, [], {("watering_logs", "w1"): log, ("watering_logs", "w2"): by_slot}
        )


def _client(role: TenantRole = TenantRole.VIEWER, count: int = 1, account_type: str = "human", backfill=None):
    events = _Events(count)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/t/{tenant_slug}")

    app.add_exception_handler(RateLimitExceeded, lambda request, exc: JSONResponse(status_code=429, content={}))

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
    app.dependency_overrides[get_plant_event_backfill_service] = lambda: (backfill or _Backfill()).service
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
                "visibility_set_by_hand": False,
                "effective_visibility": "internal",
                "hidden_because": None,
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


def test_the_timeline_takes_no_event_from_a_client() -> None:
    """acceptance-2: an event comes from its source. One write starts a run that reads those (F-26), the other chooses
    who may see an event and takes nothing else (F-44)."""
    routes = [(route.methods, route.path) for route in router.routes if isinstance(route, APIRoute)]
    base = "/plant-instances/{key}/timeline"
    one = f"{base}/events/{{event_key}}"
    assert routes == [({"GET"}, base), ({"GET"}, one), ({"PATCH"}, one), ({"POST"}, f"{base}/backfill")]
    assert set(EventVisibilityChange.model_fields) == {"visibility", "confirm_hints"}


def test_a_route_for_one_event_looks_it_up_by_its_plant_too() -> None:
    """acceptance-5: every service call of such a route gets both parts of the path, and its garden."""
    one = [route.endpoint for route in router.routes if isinstance(route, APIRoute) and "{event_key}" in route.path]
    assert len(one) == 2
    for endpoint in one:
        calls = [
            node
            for node in ast.walk(ast.parse(inspect.getsource(endpoint)))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and ast.unparse(node.func.value) in ("service", "profile_events")
        ]
        assert calls
        for call in calls:
            named = {name.id for name in ast.walk(call) if isinstance(name, ast.Name)}
            assert {"key", "event_key", "ctx"} <= named, ast.unparse(call)


BACKFILL = URL + "/backfill"
WRITERS = [TenantRole.GROWER, TenantRole.LEAD]


class TestOpeningATimeline:
    """PS-EVT-006: the first look queues a run; the read writes nothing and does not depend on the queue."""

    def test_queues_one_run_for_a_plant_without_history(self) -> None:
        backfill = _Backfill()
        client, _ = _client(backfill=backfill)
        for _ in range(3):
            assert client.get(URL.format("p1")).status_code == 200
            backfill.lock.held.pop("plant:p1", None)  # that run is done
        assert backfill.queued == [("p1", "ten_a")]

    def test_queues_none_for_a_complete_one_or_a_later_page(self) -> None:
        backfill = _Backfill()
        client, _ = _client(count=4, backfill=backfill)
        cursor = TimelineCursor.of(AT, "e1").encode()
        assert client.get(URL.format("p1"), params={"cursor": cursor}).status_code == 200
        backfill.is_complete = True
        assert client.get(URL.format("p1")).status_code == 200
        assert backfill.queued == []

    def test_a_foreign_plant_queues_nothing(self) -> None:
        backfill = _Backfill()
        client, _ = _client(backfill=backfill)
        assert client.get(URL.format("foreign")).status_code == 404
        assert (backfill.queued, backfill.lock.held) == ([], {})

    @pytest.mark.parametrize("down", ["broker_is_down", "lock"])
    def test_an_outage_does_not_reach_the_reader(self, down: str) -> None:
        backfill = _Backfill()
        setattr(backfill.lock if down == "lock" else backfill, "is_down" if down == "lock" else down, True)
        client, _ = _client(backfill=backfill)
        response = client.get(URL.format("p1"))
        assert (response.status_code, len(response.json()["items"])) == (200, 1)

    def test_a_run_that_could_not_be_queued_is_queued_by_the_next_look(self) -> None:
        backfill = _Backfill()
        client, _ = _client(backfill=backfill)
        backfill.broker_is_down = True
        client.get(URL.format("p1"))
        assert backfill.lock.held == {}
        backfill.broker_is_down = False
        client.get(URL.format("p1"))
        assert backfill.queued == [("p1", "ten_a")]


class TestBackfillRoute:
    @pytest.mark.parametrize("role", WRITERS)
    def test_a_preview_counts_and_starts_nothing(self, role: TenantRole) -> None:
        backfill = _Backfill()
        client, _ = _client(role, backfill=backfill)
        response = client.post(BACKFILL.format("p1"), params={"dry_run": "true"})
        assert response.status_code == 200
        assert response.json() == {
            "dry_run": True,
            "total": 2,
            "by_type": {"planted": 1, "watered": 1},
            "left_out": 1,
        }
        assert (backfill.queued, backfill.lock.held) == ([], {})

    @pytest.mark.parametrize("role", WRITERS)
    def test_a_run_is_accepted_and_the_second_refused_until_it_is_done(self, role: TenantRole) -> None:
        backfill = _Backfill()
        client, _ = _client(role, backfill=backfill)
        accepted = client.post(BACKFILL.format("p1"))
        assert (accepted.status_code, accepted.json()["dry_run"]) == (202, False)
        refused = client.post(BACKFILL.format("p1"))
        assert (refused.status_code, refused.json()["error_code"]) == (409, "timeline.backfill_running")
        assert backfill.queued == [("p1", "ten_a")]

    @pytest.mark.parametrize("dry_run", ["true", "false"])
    def test_a_viewer_may_not(self, dry_run: str) -> None:
        backfill = _Backfill()
        client, _ = _client(TenantRole.VIEWER, backfill=backfill)
        assert client.post(BACKFILL.format("p1"), params={"dry_run": dry_run}).status_code == 403
        assert backfill.queued == []

    @pytest.mark.parametrize("dry_run", ["true", "false"])
    @pytest.mark.parametrize("plant", ["foreign", "absent"])
    def test_a_foreign_plant_answers_like_an_absent_one(self, plant: str, dry_run: str) -> None:
        backfill = _Backfill()
        client, _ = _client(TenantRole.LEAD, backfill=backfill)
        assert client.post(BACKFILL.format(plant), params={"dry_run": dry_run}).status_code == 404
        assert (backfill.queued, backfill.lock.held) == ([], {})

    @pytest.mark.parametrize("down", ["broker_is_down", "lock"])
    def test_an_outage_is_said_and_leaves_no_lock(self, down: str) -> None:
        backfill = _Backfill()
        setattr(backfill.lock if down == "lock" else backfill, "is_down" if down == "lock" else down, True)
        client, _ = _client(TenantRole.GROWER, backfill=backfill)
        response = client.post(BACKFILL.format("p1"))
        assert (response.status_code, response.json()["error_code"]) == (503, "timeline.backfill_unavailable")
        assert backfill.lock.held == {}

    def test_twenty_runs_an_hour_in_one_garden_and_previews_do_not_count(self) -> None:
        backfill = _Backfill()
        client, _ = _client(TenantRole.GROWER, backfill=backfill)
        for number in range(5):
            assert client.post(BACKFILL.format(f"q{number}"), params={"dry_run": "true"}).status_code == 200
        for number in range(20):
            assert client.post(BACKFILL.format(f"p{number}")).status_code == 202
        assert client.post(BACKFILL.format("p20")).status_code == 429
        assert client.post(BACKFILL.format("p20"), params={"dry_run": "true"}).status_code == 200
        assert len(backfill.queued) == 20
