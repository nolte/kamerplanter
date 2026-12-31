"""What the dashboard widgets that load their own data show (REQ-009 §1.8, F-24).

Unlike :class:`~app.domain.services.dashboard_service.DashboardService`, which aggregates one summary per page and
degrades a broken section to ``0``, each read here serves one widget and raises a failure: the widget must be able to
say that loading failed instead of "nothing to do".
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from app.common.enums import ReminderType
from app.domain.interfaces.dashboard_repositories import (
    CareDashboardSource,
    PlantDashboardRepository,
    TaskDashboardRepository,
)
from app.domain.models.species_names import CANONICAL_NAME_LANGUAGE
from app.domain.services.location_ownership import LocationTreeSource, owned_location_subtree

#: How many plants that need attention the overview names; it always tells how many there are.
ATTENTION_LIMIT = 20


@dataclass(frozen=True)
class DueTasks:
    """What the ``tasks_today`` widget lists (REQ-009 §1.8)."""

    items: list[dict[str, Any]]
    has_more: bool


@dataclass
class PlantAttention:
    """A plant that needs attention, and why."""

    plant_key: str
    plant_name: str
    overdue_tasks: int = 0
    overdue_care: list[ReminderType] = field(default_factory=list)


@dataclass(frozen=True)
class PlantsOverview:
    """What the ``active_plants_summary`` widget shows (REQ-009 §1.8)."""

    plants_active: int
    groups: list[dict[str, Any]]
    attention_total: int
    attention: list[PlantAttention]


class DashboardWidgetService:
    """The reads of ``tasks_today`` and ``active_plants_summary``. What care is due, the care service decides."""

    def __init__(
        self,
        *,
        plant_repo: PlantDashboardRepository,
        task_repo: TaskDashboardRepository,
        site_repo: LocationTreeSource,
        care_service: CareDashboardSource,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._plant_repo = plant_repo
        self._task_repo = task_repo
        self._site_repo = site_repo
        self._care_service = care_service
        self._clock = clock

    def get_due_tasks(
        self, *, tenant_key: str, location_key: str | None, include_overdue: bool, limit: int
    ) -> DueTasks:
        """Open tasks due today or overdue; a ``location_key`` the tenant does not own is a ``NotFoundError``."""
        today = self._clock().date()
        location_keys = (
            owned_location_subtree(self._site_repo, location_key, tenant_key) if location_key is not None else None
        )
        rows = self._task_repo.list_due_for_dashboard(
            today,
            tenant_key=tenant_key,
            include_overdue=include_overdue,
            location_keys=location_keys,
            limit=limit + 1,
        )
        items = [
            row | {"urgency": "overdue" if row["due_date"] < today.isoformat() else "due_today"} for row in rows[:limit]
        ]
        return DueTasks(items=items, has_more=len(rows) > limit)

    def get_plants_overview(
        self,
        *,
        tenant_key: str,
        group_by: Literal["phase", "location"],
        language: str = CANONICAL_NAME_LANGUAGE,
    ) -> PlantsOverview:
        """Living plants per phase or location, and the ones that need attention: an overdue task or overdue care."""
        groups = (
            self._plant_repo.count_active_by_location(tenant_key=tenant_key)
            if group_by == "location"
            else self._plant_repo.count_active_by_phase(tenant_key=tenant_key)
        )
        attention = {
            row["plant_key"]: PlantAttention(**row)
            for row in self._task_repo.list_plants_with_overdue_tasks(self._clock().date(), tenant_key=tenant_key)
        }
        for entry in self._care_service.get_care_dashboard_for_tenant(
            tenant_key=tenant_key, language=language, range_days=0
        ):
            if entry.urgency == "overdue":
                plant = attention.setdefault(entry.plant_key, PlantAttention(entry.plant_key, entry.plant_name))
                plant.overdue_care.append(entry.reminder_type)
        named = sorted(attention.values(), key=lambda plant: (plant.plant_name.casefold(), plant.plant_key))
        return PlantsOverview(
            plants_active=sum(group["count"] for group in groups),
            groups=groups,
            attention_total=len(named),
            attention=named[:ATTENTION_LIMIT],
        )
