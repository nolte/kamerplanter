"""ArangoDB store of the plant profiles and their audit (REQ-055 §22.2, §22.8; F-39)."""

from __future__ import annotations

import time
from collections.abc import Callable, Collection, Iterable
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Any, cast

from arango.collection import StandardCollection
from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError

from app.common.datetimes import now_utc
from app.common.enums import IdentityStatus, IdentityStatusReason, IdentityVisibility, TenantStatus
from app.common.exceptions import (
    DuplicateError,
    IdentityExistsError,
    IdentityMissingError,
    IdentityPlantRemovedError,
    NotFoundError,
    WriteConflictError,
)
from app.common.stored_documents import owned_or_conflict
from app.common.types import PlantIdentityKey, PlantInstanceKey, TenantKey, UserKey
from app.data_access.arango import collections as col
from app.data_access.arango.conflicts import conflict_error_for
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.plant_address_locks import drop_expired_locks, lock_addresses_of, locked_addresses
from app.data_access.arango.plant_identity_lifecycle import (
    PROFILE_WRITE,
    delete_profile_of,
    let_go_of_photos,
    lift_block_left_by_deletion,
    store_change,
    write_audit,
)
from app.data_access.arango.query_builder import aql_field, instant_prefilter_bound
from app.data_access.arango.security_audit_repository import ArangoSecurityAuditRepository
from app.data_access.arango.tenant_scope import readable_or_null
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction
from app.domain.engines.plant_identity_engine import TOMBSTONE_DAYS, PlantIdentityEngine
from app.domain.interfaces.plant_identity_repository import IPlantIdentityRepository
from app.domain.models.attachment import Attachment
from app.domain.models.plant_identity import (
    PHOTO_CATEGORIES,
    PHOTO_FIELDS,
    IdentityChange,
    IdentityRow,
    PlantIdentity,
    ProfileViews,
)
from app.domain.models.privacy import ANONYMIZED_MARKER
from app.domain.models.security_audit import SecurityAuditEntry
from app.domain.models.tenant import Tenant

_ENTITY = "plant_identity"

#: The nightly deletions: how much at once, and how often a batch may lose against somebody else's write.
_PURGE_BATCH = 500
_PURGE_ATTEMPTS = 5
_PURGE_PAUSE_SECONDS = 0.2

#: Read with a profile ``i``: what decides whether its plant is of a regulated species, as this garden may read it.
_PLANT_OF_PROFILE = f"""
  LET plant = DOCUMENT(@@plants, i.plant_instance_key)
  LET stored_species = plant == null ? null : DOCUMENT(@@species, plant.species_key)
  LET species = {readable_or_null(doc_var="stored_species")}
"""
_ROW = """{
    identity: i,
    scientific_name: species.scientific_name,
    other_names: APPEND(species.common_names || [], species.synonyms || []),
    plant_removed: plant == null OR plant.removed_on != null
  }"""
_WITH_PLANT = f"""
  {_PLANT_OF_PROFILE}
  RETURN {_ROW}
"""

#: All that decides whether a stranger may see the profile ``i``, in one read that is the same whether there is one or
#: not (PS-SEC-010). The garden is the one of the profile: a stranger has none.
_TO_A_STRANGER = f"""
  LET garden = DOCUMENT(@@tenants, i.tenant_key)
  {_PLANT_OF_PROFILE.replace("@tenant_key", "i.tenant_key")}
  RETURN {{garden, is_own_plant: plant.tenant_key == i.tenant_key, row: {_ROW}}}
"""

#: The profiles of some plants, whatever their garden, that have a level above ``internal``.
_SHARED_OF_PLANTS = f"""
FOR i IN @@identities
  FILTER i.plant_instance_key IN @plant_keys AND i.visibility IN @shared
  {_PLANT_OF_PROFILE.replace("@tenant_key", "i.tenant_key")}
  FILTER plant.tenant_key == i.tenant_key
  RETURN {_ROW}
"""

_FOR_PLANT = f"""
FOR i IN @@identities
  FILTER i.plant_instance_key == @plant_key AND i.tenant_key == @tenant_key
  LIMIT 1
  {_WITH_PLANT}
"""

#: The pictures ``{ids}`` that are photos of ``plant`` (PS-SEC-008). The attachment, the plant and the diary entry each
#: belong to the garden ``{tenant}``.
_PHOTOS = """
  FOR photo IN @@attachments
    FILTER photo._key IN {ids} AND photo.tenant_key == {tenant} AND photo.category IN @photo_categories
    FILTER plant.tenant_key == {tenant}
    FILTER photo._key IN (plant.photo_refs || []) OR LENGTH(
      FOR entry IN @@diary
        FILTER entry.plant_key == plant._key AND entry.tenant_key == {tenant} AND photo._key IN (entry.photo_refs || [])
        LIMIT 1
        RETURN 1
    ) > 0
    RETURN {value}
"""

_PHOTOS_OF_PLANT = f"""
FOR plant IN @@plants
  FILTER plant._key == @plant_key
  {_PHOTOS.format(ids="@ids", tenant="@tenant_key", value="photo")}
"""

#: A plant that is gone ends the whole profile, and a garden being imported is not looked at.
_PHOTOS_THAT_ARE_GONE = f"""
FOR i IN @@identities
  LET shown = REMOVE_VALUE([{", ".join(f"i.{aql_field(name)}" for name in PHOTO_FIELDS)}], null)
  FILTER LENGTH(shown) > 0 AND i.plant_instance_key != null
  LET plant = DOCUMENT(@@plants, i.plant_instance_key)
  LET garden = DOCUMENT(@@tenants, i.tenant_key)
  FILTER plant != null AND garden != null AND garden.status != @importing
  LET gone = MINUS(shown, ({_PHOTOS.format(ids="shown", tenant="i.tenant_key", value="photo._key")}))
  FILTER LENGTH(gone) > 0
  RETURN {{plant_key: plant._key, photos: gone}}
"""

_HAS_ONE = "FOR i IN @@identities FILTER i.plant_instance_key == @plant_key LIMIT 1 RETURN 1"

#: Every address is held by one profile or tombstone at most: the index over ``held_slugs`` is unique.
_BY_ADDRESS = "FOR i IN @@identities FILTER @slug IN i.held_slugs[*] LIMIT 1 RETURN i"
_AT_ADDRESS = f"LET i = FIRST({_BY_ADDRESS}) {_TO_A_STRANGER}"
_BY_KEY = f"LET i = FIRST(FOR p IN @@identities FILTER p._key == @identity_key RETURN p) {_TO_A_STRANGER}"

#: What ``lift_block_left_by_deletion`` lifts when the plant gets its next profile.
#: Names that stay off the page also on the next profile of the plant (PS-SOC-072).
_HELD_BEFORE = """
FOR i IN @@identities
  FILTER i.former_plant_instance_key == @plant_key AND i.tenant_key == @tenant_key
  FOR field IN i.held_texts || []
    RETURN DISTINCT field
"""

_LEFT_BLOCK = """
FOR i IN @@identities
  FILTER i.former_plant_instance_key == @plant AND i.tenant_key == @tenant_key
  FILTER i.status == @deleted AND i.status_reason == @operator
  LIMIT 1
  RETURN 1
"""

#: The profiles the operator blocks, in both forms: the living profile, and what is left of a deleted one (PS-PI-017).
_BLOCKED = """
FOR i IN @@identities
  FILTER i.status == @suspended OR (i.status == @deleted AND i.status_reason == @operator)
  SORT DATE_TIMESTAMP(i.updated_at) DESC, i._key
  LIMIT @offset, @limit
  RETURN i
"""

_GONE_GARDENS = """
FOR garden IN UNIQUE(FOR row IN @@rows RETURN row.tenant_key)
  FILTER DOCUMENT(@@tenants, garden) == null
  RETURN garden
"""

_LIST = f"""
FOR i IN @@identities
  FILTER i.tenant_key == @tenant_key AND i.status != @deleted
  FILTER @status == null OR i.status == @status
  FILTER @visibility == null OR i.visibility == @visibility
  SORT i.display_name, i._key
  LIMIT @offset, @limit
  {_WITH_PLANT}
"""

_COUNT = """
RETURN LENGTH(FOR i IN @@identities FILTER i.tenant_key == @tenant_key AND i.status != @deleted RETURN 1)
"""

_COUNT_GIVEN_UP_ADDRESSES = """
RETURN SUM(
  FOR i IN @@identities
    FILTER i.tenant_key == @tenant_key AND i.status == @deleted
    RETURN LENGTH(i.held_slugs)
)
"""

_TAKEN = """
FOR slug IN @slugs
  FILTER LENGTH(FOR i IN @@identities FILTER slug IN i.held_slugs[*] LIMIT 1 RETURN 1) > 0
  RETURN slug
"""

_DROP_OVER_ADDRESSES = """
FOR i IN @@identities
  FILTER LENGTH(i.slug_history || []) > 0
  LET kept = (
    FOR e IN i.slug_history
      FILTER DATE_TIMESTAMP(e.valid_until) == null OR DATE_TIMESTAMP(e.valid_until) > DATE_TIMESTAMP(@now)
      RETURN e
  )
  FILTER LENGTH(kept) < LENGTH(i.slug_history)
  LIMIT @batch
  UPDATE i WITH {slug_history: kept, held_slugs: UNION_DISTINCT([i.public_slug], kept[*].slug)} IN @@identities
  RETURN 1
"""

_DROP_TOMBSTONES = """
FOR i IN @@identities
  FILTER i.status == @deleted
  FILTER i.deleted_at <= @cutoff_slack AND DATE_TIMESTAMP(i.deleted_at) != null
     AND DATE_TIMESTAMP(i.deleted_at) <= DATE_TIMESTAMP(@cutoff)
  FILTER LENGTH(i.slug_history || []) == 0
  FILTER i.status_reason != @operator
  LIMIT @batch
  REMOVE i IN @@identities
  RETURN 1
"""

#: The platform's block of a plant outlives the addresses of its deleted profile: free for others, they do not bring
#: the blocked profile back.
_FREE_ADDRESS_OF_MARKERS = """
FOR i IN @@identities
  FILTER i.status == @deleted AND i.status_reason == @operator AND i.public_slug != null
  FILTER i.deleted_at <= @cutoff_slack AND DATE_TIMESTAMP(i.deleted_at) != null
     AND DATE_TIMESTAMP(i.deleted_at) <= DATE_TIMESTAMP(@cutoff)
  FILTER LENGTH(i.slug_history || []) == 0
  LIMIT @batch
  UPDATE i WITH {public_slug: null, held_slugs: []} IN @@identities OPTIONS {keepNull: false}
  RETURN 1
"""

#: How long one look waits for its turn at most; then it is not counted.
_COUNT_SECONDS = 2.0

#: Run while nobody else writes profiles, so the sum is read and written in one step.
_COUNT_VIEW = """
FOR i IN @@identities
  FILTER i._key == @identity_key AND i.tenant_key == @tenant_key AND i.status == @active
  LET days = i.view_counter.days || {}
  UPDATE i WITH {
    view_counter: {before: i.view_counter.before || 0, days: MERGE(days, {[@day]: (days[@day] || 0) + 1})}
  } IN @@identities OPTIONS {mergeObjects: false}
"""

_VIEWS = """
FOR i IN @@identities
  FILTER i.plant_instance_key == @plant_key AND i.tenant_key == @tenant_key
  LIMIT 1
  RETURN {before: i.view_counter.before || 0, days: i.view_counter.days || {}}
"""

#: The days are ISO dates: their order as text is their order.
_FOLD_VIEWS = """
FOR i IN @@identities
  FILTER i.view_counter != null
  LET days = i.view_counter.days || {}
  LET over = (FOR day IN ATTRIBUTES(days) FILTER day < @first_kept RETURN day)
  FILTER LENGTH(over) > 0
  LIMIT @batch
  LET sum = SUM(FOR day IN over RETURN days[day])
  UPDATE i WITH {
    view_counter: {before: (i.view_counter.before || 0) + sum, days: UNSET(days, over)}
  } IN @@identities OPTIONS {mergeObjects: false}
  RETURN 1
"""

_DROP_AUDIT = """
FOR e IN @@audit
  FILTER e.occurred_at < @cutoff_slack AND DATE_TIMESTAMP(e.occurred_at) != null
     AND DATE_TIMESTAMP(e.occurred_at) < DATE_TIMESTAMP(@cutoff)
  LIMIT @batch
  REMOVE e IN @@audit
  RETURN 1
"""

#: What a version that does not know the profiles leaves of them (F-39). A garden being imported is not looked at: its
#: rows arrive one collection after the other.
_PLANTS_THAT_ARE_GONE = """
FOR i IN @@identities
  LET plant_key = i.status == @deleted ? i.former_plant_instance_key : i.plant_instance_key
  FILTER plant_key != null AND (i.status != @deleted OR i.status_reason == @operator)
  FILTER DOCUMENT(@@plants, plant_key) == null
  LET garden = DOCUMENT(@@tenants, i.tenant_key)
  FILTER garden != null AND garden.status != @importing
  RETURN DISTINCT plant_key
"""

_DROP_ROWS_OF_GONE_GARDENS = """
LET gone = (
  FOR garden IN UNIQUE(FOR row IN @@rows RETURN row.tenant_key)
    FILTER DOCUMENT(@@tenants, garden) == null
    RETURN garden
)
FOR row IN @@rows
  FILTER row.tenant_key IN gone
  LIMIT @batch
  REMOVE row IN @@rows
  RETURN 1
"""

_FORGET_CREATORS = """
FOR i IN @@identities
  FILTER i.created_by != null AND i.created_by != @marker AND DOCUMENT(@@users, i.created_by) == null
  LIMIT @batch
  UPDATE i WITH {created_by: @marker} IN @@identities
  RETURN 1
"""

_FORGET_ACTORS = """
FOR e IN @@audit
  FILTER e.actor.user_key != null AND e.actor.user_key != @marker AND DOCUMENT(@@users, e.actor.user_key) == null
  LIMIT @batch
  UPDATE e WITH {actor: {user_key: @marker}} IN @@audit
  RETURN 1
"""


class ArangoPlantIdentityRepository(IPlantIdentityRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def get_for_plant(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> IdentityRow | None:
        return self._read(self._db, plant_key, tenant_key)[0]

    def get_by_address(self, slug: str) -> IdentityRow | None:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "@plants": col.PLANT_INSTANCES,
            "@species": col.SPECIES,
            "@tenants": col.TENANTS,
            "slug": slug,
        }
        return _for_a_stranger(cast(Cursor, self._db.aql.execute(_AT_ADDRESS, bind_vars=bind_vars)))

    def find_by_address(self, slug: str) -> PlantIdentity | None:
        bind_vars: dict[str, Any] = {"@identities": col.PLANT_IDENTITIES, "slug": slug}
        stored = next(iter(cast(Cursor, self._db.aql.execute(_BY_ADDRESS, bind_vars=bind_vars))), None)
        return PlantIdentity.model_validate(stored) if stored is not None else None

    def is_plant_blocked(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> bool:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "plant": plant_key,
            "tenant_key": tenant_key,
            "deleted": IdentityStatus.DELETED.value,
            "operator": IdentityStatusReason.OPERATOR.value,
        }
        return bool(list(cast(Cursor, self._db.aql.execute(_LEFT_BLOCK, bind_vars=bind_vars))))

    def list_blocked(self, *, offset: int, limit: int) -> list[PlantIdentity]:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "suspended": IdentityStatus.SUSPENDED.value,
            "deleted": IdentityStatus.DELETED.value,
            "operator": IdentityStatusReason.OPERATOR.value,
            "offset": offset,
            "limit": limit,
        }
        return [
            PlantIdentity.model_validate(stored)
            for stored in cast(Cursor, self._db.aql.execute(_BLOCKED, bind_vars=bind_vars))
        ]

    def get_in_open_garden(self, identity_key: PlantIdentityKey) -> IdentityRow | None:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "@plants": col.PLANT_INSTANCES,
            "@species": col.SPECIES,
            "@tenants": col.TENANTS,
            "identity_key": identity_key,
        }
        return _for_a_stranger(cast(Cursor, self._db.aql.execute(_BY_KEY, bind_vars=bind_vars)))

    def photos_of_plant(
        self, plant_key: PlantInstanceKey, attachment_ids: Collection[str], *, tenant_key: TenantKey
    ) -> list[Attachment]:
        if not attachment_ids:
            return []
        bind_vars: dict[str, Any] = {
            **self._photo_sources(),
            "plant_key": plant_key,
            "tenant_key": tenant_key,
            "ids": list(attachment_ids),
        }
        found = cast(Cursor, self._db.aql.execute(_PHOTOS_OF_PLANT, bind_vars=bind_vars))
        return [Attachment.model_validate(photo) for photo in found]

    @staticmethod
    def _photo_sources() -> dict[str, Any]:
        return {
            "@attachments": col.ATTACHMENTS,
            "@plants": col.PLANT_INSTANCES,
            "@diary": col.PLANT_DIARY_ENTRIES,
            "photo_categories": list(PHOTO_CATEGORIES),
        }

    def tenant_of(self, identity_key: PlantIdentityKey) -> TenantKey | None:
        stored = get_document(self._db.collection(col.PLANT_IDENTITIES), identity_key)
        if stored is None or stored.get("status") == IdentityStatus.DELETED:
            return None
        return str(stored["tenant_key"])

    def exists(self, identity_key: PlantIdentityKey) -> bool:
        return get_document(self._db.collection(col.PLANT_IDENTITIES), identity_key) is not None

    def list_window(
        self,
        *,
        tenant_key: TenantKey,
        status: IdentityStatus | None,
        visibility: IdentityVisibility | None,
        offset: int,
        limit: int,
    ) -> list[IdentityRow]:
        bind_vars = {
            **self._bound(tenant_key),
            "deleted": IdentityStatus.DELETED.value,
            "status": status,
            "visibility": visibility,
            "offset": offset,
            "limit": limit,
        }
        return [_row(found) for found in cast(Cursor, self._db.aql.execute(_LIST, bind_vars=bind_vars))]

    def count_live(self, *, tenant_key: TenantKey) -> int:
        return self._count(self._db, tenant_key)

    def taken_slugs(self, slugs: Collection[str]) -> set[str]:
        bind_vars: dict[str, Any] = {"@identities": col.PLANT_IDENTITIES, "slugs": list(slugs)}
        held = set(cast(Cursor, self._db.aql.execute(_TAKEN, bind_vars=bind_vars)))
        return held | locked_addresses(self._db, slugs)

    def _require_unlocked(self, slug: str | None) -> None:
        """Refuse an address an erased garden still keeps, like one that somebody has.

        Asked after the write and outside its transaction. The write holds the address in the unique index: had the
        garden gone just before it, its lock is stored by now; were it about to go, the write would have failed.
        """
        if slug is not None and locked_addresses(self._db, [slug]):
            raise DuplicateError(_ENTITY, "public_slug", slug)

    def create(self, identity: PlantIdentity, *, admit: Callable[[int, int], object]) -> IdentityRow:
        now = now_utc()
        plant_key, tenant_key = identity.plant_instance_key or "", identity.tenant_key
        # Exclusive: the count and the insert are one step, and no plant leaves the garden in between.
        with (
            lock_timeout_as_conflict(_ENTITY),
            stream_transaction(
                self._db,
                write=PROFILE_WRITE,
                read=(col.PLANT_INSTANCES,),
                exclusive=(col.PLANT_IDENTITIES,),
                entity=_ENTITY,
            ) as txn,
        ):
            plant = get_document(cast(StandardCollection, txn.collection(col.PLANT_INSTANCES)), plant_key)
            if plant is None or plant.get("tenant_key") != tenant_key:
                raise NotFoundError("PlantInstance", plant_key)
            if plant.get("removed_on") is not None:
                raise IdentityPlantRemovedError
            of_plant = {"@identities": col.PLANT_IDENTITIES, "plant_key": plant_key}
            if list(txn.aql.execute(_HAS_ONE, bind_vars=of_plant)):
                raise IdentityExistsError
            admit(self._count(txn, tenant_key) + 1, self._given_up_addresses(txn, tenant_key))
            held = list(txn.aql.execute(_HELD_BEFORE, bind_vars={**of_plant, "tenant_key": tenant_key}))
            created = PlantIdentityEngine.created(
                identity, plant_blocked=lift_block_left_by_deletion(txn, plant_key), held_texts=held
            )
            document = created.identity.model_dump(mode="json", exclude={"key"}, exclude_none=True)
            document |= {"created_at": now.isoformat(), "updated_at": now.isoformat()}
            stored = txn.collection(col.PLANT_IDENTITIES).insert(document, return_new=True)["new"]
            self._require_unlocked(identity.public_slug)
            write_audit(txn, stored["_key"], created, tenant_key=tenant_key, now=now, actor_key=identity.created_by)
        row = self.get_for_plant(plant_key, tenant_key=tenant_key)
        if row is None:  # deleted between the commit and this read
            raise IdentityMissingError
        return row

    def change(
        self,
        plant_key: PlantInstanceKey,
        change: Callable[[IdentityRow], IdentityChange],
        *,
        tenant_key: TenantKey,
        actor_key: UserKey,
    ) -> IdentityRow:
        # Exclusive: a plant that leaves the garden archives its profile, so neither misses what the other decides.
        with (
            lock_timeout_as_conflict(_ENTITY),
            stream_transaction(
                self._db,
                write=PROFILE_WRITE,
                read=(col.PLANT_INSTANCES, col.SPECIES, col.TENANT_HAS_ACCESS),
                exclusive=(col.PLANT_IDENTITIES,),
                entity=_ENTITY,
            ) as txn,
        ):
            row, stored = self._read(txn, plant_key, tenant_key)
            if row is None:
                raise IdentityMissingError
            written = store_change(txn, stored, change(row), now=now_utc(), actor_key=actor_key)
            if written.get("public_slug") != stored["public_slug"]:
                self._require_unlocked(written.get("public_slug"))
        return replace(row, identity=PlantIdentity.model_validate(written))

    def change_as_operator(
        self,
        identity_key: PlantIdentityKey,
        change: Callable[[PlantIdentity, bool], IdentityChange],
        *,
        actor_key: UserKey,
        audit: Callable[[PlantIdentity, IdentityChange], SecurityAuditEntry],
    ) -> tuple[PlantIdentity, SecurityAuditEntry]:
        write = (*PROFILE_WRITE, col.SECURITY_AUDIT_LOG)
        with (
            lock_timeout_as_conflict(_ENTITY),
            stream_transaction(
                self._db,
                write=write,
                read=(col.PLANT_INSTANCES,),
                exclusive=(col.PLANT_IDENTITIES,),  # as in ``change``
                entity=_ENTITY,
            ) as txn,
        ):
            stored = get_document(cast(StandardCollection, txn.collection(col.PLANT_IDENTITIES)), identity_key)
            if stored is None:
                raise NotFoundError("PlantIdentity", identity_key)
            identity = PlantIdentity.model_validate(stored)
            plants = cast(StandardCollection, txn.collection(col.PLANT_INSTANCES))
            plant = get_document(plants, identity.plant_instance_key) if identity.plant_instance_key else None
            has_left = plant is None or plant.get("removed_on") is not None
            done = change(identity, has_left)
            written = store_change(txn, stored, done, now=now_utc(), actor_key=actor_key)
            entry = audit(identity, done)
            entry.key = ArangoSecurityAuditRepository(cast(StandardDatabase, txn)).record(entry)
        return PlantIdentity.model_validate(written), entry

    def lock_addresses_of(self, *, tenant_key: TenantKey, now: datetime) -> None:
        lock_addresses_of(self._db, tenant_key, now=now)

    def purge_address_locks(self, *, now: datetime) -> int:
        return self._in_batches(lambda: drop_expired_locks(self._db, now=now))

    def purge_addresses(self, *, now: datetime) -> tuple[int, int]:
        identities: dict[str, Any] = {"@identities": col.PLANT_IDENTITIES, "batch": _PURGE_BATCH}
        aql = self._db.aql
        over_vars = {**identities, "now": now.isoformat()}
        over = self._in_batches(lambda: aql.execute(_DROP_OVER_ADDRESSES, bind_vars=over_vars))
        cutoff = (now - timedelta(days=TOMBSTONE_DAYS)).isoformat()
        bind_vars = {
            **identities,
            "deleted": IdentityStatus.DELETED.value,
            "operator": IdentityStatusReason.OPERATOR.value,
            "cutoff": cutoff,
            "cutoff_slack": instant_prefilter_bound(cutoff),
        }
        dropped = self._in_batches(lambda: aql.execute(_DROP_TOMBSTONES, bind_vars=bind_vars))
        freed = self._in_batches(lambda: aql.execute(_FREE_ADDRESS_OF_MARKERS, bind_vars=bind_vars))
        return over, dropped + freed

    def settle_leftovers(self, *, now: datetime) -> int:
        batch = {"batch": _PURGE_BATCH}
        profiles: dict[str, Any] = {"@rows": col.PLANT_IDENTITIES, "@tenants": col.TENANTS, **batch}
        gardens: dict[str, Any] = {"@rows": col.PLANT_IDENTITIES, "@tenants": col.TENANTS}
        for garden in list(cast(Cursor, self._db.aql.execute(_GONE_GARDENS, bind_vars=gardens))):
            self.lock_addresses_of(tenant_key=garden, now=now)
        settled = self._in_batches(lambda: self._db.aql.execute(_DROP_ROWS_OF_GONE_GARDENS, bind_vars=profiles))
        log: dict[str, Any] = {"@rows": col.SOCIAL_AUDIT_EVENTS, "@tenants": col.TENANTS, **batch}
        settled += self._in_batches(lambda: self._db.aql.execute(_DROP_ROWS_OF_GONE_GARDENS, bind_vars=log))
        settled += sum(self._end_with_its_plant(plant_key, now=now) for plant_key in self._plants_that_are_gone())
        settled += self._let_go_of_gone_photos(now=now)
        of_accounts: dict[str, Any] = {"@users": col.USERS, "marker": ANONYMIZED_MARKER, **batch}
        creators = {"@identities": col.PLANT_IDENTITIES, **of_accounts}
        settled += self._in_batches(lambda: self._db.aql.execute(_FORGET_CREATORS, bind_vars=creators))
        actors = {"@audit": col.SOCIAL_AUDIT_EVENTS, **of_accounts}
        return settled + self._in_batches(lambda: self._db.aql.execute(_FORGET_ACTORS, bind_vars=actors))

    def _let_go_of_gone_photos(self, *, now: datetime) -> int:
        bind_vars: dict[str, Any] = {
            **self._photo_sources(),
            "@identities": col.PLANT_IDENTITIES,
            "@tenants": col.TENANTS,
            "importing": TenantStatus.IMPORTING.value,
        }
        found = list(cast(Cursor, self._db.aql.execute(_PHOTOS_THAT_ARE_GONE, bind_vars=bind_vars)))
        for row in found:
            with (
                lock_timeout_as_conflict(_ENTITY),
                stream_transaction(self._db, write=PROFILE_WRITE, entity=_ENTITY) as txn,
            ):
                let_go_of_photos(txn, row["plant_key"], row["photos"], now=now)
        return len(found)

    def _plants_that_are_gone(self) -> list[str]:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "@plants": col.PLANT_INSTANCES,
            "@tenants": col.TENANTS,
            "deleted": IdentityStatus.DELETED.value,
            "operator": IdentityStatusReason.OPERATOR.value,
            "importing": TenantStatus.IMPORTING.value,
        }
        return list(cast(Cursor, self._db.aql.execute(_PLANTS_THAT_ARE_GONE, bind_vars=bind_vars)))

    def _end_with_its_plant(self, plant_key: str, *, now: datetime) -> bool:
        """What ``delete`` of the plant does to its profile; nothing when the plant is there after all."""
        with (
            lock_timeout_as_conflict(_ENTITY),
            stream_transaction(self._db, write=PROFILE_WRITE, read=(col.PLANT_INSTANCES,), entity=_ENTITY) as txn,
        ):
            if get_document(cast(StandardCollection, txn.collection(col.PLANT_INSTANCES)), plant_key) is not None:
                return False
            delete_profile_of(txn, plant_key, now=now)
        return True

    def purge_audit(self, *, before: datetime) -> int:
        cutoff = before.isoformat()
        bind_vars: dict[str, Any] = {
            "@audit": col.SOCIAL_AUDIT_EVENTS,
            "batch": _PURGE_BATCH,
            "cutoff": cutoff,
            "cutoff_slack": instant_prefilter_bound(cutoff),
        }
        return self._in_batches(lambda: self._db.aql.execute(_DROP_AUDIT, bind_vars=bind_vars))

    # ── How often a profile was looked at (F-45) ──────────────────────

    def count_view(self, identity_key: PlantIdentityKey, *, tenant_key: TenantKey, day: date) -> None:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "identity_key": identity_key,
            "tenant_key": tenant_key,
            "active": IdentityStatus.ACTIVE.value,
            "day": day.isoformat(),
        }
        # Exclusive: the writes of a profile take turns with it, so none of them meets another revision than it read.
        with stream_transaction(
            self._db,
            write=(col.PLANT_IDENTITIES,),
            exclusive=(col.PLANT_IDENTITIES,),
            entity=_ENTITY,
            time_budget_seconds=_COUNT_SECONDS,
            logs_commit=False,
        ) as txn:
            txn.aql.execute(_COUNT_VIEW, bind_vars=bind_vars)

    def get_views(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> ProfileViews | None:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "plant_key": plant_key,
            "tenant_key": tenant_key,
        }
        found: dict[str, Any] | None = next(iter(cast(Cursor, self._db.aql.execute(_VIEWS, bind_vars=bind_vars))), None)
        if found is None:
            return None
        days = {date.fromisoformat(day): int(count) for day, count in sorted(found["days"].items())}
        return ProfileViews(before=int(found["before"]), days=days)

    def fold_views(self, *, first_kept: date) -> int:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "first_kept": first_kept.isoformat(),
            "batch": _PURGE_BATCH,
        }
        return self._in_batches(lambda: self._db.aql.execute(_FOLD_VIEWS, bind_vars=bind_vars))

    @staticmethod
    def _in_batches(drop_batch: Callable[[], object]) -> int:
        """Run ``drop_batch`` until it finds nothing more. Somebody changing one of the profiles at the same moment
        costs one batch another try, not everybody's addresses another day."""
        done = lost = 0
        while True:
            try:
                cursor = cast(Cursor, drop_batch())
            except AQLQueryExecuteError as exc:
                conflict = conflict_error_for(exc, entity=_ENTITY)
                lost += 1
                if not isinstance(conflict, WriteConflictError):
                    raise
                if lost == _PURGE_ATTEMPTS:
                    raise conflict from exc
                time.sleep(_PURGE_PAUSE_SECONDS * lost)
                continue
            changed = len(list(cursor))
            done += changed
            if changed < _PURGE_BATCH:
                return done

    # ── Reads ─────────────────────────────────────────────────────────

    @staticmethod
    def _bound(tenant_key: str) -> dict[str, Any]:
        return {
            "@identities": col.PLANT_IDENTITIES,
            "@plants": col.PLANT_INSTANCES,
            "@species": col.SPECIES,
            "tenant_key": tenant_key,
        }

    def _read(
        self, db: StandardDatabase | StreamTransaction, plant_key: str, tenant_key: str
    ) -> tuple[IdentityRow | None, dict[str, Any]]:
        bind_vars = {**self._bound(tenant_key), "plant_key": plant_key}
        found = list(cast(Cursor, db.aql.execute(_FOR_PLANT, bind_vars=bind_vars)))
        if not found:
            return None, {}
        # The query compared the garden: a profile that cannot be read is its own.
        row = owned_or_conflict(lambda: _row(found[0]), lambda: True, entity="PlantIdentity", key=plant_key)
        return row, dict(found[0]["identity"])

    def _count(self, db: StandardDatabase | StreamTransaction, tenant_key: str) -> int:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "tenant_key": tenant_key,
            "deleted": IdentityStatus.DELETED.value,
        }
        return int(next(iter(cast(Cursor, db.aql.execute(_COUNT, bind_vars=bind_vars)))))

    @staticmethod
    def _given_up_addresses(txn: StreamTransaction, tenant_key: str) -> int:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "tenant_key": tenant_key,
            "deleted": IdentityStatus.DELETED.value,
        }
        return int(next(iter(txn.aql.execute(_COUNT_GIVEN_UP_ADDRESSES, bind_vars=bind_vars))))


def _for_a_stranger(found: Iterable[dict[str, Any]]) -> IdentityRow | None:
    """The one row of a read with ``_TO_A_STRANGER``, unless the garden is closed or the plant is not its own."""
    only = next(iter(found))
    if only["row"]["identity"] is None or only["garden"] is None or not only["is_own_plant"]:
        return None
    return _row(only["row"]) if Tenant.model_validate(only["garden"]).is_active else None


def shared_profiles_of(db: StandardDatabase, plant_keys: Collection[str], *, max_runtime: Any) -> list[IdentityRow]:
    """For the recorder of plant events, which writes for plants of any garden and has its own time limit.

    ``max_runtime`` is in seconds; the stub of the driver takes no fractions.
    """
    bind_vars: dict[str, Any] = {
        "@identities": col.PLANT_IDENTITIES,
        "@plants": col.PLANT_INSTANCES,
        "@species": col.SPECIES,
        "plant_keys": list(plant_keys),
        "shared": [IdentityVisibility.UNLISTED, IdentityVisibility.PUBLIC],
    }
    found = cast(Cursor, db.aql.execute(_SHARED_OF_PLANTS, bind_vars=bind_vars, max_runtime=max_runtime))
    return [_row(row) for row in found]


def _row(found: dict[str, Any]) -> IdentityRow:
    return IdentityRow(
        identity=PlantIdentity.model_validate(found["identity"]),
        scientific_name=found["scientific_name"],
        other_names=tuple(found["other_names"]),
        plant_removed=found["plant_removed"],
    )
