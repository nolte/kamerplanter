"""F-30 acceptance-9 — rain read → demand → deferral → dispatch → summary, and the deadline beside it.

The end-to-end class runs the real Celery functions in the order their own messages give (#3266): what is asserted is
what ``notifications.dispatch_due_care`` hands to the notification service on a morning after rain.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from types import ModuleType, SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from structlog.testing import capture_logs

from app.common.enums import TaskCategory, TenantStatus, TenantType
from app.config.settings import settings
from app.domain.interfaces.morning_claims import IMorningClaimRepository, MorningSend
from app.domain.models.task import Task
from app.domain.models.tenant import Tenant
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.watering_deferral_service import DeferralRun, WateringDeferralService
from app.tasks import morning_chain, notification_tasks, watering_deferral_tasks, weather_tasks
from tests.support.care_reminder_store import CareReminderStore
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo
from tests.unit.tasks.test_irrigation_tasks_soil_water_balance import (  # noqa: F401 — ``task`` is a fixture
    NOW,
    TODAY,
    _location,
    _observed,
    task,
)

CHAIN_DAY = TODAY.isoformat()


class _Claims(IMorningClaimRepository):
    def __init__(self) -> None:
        self.days: dict[MorningSend, date] = {}
        self.finished: dict[MorningSend, date] = {}

    def claim(self, kind: MorningSend, day: date) -> bool:
        if kind in self.days and self.days[kind] >= day:
            return False
        self.days[kind] = day
        return True

    def release(self, kind: MorningSend, day: date) -> None:
        if self.days.get(kind) == day:
            del self.days[kind]

    def finish(self, kind: MorningSend, day: date) -> None:
        if self.days.get(kind) == day:
            self.finished[kind] = day

    def is_finished(self, kind: MorningSend, day: date) -> bool:
        return self.finished.get(kind) == day


class _NotificationService:
    def __init__(self) -> None:
        self.dispatched: list[str] = []
        self.summaries = 0
        self.failure: Exception | None = None

    async def send_care_notifications(self, tenant_key: str, tasks: list[Any]) -> dict[str, int]:  # noqa: ARG002
        if self.failure is not None:
            raise self.failure
        self.dispatched += [row["plant_key"] for row in tasks]
        return {"users_notified": 1, "total_sent": len(tasks)}

    def get_preferences(self, _user_key: str) -> Any:
        return SimpleNamespace(daily_summary=SimpleNamespace(enabled=True))

    async def send_notification(self, **_kwargs: Any) -> None:
        self.summaries += 1


class _TaskStore(FakeTaskRepo):
    """The care-task double plus the due-window read of the notification beats, over the same rows."""

    def list_open_care_reminders_due(self, **window: Any) -> list[Any]:
        return CareReminderStore(self.store).list_open_care_reminders_due(**window)


def _watering_task(key: str = "bed-reminder", plant: str = "p1") -> Task:
    return Task(
        key=key,
        name="Tomate — watering",
        category=TaskCategory.CARE_REMINDER,
        entity_key=plant,
        entity_type="plant_instance",
        tenant_key="t1",
        assigned_to_user_key="u1",
        due_date=datetime(TODAY.year, TODAY.month, TODAY.day, tzinfo=UTC),
    )


@pytest.fixture
def morning(task, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN001, ANN201, F811
    """The demand task's world plus everything the later links read, on one clock."""
    module, state = task
    deps = sys.modules["app.common.dependencies"]
    state.tasks = _TaskStore([_watering_task()])
    state.notified = _NotificationService()
    state.claims = _Claims()
    state.run_refs = {"p1": [{"key": "run1", "name": "Run", "status": "active"}]}
    state.run_repo.get_run_refs_for_plants.side_effect = lambda keys, *, tenant_key: (
        {k: state.run_refs[k] for k in keys if k in state.run_refs} if tenant_key == "t1" else {}
    )
    plants = MagicMock()
    plants.get_by_key.side_effect = lambda key: SimpleNamespace(
        key=key, tenant_key="t1", plant_name="Tomate", instance_id="TOM-1", removed_on=None
    )
    tenant = Tenant(
        _key="t1",
        name="t1",
        slug="t1",
        tenant_type=TenantType.PERSONAL,
        owner_user_key="u1",
        status=TenantStatus.ACTIVE,
    )
    tenants = MagicMock()
    tenants.keys_in_status.return_value = {"t1": TenantStatus.ACTIVE}
    tenants.get_by_key.return_value = tenant
    tenants.get_all.side_effect = lambda offset=0, limit=1000, **_k: ([tenant][offset : offset + limit], 1)
    memberships = MagicMock()
    memberships.get_by_user_and_tenant.return_value = SimpleNamespace(is_active=True)
    service = WateringDeferralService(
        state.tasks,
        state.run_repo,
        state.demands,
        plants,
        NotificationPropagationService(FakeNotificationRepo()),  # type: ignore[arg-type]
        MagicMock(),
    )
    for name, value in {
        "get_watering_deferral_service": lambda: service,
        "get_tenant_repo": lambda: tenants,
        "get_task_repo": lambda: state.tasks,
        "get_notification_service": lambda: state.notified,
        "get_care_reminder_service": MagicMock,
        "get_membership_repo": lambda: memberships,
        "get_morning_claim_repo": lambda: state.claims,
    }.items():
        setattr(deps, name, value)
    monkeypatch.setattr(watering_deferral_tasks, "today_utc", lambda: TODAY)
    monkeypatch.setattr(notification_tasks, "today_utc", lambda: TODAY)
    return module, state


def _follow(sent: list[Any], *, start: Any) -> list[str]:
    """Run *start*, then every message it and its successors queue; the names in order."""
    links = {
        "app.tasks.irrigation_tasks.compute_irrigation_demand": importlib.import_module(
            "app.tasks.irrigation_tasks"
        ).compute_irrigation_demand,
        "app.tasks.watering_deferral_tasks.defer_watering_tasks": watering_deferral_tasks.defer_watering_tasks,
        "notifications.dispatch_due_care": notification_tasks.dispatch_due_care_notifications,
        "notifications.send_daily_summary": notification_tasks.send_daily_summary,
    }
    start()
    done = 0
    while done < len(sent):
        message = sent[done]
        links[message.name](**message.kwargs)
        done += 1
    return [message.name.rsplit(".", 1)[-1] for message in sent]


class TestAMorningAfterRain:
    @pytest.mark.parametrize("day_offset", [0, -1], ids=["rain today", "rain yesterday, dry today"])
    @pytest.mark.parametrize("has_store", [True, False], ids=["store", "fallback"])
    def test_the_reminder_is_moved_and_not_sent(self, morning, sent_tasks, has_store: bool, day_offset: int) -> None:  # noqa: ANN001
        """#3266, acceptance-1: the balance reaches the reminder on the path production takes."""
        module, state = morning
        if not has_store:
            state.locations["loc1"] = _location()
        state.forecasts.put(_observed(TODAY, 0.0, NOW - timedelta(hours=1)))
        state.forecasts.put(_observed(TODAY + timedelta(days=day_offset), 45.0, NOW - timedelta(hours=1)))
        if has_store and day_offset:
            module.compute_irrigation_demand()  # a first day has no yesterday to credit; give it one
            sent_tasks.clear()
            _yesterday_as_first_day(state)

        links = _follow(sent_tasks, start=lambda: module.compute_irrigation_demand(chain_day=CHAIN_DAY))

        (reminder,) = state.tasks.store
        assert links == ["defer_watering_tasks", "dispatch_due_care", "send_daily_summary"]
        assert reminder.due_date.date() > TODAY
        assert reminder.watering_deferral.rain_mm == 45.0
        assert reminder.watering_deferral.rain_day == TODAY + timedelta(days=day_offset)
        assert state.notified.dispatched == []

    def test_announced_rain_alone_leaves_the_reminder_and_sends_it(self, morning, sent_tasks) -> None:  # noqa: ANN001
        """acceptance-3."""
        module, state = morning
        for row in list(state.forecasts.rows.values()):
            state.forecasts.put(row.model_copy(update={"precipitation_mm": 40.0}))

        _follow(sent_tasks, start=lambda: module.compute_irrigation_demand(chain_day=CHAIN_DAY))

        assert state.tasks.store[0].watering_deferral is None
        assert state.notified.dispatched == ["p1"]
        assert state.notified.summaries == 1

    def test_a_plant_in_no_run_keeps_its_reminder(self, morning, sent_tasks) -> None:  # noqa: ANN001
        """acceptance-6: without a demand record nothing is deferred; its reminder goes out at the chain's end."""
        module, state = morning
        state.forecasts.put(_observed(TODAY, 45.0, NOW - timedelta(hours=1)))
        state.tasks.store.append(_watering_task("indoor-reminder", plant="p-indoor"))

        _follow(sent_tasks, start=lambda: module.compute_irrigation_demand(chain_day=CHAIN_DAY))

        assert state.notified.dispatched == ["p-indoor"]

    def test_a_run_after_a_weather_fetch_defers_and_sends_nothing(self, morning, sent_tasks) -> None:  # noqa: ANN001
        module, state = morning
        state.forecasts.put(_observed(TODAY, 45.0, NOW - timedelta(hours=1)))

        links = _follow(sent_tasks, start=module.compute_irrigation_demand)

        assert links == ["defer_watering_tasks"]
        assert state.tasks.store[0].watering_deferral is not None


def _yesterday_as_first_day(state: Any) -> None:
    """Re-date the stored first computation to yesterday, as the task itself would have written it then."""
    record = state.demands.on(TODAY)
    state.demands.rows.clear()
    state.demands.upsert(record.model_copy(update={"demand_date": TODAY - timedelta(days=1)}))


class TestOncePerMorning:
    def test_the_deadline_sends_nothing_after_the_chain(self, morning) -> None:  # noqa: ANN001
        _module, state = morning
        notification_tasks.dispatch_due_care_notifications(chain_day=CHAIN_DAY)

        assert notification_tasks.dispatch_due_care_notifications()["reason"] == "already_sent"
        assert state.notified.dispatched == ["p1"]

    def test_the_chain_sends_nothing_after_the_deadline(self, morning, sent_tasks) -> None:  # noqa: ANN001
        _module, state = morning
        notification_tasks.dispatch_due_care_notifications()
        notification_tasks.send_daily_summary()
        sent_tasks.clear()

        assert notification_tasks.dispatch_due_care_notifications(chain_day=CHAIN_DAY)["status"] == "skipped"
        assert notification_tasks.send_daily_summary(chain_day=CHAIN_DAY)["status"] == "skipped"
        assert (state.notified.dispatched, state.notified.summaries) == (["p1"], 1)
        assert sent_tasks == []

    def test_a_message_of_another_day_sends_nothing_and_claims_nothing(self, morning) -> None:  # noqa: ANN001
        _module, state = morning

        assert notification_tasks.dispatch_due_care_notifications(chain_day="2026-07-05")["reason"] == "stale_chain"
        assert state.claims.days == {}

    def test_a_failed_send_gives_the_claim_back_for_the_deadline(self, morning, monkeypatch) -> None:  # noqa: ANN001
        _module, state = morning
        send = notification_tasks._dispatch_due_care
        monkeypatch.setattr(notification_tasks, "_dispatch_due_care", MagicMock(side_effect=RuntimeError("db")))
        with pytest.raises(RuntimeError):
            notification_tasks.dispatch_due_care_notifications(chain_day=CHAIN_DAY)
        monkeypatch.setattr(notification_tasks, "_dispatch_due_care", send)

        assert notification_tasks.dispatch_due_care_notifications()["status"] != "skipped"
        assert state.notified.dispatched == ["p1"]

    @pytest.mark.parametrize("broken", ["send", "read"])
    def test_when_every_tenant_fails_the_deadline_still_sends(self, morning, monkeypatch, broken: str) -> None:  # noqa: ANN001
        """The loop skips a failing tenant; when none is left, the morning counts as not sent."""
        _module, state = morning
        with monkeypatch.context() as patch:
            if broken == "send":
                patch.setattr(state.notified, "failure", RuntimeError("smtp"))
            else:
                patch.setattr(state.tasks, "list_open_care_reminders_due", MagicMock(side_effect=RuntimeError("db")))
            with pytest.raises(RuntimeError, match="all 1 tenants"):
                notification_tasks.dispatch_due_care_notifications(chain_day=CHAIN_DAY)
        assert state.claims.days == {}

        assert notification_tasks.dispatch_due_care_notifications()["status"] == "complete"
        assert state.notified.dispatched == ["p1"]

    def test_one_tenant_that_was_sent_keeps_the_claim(self, morning) -> None:  # noqa: ANN001
        """Sending again would repeat the reminders of the tenant that worked."""
        _module, state = morning
        tenants = sys.modules["app.common.dependencies"].get_tenant_repo()
        broken = tenants.get_by_key("t1").model_copy(update={"key": "t0"})
        rows = [broken, tenants.get_by_key("t1")]
        tenants.get_all.side_effect = lambda offset=0, limit=1000, **_k: (rows[offset : offset + limit], 2)
        read = state.tasks.list_open_care_reminders_due

        def _read(**window: Any) -> list[Any]:
            if window["tenant_key"] == "t0":
                raise RuntimeError("db")
            return read(**window)

        state.tasks.list_open_care_reminders_due = _read

        assert notification_tasks.dispatch_due_care_notifications(chain_day=CHAIN_DAY)["status"] == "complete"
        assert state.claims.is_finished("dispatch_due_care", TODAY)
        assert state.notified.dispatched == ["p1"]

    def test_a_send_that_was_cut_off_is_reported_and_not_repeated(self, morning) -> None:  # noqa: ANN001
        _module, state = morning
        state.notified.failure = SoftTimeLimitExceeded()
        with pytest.raises(SoftTimeLimitExceeded):
            notification_tasks.dispatch_due_care_notifications(chain_day=CHAIN_DAY)
        state.notified.failure = None

        with capture_logs() as logs:
            assert notification_tasks.dispatch_due_care_notifications()["reason"] == "already_sent"

        errors = [(e["event"], e["kind"], e["day"]) for e in logs if e["log_level"] == "error"]
        assert errors == [("morning_send_unfinished", "dispatch_due_care", CHAIN_DAY)]
        assert state.notified.dispatched == []

    def test_a_finished_send_is_no_error_at_the_deadline(self, morning) -> None:  # noqa: ANN001
        notification_tasks.dispatch_due_care_notifications(chain_day=CHAIN_DAY)

        with capture_logs() as logs:
            notification_tasks.dispatch_due_care_notifications()

        assert [e for e in logs if e["log_level"] == "error"] == []

    def test_without_a_chain_nothing_is_claimed_or_queued(self, morning, sent_tasks, monkeypatch) -> None:  # noqa: ANN001
        _module, state = morning
        monkeypatch.setattr(settings, "weather_enabled", False)

        notification_tasks.dispatch_due_care_notifications()

        assert state.notified.dispatched == ["p1"]
        assert (state.claims.days, sent_tasks) == ({}, [])


class TestTheDeferralLink:
    @pytest.fixture
    def service(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        service = MagicMock()
        tenants = MagicMock()
        tenants.keys_in_status.return_value = {"t1": TenantStatus.ACTIVE, "t2": TenantStatus.ACTIVE}
        deps = ModuleType("app.common.dependencies")
        deps.get_tenant_repo = lambda: tenants  # type: ignore[attr-defined]
        deps.get_watering_deferral_service = lambda: service  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)
        monkeypatch.setattr(settings, "weather_enabled", True)
        monkeypatch.setattr(settings, "irrigation_demand_enabled", True)
        return service

    def test_one_failing_tenant_does_not_keep_the_others(self, service: MagicMock, sent_tasks) -> None:  # noqa: ANN001
        service.defer_for_tenant.side_effect = [RuntimeError("boom"), DeferralRun(examined=2, moved=1)]

        result = watering_deferral_tasks.defer_watering_tasks(chain_day=CHAIN_DAY)

        assert (result["moved"], result["failed"]) == (1, 1)
        assert [m.name for m in sent_tasks] == ["notifications.dispatch_due_care"]

    def test_out_of_time_it_hands_nothing_on(self, service: MagicMock, sent_tasks) -> None:  # noqa: ANN001
        service.defer_for_tenant.side_effect = SoftTimeLimitExceeded()

        with pytest.raises(SoftTimeLimitExceeded):
            watering_deferral_tasks.defer_watering_tasks(chain_day=CHAIN_DAY)
        assert sent_tasks == []


class TestTheRainReadLink:
    @pytest.fixture
    def fetch(self, monkeypatch: pytest.MonkeyPatch) -> MagicMock:
        fetch = MagicMock()
        deps = ModuleType("app.common.dependencies")
        deps.get_weather_fetch_service = lambda: fetch  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)
        monkeypatch.setattr(settings, "weather_enabled", True)
        monkeypatch.setattr(settings, "irrigation_demand_enabled", True)
        monkeypatch.setattr(weather_tasks.time, "sleep", lambda _s: None)
        monkeypatch.setattr(
            weather_tasks, "_read_measured_rain_of_every_site", MagicMock(return_value={"status": "ok"})
        )
        return fetch

    def test_it_waits_for_a_running_fetch_then_reads_under_the_lock(self, fetch: MagicMock, sent_tasks) -> None:  # noqa: ANN001
        fetch.acquire_run_lock.side_effect = [None, None, "token"]

        assert weather_tasks.read_measured_rain(morning_chain=True)["status"] == "ok"
        fetch.release_run_lock.assert_called_once_with("token")
        assert [m.name for m in sent_tasks] == ["app.tasks.irrigation_tasks.compute_irrigation_demand"]
        assert set(sent_tasks[0].kwargs) == {"chain_day"}

    def test_a_fetch_that_does_not_end_is_left_to_read_and_the_chain_goes_on(self, fetch, sent_tasks) -> None:  # noqa: ANN001
        fetch.acquire_run_lock.return_value = None

        assert weather_tasks.read_measured_rain(morning_chain=True)["reason"] == "fetch_running"
        assert len(sent_tasks) == 1

    def test_started_by_hand_it_queues_nothing(self, fetch: MagicMock, sent_tasks) -> None:  # noqa: ANN001
        fetch.acquire_run_lock.return_value = "token"
        weather_tasks.read_measured_rain()

        assert sent_tasks == []

    def test_the_lock_is_released_when_the_read_fails(self, fetch: MagicMock, monkeypatch) -> None:  # noqa: ANN001
        fetch.acquire_run_lock.return_value = "token"
        monkeypatch.setattr(weather_tasks, "_read_measured_rain_of_every_site", MagicMock(side_effect=RuntimeError))

        with pytest.raises(RuntimeError):
            weather_tasks.read_measured_rain(morning_chain=True)
        fetch.release_run_lock.assert_called_once_with("token")


class TestTheClock:
    def test_the_links_before_the_dispatch_end_before_the_deadline(self) -> None:
        links = (morning_chain.READ_LIMITS, morning_chain.DEMAND_LIMITS, morning_chain.DEFERRAL_LIMITS)
        budget = sum(limits["time_limit"] for limits in links)
        start, deadline = (h * 60 + m for h, m in (morning_chain.CHAIN_START_UTC, morning_chain.DISPATCH_DEADLINE_UTC))

        assert budget < (deadline - start) * 60
        assert all(limits["soft_time_limit"] < limits["time_limit"] for limits in links)
        assert morning_chain.READ_LIMITS["soft_time_limit"] > weather_tasks._LOCK_WAIT_SECONDS

    def test_it_starts_after_the_default_quiet_hours_in_winter(self) -> None:
        """07:00 Europe/Berlin is 06:00 UTC in winter; a reminder sent inside the quiet hours is parked."""
        from zoneinfo import ZoneInfo

        hour, minute = morning_chain.CHAIN_START_UTC
        local = datetime(2026, 1, 15, hour, minute, tzinfo=UTC).astimezone(ZoneInfo("Europe/Berlin"))
        assert (local.hour, local.minute) >= (7, 0)

    @pytest.mark.parametrize("enabled", [True, False])
    def test_the_schedule_with_and_without_a_chain(self, enabled: bool) -> None:
        """Read in a fresh interpreter: the flagged beats are registered once, when ``app.tasks`` is imported."""
        script = (
            "import json; from app.tasks import celery_app\n"
            "print(json.dumps({name: [min(e['schedule'].hour), min(e['schedule'].minute), e.get('kwargs'), "
            "e.get('options')] for name, e in celery_app.conf.beat_schedule.items() "
            "if name.startswith(('morning-', 'notifications-d'))}))"
        )
        env = {**os.environ, "WEATHER_ENABLED": str(enabled).lower(), "IRRIGATION_DEMAND_ENABLED": "true"}
        run = subprocess.run(  # noqa: S603 — this interpreter, a constant script
            [sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True, timeout=60
        )
        schedule = json.loads(run.stdout.splitlines()[-1])

        assert schedule["notifications-daily-summary"][:2] == [6, 30]
        assert schedule["notifications-dispatch-care-daily"][:2] == ([6, 25] if enabled else [6, 5])
        assert schedule.get("morning-care-chain-daily") == (
            [6, 5, {"morning_chain": True}, dict(morning_chain.READ_LIMITS)] if enabled else None
        )
