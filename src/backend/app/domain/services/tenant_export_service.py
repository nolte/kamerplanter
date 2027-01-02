"""Tenant export and import (REQ-056 §8, #2138, audit MT-042).

**Export** (``POST /tenants/{slug}/exports``, ``POST /admin/platform/tenants/{key}/exports``):
the management of a tenant — the lead role **and** the ``management`` scope, proven from
the stored membership like a tenant deletion — or a platform admin asks; the requester's
own step-up (``tenant_export``, bound to the tenant's key) confirms it; at most one export
runs per tenant (``409 EXPORT_ALREADY_RUNNING``) and at most ``TENANT_EXPORTS_PER_DAY`` are
requested in 24 hours (``429``). The request is recorded and answered ``202``; a Celery task
on the ``bulk`` queue writes the archive (:class:`TenantArchiveWriter`) and stores it under
``t/<tenant>/tenant_export/<export_key>.zip``. Larger than the **export limit** — the smaller of the
tenant's effective storage quota plus 10 % and this installation's import limit, the import limit
alone for an unlimited quota — or out of space while it is written (``ENOSPC``), and the run ends
``failed``/``too_large`` without a partial archive. Before it is ``completed`` the finished archive
is read back with the import's own reader, record, object and document checks
(:meth:`TenantExportService._read_archive`, :meth:`~TenantExportService._checked_records`,
:meth:`~TenantExportService._check_objects`, :meth:`~TenantExportService._require_readable_records`, the same
bounds): an archive the import would refuse ends ``failed``/``not_importable`` with the violated limit and the
refused entries on the record (REQ-056 §8.3 v1.14, #3140, #3204).
The archive is downloadable by its requester only, until NFR-011 R-05 (the hourly
``retention.expire_data_exports`` beat removes it with the personal exports).

**Import** in three steps (REQ-056 §8.4 v1.13, F-17): the upload (``POST /admin/platform/tenant-imports``,
platform admins only, step-up ``tenant_import`` bound to ``archive:<first 32 hex of the upload's SHA-256>``)
decides only what needs no archive — the person, the role, the size, the step-up, an object storage; a
refusal there stores nothing and is audited (``refused:<code>``) — and is answered ``202``; the upload's
step-up is the uploader's confirmation. The ``bulk`` task pre-checks the stored archive, keeps its origin,
signature status and member preview on the record and waits (``awaiting_start``). Another admin confirms
per step-up (``…/confirm``, valid one hour, bound to that admin); whoever starts (``…/start`` with the member
mapping and the plan) is the acting admin. The started run reads the stored upload again and verifies it
(ZIP directory bounds, format, checksums, the manifest signature, ownership of every row, declared
references, every row and ``tenant.json`` against the data model (``IMPORT_DOCUMENT_INVALID``,
:mod:`~app.domain.engines.tenant_document_check`), object keys and types, catalogue entries, that every
mapped key is a member of the archive, the target plan's quotas) **before** anything is written — in the
pre-check a refusal ends the import ``failed`` with the code and at most 200 entries on the record, the upload
deleted — and imports it into a **new** tenant with new keys for every document
(:class:`TenantImportEngine`). A refusal or failure of the started run returns the record to
``awaiting_start`` with its code and keeps the upload, so it can be started again (stored bytes that no
longer match the archive's hash end it ``failed``). A pre-checked archive stays startable
:data:`~app.domain.models.tenant_export.PRECHECK_VALIDITY` (24 hours) from its upload; then the hourly sweep deletes
the upload, empties the member preview and ends the record ``expired`` (F-33). Every record — pre-check or import,
with its origin, the admins, the state, the phase of a running import and the failure — is listed for platform
admins (:meth:`TenantExportService.list_imports`, F-33). The tenant is founded ``importing`` (it resolves for
nobody) with inactive memberships, and only becomes ``active`` once every row is written. Its key is
recorded on the request *before* the founding, so a run that dies at any point leaves a
request that names its tenant. A failure part-way removes everything the run wrote; when
that removal itself fails, the tenant stays ``importing`` and the request ``cleanup_pending``
with the tenant's key, and the hourly beat erases it through the tenant-erasure inventory —
as it does for a run that died. Every refused or failed import is audited
(``tenant_import_requested`` with the outcome and the archive's SHA-256).

**Trust** (SEC-003 of the PR #2267 review): the per-part SHA-256 in the manifest only detects
corruption — anyone can recompute it. An archive is *verified* when its manifest carries this
installation's HMAC signature; a foreign or unsigned archive is imported as *unverified* (the
request says so). Roles never come from the archive: the admin confirms each mapped member's
role and scopes.

**Catalogue rows go by name** (REQ-056 §8.4, F-56, #3393): a key means another row in another installation. The
export writes ``catalogue.jsonl`` with the name of every shared row the archive refers to, the import finds the row
by it (:mod:`~app.domain.engines.tenant_catalogue_names`) and refuses one it does not find exactly once - before the
garden is founded, and without ever writing the shared catalogue.

**Quotas of the target plan** (REQ-056 §8.4 step 6, AK-46): the new tenant does not exist yet, so
the archive is held against the plan the import founds it on (``EntitlementService.require_for_new_tenant``)
— the members it will have (the mapped accounts and the owner), the bytes its attachments will hold
(one charge per storage key, the object's own size, as the storage quota counts them) and the gallery
photos of each plant. The run checks them before the tenant is founded and ends ``failed`` with the
dimension's own code (``MEMBER_LIMIT_REACHED``, ``STORAGE_QUOTA_EXCEEDED``, ``PHOTO_QUOTA_EXCEEDED``)
without having written anything (since v1.9 only there: the request no longer reads the archive).

**Readings** (REQ-056 §8.3): with TimescaleDB, the tenant's raw readings and hourly/daily buckets
travel as the optional part ``timeseries/readings.csv``, streamed page by page from a read bound to the
tenant (``IObservationRepository.iter_tenant_readings``) through the same writer and the same size limit
as every other part. Without TimescaleDB there is no reader and no part.

**Importing readings** (REQ-056 §8.4, F-16): the verification checks the part's checksum and every row's
shape while streaming it (a mismatch fails the pre-check, ``IMPORT_CHECKSUM_MISMATCH``). After the documents
and objects the run — phase ``readings`` — streams the part again from the stored archive (only the archive's
size limit bounds it) and writes its **raw** rows to the new tenant's sensors
(:class:`~app.domain.engines.tenant_readings_engine.RawReadingsImport`): rows of a sensor not in the archive and
rows before the first hour inside the raw retention are skipped and counted. The archived hourly and daily buckets
(F-34) are written in the same pass directly as materialised buckets (``insert_archived_buckets``), layered by the
cut-offs of :func:`~app.domain.engines.tenant_readings_engine.layer_cutoffs` — where no raw row (or hourly bucket)
can rebuild them, and with a day of overlap where a later refresh may rebuild them from the rows written below.
Then the run has ``sensor_hourly`` built from the raw cut-off on and ``sensor_daily`` from the daily built-from day
on (``refresh_imported_periods``) — never further back. Before the first bucket is written the layout of the
aggregates is checked (``require_aggregate_layout``). A failure rolls the readings back with everything else (the
tenant erasure's ``delete_by_tenant``, which deletes every bucket of the tenant and refreshes its own period);
without TimescaleDB the report says the part was skipped.

Edges are not checked against a model (there are none); they stay under the importable-edge rules (§8.4 step 2).
"""

from __future__ import annotations

import errno
import hashlib
import hmac
import re
import secrets
import tempfile
import unicodedata
from collections import Counter
from collections.abc import AsyncIterator, Callable, Generator, Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import IO, Any, NamedTuple, cast

import structlog

from app.common.async_bridge import run_async
from app.common.datetimes import now_utc
from app.common.enums import (
    AdminScope,
    EntitlementDimension,
    SecurityAuditAction,
    SecurityAuditVia,
    TenantRole,
    TenantStatus,
)
from app.common.exceptions import (
    ExportAlreadyRunningError,
    ForbiddenError,
    ImagePixelLimitError,
    ImportConfirmationRequiredError,
    ImportDispatchFailedError,
    ImportNotStartableError,
    ImportStorageUnavailableError,
    KamerplanterError,
    MemberLimitReachedError,
    NotFoundError,
    PayloadTooLargeError,
    PhotoQuotaExceededError,
    PlantIdentityLimitReachedError,
    RateLimitError,
    StorageQuotaExceededError,
    TenantImportRefusedError,
    ValidationError,
)
from app.common.log_privacy import log_subject, log_tenant
from app.common.stored_documents import owned_or_conflict
from app.data_access.arango.collections import GRAPH_EDGE_DEFINITIONS
from app.domain.calculators.scientific_name import normalize_scientific_name
from app.domain.engines.catalogue_identity import CATALOGUE_KEYS
from app.domain.engines.membership_engine import MembershipEngine
from app.domain.engines.plant_identity_engine import PlantIdentityEngine
from app.domain.engines.storage.exif_stripper import UnreadableImageError
from app.domain.engines.storage.thumbnail_generator import is_rendition_key
from app.domain.engines.tenant_catalogue_names import (
    CatalogueNamer,
    CatalogueResolver,
    SharedRows,
    fields_read,
)
from app.domain.engines.tenant_document_check import (
    DOCUMENT_INVALID,
    DOCUMENT_INVALID_MESSAGE,
    SETTINGS_NOT_IMPORTED,
    tenant_findings,
)
from app.domain.engines.tenant_erasure_engine import TenantErasureEngine
from app.domain.engines.tenant_export_engine import (
    ARCHIVE_FORMAT,
    ARCHIVE_STORAGE_CATEGORY,
    CATALOGUE_NAME,
    EDGES_DIR,
    MEMBERS_NAME,
    READINGS_COLUMNS,
    READINGS_NAME,
    TENANT_NAME,
    ArchiveTooLargeError,
    TenantArchiveError,
    TenantArchiveWriter,
    TenantExportEngine,
    archive_document,
    history_keys,
    iter_archive_readings,
    read_tenant_archive,
    readings_csv_rows,
    settle_history,
)
from app.domain.engines.tenant_import_engine import TenantImportEngine, ends_are_declared, new_document_key
from app.domain.engines.tenant_readings_engine import (
    REPORT_SKIPPED_NO_DATABASE,
    ArchivedBucketsImport,
    RawReadingsImport,
    imported_refresh_periods,
    layer_cutoffs,
    policy_window_refresh_periods,
    readings_cutoff,
    retained_from,
)
from app.domain.interfaces.email_service import IEmailService
from app.domain.interfaces.membership_repository import IMembershipRepository
from app.domain.interfaces.object_storage_adapter import IObjectStorageAdapter
from app.domain.interfaces.observation_repository import IObservationRepository
from app.domain.interfaces.tenant_export_store import (
    ITenantDataStore,
    ITenantExportRequestRepository,
    ITenantImportRequestRepository,
)
from app.domain.interfaces.tenant_repository import ITenantRepository
from app.domain.interfaces.user_repository import IUserRepository
from app.domain.models.membership import Membership
from app.domain.models.plant_identity import PHOTO_CATEGORIES
from app.domain.models.privacy import ANONYMIZED_MARKER
from app.domain.models.tenant import Tenant
from app.domain.models.tenant_erasure import TenantErasureEntry
from app.domain.models.tenant_export import (
    IMPORT_CONFIRMATION_TTL,
    MAX_FAILURE_ENTRIES,
    PRECHECK_VALIDITY,
    CatalogueRefusal,
    EmptiedLinks,
    TenantArchive,
    TenantArchiveReadings,
    TenantExportOrigin,
    TenantExportRequest,
    TenantImportConfirmation,
    TenantImportMemberGrant,
    TenantImportOutcome,
    TenantImportPreviewMember,
    TenantImportRequest,
    import_step_up_target,
    stored_member_grants,
)
from app.domain.models.user import User, allows_interactive_auth
from app.domain.services.activity_plan_service import ActivityPlanService, SharedPlanResult
from app.domain.services.entitlement_service import EntitlementService
from app.domain.services.security_audit_service import SecurityAuditService
from app.domain.services.step_up_service import StepUpVerifier
from app.domain.services.tenant_service import TenantService

logger = structlog.get_logger()

#: Settings an import never carries over: the new tenant starts ``undeclared`` (spec/privacy/09 §4, DEC-30).
_UNDECLARED_ON_IMPORT = SETTINGS_NOT_IMPORTED

_PLATFORM_TENANT_KEY = "platform"

#: One answer for an unknown slug and a tenant the requester may not export (REQ-056 §12.2).
_REFUSED = "Exporting a tenant requires the lead role and the management scope."

#: States the management may export in (AK-27); a platform admin may in every state but ``deleted``.
_MANAGEMENT_STATES = frozenset({TenantStatus.ACTIVE, TenantStatus.PENDING_DELETION})

#: Catalogues whose rows a garden may share with another one (``tenant_has_access``, #1092).
_GRANTABLE = frozenset({"species", "cultivars"})

#: What a garden says about a species, its own targets and its control profiles: written last and only for a species
#: that travels anyway (F-56, F-60).
_HANG_ON_A_SPECIES = frozenset({"garden_phase_targets", "phase_control_profiles"})

#: ``edge collection -> (collections it starts in, collections it ends in)``, as the named graph declares them.
_DECLARED_ENDS = {
    str(edge["edge_collection"]): (frozenset(edge["from_vertex_collections"]), frozenset(edge["to_vertex_collections"]))
    for edge in GRAPH_EDGE_DEFINITIONS
}

#: Rows read per query and written per transaction.
PAGE_SIZE = 500

#: Readings fetched per page of the server-side cursor; a page is encoded and written before the next.
READINGS_PAGE_SIZE = 5000

#: An import page of readings ends at :data:`READINGS_PAGE_SIZE` rows or at this many bytes of CSV cells, whichever
#: comes first (F-16 review): a row may carry a metadata cell of up to ``READING_METADATA_MAX_CHARS``, so a row
#: count alone would let a crafted archive hold thousands of such cells — and their parsed JSON — at once.
READINGS_PAGE_BYTES = 1024 * 1024

#: An archive is kept in memory up to this size, then spilled to a temporary file.
_SPOOL_BYTES = 32 * 1024 * 1024

#: The size headroom over the storage quota (REQ-056 §8.3: ``wirksam(storage_mb)`` plus 10 %).
_SIZE_HEADROOM = 1.10

#: A pending or running export or import untouched this long belongs to a crashed or lost run. A pre-checked import
#: waiting for its start is no run: it ends after ``PRECHECK_VALIDITY`` from its upload instead (F-33).
STALE_AFTER = timedelta(hours=6)

#: NFR-011 R-40 — export and import request records are kept this long after they ended.
REQUEST_RETENTION = timedelta(days=30)

#: An uploaded import archive's storage key; outside ``t/`` (no tenant owns it yet).
_IMPORT_UPLOAD_PREFIX = "tenant-imports/"

#: Never stored or served from an import, whatever the target's whitelist says (SEC-010): an SVG
#: is a document that runs script when a browser renders it inline.
_NEVER_IMPORTED_TYPES = frozenset({"image/svg+xml", "text/html", "application/xhtml+xml"})

#: The states an admin may confirm an archive in: while its pre-check runs and while it waits for its start.
_CONFIRMABLE_STATES = frozenset({"pending", "validating", "awaiting_start"})


#: A preview text (origin, display name, role) is the archive's: printable and cut like a failure entry.
_MAX_PREVIEW_CHARS = 256

_CHUNK = 1024 * 1024

#: One entry of ``failure_entries`` keeps at most this many characters, ``failure_detail`` twice as many (SEC-003 of
#: the #3140 review): the entries name archive identifiers, and an archive is the uploader's text.
_MAX_FAILURE_ENTRY_CHARS = 256

#: All ``failure_entries`` of one record together, in UTF-8 bytes: the list stops at the entry that would pass it.
_MAX_FAILURE_ENTRIES_BYTES = 16 * 1024

#: Unicode categories never kept in a failure entry: controls, format characters (the bidi overrides and isolates,
#: zero-width characters), surrogates, private use, line and paragraph separators.
_UNPRINTABLE_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})

#: The shape of a MIME type a failure entry prints as stated; any other stated type is ``invalid type``.
_MIME_TYPE_SHAPE = re.compile(r"^[a-z0-9.+-]+/[a-z0-9.+-]+$")

#: The plant profiles: only some of them travel, and none keeps an address somebody has here (REQ-055 F-39).
_PLANT_PROFILES = "plant_identities"

#: The refusals of the target plan's quotas (REQ-056 §8.4 step 6): an import ends with the dimension's code.
_QUOTA_REFUSALS = (
    MemberLimitReachedError,
    StorageQuotaExceededError,
    PhotoQuotaExceededError,
    PlantIdentityLimitReachedError,
)


@dataclass
class ImportCleanupPendingError(Exception):
    """An import failed and its rollback could not remove everything (SEC-R2-03 of the PR #2267 review).

    The tenant stays ``importing`` (nobody reaches it) and keeps its key on the request; the
    hourly sweep erases what is left through the tenant-erasure inventory. ``code`` is the
    failure's ``IMPORT_*`` code, never an exception text.
    """

    tenant_key: str
    code: str


class _UploadMissingError(Exception):
    """The stored upload of an import is gone (deleted or never stored): nothing to check or import any more."""


class _UploadChangedError(TenantImportRefusedError):
    """The stored upload is not the archive the record's hash names: it can never be started (SEC-009)."""


class _ImportTakenOverError(Exception):
    """The record left the state this step claimed it in — the stale sweep took it (F-17 review SEC-001).

    The step stops without another write: the record is the sweep's now. Raised from the heartbeat and from the
    write that names the tenant before its founding, so a run never founds or writes for a record it lost.
    """


@dataclass(frozen=True)
class StepUpFactors:
    """The step-up factors a request carries (password, mailed code, re-authentication token)."""

    password: str | None = None
    code: str | None = None
    reauth_token: str | None = None


@dataclass(frozen=True)
class TenantImportView:
    """An import record as one platform admin may see it (F-17 acceptance-3).

    ``confirmed_until`` is when the viewer's own confirmation of the archive expires, ``None`` without a valid one:
    only then does the viewer see the member names (``members_visible``) and may start the import.
    """

    request: TenantImportRequest
    confirmed_until: datetime | None = None

    @property
    def members_visible(self) -> bool:
        return self.confirmed_until is not None


@dataclass(frozen=True)
class TenantImportListEntry:
    """One line of the platform admin's import list (F-33 acceptance-1) — never a member name.

    The admins' display names and the target garden's name and slug are resolved when the list is read (no stored
    copy); ``None`` for an account or a garden that no longer exists.
    """

    request: TenantImportRequest
    requested_by_name: str | None = None
    started_by_name: str | None = None
    target_tenant_name: str | None = None
    target_tenant_slug: str | None = None


class TenantExportService:
    """Requests, runs, serves and expires tenant exports; verifies and runs tenant imports."""

    def __init__(
        self,
        *,
        store: ITenantDataStore,
        export_repo: ITenantExportRequestRepository,
        import_repo: ITenantImportRequestRepository,
        tenant_repo: ITenantRepository,
        membership_repo: IMembershipRepository,
        user_repo: IUserRepository,
        tenant_service: TenantService,
        storage: IObjectStorageAdapter | None,
        step_up_verifier: StepUpVerifier,
        security_audit: SecurityAuditService | None,
        entitlements: EntitlementService,
        email_service: IEmailService | None = None,
        exports_per_day: int = 3,
        export_retention_hours: int = 72,
        import_max_upload_bytes: int = 512 * 1024 * 1024,
        dispatch_export: Callable[[str], None] | None = None,
        dispatch_import: Callable[[str], None] | None = None,
        rebuild_timelines: Callable[[str], None] | None = None,
        clock: Callable[[], datetime] | None = None,
        signing_key: bytes | None = None,
        allowed_mime_types: Callable[[str], list[str]] | None = None,
        max_object_bytes: int | None = None,
        readings: IObservationRepository | None = None,
        stored_body: Callable[[bytes, str], bytes] | None = None,
        activity_plans: ActivityPlanService | None = None,
    ) -> None:
        if exports_per_day < 1:
            raise ValueError("exports_per_day must be at least 1")
        self._store = store
        self._exports = export_repo
        self._imports = import_repo
        self._tenants = tenant_repo
        self._memberships = membership_repo
        self._users = user_repo
        self._tenant_service = tenant_service
        self._storage = storage
        self._step_up = step_up_verifier
        self._audit = security_audit
        self._entitlements = entitlements
        self._email = email_service
        self._rebuild_timelines = rebuild_timelines
        self._exports_per_day = exports_per_day
        self._retention = timedelta(hours=export_retention_hours)
        self._max_upload = import_max_upload_bytes
        self._dispatch_export: Callable[[str], None] | None = dispatch_export
        self._dispatch_import: Callable[[str], None] | None = dispatch_import
        self._clock: Callable[[], datetime] = clock or (lambda: datetime.now(UTC))
        self._signing_key = signing_key or None
        self._allowed_mime_types = allowed_mime_types
        self._max_object_bytes = max_object_bytes
        # #2715 item 3 — ``attachment_service.imported_object_body``: an imported photo is
        # EXIF/GPS-stripped exactly when an uploaded one would be. ``None`` stores the archive's bytes as they are.
        self._stored_body = stored_body
        #: ``None`` without TimescaleDB (``TIMESCALEDB_ENABLED=false``): the archive then has no readings part.
        self._readings: IObservationRepository | None = readings
        #: Generates the shared care plans a refused import names (F-57); ``None``: none is offered.
        self._activity_plans: ActivityPlanService | None = activity_plans

    def _now(self) -> datetime:
        clock = self._clock
        return clock()

    # ── authorization ──────────────────────────────────────────────────

    def _is_platform_admin(self, user_key: str) -> bool:
        membership = self._memberships.get_by_user_and_tenant(user_key, _PLATFORM_TENANT_KEY)
        return bool(membership and membership.is_active and membership.role == TenantRole.LEAD)

    def _may_manage(self, user_key: str, tenant_key: str) -> bool:
        membership = self._memberships.get_by_user_and_tenant(user_key, tenant_key)
        return bool(
            membership
            and membership.is_active
            and MembershipEngine.can_delete_tenant(membership.role, membership.admin_scopes)
        )

    def _require_person(self, requester: User, authenticated_with_api_key: bool) -> None:
        if not allows_interactive_auth(requester) or authenticated_with_api_key:
            raise ForbiddenError("A tenant export or import needs a signed-in person, not an API key.")

    def _resolve_for(
        self, *, requester: User, origin: TenantExportOrigin, slug: str | None = None, tenant_key: str | None = None
    ) -> Tenant:
        """The tenant the requester may export, or the one 403 (unknown slug included, §12.2)."""
        user_key = requester.key or ""
        if origin == "platform_admin":
            if not self._is_platform_admin(user_key):
                raise ForbiddenError("Platform admin role required.")
            tenant = self._tenants.get_by_key(tenant_key or "")
            if tenant is None or tenant.status == TenantStatus.DELETED:
                raise NotFoundError("Tenant", tenant_key or "")
            return tenant
        tenant = self._tenants.get_by_slug(slug or "")
        if tenant is None or not tenant.key or not self._may_manage(user_key, tenant.key):
            raise ForbiddenError(_REFUSED)
        return tenant

    # ── export: request ────────────────────────────────────────────────

    def request_export(
        self,
        *,
        requester: User,
        authenticated_with_api_key: bool,
        origin: TenantExportOrigin,
        factors: StepUpFactors,
        client_ip: str | None,
        slug: str | None = None,
        tenant_key: str | None = None,
    ) -> TenantExportRequest:
        """Record an export and dispatch its run (REQ-056 §8.2, AK-26 … AK-28, AK-36)."""
        self._require_person(requester, authenticated_with_api_key)
        tenant = self._resolve_for(requester=requester, origin=origin, slug=slug, tenant_key=tenant_key)
        key = tenant.key or ""
        if tenant.is_platform:
            raise ForbiddenError("The platform tenant cannot be exported.")
        if origin == "tenant_management" and tenant.status not in _MANAGEMENT_STATES:
            # AK-27 — suspended/orphaned: the management cannot act on the tenant; a platform admin can.
            raise ForbiddenError(_REFUSED)
        self._step_up.verify(
            requester,
            action="tenant_export",
            target=key,
            echo_ok=None,
            password=factors.password,
            code=factors.code,
            reauth_token=factors.reauth_token,
            authenticated_with_api_key=authenticated_with_api_key,
            client_ip=client_ip,
        )
        now = self._now()
        if self._exports.active_keys(tenant_key=key):
            raise ExportAlreadyRunningError
        if (
            self._exports.count_requested_since(tenant_key=key, since=now - timedelta(hours=24))
            >= self._exports_per_day
        ):
            raise RateLimitError("tenant_export", retry_after=3600)
        created = self._exports.create(
            TenantExportRequest(
                tenant_key=key,
                requested_by_user_key=requester.key or "",
                origin=origin,
                status="pending",
                requested_at=now,
                updated_at=now,
            )
        )
        # Counted again after the insert: of two concurrent requests only the oldest stays.
        active = self._exports.active_keys(tenant_key=key)
        if active and active[0] != created.key:
            self._exports.delete(created.key or "")
            raise ExportAlreadyRunningError
        if self._audit is not None:
            self._audit.record_tenant_change(
                action=SecurityAuditAction.TENANT_EXPORT_REQUESTED,
                via=SecurityAuditVia.PLATFORM_ADMIN if origin == "platform_admin" else SecurityAuditVia.TENANT_ADMIN,
                actor_user_key=requester.key or "",
                tenant_key=key,
            )
        logger.info(
            "tenant_export.requested", tenant=log_tenant(key), origin=origin, subject=log_subject(requester.key)
        )
        self._notify_management(tenant)
        if self._dispatch_export is not None and created.key:
            try:
                dispatch = self._dispatch_export
                dispatch(created.key)
            except Exception as exc:  # noqa: BLE001 - a broker outage leaves the request pending; the beat ends it
                logger.error("tenant_export.dispatch_failed", error_type=type(exc).__name__)
        return created

    def _notify_management(self, tenant: Tenant) -> None:
        """AK-36 — every member with the management scope is told an export was requested (best effort)."""
        if self._email is None:
            logger.warning("tenant_export.notice_not_sent", reason="no_mailer")
            return
        recipients = [
            member.user_key
            for member in self._memberships.active_memberships_of(tenant_key=tenant.key or "")
            if AdminScope.MANAGEMENT in member.admin_scopes
        ]
        body = (
            "<p>A complete export of the data of your garden was requested in Kamerplanter. "
            "If you did not expect this, check the garden's members and contact your operator.</p>"
        )
        for user_key in sorted(set(recipients)):
            try:
                account = self._users.get_by_key(user_key)
                if account is None or not account.email:
                    continue
                self._email.send_notification_email(
                    to_email=account.email, subject="Kamerplanter: garden export requested", html_body=body
                )
            except Exception as exc:  # noqa: BLE001 - one mailbox must not stop the others
                logger.warning(
                    "tenant_export.notice_failed", member=log_subject(user_key), error_type=type(exc).__name__
                )

    # ── export: list and download ──────────────────────────────────────

    def list_exports(
        self,
        *,
        requester: User,
        authenticated_with_api_key: bool,
        origin: TenantExportOrigin,
        offset: int,
        limit: int,
        slug: str | None = None,
        tenant_key: str | None = None,
    ) -> list[TenantExportRequest]:
        """The requester's own exports of the tenant, newest first, one page (REQ-056 §8.2); a person only."""
        self._require_person(requester, authenticated_with_api_key)
        tenant = self._resolve_for(requester=requester, origin=origin, slug=slug, tenant_key=tenant_key)
        return self._exports.list_by_tenant(
            tenant_key=tenant.key or "", requested_by_user_key=requester.key or "", offset=offset, limit=limit
        )

    def prepare_download(
        self,
        export_key: str,
        *,
        requester: User,
        authenticated_with_api_key: bool,
        origin: TenantExportOrigin,
        slug: str | None = None,
        tenant_key: str | None = None,
    ) -> TenantExportRequest:
        """The completed, unexpired export of the requester (404 otherwise — AK-35); audited (SEC-006).

        A person only, never an API key: the archive holds every member's data (SEC-006).
        """
        self._require_person(requester, authenticated_with_api_key)
        tenant = self._resolve_for(requester=requester, origin=origin, slug=slug, tenant_key=tenant_key)
        request = owned_or_conflict(
            lambda: self._exports.get(export_key),
            lambda: self._exports.stored_owner(export_key) == tenant.key,
            entity="TenantExportRequest",
            key=export_key,
        )
        if request is None or request.tenant_key != tenant.key or request.requested_by_user_key != requester.key:
            raise NotFoundError("TenantExportRequest", export_key)
        expires_at = request.expires_at
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if (
            request.status != "completed"
            or not request.storage_key
            or (expires_at is not None and expires_at <= self._now())
        ):
            raise NotFoundError("TenantExportRequest", export_key)
        if self._audit is not None:
            self._audit.record_tenant_change(
                action=SecurityAuditAction.TENANT_EXPORT_DOWNLOADED,
                via=SecurityAuditVia.PLATFORM_ADMIN if origin == "platform_admin" else SecurityAuditVia.TENANT_ADMIN,
                actor_user_key=requester.key or "",
                tenant_key=request.tenant_key,
            )
        logger.info(
            "tenant_export.downloaded", tenant=log_tenant(request.tenant_key), subject=log_subject(requester.key)
        )
        return request

    async def open_download(self, request: TenantExportRequest) -> AsyncIterator[bytes]:
        if self._storage is None or not request.storage_key:
            raise NotFoundError("TenantExportRequest", request.key or "")
        return await self._storage.get_object(request.storage_key)

    # ── export: run (Celery, bulk queue) ───────────────────────────────

    def storage_key_of(self, request: TenantExportRequest) -> str:
        return f"t/{request.tenant_key}/{ARCHIVE_STORAGE_CATEGORY}/{request.key}.zip"

    def _size_limit(self, tenant_key: str) -> int:
        """The export limit: the smaller of quota + 10 % and the import limit (REQ-056 §8.3 v1.9, AK-44).

        The import limit is this service's ``import_max_upload_bytes`` — the backend and the worker build the
        service from the same settings (the chart sets ``TENANT_IMPORT_MAX_UPLOAD_MB`` on both), so an export
        never outgrows what the import of the same installation takes, an unlimited quota included.
        """
        limit_mb = self._entitlements.limit(tenant_key, EntitlementDimension.STORAGE_MB)
        if limit_mb is None:
            return self._max_upload
        return min(int(limit_mb * 1024 * 1024 * _SIZE_HEADROOM), self._max_upload)

    async def run_export(self, export_key: str) -> TenantExportRequest | None:
        """Claim the export, write the archive, store it and complete the request — or end it ``failed``."""
        now = self._now()
        claimed = self._exports.claim(export_key, now)
        if claimed is None:
            logger.info("tenant_export.not_claimed", export_key=export_key)
            return self._exports.get(export_key)
        tenant = self._tenants.get_by_key(claimed.tenant_key)
        if tenant is None or self._storage is None:
            return self._fail_export(claimed, "tenant_not_exportable" if tenant is None else "storage_unavailable")
        storage_key = self.storage_key_of(claimed)
        with tempfile.SpooledTemporaryFile(max_size=_SPOOL_BYTES) as target:
            try:
                counts = await self.write_archive(
                    tenant,
                    target,
                    max_bytes=self._size_limit(claimed.tenant_key),
                    heartbeat=lambda: self._beat(claimed),
                )
            except ArchiveTooLargeError:
                logger.info("tenant_export.too_large", tenant=log_tenant(claimed.tenant_key))
                return self._fail_export(claimed, "too_large")
            except OSError as exc:
                if exc.errno != errno.ENOSPC:
                    logger.error(
                        "tenant_export.failed", tenant=log_tenant(claimed.tenant_key), error_type=type(exc).__name__
                    )
                    return self._fail_export(claimed, "internal_error")
                # A full /tmp (or disk) is the size limit the file system drew, not an internal error (AK-44, #3140).
                logger.warning("tenant_export.no_space", tenant=log_tenant(claimed.tenant_key))
                return self._fail_export(claimed, "too_large")
            except Exception as exc:  # noqa: BLE001 - recorded as failed; the requester may ask again
                logger.error(
                    "tenant_export.failed", tenant=log_tenant(claimed.tenant_key), error_type=type(exc).__name__
                )
                return self._fail_export(claimed, "internal_error")
            size = target.tell()
            try:
                notes = self._require_importable(target, heartbeat=lambda: self._beat(claimed))
            except TenantArchiveError as exc:
                logger.info("tenant_export.not_importable", tenant=log_tenant(claimed.tenant_key), code=exc.code)
                return self._fail_export(
                    claimed,
                    "not_importable",
                    detail=str(exc),
                    entries=exc.entries,
                    total=_entries_total(exc.code, len(exc.entries)),
                )
            except Exception as exc:  # noqa: BLE001 - any other failure of the read-back ends the run, never `running`
                logger.error(
                    "tenant_export.read_back_failed",
                    tenant=log_tenant(claimed.tenant_key),
                    error_type=type(exc).__name__,
                )
                return self._fail_export(claimed, "internal_error")
            target.seek(0)
            try:
                await self._storage.put_object(
                    storage_key,
                    _chunks(target),
                    "application/zip",
                    metadata={"export_key": claimed.key or ""},
                )
            except Exception as exc:  # noqa: BLE001 - recorded as failed
                logger.error("tenant_export.store_failed", error_type=type(exc).__name__)
                return self._fail_export(claimed, "storage_unavailable")
        done = self._now()
        completed = self._exports.update_fields(
            claimed.key or "",
            {
                "status": "completed",
                "storage_key": storage_key,
                "size_bytes": size,
                "counts": counts,
                "catalogue_notes": _kept_refusals(notes),
                "catalogue_notes_total": len(notes),
                "archive_format": ARCHIVE_FORMAT,
                "completed_at": done,
                "expires_at": done + self._retention,
                "updated_at": done,
            },
        )
        logger.info("tenant_export.completed", tenant=log_tenant(claimed.tenant_key), size_bytes=size)
        return completed

    def _beat(self, request: TenantExportRequest) -> None:
        self._exports.update_fields(request.key or "", {"updated_at": self._now()})

    def _fail_export(
        self,
        request: TenantExportRequest,
        reason: str,
        *,
        detail: str | None = None,
        entries: list[str] | None = None,
        total: int | None = None,
    ) -> TenantExportRequest | None:
        now = self._now()
        return self._exports.update_fields(
            request.key or "",
            {
                "status": "failed",
                "failure_reason": reason,
                "failure_detail": _failure_text(detail, 2 * _MAX_FAILURE_ENTRY_CHARS) if detail else detail,
                "failure_entries": _failure_entries(entries),
                "failure_entries_total": total,
                "completed_at": None,
                "updated_at": now,
            },
        )

    def _require_importable(
        self, archive_file: IO[bytes], *, heartbeat: Callable[[], object] | None = None
    ) -> list[CatalogueRefusal]:
        """Read the finished archive as the import of this installation would (REQ-056 §8.3 v1.14, AK-51).

        The import's own reader with the import's own bounds (:meth:`_read_archive` — entries, manifest and
        ``tenant.json`` size, depth, unpacked size, document bytes, rows, compression ratio, line length, JSON values,
        the per-entry object limit), its record check (:meth:`_checked_records` — structure, ownership, references), its
        object check (:meth:`_check_objects`) and its document check against the data model
        (:meth:`_require_readable_records`, #3204 — a stored row the model no longer reads, say a value of a retired
        enum, ends the export instead of an archive no import takes); ``timeseries/readings.csv`` is streamed once for
        its checksum and its rows as on import (F-16), never held. Raises the :class:`TenantArchiveError` of the check
        that refuses: the message names the violated limit, the entries what is refused (``<collection>/<key>: <field
        path>``, never a value). The parsed archive is discarded at once.

        **One exception** (F-56 acceptance-4, #3393): a shared catalogue row the archive names and an import would
        refuse - a name several rows have, a row of an own species, a granted species without a namesake in the
        shared catalogue - ends no export, because only an admin can settle it. It is returned, and the finished
        export states it. A reference to a row that is not there at all still ends the run, unless it is the template
        or nutrient plan of a past record: every import leaves that one empty (#3510).

        Objects are streamed (``keep_objects=False``, #3140): each is decompressed in chunks, its checksum and
        length checked, its bytes dropped — the same verdict as the import's, without holding the archive's
        photos in the worker's memory. Not covered: the import's image decoding (:meth:`_with_stored_bodies`),
        and whatever differs on another installation (its catalogue, its data model, its limits).
        """
        archive_file.seek(0)
        archive = self._read_archive(archive_file, keep_objects=False)
        engine = self._checked_records(archive)
        self._check_objects(archive)
        return self._require_readable_records(archive, engine, heartbeat=heartbeat, reading_back=True).noted

    async def write_archive(
        self,
        tenant: Tenant,
        target: IO[bytes],
        *,
        max_bytes: int | None,
        heartbeat: Callable[[], None] | None = None,
    ) -> dict[str, int]:
        """Write the archive of *tenant* into *target*; returns rows per part (REQ-056 §8.3)."""
        tenant_key = tenant.key or ""
        writer = TenantArchiveWriter(target, max_bytes=max_bytes)
        beat = heartbeat or (lambda: None)
        try:
            stored_tenant = self._store.tenant_document(tenant_key) or {}
            writer.write_json(TENANT_NAME, _tenant_part(stored_tenant))
            present = self._store.collection_names()
            exported_ids: set[str] = {f"tenants/{tenant_key}"}
            parent_keys: dict[str, list[str]] = {}
            parents = {p.collection for e in TenantExportEngine.exported_entries() for p in e.parents}
            attachments: list[dict[str, Any]] = []
            history = _History(self._store, tenant_key, present)
            used = _CatalogueUse()
            # Last, because which of them travel depends on the species the other rows refer to.
            for entry in sorted(
                TenantExportEngine.exported_entries(), key=lambda e: e.collection in _HANG_ON_A_SPECIES
            ):
                if entry.collection not in present:
                    continue
                keys: list[str] = []
                writer.write_lines(
                    f"collections/{entry.collection}.jsonl",
                    self._pages(entry, tenant_key, parent_keys, keys, attachments, history, beat, exported_ids, used),
                )
                exported_ids.update(f"{entry.collection}/{key}" for key in keys)
                if entry.collection in parents:
                    parent_keys[entry.collection] = keys
            omitted_edges = self._write_edges(writer, exported_ids, beat, tenant_key=tenant_key, used=used)
            writer.write_lines(CATALOGUE_NAME, [self._names_of(used, exported_ids, tenant_key)])
            beat()
            writer.write_lines(MEMBERS_NAME, [self._members_of(tenant_key)])
            readings = self._write_readings(writer, tenant_key, beat)
            await self._write_objects(writer, tenant_key, attachments, beat)
            manifest: dict[str, Any] = {
                "format": ARCHIVE_FORMAT,
                "source_tenant_key": tenant_key,
                "source_migration": self._store.migration_level(),
                "created_at": self._now().isoformat(),
                # Random per archive, never a URL or a host name (§8.3).
                "source_instance_id": secrets.token_hex(16),
                "excluded": TenantExportEngine.excluded_manifest(),
            }
            if readings:
                # The optional section (format 1): its hash is in ``files`` like every part's.
                manifest["timeseries"] = {
                    "readings": {
                        "part": READINGS_NAME,
                        "rows": readings,
                        "columns": list(READINGS_COLUMNS),
                        "series": ["raw", "hourly", "daily"],
                    }
                }
            counts = writer.finish(manifest, signing_key=self._signing_key)
            if history.emptied:
                counts["nulled_references"] = history.emptied
            if omitted_edges:
                counts["omitted_edges"] = omitted_edges
            counts.update({f"skipped:{name}": rows for name, rows in history.left_out.items() if rows})
            return counts
        except BaseException:
            writer.abort()
            raise

    def _pages(
        self,
        entry: TenantErasureEntry,
        tenant_key: str,
        parent_keys: dict[str, list[str]],
        keys: list[str],
        attachments: list[dict[str, Any]],
        history: _History,
        beat: Callable[[], None],
        exported_ids: set[str],
        used: _CatalogueUse,
    ) -> Iterator[list[dict[str, Any]]]:
        """The tenant's rows of *entry*, page by page, as the archive carries them; records keys, attachments and
        the catalogue rows they refer to."""
        for page in self._store.iter_tenant_rows(
            entry, tenant_key=tenant_key, parent_keys=parent_keys, page_size=PAGE_SIZE
        ):
            if entry.collection in _HANG_ON_A_SPECIES:
                carried = self._rows_of_carried_species(page, exported_ids | used.ids("species"))
                if entry.collection == "phase_control_profiles":
                    history.left_out[entry.collection] += len(page) - len(carried)
                page = carried
            elif entry.collection == "phase_transition_rules":
                # A rule whose second phase is not the garden's would hang on a phase of the target's catalogue (F-62).
                own = self._rows_read_below_the_garden(entry.collection, page, parent_keys)
                carried = [row for row in own if self._second_phase_travels(row, exported_ids)]
                history.left_out[entry.collection] += len(page) - len(carried)
                page = carried
            elif entry.only_through_parents:
                carried = self._rows_read_below_the_garden(entry.collection, page, parent_keys)
                history.left_out[entry.collection] += len(page) - len(carried)
                page = carried
            elif entry.collection == _PLANT_PROFILES:
                page = [row for row in page if PlantIdentityEngine.travels(row)]
            keys.extend(str(doc["_key"]) for doc in page)
            if entry.collection == "attachments":
                attachments.extend(page)
            beat()
            rows = [archive_document(doc, collection=entry.collection) for doc in page]
            settled = history.settled(entry.collection, rows)
            used.collect(entry.collection, settled)
            yield settled

    def _rows_read_below_the_garden(
        self, collection: str, page: list[dict[str, Any]], parent_keys: dict[str, list[str]]
    ) -> list[dict[str, Any]]:
        """Without the rows the app shows only below a parent that is not the garden's (F-62).

        The app reads what a species grows by over the edge from above. Where that edge comes from elsewhere alone - a
        shared species' phase that merely names a life cycle of the garden - the archive would bring the own species a
        phase it never had. A row no parent has an edge to goes along as it is.
        """
        link = TenantExportEngine.edge_to_parent(collection)
        if link is None:
            return page
        edge_collection, above = link
        shown: dict[str, set[str]] = {}
        for edge in self._store.edges_touching(edge_collection, [f"{collection}/{row['_key']}" for row in page]):
            shown.setdefault(str(edge["_to"]), set()).add(str(edge["_from"]))
        own = {f"{above}/{key}" for key in parent_keys.get(above, [])}
        return [row for row in page if not (ends := shown.get(f"{collection}/{row['_key']}")) or ends & own]

    @staticmethod
    def _second_phase_travels(rule: dict[str, Any], exported_ids: set[str]) -> bool:
        return not rule.get("to_phase_key") or f"growth_phases/{rule['to_phase_key']}" in exported_ids

    def _rows_of_carried_species(self, page: list[dict[str, Any]], exported_ids: set[str]) -> list[dict[str, Any]]:
        """REQ-003 §3a, F-60 - only rows whose species travels with the garden or is in the shared catalogue.

        A control profile that names no species always travels.

        *exported_ids* holds the species the archive carries and those its other rows refer to: these are looked up by
        name in the target (F-56), and their targets go with them. A species of another garden that nothing here
        refers to stays behind with its targets: carried, they alone could make the archive unimportable.
        """
        named = {str(row["species_key"]) for row in page if row.get("species_key")}
        borrowed = {key for key in named if f"species/{key}" not in exported_ids}
        catalogue = self._store.existing_global_keys("species", sorted(borrowed))
        return [row for row in page if row.get("species_key") not in borrowed - catalogue]

    def _shared_rows(self) -> SharedRows:
        """This installation's shared catalogue rows, each catalogue read once when first asked for."""
        catalogues = TenantExportEngine.global_catalogues() | TenantExportEngine.owned_by_species()
        return SharedRows(
            lambda collection: self._store.shared_catalogue_rows(
                collection, fields_read(collection), any_row=collection in catalogues
            )
        )

    def _granted_row(self, tenant_key: str, collection: str, key: str) -> dict[str, Any] | None:
        """A species or cultivar another garden shares with *tenant_key*; anything else is nobody's to name."""
        if collection not in _GRANTABLE:
            return None
        return self._store.granted_catalogue_row(collection, key, fields_read(collection), tenant_key=tenant_key)

    def _names_of(self, used: _CatalogueUse, exported_ids: set[str], tenant_key: str) -> list[dict[str, Any]]:
        """``catalogue.jsonl``: the name of every catalogue row the archive refers to and does not carry (F-56)."""
        namer = CatalogueNamer(
            self._shared_rows(),
            granted=partial(self._granted_row, tenant_key),
            own=lambda collection, key: f"{collection}/{key}" in exported_ids,
        )
        for (targets, catalogues), keys in sorted(used.keys.items()):
            for key in sorted(keys):
                if not any(f"{target}/{key}" in exported_ids for target in targets):
                    namer.add(catalogues, key)
        return [entry.model_dump(mode="json") for entry in namer.entries]

    def _write_edges(
        self,
        writer: TenantArchiveWriter,
        exported_ids: set[str],
        beat: Callable[[], None],
        *,
        tenant_key: str,
        used: _CatalogueUse,
    ) -> int:
        """Every edge with both ends in the archive, or one end in it and the other a catalogue row it can name.

        Returns how many of the garden's own were left out (:meth:`_count_own`), whatever the reason: an end that is
        gone, a row of another garden, a shared row nothing names, an own species' edge to a row that does not travel,
        or one the import refuses (F-62). An edge to another garden's species or cultivar stays behind even where the
        garden may read it, unless a record of the garden refers to it as well: like its targets
        (:meth:`_rows_of_carried_species`), such an edge alone could make the archive unimportable.
        """
        left_out: list[tuple[str, dict[str, Any]]] = []
        referred_to = used.ids("species") | used.ids("cultivars")
        by_species = TenantExportEngine.owned_by_species()
        catalogues = TenantExportEngine.global_catalogues() | by_species
        hybrid = TenantExportEngine.HYBRID_CATALOGUES - by_species
        exported_ids = exported_ids | TenantExportEngine.run_history_owners(exported_ids)
        ids = sorted(exported_ids)
        for edge_collection in self._store.edge_collection_names():
            if edge_collection not in TenantExportEngine.IMPORTABLE_EDGES:
                continue  # SEC-002 — only what an import may write is carried
            kept: list[dict[str, Any]] = []
            foreign_hybrid: dict[str, set[str]] = {}
            touching = self._store.edges_touching(edge_collection, ids)
            candidates = [edge for edge in touching if self._edge_is_importable(edge_collection, edge, exported_ids)]
            left_out += _without(edge_collection, touching, candidates)
            if edge_collection in TenantExportEngine.OWN_SPECIES_EDGES:
                carried = [edge for edge in candidates if {str(edge["_from"]), str(edge["_to"])} <= exported_ids]
                left_out += _without(edge_collection, candidates, carried)
                candidates = carried
            for edge in candidates:
                for end in ("_from", "_to"):
                    other: str = str(edge[end])
                    collection, _, key = _split_id(other)
                    if other not in exported_ids and collection in hybrid:
                        foreign_hybrid.setdefault(collection, set()).add(key)
            global_ids = {
                f"{collection}/{key}"
                for collection, keys in foreign_hybrid.items()
                for key in self._store.existing_global_keys(collection, sorted(keys))
            }
            granted = {
                f"{collection}/{key}"
                for collection, keys in foreign_hybrid.items()
                for key in keys
                if f"{collection}/{key}" not in global_ids
                and self._granted_row(tenant_key, collection, key) is not None
            }
            global_ids |= granted & referred_to
            for edge in candidates:
                ends_ok = True
                for end in ("_from", "_to"):
                    end_id = str(edge[end])
                    collection = _split_id(end_id)[0]
                    if end_id in exported_ids:
                        continue
                    known = collection in catalogues or end_id in global_ids
                    if known and collection not in TenantExportEngine.UNNAMED_CATALOGUES:
                        continue
                    ends_ok = False
                if ends_ok:
                    kept.append(archive_document(edge))
                    for end in ("_from", "_to"):
                        if str(edge[end]) not in exported_ids:
                            used.add_end(str(edge[end]))
                else:
                    left_out.append((edge_collection, edge))
            beat()
            writer.write_lines(f"{EDGES_DIR}{edge_collection}.jsonl", [kept])
        return self._count_own(left_out, exported_ids, tenant_key=tenant_key)

    def _count_own(self, left_out: list[tuple[str, dict[str, Any]]], exported_ids: set[str], *, tenant_key: str) -> int:
        """How many of the edges left out are this garden's, or the catalogue's: never another garden's (F-62).

        Another garden that was granted a species hangs its runs and cultivars on it. Their number would tell this
        garden how much the other one uses the species. Two species that go together are joined in both directions,
        whoever said so, so such a pair counts for nobody.
        """
        shareable = TenantExportEngine.HYBRID_CATALOGUES | TenantExportEngine.global_catalogues()
        shareable |= TenantExportEngine.owned_by_species()
        ends = {str(edge[end]) for _, edge in left_out for end in ("_from", "_to")} - exported_ids
        owners = self._store.stored_owners(sorted(ends)) if ends else {}

        def is_own(name: str, edge: dict[str, Any]) -> bool:
            start, target = str(edge["_from"]), str(edge["_to"])
            if start in exported_ids:
                # Only what can be shared with another garden carries edges of that garden.
                return _split_id(start)[0] not in _GRANTABLE or owners.get(target, "") in ("", tenant_key)
            if name in TenantExportEngine.OF_THE_GARDEN_THEY_END_IN:
                return True
            owner = owners.get(start)
            return owner == tenant_key or (owner == "" and _split_id(start)[0] in shareable)

        return sum(is_own(name, edge) for name, edge in left_out)

    @staticmethod
    def _edge_is_importable(name: str, edge: dict[str, Any], exported_ids: set[str]) -> bool:
        """The import's own rule for the ends of an edge (:meth:`TenantImportEngine.remap_edge`)."""
        starts_here = str(edge["_from"]) in exported_ids or name in TenantExportEngine.FROM_A_SHARED_ROW
        return starts_here and ends_are_declared(name, edge, _DECLARED_ENDS)

    def _write_readings(self, writer: TenantArchiveWriter, tenant_key: str, beat: Callable[[], None]) -> int:
        """``timeseries/readings.csv``: the tenant's readings, streamed (REQ-056 §8.3); the rows written.

        The read is bound to the tenant in the repository's query (never a list of series named
        here). Both generators are closed when the writer stops early (``too_large``) or a page
        fails, so the read ends — and returns its connection — at once, not when the error is collected.
        """
        if self._readings is None:
            return 0
        with closing(self._reading_pages(tenant_key, beat)) as stream:
            rows = writer.write_csv(READINGS_NAME, READINGS_COLUMNS, stream)
        logger.info("tenant_export.readings_written", tenant=log_tenant(tenant_key), rows=rows)
        return rows

    def _reading_pages(self, tenant_key: str, beat: Callable[[], None]) -> Generator[list[list[str]]]:
        """The CSV rows of the tenant's readings, one page at a time; closing it closes the read."""
        if self._readings is None:
            return
        with closing(self._readings.iter_tenant_readings(tenant_key, page_size=READINGS_PAGE_SIZE)) as source:
            for page in source:
                beat()
                yield readings_csv_rows(page)

    def _members_of(self, tenant_key: str) -> list[dict[str, Any]]:
        """``members.jsonl``: user key, display name, role, scopes, joined_at — no e-mail (E-09)."""
        rows: list[dict[str, Any]] = []
        for member in self._memberships.active_memberships_of(tenant_key=tenant_key):
            account = self._users.get_by_key(member.user_key)
            if account is not None and not allows_interactive_auth(account):
                continue  # service accounts are not exported (§8.2)
            rows.append(
                {
                    "user_key": member.user_key,
                    "display_name": account.display_name if account is not None else None,
                    "role": str(member.role),
                    "admin_scopes": [str(scope) for scope in member.admin_scopes],
                    "is_active": member.is_active,
                    "joined_at": member.joined_at.isoformat() if member.joined_at else None,
                }
            )
        return rows

    async def _write_objects(
        self,
        writer: TenantArchiveWriter,
        tenant_key: str,
        attachments: list[dict[str, Any]],
        beat: Callable[[], None],
    ) -> None:
        """The original of every exported attachment under ``objects/`` (renditions are re-rendered on demand)."""
        if self._storage is None:
            return
        prefix = f"t/{tenant_key}/"
        for attachment in attachments:
            row: dict[str, Any] = attachment
            key = row.get("storage_key")
            if not isinstance(key, str) or key[: len(prefix)] != prefix:
                continue
            try:
                stream = await self._storage.get_object(key)
                data = b"".join([chunk async for chunk in stream])
            except NotFoundError:
                logger.warning("tenant_export.object_missing", tenant=log_tenant(tenant_key))
                continue
            writer.write_object(key[len(prefix) :], data)
            beat()

    # ── import: upload, confirmation and start (sync, behind the routes) ──

    def request_import(
        self,
        upload: IO[bytes],
        *,
        size_bytes: int,
        requester: User,
        authenticated_with_api_key: bool,
        factors: StepUpFactors,
        client_ip: str | None,
    ) -> TenantImportView:
        """Decide what needs no archive, store the upload and dispatch its pre-check (REQ-056 §8.4, F-17).

        Synchronous are only the refusals that are settled without opening the archive (option B of #3140):
        the person (no API key, no service account), the platform-admin role, the size, the step-up — bound to
        the upload's content hash (SEC-008/-009) — and an object storage to hold the upload. A refusal stores
        neither the upload nor a request; every one is audited (``refused:<code>``, AK-53). An object storage that
        refuses the upload itself ends the just-created record ``failed``/``IMPORT_STORAGE`` (audited ``failed:``
        with the hash) and answers ``503 IMPORT_STORAGE`` — no ``pending`` record without its upload stays behind
        to be confirmed. Everything else is the worker's pre-check (:meth:`run_import`): a damaged archive is
        accepted here and fails there.

        The upload carries no member mapping and no plan any more: they come with the start
        (:meth:`start_tenant_import`). Its step-up is the uploader's own confirmation of the archive, valid
        :data:`IMPORT_CONFIRMATION_TTL` (D2).
        """
        try:
            self._require_person(requester, authenticated_with_api_key)
            if not self._is_platform_admin(requester.key or ""):
                raise ForbiddenError("Platform admin role required.")
            if size_bytes > self._max_upload:
                raise PayloadTooLargeError(self._max_upload)
        except KamerplanterError as exc:
            self.audit_refused_import(requester=requester, code=exc.error_code)
            raise
        digest = upload_sha256(upload)
        try:
            self._verify_archive_step_up(requester, digest, factors, authenticated_with_api_key, client_ip)
            if self._storage is None:
                raise ValidationError("This installation has no object storage to hold the upload.")
        except KamerplanterError as exc:
            # I9 / AK-53 — a refused upload leaves a trace: who tried which archive, and why it was refused.
            self.audit_refused_import(requester=requester, code=exc.error_code, archive_sha256=digest)
            raise
        now = self._now()
        created = self._imports.create(
            TenantImportRequest(
                requested_by_user_key=requester.key or "",
                status="pending",
                source_format=ARCHIVE_FORMAT,
                verified=None,
                archive_sha256=digest,
                confirmations=[TenantImportConfirmation(confirmed_by_user_key=requester.key or "", confirmed_at=now)],
                requested_at=now,
                updated_at=now,
            )
        )
        upload_key = f"{_IMPORT_UPLOAD_PREFIX}{created.key}.zip"
        upload.seek(0)
        try:
            run_async(self._storage.put_object(upload_key, _chunks(upload), "application/zip"))
        except Exception as exc:  # noqa: BLE001 - the record is ended and the admin told; nothing was stored
            self._end_unstored_upload(created, upload_key, exc)
            raise ImportStorageUnavailableError() from exc
        stored = self._imports.update_fields(created.key or "", {"upload_storage_key": upload_key, "updated_at": now})
        self._audit_import(requester, digest, "accepted")
        logger.info("tenant_import.requested", subject=log_subject(requester.key))
        self._dispatch(created.key)
        return self._view(stored or created, requester)

    def _end_unstored_upload(self, created: TenantImportRequest, upload_key: str, exc: Exception) -> None:
        """The object storage refused the upload (SCR-001 of the #3140 review): the record must not stay ``pending``.

        A ``pending`` record without its upload would be confirmable by every admin and wait for a pre-check that
        never comes. It ends ``failed``/``IMPORT_STORAGE`` (:meth:`_fail_import`: audited ``failed:IMPORT_STORAGE``
        with the uploader and the archive's hash, confirmations and preview emptied); whatever part of the object
        the storage may have kept is deleted, best effort.
        """
        logger.error("tenant_import.upload_store_failed", error_type=type(exc).__name__)
        self._fail_import(created, "IMPORT_STORAGE")
        if self._storage is None:
            return
        try:
            run_async(self._storage.delete_object(upload_key))
        except Exception as cleanup_exc:  # noqa: BLE001 - nothing usable was stored; an orphan is logged
            logger.warning("tenant_import.upload_cleanup_failed", error_type=type(cleanup_exc).__name__)

    def confirm_tenant_import(
        self,
        import_key: str,
        *,
        requester: User,
        authenticated_with_api_key: bool,
        factors: StepUpFactors,
        client_ip: str | None,
    ) -> TenantImportView:
        """Record the admin's own step-up for the archive of *import_key* (F-17 acceptance-3, decision B).

        No file and no mapping: the step-up ``tenant_import`` is bound to the record's archive
        (``archive:<first 32 hex of its SHA-256>``, the target the record states), so an account without a password
        confirms with a code mailed for that target. For one hour it shows this admin the member names and admits
        this admin's start; it confirms nobody else. Possible while the pre-check runs or the record waits for its
        start (``409 IMPORT_NOT_STARTABLE`` otherwise). Every refusal is audited (``refused:<code>``), the
        confirmation itself as ``confirmed`` — both with the archive's hash.
        """
        request = self._require_import_admin(import_key, requester, authenticated_with_api_key)
        digest = request.archive_sha256 or ""
        try:
            if request.status not in _CONFIRMABLE_STATES or not digest:
                raise ImportNotStartableError(request.status)
            if self._past_validity(request):
                raise ImportNotStartableError("expired")
            self._verify_archive_step_up(requester, digest, factors, authenticated_with_api_key, client_ip)
        except KamerplanterError as exc:
            self.audit_refused_import(requester=requester, code=exc.error_code, archive_sha256=digest or None)
            raise
        now = self._now()
        confirmed = self._imports.add_confirmation(
            import_key,
            user_key=requester.key or "",
            confirmed_at=now,
            valid_after=now - IMPORT_CONFIRMATION_TTL,
            statuses=_CONFIRMABLE_STATES,
        )
        if confirmed is None:
            # The record left the confirmable states since it was read (started, failed, swept).
            current = self._imports.get(import_key)
            self.audit_refused_import(requester=requester, code="IMPORT_NOT_STARTABLE", archive_sha256=digest)
            raise ImportNotStartableError(current.status if current is not None else "unknown")
        self._audit_import(requester, digest, "confirmed")
        logger.info("tenant_import.confirmed", subject=log_subject(requester.key))
        return self._view(confirmed, requester)

    def start_tenant_import(
        self,
        import_key: str,
        *,
        requester: User,
        authenticated_with_api_key: bool,
        member_mapping: dict[str, dict[str, Any]],
        plan_key: str | None,
    ) -> TenantImportView:
        """Start the import of a pre-checked archive with the mapping and plan the admin confirms (F-17).

        The admin must hold an own confirmation of this archive younger than :data:`IMPORT_CONFIRMATION_TTL` (``401
        IMPORT_CONFIRMATION_REQUIRED``, D2) and the record must wait for its start, uploaded less than
        :data:`PRECHECK_VALIDITY` ago (``409 IMPORT_NOT_STARTABLE``, reason ``expired`` past it — F-33).
        Decided here, from mapping and plan alone: every mapped key is a member the pre-check found (an entry the
        account erasure anonymised is none), every address an existing, active account with a valid role, each once
        (row-exact ``422 IMPORT_MEMBER_NOT_FOUND``), the plan exists (``422 VALIDATION_ERROR``) and admits the
        accounts the tenant will be founded with (``422 MEMBER_LIMIT_REACHED``). The role and scopes are the
        request's, never the archive's (SEC-003). A refusal founds nothing, changes nothing on the record (it stays
        startable) and is audited ``refused:<code>`` with the archive's hash. An accepted start makes this admin the
        acting admin of the run (audit actor, fallback owner, acceptance-4); the uploader stays on the record. A start
        the broker refused is taken back whole — grants, plan, starter and start time — and answered ``503
        IMPORT_DISPATCH_FAILED``; when a worker took the run although the broker reported a failure, the start stands
        and the record is returned as the worker left it.
        """
        request = self._require_import_admin(import_key, requester, authenticated_with_api_key)
        digest = request.archive_sha256
        starter = requester.key or ""
        try:
            if request.status != "awaiting_start" or not request.upload_storage_key:
                raise ImportNotStartableError(request.status)
            # F-33 acceptance-4 — past the deadline the record is not startable, whether or not the hourly sweep has
            # ended it yet: no window between the deadline and the sweep.
            if self._past_validity(request):
                raise ImportNotStartableError("expired")
            if self._confirmed_until(request, starter) is None:
                raise ImportConfirmationRequiredError()
            # SCR-002 — an entry the account erasure anonymised names nobody any more: it is no member to map.
            known = {m.user_key for m in request.member_preview if m.user_key != ANONYMIZED_MARKER}
            member_grants = self._resolve_member_mapping(member_mapping, archive_members=known)
            chosen_plan = plan_key or self._entitlements.default_plan_key()
            if self._entitlements.get_plan(chosen_plan) is None:
                raise ValidationError(f"Plan '{chosen_plan}' does not exist.")
            # §8.4 step 6 — the members are settled by mapping and plan alone; bytes and photos need the archive.
            self._require_member_limit(member_grants, plan_key=chosen_plan, actor_user_key=starter)
        except KamerplanterError as exc:
            self.audit_refused_import(requester=requester, code=exc.error_code, archive_sha256=digest)
            raise
        now = self._now()
        started = self._imports.transition(
            import_key,
            from_statuses={"awaiting_start"},
            fields={
                "status": "queued",
                "member_grants": stored_member_grants(member_grants),
                "plan_key": chosen_plan,
                "started_by_user_key": starter,
                "started_at": now,
                "failure_reason": None,
                "failure_entries": [],
                "failure_entries_total": None,
                "missing_catalog_entries": [],
                "catalogue_refusals": [],
                "completed_at": None,
                "updated_at": now,
            },
        )
        if started is None:
            # Another admin's start won the race, or the sweep ended the record meanwhile.
            current = self._imports.get(import_key)
            code_status = current.status if current is not None else "unknown"
            self.audit_refused_import(requester=requester, code="IMPORT_NOT_STARTABLE", archive_sha256=digest)
            raise ImportNotStartableError(code_status)
        if not self._dispatch(import_key):
            # SEC-004 — no worker will ever pick it up: back to its start before the sweep could take the upload.
            # The start is taken back whole (SCR-007): no grants, plan, starter or start time of a run that never was.
            reverted = self._imports.transition(
                import_key,
                from_statuses={"queued"},
                fields={
                    "status": "awaiting_start",
                    "member_grants": [],
                    "plan_key": None,
                    "started_by_user_key": None,
                    "started_at": None,
                    "failure_reason": "IMPORT_DISPATCH_FAILED",
                    "updated_at": self._now(),
                },
            )
            if reverted is not None:
                self.audit_refused_import(requester=requester, code="IMPORT_DISPATCH_FAILED", archive_sha256=digest)
                raise ImportDispatchFailedError()
            # The broker reported a failure, yet a worker already took the run (the message got through): the
            # import is started — answering 503 and "waits again" would be untrue.
            logger.warning("tenant_import.dispatch_failed_but_taken")
            started = self._imports.get(import_key) or started
        self._audit_import(requester, digest, "started")
        logger.info("tenant_import.started", subject=log_subject(requester.key))
        return self._view(started, requester)

    def generate_missing_care_plans(
        self, import_key: str, *, requester: User, authenticated_with_api_key: bool
    ) -> list[SharedPlanResult]:
        """Generate the shared care plans the refusal of *import_key* offers (F-57 acceptance-2).

        A platform admin in person. The names come from the stored refusal, never from the request, and a plan is
        built like the one every garden gets when it opens the plan of a shared species. A plan that is there is left
        alone, so a second click changes nothing. The record stays as it is: the archive is checked again when the
        admin uploads or starts it.
        """
        request = self._require_import_admin(import_key, requester, authenticated_with_api_key)
        names = list(dict.fromkeys(r.care_plan for r in request.catalogue_refusals if r.care_plan))
        if self._activity_plans is None or not names:
            return []
        results = self._activity_plans.generate_shared_plans(names)
        logger.info("tenant_import.care_plans_generated", created=sum(r.outcome == "created" for r in results))
        return results

    def audit_refused_import(self, *, requester: User, code: str, archive_sha256: str | None = None) -> None:
        """``tenant_import_requested`` with ``refused:<code>`` and the account as actor (I9, AK-53).

        Also the route's own refusal of a caller without the platform-admin role (``FORBIDDEN``), before the
        service is reached. A request that names no account — unauthenticated, or turned away by the body
        ceiling of the proxy or ``RequestBodyLimitMiddleware`` (``413``) — never gets here: no entry.
        """
        self._audit_import(requester, archive_sha256, f"refused:{code}")
        logger.info("tenant_import.refused", subject=log_subject(requester.key), code=code)

    def _audit_import(self, requester: User, archive_sha256: str | None, outcome: str) -> None:
        """One ``tenant_import_requested`` row: the account, the archive's hash and the outcome — never a name."""
        if self._audit is not None:
            self._audit.record_tenant_change(
                action=SecurityAuditAction.TENANT_IMPORT_REQUESTED,
                via=SecurityAuditVia.PLATFORM_ADMIN,
                actor_user_key=requester.key or "",
                tenant_key="",
                archive_sha256=archive_sha256,
                outcome=outcome,
            )

    def get_import(
        self, import_key: str, *, requester: User, authenticated_with_api_key: bool = False
    ) -> TenantImportView:
        """The import's state, report and — to an admin with a fresh own confirmation — its member preview (I6)."""
        return self._view(self._require_import_admin(import_key, requester, authenticated_with_api_key), requester)

    def list_imports(
        self, *, requester: User, authenticated_with_api_key: bool = False, offset: int, limit: int
    ) -> list[TenantImportListEntry]:
        """One page of every pre-check and import, newest upload first (F-33 acceptance-1, -2, -3).

        For a platform admin in person (an API key or another account is refused like the record's routes, and
        audited). Each entry carries the record — state, phase of a running import, origin, failure code and
        entries — and the names of the uploading and the starting admin and of the target garden, resolved now.
        Never a member name or the member preview: the list is no way around the confirmation (F-17 acceptance-3).
        A refusal before the upload was stored created no record and is in the audit only (F-15 acceptance-10).
        """
        self._require_import_person(requester, authenticated_with_api_key)
        page = self._imports.list_recent(offset=offset, limit=limit)
        admins: dict[str, str | None] = {}
        gardens: dict[str, Tenant | None] = {}

        def admin_name(user_key: str | None) -> str | None:
            if not user_key:
                return None
            if user_key not in admins:
                account = self._users.get_by_key(user_key)
                admins[user_key] = account.display_name if account is not None else None
            return admins[user_key]

        def garden(tenant_key: str | None) -> Tenant | None:
            if not tenant_key:
                return None
            if tenant_key not in gardens:
                gardens[tenant_key] = self._tenants.get_by_key(tenant_key)
            return gardens[tenant_key]

        entries: list[TenantImportListEntry] = []
        for request in page:
            target = garden(request.target_tenant_key)
            entries.append(
                TenantImportListEntry(
                    request=request,
                    requested_by_name=admin_name(request.requested_by_user_key),
                    started_by_name=admin_name(request.started_by_user_key),
                    target_tenant_name=target.name if target is not None else None,
                    target_tenant_slug=target.slug if target is not None else None,
                )
            )
        return entries

    def _require_import_person(self, requester: User, authenticated_with_api_key: bool) -> None:
        """A platform admin in person, never an API key — or 403 (the refusal audited)."""
        try:
            self._require_person(requester, authenticated_with_api_key)
            if not self._is_platform_admin(requester.key or ""):
                raise ForbiddenError("Platform admin role required.")
        except KamerplanterError as exc:
            self.audit_refused_import(requester=requester, code=exc.error_code)
            raise

    def _past_validity(self, request: TenantImportRequest) -> bool:
        """Whether the record's upload is :data:`PRECHECK_VALIDITY` old or older (F-33 acceptance-4)."""
        return self._now() >= request.requested_at + PRECHECK_VALIDITY

    def _require_import_admin(
        self, import_key: str, requester: User, authenticated_with_api_key: bool
    ) -> TenantImportRequest:
        """A platform admin in person, never an API key, and the record — or 403/404 (refusals audited)."""
        self._require_import_person(requester, authenticated_with_api_key)
        request = self._imports.get(import_key)
        if request is None:
            raise NotFoundError("TenantImportRequest", import_key)
        return request

    def _verify_archive_step_up(
        self,
        requester: User,
        digest: str,
        factors: StepUpFactors,
        authenticated_with_api_key: bool,
        client_ip: str | None,
    ) -> None:
        """The step-up ``tenant_import`` bound to ``archive:<first 32 hex of the archive's SHA-256>`` (SEC-009)."""
        self._step_up.verify(
            requester,
            action="tenant_import",
            target=import_step_up_target(digest),
            echo_ok=None,
            password=factors.password,
            code=factors.code,
            reauth_token=factors.reauth_token,
            authenticated_with_api_key=authenticated_with_api_key,
            client_ip=client_ip,
        )

    def _confirmed_until(self, request: TenantImportRequest, user_key: str) -> datetime | None:
        """When *user_key*'s own confirmation of the archive expires — ``None`` without a valid one (D2)."""
        if not user_key:
            return None
        now = self._now()
        until = max(
            (
                entry.confirmed_at + IMPORT_CONFIRMATION_TTL
                for entry in request.confirmations
                if entry.confirmed_by_user_key == user_key
            ),
            default=None,
        )
        return until if until is not None and until > now else None

    def _view(self, request: TenantImportRequest, viewer: User) -> TenantImportView:
        return TenantImportView(request=request, confirmed_until=self._confirmed_until(request, viewer.key or ""))

    def _dispatch(self, import_key: str | None) -> bool:
        """Hand *import_key* to the worker; ``False`` when the broker refused it (logged)."""
        if self._dispatch_import is None or not import_key:
            return True
        try:
            dispatch = self._dispatch_import
            dispatch(import_key)
        except Exception as exc:  # noqa: BLE001 - logged; the caller decides (the upload's pre-check: the sweep)
            logger.error("tenant_import.dispatch_failed", error_type=type(exc).__name__)
            return False
        return True

    def _read_archive(self, source: IO[bytes], *, keep_objects: bool = True) -> TenantArchive:
        """The import's archive reader with the import's bounds — one call, shared by the import and the export.

        SEC-R2-01 — the unpacked total is the reader's fixed ceiling (``MAX_UNCOMPRESSED_BYTES``), not a multiple
        of the upload limit; ratio, row, line, depth and value bounds are the reader's constants, read when it
        reads. The per-entry bound is the stored-object ceiling. The export's importability check
        (:meth:`_require_importable`) reads its finished archive through this same method, so an export the
        import would refuse never completes (REQ-056 §8.3 v1.9).
        """
        return read_tenant_archive(
            source,
            max_entry_bytes=self._max_object_bytes or self._max_upload,
            signing_key=self._signing_key,
            keep_objects=keep_objects,
        )

    def _verified_archive(self, upload: IO[bytes], *, heartbeat: Callable[[], object] | None = None) -> TenantArchive:
        """The archive of *upload*, once :meth:`_verified` has admitted it."""
        return self._verified(upload, heartbeat=heartbeat)[0]

    def _verified(
        self, upload: IO[bytes], *, heartbeat: Callable[[], object] | None = None
    ) -> tuple[TenantArchive, EmptiedLinks]:
        """Directory bounds, format, checksums, signature, ownership, references, data model, objects, catalogue.

        REQ-056 §8.4 step 1; returned with the archive is what its past records lose here (#3510).
        The data-model check (F-32) runs last: it rewrites every row as the import will
        (against the target's catalogue rows) and holds that against the models; *heartbeat* keeps the run alive
        while it does (the stale sweep ends a run whose heartbeat stopped, :data:`STALE_AFTER`).
        """
        try:
            archive = self._read_archive(upload)
            engine = self._checked_records(archive)
            self._check_objects(archive)
            # #2715 item 3 (review E): the bytes the target stores are settled here, in the run's verification - an
            # undecodable or oversized image is a refusal before anything is written. The quota, the rows'
            # ``sha256``/``byte_size`` (:func:`_object_facts`) and the stored objects all follow these bytes; the
            # run verifies the stored original upload, so an object is stripped once, never twice in a row.
            archive = self._with_stored_bodies(archive)
        except TenantArchiveError as exc:
            raise _refused(exc) from exc
        level = self._store.migration_level()
        if archive.source_migration and level and archive.source_migration > level:
            raise TenantImportRefusedError(
                "IMPORT_FORMAT_UNSUPPORTED",
                "The archive comes from a newer installation than this one; update this installation first.",
            )
        try:
            checked = self._require_readable_records(archive, engine, heartbeat=heartbeat)
        except TenantArchiveError as exc:
            raise _refused(exc) from None
        return archive, checked.emptied

    @staticmethod
    def _checked_records(archive: TenantArchive) -> TenantImportEngine:
        """Structure, ownership and references of every row and edge; the engine the document check goes on with.

        One call, shared by the import's verification and the export's read-back (#3204). The target key is a
        stand-in: the document check validates rows as written, with a tenant key and object keys of the shape
        the write gives them.
        """
        TenantImportEngine.validate_structure(archive)
        engine = TenantImportEngine(archive, target_tenant_key=new_document_key(), member_accounts={})
        engine.validate_documents()
        engine.validate_edge_ends(_DECLARED_ENDS)
        _require_distinct_species(archive)
        return engine

    def _require_readable_records(
        self,
        archive: TenantArchive,
        engine: TenantImportEngine,
        *,
        heartbeat: Callable[[], object] | None = None,
        reading_back: bool = False,
    ) -> _CheckedCatalogue:
        """Find the catalogue rows the archive names, and hold every row as the import writes it against the model.

        One call, shared by the import's verification and the export's read-back (#3204), so both refuse the same
        rows with the same entries (``IMPORT_DOCUMENT_INVALID``, :meth:`TenantImportEngine.validate_models`).
        F-32 review SCR-001: the document check needs the catalogue rows the write resolves against - with an empty
        set the rewrite would clear every catalogue reference. So the provenance references are resolved too (one
        pass, D7). An attachment row is checked with the facts of its object (:func:`_object_facts`); *archive* is
        the one whose objects the import stores, or the read-back's, which kept only their sizes. *reading_back*
        returns the rows the archive names and an import would refuse instead of raising
        (:meth:`_require_importable`); for the document check they stand for themselves. An import also refuses a
        species of the garden whose name is taken here (:meth:`_taken_species`); the export's own garden has it.
        A template or nutrient plan missing here that only the garden's past names refuses in neither direction
        (:func:`_split_off_the_past`): the rewrite empties it.
        """
        needs = engine.catalogue_needs()
        catalogue, refusals = self._catalogue_rows(archive, needs)
        refusals, emptied = _split_off_the_past(engine, refusals)
        noted: list[CatalogueRefusal] = []
        if reading_back:
            named = {(entry.collection, entry.key) for entry in archive.catalogue}
            # A plan is offered where the archive is imported, never where it was written.
            noted = [
                refusal.model_copy(update={"care_plan": None})
                for refusal in _counted(engine, [(refusal, ids) for refusal, ids in refusals if ids & named])
            ]
            refusals = [(refusal, ids) for refusal, ids in refusals if not ids & named]
            catalogue = {f"{collection}/{key}": key for collection, key in named} | catalogue
        else:
            refusals = [*self._taken_species(archive.collections.get("species", [])), *refusals]
        if refusals:
            raise _catalogue_refused(self._with_offered_plans(_counted(engine, refusals)))

        def finish(collection: str, row: dict[str, Any]) -> dict[str, Any]:
            if collection != "attachments":
                return row
            return _object_facts(row, archive.objects, engine.target_tenant_key, streamed=archive.object_sizes)

        engine.validate_models(catalogue=catalogue, heartbeat=heartbeat, finish=finish)
        return _CheckedCatalogue(noted, emptied)

    def _check_objects(self, archive: TenantArchive) -> None:
        """Every object belongs to an attachment row of the archive and has a type the target accepts (SEC-010).

        None lies where a rendition belongs: it would be served as one, to visitors without an account too (F-41).
        """
        prefix = f"t/{archive.source_tenant_key}/"
        types: dict[str, str] = {}
        refused: list[str] = []
        for row in archive.collections.get("attachments", []):
            document: dict[str, Any] = row
            key = document.get("storage_key")
            stated_type: str = str(document.get("mime_type") or "")
            mime = stated_type.lower().strip()
            category = str(document.get("category") or "")
            if not isinstance(key, str) or not key.startswith(prefix):
                continue  # the engine refuses a foreign key; a missing one has no object
            path = key[len(prefix) :]
            allowed_for: Callable[[str], list[str]] | None = self._allowed_mime_types
            allowed = allowed_for(category) if allowed_for is not None else [mime]
            if mime in _NEVER_IMPORTED_TYPES or mime not in allowed:
                refused.append(f"attachments/{document.get('_key')}: {_shown_type(mime)}")
            if is_rendition_key(path):
                refused.append(f"attachments/{document.get('_key')}: no place for an original")
            types[path] = mime
        for path, size in archive.object_sizes.items():
            if path not in types:
                refused.append(f"objects/{path}: no attachment of the archive names it")
            elif self._max_object_bytes is not None and size > self._max_object_bytes:
                refused.append(f"objects/{path}: larger than the object limit")
        if refused:
            raise TenantArchiveError(
                "IMPORT_FORMAT_UNSUPPORTED",
                "the archive carries objects this installation does not accept",
                entries=refused,
            )

    def _with_offered_plans(self, refusals: list[CatalogueRefusal]) -> list[CatalogueRefusal]:
        """*refusals* naming only the care plans this installation can generate (F-57, acceptance-2)."""
        missing = {refusal.care_plan for refusal in refusals if refusal.care_plan}
        plans = self._activity_plans
        possible = plans.generatable_shared_plans(missing) if plans is not None and missing else set()
        return [
            refusal if refusal.care_plan in possible else refusal.model_copy(update={"care_plan": None})
            for refusal in refusals
        ]

    def _taken_species(self, brought: list[dict[str, Any]]) -> list[_Unplaced]:
        """The species the garden brings whose scientific name this installation already has (F-62).

        Compared as the unique index over the catalogue and every garden compares them: the same spelling. Another
        spelling is no obstacle here, as it was none where the garden comes from. The answer is the same whoever has
        the name, so it never tells that another garden does.
        """
        named = {str(row["scientific_name"]): str(row["_key"]) for row in brought if "scientific_name" in row}
        taken = named.keys() & self._store.scientific_names() if named else set()
        return [
            (CatalogueRefusal(catalogue="species", name=name, reason="already_exists"), {("species", named[name])})
            for name in sorted(taken)
        ]

    def _catalogue_rows(
        self, archive: TenantArchive, needs: tuple[dict[str, set[str]], dict[str, set[str]]]
    ) -> tuple[dict[str, str], list[_Unplaced]]:
        """Find every catalogue row the archive refers to by the name it gives it (F-56, #3393).

        Returns ``"<collection>/<archive key>" -> "<key here>"`` and, for each reference that has no place here, the
        refusal with the ``(collection, archive key)`` it may mean. *needs* is
        :meth:`TenantImportEngine.catalogue_needs` - ``(refusing, optional)`` from one pass over the archive (D7).
        Provenance references (#2528, the optional half) are looked up too, but one without a place here is no
        refusal: the rewrite clears and counts it.
        """
        resolver = CatalogueResolver(archive.catalogue, self._shared_rows(), own_name=_own_names(archive))
        refusals: list[_Unplaced] = []
        needed: dict[str, set[str]]
        for needed, refusing in zip(needs, (True, False), strict=True):
            targets: str
            for targets, keys in sorted(needed.items()):
                collections = targets.split("|")
                for key in sorted(keys):
                    refusal = resolver.resolve(collections, key)
                    if refusal is not None and refusing:
                        refusals += [(refusal, {(collection, key) for collection in collections})]
        return resolver.targets, refusals

    def _resolve_member_mapping(
        self, member_mapping: dict[str, dict[str, Any]], *, archive_members: set[str]
    ) -> dict[str, TenantImportMemberGrant]:
        """``archive user key → account + the role the admin confirmed``; 422 for anything unresolvable.

        The role and scopes come from the mapping, never from ``members.jsonl`` (SEC-003): the
        admin states what each person gets in the new tenant. Every key must be one of *archive_members* — the
        members the pre-check found (F-17); the run checks it against the archive once more
        (:meth:`_require_archive_members`). Refused rows are listed by their archive key.
        """
        resolved: dict[str, TenantImportMemberGrant] = {}
        refused: list[str] = [old_key for old_key in member_mapping if old_key not in archive_members]
        for old_key, entry in member_mapping.items():
            if old_key not in archive_members:
                continue
            stated_email: str = str(entry.get("email") or "")
            email = stated_email.strip().lower()
            account = self._users.get_by_email(email) if email else None
            try:
                role = TenantRole(str(entry.get("role") or ""))
                raw_scopes = entry.get("admin_scopes") or []
                if not isinstance(raw_scopes, list):
                    raise ValueError("admin_scopes")
                scopes = sorted({AdminScope(str(scope)) for scope in raw_scopes})
            except ValueError:
                refused.append(old_key)
                continue
            if account is None or not _is_usable_account(account):
                # I8 — a deactivated account is no member to hand a garden to (the run's rule, SCR-004).
                refused.append(old_key)
                continue
            resolved[old_key] = TenantImportMemberGrant(account_key=account.key or "", role=role, admin_scopes=scopes)
        accounts = [grant.account_key for grant in resolved.values()]
        if len(accounts) != len(set(accounts)):
            refused.extend(sorted(k for k, g in resolved.items() if accounts.count(g.account_key) > 1))
        if refused:
            raise TenantImportRefusedError(
                "IMPORT_MEMBER_NOT_FOUND",
                "Each mapped address must be an existing, active account (each once), and the role and scopes "
                "valid ones.",
                sorted(set(refused)),
            )
        return resolved

    def _require_member_limit(
        self, member_grants: dict[str, TenantImportMemberGrant], *, plan_key: str, actor_user_key: str
    ) -> None:
        """``MEMBER_LIMIT_REACHED`` when the plan admits fewer accounts than the tenant is founded with (§8.4 step 6).

        The accounts are every mapped one and the owner — the acting admin when no mapped member is confirmed lead
        with management (:meth:`_owner_of`): settled by mapping and plan alone, so the start refuses it before
        anything runs (F-17 acceptance-6); the run checks it again with the archive (:meth:`_require_plan_quotas`).
        """
        owner_grant = self._owner_of(member_grants)
        owner = owner_grant.account_key if owner_grant is not None else actor_user_key
        accounts = {grant.account_key for grant in member_grants.values()} | {owner}
        self._entitlements.require_for_new_tenant(plan_key, EntitlementDimension.MEMBERS, projected=len(accounts))

    @staticmethod
    def _require_archive_members(archive: TenantArchive, member_grants: dict[str, TenantImportMemberGrant]) -> None:
        """Every mapped key names a member of the archive's ``members.jsonl`` — the run's half of the mapping.

        The marker is no member, whatever the archive lists (as at the start, SCR-002): a grant the account erasure
        re-keyed to it is refused, never matched to an archive line that happens to carry it (#3229).
        """
        known = {member.user_key for member in archive.members if member.user_key != ANONYMIZED_MARKER}
        unknown = sorted(old_key for old_key in member_grants if old_key not in known)
        if unknown:
            raise TenantImportRefusedError(
                "IMPORT_MEMBER_NOT_FOUND", "Each mapped member must be a member of the archive.", unknown
            )

    # ── import: pre-check and run (Celery, bulk queue) ─────────────────

    async def run_import(self, import_key: str) -> TenantImportRequest | None:
        """The worker's step for *import_key*: the pre-check of a new upload, or the run of a started import.

        One task for both (``app.tasks.tenant_export_tasks.run_tenant_import``): the upload dispatches it for the
        pre-check (``pending`` → ``validating``), the start for the run (``queued`` → ``running``). A record in any
        other state is returned as it is — a second delivery of the task changes nothing.
        """
        claimed = self._imports.claim(import_key, self._now())
        if claimed is not None:
            return await self._precheck(claimed)
        now = self._now()
        started = self._imports.transition(
            import_key,
            from_statuses={"queued"},
            fields={"status": "running", "phase": "validating", "updated_at": now},
        )
        if started is not None:
            return await self._run_started(started)
        return self._imports.get(import_key)

    async def _precheck(self, claimed: TenantImportRequest) -> TenantImportRequest | None:
        """Read the stored upload with every check that needs no plan; keep it and wait for the start (F-17).

        Directory bounds, format, checksums, signature, ownership, references, the data model (F-32), objects and
        catalogue (:meth:`_verified_archive`), and member keys the preview can show as they are (a key the
        preview would have to alter could not be mapped at the start and found again in the run). Admitted: the
        record holds the origin (``tenant.json`` name and slug), ``verified``, the member preview and the links past
        records lose here (#3510), and waits
        ``awaiting_start`` with the upload kept — no tenant exists. Refused (D1): the record ends ``failed`` with
        the code and at most 200 entries, the upload is deleted. Every write is conditional on ``validating``: a
        record the stale sweep took meanwhile is left to it (SEC-001).
        """
        import_key = claimed.key or ""
        upload_key = claimed.upload_storage_key
        if self._storage is None or not upload_key:
            return self._fail_import(claimed, "IMPORT_STORAGE")
        try:
            with tempfile.SpooledTemporaryFile(max_size=_SPOOL_BYTES) as buffer:
                await self._read_upload(claimed, buffer)
                self._touch_import(claimed)
                archive, emptied = self._verified(buffer, heartbeat=lambda: self._touch_import(claimed))
            _require_showable_member_keys(archive)
        except _ImportTakenOverError:
            return self._taken_over(import_key)
        except TenantImportRefusedError as exc:
            ended = self._fail_import(
                claimed,
                exc.error_code,
                entries=_reasons(exc),
                total=_refused_total(exc),
                catalogue=_refused_rows(exc),
            )
            await self._delete_upload_of_ended(ended, upload_key)
            return ended
        except _UploadMissingError:
            return self._fail_import(claimed, "IMPORT_STORAGE")
        except Exception as exc:  # noqa: BLE001 - recorded as failed; nothing was written
            logger.error("tenant_import.precheck_failed", error_type=type(exc).__name__)
            ended = self._fail_import(claimed, "IMPORT_FAILED")
            await self._delete_upload_of_ended(ended, upload_key)
            return ended
        checked = self._imports.transition(
            import_key,
            from_statuses={"validating"},
            fields={
                "status": "awaiting_start",
                "verified": archive.verified,
                "source_format": archive.format,
                **_origin(archive),
                "member_preview": [member.model_dump(mode="json") for member in _member_preview(archive)],
                **_emptied_fields(emptied),
                "updated_at": self._now(),
            },
        )
        return checked if checked is not None else self._taken_over(import_key)

    async def _run_started(self, claimed: TenantImportRequest) -> TenantImportRequest | None:
        """Import the stored, pre-checked archive into a new tenant as the admin who started it (F-17 acceptance-4).

        The run reads the stored upload again (the archive is never kept parsed between pre-check and start) and
        verifies it once more before anything is written; it checks again that every mapped account is still an
        active, interactive account (``IMPORT_MEMBER_NOT_FOUND`` naming the archive keys) and that the starter is
        still an active platform admin (``FORBIDDEN``) — both may have changed since the start (review SEC-003);
        then the target plan's quotas, the founding and the write (:meth:`import_archive`). The starter is the
        acting admin: audit actor of ``tenant_imported`` and of ``failed:<code>``, and the owner when no mapped
        member is lead with management. A failure founds nothing and returns the record to ``awaiting_start`` with
        its code — the upload is kept, the record startable again (acceptance-6); a rollback that left rows keeps
        it ``cleanup_pending`` until the sweep has erased them. Every write is conditional on ``running``: a
        record the stale sweep took meanwhile is left to it, and a run that lost its record stops (SEC-001).
        """
        import_key = claimed.key or ""
        upload_key = claimed.upload_storage_key
        actor = claimed.started_by_user_key or claimed.requested_by_user_key
        try:
            if self._storage is None or not upload_key:
                return self._fail_import(claimed, "IMPORT_STORAGE")
            # The stored archive stays open until the run ends: the readings are streamed from it again (F-16).
            with tempfile.SpooledTemporaryFile(max_size=_SPOOL_BYTES) as buffer:
                await self._read_upload(claimed, buffer)
                self._touch_import(claimed)
                archive = self._verified_archive(buffer, heartbeat=lambda: self._touch_import(claimed))
                member_grants = claimed.grants_by_archive_key()
                self._require_archive_members(archive, member_grants)
                self._require_current_accounts(member_grants, starter=actor)
                self._touch_import(claimed)
                outcome = await self.import_archive(
                    archive,
                    actor_user_key=actor,
                    member_grants=member_grants,
                    plan_key=claimed.plan_key or self._entitlements.default_plan_key(),
                    # I3 — the key is on the request before the tenant exists: no window in which a founded
                    # tenant is named by nothing the sweep reads.
                    before_founding=lambda key: self._name_target(claimed, key),
                    heartbeat=lambda: self._touch_import(claimed),
                    readings_source=buffer,
                    before_readings=lambda: self._enter_readings_phase(claimed),
                )
        except _ImportTakenOverError:
            return self._taken_over(import_key)
        except ImportCleanupPendingError as exc:
            if isinstance(exc.__cause__, _ImportTakenOverError):
                # The rollback of a run that lost its record left rows: the sweep owns the record and its tenant.
                return self._taken_over(import_key)
            return self._fail_import(claimed, exc.code, cleanup_pending_tenant=exc.tenant_key)
        except _UploadMissingError:
            # Nothing left to start again: the record ends ``failed``.
            return self._fail_import(claimed, "IMPORT_STORAGE")
        except _UploadChangedError:
            # Other bytes than the confirmed archive never become startable: the record ends ``failed`` and the
            # stored object goes, as in the pre-check — a new upload is the only way on.
            ended = self._fail_import(claimed, "IMPORT_CHECKSUM_MISMATCH")
            await self._delete_upload_of_ended(ended, upload_key)
            return ended
        except (TenantImportRefusedError, *_QUOTA_REFUSALS, ForbiddenError) as exc:
            # §8.4 step 6 — the target plan admits fewer bytes or photos than the archive holds, or the plan was
            # lowered since the start (checked before the founding; the members once more after it); a mapped
            # account or the starter no longer qualifies (SEC-003).
            if exc.error_code == "IMPORT_FORMAT_OUTDATED":
                # Pre-checked before an update: no start of this archive can succeed any more (F-56).
                ended = self._fail_import(claimed, exc.error_code)
                await self._delete_upload_of_ended(ended, upload_key)
                return ended
            return self._return_to_start(
                claimed,
                exc.error_code,
                entries=_reasons(exc),
                total=_refused_total(exc),
                catalogue=_refused_rows(exc),
            )
        except Exception as exc:  # noqa: BLE001 - recorded; the rollback removed what the run wrote
            logger.error("tenant_import.failed", error_type=type(exc).__name__)
            return self._return_to_start(claimed, "IMPORT_FAILED")
        done = self._now()
        completed = self._imports.transition(
            import_key,
            from_statuses={"running"},
            fields={
                "status": "completed",
                "target_tenant_key": outcome.tenant_key,
                "report": outcome.report,
                **_emptied_fields(outcome.emptied),
                "completed_at": done,
                "updated_at": done,
                **_ended_fields(),
            },
        )
        if completed is None:
            # Taken over after the last heartbeat: the sweep decides about the record; the tenant is active.
            logger.error("tenant_import.completed_after_takeover", tenant=log_tenant(outcome.tenant_key))
            return self._taken_over(import_key)
        self._rebuild_timelines_of(outcome.tenant_key)
        await self._delete_upload(upload_key)
        if self._audit is not None:
            self._audit.record_tenant_change(
                action=SecurityAuditAction.TENANT_IMPORTED,
                via=SecurityAuditVia.PLATFORM_ADMIN,
                actor_user_key=actor,
                tenant_key=outcome.tenant_key,
                archive_sha256=claimed.archive_sha256,
            )
        return completed

    def _rebuild_timelines_of(self, tenant_key: str) -> None:
        """The archive leaves out the plant events (REQ-055 PS-EVT-006): they are told again from the sources."""
        if self._rebuild_timelines is None:
            return
        try:
            self._rebuild_timelines(tenant_key)
        except Exception as exc:  # noqa: BLE001 - the import is done; the nightly reconciliation makes up for it
            logger.warning("tenant_import.timelines_not_queued", error_type=type(exc).__name__)

    def _require_current_accounts(self, member_grants: dict[str, TenantImportMemberGrant], *, starter: str) -> None:
        """The start's accounts as they are now (review SEC-003): the run founds with nobody the start would refuse.

        A mapped account deleted, deactivated or turned into a service account since the start refuses the run
        with ``IMPORT_MEMBER_NOT_FOUND`` naming its archive keys; a starter — the run's actor and fallback owner —
        who is no active, interactive platform admin any more refuses it with ``FORBIDDEN``, the code the start
        route would answer them now.
        """
        unusable = sorted(
            old_key
            for old_key, grant in member_grants.items()
            if not _is_usable_account(self._users.get_by_key(grant.account_key))
        )
        if unusable:
            raise TenantImportRefusedError(
                "IMPORT_MEMBER_NOT_FOUND", "A mapped account is no longer an active account.", unusable
            )
        if not _is_usable_account(self._users.get_by_key(starter)) or not self._is_platform_admin(starter):
            raise ForbiddenError("The admin who started the import is no active platform admin any more.")

    def _name_target(self, claimed: TenantImportRequest, tenant_key: str) -> None:
        """Record the tenant key before the founding — only while the run still holds its record (SEC-001).

        The same write moves the run's phase to ``writing`` (F-33 acceptance-3): from here on the run founds the
        tenant and writes its rows.
        """
        named = self._imports.transition(
            claimed.key or "",
            from_statuses={claimed.status},
            fields={"target_tenant_key": tenant_key, "phase": "writing", "updated_at": self._now()},
        )
        if named is None:
            raise _ImportTakenOverError

    def _enter_readings_phase(self, claimed: TenantImportRequest) -> None:
        """Move the run's phase to ``readings`` (F-16 acceptance-7) — only while the run still holds its record.

        From here until the end of the run it writes the archive's raw readings and its hourly and daily buckets and
        has the hourly and daily values built (F-16, F-34); the write is also a heartbeat.
        """
        moved = self._imports.transition(
            claimed.key or "",
            from_statuses={claimed.status},
            fields={"phase": "readings", "updated_at": self._now()},
        )
        if moved is None:
            raise _ImportTakenOverError

    def _taken_over(self, import_key: str) -> TenantImportRequest | None:
        """The record as the writer that took it over left it; this step writes nothing more."""
        logger.warning("tenant_import.taken_over")
        return self._imports.get(import_key)

    async def _delete_upload_of_ended(self, ended: TenantImportRequest | None, upload_key: str | None) -> None:
        """Delete the upload only when this step ended the record ``failed`` (not when the sweep took it)."""
        if ended is not None and ended.status == "failed" and ended.upload_storage_key is None:
            await self._delete_upload(upload_key)

    async def _read_upload(self, request: TenantImportRequest, buffer: IO[bytes]) -> None:
        """Spool the stored upload into *buffer*; refuse it when it is not the archive the step-up named (SEC-009).

        The confirmations and the start are bound to the record's archive hash: bytes that changed in the storage
        since the upload would be imported under a confirmation nobody gave for them.
        """
        digest = hashlib.sha256()
        try:
            stream = await cast(IObjectStorageAdapter, self._storage).get_object(request.upload_storage_key or "")
        except NotFoundError as exc:
            raise _UploadMissingError from exc
        async for chunk in stream:
            digest.update(chunk)
            buffer.write(chunk)
        buffer.seek(0)
        if request.archive_sha256 and not hmac.compare_digest(digest.hexdigest(), request.archive_sha256):
            raise _UploadChangedError(
                "IMPORT_CHECKSUM_MISMATCH", "The stored upload is not the archive that was uploaded and confirmed."
            )

    async def _delete_upload(self, upload_key: str | None) -> None:
        if self._storage is None or not upload_key:
            return
        try:
            await self._storage.delete_object(upload_key)
        except Exception as exc:  # noqa: BLE001 - logged; an orphaned upload is outside every tenant
            logger.warning("tenant_import.upload_delete_failed", error_type=type(exc).__name__)

    def _touch_import(self, claimed: TenantImportRequest) -> None:
        """The run's heartbeat: the stale sweep (SEC-007) only takes a run whose heartbeat stopped.

        Conditional on the state the step claimed: a record the sweep took meanwhile stops the step (SEC-001).
        """
        touched = self._imports.transition(
            claimed.key or "", from_statuses={claimed.status}, fields={"updated_at": self._now()}
        )
        if touched is None:
            raise _ImportTakenOverError

    def _fail_import(
        self,
        request: TenantImportRequest,
        code: str,
        *,
        entries: list[str] | None = None,
        total: int | None = None,
        catalogue: list[CatalogueRefusal] | None = None,
        cleanup_pending_tenant: str | None = None,
    ) -> TenantImportRequest | None:
        """End the request ``failed`` — or ``cleanup_pending`` with the tenant's key when a rollback left rows.

        *request* is the record as this step claimed it: the write is conditional on its ``status`` (SEC-001) —
        when another writer moved the record on, nothing is written or audited and the record is returned as it
        is. The request never lets go of a tenant that is still ``importing`` (R3-01 of the PR #2267 review):
        whatever path a failure took, a request whose recorded tenant still exists in that state ends
        ``cleanup_pending`` with the key kept, so the hourly sweep erases it — and keeps its upload and preview, so
        it is startable again once the tenant is gone (F-17 acceptance-6). Audited either way
        (``tenant_import_requested`` with the outcome and the archive's hash, I9; the actor is the admin who
        started the run, else the uploader). *entries* — at most :data:`MAX_FAILURE_ENTRIES` — stay on the record
        for every code (REQ-056 §8.4 v1.9): identifiers the refusal named, never a content. ``failed`` empties the
        upload's key, the grants, the member preview and the confirmations (the origin stays for the import list,
        F-33); deleting the upload is the caller's.
        """
        listed = _failure_entries(entries)
        now = self._now()
        if not cleanup_pending_tenant:
            cleanup_pending_tenant = self._still_importing_target(request)
        pending = bool(cleanup_pending_tenant)
        fields: dict[str, Any] = {
            "status": "cleanup_pending" if pending else "failed",
            "failure_reason": code,
            "failure_entries": listed,
            "failure_entries_total": total,
            "missing_catalog_entries": listed if code == "IMPORT_MISSING_CATALOG_ENTRIES" else [],
            "catalogue_refusals": _kept_refusals(catalogue),
            "target_tenant_key": cleanup_pending_tenant if pending else None,
            "completed_at": None if pending else now,
            "updated_at": now,
            "member_grants": [],
            "phase": None,
        }
        if not pending:
            fields.update(_ended_fields())
        ended = self._imports.transition(request.key or "", from_statuses={request.status}, fields=fields)
        if ended is None:
            return self._taken_over(request.key or "")
        if self._audit is not None:
            self._audit.record_tenant_change(
                action=SecurityAuditAction.TENANT_IMPORT_REQUESTED,
                via=SecurityAuditVia.PLATFORM_ADMIN,
                actor_user_key=request.started_by_user_key or request.requested_by_user_key,
                tenant_key=cleanup_pending_tenant or request.target_tenant_key or "",
                archive_sha256=request.archive_sha256,
                outcome=f"{'cleanup_pending' if pending else 'failed'}:{code}",
            )
        return ended

    def _return_to_start(
        self,
        request: TenantImportRequest,
        code: str,
        *,
        entries: list[str] | None = None,
        total: int | None = None,
        catalogue: list[CatalogueRefusal] | None = None,
    ) -> TenantImportRequest | None:
        """A started run failed and founded nothing: ``awaiting_start`` again, with its code (F-17 acceptance-6).

        Conditional on the claimed ``status`` like :meth:`_fail_import`. Audited ``failed:<code>`` with the admin
        who started it. The upload, the preview and the confirmations stay; the grants go (the next start brings
        its own). When the run's tenant is still ``importing`` the record goes ``cleanup_pending`` instead
        (:meth:`_fail_import`) and is startable once the sweep has erased it.
        """
        if self._still_importing_target(request):
            return self._fail_import(request, code, entries=entries, total=total, catalogue=catalogue)
        listed = _failure_entries(entries)
        returned = self._imports.transition(
            request.key or "",
            from_statuses={request.status},
            fields={
                "status": "awaiting_start",
                "failure_reason": code,
                "failure_entries": listed,
                "failure_entries_total": total,
                "missing_catalog_entries": listed if code == "IMPORT_MISSING_CATALOG_ENTRIES" else [],
                "catalogue_refusals": _kept_refusals(catalogue),
                "target_tenant_key": None,
                "member_grants": [],
                "phase": None,
                "updated_at": self._now(),
            },
        )
        if returned is None:
            return self._taken_over(request.key or "")
        if self._audit is not None:
            self._audit.record_tenant_change(
                action=SecurityAuditAction.TENANT_IMPORT_REQUESTED,
                via=SecurityAuditVia.PLATFORM_ADMIN,
                actor_user_key=request.started_by_user_key or request.requested_by_user_key,
                tenant_key="",
                archive_sha256=request.archive_sha256,
                outcome=f"failed:{code}",
            )
        return returned

    def _still_importing_target(self, request: TenantImportRequest) -> str | None:
        """The request's recorded tenant when it still exists and is ``importing``, else ``None``."""
        current = self._imports.get(request.key or "") if request.key else None
        target = (current.target_tenant_key if current is not None else None) or request.target_tenant_key
        if not target:
            return None
        tenant = self._tenants.get_by_key(target)
        return target if tenant is not None and tenant.status == TenantStatus.IMPORTING else None

    async def import_archive(
        self,
        archive: TenantArchive,
        *,
        actor_user_key: str,
        member_grants: dict[str, TenantImportMemberGrant],
        plan_key: str,
        before_founding: Callable[[str], object] | None = None,
        heartbeat: Callable[[], object] | None = None,
        readings_source: IO[bytes] | None = None,
        before_readings: Callable[[], object] | None = None,
    ) -> TenantImportOutcome:
        """Found the new tenant (``importing``), write the archive into it, then activate it; roll back on failure.

        The tenant and its memberships stay unreachable until the last row is written (SEC-007): a
        member never sees a half-imported garden, and a run that dies leaves a tenant the stale sweep
        erases rather than one somebody works in. The tenant's key is chosen here and handed to
        *before_founding* first (the run records it on its request). A rollback that cannot remove
        everything raises :class:`ImportCleanupPendingError` and leaves the tenant ``importing``.

        The owner is the longest-serving mapped member the admin confirmed as lead + management, with
        the scopes the admin confirmed (SEC-R2-02). Without one, the acting admin becomes the owner of
        the new tenant with both scopes — the documented fallback, so the tenant is never stranded
        without a member who can manage it.

        Last before the activation, the archive's raw readings are streamed from *readings_source* (the stored
        archive the verification read) and written (:meth:`_import_readings`, F-16); *before_readings* is called
        first (the run moves its phase to ``readings``).
        """
        # F-32 acceptance-6: what the tenant is founded from is taken as the archive states it, never replaced by a
        # default. The run's verification refused a missing or mistyped value already; a direct caller is held to
        # the same check before anything is founded.
        refused = tenant_findings(archive.tenant)
        if refused:
            raise TenantImportRefusedError(DOCUMENT_INVALID, DOCUMENT_INVALID_MESSAGE, refused)
        self._require_plan_quotas(archive, member_grants, plan_key=plan_key, actor_user_key=actor_user_key)
        owner_grant = self._owner_of(member_grants, archive)
        owner = owner_grant.account_key if owner_grant is not None else actor_user_key
        joined = {member.user_key: member.joined_at for member in archive.members}
        members = [
            Membership(
                user_key=grant.account_key,
                tenant_key="",
                role=grant.role,
                admin_scopes=list(grant.admin_scopes),
                is_active=False,
                joined_at=joined.get(old_key),
            )
            for old_key, grant in member_grants.items()
        ]
        source = archive.tenant
        raw_description = source.get("description")
        description: str | None = str(raw_description) if raw_description is not None else None
        tenant_settings: dict[str, Any] = dict(cast("dict[str, Any]", source["settings"]))  # an object: checked above
        # PRIV-409 / DEC-30: the record-keeping duty is declared for this tenant, never inherited from an archive —
        # a personal source's ``none`` or a migration default would silently shorten a legal retention here.
        tenant_settings = {k: v for k, v in tenant_settings.items() if k not in _UNDECLARED_ON_IMPORT}
        tenant_key = new_document_key()
        if before_founding is not None:
            before_founding(tenant_key)
        account_keys = {old_key: grant.account_key for old_key, grant in member_grants.items()}
        engine = TenantImportEngine(archive, target_tenant_key=tenant_key, member_accounts=account_keys)
        written: dict[str, list[str]] = {}
        objects_written: list[str] = []
        beat = heartbeat or (lambda: None)
        try:
            # R3-01 — inside the rollback: the founding writes the tenant first and the memberships one by
            # one, so a failure part-way through it leaves an ``importing`` tenant that must be removed too.
            self._tenant_service.found_imported_tenant(
                actor_user_key=actor_user_key,
                name=str(source["name"]),
                slug_hint=str(source["slug"]),
                description=description,
                settings=tenant_settings,
                plan_key=plan_key,
                owner_user_key=owner,
                members=members,
                founder_scopes=list(owner_grant.admin_scopes) if owner_grant is not None else None,
                tenant_key=tenant_key,
            )
            # Once more: the catalogue may have changed since the verification.
            catalogue, refusals = self._catalogue_rows(archive, engine.catalogue_needs())
            refusals, emptied = _split_off_the_past(engine, refusals)
            refusals = [*self._taken_species(archive.collections.get("species", [])), *refusals]
            if refusals:
                raise _refused(_catalogue_refused(self._with_offered_plans(_counted(engine, refusals))))
            beat()
            report: dict[str, int] = {}
            addresses: set[str] = set()
            removed_plants = {
                engine.mapping["plant_instances"][str(row["_key"])]
                for row in archive.collections.get("plant_instances", [])
                if PlantIdentityEngine.plant_had_left(row)
            }
            photos = _photos_by_plant(archive, engine.mapping)
            for collection in TenantExportEngine.exported_collections():
                documents = archive.collections.get(collection, [])
                if collection == _PLANT_PROFILES:
                    documents = [row for row in documents if PlantIdentityEngine.travels(row)]
                for start in range(0, len(documents), PAGE_SIZE):
                    batch = [
                        engine.remap_document(collection, document, catalogue=catalogue)
                        for document in documents[start : start + PAGE_SIZE]
                    ]
                    if collection == "attachments":
                        batch = [_object_facts(row, archive.objects, tenant_key) for row in batch]
                    elif collection == _PLANT_PROFILES:
                        batch = self._profiles_of_here(batch, addresses, removed_plants=removed_plants, photos=photos)
                    # Before the write: one that commits although the client sees an error is taken back as well.
                    written.setdefault(collection, []).extend(str(row["_key"]) for row in batch)
                    self._insert_rows(collection, batch)
                    if collection == _PLANT_PROFILES:
                        log = [
                            {**PlantIdentityEngine.import_audit(profile, now=now_utc()), "_key": new_document_key()}
                            for profile in batch
                        ]
                        written.setdefault("social_audit_events", []).extend(str(row["_key"]) for row in log)
                        self._store.insert_documents("social_audit_events", log)
                    beat()
                if documents:
                    report[collection] = len(documents)
            for name, edges in sorted(archive.edges.items()):
                if name not in TenantExportEngine.IMPORTABLE_EDGES:
                    raise TenantImportRefusedError(
                        "IMPORT_FORMAT_UNSUPPORTED", f"edge collection {name} is not imported"
                    )
                remapped = [
                    {**rewritten, "_key": new_document_key()}
                    for edge in edges
                    if (rewritten := engine.remap_edge(name, edge, catalogue=catalogue)) is not None
                ]
                for start in range(0, len(remapped), PAGE_SIZE):
                    links = remapped[start : start + PAGE_SIZE]
                    written.setdefault(name, []).extend(str(link["_key"]) for link in links)
                    self._store.insert_documents(name, links)
                    beat()
                if remapped:
                    report[f"edges:{name}"] = len(remapped)
            if archive.objects and self._storage is not None:
                types = self._object_types(archive)
                for path, data in sorted(archive.objects.items()):
                    target = f"t/{tenant_key}/{path}"
                    await self._storage.put_object(target, _single(data), types.get(path) or "application/octet-stream")
                    objects_written.append(target)
                    beat()
                report["objects"] = len(objects_written)
            report["members"] = len({m.user_key for m in members} | {owner})
            if engine.nulled_references:
                # REQ-056 §8.4 / §13.5 (#2528): how many references the import had to clear - a count, no keys.
                report["nulled_references"] = engine.nulled_references
            for part, stated_rows in sorted(archive.ignored_parts.items()):
                # An optional part this reader does not know: said, not hidden.
                report[f"not_imported:{part}"] = stated_rows
            report.update(
                self._import_readings(
                    archive.readings,
                    engine,
                    source=readings_source,
                    before_readings=before_readings,
                    beat=beat,
                )
            )
            self._tenant_service.activate_imported_tenant(tenant_key)
        except BaseException as exc:
            clean = await self._rollback(tenant_key, written, objects_written)
            if not clean and isinstance(exc, Exception):
                code = exc.error_code if isinstance(exc, TenantImportRefusedError) else "IMPORT_FAILED"
                raise ImportCleanupPendingError(tenant_key, code) from exc
            raise
        logger.info("tenant_import.completed", tenant=log_tenant(tenant_key), nulled=engine.nulled_references)
        return TenantImportOutcome(
            tenant_key=tenant_key,
            report=report,
            key_mapping=engine.mapping,
            nulled_references=engine.nulled_references,
            emptied=emptied,
        )

    def _insert_rows(self, collection: str, rows: list[dict[str, Any]]) -> None:
        """Insert one batch; a species name taken since the last check refuses like one found by it (F-62).

        The batch is one transaction, so none of its rows is among the species read afterwards.
        """
        try:
            self._store.insert_documents(collection, rows)
        except Exception as exc:
            taken = self._taken_species(rows) if collection == "species" else []
            if taken:
                raise _refused(_catalogue_refused([refusal for refusal, _ in taken])) from exc
            raise

    def _import_readings(
        self,
        readings: TenantArchiveReadings | None,
        engine: TenantImportEngine,
        *,
        source: IO[bytes] | None,
        before_readings: Callable[[], object] | None,
        beat: Callable[[], object],
    ) -> dict[str, int]:
        """Write the archive's readings into the new tenant and build their buckets; the report entries (F-16, F-34).

        Without a time-series database nothing is written and the report says so with the part's rows
        (F-16 acceptance-6). Otherwise the layout of the aggregates is checked first — a mismatch fails the import
        before any reading is written (F-34 acceptance-5) — and the part is streamed page by page from *source*:
        each raw row of a sensor in the archive, from the cut-off on, is written under the new tenant and the
        sensor's new key (F-16); each archived hourly and daily bucket of its layer (the table of
        :mod:`~app.domain.engines.tenant_readings_engine`) is written directly as a materialised bucket (F-34); the
        others are counted per reason. The cut-offs read this installation's retentions from its effective
        policies. Then ``sensor_hourly`` and ``sensor_daily`` are built over the imported raw period (F-16), and
        ``sensor_daily`` over the days of the written hourly buckets (F-34) — and nothing else. The heartbeat — the
        ownership check — runs before every write and around every refresh.
        """
        if readings is None:
            return {}
        if self._readings is None or not self._readings.stores_readings():
            rows = readings.raw_rows + readings.hourly_rows + readings.daily_rows
            logger.info("tenant_import.readings_skipped_no_timeseries_database", rows=rows)
            return {REPORT_SKIPPED_NO_DATABASE: rows}
        if source is None:
            msg = "importing readings needs the stored archive to stream them from"
            raise ValueError(msg)
        if before_readings is not None:
            before_readings()
        # F-34 acceptance-5: the buckets are written into TimescaleDB's own tables — only in the layout they expect.
        # An archive without hourly and daily rows writes none, so it does not depend on that layout.
        if readings.hourly_rows or readings.daily_rows:
            self._readings.require_aggregate_layout()
        # #3243: no other refresh runs from the first page to the import's own refreshes — not a refresh a delete left
        # pending, not another import's own. One between two pages builds an hour (or day) from part of its rows, and
        # the archived bucket of it is then skipped (measured). The lock is exclusive: readings phases of imports run
        # one after another; waiting for it keeps the heartbeat going. A refresh after the import is harmless.
        with self._readings.writing_readings(beat=beat) as lock:
            # The run's now, the retentions, the cut-offs and the policies' reach are read once the lock is held: the
            # wait for it may last up to an hour, and a reach read before it would leave buckets the policies can no
            # longer cover skipped as ``in_refresh_window`` — nothing would build them (#3243 review).
            now = self._now()
            # The daily retention only for daily rows: an unreadable daily policy fails no other import (F-34 review 2).
            retentions = self._readings.retentions(now=now, with_daily=readings.daily_rows > 0)
            cutoffs = layer_cutoffs(readings.first_raw, readings.first_hourly, retentions=retentions, now=now)
            raw_cut = (
                cutoffs.raw
                if cutoffs is not None
                else readings_cutoff(readings.first_raw, raw_retention=retentions.raw, now=now)
                if readings.first_raw is not None
                else None
            )
            sensors = engine.mapping.get("sensors", {})
            plan = RawReadingsImport(
                target_tenant_key=engine.target_tenant_key,
                sensor_keys=sensors,
                cutoff=retained_from(retentions.raw, timedelta(hours=1), now=now),
                now=now,
            )
            reach = self._readings.refresh_reach(now=now)
            buckets = ArchivedBucketsImport(
                target_tenant_key=engine.target_tenant_key,
                sensor_keys=sensors,
                cutoffs=cutoffs,
                reach=reach,
                now=now,
            )

            def held() -> None:
                # The heartbeat (SEC-001), and the lock still held: its idle connection may have died unnoticed.
                beat()
                lock.verify()

            with closing(
                iter_archive_readings(source, page_size=READINGS_PAGE_SIZE, page_bytes=READINGS_PAGE_BYTES)
            ) as pages:
                for page in pages:
                    rows_to_write = plan.rows_to_write(page)
                    buckets_to_write = buckets.buckets_to_write(page)
                    # The heartbeat is the ownership check (SEC-001): a run the stale sweep took over stops here,
                    # before it writes rows under a tenant the sweep is erasing — not after. Before every write.
                    held()
                    if rows_to_write:
                        self._readings.insert_batch(rows_to_write)
                    for series, batch in buckets_to_write.items():
                        if batch:
                            held()
                            buckets.record_written(
                                series, len(batch), self._readings.insert_archived_buckets(series, batch)
                            )
            hourly, daily = imported_refresh_periods(
                plan, buckets, raw_cut=raw_cut, daily_from=cutoffs.daily_built_from if cutoffs is not None else raw_cut
            )
            if hourly is not None or daily is not None:
                held()
                self._readings.refresh_imported_periods(hourly=hourly, daily=daily)
            # TimescaleDB's own policy jobs take no lock: rebuild what they may have built between two pages.
            policy_hourly, policy_daily = policy_window_refresh_periods(plan, buckets, reach=reach)
            if policy_hourly is not None or policy_daily is not None:
                held()
                self._readings.refresh_imported_periods(hourly=policy_hourly, daily=policy_daily)
            held()
        report = {**plan.report(), **buckets.report()}
        logger.info(
            "tenant_import.readings_written",
            tenant=log_tenant(engine.target_tenant_key),
            cutoff=raw_cut.isoformat() if raw_cut is not None else None,
            hourly_cutoff=cutoffs.hourly.isoformat() if cutoffs is not None else None,
            daily_cutoff=cutoffs.daily.isoformat() if cutoffs is not None and cutoffs.daily is not None else None,
            **report,
        )
        return report

    def _require_plan_quotas(
        self,
        archive: TenantArchive,
        member_grants: dict[str, TenantImportMemberGrant],
        *,
        plan_key: str,
        actor_user_key: str,
    ) -> None:
        """Refuse an archive the target plan cannot hold, before anything is written (REQ-056 §8.4 step 6).

        Members are the accounts the new tenant is founded with — every mapped account and the owner
        (the acting admin when no mapped member is lead + management), as :meth:`import_archive` founds it.
        Bytes are what the storage quota will count once the rows are written; photos the longest
        gallery of one plant. Each refusal is the dimension's own (``MEMBER_LIMIT_REACHED``,
        ``STORAGE_QUOTA_EXCEEDED``, ``PHOTO_QUOTA_EXCEEDED``, ``PLANT_IDENTITY_LIMIT_REACHED``).
        """
        self._require_member_limit(member_grants, plan_key=plan_key, actor_user_key=actor_user_key)
        self._entitlements.require_for_new_tenant(
            plan_key, EntitlementDimension.STORAGE_MB, projected=lambda: _stored_bytes(archive)
        )
        plant, photos = _longest_gallery(archive)
        self._entitlements.require_for_new_tenant(
            plan_key, EntitlementDimension.PHOTOS_PER_INSTANCE, projected=photos, subject=plant
        )
        profiles = sum(map(PlantIdentityEngine.travels, archive.collections.get(_PLANT_PROFILES, [])))
        self._entitlements.require_for_new_tenant(plan_key, EntitlementDimension.PLANT_IDENTITIES, projected=profiles)

    def _profiles_of_here(
        self,
        rows: list[dict[str, Any]],
        given: set[str],
        *,
        removed_plants: set[str],
        photos: Mapping[str, set[str]],
    ) -> list[dict[str, Any]]:
        """Plant profiles as this installation keeps them (REQ-056 §8.3, F-39); *given* collects their addresses."""
        taken: set[str] = given | self._store.taken_profile_addresses({str(row.get("public_slug")) for row in rows})
        settled = []
        for row in rows:
            profile = PlantIdentityEngine.imported(
                row,
                taken=taken,
                removed_plants=removed_plants,
                photos=photos.get(row["plant_instance_key"], ()),
                now=now_utc(),
            )
            taken.add(profile["public_slug"])
            settled.append(profile)
        given |= taken
        return settled

    def _with_stored_bodies(self, archive: TenantArchive) -> TenantArchive:
        """The archive with every object replaced by the bytes this installation stores for it (#2715 item 3).

        An archive object is a photo some installation stored - possibly one with ``STORAGE_STRIP_EXIF`` off, an
        older release, or an archive edited by hand - so its EXIF/GPS block is this installation's to remove, the
        same way an upload's is. A strippable image that does not decode as its claimed type, or lies above the
        stored-object ceiling, refuses the import (``IMPORT_FORMAT_UNSUPPORTED``, nothing is written); every other
        admitted type is kept unchanged (``imported_object_body``).

        Object by object, in place (#3140): each stored body replaces its archive object as soon as it exists, so
        the run holds the archive's objects plus one body - never a second full set beside the first. A refusal
        discards the archive, half-replaced or not.
        """
        if self._stored_body is None or not archive.objects:
            return archive
        types = self._object_types(archive)
        objects = archive.objects
        refused: list[str] = []
        for path in list(objects):
            try:
                objects[path] = self._stored_body(objects[path], (types.get(path) or "").lower().strip())
            except ImagePixelLimitError:
                refused.append(f"objects/{path}: larger than the image pixel limit")
            except UnreadableImageError:
                refused.append(f"objects/{path}: not a readable image of its stated type")
        if refused:
            raise TenantImportRefusedError(
                "IMPORT_FORMAT_UNSUPPORTED", "the archive carries images this installation does not accept", refused
            )
        return archive

    @staticmethod
    def _object_types(archive: TenantArchive) -> dict[str, str]:
        prefix = f"t/{archive.source_tenant_key}/"
        types: dict[str, str] = {}
        for row in archive.collections.get("attachments", []):
            document: dict[str, Any] = row
            key = document.get("storage_key")
            if isinstance(key, str) and key.startswith(prefix):
                types[key[len(prefix) :]] = str(document.get("mime_type") or "")
        return types

    def _take_back(self, written: dict[str, list[str]], *, stop_at_a_failure: bool) -> None:
        """Remove what a failed run wrote, last written first."""
        for collection, keys in reversed(written.items()):
            try:
                self._store.remove_documents(collection, keys)
            except Exception as exc:  # noqa: BLE001 - the inventory erasure and the second pass take the rest
                logger.error("tenant_import.rollback_failed", collection=collection, error_type=type(exc).__name__)
                if stop_at_a_failure:
                    return

    async def _rollback(self, tenant_key: str, written: dict[str, list[str]], objects: list[str]) -> bool:
        """Remove everything the failed run wrote, then the tenant; ``True`` when no ``importing`` tenant is left.

        The lists of what the run set out to write are removed first (exact and cheap): they name a batch before it is
        written, so one that committed although the client saw an error is in them. Last written goes first and the
        first failure ends it: what a species grows by names no garden, so while any of it is there, the species the
        inventory reaches it through has to be there too (F-62). What the inventory does not delete (harvest,
        treatment and inspection records) is removed by its key afterwards.

        The rollback does not stop there (I1 of review round 3): the whole object prefix ``t/<tenant>/`` is deleted,
        and the tenant goes through the tenant-erasure inventory like an abandoned import
        (:meth:`TenantService.erase_abandoned_import`: every row, edge, object and reading of the tenant,
        then the tenant). When that cannot take the tenant (the erasure is not configured, the database is
        unreachable), the tenant stays ``importing`` — unreachable — and the caller hands it to the hourly
        sweep (SEC-R2-03); rows of no tenant are never left behind.
        """
        self._take_back(written, stop_at_a_failure=True)
        if self._storage is not None:
            for key in objects:
                try:
                    await self._storage.delete_object(key)
                except NotFoundError:
                    continue
                except Exception as exc:  # noqa: BLE001 - continue; the prefix delete below takes the rest
                    logger.error("tenant_import.rollback_object_failed", error_type=type(exc).__name__)
            try:
                await self._storage.delete_prefix(f"t/{tenant_key}/")
            except Exception as exc:  # noqa: BLE001 - the inventory erasure purges the prefix again
                logger.error("tenant_import.rollback_prefix_failed", error_type=type(exc).__name__)
        try:
            self._tenant_service.erase_abandoned_import(tenant_key, now=self._now())
        except Exception as exc:  # noqa: BLE001 - judged by what is left below
            logger.error(
                "tenant_import.rollback_erase_failed", tenant=log_tenant(tenant_key), error_type=type(exc).__name__
            )
        left = self._tenants.get_by_key(tenant_key)
        # Once more: the inventory keeps what a garden has to keep by law, but this one never existed. While its tenant
        # is still there, the rest waits for the sweep, which reaches it through its species.
        deleted_with_it = {entry.collection for entry in TenantErasureEngine.INVENTORY if entry.action == "delete"}
        by_hand = {name: keys for name, keys in written.items() if left is None or name not in deleted_with_it}
        self._take_back(by_hand, stop_at_a_failure=False)
        if left is not None and left.status == TenantStatus.IMPORTING:
            logger.error("tenant_import.rollback_incomplete", tenant=log_tenant(tenant_key))
            return False
        logger.warning("tenant_import.rolled_back", tenant=log_tenant(tenant_key))
        return True

    @staticmethod
    def _owner_of(
        member_grants: dict[str, TenantImportMemberGrant], archive: TenantArchive | None = None
    ) -> TenantImportMemberGrant | None:
        """The longest-serving mapped member the admin confirmed as lead + management, else ``None`` (the admin).

        The one owner rule of the start (:meth:`_require_member_limit`, no archive: who, not which, is settled) and
        of the run (:meth:`import_archive`, with the archive's ``joined_at`` to pick the longest-serving one).
        """
        joined = {member.user_key: member.joined_at or "" for member in archive.members} if archive is not None else {}
        candidates = sorted(
            (
                (joined.get(old_key, ""), grant.account_key, grant)
                for old_key, grant in member_grants.items()
                if MembershipEngine.can_delete_tenant(grant.role, list(grant.admin_scopes))
            ),
            key=lambda candidate: (candidate[0], candidate[1]),
        )
        return candidates[0][2] if candidates else None

    # ── retention (hourly, with ``retention.expire_data_exports``) ─────

    async def expire(self) -> dict[str, int]:
        """Delete archives past R-05, end stale runs (exports and imports), expire pre-checked imports nobody started
        within :data:`PRECHECK_VALIDITY` (F-33), purge request records past R-40."""
        now = self._now()
        expired = 0
        for request in self._exports.list_expiry_due(now):
            if request.storage_key and self._storage is not None:
                try:
                    await self._storage.delete_object(request.storage_key)
                except Exception as exc:  # noqa: BLE001 - retried by the next run
                    logger.warning("tenant_export.expire_delete_failed", error_type=type(exc).__name__)
                    continue
            elif request.storage_key:
                continue
            self._exports.update_fields(
                request.key or "", {"status": "expired", "storage_key": None, "updated_at": now}
            )
            expired += 1
        stale = 0
        for request in self._exports.list_stale_active(now - STALE_AFTER):
            await self._delete_partial_archive(request)
            self._fail_export(request, "internal_error")
            stale += 1
        abandoned = 0
        for stale_import in self._imports.list_stale_active(now - STALE_AFTER):
            if await self._sweep_abandoned_import(stale_import, now, stale_before=now - STALE_AFTER):
                abandoned += 1
        expired_imports = 0
        for waiting in self._imports.list_expiry_due(now - PRECHECK_VALIDITY):
            try:
                if await self._expire_import(waiting, now):
                    expired_imports += 1
            except Exception as exc:  # noqa: BLE001 - one record must not end the sweep; the next run retries it
                logger.warning("tenant_import.expire_failed", error_type=type(exc).__name__)
        purged = self._exports.delete_finished_before(now - REQUEST_RETENTION)
        purged += self._imports.delete_finished_before(now - REQUEST_RETENTION)
        if expired or stale or purged or abandoned or expired_imports:
            logger.info(
                "tenant_export.expired",
                expired=expired,
                stale=stale,
                purged=purged,
                abandoned_imports=abandoned,
                expired_imports=expired_imports,
            )
        return {
            "expired": expired,
            "stale": stale,
            "purged": purged,
            "abandoned_imports": abandoned,
            "expired_imports": expired_imports,
        }

    async def _expire_import(self, request: TenantImportRequest, now: datetime) -> bool:
        """End a pre-check nobody started within :data:`PRECHECK_VALIDITY` of its upload (F-33 acceptance-4, -5).

        *request* is a snapshot: the record is claimed by compare-and-set from ``awaiting_start`` into ``expired`` —
        a start that won in between keeps its run. The claim empties the member preview, the confirmations and the
        grants and records the end (``completed_at``/``updated_at``, from which R-40 purges it after 30 days); the
        origin and the failure of a last run stay for the list. Then the stored upload is deleted; the record keeps
        ``upload_storage_key`` until the object is gone, so a deletion that failed is retried by the next sweep
        (:meth:`~app.domain.interfaces.tenant_export_store.ITenantImportRequestRepository.list_expiry_due` returns it
        again). ``True`` when this call ended the record.
        """
        import_key = request.key or ""
        ended_now = False
        upload_key = request.upload_storage_key
        if request.status == "awaiting_start":
            claimed = self._imports.transition(
                import_key,
                from_statuses={"awaiting_start"},
                fields={
                    "status": "expired",
                    "completed_at": now,
                    "updated_at": now,
                    "phase": None,
                    "member_grants": [],
                    "member_preview": [],
                    "confirmations": [],
                },
            )
            if claimed is None:
                logger.info("tenant_import.expiry_skipped_started")
                return False
            ended_now = True
            upload_key = claimed.upload_storage_key
            logger.info("tenant_import.precheck_expired")
        if upload_key and self._storage is None:
            # No object store configured right now: keep the pointer, a later sweep deletes the upload.
            return ended_now
        if upload_key and self._storage is not None:
            try:
                await self._storage.delete_object(upload_key)
            except NotFoundError:
                pass
            except Exception as exc:  # noqa: BLE001 - the key stays on the record; the next sweep retries
                logger.warning("tenant_import.expire_upload_delete_failed", error_type=type(exc).__name__)
                return ended_now
        self._imports.transition(import_key, from_statuses={"expired"}, fields={"upload_storage_key": None})
        return ended_now

    async def _delete_partial_archive(self, request: TenantExportRequest) -> None:
        """A run that died between storing the archive and completing the request leaves the object behind."""
        if self._storage is None or not request.key:
            return
        try:
            await self._storage.delete_object(self.storage_key_of(request))
        except NotFoundError:
            return
        except Exception as exc:  # noqa: BLE001 - best effort; the request ends failed either way
            logger.warning("tenant_export.stale_archive_delete_failed", error_type=type(exc).__name__)

    async def _sweep_abandoned_import(
        self, request: TenantImportRequest, now: datetime, *, stale_before: datetime
    ) -> bool:
        """An import whose run died, or whose rollback was incomplete: erase its half tenant, end the request.

        Also a pre-check that never finished (``pending``/``validating`` :data:`STALE_AFTER` without activity): it
        ends ``failed``/``IMPORT_ABANDONED`` and its upload is deleted. A pre-check waiting for its start
        (``awaiting_start``) is never taken here — it expires :data:`PRECHECK_VALIDITY` after its upload
        (:meth:`_expire_import`, F-33). "Without activity" counts from the record's last state change or run
        heartbeat (``updated_at``: a start, a run's beat, a failed run's return) — a confirmation is no activity
        (SEC-005). A ``cleanup_pending`` record of a started run whose upload is still
        stored returns to ``awaiting_start`` once its tenant is gone.

        *request* is a snapshot (SEC-001): a stale record is first claimed by compare-and-set — still in the
        snapshot's state and still without activity since *stale_before* — into ``cleanup_pending`` with
        ``IMPORT_ABANDONED``. A record revived in between (started, heartbeat) is left alone; one claimed is
        startable, confirmable and claimable by no worker any more, so neither a start nor a late run races the
        erasure and the upload's deletion below.

        The tenant is still ``importing`` — nobody ever reached it — and goes through the
        tenant-erasure inventory like any deleted tenant (rows, edges, objects, readings; SEC-007,
        SEC-R2-03). The request keeps the tenant's key until the erasure has taken the tenant: when
        it cannot (yet), the request stays ``cleanup_pending`` and the next sweep tries again — ending it
        would leave rows no sweep can find. ``True`` when the request was ended.
        """
        claimed = request
        if request.status != "cleanup_pending":
            taken = self._imports.transition(
                request.key or "",
                from_statuses={request.status},
                stale_before=stale_before,
                fields={
                    "status": "cleanup_pending",
                    "failure_reason": "IMPORT_ABANDONED",
                    "phase": None,
                    "updated_at": now,
                },
            )
            if taken is None:
                logger.info("tenant_import.sweep_skipped_revived")
                return False
            claimed = taken
        target = claimed.target_tenant_key
        if target:
            try:
                erased = self._tenant_service.erase_abandoned_import(target, now=now)
            except Exception as exc:  # noqa: BLE001 - kept; the next sweep retries
                logger.error(
                    "tenant_import.sweep_erase_failed", tenant=log_tenant(target), error_type=type(exc).__name__
                )
                return False
            if not erased:
                left = self._tenants.get_by_key(target)
                if left is not None and left.status == TenantStatus.IMPORTING:
                    logger.error("tenant_import.sweep_erase_deferred", tenant=log_tenant(target))
                    return False
        code = claimed.failure_reason or "IMPORT_ABANDONED"
        if code != "IMPORT_ABANDONED" and claimed.upload_storage_key and claimed.started_by_user_key:
            # F-17 acceptance-6 — the half tenant of a failed start is gone and the upload is still stored: the
            # record is startable again, as after a run that rolled back cleanly.
            returned = self._return_to_start(
                claimed,
                code,
                entries=claimed.failure_entries,
                total=claimed.failure_entries_total,
                catalogue=claimed.catalogue_refusals,
            )
            if returned is None or returned.status != "awaiting_start":
                # Another writer took the record meanwhile, or its tenant is still importing: not this sweep's.
                return False
            logger.warning("tenant_import.cleaned_up", tenant=log_tenant(target or ""))
            return True
        ended = self._fail_import(claimed, code)
        if ended is None or ended.status != "failed":
            return False
        if claimed.upload_storage_key and self._storage is not None:
            try:
                await self._storage.delete_object(claimed.upload_storage_key)
            except Exception as exc:  # noqa: BLE001 - an orphaned upload is logged
                logger.warning("tenant_import.sweep_upload_delete_failed", error_type=type(exc).__name__)
        logger.warning("tenant_import.abandoned", tenant=log_tenant(target or ""))
        return True


class _History:
    """Empties the products this installation no longer has from the rows of one export, and counts them (F-61)."""

    def __init__(self, store: ITenantDataStore, tenant_key: str, present: set[str]) -> None:
        self._store = store
        self._tenant_key = tenant_key
        self._present = present
        self._own: dict[str, set[str]] = {}
        self.emptied = 0
        #: Rows left out because what they hang on is not in the archive, per collection: control profiles without
        #: their species (F-60), transition rules without their second phase (F-62).
        self.left_out: Counter[str] = Counter()

    def settled(self, collection: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        named: dict[str, set[str]] = {}
        for row in rows:
            for target, keys in history_keys(collection, row).items():
                named.setdefault(target, set()).update(keys)
        if not named:
            return rows
        known = {target: self._known(target, keys) for target, keys in named.items()}
        settled: list[dict[str, Any]] = []
        for row in rows:
            kept, emptied = settle_history(collection, row, known)
            settled.append(kept)
            self.emptied += emptied
        return settled

    def _known(self, target: str, keys: set[str]) -> set[str]:
        if target not in self._own:
            self._own[target] = self._own_keys(target)
        others = sorted(keys - self._own[target])
        return self._own[target] | self._store.existing_global_keys(target, others)

    def _own_keys(self, target: str) -> set[str]:
        entry = next(e for e in TenantExportEngine.exported_entries() if e.collection == target)
        if target not in self._present:
            return set()
        pages = self._store.iter_tenant_rows(entry, tenant_key=self._tenant_key, parent_keys={}, page_size=PAGE_SIZE)
        return {str(doc["_key"]) for page in pages for doc in page}


def _failure_text(text: str, limit: int) -> str:
    """*text* without control, bidi and other unprintable characters, cut to *limit* characters (SEC-003)."""
    printable = "".join(char for char in text if unicodedata.category(char) not in _UNPRINTABLE_CATEGORIES)
    return printable if len(printable) <= limit else f"{printable[: limit - 1]}…"


def _ended_fields() -> dict[str, Any]:
    """What a record that ended (``completed``/``failed``) no longer holds: the upload, the grants, the member names,
    the admins' confirmations and the run's phase (F-17 — the archive members' names outlive no import).

    The origin (``source_name``/``source_slug``) stays: the import list names the source of every entry until the
    record is purged (F-33 acceptance-1, NFR-011 R-40); ``spec/privacy/02-personal-data-inventory.md`` names it.
    """
    return {
        "upload_storage_key": None,
        "member_grants": [],
        "member_preview": [],
        "confirmations": [],
        "phase": None,
    }


def _is_usable_account(account: User | None) -> bool:
    """An existing, active account a person signs in with — what a start may map and who may start (I8, SEC-003)."""
    return bool(account is not None and account.key and account.is_active and allows_interactive_auth(account))


def _require_showable_member_keys(archive: TenantArchive) -> None:
    """Every member key is shown by the preview as it is (review INFO-2): the start maps the keys the preview shows,
    the run finds the archive's — they must be the same strings."""
    altered = sorted(m.user_key for m in archive.members if _preview_text(m.user_key) != m.user_key)
    if altered:
        raise TenantImportRefusedError(
            "IMPORT_FORMAT_UNSUPPORTED", "A member key of members.jsonl is not a printable, bounded key.", altered
        )


def _preview_text(value: object) -> str | None:
    """A text of the archive as the pre-check stores it: printable, cut, ``None`` for anything but a string."""
    return _failure_text(value, _MAX_PREVIEW_CHARS) if isinstance(value, str) else None


def _origin(archive: TenantArchive) -> dict[str, str | None]:
    """The origin a record keeps for the import list: ``name`` and ``slug`` of the archived tenant.

    A personal tenant is named after its owner, so its origin is that person's name. It is kept only together with
    the owner's archive key (``source_owner_user_key``), which the account erasure matches to empty both; a personal
    archive that does not name exactly one ``lead`` keeps no origin at all.
    """
    source = archive.tenant
    origin: dict[str, str | None] = {
        "source_name": _preview_text(source.get("name")),
        "source_slug": _preview_text(source.get("slug")),
        "source_owner_user_key": None,
    }
    if source.get("tenant_type") != "personal":
        return origin
    leads = [member.user_key for member in archive.members if member.role == "lead"]
    if len(leads) != 1:
        return dict.fromkeys(origin)
    return origin | {"source_owner_user_key": leads[0]}


def _member_preview(archive: TenantArchive) -> list[TenantImportPreviewMember]:
    """The archive's members as the pre-check shows them: key, display name, the archive's role and scopes.

    No content beyond ``members.jsonl``'s own fields (E-09: the archive carries no e-mail). Never logged.
    """
    return [
        TenantImportPreviewMember(
            user_key=member.user_key,  # shown as it is: _require_showable_member_keys refused any other
            display_name=_preview_text(member.display_name),
            role=_failure_text(member.role, _MAX_PREVIEW_CHARS),
            admin_scopes=[_failure_text(scope, _MAX_PREVIEW_CHARS) for scope in member.admin_scopes],
        )
        for member in archive.members
    ]


def _failure_entries(entries: list[str] | None) -> list[str]:
    """The ``failure_entries`` a record keeps: at most :data:`MAX_FAILURE_ENTRIES`, each printable and cut, all
    together within :data:`_MAX_FAILURE_ENTRIES_BYTES` (SEC-003 of the #3140 review)."""
    kept: list[str] = []
    budget = _MAX_FAILURE_ENTRIES_BYTES
    for entry in (entries or [])[:MAX_FAILURE_ENTRIES]:
        text = _failure_text(str(entry), _MAX_FAILURE_ENTRY_CHARS)
        size = len(text.encode("utf-8"))
        if size > budget:
            break
        budget -= size
        kept.append(text)
    return kept


def is_format_outdated(request: TenantExportRequest) -> bool:
    """Whether the finished archive has a format no import takes any more; one without a stated format is format 1."""
    return request.status == "completed" and request.archive_format != ARCHIVE_FORMAT


def _kept_refusals(refusals: list[CatalogueRefusal] | None) -> list[dict[str, Any]]:
    """The catalogue rows a record keeps, bounded like :func:`_failure_entries`: the names are the archive's."""
    kept: list[dict[str, Any]] = []
    budget = _MAX_FAILURE_ENTRIES_BYTES
    for refusal in (refusals or [])[:MAX_FAILURE_ENTRIES]:
        name = _failure_text(refusal.name, _MAX_FAILURE_ENTRY_CHARS)
        plan = _failure_text(refusal.care_plan, _MAX_FAILURE_ENTRY_CHARS) if refusal.care_plan else None
        size = len(name.encode("utf-8")) + len(refusal.catalogue) + len((plan or "").encode("utf-8"))
        if size > budget:
            break
        budget -= size
        kept.append({**refusal.model_dump(), "name": name, "care_plan": plan})
    return kept


def _emptied_fields(emptied: EmptiedLinks) -> dict[str, Any]:
    """What an import record says about the links it leaves empty."""
    return {
        # No plan is offered: it would be generated from a refusal, and this is none.
        "emptied_catalogue_entries": [{**entry, "care_plan": None} for entry in _kept_refusals(emptied.entries)],
        "emptied_catalogue_entries_total": len(emptied.entries),
        "emptied_records": emptied.records,
    }


class _CheckedCatalogue(NamedTuple):
    """What :meth:`TenantExportService._require_readable_records` found and did not refuse."""

    #: Read back by an export: what an import refuses until an admin has settled it.
    noted: list[CatalogueRefusal]
    #: What the records of the past lose here.
    emptied: EmptiedLinks


#: A catalogue row without a place here and the ``(collection, archive key)`` the reference may mean.
type _Unplaced = tuple[CatalogueRefusal, set[tuple[str, str]]]


def _counted(engine: TenantImportEngine, unplaced: list[_Unplaced]) -> list[CatalogueRefusal]:
    """One refusal per name and reason, each with the number of the garden's records that cause it (F-57)."""
    missing = {row for refusal, ids in unplaced if refusal.reason == "missing" for row in ids}
    return _with_records(unplaced, lambda rows: engine.dependants(rows, missing=missing))


def _split_off_the_past(engine: TenantImportEngine, unplaced: list[_Unplaced]) -> tuple[list[_Unplaced], EmptiedLinks]:
    """*unplaced* without the missing entries only the garden's past names, and what becomes of these (#3510)."""
    missing = {row for refusal, ids in unplaced if refusal.reason == "missing" for row in ids}
    past = engine.emptied_in_the_past(missing)
    if not past:
        return unplaced, EmptiedLinks()
    kept: list[_Unplaced] = []
    emptied: list[_Unplaced] = []
    for refusal, ids in unplaced:
        (emptied if refusal.reason == "missing" and ids and ids <= past.keys() else kept).append((refusal, ids))
    return kept, EmptiedLinks(
        entries=_with_records(emptied, lambda _rows: past), records=len(set().union(*past.values()))
    )


def _with_records(
    unplaced: list[_Unplaced], records_of: Callable[[set[tuple[str, str]]], dict[tuple[str, str], set[str]]]
) -> list[CatalogueRefusal]:
    """One entry per name and reason, each with the number of its records."""
    merged: dict[tuple[str, str, str], _Unplaced] = {}
    for refusal, ids in unplaced:
        same = (refusal.catalogue, refusal.name, refusal.reason)
        first, known = merged.get(same, (refusal, set()))
        merged[same] = (first, known | ids)
    records = records_of({row for _, ids in merged.values() for row in ids}) if merged else {}
    return [
        refusal.model_copy(update={"affected_records": len(set().union(*(records[row] for row in ids)))})
        for refusal, ids in merged.values()
    ]


def _entries_total(code: str, found: int) -> int | None:
    """How many entries a check found; ``None`` when it stopped looking at the most a record keeps."""
    return None if code == "IMPORT_DOCUMENT_INVALID" and found >= MAX_FAILURE_ENTRIES else found


def _refused_total(exc: KamerplanterError) -> int | None:
    if isinstance(exc, TenantImportRefusedError) and exc.entries_total:
        return _entries_total(exc.error_code, exc.entries_total)
    return len(_reasons(exc))


def _refused_rows(exc: KamerplanterError) -> list[CatalogueRefusal]:
    return exc.catalogue if isinstance(exc, TenantImportRefusedError) else []


def _refused(exc: TenantArchiveError) -> TenantImportRefusedError:
    return TenantImportRefusedError(exc.code, str(exc), exc.entries, catalogue=exc.catalogue)


def _catalogue_refused(refusals: list[CatalogueRefusal]) -> TenantArchiveError:
    """The refusal of an archive that names catalogue rows without a place here.

    A species that is already here comes first: no change to the catalogue makes room for a second one.
    """
    entries = sorted(f"{refusal.catalogue}/{refusal.name}" for refusal in refusals)
    if any(refusal.reason == "already_exists" for refusal in refusals):
        return TenantArchiveError(
            "IMPORT_SPECIES_ALREADY_EXISTS",
            "The garden brings a species of its own whose scientific name this installation already has.",
            entries=entries,
            catalogue=refusals,
        )
    if all(refusal.reason in ("ambiguous", "ambiguous_in_source", "name_reused") for refusal in refusals):
        return TenantArchiveError(
            "IMPORT_AMBIGUOUS_CATALOG_ENTRIES",
            "The archive points at catalogue entries whose name is not unique.",
            entries=entries,
            catalogue=refusals,
        )
    return TenantArchiveError(
        "IMPORT_MISSING_CATALOG_ENTRIES",
        "The archive points at catalogue entries this installation does not have.",
        entries=entries,
        catalogue=refusals,
    )


def _require_distinct_species(archive: TenantArchive) -> None:
    """Refuse an archive with two own species of one name; only the insert would find out otherwise (F-62).

    Compared as the unique index within a garden compares them, so no garden can have written such an archive.
    """
    names: Counter[str] = Counter()
    for row in archive.collections.get("species", []):
        species: dict[str, Any] = row
        name = species.get("scientific_name")
        if isinstance(name, str):
            names[normalize_scientific_name(name)] += 1
    twice = sorted(name for name, rows in names.items() if rows > 1)
    if twice:
        raise _catalogue_refused(
            [CatalogueRefusal(catalogue="species", name=name, reason="ambiguous_in_source") for name in twice]
        )


def _own_names(archive: TenantArchive) -> Callable[[str, str], str | None]:
    """What a record of *archive* is called (its key when it has no name); ``None`` for a row it does not carry."""
    names: dict[tuple[str, str], str] = {}
    for collection in CATALOGUE_KEYS:
        name_field = CATALOGUE_KEYS[collection].name_field or "_key"
        row: dict[str, Any]
        for row in archive.collections.get(collection, []):
            names[collection, str(row["_key"])] = str(row.get(name_field) or row["_key"])
    return lambda collection, key: names.get((collection, key))


class _CatalogueUse:
    """The catalogue rows the rows and edges of one export refer to: ``(targets, catalogues among them) -> keys``."""

    def __init__(self) -> None:
        self.keys: dict[tuple[tuple[str, ...], tuple[str, ...]], set[str]] = {}

    def collect(self, collection: str, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            for reference, key, holder in TenantExportEngine.references_in(collection, row):
                catalogues = TenantExportEngine.catalogue_targets(reference, holder)
                if catalogues:
                    targets = TenantExportEngine.targets_of(reference, holder)
                    self.keys.setdefault((targets, catalogues), set()).add(key)

    def add_end(self, document_id: str) -> None:
        collection, _, key = document_id.partition("/")
        self.keys.setdefault(((collection,), (collection,)), set()).add(key)

    def ids(self, collection: str) -> set[str]:
        """``"<collection>/<key>"`` of every row referred to in *collection* alone."""
        return {f"{collection}/{key}" for key in self.keys.get(((collection,), (collection,)), ())}


def _shown_type(mime: str) -> str:
    """A stated MIME type as a failure entry prints it: as stated when it has the shape of one, else a label."""
    if not mime:
        return "no type"
    return mime if _MIME_TYPE_SHAPE.match(mime) else "invalid type"


def _reasons(exc: KamerplanterError) -> list[str]:
    """The entries a refusal names (``details[].reason``) — its message when it lists none.

    An outdated archive names nothing beyond its code, so its record carries no English sentence as an entry.
    """
    if exc.error_code == "IMPORT_FORMAT_OUTDATED":
        return []
    return [str(detail["reason"]) for detail in exc.details if "reason" in detail]


#: The ``sha256`` of an object a check only streamed (the export's read-back): the import writes the hash of the
#: bytes it stores, which the read-back does not hold. Only ever validated, never written.
_STREAMED_SHA256 = "0" * 64


def _object_facts(
    row: dict[str, Any], objects: dict[str, bytes], tenant_key: str, *, streamed: dict[str, int] | None = None
) -> dict[str, Any]:
    """An imported attachment's ``sha256``/``byte_size`` from the object it names, never the archive's word (I7).

    The quota counts ``byte_size`` and a re-upload deduplicates on ``sha256``: both are facts of the
    bytes, and the bytes are in the archive. A row whose object the archive does not carry keeps its values
    (nothing is stored for it to contradict). *streamed* — the sizes of objects the reader checked and dropped
    (the export's read-back, #3204) — stands in for the bytes in a check: the row gets the object's length and
    a hash of the written shape, as the import would replace the archive's word for both.
    """
    key = row.get("storage_key")
    prefix = f"t/{tenant_key}/"
    if not isinstance(key, str) or key[: len(prefix)] != prefix:
        return row
    data = objects.get(key[len(prefix) :])
    if data is None:
        if streamed is not None and key[len(prefix) :] in streamed:
            return {**row, "sha256": _STREAMED_SHA256, "byte_size": streamed[key[len(prefix) :]]}
        return row
    return {**row, "sha256": hashlib.sha256(data).hexdigest(), "byte_size": len(data)}


def _photos_by_plant(archive: TenantArchive, mapping: Mapping[str, Mapping[str, str]]) -> dict[str, set[str]]:
    """What the archive itself says are photos of each plant (REQ-055 PS-SEC-008, F-41), by the keys given here."""

    def is_photo(row: Mapping[str, object]) -> bool:
        return row.get("category") in PHOTO_CATEGORIES

    def named_by(row: Mapping[str, object], plant_field: str) -> tuple[object, object]:
        return row.get(plant_field), row.get("photo_refs")

    kept = {str(row["_key"]) for row in archive.collections.get("attachments", []) if is_photo(row)}
    named = [named_by(row, "_key") for row in archive.collections.get("plant_instances", [])]
    named += [named_by(row, "plant_key") for row in archive.collections.get("plant_diary_entries", [])]
    photos: dict[str, set[str]] = {}
    for plant_key, refs in named:
        plant = mapping["plant_instances"].get(str(plant_key))
        if plant is not None and isinstance(refs, list):
            own = {mapping["attachments"][ref] for ref in refs if isinstance(ref, str) and ref in kept}
            photos.setdefault(plant, set()).update(own)
    return photos


def _stored_bytes(archive: TenantArchive) -> int:
    """The bytes the new tenant's attachments will be charged with (REQ-056 §8.4 step 6).

    Counted like ``sum_bytes_by_tenant`` counts them once written: one charge per storage key (records
    that share deduplicated bytes are charged once), the larger size of the records sharing it. A record
    whose object the archive carries is charged the object's length — what :func:`_object_facts` writes;
    one without keeps the archive's ``byte_size`` (never below zero).
    """
    prefix = f"t/{archive.source_tenant_key}/"
    sizes: dict[object, int] = {}
    for row in archive.collections.get("attachments", []):
        document: dict[str, Any] = row
        key = document.get("storage_key")
        data = archive.objects.get(key[len(prefix) :]) if isinstance(key, str) and key.startswith(prefix) else None
        stated = document.get("byte_size")
        if data is not None:
            size = len(data)
        elif isinstance(stated, int) and not isinstance(stated, bool):
            size = max(stated, 0)
        else:
            size = 0
        group = key if isinstance(key, str) else None
        sizes[group] = max(sizes.get(group, 0), size)
    return sum(sizes.values())


def _longest_gallery(archive: TenantArchive) -> tuple[str | None, int]:
    """``(source key, photo count)`` of the plant with the most gallery photos in the archive (``(None, 0)``)."""
    longest: tuple[str | None, int] = (None, 0)
    for row in archive.collections.get("plant_instances", []):
        document: dict[str, Any] = row
        refs = document.get("photo_refs")
        count = len(refs) if isinstance(refs, list) else 0
        if count > longest[1]:
            longest = (str(document.get("_key") or ""), count)
    return longest


def _without(name: str, edges: list[dict[str, Any]], taken: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """The edges of collection *name* that are not among the *taken* ones, each with that name."""
    keys = {edge["_key"] for edge in taken}
    return [(name, edge) for edge in edges if edge["_key"] not in keys]


def _split_id(document_id: str) -> tuple[str, str, str]:
    """``collection/key`` → ``(collection, "/", key)``."""
    return document_id.partition("/")


def _tenant_part(stored: dict[str, Any]) -> dict[str, Any]:
    """``tenant.json``: what the new tenant is founded from — no owner, no state, no plan of this installation."""
    keep = ("name", "slug", "tenant_type", "description", "settings", "max_members", "created_at")
    return {name: stored.get(name) for name in keep if name in stored}


async def _chunks(handle: IO[bytes]) -> AsyncIterator[bytes]:
    while chunk := handle.read(_CHUNK):
        yield chunk


async def _single(data: bytes) -> AsyncIterator[bytes]:
    yield data


def export_signing_key(secret: str) -> bytes | None:
    """The installation key that signs tenant archives (SEC-003), derived from an installation secret.

    A separate derivation (HMAC with a fixed label) so the archive signature never equals a token
    signature. Rotating the secret makes older archives read as unverified, nothing worse.
    """
    if not secret:
        return None
    return hmac.new(secret.encode("utf-8"), b"kamerplanter-tenant-export-signature/1", hashlib.sha256).digest()


def resolve_export_signing_key(*, dedicated_secret: str, jwt_secret: str) -> bytes | None:
    """The archive signing key: from ``TENANT_EXPORT_SIGNING_SECRET`` when set, else from the JWT secret (#2138).

    Only one key is used, for writing and for checking: with a dedicated secret, an archive signed
    under the JWT-derived key imports as unverified — accepting both would keep the JWT secret able
    to forge a verified archive, which a dedicated secret exists to prevent.
    """
    return export_signing_key(dedicated_secret or jwt_secret)


def upload_sha256(upload: IO[bytes]) -> str:
    """The upload's SHA-256 (hex), read in chunks, nothing parsed: the one thing computed before the step-up."""
    upload.seek(0)
    digest = hashlib.sha256()
    while chunk := upload.read(_CHUNK):
        digest.update(chunk)
    upload.seek(0)
    return digest.hexdigest()
