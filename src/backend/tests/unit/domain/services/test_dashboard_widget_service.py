"""F-24 acceptance-1 and -3 (REQ-009 §1.8) — what the self-loading dashboard widgets read."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ReminderType, SiteType
from app.common.exceptions import NotFoundError
from app.domain.models.care_reminder import CareDashboardEntry
from app.domain.models.site import Location, Site
from app.domain.services.dashboard_widget_service import ATTENTION_LIMIT, DashboardWidgetService

TENANT = "t-1"
TODAY = date(2026, 4, 29)


def _row(key: str, due: str) -> dict[str, Any]:
    return {"key": key, "name": key, "due_date": due}


def _care(plant: str, kind: ReminderType, urgency: str) -> CareDashboardEntry:
    return CareDashboardEntry(
        plant_key=plant, plant_name=plant.title(), reminder_type=kind, urgency=urgency, care_profile_key="cp"
    )


def _world(**results: Any) -> tuple[DashboardWidgetService, MagicMock, MagicMock]:
    locations = {
        "house": Location(_key="house", name="House", site_key="s1", area_m2=1.0),
        "bed": Location(_key="bed", name="Bed", site_key="s1", parent_location_key="house", area_m2=1.0),
        "foreign": Location(_key="foreign", name="X", site_key="s2", area_m2=1.0),
    }
    owners = {"s1": TENANT, "s2": "t-2"}
    sites = MagicMock()
    sites.get_location_by_key.side_effect = locations.get
    sites.get_site_by_key.side_effect = lambda key: Site(
        _key=key, name=key, type=SiteType.INDOOR, tenant_key=owners[key]
    )
    sites.get_locations_by_site.side_effect = lambda key: [x for x in locations.values() if x.site_key == key]
    tasks = MagicMock()
    tasks.list_due_for_dashboard.return_value = results.get("tasks", [])
    tasks.list_plants_with_overdue_tasks.return_value = results.get("overdue", [])
    plants = MagicMock()
    plants.count_active_by_phase.return_value = [
        {"key": "vegetative", "name": "Vegetative", "count": 3},
        {"key": None, "name": None, "count": 1},
    ]
    plants.count_active_by_location.return_value = [{"key": "bed", "name": "Bed", "count": 4}]
    care = MagicMock()
    care.get_care_dashboard_for_tenant.return_value = results.get("care", [])
    service = DashboardWidgetService(
        plant_repo=plants,
        task_repo=tasks,
        site_repo=sites,
        care_service=care,
        clock=lambda: datetime(2026, 4, 29, 9, tzinfo=UTC),
    )
    return service, tasks, care


def _due(service: DashboardWidgetService, **settings: Any):  # noqa: ANN202
    return service.get_due_tasks(
        tenant_key=TENANT, **({"location_key": None, "include_overdue": True, "limit": 5} | settings)
    )


class TestDueTasks:
    def test_an_overdue_task_is_told_from_one_due_today(self) -> None:
        service, _, _ = _world(tasks=[_row("late", "2026-04-20"), _row("now", "2026-04-29")])

        assert [(t["key"], t["urgency"]) for t in _due(service).items] == [("late", "overdue"), ("now", "due_today")]

    @pytest.mark.parametrize(("limit", "shown", "more"), [(1, 1, True), (2, 2, False)])
    def test_the_limit_is_kept_and_what_it_cuts_is_told(self, limit: int, shown: int, more: bool) -> None:
        service, _, _ = _world(tasks=[_row("a", "2026-04-29"), _row("b", "2026-04-29")])

        due = _due(service, limit=limit)

        assert (len(due.items), due.has_more) == (shown, more)

    def test_the_location_includes_what_lies_below_it(self) -> None:
        service, tasks, _ = _world()

        _due(service, location_key="house")

        assert tasks.list_due_for_dashboard.call_args.kwargs["location_keys"] == ["house", "bed"]

    @pytest.mark.parametrize("key", ["deleted", "foreign"])
    def test_a_location_the_tenant_does_not_have_is_not_found(self, key: str) -> None:
        service, tasks, _ = _world()

        with pytest.raises(NotFoundError):
            _due(service, location_key=key)
        tasks.list_due_for_dashboard.assert_not_called()

    def test_a_failure_is_not_an_empty_list(self) -> None:
        service, tasks, _ = _world()
        tasks.list_due_for_dashboard.side_effect = RuntimeError("database is down")

        with pytest.raises(RuntimeError):
            _due(service)


class TestPlantsOverview:
    def test_a_plant_needs_attention_for_an_overdue_task_or_overdue_care(self) -> None:
        service, _, care = _world(
            overdue=[{"plant_key": "basil", "plant_name": "Basil", "overdue_tasks": 2}],
            care=[
                _care("basil", ReminderType.WATERING, "overdue"),
                _care("aloe", ReminderType.REPOTTING, "overdue"),
                _care("cress", ReminderType.WATERING, "due_today"),
            ],
        )

        overview = service.get_plants_overview(tenant_key=TENANT, group_by="phase")

        assert [(p.plant_key, p.overdue_tasks, p.overdue_care) for p in overview.attention] == [
            ("aloe", 0, [ReminderType.REPOTTING]),
            ("basil", 2, [ReminderType.WATERING]),
        ]
        assert (overview.attention_total, overview.plants_active) == (2, 4)
        assert care.get_care_dashboard_for_tenant.call_args.kwargs["tenant_key"] == TENANT

    def test_the_grouping_is_chosen(self) -> None:
        service, _, _ = _world()

        overview = service.get_plants_overview(tenant_key=TENANT, group_by="location")

        assert overview.groups == [{"key": "bed", "name": "Bed", "count": 4}]

    def test_the_named_plants_are_bounded_and_the_total_is_not(self) -> None:
        many = ATTENTION_LIMIT + 3
        service, _, _ = _world(
            overdue=[{"plant_key": f"p{i:02}", "plant_name": f"P{i:02}", "overdue_tasks": 1} for i in range(many)]
        )

        overview = service.get_plants_overview(tenant_key=TENANT, group_by="phase")

        assert (len(overview.attention), overview.attention_total) == (ATTENTION_LIMIT, many)
