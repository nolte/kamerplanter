from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from app.common.datetimes import ensure_aware_utc
from app.common.enums import (
    CATEGORY_COLORS,
    CalendarEventCategory,
    CalendarEventSource,
    PlanTimeBase,
)
from app.domain.engines.nutrient_plan_engine import PlanPosition, resolve_plan_entry
from app.domain.engines.watering_volume_engine import SUBSTRATE_WATERING_RATIO as _SUBSTRATE_WATERING_RATIO
from app.domain.models.calendar import CalendarEvent, CalendarEventsQuery


@dataclass(frozen=True)
class CalendarSourceRows:
    """The pre-loaded rows one calendar request is aggregated from (#1638).

    Loaded by :class:`~app.domain.services.calendar_service.CalendarService`
    through :class:`~app.domain.interfaces.calendar_source_repository.ICalendarSourceRepository`;
    one field per event source, in the shape the repository returns them.
    ``fertilizer_names`` resolves the dosage hints of the watering forecast; a
    key missing from it is shown as the key itself.
    """

    tasks: list[dict] = field(default_factory=list)
    phase_plants: list[dict] = field(default_factory=list)
    maintenance_logs: list[dict] = field(default_factory=list)
    watering_logs: list[dict] = field(default_factory=list)
    forecast_plants: list[dict] = field(default_factory=list)
    fertilizer_names: dict[str, str] = field(default_factory=dict)


def _utc_day(value: datetime | str | None) -> date | None:
    moment = ensure_aware_utc(value)
    return moment.date() if moment is not None else None


@dataclass(frozen=True)
class _PlanEntryRow:
    """A raw phase-entry row in the shape the week rule reads (``nutrient_plan_engine.PlanEntry``)."""

    phase_name: str
    sequence_order: int
    week_start: int
    week_end: int
    time_base: PlanTimeBase
    row: dict[str, Any]

    @classmethod
    def of(cls, row: dict[str, Any]) -> _PlanEntryRow:
        return cls(
            phase_name=row.get("phase_name", ""),
            sequence_order=row.get("sequence_order", 0),
            week_start=row.get("week_start", 0),
            week_end=row.get("week_end", 0),
            # Read raw: an entry stored before the field existed counts from planting (#3427).
            time_base=row.get("time_base") or PlanTimeBase.FROM_PLANTING,
            row=row,
        )


class CalendarAggregationEngine:
    """Aggregate calendar events from multiple sources (tasks, phase transitions, maintenance, watering).

    Stateless since #1638: it used to run its own AQL against a database handle.
    The rows now arrive pre-loaded as :class:`CalendarSourceRows`, and the
    queries live in
    :class:`~app.data_access.arango.calendar_source_repository.ArangoCalendarSourceRepository`.
    """

    @staticmethod
    def window(query: CalendarEventsQuery) -> tuple[datetime, datetime]:
        """The UTC bounds a query's date range covers: first second to last second."""
        start_dt = datetime.combine(query.start_date, time.min, tzinfo=UTC)
        end_dt = datetime.combine(query.end_date, time(23, 59, 59), tzinfo=UTC)
        return start_dt, end_dt

    @staticmethod
    def forecast_fertilizer_keys(forecast_plants: list[dict]) -> list[str]:
        """Every fertilizer key a forecast row's plan entries name, deduplicated.

        A superset of the keys :meth:`_resolve_dosage_metadata` will look up, so
        the caller can resolve their names in one read before aggregating.
        """
        keys: dict[str, None] = {}
        for doc in forecast_plants:
            for entry in doc.get("plan_entries") or []:
                for channel in entry.get("delivery_channels") or []:
                    for dosage in channel.get("fertilizer_dosages") or []:
                        key = dosage.get("fertilizer_key")
                        if key:
                            keys[key] = None
        return list(keys)

    def aggregate(self, query: CalendarEventsQuery, rows: CalendarSourceRows) -> list[CalendarEvent]:
        start_dt, end_dt = self.window(query)

        events: list[CalendarEvent] = []
        events.extend(self._task_events(rows.tasks))
        events.extend(self._phase_transition_events(start_dt, end_dt, rows.phase_plants))
        events.extend(self._maintenance_events(rows.maintenance_logs))
        events.extend(self._watering_events(rows.watering_logs))
        events.extend(self._watering_forecast_events(query, rows.forecast_plants, rows.fertilizer_names))

        if query.categories:
            events = [e for e in events if e.category in query.categories]

        events.sort(key=lambda e: e.start or datetime.min.replace(tzinfo=UTC))
        return events

    def _task_events(self, tasks: list[dict]) -> list[CalendarEvent]:
        events = []
        for doc in tasks:
            category = self._task_category_map(doc.get("category", ""))
            events.append(
                CalendarEvent(
                    id=f"task:{doc['_key']}",
                    title=doc.get("name", ""),
                    description=doc.get("instruction", ""),
                    category=category,
                    source=CalendarEventSource.TASK,
                    color=CATEGORY_COLORS.get(category, "#607D8B"),
                    start=self._parse_dt(doc.get("due_date")),
                    all_day=True,
                    plant_key=doc.get("plant_key"),
                    task_key=doc.get("_key"),
                )
            )
        return events

    def _phase_transition_events(
        self,
        start: datetime,
        end: datetime,
        plants: list[dict],
    ) -> list[CalendarEvent]:
        """Return phase spans (actual + projected) that overlap the requested date range.

        For each active plant:
        1. Load its lifecycle growth phases (sorted by sequence_order)
        2. Load its phase history (actual transitions)
        3. Build a full timeline: completed → current → projected
        4. Emit CalendarEvents for phases overlapping [start, end]
        """
        now = datetime.now(UTC)
        cat = CalendarEventCategory.PHASE_TRANSITION
        color = CATEGORY_COLORS.get(cat, "#9C27B0")
        events: list[CalendarEvent] = []

        for doc in plants:
            plant_key = doc.get("plant_key", "")
            plant_label = doc.get("plant_name") or doc.get("instance_id") or ""
            run_key = doc.get("run_key")
            run_name = doc.get("run_name", "")

            base_meta: dict = {
                "plant_instance_key": plant_key,
                "instance_id": doc.get("instance_id", ""),
                "plant_name": plant_label,
            }
            if run_key:
                base_meta["run_key"] = run_key
                base_meta["run_name"] = run_name

            # Build history lookup by phase_name
            history_by_name: dict[str, dict] = {}
            for h in doc.get("phase_histories", []):
                history_by_name[h.get("phase_name", "")] = h

            current_phase = doc.get("current_phase", "")
            growth_phases = doc.get("growth_phases", [])
            last_end: datetime | None = None

            for gp in growth_phases:
                gp_name = gp.get("name", "")
                gp_key = gp.get("_key", "")
                typical_days = gp.get("typical_duration_days", 14)
                h = history_by_name.get(gp_name)

                entered = self._parse_dt(h.get("entered_at")) if h else None
                exited = self._parse_dt(h.get("exited_at")) if h else None
                exited_in_past = exited is not None and exited <= now

                if h and entered and exited_in_past:
                    # Completed phase
                    phase_start = entered
                    phase_end = exited
                    status = "completed"
                    last_end = exited
                elif gp_name == current_phase or (h and entered and not exited_in_past):
                    # Current phase
                    phase_start = entered or last_end
                    if exited and not exited_in_past:
                        phase_end = exited
                    elif phase_start:
                        phase_end = phase_start + timedelta(days=typical_days)
                    else:
                        continue
                    status = "current"
                    last_end = phase_end
                else:
                    # Projected phase
                    if last_end is None:
                        continue
                    phase_start = last_end
                    phase_end = phase_start + timedelta(days=typical_days)
                    status = "projected"
                    last_end = phase_end

                # Check overlap with requested range
                if phase_start > end or phase_end < start:
                    continue

                title = f"{plant_label}: {gp_name}" if plant_label else f"Phase: {gp_name}"
                meta = {**base_meta, "phase_name": gp_name, "status": status}

                ev_id = f"phase:{plant_key}:{gp_key}" if status != "completed" else f"phase:{h['_key']}"
                events.append(
                    CalendarEvent(
                        id=ev_id,
                        title=title,
                        description="",
                        category=cat,
                        source=CalendarEventSource.PHASE_TRANSITION,
                        color=color,
                        start=phase_start,
                        end=phase_end,
                        all_day=True,
                        plant_key=plant_key,
                        metadata=meta,
                    )
                )

        return events

    def _maintenance_events(self, logs: list[dict]) -> list[CalendarEvent]:
        events = []
        for doc in logs:
            cat = CalendarEventCategory.TANK_MAINTENANCE
            events.append(
                CalendarEvent(
                    id=f"maint:{doc['_key']}",
                    title=doc.get("action", "Maintenance"),
                    description=doc.get("notes", ""),
                    category=cat,
                    source=CalendarEventSource.MAINTENANCE_LOG,
                    color=CATEGORY_COLORS.get(cat, "#00BCD4"),
                    start=self._parse_dt(doc.get("performed_at")),
                    all_day=False,
                )
            )
        return events

    def _watering_events(self, logs: list[dict]) -> list[CalendarEvent]:
        events = []
        for doc in logs:
            cat = CalendarEventCategory.FEEDING
            plant_names = doc.get("resolved_plant_names", [])
            plant_label = ", ".join(plant_names) if plant_names else ""
            has_ferts = len(doc.get("fertilizers_used", [])) > 0
            action = "Feeding" if has_ferts else "Watering"
            title = f"{plant_label}: {action}" if plant_label else action
            plant_keys = doc.get("plant_keys", [])
            events.append(
                CalendarEvent(
                    id=f"water:{doc['_key']}",
                    title=title,
                    description=doc.get("notes", ""),
                    category=cat,
                    source=CalendarEventSource.WATERING,
                    color=CATEGORY_COLORS.get(cat, "#2196F3"),
                    start=self._parse_dt(doc.get("logged_at")),
                    all_day=False,
                    plant_key=plant_keys[0] if plant_keys else None,
                    metadata={
                        "volume_liters": doc.get("volume_liters"),
                        "application_method": doc.get("application_method"),
                        "plant_names": plant_names,
                    },
                )
            )
        return events

    def _watering_forecast_events(
        self,
        query: CalendarEventsQuery,
        plants: list[dict],
        fertilizer_names: dict[str, str],
    ) -> list[CalendarEvent]:
        """Project future watering dates from CareProfiles of active plant instances.

        Phase-aware interval resolution:
          1. Cultivar.phase_watering_overrides[phase_name]  (user-maintained per cultivar)
          2. GrowthPhase.watering_interval_days              (species lifecycle default)
          3. CareProfile.watering_interval_days               (flat fallback)
        """
        from app.domain.engines.watering_forecast_engine import WateringForecastEngine
        from app.domain.models.care_reminder import CareProfile

        forecast_engine = WateringForecastEngine()

        now = datetime.now(UTC)
        events: list[CalendarEvent] = []
        cat = CalendarEventCategory.WATERING_FORECAST
        color = CATEGORY_COLORS.get(cat, "#42A5F5")

        for doc in plants:
            cp_data = doc.get("care_profile")
            if not cp_data:
                continue

            try:
                profile = CareProfile(**{k: v for k, v in cp_data.items() if not k.startswith("_") or k == "_key"})
            except Exception:
                continue

            # Determine last watering date
            last_raw = doc.get("last_watering")
            if last_raw:
                last_date = self._parse_dt(last_raw)
                base_date = last_date.date() if last_date else query.start_date
            else:
                base_date = query.start_date

            # Build phase intervals from lifecycle + cultivar overrides
            phase_intervals = self._build_phase_intervals(
                doc.get("growth_phases", []),
                doc.get("phase_histories", []),
                doc.get("current_phase", ""),
                doc.get("cultivar_phase_overrides"),
                now,
            )

            forecast_dates = forecast_engine.generate_forecast(
                profile=profile,
                last_watering_date=base_date,
                forecast_start=query.start_date,
                forecast_end=query.end_date,
                # The hemisphere of the plant's site, stamped on the row by the service
                # (REQ-022, #3201); a row without one is read as northern.
                hemisphere=doc.get("hemisphere") or "north",
                phase_intervals=phase_intervals or None,
            )

            plant_label = doc.get("plant_name") or doc.get("instance_id") or ""
            # Find the effective interval for metadata (current phase or fallback)
            current_interval = profile.watering_interval_days
            if phase_intervals:
                for pi in phase_intervals:
                    if pi.start_date <= now.date() <= pi.end_date:
                        current_interval = pi.interval_days
                        break

            # Resolve active nutrient plan phase entry for dosage hints
            dosage_meta = self._resolve_dosage_metadata(doc, now, fertilizer_names)

            for d in forecast_dates:
                events.append(
                    CalendarEvent(
                        id=f"wf:{doc['plant_key']}:{d.isoformat()}",
                        title=f"{plant_label}: Watering",
                        description="",
                        category=cat,
                        source=CalendarEventSource.WATERING_FORECAST,
                        color=color,
                        start=datetime.combine(d, time(9, 0), tzinfo=UTC),
                        all_day=True,
                        plant_key=doc.get("plant_key"),
                        metadata={
                            "plant_instance_key": doc.get("plant_key", ""),
                            "instance_id": doc.get("instance_id", ""),
                            "plant_name": plant_label,
                            "species_key": doc.get("species_key", ""),
                            "interval_days": current_interval,
                            **dosage_meta,
                        },
                    )
                )

        return events

    def _resolve_dosage_metadata(self, doc: dict, now: datetime, fertilizer_names: dict[str, str]) -> dict:
        """Extract dosage hints from the active nutrient plan phase entry."""
        entries = doc.get("plan_entries", [])
        if not entries:
            return {}

        position = self._plan_position(doc, now)
        if position is None:
            return {}
        match = resolve_plan_entry(
            [_PlanEntryRow.of(e) for e in entries], position, doc.get("plan_cycle_restart"), today=now.date()
        )
        if match is None:
            return {}
        active_entry = match.entry.row

        # Extract EC, pH targets and fertilizer dosages from enabled delivery channels
        target_ec: float | None = None
        target_ph: float | None = None
        dosages: list[dict] = []

        for ch in active_entry.get("delivery_channels", []):
            if not ch.get("enabled", True):
                continue
            if target_ec is None and ch.get("target_ec_ms") is not None:
                target_ec = ch["target_ec_ms"]
            if target_ph is None and ch.get("target_ph") is not None:
                target_ph = ch["target_ph"]
            for d in ch.get("fertilizer_dosages", []):
                if not d.get("optional", False):
                    dosages.append(
                        {
                            "fertilizer_key": d.get("fertilizer_key", ""),
                            "ml_per_liter": d.get("ml_per_liter", 0),
                        }
                    )

        # Resolve fertilizer names (pre-loaded; an unresolved key shows as itself)
        for d in dosages:
            d["product_name"] = fertilizer_names.get(d["fertilizer_key"], d["fertilizer_key"])

        meta: dict = {
            "phase_name": active_entry.get("phase_name", ""),
            "plan_name": doc.get("plan_name", ""),
            "plan_week": match.plan_week,
            "time_base": active_entry.get("time_base") or PlanTimeBase.FROM_PLANTING.value,
            "matched_by": match.matched_by,
            "phase_overrun": match.phase_overrun,
            "overrun_weeks": match.overrun_weeks,
        }
        if target_ec is not None:
            meta["target_ec_ms"] = target_ec
        if target_ph is not None:
            meta["target_ph"] = target_ph
        if dosages:
            meta["dosages"] = dosages

        # Watering volume hint from container + substrate
        container_l = doc.get("container_volume_liters")
        substrate_type = doc.get("substrate_type_override")
        if container_l and container_l > 0:
            ratio = _SUBSTRATE_WATERING_RATIO.get(substrate_type or "", 0.15)
            meta["volume_liters"] = round(container_l * ratio, 1)

        return meta

    @staticmethod
    def _plan_position(doc: dict[str, Any], now: datetime) -> PlanPosition | None:
        """Where the plant of a forecast row stands for its plan; ``None`` when nothing dates it yet.

        The open phase history leads, as in ``PlantInstanceService.get_plan_position``; the plant's own
        fields stand in. A plant that is not planted yet has no dosage to announce.
        """
        try:
            raw = doc.get("planted_on")
            planted_on = raw if isinstance(raw, date) and not isinstance(raw, datetime) else _utc_day(raw)
            open_phases = [h for h in doc.get("phase_histories") or [] if h.get("exited_at") is None]
            active = min(open_phases, key=lambda h: str(h.get("entered_at") or ""), default=None)
            started_on = _utc_day(active.get("entered_at") if active else doc.get("current_phase_started_at"))
        except (ValueError, TypeError):  # fmt: skip
            return None
        if planted_on is None or planted_on > now.date():
            return None
        return PlanPosition(
            phase_name=(active or {}).get("phase_name") or doc.get("current_phase") or "",
            phase_started_on=started_on,
            growing_since=planted_on,
            hemisphere=doc.get("hemisphere") or "north",
        )

    def _build_phase_intervals(
        self,
        growth_phases: list[dict],
        phase_histories: list[dict],
        current_phase: str,
        cultivar_overrides: dict[str, int] | None,
        now: datetime,
    ) -> list:
        """Build PhaseInterval list from lifecycle phases + cultivar overrides.

        Resolution: cultivar override > growth phase default.
        Only returns intervals for phases that have a watering_interval_days.
        """
        from app.domain.engines.watering_forecast_engine import PhaseInterval

        if not growth_phases:
            return []

        # History lookup by phase name
        history_by_name: dict[str, dict] = {}
        for h in phase_histories:
            history_by_name[h.get("phase_name", "")] = h

        cultivar_map = cultivar_overrides or {}
        intervals: list[PhaseInterval] = []
        last_end: datetime | None = None

        for gp in growth_phases:
            if gp is None:
                continue
            gp_name = gp.get("name", "")
            typical_days = gp.get("typical_duration_days", 14)
            h = history_by_name.get(gp_name)

            entered = self._parse_dt(h.get("entered_at")) if h else None
            exited = self._parse_dt(h.get("exited_at")) if h else None
            exited_in_past = exited is not None and exited <= now

            if h and entered and exited_in_past:
                phase_start = entered
                phase_end = exited
                last_end = exited
            elif gp_name == current_phase or (h and entered and not exited_in_past):
                phase_start = entered or last_end
                if exited and not exited_in_past:
                    phase_end = exited
                elif phase_start:
                    phase_end = phase_start + timedelta(days=typical_days)
                else:
                    continue
                last_end = phase_end
            else:
                if last_end is None:
                    continue
                phase_start = last_end
                phase_end = phase_start + timedelta(days=typical_days)
                last_end = phase_end

            # Resolve effective watering interval: cultivar > phase > skip
            interval = cultivar_map.get(gp_name) or gp.get("watering_interval_days")
            if interval is None:
                continue

            intervals.append(
                PhaseInterval(
                    phase_name=gp_name,
                    start_date=phase_start.date() if isinstance(phase_start, datetime) else phase_start,
                    end_date=phase_end.date() if isinstance(phase_end, datetime) else phase_end,
                    interval_days=interval,
                )
            )

        return intervals

    @staticmethod
    def _task_category_map(category: str) -> CalendarEventCategory:
        mapping = {
            "training": CalendarEventCategory.TRAINING,
            "pruning": CalendarEventCategory.PRUNING,
            "transplanting": CalendarEventCategory.TRANSPLANTING,
            "feeding": CalendarEventCategory.FEEDING,
            "ipm": CalendarEventCategory.IPM,
            "harvest": CalendarEventCategory.HARVEST,
            "maintenance": CalendarEventCategory.MAINTENANCE,
        }
        return mapping.get(category, CalendarEventCategory.CUSTOM)

    @staticmethod
    def _parse_dt(value: str | datetime | None) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            dt = value
        else:
            try:
                dt = datetime.fromisoformat(value)
            except (ValueError, TypeError):  # fmt: skip
                return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt
