"""Ports of the tenant export and import (REQ-056 §8, #2138)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Collection, Iterator
from datetime import datetime
from typing import Any

from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.tenant_erasure import TenantErasureEntry
from app.domain.models.tenant_export import TenantExportRequest, TenantImportRequest


class ITenantDataStore(ABC):
    """Reads one tenant's rows for an export and writes an import's rows (ArangoDB)."""

    @abstractmethod
    def migration_level(self) -> str | None:
        """The highest applied schema migration of this database (``None`` on a virgin one)."""

    @abstractmethod
    def tenant_document(self, tenant_key: str) -> dict[str, Any] | None:
        """The stored tenant document, or ``None``."""

    @abstractmethod
    def collection_names(self) -> set[str]:
        """Every non-system document collection this database has."""

    @abstractmethod
    def edge_collection_names(self) -> list[str]:
        """Every edge collection this database has (sorted)."""

    @abstractmethod
    def iter_tenant_rows(
        self, entry: TenantErasureEntry, *, tenant_key: str, parent_keys: dict[str, list[str]], page_size: int
    ) -> Iterator[list[dict[str, Any]]]:
        """Pages of the tenant's rows of *entry* — the tenant-erasure predicate, never another tenant's row.

        A row belongs to the tenant when it carries the tenant's key in ``entry.tenant_field``
        or points at a parent row of the tenant (``parent_keys``) while carrying no other
        tenant's key. ``keep_if_granted_via`` does not apply: a granted row is still the tenant's.
        """

    @abstractmethod
    def stored_owners(self, ids: list[str]) -> dict[str, str]:
        """``document id -> tenant_key`` (``""`` for a row that names no garden) of those of *ids* that exist."""

    @abstractmethod
    def edges_touching(self, edge_collection: str, ids: list[str]) -> list[dict[str, Any]]:
        """Every edge of *edge_collection* whose ``_from`` or ``_to`` is one of *ids*."""

    @abstractmethod
    def existing_global_keys(self, collection: str, keys: list[str], *, any_row: bool = False) -> set[str]:
        """Which of *keys* name a **global** row of *collection* (no tenant's key on it).

        *any_row* for a catalogue whose rows name no garden: a ``tenant_key`` there is a legacy
        stamp, not ownership, and does not hide the row.
        """

    @abstractmethod
    def shared_catalogue_rows(
        self, collection: str, fields: list[str], *, any_row: bool = False
    ) -> list[dict[str, Any]]:
        """*fields* of every **shared** row of a catalogue; an empty list for a collection that is not there.

        *any_row* as in :meth:`existing_global_keys`. The whole catalogue, so the number of reads depends on how many
        catalogues an archive refers to and never on what it lists.
        """

    @abstractmethod
    def granted_catalogue_row(
        self, collection: str, key: str, fields: list[str], *, tenant_key: str
    ) -> dict[str, Any] | None:
        """*fields* of the row *key* of another garden, only while it is granted to *tenant_key* (#1092)."""

    @abstractmethod
    def scientific_names(self) -> set[str]:
        """The scientific name of every species here, of the catalogue and of every garden, without saying whose."""

    @abstractmethod
    def taken_profile_addresses(self, slugs: Collection[str]) -> set[str]:
        """Which of *slugs* are the address of a plant profile here, or blocked (F-39)."""

    @abstractmethod
    def insert_documents(self, collection: str, documents: list[dict[str, Any]]) -> list[str]:
        """Insert one batch in one transaction (all or nothing); returns the written keys."""

    @abstractmethod
    def remove_documents(self, collection: str, keys: list[str]) -> int:
        """Remove the documents *keys* of *collection* (an import's rollback)."""

    @abstractmethod
    def remove_tenant_shell(self, *, tenant_key: str) -> None:
        """Remove a tenant an import founded, its memberships and every edge onto either (rollback)."""


class ITenantExportRequestRepository(IStoredOwner):
    """``tenant_export_requests`` (tenant-scoped; part of the tenant-erasure inventory)."""

    @abstractmethod
    def create(self, request: TenantExportRequest) -> TenantExportRequest: ...

    @abstractmethod
    def get(self, key: str) -> TenantExportRequest | None: ...

    @abstractmethod
    def delete(self, key: str) -> bool: ...

    @abstractmethod
    def list_by_tenant(
        self, *, tenant_key: str, requested_by_user_key: str, offset: int, limit: int
    ) -> list[TenantExportRequest]:
        """One page of the requests one account made for the tenant, newest first."""

    @abstractmethod
    def count_requested_since(self, *, tenant_key: str, since: datetime) -> int:
        """Requests of the tenant since *since*, in every state (the daily limit counts failures too)."""

    @abstractmethod
    def active_keys(self, *, tenant_key: str) -> list[str]:
        """Keys of the tenant's ``pending``/``running`` requests, oldest first."""

    @abstractmethod
    def claim(self, key: str, now: datetime) -> TenantExportRequest | None:
        """``pending`` → ``running`` atomically; ``None`` when it is not pending any more."""

    @abstractmethod
    def update_fields(self, key: str, fields: dict[str, Any]) -> TenantExportRequest | None: ...

    @abstractmethod
    def list_expiry_due(self, now: datetime) -> list[TenantExportRequest]:
        """``completed`` requests past ``expires_at``."""

    @abstractmethod
    def list_stale_active(self, before: datetime) -> list[TenantExportRequest]:
        """``pending``/``running`` requests not touched since *before* (a crashed or lost run)."""

    @abstractmethod
    def delete_finished_before(self, before: datetime) -> int:
        """Remove ``failed``/``expired`` requests finished before *before* (NFR-011 R-40)."""


class ITenantImportRequestRepository(ABC):
    """``tenant_import_requests`` (global: the target tenant comes into being during the run)."""

    @abstractmethod
    def create(self, request: TenantImportRequest) -> TenantImportRequest: ...

    @abstractmethod
    def get(self, key: str) -> TenantImportRequest | None: ...

    @abstractmethod
    def claim(self, key: str, now: datetime) -> TenantImportRequest | None:
        """``pending`` → ``validating`` atomically (the worker's pre-check)."""

    @abstractmethod
    def transition(
        self,
        key: str,
        *,
        from_statuses: Collection[str],
        fields: dict[str, Any],
        stale_before: datetime | None = None,
    ) -> TenantImportRequest | None:
        """Write *fields* only while the record is in one of *from_statuses* — compare-and-set, one AQL write.

        With *stale_before* additionally only while its last activity (``updated_at``, else ``requested_at``) is at
        or before it: the sweep claims a stale record only if nobody revived it since its snapshot. ``None`` when
        the record is in another state (another writer won) or unknown. Every state change of an import goes
        through here (F-17 review SEC-001): the start (``awaiting_start`` → ``queued``), the run's claim, its
        heartbeat and its end, the sweep's claim and end.
        """

    @abstractmethod
    def add_confirmation(
        self,
        key: str,
        *,
        user_key: str,
        confirmed_at: datetime,
        valid_after: datetime,
        statuses: Collection[str],
    ) -> TenantImportRequest | None:
        """Record *user_key*'s confirmation at *confirmed_at* in one write (F-17, D2) while in one of *statuses*.

        Replaces that admin's earlier confirmation and drops every one given at or before *valid_after* (expired);
        another admin's valid confirmation is kept. Leaves ``updated_at`` alone: a confirmation is no activity of
        the import (review SEC-005) — it neither keeps a waiting pre-check alive nor masks a dead run's heartbeat.
        ``None`` for an unknown key or a record in another state.
        """

    @abstractmethod
    def update_fields(self, key: str, fields: dict[str, Any]) -> TenantImportRequest | None: ...

    @abstractmethod
    def delete_finished_before(self, before: datetime) -> int:
        """Remove ``completed``/``failed``/``expired`` requests that ended before *before* (NFR-011 R-40, F-33)."""

    @abstractmethod
    def list_stale_active(self, before: datetime) -> list[TenantImportRequest]:
        """``pending``/``validating``/``queued``/``running`` requests not touched since *before* (a run that died,
        SEC-007), and every ``cleanup_pending`` one (a rollback that left rows, SEC-R2-03), whatever its age.

        Never an ``awaiting_start`` one: a pre-checked archive waits for its start until :meth:`list_expiry_due`
        takes it, however long nobody touched it (F-33 acceptance-4)."""

    @abstractmethod
    def list_expiry_due(self, uploaded_before: datetime) -> list[TenantImportRequest]:
        """``awaiting_start`` requests uploaded (``requested_at``) at or before *uploaded_before* — the pre-checks
        nobody started in time (F-33 acceptance-4) — and every ``expired`` one whose upload is not deleted yet
        (``upload_storage_key`` still set: an earlier deletion failed)."""

    @abstractmethod
    def list_recent(self, *, offset: int, limit: int) -> list[TenantImportRequest]:
        """One page of every import request, newest upload first (F-33 acceptance-1)."""
