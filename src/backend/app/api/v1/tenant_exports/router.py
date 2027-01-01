"""Routes of the tenant export and import (REQ-056 §8, §14, #2138) — full mode only.

``/tenants/{slug}/exports…`` is deliberately **not** behind
:func:`~app.common.auth.get_current_tenant`: a ``pending_deletion`` tenant resolves for
nobody (#2105), yet its management may export it inside the grace (REQ-056 §8.1). The
service resolves the slug and proves lead ∧ management from the stored membership;
an unknown slug and a tenant the caller may not export are one answer (403, §12.2).
None of these routes accepts an API key or a service account (403).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Depends, File, Form, Path, Request, UploadFile
from fastapi.responses import StreamingResponse
from limits import parse as parse_rate_limit
from starlette.concurrency import run_in_threadpool

from app.api.v1.auth.router import limiter, user_rate_limit_key
from app.api.v1.tenant_exports.schemas import (
    TenantExportCreateRequest,
    TenantExportResponse,
    TenantImportCarePlanResponse,
    TenantImportConfirmRequest,
    TenantImportListEntryResponse,
    TenantImportResponse,
    TenantImportStartRequest,
)
from app.common.auth import (
    get_authenticated_with_api_key,
    get_current_user,
    get_is_platform_admin,
    require_account_principal,
    require_platform_admin,
)
from app.common.dependencies import get_tenant_export_service
from app.common.exceptions import ValidationError
from app.common.openapi_responses import AUTH_CRUD_RESPONSES, STEP_UP_RESPONSES
from app.common.pagination import PaginationParams, get_pagination
from app.common.request_ip import resolve_client_ip
from app.config.settings import settings
from app.domain.models.user import User
from app.domain.services.tenant_export_service import StepUpFactors, TenantExportService

logger = structlog.get_logger(__name__)

tenant_router = APIRouter(prefix="/tenants", tags=["tenants"], responses=AUTH_CRUD_RESPONSES)
admin_router = APIRouter(prefix="/admin/platform", tags=["admin-platform"], responses=AUTH_CRUD_RESPONSES)

#: The import route, relative to ``admin_router``; its full path carries the route's own body ceiling
#: in ``RequestBodyLimitMiddleware`` (``TENANT_IMPORT_MAX_UPLOAD_MB``, #2138). The guard
#: ``tests/unit/guards/test_tenant_import_body_ceiling_names_the_route.py`` holds the path to the app's route.
IMPORT_ROUTE = "/tenant-imports"
TENANT_IMPORT_PATH = f"/api/v1{admin_router.prefix}{IMPORT_ROUTE}"

_ZIP_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {"content": {"application/zip": {}}, "description": "The tenant archive as a ZIP file."}
}


def _archive_response(stream: AsyncIterator[bytes], export_key: str) -> StreamingResponse:
    return StreamingResponse(
        stream,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="kamerplanter-tenant-export-{export_key}.zip"'},
    )


# ── the tenant's management ─────────────────────────────────────────


@tenant_router.post(
    "/{tenant_slug}/exports", status_code=202, response_model=TenantExportResponse, responses=STEP_UP_RESPONSES
)
def request_tenant_export(
    body: TenantExportCreateRequest,
    tenant_slug: str = Path(description="URL slug of the tenant to export."),
    user: User = Depends(require_account_principal),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> TenantExportResponse:
    """Request an export of the whole tenant (REQ-056 §8.2, AK-26 … AK-28) — ``202 Accepted``.

    The lead role **and** the ``management`` scope, from the stored membership, plus the requester's
    own step-up (``tenant_export``, bound to the tenant's key: ``current_password`` or ``step_up_token`` /
    ``step_up_code``). Possible in ``active`` and ``pending_deletion``. ``409 EXPORT_ALREADY_RUNNING``
    while one runs; ``429`` past ``TENANT_EXPORTS_PER_DAY`` in 24 hours. Every member with the
    management scope is mailed, and ``tenant_export_requested`` is audited. A Celery task writes the
    archive; poll ``GET /tenants/{slug}/exports`` until ``completed``.
    """
    request = service.request_export(
        requester=user,
        authenticated_with_api_key=via_api_key,
        origin="tenant_management",
        factors=body.to_factors(),
        client_ip=client_ip,
        slug=tenant_slug,
    )
    return TenantExportResponse.from_request(request)


@tenant_router.get("/{tenant_slug}/exports", response_model=list[TenantExportResponse])
def list_tenant_exports(
    tenant_slug: str = Path(description="URL slug of the exported tenant."),
    pagination: PaginationParams = Depends(get_pagination),
    user: User = Depends(require_account_principal),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> list[TenantExportResponse]:
    """The caller's own exports of the tenant, newest first (paginated); lead ∧ management, never an API key."""
    return [
        TenantExportResponse.from_request(r)
        for r in service.list_exports(
            requester=user,
            authenticated_with_api_key=via_api_key,
            origin="tenant_management",
            slug=tenant_slug,
            offset=pagination.offset,
            limit=pagination.limit,
        )
    ]


@tenant_router.get(
    "/{tenant_slug}/exports/{export_key}/download", response_class=StreamingResponse, responses=_ZIP_RESPONSE
)
@limiter.limit(settings.rate_limit_export_download)
async def download_tenant_export(
    request: Request,
    tenant_slug: Annotated[str, Path(description="URL slug of the exported tenant.")],
    export_key: Annotated[str, Path(description="Key of the export request.")],
    user: User = Depends(require_account_principal),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> StreamingResponse:
    """Stream the archive to the person who requested it, until it expires (NFR-011 R-05; 404 after).

    Never with an API key (403); every download is audited (``tenant_export_downloaded``).
    """
    export = await run_in_threadpool(
        service.prepare_download,
        export_key,
        requester=user,
        authenticated_with_api_key=via_api_key,
        origin="tenant_management",
        slug=tenant_slug,
    )
    return _archive_response(await service.open_download(export), export.key or export_key)


# ── the platform admin ──────────────────────────────────────────────


def audit_refused_import_caller(
    user: User = Depends(get_current_user),
    platform_admin: bool = Depends(get_is_platform_admin),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> None:
    """Audit a signed-in caller the import route's ``require_platform_admin`` is about to refuse (AK-53, #3140).

    Declared on the route **before** that gate: FastAPI resolves a route's dependencies in declaration order,
    and both share the cached ``get_is_platform_admin`` answer, so this records exactly the refusal the gate
    then raises (``tenant_import_requested``, ``refused:FORBIDDEN``, the caller as actor). It refuses nobody
    itself. An unauthenticated request fails in ``get_current_user`` first and leaves no entry.

    SEC-004 of the #3140 review: the route's ``@limiter.limit`` runs only after the dependencies, so it never
    counts a caller this gate refuses. The refusals one account gets audited are therefore bounded here, in a
    window of their own at the route's rate (``RATE_LIMIT_TENANT_IMPORT``, counted in the limiter's shared
    storage): past it the caller is still refused, but no further entry is written until the window ends.
    """
    if platform_admin:
        return
    if not _refusal_audit_admitted(user.key or ""):
        logger.info("tenant_import.refusal_audit_suppressed")
        return
    service.audit_refused_import(requester=user, code="FORBIDDEN")


def _refusal_audit_admitted(user_key: str) -> bool:
    """Whether one more ``refused:FORBIDDEN`` entry of *user_key* fits its window (SEC-004, #3140 review)."""
    window = parse_rate_limit(settings.rate_limit_tenant_import)
    return bool(limiter.limiter.hit(window, "tenant_import_refused_audit", f"user:{user_key}"))


@admin_router.post(
    "/tenants/{key}/exports", status_code=202, response_model=TenantExportResponse, responses=STEP_UP_RESPONSES
)
def admin_request_tenant_export(
    body: TenantExportCreateRequest,
    key: str = Path(description="Key of the tenant to export."),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> TenantExportResponse:
    """Export a tenant as platform admin, in every state but ``deleted`` (REQ-056 §8.2, AK-27); step-up."""
    request = service.request_export(
        requester=admin,
        authenticated_with_api_key=via_api_key,
        origin="platform_admin",
        factors=body.to_factors(),
        client_ip=client_ip,
        tenant_key=key,
    )
    return TenantExportResponse.from_request(request)


@admin_router.get("/tenants/{key}/exports", response_model=list[TenantExportResponse])
def admin_list_tenant_exports(
    key: str = Path(description="Key of the exported tenant."),
    pagination: PaginationParams = Depends(get_pagination),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> list[TenantExportResponse]:
    """The admin's own exports of the tenant, newest first (paginated); never an API key."""
    return [
        TenantExportResponse.from_request(r)
        for r in service.list_exports(
            requester=admin,
            authenticated_with_api_key=via_api_key,
            origin="platform_admin",
            tenant_key=key,
            offset=pagination.offset,
            limit=pagination.limit,
        )
    ]


@admin_router.get(
    "/tenants/{key}/exports/{export_key}/download", response_class=StreamingResponse, responses=_ZIP_RESPONSE
)
@limiter.limit(settings.rate_limit_export_download)
async def admin_download_tenant_export(
    request: Request,
    key: Annotated[str, Path(description="Key of the exported tenant.")],
    export_key: Annotated[str, Path(description="Key of the export request.")],
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> StreamingResponse:
    """Stream an archive the admin requested, until it expires; never an API key; audited."""
    export = await run_in_threadpool(
        service.prepare_download,
        export_key,
        requester=admin,
        authenticated_with_api_key=via_api_key,
        origin="platform_admin",
        tenant_key=key,
    )
    return _archive_response(await service.open_download(export), export.key or export_key)


#: F-17 (#3140) — the upload no longer takes the mapping and the plan; a client that still sends them is told so.
_MOVED_TO_START = (
    "member_mapping and plan_key are no longer part of the upload: send them with "
    "POST /api/v1/admin/platform/tenant-imports/{import_key}/start once the pre-check is done."
)


@admin_router.post(IMPORT_ROUTE, status_code=202, response_model=TenantImportResponse, responses=STEP_UP_RESPONSES)
@limiter.limit(settings.rate_limit_tenant_import, key_func=user_rate_limit_key)
def admin_import_tenant(
    request: Request,
    archive: UploadFile = File(description="A tenant archive (kamerplanter-tenant-export/2)."),
    member_mapping: str | None = Form(
        default=None,
        deprecated=True,
        description="Moved to POST …/tenant-imports/{import_key}/start (F-17); a non-empty value is refused with 422.",
    ),
    plan_key: str | None = Form(
        default=None,
        deprecated=True,
        description="Moved to POST …/tenant-imports/{import_key}/start (F-17); a non-empty value is refused with 422.",
    ),
    current_password: str | None = Form(default=None, max_length=128),
    step_up_code: str | None = Form(default=None, max_length=32),
    step_up_token: str | None = Form(default=None, max_length=128),
    _audited: None = Depends(audit_refused_import_caller),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> TenantImportResponse:
    """Upload a tenant archive for its pre-check (REQ-056 §8.4, F-17) — platform admin + step-up, ``202 Accepted``.

    Decided here, without opening the archive (v1.9, #3140): the platform-admin role (``403``), the size
    (``413``) and the step-up ``tenant_import`` bound to ``archive:<first 32 hex digits of the upload's SHA-256>``.
    A refusal of these stores nothing and is audited (``refused:<code>``). Not audited is the request's shape: a
    ``member_mapping`` or ``plan_key`` sent with the upload is refused ``422 VALIDATION_ERROR`` before the service
    is reached (nothing stored, no hash computed). An object storage that does not take the upload answers ``503
    IMPORT_STORAGE``: the record it was meant for ends ``failed``/``IMPORT_STORAGE`` (audited ``failed:<code>``),
    upload again later. Every other upload — a damaged archive too — is stored and answered with the record
    (``status: pending``, ``verified: null``). The step-up counts as your own confirmation of this archive for one
    hour (``confirmed_until``). No tenant is founded by the upload.

    The ``bulk`` worker then pre-checks the stored archive: ZIP directory bounds, format and migration level
    (``IMPORT_FORMAT_UNSUPPORTED``), checksums (``IMPORT_CHECKSUM_MISMATCH``), that every row and edge belongs to
    the archived tenant, every reference field declared (``IMPORT_UNDECLARED_REFERENCE``), every row and
    ``tenant.json`` accepted by the data model (``IMPORT_DOCUMENT_INVALID``, entries ``<collection>/<key>: <field
    path>``, never the value; edges are not model-checked), every object key and type, every global catalogue entry
    present (``IMPORT_MISSING_CATALOG_ENTRIES``). A refusal ends the record ``failed`` with that code and at most 200
    ``failure_entries``, the upload deleted. Admitted, the record waits ``awaiting_start`` with the origin
    (``source_name``, ``source_slug``), ``verified`` and the members (names only for an admin with a fresh
    confirmation); start it with ``POST …/tenant-imports/{import_key}/start``. ``member_mapping`` and ``plan_key``
    moved there: sending them here is ``422 VALIDATION_ERROR``. ``413`` above ``TENANT_IMPORT_MAX_UPLOAD_MB`` — this
    route's own body ceiling; every other upload keeps ``STORAGE_MAX_FILE_SIZE_MB``. The ceiling never exceeds
    ``UPLOAD_SPOOL_BUDGET_MB``.
    """
    if member_mapping or plan_key:
        raise ValidationError(_MOVED_TO_START)
    handle = archive.file
    handle.seek(0, 2)
    size = handle.tell()
    handle.seek(0)
    accepted = service.request_import(
        handle,
        size_bytes=size,
        requester=admin,
        authenticated_with_api_key=via_api_key,
        factors=StepUpFactors(password=current_password, code=step_up_code, reauth_token=step_up_token),
        client_ip=client_ip,
    )
    return TenantImportResponse.from_view(accepted)


@admin_router.post(
    "/tenant-imports/{import_key}/confirm", response_model=TenantImportResponse, responses=STEP_UP_RESPONSES
)
@limiter.limit(settings.rate_limit_tenant_import, key_func=user_rate_limit_key)
def admin_confirm_tenant_import(
    request: Request,
    body: TenantImportConfirmRequest,
    import_key: str = Path(description="Key of the import request."),
    _audited: None = Depends(audit_refused_import_caller),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    client_ip: str | None = Depends(resolve_client_ip),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> TenantImportResponse:
    """Confirm the record's archive with your own step-up — names and start for one hour (F-17, D2).

    No file and no mapping: the step-up ``tenant_import`` is bound to the record's ``step_up_target``
    (``archive:<32 hex>``). An account without a password requests a code for that act and target
    (``POST /users/me/step-up-code``) or re-authenticates at its provider, and sends it here. The confirmation is
    yours alone and valid one hour (``confirmed_until``); it does not confirm the import for anyone else. Possible
    while the pre-check runs or the record waits for its start, else ``409 IMPORT_NOT_STARTABLE``. Refusals are
    audited (``refused:<code>``), the confirmation as ``confirmed`` — both with the archive's hash, never a name.
    """
    confirmed = service.confirm_tenant_import(
        import_key,
        requester=admin,
        authenticated_with_api_key=via_api_key,
        factors=body.to_factors(),
        client_ip=client_ip,
    )
    return TenantImportResponse.from_view(confirmed)


@admin_router.post(
    "/tenant-imports/{import_key}/start",
    status_code=202,
    response_model=TenantImportResponse,
    responses=STEP_UP_RESPONSES,
)
@limiter.limit(settings.rate_limit_tenant_import, key_func=user_rate_limit_key)
def admin_start_tenant_import(
    request: Request,
    body: TenantImportStartRequest,
    import_key: str = Path(description="Key of the import request."),
    _audited: None = Depends(audit_refused_import_caller),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> TenantImportResponse:
    """Start the import of a pre-checked archive into a **new** tenant (REQ-056 §8.4, F-17) — ``202 Accepted``.

    Needs your own confirmation of this archive, at most one hour old (the upload's step-up, or ``…/confirm``):
    else ``401 IMPORT_CONFIRMATION_REQUIRED``. The record must wait for its start (``409 IMPORT_NOT_STARTABLE``).
    Refused synchronously, founding nothing and leaving the record startable: a mapped key that is no member of the
    archive, an address without an existing, active account, an invalid role or scope, an account mapped twice
    (row-exact ``422 IMPORT_MEMBER_NOT_FOUND``, the archive keys in ``details``), an unknown plan (``422
    VALIDATION_ERROR``) and more accounts than the plan admits (``422 MEMBER_LIMIT_REACHED``; the accounts are the
    mapped ones plus you when no mapped member is lead with management). The role and scopes are the ones you send,
    never the archive's. Refusals are audited ``refused:<code>`` with the archive's hash.

    Accepted, the ``bulk`` worker imports the stored upload (no new upload): it verifies it again, checks the
    plan's storage and photo quotas (``STORAGE_QUOTA_EXCEEDED``, ``PHOTO_QUOTA_EXCEEDED``) and writes the tenant.
    You are the acting admin: in the audit (``tenant_imported``, ``failed:<code>``) and the owner when no mapped
    member is lead with management; the uploader stays on the record. A run that fails founds nothing and returns
    the record to ``awaiting_start`` with ``failure_reason`` — start it again. Poll
    ``GET /admin/platform/tenant-imports/{import_key}``.
    """
    started = service.start_tenant_import(
        import_key,
        requester=admin,
        authenticated_with_api_key=via_api_key,
        member_mapping=body.mapping(),
        plan_key=body.plan_key,
    )
    return TenantImportResponse.from_view(started)


@admin_router.post("/tenant-imports/{import_key}/care-plans", response_model=list[TenantImportCarePlanResponse])
@limiter.limit(settings.rate_limit_tenant_import, key_func=user_rate_limit_key)
def admin_generate_import_care_plans(
    request: Request,
    import_key: str = Path(description="Key of the refused import."),
    _audited: None = Depends(audit_refused_import_caller),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> list[TenantImportCarePlanResponse]:
    """Generate the shared care plans this import was refused for (F-57) — platform admin in person, no body.

    Exactly the plans the stored refusal names in ``catalogue_refusals[].care_plan``, each built like the one every
    garden gets when it opens the plan of a shared species for the first time. A plan that is there is never rebuilt,
    so repeating the call changes nothing. The import itself is not started again: upload the archive once more, or
    start the import when the record still waits for its start. An empty list: the refusal names no such plan.
    """
    return TenantImportCarePlanResponse.from_results(
        service.generate_missing_care_plans(import_key, requester=admin, authenticated_with_api_key=via_api_key)
    )


@admin_router.get(IMPORT_ROUTE, response_model=list[TenantImportListEntryResponse])
def admin_list_tenant_imports(
    pagination: PaginationParams = Depends(get_pagination),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> list[TenantImportListEntryResponse]:
    """Every pre-check and import, newest upload first (paginated) — platform admin in person (F-33).

    Per entry: the upload date, the source (name and slug of the archived garden), the target garden, the uploading and
    the starting admin, the state, the phase of a running import (``validating`` → ``writing`` → ``readings``) and the
    failure code with its entries. A pre-check that failed on an archive error is listed ``failed`` with its code; a
    pre-checked archive nobody started within 24 hours of its upload is ``expired``. A refusal before the upload was
    stored (role, size, step-up) is no entry — it is in the security audit only; a ``413`` of the body ceiling and an
    unauthenticated request are neither. Never a member name: those stay behind your own confirmation of the record
    (``GET …/tenant-imports/{import_key}``). Never with an API key (403). Entries go 30 days after their end (NFR-011
    R-40).
    """
    return [
        TenantImportListEntryResponse.from_entry(entry)
        for entry in service.list_imports(
            requester=admin,
            authenticated_with_api_key=via_api_key,
            offset=pagination.offset,
            limit=pagination.limit,
        )
    ]


@admin_router.get("/tenant-imports/{import_key}", response_model=TenantImportResponse)
def admin_get_tenant_import(
    import_key: str = Path(description="Key of the import request."),
    admin: User = Depends(require_platform_admin),
    via_api_key: bool = Depends(get_authenticated_with_api_key),
    service: TenantExportService = Depends(get_tenant_export_service),
) -> TenantImportResponse:
    """The import's state, phase, origin, report and step-up target; never an API key.

    The member names (``members``) only for an admin with an own confirmation of this archive at most one hour old
    (``members_visible``); every other platform admin sees the state, the origin and ``member_count`` without names.
    """
    return TenantImportResponse.from_view(
        service.get_import(import_key, requester=admin, authenticated_with_api_key=via_api_key)
    )
