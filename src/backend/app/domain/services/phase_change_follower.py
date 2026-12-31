"""What follows a plant's phase change in its care reminders (ADR-008 F-8 acceptance-4)."""

from __future__ import annotations

from typing import Protocol

import structlog
from celery.exceptions import SoftTimeLimitExceeded

logger = structlog.get_logger(__name__)


class PhaseChangeFollower(Protocol):
    """The care side of a phase change (``CareReminderService.follow_phase_change``)."""

    def __call__(self, plant_key: str, *, previous_phase_key: str | None, tenant_key: str) -> object: ...


def follow_phase_change(
    follower: PhaseChangeFollower | None, plant_key: str, *, previous_phase_key: str | None, tenant_key: str
) -> None:
    """Let the open watering reminder follow a phase that was just stored; every writer of a plant's phase calls it.

    Best effort (NFR-007): the phase stands, whatever happens to the reminder.
    """
    if follower is None:
        return
    try:
        follower(plant_key, previous_phase_key=previous_phase_key, tenant_key=tenant_key)
    except SoftTimeLimitExceeded:
        raise
    except Exception:  # noqa: BLE001 — a reminder problem must not undo or fail the phase change
        logger.warning("phase_change_reminder_not_followed", plant_key=plant_key, exc_info=True)
