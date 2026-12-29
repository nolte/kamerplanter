"""A care task says what it reminds of in a field of its own (#3398).

The type used to live only in the ``"<plant> — <type>"`` tail of the task name,
parsed by the backend in three places and by every client.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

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


def test_reading_a_task_does_not_parse_its_name() -> None:
    """v0117 fills the stored rows; a model that guessed on every read would hide the ones it could not."""
    assert Task(name="Monstera — pest_check", category=TaskCategory.CARE_REMINDER).reminder_type is None


@pytest.mark.parametrize(
    ("name", "category", "before", "after"),
    [
        ("Monstera — pest_check", TaskCategory.CARE_REMINDER, None, ReminderType.PEST_CHECK),
        ("Monstera — fertilizing", TaskCategory.CARE_REMINDER, ReminderType.WATERING, ReminderType.WATERING),
        ("Tidy up", TaskCategory.CARE_REMINDER, None, None),
        ("Notes — watering", TaskCategory.MAINTENANCE, None, None),
        ("Monstera — watering", TaskCategory.MAINTENANCE, ReminderType.WATERING, None),
    ],
    ids=["typed from the name", "a type stays", "no type in the name", "not a reminder", "no longer a reminder"],
)
def test_a_write_settles_the_type_once(name, category, before, after) -> None:  # noqa: ANN001
    task = Task(name=name, category=category, reminder_type=before)

    task.settle_reminder_type()

    assert task.reminder_type is after


def test_the_response_carries_the_type() -> None:
    task = _built()
    task.key = "task-1"

    assert to_response(task, TaskResponse).reminder_type is ReminderType.FERTILIZING
