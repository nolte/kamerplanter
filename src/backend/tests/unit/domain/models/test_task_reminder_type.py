"""A care task says what it reminds of in a field of its own (#3398).

The type used to live only in the ``"<plant> — <type>"`` tail of the task name,
parsed by the backend in three places and by every client.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.api.mapping import to_response
from app.api.v1.tasks.schemas import TaskResponse
from app.common.enums import ReminderType, TaskCategory
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import build_care_reminder_task


def _built() -> Task:
    return build_care_reminder_task(
        plant_key="p1",
        plant_label="Monstera",
        tenant_key="t1",
        reminder_type=ReminderType.FERTILIZING,
        due_date=datetime(2026, 12, 27, tzinfo=UTC),
    )


def test_the_builder_writes_the_type() -> None:
    assert _built().reminder_type is ReminderType.FERTILIZING


def test_a_renamed_care_task_keeps_its_type() -> None:
    stored = _built().model_dump(by_alias=True) | {"name": "Feed the big one"}

    assert Task(**stored).reminder_type is ReminderType.FERTILIZING


def test_a_row_from_before_the_field_is_read_from_its_name() -> None:
    older = Task(name="Monstera — pest_check", category=TaskCategory.CARE_REMINDER)

    assert older.reminder_type is ReminderType.PEST_CHECK


def test_a_task_that_is_no_care_reminder_has_none_whatever_its_name() -> None:
    assert Task(name="Notes — watering", category=TaskCategory.MAINTENANCE).reminder_type is None


def test_the_response_carries_the_type() -> None:
    task = _built()
    task.key = "task-1"

    assert to_response(task, TaskResponse).reminder_type is ReminderType.FERTILIZING
