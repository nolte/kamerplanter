"""A reopened recurring task spawns its next occurrence once, not once per completion (#3367).

Completing a recurring task creates the next instance. Reopening leaves that instance in place (it may already be
edited, assigned or done - operator decision 2026-12-25), so the completion that follows the reopen must not create
a second one. The tests drive the service's own entry points - ``complete_task`` / ``reopen_task`` /
``batch_status_change`` - over a repository double that keeps the tasks it is handed, never a helper called directly.
"""

from __future__ import annotations

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.common.enums import ReminderType, TaskCategory
from app.common.exceptions import NotFoundError
from app.domain.models.task import Task
from app.domain.services.task_service import TaskService

TENANT = "tenant-a"
OTHER_TENANT = "tenant-b"


class _TaskStore:
    """The task rows a ``MagicMock`` repository is wired to: what was written is what is read back."""

    def __init__(self) -> None:
        self.rows: dict[str, Task] = {}
        self._next = 0

    def get(self, key: str) -> Task | None:
        row = self.rows.get(key)
        return row.model_copy(deep=True) if row is not None else None

    def get_or_raise(self, key: str) -> Task:
        row = self.get(key)
        if row is None:
            raise NotFoundError("Task", key)
        return row

    def create(self, task: Task) -> Task:
        if task.key is None:
            self._next += 1
            task = task.model_copy(update={"key": f"spawned-{self._next}"})
        self.rows[task.key or ""] = task.model_copy(deep=True)
        return task

    def update(self, key: str, task: Task) -> Task:
        self.rows[key] = task.model_copy(deep=True)
        return task

    def has_follow_up(self, parent_key: str, *, tenant_key: str) -> bool:
        return any(
            row.parent_recurring_task_key == parent_key and row.tenant_key == tenant_key for row in self.rows.values()
        )

    def follow_ups_of(self, parent_key: str) -> list[Task]:
        return [row for row in self.rows.values() if row.parent_recurring_task_key == parent_key]


@pytest.fixture
def store() -> _TaskStore:
    return _TaskStore()


@pytest.fixture
def repo(store: _TaskStore) -> MagicMock:
    repo = MagicMock()
    repo.get_task_by_key.side_effect = store.get
    repo.get_task_or_raise.side_effect = store.get_or_raise
    repo.create_task.side_effect = store.create
    repo.update_task.side_effect = store.update
    repo.has_recurrence_follow_up.side_effect = store.has_follow_up
    repo.get_blocking_tasks.return_value = []
    return repo


@pytest.fixture
def service(repo: MagicMock) -> TaskService:
    return TaskService(repo, MagicMock(), MagicMock())


def _recurring(store: _TaskStore, key: str = "t1", *, tenant_key: str = TENANT) -> Task:
    return store.create(
        Task(key=key, tenant_key=tenant_key, name="Water the bed", status="pending", recurrence_rule="FREQ=DAILY")
    )


def test_completing_a_reopened_recurring_task_creates_no_second_follow_up(
    service: TaskService, store: _TaskStore
) -> None:
    _recurring(store)

    service.complete_task("t1", tenant_key=TENANT)
    assert len(store.follow_ups_of("t1")) == 1  # positive control: the first completion does spawn
    first = store.follow_ups_of("t1")[0]

    service.reopen_task("t1", tenant_key=TENANT)
    assert store.follow_ups_of("t1") == [first]  # the reopen leaves the follow-up in place

    again = service.complete_task("t1", tenant_key=TENANT)

    assert again.status == "completed"
    assert store.follow_ups_of("t1") == [first]


def test_the_batch_completion_of_a_reopened_recurring_task_creates_no_second_follow_up(
    service: TaskService, store: _TaskStore
) -> None:
    _recurring(store)
    service.complete_task("t1", tenant_key=TENANT)
    service.reopen_task("t1", tenant_key=TENANT)

    succeeded, failed = service.batch_status_change(["t1"], "complete", tenant_key=TENANT)

    assert (succeeded, failed) == (["t1"], [])
    assert len(store.follow_ups_of("t1")) == 1


def test_a_reopened_recurring_task_without_a_follow_up_still_spawns_one(
    service: TaskService, store: _TaskStore
) -> None:
    """Skipped, reopened, then done: there is no occurrence yet, so the completion creates the first one."""
    _recurring(store)
    service.skip_task("t1", tenant_key=TENANT)
    assert store.follow_ups_of("t1") == []
    service.reopen_task("t1", tenant_key=TENANT)

    service.complete_task("t1", tenant_key=TENANT)

    assert len(store.follow_ups_of("t1")) == 1


def test_a_deleted_follow_up_is_replaced_by_the_next_completion(service: TaskService, store: _TaskStore) -> None:
    """The rule is "at most one follow-up exists", not "a task spawns once in its life"."""
    _recurring(store)
    service.complete_task("t1", tenant_key=TENANT)
    (first,) = store.follow_ups_of("t1")
    del store.rows[first.key or ""]
    service.reopen_task("t1", tenant_key=TENANT)

    service.complete_task("t1", tenant_key=TENANT)

    assert len(store.follow_ups_of("t1")) == 1


def test_the_follow_up_lookup_is_asked_for_the_tasks_own_tenant(
    service: TaskService, store: _TaskStore, repo: MagicMock
) -> None:
    """Another tenant's row that names the same parent key does not suppress this tenant's follow-up."""
    _recurring(store)
    store.create(Task(key="foreign", tenant_key=OTHER_TENANT, name="Foreign", parent_recurring_task_key="t1"))
    service.skip_task("t1", tenant_key=TENANT)
    service.reopen_task("t1", tenant_key=TENANT)

    service.complete_task("t1", tenant_key=TENANT)

    repo.has_recurrence_follow_up.assert_called_once_with("t1", tenant_key=TENANT)
    assert [row.tenant_key for row in store.follow_ups_of("t1")] == [OTHER_TENANT, TENANT]


def test_a_first_completion_asks_no_follow_up_lookup(service: TaskService, store: _TaskStore, repo: MagicMock) -> None:
    """Only a reopened task can have been completed before; the ordinary completion pays no extra query."""
    _recurring(store)

    service.complete_task("t1", tenant_key=TENANT)

    repo.has_recurrence_follow_up.assert_not_called()
    assert len(store.follow_ups_of("t1")) == 1


def test_a_buffered_completion_of_a_reopened_recurring_task_creates_no_second_follow_up(
    service: TaskService, store: _TaskStore, repo: MagicMock
) -> None:
    """``complete_task_once`` with a client event id shares the follow-ups of the plain completion."""
    repo.find_tasks_by_completion_client_event_ids.return_value = []
    repo.client_event_tombstones.return_value = set()
    _recurring(store)
    service.complete_task("t1", tenant_key=TENANT)
    service.reopen_task("t1", tenant_key=TENANT)

    outcome = service.complete_task_once("t1", tenant_key=TENANT, client_event_id=uuid4())

    assert outcome.task.status == "completed"
    assert len(store.follow_ups_of("t1")) == 1


def test_the_next_occurrence_and_a_clone_keep_the_reminder_type_of_a_renamed_care_task(
    service: TaskService, store: _TaskStore
) -> None:
    """Nothing in the name says "watering" any more, so a copy that dropped the field would lose the type (#3398)."""
    store.create(
        Task(
            key="t1",
            tenant_key=TENANT,
            name="Water the big one",
            category=TaskCategory.CARE_REMINDER,
            reminder_type=ReminderType.WATERING,
            status="pending",
            recurrence_rule="FREQ=DAILY",
        )
    )

    clone = service.clone_task("t1", tenant_key=TENANT)
    service.complete_task("t1", tenant_key=TENANT)

    assert clone.reminder_type is ReminderType.WATERING
    assert [row.reminder_type for row in store.follow_ups_of("t1")] == [ReminderType.WATERING]
