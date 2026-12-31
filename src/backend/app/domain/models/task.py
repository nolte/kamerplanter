from datetime import date, datetime

from pydantic import BaseModel, Field

from app.common.enums import (
    ReminderType,
    SkillLevel,
    StressLevel,
    TaskCategory,
    TaskOrigin,
    TaskPriority,
    TaskStatus,
    TaskTriggerType,
    TimeOfDay,
)


class ChecklistItem(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    done: bool = False
    order: int = Field(default=0, ge=0)


class WorkflowTemplate(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = ""
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    created_by: str = Field(default="", max_length=200)
    #: The account that created the template (spec/privacy ``08`` §3.4, PRIV-E13): set by the server only,
    #: never from a request body (PRIV-705). ``None`` until E13 stamps it; v0111 wrote an explicit
    #: ``null`` on every older template of an active tenant. ``created_by`` stays the free-text label.
    created_by_user_key: str | None = None
    version: str = Field(default="1.0", max_length=20)
    species_compatible: list[str] = Field(default_factory=list)
    growth_system: str | None = None
    difficulty_level: SkillLevel = SkillLevel.INTERMEDIATE
    category: TaskCategory = TaskCategory.MAINTENANCE
    tags: list[str] = Field(default_factory=list)
    is_system: bool = False
    auto_generated: bool = False
    species_key: str | None = None
    lifecycle_key: str | None = None
    phase_sequence_key: str | None = None
    skill_level_filter: str | None = None
    total_duration_days: int = 0
    target_entity_types: list[str] = Field(default_factory=lambda: ["plant_instance"])
    #: The workflow this one was copied from, when it is a copy (#984, #1003).
    #: Written both by the explicit "duplicate first" flow and by the
    #: copy-on-write fork a tenant's first edit of a shared generated plan
    #: produces. Pure provenance — nothing resolves it to reach the source, so a
    #: deleted source leaves a dangling value rather than a broken copy.
    source_workflow_key: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class WorkflowPhase(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    workflow_template_key: str = ""
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    phase_order: int = Field(default=0, ge=0)
    duration_days: int = Field(default=0, ge=0)
    stress_tolerance: str = ""
    trigger_phase: str | None = None
    #: The name the seed file ships this row under; it stays when the row is renamed, so the next start finds the row
    #: again (F-55). Written by the seed loaders, on shared rows only; never part of an answer or of a dump.
    shipped_as: str | None = Field(default=None, exclude=True)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class TaskTemplate(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    #: Owning tenant, or ``""`` for a globally seeded / system template (#965 item 1).
    #: Added so a task template's write can be tenant-verified on the entity itself
    #: rather than only through its parent ``WorkflowTemplate`` — a standalone
    #: template (``workflow_template_key is None``) previously had no anchor at all.
    #: ``""`` follows the hybrid-catalogue convention (``WorkflowTemplate.tenant_key``,
    #: the substrate/fertilizer catalogues): an empty owner is the global row every
    #: tenant may read, instantiate and duplicate (#324). Backfilled by migration
    #: ``v0035`` for rows created before the field existed.
    tenant_key: str = ""
    name: str = Field(min_length=1, max_length=200)
    name_de: str = ""
    instruction: str = ""
    instruction_de: str = ""
    description: str = ""
    description_de: str = ""
    category: TaskCategory = TaskCategory.MAINTENANCE
    trigger_type: TaskTriggerType = TaskTriggerType.MANUAL
    trigger_phase: str | None = None
    days_offset: int = Field(default=0, ge=0)
    stress_level: StressLevel = StressLevel.NONE
    estimated_duration_minutes: int | None = Field(default=None, ge=1)
    requires_photo: bool = False
    timer_duration_seconds: int | None = Field(default=None, ge=1)
    timer_label: str | None = None
    tools_required: list[str] = Field(default_factory=list)
    skill_level: SkillLevel = SkillLevel.BEGINNER
    optimal_time_of_day: TimeOfDay | None = None
    activity_key: str | None = None
    workflow_template_key: str | None = None
    workflow_phase_key: str | None = None
    phase_definition_key: str | None = None
    sequence_order: int = Field(default=0, ge=0)
    default_checklist: list[ChecklistItem] = Field(default_factory=list)
    require_all_checklist_items: bool = False
    rationale: str = ""
    rationale_de: str = ""
    recovery_days: int = 0
    is_optional: bool = False
    enabled: bool = True
    phase_display_name: str = ""
    phase_duration_days: int = 0
    phase_stress_tolerance: str = ""
    #: The task template this one was copied from, when it is a copy (#1003).
    #: Unlike :attr:`WorkflowTemplate.source_workflow_key` this one is *load
    #: bearing*, and it is the reason the field exists at all: after a tenant's
    #: first edit forks a shared generated plan, a client that still holds the
    #: shared plan's keys keeps addressing the originals, and this is what maps
    #: such a key onto the row in the caller's copy that it stands for. Without
    #: it the redirect would have to guess from name and phase.
    source_template_key: str | None = None
    #: The name the seed file ships this row under; it stays when the row is renamed, so the next start finds the row
    #: again (F-55). Written by the seed loaders, on shared rows only; never part of an answer or of a dump.
    shipped_as: str | None = Field(default=None, exclude=True)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class WateringDeferral(BaseModel):
    """Why and from when an open watering reminder was deferred (REQ-037 §3.4, F-30).

    Present on a task from its first deferral until the user restores or re-dates it; it stays while the task is
    due again on its target date, so the original due date survives several deferrals in a row and the confirmation
    of the task can be kept out of the adaptive learning.
    """

    #: The due date before the first deferral; a restore puts the task back on it and no deferral ever moves it earlier.
    original_due_date: datetime
    #: Credited measured rain that contributed, in mm; ``None`` when the soil is still moist for another reason.
    rain_mm: float | None = Field(default=None, gt=0)
    #: The latest day that rain was measured on; set exactly when ``rain_mm`` is.
    rain_day: date | None = None


#: The ``source`` of a task the care automation generated (#3446); see :attr:`Task.is_from_care_automation`.
CARE_AUTOMATION_SOURCE = "care_automation"

#: The ``source`` of a task that asks somebody to switch an actuator by hand (#3463).
ACTUATOR_FALLBACK_SOURCE = "actuator_fallback"

#: The same for the task of an emergency stop, per state it asks for.
ACTUATOR_EMERGENCY_SOURCES = {"off": "actuator_emergency_off", "on": "actuator_emergency_on"}


def reminder_type_spelled_by_name(name: str) -> ReminderType | None:
    """The type a ``"<plant> — <type>"`` task name ends in, or ``None``. For writers only (#3398)."""
    return next((candidate for candidate in ReminderType if name.endswith(f"— {candidate.value}")), None)


class Task(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    tenant_key: str = ""
    name: str = Field(min_length=1, max_length=200)
    name_de: str = ""
    instruction: str = ""
    instruction_de: str = ""
    category: TaskCategory = TaskCategory.MAINTENANCE
    #: What a ``care_reminder`` task reminds of (#3398) — the only thing a reader asks; the name is a label.
    #: Written by the one builder of care tasks and by :meth:`settle_reminder_type`; v0117 filled the older rows.
    #: ``None`` for every other task, and for a care reminder of no known type.
    reminder_type: ReminderType | None = None
    # ── REQ-006 FreeStyle provenance (#1082) — orthogonal to ``category`` ──
    #: Who produced the task. ``USER`` by default, so existing rows and every
    #: interactive create read back as user-authored (additive). Machine
    #: producers (system schedulers, external Goose pipelines via service
    #: accounts) stamp ``SYSTEM``/``PIPELINE``. Server-decided from the
    #: authenticated principal, never from the request body (#1000).
    origin: TaskOrigin = TaskOrigin.USER
    #: Free-form producer id, e.g. ``"goose/leaf-analysis"``. One half of the
    #: idempotency namespace: the FreeStyle dedup lookup is scoped to
    #: ``(tenant_key, source, external_ref)`` so two producers never collide and
    #: it is never a cross-tenant existence oracle.
    source: str = ""
    #: Optional reference to the producer run that emitted the task (a pipeline
    #: run id), surfaced on the task detail page for traceability.
    source_run_ref: str | None = None
    #: Optional producer-supplied dedupe key. Re-posting the same value for the
    #: same ``(tenant_key, source)`` updates the existing task instead of
    #: creating a duplicate (idempotent machine creation, #1082 AC-3).
    external_ref: str | None = None
    # ── REQ-053 §20.9 suggestion flag (migration M3, #2325) — orthogonal to ``origin`` ──
    #: ``True`` for a task the system proposes (rotation hint, succession, phenology)
    #: and the user has not accepted yet; ``False`` for every user-created and every
    #: accepted task. Migration v0095 stamps ``False`` on the stored stock once; a row
    #: imported later from an older archive may still lack it, so an AQL reader
    #: filters null-safe (``t.suggested != true``), never ``== false``.
    suggested: bool = False
    #: Why the system proposed it (short, user-facing); ``None`` unless ``suggested``.
    suggestion_reason: str | None = None
    entity_key: str | None = None
    entity_type: str | None = None
    # Watering/feeding tasks are scoped to a planting run rather than a single
    # plant_instance (a run can contain several instances). Declared explicitly
    # so the value survives ``model_dump`` and is actually persisted — without
    # it Pydantic's default ``extra='ignore'`` silently dropped the field.
    planting_run_key: str | None = None
    due_date: datetime | None = None
    #: The deferral of an open watering reminder or plain-water plan task (F-30); ``None`` on every other task.
    #: Written by :class:`~app.domain.services.watering_deferral_service.WateringDeferralService`, never from a
    #: request body.
    watering_deferral: WateringDeferral | None = None
    #: The UTC day the user took a deferred task back; it is not deferred again on that day (F-30 acceptance-2).
    deferral_restored_on: date | None = None
    #: The day an open care reminder was due before the user first postponed it ("later", REQ-022 §4). Care done from
    #: that day on answers this occurrence, although the task is due later. A date the user sets ends it.
    postponed_from: datetime | None = None
    scheduled_time: str | None = None
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM
    skill_level: SkillLevel = SkillLevel.BEGINNER
    stress_level: StressLevel = StressLevel.NONE
    estimated_duration_minutes: int | None = Field(default=None, ge=1)
    actual_duration_minutes: int | None = Field(default=None, ge=0)
    requires_photo: bool = False
    photo_refs: list[str] = Field(default_factory=list)
    timer_duration_seconds: int | None = Field(default=None, ge=1)
    timer_label: str | None = None
    completion_notes: str | None = None
    difficulty_rating: int | None = Field(default=None, ge=1, le=5)
    quality_rating: int | None = Field(default=None, ge=1, le=5)
    tags: list[str] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    assigned_to_user_key: str | None = None
    #: Who created, started or activated the task and is reminded on its due day (REQ-030 §3.8b, #3473). Set by the
    #: server only and not part of any API schema; ``None`` for a task the instance created by itself.
    acting_user_key: str | None = None
    recurrence_rule: str | None = None
    #: A legacy rule that is neither an RRULE nor a losslessly convertible cron line, parked
    #: unchanged by migration v0097 (#2346); ``recurrence_rule`` is then ``None``. Never written
    #: by the API; the owner sets an RRULE to resume recurrence.
    recurrence_rule_unconvertible: str | None = None
    recurrence_end_date: datetime | None = None
    parent_recurring_task_key: str | None = None
    trigger_phase: str | None = None
    trigger_phase_override: str | None = None
    reopened_at: datetime | None = None
    reopened_from_status: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    #: The id of the buffered write that completed this task (REQ-053 WP 9.3), unique per tenant (sparse index,
    #: v0106). It stays after a reopen: a late replay of that completion answers the task as it is instead of
    #: closing it again over the user's undo. A later completion with an id of its own replaces it.
    completion_client_event_id: str | None = None
    #: The digest of the completion request (:func:`~app.domain.models.client_event.client_event_digest`).
    completion_client_event_digest: str | None = None
    activity_key: str | None = None
    template_key: str | None = None
    workflow_execution_key: str | None = None
    watering_event_key: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @property
    def is_from_care_automation(self) -> bool:
        """Whether the care automation generated this task, so that it may close it again (#3446).

        No API caller can write this pair: an interactive user's ``source`` is cleared, and a service account's task
        never has the origin ``user``. Tasks generated before the marker existed answer ``False``.
        """
        return self.origin == TaskOrigin.USER and self.source == CARE_AUTOMATION_SOURCE

    @property
    def is_from_actuator_fallback(self) -> bool:
        """Whether the environment control created this task, so that it may close it again (#3463).

        Unforgeable for the reason given at :attr:`is_from_care_automation`.
        """
        sources = (ACTUATOR_FALLBACK_SOURCE, *ACTUATOR_EMERGENCY_SOURCES.values())
        return self.origin == TaskOrigin.USER and self.source in sources

    @property
    def was_deferred(self) -> bool:
        """Whether this occurrence was deferred at any time, taken back or not (F-30).

        The interval that ends with its confirmation was stretched by the deferral, not by the user, so it must not
        teach the adaptive interval (REQ-022 §0).
        """
        return self.watering_deferral is not None or self.deferral_restored_on is not None

    @property
    def is_told_by_the_care_path(self) -> bool:
        """Whether the plant's own ``care.<type>`` notification tells about this task, so it gets no ``task.due``.

        The one question both sides ask (REQ-030 §3.8b, #3473): the care path announces exactly these, and
        ``task.due`` every other task. A care reminder of no known type or on anything but a plant is not one.
        """
        return (
            self.category == TaskCategory.CARE_REMINDER
            and self.entity_type == "plant_instance"
            and bool(self.entity_key)
            and self.reminder_type is not None
        )

    def settle_reminder_type(self) -> None:
        """Bring :attr:`reminder_type` in line with the category, on a WRITE of the task (#3398).

        Called by the write paths whose caller states a name and a category but cannot state the type (the task
        API, templates, an import) — never by a reader. Only a ``care_reminder`` has a type. One that has none is
        given the type its ``"<plant> — <type>"`` name spells, once: such a task always counted as that reminder,
        and from here on the field decides, so a later rename does not change it.
        """
        if self.category != TaskCategory.CARE_REMINDER:
            self.reminder_type = None
        elif self.reminder_type is None:
            self.reminder_type = reminder_type_spelled_by_name(self.name)


class TaskComment(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    task_key: str = ""
    comment_text: str = Field(min_length=1, max_length=2000)
    created_by: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class TaskAuditEntry(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    task_key: str = ""
    changed_at: datetime | None = None
    changed_by: str = ""
    action: str = ""
    field: str | None = None
    old_value: str | None = None
    new_value: str | None = None

    model_config = {"populate_by_name": True}


class WorkflowExecution(BaseModel):
    key: str | None = Field(default=None, alias="_key")
    workflow_template_key: str = ""
    entity_key: str = ""
    entity_type: str = "plant_instance"
    started_at: datetime | None = None
    completed_at: datetime | None = None
    completion_percentage: float = Field(default=0, ge=0, le=100)
    on_schedule: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}
