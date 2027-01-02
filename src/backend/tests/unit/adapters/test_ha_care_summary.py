"""#3466 — Home Assistant gets one summary for the care reminders of two or more plants.

The real ``NotificationEngine`` and the real channel, driven through the real
``NotificationService.send_care_notifications`` (what the morning beat calls), against a recording Home Assistant.
The reminders are therefore built the way production builds them: the merge never ran there because its test had
invented their type.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.data_access.arango.notification_repository import ArangoNotificationRepository
from app.data_access.external.ha_care_summary import REMINDER_LABELS, persistent_notification_id
from app.data_access.external.ha_notification_channel import HomeAssistantNotificationChannel
from app.data_access.external.inapp_notification_channel import InAppNotificationChannel
from app.domain.engines.notification_channel_registry import NotificationChannelRegistry
from app.domain.engines.notification_engine import NotificationEngine
from app.domain.models.notification import (
    CARE_TYPE_PREFIX,
    BatchingPreference,
    ChannelPreference,
    ChannelResult,
    Notification,
    NotificationPreferences,
    NotificationStatus,
    NotificationUrgency,
)
from app.domain.services.notification_service import NotificationService
from tests.support.ha_entity_grants import grant_service


class _HomeAssistant:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.banners: list[dict[str, Any]] = []
        self.pushes: list[dict[str, Any]] = []
        self.spoken: list[dict[str, Any]] = []
        self.dismissed: list[str] = []
        self.refuses: str | None = None

    async def fire_event(self, event_type: str, data: dict[str, Any]) -> None:
        if self.refuses is not None and self.refuses in json.dumps(data):
            raise ConnectionError("unreachable")
        self.events.append((event_type, data))

    async def create_persistent_notification(self, **banner: Any) -> None:
        self.banners.append(banner)

    async def dismiss_persistent_notification(self, notification_id: str) -> None:
        self.dismissed.append(notification_id)

    async def call_service(self, domain: str, _service: str, data: dict[str, Any]) -> None:
        (self.pushes if domain == "notify" else self.spoken).append(data)


@pytest.fixture(autouse=True)
def _own_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """The registry keeps its channels on the class; nothing registered here may outlive its test."""
    monkeypatch.setattr(NotificationChannelRegistry, "_channels", {})


class _World:
    def __init__(
        self, locale: str = "de", channels: tuple[str, ...] = ("home_assistant",), batching: bool | None = None
    ) -> None:
        self.ha = _HomeAssistant()
        self.rows: list[Notification] = []
        repo = MagicMock()
        repo.create.side_effect = lambda n: self.rows.append(n) or n
        self.registry = NotificationChannelRegistry()
        self.registry.register(
            HomeAssistantNotificationChannel(
                self.ha,  # type: ignore[arg-type]
                ha_entity_grants=grant_service({"t1": {"notify.notify", "media_player.tent"}, "t2": {"notify.notify"}}),
            )
        )
        preferences = MagicMock()
        preferences.get_by_user.return_value = NotificationPreferences(
            channels={key: ChannelPreference(enabled=True) for key in channels},
            **({} if batching is None else {"batching": BatchingPreference(enabled=batching)}),
        )
        self.preferences = preferences
        users = MagicMock()
        users.get_by_key.return_value = SimpleNamespace(locale=locale)
        self.engine = NotificationEngine(repo, preferences, self.registry, MagicMock(), user_repo=users)
        self.service = NotificationService(self.engine, repo, preferences)

    def send(self, *tasks: dict[str, Any], tenant: str = "t1") -> None:
        asyncio.run(self.service.send_care_notifications(tenant, list(tasks)))


def _due(plant: str | None, kind: str | None = "watering", *, user: str = "u1", urgency: str = "due_today") -> dict:
    return {
        "user_key": user,
        "task_key": f"task-{plant}-{kind}",
        "plant_key": plant,
        "plant_name": f"Plant {plant}",
        "reminder_type": kind,
        "urgency": urgency,
        "due_date": "2026-12-30T00:00:00+00:00",
    }


def test_two_plants_become_one_summary_without_an_action() -> None:
    world = _World()

    world.send(_due("p1"), _due("p2", "fertilizing"))

    ((event_type, event),) = world.ha.events
    assert (event_type, event["type"]) == ("kamerplanter_care_summary", "care_summary")
    assert "actions" not in event
    assert event["title"] == "Pflege-Zusammenfassung (2 Aufgaben)"
    assert event["body"] == "- Plant p1: Gießen\n- Plant p2: Düngen"
    assert len(world.ha.banners) == len(world.ha.pushes) == 1
    assert "actions" not in world.ha.pushes[0]["data"]


def test_the_summary_event_lets_an_automation_act_on_every_reminder() -> None:
    world = _World()

    world.send(_due("p1"), _due("p2", "fertilizing"))

    data = world.ha.events[0][1]["data"]
    assert data["plant_keys"] == ["p1", "p2"]
    assert data["notification_keys"] == [row.key for row in world.rows]
    assert all(data["notification_keys"])
    assert data["reminders"][0] == {
        "notification_key": world.rows[0].key,
        "type": f"{CARE_TYPE_PREFIX}watering",
        "plant_name": "Plant p1",
        "urgency": "normal",
        "plant_key": "p1",
        "reminder_type": "watering",
        "task_key": "task-p1-watering",
        "due_date": "2026-12-30T00:00:00+00:00",
    }


def test_a_single_reminder_keeps_its_confirm_action_and_names_its_row() -> None:
    world = _World()

    world.send(_due("p1"))

    ((event_type, event),) = world.ha.events
    assert event_type == "kamerplanter_notification"
    assert [a["action_id"] for a in event["actions"]] == ["confirm"]
    assert event["notification_key"] and event["notification_key"] == world.rows[0].key


def test_two_reminders_of_one_plant_stay_two_messages() -> None:
    world = _World()

    world.send(_due("p1"), _due("p1", "fertilizing"))

    assert [event["type"] for _, event in world.ha.events] == ["care.watering", "care.fertilizing"]
    assert all(event["actions"] for _, event in world.ha.events)
    assert len({banner["notification_id"] for banner in world.ha.banners}) == 2


def test_a_summary_names_a_plant_once_with_everything_it_needs() -> None:
    world = _World(locale="en")

    world.send(_due("p1"), _due("p2"), _due("p1", "fertilizing"), _due(None, None))

    event = world.ha.events[0][1]
    assert event["title"] == "Care summary (4 tasks)"
    assert event["body"] == "- Plant p1: Watering, Fertilizing\n- Plant p2: Watering\n- Plant None: Care"
    assert (event["data"]["count"], event["data"]["plant_count"]) == (4, 3)


def test_the_highest_urgency_wins_and_leads_a_long_list() -> None:
    world = _World()

    world.send(*[_due(f"p{i}") for i in range(14)], _due("late", urgency="overdue"))

    event = world.ha.events[0][1]
    lines = event["body"].splitlines()
    assert event["urgency"] == "high"
    assert lines[0] == "- Plant late: Gießen"
    assert (len(lines), lines[-1]) == (11, "- und 5 weitere")
    assert len(event["data"]["plant_keys"]) == len(event["data"]["reminders"]) == 15
    push = world.ha.pushes[0]["data"]
    assert push["importance"] == "high"
    assert not {"plant_keys", "notification_keys", "reminders"} & set(push)


def test_users_and_tenants_get_their_own_summary() -> None:
    world = _World()

    world.send(_due("p1"), _due("p2"), _due("p3", user="u2"), _due("p4", user="u2"))
    world.send(_due("p5"), _due("p6"), tenant="t2")

    assert [event["data"]["plant_keys"] for _, event in world.ha.events] == [["p1", "p2"], ["p3", "p4"], ["p5", "p6"]]
    assert len({banner["notification_id"] for banner in world.ha.banners}) == 3


def test_the_channel_never_mixes_owners_whatever_it_is_handed() -> None:
    ha = _HomeAssistant()
    channel = HomeAssistantNotificationChannel(ha, ha_entity_grants=grant_service({"t1": {"notify.notify"}}))  # type: ignore[arg-type]
    batch = [
        Notification(
            _key=f"{tenant}-{user}-{plant}",
            tenant_key=tenant,
            user_key=user,
            notification_type=f"{CARE_TYPE_PREFIX}watering",
            title=plant,
            body=plant,
            data={"plant_key": plant},
        )
        for tenant, user, plant in [("t1", "u1", "a"), ("t2", "u1", "b"), ("t1", "u1", "c"), ("t1", "u2", "d")]
    ]

    result = asyncio.run(channel.send_batch(batch, {}))

    assert [event["type"] for _, event in ha.events] == ["care_summary", "care.watering", "care.watering"]
    assert ha.events[0][1]["data"]["plant_keys"] == ["a", "c"]
    # t2 was granted no notify service: only its own reminder failed.
    assert result.failed_notification_keys == ["t2-u1-b"]


def test_the_next_mornings_summary_replaces_the_banner() -> None:
    world = _World()

    world.send(_due("p1"), _due("p2"))
    world.send(_due("p3"), _due("p4"))
    world.send(_due("p1"))
    world.send(_due("p1"))

    ids = [banner["notification_id"] for banner in world.ha.banners]
    assert ids[0] == ids[1] and ids[2] == ids[3] and ids[0] != ids[2]


def _other(tenant: str, user: str, kind: str = "system.test", key: str | None = None) -> Notification:
    return Notification(_key=key, tenant_key=tenant, user_key=user, notification_type=kind, title="x", body="x")


def test_other_banners_neither_collide_across_owners_nor_pile_up() -> None:
    assert persistent_notification_id(_other("t1", "u1")) != persistent_notification_id(_other("t2", "u1"))
    assert persistent_notification_id(_other("t1", "u1")) != persistent_notification_id(_other("t1", "u2"))
    daily = [persistent_notification_id(_other("t1", "u1", "system.daily_summary", key)) for key in ("a", "b")]
    assert daily[0] == daily[1]
    frost = [persistent_notification_id(_other("t1", "u1", "frost_forecast_warning", key)) for key in ("a", "b")]
    assert frost == ["kamerplanter_a", "kamerplanter_b"]


def test_every_member_of_a_failed_summary_is_failed() -> None:
    world = _World()
    world.ha.refuses = "care_summary"

    world.send(_due("p1"), _due("p2"))

    assert [(r.status, r.channels_sent, r.channels_failed) for r in world.rows] == [
        (NotificationStatus.FAILED, [], ["home_assistant"])
    ] * 2


def test_one_failed_message_does_not_fail_the_other() -> None:
    world = _World()
    world.ha.refuses = "care.fertilizing"

    world.send(_due("p1"), _due("p1", "fertilizing"))

    assert [(r.status, r.channels_sent) for r in world.rows] == [
        (NotificationStatus.DELIVERED, ["home_assistant"]),
        (NotificationStatus.FAILED, []),
    ]


@pytest.mark.parametrize("batching", [True, False])
def test_another_channel_still_gets_every_reminder(batching: bool) -> None:
    """The summary is Home Assistant's; mail and push receive the members, and theirs is a result of its own."""
    world = _World(channels=("home_assistant", "email"))
    world.ha.refuses = "care_summary"
    received: list[Notification] = []

    async def send(notification: Notification, _config: dict) -> ChannelResult:
        received.append(notification)
        return ChannelResult(channel_key="email", success=True)

    async def send_batch(notifications: list[Notification], _config: dict) -> ChannelResult:
        received.extend(notifications)
        return ChannelResult(channel_key="email", success=True)

    world.registry.register(
        MagicMock(channel_key="email", supports_batching=batching, send=send, send_batch=send_batch)
    )
    world.engine.resolve_email_recipient = lambda _user: "u1@example.invalid"  # type: ignore[method-assign]

    world.send(_due("p1"), _due("p2"))

    assert [n.notification_type for n in received] == ["care.watering"] * 2
    assert all(n.actions for n in received)
    assert [(r.status, r.channels_sent, r.channels_failed) for r in world.rows] == [
        (NotificationStatus.DELIVERED, ["email"], ["home_assistant"])
    ] * 2


def test_a_channel_that_sends_one_by_one_names_the_failed_member() -> None:
    """Browser push inherits this batch: one refused reminder must not mark the delivered one as failed."""

    class _OneByOne(InAppNotificationChannel):
        async def send(self, notification: Notification, channel_config: dict) -> ChannelResult:
            return ChannelResult(channel_key=self.channel_key, success=notification.key != "b")

    batch = [_other("t1", "u1", key=key) for key in ("a", "b")]

    result = asyncio.run(_OneByOne().send_batch(batch, {}))

    assert (result.success, result.failed_notification_keys) == (False, ["b"])


def test_a_tap_on_the_push_names_its_notification_and_task_on_both_platforms() -> None:
    """#3503: iOS hands back ``action_data`` only, Android what its push relay lets through, ``tag`` among it."""
    world = _World()

    world.send(_due("p1"))

    (row,) = world.rows
    data = world.ha.pushes[0]["data"]
    assert row.key
    assert data["action_data"] == {"notification_key": row.key, "task_key": "task-p1-watering"}
    assert data["tag"] == data["notification_key"] == row.key
    assert data["task_key"] == "task-p1-watering"
    # What a listener on the current action name and the Android channel relies on.
    assert [action["action"] for action in data["actions"]] == ["confirm"]
    assert data["channel"] == "kamerplanter"


def test_two_reminders_of_one_plant_stand_beside_each_other_on_the_phone() -> None:
    """A tag replaces the push with the same tag, so it has to differ per notification."""
    world = _World()

    world.send(_due("p1"), _due("p1", "fertilizing"))

    assert [push["data"]["tag"] for push in world.ha.pushes] == [row.key for row in world.rows]
    assert len({row.key for row in world.rows}) == 2


def test_the_summary_push_carries_no_identity_of_a_single_notification() -> None:
    world = _World()

    world.send(_due("p1"), _due("p2"))

    (push,) = world.ha.pushes
    assert push["data"].keys() == {"importance", "channel", "group", "count", "plant_count", "action_url"}


def test_batching_switched_off_keeps_every_reminder_with_its_action() -> None:
    world = _World(batching=False)

    world.send(_due("p1"), _due("p2", "fertilizing"))

    assert [(kind, event["type"]) for kind, event in world.ha.events] == [
        ("kamerplanter_notification", "care.watering"),
        ("kamerplanter_notification", "care.fertilizing"),
    ]
    assert [[a["action_id"] for a in event["actions"]] for _, event in world.ha.events] == [["confirm"]] * 2
    assert [event["notification_key"] for _, event in world.ha.events] == [row.key for row in world.rows]


@pytest.mark.parametrize("stored", ["switched on", "no preferences"])
def test_batching_is_on_unless_switched_off(stored: str) -> None:
    world = _World(batching=True)
    if stored == "no preferences":
        world.preferences.get_by_user.return_value = None

    world.send(_due("p1"), _due("p2"))

    assert [kind for kind, _ in world.ha.events] == ["kamerplanter_care_summary"]


def test_the_switch_does_not_reach_another_channel() -> None:
    """Mail and push are batched as before, whatever the switch says."""
    world = _World(batching=False)
    world.engine.resolve_email_recipient = lambda _user: "u1@example.invalid"  # type: ignore[method-assign]
    preferences = world.preferences.get_by_user.return_value

    assert world.engine.get_channel_config("u1", "home_assistant", preferences)["batching"] is False
    assert world.engine.get_channel_config("u1", "pwa", preferences) == {}
    assert world.engine.get_channel_config("u1", "email", preferences) == {"email": "u1@example.invalid"}


def test_a_row_that_cannot_be_stored_costs_neither_the_other_rows_nor_the_other_users() -> None:
    """The messages are out: an escaping error would release the morning's claim and send them all again."""
    world = _World()
    stored: list[str] = []

    def create(row: Notification) -> Notification:
        if row.data["plant_key"] == "p1":
            raise ConnectionError("database is gone")
        stored.append(row.data["plant_key"])
        return row

    world.engine._notification_repo.create.side_effect = create  # type: ignore[attr-defined]

    world.send(_due("p1"), _due("p2"), _due("p3", user="u2"))

    assert stored == ["p2", "p3"]
    assert len(world.ha.events) == 2


def test_storing_nothing_at_all_still_counts_as_sent() -> None:
    world = _World()
    world.engine._notification_repo.create.side_effect = ConnectionError("down")  # type: ignore[attr-defined]

    result = asyncio.run(world.service.send_care_notifications("t1", [_due("p1"), _due("p2")]))

    assert (result["status"], result["users_notified"], len(world.ha.events)) == ("complete", 1, 1)


def test_a_user_who_cannot_be_served_does_not_cost_the_next_one() -> None:
    world = _World()
    preferences = world.preferences.get_by_user.return_value
    world.preferences.get_by_user.side_effect = lambda user: (
        preferences if user == "u2" else (_ for _ in ()).throw(ConnectionError("down"))
    )

    world.send(_due("p1"), _due("p2", user="u2"))

    assert [row.user_key for row in world.rows] == ["u2"]


def test_a_task_that_cannot_be_announced_does_not_undo_what_an_earlier_user_got() -> None:
    world = _World()

    world.send(_due("p1"), _due("p2", "no-such-type", user="u2"))

    assert [row.user_key for row in world.rows] == ["u1"]


def test_a_failure_before_anything_was_sent_is_raised_so_the_morning_can_be_repeated() -> None:
    world = _World()
    world.preferences.get_by_user.side_effect = ConnectionError("down")

    with pytest.raises(ConnectionError):
        world.send(_due("p1"), _due("p2", user="u2"))

    assert world.ha.events == []


def test_a_channel_that_cannot_be_configured_does_not_undo_the_one_before() -> None:
    world = _World(channels=("home_assistant", "email"))
    world.registry.register(MagicMock(channel_key="email", supports_batching=True))
    world.engine.resolve_email_recipient = MagicMock(side_effect=ConnectionError("down"))  # type: ignore[method-assign]

    world.send(_due("p1"))

    assert [(r.channels_sent, r.channels_failed) for r in world.rows] == [(["home_assistant"], ["email"])]


def test_a_single_reminder_takes_down_the_summary_banner() -> None:
    world = _World()

    world.send(_due("p1"), _due("p2"))
    assert world.ha.dismissed == []
    world.send(_due("p1"))

    assert world.ha.dismissed == [world.ha.banners[0]["notification_id"]]


def test_a_failed_dismissal_does_not_fail_the_reminder() -> None:
    world = _World()

    async def refuse(_notification_id: str) -> None:
        raise ConnectionError("unreachable")

    world.ha.dismiss_persistent_notification = refuse  # type: ignore[method-assign]

    world.send(_due("p1"))

    assert world.rows[0].status == NotificationStatus.DELIVERED


@pytest.mark.parametrize(
    ("locale", "spoken"),
    [
        ("de", "Pflege-Zusammenfassung (3 Aufgaben). 2 Pflanzen brauchen Pflege."),
        ("en", "Care summary (3 tasks). 2 plants need care."),
    ],
)
def test_the_summary_is_spoken_as_a_count_not_as_a_list(locale: str, spoken: str) -> None:
    world = _World(locale=locale)
    world.preferences.get_by_user.return_value.channels["home_assistant"].config = {
        "tts_enabled": True,
        "tts_entity_id": "media_player.tent",
    }

    world.send(_due("p1"), _due("p1", "fertilizing"), _due("p2"))
    world.send(_due("p1"))

    assert [call["message"] for call in world.ha.spoken] == [spoken, "watering due: Plant p1"]


def test_the_repository_writes_the_key_the_event_named() -> None:
    row = Notification(
        _key="abc", tenant_key="t1", user_key="u1", notification_type="care.watering", title="x", body="x"
    )
    repo = ArangoNotificationRepository(MagicMock())

    assert repo._insert_payload(row)["_key"] == "abc"
    assert "_key" not in repo._insert_payload(row.model_copy(update={"key": None}))


@pytest.mark.parametrize("language", ["de", "en"])
def test_the_labels_are_the_frontends(language: str) -> None:
    root = next(p for p in Path(__file__).resolve().parents if (p / "src/frontend/src/i18n/locales").is_dir())
    enums = json.loads((root / f"src/frontend/src/i18n/locales/{language}/enums.json").read_text(encoding="utf-8"))
    labels = enums.get("enums", enums)["reminderType"]

    assert {kind.value: label for kind, label in REMINDER_LABELS[language].items()} == labels


def test_an_unreadable_account_still_gets_a_summary() -> None:
    world = _World()
    world.engine._user_repo.get_by_key.side_effect = ConnectionError("down")  # type: ignore[attr-defined]

    world.send(_due("p1"), _due("p2"))

    assert world.ha.events[0][1]["urgency"] == NotificationUrgency.NORMAL.value
    assert world.ha.events[0][1]["title"].startswith("Pflege-Zusammenfassung")
