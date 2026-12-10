"""#3243 — the catch-up of the aggregate refreshes deletes of readings left pending.

A delete of sensor readings (a sensor delete, the ingest race, a tenant erasure) records the refresh of
``sensor_hourly`` and ``sensor_daily`` it owes in the TimescaleDB outbox, in the delete's own transaction
(migration 004). This beat runs those refreshes: oldest row first, hourly before daily, each window clamped to the
retention in force when it runs. A row goes only once both refreshes succeeded; a failed one keeps its windows with
its attempt count and error, and the next run takes it again. Two runs side by side take different rows
(``FOR UPDATE SKIP LOCKED``) one after the other (an advisory lock they share with the tenant import's readings
phase, which holds every refresh off while it writes), and a second run of the same rows finds them gone — so a
redelivered message is harmless (``acks_late``, :mod:`app.tasks.routing`). Rows that keep failing never block newer
ones (never-tried rows come first) and are kept, with their attempt count and last error, until they succeed: there
is no dead-letter. The soft time limit ends a run without counting an attempt.

Without TimescaleDB (``timescaledb_enabled`` off) no delete records anything and the beat is not scheduled; a run
started anyway returns ``skipped``.
"""

from __future__ import annotations

import structlog

from app.config.settings import settings
from app.tasks import celery_app

logger = structlog.get_logger(__name__)

#: The most outbox rows one run takes. A row is one delete's windows; the next run (5 minutes later) takes the rest.
CATCH_UP_BATCH = 50


@celery_app.task(  # type: ignore[untyped-decorator]
    name="app.tasks.aggregate_refresh_tasks.catch_up_aggregate_refreshes"
)
def catch_up_aggregate_refreshes() -> dict[str, object]:
    """Refresh what the deletes of readings left pending (#3243); see the module docstring."""
    if not settings.timescaledb_enabled:
        return {"status": "skipped", "reason": "timescaledb_disabled"}

    from celery.exceptions import SoftTimeLimitExceeded

    from app.common.dependencies import get_observation_repo

    try:
        result = get_observation_repo().process_pending_refreshes(
            limit=CATCH_UP_BATCH, stop_on=(SoftTimeLimitExceeded,)
        )
    except SoftTimeLimitExceeded:
        # The row being refreshed stays untouched (no attempt counted); the next beat takes it again.
        logger.warning("aggregate_refresh_catch_up_time_limit")
        return {"status": "time_limit"}
    if result.refreshed or result.failed or result.deferred:
        logger.info(
            "aggregate_refresh_catch_up_done",
            refreshed=result.refreshed,
            failed=result.failed,
            deferred=result.deferred,
        )
    return {"status": "ok", "refreshed": result.refreshed, "failed": result.failed, "deferred": result.deferred}
