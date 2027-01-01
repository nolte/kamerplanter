from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import structlog
from pydantic import ValidationError as ModelValidationError

from app.common.datetimes import today_utc
from app.common.enums import IrrigationSystem, MaintenanceStatus
from app.common.exceptions import NotFoundError, ValidationError
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import require_owned_document
from app.common.types import MaintenanceScheduleKey, PlantingRunKey, TankKey
from app.data_access.arango.base_repository import get_all_pages
from app.domain.engines.nutrient_plan_engine import PlanPosition, resolve_plan_entry
from app.domain.engines.tank_engine import TankEngine
from app.domain.interfaces.fertilizer_repository import IFertilizerRepository
from app.domain.interfaces.tank_repository import ITankRepository
from app.domain.models.nutrient_plan import NutrientPlanPhaseEntry
from app.domain.models.tank import (
    MaintenanceLog,
    MaintenanceSchedule,
    Tank,
    TankFillEvent,
    TankReading,
    TankState,
    maintenance_schedule_violation,
)
from app.domain.services.feeding_references import NutrientPlanSource, require_readable_nutrient_plan
from app.domain.services.fertilizer_references import assert_fertilizers_visible
from app.domain.services.location_ownership import SiteAnchorSource, resolve_owned_location

logger = structlog.get_logger()

#: What the overview counts as conspicuous beside a low level; "due soon" is not (operator decision 2026-12-26).
_CONSPICUOUS_STEPS = frozenset({MaintenanceStatus.OVERDUE, MaintenanceStatus.NEVER_PERFORMED})


@dataclass(frozen=True)
class TankOverviewItem:
    """One tank as the dashboard shows it (F-54)."""

    tank_key: str
    tank_name: str
    is_low: bool
    fill_level_percent: float | None
    fill_percent_at: datetime | None
    fill_level_liters: float | None
    fill_liters_at: datetime | None
    next_step: dict[str, Any] | None

    @property
    def is_conspicuous(self) -> bool:
        return self.is_low or (self.next_step is not None and self.next_step["status"] in _CONSPICUOUS_STEPS)


@dataclass(frozen=True)
class TankOverview:
    items: list[TankOverviewItem]
    #: How many tanks match the setting, also those beyond ``items``.
    total: int
    #: How many tanks the garden has: none at all is something else than nothing conspicuous.
    tanks_total: int


class TankService:
    def __init__(
        self,
        repo: ITankRepository,
        engine: TankEngine,
        fertilizer_repo: IFertilizerRepository | None = None,
        site_anchors: SiteAnchorSource | None = None,
        *,
        nutrient_plan_repo: NutrientPlanSource | None = None,
        run_position: Callable[[PlantingRunKey, str], PlanPosition | None] | None = None,
    ) -> None:
        self._repo = repo
        # #1872 review W2: the plans a fill event names, readable by the tank's tenant.
        self._nutrient_plan_repo = nutrient_plan_repo
        self._engine = engine
        # Where the plants of a run (key, tenant) stand for its plan; without it no entry applies (#3450).
        self._run_position = run_position
        self._fertilizer_repo = fertilizer_repo
        # The location → site reads that decide whose a location is (L3 of the
        # #1864 sweep). Without them a location reference is refused.
        self._site_anchors = site_anchors

    def _require_owned_location(self, location_key: str | None, tenant_key: str) -> None:
        """Refuse a ``location_key`` that is not the tenant's (#1864 sweep, L3).

        A tank's ``location_key`` was stored as given and a ``HAS_TANK`` edge
        written from the named location — any tenant's. ``GET …/tanks/{key}/
        active-nutrient-plans`` then read the runs at that location unscoped and
        returned another tenant's runs, plans and fertilizers. Anchored on the
        location's site (a location carries no usable ``tenant_key``, #1397); a
        foreign, site-less or unknown location answers 404.
        """
        if not location_key or not tenant_key:
            return
        if self._site_anchors is None:
            raise NotFoundError("Location", location_key)
        resolve_owned_location(self._site_anchors, location_key, tenant_key)

    # ── Tank CRUD ──────────────────────────────────────────────────────

    def list_tanks(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        tenant_key: str = "",
    ) -> tuple[list[Tank], int]:
        return self._repo.get_all(offset, limit, filters, tenant_key=tenant_key)

    def list_tanks_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
    ) -> list[Tank]:
        """One page of :meth:`list_tanks` without the count query (MT-035, #2131)."""
        return self._repo.get_all_window(offset, limit, filters, tenant_key=tenant_key)

    def get_tank(self, key: TankKey, tenant_key: str = "") -> Tank:
        if not tenant_key:
            return self._repo.get_or_raise(key)
        return self._owned_tank(key, tenant_key=tenant_key)

    def _owned_tank(self, key: TankKey, *, tenant_key: str) -> Tank:
        """The tank ``key`` of ``tenant_key``, or 404 — the load every write starts with (#2107).

        The write methods used to reload the tank with :meth:`get_tank` and **no**
        tenant, relying on the router having called ``get_tank(key, tenant_key=…)``
        first (check-then-act, the #948 sibling-drift class). The predicate now
        lives here, unconditionally: :func:`verify_tenant_ownership` answers a
        foreign tank and an empty caller tenant alike with ``NotFoundError``.
        """
        return require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "Tank")

    def create_tank(
        self,
        tank: Tank,
        irrigation_system: IrrigationSystem | None = None,
        create_default_schedules: bool = True,
        *,
        tenant_key: str,
    ) -> Tank:
        # Stamped here, not trusted from the caller, and an empty tenant refused:
        # ``_require_owned_location`` skips a tank without one (#2107 review, S1).
        if not tenant_key:
            raise ValueError("create_tank is tenant-scoped and requires a non-empty tenant_key (#2107).")
        tank.tenant_key = tenant_key
        self._require_owned_location(tank.location_key, tenant_key)
        # Validate assignment if location has irrigation info
        if irrigation_system is not None:
            self._engine.validate_tank_assignment(tank.tank_type, irrigation_system)

        created = self._repo.create(tank)

        # Create default maintenance schedules
        if create_default_schedules and created.key:
            defaults = self._engine.get_default_schedules(tank.tank_type)
            for d in defaults:
                schedule = MaintenanceSchedule(
                    tank_key=created.key,
                    maintenance_type=d["type"],
                    interval_days=d["interval_days"],
                    priority=d["priority"],
                    reminder_days_before=min(3, d["interval_days"] - 1),
                )
                self._repo.create_schedule(schedule)

        return created

    def update_tank(self, key: TankKey, data: dict, *, tenant_key: str) -> Tank:
        tank = self._owned_tank(key, tenant_key=tenant_key)
        if "location_key" in data:
            self._require_owned_location(data["location_key"], tenant_key)
        allowed_fields = {
            "name",
            "tank_type",
            "volume_liters",
            "material",
            "has_lid",
            "has_air_pump",
            "has_circulation_pump",
            "has_heater",
            "is_light_proof",
            "has_uv_sterilizer",
            "has_ozone_generator",
            "installed_on",
            "notes",
            "location_key",
        }
        old_location = tank.location_key
        for field, value in data.items():
            if field in allowed_fields:
                setattr(tank, field, value)
        updated = self._repo.update(key, tank)
        # Update location edge when location_key changed
        if tank.location_key != old_location:
            self._repo.update_location(key, old_location, tank.location_key)
        return updated

    def delete_tank(self, key: TankKey, *, tenant_key: str) -> bool:
        self._owned_tank(key, tenant_key=tenant_key)
        return self._repo.delete(key)

    # ── State management ───────────────────────────────────────────────

    def record_state(self, tank_key: TankKey, state: TankState, *, tenant_key: str) -> TankState:
        tank = self._owned_tank(tank_key, tenant_key=tenant_key)
        state.tank_key = tank_key

        # Validate and auto-calculate fill level
        fill_liters, fill_percent = self._engine.validate_fill_level(
            tank.volume_liters,
            state.fill_level_liters,
            state.fill_level_percent,
        )
        state.fill_level_liters = fill_liters
        state.fill_level_percent = fill_percent

        return self._repo.create_state(state)

    def get_states(
        self,
        tank_key: TankKey,
        offset: int = 0,
        limit: int = 50,
    ) -> list[TankState]:
        self.get_tank(tank_key)
        return self._repo.get_states(tank_key, offset, limit)

    def get_latest_state(self, tank_key: TankKey) -> TankState | None:
        self.get_tank(tank_key)
        return self._repo.get_latest_state(tank_key)

    # ── Alerts ─────────────────────────────────────────────────────────

    def get_alerts(self, tank_key: TankKey, target_ec_ms: float | None = None) -> list[dict]:
        tank = self.get_tank(tank_key)
        state = self._repo.get_latest_state(tank_key)
        if state is None:
            return []
        last_fill = self._repo.get_latest_full_change(tank_key)
        return self._engine.check_alerts(tank, state, last_fill, target_ec_ms)

    # ── Maintenance logging ────────────────────────────────────────────

    def log_maintenance(self, tank_key: TankKey, log: MaintenanceLog, *, tenant_key: str) -> MaintenanceLog:
        self._owned_tank(tank_key, tenant_key=tenant_key)
        log.tank_key = tank_key
        return self._repo.create_maintenance_log(log)

    def get_maintenance_history(
        self,
        tank_key: TankKey,
        offset: int = 0,
        limit: int = 50,
    ) -> list[MaintenanceLog]:
        self.get_tank(tank_key)
        return self._repo.get_maintenance_logs(tank_key, offset, limit)

    # ── Due maintenance ────────────────────────────────────────────────

    def get_due_maintenances(self, tank_key: TankKey) -> list[dict]:
        self.get_tank(tank_key)
        schedules = self._repo.get_schedules(tank_key)
        results = []
        for schedule in schedules:
            if not schedule.is_active:
                continue
            last_log = self._repo.get_last_maintenance_by_type(
                tank_key,
                schedule.maintenance_type.value,
            )
            info = self._engine.calculate_next_maintenance(schedule, last_log)
            info["tank_key"] = tank_key
            results.append(info)
        return results

    def get_all_due_maintenances(self, tenant_key: str = "") -> list[dict]:
        """Get due maintenances across all tanks of the tenant."""
        tanks = get_all_pages(self._repo, tenant_key=tenant_key)  # every tank, not the first 1000 (#2015)
        results = []
        for tank in tanks:
            if tank.key:
                tank_dues = self.get_due_maintenances(tank.key)
                for due in tank_dues:
                    due["tank_name"] = tank.name
                results.extend(tank_dues)
        return results

    def get_overview(self, *, tenant_key: str, only_conspicuous: bool = False, limit: int = 10) -> TankOverview:
        """Level and next maintenance step of the garden's tanks, the conspicuous ones first (F-54)."""
        tanks = [self._overview_item(reading) for reading in self._repo.list_readings(tenant_key=tenant_key)]
        matching = [tank for tank in tanks if tank.is_conspicuous or not only_conspicuous]
        matching.sort(key=lambda tank: (not tank.is_conspicuous, tank.tank_name.casefold(), tank.tank_key))
        return TankOverview(items=matching[:limit], total=len(matching), tanks_total=len(tanks))

    def _overview_item(self, reading: TankReading) -> TankOverviewItem:
        dues = []
        for schedule in reading.schedules:
            performed_at = reading.last_performed.get(schedule.maintenance_type)
            log = MaintenanceLog(maintenance_type=schedule.maintenance_type, performed_at=performed_at)
            dues.append(self._engine.calculate_next_maintenance(schedule, log))
        return TankOverviewItem(
            tank_key=reading.tank_key,
            tank_name=reading.tank_name,
            is_low=reading.is_low,
            fill_level_percent=reading.fill_level_percent,
            fill_percent_at=reading.fill_percent_at,
            fill_level_liters=reading.fill_level_liters,
            fill_liters_at=reading.fill_liters_at,
            next_step=self._engine.next_step(dues),
        )

    # ── Schedule CRUD ──────────────────────────────────────────────────

    def create_schedule(
        self, tank_key: TankKey, schedule: MaintenanceSchedule, *, tenant_key: str
    ) -> MaintenanceSchedule:
        self._owned_tank(tank_key, tenant_key=tenant_key)
        schedule.tank_key = tank_key
        return self._repo.create_schedule(schedule)

    def get_schedules(self, tank_key: TankKey) -> list[MaintenanceSchedule]:
        self.get_tank(tank_key)
        return self._repo.get_schedules(tank_key)

    def _schedule_of_tank(
        self, tank_key: TankKey, key: MaintenanceScheduleKey, *, tenant_key: str
    ) -> MaintenanceSchedule:
        """The schedule ``key`` **of tank** ``tank_key`` in ``tenant_key``, or 404 (#1867).

        The tank is resolved under the tenant; the schedule must belong to it. A
        schedule loaded by its key alone let any tank owner change or delete any
        tenant's schedule. A foreign and an unknown schedule answer the same.
        """
        self._owned_tank(tank_key, tenant_key=tenant_key)
        schedule = owned_or_conflict(
            lambda: self._repo.get_schedule_or_raise(key),
            lambda: self._repo.stored_schedule_tank(key) == tank_key,
            entity="MaintenanceSchedule",
            key=key,
        )
        if schedule is None or schedule.tank_key != tank_key:
            raise NotFoundError("MaintenanceSchedule", key)
        return schedule

    def update_schedule(
        self, tank_key: TankKey, key: MaintenanceScheduleKey, data: dict, *, tenant_key: str
    ) -> MaintenanceSchedule:
        existing = self._schedule_of_tank(tank_key, key, tenant_key=tenant_key)
        allowed_fields = {
            "interval_days",
            "reminder_days_before",
            "is_active",
            "priority",
            "auto_create_task",
            "instructions",
        }
        for field, value in data.items():
            if field in allowed_fields:
                setattr(existing, field, value)

        # A partial update is judged against the stored other half; the rule
        # itself is the model's (BACKEND.md §5.4).
        violation = maintenance_schedule_violation(
            interval_days=existing.interval_days,
            reminder_days_before=existing.reminder_days_before,
        )
        if violation is not None:
            raise ValidationError(violation)

        return self._repo.update_schedule(key, existing)

    def delete_schedule(self, tank_key: TankKey, key: MaintenanceScheduleKey, *, tenant_key: str) -> bool:
        self._schedule_of_tank(tank_key, key, tenant_key=tenant_key)
        return self._repo.delete_schedule(key)

    # ── Fill Events ──────────────────────────────────────────────────────

    def record_fill_event(
        self,
        tank_key: TankKey,
        event: TankFillEvent,
        nutrient_plan: dict | None = None,
        site_water_config: dict | None = None,
        *,
        tenant_key: str,
    ) -> dict:
        """Record a fill event, auto-create TankState from measured values."""
        tank = self._owned_tank(tank_key, tenant_key=tenant_key)
        event.tank_key = tank_key
        # A fill event carries no tenant; it is the tank's (#1713).
        assert_fertilizers_visible(
            self._fertilizer_repo,
            (f.product_key for f in event.fertilizers_used),
            tenant_key=tank.tenant_key,
            field="fertilizers_used",
            owner="TankService",
        )
        # The references a fill event names, under the tank's tenant (security
        # review of #1872, W2): the plan and the mixing result (a plan too, with
        # a ``mixed_into`` edge from it) must be global or the tenant's own, the
        # source tank the tenant's. They were stored as given.
        for plan_key in dict.fromkeys(k for k in (event.nutrient_plan_key, event.mixing_result_key) if k):
            require_readable_nutrient_plan(self._nutrient_plan_repo, plan_key, tank.tenant_key)
        if event.source_tank_key:
            self._owned_tank(event.source_tank_key, tenant_key=tenant_key)

        # Resolve water defaults via cascade
        event_data = event.model_dump(exclude_none=True)
        resolved = self._engine.resolve_water_defaults(
            event_data,
            nutrient_plan,
            site_water_config,
        )
        event.water_defaults_source = resolved.get("water_defaults_source")
        for field in ("water_source", "water_mix_ratio_ro_percent", "base_water_ec_ms"):
            if field in resolved and getattr(event, field) is None:
                setattr(event, field, resolved[field])

        # Engine validation (warnings only)
        warnings = self._engine.validate_fill_event(tank, event)

        # Persist fill event
        created = self._repo.create_fill_event(event)

        # Auto-create TankState from measured values
        tank_state = None
        if event.measured_ec_ms is not None or event.measured_ph is not None:
            state = TankState(
                tank_key=tank_key,
                ph=event.measured_ph,
                ec_ms=event.measured_ec_ms,
                fill_level_liters=event.volume_liters if event.fill_type.value == "full_change" else None,
                source="fill_event",
            )
            # Validate fill level
            fill_liters, fill_percent = self._engine.validate_fill_level(
                tank.volume_liters,
                state.fill_level_liters,
                state.fill_level_percent,
            )
            state.fill_level_liters = fill_liters
            state.fill_level_percent = fill_percent
            tank_state = self._repo.create_state(state)

        return {
            "fill_event": created,
            "tank_state": tank_state,
            "warnings": warnings,
            "water_defaults_source": event.water_defaults_source,
        }

    def get_fill_history(
        self,
        tank_key: TankKey,
        offset: int = 0,
        limit: int = 50,
    ) -> list[TankFillEvent]:
        self.get_tank(tank_key)
        return self._repo.get_fill_events(tank_key, offset, limit)

    def get_latest_fill(self, tank_key: TankKey) -> TankFillEvent | None:
        self.get_tank(tank_key)
        return self._repo.get_latest_fill_event(tank_key)

    def get_fill_stats(
        self,
        tank_key: TankKey,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict:
        self.get_tank(tank_key)
        return self._repo.get_fill_event_stats(tank_key, start_date, end_date)

    # ── Relationships ──────────────────────────────────────────────────

    # ── Active Nutrient Plans ─────────────────────────────────────────

    def get_active_nutrient_plans(self, tank_key: TankKey, *, tenant_key: str) -> list[dict]:
        """The plans of the active runs at this tank's location, read under ``tenant_key``, each with today's entry.

        One row per run: the tank feeds every run its own entry. The entry is picked by the rule of the run's dosages
        (:func:`resolve_plan_entry`), for the phase most of its plants are in (#3450).
        """
        self._owned_tank(tank_key, tenant_key=tenant_key)
        rows = self._repo.get_active_nutrient_plans(tank_key, tenant_key=tenant_key)
        return [self._with_current_entry(row, tenant_key) for row in rows]

    def _with_current_entry(self, row: dict[str, Any], tenant_key: str) -> dict[str, Any]:
        """``row`` with the phase of the run, the entry that applies today and only that entry's fertilizers."""
        position = self._run_position(row["run_key"], tenant_key) if self._run_position is not None else None
        stored: list[dict[str, Any]] = row.get("all_phase_entries") or []
        try:
            entries = [NutrientPlanPhaseEntry.model_validate(entry) for entry in stored]
        except ModelValidationError:
            # A stored entry the model refuses leaves this run without an entry, not the whole tank without an answer.
            logger.warning("tank_plan_entries_unreadable", run_key=row["run_key"])
            entries = []
        match = (
            resolve_plan_entry(entries, position, row.get("cycle_restart_from_sequence"), today=today_utc())
            if position is not None
            else None
        )
        current = stored[entries.index(match.entry)] if match is not None else None
        channels = match.entry.delivery_channels if match is not None else []
        dosed = {dosage.fertilizer_key for channel in channels for dosage in channel.fertilizer_dosages}
        return {
            **row,
            "current_phase": position.phase_name if position is not None else None,
            "current_phase_entry": current,
            "fertilizers": [f for f in row.get("fertilizers") or [] if f["key"] in dosed],
        }

    def link_feeds_from(self, tank_key: TankKey, source_tank_key: TankKey, *, tenant_key: str) -> None:
        # Both tanks under the tenant (#1871 B5): the source used to be resolved
        # unscoped — a FEEDS_FROM edge to a foreign tank, and 201 vs 404 told the
        # caller whether that tank existed. ``_owned_tank`` refuses an empty
        # tenant as well (review of #1876, SEC-005).
        self._owned_tank(tank_key, tenant_key=tenant_key)
        self._owned_tank(source_tank_key, tenant_key=tenant_key)
        if tank_key == source_tank_key:
            raise ValidationError("A tank cannot feed from itself.")
        self._repo.link_feeds_from(tank_key, source_tank_key)
