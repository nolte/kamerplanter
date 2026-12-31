"""REQ-018 v1.5 (#3463): a command counts as done only when it reached the device's system.

* An emergency stop lists every device it did not reach in ``failed`` — an
  unreachable Home Assistant, MQTT (no broker client), a manual actuator, a refused
  value — and names in ``task_created`` those a manual task exists for.
* An MQTT command fails, keeps the stored state and creates a fallback task.
* The 30-second control loop asks once per change for a device it cannot reach: one
  task for "on", one for "off", none for a repeat.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.common.enums import (
    ActionCommand,
    ActuatorType,
    ConditionOperator,
    ControlEventSource,
    ScheduleType,
    TaskStatus,
)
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
from app.domain.models.task import Task
from tests.unit.domain.services.test_actuator_service import (
    FakeActuatorRepo,
    FakeHaClient,
    FakeTaskRepo,
    _overheat_cooler_rule,
    _service,
)


class RejectingTaskRepo(FakeTaskRepo):
    def create_task(self, task):
        raise ConnectionError("arango down")


def _device(key: str, protocol: str, *, kind: ActuatorType = ActuatorType.PUMP, state: str = "on", **extra) -> Actuator:
    return Actuator(
        _key=key,
        tenant_key="t1",
        location_key="loc1",
        name=f"Device {key}",
        actuator_type=kind,
        protocol=protocol,
        ha_entity_id=f"switch.{key}" if protocol == "home_assistant" else None,
        mqtt_command_topic=f"tent/{key}/set" if protocol == "mqtt" else None,
        current_state=state,
        **extra,
    )


@pytest.fixture
def repo() -> FakeActuatorRepo:
    return FakeActuatorRepo()


def _add(repo: FakeActuatorRepo, *devices: Actuator) -> None:
    for device in devices:
        repo.actuators[device.key or ""] = device


class TestEmergencyStopNamesWhatItDidNotReach:
    def test_unreachable_home_assistant_mqtt_and_manual_are_failed_with_a_task(self, repo):
        _add(repo, _device("ha", "home_assistant"), _device("mq", "mqtt"), _device("man", "manual"))
        tasks = FakeTaskRepo()

        result = _service(repo, ha=FakeHaClient(fail=True), task_repo=tasks).emergency_stop(
            "water_leak", "u1", tenant_key="t1"
        )

        assert result["stopped"] == []
        assert result["failed"] == ["ha", "mq", "man"]
        assert result["task_created"] == ["ha", "mq", "man"]
        assert [task.entity_key for task in tasks.tasks] == ["ha", "mq", "man"]
        # Nothing switched them off, so nothing says they are off.
        assert {key: device.current_state for key, device in repo.actuators.items()} == {
            "ha": "on",
            "mq": "on",
            "man": "on",
        }
        assert [event.success for event in repo.events] == [False, False, False]
        assert [event.new_state for event in repo.events] == ["on", "on", "on"]

    def test_a_reached_device_is_stopped_next_to_a_manual_one(self, repo):
        _add(repo, _device("ha", "home_assistant"), _device("man", "manual"))

        result = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo()).emergency_stop(
            "water_leak", "u1", tenant_key="t1"
        )

        assert (result["stopped"], result["failed"]) == (["ha"], ["man"])

    def test_a_fan_that_was_not_reached_is_not_forced_on(self, repo):
        _add(repo, _device("fan", "mqtt", kind=ActuatorType.EXHAUST_FAN, state="off"))

        result = _service(repo, task_repo=FakeTaskRepo()).emergency_stop("co2_leak", "u1", tenant_key="t1")

        assert (result["forced_on"], result["failed"]) == ([], ["fan"])
        assert repo.actuators["fan"].current_state == "off"

    def test_a_refused_command_is_failed_without_a_task(self, repo, monkeypatch):
        _add(repo, _device("ha", "home_assistant"))
        service = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo())
        monkeypatch.setattr(service, "_dispatch", lambda *a, **k: None)

        result = service.emergency_stop("water_leak", "u1", tenant_key="t1")

        assert (result["stopped"], result["failed"], result["task_created"]) == ([], ["ha"], [])

    @pytest.mark.parametrize("protocol", ["home_assistant", "mqtt", "manual"])
    def test_no_task_is_claimed_when_it_could_not_be_stored(self, repo, protocol):
        _add(repo, _device("p1", protocol))

        result = _service(repo, ha=FakeHaClient(fail=True), task_repo=RejectingTaskRepo()).emergency_stop(
            "water_leak", "u1", tenant_key="t1"
        )

        assert (result["failed"], result["task_created"]) == (["p1"], [])


class TestMqttCommand:
    def test_it_fails_keeps_the_state_and_creates_a_task(self, repo):
        seen = datetime(2026, 12, 1, tzinfo=UTC)
        _add(repo, _device("mq", "mqtt", state="off", last_seen=seen))
        tasks = FakeTaskRepo()

        event = _service(repo, task_repo=tasks).send_command("mq", "turn_on", tenant_key="t1", user="u1")

        assert event.success is False
        assert event.error_message
        assert event.event_source == ControlEventSource.FALLBACK_TASK
        assert (event.previous_state, event.new_state) == ("off", "off")
        stored = repo.actuators["mq"]
        assert (stored.current_state, stored.is_online, stored.last_seen) == ("off", False, seen)
        assert len(tasks.tasks) == 1
        assert "MQTT" in (tasks.tasks[0].instruction_de or "")
        assert "Home Assistant" not in (tasks.tasks[0].instruction_de or "")

    def test_a_new_mqtt_actuator_is_not_online(self, repo):
        repo.create_actuator = lambda actuator: actuator  # type: ignore[attr-defined]

        created = _service(repo).create_actuator("loc1", _device("mq", "mqtt"), tenant_key="t1")

        assert created.is_online is False


NOON = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


def _windows(*windows: tuple[str, str], value: float | None = None) -> ControlSchedule:
    return ControlSchedule(
        tenant_key="t1",
        actuator_key="mq",
        name="windows",
        schedule_type=ScheduleType.DAILY,
        entries=[ScheduleEntry(time_on=on, time_off=off, value=value) for on, off in windows],
    )


def _rule(on: float, off: float, *, safety: bool = False) -> ControlRule:
    return ControlRule(
        _key="r1",
        tenant_key="t1",
        actuator_key="mq",
        name="dry air",
        sensor_parameter="vpd",
        condition=RuleCondition(operator=ConditionOperator.GT, threshold=on),
        action=RuleAction(command=ActionCommand.TURN_ON),
        hysteresis=HysteresisConfig(
            on_threshold=on, off_threshold=off, min_on_duration_seconds=0, min_off_duration_seconds=0
        ),
        is_safety_rule=safety,
    )


class Loop:
    """Drives the control loop over one device at chosen times of a day."""

    def __init__(self, repo: FakeActuatorRepo, monkeypatch, *, ha: FakeHaClient | None = None, tasks=None) -> None:
        self.repo = repo
        self.tasks = tasks if tasks is not None else FakeTaskRepo()
        self.service = _service(repo, ha=ha, task_repo=self.tasks)
        self._now = NOON
        monkeypatch.setattr(self.service, "_now", lambda: self._now)

    def at(self, clock: str, *, ticks: int = 3, vpd: float | None = None, day: int = 0) -> None:
        hour, minute = clock.split(":")
        self._now = NOON.replace(hour=int(hour), minute=int(minute)) + timedelta(days=day)
        self.run(ticks, vpd=vpd)

    def run(self, ticks: int, *, vpd: float | None = None) -> None:
        for _ in range(ticks):
            self.service.evaluate_actuator(self.repo.actuators["mq"], {} if vpd is None else {"vpd": vpd})
            self._now += timedelta(seconds=30)

    def stop(self, scenario: str = "water_leak") -> dict:
        return self.service.emergency_stop(scenario, "u1", tenant_key="t1")

    def lift(self) -> None:
        keys = [stop.key for stop in self.repo.list_active_emergency_stops(tenant_key="t1")]
        self.service.lift_emergency_stop(keys, "u1", tenant_key="t1")

    def finish_tasks(self) -> None:
        for task in self.tasks.tasks:
            task.status = TaskStatus.COMPLETED

    def open_tasks(self) -> list[str]:
        return [task.name for task in self.tasks.tasks if task.status in ("pending", "in_progress")]

    @property
    def commands(self) -> list[str]:
        return [event.command for event in self.repo.events]

    @property
    def task_names(self) -> list[str]:
        return [task.name for task in self.tasks.tasks]


@pytest.fixture(params=["mqtt", "home_assistant"])
def unreachable_loop(request, repo, monkeypatch) -> Loop:
    """A device nothing reaches: MQTT, or Home Assistant during an outage."""
    _add(repo, _device("mq", request.param, state="off"))
    return Loop(repo, monkeypatch, ha=FakeHaClient(fail=True))


class TestTheLoopAsksOncePerChange:
    """The loop decides against what it last asked for, because the stored state never changes."""

    def test_a_window_asks_for_on_and_for_off(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        unreachable_loop.at("05:00")
        assert repo.events == []  # never asked for anything and off: nothing to switch off

        unreachable_loop.at("06:00")
        unreachable_loop.at("07:30")
        unreachable_loop.at("08:00")
        unreachable_loop.at("12:00")

        assert unreachable_loop.commands == ["turn_on", "turn_off"]
        assert unreachable_loop.task_names == ["Manual: turn on Device mq", "Manual: turn off Device mq"]
        assert repo.actuators["mq"].current_state == "off"  # the stored state claims nothing

    def test_two_windows_a_day_ask_four_times(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"), ("18:00", "20:00"))]

        for clock in ("06:00", "08:00", "18:00", "20:00"):
            unreachable_loop.at(clock)
            unreachable_loop.finish_tasks()

        assert unreachable_loop.commands == ["turn_on", "turn_off", "turn_on", "turn_off"]
        assert len(unreachable_loop.tasks.tasks) == 4

    def test_a_finished_task_is_not_created_again_within_the_window(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        unreachable_loop.at("06:00")
        unreachable_loop.finish_tasks()

        unreachable_loop.at("06:10")

        assert len(unreachable_loop.tasks.tasks) == 1

    def test_a_rule_follows_its_on_and_off_threshold(self, unreachable_loop, repo):
        repo.active_rules = [_rule(1.5, 1.2)]

        for clock, vpd in (("06:00", 1.4), ("06:10", 1.6), ("06:20", 1.4), ("06:30", 1.1), ("06:40", 1.4)):
            unreachable_loop.at(clock, vpd=vpd)

        assert unreachable_loop.commands == ["turn_on", "turn_off"]

    def test_a_safety_rule_asks_again_after_the_schedule_did(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        repo.active_rules = [_rule(1.5, 1.2, safety=True)]
        # 1.3 lies inside the band: the rule says nothing and the schedule decides.
        unreachable_loop.at("06:00", vpd=1.3)
        unreachable_loop.at("08:00", vpd=1.3)
        unreachable_loop.finish_tasks()

        unreachable_loop.at("09:00", vpd=1.6)

        assert unreachable_loop.commands == ["turn_on", "turn_off", "turn_on"]
        assert repo.events[-1].event_source == ControlEventSource.FALLBACK_TASK
        assert len(unreachable_loop.tasks.tasks) == 3

    def test_an_override_does_not_repeat_its_first_attempt(self, unreachable_loop, repo):
        override = ManualOverride(
            started_at=NOON, expires_at=NOON + timedelta(hours=1), override_state="on", created_by="u1"
        )
        unreachable_loop.service.set_override("mq", override, "u1", tenant_key="t1")
        repo.active_override = override

        unreachable_loop.at("12:01")

        assert unreachable_loop.commands == ["turn_on"]

    def test_a_task_that_could_not_be_stored_is_retried_without_new_events(self, repo, monkeypatch):
        _add(repo, _device("mq", "mqtt", state="off"))
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        tasks = RejectingTaskRepo()
        loop = Loop(repo, monkeypatch, tasks=tasks)
        loop.at("06:00")
        assert (len(repo.events), tasks.tasks) == (1, [])

        monkeypatch.setattr(RejectingTaskRepo, "create_task", FakeTaskRepo.create_task)
        loop.at("06:10")

        assert len(tasks.tasks) == 1
        assert [event.event_source for event in repo.events] == [
            ControlEventSource.SCHEDULE,
            ControlEventSource.FALLBACK_TASK,
        ]


class TestATaskNobodyNeedsAnyMoreIsClosed:
    """Working off "off" and then a leftover "on" would leave the valve open."""

    def test_the_off_request_closes_the_open_on_task(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        unreachable_loop.at("06:00")
        unreachable_loop.tasks.tasks[0].status = TaskStatus.IN_PROGRESS

        unreachable_loop.at("08:00")

        on, off = unreachable_loop.tasks.tasks
        assert (on.status, off.status) == (TaskStatus.SKIPPED, TaskStatus.PENDING)
        assert off.name in on.completion_notes

    def test_a_switch_through_home_assistant_closes_every_open_task(self, repo, monkeypatch):
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        ha = FakeHaClient(fail=True)
        loop = Loop(repo, monkeypatch, ha=ha)
        loop.at("06:00")
        ha.fail = False

        loop.at("06:10")

        assert loop.open_tasks() == []
        assert "Home Assistant" in loop.tasks.tasks[0].completion_notes

    @pytest.mark.parametrize("protocol", ["mqtt", "home_assistant", "manual"])
    def test_an_emergency_stop_closes_the_open_on_task(self, repo, protocol):
        _add(repo, _device("p1", protocol, state="off"))
        tasks = FakeTaskRepo()
        service = _service(repo, ha=FakeHaClient(fail=True), task_repo=tasks)
        service.send_command("p1", "turn_on", tenant_key="t1")

        service.emergency_stop("water_leak", "u1", tenant_key="t1")

        assert [task.status for task in tasks.tasks] == [TaskStatus.SKIPPED, TaskStatus.PENDING]

    def test_tasks_of_the_user_and_of_other_devices_stay_open(self, repo):
        _add(repo, _device("p1", "mqtt"), _device("p2", "mqtt"))
        tasks = FakeTaskRepo()
        service = _service(repo, task_repo=tasks)
        tasks.create_task(
            Task(tenant_key="t1", name="Manual: turn on Device p1", entity_type="actuator", entity_key="p1")
        )
        service.send_command("p2", "turn_on", tenant_key="t1")

        service.send_command("p1", "turn_off", tenant_key="t1")

        assert [task.status for task in tasks.tasks] == [TaskStatus.PENDING] * 3

    def test_a_task_that_cannot_be_closed_does_not_break_the_command(self, repo, monkeypatch):
        _add(repo, _device("p1", "mqtt"))
        tasks = FakeTaskRepo()
        service = _service(repo, task_repo=tasks)
        service.send_command("p1", "turn_on", tenant_key="t1")
        monkeypatch.setattr(tasks, "update_task", lambda *a: (_ for _ in ()).throw(ConnectionError("arango down")))

        result = service.emergency_stop("water_leak", "u1", tenant_key="t1")

        assert result["task_created"] == ["p1"]


class TestAnEmergencyStopLocksTheLoop:
    """The loop asks nobody for "on" and sends none until the stop is lifted (#3471)."""

    def test_an_active_window_does_not_ask_for_on_again(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        unreachable_loop.at("06:00")
        for _ in range(6):  # people press it more than once
            unreachable_loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")

        unreachable_loop.at("06:10")

        assert unreachable_loop.open_tasks() == ["Manual: turn off Device mq"]
        assert unreachable_loop.commands == ["turn_on"] + ["turn_off"] * 6

    def test_home_assistant_does_not_get_the_old_on_after_the_stop(self, repo, monkeypatch):
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        ha = FakeHaClient(fail=True)
        loop = Loop(repo, monkeypatch, ha=ha)
        loop.at("06:00")
        loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")
        ha.fail = False

        loop.at("06:10")

        # Only the stop itself, which Home Assistant had not taken over yet.
        assert [call[1] for call in ha.calls] == ["turn_off"]
        loop.at("08:00")
        assert [call[1] for call in ha.calls] == ["turn_off"]

    def test_the_next_window_asks_again_only_after_the_release(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        unreachable_loop.at("06:00")
        unreachable_loop.at("06:05", ticks=0)
        unreachable_loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")
        unreachable_loop.at("08:00")
        unreachable_loop.finish_tasks()

        unreachable_loop.at("08:10")
        assert unreachable_loop.open_tasks() == []  # the finished off task is not created again

        unreachable_loop.at("06:00", day=1)
        assert unreachable_loop.open_tasks() == []
        assert unreachable_loop.commands == ["turn_on", "turn_off"]

        unreachable_loop.lift()
        unreachable_loop.at("06:10", day=1)
        assert unreachable_loop.open_tasks() == ["Manual: turn on Device mq"]
        assert unreachable_loop.commands == ["turn_on", "turn_off", "turn_on"]

    def test_a_stop_that_succeeded_does_not_hide_the_next_failure(self, repo, monkeypatch):
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        ha = FakeHaClient(fail=True)
        loop = Loop(repo, monkeypatch, ha=ha)
        loop.at("06:00")
        ha.fail = False
        loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")
        loop.lift()
        ha.fail = True

        loop.at("06:10")
        loop.finish_tasks()
        loop.at("06:20")
        assert loop.open_tasks() == []  # the finished on task is not created again

        loop.at("08:00")
        assert loop.open_tasks() == ["Manual: turn off Device mq"]
        assert loop.commands == ["turn_on", "turn_off", "turn_on", "turn_off"]


class TestTheEmergencyTaskOutlivesTheAutomation:
    @pytest.mark.parametrize("protocol", ["mqtt", "home_assistant", "manual"])
    def test_a_later_window_neither_closes_nor_contradicts_it(self, repo, monkeypatch, protocol):
        _add(repo, _device("mq", protocol, state="off"))
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        loop = Loop(repo, monkeypatch, ha=FakeHaClient(fail=True))
        loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")

        loop.at("06:00")

        assert loop.open_tasks() == ["Manual: turn off Device mq"]
        assert loop.commands == ["turn_off"]
        loop.finish_tasks()
        loop.at("06:10")
        assert loop.open_tasks() == []  # completing the task does not lift the stop
        loop.lift()
        loop.at("06:20")
        assert loop.open_tasks() == ["Manual: turn on Device mq"]

    def test_it_takes_the_place_of_an_ordinary_off_task(self, unreachable_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        unreachable_loop.at("06:00")
        unreachable_loop.at("08:00")
        unreachable_loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")

        unreachable_loop.at("06:00", day=1)

        assert unreachable_loop.open_tasks() == ["Manual: turn off Device mq"]

    def test_the_stop_reaches_home_assistant_once_it_is_back(self, repo, monkeypatch):
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        ha = FakeHaClient(fail=True)
        loop = Loop(repo, monkeypatch, ha=ha)
        loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")
        ha.fail = False

        loop.at("06:00", day=1)  # after the stop: a confirmation from before it counts for nothing

        assert [call[1] for call in ha.calls] == ["turn_off"]
        assert loop.open_tasks() == []

    @pytest.mark.parametrize("fail", [True, False])
    def test_the_users_own_command_closes_it(self, repo, monkeypatch, fail):
        _add(repo, _device("mq", "home_assistant", state="off"))
        ha = FakeHaClient(fail=True)
        loop = Loop(repo, monkeypatch, ha=ha)
        loop.service.emergency_stop("water_leak", "u1", tenant_key="t1")
        ha.fail = fail

        loop.service.send_command("mq", "turn_on", tenant_key="t1", user="u1", confirm_locked=True)

        assert loop.open_tasks() == (["Manual: turn on Device mq"] if fail else [])

    def test_a_forced_on_fan_keeps_its_task_too(self, repo, monkeypatch):
        fan = _device("mq", "mqtt", kind=ActuatorType.EXHAUST_FAN, state="on", min_value=0, max_value=100)
        _add(repo, fan)
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        loop = Loop(repo, monkeypatch)
        loop.service.emergency_stop("co2_leak", "u1", tenant_key="t1")

        loop.at("12:00")

        assert loop.open_tasks() == ["Manual: turn on Device mq (100.0)"]


def test_a_rule_past_its_off_threshold_does_not_contradict_a_firing_one(unreachable_loop, repo):
    firing = _rule(1.5, 1.2)
    past_off = _rule(1.9, 1.8).model_copy(update={"key": "r2"})
    repo.active_rules = [firing, past_off]

    unreachable_loop.at("06:00", vpd=1.6, ticks=10)

    assert unreachable_loop.commands == ["turn_on"]


def test_two_firing_rules_of_equal_priority_that_contradict_each_other_mean_off(unreachable_loop, repo):
    off = _rule(1.4, 1.1).model_copy(update={"key": "r2", "action": RuleAction(command=ActionCommand.TURN_OFF)})
    repo.active_rules = [_rule(1.5, 1.2), off]

    unreachable_loop.at("06:00", vpd=1.6, ticks=10)

    assert "turn_on" not in unreachable_loop.commands


#: One timeline for every combination: ``(day, clock, vpd)``. The window is 06:00-08:00, the rule switches on
#: above 1.5 and off below 1.2; 1.3 lies inside its band.
_TIMELINE = [
    (0, "05:00", 1.3),
    (0, "06:00", 1.3),
    (0, "06:30", 1.7),
    (0, "07:00", 1.0),
    (0, "07:30", 1.3),
    (0, "08:00", 1.3),
    (0, "09:00", 1.7),
    (0, "10:00", 1.3),
    (0, "11:00", 1.0),
    (1, "06:00", 1.3),
    (1, "08:00", 1.3),
]


#: Reached only from 07:00 to 08:00, or only at the moment of the stop: a second outage follows either way.
_TWO_OUTAGES = ["home_assistant_between", "home_assistant_for_the_stop"]


def _wanted(inputs: str, clock: str, vpd: float, before: str, holding: bool) -> str:
    """What the automation wants, written down independently of the engine (REQ-018 §1, scenario 3).

    ``holding``: the rule fired and its off threshold was not reached since; ``before``: what the device was
    last asked for. Inside its band, the rule keeps the "on" of a device; it does not switch it on anew.
    """
    window = "on" if "06:00" <= clock < "08:00" else "off"
    if inputs == "schedule":
        return window
    if vpd > 1.5 or holding and before == "on":
        return "on"
    if inputs == "both":
        return window
    return "off" if vpd < 1.2 else before


#: ``(stop at step, lifted so many steps later)``; ``None``: no stop, or never lifted.
_STOPS = [(None, None), *((at, lift) for at in range(len(_TIMELINE)) for lift in (None, 0, 2))]


@pytest.mark.parametrize("stop_at,lift_after", _STOPS)
@pytest.mark.parametrize("tasks", ["left_open", "completed"])
@pytest.mark.parametrize("inputs", ["schedule", "rule", "both"])
@pytest.mark.parametrize(
    "device", ["mqtt", "home_assistant_down", "home_assistant_back", "home_assistant_up", "manual", *_TWO_OUTAGES]
)
def test_the_loop_over_every_combination(repo, monkeypatch, device, inputs, tasks, stop_at, lift_after):
    """At every tick: at most one open task, in the wanted direction; no event without a change; while a stop is
    active, nothing but its own "off"."""
    _add(repo, _device("mq", "home_assistant" if device.startswith("home_assistant") else device, state="off"))
    repo.active_schedules = [] if inputs == "rule" else [_windows(("06:00", "08:00"))]
    repo.active_rules = [] if inputs == "schedule" else [_rule(1.5, 1.2)]
    ha = FakeHaClient(fail=device != "home_assistant_up")
    loop = Loop(repo, monkeypatch, ha=ha)
    wanted, holding, active = "off", False, False

    def tick(where: str, vpd: float, *, may_change: bool) -> None:
        events = len(repo.events)
        loop.run(1, vpd=vpd)
        open_tasks = loop.open_tasks()
        assert len(open_tasks) <= 1, (where, open_tasks)
        new = loop.commands[events:]
        assert len(new) <= int(may_change), (where, new)
        assert not (active and "turn_on" in new), (where, new)
        # A device nobody ever asked for anything has no task; otherwise the task asks for what is wanted.
        assert all(f"turn {wanted}" in task for task in open_tasks), (where, wanted, open_tasks)
        if "turn_on" in loop.commands or wanted == "on":
            assert loop.commands[-1] == f"turn_{wanted}", (where, loop.commands)

    def decide(clock: str, vpd: float) -> bool:
        """Update ``wanted``; whether it changed."""
        nonlocal wanted
        before, wanted = wanted, "off" if active else _wanted(inputs, clock, vpd, wanted, holding)
        return wanted != before

    for step, (day, clock, vpd) in enumerate(_TIMELINE):
        where = f"step {step} ({clock}, vpd {vpd})"
        holding = vpd > 1.5 or holding and vpd > 1.2
        loop.at(clock, ticks=0, day=day)
        failed_before = ha.fail
        if device == "home_assistant_back":
            ha.fail = step < 5
        elif device == "home_assistant_between":
            ha.fail = not 3 <= step <= 5
        comes_back = failed_before and not ha.fail

        if stop_at is not None and lift_after == step - stop_at and lift_after > 0:
            loop.lift()
            active = False
        tick(where, vpd, may_change=decide(clock, vpd) or comes_back)
        tick(where, vpd, may_change=False)
        if step == stop_at:
            failing, ha.fail = ha.fail, ha.fail and device != "home_assistant_for_the_stop"
            loop.stop()
            ha.fail = failing
            wanted, active = "off", True
            tick(where, vpd, may_change=False)
            if lift_after == 0:
                loop.lift()
                active = False
                tick(where, vpd, may_change=decide(clock, vpd))
                tick(where, vpd, may_change=False)
        if tasks == "completed":
            loop.finish_tasks()
            tick(where, vpd, may_change=False)


class TestTheRuleHoldsUntilItsOffThreshold:
    """Then the schedule applies again (REQ-018 §1, scenario 3) — without switching to and fro every 30 s."""

    @pytest.fixture(params=["mqtt", "home_assistant", "reachable", "manual"])
    def any_loop(self, request, repo, monkeypatch) -> Loop:
        protocol = "home_assistant" if request.param == "reachable" else request.param
        _add(repo, _device("mq", protocol, state="off"))
        return Loop(repo, monkeypatch, ha=FakeHaClient(fail=request.param != "reachable"))

    @pytest.mark.parametrize("safety", [True, False])
    def test_past_the_off_threshold_an_open_window_applies_and_nothing_alternates(self, any_loop, repo, safety):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        repo.active_rules = [_rule(1.5, 1.2, safety=safety)]

        any_loop.at("06:00", vpd=1.0, ticks=10)

        assert any_loop.commands == ["turn_on"]

    def test_a_closed_window_applies_only_past_the_off_threshold(self, any_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        repo.active_rules = [_rule(1.5, 1.2)]

        any_loop.at("09:00", vpd=1.6)
        any_loop.at("10:00", vpd=1.3, ticks=10)
        assert any_loop.commands == ["turn_on"]

        any_loop.at("11:00", vpd=1.1, ticks=10)
        any_loop.at("12:00", vpd=1.3, ticks=10)
        assert any_loop.commands == ["turn_on", "turn_off"]

    def test_a_rule_that_fired_while_the_window_was_open_holds_after_its_end(self, any_loop, repo):
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        repo.active_rules = [_rule(1.5, 1.2)]

        any_loop.at("07:00", vpd=1.6)
        any_loop.at("08:00", vpd=1.3)

        assert any_loop.commands == ["turn_on"]

    def test_a_switch_off_rule_keeps_the_device_off_until_its_threshold(self, any_loop, repo):
        """ "Soil too wet: valve off." It used to switch off when its condition did **not** hold."""
        repo.active_schedules = [_windows(("06:00", "12:00"))]
        repo.active_rules = [_rule(1.5, 1.2).model_copy(update={"action": RuleAction(command=ActionCommand.TURN_OFF)})]

        for clock, reading in (("06:00", 1.0), ("07:00", 1.6), ("08:00", 1.3), ("09:00", 1.1)):
            any_loop.at(clock, vpd=reading, ticks=10)

        assert any_loop.commands == ["turn_on", "turn_off", "turn_on"]

    def test_the_level_of_the_rule_holds_inside_the_band(self, repo, monkeypatch):
        """Scenario 3 as written: 50 % by schedule, 100 % above 30 °C, 50 % again only below 27 °C."""
        fan = _device("mq", "home_assistant", kind=ActuatorType.EXHAUST_FAN, state="off", min_value=0, max_value=100)
        _add(repo, fan)
        repo.active_schedules = [_windows(("06:00", "23:59"), value=50.0)]
        full = RuleAction(command=ActionCommand.SET_VALUE, value=100.0)
        repo.active_rules = [_rule(30, 27, safety=True).model_copy(update={"action": full})]
        loop = Loop(repo, monkeypatch, ha=FakeHaClient())

        for clock, reading in (("06:00", 25.0), ("07:00", 31.0), ("08:00", 28.0), ("09:00", 26.0)):
            loop.at(clock, vpd=reading, ticks=5)

        assert [event.value for event in repo.events] == [50.0, 100.0, 50.0]


class TestHomeAssistantComesBackInsideTheBand:
    @pytest.mark.parametrize(
        "readings,expected",
        [
            ((1.6, 1.3), ["turn_on"]),
            ((1.6, 1.1, 1.3), ["turn_off"]),
        ],
    )
    def test_the_last_command_of_the_rule_is_sent(self, repo, monkeypatch, readings, expected):
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_rules = [_rule(1.5, 1.2)]
        ha = FakeHaClient(fail=True)
        loop = Loop(repo, monkeypatch, ha=ha)
        for vpd in readings:
            loop.at("06:00", vpd=vpd)
        ha.fail = False

        loop.at("06:10", vpd=readings[-1])

        assert [call[1] for call in ha.calls] == expected

    @pytest.mark.parametrize("change,expected", [("no_reading", ["turn_off"]), ("rule_gone", [])])
    def test_the_on_is_not_sent_without_a_reading_or_the_rule(self, repo, monkeypatch, change, expected):
        """Without a reading the pump goes to its safe side: somebody may have switched it on by hand (#3471)."""
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_rules = [_rule(1.5, 1.2)]
        ha = FakeHaClient(fail=True)
        loop = Loop(repo, monkeypatch, ha=ha)
        loop.at("06:00", vpd=1.6)
        ha.fail = False
        if change == "rule_gone":
            repo.active_rules = []

        loop.at("06:10", vpd=None if change == "no_reading" else 1.3)

        assert [call[1] for call in ha.calls] == expected


@pytest.mark.parametrize("value", [100.0, 0.0])
@pytest.mark.parametrize("protocol", ["mqtt", "home_assistant"])
def test_a_clamped_or_zero_value_is_recognised_as_the_same_command(repo, monkeypatch, protocol, value):
    _add(repo, _device("mq", protocol, state="on", min_value=0.0, max_value=80.0))
    repo.active_schedules = [_windows(("06:00", "08:00"), value=value)]
    loop = Loop(repo, monkeypatch, ha=FakeHaClient())

    loop.at("06:00")

    assert [event.value for event in repo.events] == [min(value, 80.0)]


class TestHomeAssistantComesBack:
    def _loop(self, repo, monkeypatch) -> tuple[Loop, FakeHaClient]:
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_schedules = [_windows(("06:00", "08:00"))]
        ha = FakeHaClient(fail=True)
        return Loop(repo, monkeypatch, ha=ha), ha

    def test_it_gets_the_pending_on(self, repo, monkeypatch):
        loop, ha = self._loop(repo, monkeypatch)
        loop.at("06:00")
        ha.fail = False

        loop.at("06:10")

        assert [call[1] for call in ha.calls] == ["turn_on"]
        assert [event.success for event in repo.events] == [False, True]
        assert repo.actuators["mq"].current_state == "on"

    def test_it_gets_the_pending_off_of_a_device_switched_on_by_hand(self, repo, monkeypatch):
        loop, ha = self._loop(repo, monkeypatch)
        loop.at("06:00")
        loop.at("08:00")
        ha.fail = False

        loop.at("08:10")

        assert [call[1] for call in ha.calls] == ["turn_off"]
        assert loop.commands == ["turn_on", "turn_off", "turn_off"]


@pytest.mark.parametrize("protocol", ["home_assistant", "mqtt", "manual"])
def test_a_second_emergency_stop_does_not_duplicate_an_open_task(repo, protocol):
    # Same name on purpose: an open task belongs to its actuator, not to a name.
    _add(repo, _device("p1", protocol), _device("p2", protocol).model_copy(update={"name": "Device p1"}))
    tasks = FakeTaskRepo()
    service = _service(repo, ha=FakeHaClient(fail=True), task_repo=tasks)
    service.emergency_stop("water_leak", "u1", tenant_key="t1")

    result = service.emergency_stop("water_leak", "u1", tenant_key="t1")

    assert result["task_created"] == ["p1", "p2"]
    assert [task.entity_key for task in tasks.tasks] == ["p1", "p2"]


class TestEmergencyStopStorageErrors:
    def _broken(self, repo, method: str) -> None:
        def broken(*args, **kwargs):
            raise RuntimeError("arango down")

        setattr(repo, method, broken)

    @pytest.mark.parametrize("method", ["update_actuator", "create_event"])
    def test_a_switched_device_is_stopped_although_it_could_not_be_recorded(self, repo, method):
        _add(repo, _device("ha", "home_assistant"))
        self._broken(repo, method)

        result = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo()).emergency_stop(
            "water_leak", "u1", tenant_key="t1"
        )

        assert (result["stopped"], result["failed"]) == (["ha"], [])

    @pytest.mark.parametrize("method", ["update_actuator", "create_event"])
    def test_a_stored_task_is_named_although_the_event_could_not_be_recorded(self, repo, method):
        _add(repo, _device("mq", "mqtt"))
        self._broken(repo, method)

        result = _service(repo, task_repo=FakeTaskRepo()).emergency_stop("water_leak", "u1", tenant_key="t1")

        assert (result["failed"], result["task_created"]) == (["mq"], ["mq"])

    def test_a_dispatch_that_breaks_before_the_command_is_failed(self, repo, monkeypatch):
        _add(repo, _device("p1", "home_assistant"), _device("p2", "home_assistant"))
        service = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo())
        original = service._dispatch_home_assistant

        def breaks_for_p1(actuator, command, value):
            if actuator.key == "p1":
                raise RuntimeError("grant lookup failed")
            return original(actuator, command, value)

        monkeypatch.setattr(service, "_dispatch_home_assistant", breaks_for_p1)

        result = service.emergency_stop("water_leak", "u1", tenant_key="t1")

        assert (result["stopped"], result["failed"], result["task_created"]) == (["p2"], ["p1"], [])


def test_the_fire_alarm_switches_a_generic_switch_off(repo):
    _add(repo, _device("sw", "home_assistant", kind=ActuatorType.GENERIC_SWITCH))

    result = _service(repo, ha=FakeHaClient(), task_repo=FakeTaskRepo()).emergency_stop(
        "fire_alarm", "u1", tenant_key="t1"
    )

    assert result["stopped"] == ["sw"]


def test_the_task_of_a_manual_device_says_to_report_the_switch_back(repo):
    _add(repo, _device("man", "manual"))
    tasks = FakeTaskRepo()
    service = _service(repo, task_repo=tasks)
    service.emergency_stop("water_leak", "u1", tenant_key="t1")
    assert "„Ausschalten“" in tasks.tasks[0].instruction_de
    assert "“Turn off”" in tasks.tasks[0].instruction

    service.send_command("man", "turn_off", tenant_key="t1")  # what the text tells the user to press

    assert repo.actuators["man"].current_state == "off"
    assert len(tasks.tasks) == 1


class TestClosedTenant:
    @pytest.mark.parametrize("fail_safe,calls", [(None, 0), ("on", 0), ("off", 1)])
    def test_a_generic_switch_is_only_switched_off_when_its_fail_safe_says_so(self, repo, fail_safe, calls):
        # The unknown load may be a fridge or an aquarium pump.
        device = _device("sw", "home_assistant", kind=ActuatorType.GENERIC_SWITCH, fail_safe_state=fail_safe)
        _add(repo, device)
        ha = FakeHaClient()

        _service(repo, ha=ha, task_repo=FakeTaskRepo()).drive_to_safe_state(device, {})

        assert len(ha.calls) == calls

    def test_an_mqtt_device_gets_one_failed_event_and_no_task(self, repo):
        _add(repo, _device("mq", "mqtt", kind=ActuatorType.IRRIGATION_VALVE))
        tasks = FakeTaskRepo()
        service = _service(repo, task_repo=tasks)

        for _ in range(3):
            service.drive_to_safe_state(repo.actuators["mq"], {})

        assert [(event.command, event.success) for event in repo.events] == [("turn_off", False)]
        assert repo.actuators["mq"].current_state == "on"
        assert tasks.tasks == []

    def test_a_firing_safety_rule_is_recorded_once(self, repo):
        _add(repo, _device("mq", "mqtt", kind=ActuatorType.COOLER, state="off"))
        repo.active_rules = [_overheat_cooler_rule()]
        service = _service(repo, task_repo=FakeTaskRepo())

        for _ in range(3):
            service.drive_to_safe_state(repo.actuators["mq"], {"temperature": 38.0})

        assert [(event.command, event.success) for event in repo.events] == [("turn_on", False)]

    def test_a_safety_rule_is_retried_until_home_assistant_is_back(self, repo):
        _add(repo, _device("mq", "home_assistant", kind=ActuatorType.COOLER, state="off"))
        repo.active_rules = [_overheat_cooler_rule()]
        ha = FakeHaClient(fail=True)
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        for _ in range(3):
            service.drive_to_safe_state(repo.actuators["mq"], {"temperature": 38.0})
        ha.fail = False

        service.drive_to_safe_state(repo.actuators["mq"], {"temperature": 38.0})

        assert [event.success for event in repo.events] == [False, True]


def test_a_manual_command_whose_task_could_not_be_stored_is_not_a_success(repo):
    _add(repo, _device("man", "manual", state="off"))

    event = _service(repo, task_repo=RejectingTaskRepo()).send_command("man", "turn_on", tenant_key="t1")

    assert event.success is False
    assert repo.actuators["man"].current_state == "off"


def test_a_manual_command_outside_an_emergency_carries_the_target_state(repo):
    """Unchanged: the task is the command, and the loop creates one task per switch."""
    _add(repo, _device("man", "manual", state="off"))

    event = _service(repo, task_repo=FakeTaskRepo()).send_command("man", "turn_on", tenant_key="t1")

    assert event.success is True
    assert repo.actuators["man"].current_state == "on"
