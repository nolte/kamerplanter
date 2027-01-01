"""Domain models for the declared tenant erasure (REQ-024 / REQ-025, #1769).

Tenant deletion used to remove storage, the derived indexes, memberships,
invitations, assignments and the tenant document, and nothing else: every other
collection holding the tenant's rows kept them under a ``tenant_key`` that
pointed at nothing. These models carry the declared inventory that replaces
the hand-written list (:class:`TenantErasureEntry`), what one run did with it
(:class:`TenantErasureReport`) and the persisted proof plus retry state
(:class:`TenantErasureRecord`).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

#: What tenant deletion does with an inventoried collection's rows of the tenant.
#:
#: * ``delete`` — the rows go, together with every edge that touches them;
#: * ``pseudonymize`` — the rows stay because a retention law keeps them (CanG,
#:   PflSchG); every account key on them becomes that account's tombstone hash
#:   and their free-text name fields are emptied (the account erasure's
#:   ``tombstone_hash`` rules for the same collection, not a second copy);
#: * ``retain`` — the rows stay untouched, for the reason given (an audit log
#:   with its own retention purge, a row that only *looks* tenant-owned).
type TenantErasureAction = Literal["delete", "pseudonymize", "retain"]

#: Which entry point asked for the deletion. ``account_erasure`` is the erasure of
#: the tenant's owner: a personal tenant goes with its owner's account, whoever else
#: is an active member of it (#1788, erasure together #1824). ``orphaned_organisation``
#: (#2134) is an organisation an account erasure left without anybody who can
#: administer it: it runs into the grace of #2123 and is erased afterwards.
#: ``abandoned_import`` (#2138) is the ``importing`` tenant of an import whose run died; the hourly
#: sweep of ``retention.expire_data_exports`` erases it.
type TenantErasureOrigin = Literal[
    "tenant_management", "platform_admin", "account_erasure", "orphaned_organisation", "abandoned_import"
]

#: ``scheduled`` (#2123, MT-027) — accepted and inside its cancellable grace
#: (``scheduled_for``); nothing has been erased and no run has claimed it. The daily
#: ``resume_tenant_erasures`` beat claims it once ``scheduled_for`` has passed, and
#: ``cancel_tenant_erasure`` withdraws it until then. A record is never ``scheduled``
#: again once a run has claimed it.
type TenantErasureStatus = Literal["scheduled", "in_progress", "completed", "partially_completed"]

#: How the requester of a tenant deletion confirmed it was really them (#1791):
#: ``password`` — the current password of an account that has one; ``oidc_reauth`` —
#: an account without a local password signed in again at its identity provider
#: (#1815); ``email_code`` — one whose providers cannot do that entered the code
#: mailed to it. ``slug_confirmation`` is written no more: it marks
#: records from before #1815, when the echoed slug alone confirmed such an account.
#: ``account_erasure_no_interactive_step_up`` — nobody asked interactively: the
#: tenant is a personal tenant of the erased account, and the account
#: erasure that decided it (itself re-authenticated, a platform admin, or the
#: unverified cleanup) took no step-up for the tenant (#1788).
#: ``abandoned_import_no_interactive_step_up`` (#2138) — the sweep of a dead import: the admin's
#: ``tenant_import`` step-up confirmed the import, nobody asks for its removal.
type TenantDeletionStepUp = Literal[
    "oidc_reauth",
    "email_code",
    "slug_confirmation",
    "account_erasure_no_interactive_step_up",
    "password",
    "abandoned_import_no_interactive_step_up",
]


class TenantDeletionConfirmation(BaseModel):
    """The step-up a tenant deletion carries in its request body (#1791).

    ``confirm_slug`` is the tenant's slug typed back by the requester — for every
    account; ``password`` is the requester's current password, required when the
    account has one; ``step_up_code`` the one-time code mailed to an account without
    one (#1815). Checked by ``TenantService.delete_tenant`` for both routes.
    """

    model_config = {"frozen": True}

    confirm_slug: str
    password: str | None = None
    step_up_code: str | None = None
    step_up_token: str | None = None


class TenantErasureCancelConfirmation(BaseModel):
    """The step-up a cancellation of a scheduled tenant deletion carries (#2123).

    No slug echo: cancelling destroys nothing. Still a step-up act — it reopens a
    tenant its management (or a platform admin) deliberately froze, so it is the
    requester's own current password, the mailed code of an account without one, or
    the token of a fresh re-authentication (``tenant_erasure_cancel``, bound to the
    tenant's key).
    """

    model_config = {"frozen": True}

    password: str | None = None
    step_up_code: str | None = None
    step_up_token: str | None = None


class TenantErasureParent(BaseModel):
    """A row belongs to the tenant because its parent row does.

    ``field`` holds the parent's ``_key``; ``where`` narrows a polymorphic
    reference (``workflow_executions.entity_key`` names a plant, a location, a
    tank or a run, told apart by ``entity_type``).
    """

    model_config = {"frozen": True}

    field: str
    collection: str
    where: dict[str, str] = Field(default_factory=dict)


class TenantErasureEntry(BaseModel):
    """One collection of the declared tenant-erasure inventory.

    A row of *collection* belongs to the tenant when its ``tenant_key`` is the
    tenant's key, **or** when one of *parents* points at a row of the tenant —
    ``locations``/``slots`` carry a ``tenant_key`` field that no write path fills
    (#1397), so their site is the only reliable anchor.

    A species' life cycle, its phases and their targets carry no tenant key at all: with
    *only_through_parents* the parent alone decides (F-62).

    No field value spares a row that carries the tenant's key: the value-based
    ``keep_when`` exception kept a tenant's own ``is_system`` rows through the
    erasure (#2027 follow-up) and is gone; ``extra="forbid"`` makes an entry that
    still passes it fail at import instead of being silently ignored.
    """

    model_config = {"frozen": True, "extra": "forbid"}

    collection: str
    action: TenantErasureAction
    #: The field holding the tenant's key. ``tenant_key`` everywhere but on an
    #: API key, whose tenant restriction is ``tenant_scope`` (#1769 review GDPR-007).
    tenant_field: str = "tenant_key"
    parents: tuple[TenantErasureParent, ...] = ()
    #: The collection has no tenant key of its own: a key stamped on a row is no ownership (#1397), and the
    #: erasure removes a row only once its parent is gone. What hangs on a species that stays for another
    #: garden therefore stays with it, also when the grant came after the rows were selected (F-62). Nor does it
    #: remove a row that something left behind still uses, by an edge of the named graph or by a stored field (a plant's
    #: ``current_phase_key``), or one that hangs on such a row or follows it in the chain of phases.
    only_through_parents: bool = False
    #: An edge collection; a row something other than this tenant points at through it stays: a species or
    #: cultivar another tenant was granted (``tenant_has_access``, #1638).
    keep_if_granted_via: str | None = None
    #: Why the rows are not deleted. Required for ``pseudonymize`` and ``retain``.
    reason: str | None = None

    @model_validator(mode="after")
    def _reason_for_what_stays(self) -> TenantErasureEntry:
        if self.action != "delete" and not (self.reason and self.reason.strip()):
            msg = f"tenant-erasure entry '{self.collection}' keeps rows ({self.action}) and must say why"
            raise ValueError(msg)
        if self.only_through_parents and (self.action != "delete" or not self.parents):
            msg = f"tenant-erasure entry '{self.collection}' is reached only through parents and must declare one"
            raise ValueError(msg)
        return self


class TenantErasurePseudonymization(BaseModel):
    """The account-key fields of an ``pseudonymize`` entry, read off the account erasure's rules."""

    model_config = {"frozen": True}

    collection: str
    user_field: str
    clear_fields: tuple[str, ...] = ()


class TenantErasurePlan(BaseModel):
    """What one run of the executor is asked to do for one tenant."""

    tenant_key: str
    tenant_collection: str
    entries: list[TenantErasureEntry]
    pseudonymizations: list[TenantErasurePseudonymization] = Field(default_factory=list)
    #: Collections that may hold rows stamped with the tenant's key and are
    #: deliberately left alone — the ``retain`` entries and the declared
    #: non-tenant collections. Everything else still holding such a row after the
    #: run is residue.
    residue_exempt: list[str] = Field(default_factory=list)
    #: Parent keys an earlier attempt of this deletion resolved (#1769 review
    #: SEC-001). A parent it deleted cannot be re-selected, so a child written
    #: after that attempt's snapshot is reached only through these.
    known_parent_keys: dict[str, list[str]] = Field(default_factory=dict)


class TenantErasureOutcome(BaseModel):
    """What the run did with one inventoried collection."""

    collection: str
    action: TenantErasureAction
    matched: int = Field(default=0, ge=0)
    affected: int = Field(default=0, ge=0)
    #: The tenant's rows that stay because something outside the tenant uses them: a species another garden was
    #: granted with everything it grows by, a phase a shared species reads or another garden's plant stands in (F-62).
    #: Not residue.
    kept: int = Field(default=0, ge=0)


class TenantErasureReport(BaseModel):
    """The executor's account of one run. Names no account and no tenant."""

    outcomes: list[TenantErasureOutcome] = Field(default_factory=list)
    edges_removed: int = Field(default=0, ge=0)
    tenant_document_removed: bool = False
    #: The keys of every parent collection's rows this run resolved, merged with
    #: :attr:`TenantErasurePlan.known_parent_keys` — persisted for the retry.
    parent_keys: dict[str, list[str]] = Field(default_factory=dict)
    #: Inventoried collections the database does not have (they hold no rows).
    absent_collections: list[str] = Field(default_factory=list)
    #: What still holds the tenant after the commit: ``<collection>`` for an
    #: inventoried collection with residue, ``undeclared:<collection>`` for a
    #: collection outside the inventory holding a row stamped with the tenant's
    #: key, ``tenants`` when the tenant document survived. Non-empty means the
    #: deletion is **not** complete.
    unreached: list[str] = Field(default_factory=list)


class TenantErasureRecord(BaseModel):
    """Persisted proof and retry state of one tenant deletion (#1769).

    Keyed per tenant (:meth:`TenantErasureEngine.record_key`), so two concurrent
    deletions of one tenant collide instead of running twice. Carries no tenant
    name, slug or owner — a personal tenant's name is its owner's display name.
    """

    key: str | None = Field(default=None, alias="_key")
    tenant_key: str
    tenant_type: str
    origin: TenantErasureOrigin
    #: Who asked, as the salted log reference (``ErasureEngine.log_subject``) —
    #: never the account key: the record outlives the tenant and possibly the
    #: account (#1791). ``None`` on records written before #1791.
    requested_by_subject: str | None = None
    #: How the requester confirmed the deletion (#1791).
    step_up: TenantDeletionStepUp | None = None
    #: Salted HMAC of the tenant's slug — never the slug, which for a personal
    #: tenant is its owner's name. Lets a retry confirm with the slug the caller
    #: saw after an earlier attempt already removed the tenant document (#1791).
    slug_digest: str | None = None
    status: TenantErasureStatus = "in_progress"
    requested_at: datetime | None = None
    #: The end of the cancellable grace of a ``scheduled`` deletion (#2123): the
    #: request time plus ``RETENTION_TENANT_ERASURE_GRACE_DAYS``. ``None`` for a
    #: deletion that ran at once (grace ``0``, an account erasure's personal tenant).
    scheduled_for: datetime | None = None
    completed_at: datetime | None = None
    attempt_count: int = Field(default=0, ge=0)
    last_attempt_at: datetime | None = None
    next_attempt_at: datetime | None = None
    error_message: str | None = None
    #: When the deletion first failed ``TENANT_ERASURE_ESCALATE_AFTER_ATTEMPTS``
    #: times in a row — the operator is alerted once (#1792). ``None`` until then.
    escalated_at: datetime | None = None
    #: The external/storage phase, as it reported (#1753, #1759).
    reference_index_binding: str | None = None
    reference_index_removed: int | None = Field(default=None, ge=0)
    pest_prototype_binding: str | None = None
    pest_prototypes_removed: int | None = Field(default=None, ge=0)
    storage_objects_removed: int | None = Field(default=None, ge=0)
    #: Raw sensor readings removed from TimescaleDB (#1769 review GDPR-001).
    timeseries_rows_removed: int | None = Field(default=None, ge=0)
    #: The ArangoDB phase, as the executor reported it.
    outcomes: list[TenantErasureOutcome] = Field(default_factory=list)
    edges_removed: int | None = Field(default=None, ge=0)
    unreached: list[str] = Field(default_factory=list)
    #: Parent keys resolved by earlier attempts (SEC-001); fed into the retry.
    parent_keys: dict[str, list[str]] = Field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"populate_by_name": True}
