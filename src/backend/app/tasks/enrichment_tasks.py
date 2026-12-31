import structlog

from app.common.dependencies import get_enrichment_engine
from app.common.enums import SyncTrigger
from app.common.log_privacy import loggable_error
from app.config.settings import settings
from app.domain.services.adapter_registry import AdapterRegistry
from app.tasks import celery_app

logger = structlog.get_logger()

#: Both tasks serve the schedule only; a sync an admin starts runs in ``EnrichmentService``.
_SWITCHED_OFF = {"status": "skipped", "reason": "enrichment_scheduled_sync_disabled"}


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)  # type: ignore[misc]
def sync_source_task(self, source_key: str, full_sync: bool = False) -> dict:  # type: ignore[no-untyped-def]
    """Sync a single external source."""
    if not settings.enrichment_scheduled_sync_enabled:  # a run queued before the switch went off
        return dict(_SWITCHED_OFF)
    try:
        adapter = AdapterRegistry.get(source_key)
        engine = get_enrichment_engine()
        run = engine.sync_source(adapter, full_sync=full_sync, triggered_by=SyncTrigger.CELERY_SCHEDULE)
        return {
            "source_key": source_key,
            "status": run.status.value,
            "total_processed": run.total_processed,
            "new_mappings": run.new_mappings,
            "updated_mappings": run.updated_mappings,
        }
    except Exception as exc:
        logger.error("sync_source_task_failed", source_key=source_key, error=loggable_error(exc))
        raise self.retry(exc=exc) from exc


@celery_app.task  # type: ignore[misc]
def sync_all_sources_task(full_sync: bool = False) -> dict:  # type: ignore[no-untyped-def]
    """Dispatch sync tasks for all registered sources."""
    if not settings.enrichment_scheduled_sync_enabled:
        return dict(_SWITCHED_OFF)
    keys = AdapterRegistry.all_keys()
    for key in keys:
        sync_source_task.delay(key, full_sync=full_sync)
    return {"dispatched": keys}
