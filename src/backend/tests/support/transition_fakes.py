"""The completion transition over in-memory repositories (F-9): what the transaction does, without a database."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from copy import copy
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock

from app.common.enums import ReminderType
from app.domain.interfaces.task_completion_repository import TransitionContext
from app.domain.models.care_reminder import CareConfirmation
from app.domain.models.task import Task
from app.domain.models.watering_log import WateringLog
from app.domain.services.care_reminder_service import CareAnswered, CareReminderService


@contextmanager
def fake_transition(
    *,
    tasks: Any = None,
    care: Any = None,
    watering_logs: Any = None,
    notifications: Any = None,
    watering_events: Any = None,
    feeding_events: Any = None,
    stores: Sequence[list[Any] | dict[Any, Any]] = (),
) -> Iterator[TransitionContext]:
    """All or nothing: an exception puts every one of ``stores`` back to what it held before."""
    before = [copy(store) for store in stores]
    try:
        yield TransitionContext(tasks, care, watering_logs, notifications, watering_events, feeding_events)
    except BaseException:
        for store, held in zip(stores, before, strict=True):
            store.clear()
            store.extend(held) if isinstance(store, list) else store.update(held)
        raise


class ManyTasks:
    """The writes of a whole run (#3493) for a task double that knows them for one task."""

    def complete_tasks_unless_settled(
        self: Any, tasks: Sequence[Task], *, tenant_key: str, completed_at: datetime
    ) -> list[Task]:
        done = [
            self.complete_task_unless_settled(task, tenant_key=tenant_key, completed_at=completed_at) for task in tasks
        ]
        return [task for task in done if task is not None]

    def find_open_care_tasks(
        self: Any, entity_keys: Sequence[str], reminder_type: ReminderType, *, tenant_key: str
    ) -> dict[str, Task]:
        found = {
            key: self.find_open_care_task(key, reminder_type, tenant_key, include_completed_today=False)
            for key in entity_keys
        }
        return {key: task for key, task in found.items() if task is not None}


def answer_by_log(
    service: CareReminderService,
    plant_key: str,
    confirmation: CareConfirmation | None = None,
    *,
    tenant_key: str,
) -> CareAnswered | None:
    """What an entry in the watering log does to the reminder of one plant, as ``WateringLogService`` drives it."""
    logged_at = confirmation.confirmed_at if confirmation is not None else datetime.now(UTC)
    log = WateringLog(tenant_key=tenant_key, logged_at=logged_at, volume_liters=1.0, plant_keys=[plant_key])
    answer = service.prepare_watering_log_answer(plant_key, log, tenant_key=tenant_key)
    if answer is None:
        return None
    with service.transition(tenant_key=tenant_key, watering_logs=MagicMock()) as context:
        answered = service.write_care_answer(context, answer, tenant_key=tenant_key, watering_log_key="log-1")
    service.learn_from(answered, tenant_key=tenant_key)
    return answered
