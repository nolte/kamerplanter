"""Typed repository contracts consumed by the REQ-009 dashboard aggregator.

The :class:`~app.domain.services.dashboard_service.DashboardService` stitches
together a handful of cheap tenant-scoped counts and short lists. Historically it
probed each repository with ``hasattr(...)`` and silently fell back to ``0`` /
``[]`` — which masked the fact that *none* of the expected methods was
implemented, so every dashboard tile rendered a hard ``0`` regardless of tenant.

These ``Protocol`` classes make the required repository shape explicit and typed
(NFR-001 5-layer boundary: the service depends on an interface, not a concrete
ArangoDB repository). The service references them instead of ``Any`` and calls
the methods directly, so a future missing method surfaces as a loud
``AttributeError`` rather than collapsing into a legit-looking empty state
(REQ-009 R7).

Structural typing (``Protocol``) is intentional: the concrete Arango repositories
already inherit their own ``I…Repository`` ABCs, and the dashboard only needs a
narrow read-side view onto each. No repository has to inherit these Protocols to
satisfy them.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import date
from typing import Any, Protocol, runtime_checkable

from app.common.enums import ReminderType
from app.domain.models.care_reminder import CareDashboardEntry


@runtime_checkable
class PlantDashboardRepository(Protocol):
    """Plant-instance counts + list for the "active plants" / "plant grid" tiles."""

    def count_for_tenant(self, tenant_key: str) -> int:
        """Total plant instances owned by ``tenant_key``."""
        ...

    def count_active_for_tenant(self, tenant_key: str) -> int:
        """Alive plant instances (``removed_on == null``) owned by ``tenant_key``."""
        ...

    def list_active_for_tenant(self, tenant_key: str, limit: int, *, language: str = "de") -> list[dict[str, Any]]:
        """Newest alive plant instances for the plant grid (#488).

        Each row carries ``_key`` plus the per-card status fields the rich grid
        renders: ``plant_name`` / ``species_key`` / ``cultivar_key`` /
        ``cultivar_name``, ``phase_key`` / ``phase_name``, ``location_key`` /
        ``location_name`` and an open-task marker (``has_open_task`` +
        ``next_due_date``). Resolved server-side in one query (no N+1).
        ``species_common_name`` is worded in ``language`` (#2902).
        """
        ...

    def count_active_by_phase(self, *, tenant_key: str) -> list[dict[str, Any]]:
        """Alive plant instances per growth phase: ``key`` / ``name`` / ``count``; ``key`` null without a phase."""
        ...

    def count_active_by_location(self, *, tenant_key: str) -> list[dict[str, Any]]:
        """Alive plant instances per location: ``key`` / ``name`` / ``count``; ``key`` null without a location."""
        ...


@runtime_checkable
class TaskDashboardRepository(Protocol):
    """Task counts + upcoming list for the "tasks today" tile.

    All three surfaces are the *generic* task view and therefore exclude
    care-reminder tasks (``category == "care_reminder"``), which own the
    dedicated ``care_reminders_due`` tile — so a care reminder is never
    double-counted across the two tiles (#508).
    """

    def count_open_due_on(self, tenant_key: str, today: date) -> int:
        """Open non-care tasks (``status IN {pending, in_progress}``) due on ``today``."""
        ...

    def count_overdue(self, tenant_key: str, today: date) -> int:
        """Open non-care tasks whose due date is strictly before ``today``."""
        ...

    def list_upcoming(
        self,
        tenant_key: str,
        today: date,
        window_end: date,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Open non-care tasks due within ``[today, window_end]``, soonest first."""
        ...

    def list_due_for_dashboard(
        self,
        today: date,
        *,
        tenant_key: str,
        include_overdue: bool,
        location_keys: list[str] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Open, unblocked non-care tasks due today (and overdue), the longest due first, with names."""
        ...

    def list_plants_with_overdue_tasks(self, today: date, *, tenant_key: str) -> list[dict[str, Any]]:
        """Alive plants with overdue, unblocked non-care tasks: ``plant_key`` / ``plant_name`` / ``overdue_tasks``."""
        ...


@runtime_checkable
class TankDashboardRepository(Protocol):
    """Tank count for the "tanks low" tile."""

    def count_below_threshold(self, tenant_key: str) -> int:
        """Tanks whose latest fill level is below their low-fill threshold."""
        ...


@runtime_checkable
class CareReminderDashboardRepository(Protocol):
    """Care-reminder count for the "care reminders" tile."""

    def count_due_on(self, tenant_key: str, today: date) -> int:
        """Care reminders actionable on ``today`` (due today plus overdue)."""
        ...


class CareDashboardSource(Protocol):
    """The care service's verdict on what is due (REQ-022 §4); the dashboard has no care rule of its own."""

    def get_care_dashboard_for_tenant(
        self,
        *,
        tenant_key: str,
        language: str = "de",
        location_key: str | None = None,
        reminder_types: Collection[ReminderType] | None = None,
        range_days: int | None = None,
    ) -> list[CareDashboardEntry]: ...
