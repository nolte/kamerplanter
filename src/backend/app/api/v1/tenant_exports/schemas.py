"""Request and response schemas of the tenant export and import (REQ-056 §8, §14, #2138)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.auth.schemas import CredentialStepUp
from app.domain.models.tenant_export import (
    CatalogueRefusal,
    CatalogueRefusalReason,
    TenantExportFailureReason,
    TenantExportOrigin,
    TenantExportRequest,
    TenantExportStatus,
    TenantImportPhase,
    TenantImportStatus,
    import_step_up_target,
)
from app.domain.services.activity_plan_service import SharedPlanOutcome, SharedPlanResult
from app.domain.services.tenant_export_service import (
    StepUpFactors,
    TenantImportListEntry,
    TenantImportView,
    is_format_outdated,
)


class CatalogueRefusalResponse(BaseModel):
    """A catalogue entry of an archive an import has no place for (REQ-056 §8.4, F-56).

    ``missing``: the installation has no such entry; ``ambiguous``: several have the name; ``ambiguous_in_source``:
    several had it where the garden was exported; ``own_species``: it belongs to a species of the garden itself and
    does not travel with it; ``unnamed``: the entry has no name to look it up by; ``name_reused``: it was renamed since
    the export and another entry has its name now; ``already_exists``: a species the garden brings, whose scientific
    name is taken in this installation (F-62).
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "catalogue": "task_templates",
                    "name": "Tomate / Ausgeizen",
                    "reason": "missing",
                    "named": True,
                    "affected_records": 3,
                    "care_plan": "Tomate",
                }
            ]
        }
    )

    #: The collection, e.g. ``species``.
    catalogue: str
    #: The entry as the archive names it, parents first; its key in the archive when it has no name.
    name: str
    reason: CatalogueRefusalReason
    #: ``False``: ``name`` is only the entry's key in the archive, nothing to show to a person.
    named: bool = True
    #: How many records of the archived garden refer to the entry; ``null`` on a record from before F-57.
    affected_records: int | None = None
    #: The shared care plan the entry is or belongs to, when ``POST …/{import_key}/care-plans`` can generate it here.
    care_plan: str | None = None

    @classmethod
    def from_refusals(cls, refusals: list[CatalogueRefusal]) -> list[CatalogueRefusalResponse]:
        return [cls(**refusal.model_dump()) for refusal in refusals]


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
    #: How many entries there are, listed or not; ``null`` when that is not known.
    failure_entries_total: int | None = None
    #: ``completed``: catalogue entries an import of this archive refuses until an admin has settled them and the
    #: garden was exported again.
    catalogue_notes: list[CatalogueRefusalResponse] = []
    #: How many such entries there are, listed or not; ``null`` on an export from before F-57.
    catalogue_notes_total: int | None = None
    #: ``completed``: written in a format no import takes any more; the garden has to be exported again.
    format_outdated: bool = False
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
            failure_entries_total=request.failure_entries_total,
            catalogue_notes=CatalogueRefusalResponse.from_refusals(request.catalogue_notes),
            catalogue_notes_total=request.catalogue_notes_total,
            format_outdated=is_format_outdated(request),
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
    #: Origin: ``name`` and ``slug`` of the archived tenant (``tenant.json``), once the pre-check has read it — shown
    #: to every platform admin, as in the import list (F-33 acceptance-1; it supersedes the origin half of F-17
    #: review SEC-002). Kept until the record is purged (NFR-011 R-40).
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
    #: The phase of a running import: ``validating`` (reading the stored archive again), ``writing`` (founding the
    #: garden and writing its rows); ``None`` outside a run (F-33 acceptance-3).
    phase: TenantImportPhase | None = None
    report: dict[str, int] = {}
    #: The code of the failure — of the pre-check (``status`` ``failed``) or of the last started run (``status``
    #: ``awaiting_start`` again, the import can be started once more).
    failure_reason: str | None = None
    #: At most 200 entries the failure names, for every code: identifiers from the archive, never a content.
    failure_entries: list[str] = []
    #: How many entries there are, listed or not; ``null`` when that is not known.
    failure_entries_total: int | None = None
    missing_catalog_entries: list[str] = []
    #: The catalogue entries the failure names, each with its reason (``IMPORT_MISSING_CATALOG_ENTRIES``,
    #: ``IMPORT_AMBIGUOUS_CATALOG_ENTRIES``).
    catalogue_refusals: list[CatalogueRefusalResponse] = []
    #: Shared templates and nutrient plans this installation lacks that only past records refer to: the import keeps
    #: these records and leaves the link empty (#3510). Known from the pre-check on; once ``completed``, what was done.
    emptied_catalogue_entries: list[CatalogueRefusalResponse] = []
    #: How many such entries there are, listed or not; ``null`` on an import from before.
    emptied_catalogue_entries_total: int | None = None
    #: How many records lose a link, each counted once.
    emptied_records: int | None = None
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
            # F-33 — the origin is the list's "source" column; the list shows it to every platform admin, so does the
            # record (the member names stay behind the admin's own confirmation).
            source_name=request.source_name,
            source_slug=request.source_slug,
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
            phase=request.phase,
            report=request.report,
            failure_reason=request.failure_reason,
            failure_entries=request.failure_entries,
            failure_entries_total=request.failure_entries_total,
            missing_catalog_entries=request.missing_catalog_entries,
            catalogue_refusals=CatalogueRefusalResponse.from_refusals(request.catalogue_refusals),
            emptied_catalogue_entries=CatalogueRefusalResponse.from_refusals(request.emptied_catalogue_entries),
            emptied_catalogue_entries_total=request.emptied_catalogue_entries_total,
            emptied_records=request.emptied_records,
            requested_at=request.requested_at,
            completed_at=request.completed_at,
        )


class TenantImportListEntryResponse(BaseModel):
    """One pre-check or import in the platform admin's list (F-33) — never a member name, nor a member count.

    ``failure_reason`` is the pre-check's refusal on ``failed`` (an archive error with its entries) or the failure of
    the last started run on ``awaiting_start``/``expired``. The admins' and the target garden's names are resolved
    when the list is read; ``None`` for an account or a garden that is gone.
    """

    key: str
    status: TenantImportStatus
    phase: TenantImportPhase | None = None
    verified: bool | None = None
    requested_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    #: Name and slug of the archived garden (``tenant.json``), once the pre-check has read it.
    source_name: str | None = None
    source_slug: str | None = None
    #: The garden the import founded (its key from the founding on; name and slug while it exists).
    target_tenant_key: str | None = None
    target_tenant_name: str | None = None
    target_tenant_slug: str | None = None
    #: The platform admin who uploaded the archive, and the one who started the import last.
    requested_by_user_key: str
    requested_by_name: str | None = None
    started_by_user_key: str | None = None
    started_by_name: str | None = None
    failure_reason: str | None = None
    #: At most 200 entries the failure names: identifiers from the archive, never a content.
    failure_entries: list[str] = []
    failure_entries_total: int | None = None
    #: The catalogue entries among them with reason and number of records, as on the import itself.
    catalogue_refusals: list[CatalogueRefusalResponse] = []

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "key": "a1b2c3",
                    "status": "failed",
                    "phase": None,
                    "verified": True,
                    "requested_at": "2026-12-09T08:00:00Z",
                    "started_at": None,
                    "completed_at": "2026-12-09T08:02:00Z",
                    "source_name": "Community garden north",
                    "source_slug": "north",
                    "target_tenant_key": None,
                    "target_tenant_name": None,
                    "target_tenant_slug": None,
                    "requested_by_user_key": "u-42",
                    "requested_by_name": "Platform admin",
                    "started_by_user_key": None,
                    "started_by_name": None,
                    "failure_reason": "IMPORT_DOCUMENT_INVALID",
                    "failure_entries": ["plant_instances/p1: planted_on"],
                    "failure_entries_total": 1,
                    "catalogue_refusals": [],
                }
            ]
        }
    )

    @classmethod
    def from_entry(cls, entry: TenantImportListEntry) -> TenantImportListEntryResponse:
        request = entry.request
        return cls(
            key=request.key or "",
            status=request.status,
            phase=request.phase,
            verified=request.verified,
            requested_at=request.requested_at,
            started_at=request.started_at,
            completed_at=request.completed_at,
            source_name=request.source_name,
            source_slug=request.source_slug,
            target_tenant_key=request.target_tenant_key,
            target_tenant_name=entry.target_tenant_name,
            target_tenant_slug=entry.target_tenant_slug,
            requested_by_user_key=request.requested_by_user_key,
            requested_by_name=entry.requested_by_name,
            started_by_user_key=request.started_by_user_key,
            started_by_name=entry.started_by_name,
            failure_reason=request.failure_reason,
            # An older record carries only the catalogue subset.
            failure_entries=request.failure_entries or request.missing_catalog_entries,
            failure_entries_total=request.failure_entries_total,
            catalogue_refusals=CatalogueRefusalResponse.from_refusals(request.catalogue_refusals),
        )


class TenantImportCarePlanResponse(BaseModel):
    """What became of one shared care plan the refusal names (F-57).

    ``created``: generated now; ``exists``: it is there already, nothing was changed; ``unavailable``: no single shared
    species with phases has this name here; ``postponed``: one call generates a limited number, send the request again.
    """

    model_config = ConfigDict(json_schema_extra={"examples": [{"name": "Tomate", "outcome": "created"}]})

    #: The plan as the archive names it.
    name: str
    outcome: SharedPlanOutcome

    @classmethod
    def from_results(cls, results: list[SharedPlanResult]) -> list[TenantImportCarePlanResponse]:
        return [cls(name=result.name, outcome=result.outcome) for result in results]
