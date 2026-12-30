"""REQ-045 v2.0 — the dashboards of one user in one tenant."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from uuid import uuid4

import structlog

from app.common.exceptions import (
    DashboardLimitReachedError,
    DashboardRevisionConflictError,
    DashboardStructureConflictError,
    DashboardViewLimitReachedError,
    DuplicateError,
    LastDashboardError,
    LastDashboardViewError,
    NotFoundError,
    ValidationError,
    WriteConflictError,
)
from app.common.log_privacy import log_subject, log_tenant
from app.domain.interfaces.user_dashboard_repository import IUserDashboardRepository
from app.domain.models.user_dashboard import (
    MAX_DASHBOARDS_PER_TENANT,
    MAX_VIEWS_PER_DASHBOARD,
    DashboardView,
    UserDashboard,
)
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

    # ── Managing dashboards and views (v2.2) ──────────────────────────────────────────────────────────────────────

    def create_dashboard(
        self,
        *,
        name: str | None,
        views: list[DashboardView],
        user_key: str,
        tenant_key: str,
        replace_untouched: bool = False,
    ) -> UserDashboard:
        """Append a dashboard with ``views``; their names and layouts count, their ids are assigned here.

        ``replace_untouched``: it takes the place of the only dashboard if that was never changed (§3.7).
        """
        for view in views:
            if view.layout is not None:
                _check_layout(view.layout)
        return self._append(
            lambda _: views,
            name=name,
            user_key=user_key,
            tenant_key=tenant_key,
            replace_untouched=replace_untouched,
        )

    def duplicate_dashboard(self, key: str, *, name: str | None, user_key: str, tenant_key: str) -> UserDashboard:
        return self._append(
            lambda dashboards: _find(dashboards, key).views, name=name, user_key=user_key, tenant_key=tenant_key
        )

    def update_dashboard(
        self,
        key: str,
        *,
        user_key: str,
        tenant_key: str,
        rename: tuple[str | None] | None = None,
        make_default: bool = False,
        views: list[tuple[str, str | None]] | None = None,
    ) -> UserDashboard:
        """Rename (``rename`` holds the new name), make it the default, or set ``(view_id, name)`` of all its views.

        ``views`` names every view of the dashboard; its order becomes theirs.
        """

        def change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
            dashboard = _find(dashboards, key)
            if rename is not None:
                (dashboard.name,) = rename
            if make_default:
                for other in dashboards:
                    other.is_default = other.key == key
            if views is not None:
                stored = {view.view_id: view for view in dashboard.views}
                if sorted(view_id for view_id, _ in views) != sorted(stored):
                    raise DashboardStructureConflictError("views")
                for view_id, name in views:
                    stored[view_id].name = name
                dashboard.views = [stored[view_id] for view_id, _ in views]
            return dashboards

        return _find(self._change(change, user_key=user_key, tenant_key=tenant_key), key)

    def order_dashboards(self, keys: list[str], *, user_key: str, tenant_key: str) -> list[UserDashboard]:
        def change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
            stored = {dashboard.key: dashboard for dashboard in dashboards}
            if len(keys) != len(stored) or set(keys) != set(stored):
                raise DashboardStructureConflictError("keys")
            return [stored[key] for key in keys]

        return self._change(change, user_key=user_key, tenant_key=tenant_key)

    def delete_dashboard(self, key: str, *, user_key: str, tenant_key: str) -> None:
        def change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
            gone = _find(dashboards, key)
            remaining = [dashboard for dashboard in dashboards if dashboard is not gone]
            if not remaining:
                raise LastDashboardError
            if not any(dashboard.is_default for dashboard in remaining):
                remaining[0].is_default = True
            return remaining

        self._change(change, user_key=user_key, tenant_key=tenant_key)

    def reset_dashboard(self, key: str, *, user_key: str, tenant_key: str) -> UserDashboard:
        """Reset the first view and delete the others. The first one keeps its id, so its address stays valid."""

        def change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
            dashboard = _find(dashboards, key)
            first = dashboard.views[0]
            dashboard.views = [first.model_copy(update={"layout": None, "revision": first.revision + 1})]
            return dashboards

        return _find(self._change(change, user_key=user_key, tenant_key=tenant_key), key)

    def create_view(
        self, key: str, *, name: str | None, layout: DashboardLayout | None, user_key: str, tenant_key: str
    ) -> UserDashboard:
        """Append a view to the dashboard."""
        if layout is not None:
            _check_layout(layout)
        return self._append_view(key, lambda _: layout, name=name, user_key=user_key, tenant_key=tenant_key)

    def duplicate_view(
        self, key: str, view_id: str, *, name: str | None, user_key: str, tenant_key: str
    ) -> UserDashboard:
        return self._append_view(
            key,
            lambda dashboard: _find_view(dashboard, view_id).layout,
            name=name,
            user_key=user_key,
            tenant_key=tenant_key,
        )

    def delete_view(self, key: str, view_id: str, *, user_key: str, tenant_key: str) -> UserDashboard:
        def change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
            dashboard = _find(dashboards, key)
            gone = _find_view(dashboard, view_id)
            if len(dashboard.views) == 1:
                raise LastDashboardViewError
            dashboard.views = [view for view in dashboard.views if view is not gone]
            return dashboards

        return _find(self._change(change, user_key=user_key, tenant_key=tenant_key), key)

    def _append(
        self,
        views_of: Callable[[list[UserDashboard]], list[DashboardView]],
        *,
        name: str | None,
        user_key: str,
        tenant_key: str,
        replace_untouched: bool = False,
    ) -> UserDashboard:
        key = uuid4().hex

        def change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
            views = [_new_view(view.name, view.layout) for view in views_of(dashboards)]
            if len(dashboards) >= MAX_DASHBOARDS_PER_TENANT:
                raise DashboardLimitReachedError
            if len(views) > MAX_VIEWS_PER_DASHBOARD:
                raise DashboardViewLimitReachedError
            new = UserDashboard(key=key, tenant_key=tenant_key, user_key=user_key, name=name, views=views)
            if replace_untouched and len(dashboards) == 1 and _is_untouched(dashboards[0]):
                new.is_default = True
                return [new]
            return [*dashboards, new]

        return _find(self._change(change, user_key=user_key, tenant_key=tenant_key), key)

    def _append_view(
        self,
        key: str,
        layout_of: Callable[[UserDashboard], DashboardLayout | None],
        *,
        name: str | None,
        user_key: str,
        tenant_key: str,
    ) -> UserDashboard:
        def change(dashboards: list[UserDashboard]) -> list[UserDashboard]:
            dashboard = _find(dashboards, key)
            layout = layout_of(dashboard)
            if len(dashboard.views) >= MAX_VIEWS_PER_DASHBOARD:
                raise DashboardViewLimitReachedError
            dashboard.views.append(_new_view(name, layout))
            return dashboards

        return _find(self._change(change, user_key=user_key, tenant_key=tenant_key), key)

    def _change(
        self,
        change: Callable[[list[UserDashboard]], list[UserDashboard]],
        *,
        user_key: str,
        tenant_key: str,
    ) -> list[UserDashboard]:
        """Apply ``change`` to all dashboards of the user and number them in the order it returns.

        Without a stored dashboard it works on the derived first one, which is stored along with the result: once any
        dashboard is stored nothing is derived any more, and the layout the user had would be gone (§2.2).
        """
        first = self._derive_first(user_key, tenant_key=tenant_key)

        def numbered(stored: list[UserDashboard]) -> list[UserDashboard]:
            dashboards = change(stored or [first])
            for order, dashboard in enumerate(dashboards):
                dashboard.order = order
            return dashboards

        saved = self._repo.change_dashboards(user_key, numbered, tenant_key=tenant_key)
        logger.info("dashboards_changed", tenant=log_tenant(tenant_key), subject=log_subject(user_key))
        return [_readable(dashboard) for dashboard in saved]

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


def _find(dashboards: list[UserDashboard], key: str) -> UserDashboard:
    dashboard = next((dashboard for dashboard in dashboards if dashboard.key == key), None)
    if dashboard is None:
        raise NotFoundError("UserDashboard", key)
    return dashboard


def _find_view(dashboard: UserDashboard, view_id: str) -> DashboardView:
    view = dashboard.view(view_id)
    if view is None:
        raise NotFoundError("DashboardView", view_id)
    return view


def _is_untouched(dashboard: UserDashboard) -> bool:
    first = dashboard.views[0]
    named = dashboard.name is not None or first.name is not None
    return len(dashboard.views) == 1 and first.revision == 0 and first.layout is None and not named


def _new_view(name: str | None, layout: DashboardLayout | None) -> DashboardView:
    """A view with an id of its own. Revision 1: it is stored, not derived (§2.1)."""
    copy = layout.model_copy(deep=True) if layout is not None else None
    return DashboardView(view_id=f"v-{uuid4().hex[:12]}", name=name, revision=1, layout=copy)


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
