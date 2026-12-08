"""Request and response schemas of the tenant export and import (REQ-056 §8, §14, #2138)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.auth.schemas import CredentialStepUp
from app.domain.models.tenant_export import (
    TenantExportFailureReason,
    TenantExportOrigin,
    TenantExportRequest,
    TenantExportStatus,
    TenantImportStatus,
    import_step_up_target,
)
from app.domain.services.tenant_export_service import (
    StepUpFactors,
    TenantImportView,
)


class TenantExportCreateRequest(CredentialStepUp):
    """The requester's own step-up (``tenant_export``, bound to the tenant's key, REQ-056 §12.1)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"current_password": "<your current password>"}]},
    )

    def to_factors(self) -> StepUpFactors:
        return StepUpFactors(password=self.current_password, code=self.step_up_code, reauth_token=self.step_up_token)


class TenantExportResponse(BaseModel):
    """One export request; the archive itself is read through the download route."""

    key: str
    status: TenantExportStatus
    origin: TenantExportOrigin
    failure_reason: TenantExportFailureReason | None = None
    #: ``not_importable``: the import's limit the archive violated (REQ-056 §8.3 v1.9).
    failure_detail: str | None = None
    #: ``not_importable``: at most 200 affected entries (part and object paths, or ``<collection>/<key>: <field
    #: path>`` of a record the data model refuses, #3204), never a content.
    failure_entries: list[str] = []
    size_bytes: int | None = None
    counts: dict[str, int] = {}
    requested_at: datetime
    completed_at: datetime | None = None
    expires_at: datetime | None = None

    @classmethod
    def from_request(cls, request: TenantExportRequest) -> TenantExportResponse:
        return cls(
            key=request.key or "",
            status=request.status,
            origin=request.origin,
            failure_reason=request.failure_reason,
            failure_detail=request.failure_detail,
            failure_entries=request.failure_entries,
            size_bytes=request.size_bytes,
            counts=request.counts,
            requested_at=request.requested_at,
            completed_at=request.completed_at,
            expires_at=request.expires_at,
        )


class TenantImportConfirmRequest(CredentialStepUp):
    """The admin's own step-up for the record's archive (``tenant_import``, bound to its ``step_up_target``)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"current_password": "<your current password>"}]},
    )

    def to_factors(self) -> StepUpFactors:
        return StepUpFactors(password=self.current_password, code=self.step_up_code, reauth_token=self.step_up_token)


class TenantImportMappingEntry(BaseModel):
    """Who an archive member becomes in the new tenant: an account by its e-mail and the role you confirm.

    ``role`` and ``admin_scopes`` are plain strings on purpose: an unknown value is refused for its row
    (``422 IMPORT_MEMBER_NOT_FOUND`` naming the archive key), together with every other unmappable row, rather than as
    one body error without the row.
    """

    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=320, description="E-mail of an existing, active account.")
    role: str = Field(max_length=32, description="lead, grower or viewer — the role you confirm, never the archive's.")
    admin_scopes: list[str] = Field(default_factory=list, max_length=8, description="management and/or technical.")


class TenantImportStartRequest(BaseModel):
    """The start of a pre-checked import: the member mapping and the plan (F-17)."""

    model_config = ConfigDict(extra="forbid")

    member_mapping: dict[str, TenantImportMappingEntry] = Field(
        default_factory=dict,
        max_length=1000,
        description="Archive user key (from members[].user_key) → account and confirmed role. Unmapped members "
        "are dropped and their references become the pseudonym _anonymized.",
    )
    plan_key: str | None = Field(
        default=None, max_length=64, description="Plan of the new tenant; the default plan when omitted."
    )

    def mapping(self) -> dict[str, dict[str, object]]:
        return {key: entry.model_dump() for key, entry in self.member_mapping.items()}


class TenantImportMemberResponse(BaseModel):
    """One member of the archive as the pre-check found it — the archive's role is a pre-selection, never a grant."""

    user_key: str
    display_name: str | None = None
    role: str
    admin_scopes: list[str] = []


class TenantImportResponse(BaseModel):
    """The import request and, once it ran, its report (counts only, no contents — REQ-056 §13.5)."""

    key: str
    status: TenantImportStatus
    source_format: str
    target_tenant_key: str | None = None
    plan_key: str | None = None
    #: The archive carried this installation's valid signature; ``False`` = foreign, unsigned or changed;
    #: ``None`` until the pre-check has read the archive (the upload answer does not open it, REQ-056 §8.4 v1.9).
    verified: bool | None = None
    #: The step-up target of this archive (``archive:<first 32 hex of its SHA-256>``): what ``…/confirm`` and an
    #: e-mailed code for ``tenant_import`` are bound to (F-17 acceptance-3).
    step_up_target: str | None = None
    #: Origin: ``name`` and ``slug`` of the archived tenant (``tenant.json``), once the pre-check has read it —
    #: ``None`` unless ``members_visible`` (a personal tenant is named after its owner, review SEC-002).
    source_name: str | None = None
    source_slug: str | None = None
    #: Members the archive holds (known after the pre-check) — the count is shown to every admin.
    member_count: int = 0
    #: ``True`` when the caller holds an own confirmation of this archive (≤ 1 hour): only then ``members`` lists the
    #: names, and only then may the caller start the import.
    members_visible: bool = False
    #: When the caller's own confirmation expires; ``None`` without one.
    confirmed_until: datetime | None = None
    #: The archive's members — empty unless ``members_visible``.
    members: list[TenantImportMemberResponse] = []
    #: Who uploaded the archive and who started the import last (account keys of platform admins).
    requested_by_user_key: str
    started_by_user_key: str | None = None
    started_at: datetime | None = None
    report: dict[str, int] = {}
    #: The code of the failure — of the pre-check (``status`` ``failed``) or of the last started run (``status``
    #: ``awaiting_start`` again, the import can be started once more).
    failure_reason: str | None = None
    #: At most 200 entries the failure names, for every code: identifiers from the archive, never a content.
    failure_entries: list[str] = []
    missing_catalog_entries: list[str] = []
    requested_at: datetime
    completed_at: datetime | None = None

    @classmethod
    def from_view(cls, view: TenantImportView) -> TenantImportResponse:
        request = view.request
        digest = request.archive_sha256
        return cls(
            key=request.key or "",
            status=request.status,
            source_format=request.source_format,
            target_tenant_key=request.target_tenant_key,
            plan_key=request.plan_key,
            verified=request.verified,
            step_up_target=import_step_up_target(digest) if digest else None,
            # SEC-002 — the origin names the source tenant, a personal one after its owner: shown like the names.
            source_name=request.source_name if view.members_visible else None,
            source_slug=request.source_slug if view.members_visible else None,
            member_count=len(request.member_preview),
            members_visible=view.members_visible,
            confirmed_until=view.confirmed_until,
            members=[
                TenantImportMemberResponse(
                    user_key=member.user_key,
                    display_name=member.display_name,
                    role=member.role,
                    admin_scopes=list(member.admin_scopes),
                )
                for member in request.member_preview
            ]
            if view.members_visible
            else [],
            requested_by_user_key=request.requested_by_user_key,
            started_by_user_key=request.started_by_user_key,
            started_at=request.started_at,
            report=request.report,
            failure_reason=request.failure_reason,
            failure_entries=request.failure_entries,
            missing_catalog_entries=request.missing_catalog_entries,
            requested_at=request.requested_at,
            completed_at=request.completed_at,
        )
