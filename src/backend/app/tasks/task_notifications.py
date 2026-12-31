"""The in-app notifications of tasks a beat writes or closes itself (REQ-030 §3.8b, #3473).

Best effort: a beat over many runs and tanks must not end because one notification could not be written.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import structlog
from celery.exceptions import SoftTimeLimitExceeded

if TYPE_CHECKING:
    from app.domain.models.task import Task
    from app.domain.services.notification_propagation_service import NotificationPropagationService

logger = structlog.get_logger(__name__)


def announce_task(task: Task) -> None:
    """Tell its recipients about a task the beat created, if it is due."""
    _follow(task, lambda notifications: notifications.announce_task(task))


def end_task_notifications(task: Task) -> None:
    """Close the notifications of a task nobody has to do any more, so that it does not escalate as overdue."""
    _follow(task, lambda notifications: notifications.on_task_completed(task))


def _follow(task: Task, action: Callable[[NotificationPropagationService], None]) -> None:
    try:
        from app.common.dependencies import get_notification_propagation_service

        action(get_notification_propagation_service())
    except SoftTimeLimitExceeded:
        raise  # an ``Exception`` too: the run is out of time
    except Exception:
        logger.warning("beat_task_notification_failed", task_key=task.key, exc_info=True)
