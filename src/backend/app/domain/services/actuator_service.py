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

Every read/write is tenant-scoped: actuator ownership is verified against
``tenant_key`` before any child (schedule/rule/override/event) is touched,
preventing cross-tenant leakage (SEC-B4).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

import structlog

from app.common.async_bridge import run_async
from app.common.enums import (
    ActuatorProtocol,
    ControlEventSource,
    TaskCategory,
    TaskPriority,
    TaskStatus,
)
from app.common.exceptions import NotFoundError, ValidationError
from app.common.log_privacy import loggable_error
from app.common.tenant_guard import verify_tenant_ownership
from app.data_access.arango.actuator_repository import ArangoActuatorRepository
from app.domain.engines.actuator_control_engine import (
    ControlEngine,
    DesiredState,
    HomeAssistantCommandMapper,
    clamp_to_bounds,
    derive_actuator_command,
    target_state,
)
from app.domain.interfaces.site_repository import ISiteRepository
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.models.actuator import (
    Actuator,
    ControlEvent,
    ControlRule,
    ControlSchedule,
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
from app.domain.services.location_ownership import require_owned_site

if TYPE_CHECKING:
    from app.domain.services.task_service import TaskService

logger = structlog.get_logger(__name__)

#: Newest events searched for the last request of a device that was not reached. The loop stores no repeats;
#: an emergency stop does, and people press it more than once.
_REQUEST_LOOKBACK = 50

#: ``ControlEvent.notes`` of an emergency stop, which is no request the loop may decide against.
_EMERGENCY_NOTE = "Emergency stop"

#: A manual task in one of these states still tells somebody to switch the device.
_OPEN_TASK_STATUSES = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)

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
    ) -> None:
        self._repo = repo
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
        actuator = self._repo.get_or_raise(key)
        verify_tenant_ownership(actuator, tenant_key, "Actuator")
        return actuator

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
        location = self._repo.get_location(location_key)
        if location is None:
            raise NotFoundError("Location", location_key)
        if self._site_repo is None:
            raise NotFoundError("Location", location_key)
        require_owned_site(self._site_repo, location.site_key, tenant_key, "Location", location_key)

    # ── Command dispatch & graceful degradation ──────────────────────────

    def send_command(
        self,
        key: str,
        command: str,
        value: float | None = None,
        *,
        tenant_key: str,
        source: ControlEventSource = ControlEventSource.MANUAL,
        user: str | None = None,
    ) -> ControlEvent:
        """Send a direct command to an actuator and log the resulting event."""
        actuator = self.get_actuator(key, tenant_key=tenant_key)
        return self._dispatch(actuator, command, value, source, triggered_by_user=user)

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
        sensor_reading: float | None = None,
        on_unsafe_value: Literal["raise", "skip"] = "raise",
        fallback_task: bool = True,
        emergency: bool = False,
        automatic: bool = False,
        already_asked: bool = False,
        newest: ControlEvent | None = None,
    ) -> ControlEvent | None:
        """Send one command and log its event; ``success`` only when the device's system took it over.

        A manual actuator is the exception: its task *is* the command, so the event succeeds and the
        target state is carried on. In an ``emergency`` that does not hold — a device somebody still
        has to switch is not switched — and an event or state that cannot be stored is logged
        instead of raised: the caller must learn what the device did.

        An ``automatic`` command never closes the open task of an emergency stop that asks for the
        opposite state, and asks nobody for it: ``None``, unless Home Assistant takes the command over.

        The control loop passes ``already_asked`` when it repeats a command a manual task was already
        created for, and ``newest``, the device's newest event other than an emergency stop: a
        repeated identical failure is not stored again and returns ``None``.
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

        opposed = automatic and self._emergency_asks_for(actuator, "off" if new_state == "on" else "on")

        if actuator.protocol == ActuatorProtocol.MANUAL:
            if opposed:
                return None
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
                if success and not opposed:
                    self._close_tasks(actuator, self._open_tasks(actuator), "switched through Home Assistant")
                reason = "ha_unreachable"
            else:
                # No MQTT broker client is wired in the backend, so nothing can take the command over (#3463).
                success, error_message = False, "MQTT control is not available yet"
                reason = "mqtt_unavailable"
            if not success and opposed and fallback_task:
                return None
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
            sensor_reading_at_trigger=sensor_reading,
            notes=_EMERGENCY_NOTE if emergency else None,
        )
        if not emergency:
            self._repo.update_actuator(actuator.key or "", updated)
            return self._repo.create_event(event)
        try:
            self._repo.update_actuator(actuator.key or "", updated)
        except Exception as exc:  # noqa: BLE001 — the command is out; report it, not the write
            logger.error("actuator_emergency_state_not_stored", actuator=actuator.key, error=loggable_error(exc))
        try:
            return self._repo.create_event(event)
        except Exception as exc:  # noqa: BLE001 — see above
            logger.error("actuator_emergency_event_not_stored", actuator=actuator.key, error=loggable_error(exc))
            return event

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

    def _emergency_asks_for(self, actuator: Actuator, state: str) -> bool:
        """Whether an open task of an emergency stop asks to switch the device to ``state``."""
        return any(task.source == ACTUATOR_EMERGENCY_SOURCES[state] for task in self._open_tasks(actuator))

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
            self._task_repo.create_task(task)
        except Exception as exc:  # noqa: BLE001 — a failed fallback task must not break dispatch
            logger.warning("actuator_fallback_task_failed", actuator=actuator.key, error=loggable_error(exc))
            return bool(replaced)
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
        command, value, _state = derive_actuator_command(override.override_value, override.override_state)
        self._dispatch(
            actuator,
            command,
            value,
            ControlEventSource.MANUAL,
            triggered_by_user=user,
        )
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
        schedule = self._repo.get_schedule_or_raise(schedule_key)
        verify_tenant_ownership(schedule, tenant_key, "ControlSchedule")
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
        rule = self._repo.get_rule_or_raise(rule_key)
        verify_tenant_ownership(rule, tenant_key, "ControlRule")
        actuator = self.get_actuator(rule.actuator_key, tenant_key=tenant_key)
        return self._engine.test_rule(rule, actuator, sensor_readings, self._now())

    def _get_rule(self, actuator_key: str, rule_key: str, *, tenant_key: str) -> ControlRule:
        self.get_actuator(actuator_key, tenant_key=tenant_key)
        rule = self._repo.get_rule_or_raise(rule_key)
        verify_tenant_ownership(rule, tenant_key, "ControlRule")
        if rule.actuator_key != actuator_key:
            raise ValidationError("ControlRule does not belong to this actuator.")
        return rule

    # ── Control loop (used by the Celery evaluator) ──────────────────────

    def evaluate_actuator(self, actuator: Actuator, sensor_readings: dict[str, float]) -> ControlEvent | None:
        """Evaluate one actuator against its inputs and dispatch the winner."""
        # A manual actuator carries the target state itself; for the others, the last events tell what
        # was asked of a device that was not reached.
        events = (
            []
            if actuator.protocol == ActuatorProtocol.MANUAL
            else self._repo.list_events(actuator.key or "", actuator.tenant_key, 0, _REQUEST_LOOKBACK)
        )
        asked = self._pending_request(events)
        decide = self._decider(actuator, sensor_readings)
        decision = decide(actuator if asked is None else self._as_requested(actuator, asked))
        already_asked = False
        if asked is not None:
            wanted = self._still_wanted(actuator, asked, decide)
            if decision is not None and wanted is not None and self._rank(wanted) > self._rank(decision):
                # A schedule wants "on" beyond a rule's off threshold: carrying it out would only bring the
                # rule's request back, and so on every tick. The rule holds; between equals "off" does.
                decision = None
            if (
                decision is None
                and actuator.protocol == ActuatorProtocol.HOME_ASSISTANT
                and not self._stopped_since(asked, events)
            ):
                # Nothing new to ask for, but Home Assistant may be back: send the command again as long as
                # the automation still wants it.
                decision = wanted or self._backed_by_its_rule(actuator, asked, sensor_readings)
                already_asked = decision is not None
        if decision is None:
            return None
        is_rule = decision.source in (ControlEventSource.RULE, ControlEventSource.SAFETY)
        is_schedule = decision.source == ControlEventSource.SCHEDULE
        # Loop path: never raise on an unsafe numeric value — skip + log so one
        # misconfigured actuator can't abort the periodic evaluation of the rest.
        return self._dispatch(
            actuator,
            decision.command,
            decision.value,
            decision.source,
            triggered_by_rule_key=decision.source_key if is_rule else None,
            triggered_by_schedule_key=decision.source_key if is_schedule else None,
            sensor_reading=decision.sensor_reading,
            on_unsafe_value="skip",
            automatic=True,
            already_asked=already_asked,
            # A failed stop does not answer for the same request of the loop, which has to be recorded itself.
            newest=next((event for event in events if event.success or event.notes != _EMERGENCY_NOTE), None),
        )

    def _decider(
        self, actuator: Actuator, sensor_readings: dict[str, float]
    ) -> Callable[[Actuator], DesiredState | None]:
        """The automation's decision for a view of the actuator; ``None`` when that view already fits."""
        rules = self._repo.list_active_rules(actuator.key or "")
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
    def _rank(decision: DesiredState) -> tuple[int, bool]:
        return decision.priority, target_state(decision.command, decision.value) == "off"

    @staticmethod
    def _pending_request(events: list[ControlEvent]) -> ControlEvent | None:
        """The last command a person was asked to carry out, unless a later one reached the device.

        A failed command nobody was told about (its task could not be stored, or the tenant was closed)
        asked for nothing. An emergency stop is not counted: compared with its "off", an active schedule
        would ask for "on" at the next tick (the lock itself is #3471). ``events``: newest first.
        """
        for event in events:
            if event.success:
                return None
            if event.event_source == ControlEventSource.FALLBACK_TASK and event.notes != _EMERGENCY_NOTE:
                return event
        return None

    @staticmethod
    def _stopped_since(asked: ControlEvent, events: list[ControlEvent]) -> bool:
        """Whether an emergency stop after ``asked`` wanted the opposite, so that it must not be sent again."""
        newer = events[: events.index(asked)]
        state = target_state(asked.command, asked.value)
        return any(
            event.notes == _EMERGENCY_NOTE and target_state(event.command, event.value) != state for event in newer
        )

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
        self, actuator: Actuator, asked: ControlEvent, sensor_readings: dict[str, float]
    ) -> DesiredState | None:
        """``asked`` again if its rule would leave it as it is: inside its band a rule asks for nothing new."""
        state = target_state(asked.command, asked.value)
        for rule in self._repo.list_active_rules(actuator.key or "") if asked.triggered_by_rule_key else ():
            if rule.key == asked.triggered_by_rule_key and self._engine.rule_still_backs(rule, state, sensor_readings):
                return DesiredState(
                    command=asked.command,
                    value=asked.value,
                    state=state,
                    source=ControlEventSource.SAFETY if rule.is_safety_rule else ControlEventSource.RULE,
                    source_key=rule.key,
                    priority=0,
                    sensor_reading=sensor_readings[rule.sensor_parameter],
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
        """
        if actuator.protocol == ActuatorProtocol.MANUAL:
            return None
        rules = [rule for rule in self._repo.list_active_rules(actuator.key or "") if rule.is_safety_rule]
        newest = next(iter(self._repo.list_events(actuator.key or "", actuator.tenant_key, 0, 1)), None)
        safety = self._engine.winning_safety_state(actuator, rules, sensor_readings, self._now())
        if safety is not None:
            if self._engine.is_same_state(actuator, safety):
                return None
            return self._dispatch(
                actuator,
                safety.command,
                safety.value,
                ControlEventSource.SAFETY,
                triggered_by_rule_key=safety.source_key,
                sensor_reading=safety.sensor_reading,
                on_unsafe_value="skip",
                fallback_task=False,
                automatic=True,
                newest=newest,
            )
        if self._engine.a_safety_rule_holds(actuator, rules, sensor_readings):
            return None  # a safety rule switched it on and the reading still calls for it
        if actuator.fail_safe_state == "on":
            return None
        switches_off = actuator.fail_safe_state == "off" or actuator.actuator_type.value in CLOSED_TENANT_OFF_TYPES
        if not switches_off or actuator.current_state == "off":
            return None
        if newest is not None and newest.command == "turn_off":
            return None  # the off was sent (and, if it failed, recorded); not again every tick
        return self._dispatch(
            actuator,
            "turn_off",
            None,
            ControlEventSource.SAFETY,
            on_unsafe_value="skip",
            fallback_task=False,
            automatic=True,
        )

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

    def create_profile(self, profile: PhaseControlProfile, *, tenant_key: str) -> PhaseControlProfile:
        profile.tenant_key = tenant_key
        return self._repo.create_profile(profile)

    def list_profiles(self, is_template: bool | None = None, *, tenant_key: str) -> list[PhaseControlProfile]:
        return self._repo.list_profiles(tenant_key, is_template)

    def get_profile(self, key: str, *, tenant_key: str) -> PhaseControlProfile:
        profile = self._repo.get_profile_or_raise(key)
        verify_tenant_ownership(profile, tenant_key, "PhaseControlProfile")
        return profile

    def update_profile(self, key: str, data: dict[str, Any], *, tenant_key: str) -> PhaseControlProfile:
        profile = self.get_profile(key, tenant_key=tenant_key)
        updated = profile.model_copy(update=data)
        return self._repo.update_profile(key, updated)

    def delete_profile(self, key: str, *, tenant_key: str) -> None:
        self.get_profile(key, tenant_key=tenant_key)
        self._repo.delete_profile(key)

    def apply_profile(self, key: str, location_key: str, *, tenant_key: str) -> dict[str, Any]:
        self.get_profile(key, tenant_key=tenant_key)
        self._verify_location(location_key, tenant_key=tenant_key)
        self._repo.apply_profile_to_location(key, location_key)
        return {"profile_key": key, "location_key": location_key, "applied": True}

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

    def emergency_stop(self, scenario: str, user: str, *, tenant_key: str) -> dict[str, Any]:
        """Switch off the actuators affected by a predefined emergency scenario.

        ``stopped``/``forced_on`` name only devices whose command was handed over. Every other
        affected device is in ``failed`` and must be switched by hand; ``task_created`` is the
        subset of ``failed`` a manual task exists for (REQ-018 §1, #3463).
        """
        affected_types = _EMERGENCY_SCENARIOS.get(scenario)
        if affected_types is None:
            raise ValidationError(f"Unknown emergency-stop scenario '{scenario}'.")
        actuators = self._repo.list_for_tenant(tenant_key)
        stopped: list[str] = []
        forced_on: list[str] = []
        failed: list[str] = []
        task_created: list[str] = []
        for actuator in actuators:
            atype = actuator.actuator_type.value
            command, value, reached = "turn_off", None, stopped
            if atype in affected_types.get("on", ()):
                # Force the device on. Prefer the max numeric level, but only when a validated
                # envelope exists; otherwise force plain ON so the unbounded-numeric invariant
                # (SEC-001) still holds.
                bounded = actuator.min_value is not None and actuator.max_value is not None
                command, value, reached = ("set_value", 100.0, forced_on) if bounded else ("turn_on", None, forced_on)
            elif atype not in affected_types.get("off", ()):
                continue
            key = actuator.key or ""
            # Per-actuator isolation (bulkhead): one repository/dispatch failure
            # must never abort stopping the remaining safety-relevant devices.
            try:
                event = self._dispatch(
                    actuator,
                    command,
                    value,
                    ControlEventSource.SAFETY,
                    triggered_by_user=user,
                    on_unsafe_value="skip",
                    emergency=True,
                )
            except Exception as exc:  # noqa: BLE001 — isolate one device's failure from the rest
                logger.warning(
                    "actuator_emergency_stop_failed",
                    actuator=actuator.key,
                    scenario=scenario,
                    error=loggable_error(exc, user_key=user),
                )
                failed.append(key)
                continue
            if event is not None and event.success:
                reached.append(key)
                continue
            failed.append(key)
            if event is not None and event.event_source == ControlEventSource.FALLBACK_TASK:
                task_created.append(key)
        return {
            "scenario": scenario,
            "stopped": stopped,
            "forced_on": forced_on,
            "failed": failed,
            "task_created": task_created,
        }


# Predefined emergency-stop scenarios (REQ-018 §1).
_EMERGENCY_SCENARIOS: dict[str, dict[str, tuple[str, ...]]] = {
    "water_leak": {"off": ("pump", "irrigation_valve", "dosing_pump")},
    "co2_leak": {"off": ("co2_doser",), "on": ("exhaust_fan",)},
    "fire_alarm": {
        "off": (
            "light",
            "heater",
            "co2_doser",
            "pump",
            "irrigation_valve",
            "dosing_pump",
            "humidifier",
            "dehumidifier",
            "cooler",
            "chiller",
            "air_pump",
            "uv_sterilizer",
            "fogger",
            "generic_switch",
            "exhaust_fan",
            "circulation_fan",
        )
    },
}

#: The device types a closed tenant's hardware is switched off to (REQ-056 §5.2, SEC-003): every type an
#: emergency scenario switches off, minus every type a scenario forces on (ventilation keeps running) and
#: minus the generic switch: its load is unknown and may be a fridge or an aquarium pump, so only the
#: device's own ``fail_safe_state="off"`` switches it off (#3463).
CLOSED_TENANT_OFF_TYPES: frozenset[str] = (
    frozenset(kind for scenario in _EMERGENCY_SCENARIOS.values() for kind in scenario.get("off", ()))
    - frozenset(kind for scenario in _EMERGENCY_SCENARIOS.values() for kind in scenario.get("on", ()))
    - {"generic_switch"}
)
