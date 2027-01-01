"""NFR-013 §2.2 — repository interface for the ``attachments`` collection."""

from abc import abstractmethod
from collections.abc import Sequence
from datetime import date, datetime
from typing import Final

from app.common.enums import AttachmentCategory
from app.domain.interfaces.stored_owner import IStoredOwner
from app.domain.models.attachment import Attachment, QualityAssessment


class _Unset:
    """Sentinel distinguishing "field absent" from an explicit ``None``.

    REQ-034 §2.1 v1.2 — the photo-metadata PATCH must tell "do not touch this
    field" apart from "clear this field". ``UNSET`` means leave the stored value
    untouched; an explicit ``None`` clears it. A dedicated singleton type keeps
    the distinction explicit and type-checkable rather than overloading ``None``.
    """

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return "UNSET"


UNSET: Final[_Unset] = _Unset()


class IAttachmentRepository(IStoredOwner):
    @abstractmethod
    def create(self, attachment: Attachment) -> Attachment: ...

    @abstractmethod
    def get(self, key: str, tenant_key: str) -> Attachment | None: ...

    def get_many(self, keys: Sequence[str], *, tenant_key: str) -> dict[str, Attachment]:
        """The tenant's records among *keys*, by key; an absent or another tenant's key is missing from the map.

        #2715 item 7: a gallery read names up to 50 photos, so a store answers them in one round trip. This default
        asks :meth:`get` per key (a fake, a tool); the ArangoDB repository overrides it with one query.
        """
        found: dict[str, Attachment] = {}
        for key in dict.fromkeys(keys):
            attachment = self.get(key, tenant_key)
            if attachment is not None:
                found[key] = attachment
        return found

    def releasable_after_location_delete(
        self, attachment_ids: Sequence[str], *, tenant_key: str, location_keys: Sequence[str]
    ) -> list[str]:
        """The tenant's ``location`` records among *attachment_ids* that nothing names once *location_keys* are gone.

        #2715 review F: what a bed delete's discard would remove, asked before the delete (the import dry run). The
        ArangoDB repository answers it with the reference scan; a store without one does not guess.
        """
        raise NotImplementedError

    @abstractmethod
    def delete(self, key: str, tenant_key: str) -> bool: ...

    @abstractmethod
    def take_off_profiles(self, key: str, *, tenant_key: str) -> None:
        """No plant profile of the garden has this photo as its photo or title image any more (REQ-055 §9.2)."""

    @abstractmethod
    def update_metadata(
        self,
        key: str,
        tenant_key: str,
        *,
        caption: str | None | _Unset = UNSET,
        taken_on: date | None | _Unset = UNSET,
    ) -> Attachment | None:
        """REQ-034 §2.1 v1.2 — patch the user-editable photo metadata.

        Tenant-scoped: only an attachment whose ``tenant_key`` matches is
        touched (cross-tenant updates surface as ``None``). Only the fields that
        are **not** :data:`UNSET` are written, so this is a true PATCH —
        passing ``caption=None`` clears the caption while omitting it leaves the
        stored value intact. Returns the updated attachment, or ``None`` when no
        matching attachment exists. Does not change any other field.
        """

    @abstractmethod
    def update_quality_assessment(
        self,
        key: str,
        tenant_key: str,
        assessment: QualityAssessment,
    ) -> Attachment | None:
        """REQ-034 §4a.2 — persist (overwrite) a photo's quality assessment.

        Tenant-scoped: only an attachment whose ``tenant_key`` matches is
        touched (cross-tenant updates surface as ``None``). Re-running an
        assessment overwrites the previous verdict. Returns the updated
        attachment, or ``None`` when no matching attachment exists.
        """

    @abstractmethod
    def mark_renditions_failed(self, tenant_key: str, storage_key: str) -> int:
        """#2108 — record that no rendition can be produced for the object at ``storage_key``.

        Sets ``renditions_failed`` on every record of ``tenant_key`` that holds
        the object — renditions belong to the object, which several uploaders'
        records may share (#1770). Returns the number of records marked.
        """

    @abstractmethod
    def find_by_user(
        self,
        tenant_key: str,
        user_key: str,
        categories: list[AttachmentCategory] | None = None,
    ) -> list[Attachment]:
        """Return all attachments owned by a user (DSGVO erasure lookup).

        When ``categories`` is given, only attachments of those categories are
        returned; otherwise every attachment for the user is returned.
        """

    @abstractmethod
    def anonymize_user_metadata(
        self,
        tenant_key: str,
        user_key: str,
        categories: list[AttachmentCategory] | None = None,
    ) -> int:
        """REQ-025 Phase 0 — anonymise ``created_by`` on a user's attachments.

        Sets ``created_by = '_anonymized'`` for every attachment owned by
        ``user_key`` within ``tenant_key`` (optionally restricted to
        ``categories``). The file itself is left in place — it belongs to the
        tenant record (NFR-013 §6.2 item 3). Returns the number of metadata
        documents updated. Idempotent: already-anonymised documents are skipped.
        """

    @abstractmethod
    def find_by_sha256(self, tenant_key: str, sha256: str) -> Attachment | None:
        """Return any attachment of *tenant_key* whose bytes hash to *sha256*.

        The **byte** half of deduplication (#1770): the caller reuses the stored
        object it points at, never the record itself. Tenant-scoped — identical
        bytes are never shared across tenants.
        """

    @abstractmethod
    def find_own_by_sha256(
        self, *, tenant_key: str, sha256: str, created_by: str, category: AttachmentCategory
    ) -> Attachment | None:
        """The uploader's own record for these bytes in this category, if they have one.

        The **record** half of deduplication (#1770): re-uploading the same bytes
        is idempotent per uploader and category, and only there. Another member,
        or the same member in another category, gets a record of their own —
        erasure and retention select by ``created_by`` and ``category``, so a
        record shared across either would apply one owner's rule to another's
        upload.
        """

    @abstractmethod
    def find_by_client_event_id(self, *, tenant_key: str, client_event_id: str) -> Attachment | None:
        """The tenant's record a buffered upload with ``client_event_id`` created (REQ-053 WP 9.3), else ``None``."""

    @abstractmethod
    def stamp_client_event(self, key: str, *, tenant_key: str, client_event_id: str, digest: str) -> bool:
        """Stamp a buffered upload's id on an existing record without one; ``True`` when this call did (WP 9.3)."""

    @abstractmethod
    def client_event_tombstones(self, client_event_ids: list[str], *, tenant_key: str) -> set[str]:
        """The ids among ``client_event_ids`` whose record was deleted since (WP 9.3 tombstones)."""

    @abstractmethod
    def storage_keys_held_elsewhere(
        self, *, tenant_key: str, storage_keys: list[str], excluding: list[str]
    ) -> set[str]:
        """Which of *storage_keys* a record of *tenant_key* outside *excluding* still holds.

        Deduplicated uploads share one stored object between several records
        (#1770). Before deleting an object the caller asks whether any record
        other than the ones it is removing still points at it; an object in the
        returned set must be kept.
        """

    @abstractmethod
    def held_storage_keys(self, storage_keys: list[str]) -> set[str]:
        """Which of *storage_keys* any attachment record holds, in any tenant (#1834).

        The reconciliation's question, and deliberately not tenant-filtered: a key
        embeds its tenant, so a record of another tenant cannot hold it, and for a
        job that deletes objects the broad answer is the safe one.
        """

    @abstractmethod
    def count_by_tenant(self, tenant_key: str) -> int:
        """Return the number of attachments belonging to a tenant."""

    @abstractmethod
    def sum_bytes_by_tenant(self, tenant_key: str) -> int:
        """Return the total stored byte size of a tenant's attachments (quota).

        Counts each stored object once: records that share deduplicated bytes
        (#1770) do not multiply the quota.
        """

    @abstractmethod
    def list_by_tenant(
        self,
        tenant_key: str,
        category: AttachmentCategory | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Attachment], int]:
        """Return a paginated, newest-first attachment listing for a tenant.

        When ``category`` is given the listing is restricted to that category.
        Returns ``(items, total)`` where ``total`` ignores pagination.
        """

    @abstractmethod
    def find_orphaned_task_photos(self, *, older_than: datetime, limit: int = 500) -> list[Attachment]:
        """Task-category attachments older than *older_than* that nothing references.

        Installation-wide, across tenants: the caller is a housekeeping sweep, and
        each returned row carries its own ``tenant_key`` for the tenant-scoped
        delete that follows.

        Implementations MUST check every collection that can carry ``photo_refs``,
        not only ``tasks`` — the result feeds a deletion, and a reference missed is
        a photo destroyed.
        """

    @abstractmethod
    def find_orphaned_photos(
        self, category: AttachmentCategory, *, older_than: datetime, limit: int = 500
    ) -> list[Attachment]:
        """Attachments of *category* older than *older_than* that nothing references.

        The generalisation of :meth:`find_orphaned_task_photos` (same contract, every carrier checked), used by the
        ``location`` sweep for bed photos that were uploaded but never linked (REQ-053 GP-FR-051).
        """

    @abstractmethod
    def remove_if_unreferenced(self, attachment_id: str, tenant_key: str) -> Attachment | None:
        """Remove the tenant's record *attachment_id* unless a carrier still names it; the removed record, or ``None``.

        The reference check and the remove MUST be one transaction (#2545): a carrier written between a separate
        scan and delete would be left pointing at nothing. The stored object is not touched here.
        """

    @abstractmethod
    def remove_unreferenced(
        self, attachment_ids: Sequence[str], tenant_key: str, *, category: AttachmentCategory
    ) -> list[Attachment]:
        """Remove every tenant's record of *category* among *attachment_ids* that no carrier names; the removed ones.

        :meth:`remove_if_unreferenced` for a batch (#2715 item 6): ONE reference scan and the removes in ONE
        transaction, so a carrier written meanwhile conflicts the whole batch instead of being left pointing at
        nothing. The stored objects are not touched here.
        """

    @abstractmethod
    def task_photo_delete_state(self, attachment_id: str, tenant_key: str, *, task_key: str) -> tuple[str, str | None]:
        """``(state, created_by)`` for the task-photo delete route (#1393).

        *state* is ``"shared"`` (some carrier other than *task_key* references it),
        ``"task"`` (only the named task does), ``"staged"`` (nothing anywhere does) or
        ``"missing"``.

        Implementations MUST check every carrier, not only tasks: one record can be
        referenced from a plant gallery or a diary entry as well — a re-upload hands
        the uploader their own record back, and records written before #1770 were
        shared across uploaders and categories.

        Answering all three in one query is the point — the caller runs inside an
        interactive request, and the reference scan has no index to lean on.
        """
