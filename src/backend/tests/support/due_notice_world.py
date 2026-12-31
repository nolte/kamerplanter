"""A garden in memory for the due notifications (#3473): tasks, members and inboxes that keep what is written."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from contextlib import AbstractContextManager
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

from app.common.datetimes import today_utc
from app.common.enums import TenantRole
from app.domain.interfaces.task_completion_repository import TransitionContext
from app.domain.models.notification import Notification
from app.domain.models.task import Task, TaskTemplate, WorkflowExecution, WorkflowTemplate
from app.domain.services.notification_propagation_service import NotificationPropagationService
from app.domain.services.task_service import TaskService
from tests.support.transition_fakes import fake_transition
from tests.unit.domain.services.notification_fakes import FakeNotificationRepo

TENANT = "t1"
OPEN = ("pending", "in_progress")


def noon(days: int = 0) -> datetime:
    """12:00 UTC, *days* from today."""
    return datetime.combine(today_utc() + timedelta(days=days), time(12), tzinfo=UTC)


class Members:
    """The memberships of :data:`TENANT`; a test changes ``roles`` as the tenant service would."""

    def __init__(self, roles: dict[str, TenantRole]) -> None:
        self.roles = dict(roles)
        #: Accounts switched off; their membership stays active.
        self.deactivated: set[str] = set()
        self.reads = 0

    def get_by_user_and_tenant(self, user_key: str, tenant_key: str) -> SimpleNamespace | None:
        self.reads += 1
        role = self.roles.get(user_key)
        if role is None or tenant_key != TENANT:
            return None
        return SimpleNamespace(user_key=user_key, role=role, is_active=True)

    def active_memberships_of(self, *, tenant_key: str) -> list[SimpleNamespace]:
        """Leaves out deactivated accounts, as the repository does."""
        self.reads += 1
        if tenant_key != TENANT:
            return []
        return [
            SimpleNamespace(user_key=key, role=role, is_active=True)
            for key, role in self.roles.items()
            if key not in self.deactivated
        ]


class Tasks:
    """The task store; every read is a copy, as ArangoDB materialises a new model per document."""

    def __init__(self) -> None:
        self.rows: dict[str, Task] = {}
        self.templates: list[TaskTemplate] = []

    def create_task(self, task: Task) -> Task:
        key = task.key or f"task{len(self.rows) + 1}"
        self.rows[key] = task.model_copy(update={"key": key}, deep=True)
        return self.rows[key].model_copy(deep=True)

    def create_tasks_atomic(self, tasks: Sequence[Task], *, tenant_key: str) -> list[Task]:
        return [self.create_task(task) for task in tasks]

    def update_task(self, key: str, task: Task) -> Task:
        self.rows[key] = task.model_copy(update={"key": key}, deep=True)
        return self.rows[key].model_copy(deep=True)

    def get_task_by_key(self, key: str) -> Task | None:
        row = self.rows.get(key)
        return row.model_copy(deep=True) if row else None

    def get_task_or_raise(self, key: str) -> Task:
        return self.rows[key].model_copy(deep=True)

    def find_tasks_by_completion_client_event_ids(self, ids: list[str], *, tenant_key: str) -> list[Task]:
        return [
            row.model_copy(deep=True)
            for row in self.rows.values()
            if row.tenant_key == tenant_key and row.completion_client_event_id in ids
        ]

    def client_event_tombstones(self, _ids: list[str], *, tenant_key: str) -> set[str]:
        return set()

    def delete_task(self, key: str) -> bool:
        return self.rows.pop(key, None) is not None

    def list_open_tasks_due(self, *, tenant_key: str, due_from: datetime, due_before: datetime) -> list[Task]:
        """The filter of ``ArangoTaskRepository.list_open_tasks_due``."""
        return [
            row.model_copy(deep=True)
            for row in self.rows.values()
            if row.tenant_key == tenant_key
            and row.status in OPEN
            and not row.suggested
            and not row.is_told_by_the_care_path
            and row.due_date is not None
            and due_from <= row.due_date < due_before
        ]

    def resolve_suggestion(
        self, key: str, *, tenant_key: str, changes: dict[str, Any], open_statuses: Any = None
    ) -> Task:
        return self.update_task(key, self.rows[key].model_copy(update=changes))

    def get_dormant_tasks_for_phase(self, plant_key: str, phase_name: str) -> list[Task]:
        return [
            row.model_copy(deep=True)
            for row in self.rows.values()
            if row.status == "dormant" and row.entity_key == plant_key and row.trigger_phase == phase_name
        ]

    # A task due at noon is completed late in the afternoon: the service then asks for what depends on it.
    def get_tasks_for_entity(self, _entity_type: str, _entity_key: str, _tenant_key: str) -> list[Task]:
        return []

    def get_blocking_tasks(self, _key: str) -> list[dict[str, Any]]:
        return []

    # What the workflow, the clone and the bed paths ask beside the tasks.
    def get_workflow_template_or_raise(self, key: str) -> WorkflowTemplate:
        return WorkflowTemplate(_key=key, tenant_key=TENANT, name="Workflow")

    def get_workflow_template_by_key(self, key: str) -> WorkflowTemplate:
        return self.get_workflow_template_or_raise(key)

    def get_task_templates_for_workflow(self, _key: str) -> list[TaskTemplate]:
        return self.templates

    def get_task_template_by_key(self, key: str) -> TaskTemplate | None:
        return next((template for template in self.templates if template.key == key), None)

    def get_task_template_or_raise(self, key: str) -> TaskTemplate:
        return next(template for template in self.templates if template.key == key)

    def create_workflow_execution(self, execution: WorkflowExecution) -> WorkflowExecution:
        return execution.model_copy(update={"key": "wfe1"})

    def get_workflow_execution_or_raise(self, key: str, *, tenant_key: str) -> WorkflowExecution:
        return WorkflowExecution(_key=key, entity_key="plant1", entity_type="plant_instance")

    def get_clone_entity_keys(self, _key: str, *, tenant_key: str) -> set[str]:
        return set()

    def has_recurrence_follow_up(self, _key: str, *, tenant_key: str) -> bool:
        return False

    def get_blocking_tasks(self, _key: str) -> list[dict[str, Any]]:
        """Asked once a task is completed late: a task due today is, from noon (UTC) on."""
        return []

    def create_task_cloned_from_edge(self, _clone: str, _source: str) -> None: ...

    def create_task_activity_edge(self, _task: str, _activity: str) -> None: ...

    def clear_parked_recurrence(self, _key: str) -> None: ...


class World:
    """``lead`` and ``grower`` may edit tasks, ``viewer`` may not; ``robot`` is a service account when it joins."""

    def __init__(self) -> None:
        self.members = Members({"lead": TenantRole.LEAD, "grower": TenantRole.GROWER, "viewer": TenantRole.VIEWER})
        self.tasks = Tasks()
        self.inbox = FakeNotificationRepo()
        self.notices = NotificationPropagationService(
            self.inbox,  # type: ignore[arg-type]
            membership_repo=self.members,  # type: ignore[arg-type]
            is_human_account=lambda user_key: user_key != "robot",
        )
        self.care_events, self.completion = MagicMock(), MagicMock()
        self.completion.plants_in_locations.return_value = ["p1", "p2"]
        self.completion.complete.side_effect = self._complete
        self.completion.transition.side_effect = self._transition
        self.service = TaskService(
            self.tasks,  # type: ignore[arg-type]
            MagicMock(),
            MagicMock(),
            notification_propagation=self.notices,
            membership_lookup=self.members.get_by_user_and_tenant,
            care_events=self.care_events,
            completion=self.completion,
        )

    def _transition(self, *, tenant_key: str) -> AbstractContextManager[TransitionContext]:
        return fake_transition(tasks=self.tasks, notifications=self.inbox, stores=[self.tasks.rows])

    def _complete(
        self, writes: Iterable[Any], *, tenant_key: str, follow_up: Callable[[TransitionContext], None] | None = None
    ) -> None:
        with self._transition(tenant_key=tenant_key) as context:
            for write in writes:
                stored = self.tasks.rows[write.task_key].model_dump(by_alias=True)
                self.tasks.rows[write.task_key] = Task(**(stored | write.task_patch))
            if follow_up is not None:
                follow_up(context)

    def task(self, key: str = "a", **fields: Any) -> Task:
        """A stored task that no path announced."""
        defaults: dict[str, Any] = {"key": key, "tenant_key": TENANT, "name": f"Task {key}", "due_date": noon()}
        return self.tasks.create_task(Task(**(defaults | fields)))

    def morning(self) -> int:
        """What the morning dispatch does for the tenant."""
        return self.service.announce_due_tasks(tenant_key=TENANT)

    def due_rows(self, task_key: str | None = None) -> list[Notification]:
        return [
            row
            for row in self.inbox.all_rows()
            if row.notification_type == "task.due" and (task_key is None or row.group_key == f"task.due:{task_key}")
        ]

    def told(self, task_key: str | None = None) -> list[str]:
        """Who has an unread ``task.due``, one entry per row, so a duplicate shows."""
        return sorted(row.user_key for row in self.due_rows(task_key) if row.read_at is None)
