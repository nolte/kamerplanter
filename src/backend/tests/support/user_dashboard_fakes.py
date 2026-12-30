"""In-memory stand-in for ``ArangoUserDashboardRepository`` (REQ-045 v2.0).

It decides nothing the service decides: ownership and the revision are filters of the statement in the real
repository, so they are filters here too. What the real statement does under contention is the integration
tier's (``tests/integration/test_user_dashboard_repository.py``).
"""

from __future__ import annotations

from collections.abc import Callable

from app.common.exceptions import DuplicateError
from app.domain.interfaces.user_dashboard_repository import IUserDashboardRepository
from app.domain.models.user_dashboard import UserDashboard
from app.domain.models.user_preference import DashboardLayout, UserPreference


class FakeUserDashboardRepository(IUserDashboardRepository):
    def __init__(self) -> None:
        self.rows: dict[str, UserDashboard] = {}
        self.writes = 0

    def list_for_user(self, user_key: str, *, tenant_key: str) -> list[UserDashboard]:
        owned = [d for d in self.rows.values() if d.user_key == user_key and d.tenant_key == tenant_key]
        return sorted((d.model_copy(deep=True) for d in owned), key=lambda d: (d.order, d.key))

    def _owned(self, key: str, user_key: str, *, tenant_key: str) -> UserDashboard | None:
        return next((d for d in self.list_for_user(user_key, tenant_key=tenant_key) if d.key == key), None)

    def insert_with_key(self, dashboard: UserDashboard) -> UserDashboard:
        assert dashboard.key
        if dashboard.key in self.rows:
            raise DuplicateError("dashboards", "_key", dashboard.key)
        self.writes += 1
        self.rows[dashboard.key] = dashboard.model_copy(deep=True)
        return dashboard.model_copy(deep=True)

    def update_view_layout(
        self,
        key: str,
        view_id: str,
        *,
        layout: DashboardLayout | None,
        base_revision: int,
        user_key: str,
        tenant_key: str,
    ) -> UserDashboard | None:
        stored = self._owned(key, user_key, tenant_key=tenant_key)
        view = stored.view(view_id) if stored else None
        if stored is None or view is None or view.revision != base_revision:
            return None
        self.writes += 1
        view.layout = layout
        view.revision += 1
        self.rows[key] = stored
        return stored.model_copy(deep=True)

    def change_dashboards(
        self, user_key: str, change: Callable[[list[UserDashboard]], list[UserDashboard]], *, tenant_key: str
    ) -> list[UserDashboard]:
        wanted = change(self.list_for_user(user_key, tenant_key=tenant_key))
        self.writes += 1
        for dashboard in self.list_for_user(user_key, tenant_key=tenant_key):
            del self.rows[dashboard.key or ""]
        self.rows |= {dashboard.key or "": dashboard.model_copy(deep=True) for dashboard in wanted}
        return self.list_for_user(user_key, tenant_key=tenant_key)

    def delete_by_user(self, user_key: str, *, tenant_key: str) -> int:
        owned = [k for k, d in self.rows.items() if d.user_key == user_key and d.tenant_key == tenant_key]
        for key in owned:
            del self.rows[key]
        return len(owned)


class FakePreferences:
    """The one method of ``UserPreferenceService`` the dashboards read, over mutable per-user preferences."""

    def __init__(self, **layouts: DashboardLayout | None) -> None:
        self.layouts = layouts

    def get_preferences(self, user_key: str) -> UserPreference:
        return UserPreference(user_key=user_key, dashboard_layout=self.layouts.get(user_key))
