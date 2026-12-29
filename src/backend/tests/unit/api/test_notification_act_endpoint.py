"""Unit tests for the REQ-030 §4.2 actionable ``/act`` callback (#742).

The router function is exercised directly with mocked services so the one-tap
"Done" orchestration (confirm the source care reminder + stamp acted/read) is
asserted without spinning up the full ASGI/auth stack.
"""

from __future__ import annotations

import pytest

from app.api.v1.notifications.tenant_router import mark_acted
from app.common.enums import ReminderType, TenantRole
from app.common.exceptions import NotFoundError, ValidationError
from app.domain.models.notification import Notification, NotificationAction, NotificationStatus
from app.domain.models.tenant_context import TenantContext


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_key="t1",
        tenant_slug="personal",
        user_key="user-a",
        role=TenantRole.LEAD,
    )


class _ServiceStub:
    def __init__(self, notif: Notification | None) -> None:
        self._notif = notif
        self.mark_read_calls: list[tuple] = []
        self.mark_acted_calls: list[tuple] = []

    def get_notification(self, key, tenant_key, user_key=None):
        return self._notif

    def mark_read(self, key, tenant_key, user_key=None):
        self.mark_read_calls.append((key, tenant_key, user_key))
        return self._notif

    def mark_acted(self, key, tenant_key, action_id, user_key=None):
        self.mark_acted_calls.append((key, tenant_key, action_id, user_key))
        if self._notif is not None:
            self._notif.acted_action_id = action_id
        return self._notif


class _CareStub:
    def __init__(self) -> None:
        self.confirm_calls: list[dict] = []

    def confirm_announced_reminder(
        self, plant_key, reminder_type, *, announced_task_key=None, tenant_key="", user_key=""
    ):
        self.confirm_calls.append(
            {
                "plant_key": plant_key,
                "reminder_type": reminder_type,
                "announced_task_key": announced_task_key,
                "tenant_key": tenant_key,
                "user_key": user_key,
            }
        )


def _care_notification() -> Notification:
    return Notification(
        _key="n1",
        tenant_key="t1",
        user_key="user-a",
        notification_type="care.watering",
        title="Monstera",
        body="watering due",
        data={"plant_key": "plant1", "reminder_type": "watering"},
        group_key="care.watering:plant1",
        status=NotificationStatus.DELIVERED,
    )


def test_act_on_care_notification_confirms_source():
    notif = _care_notification()
    service = _ServiceStub(notif)
    care = _CareStub()

    mark_acted("n1", action_id="confirm", ctx=_ctx(), service=service, care_service=care)

    # §4.2 — the source reminder is confirmed for the plant + type in the data.
    assert len(care.confirm_calls) == 1
    call = care.confirm_calls[0]
    assert call["plant_key"] == "plant1"
    assert call["reminder_type"] == ReminderType.WATERING
    assert call["tenant_key"] == "t1"
    assert call["user_key"] == "user-a"
    # ... and the notification is stamped read + acted.
    assert service.mark_read_calls
    assert service.mark_acted_calls


def test_act_on_non_care_notification_does_not_confirm():
    notif = _care_notification()
    notif.notification_type = "task.due"
    notif.data = {"task_key": "task1"}
    notif.actions = [NotificationAction(action_id="confirm", title="Done")]
    service = _ServiceStub(notif)
    care = _CareStub()

    mark_acted("n1", action_id="confirm", ctx=_ctx(), service=service, care_service=care)

    assert care.confirm_calls == []  # no care source to confirm
    assert service.mark_acted_calls  # but still acted


def test_act_ignores_non_confirm_action():
    notif = _care_notification()
    notif.actions = [NotificationAction(action_id="snooze", title="Later")]
    service = _ServiceStub(notif)
    care = _CareStub()

    mark_acted("n1", action_id="snooze", ctx=_ctx(), service=service, care_service=care)

    assert care.confirm_calls == []
    assert service.mark_acted_calls


@pytest.mark.parametrize(
    ("notification_type", "action_id"),
    [("care.watering", "snooze"), ("task.due", "confirm")],
    ids=["not offered", "confirming id on a notification that is no reminder"],
)
def test_an_action_the_notification_does_not_offer_is_refused_and_stamps_nothing(notification_type, action_id):
    """Any text used to stamp the row as acted and was then dropped (#3397)."""
    notif = _care_notification()
    notif.notification_type = notification_type
    service = _ServiceStub(notif)
    care = _CareStub()

    with pytest.raises(ValidationError):
        mark_acted("n1", action_id=action_id, ctx=_ctx(), service=service, care_service=care)

    assert (care.confirm_calls, service.mark_read_calls, service.mark_acted_calls) == ([], [], [])


@pytest.mark.parametrize("action_id", ["confirm", "confirm_watering", "done", "dismiss"])
def test_a_care_row_without_buttons_takes_the_ids_clients_send(action_id):
    """Rows from before the batch offered its action, and escalations, are still acted on by Home Assistant."""
    service = _ServiceStub(_care_notification())

    mark_acted("n1", action_id=action_id, ctx=_ctx(), service=service, care_service=_CareStub())

    assert service.mark_acted_calls


def test_act_missing_notification_raises_not_found():
    service = _ServiceStub(None)
    care = _CareStub()

    with pytest.raises(NotFoundError):
        mark_acted("missing", action_id="confirm", ctx=_ctx(), service=service, care_service=care)
    assert care.confirm_calls == []


def test_the_response_names_the_action_that_was_taken():
    """A dismissed row and a confirmed one were indistinguishable afterwards (#3397)."""
    response = mark_acted(
        "n1", action_id="dismiss", ctx=_ctx(), service=_ServiceStub(_care_notification()), care_service=_CareStub()
    )

    assert response.acted_action_id == "dismiss"
