"""NFR-013 §2.2 — ArangoDB repository for the ``attachments`` collection."""

import re
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError

from app.common.datetimes import now_utc
from app.common.enums import AttachmentCategory
from app.common.source_changes import SourceAction, SourceChange
from app.common.stored_documents import owned_or_conflict
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.client_event_tombstones import record_tombstone, record_tombstone_in, tombstoned_ids
from app.data_access.arango.conflicts import conflict_error_for
from app.data_access.arango.plant_identity_lifecycle import let_go_of_photo
from app.data_access.arango.query_builder import aql_field
from app.data_access.arango.transactions import StreamTransaction, stream_transaction
from app.domain.interfaces.attachment_repository import UNSET, IAttachmentRepository, _Unset
from app.domain.models.attachment import Attachment, QualityAssessment
from app.domain.models.plant_identity import PHOTO_FIELDS
from app.domain.models.privacy import ANONYMIZED_MARKER as ANONYMIZED_MARKER

# REQ-025 §3.1 — ``ANONYMIZED_MARKER`` (imported above, defined once in
# ``app.domain.models.privacy``, PRIV-201) is written to ``created_by`` when a user
# is erased but the attachment must stay attached to the tenant record (Scope
# ``user_diary_attachments``, AK-OS-02).

#: Every collection whose documents can reference an attachment through
#: ``photo_refs``.
#:
#: The orphan sweep below deletes what nothing in this list references, so a
#: collection missing here means **deleting a referenced photo**. It is therefore
#: the full set, not just ``tasks``: the sweep only considers ``category == task``
#: attachments, and a task-category row *should* only ever be referenced by a task,
#: but "should" is not a property a destructive query may rest on. Checking all six
#: costs a daily subquery; being wrong costs a photo.
#:
#: ``test_photo_ref_carriers_match_the_models`` pins this against the models that
#: actually declare ``photo_refs``, so a seventh carrier fails the lane rather than
#: silently widening what the sweep may delete.
PHOTO_REF_COLLECTIONS: tuple[str, ...] = (
    col.TASKS,
    col.PLANT_INSTANCES,
    col.PLANT_DIARY_ENTRIES,
    col.HARVEST_OBSERVATIONS,
    col.INSPECTIONS,
    col.STORAGE_OBSERVATIONS,
    # REQ-053 §20.10 (WP 1.9): a care event can carry photos (GP-FR-091); the bed-status change writes none, the
    # care-event API of WP 4.1 does — and a destructive sweep must know the carrier before the first one is written.
    col.CARE_EVENTS,
    # REQ-053 GP-FR-051 (WP 8.18): the photos of a bed. A photo another bed (or a gallery, a task …) still names
    # stays when one bed lets go of it or is deleted - the scan below is what ``LocationPhotoService`` asks.
    col.LOCATIONS,
)

#: Every other field anywhere that holds an attachment id, with the collection it
#: sits on. Scalar or list — the query normalises both.
#:
#: These do **not** carry ``photo_refs``, and none of them holds a ``task``-category
#: attachment today, so on paper the sweep could ignore them. That is the same "on
#: paper" the six-collection design above refuses to accept: the whole point is that
#: a destructive query does not rest on a category assumption holding. Checking them
#: costs one more pass in the collect phase and nothing per candidate.
#:
#: ``test_photo_ref_carriers.py`` pins this against the models, so a field added
#: here or there fails the lane rather than widening what may be deleted.
ATTACHMENT_REF_FIELDS: tuple[tuple[str, str], ...] = (
    (col.PLANT_INSTANCES, "cover_photo_ref"),
    (col.PEST_IMAGE_CONTRIBUTIONS, "attachment_id"),
    (col.PESTS, "reference_image_refs"),
    # REQ-053 GP-FR-033 (WP 7.14): the background picture of a site plan. Two sites can name one attachment (the
    # upload dedupes per sha256), so the picture of a replaced or removed underlay is deleted only when no site
    # still names it - the sweep and ``delete_if_unreferenced`` see it through this entry. A dotted path.
    (col.SITES, "plan.underlay.attachment_key"),
    # REQ-053 GP-FR-051 (WP 8.18): the bed's cover photo. Always one of its ``photo_refs`` (the model refuses
    # anything else), listed anyway: a destructive query does not rest on that invariant holding.
    (col.LOCATIONS, "cover_photo_ref"),
    # REQ-055 (F-41): the photo and the title image of a plant's profile. Each is a gallery or diary photo of that
    # plant and so named by a carrier above as well; listed for the same reason as the cover photo.
    *((col.PLANT_IDENTITIES, field) for field in PHOTO_FIELDS),
)

#: Which of the collections above are tenant-scoped, and may therefore have their
#: reference scan narrowed to one tenant.
#:
#: The narrowing exists because :meth:`task_photo_delete_state` runs **synchronously
#: inside the interactive photo-delete handler**, and the unfiltered prelude reads
#: every ``photo_refs`` array in nine collections installation-wide to answer a
#: question about one id. Restricting the scan to the caller's tenant is
#: sound because an attachment belongs to exactly one tenant (REQ-024): a document
#: of another tenant referencing it would itself be the defect, not a reference
#: worth honouring.
#:
#: **Membership here is load-bearing in the destructive direction, which is why it
#: is pinned.** ArangoDB is schemaless: ``FILTER d.tenant_key == @ref_tenant_key`` over
#: a collection whose documents have no such field compares ``null`` and matches
#: nothing, so naming a collection here that does not carry the field would make it
#: protect *no* photo at all — silently, and only for rows it alone protects.
#: ``test_tenant_scoped_ref_collections_match_the_models`` reads the field off the
#: models, so that mistake fails the lane instead of deleting a photo.
#:
#: ``harvest_observations``, ``storage_observations`` and ``pests`` are absent because
#: they genuinely have no ``tenant_key`` — they stay unfiltered and keep protecting
#: across the whole installation, which is the safe direction. ``locations`` has no
#: ``tenant_key`` either (a bed's tenant is its site's, #2107) and is narrowed through
#: its site instead: :data:`SITE_SCOPED_REF_COLLECTIONS`.
TENANT_SCOPED_REF_COLLECTIONS: frozenset[str] = frozenset(
    {
        col.TASKS,
        col.PLANT_INSTANCES,
        col.PLANT_DIARY_ENTRIES,
        col.INSPECTIONS,
        col.PEST_IMAGE_CONTRIBUTIONS,
        col.CARE_EVENTS,  # CareEvent.tenant_key is required (REQ-053 §20.13)
        col.PLANT_IDENTITIES,  # PlantIdentity.tenant_key is required
        col.SITES,  # Site.tenant_key (the underlay of a site plan, REQ-053 GP-FR-033)
    }
)

#: The tenantless carriers whose reference scan is narrowed **through the site** they sit on (#2715 item 2).
#:
#: A ``Location`` has no ``tenant_key``; its tenant is its site's (#2107). Scanned unfiltered, the interactive delete
#: read the ``photo_refs`` of every bed of every tenant inside its transaction. Narrowed, it reads the beds whose
#: ``site_key`` is one of the tenant's sites (the ``(site_key, bed_status)`` index leads with ``site_key``).
#:
#: **What keeps protecting**, because the narrowing gives up its saving rather than a photo: a bed with no
#: ``site_key`` (``null`` or ``""``), and a bed on a site without a tenant stamp (``tenant_key`` ``null`` or ``""``)
#: - the same rule as the unstamped rows of :data:`TENANT_SCOPED_REF_COLLECTIONS`. What is no longer read is a bed
#: on another tenant's site, and a bed whose ``site_key`` names a site that is gone. Neither can protect a photo of
#: this tenant: a bed photo is linked only through ``ILocationPhotoRepository.add_photo``, which resolves the bed
#: through a site of the photo's own tenant, and a bed on a vanished site is reachable by no route (every read
#: resolves the bed through its site) - so a reference it holds names a picture nobody can be shown.
#:
#: ``test_site_scoped_ref_collections_carry_a_site_key`` pins that every collection here declares ``site_key`` and
#: no ``tenant_key`` - a tenant-stamped collection belongs in the other set.
SITE_SCOPED_REF_COLLECTIONS: frozenset[str] = frozenset({col.LOCATIONS})

#: The carriers :meth:`ArangoAttachmentRepository.remove_if_unreferenced` reads inside its transaction.
_REFERENCE_READ: tuple[str, ...] = tuple(
    dict.fromkeys((*PHOTO_REF_COLLECTIONS, *(collection for collection, _field in ATTACHMENT_REF_FIELDS)))
)


def aql_storage_key_stem(expression: str) -> str:
    """AQL yielding the **object id** a storage key ends in — the second identity.

    ``StorageKeyBuilder.build`` emits ``t/{tenant}/{cat}/{yyyy}/{mm}/{ulid}.{ext}``
    and mints that ULID itself, so it is unrelated to the attachment's numeric
    ``_key`` (NFR-013 §2.2, "two identities"). Comparing a ``photo_refs`` entry
    against an attachment's *own* ``storage_key`` is therefore the only way to
    connect the two, and this expression is the reduction both sides of that
    comparison run through: the last path segment, without its extension.

    **One definition, two consumers, on purpose.** The orphan sweep
    (:meth:`ArangoAttachmentRepository._aql_unreferenced`) asks with it whether an
    attachment is still referenced, and ``v0046_reconcile_photo_refs`` asks with it
    which attachment a reference denotes, applying it to the *reference* as well as
    to the attachment. Those two answering differently is exactly the root cause
    #1438 records — a sweep that deletes what the repair still points at — so the
    string is built here and transcribed nowhere.

    Deliberately narrow: no thumbnail-suffix stripping, no query-string handling.
    The wide, tolerant superset is :func:`aql_photo_ref_candidates`, whose output is
    only ever used to *protect* a row. An id that is merely plausible must not
    decide what a reference gets rewritten to — the candidate ``"320"`` derived from
    ``/attachments/{id}/thumbnails/320`` would equal a real numeric ``_key``.
    """
    return f'FIRST(SPLIT(LAST(SPLIT({expression}, "/")), "."))'


def aql_photo_ref_candidates(expression: str) -> str:
    """AQL yielding **every** id one ``photo_refs`` entry might denote.

    A set, not a single answer, and that is the whole design. This feeds a query
    whose output gets **deleted**, so the cost of the two directions is not
    symmetric: protecting an id nothing turns out to reference leaves one photo
    uncollected until someone removes the stale reference, while failing to protect
    one destroys a photo a task still shows. The set is therefore deliberately a
    superset of what ``migrate_photo_refs.normalize_photo_ref`` resolves to.

    Trying to match that function exactly is what the previous two versions did, and
    both were wrong in a way that deleted photos:

    * the first took ``LAST(SPLIT(ref, "/"))`` and stopped, so a real storage key
      ``…/{ulid}.{ext}`` yielded ``{ulid}.{ext}`` and matched no document key;
    * the second stripped the extension and a ``_t{size}`` suffix, which fixed that
      and then produced the **empty string** for a reference with a trailing slash —
      unprotected again — while also disagreeing with ``normalize_photo_ref`` on an
      API URI carrying a thumbnail suffix.

    The candidates, all kept:

    1. the entry verbatim (it may already be an attachment id);
    2. the last **non-empty** path segment (tolerates a trailing slash);
    3. that with the extension dropped;
    4. that with a ``_t{size}`` thumbnail suffix dropped as well.

    **This is the fast path, not the safety net.** Enumerating spellings was tried
    four times and was wrong four times, each round finding one the list did not
    know — most recently ``/attachments/{ulid}/thumbnails/320``, which
    ``_photo_response`` builds and hands to clients itself, and which resolves here
    to ``"320"``. The set of spellings that have ever reached ``photo_refs`` is not
    closed: it depends on what every client version ever wrote.

    So the sweep does **not** rely on this. It also asks whether any reference string
    resolves to the attachment's key or its storage-key stem
    (:meth:`ArangoAttachmentRepository._aql_unreferenced`), which every known spelling can
    escape, and this function only spares that pass for the overwhelming majority of
    rows. Getting a candidate wrong now costs a little work, not a photo.

    ``tests/integration/test_aql_reference_normalisation.py`` asserts that whatever
    ``normalize_photo_ref`` answers is always among these, and that the set never
    grows to something that would swallow an unrelated id.
    """
    # **Every** segment, not only the last. ``LAST`` was wrong for the one shape the
    # product builds itself: ``/attachments/{id}/thumbnails/320`` ends in the *size*,
    # so the identifier sat in the middle. That was patched by adding a substring
    # test alongside — see :meth:`ArangoAttachmentRepository._aql_unreferenced`, and
    # round 7 for why a substring test is not usable here at all.
    #
    # The query string is stripped first: ``…/{id}?download=1`` otherwise yields the
    # segment ``{id}?download=1``, which equals no key.
    base = f'FIRST(SPLIT({expression}, "?"))'
    segments = f'(FOR segment IN SPLIT({base}, "/") FILTER segment != "" RETURN segment)'
    # Each segment, its extension-stripped stem, and that stem without a ``_t{size}``
    # thumbnail suffix. ``FLATTEN`` because the comprehension yields one triple per
    # segment. The whole reference is included for the bare-id case, where there is
    # nothing to split.
    expanded = (
        f"(FOR segment IN {segments} "
        f'LET stem = FIRST(SPLIT(segment, ".")) '
        f'RETURN [segment, stem, REGEX_REPLACE(stem, "_t[0-9]+$", "")])'
    )
    return f"UNIQUE(FLATTEN([[{expression}], FLATTEN({expanded}, 1)], 1))"


class ArangoAttachmentRepository(BaseArangoRepository[Attachment], IAttachmentRepository):
    """ArangoDB-backed repository for ``attachments``."""

    _model_cls = Attachment
    #: Every row belongs to exactly one tenant; a base list read without a
    #: ``tenant_key`` (or an explicit ``all_tenants=True``) raises (MT-023, #2119).
    is_tenant_scoped = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.ATTACHMENTS)

    def get(self, key: str, tenant_key: str) -> Attachment | None:
        attachment = owned_or_conflict(
            lambda: self.get_by_key(key), lambda: self.stored_owner(key) == tenant_key, entity="Attachment", key=key
        )
        if attachment is None or attachment.tenant_key != tenant_key:
            return None
        return attachment

    def get_many(self, keys: Sequence[str], *, tenant_key: str) -> dict[str, Attachment]:
        """One query for the tenant's records among *keys* (#2715 item 7; was one ``get`` per photo of a gallery)."""
        unique = list(dict.fromkeys(keys))
        if not unique or not tenant_key:
            # Like :meth:`get`: an empty tenant owns no record (no attachment carries ``tenant_key == ""``), so it
            # reads as absent rather than raising - and never as a query across every tenant.
            return {}
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                """
            FOR att IN @@collection
              FILTER att._key IN @keys AND att.tenant_key == @tenant_key
              RETURN att
            """,
                bind_vars={"@collection": self._collection_name, "keys": unique, "tenant_key": tenant_key},
            ),
        )
        found = [Attachment(**self._from_doc(doc)) for doc in cursor]
        return {attachment.key: attachment for attachment in found if attachment.key}

    def delete(self, key: str, tenant_key: str) -> bool:
        existing = self.get(key, tenant_key)
        if existing is None:
            return False
        # First: when it fails, the record is still there and can be deleted again.
        self.take_off_profiles(key, tenant_key=tenant_key)
        deleted = super().delete(key)
        if deleted and existing.client_event_id:
            # A late replay of the buffered upload must not store the photo again (REQ-053 WP 9.3).
            record_tombstone(
                self._db, tenant_key=tenant_key, client_event_id=existing.client_event_id, kind="attachment"
            )
        return deleted

    def take_off_profiles(self, key: str, *, tenant_key: str) -> None:
        let_go_of_photo(self._db, key, tenant_key=tenant_key, now=now_utc())

    def update_metadata(
        self,
        key: str,
        tenant_key: str,
        *,
        caption: str | None | _Unset = UNSET,
        taken_on: date | None | _Unset = UNSET,
    ) -> Attachment | None:
        """REQ-034 §2.1 v1.2 — patch ``caption`` / ``taken_on`` (tenant-scoped, AQL).

        True PATCH: only the explicitly-passed fields are written. The patch doc
        is assembled in Python and bound as a single ``@patch`` object so the AQL
        stays fully parametrized (no f-string interpolation) and an explicit
        ``None`` is preserved (it would otherwise be impossible to *clear* a
        field with ArangoDB's default ``mergeObjects``/``keepNull`` semantics).
        """
        patch: dict[str, Any] = {}
        if not isinstance(caption, _Unset):
            patch["caption"] = caption
        if not isinstance(taken_on, _Unset):
            # AQL has no native date type — store the ISO date string, matching
            # how Pydantic serialises ``date`` everywhere else in the catalog.
            patch["taken_on"] = taken_on.isoformat() if isinstance(taken_on, date) else None
        if not patch:
            # Nothing to change — return the current document (tenant-scoped).
            return self.get(key, tenant_key)

        patch["updated_at"] = datetime.now(UTC).isoformat()
        query = """
        FOR att IN @@collection
          FILTER att._key == @key AND att.tenant_key == @tenant_key
          UPDATE att WITH @patch IN @@collection
            OPTIONS { keepNull: true }
          RETURN NEW
        """
        bind_vars = {
            "@collection": self._collection_name,
            "key": key,
            "tenant_key": tenant_key,
            "patch": patch,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        doc = next(cursor, None)
        if doc is None:
            return None
        self._report_change(SourceAction.EDITED, key, doc)
        return Attachment(**self._from_doc(doc))

    def update_quality_assessment(
        self,
        key: str,
        tenant_key: str,
        assessment: QualityAssessment,
    ) -> Attachment | None:
        """REQ-034 §4a.2 — persist (overwrite) a photo's quality assessment (AQL).

        The verdict is serialised to a JSON-safe dict (``mode="json"`` so the
        nested ``assessed_at`` datetime becomes an ISO string) and bound as a
        single ``@assessment`` object — the AQL stays fully parametrized.
        """
        patch: dict[str, Any] = {
            "quality_assessment": assessment.model_dump(mode="json"),
            "updated_at": datetime.now(UTC).isoformat(),
        }
        query = """
        FOR att IN @@collection
          FILTER att._key == @key AND att.tenant_key == @tenant_key
          UPDATE att WITH @patch IN @@collection
            OPTIONS { keepNull: true }
          RETURN NEW
        """
        bind_vars = {
            "@collection": self._collection_name,
            "key": key,
            "tenant_key": tenant_key,
            "patch": patch,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        doc = next(cursor, None)
        if doc is None:
            return None
        return Attachment(**self._from_doc(doc))

    def mark_renditions_failed(self, tenant_key: str, storage_key: str) -> int:
        """#2108 — set ``renditions_failed`` on every record of the tenant holding the object (AQL)."""
        query = """
        FOR att IN @@collection
          FILTER att.tenant_key == @tenant_key AND att.storage_key == @storage_key
          UPDATE att WITH { renditions_failed: true, updated_at: @now } IN @@collection
          RETURN 1
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "storage_key": storage_key,
            "now": datetime.now(UTC).isoformat(),
        }
        return len(list(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))))

    def find_by_user(
        self,
        tenant_key: str,
        user_key: str,
        categories: list[AttachmentCategory] | None = None,
    ) -> list[Attachment]:
        category_values = [c.value for c in categories] if categories else None
        query = """
        FOR att IN @@collection
          FILTER att.tenant_key == @tenant_key AND att.created_by == @user_key
          FILTER @categories == null OR att.category IN @categories
          SORT DATE_TIMESTAMP(att.created_at) DESC
          RETURN att
        """
        bind_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "user_key": user_key,
            "categories": category_values,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [Attachment(**self._from_doc(doc)) for doc in cursor]

    def anonymize_user_metadata(
        self,
        tenant_key: str,
        user_key: str,
        categories: list[AttachmentCategory] | None = None,
    ) -> int:
        """REQ-025 Phase 0 — set ``created_by = '_anonymized'`` (tenant-scoped, AQL).

        Only touches documents that still carry the user's ``created_by`` (so a
        re-run after a partial failure is idempotent and stays a no-op once
        everything is anonymised). Returns the number of documents updated.

        ``original_filename`` is emptied in the same write (spec/privacy PRIV-211):
        a camera or phone file name often carries its owner's name. This phase runs
        before the ``attachments`` anonymisation rule, whose ``clear_fields`` say the
        same — a row this phase marked is no longer matched by that rule, so the rule
        alone would never reach it.
        """
        category_values = [c.value for c in categories] if categories else None
        query = """
        FOR att IN @@collection
          FILTER att.tenant_key == @tenant_key AND att.created_by == @user_key
          FILTER @categories == null OR att.category IN @categories
          UPDATE att WITH { created_by: @marker, original_filename: "" } IN @@collection
          COLLECT WITH COUNT INTO updated
          RETURN updated
        """
        bind_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "user_key": user_key,
            "categories": category_values,
            "marker": ANONYMIZED_MARKER,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return int(next(cursor, 0) or 0)

    def find_by_sha256(self, tenant_key: str, sha256: str) -> Attachment | None:
        query = """
        FOR att IN @@collection
          FILTER att.tenant_key == @tenant_key AND att.sha256 == @sha256
          LIMIT 1
          RETURN att
        """
        bind_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "sha256": sha256,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        doc = next(cursor, None)
        if doc is None:
            return None
        return Attachment(**self._from_doc(doc))

    def find_own_by_sha256(
        self, *, tenant_key: str, sha256: str, created_by: str, category: AttachmentCategory
    ) -> Attachment | None:
        query = """
        FOR att IN @@collection
          FILTER att.tenant_key == @tenant_key AND att.sha256 == @sha256
          FILTER att.created_by == @created_by AND att.category == @category
          SORT DATE_TIMESTAMP(att.created_at) ASC
          LIMIT 1
          RETURN att
        """
        bind_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "sha256": sha256,
            "created_by": created_by,
            "category": category.value,
        }
        doc = next(self._db.aql.execute(query, bind_vars=bind_vars), None)
        if doc is None:
            return None
        return Attachment(**self._from_doc(doc))

    def find_by_client_event_id(self, *, tenant_key: str, client_event_id: str) -> Attachment | None:
        self._require_tenant_key(tenant_key, "find_by_client_event_id")
        # ``SORT`` keeps the answer deterministic where v0106 could not create the unique index.
        query = """
        FOR att IN @@collection
          FILTER att.tenant_key == @tenant_key AND att.client_event_id == @client_event_id
          SORT att._key
          LIMIT 1
          RETURN att
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "client_event_id": client_event_id,
        }
        doc = next(cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars)), None)
        if doc is None:
            return None
        return Attachment(**self._from_doc(doc))

    def stamp_client_event(self, key: str, *, tenant_key: str, client_event_id: str, digest: str) -> bool:
        """Put a buffered upload's id on an existing record that carries none (the #1770 own-record dedup).

        One statement: only a record of ``tenant_key`` without an id is stamped, so two attempts cannot both claim
        it. ``True`` when this call stamped it. A taken id raises the unique index's ``DuplicateError``.
        """
        self._require_tenant_key(tenant_key, "stamp_client_event")
        query = """
        FOR att IN @@collection
          FILTER att._key == @key AND att.tenant_key == @tenant_key AND att.client_event_id == null
          UPDATE att WITH { client_event_id: @client_event_id, client_event_digest: @digest } IN @@collection
          RETURN 1
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "key": key,
            "tenant_key": tenant_key,
            "client_event_id": client_event_id,
            "digest": digest,
        }
        try:
            cursor = cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars))
            return next(cursor, None) is not None
        except AQLQueryExecuteError as exc:
            mapped = conflict_error_for(exc, entity=self._collection_name, data={"client_event_id": client_event_id})
            if mapped is not None:
                raise mapped from exc
            raise

    def client_event_tombstones(self, client_event_ids: list[str], *, tenant_key: str) -> set[str]:
        self._require_tenant_key(tenant_key, "client_event_tombstones")
        return tombstoned_ids(self._db, client_event_ids, tenant_key=tenant_key)

    def storage_keys_held_elsewhere(
        self, *, tenant_key: str, storage_keys: list[str], excluding: list[str]
    ) -> set[str]:
        if not storage_keys:
            return set()
        # Tenant-filtered on purpose, and the safe direction all the same: a
        # storage key embeds its tenant (``t/{tenant}/…``), so a record of another
        # tenant cannot hold it, and a legacy record without ``tenant_key`` is not
        # one this tenant's deletion may count on.
        query = """
        FOR att IN @@collection
          FILTER att.storage_key IN @storage_keys
          FILTER att.tenant_key == @tenant_key
          FILTER att._key NOT IN @excluding
          COLLECT storage_key = att.storage_key
          RETURN storage_key
        """
        bind_vars = {
            "@collection": self._collection_name,
            "storage_keys": list(storage_keys),
            "tenant_key": tenant_key,
            "excluding": list(excluding),
        }
        return set(self._db.aql.execute(query, bind_vars=bind_vars))

    def held_storage_keys(self, storage_keys: list[str]) -> set[str]:
        if not storage_keys:
            return set()
        query = """
        FOR att IN @@collection
          FILTER att.storage_key IN @storage_keys
          COLLECT storage_key = att.storage_key
          RETURN storage_key
        """
        bind_vars = {"@collection": self._collection_name, "storage_keys": list(storage_keys)}
        return set(self._db.aql.execute(query, bind_vars=bind_vars))

    def count_by_tenant(self, tenant_key: str) -> int:
        query = """
        RETURN LENGTH(
          FOR att IN @@collection
            FILTER att.tenant_key == @tenant_key
            RETURN 1
        )
        """
        bind_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return next(cursor, 0)

    def sum_bytes_by_tenant(self, tenant_key: str) -> int:
        query = """
        RETURN SUM(
          FOR att IN @@collection
            FILTER att.tenant_key == @tenant_key
            // One object, one charge: records that share deduplicated bytes
            // (#1770) point at the same storage key.
            COLLECT storage_key = att.storage_key AGGREGATE size = MAX(att.byte_size)
            RETURN size
        )
        """
        bind_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return int(next(cursor, 0) or 0)

    def list_by_tenant(
        self,
        tenant_key: str,
        category: AttachmentCategory | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Attachment], int]:
        category_value = category.value if category else None
        query = """
        FOR att IN @@collection
          FILTER att.tenant_key == @tenant_key
          FILTER @category == null OR att.category == @category
          SORT DATE_TIMESTAMP(att.created_at) DESC
          LIMIT @offset, @limit
          RETURN att
        """
        bind_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "category": category_value,
            "offset": offset,
            "limit": limit,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        items = [Attachment(**self._from_doc(doc)) for doc in cursor]

        count_query = """
        RETURN LENGTH(
          FOR att IN @@collection
            FILTER att.tenant_key == @tenant_key
            FILTER @category == null OR att.category == @category
            RETURN 1
        )
        """
        count_vars = {
            "@collection": self._collection_name,
            "tenant_key": tenant_key,
            "category": category_value,
        }
        count_cursor = self._db.aql.execute(count_query, bind_vars=count_vars)
        total = int(next(count_cursor, 0) or 0)
        return items, total

    def _aql_referenced_prelude(
        self, *, ignore_task_key: bool = False, tenant_scoped: bool = False, ignore_location_keys: bool = False
    ) -> str:
        """AQL that binds ``referenced`` to every id anything in the tenant links.

        Shared by the orphan sweep and :meth:`unreferenced_among`, because the two
        must agree about what "referenced" means. They did not when the eager
        deletion was written: ``TaskService.delete_task`` forwarded every id in the
        task's ``photo_refs`` verbatim, and ``AttachmentService.upload``
        **deduplicates by sha256 across the whole tenant and across categories** — so
        a photo whose bytes were also uploaded to another task, or to a plant
        gallery, was destroyed with the task and left a dangling reference behind.

        ``photo_refs`` entries may be ids, API URIs or storage keys, so every candidate
        spelling is resolved through :func:`aql_photo_ref_candidates`. Note that
        ``migrate_photo_refs`` does **not** collapse those spellings into one:
        ``v0003`` runs it on every installation at startup, but since #1438 it only
        rewrites the ``/attachments/{id}`` URI shape and leaves a storage key
        verbatim — because the storage key's ULID is not a document key, so mapping
        it needs this very catalogue. A storage-key entry therefore reaches this
        query unchanged and is resolved here, by the ``storage_key`` comparison in
        :meth:`_aql_unreferenced`.
        """
        # ``@ignored_task_key`` discounts one task's own references, for the route
        # that deletes a photo *from* that task. Applied to the tasks collection
        # only; every other carrier still protects the photo.
        skip = " FILTER d._key != @ignored_task_key" if ignore_task_key else ""
        # ``@ignored_location_keys`` discounts the beds a pending delete removes (#2715 review F): what the photos
        # are named by once those beds are gone. Applied to the locations collection only (both carriers on it).
        skip_beds = " FILTER d._key NOT IN @ignored_location_keys" if ignore_location_keys else ""

        def skipped(collection: str) -> str:
            if collection == col.TASKS:
                return skip
            return skip_beds if collection == col.LOCATIONS else ""

        def tenant(collection: str) -> str:
            """The tenant narrowing, for the collections that can carry it.

            Emitted only when the caller passes a tenant (the interactive delete
            route). The nightly sweep is installation-wide and passes none, so it
            keeps reading every tenant's references — it has no tenant to narrow to
            and no interactive latency to answer for.
            """
            if not tenant_scoped:
                return ""
            if collection in SITE_SCOPED_REF_COLLECTIONS:
                # The bed through its site (#2715 item 2): ``ref_site_keys`` below holds the tenant's sites, the
                # unstamped ones, and ``null`` / ``""`` for a bed without a site - those keep protecting.
                return " FILTER d.site_key IN ref_site_keys"
            if collection not in TENANT_SCOPED_REF_COLLECTIONS:
                return ""
            # An *unstamped* row still protects. ``tenant_key`` defaults to ``""`` on
            # ``Task``, ``PlantDiaryEntry`` and ``Inspection``, so a legacy or imported
            # carrier written before the tenant backfill carries no value — and a
            # strict equality would drop it from the scan, reporting a photo it still
            # references as unreferenced. That is the direction that destroys data, so
            # the narrowing gives up its saving for those rows rather than its
            # correctness. (#1393 round 7, finding 3)
            return ' FILTER d.tenant_key == @ref_tenant_key OR d.tenant_key == null OR d.tenant_key == ""'

        parts = [
            f"          (FOR d IN @@ref_col_{index}"
            f"{tenant(PHOTO_REF_COLLECTIONS[index])}"
            f"{skipped(PHOTO_REF_COLLECTIONS[index])}"
            f" RETURN d.photo_refs || [])"
            for index in range(len(PHOTO_REF_COLLECTIONS))
        ]
        # ``IS_ARRAY`` so one expression serves both a list field and a scalar one.
        # The field name is interpolated rather than bound because AQL binds
        # collections (``@@``) and values (``@``), not attribute names; every name
        # comes from the module-level tuple above, never from a caller.
        parts += [
            f"          (FOR d IN @@extra_col_{index}{tenant(collection)}{skipped(collection)} "
            f"RETURN IS_ARRAY(d.{aql_field(field)}) ? d.{aql_field(field)} "
            f": (d.{aql_field(field)} == null ? [] : [d.{aql_field(field)}]))"
            for index, (collection, field) in enumerate(ATTACHMENT_REF_FIELDS)
        ]
        # One loop variable per carrier (``ref0``, ``ref1`` …), not a shared ``d``: a scan that reads one carrier's
        # ``tenant_key`` must not look like it reads one off a tenantless collection (``locations``) - the
        # tenantless-collection scanner (``test_garden_plan_tenant_isolation``) judges by alias (#2715 review).
        parts = [re.sub(r"\bd\b", f"ref{index}", part) for index, part in enumerate(parts)]
        collected = ",\n".join(parts)
        # The tenant's sites, read once per scan; the anchor of every site-scoped carrier (a bed has no tenant_key).
        site_anchor = (
            """        LET ref_site_keys = APPEND(
          (FOR ref_site IN @@ref_sites
            FILTER ref_site.tenant_key == @ref_tenant_key OR ref_site.tenant_key == null OR ref_site.tenant_key == ""
            RETURN ref_site._key),
          [null, ""]
        )
"""
            if tenant_scoped
            else ""
        )
        return f"""{site_anchor}        LET raw_refs = UNIQUE(FLATTEN([
{collected}
        ], 2))
        LET referenced = UNIQUE(FLATTEN([
          raw_refs,
          (FOR ref IN raw_refs RETURN {aql_photo_ref_candidates("ref")})
        ], 2))"""

    @staticmethod
    def _aql_unreferenced(candidates_expression: str, attachment_expression: str) -> str:
        """AQL: is this attachment mentioned by **none** of the resolved candidates?

        Matched on exact candidates, against **both** identities an attachment has.

        *The document key.* Not a ULID — round 7 measured it: ``_to_doc`` pops
        ``_key`` before the insert and no key generator is configured, so ArangoDB's
        traditional generator assigns a short **numeric** key (``1024799``). The
        previous version was a ``CONTAINS`` substring test justified by "a ULID is 26
        characters from Crockford's alphabet, so an incidental match is not a
        practical concern". Against numeric keys that argument collapses: a key is a
        substring of a longer sibling id, of a ``/thumbnails/320`` size, of a
        ``…/2026/01/…`` date partition. Every coincidence reported the photo as
        shared, which makes it undeletable by the route *and* unsweepable — the quota
        leak this whole change exists to close.

        *The storage key's stem.* ``StorageKeyBuilder.build`` mints its own ULID when
        the caller passes none, and ``upload`` passes none, so the ULID in
        ``t/{tenant}/task/2026/01/{ulid}.jpg`` is unrelated to ``_key``. Deriving a
        key from such a reference is therefore impossible in either direction; the
        only way to connect them is to compare the reference against the attachment's
        *own* ``storage_key``. Without this half a ``photo_refs`` entry holding a
        storage key protected nothing and the sweep destroyed a referenced photo.

        Exact rather than fuzzy is affordable because the write path is narrow:
        ``TaskService._verify_photo_refs`` resolves every new reference through
        ``attachment_repo.get(ref, tenant_key)``, a document-key lookup, so nothing
        but a bare key can enter ``task.photo_refs`` today. The other spellings are
        legacy rows and other carriers' writers, and each of those shapes is a path
        whose segments this resolves.
        """
        storage_stem = aql_storage_key_stem(f"{attachment_expression}.storage_key")
        return (
            f"{attachment_expression}._key NOT IN {candidates_expression}"
            f" AND ({attachment_expression}.storage_key == null"
            f" OR {storage_stem} NOT IN {candidates_expression})"
        )

    def _reference_bind_vars(self, *, tenant_scoped: bool = False) -> dict[str, Any]:
        """The collection bindings :meth:`_aql_referenced_prelude` needs (with the site anchor when tenant-scoped)."""
        bind_vars: dict[str, Any] = {"@ref_sites": col.SITES} if tenant_scoped else {}
        for index, collection in enumerate(PHOTO_REF_COLLECTIONS):
            bind_vars[f"@ref_col_{index}"] = collection
        for index, (collection, _field) in enumerate(ATTACHMENT_REF_FIELDS):
            bind_vars[f"@extra_col_{index}"] = collection
        return bind_vars

    def task_photo_delete_state(self, attachment_id: str, tenant_key: str, *, task_key: str) -> tuple[str, str | None]:
        """What ``DELETE /tasks/{task_key}/photos/{attachment_id}`` needs to know (#1393).

        Returns ``(state, created_by)`` where *state* is one of:

        ``"shared"``
            Some carrier other than the named task references it. Never deletable
            here — sha256 deduplication gives one stored object to several carriers,
            and destroying it would leave a plant gallery or another task pointing at
            nothing.
        ``"task"``
            The named task references it and nothing else does. This is the task's
            own documentation; whoever may delete the tenant's attachments may delete
            it.
        ``"staged"``
            Nothing anywhere references it — an upload whose form has not been
            submitted. The task key in the path constrains nothing for such a photo
            (it is in no task's list, so "no *other* task references it" is true
            through every task of the tenant), so the caller falls back to
            ``created_by``.
        ``"missing"``
            No such attachment in this tenant; *created_by* is ``None``.

        **One round trip, one prelude.** The service used to ask
        :meth:`unreferenced_among` twice — once ignoring the task and once not — and
        then call :meth:`by_keys`. The two questions differ only in whether the named
        task counts, but each call re-ran the whole nine-collection reference scan, so
        a single click on "remove photo" cost roughly eighteen collection scans inside
        an interactive request. Here the expensive half runs once, with the task
        excluded, and the task's own list is fetched by primary key — a lookup, not a
        scan — which is what makes the second question nearly free.
        """
        query = f"""
{self._aql_referenced_prelude(ignore_task_key=True, tenant_scoped=True)}
        LET own_refs = FIRST(
          FOR t IN @@task_collection
            FILTER t._key == @ignored_task_key AND t.tenant_key == @ref_tenant_key
            RETURN t.photo_refs || []
        ) || []
        FOR att IN @@collection
          FILTER att._key == @attachment_id AND att.tenant_key == @tenant_key
          LET own_candidates = UNIQUE(FLATTEN(
            (FOR ref IN own_refs RETURN {aql_photo_ref_candidates("ref")}), 2
          ))
          LET unshared = {self._aql_unreferenced("referenced", "att")}
          LET absent_from_task = {self._aql_unreferenced("own_candidates", "att")}
          RETURN {{
            state: !unshared ? "shared" : (absent_from_task ? "staged" : "task"),
            created_by: att.created_by
          }}
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "@task_collection": col.TASKS,
            "attachment_id": attachment_id,
            "tenant_key": tenant_key,
            "ref_tenant_key": tenant_key,
            "ignored_task_key": task_key,
            **self._reference_bind_vars(tenant_scoped=True),
        }
        row = next(iter(self._db.aql.execute(query, bind_vars=bind_vars)), None)
        if row is None:
            return "missing", None
        return str(row["state"]), row.get("created_by")

    def remove_if_unreferenced(self, attachment_id: str, tenant_key: str) -> Attachment | None:
        """Remove the record when no carrier names it: the reference scan and the remove are one transaction (#2545).

        Asked as two calls (scan, then delete) a carrier written between them was not seen: a site setting this
        picture as its underlay while another site let go of it lost the picture and pointed at nothing. Inside one
        stream transaction the scan reads the snapshot the remove writes on, and a writer that names the record
        **touches** it in its own transaction (``set_site_underlay``): whichever commits second meets the other's
        write and fails with ``1200`` (:class:`~app.common.exceptions.WriteConflictError`), nothing half-done.

        Returns the removed record (its stored object is the caller's next step), or ``None`` when it is absent,
        another tenant's or still referenced. The scan is the tenant-scoped one of :meth:`task_photo_delete_state`.

        A record a buffered upload created leaves its tombstone in the same transaction (REQ-053 WP 9.3): a late
        replay of ``POST /attachments`` must not store the photo again (and the client re-link it) - the bed-photo
        removal comes this way.
        """
        with stream_transaction(
            self._db,
            write=(self._collection_name, col.CLIENT_EVENT_TOMBSTONES),
            read=_REFERENCE_READ,
            entity=self._collection_name,
        ) as txn:
            if not self._unreferenced_in(txn, attachment_id, tenant_key):
                return None
            removed = list(
                txn.aql.execute(
                    """
                FOR att IN @@collection
                  FILTER att._key == @attachment_id AND att.tenant_key == @tenant_key
                  REMOVE att IN @@collection
                  RETURN OLD
                """,
                    bind_vars={
                        "@collection": self._collection_name,
                        "attachment_id": attachment_id,
                        "tenant_key": tenant_key,
                    },
                )
            )
            self._report_removed(txn, removed)
            if removed and removed[0].get("client_event_id"):
                record_tombstone_in(
                    txn, tenant_key=tenant_key, client_event_id=str(removed[0]["client_event_id"]), kind="attachment"
                )
        return Attachment(**self._from_doc(removed[0])) if removed else None

    @staticmethod
    def _report_removed(txn: StreamTransaction, removed: Sequence[dict[str, Any]]) -> None:
        for doc in removed:
            txn.report_change(SourceChange(col.ATTACHMENTS, str(doc["_key"]), SourceAction.DELETED))

    def remove_unreferenced(
        self, attachment_ids: Sequence[str], tenant_key: str, *, category: AttachmentCategory
    ) -> list[Attachment]:
        """:meth:`remove_if_unreferenced` for many records at once: one reference scan, one transaction (#2715 item 6).

        A committed bed or site delete hands back up to 50 photos per bed. Asked one by one, every photo re-ran the
        whole reference scan in its own transaction inside the DELETE request; here the scan runs once and every
        tenant's record of *category* among *attachment_ids* that no carrier names is removed with it. The
        transaction semantics are the single remove's: a writer that names one of the records touches it, so a
        concurrent link conflicts (``WriteConflictError``) and **nothing** is removed - the caller decides whether to
        ask again. Tombstones of buffered uploads are written in the same transaction.

        Returns the removed records (their stored objects are the caller's next step); an empty tenant removes nothing.
        """
        unique = list({attachment_id: None for attachment_id in attachment_ids})
        if not unique or not tenant_key:
            return []
        with stream_transaction(
            self._db,
            write=(self._collection_name, col.CLIENT_EVENT_TOMBSTONES),
            read=_REFERENCE_READ,
            entity=self._collection_name,
        ) as txn:
            releasable = self._unreferenced_among_in(txn, unique, tenant_key, category=category)
            if not releasable:
                return []
            removed: list[dict[str, Any]] = list(
                txn.aql.execute(
                    """
                FOR att IN @@collection
                  FILTER att._key IN @ids AND att.tenant_key == @tenant_key
                  REMOVE att IN @@collection
                  RETURN OLD
                """,
                    bind_vars={"@collection": self._collection_name, "ids": releasable, "tenant_key": tenant_key},
                )
            )
            self._report_removed(txn, removed)
            for client_event_id in [row["client_event_id"] for row in removed if "client_event_id" in row]:
                if client_event_id:
                    record_tombstone_in(
                        txn, tenant_key=tenant_key, client_event_id=str(client_event_id), kind="attachment"
                    )
        return [Attachment(**self._from_doc(row)) for row in removed]

    def _unreferenced_among_in(
        self, txn: StreamTransaction, attachment_ids: list[str], tenant_key: str, *, category: AttachmentCategory
    ) -> list[str]:
        """The tenant's records of *category* among *attachment_ids* that no carrier names, read inside *txn*."""
        query = f"""
{self._aql_referenced_prelude(tenant_scoped=True)}
        FOR att IN @@collection
          FILTER att._key IN @ids AND att.tenant_key == @tenant_key AND att.category == @category
            AND {self._aql_unreferenced("referenced", "att")}
          RETURN att._key
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "ids": attachment_ids,
            "tenant_key": tenant_key,
            "ref_tenant_key": tenant_key,
            "category": AttachmentCategory(category).value,
            **self._reference_bind_vars(tenant_scoped=True),
        }
        return [str(key) for key in txn.aql.execute(query, bind_vars=bind_vars)]

    def releasable_after_location_delete(
        self, attachment_ids: Sequence[str], *, tenant_key: str, location_keys: Sequence[str]
    ) -> list[str]:
        """The ids a delete of *location_keys* would let :meth:`remove_if_unreferenced` remove (#2715 review F).

        The tenant's own ``location`` records among *attachment_ids* that no carrier names once those beds are gone:
        the rule ``LocationPhotoService.discard_released`` applies after the commit, asked before it, so a dry run
        counts what the import will delete - not a photo a kept bed, another bed or a gallery still names, and not a
        stale reference whose record is gone. Read-only; an empty tenant reads nothing.
        """
        unique = list({attachment_id: None for attachment_id in attachment_ids})
        if not unique or not tenant_key:
            return []
        query = f"""
{self._aql_referenced_prelude(tenant_scoped=True, ignore_location_keys=True)}
        FOR att IN @@collection
          FILTER att._key IN @ids AND att.tenant_key == @tenant_key AND att.category == @category
            AND {self._aql_unreferenced("referenced", "att")}
          RETURN att._key
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "ids": unique,
            "tenant_key": tenant_key,
            "ref_tenant_key": tenant_key,
            "category": AttachmentCategory.LOCATION.value,
            "ignored_location_keys": list(location_keys),
            **self._reference_bind_vars(tenant_scoped=True),
        }
        return [str(key) for key in cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars))]

    def _unreferenced_in(self, txn: StreamTransaction, attachment_id: str, tenant_key: str) -> bool:
        """Whether the tenant's record *attachment_id* exists and no carrier names it, read inside *txn*."""
        query = f"""
{self._aql_referenced_prelude(tenant_scoped=True)}
        FOR att IN @@collection
          FILTER att._key == @attachment_id AND att.tenant_key == @tenant_key
          RETURN {self._aql_unreferenced("referenced", "att")}
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "attachment_id": attachment_id,
            "tenant_key": tenant_key,
            "ref_tenant_key": tenant_key,
            **self._reference_bind_vars(tenant_scoped=True),
        }
        return next(iter(txn.aql.execute(query, bind_vars=bind_vars)), False) is True

    def find_orphaned_task_photos(self, *, older_than: datetime, limit: int = 500) -> list[Attachment]:
        """Task-category attachments older than *older_than* that nothing references (#1393).

        :meth:`find_orphaned_photos` with ``category=task``; the reasoning below is that query's.
        """
        return self.find_orphaned_photos(AttachmentCategory.TASK, older_than=older_than, limit=limit)

    def find_orphaned_photos(
        self, category: AttachmentCategory, *, older_than: datetime, limit: int = 500
    ) -> list[Attachment]:
        """Attachments of *category* older than *older_than* that nothing references.

        One query per sweep: ``task`` (#1393) and ``location`` (REQ-053 GP-FR-051, bed photos uploaded but never
        linked, or left behind by a discard that failed after its bed write committed) differ only in the category.

        The three ways a task photo is orphaned (#1393), all of which this covers:
        an upload whose form was never submitted, a photo removed from the staging
        area before submitting, and a photo whose task was deleted.

        **The age floor is what makes this safe.** An upload is written to the
        attachment catalogue before the form that will reference it is submitted, so
        every photo is briefly an orphan by design. Sweeping without a floor would
        delete the photo a user is still filling in the form around; the floor is a
        wide margin over the longest plausible form-filling session, and it is
        configurable.

        **Reference-checked against every carrier, not just tasks** — see
        :data:`PHOTO_REF_COLLECTIONS` for why a destructive query does not rest on
        "a task-category row should only be referenced by a task".

        Installation-wide on purpose: the sweep is housekeeping, not a tenant
        operation, and it returns rows of every tenant. The caller deletes them
        through ``AttachmentService``, which is tenant-scoped and therefore gets the
        row's own ``tenant_key`` back from here.
        """
        # One pass over each carrier, not one per candidate attachment.
        #
        # The first version asked, for every candidate, ``att._key IN d.photo_refs``
        # inside six subqueries. Nothing indexes ``photo_refs``, so each of those
        # scanned its collection to completion — and for an orphan, the case with no
        # match anywhere, all six ran in full. That is O(candidates x documents), and
        # the outer ``LIMIT`` could not prune it because the reference filter runs
        # first: a few thousand task photos against tens of thousands of tasks and
        # plant instances is hundreds of millions of document reads a night.
        #
        # Collecting the referenced ids once makes it O(N + M).
        query = f"""
{self._aql_referenced_prelude()}
        FOR att IN @@collection
          FILTER att.category == @category
            AND DATE_TIMESTAMP(att.created_at) != null
            AND DATE_TIMESTAMP(att.created_at) < DATE_TIMESTAMP(@cutoff)
            AND {self._aql_unreferenced("referenced", "att")}
          SORT DATE_TIMESTAMP(att.created_at) ASC
          LIMIT @limit
          RETURN att
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "category": AttachmentCategory(category).value,
            "cutoff": older_than.isoformat(),
            "limit": int(limit),
        }
        bind_vars.update(self._reference_bind_vars())

        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [Attachment(**self._from_doc(doc)) for doc in cursor]

    def count_undated_orphaned_task_photos(self) -> int:
        """Unreferenced task photos :meth:`find_orphaned_task_photos` can never select (#1806 GDPR-003)."""
        return self.count_undated_orphaned_photos(AttachmentCategory.TASK)

    def count_undated_orphaned_photos(self, category: AttachmentCategory) -> int:
        """Unreferenced attachments of *category* :meth:`find_orphaned_photos` can never select (#1806 GDPR-003).

        The sweep needs ``created_at`` to apply its age floor, so a task photo
        without a readable one is held for ever, silently. Same reference test as
        the sweep (nothing mentions the key), with the date test inverted.
        """
        query = f"""
{self._aql_referenced_prelude()}
        FOR att IN @@collection
          FILTER att.category == @category
            AND DATE_TIMESTAMP(att.created_at) == null
            AND {self._aql_unreferenced("referenced", "att")}
          COLLECT WITH COUNT INTO held
          RETURN held
        """
        bind_vars: dict[str, Any] = {
            "@collection": self._collection_name,
            "category": AttachmentCategory(category).value,
        }
        bind_vars.update(self._reference_bind_vars())
        return int(next(iter(self._db.aql.execute(query, bind_vars=bind_vars)), 0))
