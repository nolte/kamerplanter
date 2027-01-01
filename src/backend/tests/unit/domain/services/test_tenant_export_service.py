"""#2138 (REQ-056 §8.2, AK-26 … AK-28, AK-35, AK-36, AK-44) — who may export a tenant, how often, and how big.

The service decides from the **stored** membership (never a request context): the lead
role and the ``management`` scope, a human account, no API key; then the requester's own
step-up ``tenant_export`` bound to the tenant's key. An unknown slug answers exactly like
a tenant the caller may not export (§12.2). One export runs at a time per tenant, at most
``TENANT_EXPORTS_PER_DAY`` are requested in 24 hours, an archive past the storage quota
plus 10 % ends ``failed``/``too_large``, and an expired archive is not served.

In-memory doubles for the stores; the step-up verifier is a recording double whose
refusals are the real exception types (the verifier's own rule is
``test_step_up_service.py``'s).
"""

from __future__ import annotations

import hashlib
import io
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.common.async_bridge import run_async
from app.common.enums import AdminScope, EntitlementDimension, SecurityAuditAction, TenantRole, TenantStatus
from app.common.exceptions import (
    ExportAlreadyRunningError,
    ForbiddenError,
    ImportNotStartableError,
    KamerplanterError,
    NotFoundError,
    PayloadTooLargeError,
    RateLimitError,
    StepUpLockedError,
    TenantImportRefusedError,
    UnauthorizedError,
    ValidationError,
)
from app.domain.models.membership import Membership
from app.domain.models.plan import Plan, PlanLimits
from app.domain.models.privacy import ANONYMIZED_MARKER
from app.domain.models.tenant import Tenant
from app.domain.models.tenant_erasure import TenantErasureEntry
from app.domain.models.tenant_export import TenantExportRequest, TenantImportConfirmation, TenantImportRequest
from app.domain.models.user import User
from app.domain.services.entitlement_service import EntitlementService
from app.domain.services.tenant_export_service import StepUpFactors, TenantExportService
from tests.support.catalogue_names import lines, shared_rows
from tests.support.entitlement_doubles import InMemoryPlanRepository, standard_plan

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
LEAD = User.model_validate({"_key": "u-lead", "email": "lead@example.com", "display_name": "Lead"})
GROWER = User.model_validate({"_key": "u-grower", "email": "grower@example.com", "display_name": "Grower"})
STRANGER = User.model_validate({"_key": "u-x", "email": "x@example.com", "display_name": "X"})
ADMIN = User.model_validate({"_key": "u-admin", "email": "admin@example.com", "display_name": "Admin"})
#: A second platform admin (F-17 acceptance-3/-4: confirmation and start by someone other than the uploader).
ADMIN_B = User.model_validate({"_key": "u-admin-b", "email": "admin-b@example.com", "display_name": "Admin B"})
ROBOT = User.model_validate(
    {"_key": "u-robot", "email": "robot@example.com", "display_name": "Robot", "account_type": "service"}
)


class _Tenants:
    def __init__(self, *tenants: Tenant) -> None:
        self.by_key = {t.key: t for t in tenants}

    def get_by_key(self, key: str) -> Tenant | None:
        return self.by_key.get(key)

    def get_by_slug(self, slug: str) -> Tenant | None:
        return next((t for t in self.by_key.values() if t.slug == slug), None)


class _Memberships:
    def __init__(self, *memberships: Membership) -> None:
        self.rows = list(memberships)

    def get_by_user_and_tenant(self, user_key: str, tenant_key: str) -> Membership | None:
        return next((m for m in self.rows if m.user_key == user_key and m.tenant_key == tenant_key), None)

    def active_memberships_of(self, *, tenant_key: str) -> list[Membership]:
        return [m for m in self.rows if m.tenant_key == tenant_key and m.is_active]


class _Exports:
    def __init__(self) -> None:
        self.rows: dict[str, TenantExportRequest] = {}
        self.seq = 0

    def create(self, request: TenantExportRequest) -> TenantExportRequest:
        self.seq += 1
        stored = request.model_copy(update={"key": f"exp-{self.seq}"})
        self.rows[stored.key or ""] = stored
        return stored

    def get(self, key: str) -> TenantExportRequest | None:
        return self.rows.get(key)

    def delete(self, key: str) -> bool:
        return self.rows.pop(key, None) is not None

    def list_by_tenant(self, *, tenant_key: str, requested_by_user_key: str, offset: int, limit: int):
        rows = [
            r
            for r in self.rows.values()
            if r.tenant_key == tenant_key and r.requested_by_user_key == requested_by_user_key
        ]
        return rows[offset : offset + limit]

    def count_requested_since(self, *, tenant_key: str, since: datetime) -> int:
        return sum(1 for r in self.rows.values() if r.tenant_key == tenant_key and r.requested_at >= since)

    def active_keys(self, *, tenant_key: str) -> list[str]:
        return [k for k, r in self.rows.items() if r.tenant_key == tenant_key and r.status in ("pending", "running")]

    def claim(self, key: str, now: datetime) -> TenantExportRequest | None:
        row = self.rows.get(key)
        if row is None or row.status != "pending":
            return None
        return self.update_fields(key, {"status": "running", "started_at": now})

    def update_fields(self, key: str, fields: dict[str, Any]) -> TenantExportRequest | None:
        if key not in self.rows:
            return None
        self.rows[key] = self.rows[key].model_copy(update=fields)
        return self.rows[key]

    def list_expiry_due(self, now: datetime) -> list[TenantExportRequest]:
        return [r for r in self.rows.values() if r.status == "completed" and r.expires_at and r.expires_at <= now]

    def list_stale_active(self, before: datetime) -> list[TenantExportRequest]:
        return [
            r
            for r in self.rows.values()
            if r.status in ("pending", "running") and (r.updated_at or r.requested_at) <= before
        ]

    def delete_finished_before(self, before: datetime) -> int:
        return 0


class _Imports:
    def __init__(self) -> None:
        self.rows: dict[str, TenantImportRequest] = {}
        self.seq = 0

    def create(self, request: TenantImportRequest) -> TenantImportRequest:
        self.seq += 1
        stored = request.model_copy(update={"key": f"imp-{self.seq}"})
        self.rows[stored.key or ""] = stored
        return stored

    def get(self, key: str) -> TenantImportRequest | None:
        return self.rows.get(key)

    def claim(self, key: str, now: datetime) -> TenantImportRequest | None:
        row = self.rows.get(key)
        if row is None or row.status != "pending":
            return None
        return self.update_fields(key, {"status": "validating", "updated_at": now})

    def transition(
        self,
        key: str,
        *,
        from_statuses: Any,
        fields: dict[str, Any],
        stale_before: datetime | None = None,
    ) -> TenantImportRequest | None:
        row = self.rows.get(key)
        if row is None or row.status not in from_statuses:
            return None
        if stale_before is not None and (row.updated_at or row.requested_at) > stale_before:
            return None
        return self.update_fields(key, fields)

    def add_confirmation(
        self, key: str, *, user_key: str, confirmed_at: datetime, valid_after: datetime, statuses: Any
    ) -> TenantImportRequest | None:
        row = self.rows.get(key)
        if row is None or row.status not in statuses:
            return None
        kept = [c for c in row.confirmations if c.confirmed_by_user_key != user_key and c.confirmed_at > valid_after]
        mine = TenantImportConfirmation(confirmed_by_user_key=user_key, confirmed_at=confirmed_at)
        return self.update_fields(key, {"confirmations": [*kept, mine]})

    def update_fields(self, key: str, fields: dict[str, Any]) -> TenantImportRequest | None:
        """Validated like the stored document is read back: nested values (grants, preview) become models."""
        if key not in self.rows:
            return None
        self.rows[key] = TenantImportRequest.model_validate({**self.rows[key].model_dump(by_alias=True), **fields})
        return self.rows[key]

    # The three reads below mirror the AQL filters of ``ArangoTenantImportRequestRepository``; the integration tier
    # (``test_tenant_import_list_and_expiry.py``) holds the real queries to the same rows.

    def list_stale_active(self, before: datetime) -> list[TenantImportRequest]:
        active = ("pending", "validating", "queued", "running")
        return [
            r
            for r in self.rows.values()
            if r.status == "cleanup_pending" or (r.status in active and (r.updated_at or r.requested_at) <= before)
        ]

    def list_expiry_due(self, uploaded_before: datetime) -> list[TenantImportRequest]:
        return [
            r
            for r in self.rows.values()
            if (r.status == "awaiting_start" and r.requested_at <= uploaded_before)
            or (r.status == "expired" and r.upload_storage_key is not None)
        ]

    def list_recent(self, *, offset: int, limit: int) -> list[TenantImportRequest]:
        newest = sorted(self.rows.values(), key=lambda r: (r.requested_at, r.key or ""), reverse=True)
        return newest[offset : offset + limit]

    def delete_finished_before(self, before: datetime) -> int:
        due = [
            key
            for key, r in self.rows.items()
            if r.status in ("completed", "failed", "expired")
            and (r.status != "expired" or r.upload_storage_key is None)
            and (r.updated_at or r.requested_at) <= before
        ]
        for key in due:
            del self.rows[key]
        return len(due)


class _FoundedError(Exception):
    """The run reached the founding of the new tenant: every check before it admitted the archive."""


class _TenantService:
    def __init__(self) -> None:
        self.erased: list[str] = []
        self.erasable = True
        self.founded: list[str] = []

    def erase_abandoned_import(self, tenant_key: str, *, now: datetime) -> bool:
        self.erased.append(tenant_key)
        return self.erasable

    def found_imported_tenant(self, *, tenant_key: str, **_: Any) -> None:
        """Records the founding and stops the run there (the writing is the integration tier's)."""
        self.founded.append(tenant_key)
        raise _FoundedError(tenant_key)


class _Store:
    """Two rows of the tenant in one collection; nothing else."""

    def __init__(self, payload: int = 10) -> None:
        self.payload = payload

    def migration_level(self) -> str | None:
        return "v0091"

    def tenant_document(self, tenant_key: str) -> dict[str, Any] | None:
        return {"_key": tenant_key, "name": "Garden", "slug": "garden", "settings": {}, "_rev": "x"}

    def collection_names(self) -> set[str]:
        return {"sites"}

    def edge_collection_names(self) -> list[str]:
        return []

    def iter_tenant_rows(self, entry: TenantErasureEntry, *, tenant_key: str, parent_keys, page_size: int):
        if entry.collection == "sites":
            yield [
                {"_key": f"s{i}", "tenant_key": tenant_key, "name": f"Site {i}", "blob": os.urandom(self.payload).hex()}
                for i in range(2)
            ]

    def edges_touching(self, edge_collection: str, ids: list[str]) -> list[dict[str, Any]]:
        return []

    def existing_global_keys(self, collection: str, keys: list[str], *, any_row: bool = False) -> set[str]:
        return {key for key in keys if f"{collection}/{key}" in _TARGET_CATALOGUE}

    def shared_catalogue_rows(
        self, collection: str, fields: list[str], *, any_row: bool = False
    ) -> list[dict[str, Any]]:
        return _rows_of(_TARGET_CATALOGUE, collection)

    def granted_catalogue_row(
        self, collection: str, key: str, fields: list[str], *, tenant_key: str
    ) -> dict[str, Any] | None:
        return None

    def scientific_names(self) -> set[str]:
        return {"Solanum lycopersicum"}

    def remove_documents(self, collection: str, keys: list[str]) -> int:
        """A rollback's removal: nothing was written by the double, so nothing is removed (SCR-008)."""
        return 0


#: The target's catalogue the plain store double knows: the species every valid plant row of an archive names.
_TARGET_CATALOGUE = frozenset({"species/sp-known"})


def _rows_of(ids: Iterable[str], collection: str) -> list[dict[str, Any]]:
    """The shared rows *ids* of *collection*, as a store reads them."""
    return [row for key, row in shared_rows().get(collection, {}).items() if f"{collection}/{key}" in ids]


def _plant_row(key: str, **fields: Any) -> dict[str, Any]:
    """A plant row the data model accepts (F-32): the required fields, then *fields*."""
    return {
        "_key": key,
        "tenant_key": "t-src",
        "instance_id": f"PI-{key}",
        "species_key": "sp-known",
        "planted_on": "2026-03-01",
        **fields,
    }


def _attachment_row(key: str, **fields: Any) -> dict[str, Any]:
    """An attachment row the data model accepts (F-32): the required fields, then *fields*."""
    return {
        "_key": key,
        "tenant_key": "t-src",
        "storage_key": f"t/t-src/plant/2026/10/{key}.jpg",
        "mime_type": "image/jpeg",
        "category": "plant",
        "byte_size": 10,
        "sha256": "0" * 64,
        "original_filename": f"{key}.jpg",
        "created_by": "old-lead",
        **fields,
    }


class _Storage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    async def put_object(self, key, stream, mime_type, metadata=None):
        self.objects[key] = b"".join([chunk async for chunk in stream])

    async def get_object(self, key):
        if key not in self.objects:
            raise NotFoundError("storage object", key)
        data = self.objects[key]

        async def chunks():
            yield data

        return chunks()

    async def delete_object(self, key):
        self.objects.pop(key, None)
        self.deleted.append(key)

    async def delete_prefix(self, prefix: str) -> int:
        """A rollback's removal of the new tenant's objects (SCR-008): a missing method is no silent no-op."""
        gone = [key for key in self.objects if key.startswith(prefix)]
        for key in gone:
            del self.objects[key]
        self.deleted.extend(gone)
        return len(gone)


class _StepUp:
    """Records every verify; refuses an API key (403) and a missing/wrong password (401) like the real one."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def verify(self, requester, *, action, target, password, authenticated_with_api_key, **_: Any):
        self.calls.append({"user": requester.key, "action": action, "target": target})
        if authenticated_with_api_key:
            raise ForbiddenError("API key")
        if password == "locked":
            raise StepUpLockedError(15)
        if password != "right":
            raise UnauthorizedError("step-up required")
        return "password"


class _Entitlements:
    def __init__(self, storage_mb: int | None = None) -> None:
        self.storage_mb = storage_mb

    def limit(self, tenant_key: str, dimension: EntitlementDimension) -> int | None:
        assert dimension == EntitlementDimension.STORAGE_MB
        return self.storage_mb

    def default_plan_key(self) -> str:
        return "standard"

    def require_for_new_tenant(
        self, plan_key: str, dimension: EntitlementDimension, *, projected: Any, subject: str | None = None
    ) -> int | None:
        """Unlimited: the quota of the target plan is measured with the real service (``TestTheTargetPlan…``)."""
        return None

    #: An attribute, not a method: the double-signature guard (#1145) pairs methods by name with every
    #: service, and ``NutrientPlanService.get_plan`` is no relative of ``EntitlementService.get_plan``.
    get_plan = staticmethod(lambda plan_key: object() if plan_key == "standard" else None)


class _Audit:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def record_tenant_change(self, **row: Any) -> None:
        self.rows.append(row)


class _Mail:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send_notification_email(self, *, to_email: str, subject: str, html_body: str) -> None:
        self.sent.append(to_email)


class _Users:
    def __init__(self, *users: User) -> None:
        self.by_key = {u.key: u for u in users}

    def get_by_key(self, key: str) -> User | None:
        return self.by_key.get(key)

    def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.by_key.values() if u.email == email), None)


def _membership(user: str, tenant: str, role: TenantRole, scopes: list[AdminScope]) -> Membership:
    return Membership(user_key=user, tenant_key=tenant, role=role, admin_scopes=scopes, is_active=True)


@pytest.fixture
def world():
    tenants = _Tenants(
        Tenant(_key="t-1", name="Garden", slug="garden", owner_user_key="u-lead", max_members=10),
        Tenant(_key="t-2", name="Other", slug="other", owner_user_key="u-x", max_members=10),
        Tenant(_key="t-sus", name="Paused", slug="paused", owner_user_key="u-lead", status=TenantStatus.SUSPENDED),
        Tenant(
            _key="t-pend",
            name="Leaving",
            slug="leaving",
            owner_user_key="u-lead",
            status=TenantStatus.PENDING_DELETION,
        ),
        Tenant(_key="platform", name="Platform", slug="platform", owner_user_key="u-admin", is_platform=True),
    )
    memberships = _Memberships(
        *(
            _membership("u-lead", t, TenantRole.LEAD, [AdminScope.MANAGEMENT, AdminScope.TECHNICAL])
            for t in ("t-1", "t-sus", "t-pend")
        ),
        _membership("u-grower", "t-1", TenantRole.GROWER, [AdminScope.MANAGEMENT]),
        _membership("u-robot", "t-1", TenantRole.LEAD, [AdminScope.MANAGEMENT]),
        _membership("u-x", "t-2", TenantRole.LEAD, [AdminScope.MANAGEMENT]),
        _membership("u-admin", "platform", TenantRole.LEAD, [AdminScope.MANAGEMENT]),
        _membership("u-admin-b", "platform", TenantRole.LEAD, [AdminScope.MANAGEMENT]),
    )
    clock = SimpleNamespace(now=NOW)
    exports = _Exports()
    step_up = _StepUp()
    storage = _Storage()
    audit = _Audit()
    mail = _Mail()
    dispatched: list[str] = []
    entitlements = _Entitlements()
    imports = _Imports()
    tenant_service = _TenantService()

    def build(store: _Store | None = None, **extra: Any) -> TenantExportService:
        return TenantExportService(
            store=store or _Store(),
            export_repo=exports,
            import_repo=imports,  # type: ignore[arg-type]
            tenant_repo=tenants,  # type: ignore[arg-type]
            membership_repo=memberships,  # type: ignore[arg-type]
            user_repo=_Users(LEAD, GROWER, STRANGER, ADMIN, ADMIN_B),  # type: ignore[arg-type]
            tenant_service=tenant_service,  # type: ignore[arg-type]
            storage=storage,  # type: ignore[arg-type]
            step_up_verifier=step_up,  # type: ignore[arg-type]
            security_audit=audit,  # type: ignore[arg-type]
            entitlements=entitlements,  # type: ignore[arg-type]
            email_service=mail,
            exports_per_day=3,
            dispatch_export=dispatched.append,
            clock=lambda: clock.now,
            **extra,
        )

    return SimpleNamespace(
        build=build,
        exports=exports,
        step_up=step_up,
        storage=storage,
        audit=audit,
        mail=mail,
        dispatched=dispatched,
        clock=clock,
        entitlements=entitlements,
        imports=imports,
        tenant_service=tenant_service,
        tenants=tenants,
    )


def _request(service: TenantExportService, user: User = LEAD, *, slug: str = "garden", api_key: bool = False, **kw):
    return service.request_export(
        requester=user,
        authenticated_with_api_key=api_key,
        origin="tenant_management",
        factors=StepUpFactors(password=kw.pop("password", "right")),
        client_ip=None,
        slug=slug,
        **kw,
    )


class TestWhoMayExport:
    def test_lead_with_management_and_step_up_is_accepted(self, world) -> None:
        created = _request(world.build())

        assert created.status == "pending" and created.tenant_key == "t-1"
        assert world.step_up.calls == [{"user": "u-lead", "action": "tenant_export", "target": "t-1"}]
        assert world.dispatched == [created.key]
        # AK-36 — audited and every management holder mailed.
        assert world.audit.rows[0]["action"] == SecurityAuditAction.TENANT_EXPORT_REQUESTED
        assert world.audit.rows[0]["tenant_key"] == "t-1"
        assert sorted(world.mail.sent) == ["grower@example.com", "lead@example.com"]

    def test_without_step_up_nothing_is_recorded(self, world) -> None:
        with pytest.raises(UnauthorizedError):
            _request(world.build(), password=None)
        assert world.exports.rows == {}

    def test_an_api_key_is_refused_before_the_step_up(self, world) -> None:
        with pytest.raises(ForbiddenError):
            _request(world.build(), api_key=True)
        assert world.step_up.calls == []
        assert world.exports.rows == {}

    def test_a_service_account_is_refused(self, world) -> None:
        with pytest.raises(ForbiddenError):
            _request(world.build(), ROBOT)
        assert world.exports.rows == {}

    @pytest.mark.parametrize(
        ("user", "slug"), [(GROWER, "garden"), (STRANGER, "garden"), (LEAD, "other"), (LEAD, "nope")]
    )
    def test_non_lead_foreign_tenant_and_unknown_slug_are_one_answer(self, world, user, slug) -> None:
        with pytest.raises(ForbiddenError) as refused:
            _request(world.build(), user, slug=slug)
        assert refused.value.message == "Exporting a tenant requires the lead role and the management scope."
        assert world.step_up.calls == []

    def test_pending_deletion_is_exportable_suspended_is_not_for_the_management(self, world) -> None:
        assert _request(world.build(), slug="leaving").tenant_key == "t-pend"
        with pytest.raises(ForbiddenError):
            _request(world.build(), slug="paused")

    def test_a_platform_admin_exports_a_suspended_tenant(self, world) -> None:
        created = world.build().request_export(
            requester=ADMIN,
            authenticated_with_api_key=False,
            origin="platform_admin",
            factors=StepUpFactors(password="right"),
            client_ip=None,
            tenant_key="t-sus",
        )
        assert created.origin == "platform_admin"

    def test_a_member_is_no_platform_admin(self, world) -> None:
        with pytest.raises(ForbiddenError):
            world.build().request_export(
                requester=LEAD,
                authenticated_with_api_key=False,
                origin="platform_admin",
                factors=StepUpFactors(password="right"),
                client_ip=None,
                tenant_key="t-1",
            )


class TestHowOften:
    def test_a_second_export_while_one_runs_is_409(self, world) -> None:
        service = world.build()
        _request(service)
        with pytest.raises(ExportAlreadyRunningError):
            _request(service)

    def test_the_fourth_request_in_24_hours_is_429_failed_ones_count(self, world) -> None:
        service = world.build()
        for _ in range(3):
            created = _request(service)
            world.exports.update_fields(created.key or "", {"status": "failed"})
        with pytest.raises(RateLimitError):
            _request(service)
        world.clock.now = NOW + timedelta(hours=25)
        assert _request(service).status == "pending"


class TestTheRun:
    def test_the_archive_is_stored_and_served_until_it_expires(self, world) -> None:
        service = world.build()
        created = _request(service)

        done = run_async(service.run_export(created.key or ""))

        assert done is not None and done.status == "completed"
        assert done.storage_key == f"t/t-1/tenant_export/{created.key}.zip"
        assert done.counts["collections/sites.jsonl"] == 2
        assert done.expires_at == NOW + timedelta(hours=72)
        assert service.prepare_download(
            created.key or "",
            authenticated_with_api_key=False,
            requester=LEAD,
            origin="tenant_management",
            slug="garden",
        )
        with pytest.raises(ForbiddenError):  # a member without lead + management
            service.prepare_download(
                created.key or "",
                authenticated_with_api_key=False,
                requester=GROWER,
                origin="tenant_management",
                slug="garden",
            )
        with pytest.raises(NotFoundError):  # a platform admin who did not request it
            service.prepare_download(
                created.key or "",
                authenticated_with_api_key=False,
                requester=ADMIN,
                origin="platform_admin",
                tenant_key="t-1",
            )

        world.clock.now = NOW + timedelta(hours=73)
        with pytest.raises(NotFoundError):  # AK-35
            service.prepare_download(
                created.key or "",
                authenticated_with_api_key=False,
                requester=LEAD,
                origin="tenant_management",
                slug="garden",
            )
        result = run_async(service.expire())
        assert result["expired"] == 1
        assert world.storage.objects == {}
        assert world.exports.rows[created.key or ""].status == "expired"

    def test_an_archive_past_the_quota_plus_ten_percent_fails_too_large(self, world) -> None:
        world.entitlements.storage_mb = 1  # 1.1 MB allowed
        service = world.build(_Store(payload=1024 * 1024))  # random hex: ~1 MB per row after deflate
        created = _request(service)

        done = run_async(service.run_export(created.key or ""))

        assert done is not None and done.status == "failed" and done.failure_reason == "too_large"
        assert world.storage.objects == {}  # no partial archive
        # AK-44 — the failed request still counts for the daily limit.
        assert world.exports.count_requested_since(tenant_key="t-1", since=NOW - timedelta(hours=1)) == 1

    def test_a_stale_run_is_ended_so_the_tenant_is_not_blocked(self, world) -> None:
        service = world.build()
        created = _request(service)
        world.clock.now = NOW + timedelta(hours=7)

        run_async(service.expire())

        assert world.exports.rows[created.key or ""].status == "failed"
        assert _request(service).status == "pending"


class TestImportRefusals:
    def test_only_a_platform_admin_imports(self, world) -> None:
        with pytest.raises(ForbiddenError):
            world.build().request_import(
                io.BytesIO(b"not a zip"),
                size_bytes=9,
                requester=LEAD,
                authenticated_with_api_key=False,
                factors=StepUpFactors(password="right"),
                client_ip=None,
            )

    def test_an_upload_that_is_no_archive_is_accepted_and_fails_in_the_run(self, world) -> None:
        """REQ-056 §8.4 v1.9 — the request does not open the archive; the run refuses it."""
        service = world.build()
        accepted = service.request_import(
            io.BytesIO(b"not a zip"),
            size_bytes=9,
            requester=ADMIN,
            authenticated_with_api_key=False,
            factors=StepUpFactors(password="right"),
            client_ip=None,
        ).request
        assert world.step_up.calls[0]["action"] == "tenant_import"
        assert (accepted.status, accepted.verified) == ("pending", None)

        failed = run_async(service.run_import(accepted.key or ""))

        assert failed is not None and (failed.status, failed.failure_reason) == ("failed", "IMPORT_FORMAT_UNSUPPORTED")


# ── PR #2267 security review ─────────────────────────────────────────

SIGNING_KEY = b"k" * 32


def _archive_bytes(
    *,
    signing_key: bytes | None = SIGNING_KEY,
    members: list[dict[str, Any]] | None = None,
    attachments: list[dict[str, Any]] | None = None,
    objects: dict[str, bytes] | None = None,
    plants: list[dict[str, Any]] | None = None,
    locations: list[dict[str, Any]] | None = None,
    tenant: dict[str, Any] | None = None,
    site: dict[str, Any] | None = None,
    collections: dict[str, list[dict[str, Any]]] | None = None,
    readings: list[Any] | None = None,
    catalogue: list[dict[str, Any]] | None = None,
) -> bytes:
    from app.domain.engines.tenant_export_engine import (
        READINGS_COLUMNS,
        READINGS_NAME,
        TenantArchiveWriter,
        readings_csv_rows,
    )

    buffer = io.BytesIO()
    writer = TenantArchiveWriter(buffer, max_bytes=None)
    writer.write_json(
        "tenant.json", tenant if tenant is not None else {"name": "Garden", "slug": "garden", "settings": {}}
    )
    writer.write_lines(
        "collections/sites.jsonl", [[{"_key": "s1", "tenant_key": "t-src", "name": "Garden", **(site or {})}]]
    )
    if attachments:
        writer.write_lines("collections/attachments.jsonl", [attachments])
    if plants:
        writer.write_lines("collections/plant_instances.jsonl", [plants])
    if locations:
        writer.write_lines("collections/locations.jsonl", [locations])
    for name, rows in (collections or {}).items():
        writer.write_lines(f"collections/{name}.jsonl", [rows])
    # The installation that wrote the archive had every row of the test catalogue.
    writer.write_lines("catalogue.jsonl", [lines(shared_rows()) if catalogue is None else catalogue])
    writer.write_lines(
        "members.jsonl",
        [
            members
            or [{"user_key": "old-lead", "role": "lead", "admin_scopes": ["management"], "joined_at": "2026-01-01"}]
        ],
    )
    if readings:
        writer.write_csv(READINGS_NAME, READINGS_COLUMNS, [readings_csv_rows(readings)])
    for path, data in (objects or {}).items():
        writer.write_object(path, data)
    writer.finish({"format": "kamerplanter-tenant-export/2", "source_tenant_key": "t-src"}, signing_key=signing_key)
    return buffer.getvalue()


def _upload(service: TenantExportService, data: bytes, *, requester: User = ADMIN, password: str | None = "right"):
    """The upload (F-17: the pre-check's start, no mapping, no plan) — the stored record."""
    return service.request_import(
        io.BytesIO(data),
        size_bytes=len(data),
        requester=requester,
        authenticated_with_api_key=False,
        factors=StepUpFactors(password=password),
        client_ip=None,
    ).request


def _prechecked(service: TenantExportService, data: bytes, **kw: Any) -> TenantImportRequest:
    """Upload *data* and run the worker's pre-check; the record it ended with (``awaiting_start`` or ``failed``)."""
    uploaded = _upload(service, data, **kw)
    checked = run_async(service.run_import(uploaded.key or ""))
    assert checked is not None
    return checked


def _start(
    service: TenantExportService,
    import_key: str,
    mapping: dict[str, Any] | None = None,
    *,
    plan_key: str | None = None,
    requester: User = ADMIN,
) -> TenantImportRequest:
    return service.start_tenant_import(
        import_key,
        requester=requester,
        authenticated_with_api_key=False,
        member_mapping=mapping if mapping is not None else {},
        plan_key=plan_key,
    ).request


def _import(service: TenantExportService, data: bytes, mapping: dict[str, Any] | None = None, **kw: Any):
    """Upload, pre-check and start *data* — the record queued for its run (the start's refusals propagate)."""
    plan_key = kw.pop("plan_key", None)
    checked = _prechecked(service, data, **kw)
    assert checked.status == "awaiting_start", checked.failure_entries
    return _start(service, checked.key or "", mapping, plan_key=plan_key)


def _run(service: TenantExportService, data: bytes, mapping: dict[str, Any] | None = None, **kw: Any):
    """Upload *data*, pre-check it and — when it waits for its start — start and run it as the worker does.

    The record the last step ended with: ``failed`` from the pre-check, else what the run left.
    """
    plan_key = kw.pop("plan_key", None)
    checked = _prechecked(service, data, **kw)
    if checked.status != "awaiting_start":
        return checked
    started = _start(service, checked.key or "", mapping, plan_key=plan_key)
    finished = run_async(service.run_import(started.key or ""))
    assert finished is not None
    return finished


def _erase_from_the_import_record(world: Any, import_key: str, user_key: str) -> None:
    """Apply the declared erasure rules of ``tenant_import_requests`` to one record, as the executor's AQL does (#3229).

    The rules come from :attr:`ErasureEngine.ANONYMIZE_COLLECTIONS` — none is written here; the AQL itself is measured
    against a server in ``tests/integration/test_erasure_inventory_special_cases.py``.
    """
    from app.domain.engines.erasure_engine import ErasureEngine

    stored = world.imports.rows[import_key].model_dump(mode="json", by_alias=True)
    for rule in ErasureEngine.ANONYMIZE_COLLECTIONS:
        if rule.collection != "tenant_import_requests":
            continue
        head, _, field = rule.user_field.partition(".")
        if rule.in_list and not field:
            stored[head] = [rule.anonymized_value if entry == user_key else entry for entry in stored[head]]
        elif rule.in_list:
            for entry in stored[head]:
                if entry.get(field) == user_key:
                    entry.update({field: rule.anonymized_value, **dict.fromkeys(rule.clear_fields, "")})
        elif stored.get(head) == user_key:
            stored.update({head: rule.anonymized_value, **dict.fromkeys(rule.clear_fields, "")})
    world.imports.update_fields(import_key, {k: v for k, v in stored.items() if k != "_key"})


async def _imported(archive: Any, **_: Any) -> Any:
    """``import_archive`` that writes nothing: for tests about the verification, not the writing."""
    from app.domain.models.tenant_export import TenantImportOutcome

    return TenantImportOutcome(tenant_key="t-new")


class TestTheArchiveIsAuthenticated:
    """SEC-003 — checksums detect corruption; only this installation's signature makes an archive verified."""

    def test_an_archive_this_installation_signed_is_verified(self, world) -> None:
        service = world.build(signing_key=SIGNING_KEY)
        accepted = _upload(service, _archive_bytes())
        assert accepted.verified is None  # REQ-056 §8.4 v1.9: the request does not read the archive

        run_async(service.run_import(accepted.key or ""))  # F-17: the pre-check reads it

        assert world.imports.rows[accepted.key or ""].verified is True

    @pytest.mark.parametrize("signed_with", [None, b"another-installation-key-xxxxxxxx"])
    def test_an_unsigned_or_foreign_archive_is_imported_unverified(self, world, signed_with) -> None:
        finished = _run(world.build(signing_key=SIGNING_KEY), _archive_bytes(signing_key=signed_with))
        assert finished.verified is False
        assert world.tenant_service.founded  # unverified is no refusal: the run went on to found the tenant

    def test_the_role_is_the_one_the_admin_confirms_not_the_archives(self, world) -> None:
        mapping = {"old-lead": {"email": "lead@example.com", "role": "viewer", "admin_scopes": []}}
        created = _import(world.build(signing_key=SIGNING_KEY), _archive_bytes(), mapping)
        grant = created.grants_by_archive_key()["old-lead"]
        assert (grant.account_key, grant.role, grant.admin_scopes) == ("u-lead", TenantRole.VIEWER, [])

    def test_a_mapping_without_a_valid_role_is_refused(self, world) -> None:
        with pytest.raises(TenantImportRefusedError) as refused:
            _import(world.build(), _archive_bytes(), {"old-lead": {"email": "lead@example.com", "role": "owner"}})
        assert refused.value.error_code == "IMPORT_MEMBER_NOT_FOUND"


class _CatalogueStore(_Store):
    """A target whose catalogue holds exactly ``rows`` (``"<collection>/<key>"``); records every catalogue read."""

    def __init__(self, *rows: str) -> None:
        super().__init__()
        self.rows = set(rows)
        self.asked: list[str] = []

    def shared_catalogue_rows(
        self, collection: str, fields: list[str], *, any_row: bool = False
    ) -> list[dict[str, Any]]:
        self.asked.append(collection)
        return _rows_of(self.rows, collection)


_SEQUENCE_ENTRY = ("species/sp-known", "phase_sequences/seq", "phase_definitions/pd", "phase_sequence_entries/pse-1")


class TestAPlantsPhaseMayBeASequenceEntry:
    """A new plant's ``current_phase_key`` is a ``phase_sequence_entries`` key when its species has a sequence.

    ``PlantInstanceService._resolve_initial_phase_key`` prefers the species' phase sequence and returns the key
    of its first entry. The reference table named only ``growth_phases`` and ``phase_definitions`` for the field,
    so the read-back of every such garden failed with ``IMPORT_MISSING_CATALOG_ENTRIES`` (``growth_phases/<key>``).
    """

    def test_a_phase_the_target_has_as_a_sequence_entry_is_not_missing(self, world, monkeypatch) -> None:
        store = _CatalogueStore(*_SEQUENCE_ENTRY)
        service = world.build(store=store)
        monkeypatch.setattr(service, "import_archive", _imported)

        finished = _run(service, _archive_bytes(plants=[_plant_row("p1", current_phase_key="pse-1")]))

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)

    def test_a_history_row_of_such_a_phase_is_not_missing_either(self, world, monkeypatch) -> None:
        """``phase_histories.phase_key`` holds the same key the transition wrote to the plant."""
        store = _CatalogueStore(*_SEQUENCE_ENTRY)
        service = world.build(store=store)
        monkeypatch.setattr(service, "import_archive", _imported)
        history = {
            "_key": "h1",
            "tenant_key": "t-src",
            "plant_instance_key": "p1",
            "phase_key": "pse-1",
            "phase_name": "seedling",
            "entered_at": "2026-03-01T00:00:00Z",
        }

        finished = _run(service, _archive_bytes(plants=[_plant_row("p1")], collections={"phase_histories": [history]}))

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)

    def test_a_phase_no_catalogue_has_still_refuses(self, world) -> None:
        store = _CatalogueStore("species/sp-known")
        finished = _run(world.build(store=store), _archive_bytes(plants=[_plant_row("p1", current_phase_key="gone")]))

        assert finished.failure_reason == "IMPORT_MISSING_CATALOG_ENTRIES"
        assert finished.failure_entries == ["phase_sequence_entries/gone"]


class TestProvenanceReferencesNeverRefuse:
    """#2528: a bed's missing template or substrate does not refuse the archive; a missing species still does."""

    _BED = {
        "_key": "l1",
        "site_key": "s1",
        "name": "Bed",
        "area_m2": 2.0,
        "template_key": "tpl-gone",
        "soil_profile": {"substrate_key": "sub-gone"},
    }

    def test_a_missing_provenance_key_does_not_refuse_the_verification(self, world, monkeypatch) -> None:
        store = _CatalogueStore()
        service = world.build(store=store)
        listed: list[Any] = []
        real = service._catalogue_rows

        def recording(archive: Any, needs: Any) -> Any:
            found, refusals = real(archive, needs)
            listed.append(refusals)
            return found, refusals

        monkeypatch.setattr(service, "_catalogue_rows", recording)
        monkeypatch.setattr(service, "import_archive", _imported)

        rows = shared_rows()
        rows["bed_templates"]["tpl-gone"] = {"_key": "tpl-gone"}
        rows["substrates"]["sub-gone"] = {"_key": "sub-gone", "type": "soil", "brand": "", "name_de": "Gone"}

        finished = _run(service, _archive_bytes(locations=[self._BED], catalogue=lines(rows)))

        assert finished.status == "completed", finished.failure_entries
        # F-17: the pre-check and the started run each verify the archive once.
        assert listed == [[], []], "the verification must not list a provenance key as missing"
        # F-32 review SCR-001: the document check validates the row as written, so the verification looks the
        # provenance keys up too (in the same one pass, D7) - a key the target has must not be cleared there.
        assert set(store.asked) >= {"bed_templates", "substrates"}

    def test_each_catalogue_check_reads_the_archive_once(self, world, monkeypatch) -> None:
        """D7: ``_catalogue_rows`` gets the ``(refusing, optional)`` pair of one ``_catalogue_needs`` pass."""
        from app.domain.engines.tenant_import_engine import TenantImportEngine

        calls = {"needs": 0, "rows": 0}
        real_needs = TenantImportEngine._catalogue_needs
        real_rows = TenantExportService._catalogue_rows

        def needs(self: Any) -> Any:
            calls["needs"] += 1
            return real_needs(self)

        def rows(self: Any, *args: Any, **kwargs: Any) -> Any:
            calls["rows"] += 1
            return real_rows(self, *args, **kwargs)

        monkeypatch.setattr(TenantImportEngine, "_catalogue_needs", needs)
        monkeypatch.setattr(TenantExportService, "_catalogue_rows", rows)
        service = world.build()

        _prechecked(service, _archive_bytes(locations=[self._BED]))  # one verification

        assert calls == {"needs": 1, "rows": 1}

    def test_a_missing_species_key_still_refuses(self, world) -> None:
        data = _archive_bytes(locations=[self._BED], plants=[_plant_row("p1", species_key="sp-gone")])
        finished = _run(world.build(), data)
        assert finished.failure_reason == "IMPORT_MISSING_CATALOG_ENTRIES"
        assert finished.failure_entries == finished.missing_catalog_entries == ["species/sp-gone"]

    def test_a_provenance_key_is_still_resolved_against_the_target(self, world) -> None:
        """Skipping the lookup would leave an existing system template out of the result and clear a valid key."""
        from app.domain.engines.tenant_export_engine import read_tenant_archive
        from app.domain.engines.tenant_import_engine import TenantImportEngine

        store = _CatalogueStore("bed_templates/sys_bed_2x1")
        bed = {**self._BED, "template_key": "sys_bed_2x1"}
        rows = shared_rows()
        rows["substrates"]["sub-gone"] = {"_key": "sub-gone", "type": "soil", "brand": "", "name_de": "Gone"}
        archive = read_tenant_archive(io.BytesIO(_archive_bytes(locations=[bed], catalogue=lines(rows))))
        engine = TenantImportEngine(archive, target_tenant_key="t-new", member_accounts={})

        found, refusals = world.build(store=store)._catalogue_rows(archive, engine.catalogue_needs())

        assert found == {"bed_templates/sys_bed_2x1": "sys_bed_2x1"} and refusals == []
        assert set(store.asked) == {"bed_templates", "substrates"}


class TestTheStepUpComesFirstAndNamesTheArchive:
    """SEC-008/SEC-009 — no byte of an upload is parsed before the step-up, which is bound to its hash."""

    def test_the_target_is_the_uploads_hash(self, world) -> None:
        import hashlib

        data = _archive_bytes()
        _upload(world.build(), data)
        assert world.step_up.calls[-1]["target"] == "archive:" + hashlib.sha256(data).hexdigest()[:32]

    def test_a_failed_step_up_answers_before_the_upload_is_parsed(self, world) -> None:
        with pytest.raises(UnauthorizedError):
            _upload(world.build(), b"not a zip at all", password="wrong")


class TestImportedObjectsAreChecked:
    """SEC-010 — every object belongs to an attachment of the archive with a type the target accepts."""

    def _attachment(self, mime: str) -> dict[str, Any]:
        return _attachment_row("a1", storage_key="t/t-src/plant/2026/10/a1.bin", mime_type=mime)

    def test_an_svg_is_refused_even_when_the_whitelist_has_it(self, world) -> None:
        service = world.build(allowed_mime_types=lambda category: ["image/jpeg", "image/svg+xml"])
        data = _archive_bytes(
            attachments=[self._attachment("image/svg+xml")], objects={"plant/2026/10/a1.bin": b"<svg/>"}
        )
        finished = _run(service, data)
        assert finished.failure_reason == "IMPORT_FORMAT_UNSUPPORTED"
        assert finished.failure_entries == ["attachments/a1: image/svg+xml"]  # the stated type, never the content
        assert not world.tenant_service.founded

    def test_an_object_no_attachment_names_is_refused(self, world) -> None:
        data = _archive_bytes(objects={"plant/2026/10/stray.bin": b"x"})
        finished = _run(world.build(allowed_mime_types=lambda category: ["image/jpeg"]), data)
        assert finished.failure_reason == "IMPORT_FORMAT_UNSUPPORTED"
        assert finished.failure_entries == ["objects/plant/2026/10/stray.bin: no attachment of the archive names it"]


class TestDownloadsArePeopleAndAudited:
    """SEC-006 — listing and downloading an archive is never done with an API key, and every download is audited."""

    def test_an_api_key_cannot_list_or_download(self, world) -> None:
        service = world.build()
        created = _request(service)
        run_async(service.run_export(created.key or ""))
        with pytest.raises(ForbiddenError):
            service.list_exports(
                requester=LEAD,
                authenticated_with_api_key=True,
                origin="tenant_management",
                slug="garden",
                offset=0,
                limit=10,
            )
        with pytest.raises(ForbiddenError):
            service.prepare_download(
                created.key or "",
                requester=LEAD,
                authenticated_with_api_key=True,
                origin="tenant_management",
                slug="garden",
            )

    def test_a_download_is_audited(self, world) -> None:
        service = world.build()
        created = _request(service)
        run_async(service.run_export(created.key or ""))
        service.prepare_download(
            created.key or "",
            requester=LEAD,
            authenticated_with_api_key=False,
            origin="tenant_management",
            slug="garden",
        )
        assert world.audit.rows[-1]["action"] == SecurityAuditAction.TENANT_EXPORT_DOWNLOADED
        assert world.audit.rows[-1]["tenant_key"] == "t-1"


class TestADeadImportIsSwept:
    """SEC-007 — an import whose run died leaves no half tenant and no upload behind."""

    def test_the_sweep_erases_the_half_tenant_and_the_upload(self, world) -> None:
        world.storage.objects["tenant-imports/imp-x.zip"] = b"zip"
        world.imports.rows["imp-x"] = TenantImportRequest.model_validate(
            {
                "_key": "imp-x",
                "requested_by_user_key": "u-admin",
                "status": "running",
                "source_format": "kamerplanter-tenant-export/2",
                "target_tenant_key": "t-half",
                "upload_storage_key": "tenant-imports/imp-x.zip",
                "requested_at": NOW,
                "updated_at": NOW,
            }
        )
        world.clock.now = NOW + timedelta(hours=7)

        result = run_async(world.build().expire())

        assert result["abandoned_imports"] == 1
        assert world.tenant_service.erased == ["t-half"]
        assert "tenant-imports/imp-x.zip" not in world.storage.objects
        assert world.imports.rows["imp-x"].status == "failed"
        assert world.imports.rows["imp-x"].failure_reason == "IMPORT_ABANDONED"


# ── PR #2267 security review, round 2 ────────────────────────────────


def _archive_with_sites_part(data: bytes, *, compression: int) -> bytes:
    """A well-formed, unsigned archive whose ``collections/sites.jsonl`` is *data* (true hashes in the manifest)."""
    import hashlib
    import json
    import zipfile

    tenant = json.dumps({"name": "Garden", "slug": "garden"}).encode()
    files = {
        "tenant.json": {"rows": 1, "sha256": hashlib.sha256(tenant).hexdigest()},
        "collections/sites.jsonl": {"rows": 0, "sha256": hashlib.sha256(data).hexdigest()},
    }
    manifest = json.dumps({"format": "kamerplanter-tenant-export/2", "source_tenant_key": "t-src", "files": files})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        out.writestr("manifest.json", manifest, compress_type=zipfile.ZIP_DEFLATED)
        out.writestr("tenant.json", tenant, compress_type=zipfile.ZIP_DEFLATED)
        out.writestr("collections/sites.jsonl", data, compress_type=compression)
    return buffer.getvalue()


@pytest.fixture
def no_row_is_parsed(monkeypatch):
    """Fails the test the moment a row of a collection part reaches the JSON parser."""
    import app.domain.engines.tenant_export_engine as engine

    real = engine._loads

    def guarded(data: bytes, part: str, *rest: Any):
        if part.startswith("collections/"):
            raise AssertionError(f"a row was parsed before the archive was bounded: {part}")
        return real(data, part, *rest)

    monkeypatch.setattr(engine, "_loads", guarded)


class TestADecompressionBombIsRefusedBeforeItIsParsed:
    """SEC-R2-01 — the upload is small; what it unpacks to is bounded before a row is parsed."""

    def test_25_mib_of_empty_objects_deflated_is_refused_by_its_ratio(self, world, no_row_is_parsed) -> None:
        bomb = _archive_with_sites_part(b"{}\n" * (25 * 1024 * 1024 // 3), compression=8)  # ZIP_DEFLATED
        assert len(bomb) < 200 * 1024  # what the admin uploads: well under every upload limit

        finished = _run(world.build(), bomb)

        assert finished.failure_reason == "IMPORT_FORMAT_UNSUPPORTED"
        assert "compression ratio" in finished.failure_entries[0]
        assert not world.tenant_service.founded

    def test_a_part_of_too_many_rows_is_refused_before_it_is_split(self, world, no_row_is_parsed) -> None:
        # Stored, not deflated: no ratio to catch, under 1 MiB, and still 300 001 dicts once parsed.
        flood = _archive_with_sites_part(b"{}\n" * 300_001, compression=0)  # ZIP_STORED

        finished = _run(world.build(), flood)

        assert finished.failure_reason == "IMPORT_FORMAT_UNSUPPORTED"
        assert "more than 250000 rows" in finished.failure_entries[0]


class TestTheSmallerRoundTwoFindings:
    def test_a_stale_export_takes_its_stored_archive_with_it(self, world) -> None:
        """I4 — a run that died after storing the archive leaves no object behind the failed request."""
        service = world.build()
        created = _request(service)
        stale = world.exports.update_fields(created.key or "", {"status": "running", "updated_at": NOW})
        assert stale is not None
        world.storage.objects[service.storage_key_of(stale)] = b"PK partial"
        world.clock.now = NOW + timedelta(hours=7)

        run_async(service.expire())

        assert service.storage_key_of(stale) not in world.storage.objects
        assert world.exports.rows[created.key or ""].status == "failed"

    def test_the_import_state_is_never_read_with_an_api_key(self, world) -> None:
        """I6 — like every other route of the export and import, the import's state is for a person."""
        created = _upload(world.build(), _archive_bytes())
        with pytest.raises(ForbiddenError):
            world.build().get_import(created.key or "", requester=ADMIN, authenticated_with_api_key=True)
        assert world.build().get_import(created.key or "", requester=ADMIN).request.key == created.key

    def test_a_deactivated_account_is_no_member_to_map(self, world) -> None:
        """I8 — the mapping refuses an account that can no longer sign in."""
        inactive = LEAD.model_copy(update={"is_active": False})
        service = world.build()
        service._users = _Users(inactive, ADMIN)
        with pytest.raises(TenantImportRefusedError) as refused:
            _import(service, _archive_bytes(), {"old-lead": {"email": "lead@example.com", "role": "lead"}})
        assert refused.value.error_code == "IMPORT_MEMBER_NOT_FOUND"

    def test_a_refused_import_is_audited_with_the_archives_hash(self, world) -> None:
        """I9 — who tried which archive, and why it was refused."""
        import hashlib

        data = _archive_bytes()
        with pytest.raises(TenantImportRefusedError):
            _import(world.build(), data, {"old-lead": {"email": "nobody@example.com", "role": "lead"}})
        row = world.audit.rows[-1]
        assert row["action"] == SecurityAuditAction.TENANT_IMPORT_REQUESTED
        assert row["outcome"] == "refused:IMPORT_MEMBER_NOT_FOUND"
        assert row["archive_sha256"] == hashlib.sha256(data).hexdigest()

    def test_a_half_tenant_the_sweep_cannot_erase_yet_keeps_its_request(self, world) -> None:
        """SEC-R2-03 — ending the request before its tenant is gone would leave rows no sweep finds."""
        world.tenants.by_key["t-half"] = Tenant(
            _key="t-half", name="Half", slug="half", owner_user_key="u-admin", status=TenantStatus.IMPORTING
        )
        world.tenant_service.erasable = False  # e.g. the tenant erasure is not configured on this replica
        world.imports.rows["imp-y"] = TenantImportRequest.model_validate(
            {
                "_key": "imp-y",
                "requested_by_user_key": "u-admin",
                "status": "cleanup_pending",
                "failure_reason": "IMPORT_FAILED",
                "source_format": "kamerplanter-tenant-export/2",
                "target_tenant_key": "t-half",
                "requested_at": NOW,
                "updated_at": NOW,
            }
        )

        result = run_async(world.build().expire())

        assert result["abandoned_imports"] == 0
        kept = world.imports.rows["imp-y"]
        assert (kept.status, kept.target_tenant_key) == ("cleanup_pending", "t-half")

        world.tenant_service.erasable = True
        del world.tenants.by_key["t-half"]  # what the erasure does to the tenant
        run_async(world.build().expire())
        ended = world.imports.rows["imp-y"]
        assert (ended.status, ended.target_tenant_key, ended.failure_reason) == ("failed", None, "IMPORT_FAILED")


class TestOneLongLineIsNotOneCheapRow:
    """R3-02 — the row bound counts lines; the bytes of a line and the values of the archive are bounded too."""

    def test_a_25_mib_line_is_refused_before_it_is_parsed(self, world, no_row_is_parsed) -> None:
        line = b'{"_key":"x","tenant_key":"t-src","a":[' + b"{}," * (25 * 1024 * 1024 // 3) + b"{}]}\n"
        data = _archive_with_sites_part(line, compression=0)  # ZIP_STORED: no ratio to catch it

        finished = _run(world.build(), data)

        assert "longer than 1048576 bytes" in finished.failure_entries[0]

    def test_the_values_of_all_lines_together_are_bounded(self, world, monkeypatch) -> None:
        import json

        import app.domain.engines.tenant_export_engine as engine

        monkeypatch.setattr(engine, "MAX_JSON_NODES", 1000)
        rows = b"".join(
            json.dumps({"_key": f"s{i}", "tenant_key": "t-src", "a": list(range(100))}).encode() + b"\n"
            for i in range(20)
        )

        finished = _run(world.build(), _archive_with_sites_part(rows, compression=0))

        assert "too many JSON values" in finished.failure_entries[0]


# ── REQ-056 §8.4 step 6 (AK-46): the target plan's quotas before anything is written ──

MIB = 1024 * 1024
JPEG = "image/jpeg"


def _quota_service(world, **limits: int | None) -> tuple[TenantExportService, InMemoryPlanRepository]:
    """The export service on the real ``EntitlementService``; the plan ``small`` carries *limits*."""
    plans = InMemoryPlanRepository([standard_plan(), Plan(_key="small", name="Small", limits=PlanLimits(**limits))])
    service = world.build(allowed_mime_types=lambda category: [JPEG])
    service._entitlements = EntitlementService(
        plan_repo=plans,
        tenant_repo=None,
        # The instance settings of the default plan: room for everything the archives below hold.
        instance_overrides={
            EntitlementDimension.MEMBERS: 50,
            EntitlementDimension.STORAGE_MB: 100,
            EntitlementDimension.PHOTOS_PER_INSTANCE: 50,
        },
    )
    return service, plans


def _photo(key: str, *, data: bytes | None = None, byte_size: int = 10, storage: str | None = None) -> dict[str, Any]:
    return _attachment_row(
        key, storage_key=f"t/t-src/plant/2026/10/{storage or key}.jpg", mime_type=JPEG, byte_size=byte_size
    )


def _plant(key: str, photos: list[str]) -> dict[str, Any]:
    return _plant_row(key, photo_refs=photos, cover_photo_ref=photos[0] if photos else None)


#: The archive's member confirmed lead + management: the owner is the mapped account, not the acting admin.
OWNER_MAPPING = {"old-lead": {"email": "lead@example.com", "role": "lead", "admin_scopes": ["management"]}}
#: The same member as a viewer: the acting admin becomes the owner as well — two accounts.
VIEWER_MAPPING = {"old-lead": {"email": "lead@example.com", "role": "viewer", "admin_scopes": []}}


class TestTheTargetPlansQuotasAreCheckedBeforeTheWrite:
    """The new tenant does not exist yet; the archive is held against the plan the import founds it on.

    Since REQ-056 v1.9 (#3140) only the run checks them — the request does not read the archive. A refusal
    ends the run ``failed`` with the dimension's code before the founding; an admitted archive reaches it.
    """

    def _refused(self, world, service: TenantExportService, data: bytes, mapping: dict[str, Any], code: str) -> Any:
        finished = _run(service, data, mapping, plan_key="small")
        # Nothing is founded or written; the failure is audited with the dimension's code. F-17 acceptance-6: the
        # stored upload is kept and the record waits for its start again.
        assert (finished.status, finished.failure_reason, finished.target_tenant_key) == ("awaiting_start", code, None)
        assert world.tenant_service.founded == []
        assert finished.upload_storage_key in world.storage.objects
        assert world.audit.rows[-1]["outcome"] == f"failed:{code}"
        return finished

    def _admitted(self, world, service: TenantExportService, data: bytes, mapping: dict[str, Any]) -> None:
        finished = _run(service, data, mapping, plan_key="small")
        assert finished.plan_key == "small"
        assert len(world.tenant_service.founded) == 1, finished.failure_reason  # the quotas let it reach the founding

    def test_more_accounts_than_the_plan_admits_are_refused_with_member_limit_reached(self, world) -> None:
        """F-17 acceptance-6 — settled by mapping and plan alone: the start refuses it, the record stays startable."""
        import hashlib

        from app.common.exceptions import MemberLimitReachedError

        service, _ = _quota_service(world, members=1)
        data = _archive_bytes()
        checked = _prechecked(service, data)

        with pytest.raises(MemberLimitReachedError):
            _start(service, checked.key or "", VIEWER_MAPPING, plan_key="small")

        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.member_grants, kept.started_by_user_key) == ("awaiting_start", [], None)
        assert world.tenant_service.founded == []
        row = world.audit.rows[-1]
        assert (row["outcome"], row["archive_sha256"]) == (
            "refused:MEMBER_LIMIT_REACHED",
            hashlib.sha256(data).hexdigest(),
        )

    def test_the_owner_from_the_archive_is_one_account_the_plan_admits(self, world) -> None:
        service, _ = _quota_service(world, members=1)

        self._admitted(world, service, _archive_bytes(), OWNER_MAPPING)

    def test_more_bytes_than_the_plan_holds_are_refused_with_storage_quota_exceeded(self, world) -> None:
        # The archive claims 10 bytes; the object it carries is what the quota counts (I7).
        data = _archive_bytes(attachments=[_photo("a1")], objects={"plant/2026/10/a1.jpg": os.urandom(MIB + 1)})
        service, _ = _quota_service(world, storage_mb=1)

        self._refused(world, service, data, {}, "STORAGE_QUOTA_EXCEEDED")

    def test_exactly_the_plans_bytes_are_admitted_and_shared_bytes_are_charged_once(self, world) -> None:
        # Two records on one deduplicated object (#1770) are one charge, as the storage quota counts them.
        rows = [_photo("a1"), _photo("a2", storage="a1")]
        data = _archive_bytes(attachments=rows, objects={"plant/2026/10/a1.jpg": os.urandom(MIB)})
        service, _ = _quota_service(world, storage_mb=1)

        self._admitted(world, service, data, {})

    def test_a_record_without_its_object_is_charged_its_stated_size(self, world) -> None:
        data = _archive_bytes(attachments=[_photo("a1", byte_size=2 * MIB)])
        service, _ = _quota_service(world, storage_mb=1)

        self._refused(world, service, data, {}, "STORAGE_QUOTA_EXCEEDED")

    def test_a_plant_with_more_photos_than_the_plan_admits_is_refused_with_photo_quota_exceeded(self, world) -> None:
        photos = [_photo(f"a{i}") for i in range(3)]
        data = _archive_bytes(attachments=photos, plants=[_plant("p-big", ["a0", "a1", "a2"]), _plant("p-1", ["a0"])])
        service, _ = _quota_service(world, photos_per_instance=2)

        finished = self._refused(world, service, data, {}, "PHOTO_QUOTA_EXCEEDED")

        assert "p-big" in finished.failure_entries[0]  # the plant is named on the record (REQ-056 §8.4 v1.9)

    def test_a_gallery_as_long_as_the_plan_admits_is_imported(self, world) -> None:
        photos = [_photo(f"a{i}") for i in range(3)]
        data = _archive_bytes(attachments=photos, plants=[_plant("p-big", ["a0", "a1", "a2"])])
        service, _ = _quota_service(world, photos_per_instance=3)

        self._admitted(world, service, data, {})

    @pytest.mark.parametrize(
        ("limits", "mapping", "code"),
        [
            ({"members": 1}, VIEWER_MAPPING, "MEMBER_LIMIT_REACHED"),
            ({"storage_mb": 1}, {}, "STORAGE_QUOTA_EXCEEDED"),
        ],
    )
    def test_a_plan_lowered_after_the_request_ends_the_run_before_the_tenant_is_founded(
        self, world, limits: dict[str, int], mapping: dict[str, Any], code: str
    ) -> None:
        """The run checks again: the plan may have changed since the request; nothing is founded or written."""
        data = _archive_bytes(attachments=[_photo("a1")], objects={"plant/2026/10/a1.jpg": os.urandom(MIB + 1)})
        service, plans = _quota_service(world)
        accepted = _import(service, data, mapping, plan_key="small")
        plans.plans["small"] = Plan(_key="small", name="Small", limits=PlanLimits(**limits))

        finished = run_async(service.run_import(accepted.key or ""))

        assert finished is not None
        assert (finished.status, finished.failure_reason, finished.target_tenant_key) == ("awaiting_start", code, None)
        assert not any(key.startswith("t/") for key in world.storage.objects)
        assert world.audit.rows[-1]["outcome"] == f"failed:{code}"


# ── REQ-056 §8.3: TimescaleDB readings as the optional part timeseries/readings.csv (#2138) ──


class _Readings:
    """A reading source for one tenant: records who was asked, how far the read got and whether it was closed."""

    def __init__(self, pages: list[list[Any]]) -> None:
        self.pages = pages
        self.asked: list[str] = []
        self.served = 0
        self.closed = False

    def iter_tenant_readings(self, tenant_key: str, *, page_size: int):
        self.asked.append(tenant_key)
        try:
            for page in self.pages:
                self.served += 1
                yield page
        finally:
            self.closed = True


def _reading(series: str = "raw", **fields: Any):
    from app.domain.models.observation import ArchivedReading

    # An exported bucket starts on a whole UTC hour or day (``time_bucket``); the reader refuses any other (N2).
    when = NOW.replace(hour=0) if series == "daily" else NOW
    base: dict[str, Any] = {"series": series, "time": when, "sensor_key": "sen-1", "sensor_type": "temperature"}
    if series == "raw":
        base |= {"value": 21.5, "unit": "°C", "source": "home_assistant"}
    else:
        base |= {"avg_value": 20.0, "min_value": -1.5, "max_value": 24.0, "sample_count": 60}
    return ArchivedReading.model_validate(base | fields)


def _completed_archive(world, service: TenantExportService):
    import zipfile

    created = _request(service)
    done = run_async(service.run_export(created.key or ""))
    assert done is not None and done.status == "completed", done
    return done, zipfile.ZipFile(io.BytesIO(world.storage.objects[done.storage_key or ""]))


class TestReadingsTravelAsAnOptionalPart:
    def test_the_tenants_readings_are_in_the_archive_hashed_and_described(self, world) -> None:
        import csv
        import hashlib
        import json

        readings = _Readings(
            [
                [_reading(), _reading(value=-3.25, metadata={"entity": "sensor.x"})],
                [_reading("hourly"), _reading("daily")],
            ]
        )
        done, archive = _completed_archive(world, world.build(readings=readings))

        assert readings.asked == ["t-1"]  # the requested tenant's key, nothing the caller named
        data = archive.read("timeseries/readings.csv")
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["files"]["timeseries/readings.csv"] == {"rows": 4, "sha256": hashlib.sha256(data).hexdigest()}
        assert manifest["timeseries"]["readings"]["rows"] == 4
        assert manifest["timeseries"]["readings"]["series"] == ["raw", "hourly", "daily"]
        assert not any(row["collection"].startswith("timescale:") for row in manifest["excluded"])
        assert done.counts["timeseries/readings.csv"] == 4

        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))
        assert tuple(rows[0]) == tuple(manifest["timeseries"]["readings"]["columns"])
        assert [row["series"] for row in rows] == ["raw", "raw", "hourly", "daily"]
        assert rows[0]["value"] == "21.5" and rows[0]["avg_value"] == "" and rows[0]["time"] == NOW.isoformat()
        assert rows[1]["value"] == "-3.25"  # a number is never neutralised
        assert json.loads(rows[1]["metadata"]) == {"entity": "sensor.x"}
        assert rows[2]["sample_count"] == "60" and rows[2]["value"] == ""

    def test_a_formula_in_a_text_cell_is_neutralised(self) -> None:
        from app.domain.engines.tenant_export_engine import READINGS_COLUMNS, readings_csv_rows

        cells = dict(
            zip(
                READINGS_COLUMNS,
                readings_csv_rows([_reading(unit="=HYPERLINK(1)", source="+cmd", sensor_type="@x")])[0],
                strict=True,
            )
        )

        assert (cells["unit"], cells["source"], cells["sensor_type"]) == ("'=HYPERLINK(1)", "'+cmd", "'@x")

    @pytest.mark.parametrize("readings", [None, _Readings([])], ids=["no TimescaleDB", "no reading"])
    def test_without_readings_there_is_no_part_and_no_section(self, world, readings) -> None:
        import json

        _done, archive = _completed_archive(world, world.build(readings=readings))

        assert "timeseries/readings.csv" not in archive.namelist()
        assert "timeseries" not in json.loads(archive.read("manifest.json"))

    def test_readings_past_the_size_limit_stop_the_read_and_fail_too_large(self, world) -> None:
        world.entitlements.storage_mb = 1  # 1.1 MB allowed
        noise = [[_reading(metadata={"n": os.urandom(256).hex()}) for _ in range(500)] for _ in range(200)]
        readings = _Readings(noise)
        service = world.build(readings=readings)
        created = _request(service)

        done = run_async(service.run_export(created.key or ""))

        assert done is not None and (done.status, done.failure_reason) == ("failed", "too_large")
        assert world.storage.objects == {}
        assert readings.served < len(noise)  # the limit stopped the read, it did not run to the end
        assert readings.closed  # and the read was closed (its connection returned), not abandoned


def _with_part(archive: bytes, name: str, data: bytes, *, stated: bytes | None = None, listed: bool = True) -> bytes:
    """*archive* with one more part *name*; *stated* is what the manifest's hash covers (default: the part)."""
    import hashlib
    import json
    import zipfile

    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        manifest = json.loads(source.read("manifest.json"))
        if listed:
            manifest["files"][name] = {
                "rows": 7,
                "sha256": hashlib.sha256(stated if stated is not None else data).hexdigest(),
            }
        for entry in source.namelist():
            if entry != "manifest.json":
                target.writestr(entry, source.read(entry))
        target.writestr(name, data)
        target.writestr("manifest.json", json.dumps(manifest))
    return out.getvalue()


def _readings_csv(*readings: Any) -> bytes:
    """``timeseries/readings.csv`` as the export writes it, for *readings* (:func:`_reading`)."""
    import csv

    from app.domain.engines.tenant_export_engine import READINGS_COLUMNS, readings_csv_rows

    buffer = io.StringIO()
    out = csv.writer(buffer, lineterminator="\r\n")
    out.writerow(READINGS_COLUMNS)
    out.writerows(readings_csv_rows(readings))
    return buffer.getvalue().encode("utf-8")


class TestTheReaderChecksTheReadingsPart:
    """F-16 — the readings part is streamed, its checksum compared and every row's shape checked."""

    @staticmethod
    def _with_readings(csv_bytes: bytes, *, stated: bytes | None = None, listed: bool = True) -> bytes:
        return _with_part(
            _archive_bytes(signing_key=None), "timeseries/readings.csv", csv_bytes, stated=stated, listed=listed
        )

    def test_an_archive_with_readings_is_read_and_surveyed(self) -> None:
        from app.domain.engines.tenant_export_engine import read_tenant_archive

        first = NOW - timedelta(days=3)
        part = _readings_csv(
            _reading(time=NOW), _reading(time=first), _reading("hourly"), _reading("daily"), _reading("daily")
        )
        archive = read_tenant_archive(io.BytesIO(self._with_readings(part)))

        assert archive.readings is not None
        assert (archive.readings.raw_rows, archive.readings.hourly_rows, archive.readings.daily_rows) == (2, 1, 2)
        assert archive.readings.first_raw == first
        assert archive.readings.first_hourly == NOW  # F-34 review S2: where the archive's hourly rows begin
        assert archive.ignored_parts == {}  # read, not ignored
        assert "timeseries/readings.csv" not in archive.objects  # streamed, never held

    def test_a_readings_part_with_a_wrong_checksum_is_refused(self) -> None:
        """acceptance-3 (reader) — until F-16 the part was skipped before its checksum was compared."""
        from app.domain.engines.tenant_export_engine import TenantArchiveError, read_tenant_archive

        part = _readings_csv(_reading())
        with pytest.raises(TenantArchiveError) as refused:
            read_tenant_archive(io.BytesIO(self._with_readings(part, stated=part + b"tampered")))

        assert refused.value.code == "IMPORT_CHECKSUM_MISMATCH"
        assert refused.value.entries == ["timeseries/readings.csv"]

    def test_a_damaged_part_that_does_not_parse_is_a_checksum_mismatch_first(self) -> None:
        from app.domain.engines.tenant_export_engine import TenantArchiveError, read_tenant_archive

        with pytest.raises(TenantArchiveError) as refused:
            read_tenant_archive(io.BytesIO(self._with_readings(b"\xff\xfe garbage", stated=b"what was signed")))

        assert refused.value.code == "IMPORT_CHECKSUM_MISMATCH"

    @pytest.mark.parametrize(
        ("part", "reason"),
        [
            (b"series,time\r\nraw,x\r\n", "the columns are not the readings columns"),
            (_readings_csv(_reading()).replace(b"+00:00", b""), "row 1: the time carries no offset"),
            (_readings_csv(_reading(quality_score=1.5)), "row 1: the quality score lies outside 0 to 1"),
            (_readings_csv(_reading(sensor_key="s" * 65)), "row 1: sensor_key is longer than 64 characters"),
            (_readings_csv(_reading(), _reading("hourly", sample_count=None)), "row 2: an hourly or daily value"),
            (_readings_csv(_reading()) + b"raw,2026\r\n", "row 2 has the wrong number of cells"),
            # F-34: a bucket is written as it stands — a count the aggregates hold, a type their column takes.
            (_readings_csv(_reading("daily", sample_count=0)), "row 1: the sample count of an hourly or daily value"),
            (_readings_csv(_reading("hourly", sample_count=2**63)), "row 1: the sample count"),
            (_readings_csv(_reading("hourly", sensor_type="t" * 51)), "row 1: sensor_type is longer than 50"),
            # F-34 review N2: a bucket off the hour or day would be written beside the real one, unseen as a duplicate.
            (
                _readings_csv(_reading("hourly", time=NOW + timedelta(minutes=30))),
                "row 1: the hourly bucket does not start on a whole UTC hour",
            ),
            (
                _readings_csv(_reading("daily", time=datetime(2026, 10, 11, 0, 0, tzinfo=ZoneInfo("Europe/Berlin")))),
                "row 1: the daily bucket does not start on a whole UTC day",
            ),
        ],
        ids=[
            "columns",
            "naive-time",
            "quality",
            "width",
            "aggregate-shape",
            "cells",
            "no-samples",
            "too-many-samples",
            "aggregate-type-width",
            "bucket-off-the-hour",
            "bucket-off-the-utc-day",
        ],
    )
    def test_a_malformed_part_is_refused_naming_the_row(self, part: bytes, reason: str) -> None:
        from app.domain.engines.tenant_export_engine import TenantArchiveError, read_tenant_archive

        with pytest.raises(TenantArchiveError) as refused:
            read_tenant_archive(io.BytesIO(self._with_readings(part)))

        assert refused.value.code == "IMPORT_FORMAT_UNSUPPORTED"
        assert reason in str(refused.value)

    def test_a_formula_prefix_is_stripped_on_the_way_back(self) -> None:
        from app.domain.engines.tenant_export_engine import iter_archive_readings

        part = _readings_csv(_reading(unit="=x", source="+y", metadata={"k": "v"}))
        [[reading]] = list(iter_archive_readings(io.BytesIO(self._with_readings(part)), page_size=10))

        assert (reading.unit, reading.source, reading.metadata) == ("=x", "+y", {"k": "v"})

    def test_an_unlisted_readings_part_is_refused(self) -> None:
        from app.domain.engines.tenant_export_engine import TenantArchiveError, read_tenant_archive

        with pytest.raises(TenantArchiveError) as refused:
            read_tenant_archive(io.BytesIO(self._with_readings(b"series\n", listed=False)))

        assert refused.value.code == "IMPORT_CHECKSUM_MISMATCH"
        assert refused.value.entries == ["unlisted:timeseries/readings.csv"]

    def test_an_unknown_timeseries_part_is_checked_and_reported_not_imported(self) -> None:
        from app.domain.engines.tenant_export_engine import read_tenant_archive

        archive = read_tenant_archive(
            io.BytesIO(_with_part(_archive_bytes(signing_key=None), "timeseries/other.csv", b"x"))
        )

        assert archive.ignored_parts == {"timeseries/other.csv": 7}
        assert archive.readings is None

    def test_a_readings_part_larger_than_one_object_does_not_refuse_the_import(self) -> None:
        """The per-entry bound protects what is held in memory; the readings part never is (only the archive limit)."""
        from app.domain.engines.tenant_export_engine import read_tenant_archive

        part = _readings_csv(*(_reading(time=NOW - timedelta(minutes=i)) for i in range(15_000)))
        assert len(part) > 1024 * 1024
        archive = read_tenant_archive(io.BytesIO(self._with_readings(part)), max_entry_bytes=1024 * 1024)

        assert archive.readings is not None and archive.readings.raw_rows == 15_000

    def test_a_deflate_bomb_in_the_readings_part_is_refused_by_its_ratio(self) -> None:
        from app.domain.engines.tenant_export_engine import TenantArchiveError, read_tenant_archive

        bomb = b"0" * (25 * 1024 * 1024)
        with pytest.raises(TenantArchiveError, match="compression ratio"):
            read_tenant_archive(io.BytesIO(self._with_readings(bomb)))

    @staticmethod
    def _deep(levels: int) -> dict[str, Any]:
        """A metadata object whose innermost value lies at depth *levels* (the root is depth 0)."""
        node: Any = 1
        for _ in range(levels):
            node = {"a": node}
        return node

    def test_every_row_the_ingest_accepts_reads_back_so_no_export_fails_on_it(self) -> None:
        """F-16 review — the export's read-back runs this reader; a stored row must never make it refuse the garden.

        The ingest's bounds on ``metadata`` are the reader's (one function), an empty ``sensor_type`` (NOT NULL, but
        may be empty) and a ``NaN`` value (``float("nan")`` passes the ingest) read back; the import skips the NaN.
        """
        from app.api.v1.observations.schemas import SensorReadingCreate
        from app.domain.engines.tenant_export_engine import read_tenant_archive
        from app.domain.models.observation import READING_METADATA_MAX_CHARS

        longest = {"n": "x" * (READING_METADATA_MAX_CHARS - len('{"n": ""}'))}
        deepest = self._deep(32)
        for metadata in (longest, deepest):
            SensorReadingCreate(value=1.0, sensor_type="temperature", metadata=metadata)  # the ingest accepts it
        part = _readings_csv(
            _reading(metadata=longest),
            _reading(metadata=deepest),
            _reading(sensor_type=""),
            _reading(value=float("nan")),
        )

        archive = read_tenant_archive(io.BytesIO(self._with_readings(part)))

        assert archive.readings is not None and archive.readings.raw_rows == 4

    def test_the_ingest_refuses_metadata_the_reader_would_refuse(self) -> None:
        from pydantic import ValidationError as PydanticValidationError

        from app.api.v1.observations.schemas import SensorReadingCreate
        from app.domain.engines.tenant_export_engine import TenantArchiveError, read_tenant_archive
        from app.domain.models.observation import READING_METADATA_MAX_CHARS

        too_long = {"n": "x" * (READING_METADATA_MAX_CHARS - len('{"n": ""}') + 1)}
        too_deep = self._deep(33)
        for metadata in (too_long, too_deep):
            with pytest.raises(PydanticValidationError):
                SensorReadingCreate(value=1.0, sensor_type="temperature", metadata=metadata)
            with pytest.raises(TenantArchiveError):
                read_tenant_archive(io.BytesIO(self._with_readings(_readings_csv(_reading(metadata=metadata)))))

    def test_an_import_page_ends_at_its_byte_bound_not_only_its_row_count(self) -> None:
        """F-16 review — 5000 rows of 128 KiB metadata cells would be held at once; a page is bounded by size too."""
        from app.domain.engines.tenant_export_engine import iter_archive_readings

        fat = {"n": "x" * 100_000}
        part = _readings_csv(*(_reading(metadata=fat) for _ in range(30)), *(_reading() for _ in range(30)))
        source = io.BytesIO(self._with_readings(part))

        pages = list(iter_archive_readings(source, page_size=5000, page_bytes=1024 * 1024))

        assert sum(len(page) for page in pages) == 60
        assert max(len(page) for page in pages[:-1]) <= 11  # eleven cells of ~100 kB reach 1 MiB
        assert len(pages) >= 3


class TestTheExportReadIsClosedEarly:
    def test_the_read_is_closed_when_the_limit_stops_it_not_when_the_error_is_collected(self, world) -> None:
        """While the error (and its traceback, which holds the writer's frames) is alive, the read is already closed."""
        from app.domain.engines.tenant_export_engine import ArchiveTooLargeError

        noise = [[_reading(metadata={"n": os.urandom(256).hex()}) for _ in range(500)] for _ in range(200)]
        readings = _Readings(noise)
        service = world.build(readings=readings)
        tenant = world.tenants.get_by_key("t-1")

        with pytest.raises(ArchiveTooLargeError) as stopped:
            run_async(service.write_archive(tenant, io.BytesIO(), max_bytes=512 * 1024))

        assert stopped.traceback  # the frames are still referenced here
        assert readings.closed and readings.served < len(noise)


# ── #3140 (REQ-056 v1.9, feature F-15): archives up to the import limit, with a clear refusal ──


class _ArchiveStore(_Store):
    """A tenant whose sites, attachments and ``tenant.json`` a test sets; the objects live in the storage double."""

    def __init__(
        self,
        *,
        sites: list[dict[str, Any]] | None = None,
        attachments: list[dict[str, Any]] | None = None,
        tenant: dict[str, Any] | None = None,
        plants: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__()
        self.sites = sites if sites is not None else [{"_key": "s1", "name": "Garden"}]
        self.attachments = attachments or []
        self.tenant = tenant or {}
        self.plants = plants or []

    def tenant_document(self, tenant_key: str) -> dict[str, Any] | None:
        return {"_key": tenant_key, "name": "Garden", "slug": "garden", "settings": {}, **self.tenant}

    def collection_names(self) -> set[str]:
        return {"sites", "attachments", "plant_instances"}

    def iter_tenant_rows(self, entry: TenantErasureEntry, *, tenant_key: str, parent_keys, page_size: int):
        rows = {"sites": self.sites, "attachments": self.attachments, "plant_instances": self.plants}.get(
            entry.collection, []
        )
        if rows:
            yield [{**row, "tenant_key": tenant_key} for row in rows]


def _photos(
    world,
    count: int,
    *,
    size: int = 16,
    path: str = "plant/2026/11/p{i}.jpg",
    mime: str = JPEG,
    data: bytes | None = None,
):
    """*count* attachment rows of tenant ``t-1`` with their objects stored; random bytes (they do not deflate)."""
    rows = []
    for i in range(count):
        key = f"t/t-1/{path.format(i=i)}"
        body = data if data is not None else os.urandom(size)
        world.storage.objects[key] = body
        rows.append(
            {
                "_key": f"a{i}",
                "storage_key": key,
                "mime_type": mime,
                "category": "plant",
                "byte_size": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
                "original_filename": f"p{i}.jpg",
                "created_by": "lead",
            }
        )
    return rows


def _export(world, service: TenantExportService) -> TenantExportRequest:
    created = _request(service)
    done = run_async(service.run_export(created.key or ""))
    assert done is not None
    return done


def _no_archive_stored(world) -> bool:
    return not any("/tenant_export/" in key for key in world.storage.objects)


@pytest.fixture(autouse=True)
def every_completed_export_is_importable(monkeypatch):
    """AK-51 as a property over this module: every export a test sees completed, the import reads back.

    Independent of the service's own read-back: the stored archive goes through ``read_tenant_archive`` with the
    reader's default bounds (the import's per-entry bound) and through the import's object check.
    """
    from app.domain.engines.tenant_export_engine import read_tenant_archive

    real = TenantExportService.run_export
    checked: list[str] = []

    async def run_and_read_back(self: TenantExportService, export_key: str) -> Any:
        done = await real(self, export_key)
        if done is not None and done.status == "completed" and isinstance(self._storage, _Storage):
            data = self._storage.objects[done.storage_key or ""]
            archive = read_tenant_archive(
                io.BytesIO(data),
                max_entry_bytes=self._max_object_bytes or self._max_upload,
                signing_key=self._signing_key,
            )
            self._check_objects(archive)
            checked.append(export_key)
        return done

    monkeypatch.setattr(TenantExportService, "run_export", run_and_read_back)
    return checked


class TestTheExportStopsAtTheImportLimit:
    """AK-44 v1.9 — the export limit is the smaller of quota + 10 % and the import limit, never unbounded."""

    @pytest.mark.parametrize(
        ("quota_mb", "import_bytes", "limit"),
        [
            (1, 10 * MIB, int(1.1 * MIB)),  # the quota is the smaller one
            (100, 1 * MIB, 1 * MIB),  # the import limit is the smaller one
            (None, 3 * MIB, 3 * MIB),  # an unlimited quota leaves the import limit
        ],
    )
    def test_the_limit_is_the_smaller_of_both(self, world, quota_mb, import_bytes, limit) -> None:
        world.entitlements.storage_mb = quota_mb
        assert world.build(import_max_upload_bytes=import_bytes)._size_limit("t-1") == limit

    def test_an_unlimited_quota_still_stops_at_the_import_limit(self, world) -> None:
        world.entitlements.storage_mb = None
        service = world.build(_Store(payload=1024 * 1024), import_max_upload_bytes=512 * 1024)

        done = _export(world, service)

        assert (done.status, done.failure_reason) == ("failed", "too_large")
        assert _no_archive_stored(world)

    def test_a_quota_above_the_import_limit_stops_at_the_import_limit(self, world) -> None:
        world.entitlements.storage_mb = 10_000
        service = world.build(_Store(payload=1024 * 1024), import_max_upload_bytes=512 * 1024)

        assert _export(world, service).failure_reason == "too_large"

    def test_no_space_left_while_the_archive_is_written_is_too_large(self, world, monkeypatch) -> None:
        import errno

        service = world.build()

        async def full_disk(*_: Any, **__: Any) -> Any:
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(service, "write_archive", full_disk)

        done = _export(world, service)

        assert (done.status, done.failure_reason) == ("failed", "too_large")
        assert _no_archive_stored(world)

    def test_another_os_error_stays_an_internal_error(self, world, monkeypatch) -> None:
        import errno

        service = world.build()

        async def denied(*_: Any, **__: Any) -> Any:
            raise OSError(errno.EACCES, "Permission denied")

        monkeypatch.setattr(service, "write_archive", denied)

        assert _export(world, service).failure_reason == "internal_error"

    def test_the_worker_and_the_backend_compute_the_same_import_limit(self) -> None:
        """The wiring: ``TENANT_IMPORT_MAX_UPLOAD_MB``, never above the spool budget minus the framing MiB."""
        from app.common.dependencies import tenant_import_max_upload_bytes
        from app.config.settings import Settings

        shipped = Settings(tenant_import_max_upload_mb=512, upload_spool_budget_mb=565)  # the chart's values
        compose = Settings(tenant_import_max_upload_mb=512, upload_spool_budget_mb=52)  # the settings default

        assert tenant_import_max_upload_bytes(shipped) == 512 * MIB
        assert tenant_import_max_upload_bytes(compose) == 51 * MIB


def _many_files(world) -> TenantExportService:
    # ~600 bytes of manifest per file (a 500-character path): 2000 files are past 1 MiB, the archive is ~100 kB.
    path = "plant/" + "x" * 480 + "/p{i}.jpg"
    return world.build(_ArchiveStore(attachments=_photos(world, 2000, size=1, path=path)))


def _deep(world) -> TenantExportService:
    nested: dict[str, Any] = {}
    node = nested
    for _ in range(40):
        node["n"] = {}
        node = node["n"]
    return world.build(_ArchiveStore(sites=[{"_key": "s1", "nested": nested}]))


#: Each refusal of the import's reader or object check, set off by a real archive where that is cheap and by the
#: reader's own constant otherwise (read when the archive is read, so the export's check sees the same value).
_NOT_IMPORTABLE: list[tuple[str, dict[str, int], Any, str]] = [
    ("entries", {"MAX_ARCHIVE_ENTRIES": 5}, lambda w: w.build(_ArchiveStore(attachments=_photos(w, 6))), "entries"),
    ("manifest", {}, _many_files, "manifest.json is larger than 1048576 bytes"),
    (
        "tenant-json",
        {},
        lambda w: w.build(_ArchiveStore(tenant={"description": os.urandom(600 * 1024).hex()})),
        "tenant.json is larger than 1048576 bytes",
    ),
    ("depth", {}, _deep, "nested deeper than 32"),
    (
        "unpacked",
        {"MAX_UNCOMPRESSED_BYTES": 200 * 1024},
        lambda w: w.build(_ArchiveStore(attachments=_photos(w, 3, size=100 * 1024))),
        "the archive unpacks beyond the import limit of 204800 bytes",
    ),
    (
        "documents",
        {"MAX_DOCUMENT_BYTES": 10 * 1024},
        lambda w: w.build(_Store(payload=10 * 1024)),
        "the archive's documents unpack beyond the import limit of 10240 bytes",
    ),
    ("rows-per-part", {"MAX_ROWS_PER_PART": 1}, lambda w: w.build(), "collections/sites.jsonl: more than 1 rows"),
    ("rows", {"MAX_ROWS": 3}, lambda w: w.build(), "members.jsonl: more than 1 rows"),
    (
        "ratio",
        {},
        lambda w: w.build(_ArchiveStore(attachments=_photos(w, 1, data=bytes(2 * MIB)))),
        "an entry exceeds the compression ratio limit of 100",
    ),
    (
        "line",
        {},
        lambda w: w.build(_ArchiveStore(sites=[{"_key": "s1", "blob": os.urandom(600 * 1024).hex()}])),
        "collections/sites.jsonl: line 1 is longer than 1048576 bytes",
    ),
    ("json-values", {"MAX_JSON_NODES": 10}, lambda w: w.build(), "too many JSON values"),
    (
        "object-limit",
        {},
        lambda w: w.build(_ArchiveStore(attachments=_photos(w, 1, size=2048)), max_object_bytes=1024),
        "an entry unpacks beyond the limit of 1024 bytes: objects/plant/2026/11/p0.jpg",
    ),
    (
        "never-imported-type",
        {},
        lambda w: w.build(_ArchiveStore(attachments=_photos(w, 1, mime="image/svg+xml"))),
        "the archive carries objects this installation does not accept",
    ),
]


class TestAnExportTheImportWouldRefuseIsNotImportable:
    """AK-51 — a completed export passes the import's reader and object check; otherwise ``not_importable``."""

    @pytest.mark.parametrize(
        ("limits", "build", "detail"), [c[1:] for c in _NOT_IMPORTABLE], ids=[c[0] for c in _NOT_IMPORTABLE]
    )
    def test_each_refusal_of_the_reader_ends_the_export_not_importable(
        self, world, monkeypatch, limits: dict[str, int], build: Any, detail: str
    ) -> None:
        import app.domain.engines.tenant_export_engine as engine

        for name, value in limits.items():
            monkeypatch.setattr(engine, name, value)
        service = build(world)

        done = _export(world, service)

        assert (done.status, done.failure_reason) == ("failed", "not_importable"), done
        assert detail in (done.failure_detail or ""), done.failure_detail
        assert done.storage_key is None and done.size_bytes is None
        assert _no_archive_stored(world)

    def test_the_refused_objects_are_named_with_their_stated_type(self, world) -> None:
        service = world.build(_ArchiveStore(attachments=_photos(world, 2, mime="image/svg+xml")))

        done = _export(world, service)

        assert done.failure_entries == ["attachments/a0: image/svg+xml", "attachments/a1: image/svg+xml"]

    def test_a_stated_type_of_no_mime_shape_is_shown_as_invalid(self, world) -> None:
        """SEC-003 of the #3140 review — the export record prints a stated type only in the shape of one."""
        service = world.build(
            _ArchiveStore(attachments=_photos(world, 1, mime="image/jpeg‮<b>")),
            allowed_mime_types=lambda category: [JPEG],
        )

        done = _export(world, service)

        assert done.failure_entries == ["attachments/a0: invalid type"]

    def test_the_reason_is_too_large_for_the_byte_limit_and_not_importable_for_the_rest(self, world) -> None:
        world.entitlements.storage_mb = 1
        assert _export(world, world.build(_Store(payload=1024 * 1024))).failure_reason == "too_large"

    def test_a_large_but_importable_export_completes_and_is_read_back(
        self, world, every_completed_export_is_importable
    ) -> None:
        readings = _Readings([[_reading() for _ in range(50)]])
        service = world.build(_ArchiveStore(attachments=_photos(world, 40, size=64 * 1024)), readings=readings)

        done = _export(world, service)

        assert done.status == "completed", done
        assert done.counts["collections/attachments.jsonl"] == 40
        assert every_completed_export_is_importable == [done.key]

    def test_the_run_reads_its_archive_back_with_the_imports_reader(self, world, monkeypatch) -> None:
        """The read-back is the import's own call (``_read_archive``), not a copy of its bounds."""
        service = world.build(_ArchiveStore(attachments=_photos(world, 3, size=64 * 1024)))
        read: list[Any] = []
        real = service._read_archive

        def spy(source: Any, **kwargs: Any) -> Any:
            archive = real(source, **kwargs)
            read.append((kwargs, archive))
            return archive

        monkeypatch.setattr(service, "_read_archive", spy)

        assert _export(world, service).status == "completed"
        assert len(read) == 1
        kwargs, archive = read[0]
        # #3140 — the read-back streams the objects: their sizes are checked, their bytes are never held.
        assert kwargs == {"keep_objects": False}
        assert archive.objects == {}
        assert sorted(archive.object_sizes.values()) == [64 * 1024] * 3

    def test_an_unexpected_failure_of_the_read_back_ends_the_export_internal_error(self, world, monkeypatch) -> None:
        """Not only the reader's refusal: any exception of the read-back ends the run ``failed`` (#3140 review)."""
        service = world.build()

        def broken(*_: Any, **__: Any) -> Any:
            raise RuntimeError("reader bug")

        monkeypatch.setattr(service, "_read_archive", broken)

        done = _export(world, service)

        assert (done.status, done.failure_reason) == ("failed", "internal_error")
        assert done.storage_key is None
        assert _no_archive_stored(world)


#: A value the stored row carries and the data model no longer knows (an enum member since retired).
_RETIRED = "retired-cause-xyz"


def _photo_without(world, field: str) -> list[dict[str, Any]]:
    return [{k: v for k, v in row.items() if k != field} for row in _photos(world, 1)]


#: A tenant whose stored data the import's document check refuses, and the entry the export's record names (#3204).
_UNREADABLE_ROWS: list[tuple[str, Any, str]] = [
    (
        "retired-enum-value",
        lambda w: _ArchiveStore(plants=[_plant_row("p1", failure_cause_class=_RETIRED)]),
        "plant_instances/p1: failure_cause_class",
    ),
    (
        "missing-required-field",
        lambda w: _ArchiveStore(plants=[{k: v for k, v in _plant_row("p1").items() if k != "instance_id"}]),
        "plant_instances/p1: instance_id",
    ),
    (
        # The object is in the archive and only streamed: the row is still held against the model.
        "attachment-of-a-streamed-object",
        lambda w: _ArchiveStore(attachments=_photo_without(w, "original_filename")),
        "attachments/a0: original_filename",
    ),
    ("tenant-json", lambda w: _ArchiveStore(tenant={"settings": "none"}), "tenant.json: settings"),
]


class TestAnExportWithARowTheDataModelRefusesIsNotImportable:
    """#3204, AK-51 — the read-back runs the import's document check; a row it refuses never ends ``completed``."""

    @pytest.mark.parametrize(
        ("store", "entry"), [c[1:] for c in _UNREADABLE_ROWS], ids=[c[0] for c in _UNREADABLE_ROWS]
    )
    def test_the_export_ends_not_importable_and_names_the_field(self, world, store: Any, entry: str) -> None:
        import structlog

        service = world.build(store(world))

        with structlog.testing.capture_logs() as logs:
            done = _export(world, service)

        assert (done.status, done.failure_reason) == ("failed", "not_importable"), done
        assert done.failure_detail == "records of the archive do not match this installation's data model"
        assert done.failure_entries == [entry]
        assert done.storage_key is None and done.size_bytes is None
        assert _no_archive_stored(world)
        assert {"event": "tenant_export.not_importable", "code": "IMPORT_DOCUMENT_INVALID"}.items() <= logs[-1].items()
        # The field is named, never its value (the retired enum member, the mistyped settings).
        assert _RETIRED not in repr(world.exports.rows) + repr(logs)
        assert "'none'" not in repr(done.failure_entries) + repr(done.failure_detail) + repr(logs)

    @pytest.mark.parametrize("field", ["sha256", "byte_size"])
    def test_an_attachment_is_held_against_the_model_with_the_facts_of_its_object(self, world, field: str) -> None:
        """The import writes both from the object, never the archive's word: a stored row without one still imports.

        The read-back streams the objects and holds no bytes; it must not refuse what the import accepts.
        """
        service = world.build(_ArchiveStore(attachments=_photo_without(world, field)))

        done = _export(world, service)

        assert done.status == "completed", done
        archive = io.BytesIO()
        run_async(service.write_archive(world.tenants.get_by_key("t-1"), archive, max_bytes=None))
        service._verified_archive(archive)  # the import's own verification accepts the same archive

    def test_the_same_tenant_with_rows_the_model_reads_completes(self, world) -> None:
        """The control: the plant, its catalogue reference and a streamed photo are not what refuses."""
        store = _ArchiveStore(plants=[_plant_row("p1", failure_cause_class="pest_soil")], attachments=_photos(world, 1))

        done = _export(world, world.build(store))

        assert done.status == "completed", done
        assert done.counts["collections/plant_instances.jsonl"] == 1

    def test_the_import_refuses_that_archive_with_the_same_entries(self, world) -> None:
        """One check for both: what the export's record names is what the import's record would name."""
        rows = [_plant_row(f"p{i}", failure_cause_class=_RETIRED) for i in range(3)]
        service = world.build(_ArchiveStore(plants=rows))
        exported = _export(world, service)
        archive = io.BytesIO()
        run_async(service.write_archive(world.tenants.get_by_key("t-1"), archive, max_bytes=None))

        accepted = _upload(service, archive.getvalue())
        imported = run_async(service.run_import(accepted.key or ""))

        assert imported is not None and imported.failure_reason == "IMPORT_DOCUMENT_INVALID"
        assert exported.failure_entries == imported.failure_entries
        assert exported.failure_entries == [f"plant_instances/p{i}: failure_cause_class" for i in range(3)]

    def test_the_entries_stop_at_the_imports_cap(self, world) -> None:
        from app.domain.models.tenant_export import MAX_FAILURE_ENTRIES

        rows = [_plant_row(f"p{i:04}", failure_cause_class=_RETIRED) for i in range(MAX_FAILURE_ENTRIES + 5)]

        done = _export(world, world.build(_ArchiveStore(plants=rows)))

        assert done.failure_reason == "not_importable"
        assert len(done.failure_entries) == MAX_FAILURE_ENTRIES

    def test_a_catalogue_row_this_installation_lacks_ends_the_export_not_importable(self, world) -> None:
        """The check rewrites a row against this installation's catalogue, as the import does, and refuses alike."""
        done = _export(world, world.build(_ArchiveStore(plants=[_plant_row("p1", species_key="sp-gone")])))

        assert (done.status, done.failure_reason) == ("failed", "not_importable"), done
        assert done.failure_entries == ["species/sp-gone"]

    def test_the_check_keeps_the_run_alive(self, world, monkeypatch) -> None:
        """The stale sweep ends a run whose heartbeat stopped: a long check beats like the writing does."""
        import app.domain.engines.tenant_document_check as check

        monkeypatch.setattr(check, "BEAT_EVERY_ROWS", 2)
        service = world.build(_ArchiveStore(plants=[_plant_row(f"p{i}") for i in range(6)]))
        beats: list[str] = []
        real = service._require_readable_records

        def counted(archive: Any, engine: Any, *, heartbeat: Any = None, **kwargs: Any) -> Any:
            def beat() -> None:
                beats.append("beat")
                heartbeat()

            return real(archive, engine, heartbeat=beat, **kwargs)

        monkeypatch.setattr(service, "_require_readable_records", counted)

        assert _export(world, service).status == "completed"
        assert len(beats) >= 3


def _corrupt_zip() -> bytes:
    return b"PK\x03\x04 this is no archive"


class TestTheUploadDecidesOnlyWhatNeedsNoArchive:
    """AK-52 — the request refuses only what is settled without the archive, and then stores nothing."""

    def test_the_request_never_reads_the_archive_and_takes_a_corrupt_one(self, world, monkeypatch) -> None:
        import app.domain.services.tenant_export_service as module

        def no_reader(*_: Any, **__: Any) -> Any:
            raise AssertionError("the request read the archive")

        monkeypatch.setattr(module, "read_tenant_archive", no_reader)
        dispatched: list[str] = []
        service = world.build(dispatch_import=dispatched.append)

        accepted = _upload(service, _corrupt_zip())

        assert (accepted.status, accepted.verified, accepted.source_format) == (
            "pending",
            None,
            "kamerplanter-tenant-export/2",
        )
        assert accepted.member_grants == [] and accepted.plan_key is None  # F-17: both come with the start
        assert world.storage.objects[accepted.upload_storage_key or ""] == _corrupt_zip()
        assert dispatched == [accepted.key]
        assert world.audit.rows[-1]["outcome"] == "accepted"

    @pytest.mark.parametrize(
        ("change", "error"),
        [
            ({"requester": LEAD}, ForbiddenError),
            ({"api_key": True}, ForbiddenError),
            ({"size_bytes": 512 * MIB + 1}, PayloadTooLargeError),
            ({"password": None}, UnauthorizedError),
            ({"password": "wrong"}, UnauthorizedError),
            ({"password": "locked"}, StepUpLockedError),
            ({"storage": None}, ValidationError),
        ],
        ids=[
            "no-platform-admin",
            "api-key",
            "size",
            "no-step-up",
            "wrong-step-up",
            "locked-step-up",
            "no-object-storage",
        ],
    )
    def test_each_synchronous_refusal_stores_no_upload_and_no_record(self, world, change, error) -> None:
        service = world.build()
        if "storage" in change:
            service._storage = None  # an installation without object storage

        with pytest.raises(error):
            service.request_import(
                io.BytesIO(_corrupt_zip()),
                size_bytes=change.get("size_bytes", 10),
                requester=change.get("requester", ADMIN),
                authenticated_with_api_key=change.get("api_key", False),
                factors=StepUpFactors(password=change.get("password", "right")),
                client_ip=None,
            )

        assert world.imports.rows == {}
        assert world.storage.objects == {}

    def test_a_storage_that_refuses_the_upload_ends_the_record_and_answers_503(self, world, monkeypatch) -> None:
        """SCR-001 — no ``pending`` record without its upload stays behind, confirmable by every admin."""
        import hashlib

        from app.common.exceptions import ImportStorageUnavailableError

        async def storage_down(key, stream, mime_type, metadata=None):
            world.storage.objects[key] = b"PK"  # a part of the object the storage may have kept
            raise ConnectionError("object storage down")

        monkeypatch.setattr(world.storage, "put_object", storage_down)
        dispatched: list[str] = []
        service = world.build(dispatch_import=dispatched.append)
        data = _corrupt_zip()

        with pytest.raises(ImportStorageUnavailableError) as refused:
            _upload(service, data)

        assert (refused.value.status_code, refused.value.error_code) == (503, "IMPORT_STORAGE")
        [record] = world.imports.rows.values()
        assert (record.status, record.failure_reason, record.upload_storage_key) == ("failed", "IMPORT_STORAGE", None)
        assert record.confirmations == []
        assert world.storage.objects == {}
        assert dispatched == []
        row = world.audit.rows[-1]
        assert (row["outcome"], row["archive_sha256"], row["actor_user_key"]) == (
            "failed:IMPORT_STORAGE",
            hashlib.sha256(data).hexdigest(),
            "u-admin",
        )
        with pytest.raises(KamerplanterError) as not_confirmable:
            _confirm(service, record.key or "", ADMIN_B)
        assert not_confirmable.value.error_code == "IMPORT_NOT_STARTABLE"


class TestTheWorkerRefusesWhatTheArchiveHolds:
    """AK-52 — the run checks the archive; a refusal ends ``failed`` with code and entries, no tenant, no upload."""

    def _assert_failed(self, world, finished: TenantImportRequest, code: str) -> None:
        assert (finished.status, finished.failure_reason, finished.target_tenant_key) == ("failed", code, None)
        assert world.tenant_service.founded == []
        assert not any(key.startswith("tenant-imports/") for key in world.storage.objects)
        assert finished.upload_storage_key is None and finished.member_grants == []
        assert world.audit.rows[-1]["outcome"] == f"failed:{code}"

    def test_a_corrupt_archive_fails_with_the_readers_reason(self, world) -> None:
        finished = _run(world.build(), _corrupt_zip())

        self._assert_failed(world, finished, "IMPORT_FORMAT_UNSUPPORTED")
        assert finished.failure_entries == ["the archive cannot be read"]

    def test_missing_catalogue_entries_are_listed_and_capped_at_200(self, world) -> None:
        plants = [_plant_row(f"p{i}", species_key=f"sp-{i:03d}") for i in range(250)]

        finished = _run(world.build(), _archive_bytes(plants=plants))

        self._assert_failed(world, finished, "IMPORT_MISSING_CATALOG_ENTRIES")
        assert len(finished.failure_entries) == 200
        assert finished.failure_entries[0] == "species/sp-000"
        assert finished.missing_catalog_entries == finished.failure_entries

    def test_the_entries_are_identifiers_never_a_content(self, world) -> None:
        secret = "the-text-of-a-diary-entry"
        plants = [_plant_row("p1", species_key="sp-gone", notes=secret)]

        finished = _run(world.build(), _archive_bytes(plants=plants))

        assert finished.failure_entries == ["species/sp-gone"]
        assert secret not in repr(world.imports.rows) + repr(world.audit.rows)

    def test_the_entries_lose_control_and_bidi_characters(self, world) -> None:
        """SEC-003 of the #3140 review — an archive's key is the uploader's text; it is shown, never interpreted."""
        plants = [_plant_row("p1", species_key="sp‮gnp.exe\x1b[31m⁦x\n")]

        finished = _run(world.build(), _archive_bytes(plants=plants))

        self._assert_failed(world, finished, "IMPORT_MISSING_CATALOG_ENTRIES")
        assert finished.failure_entries == ["species/spgnp.exe[31mx"]
        assert finished.missing_catalog_entries == finished.failure_entries

    def test_each_entry_and_the_list_are_bounded(self, world) -> None:
        plants = [_plant_row(f"p{i}", species_key=f"sp-{i:03d}-" + "x" * 1000) for i in range(200)]

        finished = _run(world.build(), _archive_bytes(plants=plants))

        self._assert_failed(world, finished, "IMPORT_MISSING_CATALOG_ENTRIES")
        assert all(len(entry) <= 256 for entry in finished.failure_entries)
        assert finished.failure_entries[0].startswith("species/sp-000-") and finished.failure_entries[0].endswith("…")
        assert sum(len(entry.encode()) for entry in finished.failure_entries) <= 16 * 1024
        assert 0 < len(finished.failure_entries) < 200

    def test_a_stated_type_of_no_mime_shape_is_shown_as_invalid(self, world) -> None:
        attachment = _attachment_row(
            "a1", storage_key="t/t-src/plant/2026/10/a1.bin", mime_type="image/<img src=x onerror=alert(1)>"
        )
        data = _archive_bytes(attachments=[attachment], objects={"plant/2026/10/a1.bin": b"x"})

        finished = _run(world.build(allowed_mime_types=lambda category: ["image/jpeg"]), data)

        self._assert_failed(world, finished, "IMPORT_FORMAT_UNSUPPORTED")
        assert finished.failure_entries == ["attachments/a1: invalid type"]


class TestEarlyRefusalsAreAudited:
    """AK-53 — role, size and confirmation refusals are in the security audit with the account and the reason."""

    @pytest.mark.parametrize(
        ("requester", "size", "password", "outcome", "hashed"),
        [
            (LEAD, 10, "right", "refused:FORBIDDEN", False),
            (ADMIN, 512 * MIB + 1, "right", "refused:PAYLOAD_TOO_LARGE", False),
            (ADMIN, 10, None, "refused:UNAUTHORIZED", True),
            (ADMIN, 10, "wrong", "refused:UNAUTHORIZED", True),
            (ADMIN, 10, "locked", "refused:STEP_UP_LOCKED", True),
        ],
        ids=["no-platform-admin", "size", "missing-step-up", "wrong-step-up", "locked-step-up"],
    )
    def test_the_refusal_is_audited_with_the_account(self, world, requester, size, password, outcome, hashed) -> None:
        import hashlib

        data = _corrupt_zip()
        with pytest.raises(KamerplanterError):
            world.build().request_import(
                io.BytesIO(data),
                size_bytes=size,
                requester=requester,
                authenticated_with_api_key=False,
                factors=StepUpFactors(password=password),
                client_ip=None,
            )

        assert len(world.audit.rows) == 1
        row = world.audit.rows[0]
        assert (row["action"], row["outcome"], row["actor_user_key"]) == (
            SecurityAuditAction.TENANT_IMPORT_REQUESTED,
            outcome,
            requester.key,
        )
        assert row["archive_sha256"] == (hashlib.sha256(data).hexdigest() if hashed else None)

    def test_the_size_refusal_hashes_nothing(self, world) -> None:
        """A too large upload is refused before it is read: no step-up call, no hash."""
        with pytest.raises(PayloadTooLargeError):
            _import_sized(world.build(), 512 * MIB + 1)
        assert world.step_up.calls == []


def _import_sized(service: TenantExportService, size: int) -> Any:
    return service.request_import(
        io.BytesIO(b"x"),
        size_bytes=size,
        requester=ADMIN,
        authenticated_with_api_key=False,
        factors=StepUpFactors(password="right"),
        client_ip=None,
    )


# ── F-32 (REQ-056 §12.4) — the run holds every row and tenant.json against the data model ──

#: A value no model of this installation accepts; it must reach neither the record, nor a log line, nor the audit.
_FORGED = "forged-value-xyz"


class TestTheRunRefusesARowTheDataModelRejects:
    """acceptance-1/-2 — ``failed``/``IMPORT_DOCUMENT_INVALID`` before the founding; the record names the field."""

    def _refused(self, world, monkeypatch, data: bytes) -> TenantImportRequest:
        import structlog

        service = world.build()
        written: list[Any] = []

        async def must_not_write(*args: Any, **kwargs: Any) -> Any:
            written.append(args)
            raise AssertionError("an archive the data model refuses must not reach the writing")

        monkeypatch.setattr(service, "import_archive", must_not_write)
        accepted = _upload(service, data)
        assert accepted.status == "pending"  # F-15 acceptance-5: the upload is answered 202, the pre-check decides

        with structlog.testing.capture_logs() as logs:
            finished = run_async(service.run_import(accepted.key or ""))

        assert finished is not None
        assert (finished.status, finished.failure_reason, finished.target_tenant_key) == (
            "failed",
            "IMPORT_DOCUMENT_INVALID",
            None,
        )
        assert world.tenant_service.founded == [] and written == []
        assert not any(key.startswith("tenant-imports/") for key in world.storage.objects)
        assert world.audit.rows[-1]["outcome"] == "failed:IMPORT_DOCUMENT_INVALID"
        assert _FORGED not in repr(world.imports.rows) + repr(world.audit.rows) + repr(logs)
        return finished

    @pytest.mark.parametrize(
        ("change", "entry"),
        [
            ({"plants": [_plant_row("p1", failure_cause_class=_FORGED)]}, "plant_instances/p1: failure_cause_class"),
            (
                {
                    "locations": [
                        {
                            "_key": "l1",
                            "site_key": "s1",
                            "name": "Bed",
                            "area_m2": 2.0,
                            "soil_hazards": [{"hazard": _FORGED, "confirmed_at": "2026-01-01", "source": "lab_test"}],
                        }
                    ]
                },
                "locations/l1: soil_hazards[0].hazard",
            ),
            (
                {"plants": [{k: v for k, v in _plant_row("p1").items() if k != "instance_id"}]},
                "plant_instances/p1: instance_id",
            ),
            ({"plants": [_plant_row("p1", planted_on=[_FORGED])]}, "plant_instances/p1: planted_on"),
            (
                # Review SCR-001: valid as archived, but the rewrite clears the plant the archive does not hold -
                # the row would be written with ``plant_key: null`` and every later read would fail.
                {
                    "collections": {
                        "feeding_events": [
                            {"_key": "fe1", "tenant_key": "t-src", "plant_key": "ghost", "volume_applied_liters": 1.0}
                        ]
                    }
                },
                "feeding_events/fe1: plant_key",
            ),
        ],
        ids=["enum", "nested-enum", "missing-required", "wrong-type", "reference-cleared-by-the-rewrite"],
    )
    def test_the_row_and_its_field_are_named(self, world, monkeypatch, change: dict[str, Any], entry: str) -> None:
        finished = self._refused(world, monkeypatch, _archive_bytes(**change))

        assert finished.failure_entries == [entry]

    def test_a_row_one_of_two_bound_models_refuses(self, world, monkeypatch) -> None:
        from pydantic import BaseModel

        from app.domain.engines import tenant_document_check
        from app.domain.models.site import Site

        class SiteColour(BaseModel):
            colour: int = 0

        models = {**tenant_document_check.DOCUMENT_MODELS, "sites": (Site, SiteColour)}
        monkeypatch.setattr(tenant_document_check, "DOCUMENT_MODELS", models)
        # Site ignores the unknown ``colour``; SiteColour refuses its value - one refusing model refuses the row.
        finished = self._refused(world, monkeypatch, _archive_bytes(site={"colour": _FORGED}))

        assert finished.failure_entries == ["sites/s1: colour"]

    def test_the_entries_are_capped_at_200(self, world, monkeypatch) -> None:
        plants = [_plant_row(f"p{i:03d}", failure_cause_class=_FORGED) for i in range(250)]

        finished = self._refused(world, monkeypatch, _archive_bytes(plants=plants))

        assert len(finished.failure_entries) == 200
        assert finished.failure_entries[0] == "plant_instances/p000: failure_cause_class"

    @pytest.mark.parametrize(
        ("tenant", "entry"),
        [
            ({"slug": "garden", "settings": {}}, "tenant.json: name"),
            (
                {"name": "Garden", "slug": "garden", "description": [_FORGED], "settings": {}},
                "tenant.json: description",
            ),
            ({"name": "Garden", "slug": "garden", "settings": _FORGED}, "tenant.json: settings"),
        ],
        ids=["no-name", "description-type", "settings-type"],
    )
    def test_tenant_json_is_refused_naming_the_field(self, world, monkeypatch, tenant: dict[str, Any], entry: str):
        """acceptance-6 — in the background check, before the tenant service is asked to found anything."""
        finished = self._refused(world, monkeypatch, _archive_bytes(tenant=tenant))

        assert finished.failure_entries == [entry]

    def test_the_check_keeps_the_run_alive(self, world, monkeypatch) -> None:
        """The stale sweep ends a run whose heartbeat stopped; the check beats while it reads (here: every row)."""
        from app.domain.engines import tenant_document_check

        def touches(every: int) -> int:
            service = world.build()
            monkeypatch.setattr(service, "import_archive", _imported)
            monkeypatch.setattr(tenant_document_check, "BEAT_EVERY_ROWS", every)
            beats: list[str] = []
            real = service._touch_import
            monkeypatch.setattr(service, "_touch_import", lambda key: (beats.append(key), real(key)))
            finished = _run(service, _archive_bytes(plants=[_plant_row(f"p{i}") for i in range(3)]))
            assert finished.status == "completed", finished.failure_entries
            return len(beats)

        # One site and three plants, in the pre-check and once more in the started run (F-17).
        assert touches(1) - touches(10**9) == 8


class TestTheFoundingTakesTenantJsonAsStated:
    """acceptance-6 — the silent defaults (``None``, ``{}``, "Imported garden") are gone."""

    def _archive(self, tenant: dict[str, Any]) -> Any:
        from app.domain.engines.tenant_export_engine import read_tenant_archive

        return read_tenant_archive(io.BytesIO(_archive_bytes(tenant=tenant)))

    def test_a_direct_call_with_a_tenant_json_without_name_founds_nothing(self, world) -> None:
        service = world.build()

        with pytest.raises(TenantImportRefusedError) as caught:
            run_async(
                service.import_archive(
                    self._archive({"slug": "garden", "description": 7, "settings": []}),
                    actor_user_key="u-admin",
                    member_grants={},
                    plan_key="standard",
                )
            )

        assert caught.value.error_code == "IMPORT_DOCUMENT_INVALID"
        assert _reasons_of(caught.value) == [
            "tenant.json: name",
            "tenant.json: description",
            "tenant.json: settings",
        ]
        assert world.tenant_service.founded == []

    def test_the_founding_gets_the_values_the_archive_states(self, world, monkeypatch) -> None:
        service = world.build()
        asked: list[dict[str, Any]] = []

        def found(**kwargs: Any) -> None:
            asked.append(kwargs)
            raise _FoundedError(kwargs["tenant_key"])

        monkeypatch.setattr(world.tenant_service, "found_imported_tenant", found)
        tenant = {
            "name": "Kleingarten",
            "slug": "kg",
            "description": "Parzelle 12",
            "settings": {"ai_daily_tip_enabled": False, "record_keeping": "legacy"},
        }

        with pytest.raises(_FoundedError):
            run_async(
                service.import_archive(
                    self._archive(tenant), actor_user_key="u-admin", member_grants={}, plan_key="standard"
                )
            )

        assert len(asked) == 1
        assert (asked[0]["name"], asked[0]["slug_hint"], asked[0]["description"]) == (
            "Kleingarten",
            "kg",
            "Parzelle 12",
        )
        assert asked[0]["settings"] == {"ai_daily_tip_enabled": False}  # record_keeping is declared anew (DEC-30)


def _reasons_of(exc: KamerplanterError) -> list[str]:
    return [str(detail["reason"]) for detail in exc.details]


# ── F-17 (#3140) — pre-check, confirmation and start ─────────────────


#: Two archived members; the archive's roles are a pre-selection, never a grant (SEC-003).
_TWO_MEMBERS = [
    {
        "user_key": "old-lead",
        "display_name": "Old Lead",
        "role": "lead",
        "admin_scopes": ["management"],
        "joined_at": "2026-01-01",
    },
    {"user_key": "old-grower", "display_name": "Old Grower", "role": "grower", "joined_at": "2026-02-01"},
]

#: The first member mapped as viewer: no mapped lead with management, so the acting admin owns the new tenant.
_VIEWER_ONLY = {"old-lead": {"email": "lead@example.com", "role": "viewer", "admin_scopes": []}}


class _RecordingImport:
    """``import_archive`` that records who acts and what it imports, and writes nothing."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, archive: Any, **kwargs: Any) -> Any:
        from app.domain.models.tenant_export import TenantImportOutcome

        self.calls.append({"archive": archive, **kwargs})
        return TenantImportOutcome(tenant_key="t-new")


def _confirm(service: TenantExportService, import_key: str, requester: User, **factors: Any) -> Any:
    return service.confirm_tenant_import(
        import_key,
        requester=requester,
        authenticated_with_api_key=False,
        factors=StepUpFactors(**(factors or {"password": "right"})),
        client_ip=None,
    )


class TestThePreCheckShowsTheArchiveAndFoundsNothing:
    """acceptance-1 — the upload stores a pre-check record; the worker fills origin, signature and members."""

    def test_the_precheck_fills_origin_verified_and_members(self, world) -> None:
        service = world.build(signing_key=SIGNING_KEY)
        uploaded = _upload(service, _archive_bytes(members=_TWO_MEMBERS))
        assert (uploaded.status, uploaded.source_name, uploaded.member_preview) == ("pending", None, [])

        checked = run_async(service.run_import(uploaded.key or ""))

        assert checked is not None and checked.status == "awaiting_start"
        assert (checked.source_name, checked.source_slug, checked.verified) == ("Garden", "garden", True)
        assert [(m.user_key, m.display_name, m.role, m.admin_scopes) for m in checked.member_preview] == [
            ("old-lead", "Old Lead", "lead", ["management"]),
            ("old-grower", "Old Grower", "grower", []),
        ]
        # No tenant before the start; the upload is kept for it.
        assert world.tenant_service.founded == [] and checked.target_tenant_key is None
        assert (
            world.storage.objects[checked.upload_storage_key or ""]
            == world.storage.objects[f"tenant-imports/{checked.key}.zip"]
        )
        assert checked.member_grants == [] and checked.started_by_user_key is None

    def test_a_second_delivery_of_the_task_changes_nothing(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())

        again = run_async(service.run_import(checked.key or ""))

        assert again == checked
        assert world.tenant_service.founded == []

    def test_the_preview_texts_are_printable_and_bounded(self, world) -> None:
        members = [{"user_key": "old-lead", "display_name": "Ev‮il\x1b[31m" + "x" * 400, "role": "lead"}]
        checked = _prechecked(world.build(), _archive_bytes(members=members))

        (member,) = checked.member_preview
        assert member.display_name is not None and member.display_name.startswith("Evil[31m")
        assert len(member.display_name) <= 256

    def test_the_names_are_never_logged_or_audited(self, world) -> None:
        import structlog

        service = world.build()
        with structlog.testing.capture_logs() as logs:
            checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
            _confirm(service, checked.key or "", ADMIN_B)
            service.get_import(checked.key or "", requester=ADMIN_B)
        assert "Old Lead" not in repr(logs) + repr(world.audit.rows)


class TestTheConfirmingAdminStartsWithinTheHour:
    """acceptance-2 — the uploader starts from the preview without a new upload and without new factors."""

    def test_the_uploader_starts_59_minutes_after_the_step_up(self, world, monkeypatch) -> None:
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        data = _archive_bytes(members=_TWO_MEMBERS)
        checked = _prechecked(service, data)
        stored_key = checked.upload_storage_key
        world.clock.now = NOW + timedelta(minutes=59)

        started = _start(service, checked.key or "", OWNER_MAPPING)

        assert started.status == "queued"
        assert len(world.step_up.calls) == 1  # the upload's step-up only: the start sends no factors
        assert started.upload_storage_key == stored_key  # the stored upload is the one the run imports
        finished = run_async(service.run_import(started.key or ""))
        assert finished is not None and finished.status == "completed"
        (call,) = recording.calls
        assert call["actor_user_key"] == "u-admin"
        assert [m.user_key for m in call["archive"].members] == ["old-lead", "old-grower"]
        # Completed: the upload is gone, and with it the names, grants and confirmations.
        assert stored_key not in world.storage.objects
        assert (finished.member_preview, finished.member_grants, finished.confirmations) == ([], [], [])

    def test_the_run_refuses_an_upload_that_changed_since_the_confirmation(self, world, monkeypatch) -> None:
        """The start is bound to the archive's hash: other bytes in the storage are not imported."""
        service = world.build()
        monkeypatch.setattr(service, "import_archive", _RecordingImport())
        started = _import(service, _archive_bytes())

        stored_key = started.upload_storage_key or ""
        world.storage.objects[stored_key] = _archive_bytes(site={"name": "Swapped"})

        finished = run_async(service.run_import(started.key or ""))

        assert finished is not None
        # Other bytes never become startable: the record ends failed and the stored object goes.
        assert (finished.status, finished.failure_reason) == ("failed", "IMPORT_CHECKSUM_MISMATCH")
        assert stored_key not in world.storage.objects


class TestNamesAndStartNeedAnOwnFreshConfirmation:
    """acceptance-3 — D2 and decision B: one hour, bound to the admin who confirmed."""

    def test_another_admin_sees_no_names_and_cannot_start(self, world) -> None:
        import hashlib

        service = world.build()
        data = _archive_bytes(members=_TWO_MEMBERS)
        checked = _prechecked(service, data)

        view = service.get_import(checked.key or "", requester=ADMIN_B)
        assert (view.members_visible, view.confirmed_until) == (False, None)
        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", OWNER_MAPPING, requester=ADMIN_B)

        assert (refused.value.error_code, refused.value.status_code) == ("IMPORT_CONFIRMATION_REQUIRED", 401)
        row = world.audit.rows[-1]
        assert (row["outcome"], row["actor_user_key"], row["archive_sha256"]) == (
            "refused:IMPORT_CONFIRMATION_REQUIRED",
            "u-admin-b",
            hashlib.sha256(data).hexdigest(),
        )
        assert world.imports.rows[checked.key or ""].status == "awaiting_start"

    def test_the_uploader_after_61_minutes_sees_no_names_and_cannot_start(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        assert service.get_import(checked.key or "", requester=ADMIN).confirmed_until == NOW + timedelta(hours=1)
        world.clock.now = NOW + timedelta(minutes=61)

        assert service.get_import(checked.key or "", requester=ADMIN).members_visible is False
        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", OWNER_MAPPING)
        assert refused.value.error_code == "IMPORT_CONFIRMATION_REQUIRED"

    def test_an_own_confirmation_grants_names_and_start_for_one_hour(self, world, monkeypatch) -> None:
        import hashlib

        service = world.build()
        monkeypatch.setattr(service, "import_archive", _RecordingImport())
        data = _archive_bytes(members=_TWO_MEMBERS)
        checked = _prechecked(service, data)
        world.clock.now = NOW + timedelta(minutes=30)

        confirmed = _confirm(service, checked.key or "", ADMIN_B)

        target = "archive:" + hashlib.sha256(data).hexdigest()[:32]
        assert world.step_up.calls[-1] == {"user": "u-admin-b", "action": "tenant_import", "target": target}
        assert (confirmed.members_visible, confirmed.confirmed_until) == (True, NOW + timedelta(minutes=90))
        assert world.audit.rows[-1]["outcome"] == "confirmed"
        # The uploader's own confirmation is untouched by another admin's.
        assert service.get_import(checked.key or "", requester=ADMIN).members_visible is True
        world.clock.now = NOW + timedelta(minutes=89)
        assert _start(service, checked.key or "", OWNER_MAPPING, requester=ADMIN_B).status == "queued"

    def test_a_failed_confirmation_grants_nothing_and_is_audited(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())

        with pytest.raises(UnauthorizedError):
            _confirm(service, checked.key or "", ADMIN_B, password="wrong")

        assert world.imports.rows[checked.key or ""].confirmations[-1].confirmed_by_user_key == "u-admin"
        assert world.audit.rows[-1]["outcome"] == "refused:UNAUTHORIZED"

    def test_an_account_without_a_password_confirms_with_a_code_mailed_for_the_archive(self, world) -> None:
        """The real verifier: a code issued for this archive's target confirms; one for another archive does not."""
        import hashlib

        from app.data_access.external.step_up_code_store import MemoryStepUpCodeStore
        from app.data_access.external.step_up_throttle import MemoryStepUpThrottleStore
        from app.domain.services.step_up_service import StepUpVerifier
        from tests.support.step_up import AdmitEveryTarget

        verifier = StepUpVerifier(
            MemoryStepUpThrottleStore(),
            code_store=MemoryStepUpCodeStore(),
            reauth_store=MemoryStepUpCodeStore(),
            code_secret="s" * 32,
            target_policy=AdmitEveryTarget(),
        )
        assert ADMIN_B.password_hash is None
        data = _archive_bytes()
        checked = _prechecked(world.build(), data)
        service = world.build()
        service._step_up = verifier
        target = "archive:" + hashlib.sha256(data).hexdigest()[:32]

        other, _ = verifier.issue_code(
            ADMIN_B,
            action="tenant_import",
            target="archive:" + "0" * 32,
            authenticated_with_api_key=False,
            client_ip=None,
        )
        with pytest.raises(UnauthorizedError):
            _confirm(service, checked.key or "", ADMIN_B, code=other)
        verifier._code_store = MemoryStepUpCodeStore()  # past the one-minute wait for a second code
        code, _ = verifier.issue_code(
            ADMIN_B, action="tenant_import", target=target, authenticated_with_api_key=False, client_ip=None
        )

        assert _confirm(service, checked.key or "", ADMIN_B, code=code).members_visible is True

    def test_a_record_past_its_precheck_failure_cannot_be_confirmed(self, world) -> None:
        service = world.build()
        failed = _prechecked(service, _corrupt_zip())
        assert failed.status == "failed"

        with pytest.raises(KamerplanterError) as refused:
            _confirm(service, failed.key or "", ADMIN_B)
        assert (refused.value.error_code, refused.value.status_code) == ("IMPORT_NOT_STARTABLE", 409)
        assert world.step_up.calls[-1]["user"] == "u-admin"  # no step-up was asked of the refused admin


class TestTheStarterIsTheActingAdmin:
    """acceptance-4 — upload by A, confirmation and start by B: B acts, A stays the uploader."""

    def _started_by_b(self, world, service: TenantExportService, mapping: dict[str, Any]) -> TenantImportRequest:
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        _confirm(service, checked.key or "", ADMIN_B)
        return _start(service, checked.key or "", mapping, requester=ADMIN_B)

    def test_the_starter_is_actor_and_owner_and_the_uploader_stays(self, world, monkeypatch) -> None:
        service = world.build()
        asked: list[dict[str, Any]] = []

        def found(**kwargs: Any) -> None:
            asked.append(kwargs)
            raise _FoundedError(kwargs["tenant_key"])

        monkeypatch.setattr(world.tenant_service, "found_imported_tenant", found)
        started = self._started_by_b(world, service, _VIEWER_ONLY)
        assert (started.requested_by_user_key, started.started_by_user_key) == ("u-admin", "u-admin-b")

        run_async(service.run_import(started.key or ""))

        (founding,) = asked
        assert (founding["actor_user_key"], founding["owner_user_key"]) == ("u-admin-b", "u-admin-b")
        assert world.imports.rows[started.key or ""].requested_by_user_key == "u-admin"

    def test_tenant_imported_names_the_starter(self, world, monkeypatch) -> None:
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        started = self._started_by_b(world, service, OWNER_MAPPING)

        finished = run_async(service.run_import(started.key or ""))

        assert finished is not None and finished.status == "completed"
        assert recording.calls[0]["actor_user_key"] == "u-admin-b"
        imported = [r for r in world.audit.rows if r["action"] == SecurityAuditAction.TENANT_IMPORTED]
        assert [r["actor_user_key"] for r in imported] == ["u-admin-b"]
        assert (finished.requested_by_user_key, finished.started_by_user_key) == ("u-admin", "u-admin-b")

    def test_a_failed_run_is_audited_with_the_starter(self, world) -> None:
        service = world.build()  # the double's founding raises: the run fails after the start
        started = self._started_by_b(world, service, _VIEWER_ONLY)

        run_async(service.run_import(started.key or ""))

        row = world.audit.rows[-1]
        assert (row["outcome"], row["actor_user_key"]) == ("failed:IMPORT_FAILED", "u-admin-b")


class TestTheRoleIsTheStartsNeverTheArchives:
    """acceptance-5 — SEC-003: the archive says lead with management; the start says viewer, and viewer it is."""

    def test_the_grant_follows_the_start_request(self, world, monkeypatch) -> None:
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        assert checked.member_preview[0].role == "lead"

        started = _start(service, checked.key or "", _VIEWER_ONLY)
        run_async(service.run_import(started.key or ""))

        grant = recording.calls[0]["member_grants"]["old-lead"]
        assert (grant.account_key, grant.role, grant.admin_scopes) == ("u-lead", TenantRole.VIEWER, [])
        assert "old-grower" not in recording.calls[0]["member_grants"]  # unmapped: pseudonymised by the import


class TestARefusedOrFailedStartLeavesTheRecordStartable:
    """acceptance-6 — nothing founded, the code in the audit, the same record startable without a new upload."""

    @pytest.mark.parametrize(
        ("mapping", "plan_key", "code", "rows"),
        [
            ({}, "no-such-plan", "VALIDATION_ERROR", None),
            (
                {
                    "old-lead": {"email": "lead@example.com", "role": "lead"},
                    "old-grower": {"email": "nobody@example.com", "role": "grower"},
                    "ghost": {"email": "grower@example.com", "role": "grower"},
                },
                None,
                "IMPORT_MEMBER_NOT_FOUND",
                ["ghost", "old-grower"],
            ),
            (
                {"old-lead": {"email": "grower@example.com", "role": "gardener"}},
                None,
                "IMPORT_MEMBER_NOT_FOUND",
                ["old-lead"],
            ),
        ],
        ids=["unknown-plan", "no-account-and-no-member", "invalid-role"],
    )
    def test_a_refused_start_founds_nothing_and_stays_startable(
        self, world, monkeypatch, mapping: dict[str, Any], plan_key: str | None, code: str, rows: list[str] | None
    ) -> None:
        """Rewritten from F-15's request-time test: plan and mapping are the start's refusals now."""
        import hashlib

        service = world.build()
        monkeypatch.setattr(service, "import_archive", _RecordingImport())
        data = _archive_bytes(members=_TWO_MEMBERS)
        checked = _prechecked(service, data)

        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", mapping, plan_key=plan_key)

        assert refused.value.error_code == code
        if rows is not None:
            assert [detail["reason"] for detail in refused.value.details] == rows
        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.member_grants, kept.upload_storage_key) == (
            "awaiting_start",
            [],
            checked.upload_storage_key,
        )
        assert world.tenant_service.founded == []
        row = world.audit.rows[-1]
        assert (row["outcome"], row["archive_sha256"]) == (f"refused:{code}", hashlib.sha256(data).hexdigest())
        # The same record starts once the request is right — no new upload, no new step-up.
        assert _start(service, checked.key or "", OWNER_MAPPING).status == "queued"
        assert len(world.step_up.calls) == 1

    def test_a_run_that_fails_after_the_start_keeps_the_upload_and_starts_again(self, world, monkeypatch) -> None:
        service = world.build()  # the double's founding raises: an induced failure after the start
        started = _import(service, _archive_bytes(), OWNER_MAPPING)

        failed = run_async(service.run_import(started.key or ""))

        assert failed is not None
        assert (failed.status, failed.failure_reason, failed.target_tenant_key) == (
            "awaiting_start",
            "IMPORT_FAILED",
            None,
        )
        assert failed.upload_storage_key in world.storage.objects
        assert failed.member_grants == []
        assert world.audit.rows[-1]["outcome"] == "failed:IMPORT_FAILED"
        # Started again from the same record, this time the run goes through.
        monkeypatch.setattr(service, "import_archive", _RecordingImport())
        again = _start(service, started.key or "", OWNER_MAPPING)
        assert (again.status, again.failure_reason) == ("queued", None)
        finished = run_async(service.run_import(again.key or ""))
        assert finished is not None and finished.status == "completed"

    def test_a_half_tenant_blocks_the_start_until_the_sweep_has_erased_it(self, world, monkeypatch) -> None:
        from app.domain.services.tenant_export_service import ImportCleanupPendingError

        service = world.build()
        started = _import(service, _archive_bytes(), OWNER_MAPPING)
        world.tenants.by_key["t-half"] = Tenant(
            _key="t-half", name="Half", slug="half", owner_user_key="u-admin", status=TenantStatus.IMPORTING
        )

        async def incomplete_rollback(*_: Any, **__: Any) -> Any:
            raise ImportCleanupPendingError("t-half", "IMPORT_FAILED")

        monkeypatch.setattr(service, "import_archive", incomplete_rollback)
        pending = run_async(service.run_import(started.key or ""))

        assert pending is not None and (pending.status, pending.target_tenant_key) == ("cleanup_pending", "t-half")
        assert pending.upload_storage_key in world.storage.objects
        with pytest.raises(KamerplanterError) as refused:
            _start(service, started.key or "", OWNER_MAPPING)
        assert refused.value.error_code == "IMPORT_NOT_STARTABLE"

        del world.tenants.by_key["t-half"]  # what the sweep's erasure does to the tenant
        run_async(service.expire())

        cleaned = world.imports.rows[started.key or ""]
        assert (cleaned.status, cleaned.failure_reason, cleaned.target_tenant_key) == (
            "awaiting_start",
            "IMPORT_FAILED",
            None,
        )
        assert world.tenant_service.erased == ["t-half"]
        assert _start(service, started.key or "", OWNER_MAPPING).status == "queued"

    def test_two_admins_starting_at_once_start_one_run(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        _confirm(service, checked.key or "", ADMIN_B)
        assert _start(service, checked.key or "", OWNER_MAPPING).status == "queued"

        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", OWNER_MAPPING, requester=ADMIN_B)
        assert refused.value.error_code == "IMPORT_NOT_STARTABLE"

    def test_two_admins_starting_at_once_the_compare_and_set_lets_one_through(self, world, monkeypatch) -> None:
        """SCR-005 — both read ``awaiting_start``; the other start lands between this read and this write."""
        dispatched: list[str] = []
        service = world.build(dispatch_import=dispatched.append)
        checked = _prechecked(service, _archive_bytes())
        _confirm(service, checked.key or "", ADMIN_B)
        real_get = world.imports.get
        # The grants as a start before #3229 stored them ({archive key: grant}): still read as the list they are now.
        others = {"old-lead": {"account_key": "u-lead", "role": "lead", "admin_scopes": ["management"]}}

        def read_then_started_by_the_other(key: str) -> Any:
            row = real_get(key)
            world.imports.update_fields(
                key, {"status": "queued", "started_by_user_key": "u-admin", "member_grants": others}
            )
            return row

        monkeypatch.setattr(world.imports, "get", read_then_started_by_the_other)
        dispatched.clear()

        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", VIEWER_MAPPING, requester=ADMIN_B)

        assert (refused.value.error_code, refused.value.status_code) == ("IMPORT_NOT_STARTABLE", 409)
        assert dispatched == []  # no second run
        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.started_by_user_key, kept.grants_by_archive_key()["old-lead"].role) == (
            "queued",
            "u-admin",
            "lead",
        )
        row = world.audit.rows[-1]
        assert (row["outcome"], row["actor_user_key"]) == ("refused:IMPORT_NOT_STARTABLE", "u-admin-b")
        assert not any(r["outcome"] == "started" for r in world.audit.rows)

    def test_an_entry_the_account_erasure_anonymised_is_refused_by_the_start(self, world) -> None:
        """SCR-002 — ``_anonymized`` names nobody: the start refuses the row, not the run, and the record waits."""
        dispatched: list[str] = []
        service = world.build(dispatch_import=dispatched.append)
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        preview = [member.model_dump() for member in checked.member_preview]
        preview[0]["user_key"] = ANONYMIZED_MARKER  # what the erasure executor writes into the subject's entry
        world.imports.update_fields(checked.key or "", {"member_preview": preview})
        dispatched.clear()
        mapping = {ANONYMIZED_MARKER: {"email": "lead@example.com", "role": "lead", "admin_scopes": ["management"]}}

        with pytest.raises(TenantImportRefusedError) as refused:
            _start(service, checked.key or "", mapping)

        assert refused.value.error_code == "IMPORT_MEMBER_NOT_FOUND"
        assert _reasons_of(refused.value) == [ANONYMIZED_MARKER]
        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.member_grants, kept.started_by_user_key) == ("awaiting_start", [], None)
        assert dispatched == []
        assert world.audit.rows[-1]["outcome"] == "refused:IMPORT_MEMBER_NOT_FOUND"


# ── F-17 security review (#3140, PR #3208) ───────────────────────────


class TestTheSweepTakesOnlyARecordNobodyRevived:
    """SEC-001 — the sweep works on a snapshot; a record revived before it is processed is left alone."""

    def _sweep_with_a_revival(self, world, service: TenantExportService, revive: Any) -> dict[str, int]:
        """``expire`` whose stale snapshot is taken first and *revive* runs before the sweep processes it."""
        real = world.imports.list_stale_active

        def snapshot_then_revive(before: datetime) -> list[TenantImportRequest]:
            taken = real(before)
            revive()
            return taken

        world.imports.list_stale_active = snapshot_then_revive
        try:
            return run_async(service.expire())
        finally:
            world.imports.list_stale_active = real

    def test_a_waiting_record_started_between_snapshot_and_expiry_is_left_alone(self, world) -> None:
        """F-33: the expiry claims by compare-and-set too — a start that landed after its snapshot keeps its run."""
        service = world.build()
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        world.clock.now = NOW + timedelta(hours=23, minutes=59)
        _confirm(service, checked.key or "", ADMIN)
        _start(service, checked.key or "", OWNER_MAPPING)
        world.imports.update_fields(checked.key or "", {"status": "awaiting_start"})  # as the snapshot read it
        world.clock.now = NOW + timedelta(hours=24, minutes=1)
        real = world.imports.list_expiry_due

        def snapshot_then_started(before: datetime) -> list[TenantImportRequest]:
            taken = real(before)
            world.imports.update_fields(checked.key or "", {"status": "queued"})
            return taken

        world.imports.list_expiry_due = snapshot_then_started
        try:
            result = run_async(service.expire())
        finally:
            world.imports.list_expiry_due = real

        assert result["expired_imports"] == 0
        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.failure_reason, kept.started_by_user_key) == ("queued", None, "u-admin")
        assert kept.upload_storage_key in world.storage.objects
        assert kept.member_preview and kept.member_grants

    def test_a_run_whose_heartbeat_came_back_is_left_alone(self, world) -> None:
        service = world.build()
        started = _import(service, _archive_bytes(), OWNER_MAPPING)
        world.imports.update_fields(started.key or "", {"status": "running"})
        world.clock.now = NOW + timedelta(hours=7)

        def beat() -> None:
            world.imports.update_fields(started.key or "", {"updated_at": world.clock.now})

        assert self._sweep_with_a_revival(world, service, beat)["abandoned_imports"] == 0
        assert world.imports.rows[started.key or ""].status == "running"
        assert started.upload_storage_key in world.storage.objects

    def test_a_run_that_lost_its_record_to_the_sweep_writes_nothing_more(self, world, monkeypatch) -> None:
        """The sweep took the record while the run imported: the run's failure is not written over it."""
        service = world.build()
        started = _import(service, _archive_bytes(), OWNER_MAPPING)
        swept = {"status": "cleanup_pending", "failure_reason": "IMPORT_ABANDONED"}

        async def swept_meanwhile(*_: Any, **__: Any) -> Any:
            world.imports.update_fields(started.key or "", swept)
            raise RuntimeError("connection lost")

        monkeypatch.setattr(service, "import_archive", swept_meanwhile)
        audited = len(world.audit.rows)

        left = run_async(service.run_import(started.key or ""))

        assert left is not None and (left.status, left.failure_reason) == ("cleanup_pending", "IMPORT_ABANDONED")
        assert len(world.audit.rows) == audited
        assert started.upload_storage_key in world.storage.objects

    def test_a_heartbeat_after_the_takeover_stops_the_run_before_it_founds(self, world, monkeypatch) -> None:
        service = world.build()
        started = _import(service, _archive_bytes(), OWNER_MAPPING)
        real_verify = service._verified_archive

        def verify_then_swept(buffer: Any, *, heartbeat: Any = None) -> Any:
            archive = real_verify(buffer, heartbeat=heartbeat)
            world.imports.update_fields(started.key or "", {"status": "cleanup_pending"})
            return archive

        monkeypatch.setattr(service, "_verified_archive", verify_then_swept)
        founded: list[Any] = []
        monkeypatch.setattr(service, "import_archive", lambda *a, **k: founded.append(a))

        run_async(service.run_import(started.key or ""))

        assert founded == []
        assert world.imports.rows[started.key or ""].status == "cleanup_pending"


class TestTheSweepCountsOnlyWhatItEnded:
    """SCR-010 — a cleanup whose return to the start lost its record to another writer is not counted."""

    def test_a_cleanup_whose_return_lost_its_record_is_not_counted(self, world, monkeypatch) -> None:
        from app.domain.services.tenant_export_service import ImportCleanupPendingError

        service = world.build()
        started = _import(service, _archive_bytes(), OWNER_MAPPING)
        world.tenants.by_key["t-half"] = Tenant(
            _key="t-half", name="Half", slug="half", owner_user_key="u-admin", status=TenantStatus.IMPORTING
        )

        async def incomplete_rollback(*_: Any, **__: Any) -> Any:
            raise ImportCleanupPendingError("t-half", "IMPORT_FAILED")

        monkeypatch.setattr(service, "import_archive", incomplete_rollback)
        pending = run_async(service.run_import(started.key or ""))
        assert pending is not None and pending.status == "cleanup_pending"
        del world.tenants.by_key["t-half"]  # the sweep's erasure took the tenant
        real_transition = world.imports.transition

        def another_writer_first(key: str, **kwargs: Any) -> Any:
            if kwargs["fields"].get("status") == "awaiting_start":
                world.imports.update_fields(key, {"status": "failed"})
            return real_transition(key, **kwargs)

        monkeypatch.setattr(world.imports, "transition", another_writer_first)

        assert run_async(service.expire())["abandoned_imports"] == 0
        assert world.imports.rows[started.key or ""].status == "failed"


class TestTheOriginStaysForTheList:
    """F-33 acceptance-1 — the origin is the list's source column: it outlives the run (until R-40 purges the record),
    the member names do not (it supersedes the origin half of F-17 review SEC-002)."""

    def test_an_expired_and_a_completed_record_keep_the_origin_and_drop_the_names(self, world, monkeypatch) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        assert checked.source_name == "Garden"
        world.clock.now = NOW + timedelta(hours=24)
        run_async(service.expire())
        ended = world.imports.rows[checked.key or ""]
        assert (ended.status, ended.source_name, ended.source_slug, ended.member_preview) == (
            "expired",
            "Garden",
            "garden",
            [],
        )

        monkeypatch.setattr(service, "import_archive", _RecordingImport())
        finished = _run(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)
        assert (finished.status, finished.source_name, finished.source_slug, finished.member_preview) == (
            "completed",
            "Garden",
            "garden",
            [],
        )


class TestAPersonalGardensOriginEndsWithItsOwnersAccount:
    """F-33 review S-1 — a personal garden is named after its owner: the record keeps that name only next to the
    owner's key, which the account erasure matches (``ANONYMIZE_COLLECTIONS``)."""

    _PERSONAL = {"name": "Old Lead", "slug": "old-lead", "tenant_type": "personal", "settings": {}}

    def test_a_personal_source_keeps_its_owners_key_beside_the_origin(self, world) -> None:
        checked = _prechecked(world.build(), _archive_bytes(members=_TWO_MEMBERS, tenant=self._PERSONAL))
        assert (checked.source_name, checked.source_slug, checked.source_owner_user_key) == (
            "Old Lead",
            "old-lead",
            "old-lead",
        )

    def test_a_shared_garden_names_no_owner(self, world) -> None:
        checked = _prechecked(world.build(), _archive_bytes(members=_TWO_MEMBERS))
        assert (checked.source_name, checked.source_owner_user_key) == ("Garden", None)

    def test_a_personal_source_without_exactly_one_lead_keeps_no_origin(self, world) -> None:
        two_leads = [dict(member, role="lead") for member in _TWO_MEMBERS]
        for members in (two_leads, [_TWO_MEMBERS[1]]):
            checked = _prechecked(world.build(), _archive_bytes(members=members, tenant=self._PERSONAL))
            assert checked.status == "awaiting_start"
            assert (checked.source_name, checked.source_slug, checked.source_owner_user_key) == (None, None, None)

    def test_the_account_erasure_empties_the_origin_of_the_owners_records(self) -> None:
        from app.domain.engines.erasure_engine import ErasureEngine

        rule = next(
            rule
            for rule in ErasureEngine.ANONYMIZE_COLLECTIONS
            if (rule.collection, rule.user_field) == ("tenant_import_requests", "source_owner_user_key")
        )
        assert rule.clear_fields == ["source_name", "source_slug"]


class TestTheRunChecksTheAccountsAgain:
    """SEC-003 — what the start resolved is checked again when the run begins."""

    def test_a_mapped_account_deactivated_since_the_start_returns_the_record_to_its_start(
        self, world, monkeypatch
    ) -> None:
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        started = _import(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)
        service._users.by_key["u-lead"] = LEAD.model_copy(update={"is_active": False})

        returned = run_async(service.run_import(started.key or ""))

        assert returned is not None
        assert (returned.status, returned.failure_reason, returned.failure_entries) == (
            "awaiting_start",
            "IMPORT_MEMBER_NOT_FOUND",
            ["old-lead"],
        )
        assert recording.calls == [] and returned.upload_storage_key in world.storage.objects

    def test_a_grant_whose_account_was_erased_returns_the_record_to_its_start(self, world, monkeypatch) -> None:
        """#3229 — the erasure wrote the marker into the grant's account: the run refuses it, it does not crash."""
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        started = _import(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)
        # The lead's account is mapped from another archive member here, so only the grant's account names it.
        _erase_from_the_import_record(world, started.key or "", "u-lead")
        del service._users.by_key["u-lead"]
        erased = world.imports.rows[started.key or ""].member_grants
        assert [(g.archive_key, g.account_key) for g in erased] == [("old-lead", ANONYMIZED_MARKER)]

        returned = run_async(service.run_import(started.key or ""))

        assert returned is not None
        assert (returned.status, returned.failure_reason, returned.failure_entries, returned.member_grants) == (
            "awaiting_start",
            "IMPORT_MEMBER_NOT_FOUND",
            ["old-lead"],
            [],
        )
        assert recording.calls == []

    def test_a_grant_for_an_erased_archive_member_returns_the_record_to_its_start(self, world, monkeypatch) -> None:
        """#3229 — the grant's archive key was the erased account's: the run finds no such member and says so."""
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        started = _import(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)
        _erase_from_the_import_record(world, started.key or "", "old-lead")
        erased = world.imports.rows[started.key or ""].member_grants
        assert [(g.archive_key, g.account_key) for g in erased] == [(ANONYMIZED_MARKER, "u-lead")]

        returned = run_async(service.run_import(started.key or ""))

        assert returned is not None
        assert (returned.status, returned.failure_reason, returned.failure_entries) == (
            "awaiting_start",
            "IMPORT_MEMBER_NOT_FOUND",
            [ANONYMIZED_MARKER],
        )
        assert "old-lead" not in returned.model_dump_json()
        assert recording.calls == []

    def test_an_archive_line_carrying_the_marker_does_not_take_an_erased_grant(self, world, monkeypatch) -> None:
        """#3229 — a re-keyed grant is refused even when the archive lists a member under the marker's name."""
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        marked = {**_TWO_MEMBERS[1], "user_key": ANONYMIZED_MARKER}
        started = _import(service, _archive_bytes(members=[_TWO_MEMBERS[0], marked]), OWNER_MAPPING)
        _erase_from_the_import_record(world, started.key or "", "old-lead")

        returned = run_async(service.run_import(started.key or ""))

        assert returned is not None
        assert (returned.failure_reason, returned.failure_entries) == ("IMPORT_MEMBER_NOT_FOUND", [ANONYMIZED_MARKER])
        assert recording.calls == []

    def test_the_refusal_an_erased_member_left_names_them_no_more(self, world, monkeypatch) -> None:
        """#3229 — ``failure_entries`` of a refused run lists the archive key; the erasure replaces it there too."""
        service = world.build()
        monkeypatch.setattr(service, "import_archive", _RecordingImport())
        started = _import(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)
        service._users.by_key["u-lead"] = LEAD.model_copy(update={"is_active": False})
        returned = run_async(service.run_import(started.key or ""))
        assert returned is not None and returned.failure_entries == ["old-lead"]

        _erase_from_the_import_record(world, started.key or "", "old-lead")

        assert world.imports.rows[started.key or ""].failure_entries == [ANONYMIZED_MARKER]

    def test_a_starter_no_longer_platform_admin_returns_the_record_with_forbidden(self, world, monkeypatch) -> None:
        service = world.build()
        recording = _RecordingImport()
        monkeypatch.setattr(service, "import_archive", recording)
        started = _import(service, _archive_bytes(), OWNER_MAPPING)
        service._memberships.rows = [
            m for m in service._memberships.rows if not (m.user_key == "u-admin" and m.tenant_key == "platform")
        ]

        returned = run_async(service.run_import(started.key or ""))

        assert returned is not None and (returned.status, returned.failure_reason) == ("awaiting_start", "FORBIDDEN")
        assert recording.calls == []
        assert world.audit.rows[-1]["outcome"] == "failed:FORBIDDEN"


class TestAStartTheBrokerRefusedWaitsAgain:
    """SEC-004 — a start whose dispatch failed answers 503 and leaves the record startable."""

    def test_a_failed_dispatch_returns_the_record_to_its_start(self, world) -> None:
        from app.common.exceptions import ImportDispatchFailedError

        calls: list[str] = []

        def broker_down_at_the_start(key: str) -> None:
            calls.append(key)
            if len(calls) > 1:  # the upload's pre-check dispatch went through
                raise ConnectionError("broker down")

        service = world.build(dispatch_import=broker_down_at_the_start)
        checked = _prechecked(service, _archive_bytes())

        with pytest.raises(ImportDispatchFailedError) as refused:
            _start(service, checked.key or "", OWNER_MAPPING)

        assert refused.value.status_code == 503
        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.failure_reason, kept.member_grants) == (
            "awaiting_start",
            "IMPORT_DISPATCH_FAILED",
            [],
        )
        assert kept.upload_storage_key in world.storage.objects
        assert world.audit.rows[-1]["outcome"] == "refused:IMPORT_DISPATCH_FAILED"
        service._dispatch_import = calls.append  # the broker is back
        assert _start(service, checked.key or "", OWNER_MAPPING).status == "queued"

    def test_the_revert_takes_the_whole_start_back(self, world) -> None:
        """SCR-007 — no plan, starter or start time of a run that never was stays on the record."""
        from app.common.exceptions import ImportDispatchFailedError

        def broker_down(key: str) -> None:
            raise ConnectionError("broker down")

        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        service._dispatch_import = broker_down

        with pytest.raises(ImportDispatchFailedError):
            _start(service, checked.key or "", OWNER_MAPPING, plan_key="standard")

        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.member_grants, kept.plan_key, kept.started_by_user_key, kept.started_at) == (
            "awaiting_start",
            [],
            None,
            None,
            None,
        )

    def test_a_run_a_worker_took_despite_the_reported_failure_stands(self, world) -> None:
        """SCR-007 — the message got through although the broker reported a failure: no 503, no revert."""
        service = world.build()
        checked = _prechecked(service, _archive_bytes())

        def sent_but_reported_failed(key: str) -> None:
            world.imports.transition(key, from_statuses={"queued"}, fields={"status": "running"})  # the worker's claim
            raise TimeoutError("the broker answered too late")

        service._dispatch_import = sent_but_reported_failed

        started = _start(service, checked.key or "", OWNER_MAPPING)

        assert started.status == "running"
        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.started_by_user_key, kept.failure_reason) == ("running", "u-admin", None)
        assert kept.grants_by_archive_key()["old-lead"].account_key == "u-lead"
        assert world.audit.rows[-1]["outcome"] == "started"
        assert not any(row["outcome"] == "refused:IMPORT_DISPATCH_FAILED" for row in world.audit.rows)


class TestAConfirmationIsNoActivity:
    """SEC-005 — confirming neither keeps a waiting pre-check alive nor touches a record in another state."""

    def test_repeated_confirmations_do_not_postpone_the_expiry(self, world) -> None:
        """F-33: the deadline counts from the upload; confirmations neither move it nor count as activity."""
        service = world.build()
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        for minutes in (60, 600, 1200, 1430):
            world.clock.now = NOW + timedelta(minutes=minutes)
            _confirm(service, checked.key or "", ADMIN_B)
        assert world.imports.rows[checked.key or ""].updated_at == checked.updated_at

        world.clock.now = NOW + timedelta(hours=24)

        assert run_async(service.expire())["expired_imports"] == 1
        assert world.imports.rows[checked.key or ""].member_preview == []

    def test_a_record_that_moved_on_after_it_was_read_is_not_confirmed(self, world, monkeypatch) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        real_get = world.imports.get

        def read_then_swept(key: str) -> Any:
            row = real_get(key)
            world.imports.rows[key] = row.model_copy(update={"status": "failed"})
            return row

        monkeypatch.setattr(world.imports, "get", read_then_swept)
        with pytest.raises(KamerplanterError) as refused:
            _confirm(service, checked.key or "", ADMIN_B)
        assert refused.value.error_code == "IMPORT_NOT_STARTABLE"
        assert [c.confirmed_by_user_key for c in world.imports.rows[checked.key or ""].confirmations] == ["u-admin"]


def test_a_member_key_the_preview_would_alter_is_refused_in_the_precheck(world) -> None:
    """INFO-2 — the start maps the keys the preview shows; the run finds the archive's: the same strings."""
    members = [{"user_key": "old‮lead", "display_name": "X", "role": "lead"}]
    failed = _prechecked(world.build(), _archive_bytes(members=members))
    assert (failed.status, failed.failure_reason) == ("failed", "IMPORT_FORMAT_UNSUPPORTED")


# ── F-33 (#3140) — the import list, the phase and the 24-hour expiry ──


def _listed(service: TenantExportService, requester: User = ADMIN, **page: int) -> list[Any]:
    return service.list_imports(
        requester=requester,
        authenticated_with_api_key=False,
        offset=page.get("offset", 0),
        limit=page.get("limit", 50),
    )


class _ImportInto:
    """``import_archive`` that founds nothing but reports *tenant_key* and, if asked, names it first like the run."""

    def __init__(self, tenant_key: str, *, during: Any = None) -> None:
        self.tenant_key = tenant_key
        self.during = during

    async def __call__(self, archive: Any, **kwargs: Any) -> Any:
        from app.domain.models.tenant_export import TenantImportOutcome

        if self.during is not None:
            self.during("before_founding")
        kwargs["before_founding"](self.tenant_key)
        if self.during is not None:
            self.during("writing")
        return TenantImportOutcome(tenant_key=self.tenant_key)


#: An archive the data model refuses (F-32): a plant's ``planted_on`` is no date.
def _document_invalid_archive() -> bytes:
    return _archive_bytes(members=_TWO_MEMBERS, plants=[_plant_row("p1", planted_on=["no-date"])])


class TestTheListShowsEveryRecordWithoutMemberNames:
    """acceptance-1 — date, source, target garden, uploading and starting admin, status and failure; no names."""

    def test_a_completed_import_names_source_target_and_both_admins(self, world, monkeypatch) -> None:
        service = world.build()
        monkeypatch.setattr(service, "import_archive", _ImportInto("t-2"))
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        _confirm(service, checked.key or "", ADMIN_B)
        _start(service, checked.key or "", OWNER_MAPPING, requester=ADMIN_B)
        run_async(service.run_import(checked.key or ""))

        [entry] = _listed(service)

        request = entry.request
        assert (request.status, request.requested_at, request.source_name, request.source_slug) == (
            "completed",
            NOW,
            "Garden",
            "garden",
        )
        assert (entry.target_tenant_name, entry.target_tenant_slug) == ("Other", "other")
        assert (request.requested_by_user_key, entry.requested_by_name) == ("u-admin", "Admin")
        assert (request.started_by_user_key, entry.started_by_name) == ("u-admin-b", "Admin B")
        assert request.member_preview == []
        assert "Old Lead" not in repr(entry) and "Old Grower" not in repr(entry)

    def test_newest_upload_first_and_paged(self, world) -> None:
        service = world.build()
        keys = []
        for hours in (0, 1, 2):
            world.clock.now = NOW + timedelta(hours=hours)
            keys.append(_upload(service, _archive_bytes()).key)

        assert [e.request.key for e in _listed(service)] == keys[::-1]
        assert [e.request.key for e in _listed(service, offset=1, limit=1)] == [keys[1]]

    def test_an_admin_whose_account_is_gone_and_a_deleted_target_read_as_none(self, world) -> None:
        service = world.build()
        uploaded = _upload(service, _archive_bytes())
        world.imports.update_fields(
            uploaded.key or "", {"requested_by_user_key": "u-gone", "target_tenant_key": "t-gone"}
        )

        [entry] = _listed(service)

        assert (entry.requested_by_name, entry.target_tenant_name, entry.target_tenant_slug) == (None, None, None)

    @pytest.mark.parametrize(("user", "api_key"), [(LEAD, False), (ADMIN, True)], ids=["no-platform-admin", "api-key"])
    def test_only_a_platform_admin_in_person_reads_the_list(self, world, user: User, api_key: bool) -> None:
        service = world.build()
        _upload(service, _archive_bytes())

        with pytest.raises(ForbiddenError):
            service.list_imports(requester=user, authenticated_with_api_key=api_key, offset=0, limit=50)
        assert world.audit.rows[-1]["outcome"] == "refused:FORBIDDEN"


class TestArchiveErrorsAreListedRefusalsBeforeStorageAreNot:
    """acceptance-2 — a pre-check that failed on the archive is an entry with code and entries; a refusal before the
    upload was stored creates none and is in the audit only (F-15 acceptance-10)."""

    def test_a_corrupt_and_a_document_invalid_archive_are_listed_failed_with_code_and_entries(self, world) -> None:
        service = world.build()
        corrupt = _prechecked(service, _corrupt_zip())
        world.clock.now = NOW + timedelta(minutes=1)
        invalid = _prechecked(service, _document_invalid_archive())

        listed = {e.request.key: e.request for e in _listed(service)}

        assert (listed[corrupt.key].status, listed[corrupt.key].failure_reason) == (
            "failed",
            "IMPORT_FORMAT_UNSUPPORTED",
        )
        assert listed[corrupt.key].failure_entries == ["the archive cannot be read"]
        assert (listed[invalid.key].status, listed[invalid.key].failure_reason) == (
            "failed",
            "IMPORT_DOCUMENT_INVALID",
        )
        assert listed[invalid.key].failure_entries == ["plant_instances/p1: planted_on"]

    @pytest.mark.parametrize(
        ("requester", "size", "password", "code"),
        [
            (LEAD, None, "right", "FORBIDDEN"),
            (ADMIN, 513 * 1024 * 1024, "right", "PAYLOAD_TOO_LARGE"),
            (ADMIN, None, "wrong", "UNAUTHORIZED"),
        ],
        ids=["role", "size", "step-up"],
    )
    def test_a_refusal_before_storage_is_no_entry_but_audited(
        self, world, requester: User, size: int | None, password: str, code: str
    ) -> None:
        service = world.build()
        data = _archive_bytes()

        with pytest.raises(KamerplanterError) as refused:
            service.request_import(
                io.BytesIO(data),
                size_bytes=size if size is not None else len(data),
                requester=requester,
                authenticated_with_api_key=False,
                factors=StepUpFactors(password=password),
                client_ip=None,
            )

        assert refused.value.error_code == code
        assert _listed(service) == [] and world.imports.rows == {}
        assert world.audit.rows[-1]["outcome"] == f"refused:{code}"


class TestARunningImportShowsItsPhase:
    """acceptance-3 — ``validating`` while the run reads the stored archive again, ``writing`` from the founding."""

    def test_the_phase_follows_validating_then_writing_and_ends_with_the_run(self, world, monkeypatch) -> None:
        service = world.build()
        seen: list[tuple[str, str | None, str | None]] = []
        key_box: dict[str, str] = {}

        def observe(moment: str) -> None:
            [entry] = [e for e in _listed(service) if e.request.key == key_box["key"]]
            seen.append((moment, entry.request.status, entry.request.phase))

        monkeypatch.setattr(service, "import_archive", _ImportInto("t-2", during=observe))
        checked = _prechecked(service, _archive_bytes())
        key_box["key"] = checked.key or ""
        _start(service, checked.key or "", OWNER_MAPPING)

        finished = run_async(service.run_import(checked.key or ""))

        assert seen == [("before_founding", "running", "validating"), ("writing", "running", "writing")]
        assert finished is not None and (finished.status, finished.phase) == ("completed", None)

    def test_a_failed_run_returns_without_a_phase(self, world, monkeypatch) -> None:
        service = world.build()

        async def fails(*_: Any, **kwargs: Any) -> Any:
            kwargs["before_founding"]("t-half")
            raise RuntimeError("disk full")

        monkeypatch.setattr(service, "import_archive", fails)
        started = _import(service, _archive_bytes(), OWNER_MAPPING)

        returned = run_async(service.run_import(started.key or ""))

        assert returned is not None and (returned.status, returned.phase) == ("awaiting_start", None)


class TestAPreCheckWaitsTwentyFourHoursFromItsUpload:
    """acceptance-4 — through the hourly ``expire`` sweep: the 6-hour stale sweep leaves a waiting pre-check alone;
    24 hours after the upload the archive is deleted, the record ``expired`` and a start refused."""

    def test_a_precheck_untouched_for_seven_hours_is_not_ended_and_still_starts(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        world.clock.now = NOW + timedelta(hours=7)

        result = run_async(service.expire())

        assert (result["abandoned_imports"], result["expired_imports"]) == (0, 0)
        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.failure_reason) == ("awaiting_start", None)
        assert kept.upload_storage_key in world.storage.objects and kept.member_preview
        _confirm(service, checked.key or "", ADMIN)
        assert _start(service, checked.key or "", OWNER_MAPPING).status == "queued"

    def test_just_before_the_deadline_nothing_expires(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        world.clock.now = NOW + timedelta(hours=23, minutes=59)

        assert run_async(service.expire())["expired_imports"] == 0
        assert world.imports.rows[checked.key or ""].status == "awaiting_start"

    def test_after_24_hours_the_archive_is_deleted_the_record_expired_and_a_start_refused(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        upload = checked.upload_storage_key or ""
        world.clock.now = NOW + timedelta(hours=24)

        assert run_async(service.expire())["expired_imports"] == 1

        ended = world.imports.rows[checked.key or ""]
        assert (ended.status, ended.completed_at, ended.updated_at) == ("expired", world.clock.now, world.clock.now)
        assert upload not in world.storage.objects and ended.upload_storage_key is None
        assert (ended.member_preview, ended.confirmations, ended.member_grants) == ([], [], [])
        assert [e.request.status for e in _listed(service)] == ["expired"]
        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", OWNER_MAPPING)
        assert refused.value.error_code == "IMPORT_NOT_STARTABLE"
        with pytest.raises(KamerplanterError) as unconfirmable:
            _confirm(service, checked.key or "", ADMIN)
        assert unconfirmable.value.error_code == "IMPORT_NOT_STARTABLE"

    def test_past_the_deadline_a_start_is_refused_before_the_sweep_ran(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        world.clock.now = NOW + timedelta(hours=24)
        assert world.imports.rows[checked.key or ""].status == "awaiting_start"  # no sweep has run yet

        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", OWNER_MAPPING)

        assert refused.value.error_code == "IMPORT_NOT_STARTABLE"
        assert refused.value.details[0]["reason"] == "expired"
        assert world.audit.rows[-1]["outcome"] == "refused:IMPORT_NOT_STARTABLE"

    def test_a_record_whose_run_failed_and_waits_again_expires_24_hours_after_the_upload(
        self, world, monkeypatch
    ) -> None:
        service = world.build()

        async def fails(*_: Any, **__: Any) -> Any:
            raise RuntimeError("disk full")

        monkeypatch.setattr(service, "import_archive", fails)
        world.clock.now = NOW
        started = _import(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)
        world.clock.now = NOW + timedelta(hours=20)  # the failed run's return is activity; the deadline is not moved
        returned = run_async(service.run_import(started.key or ""))
        assert returned is not None and (returned.status, returned.failure_reason) == (
            "awaiting_start",
            "IMPORT_FAILED",
        )
        upload = returned.upload_storage_key or ""

        world.clock.now = NOW + timedelta(hours=24)
        assert run_async(service.expire())["expired_imports"] == 1

        ended = world.imports.rows[started.key or ""]
        assert (ended.status, ended.failure_reason, ended.upload_storage_key) == ("expired", "IMPORT_FAILED", None)
        assert upload not in world.storage.objects and ended.member_preview == []
        with pytest.raises(KamerplanterError) as refused:
            _start(service, started.key or "", OWNER_MAPPING)
        assert refused.value.error_code == "IMPORT_NOT_STARTABLE"

    def test_an_upload_the_storage_did_not_delete_is_retried_by_the_next_sweep(self, world, monkeypatch) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        upload = checked.upload_storage_key or ""
        world.clock.now = NOW + timedelta(hours=24)
        real_delete = world.storage.delete_object

        async def unavailable(key: str) -> None:
            raise RuntimeError("storage down")

        monkeypatch.setattr(world.storage, "delete_object", unavailable)
        assert run_async(service.expire())["expired_imports"] == 1
        pending = world.imports.rows[checked.key or ""]
        assert (pending.status, pending.upload_storage_key) == ("expired", upload)

        monkeypatch.setattr(world.storage, "delete_object", real_delete)
        world.clock.now = NOW + timedelta(hours=25)
        assert run_async(service.expire())["expired_imports"] == 0  # ended once; only the deletion is retried

        assert upload not in world.storage.objects
        assert world.imports.rows[checked.key or ""].upload_storage_key is None

    def test_without_an_object_store_the_pointer_to_the_upload_stays(self, world, monkeypatch) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        upload = checked.upload_storage_key or ""
        world.clock.now = NOW + timedelta(hours=24)
        monkeypatch.setattr(service, "_storage", None)

        assert run_async(service.expire())["expired_imports"] == 1

        kept = world.imports.rows[checked.key or ""]
        assert (kept.status, kept.upload_storage_key) == ("expired", upload)
        assert upload in world.storage.objects

    def test_a_start_that_wins_between_the_sweeps_read_and_its_claim_keeps_its_run(self, world, monkeypatch) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        key = checked.key or ""
        world.clock.now = NOW + timedelta(hours=24)
        real_transition = world.imports.transition

        def started_in_between(k: str, *, from_statuses: Any, fields: dict[str, Any], **kw: Any) -> Any:
            if fields.get("status") == "expired":
                world.imports.update_fields(k, {"status": "queued"})
            return real_transition(k, from_statuses=from_statuses, fields=fields, **kw)

        monkeypatch.setattr(world.imports, "transition", started_in_between)

        assert run_async(service.expire())["expired_imports"] == 0

        kept = world.imports.rows[key]
        assert kept.status == "queued" and kept.upload_storage_key in world.storage.objects

    def test_one_record_the_sweep_cannot_expire_does_not_keep_the_next_one_waiting(self, world, monkeypatch) -> None:
        service = world.build()
        first = _prechecked(service, _archive_bytes())
        second = _prechecked(service, _archive_bytes(members=_TWO_MEMBERS))
        world.clock.now = NOW + timedelta(hours=24)
        real_transition = world.imports.transition

        def conflicts_on_the_first(k: str, **kw: Any) -> Any:
            if k == first.key:
                raise RuntimeError("write-write conflict")
            return real_transition(k, **kw)

        monkeypatch.setattr(world.imports, "transition", conflicts_on_the_first)

        assert run_async(service.expire())["expired_imports"] == 1
        assert world.imports.rows[second.key or ""].status == "expired"
        assert world.imports.rows[first.key or ""].status == "awaiting_start"

    def test_an_ended_record_older_than_the_deadline_is_refused_with_its_own_state(self, world) -> None:
        service = world.build()
        checked = _prechecked(service, _archive_bytes())
        world.imports.update_fields(checked.key or "", {"status": "completed"})
        world.clock.now = NOW + timedelta(hours=30)

        with pytest.raises(KamerplanterError) as refused:
            _start(service, checked.key or "", OWNER_MAPPING)

        assert refused.value.details[0]["reason"] == "completed"


class TestTheMemberPreviewEndsWithTheRecord:
    """acceptance-5 — emptied on ``completed`` and on expiry, never filled on an archive error, kept on a failed run
    that is startable again; every ended entry goes 30 days after its end."""

    def test_a_completed_import_holds_no_member_preview(self, world, monkeypatch) -> None:
        service = world.build()
        monkeypatch.setattr(service, "import_archive", _RecordingImport())

        finished = _run(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)

        assert (finished.status, finished.member_preview, finished.confirmations) == ("completed", [], [])

    def test_a_precheck_failed_on_an_archive_error_never_held_one(self, world) -> None:
        service = world.build()
        writes: list[dict[str, Any]] = []
        real = world.imports.transition

        def recording(key: str, **kwargs: Any) -> Any:
            writes.append(kwargs["fields"])
            return real(key, **kwargs)

        world.imports.transition = recording
        try:
            failed = _prechecked(service, _document_invalid_archive())
        finally:
            world.imports.transition = real

        assert (failed.status, failed.failure_reason, failed.member_preview) == (
            "failed",
            "IMPORT_DOCUMENT_INVALID",
            [],
        )
        assert not any(fields.get("member_preview") for fields in writes)

    def test_a_failed_run_that_is_startable_again_keeps_it(self, world, monkeypatch) -> None:
        service = world.build()

        async def fails(*_: Any, **__: Any) -> Any:
            raise RuntimeError("disk full")

        monkeypatch.setattr(service, "import_archive", fails)
        started = _import(service, _archive_bytes(members=_TWO_MEMBERS), OWNER_MAPPING)

        returned = run_async(service.run_import(started.key or ""))

        assert returned is not None and returned.status == "awaiting_start"
        assert [m.display_name for m in returned.member_preview] == ["Old Lead", "Old Grower"]

    def test_failed_and_expired_entries_go_30_days_after_their_end(self, world) -> None:
        service = world.build()
        failed = _prechecked(service, _corrupt_zip())
        waiting = _prechecked(service, _archive_bytes())
        world.clock.now = NOW + timedelta(hours=24)
        run_async(service.expire())
        assert {r.key: r.status for r in world.imports.rows.values()} == {failed.key: "failed", waiting.key: "expired"}

        world.clock.now = NOW + timedelta(days=30, hours=23)  # 30 days after the failure, not yet after the expiry
        assert run_async(service.expire())["purged"] == 1
        assert list(world.imports.rows) == [waiting.key]

        world.clock.now = NOW + timedelta(days=31)
        assert run_async(service.expire())["purged"] == 1
        assert world.imports.rows == {} and _listed(service) == []


# ── F-16 (#3140) — the archive's raw readings are written into the new tenant ──


#: The archive's one sensor; ``sen-gone`` is a sensor key with no sensor in the archive.
_SENSOR_ROW = {"_key": "sen-1", "name": "Thermometer", "metric_type": "temperature", "site_key": "s1"}


class _WritingStore(_Store):
    """The store of a run that gets past the founding: every insert is accepted and named."""

    def __init__(self) -> None:
        super().__init__()
        self.inserted: dict[str, int] = {}

    def insert_documents(self, collection: str, documents: list[dict[str, Any]]) -> list[str]:
        self.inserted[collection] = self.inserted.get(collection, 0) + len(documents)
        return [str(document["_key"]) for document in documents]


class _ImportedReadings:
    """The time-series side of an import: records what was written, the window refreshed and the run's phase then."""

    def __init__(
        self,
        imports: _Imports,
        *,
        retention: timedelta = timedelta(days=90),
        hourly_retention: timedelta = timedelta(days=730),
        daily_retention: timedelta = timedelta(days=1825),
    ) -> None:
        self._imports = imports
        self.retention = retention
        self.hourly_retention = hourly_retention
        self.daily_retention = daily_retention
        self.written: list[Any] = []
        self.buckets: dict[str, list[Any]] = {"hourly": [], "daily": []}
        self.refreshed: list[tuple[datetime, datetime]] = []
        self.daily_refreshed: list[tuple[datetime, datetime]] = []
        self.phases: list[tuple[str, str | None]] = []
        self.layout_problem: str | None = None
        self.daily_unreadable = False
        #: #3243 S2: whether the readings write lock is held now, and each write or refresh with that state.
        self.holding = False
        self.held: list[tuple[str, bool]] = []
        self.verified = 0
        self.lost_after: int | None = None

    def _phase(self) -> str | None:
        return next(iter(self._imports.rows.values())).phase

    @contextmanager
    def writing_readings(self, *, beat: Any) -> Iterator[Any]:
        self.holding = True
        try:
            yield self
        finally:
            self.holding = False

    def verify(self) -> None:
        """The held lock's check (#3243 re-review S4); *lost_after* checks pass, then the lock is gone."""
        self.verified += 1
        if self.lost_after is not None and self.verified > self.lost_after:
            from app.domain.interfaces.observation_repository import ReadingsWriteLockError

            raise ReadingsWriteLockError("the connection holding the readings write lock was lost")

    def stores_readings(self) -> bool:
        return True

    def retentions(self, *, now: datetime, with_daily: bool) -> Any:
        from app.domain.models.observation import ReadingRetentions

        if with_daily and self.daily_unreadable:
            # As effective_retentions on a sensor_daily policy with drop_created_before (F-34 review 2, N1).
            raise RuntimeError("the retention policy of sensor_daily has no drop_after; its kept range cannot be read")
        return ReadingRetentions(
            raw=self.retention, hourly=self.hourly_retention, daily=self.daily_retention if with_daily else None
        )

    def refresh_reach(self, *, now: datetime) -> Any:
        from app.domain.models.observation import RefreshReach

        return RefreshReach(hourly=now - timedelta(hours=3), daily=now - timedelta(days=3))

    def require_aggregate_layout(self) -> None:
        from app.domain.interfaces.observation_repository import AggregateLayoutError

        self.phases.append(("layout", self._phase()))
        if self.layout_problem is not None:
            raise AggregateLayoutError(self.layout_problem)

    def insert_batch(self, readings: list[Any]) -> int:
        self.phases.append(("write", self._phase()))
        self.held.append(("write", self.holding))
        self.written.extend(readings)
        return len(readings)

    def insert_archived_buckets(self, series: str, buckets: list[Any]) -> int:
        self.phases.append((f"write {series}", self._phase()))
        self.held.append((f"write {series}", self.holding))
        fresh = [b for b in buckets if b not in self.buckets[series]]
        unique = [b for i, b in enumerate(fresh) if b not in fresh[:i]]
        self.buckets[series].extend(unique)
        return len(unique)

    def refresh_imported_periods(
        self, *, hourly: tuple[datetime, datetime] | None, daily: tuple[datetime, datetime] | None
    ) -> None:
        self.phases.append(("refresh", self._phase()))
        self.held.append(("refresh", self.holding))
        if hourly is not None:
            self.refreshed.append(hourly)
        if daily is not None:
            self.daily_refreshed.append(daily)


def _writing(world, monkeypatch, **extra: Any) -> TenantExportService:
    """A service whose run founds and activates the tenant (the tenant service's writes are the integration tier's)."""
    monkeypatch.setattr(world.tenant_service, "found_imported_tenant", lambda **_: None)
    monkeypatch.setattr(world.tenant_service, "activate_imported_tenant", lambda key: None, raising=False)
    return world.build(_WritingStore(), **extra)


def _garden_readings() -> list[Any]:
    """A garden three days old: its first, partial day, two later raw rows, one of a sensor not in the archive."""
    first = datetime(2026, 10, 8, 12, 0, tzinfo=UTC)  # NOW - 3 days: the cut-off is 2026-10-09 00:00 UTC
    return [
        _reading(time=first),
        _reading(time=first + timedelta(hours=6)),
        _reading(time=datetime(2026, 10, 9, 6, 0, tzinfo=UTC), value=19.0),
        _reading(time=datetime(2026, 10, 10, 6, 0, tzinfo=UTC), value=20.0),
        _reading(time=datetime(2026, 10, 10, 7, 0, tzinfo=UTC), sensor_key="sen-gone"),
        _reading("hourly", time=datetime(2026, 10, 9, 6, 0, tzinfo=UTC)),
        _reading("daily", time=datetime(2026, 10, 9, tzinfo=UTC)),
        _reading("daily", time=datetime(2026, 10, 10, tzinfo=UTC)),
    ]


def _readings_archive(**kw: Any) -> bytes:
    return _archive_bytes(collections={"sensors": [_SENSOR_ROW]}, readings=_garden_readings(), **kw)


class TestAWrongReadingsChecksumFailsThePreCheck:
    def test_the_pre_check_ends_failed_and_the_import_is_not_startable(self, world) -> None:
        """acceptance-3 — until F-16 the part was skipped before the comparison and the pre-check admitted it."""
        good = _readings_archive(signing_key=None)
        import zipfile

        with zipfile.ZipFile(io.BytesIO(good)) as z:
            part = z.read("timeseries/readings.csv")
        # The same archive, its readings part altered after the manifest was written.
        damaged = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(good)) as z, zipfile.ZipFile(damaged, "w", zipfile.ZIP_DEFLATED) as out:
            for name in z.namelist():
                out.writestr(
                    name, part.replace(b"19.0", b"91.0") if name == "timeseries/readings.csv" else z.read(name)
                )
        service = world.build()

        checked = _prechecked(service, damaged.getvalue())

        assert (checked.status, checked.failure_reason) == ("failed", "IMPORT_CHECKSUM_MISMATCH")
        assert checked.failure_entries == ["timeseries/readings.csv"]
        with pytest.raises(ImportNotStartableError):
            _start(service, checked.key or "")
        assert world.tenant_service.founded == []


class TestTheImportWritesTheRawReadings:
    def test_raw_rows_from_the_cut_off_are_written_to_the_new_sensor_and_the_rest_is_counted(
        self, world, monkeypatch
    ) -> None:
        """acceptance-1, -2, -6 (unit) — the mapping, both skip reasons and the report."""
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _readings_archive(), OWNER_MAPPING)

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        written = readings.written
        # F-34 review S1: raw rows are written from the first hour inside the raw retention on — the first, partial
        # day included —, so a later refresh there finds them; the hours are built only from the cut-off on.
        assert [row.value for row in written] == [21.5, 21.5, 19.0, 20.0]
        assert {row.tenant_key for row in written} == {finished.target_tenant_key}
        assert {row.sensor_key for row in written} != {"sen-1"}  # the new sensor's key, never the archive's
        assert len({row.sensor_key for row in written}) == 1
        assert finished.report["readings:raw"] == 4
        assert finished.report["skipped:readings:raw:before_cutoff"] == 0
        assert finished.report["skipped:readings:raw:unknown_sensor"] == 1
        # F-34: the archive's buckets lie from the raw cut-off on — built from the imported raw rows, not written.
        assert finished.report["rebuilt:readings:hourly"] == 1
        assert finished.report["rebuilt:readings:daily"] == 2
        assert finished.report["readings:hourly"] == finished.report["readings:daily"] == 0
        assert not any(key.startswith("not_imported:readings") for key in finished.report)
        assert "not_imported:timeseries/readings.csv" not in finished.report
        # acceptance-4 (unit) — the hours are built over the imported raw period from the cut-off (2026-10-09) on,
        # never over the first, partial day; the days from the day after the first one on.
        assert readings.refreshed == [
            (datetime(2026, 10, 9, 0, 0, tzinfo=UTC), datetime(2026, 10, 10, 6, 0, tzinfo=UTC))
        ]
        # #3243 re-review S2: then the days inside the daily policy's window (reach NOW - 3 days, rounded up to
        # 2026-10-09) once more, for a policy run that came between two pages.
        assert readings.daily_refreshed == [
            (datetime(2026, 10, 9, 0, 0, tzinfo=UTC), datetime(2026, 10, 10, 6, 0, tzinfo=UTC)),
            (datetime(2026, 10, 9, 0, 0, tzinfo=UTC), datetime(2026, 10, 10, 6, 0, tzinfo=UTC)),
        ]

    def test_the_cut_off_follows_the_installations_raw_retention(self, world, monkeypatch) -> None:
        """acceptance-2 — a retention of two days: rows from its first hour on are written, no hour is built."""
        readings = _ImportedReadings(world.imports, retention=timedelta(days=2))
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _readings_archive(), OWNER_MAPPING)

        # NOW - 2 days = 2026-10-09 12:00: the rows from then on are written; the cut-off is NOW - 2 days + 1 day,
        # rounded up to 2026-10-11 00:00, after every row of the archive — so no hour is built from them.
        assert finished.report["readings:raw"] == 1
        assert finished.report["skipped:readings:raw:before_cutoff"] == 3
        assert [row.value for row in readings.written] == [20.0]
        assert readings.refreshed == []

    def test_the_list_shows_the_readings_phase_while_rows_are_written_and_buckets_built(
        self, world, monkeypatch
    ) -> None:
        """acceptance-7 — the record's phase is ``readings`` at every write and at the refresh."""
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _readings_archive(), OWNER_MAPPING)

        assert finished.status == "completed"
        assert readings.phases == [
            ("layout", "readings"),
            ("write", "readings"),
            ("refresh", "readings"),
            ("refresh", "readings"),  # the policy windows once more (#3243 re-review S2)
        ]
        assert finished.phase is None

    def test_without_a_time_series_database_the_import_succeeds_and_says_the_readings_were_skipped(
        self, world, monkeypatch
    ) -> None:
        """acceptance-6 — ``readings=None`` is the wiring without TimescaleDB (``dependencies.py``)."""
        service = _writing(world, monkeypatch, readings=None)

        finished = _run(service, _readings_archive(), OWNER_MAPPING)

        assert finished.status == "completed"
        assert finished.report["skipped:no_timeseries_database:timeseries/readings.csv"] == 8
        assert not any(key.startswith("readings:") for key in finished.report)

    def test_the_null_repository_is_no_time_series_database_either(self, world, monkeypatch) -> None:
        from app.data_access.timescale.null_observation_repository import NullObservationRepository

        service = _writing(world, monkeypatch, readings=NullObservationRepository())

        finished = _run(service, _readings_archive(), OWNER_MAPPING)

        assert finished.report["skipped:no_timeseries_database:timeseries/readings.csv"] == 8

    def test_a_failure_while_writing_readings_rolls_the_tenant_back(self, world, monkeypatch) -> None:
        """acceptance-5 (unit) — the rollback is the tenant erasure (its ``delete_by_tenant`` refreshes, I-tier)."""
        readings = _ImportedReadings(world.imports)

        def broken(rows: list[Any]) -> int:
            raise RuntimeError("the time-series database went away")

        monkeypatch.setattr(readings, "insert_batch", broken)
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _readings_archive(), OWNER_MAPPING)

        assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
        assert world.tenant_service.erased  # the half tenant went through the erasure inventory


class TestTheReviewRulesForRawReadings:
    """F-16 review — rows the import cannot write are counted, never a failed import; a taken-over run writes none."""

    def test_a_raw_retention_without_a_full_day_imports_the_records_and_counts_every_raw_row(
        self, world, monkeypatch
    ) -> None:
        """Until the review the cut-off raised ``ValueError`` and the whole import ended ``IMPORT_FAILED``."""
        readings = _ImportedReadings(world.imports, retention=timedelta(hours=36))
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _readings_archive(), OWNER_MAPPING)

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        assert finished.report["readings:raw"] == 0
        assert finished.report["skipped:readings:raw:retention_too_short"] == 5  # every raw row, its sensor or not
        assert finished.report["sensors"] == 1
        assert readings.written == [] and readings.refreshed == []

    def test_future_and_non_finite_rows_are_skipped_and_counted_per_reason(self, world, monkeypatch) -> None:
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)
        later = datetime(2026, 10, 10, 6, 0, tzinfo=UTC)
        archive = _archive_bytes(
            collections={"sensors": [_SENSOR_ROW]},
            readings=[
                *_garden_readings(),
                _reading(time=NOW + timedelta(hours=2), value=30.0),
                _reading(time=datetime(9999, 12, 31, 23, 0, tzinfo=UTC), value=31.0),
                _reading(time=later, value=float("nan")),
                _reading(time=later, value=float("inf")),
            ],
        )

        finished = _run(service, archive, OWNER_MAPPING)

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        assert [row.value for row in readings.written] == [21.5, 21.5, 19.0, 20.0]
        assert finished.report["skipped:readings:raw:in_future"] == 2
        assert finished.report["skipped:readings:raw:not_finite"] == 2
        assert readings.refreshed == [
            (datetime(2026, 10, 9, 0, 0, tzinfo=UTC), datetime(2026, 10, 10, 6, 0, tzinfo=UTC))
        ]

    def test_a_run_the_sweep_took_over_writes_no_reading(self, world, monkeypatch) -> None:
        """SEC-001 — the ownership check runs before each insert, not after it."""
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)
        enter = service._enter_readings_phase

        def then_taken_over(claimed: Any) -> None:
            enter(claimed)
            # The stale sweep takes the record right after the phase moved (its heartbeat looked stale).
            world.imports.update_fields(claimed.key or "", {"status": "cleanup_pending"})

        monkeypatch.setattr(service, "_enter_readings_phase", then_taken_over)

        _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert readings.written == []
        assert readings.buckets == {"hourly": [], "daily": []}
        assert readings.refreshed == [] and readings.daily_refreshed == []


# ── F-34 (#3140) — the archive's hourly and daily buckets are written into the new tenant ──


def _older_buckets() -> list[Any]:
    """Buckets of the archive before the raw cut-off (2026-10-09): two layers written, two too old, one duplicate.

    At NOW 2026-10-11 12:00 the hourly retention's first day is 2024-10-12 (730 days, rounded up), the hourly cut-off
    a day later, 2024-10-13; the daily cut-off is 2021-10-14 (1825 days).
    """
    return [
        _reading("hourly", time=datetime(2026, 5, 1, 13, 0, tzinfo=UTC), avg_value=18.0),
        _reading("hourly", time=datetime(2025, 3, 2, 7, 0, tzinfo=UTC), avg_value=12.0),
        _reading("hourly", time=datetime(2025, 3, 2, 7, 0, tzinfo=UTC), avg_value=12.0),  # named twice
        _reading("hourly", time=datetime(2024, 10, 12, 23, 0, tzinfo=UTC)),  # the day of overlap: written (S1)
        _reading("hourly", time=datetime(2024, 10, 11, 23, 0, tzinfo=UTC)),  # before the hourly retention's first day
        _reading("daily", time=datetime(2023, 1, 1, tzinfo=UTC), sample_count=1440),
        _reading("daily", time=datetime(2024, 10, 12, tzinfo=UTC)),  # written: before the hourly cut-off
        _reading("daily", time=datetime(2024, 10, 13, tzinfo=UTC)),  # rebuilt from the written hourly buckets
        _reading("daily", time=datetime(2021, 10, 13, tzinfo=UTC)),  # before the daily cut-off
        _reading("hourly", time=datetime(2026, 5, 1, 14, 0, tzinfo=UTC), sensor_key="sen-gone"),
    ]


def _aggregates_archive() -> bytes:
    return _archive_bytes(collections={"sensors": [_SENSOR_ROW]}, readings=[*_garden_readings(), *_older_buckets()])


class TestTheImportWritesTheArchivedBuckets:
    def test_buckets_of_their_layer_are_written_and_the_rest_is_counted(self, world, monkeypatch) -> None:
        """acceptance-1, -2 (unit) — the layers, the mapping, every reason, and the daily refresh's period."""
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        hourly, daily = readings.buckets["hourly"], readings.buckets["daily"]
        assert sorted((b.bucket, b.avg_value) for b in hourly) == [
            (datetime(2024, 10, 12, 23, 0, tzinfo=UTC), 20.0),
            (datetime(2025, 3, 2, 7, 0, tzinfo=UTC), 12.0),
            (datetime(2026, 5, 1, 13, 0, tzinfo=UTC), 18.0),
        ]
        assert sorted((b.bucket, b.sample_count) for b in daily) == [
            (datetime(2023, 1, 1, tzinfo=UTC), 1440),
            (datetime(2024, 10, 12, tzinfo=UTC), 60),
        ]
        new_sensor = {row.sensor_key for row in readings.written}
        assert {b.sensor_key for b in hourly + daily} == new_sensor != {"sen-1"}
        assert {b.tenant_key for b in hourly + daily} == {finished.target_tenant_key}
        report = finished.report
        assert (report["readings:hourly"], report["readings:daily"]) == (3, 2)
        assert (report["rebuilt:readings:hourly"], report["rebuilt:readings:daily"]) == (1, 3)
        assert report["skipped:readings:hourly:before_cutoff"] == report["skipped:readings:daily:before_cutoff"] == 1
        assert report["skipped:readings:hourly:unknown_sensor"] == 1
        assert report["skipped:readings:hourly:duplicate"] == 1
        assert report["readings:raw"] == 4
        # One refresh: the hours from the raw cut-off on; the days over everything written, but only from the hourly
        # cut-off on — the day of overlap (2024-10-12) keeps its archived daily bucket (F-34 review S1).
        assert readings.refreshed == [
            (datetime(2026, 10, 9, 0, 0, tzinfo=UTC), datetime(2026, 10, 10, 6, 0, tzinfo=UTC))
        ]
        # #3243 re-review S2: the days inside the daily policy's window once more (from 2026-10-09, NOW - 3 days).
        assert readings.daily_refreshed == [
            (datetime(2024, 10, 13, 0, 0, tzinfo=UTC), datetime(2026, 10, 10, 6, 0, tzinfo=UTC)),
            (datetime(2026, 10, 9, 0, 0, tzinfo=UTC), datetime(2026, 10, 10, 6, 0, tzinfo=UTC)),
        ]

    def test_the_cut_offs_follow_the_installations_hourly_and_daily_retention(self, world, monkeypatch) -> None:
        """acceptance-2 — retentions read from the target: 200 hourly days leave the 2026 bucket only."""
        readings = _ImportedReadings(
            world.imports, hourly_retention=timedelta(days=200), daily_retention=timedelta(days=1000)
        )
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert [b.bucket for b in readings.buckets["hourly"]] == [datetime(2026, 5, 1, 13, 0, tzinfo=UTC)]
        # The hourly cut-off moved to 2026-03-27: the days before it are written from the archive down to the
        # daily cut-off (2024-01-17) — the 2024-10-12/-13 days, not 2023-01-01.
        assert sorted(b.bucket for b in readings.buckets["daily"]) == [
            datetime(2024, 10, 12, tzinfo=UTC),
            datetime(2024, 10, 13, tzinfo=UTC),
        ]
        assert finished.report["skipped:readings:hourly:before_cutoff"] == 4
        assert finished.report["skipped:readings:daily:before_cutoff"] == 2

    def test_an_archive_without_buckets_does_not_depend_on_the_layout(self, world, monkeypatch) -> None:
        """F-34 review N3 — raw rows only: no bucket is written, so a changed layout does not refuse the import."""
        readings = _ImportedReadings(world.imports)
        readings.layout_problem = "sensor_hourly does not read only materialised buckets"
        service = _writing(world, monkeypatch, readings=readings)
        archive = _archive_bytes(
            collections={"sensors": [_SENSOR_ROW]}, readings=[r for r in _garden_readings() if r.series == "raw"]
        )

        finished = _run(service, archive, OWNER_MAPPING)

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        assert ("layout", "readings") not in readings.phases
        assert finished.report["readings:raw"] == 4

    def test_an_unreadable_daily_policy_fails_only_an_archive_with_daily_rows(self, world, monkeypatch) -> None:
        """F-34 review 2 N1 — ``drop_created_before`` on sensor_daily: its age cannot be read. An archive with raw rows
        only does not need it and completes; one with daily rows fails before any reading is written."""
        readings = _ImportedReadings(world.imports)
        readings.daily_unreadable = True
        service = _writing(world, monkeypatch, readings=readings)
        raw_only = _archive_bytes(
            collections={"sensors": [_SENSOR_ROW]}, readings=[r for r in _garden_readings() if r.series == "raw"]
        )

        finished = _run(service, raw_only, OWNER_MAPPING)

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        assert finished.report["readings:raw"] == 4

    def test_an_unreadable_daily_policy_fails_an_archive_with_daily_rows_before_writing(
        self, world, monkeypatch
    ) -> None:
        readings = _ImportedReadings(world.imports)
        readings.daily_unreadable = True
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
        assert readings.written == [] and readings.buckets == {"hourly": [], "daily": []}

    def test_a_layout_the_import_does_not_know_fails_before_any_reading_is_written(self, world, monkeypatch) -> None:
        """acceptance-5 (unit) — the check runs first in the readings phase; the tenant is rolled back."""
        readings = _ImportedReadings(world.imports)
        readings.layout_problem = "sensor_hourly does not read only materialised buckets"
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
        assert readings.phases == [("layout", "readings")]
        assert readings.written == [] and readings.buckets == {"hourly": [], "daily": []}
        assert world.tenant_service.erased

    def test_a_failure_after_the_buckets_were_written_rolls_the_tenant_back(self, world, monkeypatch) -> None:
        readings = _ImportedReadings(world.imports)

        def broken(**_periods: Any) -> None:
            raise RuntimeError("the time-series database went away")

        monkeypatch.setattr(readings, "refresh_imported_periods", broken)
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
        assert readings.buckets["hourly"] and world.tenant_service.erased

    def test_every_write_and_the_imports_refresh_hold_off_the_pending_refreshes(self, world, monkeypatch) -> None:
        """#3243 S2 — raw rows, buckets and the import's own refresh all run while the readings write lock is held."""
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert finished.status == "completed"
        assert {step for step, _held in readings.held} >= {"write hourly", "write daily", "refresh"}
        assert all(held for _step, held in readings.held), readings.held
        assert readings.holding is False

    def test_a_failed_write_releases_the_readings_write_lock(self, world, monkeypatch) -> None:
        """#3243 S2 — the lock ends with the readings phase on every way out, before the rollback deletes."""
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)
        released_at_rollback: list[bool] = []
        rollback = service._rollback

        async def observed(*args: Any) -> bool:
            released_at_rollback.append(not readings.holding)
            return await rollback(*args)

        def refused(series: str, buckets: list[Any]) -> int:
            raise RuntimeError("write refused")

        monkeypatch.setattr(service, "_rollback", observed)
        monkeypatch.setattr(readings, "insert_archived_buckets", refused)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
        assert released_at_rollback == [True]

    def test_a_lost_readings_write_lock_fails_the_import(self, world, monkeypatch) -> None:
        """#3243 re-review S4 — the lock's connection died after the first write: the import fails and rolls back
        instead of ending ``completed`` with a refresh possibly run between its pages."""
        readings = _ImportedReadings(world.imports)
        readings.lost_after = 1
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert (finished.status, finished.failure_reason) == ("awaiting_start", "IMPORT_FAILED")
        assert world.tenant_service.erased
        assert readings.verified == 2  # checked before each write: the second check found the lock gone

    def test_the_lock_is_checked_before_every_write_and_refresh(self, world, monkeypatch) -> None:
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert finished.status == "completed"
        # One check before every write and refresh, and one at the end of the phase.
        assert readings.verified == len(readings.held) + 1

    def test_every_bucket_write_follows_a_heartbeat_in_the_readings_phase(self, world, monkeypatch) -> None:
        """SEC-001 — the ownership check runs before each write; the phase is ``readings`` throughout."""
        readings = _ImportedReadings(world.imports)
        service = _writing(world, monkeypatch, readings=readings)
        beats: list[str] = []
        touch = service._touch_import

        def counted(claimed: Any) -> Any:
            beats.append("beat")
            readings.phases.append(("beat", None))
            return touch(claimed)

        monkeypatch.setattr(service, "_touch_import", counted)

        finished = _run(service, _aggregates_archive(), OWNER_MAPPING)

        assert finished.status == "completed"
        steps = [step for step, _phase in readings.phases]
        for index, step in enumerate(steps):
            if step.startswith(("write", "refresh")):
                assert steps[index - 1] == "beat", steps
        assert {phase for step, phase in readings.phases if step != "beat"} == {"readings"}
        assert steps.count("write hourly") == steps.count("write daily") == 1
        assert steps.count("refresh") == 2  # the import's periods, then the policy windows (#3243 re-review S2)

    def test_the_run_reads_its_now_retentions_and_reach_once_the_lock_is_held(self, world, monkeypatch) -> None:
        """#3243 review — the wait for the lock may last an hour; what the run classifies by is read after it.

        An archive without raw rows: its hourly bucket of 09:00 has no level below, so it is written only once no
        hourly policy run can still cover it (the reach, ``now - 3 hours``, rounded up). Read at 12:00, before the
        wait, the reach is 09:00 and the bucket is skipped as ``in_refresh_window``; after a wait of 50 minutes the
        policies reach back to 09:50 only — read then, the bucket is written, and nothing else would build it.
        """
        readings = _ImportedReadings(world.imports)
        seen: list[tuple[str, datetime]] = []
        retentions, reach = readings.retentions, readings.refresh_reach

        @contextmanager
        def waited(*, beat: Any) -> Iterator[Any]:
            world.clock.now = NOW + timedelta(minutes=50)  # another import held the lock meanwhile
            readings.holding = True
            try:
                yield readings
            finally:
                readings.holding = False

        def retentions_at(*, now: datetime, with_daily: bool) -> Any:
            seen.append(("retentions", now))
            return retentions(now=now, with_daily=with_daily)

        def reach_at(*, now: datetime) -> Any:
            seen.append(("reach", now))
            return reach(now=now)

        monkeypatch.setattr(readings, "writing_readings", waited)
        monkeypatch.setattr(readings, "retentions", retentions_at)
        monkeypatch.setattr(readings, "refresh_reach", reach_at)
        service = _writing(world, monkeypatch, readings=readings)
        archive = _archive_bytes(
            collections={"sensors": [_SENSOR_ROW]}, readings=[_reading("hourly", time=NOW - timedelta(hours=3))]
        )

        finished = _run(service, archive, OWNER_MAPPING)

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        assert [b.bucket for b in readings.buckets["hourly"]] == [NOW - timedelta(hours=3)]
        assert finished.report.get("skipped:readings:hourly:in_refresh_window", 0) == 0
        assert seen == [("retentions", NOW + timedelta(minutes=50)), ("reach", NOW + timedelta(minutes=50))]
