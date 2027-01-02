import re
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded

from app.api.v1.auth.router import limiter, process_memory_limiter
from app.api.v1.openapi_tags import OPENAPI_TAGS
from app.api.v1.public_plants.router import page_router
from app.api.v1.router import api_router
from app.common.body_limit import (
    RequestBodyLimitMiddleware,
    RouteBodyCeiling,
    RoutePatternCeiling,
    request_body_limit_bytes,
)
from app.common.cache_control import API_DEFAULT_CACHE_CONTROL
from app.common.dependencies import (
    close_connection,
    get_connection,
    get_ha_client,
    get_ha_entity_grant_service,
    get_instance_identity_service,
    get_public_profile_switch,
    get_social_blocklist,
    get_soil_hazard_knowledge_source,
)
from app.common.dev_flag import warn_if_dev_conveniences_enabled
from app.common.error_handlers import (
    app_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.common.exceptions import KamerplanterError
from app.common.gc_policy import freeze_startup_heap
from app.common.log_privacy import loggable_path, redact_text_in_flight, register_route_source
from app.common.middleware import request_id_middleware
from app.common.public_paths import PublicPathCredentialsMiddleware, is_public_path
from app.common.rate_limit import rate_limit_exceeded_with_retry_after
from app.common.social_key_gate import refuse_linked_accounts_without_a_key
from app.config.constants import (
    DEFAULT_ARANGODB_PASSWORD,
    DEFAULT_JWT_SECRET_KEY,
    DEFAULT_TIMESCALEDB_PASSWORD,
    MIN_LOG_PSEUDONYM_SALT_LENGTH,
    MIN_TOMBSTONE_SALT_LENGTH,
)
from app.config.logging import setup_logging
from app.config.settings import settings
from app.data_access.arango.collections import ensure_collections
from app.data_access.external.registration import register_external_adapters
from app.domain.engines.encryption_engine import is_usable_fernet_key
from app.observability.error_tracking import init_error_tracking, resolve_release
from app.observability.event_user import error_event_user
from app.observability.garden_plan_metrics import record_client_event_indexes
from app.observability.metrics import MetricsMiddleware, start_configured_metrics_server, stop_metrics_server

if TYPE_CHECKING:
    from app.common.mdns import MdnsAnnouncer

# Redaction before anything below can log (#1832): error tracking, adapter
# registration and a failing startup all ran under structlog's defaults (a
# ConsoleRenderer with raw tracebacks) until the lifespan configured logging.
# uvicorn has configured its own loggers before it imports this module, so the
# sink filter reaches its handlers too; the lifespan re-applies it (idempotent).
setup_logging(settings.debug)

logger = structlog.get_logger()

# Optional error tracking (#777). Called at process entry, before the app object
# exists and long before the first request, so a failure raised during startup is
# already captured. Without SENTRY_DSN this is a no-op and nothing about the
# process changes — which is why it is unconditional here rather than hidden
# behind a settings flag.
init_error_tracking(
    component="backend",
    release=resolve_release("kamerplanter-backend", settings.app_version),
    redact_text=redact_text_in_flight,
    redact_path=loggable_path,
    # An event names the request's account and tenant by pseudonym (#2129).
    user_context=error_event_user,
)

# Register every self-registering adapter (weather, pest, identification, storage
# factories) so they are available to the FastAPI process. The Celery worker does
# the same in :mod:`app.tasks`; both share one central list.
register_external_adapters()

# NFR-011 §4: the erasure tombstone salt must be a high-entropy secret; a value
# shorter than this is treated as unset/insecure. Shared with the worker gate.
_MIN_TOMBSTONE_SALT_LENGTH = MIN_TOMBSTONE_SALT_LENGTH


def insecure_default_secrets() -> list[str]:
    """Return the names of default/missing secrets that block a secure startup.

    Empty list => safe to start. Extracted from the lifespan so it can be
    unit-tested directly (AP-4, INF-S5). Evaluated against the module-level
    ``settings`` singleton.
    """
    insecure: list[str] = []
    if settings.jwt_secret_key == DEFAULT_JWT_SECRET_KEY:
        insecure.append("jwt_secret_key")
    if settings.arangodb_password == DEFAULT_ARANGODB_PASSWORD:
        insecure.append("arangodb_password")
    if settings.timescaledb_enabled and settings.timescaledb_password == DEFAULT_TIMESCALEDB_PASSWORD:
        insecure.append("timescaledb_password")
    # INF-S5: OIDC provider-secret encryption key (Fernet). Must be provisioned.
    # A malformed key is as unusable as a missing one (#1859): ``Fernet(key)``
    # would raise on every request that touches a secret.
    if not is_usable_fernet_key(settings.fernet_key):
        insecure.append("fernet_key")
    # NFR-011 §4: GDPR erasure tombstone salt (>= 32 chars).
    if len(settings.erasure_tombstone_salt) < _MIN_TOMBSTONE_SALT_LENGTH:
        insecure.append("erasure_tombstone_salt")
    # NFR-011 §3.4 L-5 (#1812): the log pseudonym salt (>= 32 chars). Without it
    # every subject reference and e-mail digest on a log line collapses to one
    # constant, and lines of different accounts become indistinguishable.
    if len(settings.log_pseudonym_salt) < MIN_LOG_PSEUDONYM_SALT_LENGTH:
        insecure.append("log_pseudonym_salt")
    # AP-4: shared secret for the internal M2M services — required only when the
    # backend actually calls them.
    if (
        settings.knowledge_service_enabled or settings.inference_service_enabled
    ) and not settings.internal_service_token:
        insecure.append("internal_service_token")
    return insecure


def enforce_default_secret_gate() -> list[str]:
    """Refuse to start on default or missing secrets unless explicitly allowed (AP-4, #3239).

    Only ``ALLOW_INSECURE_DEFAULTS`` relaxes the gate — deliberately not
    ``DEBUG``: a production instance switched to debug logging would otherwise
    start on the publicly known placeholder ``JWT_SECRET_KEY``, and anyone could
    forge an access token for any account. With the flag set the start goes on
    and one warning names the defaulted secrets (never their values).

    Returns:
        The names of the secrets that are still defaults (empty when none are).

    Raises:
        SystemExit: A secret is a default and the flag is off, or linked accounts
            are on without a key, which the flag does not relax (REQ-055
            PS-NFR-011). ``SystemExit``, not an ``Exception``, so the server
            process ends instead of serving.
    """
    refuse_linked_accounts_without_a_key()
    insecure = insecure_default_secrets()
    if not insecure:
        return insecure
    if settings.allow_insecure_defaults:
        logger.warning(
            "insecure_defaults_allowed",
            fields=insecure,
            detail="ALLOW_INSECURE_DEFAULTS is set: starting on default or missing secrets; dev and CI only",
        )
        return insecure
    logger.critical("insecure_defaults", fields=insecure)
    raise SystemExit(
        f"FATAL: Default secrets detected for: {', '.join(insecure)}. Set proper values via environment "
        "variables (ALLOW_INSECURE_DEFAULTS=true is for development and CI only)."
    )


def warn_if_console_email_adapter() -> bool:
    """Warn once when account e-mails go to the console adapter and reach nobody (#1795).

    ``EMAIL_ADAPTER`` defaults to ``console`` and the Helm chart sets none, so an
    installation without SMTP sends no verification or password-reset mail at
    all. The console adapter logs the link only under the dev-only
    ``ALLOW_INSECURE_DEFAULTS`` (its token takes over the account), which makes
    the gap invisible unless it is named here. ``DEBUG`` neither logs the link nor
    silences this warning (#3246). Deliberately a warning, not a refusal to start: refusing would break
    every Helm install that has not configured SMTP. Returns whether it warned.

    Since #1948 ``REQUIRE_EMAIL_VERIFICATION`` defaults to ``true``, so on such an
    installation a self-registered account cannot sign in until it confirms a
    mail that never arrives. The warning then names the second way out too.
    """
    if settings.email_adapter != "console" or settings.allow_insecure_defaults:
        return False
    detail = "verification and password-reset e-mails are not delivered; set EMAIL_ADAPTER=smtp or resend"
    if settings.require_email_verification:
        detail += (
            "; REQUIRE_EMAIL_VERIFICATION is on, so self-registered accounts cannot sign in until they"
            " confirm — an installation without outbound mail sets REQUIRE_EMAIL_VERIFICATION=false"
        )
    logger.warning(
        "email_adapter_console_in_production",
        email_adapter=settings.email_adapter,
        require_email_verification=settings.require_email_verification,
        detail=detail,
    )
    return True


def warn_if_email_channel_without_verification() -> bool:
    """Warn once when notification mail can leave while verification is off (#1948).

    With ``REQUIRE_EMAIL_VERIFICATION=false`` registration stamps ``email_verified``
    without a confirmation. The e-mail notification channel therefore mails only
    accounts that proved their address through a link (``email_confirmed_at``), so
    on such an installation accounts registered while it was off receive nothing
    until they follow a verification link — which only a ``true`` setting sends.
    Applies when a real sender is configured (``EMAIL_ADAPTER`` smtp or resend);
    the console adapter delivers nothing anyway. A warning, not a refusal to start:
    the setting is a legitimate choice for an installation that never sends mail.
    Returns whether it warned.
    """
    if settings.email_adapter == "console" or settings.require_email_verification:
        return False
    logger.warning(
        "email_channel_without_verification",
        email_adapter=settings.email_adapter,
        detail=(
            "a sender is configured but REQUIRE_EMAIL_VERIFICATION is off: accounts registered meanwhile are not"
            " confirmed, so notification mail is withheld from them until REQUIRE_EMAIL_VERIFICATION=true and"
            " the owner follows a verification link"
        ),
    )
    return True


async def start_mdns_announcement() -> MdnsAnnouncer | None:
    """Announce the backend on the local network when ``MDNS_ENABLED`` is set (#3400).

    Discovery is optional: whatever fails here is logged and the start goes on.
    """
    if not settings.mdns_enabled:
        return None
    try:
        from app.common.mdns import MdnsAnnouncer, announced_external_url, create_service_info

        info = create_service_info(
            port=settings.mdns_port,
            version=settings.app_version,
            mode=settings.kamerplanter_mode,
            instance_id=get_instance_identity_service().get_instance_id(),
            external_url=announced_external_url(settings.app_base_url),
        )
        announcer = MdnsAnnouncer(info)
    except Exception:
        logger.warning("mdns_registration_failed", exc_info=True)
        return None
    await announcer.start()
    return announcer


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Again: a server that reconfigured its loggers between import and startup
    # (``uvicorn --log-config``) gets the filters on its new handlers (#1832).
    setup_logging(settings.debug)
    logger.info("startup", app=settings.app_name, version=settings.app_version)
    warn_if_console_email_adapter()
    warn_if_email_channel_without_verification()
    warn_if_dev_conveniences_enabled()

    enforce_default_secret_gate()

    conn = get_connection()
    db = conn.connect()
    # REQ-053 WP 9.3: a client-event unique index a dirty volume blocks is retried every boot and alerted on.
    record_client_event_indexes(ensure_collections(db))
    logger.info("database_ready")

    # NFR-016 / ADR-005: versioned, tracked, lock-guarded migrations run FIRST
    # (fatal on failure — a stale-enum volume must be repaired before any seed
    # reads it, e.g. the retired `harvest` phase from #306). Then the seed
    # registry runs with per-seed error isolation (a bad reference-data seed no
    # longer wedges the whole startup). Inside the same migration lock, after the
    # pending migrations, every boot retires the catalogued legacy indexes an older
    # image's ensure_collections may have re-created (#2064,
    # app/migrations/support/retired_indexes.py) — on every boot, also with nothing pending.
    from app.migrations.framework.runner import run_pending_migrations
    from app.migrations.seeds.registry import run_seeds

    run_pending_migrations(db)
    run_seeds(db)

    # REQ-054 §5.2a (#2888 F-20): the soil-hazard knowledge table is read once per process. Reading it here makes a
    # corrupt or schema-violating seed file fail the boot (fatal, like a migration) instead of the first request
    # that shows a bed's soil hazards.
    get_soil_hazard_knowledge_source().get_table()
    # REQ-055 PS-SOC-070: a list the operator names and nobody can read must not pass for an empty one.
    get_social_blocklist()
    # REQ-055 §9.5: that the switch was off is known only if a start while it was off says so.
    get_public_profile_switch().record_start()

    if settings.kamerplanter_mode == "light":
        logger.info("light_mode_active")

    # Register notification channels
    from app.domain.engines.notification_channel_registry import NotificationChannelRegistry

    # Home Assistant is optional — a missing, unreachable or unresolvable HA_URL
    # must never break startup (graceful degradation, REQ-018). Any failure here
    # just skips the HA notification channel.
    try:
        ha_client = get_ha_client()
        if ha_client is not None:
            from app.data_access.external.ha_notification_channel import HomeAssistantNotificationChannel

            NotificationChannelRegistry.register(
                HomeAssistantNotificationChannel(ha_client, ha_entity_grants=get_ha_entity_grant_service())
            )
            logger.info("notification_channel_registered", channel="home_assistant")
    except Exception:
        logger.warning("notification_channel_registration_failed", channel="home_assistant", exc_info=True)

    from app.data_access.external.apprise_notification_channel import AppriseNotificationChannel

    NotificationChannelRegistry.register(AppriseNotificationChannel())
    logger.info("notification_channel_registered", channel="apprise")

    # Email channel (unconditional, best-effort — must not break startup)
    try:
        from app.common.dependencies import get_email_service
        from app.data_access.external.email_notification_channel import EmailNotificationChannel

        NotificationChannelRegistry.register(EmailNotificationChannel(get_email_service()))
        logger.info("notification_channel_registered", channel="email")
    except Exception:
        logger.warning("notification_channel_registration_failed", channel="email", exc_info=True)

    # Web Push (PWA / browser) channel — only if VAPID keys are configured
    if settings.vapid_public_key and settings.vapid_private_key:
        from app.data_access.external.pwa_notification_channel import PwaNotificationChannel

        NotificationChannelRegistry.register(
            PwaNotificationChannel(settings.vapid_private_key, settings.vapid_contact_email)
        )
        logger.info("notification_channel_registered", channel="pwa")

    # TimescaleDB init (optional)
    if settings.timescaledb_enabled:
        from app.common.dependencies import get_timescale_connection
        from app.data_access.timescale.schema import ensure_timescale_schema

        ts_conn = get_timescale_connection()
        if ts_conn:
            ts_conn.connect()
            ensure_timescale_schema(ts_conn.pool)
            logger.info("timescaledb_ready")
        else:
            logger.warning("timescaledb_enabled_but_connection_failed")

    # NFR-007 metrics on their own port (#2129); off unless METRICS_PORT is set.
    metrics_server = start_configured_metrics_server()

    # Last of the steps that can fail: a start aborted after the announcement would leave it behind.
    mdns_announcer = await start_mdns_announcement()

    # Last step of start-up: what is alive now lives as long as the process; keep it out of every full
    # collection a request triggers (GP-NFR-030 p95, #2526).
    freeze_startup_heap()

    yield

    stop_metrics_server(metrics_server)
    if mdns_announcer:
        await mdns_announcer.stop()
    close_connection()
    logger.info("shutdown")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "REST API of Kamerplanter, an agricultural technology system for plant "
        "lifecycle management (houseplants, vegetables, herbs, cannabis): master "
        "data, sites and locations, phase-driven growing logic, fertilization and "
        "watering, hybrid sensing, tasks, harvest and post-harvest, IPM, "
        "multi-tenancy and GDPR self-service. Authentication uses Bearer tokens "
        "(JWT access tokens or `kp_`-prefixed service-account API keys); "
        "operations marked with an empty security list are deliberately public."
    ),
    contact={"name": "Kamerplanter", "url": "https://github.com/nolte/kamerplanter"},
    license_info={"name": "MIT", "identifier": "MIT"},
    servers=[
        {"url": "/", "description": "Current deployment (same origin)"},
        {"url": "http://localhost:8000", "description": "Local development backend"},
    ],
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    openapi_url="/api/v1/openapi.json",
)


def _route_path_templates(application: Any, _depth: int = 0) -> Iterator[str]:
    """Every route path and mount prefix reachable from *application* — ``loggable_path``'s source (#1795).

    The access log keeps a path segment only when it is a literal segment of some
    route; this yields the templates those segments come from. ``_mounted_paths``
    gives the route paths (behind ``_IncludedRouter.original_router``), the mount
    prefixes add the segments that only exist there (``/t/{tenant_slug}``).

    Deliberately not ``app.openapi()["paths"]``: measured on this tree, the first
    call takes ~5.4 s — on the event loop, at the first access-log line — and it
    omits routes with ``include_in_schema=False``, which still serve requests.
    ``test_route_path_templates_cover_the_openapi_paths`` pins that this walk
    finds every literal segment the OpenAPI document has.
    """
    yield from _mounted_paths(application)
    yield from _mount_prefixes(application, _depth)


def _mount_prefixes(application: Any, _depth: int = 0) -> Iterator[str]:
    if _depth > 10:
        return
    for route in getattr(application, "routes", []) or []:
        nested = getattr(route, "original_router", None)
        if nested is None:
            continue
        for prefix in (
            getattr(nested, "prefix", None),
            getattr(getattr(route, "include_context", None), "prefix", None),
        ):
            if isinstance(prefix, str) and prefix:
                yield prefix
        yield from _mount_prefixes(nested, _depth + 1)


register_route_source(lambda: _route_path_templates(app))

# OpenAPI post-processing (documentation only, spec/project/api-documentation/):
#  1. FastAPI only emits a `security` requirement on operations whose dependency
#     tree contains a security scheme (HTTPBearer in app.common.auth). An
#     operation without any requirement is deliberately public — stamp it with
#     an explicit `security: []` so document consumers can tell "public by
#     design" from "forgotten security".
#  2. A router mounted under a parameterised prefix (e.g. /t/{tenant_slug})
#     whose operations never consume that path parameter still matches it at
#     runtime, but FastAPI omits it from the generated parameter list — declare
#     it so the document satisfies the OpenAPI path-params contract.
_fastapi_openapi = app.openapi
_PATH_PARAM_RE = re.compile(r"\{([^}]+)\}")


def _openapi_postprocessed() -> dict:
    """Fill in path parameters FastAPI cannot see, and nothing else.

    Deliberately absent: response schemas for the ~31 operations that return
    without one. Those are streaming, file, redirect and SSE responses plus
    dynamic passthrough dicts — a response schema would be a lie about what the
    endpoint sends, so they are documented gaps with a reason rather than
    missing work (#850, from the 2026-07-24 API documentation audit). An audit
    that re-reports them should be pointed at this note instead of at the
    operations.
    """
    schema = _fastapi_openapi()
    http_methods = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
    for path, path_item in schema.get("paths", {}).items():
        template_params = _PATH_PARAM_RE.findall(path)
        for method, operation in path_item.items():
            if method not in http_methods:
                continue
            if "security" not in operation:
                operation["security"] = []
            declared = {p["name"] for p in operation.get("parameters", []) if p.get("in") == "path"}
            for name in template_params:
                if name not in declared:
                    operation.setdefault("parameters", []).append(
                        {
                            "name": name,
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string", "title": name.replace("_", " ").title()},
                            "description": "Path segment matched by the mount prefix.",
                        }
                    )
    return schema


app.openapi = _openapi_postprocessed  # type: ignore[method-assign]

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_with_retry_after)


def _route_body_ceilings() -> tuple[RouteBodyCeiling, ...]:
    """#2138 — the one route with a body ceiling of its own: the platform admin's tenant import (full mode)."""
    if settings.kamerplanter_mode != "full":
        return ()
    from app.api.v1.tenant_exports.router import TENANT_IMPORT_PATH
    from app.common.auth import bearer_token_claims_platform_admin

    return (
        RouteBodyCeiling(
            method="POST",
            path=TENANT_IMPORT_PATH,
            max_body_bytes=request_body_limit_bytes(settings.tenant_import_max_upload_mb),
            # SEC-001 (#3140 review): the large ceiling only for a platform admin's access token; a pre-filter,
            # the route's ``require_platform_admin`` stays the gate.
            admits=bearer_token_claims_platform_admin,
        ),
    )


def _route_pattern_ceilings() -> tuple[RoutePatternCeiling, ...]:
    """REQ-053 GP-NFR-051 - the garden-plan import takes a 5 MB JSON file (the global JSON ceiling is 1 MiB)."""
    from app.api.v1.garden_plan.tenant_router import PLAN_IMPORT_MAX_BODY_BYTES, PLAN_IMPORT_PATH_PATTERN

    return (
        RoutePatternCeiling(
            method="POST",
            pattern=re.compile(r"/api/v[0-9]+" + PLAN_IMPORT_PATH_PATTERN),
            max_body_bytes=PLAN_IMPORT_MAX_BODY_BYTES,
        ),
    )


# #2254 — body ceiling and upload spool budget, enforced before FastAPI parses a
# multipart body (which it does before any route code or dependency runs).
# Registered first, so it is the innermost user middleware: its 413/503 answers
# still pass the security headers, the request ID, CORS and the metrics.
app.add_middleware(
    RequestBodyLimitMiddleware,
    max_body_bytes=request_body_limit_bytes(settings.storage_max_file_size_mb),
    spool_budget_bytes=settings.upload_spool_budget_mb * 1024 * 1024,
    spool_wait_seconds=settings.upload_spool_wait_seconds,
    route_ceilings=_route_body_ceilings(),
    pattern_ceilings=_route_pattern_ceilings(),
)


#: Every versioned API answer is ``no-store`` unless its route chose otherwise (MT-044).
_NO_STORE_PREFIX = "/api/v1/"


# Security headers middleware
@app.middleware("http")
async def security_headers_middleware(request: Request, call_next) -> Response:  # type: ignore[type-arg]
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = (
        "no-referrer" if is_public_path(request.url.path) else "strict-origin-when-cross-origin"
    )
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    # API responses are JSON. A `default-src 'none'` CSP is the strictest
    # safe option: nothing should be loaded from a JSON document. The
    # /docs and /redoc endpoints serve HTML+JS via FastAPI's bundled
    # CDN-based Swagger UI; relaxing CSP for them would defeat the
    # purpose, so the deployment is expected to disable those endpoints
    # in production (NFR-014 §3.2 / kamerplanter-debug-endpoints.yaml).
    # A default, not an override: the garden-plan SVG download names its own policy (REQ-053 GP-NFR-052 (e),
    # ``default-src 'none'``), and a middleware that wrote last would have discarded it.
    if "content-security-policy" not in response.headers:
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    # MT-044 (#2144): tenant-private JSON must not be kept by a shared proxy or the
    # browser cache after logout or a tenant switch. A default, not an override: a
    # route that decided its own caching keeps it (attachment and pest-image
    # downloads answer ``private, no-cache`` with an ETag, token downloads
    # ``no-store`` (#2254), the SSE stream ``no-cache``, the three offline reads of the garden plan
    # ``private, no-cache`` (REQ-053 §32.6 Pkt. 13, ``app/common/cache_control.py``).
    if request.url.path.startswith(_NO_STORE_PREFIX) and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = API_DEFAULT_CACHE_CONTROL
    return response


# Request-ID middleware — registered AFTER security_headers so it runs FIRST (LIFO)
@app.middleware("http")
async def _request_id_middleware(request: Request, call_next) -> Response:  # type: ignore[type-arg]
    return await request_id_middleware(request, call_next)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    # The garden-plan exports report their scale and an A3 suggestion in headers (REQ-053 WP 5.2); a cross-origin
    # SPA reads response headers only when they are exposed. ``Retry-After`` tells a refused manual weather fetch
    # (429) when a new one is possible (REQ-046 §3.6a, #2934); it is not a CORS-safelisted response header.
    expose_headers=["Content-Disposition", "X-Plan-Scale", "X-Plan-Suggested-Paper", "Retry-After"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(PublicPathCredentialsMiddleware)

# Outermost: records every request, including one CORS or the security
# middleware answered, with the route pattern the router matched (#2129).
app.add_middleware(MetricsMiddleware)

app.include_router(api_router)
# REQ-055 PS-UX-019: the address people share, outside the API.
app.include_router(page_router)


_API_MAJOR_PATH = re.compile(r"^/api/v(\d+)(?:/|$)")


def supported_api_majors(application: FastAPI) -> list[int]:
    """Return the API major versions this deployment actually serves (#1124).

    **Derived from the mounted routes, never a maintained list.** The Android
    client is a separate release train against a *self-hosted* backend, so the two
    drift in both directions and the client has to negotiate the highest major both
    sides support. Until now it probed ``/api/v{n}/openapi.json`` downward from the
    highest major it knew — a workaround, and one that cannot distinguish "major
    not served" from "server briefly unreachable".

    A hand-maintained constant would answer that question and then go stale the
    first time a major is added or retired — replacing a probe that is at least
    *true* with a declaration that might not be. Reading the router table means the
    answer is wrong only if the routes are.

    Sorted ascending; the client takes the highest it also supports.

    **Deliberately recomputed per request, measured rather than assumed** (#1210,
    SEC-003). The walk covers 793 paths at 0.37 ms per call on the current tree —
    below the noise of the HTTP round trip, and not what made this endpoint an
    amplification point (the synchronous TimescaleDB / knowledge-service probes in
    ``root_health`` are, and the rate limit now bounds those). Caching it would buy
    that 0.37 ms for two real costs: computing it at startup is not even
    observable in this suite, because ``TestClient(app)`` outside a context manager
    never runs the lifespan — a startup-filled cache would answer ``[]`` to every
    api-tier test and to anything else that skips it — and memoising it lazily
    reintroduces exactly the staleness this function exists to eliminate, since the
    answer would then be "the routes as they were at the first request" rather than
    "the routes".
    """
    return sorted({int(m.group(1)) for path in _mounted_paths(application) if (m := _API_MAJOR_PATH.match(path))})


def _mounted_paths(application: Any, _depth: int = 0) -> Iterator[str]:
    """Yield every route path reachable from ``application``, following inclusions.

    ``include_router`` does not flatten child routes onto ``app.routes`` in this
    FastAPI version — it appends an ``_IncludedRouter`` wrapper that keeps the real
    router behind ``original_router``. A first version of this walked ``app.routes``
    only and *appeared* to work: it returned ``[1]`` for the real application, but
    from ``/api/v1/openapi.json`` — a **docs** route — rather than from any API
    route. Right answer, accidental derivation, and it yielded an empty list for a
    freshly mounted v2 in a test, which is how it was caught.

    ``_depth`` bounds the recursion: a router graph is never deep, and a cycle here
    would hang the health endpoint.
    """
    if _depth > 10:
        return
    for route in getattr(application, "routes", []) or []:
        path = getattr(route, "path", None)
        if isinstance(path, str):
            yield path
        nested = getattr(route, "original_router", None)
        if nested is not None:
            yield from _mounted_paths(nested, _depth + 1)


@app.get("/api/health", tags=["health"])
@process_memory_limiter.limit(settings.rate_limit_health)
def root_health(request: Request) -> dict:
    """Root-level health endpoint for M2M consumers (HA integration).

    Carries ``supported_majors`` (#1124) because this is the one endpoint a client
    can reach *before* it has chosen an API major — putting the negotiation input
    behind a versioned path would be circular. It is also unauthenticated, which
    the negotiation needs: a client picks its base URL before it has a token.

    May carry ``build_revision`` (#1210) because ``version`` cannot answer "which
    build am I running?". ``version`` is the API contract version — a constant
    that stays ``1.0.0`` across every deployment — so an operator holding a merged
    fix had no way to tell whether it had arrived, other than re-triggering the
    bug. When present it is reported *in addition to* ``version``, never instead of
    it: ``version`` also feeds OpenAPI ``info.version`` and the mDNS advertisement,
    which must keep describing the contract rather than the build.

    **The field is opt-in and absent by default** (``HEALTH_EXPOSE_BUILD_REVISION``).
    On an unauthenticated endpoint the SHA is not the sensitive part — the
    repository is public — the mapping *this host → that commit* is, because it
    yields the exact hash-pinned dependency set and the exact list of merged
    security fixes this instance is missing. Absent, the key does not appear at
    all; it is never reported as ``"unknown"``, which means something else
    ("willing to answer, nothing baked in") and which a drift-detection consumer
    has to be able to tell apart from a deliberately silent instance.

    Rate-limited per client IP (``rate_limit_health``, SEC-003), counted in this
    process's memory only (``process_memory_limiter``, #2048): a health request
    never waits on the shared limiter storage, also not while Valkey is down.
    The endpoint is unauthenticated and does real work — the router-graph walk below plus, where
    enabled, **synchronous** probes into TimescaleDB and the knowledge service —
    which made it a cheap amplification point into internal services. The
    Kubernetes liveness/readiness probes hit ``/api/v1/health/live`` and
    ``/api/v1/health/ready`` instead and stay unlimited.

    ``request`` is unused by the body: SlowAPI resolves the client from it, and
    requires it by that name.
    """
    result: dict = {
        "status": "healthy",
        "version": settings.app_version,
        "mode": settings.kamerplanter_mode,
        "supported_majors": supported_api_majors(app),
    }
    if settings.health_expose_build_revision:
        result["build_revision"] = settings.resolve_build_revision()
    if settings.timescaledb_enabled:
        from app.common.dependencies import get_observation_repo

        result["timescaledb"] = "available" if get_observation_repo().is_available() else "unavailable"
    if settings.knowledge_service_enabled:
        from app.common.dependencies import get_knowledge_client

        client = get_knowledge_client()
        result["knowledge_service"] = "available" if client and client.health() else "unavailable"
    return result


# The unauthenticated ``/uploads/tasks`` static mount that stood here is gone
# with #1339. It was the surviving half of a task-photo design that was never
# finished: no route ever wrote into that directory (the upload button posted to
# a path no router served), so it has been empty in every deployment and served
# nothing. Had the missing half ever landed in that shape it would have published
# every tenant's task photos to anyone who could guess a filename — no auth, no
# tenant check. Task photos now go through the NFR-013 attachment fundament
# instead (``app/api/v1/tasks/photo_router.py``), which is tenant-scoped,
# permission-gated and covered by the DSGVO retention scope.

app.add_exception_handler(KamerplanterError, app_error_handler)  # type: ignore[arg-type]
app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
app.add_exception_handler(Exception, unhandled_error_handler)  # type: ignore[arg-type]
