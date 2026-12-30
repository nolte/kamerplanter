"""REQ-045 v2.0 — the dashboards of one user in one tenant."""

from __future__ import annotations

import hashlib
import json

import structlog

from app.common.exceptions import (
    DashboardRevisionConflictError,
    DuplicateError,
    NotFoundError,
    ValidationError,
    WriteConflictError,
)
from app.common.log_privacy import log_subject, log_tenant
from app.domain.interfaces.user_dashboard_repository import IUserDashboardRepository
from app.domain.models.user_dashboard import DashboardView, UserDashboard
from app.domain.models.user_preference import DashboardLayout
from app.domain.services.dashboard_widget_catalog import widget_config_errors
from app.domain.services.user_preference_service import UserPreferenceService

logger = structlog.get_logger()

FIRST_VIEW_ID = "view-1"
MAX_WIDGETS_PER_VIEW = 100
MAX_WIDGET_CONFIG_CHARS = 4096
_MAX_ID_LENGTH = 100


class UserDashboardService:
    def __init__(self, repo: IUserDashboardRepository, preferences: UserPreferenceService) -> None:
        self._repo = repo
        self._preferences = preferences

    def list_dashboards(self, user_key: str, *, tenant_key: str) -> list[UserDashboard]:
        """The user's dashboards in the tenant; without a stored one, the first one derived - never a write (§2.2)."""
        stored = self._repo.list_for_user(user_key, tenant_key=tenant_key)
        return [_readable(d) for d in stored or [self._derive_first(user_key, tenant_key=tenant_key)]]

    def get_dashboard(self, key: str, user_key: str, *, tenant_key: str) -> UserDashboard:
        dashboard = next((d for d in self.list_dashboards(user_key, tenant_key=tenant_key) if d.key == key), None)
        if dashboard is None:
            raise NotFoundError("UserDashboard", key)
        return dashboard

    def update_view_layout(
        self,
        key: str,
        view_id: str,
        *,
        layout: DashboardLayout | None,
        base_revision: int,
        user_key: str,
        tenant_key: str,
    ) -> UserDashboard:
        """Write one view's layout on top of ``base_revision``; a view that moved on meanwhile is a 409 (§3.2)."""
        if layout is not None:
            _check_layout(layout)
        saved = self._insert_first(
            key, view_id, layout=layout, base_revision=base_revision, user_key=user_key, tenant_key=tenant_key
        ) or self._repo.update_view_layout(
            key, view_id, layout=layout, base_revision=base_revision, user_key=user_key, tenant_key=tenant_key
        )
        if saved is None:
            current = self.get_dashboard(key, user_key, tenant_key=tenant_key).view(view_id)
            if current is None:
                raise NotFoundError("DashboardView", view_id)
            raise DashboardRevisionConflictError(current_revision=current.revision)
        logger.info("dashboard_view_saved", tenant=log_tenant(tenant_key), subject=log_subject(user_key))
        return _readable(saved)

    def _insert_first(
        self,
        key: str,
        view_id: str,
        *,
        layout: DashboardLayout | None,
        base_revision: int,
        user_key: str,
        tenant_key: str,
    ) -> UserDashboard | None:
        """Store the derived first dashboard with this write applied; ``None`` when that is not what the write is.

        Two first writes meet on the same key. The loser gets ``None`` and with it the revision check every other
        write passes.
        """
        if self._repo.list_for_user(user_key, tenant_key=tenant_key):
            return None
        first = self._derive_first(user_key, tenant_key=tenant_key)
        view = first.view(view_id)
        if first.key != key or view is None or view.revision != base_revision:
            return None
        view.layout = layout
        view.revision += 1
        try:
            return self._repo.insert_with_key(first)
        except DuplicateError, WriteConflictError:
            return None

    def _derive_first(self, user_key: str, *, tenant_key: str) -> UserDashboard:
        """The layout of before v2.0 as the first dashboard. Its key is computed, so the first write keeps it."""
        identity = "\x1f".join((tenant_key, user_key))
        return UserDashboard(
            key=f"first-{hashlib.sha256(identity.encode()).hexdigest()[:32]}",
            tenant_key=tenant_key,
            user_key=user_key,
            is_default=True,
            views=[
                DashboardView(
                    view_id=FIRST_VIEW_ID,
                    layout=self._preferences.get_preferences(user_key).dashboard_layout,
                )
            ],
        )


def _readable(dashboard: UserDashboard) -> UserDashboard:
    """*dashboard* without config values its widgets' schemas refuse.

    The layout of before v2.0 was never checked, and a schema may get narrower. Handing such a value out would make
    every later save of the view, which sends all its widgets, a 422 (§3.3a).
    """
    result = dashboard.model_copy(deep=True)
    for view in result.views:
        for widget in view.layout.widgets if view.layout else []:
            for name in widget_config_errors(widget.widget_key, widget.config):
                del widget.config[name]
    return result


def _check_layout(layout: DashboardLayout) -> None:
    """422 for an invalid config of a known widget and for a view past its bounds. Unknown widgets are kept (§3.6)."""
    details: list[dict[str, str]] = []

    def refuse(field: str, reason: str) -> None:
        details.append({"field": field, "reason": reason, "code": "VALIDATION_ERROR"})

    if len(layout.widgets) > MAX_WIDGETS_PER_VIEW:
        refuse("layout.widgets", f"At most {MAX_WIDGETS_PER_VIEW} widgets per view.")
    for breakpoint_key, places in layout.placements.items():
        if len({place.instance_id for place in places}) != len(places):
            refuse(f"layout.placements.{breakpoint_key}", "A widget is placed more than once.")
    for index, widget in enumerate(layout.widgets):
        field = f"layout.widgets[{index}]"
        if max(len(widget.widget_key), len(widget.instance_id)) > _MAX_ID_LENGTH:
            refuse(field, f"widget_key and instance_id take at most {_MAX_ID_LENGTH} characters.")
        if len(json.dumps(widget.config, ensure_ascii=False)) > MAX_WIDGET_CONFIG_CHARS:
            refuse(f"{field}.config", f"The configuration takes at most {MAX_WIDGET_CONFIG_CHARS} characters.")
        for name, reason in widget_config_errors(widget.widget_key, widget.config).items():
            refuse(f"{field}.config.{name[:_MAX_ID_LENGTH]}", reason)
    if details:
        raise ValidationError("The dashboard layout is invalid.", details=details)
