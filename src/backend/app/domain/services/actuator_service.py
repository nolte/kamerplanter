"""REQ-018 Environment-control service.

Owns the actuator lifecycle, control schedules/rules, manual overrides, the
immutable control-event log and the phase control profiles. It drives the
:class:`ControlEngine` (priority + hysteresis) and dispatches the winning command
to the physical device over Home Assistant or a manual-task fallback. MQTT has no
broker client yet, so an MQTT command always takes the fallback (#3463).

Graceful degradation (REQ-018 §6 scenarios 6/7/12): when the command does not
reach the device's system or the actuator is manual, no exception bubbles up —
instead a maintenance task (REQ-006) is created and a ``fallback_task`` control
event is logged. An actuator that was not reached is flagged offline and keeps
its previous state.

Emergency stop (REQ-018 §1, #3471): an active stop locks its devices for the automation until a
person lifts it. Every automatic command goes through :meth:`ActuatorService._dispatch_automatic`,
which asks for the active stops right before the command and once more after it.

Every read/write is tenant-scoped: actuator ownership is verified against
``tenant_key`` before any child (schedule/rule/override/event) is touched,
preventing cross-tenant leakage (SEC-B4).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal

import structlog

from app.common.async_bridge import run_async
from app.common.enums import (
    ActuatorProtocol,
    ControlEventSource,
    EmergencyStopScenario,
    TaskCategory,
    TaskPriority,
    TaskStatus,
)
from app.common.exceptions import (
    ActuatorLockedError,
    EmergencyStopInProgressError,
    NotFoundError,
    ValidationError,
    WriteConflictError,
)
from app.common.log_privacy import loggable_error
from app.common.stored_documents import owned_or_conflict
from app.common.tenant_guard import require_owned_document, verify_tenant_ownership
from app.data_access.arango.actuator_repository import ArangoActuatorRepository
from app.domain.engines.actuator_control_engine import (
    ControlEngine,
    DesiredState,
    HomeAssistantCommandMapper,
    clamp_to_bounds,
    derive_actuator_command,
    target_state,
)
from app.domain.engines.control_profile_targets import (
    AppliedControlProfile,
    ControlProfileProblem,
    ControlProfileProblemCode,
    with_phase_targets,
    with_stored_targets,
    without_targets,
)
from app.domain.engines.emergency_stop_engine import (
    EMERGENCY_NOTE,
    StopDemand,
    StopProgress,
    automation_may_switch,
    demand_on,
    person_needs_to_confirm,
    stop_progress,
    types_with,
)
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.models.actuator import (
    CONTROL_TARGET_FIELDS,
    GARDEN_TARGET_NAMES,
    Actuator,
    ControlEvent,
    ControlRule,
    ControlSchedule,
    EmergencyStop,
    ManualOverride,
    PhaseControlProfile,
)
from app.domain.models.task import ACTUATOR_EMERGENCY_SOURCES, ACTUATOR_FALLBACK_SOURCE, Task
from app.domain.services.ha_entity_grant_service import (
    DenyAllHaEntityGate,
    HaEntityGate,
    only_granted,
    require_granted,
)
from app.domain.services.location_ownership import resolve_owned_location
from app.domain.services.phase_target_service import UnreadablePhaseTargets

if TYPE_CHECKING:
    from app.domain.services.phase_target_service import FoundPhaseTargets, PhaseTargetService
    from app.domain.services.task_service import TaskService

logger = structlog.get_logger(__name__)

#: Newest events searched for the last request of a device that was not reached. The loop stores no repeats;
#: an emergency stop does, and people press it more than once.
_REQUEST_LOOKBACK = 50

#: A stop still marked as running after this time was interrupted, and can be lifted.
_STOP_RUNS_AT_MOST = timedelta(minutes=5)

#: A manual task in one of these states still tells somebody to switch the device.
_OPEN_TASK_STATUSES = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)

_PROFILE_LINK = ("species_key", "phase_name")
#: Tries of one change of a control profile against others that write it at the same time, before it is a 409.
_PROFILE_WRITE_ATTEMPTS = 5
_TARGETS_ARE_THE_GARDENS = (
    "The targets of a control profile are the garden's own for its species and phase. Set them with "
    "PATCH /api/v1/t/{tenant_slug}/species/{species_key}/phase-targets/phase?phase_name=..., "
    "or on the page of a plant in that phase."
)

#: ``(English, German)`` instruction of the manual task, per reason the device was not switched.
_FALLBACK_INSTRUCTIONS: dict[str, tuple[str, str]] = {
    "ha_unreachable": (
        "Home Assistant not reachable — switch the actuator manually.",
        "Home Assistant nicht erreichbar — Aktor bitte manuell schalten.",
    ),
    "mqtt_unavailable": (
        "MQTT control is not available yet — switch the actuator manually.",
        "Die MQTT-Steuerung ist noch nicht verfügbar — Aktor bitte manuell schalten.",
    ),
    "manual_actuator": (
        "This actuator is manually operated — perform the action by hand.",
        "Dieser Aktor wird manuell bedient — Aktion bitte von Hand ausführen.",
    ),
    # Emergency stop: the stored state stays, so the user has to report the switch back (REQ-018 §1).
    "manual_emergency_off": (
        "Emergency stop: switch this device off by hand now. Then press “Turn off” on its card under "
        "Environment Control, and complete this task last.",
        "Notabschaltung: Schalte dieses Gerät jetzt von Hand aus. Drücke danach unter Umgebungssteuerung auf "
        "seiner Karte „Ausschalten“ und schließe diese Aufgabe erst dann ab.",
    ),
    "manual_emergency_on": (
        "Emergency stop: switch this device on by hand now. Then press “Turn on” on its card under "
        "Environment Control, and complete this task last.",
        "Notabschaltung: Schalte dieses Gerät jetzt von Hand ein. Drücke danach unter Umgebungssteuerung auf "
        "seiner Karte „Einschalten“ und schließe diese Aufgabe erst dann ab.",
    ),
}


class ActuatorService:
    """Business logic for REQ-018 environment control."""

    def __init__(
        self,
        repo: ArangoActuatorRepository,
        ha_client_factory: Callable[[], Any] | None = None,
        task_repo: ITaskRepository | None = None,
        engine: ControlEngine | None = None,
        mapper: HomeAssistantCommandMapper | None = None,
        site_repo: ISiteRepository | None = None,
        ha_entity_grants: HaEntityGate | None = None,
        task_service: Callable[[], TaskService] | None = None,
        phase_targets: PhaseTargetService | None = None,
    ) -> None:
        self._repo = repo
        # The targets of the control profiles that name a species and a phase (F-60, #3460).
        self._phase_targets = phase_targets
        # Built only when a manual task is closed; absent, obsolete tasks stay open.
        self._task_service = task_service
        # MT-015 (#2112): an actuator binds and switches only a Home Assistant
        # entity granted to its tenant. Absent, nothing is granted — an actuator
        # acts on the physical world, so "cannot tell" refuses.
        self._ha_entity_gate: HaEntityGate = ha_entity_grants or DenyAllHaEntityGate()
        # A location's tenant lives on its parent site, and the actuator
        # repository reads locations but not sites (#1397). Optional so the
        # service stays constructible in pure-domain contexts; when it is absent
        # the ownership check says so rather than quietly passing — see
        # :meth:`_verify_location`.
        self._site_repo = site_repo
        self._ha_client_factory = ha_client_factory
        self._task_repo = task_repo
        self._engine = engine or ControlEngine()
        self._mapper = mapper or HomeAssistantCommandMapper()

    def _now(self) -> datetime:
        return datetime.now(UTC)

    # ── Actuator CRUD ────────────────────────────────────────────────────

    def list_for_tenant(
        self,
        actuator_type: str | None = None,
        protocol: str | None = None,
        is_online: bool | None = None,
        *,
        tenant_key: str,
    ) -> list[Actuator]:
        return self._repo.list_for_tenant(tenant_key, actuator_type, protocol, is_online)

    def list_for_location(self, location_key: str, *, tenant_key: str) -> list[Actuator]:
        self._verify_location(location_key, tenant_key=tenant_key)
        return self._repo.list_for_location(location_key, tenant_key)

    def get_actuator(self, key: str, *, tenant_key: str) -> Actuator:
        return require_owned_document(self._repo.get_or_raise, self._repo, key, tenant_key, "Actuator")

    def create_actuator(self, location_key: str, actuator: Actuator, *, tenant_key: str) -> Actuator:
        self._verify_location(location_key, tenant_key=tenant_key)
        require_granted(self._ha_entity_gate, tenant_key, {"ha_entity_id": actuator.ha_entity_id})
        actuator.location_key = location_key
        actuator.tenant_key = tenant_key
        if actuator.protocol == ActuatorProtocol.MQTT:
            actuator.is_online = False  # nothing in the backend can reach it (#3463)
        return self._repo.create_actuator(actuator)

    def update_actuator(self, key: str, data: dict[str, Any], *, tenant_key: str) -> Actuator:
        actuator = self.get_actuator(key, tenant_key=tenant_key)
        if data.get("ha_entity_id") and data["ha_entity_id"] != actuator.ha_entity_id:
            require_granted(self._ha_entity_gate, tenant_key, {"ha_entity_id": data["ha_entity_id"]})
        updated = actuator.model_copy(update=data)
        return self._repo.update_actuator(key, updated)

    def delete_actuator(self, key: str, *, tenant_key: str) -> None:
        self.get_actuator(key, tenant_key=tenant_key)
        self._repo.delete_actuator(key)

    def _verify_location(self, location_key: str, *, tenant_key: str) -> None:
        """Require ``location_key`` to belong to ``tenant_key``.

        Anchored on the parent site (#1397). Written as
        ``verify_tenant_ownership(location, …)`` this compared against
        ``Location.tenant_key``, which the write path never fills — so it refused
        **every** location, the caller's own included.

        With no site repository wired there is nothing to anchor against, and the
        check refuses rather than passes: an actuator is a device that acts on the
        physical world, so "cannot tell" is not a reason to proceed.
        """
        if self._site_repo is None:
            raise NotFoundError("Location", location_key)
        resolve_owned_location(self._site_repo, location_key, tenant_key)

    # ── Command dispatch & graceful degradation ──────────────────────────

    def send_command(
        self,
        key: str,
        command: str,
        value: float | None = None,
        *,
        tenant_key: str,
        user: str | None = None,
        confirm_locked: bool = False,
    ) -> ControlEvent:
        """Send a person's direct command to an actuator and log the resulting event.

        Against an active emergency stop it takes ``confirm_locked``; the lock of the automation stays.
        """
        actuator = self.get_actuator(key, tenant_key=tenant_key)
        demand = self._demand_on(actuator)
        if not confirm_locked and person_needs_to_confirm(demand, target_state(command, value), value):
            raise ActuatorLockedError(str(demand), confirmable=True)
        return self._dispatch_for_person(actuator, command, value, user, confirmed=confirm_locked)

    def _dispatch_for_person(
        self, actuator: Actuator, command: str, value: float | None, user: str | None, *, confirmed: bool = False
    ) -> ControlEvent:
        """Send what a person asked for; the stop goes on when the person did not decide against it.

        That is a stop triggered while the command was on its way, and a command that cannot be recorded: the
        person sees an error, and nothing would say why the device runs.
        """

        def agreed(demand: StopDemand | None) -> bool:
            return not person_needs_to_confirm(demand, target_state(command, value), value)

        try:
            event = self._dispatch(
                actuator,
                command,
                value,
                ControlEventSource.MANUAL,
                triggered_by_user=user,
                confirmed_against_stop=confirmed,
            )
        except ValidationError:
            raise  # refused before anything was sent
        except Exception:
            self._restore_demand(actuator, None, agreed)
            raise
        if not confirmed:
            self._restore_demand(actuator, event, agreed)
        return event

    def _dispatch(
        self,
        actuator: Actuator,
        command: str,
        value: float | None,
        source: ControlEventSource,
        *,
        triggered_by_rule_key: str | None = None,
        triggered_by_schedule_key: str | None = None,
        triggered_by_user: str | None = None,
        confirmed_against_stop: bool = False,
        sensor_reading: float | None = None,
        on_unsafe_value: Literal["raise", "skip"] = "raise",
        fallback_task: bool = True,
        emergency: bool = False,
        already_asked: bool = False,
        newest: ControlEvent | None = None,
    ) -> ControlEvent | None:
        """Send one command and log its event; ``success`` only when the device's system took it over.

        A manual actuator is the exception: its task *is* the command, so the event succeeds and the
        target state is carried on. In an ``emergency`` that does not hold — a device somebody still
        has to switch is not switched — and an event or state that cannot be stored is logged
        instead of raised: the caller must learn what the device did.

        The control loop passes ``already_asked`` when it repeats a command a manual task was already
        created for, and ``newest``, the device's newest event: a repeated identical failure is not
        stored again and returns ``None``.

        The automation never calls this itself, only through :meth:`_dispatch_automatic`.
        """
        # SEC (REQ-018): single chokepoint for every command path (direct, rule,
        # schedule, override, emergency). The safety invariant enforced here is:
        # a numeric value can NEVER reach a physical actuator without a validated,
        # finite [min_value, max_value] envelope, and is always clamped into it.
        #   * SEC-002 — a non-finite value (NaN/Infinity) is refused outright; it
        #     would otherwise defeat the comparison-based clamp.
        #   * SEC-001 — a numeric value for an actuator with NO configured envelope
        #     is refused (fail-closed): forwarding an unbounded number to hardware
        #     (e.g. climate.set_temperature=999) could drive the device out of any
        #     safe envelope. Command paths raise 422; loop/safety paths skip + log.
        # Only once both hold is the value clamped into [min_value, max_value]; the
        # clamped value is what reaches hardware, is stored and is logged.
        if value is not None:
            if not math.isfinite(value):
                return self._refuse_unsafe_value(
                    actuator, value, on_unsafe_value, reason="Numeric actuator value must be finite (no NaN/Infinity)."
                )
            if actuator.min_value is None or actuator.max_value is None:
                return self._refuse_unsafe_value(
                    actuator,
                    value,
                    on_unsafe_value,
                    reason=(
                        "Actuator has no configured [min_value, max_value] envelope; "
                        "a numeric value cannot be dispatched to hardware safely."
                    ),
                )
        value = clamp_to_bounds(value, actuator.min_value, actuator.max_value)

        previous_state = actuator.current_state
        new_state = target_state(command, value)

        success = True
        error_message: str | None = None
        effective_source = source

        if actuator.protocol == ActuatorProtocol.MANUAL:
            # Manual actuator: never a direct command — always a task (§6 scenario 7).
            manual_reason = f"manual_emergency_{new_state}" if emergency else "manual_actuator"
            if self._ensure_fallback_task(actuator, command, value, reason=manual_reason, emergency=emergency):
                effective_source = ControlEventSource.FALLBACK_TASK
                if emergency:
                    success, error_message = False, "Manual actuator: it must be switched by hand"
            else:
                success, error_message = False, "The manual task could not be created"
        else:
            if actuator.protocol == ActuatorProtocol.HOME_ASSISTANT:
                success, error_message = self._dispatch_home_assistant(actuator, command, value)
                if success:
                    self._close_tasks(actuator, self._open_tasks(actuator), "switched through Home Assistant")
                reason = "ha_unreachable"
            else:
                # No MQTT broker client is wired in the backend, so nothing can take the command over (#3463).
                success, error_message = False, "MQTT control is not available yet"
                reason = "mqtt_unavailable"
            # Graceful degradation: device not reached -> manual task (§6 scenarios 6/12). Not for a closed
            # tenant (REQ-056 SEC-003): nobody can open the task; the failed event records the attempt.
            if (
                not success
                and fallback_task
                and (
                    already_asked
                    or self._ensure_fallback_task(actuator, command, value, reason=reason, emergency=emergency)
                )
            ):
                effective_source = ControlEventSource.FALLBACK_TASK

        if (
            not success
            and newest is not None
            and not newest.success
            and (newest.command, newest.value, newest.event_source) == (command, value, effective_source)
        ):
            return None

        now = self._now()
        if success:
            updated = actuator.model_copy(
                update={
                    "current_state": new_state,
                    "current_value": value,
                    "last_state_change": now,
                    "last_seen": now,
                    "is_online": True,
                }
            )
        else:
            # Not reached: the previous state stays, and a failed attempt is no sighting. An emergency
            # stop says nothing about whether a manual actuator is "online".
            offline = actuator.protocol != ActuatorProtocol.MANUAL
            updated = actuator.model_copy(update={"is_online": False}) if offline else actuator

        event = ControlEvent(
            tenant_key=actuator.tenant_key,
            actuator_key=actuator.key or "",
            location_key=actuator.location_key,
            timestamp=now,
            event_source=effective_source,
            command=command,
            value=value,
            previous_state=previous_state,
            new_state=new_state if success else (previous_state or "off"),
            success=success,
            error_message=error_message,
            triggered_by_rule_key=triggered_by_rule_key,
            triggered_by_schedule_key=triggered_by_schedule_key,
            triggered_by_user=triggered_by_user,
            confirmed_against_stop=confirmed_against_stop,
            sensor_reading_at_trigger=sensor_reading,
            notes=EMERGENCY_NOTE if emergency else None,
        )
        # The command is out: each of the two is written although the other failed.
        lost: Exception | None = None
        try:
            self._once_more(lambda: self._repo.update_actuator(actuator.key or "", updated))
        except Exception as exc:  # noqa: BLE001 — raised below, unless the caller must learn what the device did
            logger.error("actuator_state_not_stored", actuator=actuator.key, error=loggable_error(exc))
            lost = exc
        try:
            event = self._once_more(lambda: self._repo.create_event(event))
        except Exception as exc:  # noqa: BLE001 — see above
            logger.error("actuator_event_not_stored", actuator=actuator.key, error=loggable_error(exc))
            lost = lost or exc
        if lost is not None and not emergency:
            raise lost
        return event

    @staticmethod
    def _once_more[T](write: Callable[[], T]) -> T:
        """A write that lost against a concurrent one gets a second attempt; the command cannot be repeated."""
        try:
            return write()
        except WriteConflictError:
            return write()

    def _refuse_unsafe_value(
        self,
        actuator: Actuator,
        value: float,
        on_unsafe_value: Literal["raise", "skip"],
        *,
        reason: str,
    ) -> None:
        """Refuse a numeric value that cannot be dispatched safely (SEC-001/002).

        Command paths ask to ``raise`` (surfaces as HTTP 422); the control loop and
        emergency-stop ask to ``skip`` — the offending device is left untouched and
        the refusal is logged, never letting an unbounded/non-finite number reach
        hardware.
        """
        logger.warning(
            "actuator_unsafe_value_refused",
            actuator=actuator.key,
            actuator_type=actuator.actuator_type.value,
            value=value,
            min_value=actuator.min_value,
            max_value=actuator.max_value,
            reason=reason,
        )
        if on_unsafe_value == "raise":
            raise ValidationError(reason)
        return None

    def _dispatch_home_assistant(
        self, actuator: Actuator, command: str, value: float | None
    ) -> tuple[bool, str | None]:
        """Attempt an HA service call; return ``(success, error_message)``."""
        if self._ha_client_factory is None:
            return False, "Home Assistant is not configured"
        client = self._ha_client_factory()
        if client is None:
            return False, "Home Assistant is not configured"
        if not self._ha_entity_gate.is_granted(actuator.tenant_key, actuator.ha_entity_id):
            # MT-015 (#2112): stored before the allowlist, or its grant was
            # withdrawn — the operator's instance is not switched on the tenant's
            # behalf. The caller degrades to a manual fallback task, as on an outage.
            logger.warning("actuator_ha_entity_not_granted", actuator=actuator.key)
            return False, "Home Assistant entity is not released for this tenant"
        domain, service, data = self._mapper.map_command(
            actuator.actuator_type.value, actuator.ha_entity_id or "", command, value
        )
        try:
            run_async(client.call_service(domain, service, data))
            return True, None
        except Exception as exc:  # noqa: BLE001 — degrade gracefully on any transport error
            logger.warning(
                "actuator_ha_call_failed",
                actuator=actuator.key,
                entity=actuator.ha_entity_id,
                error=loggable_error(exc),
            )
            return False, f"Home Assistant call failed: {exc}"

    # ── The lock of an active emergency stop (#3471) ─────────────────────

    def _stops_on(self, actuator: Actuator) -> list[EmergencyStop]:
        """The tenant's active emergency stops that lock this device. Not caught: unreadable means no command."""
        if not actuator.tenant_key:
            return []
        stops = self._repo.list_active_emergency_stops(tenant_key=actuator.tenant_key)
        return [stop for stop in stops if demand_on(actuator.actuator_type, [stop.scenario]) is not None]

    def _demand_on(self, actuator: Actuator) -> StopDemand | None:
        """What the tenant's active emergency stops ask of this device."""
        return demand_on(actuator.actuator_type, [stop.scenario for stop in self._stops_on(actuator)])

    @staticmethod
    def _progress(
        actuator: Actuator, demand: StopDemand, stops: list[EmergencyStop], events: list[ControlEvent]
    ) -> StopProgress:
        """What the banner shows and the control loop acts on. ``stops``: those on this device."""
        return stop_progress(demand, actuator.current_state, events, max(stop.triggered_at for stop in stops))

    def _must_be_sent_again(
        self, actuator: Actuator, demand: StopDemand, stops: list[EmergencyStop], events: list[ControlEvent]
    ) -> bool:
        """Whether Home Assistant still owes the stop an answer, and nobody decided against it.

        A device added later is locked but not switched, unless somebody switched it since. A stop that was
        interrupted before it named its devices counts for all of them.
        """
        if demand == StopDemand.HOLD or actuator.protocol != ActuatorProtocol.HOME_ASSISTANT:
            return False
        since = max(stop.triggered_at for stop in stops)
        addressed = any(stop.completed_at is None or actuator.key in stop.actuator_keys for stop in stops)
        switched_since = bool(events and events[0].timestamp is not None and events[0].timestamp >= since)
        return (addressed or switched_since) and self._progress(actuator, demand, stops, events) == StopProgress.OPEN

    def _dispatch_automatic(
        self,
        actuator: Actuator,
        command: str,
        value: float | None,
        source: ControlEventSource,
        **details: Any,
    ) -> ControlEvent | None:
        """The one way the automation switches a device or asks somebody to.

        The demand is read right before the command, and again after it: a stop triggered while the
        command was on its way may have been overtaken by it, so its demand is sent once more. Also
        after an error or without an event: a timeout does not say that the device stood still.
        """
        state = target_state(command, value)
        if not automation_may_switch(self._demand_on(actuator), state, source):
            return None
        # Never raise on an unsafe numeric value — skip + log, so that one misconfigured actuator cannot
        # abort the periodic evaluation of the rest.
        event: ControlEvent | None = None
        try:
            event = self._dispatch(actuator, command, value, source, on_unsafe_value="skip", **details)
        finally:
            self._restore_demand(
                actuator,
                event,
                lambda demand: automation_may_switch(demand, state, source),
                fallback_task=details.get("fallback_task", True),
            )
        return event

    def _restore_demand(
        self,
        actuator: Actuator,
        event: ControlEvent | None,
        agrees: Callable[[StopDemand | None], bool],
        *,
        fallback_task: bool = True,
    ) -> None:
        """After a command: send the stop once more when the command does not agree with it."""
        demand = self._demand_on(actuator)
        if agrees(demand):
            return
        if event is not None and event.success:
            actuator = actuator.model_copy(update={"current_state": event.new_state, "current_value": event.value})
        self._send_demand(actuator, demand, fallback_task=fallback_task)

    def _send_demand(
        self,
        actuator: Actuator,
        demand: StopDemand | None,
        *,
        user: str | None = None,
        fallback_task: bool = True,
        already_asked: bool = False,
        newest: ControlEvent | None = None,
    ) -> ControlEvent | None:
        """Drive the device to what the emergency stop asks for; ``hold`` does not move it."""
        if demand not in (StopDemand.OFF, StopDemand.ON):
            return None
        command, value = "turn_off", None
        if demand == StopDemand.ON:
            # Prefer the max numeric level, but only when a validated envelope exists; otherwise force
            # plain ON so the unbounded-numeric invariant (SEC-001) still holds. A maximum of 0 would mean off.
            bounded = actuator.min_value is not None and actuator.max_value is not None and actuator.max_value > 0
            command, value = ("set_value", 100.0) if bounded else ("turn_on", None)
        return self._dispatch(
            actuator,
            command,
            value,
            ControlEventSource.SAFETY,
            triggered_by_user=user,
            on_unsafe_value="skip",
            emergency=True,
            fallback_task=fallback_task,
            already_asked=already_asked,
            newest=newest,
        )

    def _evaluate_locked(
        self,
        actuator: Actuator,
        demand: StopDemand,
        stops: list[EmergencyStop],
        rules: list[ControlRule],
        sensor_readings: dict[str, float],
        events: list[ControlEvent],
    ) -> ControlEvent | None:
        """The control loop on a locked device: finish the stop, or let a safety rule switch off."""
        newest = events[0] if events else None
        if self._must_be_sent_again(actuator, demand, stops, events):
            # Home Assistant may be back. No second task when the newest one already asks for the same.
            asked = (
                newest is not None
                and not newest.success
                and newest.event_source == ControlEventSource.FALLBACK_TASK
                and target_state(newest.command, newest.value) == demand.value
            )
            return self._send_demand(actuator, demand, already_asked=asked, newest=newest)
        requested = self._pending_request(events)
        view = actuator if requested is None else self._as_requested(actuator, requested)
        safety = self._engine.winning_safety_state(
            view, [rule for rule in rules if rule.is_safety_rule], sensor_readings, self._now()
        )
        if safety is None or safety.state != "off":
            return None
        return self._dispatch_automatic(
            actuator,
            safety.command,
            safety.value,
            ControlEventSource.SAFETY,
            triggered_by_rule_key=safety.source_key,
            sensor_reading=safety.sensor_reading,
            newest=newest,
        )

    def _ensure_fallback_task(
        self, actuator: Actuator, command: str, value: float | None, *, reason: str, emergency: bool
    ) -> bool:
        """Make sure an open manual task for this command exists; ``False`` when there is none now.

        An open task of the same actuator for the same command is kept instead of adding a second one. Its
        other open tasks are closed: worked off later, a leftover "on" would undo this "off". An emergency
        stop replaces an ordinary task by its own, and an open emergency task for the same state is enough.
        """
        if self._task_repo is None:
            return False
        instruction, instruction_de = _FALLBACK_INSTRUCTIONS[reason]
        state = target_state(command, value)
        action = "turn off" if command == "turn_off" else "turn on"
        detail = f" ({value})" if value is not None else ""
        task = Task(
            tenant_key=actuator.tenant_key,
            name=f"Manual: {action} {actuator.name}{detail}",
            name_de=f"Manuell: {actuator.name} {('ausschalten' if command == 'turn_off' else 'einschalten')}{detail}",
            instruction=instruction,
            instruction_de=instruction_de,
            category=TaskCategory.MAINTENANCE,
            entity_key=actuator.key,
            entity_type="actuator",
            due_date=self._now(),
            priority=TaskPriority.HIGH,
            source=ACTUATOR_EMERGENCY_SOURCES[state] if emergency else ACTUATOR_FALLBACK_SOURCE,
        )
        open_tasks = self._open_tasks(actuator)
        fitting = [
            other
            for other in open_tasks
            if other.source == ACTUATOR_EMERGENCY_SOURCES[state] or (other.name == task.name and not emergency)
        ]
        replaced = [other for other in open_tasks if other.name == task.name] if emergency and not fitting else []
        obsolete = [other for other in open_tasks if other not in fitting and other not in replaced]
        self._close_tasks(actuator, obsolete, f"now: {task.name}")
        if fitting:
            return True
        try:
            created = self._task_repo.create_task(task)
        except Exception as exc:  # noqa: BLE001 — a failed fallback task must not break dispatch
            logger.warning("actuator_fallback_task_failed", actuator=actuator.key, error=loggable_error(exc))
            return bool(replaced)
        if self._task_service is not None:
            try:
                self._task_service().announce_task(created)  # switching by hand is due at once (#3473)
            except Exception as exc:  # noqa: BLE001 — see above
                logger.warning("actuator_task_not_announced", actuator=actuator.key, error=loggable_error(exc))
        self._close_tasks(actuator, replaced, "replaced by the task of the emergency stop")
        return True

    def _close_tasks(self, actuator: Actuator, tasks: list[Task], reason: str) -> None:
        """Skip manual tasks nobody has to do any more; one that cannot be closed must not break the command."""
        if self._task_service is None:
            return
        for task in tasks:
            try:
                self._task_service().skip_task(
                    task.key or "", tenant_key=actuator.tenant_key, reason=f"No longer needed — {reason}"
                )
            except Exception as exc:  # noqa: BLE001 — see above
                logger.warning(
                    "actuator_obsolete_task_not_closed",
                    actuator=actuator.key,
                    task_key=task.key,
                    error=loggable_error(exc),
                )

    def _open_tasks(self, actuator: Actuator) -> list[Task]:
        """The actuator's open tasks this service created; a task of the user is none of them."""
        if self._task_repo is None:
            return []
        try:
            return [
                task
                for status in _OPEN_TASK_STATUSES
                for task in self._task_repo.get_tasks_for_entity(
                    "actuator",
                    actuator.key or "",
                    actuator.tenant_key,
                    status.value,
                    category=TaskCategory.MAINTENANCE.value,
                )
                if task.is_from_actuator_fallback
            ]
        except Exception as exc:  # noqa: BLE001 — a second task is better than none
            logger.warning("actuator_open_task_lookup_failed", actuator=actuator.key, error=loggable_error(exc))
            return []

    # ── Manual override ──────────────────────────────────────────────────

    def set_override(self, key: str, override: ManualOverride, user: str, *, tenant_key: str) -> ManualOverride:
        actuator = self.get_actuator(key, tenant_key=tenant_key)
        # SEC (REQ-018): reject an override that is already expired. The model only
        # guarantees expires_at > started_at, so a caller can still submit a cap
        # whose window lies entirely in the past; applying it would drive the
        # actuator with a cap the control loop immediately ignores. An override
        # must be in force (expires_at > now) to take effect.
        if override.expires_at <= self._now():
            raise ValidationError("Manual override expires_at must be in the future.")
        command, value, state = derive_actuator_command(override.override_value, override.override_state)
        demand = self._demand_on(actuator)
        if person_needs_to_confirm(demand, state, value):
            # It would rest as long as the lock lasts: the person lifts the stop, or sends a command.
            raise ActuatorLockedError(str(demand), confirmable=False)
        override.actuator_key = key
        override.tenant_key = tenant_key
        override.created_by = user
        # Only one active override per actuator.
        self._repo.deactivate_overrides_for_actuator(key)
        created = self._repo.create_override(override)
        # Apply the override immediately. SEC-003: derive the command through the
        # SAME decision function the control loop uses so the immediate-apply and
        # loop paths can never diverge — in particular ``override_value == 0`` maps
        # to *off* (turn_off) instead of falling through to turn_on, which would
        # leave HA on while the recorded state is off.
        self._dispatch_for_person(actuator, command, value, user)
        return created

    def clear_override(self, key: str, *, tenant_key: str) -> None:
        self.get_actuator(key, tenant_key=tenant_key)
        self._repo.deactivate_overrides_for_actuator(key)

    def get_state(self, key: str, *, tenant_key: str) -> dict[str, Any]:
        actuator = self.get_actuator(key, tenant_key=tenant_key)
        override = self._repo.get_active_override(key)
        return {
            "actuator_key": actuator.key,
            "current_state": actuator.current_state,
            "current_value": actuator.current_value,
            "is_online": actuator.is_online,
            "last_state_change": actuator.last_state_change,
            "has_override": override is not None,
            "emergency_lock": self._demand_on(actuator),
        }

    # ── Schedules ────────────────────────────────────────────────────────

    def create_schedule(self, actuator_key: str, schedule: ControlSchedule, *, tenant_key: str) -> ControlSchedule:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        schedule.actuator_key = actuator_key
        schedule.tenant_key = tenant_key
        return self._repo.create_schedule(schedule)

    def list_schedules(self, actuator_key: str, *, tenant_key: str) -> list[ControlSchedule]:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        return self._repo.list_schedules(actuator_key, tenant_key)

    def update_schedule(
        self, actuator_key: str, schedule_key: str, data: dict[str, Any], *, tenant_key: str
    ) -> ControlSchedule:
        schedule = self._get_schedule(actuator_key, schedule_key, tenant_key=tenant_key)
        updated = schedule.model_copy(update=data)
        return self._repo.update_schedule(schedule_key, updated)

    def delete_schedule(self, actuator_key: str, schedule_key: str, *, tenant_key: str) -> None:
        self._get_schedule(actuator_key, schedule_key, tenant_key=tenant_key)
        self._repo.delete_schedule(schedule_key)

    def toggle_schedule(self, actuator_key: str, schedule_key: str, *, tenant_key: str) -> ControlSchedule:
        schedule = self._get_schedule(actuator_key, schedule_key, tenant_key=tenant_key)
        updated = schedule.model_copy(update={"is_active": not schedule.is_active})
        return self._repo.update_schedule(schedule_key, updated)

    def _get_schedule(self, actuator_key: str, schedule_key: str, *, tenant_key: str) -> ControlSchedule:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        schedule = require_owned_document(
            self._repo.get_schedule_or_raise,
            self._repo.stored_schedule_owner,
            schedule_key,
            tenant_key,
            "ControlSchedule",
        )
        if schedule.actuator_key != actuator_key:
            raise ValidationError("ControlSchedule does not belong to this actuator.")
        return schedule

    # ── Rules ────────────────────────────────────────────────────────────

    def create_rule(self, actuator_key: str, rule: ControlRule, *, tenant_key: str) -> ControlRule:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        # The location whose sensors drive the rule, under the tenant (#1872 C5):
        # it was stored as given.
        if rule.sensor_location_key:
            self._verify_location(rule.sensor_location_key, tenant_key=tenant_key)
        rule.actuator_key = actuator_key
        rule.tenant_key = tenant_key
        return self._repo.create_rule(rule)

    def list_rules(self, actuator_key: str, *, tenant_key: str) -> list[ControlRule]:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        return self._repo.list_rules(actuator_key, tenant_key)

    def list_rules_for_tenant(
        self,
        sensor_parameter: str | None = None,
        is_active: bool | None = None,
        is_safety: bool | None = None,
        *,
        tenant_key: str,
    ) -> list[ControlRule]:
        return self._repo.list_rules_for_tenant(tenant_key, sensor_parameter, is_active, is_safety)

    def update_rule(self, actuator_key: str, rule_key: str, data: dict[str, Any], *, tenant_key: str) -> ControlRule:
        rule = self._get_rule(actuator_key, rule_key, tenant_key=tenant_key)
        new_location = data.get("sensor_location_key")
        if new_location and new_location != rule.sensor_location_key:
            self._verify_location(new_location, tenant_key=tenant_key)
        updated = rule.model_copy(update=data)
        return self._repo.update_rule(rule_key, updated)

    def delete_rule(self, actuator_key: str, rule_key: str, *, tenant_key: str) -> None:
        self._get_rule(actuator_key, rule_key, tenant_key=tenant_key)
        self._repo.delete_rule(rule_key)

    def toggle_rule(self, actuator_key: str, rule_key: str, *, tenant_key: str) -> ControlRule:
        rule = self._get_rule(actuator_key, rule_key, tenant_key=tenant_key)
        updated = rule.model_copy(update={"is_active": not rule.is_active})
        return self._repo.update_rule(rule_key, updated)

    def test_rule(self, rule_key: str, sensor_readings: dict[str, float], *, tenant_key: str) -> dict[str, Any]:
        """Dry-run a rule against supplied sensor readings — no side effects."""
        rule = require_owned_document(
            self._repo.get_rule_or_raise, self._repo.stored_rule_owner, rule_key, tenant_key, "ControlRule"
        )
        actuator = self.get_actuator(rule.actuator_key, tenant_key=tenant_key)
        return self._engine.test_rule(rule, actuator, sensor_readings, self._now())

    def _get_rule(self, actuator_key: str, rule_key: str, *, tenant_key: str) -> ControlRule:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        rule = require_owned_document(
            self._repo.get_rule_or_raise, self._repo.stored_rule_owner, rule_key, tenant_key, "ControlRule"
        )
        if rule.actuator_key != actuator_key:
            raise ValidationError("ControlRule does not belong to this actuator.")
        return rule

    # ── Control loop (used by the Celery evaluator) ──────────────────────

    def evaluate_actuator(self, actuator: Actuator, sensor_readings: dict[str, float]) -> ControlEvent | None:
        """Evaluate one actuator against its inputs and dispatch the winner."""
        rules = self._repo.list_active_rules(actuator.key or "")
        actuator = self._with_latched_rules(actuator, rules, sensor_readings)
        # Newest first. The last ones tell what was asked of a device that was not reached.
        events = self._repo.list_events(actuator.key or "", actuator.tenant_key, 0, _REQUEST_LOOKBACK)
        stops = self._stops_on(actuator)
        demand = demand_on(actuator.actuator_type, [stop.scenario for stop in stops])
        if demand is not None:
            return self._evaluate_locked(actuator, demand, stops, rules, sensor_readings, events)
        # On a manual actuator only an emergency stop leaves one: everything else carries the target state.
        asked = self._pending_request(events)
        decide = self._decider(actuator, rules, sensor_readings)
        decision = decide(actuator if asked is None else self._as_requested(actuator, asked))
        already_asked = False
        if asked is not None and decision is None and actuator.protocol == ActuatorProtocol.HOME_ASSISTANT:
            # Nothing new to ask for, but Home Assistant may be back: send the command again as long as
            # the automation still wants it.
            decision = self._still_wanted(actuator, asked, decide) or self._backed_by_its_rule(
                actuator, asked, rules, sensor_readings
            )
            already_asked = decision is not None
        if decision is None:
            return None
        is_rule = decision.source in (ControlEventSource.RULE, ControlEventSource.SAFETY)
        is_schedule = decision.source == ControlEventSource.SCHEDULE
        return self._dispatch_automatic(
            actuator,
            decision.command,
            decision.value,
            decision.source,
            triggered_by_rule_key=decision.source_key if is_rule else None,
            triggered_by_schedule_key=decision.source_key if is_schedule else None,
            sensor_reading=decision.sensor_reading,
            already_asked=already_asked,
            newest=events[0] if events else None,
        )

    def _with_latched_rules(
        self, actuator: Actuator, rules: list[ControlRule], sensor_readings: dict[str, float]
    ) -> Actuator:
        """Remember which rules hold the device: inside a hysteresis band, the reading alone does not tell."""
        latched = self._engine.latched_rules(rules, sensor_readings, actuator.latched_rule_keys)
        if latched == actuator.latched_rule_keys:
            return actuator
        # Field-level: a whole-document write would revert an edit made meanwhile.
        try:
            self._once_more(lambda: self._repo.update_fields(actuator.key or "", {"latched_rule_keys": latched}))
        except WriteConflictError as exc:
            # The next run writes it; an emergency stop does not wait for it.
            logger.warning("actuator_latched_rules_not_stored", actuator=actuator.key, error=loggable_error(exc))
        return actuator.model_copy(update={"latched_rule_keys": latched})

    def _decider(
        self, actuator: Actuator, rules: list[ControlRule], sensor_readings: dict[str, float]
    ) -> Callable[[Actuator], DesiredState | None]:
        """The automation's decision for a view of the actuator; ``None`` when that view already fits."""
        schedules = self._repo.list_active_schedules(actuator.key or "")
        override = self._repo.get_active_override(actuator.key or "")
        now = self._now()

        def decide(view: Actuator) -> DesiredState | None:
            decision = self._engine.evaluate_actuator_state(view, rules, schedules, override, sensor_readings, now)
            if decision is None:
                return None
            # Compare what would be sent: the value is clamped on dispatch, and 0 means off. The raw
            # decision is returned, so that the dispatch still refuses a non-finite value.
            value = clamp_to_bounds(decision.value, view.min_value, view.max_value)
            sent = replace(decision, value=value, state=target_state(decision.command, value))
            return None if self._engine.is_same_state(view, sent) else decision

        return decide

    @staticmethod
    def _pending_request(events: list[ControlEvent]) -> ControlEvent | None:
        """The last command a person was asked to carry out, unless a later one reached the device.

        A failed command nobody was told about (its task could not be stored, or the tenant was closed)
        asked for nothing. ``events``: newest first.
        """
        for event in events:
            if event.success:
                return None
            if event.event_source == ControlEventSource.FALLBACK_TASK:
                return event
        return None

    @staticmethod
    def _as_requested(actuator: Actuator, asked: ControlEvent) -> Actuator:
        """The actuator as if ``asked`` had been carried out — for deciding only, never stored (REQ-018 §1).

        The stored state of a device that was not reached never changes. Compared with it, the end of a
        schedule window or a rule's off threshold would look like "already off", and nobody would be
        told to switch off what they switched on by hand.
        """
        return actuator.model_copy(
            update={
                "current_state": target_state(asked.command, asked.value),
                "current_value": asked.value,
                "last_state_change": asked.timestamp,
            }
        )

    @staticmethod
    def _still_wanted(
        actuator: Actuator, asked: ControlEvent, decide: Callable[[Actuator], DesiredState | None]
    ) -> DesiredState | None:
        """The automation's decision for a device in the opposite state, if that is ``asked`` again."""
        opposite = "off" if target_state(asked.command, asked.value) == "on" else "on"
        view = actuator.model_copy(update={"current_state": opposite, "current_value": None, "last_state_change": None})
        decision = decide(view)
        if decision is None:
            return None
        value = clamp_to_bounds(decision.value, actuator.min_value, actuator.max_value)
        return decision if (decision.command, value) == (asked.command, asked.value) else None

    def _backed_by_its_rule(
        self, actuator: Actuator, asked: ControlEvent, rules: list[ControlRule], sensor_readings: dict[str, float]
    ) -> DesiredState | None:
        """``asked`` again if its rule would leave it as it is: inside its band a rule asks for nothing new."""
        state = target_state(asked.command, asked.value)
        for rule in rules if asked.triggered_by_rule_key else ():
            if rule.key == asked.triggered_by_rule_key and self._engine.rule_still_backs(rule, state, sensor_readings):
                return DesiredState(
                    command=asked.command,
                    value=asked.value,
                    state=state,
                    source=ControlEventSource.SAFETY if rule.is_safety_rule else ControlEventSource.RULE,
                    source_key=rule.key,
                    priority=0,
                    sensor_reading=sensor_readings.get(rule.sensor_parameter),
                )
        return None

    def drive_to_safe_state(self, actuator: Actuator, sensor_readings: dict[str, float]) -> ControlEvent | None:
        """Leave the device of a closed tenant in a safe state, never latched (REQ-056 §5.2, SEC-003).

        A suspended, pending-deletion or orphaned tenant gets no schedule, no override and no
        sensor rule any more — but its hardware still exists, and the last command (a valve
        opened, a heater switched on) would otherwise stay in force. Each tick:

        1. A firing **safety** rule decides (``winning_safety_state``); dispatched only when the
           device is not already in that state. Then nothing else is done; neither while a safety
           rule *holds* its device on (``a_safety_rule_holds`` — rules are edge-triggered).
        2. Otherwise a device whose type an emergency scenario switches off
           (:data:`CLOSED_TENANT_OFF_TYPES`; a type a scenario forces on — the exhaust fan —
           is left as it is) gets one ``turn_off``: only when its state is not ``off`` and the
           newest event of the device is no ``turn_off`` already (idempotent — an unreachable
           Home Assistant is not asked again every 30 s). ``fail_safe_state`` of the device
           overrides the type: ``off`` switches it off, ``on`` leaves it alone.

        A manual actuator is skipped (it can only be switched by a person, through a task in a
        tenant nobody can open), and no fallback task is written into the closed tenant.

        An active emergency stop (#3471) goes first: until Home Assistant confirmed it, it is sent again. What
        it holds or forces on is left alone, what it switched off stays off — no safety rule holds it, and it
        gets the ``turn_off`` of step 2.
        """
        if actuator.protocol == ActuatorProtocol.MANUAL:
            return None
        stops = self._stops_on(actuator)
        demand = demand_on(actuator.actuator_type, [stop.scenario for stop in stops])
        events = self._repo.list_events(actuator.key or "", actuator.tenant_key, 0, _REQUEST_LOOKBACK)
        newest = events[0] if events else None
        if demand is not None and self._must_be_sent_again(actuator, demand, stops, events):
            return self._send_demand(actuator, demand, fallback_task=False, newest=newest)
        if demand in (StopDemand.ON, StopDemand.HOLD):
            return None
        rules = (
            [rule for rule in self._repo.list_active_rules(actuator.key or "") if rule.is_safety_rule]
            if demand is None
            else []
        )
        safety = self._engine.winning_safety_state(actuator, rules, sensor_readings, self._now())
        if safety is not None:
            if self._engine.is_same_state(actuator, safety):
                return None
            return self._dispatch_automatic(
                actuator,
                safety.command,
                safety.value,
                ControlEventSource.SAFETY,
                triggered_by_rule_key=safety.source_key,
                sensor_reading=safety.sensor_reading,
                fallback_task=False,
                newest=newest,
            )
        if self._engine.a_safety_rule_holds(actuator, rules, sensor_readings):
            return None  # a safety rule switched it on and the reading still calls for it
        if actuator.fail_safe_state == "on" and demand is None:
            return None
        switches_off = (
            demand is not None
            or actuator.fail_safe_state == "off"
            or actuator.actuator_type.value in CLOSED_TENANT_OFF_TYPES
        )
        if not switches_off or actuator.current_state == "off":
            return None
        if newest is not None and newest.command == "turn_off":
            return None  # the off was sent (and, if it failed, recorded); not again every tick
        return self._dispatch_automatic(actuator, "turn_off", None, ControlEventSource.SAFETY, fallback_task=False)

    # ── Events & stats ───────────────────────────────────────────────────

    def list_events(
        self, actuator_key: str, offset: int = 0, limit: int = 50, *, tenant_key: str
    ) -> list[ControlEvent]:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        return self._repo.list_events(actuator_key, tenant_key, offset, limit)

    def list_location_events(
        self, location_key: str, offset: int = 0, limit: int = 50, *, tenant_key: str
    ) -> list[ControlEvent]:
        self._verify_location(location_key, tenant_key=tenant_key)
        return self._repo.list_events_for_location(location_key, tenant_key, offset, limit)

    def get_event_stats(self, actuator_key: str, *, tenant_key: str) -> dict[str, Any]:
        actuator = self.get_actuator(actuator_key, tenant_key=tenant_key)
        # Over the whole event history, not the newest 500 events (#2025).
        counts = self._repo.count_events(actuator_key, tenant_key=tenant_key)
        return {
            "actuator_key": actuator.key,
            "total_events": counts["total"],
            "switch_cycles": counts["switch_cycles"],
            "failures": counts["failures"],
            "power_watts": actuator.power_watts,
        }

    def get_location_energy(self, location_key: str, hours_per_day: float = 24.0, *, tenant_key: str) -> dict[str, Any]:
        """Rough kWh estimate from rated power and assumed daily on-time."""
        self._verify_location(location_key, tenant_key=tenant_key)
        actuators = self._repo.list_for_location(location_key, tenant_key)
        breakdown: list[dict[str, Any]] = []
        total_kwh = 0.0
        for actuator in actuators:
            if actuator.power_watts is None:
                continue
            dimmer = (actuator.current_value or 100.0) / 100.0 if actuator.current_state == "on" else 0.0
            daily_kwh = round(actuator.power_watts * dimmer * hours_per_day / 1000, 3)
            total_kwh += daily_kwh
            breakdown.append(
                {
                    "actuator_key": actuator.key,
                    "name": actuator.name,
                    "power_watts": actuator.power_watts,
                    "estimated_kwh_per_day": daily_kwh,
                }
            )
        return {"location_key": location_key, "total_kwh_per_day": round(total_kwh, 3), "actuators": breakdown}

    # ── Phase control profiles ───────────────────────────────────────────

    #
    # A profile takes its targets from the garden's phase targets (F-60, #3460). One from before that rule keeps its
    # own until species and phase are added to it.

    def create_profile(self, data: dict[str, Any], *, tenant_key: str) -> AppliedControlProfile:
        """Create a profile for a species and phase.

        ``data`` holds the fields the caller sent, an explicit ``None`` included.

        Raises:
            ValidationError: species or phase is missing, targets were sent, or a target of the phase is one a control
                profile does not accept.
            NotFoundError: the garden may not read the species, or the species has no such phase.
        """
        refused = [
            _refused(name, "Required: a control profile names a species and a phase.", "missing")
            for name in _PROFILE_LINK
            if not data.get(name)
        ]
        self._refuse_profile_data([*refused, *_refused_targets(data, linked=True)])
        profile = PhaseControlProfile(**{**data, "tenant_key": tenant_key})
        applied = self._linkable(profile, tenant_key=tenant_key)
        return replace(applied, profile=self._repo.create_profile(profile))

    def list_profiles(self, is_template: bool | None = None, *, tenant_key: str) -> list[AppliedControlProfile]:
        return self._with_targets(self._repo.list_profiles(tenant_key, is_template), tenant_key=tenant_key)

    def get_profile(self, key: str, *, tenant_key: str) -> AppliedControlProfile:
        return self._with_targets([self._owned_profile(key, tenant_key=tenant_key)], tenant_key=tenant_key)[0]

    def update_profile(self, key: str, data: dict[str, Any], *, tenant_key: str) -> AppliedControlProfile:
        """Change a profile; ``data`` holds the fields the caller sent, an explicit ``None`` included.

        ``None`` leaves a device setting as it is. A profile without species and phase takes targets as before. Once
        it has both, or as soon as the call names one, targets are refused and the link can be changed, not removed.
        The rules are applied to the row as it is written: a change that lost against another one is checked again.

        Raises:
            ValidationError, NotFoundError: as :meth:`create_profile`.
            WriteConflictError: the profile keeps being changed by others.
        """
        for attempt in range(1, _PROFILE_WRITE_ATTEMPTS + 1):
            loaded = owned_or_conflict(
                lambda: self._repo.get_profile_with_revision(key),
                lambda: self._repo.stored_profile_owner(key) == tenant_key,
                entity="PhaseControlProfile",
                key=key,
            )
            if loaded is None:
                raise NotFoundError("PhaseControlProfile", key)
            profile, revision = loaded
            changed = self._changed_profile(profile, data, tenant_key=tenant_key)
            try:
                stored = self._repo.replace_profile(key, changed, expected_revision=revision)
                break
            except WriteConflictError:
                if attempt == _PROFILE_WRITE_ATTEMPTS:
                    raise
        return self._with_targets([stored], tenant_key=tenant_key)[0]

    def _changed_profile(
        self, profile: PhaseControlProfile, data: dict[str, Any], *, tenant_key: str
    ) -> PhaseControlProfile:
        verify_tenant_ownership(profile, tenant_key, "PhaseControlProfile")
        links = any(data.get(name) for name in _PROFILE_LINK)
        changes = {name: value for name, value in data.items() if value is not None}
        linked = links or profile.phase is not None
        refused = _refused_targets(data, linked=linked)
        if linked:
            if profile.phase is None:
                refused += [
                    _refused(name, "Required: species and phase are added together.", "missing")
                    for name in _PROFILE_LINK
                    if not data.get(name)
                ]
            else:
                refused += [
                    _refused(name, "The species and phase of a profile can be changed, not removed.", "not_removable")
                    for name in _PROFILE_LINK
                    if name in data and data[name] is None
                ]
        self._refuse_profile_data(refused)
        if links:
            changes.update(dict.fromkeys(CONTROL_TARGET_FIELDS))
        updated = profile.model_copy(update=changes)
        if links:
            self._linkable(updated, tenant_key=tenant_key)
        return updated

    def delete_profile(self, key: str, *, tenant_key: str) -> None:
        self._owned_profile(key, tenant_key=tenant_key)
        self._repo.delete_profile(key)

    def apply_profile(self, key: str, location_key: str, *, tenant_key: str) -> dict[str, Any]:
        """Note the profile at the location. Nothing is switched by it.

        Raises:
            ValidationError: the profile has no usable targets at the moment; the details name each problem.
        """
        applied = self.get_profile(key, tenant_key=tenant_key)
        self._verify_location(location_key, tenant_key=tenant_key)
        self._refuse_problems(applied)
        self._repo.apply_profile_to_location(key, location_key)
        return {"profile_key": key, "location_key": location_key, "applied": True}

    def _owned_profile(self, key: str, *, tenant_key: str) -> PhaseControlProfile:
        return require_owned_document(
            self._repo.get_profile_or_raise, self._repo.stored_profile_owner, key, tenant_key, "PhaseControlProfile"
        )

    def _with_targets(self, profiles: list[PhaseControlProfile], *, tenant_key: str) -> list[AppliedControlProfile]:
        """The profiles with the targets that apply; each species and each phase is read once."""
        phases = {profile.phase for profile in profiles if profile.phase is not None}
        read: dict[tuple[str, str], FoundPhaseTargets] = {}
        if phases:
            if self._phase_targets is None:
                raise RuntimeError("ActuatorService was built without the phase targets a linked profile needs.")
            read = self._phase_targets.find_targets(phases, tenant_key=tenant_key)
        return [
            with_stored_targets(profile) if profile.phase is None else _from_phase(profile, read[profile.phase])
            for profile in profiles
        ]

    def _linkable(self, profile: PhaseControlProfile, *, tenant_key: str) -> AppliedControlProfile:
        """The profile with its targets, once its species, its phase and every target are ones it can use."""
        applied = self._with_targets([profile], tenant_key=tenant_key)[0]
        codes = {problem.code for problem in applied.problems}
        if ControlProfileProblemCode.SPECIES_NOT_AVAILABLE in codes:
            raise NotFoundError("Species", profile.species_key or "")
        if ControlProfileProblemCode.PHASE_NOT_FOUND in codes:
            raise NotFoundError("GrowthPhase", profile.phase_name or "")
        self._refuse_problems(applied)
        return applied

    @staticmethod
    def _refuse_problems(applied: AppliedControlProfile) -> None:
        if applied.problems:
            reasons = " ".join(f"{problem.field}: {problem.reason}" for problem in applied.problems)
            raise ValidationError(
                f"The profile cannot be used with its targets. {reasons}",
                details=[problem.as_detail() for problem in applied.problems],
            )

    @staticmethod
    def _refuse_profile_data(refused: list[dict[str, Any]]) -> None:
        if refused:
            fields = ", ".join(detail["field"] for detail in refused)
            raise ValidationError(f"Refused: {fields}. {_TARGETS_ARE_THE_GARDENS}", details=refused)

    # ── Home Assistant integration ───────────────────────────────────────

    def ha_status(self) -> dict[str, Any]:
        """Report HA connectivity without leaking credentials (graceful)."""
        if self._ha_client_factory is None:
            return {"configured": False, "reachable": False, "reason": "not_configured"}
        client = self._ha_client_factory()
        if client is None:
            return {"configured": False, "reachable": False, "reason": "not_configured"}
        try:
            client.list_sensor_entities()
            return {"configured": True, "reachable": True}
        except Exception as exc:  # noqa: BLE001 — status endpoint must never 500 on HA outage
            logger.warning("actuator_ha_status_failed", error=loggable_error(exc))
            return {"configured": True, "reachable": False, "reason": "unreachable"}

    def ha_entities(self, *, tenant_key: str) -> list[dict[str, Any]]:
        """List the HA entities granted to ``tenant_key`` for actuator mapping (empty on outage).

        Filtered to the tenant's grants (MT-015, #2112): the instance is the
        operator's, and its inventory is not the tenant's to see.
        """
        if self._ha_client_factory is None:
            return []
        client = self._ha_client_factory()
        if client is None:
            return []
        try:
            return only_granted(self._ha_entity_gate, tenant_key, client.list_sensor_entities())
        except Exception as exc:  # noqa: BLE001 — degrade to empty list on HA outage
            logger.warning("actuator_ha_entities_failed", error=loggable_error(exc))
            return []

    # ── Emergency stop ───────────────────────────────────────────────────

    def emergency_stop(self, scenario: str, user_key: str, *, tenant_key: str) -> dict[str, Any]:
        """Lock the devices of a predefined scenario for the automation and drive them to its demand.

        ``stopped``/``forced_on`` name only devices whose command was handed over. Every other
        affected device is in ``failed`` and must be switched by hand; ``task_created`` is the
        subset of ``failed`` a manual task exists for (REQ-018 §1, #3463). A device that is only
        held is in none of them.

        The lock is stored **before** the first command, or the control loop could answer it with "on".
        """
        if scenario not in set(EmergencyStopScenario):
            raise ValidationError(f"Unknown emergency-stop scenario '{scenario}'.")
        stop = EmergencyStop(
            tenant_key=tenant_key,
            scenario=EmergencyStopScenario(scenario),
            triggered_by=user_key,
            triggered_at=self._now(),
        )
        stored = self._store_stop(stop)
        late = stored is None
        try:
            result, affected = self._stop_devices(stop)
        finally:
            if late:
                stored = self._store_stop(stop)
        if late and stored is not None:
            # Without the lock, the automation may have switched a stopped device on again.
            result, affected = self._stop_devices(stop)
        if stored is not None:
            # Not after an error: the control loop finishes a stop that does not name its devices.
            self._complete_stop(
                stored,
                {
                    "actuator_keys": affected,
                    "failed_actuator_keys": list(result["failed"]),
                    "completed_at": self._now(),
                },
            )
        return {**result, "automation_locked": stored is not None}

    def _stop_devices(self, stop: EmergencyStop) -> tuple[dict[str, Any], list[str]]:
        """Address every device of the stop: what became of them, and their keys."""
        result = self._empty_outcome(stop.scenario.value)
        affected: list[str] = []
        active = {stop.scenario, *self._active_scenarios(tenant_key=stop.tenant_key)}
        for actuator in self._repo.list_for_tenant(stop.tenant_key):
            if demand_on(actuator.actuator_type, [stop.scenario]) is None:
                continue
            affected.append(actuator.key or "")
            # The strictest demand of every active stop, not only of this one.
            self._stop_device(actuator, demand_on(actuator.actuator_type, active), stop.triggered_by, result)
        return result, affected

    @staticmethod
    def _empty_outcome(scenario: str) -> dict[str, Any]:
        return {"scenario": scenario, "stopped": [], "forced_on": [], "failed": [], "task_created": []}

    def _store_stop(self, stop: EmergencyStop) -> EmergencyStop | None:
        try:
            return self._repo.create_emergency_stop(stop)
        except Exception as exc:  # noqa: BLE001 — switching the devices off matters more than the record
            logger.error("emergency_stop_not_stored", error=loggable_error(exc, user_key=stop.triggered_by))
            return None

    def _complete_stop(self, stop: EmergencyStop, outcome: dict[str, Any]) -> None:
        try:
            self._repo.complete_emergency_stop(
                stop.key or "", {**outcome, "completed_at": outcome["completed_at"].isoformat()}
            )
        except Exception as exc:  # noqa: BLE001 — the lock is stored; only its outcome is missing
            logger.error("emergency_stop_outcome_not_stored", error=loggable_error(exc))

    def _active_scenarios(self, *, tenant_key: str) -> set[EmergencyStopScenario]:
        try:
            return {stop.scenario for stop in self._repo.list_active_emergency_stops(tenant_key=tenant_key)}
        except Exception as exc:  # noqa: BLE001 — this scenario is carried out either way
            logger.error("emergency_stop_active_scenarios_unreadable", error=loggable_error(exc))
            return set()

    def _stop_device(self, actuator: Actuator, demand: StopDemand | None, user: str, result: dict[str, Any]) -> None:
        """One device of a stop. Isolated (bulkhead): its failure must never keep the others from being stopped."""
        key = actuator.key or ""
        if demand == StopDemand.HOLD:
            self._close_tasks(actuator, self._open_tasks(actuator), "locked by an emergency stop")
            return
        try:
            event = self._send_demand(actuator, demand, user=user)
        except Exception as exc:  # noqa: BLE001 — see above
            logger.warning(
                "actuator_emergency_stop_failed",
                actuator=actuator.key,
                scenario=result["scenario"],
                error=loggable_error(exc, user_key=user),
            )
            event = None
        if event is not None and event.success:
            result["forced_on" if demand == StopDemand.ON else "stopped"].append(key)
            return
        result["failed"].append(key)
        if event is not None and event.event_source == ControlEventSource.FALLBACK_TASK:
            result["task_created"].append(key)

    def emergency_status(self, *, tenant_key: str) -> dict[str, Any]:
        """The active stops of the tenant and every device they lock, a device added later included.

        ``fulfilled`` only when the device's system, or the person who switched it, confirmed it since the stop.
        """
        stops = self._repo.list_active_emergency_stops(tenant_key=tenant_key)
        devices: list[dict[str, Any]] = []
        for actuator in self._repo.list_for_tenant(tenant_key) if stops else ():
            on_this = [stop for stop in stops if demand_on(actuator.actuator_type, [stop.scenario]) is not None]
            demand = demand_on(actuator.actuator_type, [stop.scenario for stop in on_this])
            if demand is not None:
                fulfilled = demand == StopDemand.HOLD
                if not fulfilled:
                    events = self._repo.list_events(actuator.key or "", tenant_key, 0, _REQUEST_LOOKBACK)
                    fulfilled = self._progress(actuator, demand, on_this, events) == StopProgress.DONE
                devices.append(
                    {
                        "actuator_key": actuator.key,
                        "name": actuator.name,
                        "demand": demand,
                        "fulfilled": fulfilled,
                    }
                )
        return {
            "active": bool(stops),
            "stops": [
                {"key": stop.key, "scenario": stop.scenario, "triggered_at": stop.triggered_at} for stop in stops
            ],
            "devices": devices,
        }

    def lift_emergency_stop(self, stop_keys: list[str], user_key: str, *, tenant_key: str) -> dict[str, Any]:
        """Lift exactly the stops the person saw; one triggered meanwhile stays active and keeps the lock.

        Nothing is switched, the automation takes over at its next run. The exception is a device
        another active stop now asks something else of: the exhaust fan of a CO₂ leak, once the fire is over.
        """
        stops = [
            require_owned_document(
                self._repo.get_emergency_stop_or_raise,
                self._repo.stored_emergency_stop_owner,
                key,
                tenant_key,
                "EmergencyStop",
            )
            for key in stop_keys
        ]
        now = self._now()
        running = [stop for stop in stops if stop.lifted_at is None and stop.completed_at is None]
        if any(now - stop.triggered_at < _STOP_RUNS_AT_MOST for stop in running):
            raise EmergencyStopInProgressError()
        before = [stop.scenario for stop in self._repo.list_active_emergency_stops(tenant_key=tenant_key)]
        self._repo.lift_emergency_stops(stop_keys, tenant_key=tenant_key, user_key=user_key, now_iso=now.isoformat())
        after = [stop.scenario for stop in self._repo.list_active_emergency_stops(tenant_key=tenant_key)]
        if after:
            result = self._empty_outcome("lifted")
            for actuator in self._repo.list_for_tenant(tenant_key):
                demand = demand_on(actuator.actuator_type, after)
                if demand is not None and demand != demand_on(actuator.actuator_type, before):
                    self._stop_device(actuator, demand, user_key, result)
        logger.info("emergency_stop_lifted", stops=len(stop_keys), still_active=len(after))
        return self.emergency_status(tenant_key=tenant_key)


#: The device types a closed tenant's hardware is switched off to (REQ-056 §5.2, SEC-003): every type an
#: emergency scenario switches off, minus every type a scenario forces on (ventilation keeps running) and
#: minus the generic switch: its load is unknown and may be a fridge or an aquarium pump, so only the
#: device's own ``fail_safe_state="off"`` switches it off (#3463).
CLOSED_TENANT_OFF_TYPES: frozenset[str] = types_with(StopDemand.OFF) - types_with(StopDemand.ON) - {"generic_switch"}


def _refused(field: str, reason: str, code: str) -> dict[str, Any]:
    return {"field": field, "reason": reason, "code": code}


def _refused_targets(data: dict[str, Any], *, linked: bool) -> list[dict[str, Any]]:
    """Every target the caller sent, ``None`` included: it is refused, never skipped.

    The garden's own names for them are no field of any profile; the profile's names are one of an unlinked profile.
    """
    refused = (*CONTROL_TARGET_FIELDS, *GARDEN_TARGET_NAMES) if linked else GARDEN_TARGET_NAMES
    sent = [name for name in refused if name in data]
    return [_refused(name, _TARGETS_ARE_THE_GARDENS, "target_not_accepted") for name in sent]


def _from_phase(profile: PhaseControlProfile, found: FoundPhaseTargets) -> AppliedControlProfile:
    code = ControlProfileProblemCode
    if found is None:
        reason = "The species is gone, or this garden may no longer see it."
        return without_targets(profile, ControlProfileProblem(code.SPECIES_NOT_AVAILABLE, "species_key", reason))
    if isinstance(found, UnreadablePhaseTargets):
        fields = f": {', '.join(found.fields)}" if found.fields else ""
        reason = f"The stored {found.record} behind these targets is not valid{fields}."
        return without_targets(profile, ControlProfileProblem(code.TARGETS_UNREADABLE, "phase_name", reason))
    if not found.phase_exists:
        reason = "The species has no phase of this name."
        return without_targets(profile, ControlProfileProblem(code.PHASE_NOT_FOUND, "phase_name", reason))
    values = {name: target.value for name, target in found.resolved.targets.items()}
    return with_phase_targets(profile, values, doubled_in_catalogue=found.doubled_in_catalogue)
