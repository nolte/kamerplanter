"""REQ-018 Environment-control engines.

:class:`ControlEngine` is the priority-and-hysteresis core: given an actuator,
its active rules/schedules/override and the latest sensor readings it decides the
single winning desired state. The priority ladder is
``manual override > safety rule > sensor rule > schedule`` (REQ-018 §1); sensor
rules apply hysteresis (separate on/off thresholds plus minimum on/off dwell
time) so the actuator never oscillates.

:class:`HomeAssistantCommandMapper` translates a Kamerplanter command into a
concrete HA ``(domain, service, data)`` service call.

:class:`PhaseTransitionHandler` derives gradual actuator transitions (e.g. an
18h -> 12h photoperiod ramp over N days) from a phase control profile.

Pure domain logic — no I/O, no DB, no HTTP — so it is exhaustively unit-testable
(REQ-018 §6 scenarios 1-10). Source code is English (NFR-003).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from app.common.enums import ActionCommand, ActuatorType, ConditionOperator, ControlEventSource
from app.domain.models.actuator import (
    Actuator,
    ControlRule,
    ControlSchedule,
    ManualOverride,
    RuleCondition,
)

# Priority levels — higher wins. A regular/safety rule's own ``priority``
# (1..100) is added on top so ties inside a band resolve deterministically.
PRIORITY_MANUAL_OVERRIDE = 1000
PRIORITY_SAFETY_RULE = 900
PRIORITY_RULE = 500
PRIORITY_SCHEDULE = 100

#: What becomes of a device a rule holds **on** when the rule's reading is missing: the fail-safe states of
#: REQ-018 §1, and the air pump, which supplies the roots with oxygen. ``None`` keeps the last state and leaves
#: the device to its schedule. Every other type goes off.
_FAIL_SAFE_WITHOUT_READING: dict[ActuatorType, str | None] = {
    ActuatorType.EXHAUST_FAN: "on",
    ActuatorType.CHILLER: "on",
    ActuatorType.AIR_PUMP: "on",
    ActuatorType.LIGHT: None,
}


def clamp_to_bounds(value: float | None, min_value: float | None, max_value: float | None) -> float | None:
    """Clamp a commanded/overridden value into the actuator's ``[min, max]`` envelope.

    Any value below ``min_value`` or above ``max_value`` is clamped to that bound
    rather than passed through, so a command (direct, rule, schedule, override or
    emergency) can never drive an actuator past its configured safe envelope
    (REQ-018 safety). ``None`` (a pure on/off command with no numeric value) and
    unbounded actuators (``min_value``/``max_value`` unset) are returned unchanged.

    SEC-002: a non-finite value (``NaN``/``+-inf``) would defeat the ``<``/``>``
    comparisons (both are ``False`` for ``NaN``), so it is never passed through — it
    is coerced to the nearest configured bound, or (when unbounded) rejected by
    returning ``None`` so nothing numeric reaches the device. The dispatch chokepoint
    additionally refuses non-finite input outright (fail-closed).
    """
    if value is None:
        return None
    if not math.isfinite(value):
        # Never let NaN/Infinity slip through the comparison-based clamp.
        if min_value is not None:
            return min_value
        if max_value is not None:
            return max_value
        return None
    if min_value is not None and value < min_value:
        return min_value
    if max_value is not None and value > max_value:
        return max_value
    return value


def target_state(command: str, value: float | None) -> str:
    """The state a command drives the device to: ``off`` for ``turn_off`` and for the value ``0``."""
    return "off" if command == ActionCommand.TURN_OFF.value or value == 0 else "on"


def derive_actuator_command(
    override_value: float | None,
    override_state: str | None,
) -> tuple[str, float | None, str]:
    """Derive the ``(command, value, state)`` for a value/state intent.

    Single source of truth shared by the immediate-apply path
    (:meth:`ActuatorService.set_override`) and the control-loop path
    (:meth:`ControlEngine._evaluate_override`) so they can never diverge
    (SEC-003). Precedence: an explicit numeric ``override_value`` wins, and a
    numeric ``0`` always means *off* (a physical device must not be turned on when
    the recorded value is ``0``). Otherwise fall back to ``override_state``.
    """
    if override_value is not None:
        if override_value == 0:
            return (ActionCommand.TURN_OFF.value, None, "off")
        return (ActionCommand.SET_VALUE.value, override_value, "on")
    if override_state == "off":
        return (ActionCommand.TURN_OFF.value, None, "off")
    return (ActionCommand.TURN_ON.value, None, "on")


@dataclass
class DesiredState:
    """The winning control decision for an actuator (or ``None`` = no change)."""

    command: str
    value: float | None
    state: str  # "on" | "off"
    source: ControlEventSource
    source_key: str | None
    priority: int
    sensor_reading: float | None = None


class ControlEngine:
    """Decides the desired state of an actuator from all active control inputs."""

    def evaluate_actuator_state(
        self,
        actuator: Actuator,
        active_rules: list[ControlRule],
        active_schedules: list[ControlSchedule],
        active_override: ManualOverride | None,
        sensor_readings: dict[str, float],
        now: datetime,
    ) -> DesiredState | None:
        """Return the highest-priority desired state, or ``None`` if unchanged.

        A rule holds its device from its on threshold to its off threshold; then the schedule applies
        again (REQ-018 §1, scenario 3). Inside the band that takes ``actuator.latched_rule_keys``: the
        reading alone does not tell whether the rule or the schedule switched the device.

        A missing reading does not end a hold: see :meth:`_without_reading`.
        """
        candidates: list[DesiredState] = []
        released: list[DesiredState] = []

        override_state = self._evaluate_override(active_override, now)
        if override_state is not None:
            candidates.append(override_state)

        for rule in active_rules:
            if not rule.is_active:
                continue
            band = PRIORITY_SAFETY_RULE if rule.is_safety_rule else PRIORITY_RULE
            if sensor_readings.get(rule.sensor_parameter) is None:
                result = self._without_reading(rule, actuator, now)
            else:
                result = self._evaluate_rule(rule, sensor_readings, actuator, now)
            if result is not None:
                result.priority = band + rule.priority
                (released if result.state != self._action_state(rule) else candidates).append(result)
                continue
            claim = self._claim(rule, sensor_readings, actuator)
            if claim is not None:
                claim.priority = band + rule.priority
                candidates.append(claim)

        for schedule in active_schedules:
            if not schedule.is_active:
                continue
            result = self._evaluate_schedule(schedule, now)
            if result is not None:
                result.priority = PRIORITY_SCHEDULE + schedule.priority
                candidates.append(result)

        # A rule past its off threshold no longer wants anything: the device goes off only when nobody
        # else claims it. As a claim of its own, that "off" alternated with an open schedule window (#3471).
        candidates = candidates or released
        if not candidates:
            return None

        winner = max(candidates, key=lambda c: (c.priority, c.state == "off"))

        if self._is_same_state(actuator, winner):
            return None
        return winner

    def winning_safety_state(
        self,
        actuator: Actuator,
        active_rules: list[ControlRule],
        sensor_readings: dict[str, float],
        now: datetime,
    ) -> DesiredState | None:
        """The highest-priority *firing* safety rule, without the same-state filter (REQ-056 SEC-003).

        For the safe-state path of a closed tenant: a safety rule that holds its device in
        the state it already is in still *fires*, and the caller must not then switch the
        device off. :meth:`is_same_state` tells whether a dispatch is needed at all.
        """
        candidates: list[DesiredState] = []
        for rule in active_rules:
            if not rule.is_active or not rule.is_safety_rule:
                continue
            result = self._evaluate_rule(rule, sensor_readings, actuator, now)
            if result is not None:
                result.priority = PRIORITY_SAFETY_RULE + rule.priority
                candidates.append(result)
        if not candidates:
            return None
        return max(candidates, key=lambda c: c.priority)

    def a_safety_rule_holds(
        self, actuator: Actuator, active_rules: list[ControlRule], sensor_readings: dict[str, float]
    ) -> bool:
        """Whether an active safety rule keeps *actuator* on right now (REQ-056 SEC-003).

        Rules are edge-triggered with hysteresis: once a safety rule switched its device on,
        :meth:`winning_safety_state` returns nothing while the reading stays inside the band.
        The device is then *held* by the rule — the safe-state path must not switch it off.
        """
        if (actuator.current_state or "off") == "off":
            return False
        for rule in active_rules:
            if not rule.is_active or not rule.is_safety_rule:
                continue
            if rule.action.command == ActionCommand.TURN_OFF or rule.action.value == 0:
                continue
            reading = sensor_readings.get(rule.sensor_parameter)
            if reading is not None and self._check_condition(rule.condition, reading, rule.hysteresis.off_threshold):
                return True
        return False

    def rule_still_backs(self, rule: ControlRule, state: str, sensor_readings: dict[str, float]) -> bool:
        """Whether *rule*, which asked for *state*, has no reason to change it: inside its band or beyond.

        Without a reading it backs only "off", the safe side.
        """
        reading = sensor_readings.get(rule.sensor_parameter)
        if not rule.is_active:
            return False
        if reading is None:
            return state == "off"
        if state == self._action_state(rule):
            return self._check_condition(rule.condition, reading, rule.hysteresis.off_threshold)
        return not self._check_condition(rule.condition, reading, rule.hysteresis.on_threshold)

    def latched_rules(
        self, active_rules: list[ControlRule], sensor_readings: dict[str, float], before: list[str]
    ) -> list[str]:
        """Keys of the rules that fired and have not reached their off threshold; no reading changes nothing."""
        latched: list[str] = []
        for rule in active_rules:
            reading = sensor_readings.get(rule.sensor_parameter)
            if not rule.is_active or rule.key is None:
                continue
            fired_before = rule.key in before
            if reading is None:
                stays = fired_before
            else:
                threshold = rule.hysteresis.off_threshold if fired_before else rule.hysteresis.on_threshold
                stays = self._check_condition(rule.condition, reading, threshold)
            if stays:
                latched.append(rule.key)
        return sorted(latched)

    def is_same_state(self, actuator: Actuator, desired: DesiredState) -> bool:
        """Whether *actuator* already is in *desired* (no dispatch needed)."""
        return self._is_same_state(actuator, desired)

    # ── Override ─────────────────────────────────────────────────────────

    def _evaluate_override(self, override: ManualOverride | None, now: datetime) -> DesiredState | None:
        if override is None or not override.is_active:
            return None
        if now >= override.expires_at:
            return None
        command, value, state = derive_actuator_command(override.override_value, override.override_state)
        return DesiredState(
            command=command,
            value=value,
            state=state,
            source=ControlEventSource.MANUAL,
            source_key=override.key,
            priority=PRIORITY_MANUAL_OVERRIDE,
        )

    # ── Rules ────────────────────────────────────────────────────────────

    def _evaluate_rule(
        self,
        rule: ControlRule,
        sensor_readings: dict[str, float],
        actuator: Actuator,
        now: datetime,
    ) -> DesiredState | None:
        reading = sensor_readings.get(rule.sensor_parameter)
        if reading is None:
            return None

        is_on = (actuator.current_state or "off") != "off"
        hysteresis = rule.hysteresis

        should_turn_on = self._check_condition(rule.condition, reading, hysteresis.on_threshold)
        should_turn_off = not self._check_condition(rule.condition, reading, hysteresis.off_threshold)

        # Minimum dwell time (debounce): honour min on/off duration before flipping.
        if actuator.last_state_change is not None:
            seconds_since = (now - actuator.last_state_change).total_seconds()
            if is_on and seconds_since < hysteresis.min_on_duration_seconds:
                return None
            if not is_on and seconds_since < hysteresis.min_off_duration_seconds:
                return None

        source = ControlEventSource.SAFETY if rule.is_safety_rule else ControlEventSource.RULE

        action_state = self._action_state(rule)
        if is_on != (action_state == "on") and should_turn_on:
            return DesiredState(
                command=rule.action.command.value,
                value=rule.action.value,
                state=action_state,
                source=source,
                source_key=rule.key,
                priority=0,
                sensor_reading=reading,
            )
        if is_on and action_state == "on" and should_turn_off:
            return DesiredState(
                command=ActionCommand.TURN_OFF.value,
                value=None,
                state="off",
                source=source,
                source_key=rule.key,
                priority=0,
                sensor_reading=reading,
            )
        return None

    def _without_reading(self, rule: ControlRule, actuator: Actuator, now: datetime) -> DesiredState | None:
        """What a rule that holds its device wants while its reading is missing (REQ-018 §1, #3471).

        One that holds the device **off** ("soil too wet") goes on holding it: too much water is worse than too
        little. One that holds it **on** cannot tell any more when to stop, so the device goes to its fail-safe
        state: "off" for most, which yields to an open schedule window like every release.
        """
        is_on = (actuator.current_state or "off") != "off"
        held = self._action_state(rule)
        if rule.key not in actuator.latched_rule_keys or is_on != (held == "on"):
            return None
        state: str | None = "off"
        if held == "on":
            state = actuator.fail_safe_state or _FAIL_SAFE_WITHOUT_READING.get(actuator.actuator_type, "off")
        if state not in ("on", "off"):
            return None
        if state != held and actuator.last_state_change is not None:
            running = (now - actuator.last_state_change).total_seconds()
            if running < rule.hysteresis.min_on_duration_seconds:
                return None
        command, value = (
            (rule.action.command.value, rule.action.value) if state == held else (ActionCommand.TURN_OFF.value, None)
        )
        return DesiredState(
            command=command,
            value=value,
            state=state,
            source=ControlEventSource.SAFETY if rule.is_safety_rule else ControlEventSource.RULE,
            source_key=rule.key,
            priority=0,
        )

    def _claim(self, rule: ControlRule, sensor_readings: dict[str, float], actuator: Actuator) -> DesiredState | None:
        """The claim of a rule on a device that already is in the state the rule asks for (#3463, #3471).

        ``_evaluate_rule`` is edge-triggered and says nothing then, so a lower priority — a schedule
        outside its window — won, and the next tick the rule switched the device back. The claim carries
        the rule's own level: a schedule that runs the fan at 50 % does not keep it there.
        """
        reading = sensor_readings.get(rule.sensor_parameter)
        state = self._action_state(rule)
        if reading is None or ("off" if (actuator.current_state or "off") == "off" else "on") != state:
            return None
        fires = self._check_condition(rule.condition, reading, rule.hysteresis.on_threshold)
        if not fires and rule.key not in actuator.latched_rule_keys:
            return None
        return DesiredState(
            command=rule.action.command.value,
            value=rule.action.value,
            state=state,
            source=ControlEventSource.SAFETY if rule.is_safety_rule else ControlEventSource.RULE,
            source_key=rule.key,
            priority=0,
            sensor_reading=reading,
        )

    @staticmethod
    def _action_state(rule: ControlRule) -> str:
        return target_state(rule.action.command.value, rule.action.value)

    def _check_condition(self, condition: RuleCondition, value: float, threshold: float) -> bool:
        op = condition.operator
        if op == ConditionOperator.GT:
            return value > threshold
        if op == ConditionOperator.LT:
            return value < threshold
        if op == ConditionOperator.GTE:
            return value >= threshold
        if op == ConditionOperator.LTE:
            return value <= threshold
        if op == ConditionOperator.BETWEEN:
            return (condition.range_min or 0) <= value <= (condition.range_max or 0)
        if op == ConditionOperator.OUTSIDE:
            return value < (condition.range_min or 0) or value > (condition.range_max or 0)
        return False

    # ── Schedules ────────────────────────────────────────────────────────

    def _evaluate_schedule(self, schedule: ControlSchedule, now: datetime) -> DesiredState | None:
        current_time = now.strftime("%H:%M")
        current_weekday = now.weekday()

        for entry in schedule.entries:
            if entry.days_of_week and current_weekday not in entry.days_of_week:
                continue
            if entry.time_on <= entry.time_off:
                active = entry.time_on <= current_time < entry.time_off
            else:  # midnight wrap (e.g. 06:00 -> 00:00)
                active = current_time >= entry.time_on or current_time < entry.time_off
            if active:
                return DesiredState(
                    command=ActionCommand.SET_VALUE.value if entry.value is not None else ActionCommand.TURN_ON.value,
                    value=entry.value,
                    state="on",
                    source=ControlEventSource.SCHEDULE,
                    source_key=schedule.key,
                    priority=0,
                )
        # No matching window -> the schedule wants the actuator off.
        return DesiredState(
            command=ActionCommand.TURN_OFF.value,
            value=None,
            state="off",
            source=ControlEventSource.SCHEDULE,
            source_key=schedule.key,
            priority=0,
        )

    def _is_same_state(self, actuator: Actuator, desired: DesiredState) -> bool:
        if (actuator.current_state or "off") != desired.state:
            return False
        return not (desired.value is not None and actuator.current_value != desired.value)

    def test_rule(
        self,
        rule: ControlRule,
        actuator: Actuator,
        sensor_readings: dict[str, float],
        now: datetime,
    ) -> dict:
        """Dry-run a rule against current readings (REQ-018 §6 scenario 10)."""
        reading = sensor_readings.get(rule.sensor_parameter)
        if reading is None:
            return {
                "would_trigger": False,
                "reason": "no_sensor_reading",
                "sensor_parameter": rule.sensor_parameter,
            }
        result = self._evaluate_rule(rule, sensor_readings, actuator, now)
        return {
            "would_trigger": result is not None,
            "command": result.command if result else None,
            "value": result.value if result else None,
            "current_sensor_value": reading,
            "on_threshold": rule.hysteresis.on_threshold,
            "off_threshold": rule.hysteresis.off_threshold,
            "sensor_parameter": rule.sensor_parameter,
        }


class HomeAssistantCommandMapper:
    """Translates a Kamerplanter command into an HA ``(domain, service, data)``.

    The service domain is the entity's own: Home Assistant answers ``fan.turn_off`` for
    ``switch.exhaust_fan`` with 200 and switches nothing (#3463). A domain without the service
    (``cover.turn_on``) is refused by Home Assistant, and the command fails visibly.
    """

    #: ``set_value`` service and data key per entity domain that takes a numeric level.
    _VALUE_SERVICES: dict[str, tuple[str, str]] = {
        "light": ("turn_on", "brightness_pct"),
        "fan": ("set_percentage", "percentage"),
        "climate": ("set_temperature", "temperature"),
        "humidifier": ("set_humidity", "humidity"),
    }
    #: On/off services of domains that do not call them ``turn_on`` / ``turn_off``.
    _ON_OFF_SERVICES: dict[str, tuple[str, str]] = {"valve": ("open_valve", "close_valve")}
    #: Domains whose entities are switched through another domain's service.
    _SERVICE_DOMAIN: dict[str, str] = {"group": "homeassistant"}
    #: Domain per device type for a stored entity id without one.
    _TYPE_DOMAIN: dict[str, str] = {
        "light": "light",
        "exhaust_fan": "fan",
        "circulation_fan": "fan",
        "heater": "climate",
        "humidifier": "humidifier",
    }

    def map_command(
        self,
        actuator_type: str,
        entity_id: str,
        command: str,
        value: float | None,
    ) -> tuple[str, str, dict]:
        """Return ``(domain, service, service_data)`` for an HA service call.

        A numeric level for an entity that only knows on and off becomes on, or off for ``0``.
        """
        prefix, dot, _ = entity_id.partition(".")
        domain = prefix if dot else self._TYPE_DOMAIN.get(actuator_type, "switch")
        data: dict = {"entity_id": entity_id}
        if command == ActionCommand.SET_VALUE.value and value is not None and domain in self._VALUE_SERVICES:
            service, data_key = self._VALUE_SERVICES[domain]
            return (domain, service, {**data, data_key: value})
        on, off = self._ON_OFF_SERVICES.get(domain, ("turn_on", "turn_off"))
        service = off if target_state(command, value) == "off" else on
        return (self._SERVICE_DOMAIN.get(domain, domain), service, data)


class PhaseTransitionHandler:
    """Derives gradual actuator transitions from a phase control profile."""

    def calculate_gradual_transition(
        self,
        current_value: float,
        target_value: float,
        transition_days: int,
        current_day: int,
    ) -> float:
        """Linearly interpolate a value for ``current_day`` of the transition."""
        if transition_days <= 0 or current_day >= transition_days:
            return target_value
        progress = current_day / transition_days
        return round(current_value + (target_value - current_value) * progress, 2)
