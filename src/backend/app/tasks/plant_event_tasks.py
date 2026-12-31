"""REQ-055 §10.2 (F-26) — backfilling and reconciling the events of plants, on the ``bulk`` queue.

``plant_events.reconcile`` is the nightly beat. It only hands each active garden to ``plant_events.reconcile_tenant``,
which works for a minute at a time and queues its own continuation. ``plant_events.backfill_plant`` is one plant, asked
for by a person or by the first look at its timeline. The rules live in :class:`PlantEventBackfillService`.
"""

from __future__ import annotations

import structlog

from app.common.enums import TenantStatus
from app.tasks import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(  # type: ignore[untyped-decorator]
    name="plant_events.reconcile",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    max_retries=3,
)
def reconcile_plant_events() -> dict[str, int]:
    """Queue the reconciliation of every active garden; the first one that cannot be queued ends the run."""
    from app.common.dependencies import dispatch_plant_event_reconcile, get_tenant_repo

    tenants = sorted(get_tenant_repo().keys_in_status({TenantStatus.ACTIVE}))
    for tenant_key in tenants:
        dispatch_plant_event_reconcile(tenant_key)
    logger.info("plant_event_reconcile_queued", tenants=len(tenants))
    return {"tenants": len(tenants)}


@celery_app.task(  # type: ignore[untyped-decorator]
    name="plant_events.reconcile_tenant",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    max_retries=3,
)
def reconcile_tenant(tenant_key: str, after: str | None = None, token: str | None = None) -> dict[str, int]:
    """One slice of one garden. A garden that is not active is left alone (REQ-056 §5.2)."""
    from app.common.dependencies import get_plant_event_backfill_service

    return {"plants": get_plant_event_backfill_service().reconcile_tenant(tenant_key, after=after, token=token)}


@celery_app.task(  # type: ignore[untyped-decorator]
    name="plant_events.backfill_plant", autoretry_for=(ConnectionError, TimeoutError), retry_backoff=True, max_retries=3
)
def backfill_plant(plant_key: str, tenant_key: str, token: str) -> dict[str, object]:
    """All events of one plant; ``skipped`` when another run has it, or it or its garden is gone."""
    from app.common.dependencies import get_plant_event_backfill_service

    result = get_plant_event_backfill_service().run_plant(plant_key, tenant_key=tenant_key, token=token)
    if result is None:
        return {"status": "skipped"}
    return {"status": "ok" if result.completed else "unfinished", "added": result.added}
