"""REQ-018 ActuatorService unit tests — dispatch, HA degradation, isolation.

Uses lightweight in-memory fakes for the repository, HA client and task
repository so the service's control-flow (HA success, HA failure -> fallback
task + offline, manual actuator -> fallback task, tenant isolation, emergency
stop) is verified without a database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.common.enums import (
    ActionCommand,
    ActuatorType,
    ConditionOperator,
    ControlEventSource,
    RuleType,
    ScheduleType,
)
from app.common.exceptions import NotFoundError, ValidationError, WriteConflictError
from app.domain.models.actuator import (
    GARDEN_TARGET_NAMES,
    Actuator,
    ControlEvent,
    ControlRule,
    ControlSchedule,
    EmergencyStop,
    HysteresisConfig,
    ManualOverride,
    PhaseControlProfile,
    RuleAction,
    RuleCondition,
    ScheduleEntry,
)
from app.domain.models.site import Location, Site
from app.domain.models.task import Task
from app.domain.services.actuator_service import ActuatorService
from app.domain.services.phase_target_service import PhaseTargetService
from app.domain.services.task_service import TaskService
from tests.support.ha_entity_grants import EverythingGrantedTo
from tests.support.phase_target_fakes import (
    FakeGardenPhaseTargetRepository,
    FakePhaseCatalogue,
    FakeSpeciesOwners,
)


class FakeActuatorRepo:
    def __init__(self):
        #: Numbers of the writes that conflict, counted from 0 over every document of the control loop (#3471).
        self.conflicts: set[int] = set()
        self.writes = 0
        self.actuators: dict[str, Actuator] = {}
        self.events: list[ControlEvent] = []
        self.stops: dict[str, EmergencyStop] = {}
        self.overrides: dict[str, ManualOverride] = {}
        self.schedules: dict[str, ControlSchedule] = {}
        self.rules: dict[str, ControlRule] = {}
        self.profiles: dict[str, PhaseControlProfile] = {}
        self.applied_profiles: list[tuple[str, str]] = []
        self.active_rules: list[ControlRule] = []
        self.active_schedules: list[ControlSchedule] = []
        self.active_override: ManualOverride | None = None
        # No ``tenant_key``: that is what the write path stores (#1397). The
        # tenant lives on the parent site, served by ``FakeSiteRepo`` below.
        self.location = Location(_key="loc1", name="Zelt 1", area_m2=2.0, site_key="site1")
        self._seq = 0

    def _write(self):
        number, self.writes = self.writes, self.writes + 1
        if number in self.conflicts:
            raise WriteConflictError("actuators")

    def _next(self, prefix):
        self._seq += 1
        return f"{prefix}{self._seq}"

    # location
    def get_location(self, key):
        return self.location if key == "loc1" else None

    # whose a child of the actuator is, as stored
    def stored_emergency_stop_owner(self, key):
        return self.stops[key].tenant_key if key in self.stops else None

    def stored_schedule_owner(self, key):
        return self.schedules[key].tenant_key if key in self.schedules else None

    def stored_rule_owner(self, key):
        return self.rules[key].tenant_key if key in self.rules else None

    def stored_profile_owner(self, key):
        return self.profiles[key].tenant_key if key in self.profiles else None

    # actuator
    def get_or_raise(self, key):
        act = self.actuators.get(key)
        if act is None:
            raise NotFoundError("Actuator", key)
        return act

    def update_actuator(self, key, actuator):
        self._write()
        self.actuators[key] = actuator
        return actuator

    def list_for_tenant(self, tenant_key, *a, **k):
        return [a for a in self.actuators.values() if a.tenant_key == tenant_key]

    def list_for_location(self, location_key, tenant_key):
        return [a for a in self.actuators.values() if a.location_key == location_key]

    def update_fields(self, key, fields):
        self._write()
        self.actuators[key] = self.get_or_raise(key).model_copy(update=fields)
        return self.actuators[key]

    # emergency stops (#3471)
    def create_emergency_stop(self, stop):
        self._write()
        stored = stop.model_copy(update={"key": self._next("stop")})
        self.stops[stored.key] = stored
        return stored

    def complete_emergency_stop(self, key, fields):
        self._write()
        self.stops[key] = EmergencyStop.model_validate({**self.stops[key].model_dump(), **fields})
        return self.stops[key]

    def get_emergency_stop_or_raise(self, key):
        if key not in self.stops:
            raise NotFoundError("EmergencyStop", key)
        return self.stops[key]

    def list_active_emergency_stops(self, *, tenant_key):
        return [s for s in self.stops.values() if s.tenant_key == tenant_key and s.lifted_at is None]

    def lift_emergency_stops(self, keys, *, tenant_key, user_key, now_iso):
        open_stops = [s for s in self.list_active_emergency_stops(tenant_key=tenant_key) if s.key in keys]
        for stop in open_stops:
            self.complete_emergency_stop(stop.key, {"lifted_by": user_key, "lifted_at": now_iso})
        return len(open_stops)

    # events / overrides
    def create_event(self, event):
        self._write()
        event.key = f"ev{len(self.events)}"
        self.events.append(event)
        return event

    def list_events(self, actuator_key, tenant_key, offset=0, limit=50):
        # Newest first, like the repository (#3463: the double answered oldest first).
        matches = [e for e in reversed(self.events) if e.actuator_key == actuator_key]
        return matches[offset : offset + limit]

    def count_events(self, actuator_key, *, tenant_key):
        matches = [e for e in self.events if e.actuator_key == actuator_key and e.tenant_key == tenant_key]
        return {
            "total": len(matches),
            "switch_cycles": sum(1 for e in matches if e.previous_state != e.new_state),
            "failures": sum(1 for e in matches if not e.success),
        }

    def list_events_for_location(self, location_key, tenant_key, offset=0, limit=50):
        matches = [e for e in self.events if e.location_key == location_key]
        return matches[offset : offset + limit]

    def deactivate_overrides_for_actuator(self, key):
        self.active_override = None
        return 0

    def create_override(self, override):
        override.key = "ov1"
        self.overrides[override.key] = override
        return override

    def get_active_override(self, key):
        return self.active_override

    # control-loop helpers
    def list_active_rules(self, key):
        return self.active_rules

    def list_active_schedules(self, key):
        return self.active_schedules

    # schedules
    def create_schedule(self, schedule):
        schedule.key = self._next("sch")
        self.schedules[schedule.key] = schedule
        return schedule

    def list_schedules(self, actuator_key, tenant_key):
        return [s for s in self.schedules.values() if s.actuator_key == actuator_key]

    def get_schedule_or_raise(self, key):
        sch = self.schedules.get(key)
        if sch is None:
            raise NotFoundError("ControlSchedule", key)
        return sch

    def update_schedule(self, key, schedule):
        self.schedules[key] = schedule
        return schedule

    def delete_schedule(self, key):
        self.schedules.pop(key, None)

    # rules
    def create_rule(self, rule):
        rule.key = self._next("rl")
        self.rules[rule.key] = rule
        return rule

    def list_rules(self, actuator_key, tenant_key):
        return [r for r in self.rules.values() if r.actuator_key == actuator_key]

    def list_rules_for_tenant(self, tenant_key, *a, **k):
        return [r for r in self.rules.values() if r.tenant_key == tenant_key]

    def get_rule_or_raise(self, key):
        rule = self.rules.get(key)
        if rule is None:
            raise NotFoundError("ControlRule", key)
        return rule

    def update_rule(self, key, rule):
        self.rules[key] = rule
        return rule

    def delete_rule(self, key):
        self.rules.pop(key, None)

    # profiles
    def create_profile(self, profile):
        profile.key = self._next("pr")
        self.profiles[profile.key] = profile
        return profile

    def list_profiles(self, tenant_key, is_template=None):
        return [p for p in self.profiles.values() if p.tenant_key == tenant_key]

    def get_profile_or_raise(self, key):
        profile = self.profiles.get(key)
        if profile is None:
            raise NotFoundError("PhaseControlProfile", key)
        return profile

    def get_profile_with_revision(self, key):
        return self.get_profile_or_raise(key), "1"

    def replace_profile(self, key, profile, *, expected_revision):
        self.profiles[key] = profile
        return profile

    def delete_profile(self, key):
        self.profiles.pop(key, None)

    def apply_profile_to_location(self, key, location_key):
        self.applied_profiles.append((key, location_key))


class FakeHaClient:
    def __init__(self, fail=False):
        self.fail = fail
        #: A failing call is a timeout: Home Assistant carried it out, only the answer is missing (#3471).
        self.executes_anyway = False
        #: What the entities really do, whatever the caller was told.
        self.physical: dict[str, str] = {}
        self.calls: list[tuple] = []

    async def call_service(self, domain, service, data):
        if not self.fail or self.executes_anyway:
            self.physical[data["entity_id"]] = "off" if service == "turn_off" else "on"
        if self.fail:
            raise ConnectionError("HA not reachable")
        self.calls.append((domain, service, data))
        return {"ok": True}

    def list_sensor_entities(self):
        if self.fail:
            raise ConnectionError("HA not reachable")
        return [{"entity_id": "sensor.vpd", "state": "1.2"}]

    def get_state(self, entity_id):
        return {"value": 1.0} if not self.fail else None


class FakeTaskRepo:
    def __init__(self):
        self.tasks: list[Task] = []

    def create_task(self, task):
        task.key = f"task{len(self.tasks) + 1}"
        self.tasks.append(task)
        return task

    def get_task_or_raise(self, key):
        return next(task for task in self.tasks if task.key == key)

    def update_task(self, key, task):
        self.tasks = [task if stored.key == key else stored for stored in self.tasks]
        return task

    def get_tasks_for_entity(self, entity_type, entity_key, tenant_key, status=None, *, category=None):
        return [
            t
            for t in self.tasks
            if (t.entity_type, t.entity_key, t.tenant_key) == (entity_type, entity_key, tenant_key)
            and status in (None, t.status)
            and category in (None, t.category)
        ]


def _ha_actuator(key="act1", state="off"):
    return Actuator(
        _key=key,
        tenant_key="t1",
        location_key="loc1",
        name="Light",
        actuator_type=ActuatorType.LIGHT,
        protocol="home_assistant",
        ha_entity_id="light.zelt",
        current_state=state,
    )


@pytest.fixture
def repo():
    return FakeActuatorRepo()


class FakeSiteRepo:
    """Sites for the ownership anchor (#1397).

    ``site1`` belongs to ``t1``; every other key belongs to someone else. A
    single site that answered for any key would let a guard pass on a foreign
    location, which is the case ``test_create_on_foreign_location_rejected``
    exists to catch.
    """

    def __init__(self, actuators: FakeActuatorRepo | None = None) -> None:
        #: whose ``location`` is the one that exists; its own ``loc1`` without it
        self._actuators = actuators or FakeActuatorRepo()

    def get_site_by_key(self, key):
        tenant = "t1" if key == "site1" else "other-tenant"
        return Site(_key=key, tenant_key=tenant, name=key, type="indoor")

    def get_location_by_key(self, key):
        return self._actuators.get_location(key)

    def get_slot_by_key(self, key):  # pragma: no cover - unused by this service
        return None


def _service(repo, ha=None, task_repo=None, phase_targets=None):
    return ActuatorService(
        repo,
        phase_targets=phase_targets,
        ha_client_factory=(lambda: ha) if ha is not None else None,
        task_repo=task_repo,
        site_repo=FakeSiteRepo(repo),
        # The real service, so that closing a task takes the path a user's skip takes.
        task_service=(lambda: TaskService(task_repo, MagicMock(), MagicMock())) if task_repo is not None else None,
        # MT-015 (#2112): every actuator under test is t1's and its entity granted
        # to t1; the allowlist has its own tests.
        ha_entity_grants=EverythingGrantedTo("t1"),
    )


class TestDispatchHomeAssistant:
    def test_ha_success_updates_state_and_logs_event(self, repo):
        repo.actuators["act1"] = _ha_actuator()
        ha = FakeHaClient(fail=False)
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        event = service.send_command("act1", "turn_on", None, tenant_key="t1", user="u1")
        assert event.success is True
        assert event.event_source == ControlEventSource.MANUAL
        assert repo.actuators["act1"].current_state == "on"
        assert repo.actuators["act1"].is_online is True
        assert ha.calls  # HA service actually called

    def test_ha_failure_creates_fallback_task_and_marks_offline(self, repo):
        repo.actuators["act1"] = _ha_actuator()
        ha = FakeHaClient(fail=True)
        task_repo = FakeTaskRepo()
        service = _service(repo, ha=ha, task_repo=task_repo)
        event = service.send_command("act1", "turn_on", None, tenant_key="t1", user="u1")
        assert event.success is False
        assert event.event_source == ControlEventSource.FALLBACK_TASK
        assert event.error_message is not None
        assert repo.actuators["act1"].is_online is False
        assert len(task_repo.tasks) == 1
        assert task_repo.tasks[0].priority.value == "high"

    def test_manual_actuator_only_creates_task(self, repo):
        manual = Actuator(
            _key="act2",
            tenant_key="t1",
            location_key="loc1",
            name="Manual fan",
            actuator_type=ActuatorType.CIRCULATION_FAN,
            protocol="manual",
        )
        repo.actuators["act2"] = manual
        task_repo = FakeTaskRepo()
        service = _service(repo, ha=FakeHaClient(), task_repo=task_repo)
        event = service.send_command("act2", "turn_on", None, tenant_key="t1")
        assert event.event_source == ControlEventSource.FALLBACK_TASK
        assert len(task_repo.tasks) == 1


class TestTenantIsolation:
    def test_cross_tenant_access_returns_not_found(self, repo):
        repo.actuators["act1"] = _ha_actuator()
        service = _service(repo, ha=FakeHaClient())
        with pytest.raises(NotFoundError):
            service.get_actuator("act1", tenant_key="other-tenant")

    def test_create_on_foreign_location_rejected(self, repo):
        repo.location = Location(_key="loc1", name="x", area_m2=1.0, site_key="site_foreign")
        service = _service(repo, ha=FakeHaClient())
        actuator = _ha_actuator()
        with pytest.raises(NotFoundError):
            service.create_actuator("loc1", actuator, tenant_key="t1")


class TestOverride:
    def test_set_override_dispatches_immediately(self, repo):
        # A numeric override needs a validated envelope (SEC-001); give the light one.
        repo.actuators["act1"] = _ha_actuator(state="off").model_copy(update={"min_value": 0.0, "max_value": 100.0})
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        override = ManualOverride(
            tenant_key="t1",
            actuator_key="act1",
            started_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            override_value=100,
            created_by="u1",
        )
        created = service.set_override("act1", override, "u1", tenant_key="t1")
        assert created.key == "ov1"
        assert ha.calls  # immediate dispatch happened

    def test_expired_override_is_rejected(self, repo):
        # SEC (REQ-018): an override whose window lies entirely in the past must
        # not be applied — the model only enforces expires_at > started_at.
        repo.actuators["act1"] = _ha_actuator(state="off")
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        now = datetime.now(UTC)
        override = ManualOverride(
            tenant_key="t1",
            actuator_key="act1",
            started_at=now - timedelta(hours=2),
            expires_at=now - timedelta(hours=1),
            override_value=100,
            created_by="u1",
        )
        with pytest.raises(ValidationError):
            service.set_override("act1", override, "u1", tenant_key="t1")
        assert not ha.calls  # nothing dispatched for an expired override

    def test_override_value_is_clamped_to_max(self, repo):
        # SEC (REQ-018): an override value beyond the actuator's envelope is clamped.
        actuator = _ha_actuator(state="off")
        actuator = actuator.model_copy(update={"min_value": 0.0, "max_value": 100.0})
        repo.actuators["act1"] = actuator
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        now = datetime.now(UTC)
        override = ManualOverride(
            tenant_key="t1",
            actuator_key="act1",
            started_at=now,
            expires_at=now + timedelta(hours=1),
            override_value=5000,
            created_by="u1",
        )
        service.set_override("act1", override, "u1", tenant_key="t1")
        assert repo.actuators["act1"].current_value == 100.0
        assert repo.events[-1].value == 100.0


class TestValueClamping:
    """SEC (REQ-018): every dispatched command is clamped to [min_value, max_value]."""

    def _bounded_actuator(self):
        return _ha_actuator(state="off").model_copy(update={"min_value": 0.0, "max_value": 100.0})

    def test_command_above_max_is_clamped(self, repo):
        repo.actuators["act1"] = self._bounded_actuator()
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        event = service.send_command("act1", "set_value", 5000.0, tenant_key="t1", user="u1")
        assert event.value == 100.0
        assert repo.actuators["act1"].current_value == 100.0
        # The HA service call also received the clamped value, not 5000.
        assert ha.calls[-1][2].get("brightness_pct") == 100.0

    def test_command_below_min_is_clamped(self, repo):
        actuator = self._bounded_actuator().model_copy(update={"min_value": 20.0})
        repo.actuators["act1"] = actuator
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        event = service.send_command("act1", "set_value", -10.0, tenant_key="t1", user="u1")
        assert event.value == 20.0

    def test_command_inside_bounds_passes_through(self, repo):
        repo.actuators["act1"] = self._bounded_actuator()
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        event = service.send_command("act1", "set_value", 60.0, tenant_key="t1", user="u1")
        assert event.value == 60.0

    def test_unbounded_actuator_numeric_value_is_refused(self, repo):
        # SEC-001: a numeric value for an actuator with NO configured envelope is
        # refused (fail-closed) on the command path — it must NOT reach hardware.
        repo.actuators["act1"] = _ha_actuator(state="off")  # no min/max configured
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        with pytest.raises(ValidationError):
            service.send_command("act1", "set_value", 250.0, tenant_key="t1", user="u1")
        assert not ha.calls  # nothing forwarded to Home Assistant
        assert repo.events == []  # no event logged for a refused command

    def test_on_off_command_on_unbounded_actuator_still_allowed(self, repo):
        # A pure on/off command carries no numeric value and stays allowed even
        # without an envelope (only numeric values require [min, max]).
        repo.actuators["act1"] = _ha_actuator(state="off")
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        event = service.send_command("act1", "turn_on", None, tenant_key="t1", user="u1")
        assert event.success is True
        assert event.value is None
        assert ha.calls


def _heater(key="act1", state="off", min_value=None, max_value=None):
    return Actuator(
        _key=key,
        tenant_key="t1",
        location_key="loc1",
        name="Heater",
        actuator_type=ActuatorType.HEATER,
        protocol="home_assistant",
        ha_entity_id="climate.zelt",
        current_state=state,
        min_value=min_value,
        max_value=max_value,
    )


class TestNumericEnvelopeInvariant:
    """SEC-001: a numeric value can never reach hardware without a validated envelope."""

    def test_heater_without_bounds_does_not_forward_999(self, repo):
        # A non-dimmable typed actuator (heater) created with default ON_OFF caps has
        # no [min, max]; set_value=999 must be refused, not forwarded to HA.
        repo.actuators["act1"] = _heater()  # no bounds
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        with pytest.raises(ValidationError):
            service.send_command("act1", "set_value", 999.0, tenant_key="t1", user="u1")
        assert not ha.calls  # 999 never reached climate.set_temperature
        assert repo.events == []

    def test_bounded_heater_clamps_999_to_max(self, repo):
        repo.actuators["act1"] = _heater(min_value=15.0, max_value=30.0)
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        event = service.send_command("act1", "set_value", 999.0, tenant_key="t1", user="u1")
        assert event.value == 30.0
        assert repo.actuators["act1"].current_value == 30.0
        # HA received the clamped temperature, never 999.
        assert ha.calls[-1][2].get("temperature") == 30.0

    def test_loop_skips_unbounded_numeric_instead_of_forwarding(self, repo):
        # Control-loop path: a schedule wanting a numeric level on an unbounded
        # actuator is skipped + logged (never raises, never forwards the number).
        repo.actuators["act1"] = _heater(state="off")  # no bounds
        repo.active_schedules = [
            ControlSchedule(
                tenant_key="t1",
                actuator_key="act1",
                name="warm window",
                schedule_type=ScheduleType.DAILY,
                entries=[ScheduleEntry(time_on="00:00", time_off="23:59", value=999)],
            )
        ]
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        result = service.evaluate_actuator(repo.actuators["act1"], {})
        assert result is None  # skipped
        assert not ha.calls  # nothing numeric forwarded


class TestNonFiniteRejection:
    """SEC-002: NaN / Infinity can never get through."""

    def test_command_schema_rejects_nan(self):
        from app.api.v1.actuators.schemas import CommandRequest, OverrideCreate

        with pytest.raises(PydanticValidationError):
            CommandRequest(command="set_value", value=float("nan"))
        with pytest.raises(PydanticValidationError):
            CommandRequest(command="set_value", value=float("inf"))
        with pytest.raises(PydanticValidationError):
            OverrideCreate(expires_at=datetime.now(UTC) + timedelta(hours=1), override_value=float("nan"))

    def test_dispatch_guard_refuses_nan_even_if_it_bypasses_schema(self, repo):
        # Defence in depth: even a bounded actuator must never receive NaN, which
        # would defeat the comparison-based clamp.
        repo.actuators["act1"] = _heater(min_value=15.0, max_value=30.0)
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        with pytest.raises(ValidationError):
            service.send_command("act1", "set_value", float("nan"), tenant_key="t1", user="u1")
        assert not ha.calls

    def test_clamp_never_passes_nan(self):
        import math

        from app.domain.engines.actuator_control_engine import clamp_to_bounds

        # Bounded: NaN coerced to a bound, never passed through.
        assert clamp_to_bounds(float("nan"), 15.0, 30.0) == 15.0
        # Unbounded: NaN dropped to None (nothing numeric survives).
        assert clamp_to_bounds(float("nan"), None, None) is None
        assert not math.isnan(clamp_to_bounds(float("inf"), 15.0, 30.0))


class TestOverrideZeroTurnsOff:
    """SEC-003: override_value == 0 turns the device OFF, consistent with state."""

    def test_override_value_zero_turns_off(self, repo):
        repo.actuators["act1"] = _ha_actuator(state="on")
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        now = datetime.now(UTC)
        override = ManualOverride(
            tenant_key="t1",
            actuator_key="act1",
            started_at=now,
            expires_at=now + timedelta(hours=1),
            override_value=0,
            created_by="u1",
        )
        service.set_override("act1", override, "u1", tenant_key="t1")
        # HA got a turn_off (not turn_on), and the recorded state agrees.
        assert ha.calls[-1][1] == "turn_off"
        assert repo.actuators["act1"].current_state == "off"
        assert repo.events[-1].command == "turn_off"
        assert repo.events[-1].new_state == "off"

    def test_immediate_and_loop_paths_agree_on_zero(self, repo):
        # Both the immediate-apply and the control-loop derive the same command.
        from app.domain.engines.actuator_control_engine import derive_actuator_command

        assert derive_actuator_command(0, None) == ("turn_off", None, "off")
        assert derive_actuator_command(0.0, "on") == ("turn_off", None, "off")


class TestEmergencyStop:
    def test_water_leak_stops_pumps(self, repo):
        repo.actuators["p1"] = Actuator(
            _key="p1",
            tenant_key="t1",
            location_key="loc1",
            name="Pump",
            actuator_type=ActuatorType.PUMP,
            protocol="home_assistant",
            ha_entity_id="switch.pump",
            current_state="on",
        )
        repo.actuators["l1"] = _ha_actuator(key="l1", state="on")
        service = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo())
        result = service.emergency_stop("water_leak", "u1", tenant_key="t1")
        assert "p1" in result["stopped"]
        assert "l1" not in result["stopped"]  # a light is not affected by water leak

    def test_unknown_scenario_raises(self, repo):
        service = _service(repo, ha=FakeHaClient())
        with pytest.raises(ValidationError):
            service.emergency_stop("nonsense", "u1", tenant_key="t1")

    def test_one_failing_actuator_does_not_abort_the_rest(self, repo):
        # Per-actuator isolation: a repository failure while stopping one pump must
        # not prevent the other safety-relevant devices from being stopped. The pump
        # itself was switched by Home Assistant before the write failed, and the
        # result says what the device did (#3463).
        repo.actuators["p1"] = Actuator(
            _key="p1",
            tenant_key="t1",
            location_key="loc1",
            name="Pump 1",
            actuator_type=ActuatorType.PUMP,
            protocol="home_assistant",
            ha_entity_id="switch.pump1",
            current_state="on",
        )
        repo.actuators["p2"] = Actuator(
            _key="p2",
            tenant_key="t1",
            location_key="loc1",
            name="Pump 2",
            actuator_type=ActuatorType.PUMP,
            protocol="home_assistant",
            ha_entity_id="switch.pump2",
            current_state="on",
        )
        service = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo())

        # Make dispatching the FIRST pump blow up inside update_actuator.
        original_update = repo.update_actuator

        def flaky_update(key, actuator):
            if key == "p1":
                raise RuntimeError("arango down for p1")
            return original_update(key, actuator)

        repo.update_actuator = flaky_update  # type: ignore[method-assign]
        result = service.emergency_stop("water_leak", "u1", tenant_key="t1")
        assert result["stopped"] == ["p1", "p2"]  # the second pump was still stopped
        assert result["failed"] == []
        assert [event.actuator_key for event in repo.events] == ["p1", "p2"]

    def test_forced_on_without_bounds_uses_turn_on(self, repo):
        # SEC-001 under emergency: an exhaust fan with no envelope must still be
        # forced ON, but as a plain turn_on (no unbounded numeric payload).
        repo.actuators["f1"] = Actuator(
            _key="f1",
            tenant_key="t1",
            location_key="loc1",
            name="Exhaust",
            actuator_type=ActuatorType.EXHAUST_FAN,
            protocol="home_assistant",
            ha_entity_id="fan.abluft",
            current_state="off",
        )
        repo.actuators["c1"] = Actuator(
            _key="c1",
            tenant_key="t1",
            location_key="loc1",
            name="CO2",
            actuator_type=ActuatorType.CO2_DOSER,
            protocol="home_assistant",
            ha_entity_id="switch.co2",
            current_state="on",
        )
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        result = service.emergency_stop("co2_leak", "u1", tenant_key="t1")
        assert "f1" in result["forced_on"]
        assert "c1" in result["stopped"]
        assert repo.actuators["f1"].current_state == "on"
        # The fan was forced on via turn_on — no numeric payload was forwarded.
        fan_calls = [c for c in ha.calls if c[2].get("entity_id") == "fan.abluft"]
        assert fan_calls and fan_calls[-1][1] == "turn_on"
        assert "percentage" not in fan_calls[-1][2]


class TestControlLoopEvaluation:
    def test_ha_status_degrades_gracefully(self, repo):
        service = _service(repo, ha=FakeHaClient(fail=True))
        status = service.ha_status()
        assert status["configured"] is True
        assert status["reachable"] is False

    def test_ha_status_not_configured(self, repo):
        service = _service(repo, ha=None)
        status = service.ha_status()
        assert status["configured"] is False


def _humidifier(state="off"):
    return Actuator(
        _key="act1",
        tenant_key="t1",
        location_key="loc1",
        name="Humidifier",
        actuator_type=ActuatorType.HUMIDIFIER,
        protocol="home_assistant",
        ha_entity_id="humidifier.zelt",
        current_state=state,
    )


def _vpd_rule():
    return ControlRule(
        tenant_key="t1",
        actuator_key="act1",
        name="VPD rule",
        rule_type=RuleType.THRESHOLD,
        sensor_parameter="vpd",
        condition=RuleCondition(operator=ConditionOperator.GT, threshold=1.5),
        action=RuleAction(command=ActionCommand.TURN_ON),
        hysteresis=HysteresisConfig(
            on_threshold=1.5, off_threshold=1.2, min_on_duration_seconds=0, min_off_duration_seconds=0
        ),
    )


def _schedule():
    return ControlSchedule(
        tenant_key="t1",
        actuator_key="act1",
        name="Lights",
        schedule_type=ScheduleType.DAILY,
        entries=[ScheduleEntry(time_on="06:00", time_off="00:00")],
    )


def _profile():
    return PhaseControlProfile(
        tenant_key="t1",
        name="Veg",
        target_photoperiod_hours=18.0,
        target_light_ppfd=600,
        target_temperature_day_c=24.0,
        target_temperature_night_c=20.0,
        target_humidity_day_percent=65,
        target_humidity_night_percent=60,
    )


class TestControlLoop:
    """REQ-018 sensor -> actuator loop: a firing sensor rule dispatches a command."""

    def test_evaluate_dispatches_when_rule_fires(self, repo):
        repo.actuators["act1"] = _humidifier(state="off")
        repo.active_rules = [_vpd_rule()]
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        event = service.evaluate_actuator(repo.actuators["act1"], {"vpd": 1.7})
        assert event is not None
        assert event.event_source == ControlEventSource.RULE
        assert repo.actuators["act1"].current_state == "on"

    def test_evaluate_no_change_returns_none(self, repo):
        repo.actuators["act1"] = _humidifier(state="off")
        repo.active_rules = [_vpd_rule()]
        service = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo())
        # VPD below the on-threshold and already off -> no state change.
        assert service.evaluate_actuator(repo.actuators["act1"], {"vpd": 1.0}) is None


class TestScheduleCrud:
    def test_create_list_update_toggle_delete(self, repo):
        repo.actuators["act1"] = _humidifier()
        service = _service(repo, ha=FakeHaClient())
        created = service.create_schedule("act1", _schedule(), tenant_key="t1")
        assert created.actuator_key == "act1"
        assert len(service.list_schedules("act1", tenant_key="t1")) == 1
        updated = service.update_schedule("act1", created.key, {"name": "Renamed"}, tenant_key="t1")
        assert updated.name == "Renamed"
        toggled = service.toggle_schedule("act1", created.key, tenant_key="t1")
        assert toggled.is_active is False
        service.delete_schedule("act1", created.key, tenant_key="t1")
        assert service.list_schedules("act1", tenant_key="t1") == []

    def test_schedule_of_other_actuator_rejected(self, repo):
        repo.actuators["act1"] = _humidifier()
        repo.actuators["act2"] = _humidifier(state="on").model_copy(update={"key": "act2"})
        service = _service(repo, ha=FakeHaClient())
        created = service.create_schedule("act1", _schedule(), tenant_key="t1")
        with pytest.raises(ValidationError):
            service.update_schedule("act2", created.key, {"name": "x"}, tenant_key="t1")


class TestRuleCrud:
    def test_create_list_toggle_delete_and_test_rule(self, repo):
        repo.actuators["act1"] = _humidifier(state="off")
        service = _service(repo, ha=FakeHaClient())
        created = service.create_rule("act1", _vpd_rule(), tenant_key="t1")
        assert len(service.list_rules("act1", tenant_key="t1")) == 1
        assert len(service.list_rules_for_tenant(tenant_key="t1")) == 1
        toggled = service.toggle_rule("act1", created.key, tenant_key="t1")
        assert toggled.is_active is False
        dry = service.test_rule(created.key, {"vpd": 1.7}, tenant_key="t1")
        assert dry["would_trigger"] is True
        service.delete_rule("act1", created.key, tenant_key="t1")
        assert service.list_rules("act1", tenant_key="t1") == []


class CountingPhaseTargets(PhaseTargetService):
    """The real service over in-memory doubles; notes which phases were read."""

    def __init__(self):
        self.catalogue = FakePhaseCatalogue()
        self.own = FakeGardenPhaseTargetRepository()
        self.owners = FakeSpeciesOwners(tomato="", secret="t2")
        self.catalogue.add("tomato", "vegetative", vpd_target_kpa=1.1)
        self.catalogue.add("tomato", "flowering", photoperiod_hours=12.0)
        self.catalogue.add("secret", "vegetative")
        self.read = []
        super().__init__(self.catalogue, self.own, self.owners)

    def find_targets(self, phases, *, tenant_key):
        phases = list(phases)
        self.read += phases
        return super().find_targets(phases, tenant_key=tenant_key)


_LINK = {"species_key": "tomato", "phase_name": "vegetative"}
_TARGET_VALUES = {
    "target_photoperiod_hours": 18.0,
    "target_light_ppfd": 600,
    "target_temperature_day_c": 24.0,
    "target_temperature_night_c": 20.0,
    "target_humidity_day_percent": 65,
    "target_humidity_night_percent": 60,
    "target_vpd_kpa": 1.0,
    "co2_enrichment_ppm": 900,
}


class TestProfileCrud:
    def test_an_unlinked_profile_keeps_its_life_cycle(self, repo):
        repo.actuators["act1"] = _humidifier()
        service = _service(repo, ha=FakeHaClient())
        stored = repo.create_profile(_profile())
        found = service.get_profile(stored.key, tenant_key="t1")
        assert (found.profile.name, found.is_linked, found.problems) == ("Veg", False, ())
        assert found.targets["target_light_ppfd"] == 600
        assert len(service.list_profiles(tenant_key="t1")) == 1
        updated = service.update_profile(stored.key, {"name": "Flower", "target_light_ppfd": 700}, tenant_key="t1")
        assert (updated.profile.name, updated.targets["target_light_ppfd"]) == ("Flower", 700)
        # As before: null in an update of such a profile says nothing.
        same = service.update_profile(
            stored.key, {"co2_enrichment_ppm": None, "species_key": None, "phase_name": None}, tenant_key="t1"
        )
        assert same.targets == updated.targets
        result = service.apply_profile(stored.key, "loc1", tenant_key="t1")
        assert result["applied"] is True
        assert repo.applied_profiles == [(stored.key, "loc1")]
        service.delete_profile(stored.key, tenant_key="t1")
        assert service.list_profiles(tenant_key="t1") == []

    def test_a_linked_profile_follows_the_garden(self, repo):
        targets = CountingPhaseTargets()
        service = _service(repo, phase_targets=targets)
        created = service.create_profile({"name": "Veg", **_LINK}, tenant_key="t1")
        assert created.targets["target_photoperiod_hours"] == 18.0
        targets.change_targets("tomato", "vegetative", {"photoperiod_hours": 16.0}, tenant_key="t1")
        found = service.get_profile(created.profile.key, tenant_key="t1")
        assert found.targets["target_photoperiod_hours"] == 16.0
        assert repo.profiles[created.profile.key].target_photoperiod_hours is None

    def test_a_list_reads_each_phase_once(self, repo):
        targets = CountingPhaseTargets()
        service = _service(repo, phase_targets=targets)
        for number in range(4):
            service.create_profile({"name": f"Veg {number}", **_LINK}, tenant_key="t1")
        service.create_profile({"name": "Bloom", **_LINK, "phase_name": "flowering"}, tenant_key="t1")
        targets.read.clear()
        targets.owners.read.clear()
        hours = [p.targets["target_photoperiod_hours"] for p in service.list_profiles(tenant_key="t1")]
        assert hours == [18.0] * 4 + [12.0]
        assert sorted(targets.read) == [("tomato", "flowering"), ("tomato", "vegetative")]
        assert targets.owners.read == ["tomato"]

    def test_a_doubled_phase_is_named_as_the_reason(self, repo):
        targets = CountingPhaseTargets()
        service = _service(repo, phase_targets=targets)
        key = service.create_profile({"name": "Veg", **_LINK}, tenant_key="t1").profile.key
        targets.catalogue.doubled.add(("tomato", "vegetative"))
        targets.change_targets("tomato", "vegetative", {"photoperiod_hours": 16.0}, tenant_key="t1")

        found = service.get_profile(key, tenant_key="t1")

        assert found.targets["target_photoperiod_hours"] == 16.0
        required = set(_TARGET_VALUES) - {"target_photoperiod_hours", "target_vpd_kpa", "co2_enrichment_ppm"}
        assert {p.field for p in found.problems} == required
        assert {p.code.value for p in found.problems} == {"phase_doubled"}
        assert all("more than one phase of this name" in p.reason for p in found.problems)

    @pytest.mark.parametrize("name", [*GARDEN_TARGET_NAMES])
    @pytest.mark.parametrize("value", [None, 1])
    def test_the_gardens_names_of_the_targets_are_refused(self, repo, name, value):
        service = _service(repo, phase_targets=CountingPhaseTargets())
        linked = service.create_profile({"name": "Veg", **_LINK}, tenant_key="t1").profile.key
        unlinked = repo.create_profile(_profile()).key
        for call in (
            lambda: service.create_profile({"name": "New", **_LINK, name: value}, tenant_key="t1"),
            lambda: service.update_profile(linked, {"name": "New", name: value}, tenant_key="t1"),
            lambda: service.update_profile(unlinked, {"name": "New", name: value}, tenant_key="t1"),
        ):
            with pytest.raises(ValidationError) as refused:
                call()
            assert [(d["field"], d["code"]) for d in refused.value.details] == [(name, "target_not_accepted")]
            assert "phase-targets" in refused.value.message
        assert {profile.name for profile in repo.profiles.values()} == {"Veg"}

    @pytest.mark.parametrize(
        ("data", "fields"),
        [
            ({}, ["species_key", "phase_name"]),
            ({"species_key": "tomato"}, ["phase_name"]),
            ({"phase_name": "vegetative"}, ["species_key"]),
            # The payload of a script from before the rule.
            (_TARGET_VALUES, ["species_key", "phase_name", *_TARGET_VALUES]),
            *(({**_LINK, name: value}, [name]) for name, value in _TARGET_VALUES.items()),
            *(({**_LINK, name: None}, [name]) for name in _TARGET_VALUES),
        ],
    )
    def test_creating_without_the_link_or_with_targets_is_refused(self, repo, data, fields):
        service = _service(repo, phase_targets=CountingPhaseTargets())
        with pytest.raises(ValidationError) as refused:
            service.create_profile({"name": "Veg", **data}, tenant_key="t1")
        assert sorted(d["field"] for d in refused.value.details) == sorted(fields)
        assert "phase-targets" in refused.value.message
        assert repo.profiles == {}

    @pytest.mark.parametrize("value", [None, "given"])
    @pytest.mark.parametrize("name", list(_TARGET_VALUES))
    @pytest.mark.parametrize("linked", [True, False], ids=["linked before", "linked by this call"])
    def test_targets_are_refused_with_a_link(self, repo, linked, name, value):
        service = _service(repo, phase_targets=CountingPhaseTargets())
        if linked:
            key = service.create_profile({"name": "Veg", **_LINK}, tenant_key="t1").profile.key
        else:
            key = repo.create_profile(_profile()).key
        before = repo.profiles[key]
        sent = {name: _TARGET_VALUES[name] if value else None, **({} if linked else _LINK)}
        with pytest.raises(ValidationError) as refused:
            service.update_profile(key, sent, tenant_key="t1")
        assert [d["field"] for d in refused.value.details] == [name]
        assert repo.profiles[key] is before

    @pytest.mark.parametrize(
        ("data", "field"),
        [
            ({"species_key": "tomato"}, "phase_name"),
            ({"phase_name": "vegetative"}, "species_key"),
            ({"species_key": "tomato", "phase_name": None}, "phase_name"),
        ],
    )
    def test_half_a_link_is_refused(self, repo, data, field):
        service = _service(repo, phase_targets=CountingPhaseTargets())
        key = repo.create_profile(_profile()).key
        with pytest.raises(ValidationError) as refused:
            service.update_profile(key, data, tenant_key="t1")
        assert [d["field"] for d in refused.value.details] == [field]

    @pytest.mark.parametrize("name", ["species_key", "phase_name"])
    def test_a_link_can_be_changed_not_removed(self, repo, name):
        service = _service(repo, phase_targets=CountingPhaseTargets())
        key = service.create_profile({"name": "Veg", **_LINK}, tenant_key="t1").profile.key
        with pytest.raises(ValidationError):
            service.update_profile(key, {name: None}, tenant_key="t1")
        moved = service.update_profile(key, {"phase_name": "flowering", "transition_days": 7}, tenant_key="t1")
        assert (moved.targets["target_photoperiod_hours"], moved.profile.transition_days) == (12.0, 7)

    @pytest.mark.parametrize("link", [{"species_key": "secret"}, {"species_key": "gone"}, {"phase_name": "ripening"}])
    def test_a_species_or_phase_out_of_reach_is_not_found(self, repo, link):
        service = _service(repo, phase_targets=CountingPhaseTargets())
        key = repo.create_profile(_profile()).key
        with pytest.raises(NotFoundError):
            service.create_profile({"name": "Veg", **_LINK, **link}, tenant_key="t1")
        with pytest.raises(NotFoundError):
            service.update_profile(key, {**_LINK, **link}, tenant_key="t1")
        assert list(repo.profiles) == [key]

    def test_a_target_the_profile_does_not_accept_refuses_the_link(self, repo):
        targets = CountingPhaseTargets()
        targets.catalogue.add("tomato", "rest", temperature_day_c=5.0, temperature_night_c=0.0)
        service = _service(repo, phase_targets=targets)
        with pytest.raises(ValidationError) as refused:
            service.create_profile({"name": "Rest", **_LINK, "phase_name": "rest"}, tenant_key="t1")
        assert [(d["field"], d["value"]) for d in refused.value.details] == [("target_temperature_night_c", 0.0)]
        assert repo.profiles == {}

    @pytest.mark.parametrize("cause", ["target", "phase", "species"])
    def test_a_profile_that_broke_later_stays_readable(self, repo, cause):
        targets = CountingPhaseTargets()
        service = _service(repo, phase_targets=targets)
        broken = service.create_profile({"name": "Veg", **_LINK}, tenant_key="t1").profile.key
        unlinked = repo.create_profile(_profile()).key
        targets.change_targets("tomato", "vegetative", {"photoperiod_hours": 16.0}, tenant_key="t1")
        if cause == "target":
            targets.catalogue.add("tomato", "vegetative", temperature_day_c=30.0, temperature_night_c=10.0)
            expected = ("day_too_warm", 16.0)
        elif cause == "phase":
            del targets.catalogue.profiles[("tomato", "vegetative")]
            expected = ("phase_not_found", None)
        else:
            del targets.owners.owners["tomato"]
            expected = ("species_not_available", None)

        listed = {p.profile.key: p for p in service.list_profiles(tenant_key="t1")}
        assert set(listed) == {broken, unlinked}
        (problem,) = listed[broken].problems
        assert (problem.code.value, listed[broken].targets["target_photoperiod_hours"]) == expected
        assert service.get_profile(broken, tenant_key="t1").problems == (problem,)
        with pytest.raises(ValidationError):
            service.apply_profile(broken, "loc1", tenant_key="t1")
        assert repo.applied_profiles == []
        assert service.update_profile(broken, {"name": "Still"}, tenant_key="t1").profile.name == "Still"
        if cause != "species":
            fixed = service.update_profile(broken, {"phase_name": "flowering"}, tenant_key="t1")
            assert fixed.problems == ()
        service.delete_profile(broken, tenant_key="t1")

    def test_the_profile_of_another_garden_is_not_found(self, repo):
        service = _service(repo, phase_targets=CountingPhaseTargets())
        key = service.create_profile({"name": "Veg", **_LINK}, tenant_key="t2").profile.key
        for call in (
            lambda: service.get_profile(key, tenant_key="t1"),
            lambda: service.update_profile(key, {"name": "x"}, tenant_key="t1"),
            lambda: service.delete_profile(key, tenant_key="t1"),
            lambda: service.apply_profile(key, "loc1", tenant_key="t1"),
        ):
            with pytest.raises(NotFoundError):
                call()
        assert repo.profiles[key].name == "Veg"


class TestStatsAndEnergy:
    def test_state_stats_and_energy(self, repo):
        actuator = _humidifier(state="on").model_copy(update={"current_value": 100.0, "power_watts": 50.0})
        repo.actuators["act1"] = actuator
        service = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo())
        service.send_command("act1", "turn_on", None, tenant_key="t1", user="u1")
        state = service.get_state("act1", tenant_key="t1")
        assert state["current_state"] == "on"
        assert state["has_override"] is False
        stats = service.get_event_stats("act1", tenant_key="t1")
        assert stats["total_events"] >= 1
        energy = service.get_location_energy("loc1", tenant_key="t1", hours_per_day=12.0)
        assert energy["total_kwh_per_day"] > 0
        assert energy["actuators"][0]["power_watts"] == 50.0

    def test_event_stats_count_the_whole_history_not_the_newest_500(self, repo):
        """#2025: the stats were computed from one page of 500 events."""
        repo.actuators["act1"] = _humidifier()
        for i in range(600):
            repo.events.append(
                ControlEvent(
                    tenant_key="t1",
                    actuator_key="act1",
                    event_source=ControlEventSource.MANUAL,
                    command="turn_on",
                    previous_state="off" if i % 2 else "on",
                    new_state="on",
                    success=i % 3 != 0,
                )
            )
        service = _service(repo, ha=FakeHaClient())

        stats = service.get_event_stats("act1", tenant_key="t1")

        assert (stats["total_events"], stats["switch_cycles"], stats["failures"]) == (600, 300, 200)

    def test_clear_override_and_list_events(self, repo):
        repo.actuators["act1"] = _humidifier(state="on")
        service = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo())
        service.send_command("act1", "turn_off", None, tenant_key="t1", user="u1")
        service.clear_override("act1", tenant_key="t1")
        assert len(service.list_events("act1", tenant_key="t1")) == 1
        assert service.list_location_events("loc1", tenant_key="t1") == service.list_events("act1", tenant_key="t1")


# ── REQ-056 SEC-003: a closed tenant's hardware is driven to a safe state ────


def _typed(kind: ActuatorType, *, key: str = "act1", state: str = "on", **extra) -> Actuator:
    return Actuator(
        _key=key,
        tenant_key="t1",
        location_key="loc1",
        name=kind.value,
        actuator_type=kind,
        protocol="home_assistant",
        ha_entity_id=f"switch.{key}",
        current_state=state,
        **extra,
    )


def _overheat_cooler_rule() -> ControlRule:
    return ControlRule(
        tenant_key="t1",
        actuator_key="act1",
        name="Overheat",
        rule_type=RuleType.THRESHOLD,
        sensor_parameter="temperature",
        condition=RuleCondition(operator=ConditionOperator.GT, threshold=35.0),
        action=RuleAction(command=ActionCommand.TURN_ON),
        hysteresis=HysteresisConfig(
            on_threshold=35.0, off_threshold=30.0, min_on_duration_seconds=0, min_off_duration_seconds=0
        ),
        is_safety_rule=True,
    )


class TestDriveToSafeState:
    def test_an_open_valve_is_closed_once(self, repo):
        repo.actuators["act1"] = _typed(ActuatorType.IRRIGATION_VALVE)
        ha = FakeHaClient()
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())

        event = service.drive_to_safe_state(repo.actuators["act1"], {})

        assert event is not None and event.command == "turn_off"
        assert event.event_source == ControlEventSource.SAFETY
        assert repo.actuators["act1"].current_state == "off"
        assert service.drive_to_safe_state(repo.actuators["act1"], {}) is None  # already off
        assert len(ha.calls) == 1

    def test_an_unreachable_home_assistant_is_not_asked_every_tick_and_no_task_is_written(self, repo):
        repo.actuators["act1"] = _typed(ActuatorType.HEATER)
        ha = FakeHaClient(fail=True)
        tasks = FakeTaskRepo()
        service = _service(repo, ha=ha, task_repo=tasks)

        first = service.drive_to_safe_state(repo.actuators["act1"], {})
        second = service.drive_to_safe_state(repo.actuators["act1"], {})

        assert first is not None and first.success is False
        assert second is None  # the off was sent (and recorded failed)
        assert len(repo.events) == 1
        assert tasks.tasks == []  # nobody can open a task in a closed tenant

    def test_the_exhaust_fan_keeps_running(self, repo):
        repo.actuators["act1"] = _typed(ActuatorType.EXHAUST_FAN)
        service = _service(repo, ha=FakeHaClient())

        assert service.drive_to_safe_state(repo.actuators["act1"], {}) is None
        assert repo.actuators["act1"].current_state == "on"

    def test_a_firing_safety_rule_wins_over_the_switch_off(self, repo):
        repo.actuators["act1"] = _typed(ActuatorType.COOLER, state="off")
        repo.active_rules = [_overheat_cooler_rule()]
        service = _service(repo, ha=FakeHaClient())

        event = service.drive_to_safe_state(repo.actuators["act1"], {"temperature": 38.0})

        assert event is not None and event.command == "turn_on"
        # Next tick the rule still fires and the cooler is on: neither re-sent nor switched off.
        assert service.drive_to_safe_state(repo.actuators["act1"], {"temperature": 38.0}) is None
        assert repo.actuators["act1"].current_state == "on"

    def test_schedules_overrides_and_sensor_rules_are_not_evaluated(self, repo):
        repo.actuators["act1"] = _typed(ActuatorType.LIGHT, state="off")
        repo.active_rules = [_vpd_rule()]
        repo.active_schedules = [_schedule()]
        service = _service(repo, ha=FakeHaClient())

        assert service.drive_to_safe_state(repo.actuators["act1"], {"vpd": 2.0}) is None
        assert repo.actuators["act1"].current_state == "off"

    def test_fail_safe_state_overrides_the_type(self, repo):
        repo.actuators["act1"] = _typed(ActuatorType.ROOF_VENT, fail_safe_state="off")
        repo.actuators["act2"] = _typed(ActuatorType.HEATER, key="act2", fail_safe_state="on")
        service = _service(repo, ha=FakeHaClient())

        assert service.drive_to_safe_state(repo.actuators["act1"], {}) is not None
        assert service.drive_to_safe_state(repo.actuators["act2"], {}) is None

    def test_a_manual_actuator_is_left_alone(self, repo):
        repo.actuators["act1"] = _typed(ActuatorType.PUMP).model_copy(update={"protocol": "manual"})
        tasks = FakeTaskRepo()
        service = _service(repo, task_repo=tasks)

        assert service.drive_to_safe_state(repo.actuators["act1"], {}) is None
        assert tasks.tasks == [] and repo.events == []


def test_the_safe_off_types_follow_the_emergency_scenarios():
    from app.domain.engines.emergency_stop_engine import StopDemand, types_with
    from app.domain.services.actuator_service import CLOSED_TENANT_OFF_TYPES

    assert "irrigation_valve" in CLOSED_TENANT_OFF_TYPES
    assert "heater" in CLOSED_TENANT_OFF_TYPES
    assert "exhaust_fan" not in CLOSED_TENANT_OFF_TYPES  # co2_leak forces it on
    assert types_with(StopDemand.OFF) - {"exhaust_fan", "generic_switch"} <= CLOSED_TENANT_OFF_TYPES
    # An unknown load may be a fridge: only fail_safe_state="off" switches it off there (#3463).
    assert "generic_switch" not in CLOSED_TENANT_OFF_TYPES
