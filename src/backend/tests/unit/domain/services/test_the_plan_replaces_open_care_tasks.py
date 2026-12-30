"""#3450 review: once a plan waters a run again, the care tasks the automation left open are closed, and only those."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common.enums import ReminderType, TaskCategory, TaskStatus
from app.domain.engines.care_reminder_engine import CareReminderEngine
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.task import Task
from app.domain.services.care_reminder_service import CareReminderService, build_care_reminder_task
from tests.unit.domain.services.care_task_fakes import FakeTaskRepo

NOW = datetime.now(UTC)


def _generated(kind: ReminderType = ReminderType.WATERING, **fields: Any) -> Task:
    task = build_care_reminder_task(
        plant_key="plant", plant_label="Fuchsia", tenant_key="tenant", reminder_type=kind, due_date=NOW
    )
    return task.model_copy(update={"key": kind.value, **fields})


def _run(*tasks: Task, tenant_key: str = "tenant") -> list[TaskStatus]:
    repo, plants = FakeTaskRepo(list(tasks)), MagicMock()
    plants.get_by_key.return_value = PlantInstance.model_construct(key="plant", tenant_key="tenant")
    service = CareReminderService(MagicMock(), CareReminderEngine(), task_repo=repo, plant_repo=plants)
    service.close_care_tasks_replaced_by_the_plan("plant", tenant_key=tenant_key)
    return [TaskStatus(task.status) for task in repo.store]


def test_generated_watering_and_fertilizing_tasks_are_closed() -> None:
    """The plan silences both reminders."""
    assert _run(_generated(), _generated(ReminderType.FERTILIZING), _generated(ReminderType.PEST_CHECK)) == [
        TaskStatus.SKIPPED,
        TaskStatus.SKIPPED,
        TaskStatus.PENDING,
    ]


@pytest.mark.parametrize(
    "fields",
    [
        {"source": ""},
        {"status": TaskStatus.IN_PROGRESS},
        {"reopened_at": NOW},
        {"recurrence_rule": "FREQ=DAILY"},
    ],
    ids=["the user's own or of an older version", "in progress", "reopened by the user", "a series"],
)
def test_a_task_the_user_decided_about_stays_open(fields: dict[str, Any]) -> None:
    assert _run(_generated(**fields)) != [TaskStatus.SKIPPED]


@pytest.mark.parametrize("tenant_key", ["other", ""])
def test_another_tenant_closes_nothing(tenant_key: str) -> None:
    assert _run(_generated(tenant_key=tenant_key), tenant_key=tenant_key) == [TaskStatus.PENDING]


def test_a_task_the_user_creates_is_never_taken_for_a_generated_one() -> None:
    own = Task(
        _key="own",
        name="Fuchsia — watering",
        category=TaskCategory.CARE_REMINDER,
        reminder_type=ReminderType.WATERING,
        entity_key="plant",
        tenant_key="tenant",
        due_date=NOW,
    )

    assert _run(own) == [TaskStatus.PENDING]
