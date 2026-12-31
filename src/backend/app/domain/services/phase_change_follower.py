"""What follows a plant's phase change in its care reminders (ADR-008 F-8 acceptance-4)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Protocol

import structlog
from celery.exceptions import SoftTimeLimitExceeded

logger = structlog.get_logger(__name__)


class PhaseChangeFollower(Protocol):
    """The care side of a phase change (``CareReminderService.follow_phase_change``)."""

    def __call__(self, plant_key: str, *, previous_phase_key: str | None, tenant_key: str) -> object: ...


#: Builds the follower of one change. The plants of a run share it, and with it what it reads once per tenant.
type PhaseChangeFollowerFactory = Callable[[], PhaseChangeFollower]


def follow_phase_changes(
    follower: PhaseChangeFollowerFactory | None, previous_phase_keys: Mapping[str, str | None], *, tenant_key: str
) -> None:
    """Let the open watering reminders follow phases that were just stored; every writer of a plant's phase calls it.

    Call it once everything the change writes is stored: whether a nutrient plan waters a plant depends on the phase
    of the run as well. Best effort (NFR-007): the phase stands, whatever happens to a reminder.

    Args:
        previous_phase_keys: Plant key -> the phase the plant stood in before.
    """
    if follower is None or not previous_phase_keys:
        return
    follow: PhaseChangeFollower | None = None
    for plant_key, previous_phase_key in previous_phase_keys.items():
        try:
            follow = follow or follower()
            follow(plant_key, previous_phase_key=previous_phase_key, tenant_key=tenant_key)
        except SoftTimeLimitExceeded:
            raise
        except Exception:  # noqa: BLE001 — a reminder problem must not undo or fail the phase change
            logger.warning("phase_change_reminder_not_followed", plant_key=plant_key, exc_info=True)
