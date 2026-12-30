"""REQ-045 v2.0 (F-22, #2502) — dashboards of one user in one tenant."""

from __future__ import annotations

from typing import Any

import pytest

from app.common.exceptions import DashboardRevisionConflictError, NotFoundError, ValidationError
from app.domain.models.user_dashboard import DashboardView, UserDashboard
from app.domain.models.user_preference import DashboardLayout, DashboardWidgetInstance, WidgetPlacement
from app.domain.services.user_dashboard_service import (
    MAX_WIDGET_CONFIG_CHARS,
    MAX_WIDGETS_PER_VIEW,
    UserDashboardService,
)
from tests.support.user_dashboard_fakes import FakePreferences, FakeUserDashboardRepository


def _layout(*widget_keys: str, config: dict[str, Any] | None = None) -> DashboardLayout:
    widgets = [
        DashboardWidgetInstance(instance_id=f"w-{i}", widget_key=key, config=config or {})
        for i, key in enumerate(widget_keys)
    ]
    placements = [WidgetPlacement(instance_id=w.instance_id, x=0, y=i, w=4, h=4) for i, w in enumerate(widgets)]
    return DashboardLayout(widgets=widgets, placements={"lg": placements})


def _world(**layouts: DashboardLayout | None) -> tuple[UserDashboardService, FakeUserDashboardRepository]:
    repo = FakeUserDashboardRepository()
    return UserDashboardService(repo, FakePreferences(**layouts)), repo  # type: ignore[arg-type]


def _save(service: UserDashboardService, dashboard: UserDashboard, layout, *, base: int, user="ana", tenant="t1"):
    return service.update_view_layout(
        dashboard.key or "",
        dashboard.views[0].view_id,
        layout=layout,
        base_revision=base,
        user_key=user,
        tenant_key=tenant,
    )


# ── The first dashboard is derived from the layout of before v2.0 (acceptance-2) ──


def test_reading_derives_the_first_dashboard_and_writes_nothing() -> None:
    before = _layout("tasks_today", "plant_grid")
    service, repo = _world(ana=before)

    (first,) = service.list_dashboards("ana", tenant_key="t1")

    assert first.is_default is True
    assert [(v.revision, v.layout) for v in first.views] == [(0, before)]
    assert service.get_dashboard(first.key or "", "ana", tenant_key="t1") == first
    assert repo.writes == 0


def test_a_layout_never_customised_stays_null_after_a_write() -> None:
    service, _ = _world()
    (first,) = service.list_dashboards("ana", tenant_key="t1")
    assert first.views[0].layout is None

    _save(service, first, _layout("tasks_today"), base=0)
    reset = _save(service, first, None, base=1)

    assert reset.views[0].layout is None
    assert service.list_dashboards("ana", tenant_key="t1")[0].views[0].layout is None


def test_the_first_write_stores_the_dashboard_under_the_key_the_read_announced() -> None:
    service, repo = _world(ana=_layout("tasks_today"))
    (first,) = service.list_dashboards("ana", tenant_key="t1")

    saved = _save(service, first, _layout("plant_grid"), base=0)

    assert saved.key == first.key
    assert list(repo.rows) == [first.key]
    assert saved.views[0].revision == 1
    assert service.list_dashboards("ana", tenant_key="t1") == [saved]


def test_each_tenant_takes_the_old_layout_over_and_diverges_afterwards() -> None:
    before = _layout("tasks_today")
    service, _ = _world(ana=before)
    (in_t1,) = service.list_dashboards("ana", tenant_key="t1")

    _save(service, in_t1, _layout("plant_grid"), base=0)

    (in_t2,) = service.list_dashboards("ana", tenant_key="t2")
    assert in_t2.key != in_t1.key
    assert in_t2.views[0].layout == before


# ── Ownership (acceptance-1) ──


@pytest.mark.parametrize(("user", "tenant"), [("ben", "t1"), ("ana", "t2"), ("ben", "t2")])
@pytest.mark.parametrize("stored", [True, False])
def test_a_foreign_dashboard_does_not_exist(user: str, tenant: str, stored: bool) -> None:
    service, repo = _world(ana=_layout("tasks_today"))
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    if stored:
        _save(service, mine, _layout("tasks_today"), base=0)
    writes = repo.writes

    with pytest.raises(NotFoundError):
        service.get_dashboard(mine.key or "", user, tenant_key=tenant)
    with pytest.raises(NotFoundError):
        _save(service, mine, None, base=1 if stored else 0, user=user, tenant=tenant)

    assert repo.writes == writes


@pytest.mark.parametrize("stored", [True, False])
def test_an_unknown_view_is_404(stored: bool) -> None:
    service, _ = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    if stored:
        _save(service, mine, None, base=0)

    with pytest.raises(NotFoundError):
        service.update_view_layout(
            mine.key or "", "view-9", layout=None, base_revision=0, user_key="ana", tenant_key="t1"
        )


def test_the_derived_dashboard_is_gone_once_the_user_has_others() -> None:
    """F-23 deletes dashboards: the announced key of a deleted first one must not come back to life."""
    service, repo = _world(ana=_layout("tasks_today"))
    (derived,) = service.list_dashboards("ana", tenant_key="t1")
    repo.rows["other"] = UserDashboard(key="other", tenant_key="t1", user_key="ana", views=[DashboardView(view_id="a")])

    with pytest.raises(NotFoundError):
        _save(service, derived, None, base=0)


# ── Two devices ──


def test_a_stale_revision_is_refused_and_overwrites_nothing() -> None:
    service, _ = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    kept = _layout("tasks_today")
    _save(service, mine, kept, base=0)

    with pytest.raises(DashboardRevisionConflictError) as refused:
        _save(service, mine, _layout("plant_grid"), base=0)

    assert refused.value.status_code == 409
    assert refused.value.error_code == "DASHBOARD_REVISION_CONFLICT"
    assert refused.value.details[0]["current_revision"] == 1
    assert service.list_dashboards("ana", tenant_key="t1")[0].views[0].layout == kept


def test_a_revision_ahead_of_an_unsaved_dashboard_is_refused() -> None:
    service, repo = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")

    with pytest.raises(DashboardRevisionConflictError):
        _save(service, mine, None, base=3)

    assert repo.writes == 0


def test_a_first_write_that_loses_the_race_is_a_conflict() -> None:
    service, repo = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    winner = mine.model_copy(deep=True)
    winner.views[0].layout, winner.views[0].revision = _layout("tasks_today"), 1
    insert = repo.insert_with_key

    def _lose(dashboard: UserDashboard) -> UserDashboard:
        repo.rows[winner.key or ""] = winner
        return insert(dashboard)

    repo.insert_with_key = _lose  # type: ignore[method-assign]

    with pytest.raises(DashboardRevisionConflictError):
        _save(service, mine, _layout("plant_grid"), base=0)

    assert repo.rows[mine.key or ""].views[0].layout == _layout("tasks_today")


# ── Widgets: unknown ones are kept, known ones are checked (acceptance-3, acceptance-4) ──


def test_an_unknown_widget_is_stored_as_sent() -> None:
    service, _ = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    sent = _layout("experimental_x", "tasks_today")
    sent.widgets[0].config = {"anything": [1, {"nested": True}]}

    saved = _save(service, mine, sent, base=0)

    assert saved.views[0].layout == sent


@pytest.mark.parametrize(
    ("widget", "config", "field"),
    [
        ("harvest_forecast", {"timeframe_days": 0}, "timeframe_days"),
        ("harvest_forecast", {"timeframe_days": 366}, "timeframe_days"),
        ("harvest_forecast", {"timeframe_days": "30"}, "timeframe_days"),
        ("harvest_forecast", {"timeframe_days": True}, "timeframe_days"),
        ("weather_forecast", {"location": 7}, "location"),
        ("weather_forecast", {"location": "x" * 201}, "location"),
        ("weather_forecast", {"location": None}, "location"),
        ("tasks_today", {"colour": "red"}, "colour"),
    ],
)
def test_an_invalid_config_of_a_known_widget_is_422(widget: str, config: dict[str, Any], field: str) -> None:
    service, repo = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")

    with pytest.raises(ValidationError) as refused:
        _save(
            service,
            mine,
            _layout("plant_grid", widget, config={}).model_copy(
                update={
                    "widgets": [
                        DashboardWidgetInstance(instance_id="w-0", widget_key="plant_grid"),
                        DashboardWidgetInstance(instance_id="w-1", widget_key=widget, config=config),
                    ]
                }
            ),
            base=0,
        )

    assert refused.value.status_code == 422
    assert [d["field"] for d in refused.value.details] == [f"layout.widgets[1].config.{field}"]
    assert repo.writes == 0


def test_a_valid_config_is_stored() -> None:
    service, _ = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")

    saved = _save(service, mine, _layout("harvest_forecast", config={"timeframe_days": 365}), base=0)

    assert saved.views[0].layout is not None
    assert saved.views[0].layout.widgets[0].config == {"timeframe_days": 365}


def test_a_config_nobody_ever_checked_does_not_lock_the_view() -> None:
    """The old layout took any config; what the read hands out must be accepted when it comes back."""
    before = _layout("harvest_forecast", config={"timeframe_days": 0, "colour": "red"})
    service, _ = _world(ana=before)

    (mine,) = service.list_dashboards("ana", tenant_key="t1")

    assert mine.views[0].layout is not None
    assert mine.views[0].layout.widgets[0].config == {}
    _save(service, mine, mine.views[0].layout, base=0)


def test_an_oversized_view_is_422() -> None:
    service, repo = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    _save(service, mine, _layout(*["tasks_today"] * MAX_WIDGETS_PER_VIEW), base=0)

    with pytest.raises(ValidationError):
        _save(service, mine, _layout(*["tasks_today"] * (MAX_WIDGETS_PER_VIEW + 1)), base=1)
    with pytest.raises(ValidationError):
        _save(service, mine, _layout("experimental_x", config={"a": "x" * MAX_WIDGET_CONFIG_CHARS}), base=1)
    with pytest.raises(ValidationError):
        _save(service, mine, _layout("k" * 101), base=1)
    twice = _layout("tasks_today")
    twice.placements["lg"] = twice.placements["lg"] * 2
    with pytest.raises(ValidationError):
        _save(service, mine, twice, base=1)

    assert repo.writes == 1
