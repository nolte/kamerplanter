"""REQ-045 v2.0 (F-22, #2502) — dashboards of one user in one tenant."""

from __future__ import annotations

from typing import Any

import pytest

from app.common.exceptions import (
    DashboardLimitReachedError,
    DashboardRevisionConflictError,
    DashboardStructureConflictError,
    DashboardViewLimitReachedError,
    LastDashboardError,
    LastDashboardViewError,
    NotFoundError,
    ValidationError,
)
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
        ("tasks_today", {"include_overdue": 1}, "include_overdue"),
        ("care_reminders", {"range_days": 5}, "range_days"),
        ("care_reminders", {"range_days": False}, "range_days"),
        ("care_reminders", {"reminder_type": "pest_check"}, "reminder_type"),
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


def test_the_care_widgets_take_their_settings_and_a_location_that_may_be_gone() -> None:
    """F-24: a location deleted later must not block saving the view it is stored in."""
    service, _ = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    config = {"location_key": "deleted", "limit": 3, "include_overdue": False}

    saved = _save(service, mine, _layout("tasks_today", config=config), base=0)

    assert saved.views[0].layout is not None
    assert saved.views[0].layout.widgets[0].config == config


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


# ── Managing dashboards and views (v2.2, F-23) ──


def _create(service: UserDashboardService, name: str | None = "Balkon", *layouts: DashboardLayout | None, **owner: str):
    owner = {"user_key": "ana", "tenant_key": "t1"} | owner
    views = [DashboardView(view_id="same", name=f"V{i}", layout=layout) for i, layout in enumerate(layouts or (None,))]
    return service.create_dashboard(name=name, views=views, **owner)


def _mine(service: UserDashboardService) -> list[UserDashboard]:
    return service.list_dashboards("ana", tenant_key="t1")


_ANA = {"user_key": "ana", "tenant_key": "t1"}


def test_creating_a_second_dashboard_keeps_the_layout_of_before() -> None:
    before = _layout("tasks_today", "plant_grid")
    service, _ = _world(ana=before)
    (derived,) = _mine(service)

    created = _create(service)

    first, second = _mine(service)
    assert (first.key, first.is_default) == (derived.key, True)
    assert [(v.view_id, v.revision, v.layout) for v in first.views] == [(derived.views[0].view_id, 0, before)]
    assert (second.key, second.is_default) == (created.key, False)


def test_only_an_untouched_dashboard_is_replaced() -> None:
    def _take_over(service: UserDashboardService) -> UserDashboard:
        return service.create_dashboard(
            name="Lokal",
            views=[DashboardView(view_id="x", layout=_layout("tasks_today"))],
            replace_untouched=True,
            **_ANA,
        )

    service, _ = _world()
    moved = _take_over(service)
    assert [(d.key, d.is_default) for d in _mine(service)] == [(moved.key, True)]
    _take_over(service)
    assert len(_mine(service)) == 2

    customized, _ = _world(ana=_layout("plant_grid"))
    _take_over(customized)
    assert [d.is_default for d in _mine(customized)] == [True, False]

    renamed, _ = _world()
    renamed.update_dashboard(_mine(renamed)[0].key or "", rename=("Meins",), **_ANA)
    _take_over(renamed)
    reset, _ = _world()
    _save(reset, _mine(reset)[0], None, base=0)
    _take_over(reset)
    assert [len(_mine(s)) for s in (renamed, reset)] == [2, 2]


def test_a_new_dashboard_stores_the_views_sent_under_ids_of_their_own() -> None:
    service, _ = _world()

    created = _create(service, "Balkon", _layout("tasks_today"), None)

    assert [(v.name, v.revision, v.layout) for v in created.views] == [
        ("V0", 1, _layout("tasks_today")),
        ("V1", 1, None),
    ]
    assert len({v.view_id for v in created.views} - {"same"}) == 2


def test_the_eleventh_dashboard_is_refused() -> None:
    service, _ = _world()
    for _ in range(9):
        _create(service)

    with pytest.raises(DashboardLimitReachedError):
        _create(service)
    with pytest.raises(DashboardLimitReachedError):
        service.duplicate_dashboard(_mine(service)[0].key or "", name=None, **_ANA)
    assert len(_mine(service)) == 10
    _create(service, tenant_key="t2")
    _create(service, user_key="ben")


def test_a_copy_is_independent_of_its_original() -> None:
    service, _ = _world()
    original = _create(service, "Balkon", _layout("tasks_today"), _layout("plant_grid"))

    copy = service.duplicate_dashboard(original.key or "", name="Kopie", **_ANA)

    assert copy.name == "Kopie"
    assert [(v.name, v.layout) for v in copy.views] == [(v.name, v.layout) for v in original.views]
    assert not {v.view_id for v in copy.views} & {v.view_id for v in original.views}
    _save(service, copy, None, base=1)
    assert service.get_dashboard(original.key or "", "ana", tenant_key="t1") == original


def test_a_dashboard_is_renamed_and_becomes_the_only_default() -> None:
    service, _ = _world()
    second = _create(service)

    changed = service.update_dashboard(second.key or "", rename=("Terrasse",), make_default=True, **_ANA)

    assert (changed.name, changed.is_default) == ("Terrasse", True)
    assert [d.is_default for d in _mine(service)] == [False, True]
    assert service.update_dashboard(second.key or "", rename=(None,), **_ANA).name is None
    assert service.update_dashboard(second.key or "", make_default=True, **_ANA).views == second.views


def test_views_are_named_and_ordered_together() -> None:
    service, _ = _world()
    dashboard = _create(service, "Balkon", _layout("tasks_today"), None)
    a, b = dashboard.views

    changed = service.update_dashboard(dashboard.key or "", views=[(b.view_id, "Neu"), (a.view_id, a.name)], **_ANA)

    assert [(v.view_id, v.name, v.layout) for v in changed.views] == [
        (b.view_id, "Neu", None),
        (a.view_id, "V0", _layout("tasks_today")),
    ]
    for wrong in ([a.view_id], [a.view_id, a.view_id], [a.view_id, b.view_id, "x"]):
        with pytest.raises(DashboardStructureConflictError):
            service.update_dashboard(dashboard.key or "", views=[(view_id, None) for view_id in wrong], **_ANA)


def test_dashboards_are_ordered_and_a_stale_list_is_refused() -> None:
    service, _ = _world()
    _create(service)
    first, second = [d.key or "" for d in _mine(service)]

    assert [d.key for d in service.order_dashboards([second, first], **_ANA)] == [second, first]
    assert [d.is_default for d in _mine(service)] == [False, True]
    for wrong in ([first], [first, first], [first, second, "x"]):
        with pytest.raises(DashboardStructureConflictError):
            service.order_dashboards(wrong, **_ANA)


def test_deleting_the_default_makes_the_first_remaining_one_the_default() -> None:
    service, _ = _world(ana=_layout("tasks_today"))
    second, third = _create(service), _create(service)

    service.delete_dashboard(_mine(service)[0].key or "", **_ANA)

    assert [(d.key, d.is_default) for d in _mine(service)] == [(second.key, True), (third.key, False)]
    service.delete_dashboard(third.key or "", **_ANA)
    with pytest.raises(LastDashboardError):
        service.delete_dashboard(second.key or "", **_ANA)
    assert [d.key for d in _mine(service)] == [second.key]


def test_a_reset_leaves_one_view_with_the_level_default() -> None:
    service, _ = _world()
    dashboard = _create(service, "Balkon", _layout("tasks_today"), _layout("plant_grid"))
    first = dashboard.views[0]

    reset = service.reset_dashboard(dashboard.key or "", **_ANA)

    assert reset.name == "Balkon"
    assert [(v.view_id, v.revision, v.layout) for v in reset.views] == [(first.view_id, 2, None)]
    with pytest.raises(DashboardRevisionConflictError):
        _save(service, dashboard, _layout("tasks_today"), base=1)


def test_views_are_added_copied_and_deleted_within_the_limits() -> None:
    service, _ = _world(ana=_layout("tasks_today"))
    (first,) = _mine(service)
    key, view_id = first.key or "", first.views[0].view_id

    with pytest.raises(LastDashboardViewError):
        service.delete_view(key, view_id, **_ANA)
    added = service.create_view(key, name="Neu", layout=_layout("plant_grid"), **_ANA)
    copied = service.duplicate_view(key, view_id, name="Kopie", **_ANA)

    assert added.views[0] == first.views[0]
    assert [(v.name, v.layout) for v in copied.views[1:]] == [
        ("Neu", _layout("plant_grid")),
        ("Kopie", _layout("tasks_today")),
    ]
    for _ in range(7):
        service.create_view(key, name=None, layout=None, **_ANA)
    with pytest.raises(DashboardViewLimitReachedError):
        service.create_view(key, name=None, layout=None, **_ANA)
    assert len(service.delete_view(key, view_id, **_ANA).views) == 9


def test_every_layout_sent_is_checked() -> None:
    service, repo = _world()
    invalid = _layout("harvest_forecast", config={"timeframe_days": 0})

    with pytest.raises(ValidationError):
        _create(service, "Balkon", None, invalid)
    with pytest.raises(ValidationError):
        service.create_view(_mine(service)[0].key or "", name=None, layout=invalid, **_ANA)
    assert repo.writes == 0


@pytest.mark.parametrize("owner", [{"user_key": "ben"}, {"tenant_key": "t2"}], ids=["other user", "other tenant"])
def test_managing_reaches_only_the_callers_dashboards(owner: dict[str, str]) -> None:
    service, _ = _world()
    dashboard = _create(service, "Balkon", None, None)
    key, view_id = dashboard.key or "", dashboard.views[0].view_id
    before = _mine(service)
    other = _ANA | owner

    for attempt in (
        lambda: service.duplicate_dashboard(key, name=None, **other),
        lambda: service.update_dashboard(key, rename=("X",), **other),
        lambda: service.delete_dashboard(key, **other),
        lambda: service.reset_dashboard(key, **other),
        lambda: service.create_view(key, name=None, layout=None, **other),
        lambda: service.duplicate_view(key, view_id, name=None, **other),
        lambda: service.delete_view(key, view_id, **other),
    ):
        with pytest.raises(NotFoundError):
            attempt()
    assert _mine(service) == before


def test_a_widget_from_a_template_stays_marked_through_storage_and_copy() -> None:
    """F-53 acceptance-4: without the mark the frontend would hide it again at a lower experience level."""
    service, _ = _world()
    layout = _layout("tank_status", "tasks_today")
    layout.widgets[0].shown_at_every_level = True
    created = service.create_dashboard(
        name="Hydro", views=[DashboardView(view_id="x", layout=layout)], user_key="ana", tenant_key="t1"
    )

    copy = service.duplicate_dashboard(created.key or "", name="Copy", user_key="ana", tenant_key="t1")

    for dashboard in (created, copy, service.get_dashboard(created.key or "", "ana", tenant_key="t1")):
        shown = dashboard.views[0].layout
        assert shown is not None
        assert [widget.shown_at_every_level for widget in shown.widgets] == [True, False]


def test_the_tank_widget_takes_its_setting_and_refuses_others() -> None:
    """F-54 acceptance-4."""
    service, _ = _world()
    (mine,) = service.list_dashboards("ana", tenant_key="t1")
    saved = _save(service, mine, _layout("tank_status", config={"only_conspicuous": True}), base=0)
    assert saved.views[0].layout is not None

    for config in ({"only_conspicuous": "yes"}, {"location_key": "bed"}):
        with pytest.raises(ValidationError):
            _save(service, saved, _layout("tank_status", config=config), base=1)
