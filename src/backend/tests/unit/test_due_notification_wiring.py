"""The production service asks the memberships: without them nobody would hear of an unassigned task (#3473)."""

from __future__ import annotations

import pytest

from app.common import dependencies as deps
from app.common.enums import TenantRole
from app.domain.models.task import Task
from tests.support.due_notice_world import TENANT, Members, noon
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo


def test_the_factory_supplies_the_memberships_and_leaves_service_accounts_out(monkeypatch: pytest.MonkeyPatch) -> None:
    inbox = FakeNotificationRepo()
    members = Members({"lead": TenantRole.LEAD, "robot": TenantRole.GROWER, "viewer": TenantRole.VIEWER})
    monkeypatch.setattr(deps, "get_notification_repo", lambda: inbox)
    monkeypatch.setattr(deps, "get_membership_repo", lambda: members)
    monkeypatch.setattr(deps, "_is_human_account", lambda user_key: user_key != "robot")

    deps.get_notification_propagation_service().sync_task_due_notification(
        Task(key="a", tenant_key=TENANT, name="Refill the tank", due_date=noon())
    )

    assert [row.user_key for row in inbox.all_rows()] == ["lead"]
