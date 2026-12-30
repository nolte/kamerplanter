"""REQ-018 v1.5 (#3463): a command counts as done only when it reached the device's system.

* An emergency stop lists every device it did not reach in ``failed`` — an
  unreachable Home Assistant, MQTT (no broker client), a manual actuator, a refused
  value — and names in ``task_created`` those a manual task exists for.
* An MQTT command fails, keeps the stored state and creates a fallback task; the
  30-second control loop does not repeat it on every tick.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.common.enums import ActuatorType, ControlEventSource, ScheduleType
from app.domain.models.actuator import Actuator, ControlSchedule, ManualOverride, ScheduleEntry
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


def _always_on(value: float | None = None) -> ControlSchedule:
    entries = [
        ScheduleEntry(time_on="00:00", time_off="12:00", value=value),
        ScheduleEntry(time_on="12:00", time_off="00:00", value=value),
    ]
    return ControlSchedule(
        tenant_key="t1", actuator_key="mq", name="on", schedule_type=ScheduleType.DAILY, entries=entries
    )


class TestTheLoopDoesNotRepeatAnMqttCommandEveryTick:
    def _tick(self, service, repo, count: int = 1, readings: dict[str, float] | None = None):
        return [service.evaluate_actuator(repo.actuators["mq"], readings or {}) for _ in range(count)]

    def test_a_schedule_leaves_one_event_and_one_task(self, repo):
        _add(repo, _device("mq", "mqtt", state="off"))
        repo.active_schedules = [_always_on()]
        tasks = FakeTaskRepo()

        events = self._tick(_service(repo, task_repo=tasks), repo, count=5)

        assert [event is not None for event in events] == [True, False, False, False, False]
        assert (len(repo.events), len(tasks.tasks)) == (1, 1)

    def test_a_numeric_value_above_the_envelope_is_recognised_as_the_same_command(self, repo):
        _add(repo, _device("mq", "mqtt", state="off", min_value=0.0, max_value=80.0))
        repo.active_schedules = [_always_on(value=100.0)]

        self._tick(_service(repo, task_repo=FakeTaskRepo()), repo, count=3)

        assert [event.value for event in repo.events] == [80.0]

    def test_it_is_repeated_after_a_day(self, repo, monkeypatch):
        _add(repo, _device("mq", "mqtt", state="off"))
        repo.active_schedules = [_always_on()]
        service = _service(repo, task_repo=FakeTaskRepo())
        self._tick(service, repo)

        later = datetime.now(UTC) + timedelta(hours=24)
        monkeypatch.setattr(service, "_now", lambda: later)
        self._tick(service, repo, count=2)

        assert len(repo.events) == 2

    def test_an_override_is_not_repeated_after_its_first_attempt(self, repo):
        _add(repo, _device("mq", "mqtt", state="off"))
        tasks = FakeTaskRepo()
        service = _service(repo, task_repo=tasks)
        now = datetime.now(UTC)
        override = ManualOverride(
            started_at=now, expires_at=now + timedelta(hours=1), override_state="on", created_by="u1"
        )
        service.set_override("mq", override, "u1", tenant_key="t1")
        repo.active_override = override

        self._tick(service, repo, count=3)

        assert (len(repo.events), len(tasks.tasks)) == (1, 1)

    def test_a_different_command_is_still_attempted(self, repo):
        _add(repo, _device("mq", "mqtt", state="on"))
        service = _service(repo, task_repo=FakeTaskRepo())
        service.send_command("mq", "turn_on", tenant_key="t1")
        repo.active_schedules = [
            ControlSchedule(name="never", entries=[ScheduleEntry(time_on="00:00", time_off="00:00")])
        ]

        self._tick(service, repo, count=2)

        assert [event.command for event in repo.events] == ["turn_on", "turn_off"]

    def test_home_assistant_is_still_retried_on_every_tick(self, repo):
        """A Home Assistant that comes back must get the command; only MQTT has nothing to come back."""
        _add(repo, _device("mq", "home_assistant", state="off"))
        repo.active_schedules = [_always_on()]
        ha = FakeHaClient(fail=True)
        service = _service(repo, ha=ha, task_repo=FakeTaskRepo())
        self._tick(service, repo, count=2)

        ha.fail = False
        self._tick(service, repo)

        assert repo.actuators["mq"].current_state == "on"


class TestClosedTenant:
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
