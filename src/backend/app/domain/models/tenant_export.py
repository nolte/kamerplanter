"""Domain models of the tenant export and import (REQ-056 §8, §13.3, §13.5, #2138).

A tenant export is an archive of every row a tenant owns — the collections of the
tenant-erasure inventory minus declared exclusions, the edges between them (or onto a
global catalogue row), and the memberships as ``members.jsonl`` without any e-mail
address. An import always founds a **new** tenant and gives every document a new
key: ``_key`` is global per collection, so an archive cannot be written back into a
shared database without a key-mapping table (§8.4).

The request records live in ``tenant_export_requests`` (tenant-scoped, part of the
tenant-erasure inventory) and ``tenant_import_requests`` (global: the target tenant
only comes into being during the run).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.common.enums import AdminScope, TenantRole

#: Who asked for the export (REQ-056 §8.2).
type TenantExportOrigin = Literal["tenant_management", "platform_admin"]

#: ``pending`` (recorded, task dispatched) → ``running`` (a worker claimed it) →
#: ``completed`` (archive stored) / ``failed`` (``failure_reason``) → ``expired``
#: (the archive is gone after NFR-011 R-05).
type TenantExportStatus = Literal["pending", "running", "completed", "failed", "expired"]

#: The pre-check (F-17, #3140): ``pending`` (upload stored, pre-check dispatched) → ``validating`` (the worker reads
#: the archive with every check that needs no plan) → ``awaiting_start`` (origin, ``verified`` and the member preview
#: are on the record, the upload is kept; no tenant exists) — or ``failed`` with the archive's code.
#: The start: ``awaiting_start`` → ``queued`` (an admin with a fresh confirmation sent mapping and plan) →
#: ``running`` (the worker re-reads the stored upload; the new tenant's key is recorded before it is founded) →
#: ``completed``. A run that fails after the start founds nothing and returns to ``awaiting_start`` with its code
#: (the upload is kept, the record is startable again). ``cleanup_pending``: its rollback could not remove
#: everything; the tenant is still ``importing`` (unreachable) and ``target_tenant_key`` names it until the hourly
#: sweep has erased it through the tenant-erasure inventory (SEC-R2-03), then the record is startable again — or
#: ``failed`` when it has no upload left. ``expired`` (F-33): nobody started the pre-checked archive within
#: :data:`PRECHECK_VALIDITY` of its upload — the upload is deleted, the member preview emptied, a start refused.
type TenantImportStatus = Literal[
    "pending",
    "validating",
    "awaiting_start",
    "queued",
    "running",
    "completed",
    "failed",
    "cleanup_pending",
    "expired",
]

#: The phase of a started run (F-33 acceptance-3): ``validating`` while the worker reads and verifies the stored
#: upload again, ``writing`` from the moment it names the new tenant until the last row and object is written,
#: ``readings`` while it writes the archive's raw readings and has their hourly and daily values built (F-16
#: acceptance-7). ``None`` outside a run.
type TenantImportPhase = Literal["validating", "writing", "readings"]

#: F-33 (R6, decision 2026-11-17) — a pre-checked archive stays startable this long from its upload; the hourly sweep
#: then deletes the upload and ends the record ``expired``. Counted from ``requested_at``, not from activity.
PRECHECK_VALIDITY = timedelta(hours=24)

#: D2 (F-17, 2026-11-27) — a platform admin's step-up for one archive lets that admin, and only that admin, see the
#: archive's member names and start the import for this long.
IMPORT_CONFIRMATION_TTL = timedelta(hours=1)

#: The step-up target of an import names the archive by its content (SEC-009): this prefix …
IMPORT_TARGET_PREFIX = "archive:"

#: … and this many hex digits of the upload's SHA-256 (128 bit). The record states the target (``step_up_target``).
IMPORT_TARGET_DIGITS = 32

#: Every target :func:`import_step_up_target` produces, and nothing else: what a factor for ``tenant_import`` may be
#: issued for (``StepUpTargetAuthorizer``). Derived from the two constants above, never written out a second time.
IMPORT_TARGET_PATTERN = re.compile(rf"{re.escape(IMPORT_TARGET_PREFIX)}[0-9a-f]{{{IMPORT_TARGET_DIGITS}}}")


def import_step_up_target(archive_sha256: str) -> str:
    """``archive:<first 32 hex of the archive's SHA-256>`` — the one place the import's step-up target is built.

    *archive_sha256* is the hex digest as :func:`hashlib.sha256` writes it (lower case).
    """
    return f"{IMPORT_TARGET_PREFIX}{archive_sha256[:IMPORT_TARGET_DIGITS]}"


#: The only failure reasons a requester reads on the record (never an exception text). ``too_large``: past the
#: export limit (the smaller of quota + 10 % and the import limit) or no space left to write it; ``not_importable``:
#: within the size, but the import's reader or object check would refuse it (REQ-056 §8.3 v1.9, #3140).
type TenantExportFailureReason = Literal[
    "too_large", "not_importable", "tenant_not_exportable", "storage_unavailable", "internal_error"
]

#: Why a shared catalogue row an archive names has no place in an installation (F-56, #3393): ``missing`` - no shared
#: row has the name; ``ambiguous`` - several have; ``ambiguous_in_source`` - several had where the archive was written;
#: ``own_species`` - the row belongs to a species the garden owns and does not travel with it: in an archive from
#: before F-62 a phase, a life cycle or a harvest indicator, today only a shared cultivar below such a species;
#: ``unnamed`` - the row stands in the source, but nothing names it;
#: ``name_reused`` - the entry was renamed since the export and another one has its name now.
#: ``already_exists`` is the opposite case: the garden brings a species of its own whose scientific name is taken
#: here. It never says by whom (F-62).
type CatalogueRefusalReason = Literal[
    "missing", "ambiguous", "ambiguous_in_source", "name_reused", "own_species", "unnamed", "already_exists"
]


class CatalogueRefusal(BaseModel):
    """One catalogue row an archive refers to or brings that an import does not place, by its name in the archive."""

    catalogue: str
    #: The names its natural key consists of; for a row nothing names its key in the archive.
    name: str
    reason: CatalogueRefusalReason
    #: ``False``: :attr:`name` is only a key of the archive, which says nothing to a reader (F-57).
    named: bool = True
    #: Records of the archived garden that refer to the row, each counted once; ``None`` when nobody counted them.
    affected_records: int | None = None
    #: The shared care plan the row is or belongs to, when it is missing here and can be generated here (F-57).
    care_plan: str | None = None


class EmptiedLinks(BaseModel):
    """What the records of a garden's past lose, because this installation does not have it (#3510)."""

    #: One per missing entry, with the number of its records.
    entries: list[CatalogueRefusal] = Field(default_factory=list)
    #: The records, each counted once whatever it refers to.
    records: int = 0


#: Entries a failed export or import keeps on its record (REQ-056 §8.3, §8.4 v1.9).
MAX_FAILURE_ENTRIES = 200


class TenantExportRequest(BaseModel):
    """One requested tenant export (REQ-056 §13.3)."""

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str
    requested_by_user_key: str
    origin: TenantExportOrigin
    status: TenantExportStatus = "pending"
    failure_reason: TenantExportFailureReason | None = None
    #: ``not_importable``: the limit of the import the archive violated (the refusing check's message — part names
    #: and numbers, never a value of a record).
    failure_detail: str | None = None
    #: ``not_importable``: at most :data:`MAX_FAILURE_ENTRIES` affected entries — part and object paths, catalogue
    #: rows, or ``<collection>/<key>: <field path>`` of a row the data model refuses (#3204); never a value.
    failure_entries: list[str] = Field(default_factory=list)
    #: How many entries the check found, kept or not (F-57); ``None`` on a record from before.
    failure_entries_total: int | None = None
    #: ``completed``: the catalogue rows an import of this archive refuses until an admin has settled them (F-56).
    catalogue_notes: list[CatalogueRefusal] = Field(default_factory=list)
    #: How many such rows there are, kept or not (F-57).
    catalogue_notes_total: int | None = None
    #: ``completed``: the format of the archive; ``None`` on a row finished before formats were recorded (format 1).
    archive_format: str | None = None
    #: The archive's object-storage key (``t/<tenant>/tenant_export/<export_key>.zip``). The spec
    #: draft named an attachment key; the archive has no attachment record (it must not count
    #: against the storage quota, nor be exported itself), so the request holds the object key.
    storage_key: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    #: Rows per archive part (``collections/<name>.jsonl``, ``edges/<name>.jsonl``, ``members.jsonl``).
    counts: dict[str, int] = Field(default_factory=dict)
    requested_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    #: ``completed_at`` + NFR-011 R-05 (``RETENTION_EXPORT_FILE_RETENTION_HOURS``).
    expires_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}


class TenantImportMemberGrant(BaseModel):
    """What the importing admin confirmed for one archive member (SEC-003 of the PR #2267 review).

    The role and scopes are the admin's, never ``members.jsonl``'s: an archive is a file
    someone handed over, and a role written into it must not become a grant by itself.
    """

    account_key: str
    role: TenantRole
    admin_scopes: list[AdminScope] = Field(default_factory=list)


class TenantImportStoredGrant(TenantImportMemberGrant):
    """A grant as the import record stores it: the archive member it is for, beside the account (#3229).

    ``archive_key`` is the member's key in the archive — on this one installation the key of an account here, as
    ``member_preview[].user_key`` is. Stored as an element of a list rather than as the key of a dict, so the account
    erasure reaches it with the element rule it applies to ``member_preview`` (a dict key is no field a rule can name).
    """

    archive_key: str


def stored_member_grants(grants: Mapping[str, TenantImportMemberGrant]) -> list[dict[str, Any]]:
    """``archive key → grant`` as the import record stores it: one :class:`TenantImportStoredGrant` per member."""
    return [
        TenantImportStoredGrant(archive_key=archive_key, **grant.model_dump()).model_dump(mode="json")
        for archive_key, grant in grants.items()
    ]


class TenantImportConfirmation(BaseModel):
    """One platform admin's step-up for the archive of an import record (F-17 acceptance-3, D2).

    Bound to the admin who gave it and valid :data:`IMPORT_CONFIRMATION_TTL` from ``confirmed_at``: it shows that
    admin the member names and admits that admin's start. The upload's own step-up is the uploader's confirmation.
    """

    confirmed_by_user_key: str
    confirmed_at: datetime


class TenantImportPreviewMember(BaseModel):
    """One line of the archive's ``members.jsonl`` as the pre-check shows it (F-17 acceptance-1).

    ``user_key`` is the member's key in the archive — on this one installation the key of an account here — and the
    key the start's ``member_mapping`` names. ``role`` and ``admin_scopes`` are the archive's: a pre-selection for the
    admin, never a grant (SEC-003). The display name is personal data: shown only to an admin with a fresh
    confirmation of their own, never logged or audited.
    """

    user_key: str
    display_name: str | None = None
    role: str
    admin_scopes: list[str] = Field(default_factory=list)


class TenantImportRequest(BaseModel):
    """One import of a tenant archive by a platform admin (REQ-056 §13.5)."""

    key: str | None = Field(default=None, alias="_key")
    #: The platform admin who uploaded the archive (stays the uploader whoever starts it, F-17 acceptance-4).
    requested_by_user_key: str
    status: TenantImportStatus = "pending"
    #: The format the import reads (``kamerplanter-tenant-export/2``); the reader refuses any other.
    source_format: str
    #: The uploaded archive: kept from the upload through the pre-check and every failed start (F-17 acceptance-6),
    #: deleted when the import completes or the record ends ``failed`` or ``expired`` (on ``expired`` the key stays
    #: until the object is gone, so the sweep retries a deletion that failed).
    upload_storage_key: str | None = None
    #: ``member_mapping`` resolved at the start: per archive member its account and confirmed role
    #: (:meth:`grants_by_archive_key` reads it as the run uses it). Emptied when the run ends, whatever its outcome.
    member_grants: list[TenantImportStoredGrant] = Field(default_factory=list)
    #: Origin of the archive: ``name`` and ``slug`` of ``tenant.json`` (F-17 acceptance-1), from the pre-check. Kept
    #: until the record is purged (NFR-011 R-40): the import list names the source of every entry (F-33).
    source_name: str | None = None
    source_slug: str | None = None
    #: Set only when the archived tenant is a personal one: its owner's archive key (on this installation the account
    #: key). A personal tenant's name is its owner's, so the account erasure matches this key and empties the origin.
    #: Never part of a response.
    source_owner_user_key: str | None = None
    #: The archive's members (``members.jsonl``), from the pre-check; emptied when the record ends (``completed``,
    #: ``failed``, ``expired``) — kept while a failed run leaves the record startable.
    member_preview: list[TenantImportPreviewMember] = Field(default_factory=list)
    #: The admins' step-ups for this archive, at most one per admin; expired ones are dropped on the next
    #: confirmation, all of them when the record ends.
    confirmations: list[TenantImportConfirmation] = Field(default_factory=list)
    #: The platform admin who started the import last: the acting admin of the run (audit actor, fallback owner).
    started_by_user_key: str | None = None
    #: The phase of the started run while it is ``running`` (F-33 acceptance-3); ``None`` otherwise.
    phase: TenantImportPhase | None = None
    started_at: datetime | None = None
    #: The archive carried this installation's valid signature (SEC-003); ``False`` = unverified. ``None`` until the
    #: worker has read the archive: the upload answer no longer opens it (REQ-056 §8.4 v1.9, #3140).
    verified: bool | None = None
    plan_key: str | None = None
    #: The uploaded archive's SHA-256 (hex): the audit names the archive by it (I9).
    archive_sha256: str | None = None
    target_tenant_key: str | None = None
    #: Rows written per collection; no contents.
    report: dict[str, int] = Field(default_factory=dict)
    #: A code (``IMPORT_*`` or a quota code), never an exception text.
    failure_reason: str | None = None
    #: At most :data:`MAX_FAILURE_ENTRIES` entries the failure names, for every code (REQ-056 §8.4 v1.9): identifiers
    #: from the archive (names of shared catalogue rows, member and row keys, part and object paths with a stated type),
    #: never a content.
    #: Each printable (no control or bidi characters), cut to 256 characters, all within 16 KiB (#3140 review).
    failure_entries: list[str] = Field(default_factory=list)
    #: How many entries the failure has, kept or not (F-57); ``None`` on a record from before.
    failure_entries_total: int | None = None
    #: The ``IMPORT_MISSING_CATALOG_ENTRIES`` subset of ``failure_entries``, kept for existing clients.
    missing_catalog_entries: list[str] = Field(default_factory=list)
    #: The catalogue rows the failure names, each with its reason (F-56); ``failure_entries`` holds the same as text.
    catalogue_refusals: list[CatalogueRefusal] = Field(default_factory=list)
    #: The shared templates and nutrient plans missing here whose link the import leaves empty in records of the past,
    #: each with the number of these records (#3510): what the pre-check found, and once ``completed`` what the run did.
    #: Bounded like the refusals; an entry here never refuses.
    emptied_catalogue_entries: list[CatalogueRefusal] = Field(default_factory=list)
    #: How many such entries there are, kept or not; ``None`` on a record from before.
    emptied_catalogue_entries_total: int | None = None
    #: How many records of the past lose a link, each counted once.
    emptied_records: int | None = None
    requested_at: datetime
    completed_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}

    @field_validator("member_grants", mode="before")
    @classmethod
    def _grants_stored_as_a_dict(cls, value: Any) -> Any:
        """A record started before #3229 stored ``{archive key: grant}``; it is read as the list it is now.

        Such a record is ``queued`` or ``running`` at most until its run ends or the stale sweep ends it (6 h), and
        every end empties the grants — but the worker that picks it up after the upgrade reads it with this model.
        """
        if isinstance(value, Mapping):
            return [{**dict(grant), "archive_key": archive_key} for archive_key, grant in value.items()]
        return value

    def grants_by_archive_key(self) -> dict[str, TenantImportMemberGrant]:
        """The grants as the run applies them: archive key → account and confirmed role.

        The start never stores one archive key twice. Two entries the account erasure re-keyed to the same marker
        collapse into one here; the run refuses that key either way (the marker is no archive member to it).
        """
        return {
            grant.archive_key: TenantImportMemberGrant(
                account_key=grant.account_key, role=grant.role, admin_scopes=list(grant.admin_scopes)
            )
            for grant in self.member_grants
        }


class TenantArchiveMember(BaseModel):
    """One line of ``members.jsonl`` — no e-mail address, no account document (REQ-056 E-09)."""

    user_key: str
    display_name: str | None = None
    role: str
    admin_scopes: list[str] = Field(default_factory=list)
    is_active: bool = True
    joined_at: str | None = None


#: What one text of ``catalogue.jsonl`` may hold; a name in the catalogue is far shorter.
MAX_CATALOGUE_TEXT = 2000


class ArchivedCatalogueEntry(BaseModel):
    """One line of ``catalogue.jsonl``: a shared catalogue row the archive refers to, by name (F-56, #3393).

    ``name`` holds the fields of the row's natural key (:data:`~app.domain.engines.catalogue_identity.CATALOGUE_KEYS`);
    a field that refers to another row holds that row's key **in the archive**, which has a line of its own or is a
    record of the garden. An uploaded archive is untrusted: no field is coerced and every text is bounded.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    collection: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    key: Annotated[str, StringConstraints(min_length=1, max_length=254)]
    #: ``None``: the row stands in the source, but nothing names it.
    name: (
        dict[
            Annotated[str, StringConstraints(max_length=64)],
            Annotated[str, StringConstraints(max_length=MAX_CATALOGUE_TEXT)],
        ]
        | None
    ) = None
    #: With the key the proof that a row of the **same** installation is still this one, after a rename as well.
    created_at: Annotated[str, StringConstraints(max_length=64)] | None = None
    #: Several shared rows of the source have the name: nobody can say which one an importer would mean.
    ambiguous: bool = False


class TenantArchiveReadings(BaseModel):
    """What the reader found in ``timeseries/readings.csv`` (F-16): row counts per series and the first raw instant.

    The rows themselves are never held: the reader checks the part's checksum and every row's shape while it
    streams it, and the import streams it again from the stored archive to write it.
    """

    part: str
    raw_rows: int = 0
    hourly_rows: int = 0
    daily_rows: int = 0
    #: The earliest ``time`` of a ``raw`` row (any sensor) — where the import's cut-off is counted from.
    first_raw: datetime | None = None
    #: The earliest bucket of an ``hourly`` row (any sensor) — before its day the import writes the archived daily
    #: buckets instead of building them (F-34).
    first_hourly: datetime | None = None


class TenantArchive(BaseModel):
    """A verified, parsed archive (checksums and format checked before this exists).

    ``collections`` and ``edges`` hold the documents as stored in the source — with
    their *source* keys; nothing of it may reach a database before the key mapping
    rewrote it (:class:`~app.domain.engines.tenant_import_engine.TenantImportEngine`).
    """

    format: str
    source_tenant_key: str
    source_migration: str | None = None
    tenant: dict[str, object]
    collections: dict[str, list[dict[str, object]]] = Field(default_factory=dict)
    edges: dict[str, list[dict[str, object]]] = Field(default_factory=dict)
    members: list[TenantArchiveMember] = Field(default_factory=list)
    #: The shared catalogue rows the records and edges refer to (``catalogue.jsonl``, F-56).
    catalogue: list[ArchivedCatalogueEntry] = Field(default_factory=list)
    objects: dict[str, bytes] = Field(default_factory=dict)
    #: The unpacked length of every ``objects/`` part, by path, as read from the archive — filled whether the
    #: reader kept the bytes in ``objects`` or only streamed them (``read_tenant_archive(keep_objects=False)``,
    #: the export's read-back, #3140). The object checks read sizes from here, never ``len(objects[...])``.
    object_sizes: dict[str, int] = Field(default_factory=dict)
    #: The manifest carries this installation's signature and it matches (SEC-003). ``False`` for an
    #: archive another installation wrote, an unsigned one, or one changed after it was signed: its
    #: content is then only as trustworthy as the person who handed it over.
    verified: bool = False
    #: Optional ``timeseries/`` parts this reader checks but does not know (none in format 1 but the readings
    #: part), with the row count the manifest states — reported, never imported.
    ignored_parts: dict[str, int] = Field(default_factory=dict)
    #: ``timeseries/readings.csv`` as checked by the reader (F-16); ``None`` when the archive has none.
    readings: TenantArchiveReadings | None = None

    @model_validator(mode="after")
    def _sizes_of_kept_objects(self) -> TenantArchive:
        """A kept object always has its size: an archive built from ``objects`` alone is checked like one read."""
        for path, data in self.objects.items():
            self.object_sizes.setdefault(path, len(data))
        return self


class TenantImportOutcome(BaseModel):
    """What one import run wrote (returned to the caller; only ``report`` is persisted)."""

    tenant_key: str
    report: dict[str, int] = Field(default_factory=dict)
    #: ``collection -> {source key: new key}``. Held in memory only, for the caller (and the
    #: roundtrip test); never stored — it would map the source installation's keys.
    key_mapping: dict[str, dict[str, str]] = Field(default_factory=dict)
    nulled_references: int = 0
    emptied: EmptiedLinks = Field(default_factory=EmptiedLinks)
