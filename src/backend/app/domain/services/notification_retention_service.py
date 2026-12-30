"""NFR-011 R-48 — old notifications are deleted for good (#3426, operator decision 2026-12-30).

One rule, one Celery beat task (``retention.purge_notifications``): a notification goes 90 days after it was read,
or 180 days after it was created when nobody read it. What stays, and why, is decided in one place,
:meth:`INotificationRepository.purge_expired`. An installation-wide sweep that reads its periods from
:class:`RetentionService` only, runs in batches and logs counts only.
"""

from __future__ import annotations

from datetime import datetime

import structlog

from app.common.held_count import held_undated_count
from app.domain.interfaces.notification_repository import INotificationRepository
from app.domain.services.retention_service import RetentionService

logger = structlog.get_logger()

#: Rows per batch, and batches per run: a run is bounded (a backlog is worked off over several nights).
BATCH_SIZE = 500
MAX_BATCHES = 200


class NotificationRetentionService:
    def __init__(self, notification_repo: INotificationRepository, retention: RetentionService) -> None:
        self._notification_repo = notification_repo
        self._retention = retention

    def purge_notifications(self, now: datetime) -> dict[str, int | None]:
        """Hard-delete the notifications past R-48 and count those whose age cannot be read."""
        read_before = self._retention.notification_read_cutoff(now)
        unread_before = self._retention.notification_unread_cutoff(now)
        purged = 0
        for _ in range(MAX_BATCHES):
            # notification-write-ok: retention: NFR-011 R-48 removes rows by age; no source changed and no row
            # that still follows a source (an open task, a living plant) is selected.
            removed = self._notification_repo.purge_expired(
                read_before=read_before, unread_before=unread_before, batch=BATCH_SIZE
            )
            purged += removed
            if removed < BATCH_SIZE:
                break
        held_undated = held_undated_count(self._notification_repo.count_undated, task="retention.purge_notifications")
        if held_undated:
            logger.warning("retention.held_undated", rule="R-48", held_undated=held_undated)
        logger.info(
            "retention.purge_notifications.completed",
            purged=purged,
            held_undated=held_undated,
            read_days=self._retention.notification_read_days,
            unread_days=self._retention.notification_unread_days,
        )
        return {"purged": purged, "held_undated": held_undated}
