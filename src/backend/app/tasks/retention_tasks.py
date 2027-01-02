"""Celery tasks for NFR-011 retention policy enforcement.

The retention concerns bundled here, all backed by REQ-025 PrivacyService:

- ``process_data_export`` — fan-out task fired when a user requests a
  GDPR Art. 15/20 export. Walks the user's data, builds a JSON manifest,
  uploads it to object storage (NFR-013), and flips the request to
  ``status=completed`` with the NFR-011 R-05 expiry (default 72 hours,
  ``RETENTION_EXPORT_FILE_RETENTION_HOURS``).
- ``execute_scheduled_erasures`` — daily beat task that hard-deletes
  users whose ErasureRequest passed the NFR-011 R-01 soft-delete grace
  period (default 90 days, ``RETENTION_SOFT_DELETE_RETENTION_DAYS``;
  REQ-025 Art. 17).
- ``run_account_erasure`` — on-demand task dispatched when a platform admin's
  ``DELETE /admin/platform/users/{key}`` is accepted (``202``, #1949); the daily
  ``execute_scheduled_erasures`` is its safety net.
- ``expire_email_change_requests`` — hourly beat task that marks
  unconfirmed email changes past their NFR-011 R-07 ``expires_at``
  (default 24 h, ``RETENTION_EMAIL_CHANGE_RETENTION_HOURS``) as
  ``status=expired``.
- ``expire_data_exports`` — hourly beat task that flips completed
  exports past their ``expires_at`` to ``status=expired`` and removes
  the underlying download.
- ``redispatch_stale_pending_exports`` — hourly safety-net beat task
  that re-enqueues ``process_data_export`` for exports whose original
  dispatch was lost (broker outage or legacy ``pending`` records).
- ``purge_expired_erasure_records`` — daily beat task that hard-deletes
  completed erasure records past the NFR-011 R-06 period (default one
  year after completion, ``RETENTION_ERASURE_AUDIT_RETENTION_YEARS``).
- ``purge_expired_consent_records`` — daily beat task that hard-deletes
  consent records past the NFR-011 R-04 period (default 3 years after
  revocation, ``RETENTION_CONSENT_RETENTION_YEARS``, #1800).
- ``anonymize_consent_ips`` — daily beat task that anonymises the IP
  address of consent records past the NFR-011 R-04a period (default 7
  days after they were recorded, ``RETENTION_CONSENT_IP_ANONYMIZATION_DAYS``,
  #1800) — the R-03 analogue for ``consent_records``.
- ``purge_expired_legal_retention_rows`` — daily beat task that hard-deletes
  the harvest (R-16), treatment (R-17) and inspection (R-18) rows a tenant
  deletion kept, once their legal period is over (#1789).
- ``purge_expired_tenant_erasure_records`` — daily beat task that hard-deletes
  tenant-erasure records past NFR-011 R-06a (#1793).
- ``anonymize_expired_care_events`` — daily beat task that anonymises the care events of the bed log past
  NFR-011 R-25 (five years from ``performed_at``, ``RETENTION_CARE_EVENT_RETENTION_YEARS``; REQ-053 GP-NFR-055).
- ``purge_expired_garden_plan_audit`` — daily beat task that hard-deletes the plan change log past NFR-011
  R-26 (one year, ``RETENTION_GARDEN_PLAN_AUDIT_RETENTION_DAYS``). A separate task from the one above: there is
  no master task (NFR-011 §3.1).
- ``purge_notifications`` — daily beat task that hard-deletes notifications past NFR-011 R-48 (90 days after they
  were read, 180 days after creation when nobody read them; ``RETENTION_NOTIFICATION_READ_DAYS``,
  ``RETENTION_NOTIFICATION_UNREAD_DAYS``, #3426).
- ``purge_plant_identity_addresses`` — daily beat task that frees the addresses of plant profiles: former ones past
  their ``valid_until`` (R-35) and those of deleted profiles after 90 days (R-28; REQ-055 F-39).
- ``purge_social_audit_events`` — daily beat task that hard-deletes the log of the plant profiles past NFR-011 R-31
  (one year).
- ``purge_social_connections`` — daily beat task that hard-deletes linked accounts 30 days after their end (NFR-011
  R-30), and brings their secrets under the newest key (REQ-055 PS-SEC-039).

The actual data-walk, manifest-build, soft/hard-delete and expiry
logic lives in ``PrivacyService``; these tasks are thin schedulers
that bridge Celery to the async service layer. ``expire_email_change_requests``
also hard-deletes (NFR-011 R-07/R-07b, #1800): see its own docstring and
``PrivacyService.expire_email_change_requests``.
"""

from datetime import UTC, datetime, timedelta

import structlog

from app.common.async_bridge import run_async
from app.common.exceptions import WriteConflictError
from app.config.settings import settings
from app.domain.engines.plant_identity_engine import SOCIAL_AUDIT_RETENTION_DAYS
from app.tasks import celery_app
from app.tasks.task_bridge import TaskAttempt, run_async_task

logger = structlog.get_logger(__name__)

STALE_EXPORT_REDISPATCH_AFTER_MINUTES = 15


@run_async_task(  # type: ignore[misc]
    name="retention.process_data_export",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
async def process_data_export(attempt: TaskAttempt, export_key: str) -> dict:
    """Build the export bundle and flip the request to a terminal state.

    Triggered by ``PrivacyService.request_data_export`` via ``.delay`` once the
    request record exists. The ``run_async_task`` decorator bridges the
    coroutine to Celery and logs/re-raises failures.

    **Retry policy (#1666).** The service ends a request as ``failed`` at once
    only for failures a retry would repeat (no bundle can be produced, a domain
    error). An infrastructure failure — object storage, database — propagates
    while attempts remain, so ``autoretry_for`` with backoff actually runs; the
    request stays ``processing`` meanwhile and the retry resumes it
    (``is_retry``). Only the last attempt (``retries == max_retries``) records
    ``failed``. ``attempt`` is the bridge's snapshot of the retry position —
    ``self.request`` would read empty on the coroutine's thread. Before #1666
    the service swallowed every exception, so an outage ended the Art. 15
    request on the first attempt and the declared five retries never fired.
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    result = await service.process_data_export(
        export_key,
        final_attempt=attempt.is_final,
        is_retry=attempt.is_retry,
    )
    status = result.status if result else "unknown"
    # The event name follows the outcome: an operator reading "completed" must
    # be reading a delivered bundle, not a failed or skipped request (#1666).
    if status == "completed":
        logger.info(
            "retention.process_data_export.completed",
            export_key=export_key,
            status=status,
            attempt=attempt.number,
            file_size_bytes=result.file_size_bytes if result else None,
        )
    else:
        logger.warning(
            "retention.process_data_export.not_completed",
            export_key=export_key,
            status=status,
            attempt=attempt.number,
        )
    return {
        "export_key": export_key,
        "status": status,
    }


@run_async_task(  # type: ignore[misc]
    name="retention.execute_scheduled_erasures",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def execute_scheduled_erasures() -> dict:
    """Hard-delete users past their NFR-011 R-01 soft-delete grace period.

    Runs daily. Picks up every ``ErasureRequest`` with
    ``hard_delete_scheduled_at <= now`` and finalises the deletion via
    the PrivacyService erasure pipeline.
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    processed = await service.execute_scheduled_erasures(now=datetime.now(UTC))
    logger.info(
        "retention.execute_scheduled_erasures.completed",
        processed=processed,
    )
    return {"processed": processed}


@run_async_task(  # type: ignore[misc]
    name="retention.run_account_erasure",
)
async def run_account_erasure(erasure_key: str) -> dict:
    """Run one accepted account erasure (#1949), dispatched by ``DELETE /admin/platform/users/{key}``.

    The request recorded the erasure, closed the account and told the other members,
    then answered ``202 Accepted``; this task claims the request atomically and runs
    the declared erasure (object storage, the personal tenants in bounded batches
    with their heartbeat, the ArangoDB plan). A second dispatch, the daily
    :func:`execute_scheduled_erasures` beat and a still-live run all find the claim
    held and do nothing; a run that crashed is claimed again once its claim is stale.
    A failed run is recorded on the request (``partially_completed``, backoff), never
    raised — the broker must not redeliver an erasure the request already retries.
    """

    from app.common.dependencies import get_privacy_service

    return await get_privacy_service().run_account_erasure_task(erasure_key)


@run_async_task(  # type: ignore[misc]
    name="retention.expire_email_change_requests",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def expire_email_change_requests() -> dict:
    """Flip email-change requests past their R-07 ``expires_at`` to ``status=expired``.

    Also hard-deletes (#1800): an unconfirmed request (R-07) once it is past
    ``expires_at``, and a confirmed one (R-07b) once its R-07a revert window has
    elapsed. See ``PrivacyService.expire_email_change_requests``.
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    expired = await service.expire_email_change_requests(now=datetime.now(UTC))
    logger.info(
        "retention.expire_email_change_requests.completed",
        expired=expired,
    )
    return {"expired": expired}


@run_async_task(  # type: ignore[misc]
    name="retention.expire_data_exports",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def expire_data_exports() -> dict:
    """Delete the bundles of exports past their 72-hour expiry, then mark them ``expired``.

    The order is the point (#1767 GDPR-005): a bundle whose delete failed keeps
    its record unexpired and is retried on the next hourly run.

    REQ-056 §8.3 (#2138) — the tenant archives share the rule and the beat (NFR-011 R-05):
    the same run deletes the archives past their window, ends export runs whose heartbeat
    is older than six hours, and purges export/import request records past R-40.
    """

    from app.common.dependencies import get_privacy_service, get_tenant_export_service

    service = get_privacy_service()
    expired = await service.expire_data_exports(now=datetime.now(UTC))
    tenant_exports = await get_tenant_export_service().expire()
    logger.info(
        "retention.expire_data_exports.completed",
        expired=expired,
        tenant_exports=tenant_exports,
    )
    return {"expired": expired, "tenant_exports": tenant_exports}


@run_async_task(  # type: ignore[misc]
    name="retention.purge_expired_erasure_records",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def purge_expired_erasure_records() -> dict:
    """Hard-delete completed erasure records past the NFR-011 R-06 period (#1772).

    Only ``completed`` records whose completion lies more than
    ``settings.retention_erasure_audit_retention_years`` back go; an open
    request is never touched, nor a completed one still carrying a plaintext
    ``user_key`` (held and counted, #1773 review GDPR-006). The service logs
    the counts, never a key.
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    result = await service.purge_expired_erasure_records(now=datetime.now(UTC))
    return {"purged": result.purged, "held_without_tombstone": result.held_without_tombstone}


@run_async_task(  # type: ignore[misc]
    name="retention.purge_expired_consent_records",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def purge_expired_consent_records() -> dict:
    """Hard-delete consent records past the NFR-011 R-04 period (#1800).

    Only a record with a ``revoked_at`` more than
    ``settings.retention_consent_retention_years`` in the past goes; a consent
    never revoked is not selected (it is not a proof still owed, unlike R-06's
    plaintext-key exception — it is simply not due).
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    purged = await service.purge_expired_consent_records(now=datetime.now(UTC))
    return {"purged": purged}


@run_async_task(  # type: ignore[misc]
    name="retention.anonymize_consent_ips",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def anonymize_consent_ips() -> dict:
    """Anonymise the IP address of consent records past the NFR-011 R-04a period (#1800).

    The R-03 analogue for ``consent_records`` instead of ``refresh_tokens``:
    the period is ``settings.retention_consent_ip_anonymization_days`` (default
    7 days after ``granted_at``).
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    # The service already logs "retention.anonymize_consent_ips.completed"
    # (#1800 /code-review) — logging it again here doubled every daily event.
    anonymized = await service.anonymize_consent_ips(now=datetime.now(UTC))
    return {"anonymized": anonymized}


@run_async_task(  # type: ignore[misc]
    name="retention.purge_expired_legal_retention_rows",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def purge_expired_legal_retention_rows() -> dict:
    """Hard-delete the NFR-011 R-16/R-17/R-18 rows of deleted tenants past their period (#1789).

    Only rows whose tenant no longer exists are selected, each with its
    children and edges; the service logs the counts per rule.
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    purged = await service.purge_expired_legal_retention_rows(now=datetime.now(UTC))
    return {"purged": purged}


@celery_app.task(  # type: ignore[untyped-decorator]
    name="retention.anonymize_expired_care_events",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
def anonymize_expired_care_events() -> dict[str, int]:
    """Anonymise the care events past NFR-011 R-25 and delete the photos they held (REQ-053 GP-NFR-055).

    Person fields become the erasure marker, free texts ``[redacted]``; category, time, quantity, bed and plants
    stay for the crop-rotation look-back. ``pest_control`` / ``ipm`` entries wait for the longer PflSchG §11
    period. Idempotent: an anonymised row is not selected again. Logs counts only. A failure is logged with its
    type and re-raised, so ``autoretry_for`` applies as it does for the ``run_async_task`` siblings.
    """

    from app.common.dependencies import get_garden_plan_retention_service

    service = get_garden_plan_retention_service()
    try:
        return run_async(service.anonymize_expired_care_events(now=datetime.now(UTC)))
    except Exception as exc:
        logger.error("retention.anonymize_expired_care_events.failed", error_type=type(exc).__name__)
        raise


@celery_app.task(  # type: ignore[untyped-decorator]
    name="retention.purge_expired_garden_plan_audit",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
def purge_expired_garden_plan_audit() -> dict[str, int]:
    """Hard-delete the garden-plan change log past NFR-011 R-26 (REQ-053 GP-NFR-055, SR-011)."""

    from app.common.dependencies import get_garden_plan_retention_service

    service = get_garden_plan_retention_service()
    try:
        return {"purged": service.purge_expired_garden_plan_audit(now=datetime.now(UTC))}
    except Exception as exc:
        logger.error("retention.purge_expired_garden_plan_audit.failed", error_type=type(exc).__name__)
        raise


@celery_app.task(  # type: ignore[untyped-decorator]
    name="retention.purge_notifications",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
def purge_notifications() -> dict[str, int | None]:
    """Hard-delete the notifications past NFR-011 R-48 (#3426, operator decision 2026-12-30).

    The reminder of an open task or a plant still in the garden stays, whatever its age. Idempotent; logs counts only.
    """

    from app.common.dependencies import get_notification_retention_service

    service = get_notification_retention_service()
    try:
        return service.purge_notifications(now=datetime.now(UTC))
    except Exception as exc:
        logger.error("retention.purge_notifications.failed", error_type=type(exc).__name__)
        raise


@celery_app.task(  # type: ignore[untyped-decorator]
    name="retention.purge_plant_identity_addresses",
    autoretry_for=(ConnectionError, TimeoutError, WriteConflictError),
    max_retries=3,
    default_retry_delay=300,
)
def purge_plant_identity_addresses() -> dict[str, int]:
    """Free the addresses of plant profiles whose time is over (NFR-011 R-28, R-35; REQ-055 §24.2). Idempotent.

    Those of erased gardens too: their locks are deleted (PS-PI-018, F-42).

    Also settles what an older version left of the profiles when it deleted a plant, a garden or an account (F-39).
    """

    from app.common.dependencies import get_plant_identity_repo

    try:
        now = datetime.now(UTC)
        profiles, tombstones = get_plant_identity_repo().purge_addresses(now=now)
        leftovers = get_plant_identity_repo().settle_leftovers(now=now)
        locks = get_plant_identity_repo().purge_address_locks(now=now)
    except Exception as exc:
        logger.error("retention.purge_plant_identity_addresses.failed", error_type=type(exc).__name__)
        raise
    done = {"profiles": profiles, "tombstones": tombstones, "leftovers": leftovers, "locks": locks}
    logger.info("retention.purge_plant_identity_addresses.done", **done)
    return done


@celery_app.task(  # type: ignore[untyped-decorator]
    name="retention.purge_social_audit_events",
    autoretry_for=(ConnectionError, TimeoutError, WriteConflictError),
    max_retries=3,
    default_retry_delay=300,
)
def purge_social_audit_events() -> int:
    """Hard-delete the log of the plant profiles a year after each act (NFR-011 R-31). Idempotent."""

    from app.common.dependencies import get_plant_identity_repo

    try:
        before = datetime.now(UTC) - timedelta(days=SOCIAL_AUDIT_RETENTION_DAYS)
        removed = get_plant_identity_repo().purge_audit(before=before)
    except Exception as exc:
        logger.error("retention.purge_social_audit_events.failed", error_type=type(exc).__name__)
        raise
    logger.info("retention.purge_social_audit_events.done", removed=removed)
    return removed


@celery_app.task(  # type: ignore[untyped-decorator]
    name="retention.purge_social_connections",
    autoretry_for=(ConnectionError, TimeoutError, WriteConflictError),
    max_retries=3,
    default_retry_delay=300,
)
def purge_social_connections() -> dict[str, int]:
    """Delete what is left of a linked account 30 days after its end (NFR-011 R-30). Idempotent; calls no service.

    ``unreadable`` counts the secrets no configured key opens: an operator who changes a key waits until it is zero.
    """

    from app.common.dependencies import get_social_connection_service

    try:
        done = get_social_connection_service().purge(now=datetime.now(UTC))
    except Exception as exc:
        logger.error("retention.purge_social_connections.failed", error_type=type(exc).__name__)
        raise
    logger.info("retention.purge_social_connections.done", **done)
    return done


@celery_app.task(  # type: ignore[untyped-decorator]
    name="retention.fold_profile_views",
    autoretry_for=(ConnectionError, TimeoutError, WriteConflictError),
    max_retries=3,
    default_retry_delay=300,
)
def fold_profile_views() -> int:
    """Keep the looks at plant profiles by day for ``RETENTION_PROFILE_VIEW_DAYS`` only (NFR-011 R-66, PS-UX-016).

    Older days go into one sum for each profile. Idempotent; logs how many profiles, never how many looks.
    """

    from app.common.dependencies import get_plant_identity_repo

    try:
        first_kept = datetime.now(UTC).date() - timedelta(days=settings.retention_profile_view_days - 1)
        folded = get_plant_identity_repo().fold_views(first_kept=first_kept)
    except Exception as exc:
        logger.error("retention.fold_profile_views.failed", error_type=type(exc).__name__)
        raise
    logger.info("retention.fold_profile_views.done", profiles=folded)
    return folded


@run_async_task(  # type: ignore[misc]
    name="retention.purge_expired_tenant_erasure_records",
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
async def purge_expired_tenant_erasure_records() -> dict:
    """Hard-delete completed tenant-erasure records past NFR-011 R-06a (#1793).

    Runs after :func:`purge_expired_legal_retention_rows`: a record goes once
    none of the rows it kept remains, or five years after the deletion.
    """

    from app.common.dependencies import get_privacy_service

    service = get_privacy_service()
    purged = await service.purge_expired_tenant_erasure_records(now=datetime.now(UTC))
    return {"purged": purged}


@celery_app.task(  # type: ignore[misc]
    name="retention.redispatch_stale_pending_exports",
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    max_retries=3,
    default_retry_delay=300,
)
def redispatch_stale_pending_exports(self) -> dict:  # type: ignore[no-untyped-def]
    """Re-enqueue pending exports whose original dispatch was lost.

    Safety net for broker outages during ``PrivacyService.request_data_export``
    and for legacy ``pending`` records created before the dispatch existed.
    Idempotent: the worker skips non-``pending`` exports.
    """
    from app.common.dependencies import get_data_export_repo

    repo = get_data_export_repo()
    cutoff = datetime.now(UTC) - timedelta(minutes=STALE_EXPORT_REDISPATCH_AFTER_MINUTES)
    stale = repo.list_stale_pending(cutoff.isoformat())
    for export in stale:
        if export.key:
            process_data_export.delay(export.key)
    if stale:
        logger.info("retention.redispatch_stale_pending_exports", redispatched=len(stale))
    return {"redispatched": len(stale)}
