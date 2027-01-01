"""Stateful in-memory task repository for care-reminder behaviour tests (#761/#768).

The care paths compose *complete-then-schedule*: they close the plant's open care
task and then ask the single dedup helper
(:meth:`ITaskRepository.find_open_care_task`) whether a follow-up is still
needed. With a stateless mock that composition looks correct while the real AQL
returns the very task that was just completed — which is how #761/#768 shipped:
the follow-up watering task was never created. Hand-wiring that lookup per
``include_completed_today`` value made the defect *unrepresentable* in a test: the
mock answered ``None`` for the ``True`` lookup while answering the ``False``
lookup with an open task — an impossible pair, because the two form a **superset
relation** in the real AQL (whatever the ``False`` lookup matches, the ``True``
lookup matches as well).

:class:`FakeTaskRepo` therefore models the repository's *state*: a completion is
visible to the very next lookup, exactly as in ArangoDB. It mirrors the AQL
predicate of ``ArangoTaskRepository.find_open_care_task`` — pinned by
``tests/unit/data_access/arango/test_find_open_care_task_repo.py``:

* tenant-scoped (``tenant_key``), entity-scoped (``entity_key``),
* care-reminder category of the asked ``reminder_type`` — the field, or the name's
  tail while a row has none (``collections.care_task_type_aql``, #3398),
* satisfied by ``PENDING``/``IN_PROGRESS`` — or, when
  ``include_completed_today``, by a task completed today (the recency rule),
* newest first (``due_date`` DESC, then insertion order DESC).

The recency rule is evaluated against the **UTC** clock, the same clock the
service stamps ``completed_at`` with, so tests are independent of the runner's
local timezone (in deployment the container clock is UTC, where the query's
``date.today()`` and UTC coincide).
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.common.enums import ReminderType, TaskCategory, TaskStatus
from app.common.exceptions import NotFoundError
from app.domain.models.task import Task
from tests.support.transition_fakes import ManyTasks

#: Sort floor for tasks without a due date (mirrors AQL's null-last ordering).
_NO_DUE_DATE = datetime.min.replace(tzinfo=UTC)

_OPEN_STATUSES = (TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value)


def _as_aware_utc(value: datetime | None) -> datetime:
    """Normalise a (possibly naive) due date so mixed tasks stay sortable."""
    if value is None:
        return _NO_DUE_DATE
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _type_of(task: Task) -> str:
    """The Python reading of ``collections.care_task_type_aql``."""
    return task.reminder_type.value if task.reminder_type is not None else task.name.split("— ")[-1]


class FakeTaskRepo(ManyTasks):
    """In-memory ``ITaskRepository`` slice covering the care-task dedup surface."""

    def __init__(self, tasks: list[Task] | None = None) -> None:
        self.store: list[Task] = list(tasks or [])
        self.created: list[Task] = []
        self.updated: list[Task] = []
        self.lookups: list[dict] = []
        self._keys_issued = len(self.store)

    # ── the single care-task dedup predicate ──
    def find_open_care_task(
        self,
        entity_key: str,
        reminder_type: ReminderType,
        tenant_key: str,
        *,
        include_completed_today: bool = True,
    ) -> Task | None:
        self.lookups.append(
            {
                "entity_key": entity_key,
                "reminder_type": reminder_type,
                "tenant_key": tenant_key,
                "include_completed_today": include_completed_today,
            }
        )
        today = datetime.now(UTC).date()
        matches = [
            task
            for task in self.store
            if task.tenant_key == tenant_key
            and (task.entity_key or "") == entity_key
            and task.category == TaskCategory.CARE_REMINDER.value
            and _type_of(task) == reminder_type.value
            and (
                task.status in _OPEN_STATUSES
                or (
                    include_completed_today
                    and task.status == TaskStatus.COMPLETED.value
                    and task.completed_at is not None
                    and task.completed_at.astimezone(UTC).date() >= today
                )
            )
        ]
        if not matches:
            return None
        newest = max(matches, key=lambda task: (_as_aware_utc(task.due_date), self.store.index(task)))
        # The repository materialises a fresh model per document; returning a copy
        # keeps a caller's in-place mutation invisible until ``update_task`` runs.
        return newest.model_copy(deep=True)

    # ── the watering deferral (F-30) — measured on ArangoDB in tests/integration/test_rain_deferral_chain.py ──
    def _watering(self, tenant_key: str) -> list[Task]:
        return [t for t in self.open_care_tasks(ReminderType.WATERING) if t.tenant_key == tenant_key]

    def list_deferrable_watering_tasks(self, *, tenant_key: str, due_until: datetime) -> list[Task]:
        return [
            t.model_copy(deep=True)
            for t in self._watering(tenant_key)
            if t.status == TaskStatus.PENDING
            and t.due_date is not None
            and (_as_aware_utc(t.due_date) <= due_until or t.watering_deferral is not None)
        ]

    def list_open_care_reminders_due(
        self, *, tenant_key: str, due_until: datetime, due_from: datetime | None = None
    ) -> list[Task]:
        return [
            t.model_copy(deep=True)
            for t in self.store
            if t.tenant_key == tenant_key
            and t.category == TaskCategory.CARE_REMINDER
            and t.status in _OPEN_STATUSES
            and t.due_date is not None
            and _as_aware_utc(t.due_date) <= due_until
            and (due_from is None or _as_aware_utc(t.due_date) >= due_from)
        ]

    def list_deferred_watering_tasks(self, *, tenant_key: str) -> list[Task]:
        return [t.model_copy(deep=True) for t in self._watering(tenant_key) if t.watering_deferral is not None]

    def list_deferrable_plan_watering_tasks(self, *, tenant_key: str, due_until: datetime) -> list[Task]:
        return sorted(
            (
                t.model_copy(deep=True)
                for t in self.store
                if t.tenant_key == tenant_key
                and t.category == TaskCategory.FEEDING
                and t.status == TaskStatus.PENDING
                and t.planting_run_key
                and t.name.startswith(f"watering:{t.planting_run_key}:")
                and t.due_date is not None
                and (_as_aware_utc(t.due_date) <= due_until or t.watering_deferral is not None)
            ),
            key=lambda t: (_as_aware_utc(t.due_date), t.key or ""),
        )

    def skip_pending_task(self, task: Task, *, tenant_key: str) -> Task | None:
        return self._write_while_pending(
            task, tenant_key, {"status": TaskStatus.SKIPPED, "completed_at": datetime.now(UTC)}
        )

    def write_pending_due_date(
        self, task: Task, *, tenant_key: str, due_date: datetime, instruction: str
    ) -> Task | None:
        return self._write_while_pending(task, tenant_key, {"due_date": due_date, "instruction": instruction})

    def write_watering_deferral(  # noqa: ANN201
        self, task: Task, *, tenant_key: str, due_date: datetime, deferral, restored_on, status=TaskStatus.PENDING
    ):
        return self._write_while_pending(
            task,
            tenant_key,
            {
                "due_date": due_date,
                "watering_deferral": deferral,
                "deferral_restored_on": restored_on,
                "postponed_from": task.postponed_from,
            },
            status,
        )

    def complete_task_unless_settled(self, task: Task, *, tenant_key: str, completed_at: datetime) -> Task | None:
        for index, stored in enumerate(self.store):
            if stored.key == task.key and stored.tenant_key == tenant_key and stored.status in _OPEN_STATUSES:
                self.store[index] = stored.model_copy(
                    update={"status": TaskStatus.COMPLETED, "completed_at": completed_at}
                )
                return self.store[index].model_copy(deep=True)
        return None

    def _write_while_pending(
        self, task: Task, tenant_key: str, changes: dict, status: str = TaskStatus.PENDING
    ) -> Task | None:
        for index, stored in enumerate(self.store):
            if (
                stored.key == task.key
                and stored.tenant_key == tenant_key
                and stored.status == status
                and _as_aware_utc(stored.due_date) == _as_aware_utc(task.due_date)
                and stored.deferral_restored_on == task.deferral_restored_on
            ):
                self.store[index] = stored.model_copy(update=changes)
                self.updated.append(self.store[index])
                return self.store[index].model_copy(deep=True)
        return None

    def get_task_or_raise(self, key: str) -> Task:
        task = self.get_task(key)
        if task is None:
            raise NotFoundError("Task", key)
        return task

    # ── writes ──
    def create_task(self, task: Task) -> Task:
        stored = task.model_copy(deep=True)
        if not stored.key:
            # Never a key again that a deleted task had, as ArangoDB.
            self._keys_issued = max(self._keys_issued, len(self.store)) + 1
            stored.key = f"task-{self._keys_issued}"
        self.store.append(stored)
        self.created.append(stored)
        return stored.model_copy(deep=True)

    def update_task(self, key: str, task: Task) -> Task:
        for index, existing in enumerate(self.store):
            if existing.key == key:
                self.store[index] = task.model_copy(deep=True)
                self.updated.append(self.store[index])
                return self.store[index].model_copy(deep=True)
        raise AssertionError(f"update_task called for unknown task key {key!r}")

    def get_task(self, key: str) -> Task | None:
        for task in self.store:
            if task.key == key:
                return task.model_copy(deep=True)
        return None

    def get_task_by_key(self, key: str) -> Task | None:
        return self.get_task(key)

    # ── assertions helpers ──
    def open_care_tasks(self, reminder_type: ReminderType) -> list[Task]:
        """Return the still-open tasks of *reminder_type* (test assertion helper)."""
        return [task for task in self.store if _type_of(task) == reminder_type.value and task.status in _OPEN_STATUSES]

    def completed_care_tasks(self, reminder_type: ReminderType) -> list[Task]:
        """Return the completed tasks of *reminder_type* (test assertion helper)."""
        return [
            task
            for task in self.store
            if _type_of(task) == reminder_type.value and task.status == TaskStatus.COMPLETED.value
        ]
