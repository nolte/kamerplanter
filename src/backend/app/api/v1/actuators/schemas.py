"""REQ-018 Environment-control API request/response schemas."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Any

from pydantic import AwareDatetime, BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

from app.api.mapping import as_strict_as
from app.common.enums import (
    ActuatorCapability,
    ActuatorProtocol,
    ActuatorType,
    ControlEventSource,
    EmergencyStopScenario,
    RuleType,
    ScheduleType,
)
from app.domain.engines.control_profile_targets import AppliedControlProfile, ControlProfileProblemCode
from app.domain.engines.emergency_stop_engine import StopDemand
from app.domain.models.actuator import (
    Actuator,
    ControlSchedule,
    HysteresisConfig,
    ManualOverride,
    RuleAction,
    RuleCondition,
    ScheduleEntry,
)
from app.domain.models.garden_phase_targets import PHASE_NAME_MAX_LENGTH

# ── Actuator ─────────────────────────────────────────────────────────────


class ActuatorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    actuator_type: ActuatorType
    protocol: ActuatorProtocol = ActuatorProtocol.HOME_ASSISTANT
    ha_entity_id: str | None = Field(default=None, max_length=200)
    mqtt_command_topic: str | None = Field(default=None, max_length=500)
    mqtt_state_topic: str | None = Field(default=None, max_length=500)
    capabilities: list[ActuatorCapability] = Field(default_factory=lambda: [ActuatorCapability.ON_OFF])
    min_value: float | None = None
    max_value: float | None = None
    unit: str | None = Field(default=None, max_length=20)
    power_watts: float | None = Field(default=None, ge=0, le=100000)
    fail_safe_state: str | None = None
    fail_safe_value: float | None = None
    conflict_group: str | None = Field(default=None, max_length=50)
    installed_on: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    _model_rules = as_strict_as(Actuator)


class ActuatorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    ha_entity_id: str | None = Field(default=None, max_length=200)
    mqtt_command_topic: str | None = Field(default=None, max_length=500)
    mqtt_state_topic: str | None = Field(default=None, max_length=500)
    capabilities: list[ActuatorCapability] | None = None
    min_value: float | None = None
    max_value: float | None = None
    unit: str | None = Field(default=None, max_length=20)
    power_watts: float | None = Field(default=None, ge=0, le=100000)
    fail_safe_state: str | None = None
    fail_safe_value: float | None = None
    conflict_group: str | None = Field(default=None, max_length=50)
    installed_on: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ActuatorResponse(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tenant_key: str
    location_key: str
    name: str
    actuator_type: ActuatorType
    protocol: ActuatorProtocol
    ha_entity_id: str | None = None
    mqtt_command_topic: str | None = None
    mqtt_state_topic: str | None = None
    capabilities: list[ActuatorCapability]
    min_value: float | None = None
    max_value: float | None = None
    unit: str | None = None
    current_state: str | None = None
    current_value: float | None = None
    last_state_change: datetime | None = None
    is_online: bool
    last_seen: datetime | None = None
    power_watts: float | None = None
    fail_safe_state: str | None = None
    fail_safe_value: float | None = None
    conflict_group: str | None = None
    installed_on: date | None = None
    notes: str | None = None

    model_config = {"populate_by_name": True}


# ── Command & override ───────────────────────────────────────────────────


class CommandRequest(BaseModel):
    command: str = Field(pattern=r"^(turn_on|turn_off|set_value)$")
    # SEC-002: reject non-finite numeric values (NaN/Infinity) at the boundary —
    # they would otherwise defeat the comparison-based clamp downstream.
    value: float | None = Field(default=None, allow_inf_nan=False)
    #: The person confirmed a command that contradicts an active emergency stop (409 ``ACTUATOR_LOCKED`` without it).
    confirm_locked: bool = False


class OverrideCreate(BaseModel):
    # Compared with the time of the request, which a time without a zone cannot be.
    expires_at: AwareDatetime
    # SEC-002: reject non-finite override values (NaN/Infinity) at the boundary.
    override_value: float | None = Field(default=None, allow_inf_nan=False)
    override_state: str | None = Field(default=None, pattern=r"^(on|off)$")
    reason: str | None = Field(default=None, max_length=500)

    _model_rules = as_strict_as(ManualOverride, lambda _: {"started_at": datetime.now(UTC), "created_by": "caller"})


class ControlEventResponse(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    actuator_key: str
    location_key: str
    timestamp: datetime | None = None
    event_source: ControlEventSource
    command: str
    value: float | None = None
    previous_state: str | None = None
    new_state: str
    success: bool
    error_message: str | None = None
    triggered_by_rule_key: str | None = None
    triggered_by_schedule_key: str | None = None
    triggered_by_user: str | None = None
    sensor_reading_at_trigger: float | None = None

    model_config = {"populate_by_name": True}


# ── Schedules ────────────────────────────────────────────────────────────


class ScheduleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    schedule_type: ScheduleType = ScheduleType.DAILY
    is_active: bool = True
    priority: int = Field(default=50, ge=1, le=100)
    entries: list[ScheduleEntry] = Field(min_length=1)
    valid_from: date | None = None
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    _model_rules = as_strict_as(ControlSchedule)


class ScheduleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    is_active: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=100)
    entries: list[ScheduleEntry] | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ScheduleResponse(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    actuator_key: str
    name: str
    schedule_type: ScheduleType
    is_active: bool
    priority: int
    entries: list[ScheduleEntry]
    valid_from: date | None = None
    valid_until: date | None = None
    notes: str | None = None

    model_config = {"populate_by_name": True}


# ── Rules ────────────────────────────────────────────────────────────────


class RuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    is_active: bool = True
    priority: int = Field(default=50, ge=1, le=100)
    rule_type: RuleType = RuleType.THRESHOLD
    sensor_parameter: str = Field(min_length=1, max_length=50)
    sensor_location_key: str | None = None
    condition: RuleCondition
    action: RuleAction
    hysteresis: HysteresisConfig
    is_safety_rule: bool = False
    notes: str | None = Field(default=None, max_length=2000)


class RuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    is_active: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=100)
    sensor_parameter: str | None = Field(default=None, min_length=1, max_length=50)
    condition: RuleCondition | None = None
    action: RuleAction | None = None
    hysteresis: HysteresisConfig | None = None
    is_safety_rule: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


class RuleResponse(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    actuator_key: str
    name: str
    is_active: bool
    priority: int
    rule_type: RuleType
    sensor_parameter: str
    sensor_location_key: str | None = None
    condition: RuleCondition
    action: RuleAction
    hysteresis: HysteresisConfig
    is_safety_rule: bool
    notes: str | None = None

    model_config = {"populate_by_name": True}


class RuleTestRequest(BaseModel):
    sensor_readings: dict[str, float] = Field(default_factory=dict)


# ── Phase control profiles ───────────────────────────────────────────────


_SPECIES_KEY = "Species the targets come from. Named together with `phase_name`."
_PHASE_NAME = "Phase of the species, by name, e.g. `vegetative`."
_REFUSED = "Refused with 422: a profile takes its targets from the garden's phase targets of its species and phase."
_OWN_TARGET = "Only for a profile without species and phase; otherwise refused with 422, also as `null`."


class _GardenTargetNames(BaseModel):
    """The names of the garden's phase targets, taken over by mistake: refused with an explanation, never dropped."""

    photoperiod_hours: SkipJsonSchema[Any] = None
    light_ppfd_target: SkipJsonSchema[Any] = None
    temperature_day_c: SkipJsonSchema[Any] = None
    temperature_night_c: SkipJsonSchema[Any] = None
    humidity_day_percent: SkipJsonSchema[Any] = None
    humidity_night_percent: SkipJsonSchema[Any] = None
    vpd_target_kpa: SkipJsonSchema[Any] = None
    co2_ppm: SkipJsonSchema[Any] = None
    no_vpd_target: SkipJsonSchema[Any] = None


class PhaseControlProfileCreate(_GardenTargetNames):
    """A new profile names a species and a phase and takes its targets from the garden's phase targets."""

    name: str = Field(min_length=1, max_length=200)
    #: Optional in the type only, so that the answer to a missing one can say where the targets went.
    species_key: str | None = Field(default=None, min_length=1, description=_SPECIES_KEY)
    phase_name: str | None = Field(
        default=None, min_length=1, max_length=PHASE_NAME_MAX_LENGTH, description=_PHASE_NAME, examples=["vegetative"]
    )
    # Declared to be refused with an explanation: an undeclared field would be dropped without a word.
    target_photoperiod_hours: Any = Field(default=None, deprecated=True, description=_REFUSED)
    target_light_ppfd: Any = Field(default=None, deprecated=True, description=_REFUSED)
    target_temperature_day_c: Any = Field(default=None, deprecated=True, description=_REFUSED)
    target_temperature_night_c: Any = Field(default=None, deprecated=True, description=_REFUSED)
    target_humidity_day_percent: Any = Field(default=None, deprecated=True, description=_REFUSED)
    target_humidity_night_percent: Any = Field(default=None, deprecated=True, description=_REFUSED)
    target_vpd_kpa: Any = Field(default=None, deprecated=True, description=_REFUSED)
    co2_enrichment_ppm: Any = Field(default=None, deprecated=True, description=_REFUSED)
    target_light_dimmer_percent: float | None = Field(default=None, ge=0, le=100)
    co2_only_during_lights_on: bool = True
    co2_min_ppfd_threshold: int | None = Field(default=None, ge=0, le=2000)
    target_dli_mol: float | None = Field(default=None, ge=0, le=65)
    photoperiod_is_critical: bool = False
    dif_target_c: float | None = Field(default=None, ge=-4, le=12)
    irrigation_frequency_per_day: int | None = Field(default=None, ge=0, le=48)
    irrigation_duration_seconds: int | None = Field(default=None, ge=0, le=3600)
    transition_days: int = Field(default=0, ge=0, le=30, description="Stored only; nothing changes gradually yet.")
    is_template: bool = False
    notes: str | None = Field(default=None, max_length=2000)

    model_config = {"json_schema_extra": {"required": ["name", "species_key", "phase_name"]}}


class PhaseControlProfileUpdate(_GardenTargetNames):
    """The fields to change. `null` leaves a device setting as it is."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    species_key: str | None = Field(
        default=None, min_length=1, description=_SPECIES_KEY + " Can be changed, not removed."
    )
    phase_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=PHASE_NAME_MAX_LENGTH,
        description=_PHASE_NAME + " Can be changed, not removed.",
        examples=["vegetative"],
    )
    target_photoperiod_hours: float | None = Field(default=None, ge=0, le=24, description=_OWN_TARGET)
    target_light_ppfd: int | None = Field(default=None, ge=0, le=2000, description=_OWN_TARGET)
    target_temperature_day_c: float | None = Field(default=None, ge=5, le=45, description=_OWN_TARGET)
    target_temperature_night_c: float | None = Field(default=None, ge=5, le=45, description=_OWN_TARGET)
    target_humidity_day_percent: int | None = Field(default=None, ge=0, le=100, description=_OWN_TARGET)
    target_humidity_night_percent: int | None = Field(default=None, ge=0, le=100, description=_OWN_TARGET)
    target_vpd_kpa: float | None = Field(default=None, ge=0, le=5, description=_OWN_TARGET)
    co2_enrichment_ppm: int | None = Field(default=None, ge=0, le=2000, description=_OWN_TARGET)
    target_light_dimmer_percent: float | None = Field(default=None, ge=0, le=100)
    co2_only_during_lights_on: bool | None = None
    co2_min_ppfd_threshold: int | None = Field(default=None, ge=0, le=2000)
    target_dli_mol: float | None = Field(default=None, ge=0, le=65)
    photoperiod_is_critical: bool | None = None
    dif_target_c: float | None = Field(default=None, ge=-4, le=12)
    irrigation_frequency_per_day: int | None = Field(default=None, ge=0, le=48)
    irrigation_duration_seconds: int | None = Field(default=None, ge=0, le=3600)
    transition_days: int | None = Field(
        default=None, ge=0, le=30, description="Stored only; nothing changes gradually yet."
    )
    is_template: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ControlProfileProblemResponse(BaseModel):
    """Why the profile cannot be applied at the moment."""

    code: ControlProfileProblemCode
    field: str = Field(description="The field of the profile it concerns.")
    reason: str = Field(description="English explanation with the value.")
    value: float | None = Field(default=None, description="The value the profile does not accept.")


class PhaseControlProfileResponse(BaseModel):
    """A profile with the targets that apply: the garden's current ones when it names species and phase."""

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str
    name: str
    species_key: str | None = None
    phase_name: str | None = None
    is_linked: bool = Field(
        description="`false` = not linked: a profile from before species and phase were required, with its own targets."
    )
    problems: list[ControlProfileProblemResponse] = Field(
        default_factory=list, description="Empty = the profile can be applied."
    )
    target_photoperiod_hours: float | None = None
    target_light_ppfd: int | None = None
    target_light_dimmer_percent: float | None = None
    target_temperature_day_c: float | None = None
    target_temperature_night_c: float | None = None
    target_humidity_day_percent: int | None = None
    target_humidity_night_percent: int | None = None
    target_vpd_kpa: float | None = None
    co2_enrichment_ppm: int | None = None
    co2_only_during_lights_on: bool
    co2_min_ppfd_threshold: int | None = None
    target_dli_mol: float | None = None
    photoperiod_is_critical: bool
    dif_target_c: float | None = None
    irrigation_frequency_per_day: int | None = None
    irrigation_duration_seconds: int | None = None
    transition_days: int
    is_template: bool
    notes: str | None = None

    model_config = {"populate_by_name": True}


def control_profile_response(applied: AppliedControlProfile) -> PhaseControlProfileResponse:
    stored = applied.profile.model_dump(exclude={"created_at", "updated_at", *applied.targets})
    return PhaseControlProfileResponse.model_validate(
        {
            **stored,
            **applied.targets,
            "is_linked": applied.is_linked,
            "problems": [asdict(problem) for problem in applied.problems],
        }
    )


class ApplyProfileRequest(BaseModel):
    location_key: str = Field(min_length=1)


class EmergencyStopRequest(BaseModel):
    scenario: EmergencyStopScenario


class ActuatorStateResponse(BaseModel):
    """Current state snapshot of an actuator (``GET /actuators/{key}/state``)."""

    actuator_key: str | None = None
    current_state: str | None = None
    current_value: float | None = None
    is_online: bool
    last_state_change: datetime | None = None
    has_override: bool
    #: What an active emergency stop asks of the device; ``None``: not locked.
    emergency_lock: StopDemand | None = None


class ActuatorEventStatsResponse(BaseModel):
    """Aggregated control-event statistics for one actuator."""

    actuator_key: str | None = None
    total_events: int
    switch_cycles: int
    failures: int
    power_watts: float | None = None


class OverrideCreatedResponse(BaseModel):
    """Result of setting a manual override on an actuator."""

    key: str | None = None
    expires_at: datetime | None = None
    is_active: bool


class RuleTestResponse(BaseModel):
    """Dry-run result of evaluating a control rule against supplied readings.

    Only the fields relevant to the evaluated branch are populated: ``reason``
    when no sensor reading was supplied, otherwise the trigger evaluation.
    """

    would_trigger: bool
    sensor_parameter: str
    reason: str | None = None
    command: str | None = None
    value: float | None = None
    current_sensor_value: float | None = None
    on_threshold: float | None = None
    off_threshold: float | None = None


class EmergencyStopResponse(BaseModel):
    """Outcome of an emergency-stop scenario dispatch (actuator keys, REQ-018 §1).

    ``stopped``/``forced_on``: the command was handed over to the device's system.
    ``failed``: the device was not reached and must be switched by hand.
    ``task_created``: the subset of ``failed`` for which a manual task was created.
    """

    scenario: str
    stopped: list[str]
    forced_on: list[str]
    failed: list[str]
    task_created: list[str] = Field(default_factory=list)
    #: ``False``: the stop could not be stored, so the automation is **not** locked.
    automation_locked: bool = True


class ActiveEmergencyStop(BaseModel):
    """One active stop. Who triggered it is not disclosed (data minimisation, REQ-018 §1)."""

    key: str = Field(examples=["4711"])
    scenario: EmergencyStopScenario = Field(examples=["water_leak"])
    triggered_at: datetime = Field(examples=["2026-12-31T10:15:00Z"])


class LockedDevice(BaseModel):
    """A device the active stops lock for the automation."""

    actuator_key: str = Field(examples=["act_1"])
    name: str = Field(examples=["Bewässerungsventil Zelt 1"])
    demand: StopDemand = Field(examples=["off"])
    #: ``True`` only when the demand was confirmed since the stop; otherwise somebody has to check the device.
    fulfilled: bool


class EmergencyStatusResponse(BaseModel):
    """The active emergency stops of the tenant (``GET /emergency-stop``, #3471)."""

    active: bool = Field(examples=[True])
    stops: list[ActiveEmergencyStop]
    devices: list[LockedDevice]


class EmergencyLiftRequest(BaseModel):
    """The stops to lift: the ones the person saw. One triggered meanwhile stays active."""

    stop_keys: list[str] = Field(min_length=1, max_length=200, examples=[["4711"]])
