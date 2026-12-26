"""F-30 — defer the watering reminders the soil-water balance covers, after every demand computation (REQ-037 §3.4).

Queued by ``compute_irrigation_demand`` at its end, whoever started that run: a weather fetch (scheduled or by hand),
the 06:40 safety net or the morning chain. ``generate_watering_tasks`` queues it as well when it created a task.
Idempotent: a second pass over the same records moves nothing. It has no beat of its own, because without a new demand
record or a new task there is nothing to decide.

In the morning chain (``chain_day`` set) it queues the dispatch of the due reminders once every tenant is done.
"""

from __future__ import annotations

from typing import Any

import structlog
from celery.exceptions import SoftTimeLimitExceeded

from app.common.datetimes import today_utc
from app.common.enums import TenantStatus
from app.common.log_privacy import log_tenant, loggable_error
from app.config.settings import settings
from app.tasks import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(name="app.tasks.watering_deferral_tasks.defer_watering_tasks")  # type: ignore[untyped-decorator]
def defer_watering_tasks(chain_day: str | None = None) -> dict[str, Any]:
    """Defer, re-target or pull forward the watering reminders and plain-water plan tasks of every active tenant."""
    if not settings.weather_enabled or not settings.irrigation_demand_enabled:
        return {"status": "skipped", "reason": "irrigation_demand_disabled"}

    from app.common.dependencies import get_tenant_repo, get_watering_deferral_service

    service = get_watering_deferral_service()
    today = today_utc()
    examined = moved = failed = 0
    # REQ-056 §5.2 — nothing is written into a tenant that is not ``active``.
    for tenant_key in sorted(get_tenant_repo().keys_in_status({TenantStatus.ACTIVE})):
        try:
            outcome = service.defer_for_tenant(tenant_key=tenant_key, today=today)
        except SoftTimeLimitExceeded:
            raise  # the run's time is up: no dispatch from here, the deadline beat sends
        except Exception as exc:  # noqa: BLE001 — one tenant's failure must not keep the others' reminders
            logger.warning("watering_deferral_tenant_failed", tenant=log_tenant(tenant_key), error=loggable_error(exc))
            failed += 1
            continue
        examined += outcome.examined
        moved += outcome.moved
    logger.info("watering_deferral_complete", examined=examined, moved=moved, failed=failed)
    if chain_day is not None:
        celery_app.send_task("notifications.dispatch_due_care", kwargs={"chain_day": chain_day})
    return {"status": "ok", "examined": examined, "moved": moved, "failed": failed}
