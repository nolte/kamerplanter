"""Unit tests for the REQ-030 §4.2 actionable ``/act`` callback (#742).

The router function is exercised directly with mocked services so the one-tap
"Done" orchestration (confirm the source care reminder + stamp acted/read) is
asserted without spinning up the full ASGI/auth stack.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.api.v1.notifications.tenant_router import mark_acted
from app.common.enums import ReminderType, TenantRole
from app.common.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.task_completion_repository import without_transaction
from app.domain.models.notification import Notification, NotificationAction, NotificationStatus
from app.domain.models.tenant_context import TenantContext
from app.domain.services.notification_service import NotificationService
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo


def _ctx() -> TenantContext:
    return TenantContext(
        tenant_key="t1",
        tenant_slug="personal",
        user_key="user-a",
        role=TenantRole.LEAD,
    )


def _service(notif: Notification | None) -> NotificationService:
    """The real service over a stateful repository double holding *notif* as ``n1``."""
    repo = FakeNotificationRepo()
    if notif is not None:
        repo.create(notif)
    return NotificationService(MagicMock(), repo, MagicMock())  # type: ignore[arg-type]


def _row(service: NotificationService) -> Notification:
    row = service.get_notification("n1", "t1")
    assert row is not None
    return row


class _CareStub:
    def confirmed_since(self, plant_key, reminder_type, since, *, tenant_key):
        return False

    def reopened_at(self, task_key, *, tenant_key):
        return None

    def require_due_reminder(self, task_key, plant_key, reminder_type, *, tenant_key):
        """Due; the refusal is measured in ``tests/integration/test_care_notification_actions_reach.py``."""

    def __init__(self) -> None:
        self.confirm_calls: list[dict] = []

    def confirm_announced_reminder(
        self,
        plant_key,
        reminder_type,
        *,
        announced_task_key=None,
        tenant_key="",
        user_key="",
        answered_since=None,
        claim,
    ):
        with without_transaction() as context:
            if not claim(context):
                return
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
    service = _service(notif)
    care = _CareStub()

    mark_acted("n1", task_key=None, action_id="confirm", ctx=_ctx(), service=service, care_service=care)

    # §4.2 — the source reminder is confirmed for the plant + type in the data.
    assert len(care.confirm_calls) == 1
    call = care.confirm_calls[0]
    assert call["plant_key"] == "plant1"
    assert call["reminder_type"] == ReminderType.WATERING
    assert call["tenant_key"] == "t1"
    assert call["user_key"] == "user-a"
    # ... and the notification is stamped read + acted.
    assert _row(service).read_at is not None
    assert _row(service).acted_at is not None


def test_act_on_non_care_notification_does_not_confirm():
    notif = _care_notification()
    notif.notification_type = "task.due"
    notif.data = {"task_key": "task1"}
    notif.actions = [NotificationAction(action_id="confirm", title="Done")]
    service = _service(notif)
    care = _CareStub()

    mark_acted("n1", task_key=None, action_id="confirm", ctx=_ctx(), service=service, care_service=care)

    assert care.confirm_calls == []  # no care source to confirm
    assert _row(service).acted_at is not None  # but still acted


def test_act_ignores_non_confirm_action():
    notif = _care_notification()
    notif.actions = [NotificationAction(action_id="snooze", title="Later")]
    service = _service(notif)
    care = _CareStub()

    mark_acted("n1", task_key=None, action_id="snooze", ctx=_ctx(), service=service, care_service=care)

    assert care.confirm_calls == []
    assert _row(service).acted_at is not None


@pytest.mark.parametrize(
    ("notification_type", "action_id"),
    [("care.watering", "snooze"), ("task.due", "confirm")],
    ids=["not offered", "confirming id on a notification that is no reminder"],
)
def test_an_action_the_notification_does_not_offer_is_refused_and_stamps_nothing(notification_type, action_id):
    """Any text used to stamp the row as acted and was then dropped (#3397)."""
    notif = _care_notification()
    notif.notification_type = notification_type
    service = _service(notif)
    care = _CareStub()

    with pytest.raises(ValidationError):
        mark_acted("n1", task_key=None, action_id=action_id, ctx=_ctx(), service=service, care_service=care)

    assert (care.confirm_calls, _row(service).read_at, _row(service).acted_at) == ([], None, None)


@pytest.mark.parametrize("action_id", ["confirm", "confirm_watering", "done", "dismiss"])
def test_a_care_row_without_buttons_takes_the_ids_clients_send(action_id):
    """Rows from before the batch offered its action, and escalations, are still acted on by Home Assistant."""
    service = _service(_care_notification())

    mark_acted("n1", task_key=None, action_id=action_id, ctx=_ctx(), service=service, care_service=_CareStub())

    assert _row(service).acted_action_id == action_id


def test_act_missing_notification_raises_not_found():
    service = _service(None)
    care = _CareStub()

    with pytest.raises(NotFoundError):
        mark_acted("missing", task_key=None, action_id="confirm", ctx=_ctx(), service=service, care_service=care)
    assert care.confirm_calls == []


def test_the_response_names_the_action_that_was_taken():
    """A dismissed row and a confirmed one were indistinguishable afterwards (#3397)."""
    response = mark_acted(
        "n1",
        task_key=None,
        action_id="dismiss",
        ctx=_ctx(),
        service=_service(_care_notification()),
        care_service=_CareStub(),
    )

    assert response.acted_action_id == "dismiss"
