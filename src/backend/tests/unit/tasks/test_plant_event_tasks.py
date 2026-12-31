"""REQ-055 §24.2, F-26 — the tasks of the plant event index and the lock they share with the API."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.common import dependencies
from app.common.enums import TenantStatus
from app.data_access.external.plant_event_run_lock import RedisPlantEventRunLock
from app.domain.interfaces.plant_event_run_lock import RunLockUnavailableError
from app.domain.models.plant_event_backfill import BackfillResult
from app.tasks import celery_app
from app.tasks.plant_event_tasks import backfill_plant, reconcile_plant_events, reconcile_tenant


def test_the_night_queues_every_active_garden_and_no_other(monkeypatch) -> None:
    asked: list[set[TenantStatus]] = []

    def keys_in_status(statuses: set[TenantStatus]) -> dict[str, TenantStatus]:
        asked.append(statuses)
        return {"b": TenantStatus.ACTIVE, "a": TenantStatus.ACTIVE}

    monkeypatch.setattr(dependencies, "get_tenant_repo", lambda: SimpleNamespace(keys_in_status=keys_in_status))
    sent: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, **options: sent.append((name, options["kwargs"])))

    assert reconcile_plant_events() == {"tenants": 2}
    assert asked == [{TenantStatus.ACTIVE}]
    assert sent == [
        ("plant_events.reconcile_tenant", {"tenant_key": key, "after": None, "token": None}) for key in ("a", "b")
    ]


def test_a_slice_and_a_plant_reach_the_service(monkeypatch) -> None:
    calls: list[tuple[Any, ...]] = []

    class Service:
        result: BackfillResult | None = BackfillResult(added=3, completed=True)

        def reconcile_tenant(self, tenant_key: str, *, after: str | None, token: str | None) -> int:
            calls.append((tenant_key, after, token))
            return 7

        def run_plant(self, plant_key: str, *, tenant_key: str, token: str) -> BackfillResult | None:
            calls.append((plant_key, tenant_key, token))
            return self.result

    service = Service()
    monkeypatch.setattr(dependencies, "get_plant_event_backfill_service", lambda: service)
    assert reconcile_tenant("t", after="p", token="x") == {"plants": 7}
    assert backfill_plant("p", "t", "x") == {"status": "ok", "added": 3}
    service.result = None
    assert backfill_plant("p", "t", "x") == {"status": "skipped"}
    assert calls == [("t", "p", "x"), ("p", "t", "x"), ("p", "t", "x")]


def test_what_the_api_queues_is_a_registered_task(monkeypatch) -> None:
    sent: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, **options: sent.append((name, options)))
    dependencies.dispatch_plant_event_backfill("p", "t", "x")
    dependencies.dispatch_plant_event_reconcile("t")
    assert [name for name, _ in sent] == [backfill_plant.name, reconcile_tenant.name]
    assert sent[0][1]["args"] == ("p", "t", "x")


class _Redis:
    """The two scripts of the lock, on a dictionary."""

    def __init__(self) -> None:
        self.stored: dict[str, str] = {}
        self.expiry: dict[str, int] = {}

    def eval(self, script: str, numkeys: int, *arguments: str) -> int:
        key, token, *rest = arguments
        held = self.stored.get(key)
        if "'set'" in script:
            if held not in (None, token):
                return 0
            self.stored[key], self.expiry[key] = token, int(rest[0])
            return 1
        return int(held == token and self.stored.pop(key) == token)


class TestLock:
    def test_one_token_holds_it_until_it_gives_it_back(self) -> None:
        redis = _Redis()
        lock = RedisPlantEventRunLock(redis)
        assert lock.hold("plant:p", "mine", seconds=60)
        assert redis.expiry == {"kp:plant-events:plant:p": 60}
        assert lock.hold("plant:p", "mine", seconds=60), "the queued run takes over the lock of the request"
        assert not lock.hold("plant:p", "other", seconds=60)
        lock.release("plant:p", "other")
        assert not lock.hold("plant:p", "other", seconds=60)
        lock.release("plant:p", "mine")
        assert lock.hold("plant:p", "other", seconds=60)

    def test_an_outage_is_said_when_taking_it_and_not_when_giving_it_back(self) -> None:
        class Down:
            def eval(self, *args: Any) -> object:
                raise RedisConnectionError("down")

        lock = RedisPlantEventRunLock(Down())
        with pytest.raises(RunLockUnavailableError):
            lock.hold("plant:p", "mine", seconds=60)
        lock.release("plant:p", "mine")
