"""REQ-018 §1 (#3471): an active emergency stop locks its devices for the automation until a person lifts it.

``test_the_loop_over_every_combination`` (``test_actuator_commands_tell_the_truth.py``) covers the lock over time
and protocols. Here: the scenarios, who may still switch, two stops, races and storage failures, the release.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from datetime import UTC, datetime, timedelta

import pytest

from app.common.enums import ActionCommand, ActuatorType, ConditionOperator, EmergencyStopScenario
from app.common.exceptions import ActuatorLockedError, EmergencyStopInProgressError, NotFoundError
from app.domain.engines.emergency_stop_engine import SCENARIOS, StopDemand, demand_on
from app.domain.models.actuator import (
    Actuator,
    ControlRule,
    ControlSchedule,
    HysteresisConfig,
    ManualOverride,
    RuleAction,
    RuleCondition,
    ScheduleEntry,
)
from app.domain.services.actuator_service import ActuatorService
from tests.unit.domain.services.test_actuator_service import FakeActuatorRepo, FakeHaClient, FakeTaskRepo, _service

_HOT = {"temp": 40.0}


def _device(key: str, kind: ActuatorType = ActuatorType.PUMP, state: str = "on", tenant: str = "t1", **extra):
    return Actuator(
        _key=key,
        tenant_key=tenant,
        name=f"Device {key}",
        actuator_type=kind,
        protocol="home_assistant",
        ha_entity_id=f"switch.{key}",
        current_state=state,
        **extra,
    )


def _rule(command: ActionCommand, *, safety: bool = True) -> ControlRule:
    return ControlRule(
        _key="r1",
        name="Hot",
        sensor_parameter="temp",
        condition=RuleCondition(operator=ConditionOperator.GT, threshold=30.0),
        action=RuleAction(command=command),
        hysteresis=HysteresisConfig(
            on_threshold=30.0, off_threshold=27.0, min_on_duration_seconds=0, min_off_duration_seconds=0
        ),
        is_safety_rule=safety,
    )


def _override(state: str) -> ManualOverride:
    now = datetime.now(UTC)
    return ManualOverride(
        actuator_key="d",
        tenant_key="t1",
        override_state=state,
        created_by="u1",
        started_at=now,
        expires_at=now + timedelta(hours=1),
    )


def _all_day() -> ControlSchedule:
    return ControlSchedule(
        _key="s1", name="All day", schedule_type="daily", entries=[ScheduleEntry(time_on="00:00", time_off="23:59")]
    )


class Garden:
    def __init__(self, *devices: Actuator) -> None:
        self.repo = FakeActuatorRepo()
        self.ha = FakeHaClient()
        self.tasks = FakeTaskRepo()
        for device in devices:
            self.repo.actuators[device.key or ""] = device
        self.service = _service(self.repo, ha=self.ha, task_repo=self.tasks)

    def stop(self, scenario: str = "water_leak") -> dict:
        return self.service.emergency_stop(scenario, "u1", tenant_key="t1")

    def tick(self, key: str = "d", readings: dict | None = None):
        return self.service.evaluate_actuator(self.repo.actuators[key], readings or {})

    def state(self, key: str = "d") -> str | None:
        return self.repo.actuators[key].current_state

    def status(self) -> dict:
        return self.service.emergency_status(tenant_key="t1")

    def lift(self, *keys: str) -> dict:
        wanted = list(keys) or [stop["key"] for stop in self.status()["stops"]]
        return self.service.lift_emergency_stop(wanted, "u2", tenant_key="t1")


class TestTheScenarios:
    def test_a_fire_holds_vents_and_screens_and_switches_everything_else_off(self):
        held = {ActuatorType.ROOF_VENT, ActuatorType.SHADE_SCREEN, ActuatorType.ENERGY_SCREEN}
        for kind in ActuatorType:
            assert demand_on(kind, ["fire_alarm"]) == (StopDemand.HOLD if kind in held else StopDemand.OFF), kind

    def test_a_water_leak_stops_the_chiller_and_leaves_the_air_pump_alone(self):
        assert demand_on(ActuatorType.CHILLER, ["water_leak"]) == StopDemand.OFF
        assert demand_on(ActuatorType.AIR_PUMP, ["water_leak"]) is None

    def test_every_scenario_is_defined(self):
        assert set(SCENARIOS) == set(EmergencyStopScenario)

    def test_the_strictest_demand_wins(self):
        assert demand_on(ActuatorType.EXHAUST_FAN, ["co2_leak"]) == StopDemand.ON
        assert demand_on(ActuatorType.EXHAUST_FAN, ["co2_leak", "fire_alarm"]) == StopDemand.OFF

    def test_a_held_vent_is_neither_moved_nor_reported(self):
        garden = Garden(_device("d", ActuatorType.ROOF_VENT))
        garden.repo.schedules = [_all_day()]

        result = garden.stop("fire_alarm")

        assert garden.ha.calls == []
        assert [result[name] for name in ("stopped", "forced_on", "failed", "task_created")] == [[], [], [], []]
        assert garden.status()["devices"] == [
            {"actuator_key": "d", "name": "Device d", "demand": StopDemand.HOLD, "fulfilled": True}
        ]

    def test_the_air_pump_keeps_following_its_schedule_in_a_water_leak(self):
        garden = Garden(_device("d", ActuatorType.AIR_PUMP, state="off"))
        garden.repo.active_schedules = [_all_day()]
        garden.stop()

        assert garden.tick() is not None
        assert garden.state() == "on"


class TestTheAutomationIsLocked:
    def test_neither_schedule_nor_rule_nor_override_switches_back_on(self):
        for source in ("schedule", "rule", "safety", "override"):
            garden = Garden(_device("d"))
            garden.stop()
            if source == "schedule":
                garden.repo.active_schedules = [_all_day()]
            elif source == "override":
                garden.repo.active_override = _override("on")
            else:
                garden.repo.active_rules = [_rule(ActionCommand.TURN_ON, safety=source == "safety")]
            assert garden.tick(readings=_HOT) is None, source
            assert garden.state() == "off", source

    def test_a_worker_restart_does_not_unlock(self):
        garden = Garden(_device("d"))
        garden.repo.active_schedules = [_all_day()]
        garden.stop()
        garden.service = _service(garden.repo, ha=garden.ha, task_repo=garden.tasks)

        assert garden.tick() is None

    def test_a_safety_rule_may_still_switch_off(self):
        garden = Garden(_device("d"))
        garden.stop()
        garden.service.send_command("d", "turn_on", tenant_key="t1", user="u1", confirm_locked=True)
        garden.repo.active_rules = [_rule(ActionCommand.TURN_OFF)]

        garden.tick(readings=_HOT)

        assert garden.state() == "off"

    @pytest.mark.parametrize("source", ["closed_window", "safety_rule"])
    def test_the_forced_on_fan_is_not_switched_off(self, source):
        garden = Garden(_device("d", ActuatorType.EXHAUST_FAN, state="off"))
        if source == "closed_window":
            garden.repo.active_schedules = [_all_day().model_copy(update={"entries": []})]
        else:
            garden.repo.active_rules = [_rule(ActionCommand.TURN_OFF)]
        assert garden.stop("co2_leak")["forced_on"] == ["d"]

        assert garden.tick(readings=_HOT) is None
        assert garden.state() == "on"

        garden.lift()
        garden.tick(readings=_HOT)
        assert garden.state() == "off"  # so it was the lock that kept it running

    def test_a_device_added_later_is_locked_at_once(self):
        garden = Garden(_device("d"))
        garden.stop()
        garden.repo.actuators["new"] = _device("new", state="off")
        garden.repo.active_schedules = [_all_day()]

        assert garden.tick("new") is None
        assert [device["actuator_key"] for device in garden.status()["devices"]] == ["d", "new"]

    def test_another_tenant_is_not_locked(self):
        garden = Garden(_device("d"), _device("other", state="off", tenant="t2"))
        garden.stop()

        assert garden.service.emergency_status(tenant_key="t2") == {"active": False, "stops": [], "devices": []}
        assert garden.service.get_state("other", tenant_key="t2")["emergency_lock"] is None
        assert garden.service.get_state("d", tenant_key="t1")["emergency_lock"] == StopDemand.OFF

    def test_unreadable_stops_mean_no_command(self, monkeypatch):
        garden = Garden(_device("d", state="off"))
        garden.repo.active_schedules = [_all_day()]

        def down(*, tenant_key):
            raise ConnectionError("arango down")

        monkeypatch.setattr(garden.repo, "list_active_emergency_stops", down)
        with pytest.raises(ConnectionError):
            garden.tick()
        assert garden.ha.calls == []


class TestAPersonMayStillSwitch:
    def test_only_after_a_confirmation_and_the_lock_stays(self):
        garden = Garden(_device("d"))
        garden.stop()

        with pytest.raises(ActuatorLockedError) as refused:
            garden.service.send_command("d", "turn_on", tenant_key="t1", user="u1")
        assert (refused.value.status_code, refused.value.error_code) == (409, "ACTUATOR_LOCKED")
        assert garden.state() == "off"

        garden.service.send_command("d", "turn_on", tenant_key="t1", user="u1", confirm_locked=True)
        assert garden.state() == "on"
        assert garden.status()["devices"][0]["fulfilled"] is False

    def test_a_command_the_stop_agrees_with_needs_none(self):
        garden = Garden(_device("d"))
        garden.stop()

        assert garden.service.send_command("d", "turn_off", tenant_key="t1", user="u1").success

    def test_an_override_against_the_stop_is_refused_and_keeps_the_earlier_one(self):
        garden = Garden(_device("d"))
        garden.repo.active_override = earlier = _override("off")
        garden.stop()

        with pytest.raises(ActuatorLockedError):
            garden.service.set_override("d", _override("on"), tenant_key="t1", user="u1")
        assert garden.repo.active_override is earlier
        assert garden.repo.overrides == {}


class TestRacesAndStorageFailures:
    def test_the_lock_is_stored_before_the_first_command(self, monkeypatch):
        garden = Garden(_device("d"))
        seen: list[int] = []
        call = garden.ha.call_service

        async def spy(*args):
            seen.append(len(garden.repo.list_active_emergency_stops(tenant_key="t1")))
            return await call(*args)

        monkeypatch.setattr(garden.ha, "call_service", spy)
        garden.stop()

        assert seen == [1]

    def test_a_stop_during_an_automatic_command_is_sent_once_more(self, monkeypatch):
        """The loop decided on "on", the stop came in between: the "on" may have arrived last."""
        garden = Garden(_device("d", state="off"))
        garden.repo.active_schedules = [_all_day()]
        call = garden.ha.call_service
        stopped = []

        async def stop_meanwhile(*args):
            if not stopped:
                stopped.append(True)
                stop = garden.service._store_stop(_stop_document())
                assert stop is not None
            return await call(*args)

        monkeypatch.setattr(garden.ha, "call_service", stop_meanwhile)
        garden.tick()

        assert [service for _domain, service, _data in garden.ha.calls] == ["turn_on", "turn_off"]
        assert garden.state() == "off"

    def test_an_unconfirmed_on_that_overtook_the_stop_is_reversed_although_the_check_after_it_failed(self, monkeypatch):
        """The person never saw the stop: their stored "on" is no decision against it, whatever dies in between."""
        garden = Garden(_device("d", state="off"))
        call = garden.ha.call_service
        read = garden.repo.list_active_emergency_stops

        def down(*, tenant_key):
            raise ConnectionError("arango down")

        async def stop_meanwhile(*args):
            garden.service._store_stop(_stop_document())
            monkeypatch.setattr(garden.repo, "list_active_emergency_stops", down)
            return await call(*args)

        monkeypatch.setattr(garden.ha, "call_service", stop_meanwhile)
        with pytest.raises(ConnectionError):
            garden.service.send_command("d", "turn_on", tenant_key="t1", user="u1")
        assert garden.state() == "on"

        monkeypatch.setattr(garden.ha, "call_service", call)
        monkeypatch.setattr(garden.repo, "list_active_emergency_stops", read)
        garden.tick()

        assert garden.state() == "off"

    def test_a_confirmed_on_is_kept_by_the_next_runs(self):
        garden = Garden(_device("d"))
        garden.stop()
        garden.service.send_command("d", "turn_on", tenant_key="t1", user="u1", confirm_locked=True)

        garden.tick()

        assert garden.state() == "on"

    def test_a_stop_that_cannot_be_stored_still_switches_off_and_says_so(self, monkeypatch):
        garden = Garden(_device("d"))

        def down(stop):
            raise ConnectionError("arango down")

        monkeypatch.setattr(garden.repo, "create_emergency_stop", down)
        result = garden.stop()

        assert (result["stopped"], result["automation_locked"]) == (["d"], False)

    def test_a_stop_stored_at_the_second_attempt_locks(self, monkeypatch):
        garden = Garden(_device("d"))
        create, attempts = garden.repo.create_emergency_stop, []

        def flaky(stop):
            attempts.append(stop)
            if len(attempts) == 1:
                raise ConnectionError("arango down")
            return create(stop)

        monkeypatch.setattr(garden.repo, "create_emergency_stop", flaky)

        assert garden.stop()["automation_locked"] is True
        assert garden.status()["active"] is True
        assert garden.lift()["active"] is False  # it does not stay "running"

    def test_a_running_stop_cannot_be_lifted_and_an_interrupted_one_can(self):
        garden = Garden(_device("d"))
        running = garden.repo.create_emergency_stop(_stop_document())
        with pytest.raises(EmergencyStopInProgressError):
            garden.lift(running.key)
        assert garden.status()["active"] is True

        garden.repo.stops[running.key] = running.model_copy(
            update={"triggered_at": datetime.now(UTC) - timedelta(minutes=6)}
        )
        assert garden.lift(running.key)["active"] is False

    def test_lifting_what_the_person_saw_keeps_a_stop_triggered_meanwhile(self):
        garden = Garden(_device("d"))
        garden.stop()
        seen = garden.status()["stops"][0]["key"]
        garden.stop()

        status = garden.lift(seen)

        assert status["active"] is True
        assert seen not in [stop["key"] for stop in status["stops"]]


class TestTheRelease:
    def test_the_automation_takes_over_at_the_next_run_and_nothing_is_switched_before(self):
        garden = Garden(_device("d"))
        garden.repo.active_schedules = [_all_day()]
        garden.stop()
        calls = len(garden.ha.calls)

        assert garden.lift() == {"active": False, "stops": [], "devices": []}
        assert len(garden.ha.calls) == calls

        garden.tick()
        assert garden.state() == "on"

    def test_it_is_recorded_and_a_second_release_changes_nothing(self):
        garden = Garden(_device("d"))
        garden.stop()
        (stop,) = garden.repo.list_active_emergency_stops(tenant_key="t1")
        garden.lift(stop.key)
        lifted = garden.repo.stops[stop.key]
        assert (lifted.triggered_by, lifted.lifted_by, lifted.actuator_keys) == ("u1", "u2", ["d"])

        garden.service.lift_emergency_stop([stop.key], "u3", tenant_key="t1")
        assert garden.repo.stops[stop.key] == lifted

    def test_a_stop_of_another_tenant_or_an_unknown_one_is_not_found_and_stays(self):
        garden = Garden(_device("d"))
        garden.stop()
        (stop,) = garden.repo.list_active_emergency_stops(tenant_key="t1")

        for keys, tenant in (([stop.key], "t2"), ([stop.key, "gone"], "t1")):
            with pytest.raises(NotFoundError):
                garden.service.lift_emergency_stop(keys, "u1", tenant_key=tenant)
        assert garden.status()["active"] is True

    def test_after_the_fire_the_remaining_co2_leak_gets_its_fan(self):
        garden = Garden(_device("d", ActuatorType.EXHAUST_FAN, state="off"))
        garden.stop("co2_leak")
        garden.stop("fire_alarm")
        assert garden.state() == "off"
        fire = next(stop["key"] for stop in garden.status()["stops"] if stop["scenario"] == "fire_alarm")

        garden.lift(fire)

        assert garden.state() == "on"

    def test_a_co2_leak_during_a_fire_does_not_start_the_fan(self):
        garden = Garden(_device("d", ActuatorType.EXHAUST_FAN))
        garden.stop("fire_alarm")

        result = garden.stop("co2_leak")

        assert (result["forced_on"], garden.state()) == ([], "off")


def test_only_the_wrapper_sends_automatic_commands():
    """A new automatic path that calls ``_dispatch`` itself would bypass the lock."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(ActuatorService)))
    callers = {
        method.name
        for method in ast.walk(tree)
        if isinstance(method, ast.FunctionDef)
        for call in ast.walk(method)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "_dispatch"
    }

    # A person (command and override), the stop itself, and the wrapper.
    assert callers == {"_dispatch_for_person", "_send_demand", "_dispatch_automatic"}


class TestTheClosedTenant:
    """REQ-056: the loop drives a closed tenant's hardware to its safe state; the stop goes first."""

    @pytest.mark.parametrize(
        "scenario,kind",
        [("co2_leak", ActuatorType.EXHAUST_FAN), ("fire_alarm", ActuatorType.ROOF_VENT)],
    )
    def test_what_a_stop_forces_on_or_holds_is_left_alone(self, scenario, kind):
        garden = Garden(_device("d", kind, fail_safe_state="off"))
        garden.stop(scenario)
        calls = len(garden.ha.calls)

        assert garden.service.drive_to_safe_state(garden.repo.actuators["d"], {}) is None
        assert len(garden.ha.calls) == calls

    def test_no_safety_rule_switches_a_stopped_device_on(self):
        garden = Garden(_device("d", fail_safe_state="on"))
        garden.stop()
        garden.repo.active_rules = [_rule(ActionCommand.TURN_ON)]

        garden.service.drive_to_safe_state(garden.repo.actuators["d"], _HOT)

        assert garden.state() == "off"


def _stop_document():
    from app.domain.models.actuator import EmergencyStop

    return EmergencyStop(
        tenant_key="t1", scenario=EmergencyStopScenario.WATER_LEAK, triggered_by="u1", triggered_at=datetime.now(UTC)
    )
