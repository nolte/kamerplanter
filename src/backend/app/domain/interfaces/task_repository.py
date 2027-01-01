from abc import abstractmethod
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from app.common.enums import ReminderType, TaskStatus
from app.common.types import TaskKey, WorkflowExecutionKey, WorkflowTemplateKey
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.task import (
    Task,
    TaskAuditEntry,
    TaskComment,
    TaskTemplate,
    WateringDeferral,
    WorkflowExecution,
    WorkflowPhase,
    WorkflowTemplate,
)


class ITaskRepository(IStoredOwner):
    def stored_task_template_plan(self, key: str) -> str | None:
        """The ``workflow_template_key`` stored on a task template."""
        return None

    # ── WorkflowTemplate CRUD ──
    def stored_workflow_template_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a workflow template."""
        return None

    def stored_task_template_owner(self, key: str) -> str | None:
        """:meth:`stored_owner` of a task template."""
        return None

    def stored_comment_task(self, key: str) -> str | None:
        """The ``task_key`` stored on a comment; a comment names no tenant, its task does."""
        return None

    @abstractmethod
    def get_all_workflow_templates(
        self,
        offset: int = 0,
        limit: int = 50,
        species_key: str | None = None,
        target_entity_type: str | None = None,
        *,
        tenant_key: str | None = None,
    ) -> tuple[list[WorkflowTemplate], int]: ...

    @abstractmethod
    def list_workflow_templates_window(
        self,
        offset: int = 0,
        limit: int = 50,
        species_key: str | None = None,
        target_entity_type: str | None = None,
        *,
        tenant_key: str,
    ) -> list[WorkflowTemplate]:
        """The page of :meth:`get_all_workflow_templates` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_workflow_template_by_key(self, key: WorkflowTemplateKey) -> WorkflowTemplate | None: ...

    @abstractmethod
    def get_workflow_template_or_raise(self, key: WorkflowTemplateKey) -> WorkflowTemplate: ...

    @abstractmethod
    def create_workflow_template(self, template: WorkflowTemplate) -> WorkflowTemplate: ...

    @abstractmethod
    def update_workflow_template(self, key: WorkflowTemplateKey, template: WorkflowTemplate) -> WorkflowTemplate: ...

    @abstractmethod
    def delete_workflow_template(self, key: WorkflowTemplateKey) -> bool: ...

    # ── WorkflowPhase CRUD ──
    @abstractmethod
    def get_phases_for_workflow(self, wf_key: WorkflowTemplateKey) -> list[WorkflowPhase]: ...

    @abstractmethod
    def get_phase_by_key(self, key: str) -> WorkflowPhase | None: ...

    @abstractmethod
    def get_phase_or_raise(self, key: str) -> WorkflowPhase: ...

    @abstractmethod
    def create_phase(self, phase: WorkflowPhase) -> WorkflowPhase: ...

    @abstractmethod
    def update_phase(self, key: str, phase: WorkflowPhase) -> WorkflowPhase: ...

    @abstractmethod
    def delete_phase(self, key: str) -> bool: ...

    @abstractmethod
    def reorder_phases(self, phase_orders: list[dict]) -> list[WorkflowPhase]: ...

    @abstractmethod
    def get_phase_suggestions(self, *, tenant_key: str) -> list[dict]: ...

    # ── TaskTemplate CRUD ──
    @abstractmethod
    def get_task_templates_for_workflow(self, wf_key: WorkflowTemplateKey) -> list[TaskTemplate]: ...

    @abstractmethod
    def get_task_template_by_key(self, key: str) -> TaskTemplate | None: ...

    @abstractmethod
    def get_task_template_or_raise(self, key: str) -> TaskTemplate: ...

    @abstractmethod
    def create_task_template(self, template: TaskTemplate) -> TaskTemplate: ...

    @abstractmethod
    def update_task_template(self, key: str, template: TaskTemplate) -> TaskTemplate: ...

    @abstractmethod
    def delete_task_template(self, key: str) -> bool: ...

    # ── Task CRUD ──
    @abstractmethod
    def get_all_tasks(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        *,
        tenant_key: str,
        origins: Sequence[str] | None = None,
    ) -> tuple[list[Task], int]:
        """Page the tenant's tasks, narrowed by every predicate given (#1503).

        ``tenant_key`` is keyword-only and required (#1533): an omitted one used
        to mean "every tenant", which is one dropped argument away from a
        cross-tenant read, and two Celery beat tasks made exactly that drop.

        ``origins`` is a set membership, not another ``filters`` entry: the
        provenance filter is a partition ("machine-generated" is ``system`` and
        ``pipeline``), and an empty sequence means "nothing matches" rather than
        "no filter".
        """
        ...

    @abstractmethod
    def get_tasks_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
        origins: Sequence[str] | None = None,
    ) -> list[Task]:
        """The page of :meth:`get_all_tasks` without its count query (MT-035, #2131)."""
        ...

    @abstractmethod
    def get_task_by_key(self, key: TaskKey) -> Task | None: ...

    @abstractmethod
    def get_task_or_raise(self, key: TaskKey) -> Task: ...

    @abstractmethod
    def create_task(self, task: Task) -> Task: ...

    @abstractmethod
    def find_task_by_external_ref(self, *, tenant_key: str, source: str, external_ref: str) -> Task | None:
        """Tenant+source-scoped FreeStyle idempotency lookup (#1082 AC-3).

        Returns the newest task matching ``(tenant_key, source, external_ref)`` or
        ``None``. Anchored on ``tenant_key`` AND ``source`` so it is never a
        cross-tenant existence oracle and two producers cannot collide on the same
        ``external_ref``. All three are keyword-only.
        """
        ...

    @abstractmethod
    def has_recurrence_follow_up(self, parent_key: TaskKey, *, tenant_key: str) -> bool:
        """Whether the tenant holds a task spawned as the next occurrence of ``parent_key`` (#3367).

        Matches ``parent_recurring_task_key`` in any status: an occurrence that is done, skipped or reassigned is
        still the one the parent spawned. Anchored on ``tenant_key``.
        """
        ...

    @abstractmethod
    def find_tasks_by_completion_client_event_ids(self, client_event_ids: list[str], *, tenant_key: str) -> list[Task]:
        """The tenant's tasks buffered completions with one of ``client_event_ids`` closed (REQ-053 WP 9.3)."""
        ...

    @abstractmethod
    def client_event_tombstones(self, client_event_ids: list[str], *, tenant_key: str) -> set[str]:
        """The ids among ``client_event_ids`` whose task was deleted since (WP 9.3 tombstones)."""
        ...

    @abstractmethod
    def update_task(self, key: TaskKey, task: Task) -> Task: ...

    @abstractmethod
    def resolve_suggestion(
        self,
        key: TaskKey,
        *,
        tenant_key: str,
        changes: dict[str, Any],
        open_statuses: Sequence[str] | None = None,
    ) -> Task | None:
        """Write ``changes`` onto a suggestion only while it still is one (REQ-053 GP-API-040).

        One statement: the predicate (``tenant_key``, ``suggested == true`` and, if given, ``status`` in
        ``open_statuses``) and the write are evaluated on the same document, so an accept and a dismiss racing on
        the same task cannot both win, and a concurrent edit of the task is never overwritten by a stale copy -
        only the named ``changes`` (stored values: strings, booleans, ``None``) are merged in. ``None`` when the
        predicate no longer holds (or the task is gone); the caller re-reads to name the reason.
        """

    @abstractmethod
    def clear_parked_recurrence(self, key: TaskKey) -> None:
        """Drop ``recurrence_rule_unconvertible`` from the stored task (REQ-053 v1.5 §12.2, #2411 item 4).

        The one-off migration M5 parks a Cron rule it cannot convert in that field and sets ``recurrence_rule`` to
        ``null``; when the owner sets a new RRULE the parked value has been answered. It is no model field and no
        API field; the attribute is removed and a task without one is left as it is.
        """

    @abstractmethod
    def delete_task(self, key: TaskKey) -> bool: ...

    @abstractmethod
    def clear_assignee(self, *, tenant_key: str, user_key: str) -> int:
        """Unassign *user_key* from every task of *tenant_key*; returns how many tasks changed (#2114).

        Run when a membership ends: an account that left (or was removed from) a tenant must not stay the
        assignee of its tasks, or the care-reminder beat goes on notifying it. The same goes for the acting user,
        who is reminded of the task (#3473). Both arguments are required and
        keyword-only - another tenant's tasks of the same account are never touched. Only these two references change;
        the tasks themselves (status, due date, history) stay.
        """

    @abstractmethod
    def get_tasks_for_plant(
        self,
        plant_key: str,
        status: str | None = None,
        *,
        tenant_key: str,
        category: str | None = None,
        origins: Sequence[str] | None = None,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[Task]:
        """Return a plant's tasks inside ``tenant_key`` (#927); a window when ``limit`` is set (MT-035).

        ``tenant_key`` is required and keyword-only; ``plant_key`` alone selects
        across every tenant and arrives from the URL. ``category``/``origins``
        are the queue's optional narrowings (#1503) — declared on this branch as
        well as on :meth:`get_pending_tasks` so a filter the page offers holds
        whichever branch the active scope selects.
        """
        ...

    @abstractmethod
    def get_tasks_for_run(self, run_key: str, status: str | None = None, *, tenant_key: str) -> list[Task]:
        """A run's tasks inside ``tenant_key`` (#952)."""
        ...

    @abstractmethod
    def get_tasks_for_entity(
        self,
        entity_type: str,
        entity_key: str,
        tenant_key: str,
        status: str | None = None,
        *,
        category: str | None = None,
        origins: Sequence[str] | None = None,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[Task]: ...

    @abstractmethod
    def get_pending_tasks(
        self,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
        category: str | None = None,
        origins: Sequence[str] | None = None,
    ) -> tuple[list[Task], int]: ...

    @abstractmethod
    def get_pending_tasks_in_locations(
        self,
        location_keys: Sequence[str],
        limit: int,
        *,
        tenant_key: str,
        category: str | None = None,
        origins: Sequence[str] | None = None,
    ) -> list[Task]:
        """Pending tasks bound to one of ``location_keys`` or to a plant standing in one, inside ``tenant_key``."""
        ...

    @abstractmethod
    def get_clone_entity_keys(self, source_key: str, *, tenant_key: str) -> set[str]:
        """The entities that already hold a clone of ``source_key``, inside ``tenant_key``."""
        ...

    @abstractmethod
    def create_task_cloned_from_edge(self, clone_key: str, source_key: str) -> None:
        """Write the ``task_cloned_from`` edge clone → source."""
        ...

    @abstractmethod
    def create_tasks_atomic(self, tasks: Sequence[Task], *, tenant_key: str) -> list[Task]:
        """Insert ``tasks`` with their ``has_task`` edges in ONE transaction: all of them, or none (#2462).

        Every task must carry ``tenant_key``; a task of another tenant raises ``ValueError`` and writes nothing.
        """
        ...

    @abstractmethod
    def list_deferrable_watering_tasks(self, *, tenant_key: str, due_until: datetime) -> list[Task]:
        """The pending watering reminders of one tenant due by *due_until*, plus every pending deferred one (F-30)."""
        ...

    @abstractmethod
    def list_deferred_watering_tasks(self, *, tenant_key: str) -> list[Task]:
        """The open watering reminders of one tenant that carry a deferral (F-30)."""
        ...

    @abstractmethod
    def list_deferrable_plan_watering_tasks(self, *, tenant_key: str, due_until: datetime) -> list[Task]:
        """The pending tasks from the watering plans of one tenant's runs due by *due_until*, plus every pending
        deferred one (F-30 acceptance-8); whether one is a plain water application is for the caller to decide."""
        ...

    @abstractmethod
    def skip_pending_task(self, task: Task, *, tenant_key: str) -> Task | None:
        """Close *task* as ``skipped`` in ONE conditional statement (F-30 acceptance-8, #3446).

        Writes only while the stored task is still *tenant_key*'s, pending and on the due date it was read with;
        otherwise nothing is written and ``None`` is returned.
        """
        ...

    @abstractmethod
    def write_pending_instruction(self, task: Task, *, tenant_key: str, instruction: str) -> Task | None:
        """Replace the instruction of *task* under the condition of :meth:`skip_pending_task` (#3450)."""
        ...

    @abstractmethod
    def write_pending_due_date(
        self, task: Task, *, tenant_key: str, due_date: datetime, instruction: str
    ) -> Task | None:
        """Move *task* to *due_date* under the condition of :meth:`skip_pending_task` (F-8).

        Only the date and the instruction change; a task completed, started or moved since *task* was read stays.
        """
        ...

    @abstractmethod
    def complete_task_unless_settled(self, task: Task, *, tenant_key: str, completed_at: datetime) -> Task | None:
        """Complete *task* in ONE conditional statement (#3450).

        Writes only while the stored task is *tenant_key*'s and neither completed nor skipped; otherwise nothing is
        written and ``None`` is returned, so what the user did meanwhile stays.
        """
        ...

    @abstractmethod
    def complete_tasks_unless_settled(
        self, tasks: Sequence[Task], *, tenant_key: str, completed_at: datetime
    ) -> list[Task]:
        """:meth:`complete_task_unless_settled` for many tasks in one statement; answers those it completed.

        For the completion transition: a task another request is writing at this moment is a
        :class:`WriteConflictError` and takes everything back, it is not passed over (#3493).
        """
        ...

    @abstractmethod
    def create_plan_task(self, task: Task) -> Task | None:
        """Create a task of a run's watering plan once per tenant and name; ``None`` when it exists (#3450).

        Two workers that generate at the same time get the same document key, so the second insert is refused.
        """
        ...

    @abstractmethod
    def write_watering_deferral(
        self,
        task: Task,
        *,
        tenant_key: str,
        due_date: datetime,
        deferral: WateringDeferral | None,
        restored_on: date | None,
        status: TaskStatus = TaskStatus.PENDING,
    ) -> Task | None:
        """Move *task* and store its deferral state in ONE conditional statement (F-30).

        Writes only while the stored task is still *tenant_key*'s, in *status*, on the due date and with the
        ``deferral_restored_on`` it was read with; otherwise nothing is written and ``None`` is returned.
        Only the due date, the two deferral fields and ``postponed_from`` (as *task* carries it) change.
        """
        ...

    @abstractmethod
    def get_overdue_tasks(self, *, tenant_key: str) -> list[Task]: ...

    @abstractmethod
    def find_open_task_by_name(self, name: str, *, tenant_key: str) -> Task | None:
        """The tenant's newest still-open task with exactly this ``name`` (#1533).

        The idempotency question of the generators whose task names are
        deterministic keys, answered in the store: tenant-scoped and with no page
        cap for the match to fall off. See the ArangoDB implementation.
        """
        ...

    @abstractmethod
    def find_last_settled_task_by_name(self, name: str, *, tenant_key: str) -> Task | None:
        """The tenant's task with exactly this ``name`` that was completed or skipped last, or ``None`` (#3433)."""
        ...

    @abstractmethod
    def list_open_care_reminders_due(
        self,
        *,
        tenant_key: str,
        due_until: datetime,
        due_from: datetime | None = None,
    ) -> list[Task]:
        """Open care reminders of one tenant due in ``[due_from, due_until]`` (MT-032, #2128).

        Filtered in the store, so a notification beat never loads the tenant's
        other tasks; ``due_from=None`` includes everything overdue.
        """
        ...

    @abstractmethod
    def list_open_tasks_due(self, *, tenant_key: str, due_from: datetime, due_before: datetime) -> list[Task]:
        """Open tasks of one tenant due in ``[due_from, due_before)`` whose reminder is a ``task.due`` (#3473).

        Left out are suggestions nobody accepted and plant-scoped care reminders, which the care path announces.
        """
        ...

    @abstractmethod
    def find_open_care_task(
        self,
        entity_key: str,
        reminder_type: ReminderType,
        tenant_key: str,
        *,
        include_completed_today: bool = True,
    ) -> Task | None:
        """Single tenant-scoped care-reminder idempotency lookup (#509).

        Returns the newest care-reminder task that still "satisfies" the
        reminder for ``(tenant_key, entity_key, reminder_type)``, or ``None``.
        The only care-task dedup predicate — see the ArangoDB implementation.
        """
        ...

    @abstractmethod
    def find_open_care_tasks(
        self, entity_keys: Sequence[str], reminder_type: ReminderType, *, tenant_key: str
    ) -> dict[str, Task]:
        """:meth:`find_open_care_task` without the ones completed today, for many plants in one read: plant -> task."""
        ...

    @abstractmethod
    def get_blocking_tasks(self, task_key: TaskKey) -> list[dict]: ...

    # ── WorkflowExecution ──
    @abstractmethod
    def create_workflow_execution(self, execution: WorkflowExecution) -> WorkflowExecution: ...

    @abstractmethod
    def get_workflow_execution_by_key(
        self, key: WorkflowExecutionKey, *, tenant_key: str
    ) -> WorkflowExecution | None: ...

    @abstractmethod
    def get_workflow_execution_or_raise(self, key: WorkflowExecutionKey, *, tenant_key: str) -> WorkflowExecution: ...

    @abstractmethod
    def update_workflow_execution(
        self,
        key: WorkflowExecutionKey,
        execution: WorkflowExecution,
    ) -> WorkflowExecution: ...

    # ── Comments ──
    @abstractmethod
    def create_comment(self, comment: TaskComment) -> TaskComment: ...

    @abstractmethod
    def get_comments_for_task(self, task_key: str, *, tenant_key: str) -> list[TaskComment]:
        """Return a task's comments, scoped by the parent task's tenant (#927)."""
        ...

    @abstractmethod
    def get_comment_by_key(self, key: str) -> TaskComment | None: ...

    @abstractmethod
    def get_comment_or_raise(self, key: str) -> TaskComment: ...

    @abstractmethod
    def update_comment(self, key: str, comment: TaskComment) -> TaskComment: ...

    @abstractmethod
    def delete_comment(self, key: str) -> bool: ...

    @abstractmethod
    def delete_comments_for_task(self, task_key: str) -> int: ...

    # ── Audit ──
    @abstractmethod
    def create_audit_entry(self, entry: TaskAuditEntry) -> TaskAuditEntry: ...

    @abstractmethod
    def get_audit_entries_for_task(self, task_key: str) -> list[TaskAuditEntry]: ...

    # ── Dormant ──
    @abstractmethod
    def get_dormant_tasks_for_phase(self, plant_key: str, phase_name: str) -> list[Task]:
        """The tasks of the plant's own tenant that wait for ``phase_name``; a task of another one is not started."""

    # ── Activity edge ──
    @abstractmethod
    def create_task_activity_edge(self, task_key: str, activity_key: str) -> None: ...

    # ── Auto-generated workflow lookup ──
    @abstractmethod
    def get_auto_generated_workflow_for_species(
        self,
        species_key: str,
        tenant_key: str = "",
    ) -> WorkflowTemplate | None:
        """Return ``tenant_key``'s private copy of the generated plan, else the shared template.

        A union, not an equality — see the implementation's docstring for why a
        strict tenant predicate matches nothing here (#1003, #324).
        """
        ...

    @abstractmethod
    def delete_task_templates_for_workflow(self, wf_key: str) -> int: ...

    @abstractmethod
    def get_workflow_usage_stats(
        self, wf_keys: list[str], *, tenant_key: str, language: str = "de"
    ) -> dict[str, dict]: ...

    @abstractmethod
    def get_executions_for_template(
        self, template_key: str, *, tenant_key: str, offset: int = 0, limit: int = 50, language: str = "de"
    ) -> list[dict]: ...

    # ── Shared repository surface ──
    @abstractmethod
    def find_by_field(self, field: str, value: Any) -> list[Task]: ...

    @abstractmethod
    def update_fields(self, key: str, fields: dict[str, Any]) -> Task: ...

    # ── Batch ──
    @abstractmethod
    def batch_get_tasks(self, task_keys: list[str]) -> list[Task]: ...
