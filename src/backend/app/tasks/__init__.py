import time
from pathlib import Path

import structlog
from celery import Celery
from celery.schedules import crontab
from celery.signals import (
    after_setup_logger,
    after_setup_task_logger,
    beat_init,
    before_task_publish,
    celeryd_init,
    task_postrun,
    task_prerun,
    worker_process_init,
    worker_ready,
    worker_shutting_down,
)

from app.common.dev_flag import warn_if_dev_conveniences_enabled
from app.common.log_privacy import loggable_path, redact_text_in_flight
from app.common.request_context import TELEMETRY_KEYS, current_request
from app.common.social_key_gate import refuse_linked_accounts_without_a_key
from app.config.constants import (
    DEFAULT_ARANGODB_PASSWORD,
    DEFAULT_JWT_SECRET_KEY,
    DEFAULT_TIMESCALEDB_PASSWORD,
    MIN_LOG_PSEUDONYM_SALT_LENGTH,
    MIN_TOMBSTONE_SALT_LENGTH,
    WORKER_DATABASE_START_BUDGET_SECONDS,
    WORKER_DATABASE_START_RETRY_SECONDS,
)
from app.config.logging import install_sink_redaction, setup_logging
from app.config.settings import settings
from app.data_access.external.registration import register_external_adapters
from app.domain.engines.encryption_engine import is_usable_fernet_key
from app.observability.error_tracking import init_error_tracking, resolve_release
from app.tasks.morning_chain import CHAIN_START_UTC, DISPATCH_DEADLINE_UTC, READ_LIMITS, SUMMARY_DEADLINE_UTC
from app.tasks.routing import celery_queue_config

# The Celery worker/beat boot via ``celery -A app.tasks`` and never import
# ``app.main``, so without this call the adapter registries would be empty in the
# worker process — the REQ-046 weather fetch (and any other registry-resolving
# task) would fail with ``*_source_unknown`` and write nothing. Register at
# module import time so every task has the adapters available.
register_external_adapters()


def _init_worker_error_tracking(**_kwargs: object) -> None:
    """Label this process as the worker for error tracking (#777, #991).

    The worker and beat are separate processes that never run ``app.main``, and a
    background task that raises is the least visible failure this system has — no
    request is held open waiting for it — which makes them the components that
    need a tracker most. No-op without ``SENTRY_DSN``.

    **Why this is a signal handler and not a module-level call.** It used to be
    one, and that made the *import* of this package label the importing process.
    The API imports this package: that is how a request enqueues a task, and
    there is no other way. So the first dispatch after startup re-initialised the
    API's SDK as ``component="worker"``, release ``kamerplanter-worker@…``, and
    nothing ever set it back — ``app.main`` inits once, at import, long before
    the first request. Every event the API reported from then on was filed under
    the wrong component, in the one place you go to find out what went wrong.

    The rule written down to prevent that ("import ``app.tasks`` lazily, inside
    the function") does not prevent it; it only defers the relabelling from
    startup to the first dispatch, where — unlike at startup — no later init
    corrects it. Measured on the pre-fix tree: importing ``app.main`` gave
    ``component = backend``, and performing the documented lazy import afterwards
    gave ``component = worker``. A guard forbidding eager imports would therefore
    have passed on that tree while the defect was live. Hence this, which makes
    importing the package inert and needs no rule at all.

    ``register_external_adapters()`` above deliberately stays at import time: it
    is idempotent, ``app.main`` performs it too, and it carries no process
    identity to get wrong.
    """
    init_error_tracking(
        component="worker",
        release=resolve_release("kamerplanter-worker", settings.app_version),
        redact_text=redact_text_in_flight,
        redact_path=loggable_path,
    )


def _configure_worker_logging(**_kwargs: object) -> None:
    """Give the worker and beat the API's logging setup once Celery has configured root (#1795).

    ``celery -A app.tasks worker|beat`` never runs ``app.main``, so ``setup_logging``
    never ran here: structlog printed through its defaults, and httpx logged every
    outbound request at INFO on Celery's root handler — the OpenWeatherMap and
    Perenual API keys included, since both carry the key in the query string.

    Connected to ``after_setup_logger``, which Celery sends only from
    ``app.log.setup`` — i.e. when the worker or beat program sets up its logging,
    never on a mere ``import app.tasks`` (the API imports this package to
    enqueue tasks). Celery has already put its handler on the root logger by
    then, so ``setup_logging``'s ``basicConfig`` is a no-op and structlog's lines
    reach Celery's handler; ``harden_library_loggers`` does the rest.
    """
    setup_logging(settings.debug)


def _redact_task_logger(**_kwargs: object) -> None:
    """Put the redacting sink filter on the ``celery.task`` handler too (#1796).

    Celery creates that handler in ``setup_task_loggers`` — after
    ``after_setup_logger`` has run — and ``celery.task`` does not propagate, so
    the root handler's filter never sees its records.
    """
    install_sink_redaction()


def _worker_default_credentials() -> list[str]:
    """Return the shipped default credentials the worker would run on (#3239).

    The same rule as ``app.main.insecure_default_secrets``: the placeholder
    ``JWT_SECRET_KEY`` — the worker signs and verifies tenant archives with a key
    derived from it when no ``TENANT_EXPORT_SIGNING_SECRET`` is set — and the
    default ArangoDB and (when enabled) TimescaleDB passwords it connects with.
    """
    insecure: list[str] = []
    if settings.jwt_secret_key == DEFAULT_JWT_SECRET_KEY:
        insecure.append("jwt_secret_key")
    if settings.arangodb_password == DEFAULT_ARANGODB_PASSWORD:
        insecure.append("arangodb_password")
    if settings.timescaledb_enabled and settings.timescaledb_password == DEFAULT_TIMESCALEDB_PASSWORD:
        insecure.append("timescaledb_password")
    return insecure


def _worker_insecure_defaults() -> list[str]:
    """Return the worker-gated secrets that are missing or unusable (#1781, #1812, #1859, #3239).

    The worker's share of ``app.main.insecure_default_secrets``: the shipped
    default credentials, the two salts and the Fernet key. Names only, never values.
    """
    insecure = _worker_default_credentials()
    if len(settings.erasure_tombstone_salt) < MIN_TOMBSTONE_SALT_LENGTH:
        insecure.append("erasure_tombstone_salt")
    if len(settings.log_pseudonym_salt) < MIN_LOG_PSEUDONYM_SALT_LENGTH:
        insecure.append("log_pseudonym_salt")
    if not is_usable_fernet_key(settings.fernet_key):
        insecure.append("fernet_key")
    return insecure


def _warn_worker_start_on_insecure_defaults(**_kwargs: object) -> None:
    """Name the defaulted secrets once when ``ALLOW_INSECURE_DEFAULTS`` lets the worker start (#3239).

    The three refusals below stand aside under that flag (and only under it —
    ``DEBUG`` no longer relaxes them); this receiver makes the relaxation visible
    with one warning instead of none. Names only, never values.
    """
    if not settings.allow_insecure_defaults:
        return
    # #3246: the flag also opens the console adapter's links and loopback OIDC — with real secrets too.
    warn_if_dev_conveniences_enabled()
    insecure = _worker_insecure_defaults()
    if insecure:
        structlog.get_logger().warning(
            "insecure_defaults_allowed",
            fields=insecure,
            detail="ALLOW_INSECURE_DEFAULTS is set: starting on default or missing secrets; dev and CI only",
        )


def _refuse_worker_start_on_default_credentials(**_kwargs: object) -> None:
    """Stop the worker on the shipped default JWT secret or database passwords (#3239).

    The API refuses them; the worker never imports ``app.main`` and used to start
    regardless — signing tenant archives with a key anyone can derive from the
    public placeholder, and logging in with the default database passwords.
    Relaxed only by ``ALLOW_INSECURE_DEFAULTS`` (dev and CI), never by ``DEBUG``.
    ``SystemExit`` for the reason ``_refuse_worker_start_without_tombstone_salt``
    gives. The message names the settings, never their values.
    """
    if settings.allow_insecure_defaults:
        return
    insecure = _worker_default_credentials()
    if not insecure:
        return
    structlog.get_logger().critical("insecure_defaults", fields=insecure)
    raise SystemExit(
        f"FATAL: Default credentials detected for: {', '.join(name.upper() for name in insecure)}. Set the same "
        "values as the backend before running the worker (ALLOW_INSECURE_DEFAULTS=true is for development and CI only)."
    )


def _refuse_worker_start_without_tombstone_salt(**_kwargs: object) -> None:
    """Stop the worker when ``ERASURE_TOMBSTONE_SALT`` is unusable (#1781).

    Relaxed only by ``ALLOW_INSECURE_DEFAULTS`` (dev and CI), no longer by
    ``DEBUG`` (#3239).

    The API refuses to start in that configuration (``app.main.
    insecure_default_secrets``); the worker never imports ``app.main`` and used
    to start regardless. It then ran the scheduled erasure (which refuses
    without the salt) and wrote every subject reference as ``anon_unavailable``
    — the log lines of different accounts became indistinguishable, silently.

    **Raises ``SystemExit``, deliberately not an ``Exception``.** Celery's
    ``Signal.send`` catches ``Exception`` from a receiver and only logs it, so
    the worker would start anyway; ``SystemExit`` propagates out of the signal
    and ends the worker program (``test_worker_salt_fail_fast``).
    """
    if settings.allow_insecure_defaults or len(settings.erasure_tombstone_salt) >= MIN_TOMBSTONE_SALT_LENGTH:
        return
    msg = (
        "FATAL: ERASURE_TOMBSTONE_SALT is missing or shorter than "
        f"{MIN_TOMBSTONE_SALT_LENGTH} characters (NFR-011 §4). Set it to the same "
        "value as the backend before running the worker in production."
    )
    structlog.get_logger().critical("insecure_defaults", fields=["erasure_tombstone_salt"])
    raise SystemExit(msg)


def _refuse_worker_start_without_log_pseudonym_salt(**_kwargs: object) -> None:
    """Stop the worker when ``LOG_PSEUDONYM_SALT`` is unusable (#1812).

    Relaxed only by ``ALLOW_INSECURE_DEFAULTS`` (dev and CI), no longer by
    ``DEBUG`` (#3239).

    The worker writes the same subject references and e-mail digests as the API
    (retention, erasure and notification tasks); without the salt every one of
    them is the constant ``anon_unavailable``/``unavailable`` and the lines of
    different accounts become indistinguishable, silently. The API refuses to
    start in that configuration (``app.main.insecure_default_secrets``).

    ``SystemExit`` for the reason ``_refuse_worker_start_without_tombstone_salt``
    gives. The message names the setting, never its value.
    """
    if settings.allow_insecure_defaults or len(settings.log_pseudonym_salt) >= MIN_LOG_PSEUDONYM_SALT_LENGTH:
        return
    structlog.get_logger().critical("insecure_defaults", fields=["log_pseudonym_salt"])
    raise SystemExit(
        "FATAL: LOG_PSEUDONYM_SALT is missing or shorter than "
        f"{MIN_LOG_PSEUDONYM_SALT_LENGTH} characters (NFR-011 §3.4). Set it to the same "
        "value as the backend before running the worker in production."
    )


def _refuse_worker_start_without_a_usable_fernet_key(**_kwargs: object) -> None:
    """Stop the worker when ``FERNET_KEY`` is missing or malformed (#1859).

    Relaxed only by ``ALLOW_INSECURE_DEFAULTS`` (dev and CI), no longer by
    ``DEBUG`` (#3239).

    The API refuses to start without the key (``app.main.insecure_default_secrets``);
    the worker never imports ``app.main`` and used to start regardless. It then
    built ``EncryptionEngine("")``, whose plaintext passthrough stores the
    encrypted-at-rest fields (OIDC client secrets, integration tokens) in clear
    and hands ciphertext to integrations as their credential — after a single
    warning line. A malformed key is refused too: ``Fernet(key)`` raises on it,
    so the worker would otherwise fail on the first task touching a secret.

    ``SystemExit`` for the reason ``_refuse_worker_start_without_tombstone_salt``
    gives. The message names the setting, never its value.
    """
    if settings.allow_insecure_defaults:
        return
    if is_usable_fernet_key(settings.fernet_key):
        return
    reason = "malformed" if settings.fernet_key else "missing"
    structlog.get_logger().critical("insecure_defaults", fields=["fernet_key"], reason=reason)
    raise SystemExit(
        f"FATAL: FERNET_KEY is {reason}. Set it to the same value as the backend before running "
        "the worker in production (INF-S5); without it secrets are stored in plaintext."
    )


def _refuse_worker_start_with_linked_accounts_and_no_key(**_kwargs: object) -> None:
    """Like the API, also with ``ALLOW_INSECURE_DEFAULTS`` (REQ-055 PS-NFR-011)."""
    refuse_linked_accounts_without_a_key()


def _refuse_worker_start_without_database_access(**_kwargs: object) -> None:
    """Stop the worker when it cannot open ArangoDB, before it consumes anything (#2154).

    The worker opened its database lazily, in the first task. A worker whose
    login failed after an upgrade (wrong ``ARANGODB_PASSWORD``, an application
    account not provisioned) started, consumed messages and failed every one of
    them; and with no readiness probe the Deployment counted it ready at once
    and removed the old, working worker. Now a worker that reports readiness
    (``WORKER_READY_FILE`` set — the chart does) proves the login first: it
    retries for :data:`WORKER_DATABASE_START_BUDGET_SECONDS` (a fresh install
    starts the database and the application account alongside the worker), then
    raises ``SystemExit``. The container restarts, never becomes ready, and the
    rollout keeps the old pod.

    Off without ``WORKER_READY_FILE``: compose and dev setups start the worker
    next to a database that may come up later, and they have no rollout to
    protect. ``SystemExit`` for the reason ``_refuse_worker_start_without_tombstone_salt``
    gives; the log names the error type, never the account or the password.
    """
    if not settings.worker_ready_file:
        return
    from app.common.dependencies import check_database_access

    log = structlog.get_logger()
    deadline = time.monotonic() + WORKER_DATABASE_START_BUDGET_SECONDS
    attempt = 0
    while True:
        attempt += 1
        try:
            check_database_access()
        except Exception as exc:  # noqa: BLE001 — every failure to open the database is the same answer here
            if time.monotonic() + WORKER_DATABASE_START_RETRY_SECONDS >= deadline:
                log.critical("worker_database_unavailable", attempts=attempt, error_type=type(exc).__name__)
                raise SystemExit(
                    "FATAL: the worker cannot open the ArangoDB database with ARANGODB_USERNAME/ARANGODB_PASSWORD "
                    f"({type(exc).__name__}, {attempt} attempt(s) in {WORKER_DATABASE_START_BUDGET_SECONDS}s). "
                    "It consumes no task until it can (#2154)."
                ) from None
            log.warning("worker_database_retry", attempt=attempt, error_type=type(exc).__name__)
            time.sleep(WORKER_DATABASE_START_RETRY_SECONDS)
        else:
            if attempt > 1:
                log.info("worker_database_available", attempts=attempt)
            return


def _mark_worker_ready(**_kwargs: object) -> None:
    """``worker_ready``: the consumer is running — write the readiness file the probes test (#2154).

    Celery sends ``worker_ready`` after the broker connection is up and the
    consumer has started, so the file means "this worker takes tasks", which is
    what a rollout has to wait for. The database login was proved before
    (``_refuse_worker_start_without_database_access``).
    """
    if not settings.worker_ready_file:
        return
    path = Path(settings.worker_ready_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{int(time.time())}\n", encoding="utf-8")


def _clear_worker_ready(**_kwargs: object) -> None:
    """``worker_shutting_down``: a stopping worker stops reporting ready (#2154)."""
    if not settings.worker_ready_file:
        return
    Path(settings.worker_ready_file).unlink(missing_ok=True)


#: Message headers that carry the dispatching request's context into the worker
#: (#2130). Prefixed so they cannot collide with Celery's own protocol headers.
#: Values are the request id and the *pseudonyms* ``log_subject``/``log_tenant`` —
#: never an account or tenant key: a message header sits in the broker and in
#: the worker's logs, which have no retention rule of their own (NFR-011 L-1).
TASK_CONTEXT_HEADERS = {key: f"kp_{key}" for key in TELEMETRY_KEYS}
#: The longest header value accepted back; a request id is 36 chars, a pseudonym 20.
_MAX_CONTEXT_VALUE = 64


def _publishing_context() -> dict[str, str]:
    """The context of whatever is dispatching: a request, or a task running in the worker."""
    telemetry = current_request()
    if telemetry is not None:
        return telemetry.fields()
    bound = structlog.contextvars.get_contextvars()
    return {key: str(bound[key]) for key in TELEMETRY_KEYS if bound.get(key)}


def _attach_request_context(headers: dict[str, object] | None = None, **_kwargs: object) -> None:
    """``before_task_publish``: put the dispatcher's request id, actor and tenant into the message.

    Runs in the dispatching thread — the request's (a sync endpoint's copy of the
    request context still holds the telemetry object) or a task's in the worker
    (re-dispatch keeps the original request id). Beat publishes with no context
    and adds nothing. A header the caller set explicitly is kept.
    """
    if headers is None:
        return
    for key, value in _publishing_context().items():
        headers.setdefault(TASK_CONTEXT_HEADERS[key], value)


def _bind_task_context(task_id: str | None = None, task: object = None, **_kwargs: object) -> None:
    """``task_prerun``: bind the task id and the dispatcher's context for the task's log lines."""
    request = getattr(task, "request", None)
    if getattr(request, "is_eager", False):
        # ``.apply()`` inside a request runs the task in the request's own thread:
        # it inherits that context, and wiping it would strip the request id from
        # the endpoint's remaining lines.
        if task_id:
            structlog.contextvars.bind_contextvars(task_id=str(task_id))
        return
    context: dict[str, str] = {"task_id": str(task_id)} if task_id else {}
    for key, header in TASK_CONTEXT_HEADERS.items():
        value = getattr(request, header, None)
        if isinstance(value, str) and 0 < len(value) <= _MAX_CONTEXT_VALUE:
            context[key] = value
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(**context)


def _clear_task_context(task: object = None, **_kwargs: object) -> None:
    """``task_postrun``: the worker reuses its thread; the next task starts clean.

    An eager task only takes its own ``task_id`` back off the caller's context.
    """
    if getattr(getattr(task, "request", None), "is_eager", False):
        structlog.contextvars.unbind_contextvars("task_id")
        return
    structlog.contextvars.clear_contextvars()


# #2130 — request/task correlation. ``before_task_publish`` fires in the process
# that dispatches (the API, or the worker for a chained task); the other two in
# the process that executes. Connecting is inert on import: nothing runs until a
# task is published or executed.
before_task_publish.connect(_attach_request_context, weak=False)
task_prerun.connect(_bind_task_context, weak=False)
task_postrun.connect(_clear_task_context, weak=False)

# The salt gate runs on ``celeryd_init`` only — the worker program. Beat
# schedules, it runs no task and writes no subject reference.
celeryd_init.connect(_warn_worker_start_on_insecure_defaults, weak=False)
celeryd_init.connect(_refuse_worker_start_on_default_credentials, weak=False)
celeryd_init.connect(_refuse_worker_start_without_tombstone_salt, weak=False)
celeryd_init.connect(_refuse_worker_start_without_log_pseudonym_salt, weak=False)
# The key gate likewise: beat stores no secret (#1859).
celeryd_init.connect(_refuse_worker_start_without_a_usable_fernet_key, weak=False)
celeryd_init.connect(_refuse_worker_start_with_linked_accounts_and_no_key, weak=False)
# #2154 — the database gate after the configuration gates (they are instant and
# their message is the more useful one); readiness follows the consumer.
celeryd_init.connect(_refuse_worker_start_without_database_access, weak=False)
worker_ready.connect(_mark_worker_ready, weak=False)
worker_shutting_down.connect(_clear_worker_ready, weak=False)
# Worker and beat both set up logging through ``app.log.setup``; see the docstring.
after_setup_logger.connect(_configure_worker_logging, weak=False)
after_setup_task_logger.connect(_redact_task_logger, weak=False)

# All three, because they are three different processes and none implies another:
# ``celeryd_init`` is the worker program's first step (fires for every pool),
# ``worker_process_init`` fires inside each forked prefork child — the process
# that actually executes a task, and the one an inherited-across-fork SDK client
# is least safe in — and ``beat_init`` is the scheduler, which the worker signals
# never reach. ``weak=False`` so the connection cannot be collected out from
# under a module that holds no other reference to the handler.
celeryd_init.connect(_init_worker_error_tracking, weak=False)
worker_process_init.connect(_init_worker_error_tracking, weak=False)
beat_init.connect(_init_worker_error_tracking, weak=False)

celery_app = Celery(
    "kamerplanter",
    broker=settings.redis_url,
)
celery_app.conf.update(
    include=[
        "app.tasks.actuator_tasks",
        "app.tasks.adjacency",
        "app.tasks.aggregate_refresh_tasks",
        "app.tasks.ai_tasks",
        "app.tasks.auth_tasks",
        "app.tasks.care_events_consistency",
        "app.tasks.care_tasks",
        "app.tasks.climate_tasks",
        "app.tasks.dormancy_checks",
        "app.tasks.enrichment_tasks",
        "app.tasks.frost_forecast_tasks",
        "app.tasks.glossary_tasks",
        "app.tasks.hardiness_tasks",
        "app.tasks.inventree_tasks",
        "app.tasks.irrigation_tasks",
        "app.tasks.mcp_tasks",
        "app.tasks.notification_tasks",
        "app.tasks.pest_dataset_tasks",
        "app.tasks.pest_image_tasks",
        "app.tasks.phase_transitions",
        "app.tasks.plant_event_tasks",
        "app.tasks.privacy_consistency",
        "app.tasks.reference_contribution_tasks",
        "app.tasks.reference_image_tasks",
        "app.tasks.retention_tasks",
        "app.tasks.season_tasks",
        "app.tasks.security_audit_tasks",
        "app.tasks.sensor_ingestion_tasks",
        "app.tasks.storage_tasks",
        "app.tasks.tank_maintenance_tasks",
        "app.tasks.tenant_export_tasks",
        "app.tasks.tenant_tasks",
        "app.tasks.vernalization_updates",
        "app.tasks.watering_deferral_tasks",
        "app.tasks.watering_tasks",
        "app.tasks.weather_tasks",
    ],
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # MT-032 (#2128): named queues, routes, time limits, one reserved message per
    # process and a visibility timeout above the longest limit — app/tasks/routing.py.
    **celery_queue_config(),
    beat_schedule={
        # #1393 — collect task photos that nothing references any more. At 03:40,
        # after the retention sweeps and well away from the hourly jobs; the work is
        # bounded by ``limit`` per run, so a large backlog drains over several nights
        # rather than in one long transaction.
        "storage-cleanup-orphaned-task-photos-daily": {
            "task": "app.tasks.storage_tasks.cleanup_orphaned_task_photos",
            "schedule": crontab(hour=3, minute=40),
        },
        # REQ-053 GP-FR-051 — collect bed photos (category ``location``) that were uploaded but never linked to a
        # bed, or whose discard failed after the bed write committed. 03:50, after the task-photo sweep and before
        # the object reconciliation, so the objects these records held are seen there the same night.
        "storage-cleanup-orphaned-location-photos-daily": {
            "task": "app.tasks.storage_tasks.cleanup_orphaned_location_photos",
            "schedule": crontab(hour=3, minute=50),
        },
        # #2715 item 1 — collect garden-plan underlays uploaded but never named by a site, or left behind by a
        # discard that failed after the underlay write committed. 04:00, after the bed-photo sweep and before the
        # object reconciliation, so the objects these records held are seen there the same night.
        "storage-cleanup-orphaned-underlays-daily": {
            "task": "app.tasks.storage_tasks.cleanup_orphaned_underlays",
            "schedule": crontab(hour=4, minute=0),
        },
        # #1834 — reconcile the object store against the attachment catalogue.
        # 04:10, after the task-photo sweep; report-only until the operator sets
        # STORAGE_RECONCILE_DELETE_ENABLED, bounded per run and resumable.
        "storage-reconcile-orphaned-objects-daily": {
            "task": "app.tasks.storage_tasks.reconcile_orphaned_storage_objects",
            "schedule": crontab(hour=4, minute=10),
        },
        # REQ-031 KI-Assistent retention (§4.6)
        "ai-cleanup-conversations-daily": {
            "task": "ai.cleanup_expired_conversations",
            "schedule": crontab(hour=2, minute=30),
        },
        "ai-cleanup-audit-log-daily": {
            "task": "ai.cleanup_expired_audit_log",
            "schedule": crontab(hour=2, minute=35),
        },
        "ai-knowledge-service-ingest-weekly": {
            "task": "ai.knowledge_service_ingest",
            "schedule": crontab(hour=3, minute=0, day_of_week=0),
        },
        # REQ-035 KI glossary cache cleanup (§4.3)
        "glossary-cleanup-cache-daily": {
            "task": "glossary.cleanup_expired_cache",
            "schedule": crontab(hour=2, minute=45),
        },
        # REQ-033 MCP server retention (§4.6)
        "mcp-cleanup-audit-log-daily": {
            "task": "mcp.cleanup_expired_audit_log",
            "schedule": crontab(hour=2, minute=50),
        },
        "mcp-cleanup-idempotency-hourly": {
            "task": "mcp.cleanup_expired_idempotency",
            "schedule": 3600,
        },
        # MT-014 (#2111) security audit retention (NFR-011 R-38)
        "security-audit-purge-daily": {
            "task": "security_audit.purge_expired",
            "schedule": crontab(hour=2, minute=55),
        },
        # REQ-023 Auth tasks
        "auth-cleanup-tokens-hourly": {
            "task": "app.tasks.auth_tasks.cleanup_expired_tokens",
            # R-11. Clock-anchored (#1946): an interval restarts with every beat-pod restart.
            "schedule": crontab(minute=10),
        },
        "auth-cleanup-unverified-daily": {
            "task": "app.tasks.auth_tasks.cleanup_unverified_accounts",
            "schedule": crontab(hour=3, minute=10),  # R-02, 03:10 UTC daily (#1946)
        },
        "auth-anonymize-ips-daily": {
            "task": "app.tasks.auth_tasks.anonymize_old_ips",
            "schedule": crontab(hour=3, minute=20),  # R-03, 03:20 UTC daily (#1946)
        },
        "auth-rotate-oidc-discovery": {
            "task": "app.tasks.auth_tasks.rotate_oidc_discovery",
            "schedule": 21600,  # 6 hours
        },
        # REQ-024 Tenant tasks
        "tenant-cleanup-invitations-daily": {
            "task": "app.tasks.tenant_tasks.cleanup_expired_invitations",
            "schedule": crontab(hour=2, minute=0),  # R-12, 02:00 UTC daily (#1946)
        },
        # #1769 — retry tenant deletions left open (partially_completed / stale).
        "tenant-resume-erasures-daily": {
            "task": "app.tasks.tenant_tasks.resume_tenant_erasures",
            "schedule": crontab(hour=4, minute=30),  # 04:30 UTC daily, after the account erasures
        },
        # REQ-022 Care Reminder tasks
        "care-generate-reminders-daily": {
            "task": "app.tasks.care_tasks.generate_due_care_reminders",
            "schedule": 86400,
        },
        # #3398 — type care tasks an older replica or worker wrote after v0117. Hourly at :50, so the 05:50 run comes
        # before the morning dispatch (06:05) reads the type.
        "care-type-untyped-tasks-hourly": {
            "task": "app.tasks.care_tasks.type_untyped_care_tasks",
            "schedule": crontab(minute=50),
        },
        # Watering schedule tasks
        "watering-generate-tasks-daily": {
            "task": "app.tasks.watering_tasks.generate_watering_tasks",
            "schedule": 86400,
        },
        # REQ-014 Tank maintenance tasks
        "tank-maintenance-tasks-daily": {
            "task": "app.tasks.tank_maintenance_tasks.generate_tank_maintenance_tasks",
            "schedule": 86400,
        },
        "tank-sync-states-from-ha-5min": {
            "task": "app.tasks.tank_maintenance_tasks.sync_tank_states_from_ha",
            "schedule": 300,
        },
        "tank-check-alerts-hourly": {
            "task": "app.tasks.tank_maintenance_tasks.check_tank_alerts",
            "schedule": 3600,
        },
        # REQ-004-A Runoff trend analysis
        "runoff-trend-check-daily": {
            "task": "app.tasks.tank_maintenance_tasks.check_runoff_trends",
            "schedule": 86400,
        },
        # REQ-030 Notification tasks
        "notifications-dispatch-care-daily": {
            "task": "notifications.dispatch_due_care",
            "schedule": crontab(hour=6, minute=5),
        },
        "notifications-escalate-overdue": {
            "task": "notifications.escalate_overdue",
            "schedule": crontab(hour=12, minute=0),
        },
        "notifications-daily-summary": {
            "task": "notifications.send_daily_summary",
            "schedule": crontab(hour=6, minute=30),
        },
        "notifications-email-digests": {
            "task": "notifications.send_email_digests",
            "schedule": crontab(hour=7, minute=0),
        },
        # NFR-011 Retention pipeline
        "retention-execute-erasures-daily": {
            "task": "retention.execute_scheduled_erasures",
            "schedule": crontab(hour=4, minute=0),  # 04:00 UTC daily
        },
        # #1771 — contributed pest prototypes whose contribution document is gone
        # (pre-#1766 deletes, lost undos): after the erasures, idempotent.
        "retention-sweep-orphaned-pest-prototypes-daily": {
            "task": "pest_image.sweep_orphaned_prototypes",
            "schedule": crontab(hour=4, minute=30),
        },
        "retention-expire-email-changes-hourly": {
            "task": "retention.expire_email_change_requests",
            "schedule": crontab(minute=15),  # every hour at :15
        },
        "retention-expire-data-exports-hourly": {
            "task": "retention.expire_data_exports",
            "schedule": crontab(minute=20),  # every hour at :20
        },
        "retention-redispatch-stale-exports-hourly": {
            "task": "retention.redispatch_stale_pending_exports",
            "schedule": crontab(minute=25),  # every hour at :25
        },
        # NFR-011 R-06 (#1772): completed erasure records past their year.
        "retention-purge-erasure-records-daily": {
            "task": "retention.purge_expired_erasure_records",
            "schedule": crontab(hour=4, minute=30),  # 04:30 UTC daily, after the erasure run
        },
        # NFR-011 R-04 (#1800): consent records revoked past their period.
        "retention-purge-consent-records-daily": {
            "task": "retention.purge_expired_consent_records",
            "schedule": crontab(hour=4, minute=35),  # 04:35 UTC daily, after the erasure-record purge
        },
        # NFR-011 R-04a (#1800): the R-03 analogue for consent-record IPs.
        "retention-anonymize-consent-ips-daily": {
            "task": "retention.anonymize_consent_ips",
            "schedule": crontab(hour=4, minute=40),  # 04:40 UTC daily
        },
        # NFR-011 R-16/R-17/R-18 (#1789): harvest, treatment and inspection rows
        # a tenant deletion kept, once their legal period is over.
        "retention-purge-legal-retention-rows-daily": {
            "task": "retention.purge_expired_legal_retention_rows",
            "schedule": crontab(hour=4, minute=45),  # 04:45 UTC daily
        },
        # NFR-011 R-06a (#1793): tenant-erasure records, after the rows they kept.
        "retention-purge-tenant-erasure-records-daily": {
            "task": "retention.purge_expired_tenant_erasure_records",
            "schedule": crontab(hour=4, minute=50),  # 04:50 UTC daily, after the row purge
        },
        # NFR-011 R-25 (REQ-053 GP-NFR-055): care events of the bed log past their five years.
        "retention-anonymize-care-events-daily": {
            "task": "retention.anonymize_expired_care_events",
            "schedule": crontab(hour=4, minute=55),  # 04:55 UTC daily
        },
        # NFR-011 R-26 (REQ-053 GP-NFR-055): the plan change log past its year. Its own task, no master task.
        "retention-purge-garden-plan-audit-daily": {
            "task": "retention.purge_expired_garden_plan_audit",
            "schedule": crontab(hour=5, minute=0),  # 05:00 UTC daily
        },
        # REQ-053 GP-FR-105 (WP 8.2): domain events of the last days without a care event are logged
        # (trigger=backfill). Own task, no master task; a clock time, so a beat restart does not move it.
        "care-events-consistency-daily": {
            "task": "care_events.consistency",
            "schedule": crontab(hour=5, minute=10),  # 05:10 UTC daily, after the retention sweeps
        },
        # spec/privacy PRIV-206 / DEC-28 (E04): tombstones outside the allowlist are counted, never corrected.
        # Read-only, its own task (NFR-011 §3.1); after the care-event job, which is the one that copies keys.
        "privacy-consistency-daily": {
            "task": "privacy.consistency",
            "schedule": crontab(hour=5, minute=20),  # 05:20 UTC daily
        },
        # NFR-011 R-48 (#3426): notifications read 90 days or created 180 days ago. Before the morning's care
        # dispatch (06:05) and the escalation (12:00), which write notifications.
        "retention-purge-notifications-daily": {
            "task": "retention.purge_notifications",
            "schedule": crontab(hour=5, minute=35),  # 05:35 UTC daily
        },
        # NFR-011 R-28/R-35 (F-39): addresses of plant profiles whose redirect or block is over.
        "retention-purge-plant-identity-addresses-daily": {
            "task": "retention.purge_plant_identity_addresses",
            "schedule": crontab(hour=5, minute=40),  # 05:40 UTC daily
        },
        # NFR-011 R-31 (F-39): the log of the plant profiles, a year after each act.
        "retention-purge-social-audit-events-daily": {
            "task": "retention.purge_social_audit_events",
            "schedule": crontab(hour=5, minute=45),  # 05:45 UTC daily
        },
        # NFR-011 R-30 (F-46): linked accounts 30 days after their end, and secrets under the newest key.
        "retention-purge-social-connections-daily": {
            "task": "retention.purge_social_connections",
            "schedule": crontab(hour=5, minute=55),  # 05:55 UTC daily
        },
        # NFR-011 R-66 (F-45): looks at plant profiles by day become one sum.
        "retention-fold-profile-views-daily": {
            "task": "retention.fold_profile_views",
            "schedule": crontab(hour=5, minute=50),  # 05:50 UTC daily
        },
        # REQ-055 PS-EVT-023 (F-26): the plant events the recorder left out, and the plants that have none yet.
        # Bulk queue, after the retention sweeps, so what they removed is withdrawn the same night.
        "plant-events-reconcile-daily": {
            "task": "plant_events.reconcile",
            "schedule": crontab(hour=5, minute=45),  # 05:45 UTC daily
        },
    },
)

# REQ-011 enrichment of the shipped species from GBIF, Perenual, … (kill-switch, #3472)
if settings.enrichment_scheduled_sync_enabled:
    celery_app.conf.beat_schedule["enrichment-incremental-daily"] = {
        "task": "app.tasks.enrichment_tasks.sync_all_sources_task",
        "schedule": 86400,
        "kwargs": {"full_sync": False},
    }
    celery_app.conf.beat_schedule["enrichment-full-weekly"] = {
        "task": "app.tasks.enrichment_tasks.sync_all_sources_task",
        "schedule": 604800,
        "kwargs": {"full_sync": True},
    }

# REQ-016 InvenTree bidirectional sync (conditional kill-switch). READ hourly,
# WRITE every 5 min. Both tasks self-skip when the flag is off, so scheduling is
# only a small optimisation.
if settings.inventree_enabled:
    celery_app.conf.beat_schedule["inventree-stock-sync-hourly"] = {
        "task": "inventree.sync_stock_levels",
        "schedule": 3600,
    }
    celery_app.conf.beat_schedule["inventree-push-pending-5min"] = {
        "task": "inventree.push_pending_transactions",
        "schedule": 300,
    }

# TimescaleDB sensor ingestion (conditional)
if settings.timescaledb_enabled:
    celery_app.conf.beat_schedule["sensor-ingest-ha-5min"] = {
        "task": "app.tasks.sensor_ingestion_tasks.ingest_ha_readings",
        "schedule": 300,
    }
    # #3243 — the aggregate refreshes a delete of readings recorded in the outbox (migration 004). A delete does
    # not wait for its refresh; this catches it up, and retries one that failed. Idempotent per row.
    celery_app.conf.beat_schedule["aggregate-refresh-catch-up-5min"] = {
        "task": "app.tasks.aggregate_refresh_tasks.catch_up_aggregate_refreshes",
        "schedule": 300,
    }

# REQ-046 §3.6a weather fetch (conditional kill-switch, #2934). The beat ticks hourly;
# the task itself returns early unless ``fetch_interval_hours`` (platform-admin
# setting, minimum 6) have passed since the last successful fetch, so a changed
# interval applies without a restart. After every successful fetch the task queues
# the frost early-warning (#392) and the irrigation demand (REQ-037).
if settings.weather_enabled:
    celery_app.conf.beat_schedule["weather-fetch-hourly-check"] = {
        "task": "app.tasks.weather_tasks.fetch_weather_forecasts",
        "schedule": crontab(minute=0),
    }
    # Issue #392 — daily safety net for the proactive frost early-warning, in addition
    # to the run after every successful fetch (operator decision 2026-11-22): with an
    # interval above a day or a provider outage, a frost night entering the horizon
    # between two fetches is still evaluated against the newest stored forecast.
    # Idempotent per (site, expected frost date) — but the notification dedup reads, then
    # sends, so two evaluations at the same time could both notify. The slot therefore
    # sits at :35, well away from the hourly fetch at :00 and the frost run it chains
    # minutes later (re-review K1).
    celery_app.conf.beat_schedule["frost-forecast-evaluate-daily"] = {
        "task": "app.tasks.frost_forecast_tasks.evaluate_forecast_frost_warnings",
        "schedule": crontab(hour=6, minute=35),
    }
    # REQ-041 — NASA POWER climate normals, refreshed monthly (1st, 04:00 UTC).
    # Near-static data guarded by an in-task TTL, so the beat is cheap.
    if settings.nasa_power_climate_enabled:
        celery_app.conf.beat_schedule["climate-normals-fetch-monthly"] = {
            "task": "app.tasks.climate_tasks.fetch_climate_normals",
            "schedule": crontab(day_of_month=1, hour=4, minute=0),
        }
        # REQ-039 — re-derive hardiness zones from the refreshed climate normals,
        # quarterly (1st of Jan/Apr/Jul/Oct, 05:00 UTC — after the monthly fetch).
        if settings.hardiness_zone_refresh_enabled:
            celery_app.conf.beat_schedule["hardiness-zones-refresh-quarterly"] = {
                "task": "app.tasks.hardiness_tasks.refresh_site_hardiness_zones",
                "schedule": crontab(day_of_month=1, month_of_year="1,4,7,10", hour=5, minute=0),
            }

    # REQ-037 — daily safety net for the irrigation demand, in addition to the run after
    # every successful fetch (operator decision 2026-11-22): a day without a fetch still
    # gets its demand from the newest stored forecast. Upsert per (site, run, day); at :40,
    # away from the hourly fetch at :00 and its chained run, like the frost slot (K1).
    if settings.irrigation_demand_enabled:
        celery_app.conf.beat_schedule["irrigation-demand-compute-daily"] = {
            "task": "app.tasks.irrigation_tasks.compute_irrigation_demand",
            "schedule": crontab(hour=6, minute=40),
        }
        # F-30 acceptance-9 — the morning chain: rain read → demand → deferral → dispatch → summary. It starts in the
        # slot of the dispatch, whether or not a fetch is due; the two sends keep their own beats as the deadline
        # (app/tasks/morning_chain.py). Without weather or demand there is no chain and both keep their times above.
        celery_app.conf.beat_schedule["morning-care-chain-daily"] = {
            "task": "app.tasks.weather_tasks.read_measured_rain",
            "schedule": crontab(hour=CHAIN_START_UTC[0], minute=CHAIN_START_UTC[1]),
            "kwargs": {"morning_chain": True},
            "options": dict(READ_LIMITS),
        }
        celery_app.conf.beat_schedule["notifications-dispatch-care-daily"] = {
            "task": "notifications.dispatch_due_care",
            "schedule": crontab(hour=DISPATCH_DEADLINE_UTC[0], minute=DISPATCH_DEADLINE_UTC[1]),
        }
        celery_app.conf.beat_schedule["notifications-daily-summary"] = {
            "task": "notifications.send_daily_summary",
            "schedule": crontab(hour=SUMMARY_DEADLINE_UTC[0], minute=SUMMARY_DEADLINE_UTC[1]),
        }

# REQ-018 environment-control loop (opt-in kill-switch)
if settings.actuator_control_loop_enabled:
    celery_app.conf.beat_schedule["actuator-evaluate-control-rules-30s"] = {
        "task": "app.tasks.actuator_tasks.evaluate_control_rules",
        "schedule": 30,
    }
    celery_app.conf.beat_schedule["actuator-expire-overrides-hourly"] = {
        "task": "app.tasks.actuator_tasks.expire_manual_overrides",
        "schedule": 3600,
    }
    celery_app.conf.beat_schedule["actuator-sync-states-5min"] = {
        "task": "app.tasks.actuator_tasks.sync_actuator_states",
        "schedule": 300,
    }

# REQ-047 daily season-state evaluation (kill-switch). Reads the newest stored
# forecast; not tied to a weather fetch time since the fetch runs on an interval (#2934).
if settings.season_state_eval_enabled:
    celery_app.conf.beat_schedule["season-evaluate-states-daily"] = {
        "task": "app.tasks.season_tasks.evaluate_season_states",
        "schedule": crontab(hour=6, minute=30),
    }
    # AC-22 — event-driven winter-quarter climate check. Runs hourly so a heating
    # failure / overheating in a winter quarter with live sensor data raises a HIGH
    # task quickly, not just on the daily periodic pass.
    celery_app.conf.beat_schedule["season-quarter-climate-hourly"] = {
        "task": "app.tasks.season_tasks.evaluate_quarter_climate",
        "schedule": crontab(minute=45),
    }
