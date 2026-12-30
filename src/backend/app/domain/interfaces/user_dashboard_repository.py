from abc import ABC, abstractmethod

from app.domain.models.user_dashboard import UserDashboard
from app.domain.models.user_preference import DashboardLayout


class IUserDashboardRepository(ABC):
    """Personal dashboards (REQ-045 §2.1). Every method is bound to one user in one tenant."""

    @abstractmethod
    def list_for_user(self, user_key: str, *, tenant_key: str) -> list[UserDashboard]: ...

    @abstractmethod
    def insert_with_key(self, dashboard: UserDashboard) -> UserDashboard:
        """Insert under ``dashboard.key``; a key already taken is a ``DuplicateError`` or ``WriteConflictError``."""

    @abstractmethod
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
        """Write one view's layout and raise its revision, if it still stands at ``base_revision``.

        Compared and written in one statement; nothing else of the dashboard is written. ``None`` when no
        dashboard of this user in this tenant has the view at that revision.
        """

    @abstractmethod
    def delete_by_user(self, user_key: str, *, tenant_key: str) -> int:
        """Delete the user's dashboards in the tenant; the number deleted."""
