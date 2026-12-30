"""REQ-045 §4.1 (F-22, #2502): a membership that ends takes the member's own dashboards in that tenant with it."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import MagicMock

import pytest
from structlog.testing import capture_logs

from app.common.enums import AdminScope, TenantRole
from app.common.exceptions import DuplicateError
from app.domain.engines.invitation_engine import InvitationEngine
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.tenant_engine import TenantEngine
from app.domain.models.membership import Membership
from app.domain.models.tenant import Tenant
from app.domain.models.user_dashboard import DashboardView, UserDashboard
from app.domain.services.tenant_service import TenantService
from tests.support.step_up import STEP_UP_PASSED, PassedStepUpVerifier
from tests.support.user_dashboard_fakes import FakeUserDashboardRepository

_STEP_UP = {"requester": MagicMock(key="admin-1"), "client_ip": None, **STEP_UP_PASSED}

_ENDINGS = [
    pytest.param(lambda s: s.remove_member("t1", "m1", [AdminScope.MANAGEMENT], **_STEP_UP), id="tenant admin"),
    pytest.param(lambda s: s.admin_remove_membership("m1", tenant_key="t1", **_STEP_UP), id="platform admin"),
    pytest.param(lambda s: s.leave_tenant("t1", "ex-member"), id="leaving"),
]


def _world(*, removed: bool = True) -> tuple[TenantService, FakeUserDashboardRepository]:
    stored = Membership(_key="m1", user_key="ex-member", tenant_key="t1", role=TenantRole.VIEWER, is_active=True)
    memberships = MagicMock()
    memberships.get_by_key.return_value = stored
    memberships.get_by_user_and_tenant.return_value = stored
    memberships.count_managers.return_value = 2
    memberships.delete.return_value = removed
    tenants = MagicMock()
    tenants.get_by_key.return_value = Tenant(_key="t1", name="Garden", slug="garden", owner_user_key="o")
    dashboards = FakeUserDashboardRepository()
    for key, user, tenant in (
        ("own-1", "ex-member", "t1"),
        ("own-2", "ex-member", "t1"),
        ("own-elsewhere", "ex-member", "t2"),
        ("neighbour", "ben", "t1"),
    ):
        dashboards.insert_with_key(
            UserDashboard(key=key, user_key=user, tenant_key=tenant, views=[DashboardView(view_id="view-1")])
        )
    service = TenantService(
        tenant_repo=tenants,
        membership_repo=memberships,
        invitation_repo=MagicMock(),
        assignment_repo=MagicMock(),
        tenant_engine=TenantEngine(),
        membership_engine=MembershipEngine(),
        invitation_engine=InvitationEngine(),
        step_up_verifier=PassedStepUpVerifier(),  # type: ignore[arg-type]
        task_repo=MagicMock(),
        dashboard_repo=dashboards,
    )
    return service, dashboards


@pytest.mark.parametrize("end", _ENDINGS)
def test_the_members_dashboards_in_that_tenant_are_deleted_and_no_others(
    end: Callable[[TenantService], object],
) -> None:
    service, dashboards = _world()

    end(service)

    assert set(dashboards.rows) == {"own-elsewhere", "neighbour"}


@pytest.mark.parametrize("end", _ENDINGS)
def test_a_membership_that_was_not_removed_keeps_them(end: Callable[[TenantService], object]) -> None:
    service, dashboards = _world(removed=False)

    end(service)

    assert len(dashboards.rows) == 4


def test_a_failing_delete_does_not_undo_the_removal_and_is_reported_without_the_keys() -> None:
    service, dashboards = _world()
    dashboards.delete_by_user = MagicMock(side_effect=RuntimeError("down for ex-member"))  # type: ignore[method-assign]

    with capture_logs() as logs:
        assert service.leave_tenant("t1", "ex-member") is True

    (line,) = [entry for entry in logs if entry["event"] == "dashboards_not_deleted"]
    assert line["error_type"] == "RuntimeError"
    assert "ex-member" not in repr(line)


def test_a_leftover_does_not_reappear_when_the_person_joins_again() -> None:
    """The delete at the end is only logged when it fails; the next membership starts without its leftover."""
    service, dashboards = _world()
    tenant = Tenant(_key="t1", name="Garden", slug="garden", owner_user_key="o")
    service._tenant_repo.get_by_key.return_value = tenant  # type: ignore[attr-defined]
    joined = Membership(_key="m2", user_key="ex-member", tenant_key="t1", role=TenantRole.VIEWER, is_active=True)
    service._membership_repo.create.return_value = joined  # type: ignore[attr-defined]
    service._membership_repo.count_active_members.return_value = 0  # type: ignore[attr-defined]

    service._create_membership_unless_erasing(joined)

    assert set(dashboards.rows) == {"own-elsewhere", "neighbour"}


def test_a_refused_join_deletes_nothing() -> None:
    service, dashboards = _world()
    service._membership_repo.create.side_effect = DuplicateError("memberships", "user_key", "x")  # type: ignore[attr-defined]
    service._membership_repo.count_active_members.return_value = 0  # type: ignore[attr-defined]
    again = Membership(user_key="ex-member", tenant_key="t1", role=TenantRole.VIEWER, is_active=True)

    with pytest.raises(DuplicateError):
        service._create_membership_unless_erasing(again)

    assert len(dashboards.rows) == 4
