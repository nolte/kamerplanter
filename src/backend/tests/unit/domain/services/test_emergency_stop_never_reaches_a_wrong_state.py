"""REQ-018 §1 (#3471): an active emergency stop, over the states a test usually does not produce.

Lost writes, commands Home Assistant did not carry out or carried out without answering, a person's command in both
directions, a stop that was stored late. :attr:`FakeHaClient.physical` is what the device really does.

Two statements hold after every step:

* nobody is told a device is off that is not off;
* once Home Assistant answers again, the device is off, unless the last word was a person's confirmed "on".
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta
from itertools import product

import pytest

from app.common.enums import ActionCommand, ActuatorType, ConditionOperator, EmergencyStopScenario
from app.common.exceptions import WriteConflictError
from app.domain.models.actuator import (
    Actuator,
    ControlRule,
    ControlSchedule,
    EmergencyStop,
    HysteresisConfig,
    ManualOverride,
    RuleAction,
    RuleCondition,
    ScheduleEntry,
)
from tests.unit.domain.services.test_actuator_service import FakeActuatorRepo, FakeHaClient, FakeTaskRepo, _service

_START = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
_ENTITY = "switch.pump"


def _device(state: str = "on", *, kind: ActuatorType = ActuatorType.PUMP, **extra) -> Actuator:
    return Actuator(
        _key="d",
        tenant_key="t1",
        location_key="loc1",
        name="Pump",
        actuator_type=kind,
        protocol="home_assistant",
        ha_entity_id=_ENTITY,
        current_state=state,
        **extra,
    )


def _window(*, is_open: bool = True) -> ControlSchedule:
    times = ("00:00", "23:59") if is_open else ("03:00", "03:01")
    entry = ScheduleEntry(time_on=times[0], time_off=times[1])
    return ControlSchedule(_key="s1", name="Window", schedule_type="daily", entries=[entry])


def _rule(command: ActionCommand, *, safety: bool = False) -> ControlRule:
    """Fires above 60, is past its off threshold below 50."""
    return ControlRule(
        _key="r1",
        name="Soil moisture",
        sensor_parameter="soil",
        condition=RuleCondition(operator=ConditionOperator.GT, threshold=60.0),
        action=RuleAction(command=command),
        hysteresis=HysteresisConfig(
            on_threshold=60.0, off_threshold=50.0, min_on_duration_seconds=0, min_off_duration_seconds=0
        ),
        is_safety_rule=safety,
    )


class World:
    """One pump, its control loop, a clock, and what the pump really does."""

    def __init__(self, stored: str = "on", physical: str = "on", *, device: Actuator | None = None) -> None:
        self.repo = FakeActuatorRepo()
        self.repo.actuators["d"] = device or _device(stored)
        self.ha = FakeHaClient()
        self.ha.physical[_ENTITY] = physical
        self.tasks = FakeTaskRepo()
        self.service = _service(self.repo, ha=self.ha, task_repo=self.tasks)
        self.now = _START
        self.service._now = lambda: self.now  # type: ignore[method-assign]

    @property
    def physical(self) -> str:
        return self.ha.physical[_ENTITY]

    def tick(self, soil: float | None = None) -> None:
        """One run of the control loop; like the Celery task, it survives the error of a device."""
        self.now += timedelta(seconds=30)
        with contextlib.suppress(WriteConflictError):
            self.service.evaluate_actuator(self.repo.actuators["d"], {} if soil is None else {"soil": soil})

    def stop(self, scenario: str = "water_leak") -> dict:
        self.now += timedelta(seconds=1)
        return self.service.emergency_stop(scenario, "u1", tenant_key="t1")

    def person(self, state: str) -> bool:
        """A person's (confirmed) command; whether it was answered without an error."""
        self.now += timedelta(seconds=1)
        try:
            self.service.send_command("d", f"turn_{state}", tenant_key="t1", user="u2", confirm_locked=True)
        except WriteConflictError:
            return False
        return True

    def told_off(self) -> bool:
        devices = self.service.emergency_status(tenant_key="t1")["devices"]
        return any(device["demand"] == "off" and device["fulfilled"] for device in devices)

    def home_assistant(self, mode: str) -> None:
        self.ha.fail, self.ha.executes_anyway = mode != "up", mode == "timeout"


#: What Home Assistant does at the steps 1 (the stop) to 5.
_ALL_UP = ("up",) * 5
_OUTAGES = [
    _ALL_UP,
    *(
        tuple(mode if first <= step < last else "up" for step in range(5))
        for mode in ("down", "timeout")
        for first, last in ((0, 1), (0, 3), (1, 3), (2, 4), (0, 5))
    ),
]

#: A person's commands: ``{step: state}``, after the control loop of that step.
_PERSON = [
    {},
    *({step: state} for step in range(5) for state in ("on", "off")),
    {1: "on", 3: "off"},
    {1: "off", 3: "on"},
]

#: Writes that conflict, one alone or three in a row. The first two writes of the stop are its lock and its state.
_CONFLICTS = [set(), *(set(range(first, first + length)) for first in range(14) for length in (1, 3))]


def _run_at_once(call):
    """Run a coroutine that never waits."""
    try:
        call.send(None)
    except StopIteration as done:
        return done.value
    raise AssertionError("the fake client waited")


@pytest.mark.parametrize("inputs", ["open_window", "safety_rule_on"])
@pytest.mark.parametrize("stored,physical", [("on", "on"), ("off", "on"), ("off", "off")])
def test_the_stop_over_every_combination(inputs, stored, physical, monkeypatch):
    """The device starts as stored, or was switched on by hand; then stop, outage, person, conflict, all combined."""
    # Tens of thousands of commands: without a thread and an event loop for each.
    monkeypatch.setattr("app.domain.services.actuator_service.run_async", _run_at_once)
    wrong: list[str] = []
    for outage, person, conflicts in product(_OUTAGES, _PERSON, _CONFLICTS):
        world = World(stored, physical)
        if inputs == "open_window":
            world.repo.active_schedules = [_window()]
        else:
            world.repo.active_rules = [_rule(ActionCommand.TURN_ON, safety=True)]
        world.repo.conflicts = conflicts
        last_word = "off"
        case = f"outage={outage} person={person} conflicts={sorted(conflicts)}"
        for step, mode in enumerate(outage):
            world.home_assistant(mode)
            if step == 0 and not world.stop()["automation_locked"]:
                break  # the lock could not be stored at either attempt; the person is told so
            world.tick(soil=70.0)
            if step in person:
                answered = world.person(person[step])
                last_word = person[step] if answered else "unknown"
            if world.told_off() and world.physical != "off":
                wrong.append(f"{case}: told off at step {step}")
                break
        else:
            world.home_assistant("up")
            world.repo.conflicts = set()
            world.tick(soil=70.0)
            world.tick(soil=70.0)
            if last_word == "off" and (world.physical, world.told_off()) != ("off", True):
                wrong.append(f"{case}: ends {world.physical}, told off: {world.told_off()}")
            if last_word == "on" and world.told_off():
                wrong.append(f"{case}: the person switched it on, told off")
            if last_word == "on" and outage == _ALL_UP and world.physical != "on":
                wrong.append(f"{case}: the lock took back the person's command")
    assert not wrong, f"{len(wrong)} cases, first: {wrong[:5]}"


@pytest.mark.parametrize("mode", ["up", "down", "timeout"])
@pytest.mark.parametrize("conflicts", [set(), {0}, {1}, {0, 1}, {0, 1, 2}, {0, 1, 2, 3}])
@pytest.mark.parametrize("sender", ["window", "person", "override"])
def test_a_stop_overtaken_by_a_command_is_sent_again(sender, conflicts, mode):
    """The stop comes in while an "on" nobody confirmed against it is on its way and arrives last."""
    world = World("off", "off")
    if sender == "window":
        world.repo.active_schedules = [_window()]
    call = world.ha.call_service
    stopped: list[bool] = []

    async def stop_meanwhile(*args):
        if stopped:
            return await call(*args)
        stopped.append(True)
        # Another process: its own calls and writes succeed.
        world.repo.stops["other"] = EmergencyStop(
            _key="other",
            tenant_key="t1",
            scenario=EmergencyStopScenario.WATER_LEAK,
            triggered_by="u1",
            triggered_at=world.now,
            completed_at=world.now,
            actuator_keys=["d"],
        )
        world.home_assistant(mode)
        world.repo.conflicts = {world.repo.writes + number for number in conflicts}
        try:
            return await call(*args)
        finally:
            world.home_assistant("up")

    world.ha.call_service = stop_meanwhile  # type: ignore[method-assign]
    with contextlib.suppress(WriteConflictError):
        if sender == "window":
            world.tick()
        elif sender == "person":
            world.service.send_command("d", "turn_on", tenant_key="t1", user="u2")
        else:
            override = ManualOverride(
                started_at=world.now, expires_at=world.now + timedelta(hours=1), override_state="on", created_by="u2"
            )
            world.service.set_override("d", override, "u2", tenant_key="t1")

    assert world.physical == "off"


@pytest.mark.parametrize("both_fail", [False, True])
def test_a_stop_stored_late_is_sent_again(both_fail, monkeypatch):
    """Without the lock, the loop switched the device back on before the second attempt to store the stop."""
    world = World()
    world.repo.active_schedules = [_window()]
    create = world.repo.create_emergency_stop
    attempts: list[bool] = []

    def flaky(stop):
        attempts.append(True)
        if len(attempts) == 1 or both_fail:
            if len(attempts) == 2:
                world.tick()
            raise WriteConflictError("emergency_stops")
        world.tick()
        assert world.physical == "on"  # the loop was faster than the lock
        return create(stop)

    monkeypatch.setattr(world.repo, "create_emergency_stop", flaky)
    result = world.stop()

    assert result["automation_locked"] is not both_fail
    if not both_fail:
        assert (result["stopped"], result["failed"]) == (["d"], [])
        assert (world.physical, world.told_off()) == ("off", True)
        world.tick()
        assert world.physical == "off"


class TestWhatTheBannerSays:
    def test_a_device_stored_as_off_but_not_reached_is_not_reported_as_off(self):
        world = World("off", "on")
        world.home_assistant("down")

        world.stop()

        assert world.told_off() is False

    def test_a_device_that_was_never_confirmed_is_not_reported_as_off(self):
        """Added while the stop was active: stored as off, because that is the default of a new device."""
        world = World()
        world.stop()
        world.now += timedelta(seconds=1)
        world.repo.actuators["new"] = _device("off").model_copy(update={"key": "new"})

        devices = {device["actuator_key"]: device["fulfilled"] for device in _devices(world)}

        assert devices == {"d": True, "new": False}

    def test_a_person_confirms_a_manual_device(self):
        world = World(device=_device().model_copy(update={"protocol": "manual", "ha_entity_id": None}))
        world.stop()
        assert world.told_off() is False

        world.person("off")

        assert world.told_off() is True

    def test_a_second_stop_that_did_not_arrive_reopens_the_question(self):
        world = World()
        world.stop()
        world.home_assistant("down")

        world.stop()

        assert world.told_off() is False


class TestTheResendEndsOnlyWithAnAnswer:
    def test_a_failed_switch_off_by_a_person_does_not_end_it(self):
        world = World()
        world.home_assistant("down")
        world.stop()
        world.person("off")
        events, tasks = len(world.repo.events), len(world.tasks.tasks)
        world.tick()
        world.tick()
        assert (len(world.repo.events), len(world.tasks.tasks)) == (events, tasks)  # a repeat leaves no trace

        world.home_assistant("up")
        world.tick()

        assert (world.physical, world.told_off()) == ("off", True)

    def test_a_confirmed_command_against_the_stop_ends_it(self):
        world = World()
        world.home_assistant("down")
        world.stop()
        world.home_assistant("up")
        world.person("on")

        world.tick()

        assert world.physical == "on"

    def test_a_level_the_person_chose_for_a_forced_fan_stays(self):
        fan = _device("off", kind=ActuatorType.EXHAUST_FAN, min_value=0.0, max_value=100.0)
        world = World(device=fan)
        world.stop("co2_leak")
        world.service.send_command("d", "set_value", 30.0, tenant_key="t1", user="u2", confirm_locked=True)
        calls = len(world.ha.calls)

        world.tick()

        assert len(world.ha.calls) == calls

    def test_a_fan_whose_highest_level_is_zero_is_switched_on_without_a_level(self):
        world = World("off", "off", device=_device("off", kind=ActuatorType.EXHAUST_FAN, min_value=0.0, max_value=0.0))

        assert world.stop("co2_leak")["forced_on"] == ["d"]
        assert world.physical == "on"

    def test_in_a_closed_tenant_it_is_sent_again_without_a_task(self):
        world = World("off", "on")
        world.home_assistant("down")
        world.stop()
        tasks = len(world.tasks.tasks)
        world.service.drive_to_safe_state(world.repo.actuators["d"], {})
        world.home_assistant("up")

        world.service.drive_to_safe_state(world.repo.actuators["d"], {})

        assert world.physical == "off"
        assert len(world.tasks.tasks) == tasks

    def test_a_refused_command_of_a_person_moves_nothing(self):
        """422, nothing was sent: the device a person switched on stays on."""
        from app.common.exceptions import ValidationError

        world = World()
        world.stop()
        world.person("on")

        with pytest.raises(ValidationError):
            world.service.send_command("d", "set_value", 50.0, tenant_key="t1", user="u2", confirm_locked=True)

        assert world.physical == "on"


def _devices(world: World) -> list[dict]:
    return world.service.emergency_status(tenant_key="t1")["devices"]


#: Soil moisture over time: too wet, inside the band, dry again.
_SOIL = [70.0, 70.0, 55.0, 55.0, 55.0, 45.0, 45.0]


class TestAMissingReading:
    @pytest.mark.parametrize("safety", [True, False])
    @pytest.mark.parametrize("mode", ["up", "down_for_the_command", "timeout_for_the_command"])
    @pytest.mark.parametrize("length", [1, 2, 6])
    @pytest.mark.parametrize("missing_from", range(1, 7))
    def test_too_wet_keeps_the_valve_closed(self, missing_from, length, mode, safety):
        """The window is open all the time; the rule closes the valve until the soil is known to be dry again."""
        world = World()
        world.repo.active_schedules = [_window()]
        world.repo.active_rules = [_rule(ActionCommand.TURN_OFF, safety=safety)]
        known_dry = False
        for step, soil in enumerate(_SOIL):
            missing = missing_from <= step < missing_from + length
            world.home_assistant("up" if step or mode == "up" else mode.split("_")[0])
            world.tick(None if missing else soil)
            known_dry = known_dry or (soil < 50.0 and not missing)
            if step or mode != "down_for_the_command":
                assert world.physical == ("on" if known_dry else "off"), (step, soil, missing)

    @pytest.mark.parametrize("window", [None, "closed", "open"])
    def test_a_rule_that_holds_a_pump_on_lets_go(self, window):
        """Nobody can tell any more when to stop: off, unless the schedule wants it on."""
        world = World("off", "off")
        world.repo.active_schedules = [] if window is None else [_window(is_open=window == "open")]
        world.repo.active_rules = [_rule(ActionCommand.TURN_ON)]
        world.tick(70.0)
        assert world.physical == "on"

        world.tick()

        assert world.physical == ("on" if window == "open" else "off")
        world.tick(55.0)  # inside the band the rule does not switch on anew
        assert world.physical == ("on" if window == "open" else "off")

    @pytest.mark.parametrize(
        "kind,fail_safe,expected",
        [
            (ActuatorType.EXHAUST_FAN, None, "on"),
            (ActuatorType.CHILLER, None, "on"),
            (ActuatorType.AIR_PUMP, None, "on"),
            (ActuatorType.HEATER, None, "off"),
            (ActuatorType.HEATER, "on", "on"),
            (ActuatorType.EXHAUST_FAN, "off", "off"),
        ],
    )
    @pytest.mark.parametrize("window", [None, "closed"])
    def test_it_follows_the_fail_safe_state(self, kind, fail_safe, expected, window):
        world = World("off", "off", device=_device("off", kind=kind, fail_safe_state=fail_safe))
        world.repo.active_schedules = [] if window is None else [_window(is_open=False)]
        world.repo.active_rules = [_rule(ActionCommand.TURN_ON)]
        world.tick(70.0)

        world.tick()

        assert world.physical == expected

    @pytest.mark.parametrize("window,expected", [(None, "on"), ("closed", "off")])
    def test_a_light_keeps_its_state_and_follows_its_schedule(self, window, expected):
        world = World("off", "off", device=_device("off", kind=ActuatorType.LIGHT))
        world.repo.active_schedules = [] if window is None else [_window(is_open=False)]
        world.repo.active_rules = [_rule(ActionCommand.TURN_ON)]
        world.tick(70.0)

        world.tick()

        assert world.physical == expected

    def test_the_minimum_running_time_still_counts(self):
        world = World("off", "off")
        rule = _rule(ActionCommand.TURN_ON)
        rule.hysteresis.min_on_duration_seconds = 60
        world.repo.active_rules = [rule]
        world.tick(70.0)

        world.tick()
        assert world.physical == "on"
        world.tick()
        assert world.physical == "off"

    def test_a_switch_off_that_failed_is_sent_again_without_a_reading(self):
        world = World("off", "off")
        world.repo.active_rules = [_rule(ActionCommand.TURN_ON)]
        world.tick(70.0)
        world.home_assistant("down")
        world.tick()
        world.tick()
        assert len(world.tasks.tasks) == 1

        world.home_assistant("up")
        world.tick()

        assert world.physical == "off"
