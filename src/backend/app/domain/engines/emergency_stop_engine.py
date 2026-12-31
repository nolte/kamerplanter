"""REQ-018 §1 — what an active emergency stop asks of a device, and what the automation may still do (#3471).

Pure domain logic. The demand follows the device **type**, not a stored device list: a device added
while a stop is active is locked at once.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum

from app.common.enums import ActuatorType, ControlEventSource, EmergencyStopScenario
from app.domain.engines.actuator_control_engine import target_state
from app.domain.models.actuator import ControlEvent

#: ``ControlEvent.notes`` of an emergency stop.
EMERGENCY_NOTE = "Emergency stop"


class StopDemand(StrEnum):
    """What an active stop asks of a device."""

    OFF = "off"
    ON = "on"
    HOLD = "hold"  # locked, but not moved


class StopProgress(StrEnum):
    """How far a stop got with one device."""

    DONE = "done"  # the device's system confirmed the demand, and nothing contradicts it since
    OPEN = "open"  # not confirmed: send it again, and tell nobody the device is off
    OVERRULED = "overruled"  # a person switched the device against the stop afterwards


_OFF, _ON, _HOLD = StopDemand.OFF, StopDemand.ON, StopDemand.HOLD

#: The predefined scenarios. A type that is not named (the air pump in a water leak: it supplies the roots)
#: is not touched and not locked.
SCENARIOS: dict[EmergencyStopScenario, dict[ActuatorType, StopDemand]] = {
    EmergencyStopScenario.WATER_LEAK: {
        ActuatorType.PUMP: _OFF,
        ActuatorType.IRRIGATION_VALVE: _OFF,
        ActuatorType.DOSING_PUMP: _OFF,
        ActuatorType.CHILLER: _OFF,
    },
    EmergencyStopScenario.CO2_LEAK: {
        ActuatorType.CO2_DOSER: _OFF,
        ActuatorType.EXHAUST_FAN: _ON,
    },
    # Everything that draws power is off; the motorised types would move and are held where they are.
    EmergencyStopScenario.FIRE_ALARM: {
        kind: _HOLD if kind in (ActuatorType.ROOF_VENT, ActuatorType.SHADE_SCREEN, ActuatorType.ENERGY_SCREEN) else _OFF
        for kind in ActuatorType
    },
}

#: Strictest first. "Off" beats "on": in a fire, the exhaust fan of a CO₂ leak would feed the flames.
_STRICTEST_FIRST = (_OFF, _HOLD, _ON)


def types_with(demand: StopDemand) -> frozenset[str]:
    """Every device type some scenario puts under *demand*."""
    return frozenset(kind.value for kinds in SCENARIOS.values() for kind, asked in kinds.items() if asked == demand)


def demand_on(actuator_type: str, scenarios: Iterable[str]) -> StopDemand | None:
    """The strictest demand of the active *scenarios* on a device of this type; ``None``: not locked."""
    kind = ActuatorType(actuator_type)
    asked = {SCENARIOS[EmergencyStopScenario(scenario)].get(kind) for scenario in scenarios}
    return next((demand for demand in _STRICTEST_FIRST if demand in asked), None)


def automation_may_switch(demand: StopDemand | None, state: str, source: ControlEventSource) -> bool:
    """Whether the automation may drive a device to *state*: only a safety rule, and only off what must be off."""
    if demand is None:
        return True
    return demand == StopDemand.OFF and state == "off" and source == ControlEventSource.SAFETY


def person_needs_to_confirm(demand: StopDemand | None, state: str, value: float | None) -> bool:
    """Whether a person's command contradicts the stop. A numeric level for a device forced on may lower it."""
    return demand is not None and (demand.value != state or value is not None and state == "on")


def stop_progress(
    demand: StopDemand, state: str | None, events: Iterable[ControlEvent], since: datetime
) -> StopProgress:
    """Whether the device did what the stop asks: only a confirmation given *since* the stop proves it.

    The stored state proves nothing by itself: the device may have been switched by hand, or be new. In doubt it
    is ``OPEN``. ``events``: newest first; ``since``: when the newest stop on this device was triggered.
    """
    for event in events:
        if event.timestamp is None or event.timestamp < since:
            break
        by_person = event.triggered_by_user is not None and event.notes != EMERGENCY_NOTE
        asked = target_state(event.command, event.value)
        if by_person and asked != demand.value:
            # Without the confirmation the person knew of no stop: it overtook the command, and still has to win.
            return StopProgress.OVERRULED if event.confirmed_against_stop else StopProgress.OPEN
        if event.success:
            # A stored state that disagrees means that one of the two writes, or a later event, was lost.
            confirmed = event.new_state == demand.value == (state or "off")
            return StopProgress.DONE if confirmed else StopProgress.OPEN
        # Not confirmed. Only the failed attempt of a safety rule in the direction of the stop says nothing new.
        if by_person or event.notes == EMERGENCY_NOTE or asked != demand.value:
            return StopProgress.OPEN
    return StopProgress.OPEN
