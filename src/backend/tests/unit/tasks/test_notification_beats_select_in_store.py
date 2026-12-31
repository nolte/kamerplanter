"""MT-032 (#2128): the care notification beats select the due reminders in the store, one tenant at a time.

``notifications.dispatch_due_care`` and ``notifications.send_daily_summary`` read the WHOLE
``tasks`` collection of every tenant (``get_all_pages(task_repo, all_tenants=True)``) into
the worker and picked out the open care reminders of the day in Python. Worker memory grew
with the installation's total task count, and one daily run held every tenant's tasks at
once. They now ask ``list_open_care_reminders_due`` once per active tenant, with the day's
window, and finish a tenant before the next one is read.

``CareReminderStore.get_all`` raises, so the old read is a failure here rather than a
double that would have answered it. The query's own semantics are measured against the
server in ``tests/integration/test_care_reminders_due_query.py``.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from types import ModuleType
from unittest.mock import MagicMock

import pytest
from celery.exceptions import SoftTimeLimitExceeded

from app.common.enums import TenantStatus, TenantType
from app.domain.models.tenant import Tenant
from tests.support.care_reminder_store import CareReminderStore

NOW = datetime.now(UTC)
DAY_START = datetime(NOW.year, NOW.month, NOW.day, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _production_clock_on_the_test_day(monkeypatch: pytest.MonkeyPatch) -> None:
    """The module fixes its day at import; the task reads the clock at call time.

    A run that crosses UTC midnight between collection and this test would ask for
    another day than the seeded one (CI red at 00:06 UTC, 2026-11-05).
    """
    monkeypatch.setattr("app.tasks.notification_tasks.today_utc", lambda: DAY_START.date())


DAY_END = datetime(NOW.year, NOW.month, NOW.day, 23, 59, 59, tzinfo=UTC)


def _tenant(key: str, status: TenantStatus = TenantStatus.ACTIVE) -> Tenant:
    return Tenant(
        _key=key, name=key, slug=key, tenant_type=TenantType.ORGANIZATION, owner_user_key="owner", status=status
    )


def _reminder(key: str, tenant: str, due: datetime) -> dict:
    return {
        "_key": key,
        "category": "care_reminder",
        "status": "pending",
        "due_date": due.isoformat(),
        "priority": "medium",
        "name": f"Plant {key} — watering",
        "plant_key": f"p-{key}",
        "assigned_to": "member",
        "tenant_key": tenant,
    }


class _Tenants:
    def __init__(self, *tenants: Tenant) -> None:
        self.stored = {t.key: t for t in tenants}

    def get_by_key(self, key: str) -> Tenant | None:
        return self.stored.get(key)

    def get_all(self, offset: int = 0, limit: int = 1000, **_kwargs):  # noqa: ANN201 - the paging contract
        rows = list(self.stored.values())
        return rows[offset : offset + limit], len(rows)


class _Journal:
    """Records the order of store reads and sends, to show one tenant is finished before the next is read."""

    def __init__(self, store: CareReminderStore) -> None:
        self.events: list[tuple[str, str]] = []
        self._store = store
        self.announced: dict[str, list[str]] = {}

    def list_open_care_reminders_due(self, **kwargs):  # noqa: ANN003, ANN201
        self.events.append(("read", kwargs["tenant_key"]))
        return self._store.list_open_care_reminders_due(**kwargs)

    def get_all(self, *args, **kwargs):  # noqa: ANN002, ANN003, ANN201
        return self._store.get_all(*args, **kwargs)

    def announce_due_reminders(self, tasks: list[dict], *, tenant_key: str, is_active_member) -> None:  # noqa: ANN001
        self.announced[tenant_key] = [task["_key"] for task in tasks]

    async def send_care_notifications(self, tenant_key: str, tasks: list[dict]) -> dict:
        self.events.append(("send", tenant_key))
        return {"users_notified": 1, "total_sent": len(tasks)}

    def get_preferences(self, _user_key: str):  # noqa: ANN201
        prefs = MagicMock()
        prefs.daily_summary.enabled = True
        return prefs

    async def send_notification(self, **kwargs) -> None:  # noqa: ANN003
        self.events.append(("send", kwargs["tenant_key"]))


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch):  # noqa: ANN201
    store = CareReminderStore(
        [
            _reminder("a-today", "t-a", DAY_START + timedelta(hours=6)),
            _reminder("a-overdue", "t-a", DAY_START - timedelta(days=2)),
            _reminder("b-today", "t-b", DAY_START + timedelta(hours=9)),
            _reminder("closed-today", "t-closed", DAY_START + timedelta(hours=6)),
        ]
    )
    journal = _Journal(store)
    deps = ModuleType("app.common.dependencies")
    deps.get_task_repo = MagicMock(return_value=journal)  # type: ignore[attr-defined]
    deps.get_notification_service = MagicMock(return_value=journal)  # type: ignore[attr-defined]
    care = MagicMock()
    care.announce_due_reminders = journal.announce_due_reminders
    deps.get_care_reminder_service = MagicMock(return_value=care)  # type: ignore[attr-defined]
    deps.get_membership_repo = MagicMock(  # type: ignore[attr-defined]
        return_value=MagicMock(get_by_user_and_tenant=lambda *_a: MagicMock(is_active=True))
    )
    deps.get_tenant_repo = MagicMock(  # type: ignore[attr-defined]
        return_value=_Tenants(_tenant("t-a"), _tenant("t-b"), _tenant("t-closed", TenantStatus.SUSPENDED))
    )
    monkeypatch.setitem(sys.modules, "app.common.dependencies", deps)
    return store, journal


def test_the_dispatch_announces_everything_due_and_sends_the_reminders_of_today(world) -> None:
    """One read per active tenant: overdue reminders are announced in the app too, only today's are sent (#3397)."""
    store, journal = world
    from app.tasks.notification_tasks import dispatch_due_care_notifications

    result = dispatch_due_care_notifications()

    assert store.asked == [("t-a", None, DAY_END), ("t-b", None, DAY_END)]
    assert journal.announced == {"t-a": ["a-today", "a-overdue"], "t-b": ["b-today"]}
    assert result["tasks_found"] == 2


def test_the_daily_summary_asks_without_a_lower_bound_so_overdue_reminders_count(world) -> None:
    store, _journal = world
    from app.tasks.notification_tasks import send_daily_summary

    result = send_daily_summary()

    assert store.asked == [("t-a", None, DAY_END), ("t-b", None, DAY_END)]
    assert result["summaries_sent"] == 2


@pytest.mark.parametrize("beat", ["dispatch_due_care_notifications", "send_daily_summary"])
def test_a_tenant_is_sent_before_the_next_tenant_is_read(world, beat: str) -> None:
    """The worker holds one tenant's due reminders at a time, not the installation's."""
    _store, journal = world
    import app.tasks.notification_tasks as module

    getattr(module, beat)()

    assert journal.events == [("read", "t-a"), ("send", "t-a"), ("read", "t-b"), ("send", "t-b")]


@pytest.mark.parametrize("beat", ["dispatch_due_care_notifications", "send_daily_summary"])
def test_a_tenant_whose_read_fails_does_not_silence_the_tenants_after_it(world, beat: str) -> None:
    """Security review SEC-003: one bad tenant (an unreadable row, a failing query) is skipped, not fatal."""
    store, journal = world
    import app.tasks.notification_tasks as module

    def failing_for_t_a(**kwargs):  # noqa: ANN003, ANN202
        journal.events.append(("read", kwargs["tenant_key"]))
        if kwargs["tenant_key"] == "t-a":
            raise ValueError("a stored task the model refuses")
        return store.list_open_care_reminders_due(**kwargs)

    journal.list_open_care_reminders_due = failing_for_t_a

    getattr(module, beat)()

    assert journal.events == [("read", "t-a"), ("read", "t-b"), ("send", "t-b")]


def test_a_due_entry_names_its_task(world) -> None:
    """The batch can only tie a notification to its task if the entry carries the key (#3397)."""
    store, _journal = world
    from app.tasks.notification_tasks import _due_care_entries

    rows = store.list_open_care_reminders_due(tenant_key="t-a", due_until=DAY_END)
    entries = _due_care_entries(rows, "t-a", lambda *_pair: True, DAY_START, DAY_END)

    assert [entry["task_key"] for entry in entries] == ["a-today"]


class TestTheDueTasks:
    """#3473: the morning dispatch announces the tasks due today, of each active tenant, beside the care reminders."""

    @pytest.fixture
    def tasks(self, world) -> MagicMock:  # noqa: ANN001
        service = MagicMock()
        service.announce_due_tasks.return_value = 1
        sys.modules["app.common.dependencies"].get_task_service = lambda: service  # type: ignore[attr-defined]
        return service

    def test_every_active_tenant_is_asked_once(self, tasks: MagicMock) -> None:
        from app.tasks.notification_tasks import dispatch_due_care_notifications

        dispatch_due_care_notifications()

        assert [call.kwargs for call in tasks.announce_due_tasks.call_args_list] == [
            {"tenant_key": "t-a"},
            {"tenant_key": "t-b"},
        ]

    def test_a_failing_tenant_costs_neither_the_next_one_nor_the_care_reminders(self, world, tasks: MagicMock) -> None:  # noqa: ANN001
        _store, journal = world
        tasks.announce_due_tasks.side_effect = RuntimeError("db")
        from app.tasks.notification_tasks import dispatch_due_care_notifications

        assert dispatch_due_care_notifications()["tenants_processed"] == 2

        assert tasks.announce_due_tasks.call_count == 2
        assert ("send", "t-a") in journal.events

    def test_the_care_reminders_of_every_tenant_go_out_first(self, world, tasks: MagicMock) -> None:  # noqa: ANN001
        """A run that hits its time limit among the tasks has sent the care reminders."""
        _store, journal = world
        tasks.announce_due_tasks.side_effect = lambda *, tenant_key: journal.events.append(("tasks", tenant_key)) or 1
        from app.tasks.notification_tasks import dispatch_due_care_notifications

        dispatch_due_care_notifications()

        kinds = [event[0] for event in journal.events]
        assert kinds.index("tasks") > max(place for place, kind in enumerate(kinds) if kind == "send")

    def test_a_run_that_is_out_of_time_stops(self, tasks: MagicMock) -> None:
        tasks.announce_due_tasks.side_effect = SoftTimeLimitExceeded()
        from app.tasks.notification_tasks import dispatch_due_care_notifications

        with pytest.raises(SoftTimeLimitExceeded):
            dispatch_due_care_notifications()
