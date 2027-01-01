"""REQ-018 Environment-control ArangoDB repository.

Persists actuators, their control schedules / rules / manual overrides, the
immutable control-event log and the (tenant-owned) phase control profiles. Graph
edges wire locations to actuators and actuators to their schedules/rules/
overrides/events.

All AQL is parameterised via ``bind_vars`` (never f-string interpolation of
values) and every tenant-scoped query filters on ``tenant_key`` (SEC-B4). The
collection constants (``col.*``) are the only values ever interpolated into a
query string, and they come from code, never from user input.
"""

from __future__ import annotations

from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import DocumentRevisionError, DocumentUpdateError

from app.common.exceptions import NotFoundError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.actuator import (
    Actuator,
    ControlEvent,
    ControlRule,
    ControlSchedule,
    EmergencyStop,
    ManualOverride,
    PhaseControlProfile,
)
from app.domain.models.site import Location

_WRITE_CONFLICT = 1200
_NOT_FOUND = 1202


class ArangoActuatorRepository(BaseArangoRepository[Actuator], IStoredOwner):
    """Repository for the REQ-018 environment-control domain."""

    is_tenant_scoped = True
    _model_cls = Actuator

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.ACTUATORS)
        self._schedules = BaseArangoRepository[ControlSchedule](db, col.CONTROL_SCHEDULES, ControlSchedule)
        self._rules = BaseArangoRepository[ControlRule](db, col.CONTROL_RULES, ControlRule)
        self._overrides = BaseArangoRepository[ManualOverride](db, col.MANUAL_OVERRIDES, ManualOverride)
        self._events = BaseArangoRepository[ControlEvent](db, col.CONTROL_EVENTS, ControlEvent)
        self._stops = BaseArangoRepository[EmergencyStop](db, col.EMERGENCY_STOPS, EmergencyStop)
        self._profiles = BaseArangoRepository[PhaseControlProfile](db, col.PHASE_CONTROL_PROFILES, PhaseControlProfile)
        self._locations = BaseArangoRepository[Location](db, col.LOCATIONS, Location)

    # ── Location ownership (used to verify location scope) ───────────────

    def get_location(self, key: str) -> Location | None:
        return self._locations.get_by_key(key)

    # ── Actuator CRUD ────────────────────────────────────────────────────

    def list_for_tenant(
        self,
        tenant_key: str,
        actuator_type: str | None = None,
        protocol: str | None = None,
        is_online: bool | None = None,
    ) -> list[Actuator]:
        self._require_tenant_key(tenant_key, "list_for_tenant")
        extra: list[tuple[str, str, Any]] = []
        if actuator_type:
            extra.append(("actuator_type", "==", actuator_type))
        if protocol:
            extra.append(("protocol", "==", protocol))
        if is_online is not None:
            extra.append(("is_online", "==", is_online))
        return self.find_by_field("tenant_key", tenant_key, sort="name", extra_filters=extra)

    def list_for_location(self, location_key: str, tenant_key: str) -> list[Actuator]:
        self._require_tenant_key(tenant_key, "list_for_location")
        return self.find_by_field(
            "location_key",
            location_key,
            sort="name",
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    def create_actuator(self, actuator: Actuator) -> Actuator:
        created = self.create(actuator)
        if actuator.location_key and created.key:
            location_id = f"{col.LOCATIONS}/{actuator.location_key}"
            actuator_id = f"{col.ACTUATORS}/{created.key}"
            self.create_edge(col.HAS_ACTUATOR, location_id, actuator_id)
            self.create_edge(col.ACTUATOR_CONTROLS_LOCATION, actuator_id, location_id)
        return created

    def update_actuator(self, key: str, actuator: Actuator) -> Actuator:
        return self.update(key, actuator)

    def delete_actuator(self, key: str) -> bool:
        actuator_id = f"{col.ACTUATORS}/{key}"
        self.delete_edges(col.HAS_ACTUATOR, actuator_id, direction="inbound")
        self.delete_edges(col.ACTUATOR_CONTROLS_LOCATION, actuator_id)
        # An irrigation zone (REQ-053 WP 7.4) that names this actuator loses it: no dead ``actuator_key``.
        self.delete_edges(col.ZONE_ACTUATED_BY, actuator_id, direction="inbound")
        self._db.aql.execute(
            f"FOR z IN {col.IRRIGATION_ZONES} FILTER z.actuator_key == @key "
            f"UPDATE z WITH {{ actuator_key: null }} IN {col.IRRIGATION_ZONES} OPTIONS {{ keepNull: false }}",
            bind_vars={"key": key},
        )
        for edge_col in (
            col.ACTUATOR_HAS_SCHEDULE,
            col.ACTUATOR_HAS_RULE,
            col.ACTUATOR_HAS_OVERRIDE,
            col.ACTUATOR_EVENT,
        ):
            self.delete_edges(edge_col, actuator_id)
        for child_col in (col.CONTROL_SCHEDULES, col.CONTROL_RULES, col.MANUAL_OVERRIDES, col.CONTROL_EVENTS):
            query = f"FOR doc IN {child_col} FILTER doc.actuator_key == @key REMOVE doc IN {child_col}"
            self._db.aql.execute(query, bind_vars={"key": key})
        return self.delete(key)

    # ── Schedules ────────────────────────────────────────────────────────

    def create_schedule(self, schedule: ControlSchedule) -> ControlSchedule:
        created = self._schedules.create(schedule)
        if schedule.actuator_key and created.key:
            self.create_edge(
                col.ACTUATOR_HAS_SCHEDULE,
                f"{col.ACTUATORS}/{schedule.actuator_key}",
                f"{col.CONTROL_SCHEDULES}/{created.key}",
            )
        return created

    def list_schedules(self, actuator_key: str, tenant_key: str) -> list[ControlSchedule]:
        return self._schedules.find_by_field(
            "actuator_key",
            actuator_key,
            sort="name",
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    def list_active_schedules(self, actuator_key: str) -> list[ControlSchedule]:
        return self._schedules.find_by_field("actuator_key", actuator_key, extra_filters=[("is_active", "==", True)])

    def get_schedule(self, key: str) -> ControlSchedule | None:
        return self._schedules.get_by_key(key)

    def stored_schedule_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a control schedule."""
        return self._schedules.stored_owner(key)

    def get_schedule_or_raise(self, key: str) -> ControlSchedule:
        return self._schedules.get_or_raise(key)

    def update_schedule(self, key: str, schedule: ControlSchedule) -> ControlSchedule:
        return self._schedules.update(key, schedule)

    def delete_schedule(self, key: str) -> bool:
        self.delete_edges(col.ACTUATOR_HAS_SCHEDULE, f"{col.CONTROL_SCHEDULES}/{key}", direction="inbound")
        return self._schedules.delete(key)

    # ── Rules ────────────────────────────────────────────────────────────

    def create_rule(self, rule: ControlRule) -> ControlRule:
        created = self._rules.create(rule)
        if rule.actuator_key and created.key:
            self.create_edge(
                col.ACTUATOR_HAS_RULE,
                f"{col.ACTUATORS}/{rule.actuator_key}",
                f"{col.CONTROL_RULES}/{created.key}",
            )
        if rule.sensor_location_key and created.key:
            # rule_monitors is a graph edge control_rules -> sensors; the sensor
            # key is optional, so only link when the rule references one.
            pass
        return created

    def list_rules(self, actuator_key: str, tenant_key: str) -> list[ControlRule]:
        return self._rules.find_by_field(
            "actuator_key",
            actuator_key,
            sort="priority",
            sort_direction="DESC",
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    def list_active_rules(self, actuator_key: str) -> list[ControlRule]:
        return self._rules.find_by_field("actuator_key", actuator_key, extra_filters=[("is_active", "==", True)])

    def list_rules_for_tenant(
        self,
        tenant_key: str,
        sensor_parameter: str | None = None,
        is_active: bool | None = None,
        is_safety: bool | None = None,
    ) -> list[ControlRule]:
        self._require_tenant_key(tenant_key, "list_rules_for_tenant")
        extra: list[tuple[str, str, Any]] = []
        if sensor_parameter:
            extra.append(("sensor_parameter", "==", sensor_parameter))
        if is_active is not None:
            extra.append(("is_active", "==", is_active))
        if is_safety is not None:
            extra.append(("is_safety_rule", "==", is_safety))
        return self._rules.find_by_field(
            "tenant_key", tenant_key, sort="priority", sort_direction="DESC", extra_filters=extra
        )

    def get_rule(self, key: str) -> ControlRule | None:
        return self._rules.get_by_key(key)

    def stored_rule_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a control rule."""
        return self._rules.stored_owner(key)

    def get_rule_or_raise(self, key: str) -> ControlRule:
        return self._rules.get_or_raise(key)

    def update_rule(self, key: str, rule: ControlRule) -> ControlRule:
        return self._rules.update(key, rule)

    def delete_rule(self, key: str) -> bool:
        self.delete_edges(col.ACTUATOR_HAS_RULE, f"{col.CONTROL_RULES}/{key}", direction="inbound")
        self.delete_edges(col.RULE_MONITORS, f"{col.CONTROL_RULES}/{key}")
        return self._rules.delete(key)

    # ── Manual overrides ─────────────────────────────────────────────────

    def create_override(self, override: ManualOverride) -> ManualOverride:
        created = self._overrides.create(override)
        if override.actuator_key and created.key:
            self.create_edge(
                col.ACTUATOR_HAS_OVERRIDE,
                f"{col.ACTUATORS}/{override.actuator_key}",
                f"{col.MANUAL_OVERRIDES}/{created.key}",
            )
        return created

    def get_active_override(self, actuator_key: str) -> ManualOverride | None:
        results = self._overrides.find_by_field(
            "actuator_key",
            actuator_key,
            sort="started_at",
            sort_direction="DESC",
            offset=0,
            limit=1,
            extra_filters=[("is_active", "==", True)],
        )
        return results[0] if results else None

    def deactivate_overrides_for_actuator(self, actuator_key: str) -> int:
        query = f"""
        FOR doc IN {col.MANUAL_OVERRIDES}
          FILTER doc.actuator_key == @actuator_key AND doc.is_active == true
          UPDATE doc WITH {{ is_active: false }} IN {col.MANUAL_OVERRIDES}
          RETURN 1
        """
        cursor = self._db.aql.execute(query, bind_vars={"actuator_key": actuator_key})
        return sum(1 for _ in cursor)

    def expire_overrides(self, now_iso: str) -> int:
        """Deactivate every active override whose ``expires_at`` has passed.

        Compared as instants (``DATE_TIMESTAMP``, see
        :mod:`app.data_access.arango.query_builder`). ``expires_at`` is required
        on :class:`ManualOverride`; an override whose expiry is missing or
        unreadable is treated as expired rather than left active for good.
        """
        query = f"""
        FOR doc IN {col.MANUAL_OVERRIDES}
          FILTER doc.is_active == true
            AND (
              DATE_TIMESTAMP(doc.expires_at) == null
              OR DATE_TIMESTAMP(doc.expires_at) <= DATE_TIMESTAMP(@now)
            )
          UPDATE doc WITH {{ is_active: false }} IN {col.MANUAL_OVERRIDES}
          RETURN 1
        """
        cursor = self._db.aql.execute(query, bind_vars={"now": now_iso})
        return sum(1 for _ in cursor)

    # ── Emergency stops (the lock of the automation, #3471) ──────────────

    def create_emergency_stop(self, stop: EmergencyStop) -> EmergencyStop:
        """Always a row of its own: two people triggering at once cannot overwrite each other."""
        return self._stops.create(stop)

    def complete_emergency_stop(self, key: str, fields: dict[str, Any]) -> EmergencyStop:
        """Record the outcome field by field, so it never touches a release."""
        return self._stops.update_fields(key, fields)

    def stored_emergency_stop_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of an emergency stop."""
        return self._stops.stored_owner(key)

    def get_emergency_stop_or_raise(self, key: str) -> EmergencyStop:
        return self._stops.get_or_raise(key)

    def list_active_emergency_stops(self, *, tenant_key: str) -> list[EmergencyStop]:
        self._require_tenant_key(tenant_key, "list_active_emergency_stops")
        return self._stops.find_by_field(
            "tenant_key", tenant_key, sort="triggered_at", extra_filters=[("lifted_at", "==", None)]
        )

    def lift_emergency_stops(self, keys: list[str], *, tenant_key: str, user_key: str, now_iso: str) -> int:
        """Lift exactly these stops of the tenant; one that is lifted already keeps who lifted it."""
        self._require_tenant_key(tenant_key, "lift_emergency_stops")
        query = f"""
        FOR doc IN {col.EMERGENCY_STOPS}
          FILTER doc.tenant_key == @tenant_key AND doc._key IN @keys AND doc.lifted_at == null
          UPDATE doc WITH {{ lifted_by: @user_key, lifted_at: @now, updated_at: @now }} IN {col.EMERGENCY_STOPS}
          RETURN 1
        """
        binds: dict[str, Any] = {"tenant_key": tenant_key, "keys": keys, "user_key": user_key, "now": now_iso}
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=binds))
        return sum(1 for _ in cursor)

    # ── Control events (immutable log) ───────────────────────────────────

    def create_event(self, event: ControlEvent) -> ControlEvent:
        created = self._events.create(event, default_now_fields=("timestamp",))
        if event.actuator_key and created.key:
            self.create_edge(
                col.ACTUATOR_EVENT,
                f"{col.ACTUATORS}/{event.actuator_key}",
                f"{col.CONTROL_EVENTS}/{created.key}",
            )
        return created

    def list_events(self, actuator_key: str, tenant_key: str, offset: int = 0, limit: int = 50) -> list[ControlEvent]:
        return self._events.find_by_field(
            "actuator_key",
            actuator_key,
            sort="timestamp",
            sort_direction="DESC",
            offset=offset,
            limit=limit,
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    def count_events(self, actuator_key: str, *, tenant_key: str) -> dict[str, int]:
        """Event totals of one actuator over its whole history, aggregated in AQL (#2025).

        Returns ``{"total": n, "switch_cycles": n, "failures": n}``. A switch cycle is
        an event whose ``new_state`` differs from its ``previous_state`` (a missing
        previous state counts, as ``None != "on"`` does in Python); a failure is an
        event whose ``success`` is not true. The statistics used to be computed from
        one page of 500 events and stopped counting past it.
        """
        query = f"""
        FOR doc IN {col.CONTROL_EVENTS}
          FILTER doc.actuator_key == @actuator_key AND doc.tenant_key == @tenant_key
          COLLECT AGGREGATE
            total = COUNT(1),
            switch_cycles = SUM(doc.previous_state != doc.new_state ? 1 : 0),
            failures = SUM(doc.success == true ? 0 : 1)
          RETURN {{ total, switch_cycles, failures }}
        """
        cursor = cast(
            Cursor, self._db.aql.execute(query, bind_vars={"actuator_key": actuator_key, "tenant_key": tenant_key})
        )
        row = next(cursor, None) or {}
        return {name: int(row.get(name) or 0) for name in ("total", "switch_cycles", "failures")}

    def list_events_for_location(
        self, location_key: str, tenant_key: str, offset: int = 0, limit: int = 50
    ) -> list[ControlEvent]:
        return self._events.find_by_field(
            "location_key",
            location_key,
            sort="timestamp",
            sort_direction="DESC",
            offset=offset,
            limit=limit,
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    # ── Phase control profiles ───────────────────────────────────────────

    def create_profile(self, profile: PhaseControlProfile) -> PhaseControlProfile:
        return self._profiles.create(profile)

    def list_profiles(self, tenant_key: str, is_template: bool | None = None) -> list[PhaseControlProfile]:
        self._require_tenant_key(tenant_key, "list_profiles")
        extra: list[tuple[str, str, Any]] = []
        if is_template is not None:
            extra.append(("is_template", "==", is_template))
        return self._profiles.find_by_field("tenant_key", tenant_key, sort="name", extra_filters=extra)

    def get_profile(self, key: str) -> PhaseControlProfile | None:
        return self._profiles.get_by_key(key)

    def stored_profile_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a control profile."""
        return self._profiles.stored_owner(key)

    def get_profile_or_raise(self, key: str) -> PhaseControlProfile:
        return self._profiles.get_or_raise(key)

    def get_profile_with_revision(self, key: str) -> tuple[PhaseControlProfile, str]:
        """The stored profile and the revision :meth:`replace_profile` compares."""
        row = self._profiles._get_doc(key)
        if row is None:
            raise NotFoundError("PhaseControlProfile", key)
        return PhaseControlProfile(**row), str(row["_rev"])

    def replace_profile(self, key: str, profile: PhaseControlProfile, *, expected_revision: str) -> PhaseControlProfile:
        """Write the whole profile if nobody wrote it since it was read, else ``WriteConflictError`` (F-60, #3460).

        Whether a target is allowed depends on the link and the other way round, so a change is only right for the
        row it was computed from. Every field is written, ``None`` included: linking takes the targets away.
        """
        data = self._profiles._to_doc(profile, exclude_none=False)
        data.pop("created_at", None)
        row = {**data, "updated_at": self._now(), "_key": key, "_rev": expected_revision}
        try:
            result = self._write_row(
                col.PHASE_CONTROL_PROFILES,
                row,
                lambda changed: self._db.collection(col.PHASE_CONTROL_PROFILES).update(
                    changed, return_new=True, keep_none=False, check_rev=True
                ),
                key=key,
            )
        except DocumentRevisionError as exc:
            raise WriteConflictError(col.PHASE_CONTROL_PROFILES) from exc
        except DocumentUpdateError as exc:
            if exc.error_code == _WRITE_CONFLICT:
                raise WriteConflictError(col.PHASE_CONTROL_PROFILES) from exc
            if exc.error_code == _NOT_FOUND:
                raise NotFoundError("PhaseControlProfile", key) from exc
            raise
        return PhaseControlProfile(**self._from_doc(cast("dict[str, Any]", result)["new"]))

    def delete_profile(self, key: str) -> bool:
        profile_id = f"{col.PHASE_CONTROL_PROFILES}/{key}"
        self.delete_edges(col.LOCATION_PROFILE, profile_id, direction="inbound")
        self.delete_edges(col.PHASE_PROFILE, profile_id, direction="inbound")
        return self._profiles.delete(key)

    def apply_profile_to_location(self, profile_key: str, location_key: str) -> None:
        location_id = f"{col.LOCATIONS}/{location_key}"
        # A location has at most one active override profile — replace it.
        self.delete_edges(col.LOCATION_PROFILE, location_id)
        self.create_edge(col.LOCATION_PROFILE, location_id, f"{col.PHASE_CONTROL_PROFILES}/{profile_key}")
