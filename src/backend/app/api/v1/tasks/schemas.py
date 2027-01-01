from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.api.mapping import as_strict_as
from app.api.v1.attachments.schemas import ThumbnailUris
from app.common.enums import ReminderType, TaskOrigin, WorkflowTargetType
from app.domain.models.task import Task, TaskTemplate, WorkflowPhase, WorkflowTemplate
from app.domain.models.task_completion import MAX_BATCH_COMPLETION, TaskCompletionDetails

#: The task keys one batch request may carry (#2757, SEC-004): the documented "at most 200 tasks" of
#: ``POST /tasks/batch/status`` (``MAX_BATCH_COMPLETION``), bounded at the body for every action and for the
#: delete and assign batches too - before, only ``complete`` was bounded, in the service, after parsing.
MAX_BATCH_TASK_KEYS = MAX_BATCH_COMPLETION
#: One task key: ArangoDB generates task keys (numeric strings of at most 20 digits; no code path inserts a task
#: with its own ``_key``, and an import assigns new keys). 64 leaves room and bounds the body; precedent:
#: ``ip_allowlist`` in ``app/api/v1/auth/schemas.py``.
MAX_TASK_KEY_LENGTH = 64
TaskKey = Annotated[str, Field(min_length=1, max_length=MAX_TASK_KEY_LENGTH)]

# ── Checklist ──


ACTIVITY_TO_TASK_CATEGORY: dict[str, str] = {
    "training_hst": "training",
    "training_lst": "training",
    "pruning": "pruning",
    "ausgeizen": "ausgeizen",
    "transplant": "transplant",
    "harvest_prep": "harvest",
    "propagation": "maintenance",
    "inspection": "observation",
    "general": "maintenance",
}


class ChecklistItemSchema(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    done: bool = False
    order: int = Field(default=0, ge=0)


# ── Workflow Templates ──


class WorkflowTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    created_by: str = ""
    version: str = "1.0"
    species_compatible: list[str] = Field(default_factory=list)
    species_key: str | None = None
    growth_system: str | None = None
    difficulty_level: str = "intermediate"
    category: str = "maintenance"
    tags: list[str] = Field(default_factory=list)
    # No ``is_system`` (#2027 review, SEC-B): only the seed writes a system template.
    # Accepted from a tenant it locked the row against its owner (every write path
    # refuses ``is_system``) and, until the #2027 follow-up, kept it through the tenant
    # erasure. Held for every write body by tests/unit/guards/test_request_bodies_accept_no_system_flag.py.
    target_entity_types: list[str] = Field(default_factory=lambda: ["plant_instance"])

    _model_rules = as_strict_as(WorkflowTemplate)


class WorkflowTemplateUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    version: str | None = None
    species_compatible: list[str] | None = None
    growth_system: str | None = None
    difficulty_level: str | None = None
    category: str | None = None
    tags: list[str] | None = None
    target_entity_types: list[str] | None = None


class WorkflowTemplateResponse(BaseModel):
    key: str
    name: str
    description: str | None = None
    created_by: str
    version: str
    species_compatible: list[str]
    growth_system: str | None = None
    difficulty_level: str
    category: str
    tags: list[str]
    is_system: bool
    auto_generated: bool = False
    species_key: str | None = None
    species_name: str = ""
    total_duration_days: int = 0
    assigned_entity_count: int = 0
    target_entity_types: list[str] = Field(default_factory=lambda: ["plant_instance"])
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ── Workflow Phases ──


class WorkflowPhaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    phase_order: int = 0
    duration_days: int = 0
    stress_tolerance: str = ""
    trigger_phase: str | None = None

    _model_rules = as_strict_as(WorkflowPhase)


class WorkflowPhaseUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    phase_order: int | None = None
    duration_days: int | None = None
    stress_tolerance: str | None = None
    trigger_phase: str | None = None


class WorkflowPhaseResponse(BaseModel):
    key: str
    workflow_template_key: str
    name: str
    description: str = ""
    phase_order: int = 0
    duration_days: int = 0
    stress_tolerance: str = ""
    trigger_phase: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class WorkflowPhaseSuggestion(BaseModel):
    name: str
    duration_days: int = 0
    stress_tolerance: str = ""
    trigger_phase: str | None = None
    used_by_species: list[str] = Field(default_factory=list)
    usage_count: int = 0


class PhaseReorderItem(BaseModel):
    key: str
    phase_order: int


class PhaseReorderRequest(BaseModel):
    phases: list[PhaseReorderItem] = Field(min_length=1)


# ── Task Templates ──


class TaskTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    instruction: str = ""
    category: str = "maintenance"
    trigger_type: str = "manual"
    trigger_phase: str | None = None
    days_offset: int = 0
    stress_level: str = "none"
    estimated_duration_minutes: int | None = None
    requires_photo: bool = False
    timer_duration_seconds: int | None = None
    timer_label: str | None = None
    tools_required: list[str] = Field(default_factory=list)
    skill_level: str = "beginner"
    optimal_time_of_day: str | None = None
    workflow_template_key: str | None = None
    workflow_phase_key: str | None = None
    sequence_order: int = 0
    default_checklist: list[ChecklistItemSchema] = Field(default_factory=list)
    require_all_checklist_items: bool = False

    _model_rules = as_strict_as(
        TaskTemplate, translate={"category": lambda sent: ACTIVITY_TO_TASK_CATEGORY.get(sent, sent)}
    )


class TaskTemplateUpdate(BaseModel):
    name: str | None = None
    instruction: str | None = None
    category: str | None = None
    trigger_type: str | None = None
    trigger_phase: str | None = None
    days_offset: int | None = None
    stress_level: str | None = None
    estimated_duration_minutes: int | None = None
    requires_photo: bool | None = None
    timer_duration_seconds: int | None = None
    timer_label: str | None = None
    tools_required: list[str] | None = None
    skill_level: str | None = None
    optimal_time_of_day: str | None = None
    workflow_phase_key: str | None = None
    sequence_order: int | None = None
    default_checklist: list[ChecklistItemSchema] | None = None
    require_all_checklist_items: bool | None = None


class TaskTemplateResponse(BaseModel):
    key: str
    name: str
    name_de: str = ""
    instruction: str
    instruction_de: str = ""
    description: str = ""
    description_de: str = ""
    rationale: str = ""
    rationale_de: str = ""
    category: str
    trigger_type: str
    trigger_phase: str | None = None
    phase_display_name: str = ""
    phase_duration_days: int = 0
    phase_stress_tolerance: str = ""
    days_offset: int
    stress_level: str
    estimated_duration_minutes: int | None = None
    requires_photo: bool
    timer_duration_seconds: int | None = None
    timer_label: str | None = None
    tools_required: list[str]
    skill_level: str
    optimal_time_of_day: str | None = None
    workflow_template_key: str | None = None
    workflow_phase_key: str | None = None
    activity_key: str | None = None
    sequence_order: int
    recovery_days: int = 0
    is_optional: bool = False
    enabled: bool = True
    default_checklist: list[ChecklistItemSchema] = Field(default_factory=list)
    require_all_checklist_items: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ── Tasks ──


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    name_de: str = ""
    instruction: str = ""
    instruction_de: str = ""
    category: str = "maintenance"
    # REQ-006 FreeStyle provenance (#1082). ``origin`` is accepted here but is NOT
    # trusted: the router derives the effective origin from the authenticated
    # principal (interactive user -> forced ``user``; service account -> may set a
    # machine origin), and it clears ``source``/``source_run_ref``/``external_ref``
    # for interactive callers so a human cannot spoof pipeline provenance or write
    # into the (tenant, source) dedup namespace (#1000).
    origin: str = "user"
    source: str = ""
    source_run_ref: str | None = None
    external_ref: str | None = None
    entity_key: str | None = None
    entity_type: str | None = Field(
        default=None,
        description=(
            "What the task hangs off: `plant_instance`, `planting_run`, `location` (a bed or area), `tank` or "
            "`garden_object` (only a compost, water source or storage object, REQ-053 R-7.2). "
            "Any other value is a 422."
        ),
    )
    due_date: datetime | None = None
    scheduled_time: str | None = None
    priority: str = "medium"
    skill_level: str = "beginner"
    stress_level: str = "none"
    estimated_duration_minutes: int | None = None
    requires_photo: bool = False
    timer_duration_seconds: int | None = None
    timer_label: str | None = None
    tags: list[str] = Field(default_factory=list)
    checklist: list[ChecklistItemSchema] = Field(default_factory=list)
    assigned_to_user_key: str | None = None
    recurrence_rule: str | None = None
    recurrence_end_date: datetime | None = None
    trigger_phase: str | None = None
    for_each_plant: bool = Field(
        default=False,
        description=(
            "With `entity_type = location`: create one task per plant standing in the bed instead of one for the "
            "bed (REQ-053 GP-FR-081), in one transaction, and answer the list of the created tasks. At most 200 "
            "plants; a care reminder, a recurring task or a machine-produced task is a 422. A bed without plants "
            "creates nothing."
        ),
    )

    # The origin of the body is never the one of the task, see above.
    _model_rules = as_strict_as(Task, translate={"origin": lambda _: TaskOrigin.USER})


class TaskUpdate(BaseModel):
    """Partial task edit. Every field mirrors its :class:`TaskCreate` constraint.

    ``PUT /tasks/{key}`` ``setattr``s these values straight onto the domain model,
    which does not validate on assignment — so an unconstrained field here is
    written unchecked, and the browser's incidental enforcement disappeared with
    ``noValidate``. ``name`` therefore carries the same bounds as on create.
    """

    name: str | None = Field(default=None, min_length=1, max_length=200)
    instruction: str | None = None
    category: str | None = None
    due_date: datetime | None = None
    scheduled_time: str | None = None
    priority: str | None = None
    skill_level: str | None = None
    stress_level: str | None = None
    estimated_duration_minutes: int | None = None
    requires_photo: bool | None = None
    timer_duration_seconds: int | None = None
    timer_label: str | None = None
    tags: list[str] | None = None
    checklist: list[ChecklistItemSchema] | None = None
    assigned_to_user_key: str | None = None
    recurrence_rule: str | None = None
    recurrence_end_date: datetime | None = None
    trigger_phase_override: str | None = None


class WateringDeferralResponse(BaseModel):
    """Why and from when a watering reminder was deferred (REQ-037 §3.4, F-30)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"original_due_date": "2026-06-14T00:00:00Z", "rain_mm": 12.0, "rain_day": "2026-06-14"}]
        }
    )

    original_due_date: datetime = Field(description="Due date before the first deferral; a restore goes back to it.")
    rain_mm: float | None = Field(
        default=None,
        description="Measured rain that contributed, in mm; null when the soil is moist for another reason.",
    )
    rain_day: date | None = Field(
        default=None, description="Latest day that rain was measured on; null with `rain_mm`."
    )


class TaskResponse(BaseModel):
    key: str
    name: str
    name_de: str = ""
    instruction: str
    instruction_de: str = ""
    category: str
    reminder_type: ReminderType | None = Field(
        default=None,
        description="What a `care_reminder` task reminds of; `null` for every other task.",
    )
    # REQ-006 FreeStyle provenance (#1082). ``origin`` drives the machine-generated
    # badge/filter; ``source``/``source_run_ref`` are shown on the detail page.
    origin: str = "user"
    source: str = ""
    source_run_ref: str | None = None
    external_ref: str | None = None
    entity_key: str | None = None
    entity_type: str | None = Field(
        default=None,
        description="`plant_instance`, `planting_run`, `location`, `tank` or `garden_object`.",
    )
    #: REQ-053 §20.9: a system proposal the user has not accepted yet (pending, shown in its own section).
    suggested: bool = False
    suggestion_reason: str | None = None
    due_date: datetime | None = None
    watering_deferral: WateringDeferralResponse | None = Field(
        default=None,
        description=(
            "Set on a watering reminder or plain-water plan task that was deferred because the soil is still moist "
            "enough (REQ-037)."
        ),
    )
    scheduled_time: str | None = None
    status: str
    priority: str
    skill_level: str = "beginner"
    stress_level: str = "none"
    estimated_duration_minutes: int | None = None
    actual_duration_minutes: int | None = None
    requires_photo: bool
    photo_refs: list[str]
    timer_duration_seconds: int | None = None
    timer_label: str | None = None
    completion_notes: str | None = None
    difficulty_rating: int | None = None
    quality_rating: int | None = None
    tags: list[str] = Field(default_factory=list)
    checklist: list[ChecklistItemSchema] = Field(default_factory=list)
    assigned_to_user_key: str | None = None
    recurrence_rule: str | None = None
    recurrence_end_date: datetime | None = None
    parent_recurring_task_key: str | None = None
    trigger_phase: str | None = None
    trigger_phase_override: str | None = None
    reopened_at: datetime | None = None
    reopened_from_status: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    activity_key: str | None = None
    template_key: str | None = None
    workflow_execution_key: str | None = None
    watering_event_key: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PhotoUploadResponse(BaseModel):
    url: str
    filename: str
    size_bytes: int


class TaskCompleteRequest(TaskCompletionDetails):
    """The body of ``POST /tasks/{key}/complete`` (GP-API-031).

    The task fields as before, plus the care fields of :class:`TaskCompletionDetails` (``performed_at``,
    ``plant_keys``, ``reason``, ``product_ref`` …) that go into the care-log line when the task is bound to a bed.
    ``extra="forbid"``: ``trigger``, ``task_key``, ``source_ref`` and the performer are the server's (SR-009).
    """

    completion_notes: str | None = None
    actual_duration_minutes: int | None = None
    photo_refs: list[str] = Field(default_factory=list)
    difficulty_rating: int | None = Field(default=None, ge=1, le=5)
    quality_rating: int | None = Field(default=None, ge=1, le=5)
    #: A buffered completion's id (REQ-053 WP 9.3): a replay answers the task this id closed, never a second close.
    client_event_id: UUID | None = None


class TaskCloneRequest(BaseModel):
    target_entity_key: str | None = None
    target_entity_type: str | None = None
    due_date_offset_days: int | None = None


class TaskFanOutRequest(BaseModel):
    """ "For every plant in the bed" (REQ-053 GP-FR-081): clone a bed task onto each plant standing in it."""

    include_children: bool = Field(default=True, description="Also take the plants of the sub-locations below the bed.")
    keep_source: bool = Field(
        default=False,
        description="Keep the bed task open. By default it is skipped ('for every plant' replaces 'for the bed').",
    )


class TaskReopenRequest(BaseModel):
    """Optional body of ``POST /tasks/{key}/reopen``; the action is implied by the endpoint."""

    model_config = ConfigDict(extra="forbid")

    #: The field-mode "Rückgängig" snackbar (GP-FR-149): the task's care-log line is voided with
    #: ``void_reason = undo`` in the same transaction as the reopen.
    undo: bool = False


class SuggestionDismissRequest(BaseModel):
    """Optional body of ``POST /tasks/{key}/dismiss-suggestion`` (REQ-053 GP-API-040)."""

    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"reason": "Rain is forecast for tomorrow"}]}
    )

    #: Why the suggestion is dismissed; stored as the closed task's note (``completion_notes``).
    reason: str | None = Field(default=None, max_length=500, examples=["Rain is forecast for tomorrow"])


# ── Batch Operations ──


class BatchStatusRequest(TaskCompletionDetails):
    """The body of ``POST /tasks/batch/status`` (GP-API-032).

    ``action = complete`` takes the care fields of :class:`TaskCompletionDetails` for every task (one care event per
    task, at most 200 tasks, an unknown or foreign key is a 404 for the whole batch).
    """

    task_keys: list[TaskKey] = Field(min_length=1, max_length=MAX_BATCH_TASK_KEYS)
    action: str = Field(description="start, complete, or skip")
    completion_notes: str | None = None
    client_event_id: UUID | None = Field(
        default=None,
        description=(
            "`complete` only (REQ-053 WP 9.3): the buffered batch's id. Decided per task - a task this batch closed "
            "before counts as succeeded without a second write."
        ),
    )


class BatchReopenRequest(BaseModel):
    """The body of ``POST /tasks/batch/reopen`` (#3015): the undo of a batch completion in one request."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"task_keys": ["task_watering_bed_3", "task_watering_bed_4"], "undo": True}]},
    )

    task_keys: list[TaskKey] = Field(min_length=1, max_length=MAX_BATCH_TASK_KEYS)
    #: As on ``POST /tasks/{key}/reopen`` (GP-FR-149): void each task's care-log line in the same transaction.
    undo: bool = False


class BatchDeleteRequest(BaseModel):
    task_keys: list[TaskKey] = Field(min_length=1, max_length=MAX_BATCH_TASK_KEYS)


class BatchAssignRequest(BaseModel):
    task_keys: list[TaskKey] = Field(min_length=1, max_length=MAX_BATCH_TASK_KEYS)
    assigned_to_user_key: str


class BatchResultItem(BaseModel):
    key: str
    error: str
    #: The stable reason, e.g. `task.already_closed` (REQ-053 WP 9.3); `None` for the actions that name none.
    code: str | None = None


class BatchResponse(BaseModel):
    succeeded: list[str]
    failed: list[BatchResultItem]


# ── Comments ──


class TaskCommentCreate(BaseModel):
    comment_text: str = Field(min_length=1, max_length=2000)


class TaskCommentUpdate(BaseModel):
    comment_text: str = Field(min_length=1, max_length=2000)


class TaskCommentResponse(BaseModel):
    key: str
    task_key: str
    comment_text: str
    created_by: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ── Audit / History ──


class TaskAuditEntryResponse(BaseModel):
    key: str
    task_key: str
    changed_at: datetime | None = None
    changed_by: str
    action: str
    field: str | None = None
    old_value: str | None = None
    new_value: str | None = None


# ── HST Validation ──


class HSTValidateRequest(BaseModel):
    task_name: str
    current_phase: str
    recent_hst_tasks: list[dict] = Field(default_factory=list)
    species_name: str = ""


class HSTRecoveryStatus(BaseModel):
    """Recovery window derived from the most recent High-Stress-Training task."""

    last_task: str
    completed_at: str
    recovery_end: str
    recovered: bool
    days_remaining: int


class HSTValidationResponse(BaseModel):
    """Result of an HST feasibility check for a task in the current phase."""

    can_perform: bool
    reason: str
    recovery_status: HSTRecoveryStatus | None = None


class CareReminderGenerationResult(BaseModel):
    """Counts produced by a manual care-reminder generation run."""

    created: int
    skipped: int


class WorkflowExecutionListItem(BaseModel):
    """A workflow execution enriched with its target entity's display info."""

    key: str
    entity_key: str
    entity_type: str
    entity_name: str
    plant_removed: bool
    species_name: str
    completion_percentage: float
    on_schedule: bool
    started_at: datetime | None = None
    completed_at: datetime | None = None


# ── Workflows ──


class WorkflowInstantiateRequest(BaseModel):
    """Target of a workflow instantiation.

    ``entity_type`` is the closed :class:`WorkflowTargetType` set (#1708): an
    execution on any other type has no owner the execution list can resolve, so
    it was accepted, stored, and then appeared nowhere. Rejected here as a 422
    instead of reaching the domain model.
    """

    entity_key: str = Field(min_length=1, max_length=200)
    entity_type: WorkflowTargetType


class WorkflowExecutionResponse(BaseModel):
    key: str
    workflow_template_key: str
    entity_key: str = ""
    entity_type: str = "plant_instance"
    started_at: datetime | None = None
    completed_at: datetime | None = None
    completion_percentage: float
    on_schedule: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class WorkflowAddTaskRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    instruction: str = ""
    category: str = "maintenance"
    due_date: datetime | None = None
    priority: str = "medium"
    trigger_phase: str | None = None
    estimated_duration_minutes: int | None = None
    tags: list[str] = Field(default_factory=list)
    checklist: list[ChecklistItemSchema] = Field(default_factory=list)

    _model_rules = as_strict_as(Task)


# ── Task Photos (REQ-006, NFR-013) ──


class TaskPhotoResponse(BaseModel):
    """One uploaded task photo, addressed by its attachment (REQ-006, #1339).

    Mirrors ``PlantPhotoResponse``: only the attachment id and stable
    tenant-scoped URIs are exposed, never bucket / backend / storage-key details
    (NFR-013 AC-03/AC-04). ``uri`` is what the completion form carries in
    ``photo_refs``; it is permission-gated, so a client must fetch it
    authenticated rather than pointing an ``<img src>`` at it.
    """

    attachment_id: str
    uri: str
    thumbnail_uris: ThumbnailUris | None = None
    mime_type: str
    byte_size: int
    original_filename: str

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "attachment_id": "917340",
                    "uri": "/api/v1/t/mein-garten/attachments/917340",
                    "thumbnail_uris": {
                        "small": "/api/v1/t/mein-garten/attachments/917340/thumbnails/128",
                        "medium": "/api/v1/t/mein-garten/attachments/917340/thumbnails/512",
                        "large": "/api/v1/t/mein-garten/attachments/917340/thumbnails/1280",
                    },
                    "mime_type": "image/jpeg",
                    "byte_size": 24831,
                    "original_filename": "topping-node-3.jpg",
                }
            ]
        }
    )
