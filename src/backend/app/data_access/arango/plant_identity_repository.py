"""ArangoDB store of the plant profiles and their audit (REQ-055 §22.2, §22.8; F-39)."""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any, cast

from arango.collection import StandardCollection
from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.datetimes import now_utc
from app.common.enums import IdentityStatus, IdentityVisibility, SocialAuditAction
from app.common.exceptions import IdentityExistsError, IdentityMissingError, IdentityPlantRemovedError, NotFoundError
from app.common.types import PlantIdentityKey, PlantInstanceKey, TenantKey, UserKey
from app.data_access.arango import collections as col
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.plant_identity_lifecycle import PROFILE_WRITE, store_change, write_audit
from app.data_access.arango.query_builder import instant_prefilter_bound
from app.data_access.arango.tenant_scope import readable_or_null
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction
from app.domain.engines.plant_identity_engine import TOMBSTONE_DAYS
from app.domain.interfaces.plant_identity_repository import IPlantIdentityRepository
from app.domain.models.plant_identity import IdentityChange, IdentityRow, PlantIdentity, SocialAuditDetails

_ENTITY = "plant_identity"

#: Read with a profile: what decides whether its plant is of a regulated species, as this garden may read it.
_WITH_PLANT = f"""
  LET plant = DOCUMENT(@@plants, i.plant_instance_key)
  LET stored_species = plant == null ? null : DOCUMENT(@@species, plant.species_key)
  LET species = {readable_or_null(doc_var="stored_species")}
  RETURN {{
    identity: i,
    scientific_name: species.scientific_name,
    other_names: APPEND(species.common_names || [], species.synonyms || []),
    plant_removed: plant == null OR plant.removed_on != null
  }}
"""

_FOR_PLANT = f"""
FOR i IN @@identities
  FILTER i.plant_instance_key == @plant_key AND i.tenant_key == @tenant_key
  LIMIT 1
  {_WITH_PLANT}
"""

_HAS_ONE = "FOR i IN @@identities FILTER i.plant_instance_key == @plant_key LIMIT 1 RETURN 1"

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
  UPDATE i WITH {slug_history: kept, held_slugs: UNION_DISTINCT([i.public_slug], kept[*].slug)} IN @@identities
  RETURN 1
"""

_DROP_TOMBSTONES = """
FOR i IN @@identities
  FILTER i.status == @deleted
  FILTER i.deleted_at <= @cutoff_slack AND DATE_TIMESTAMP(i.deleted_at) != null
     AND DATE_TIMESTAMP(i.deleted_at) <= DATE_TIMESTAMP(@cutoff)
  FILTER LENGTH(i.slug_history || []) == 0
  REMOVE i IN @@identities
  RETURN 1
"""

_DROP_AUDIT = """
FOR e IN @@audit
  FILTER e.occurred_at < @cutoff_slack AND DATE_TIMESTAMP(e.occurred_at) != null
     AND DATE_TIMESTAMP(e.occurred_at) < DATE_TIMESTAMP(@cutoff)
  REMOVE e IN @@audit
  RETURN 1
"""


class ArangoPlantIdentityRepository(IPlantIdentityRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def get_for_plant(self, plant_key: PlantInstanceKey, *, tenant_key: TenantKey) -> IdentityRow | None:
        return self._read(self._db, plant_key, tenant_key)[0]

    def tenant_of(self, identity_key: PlantIdentityKey) -> TenantKey | None:
        stored = get_document(self._db.collection(col.PLANT_IDENTITIES), identity_key)
        if stored is None or stored.get("status") == IdentityStatus.DELETED:
            return None
        return str(stored["tenant_key"])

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
        return set(cast(Cursor, self._db.aql.execute(_TAKEN, bind_vars=bind_vars)))

    def create(self, identity: PlantIdentity, *, admit: Callable[[int], object]) -> IdentityRow:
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
            admit(self._count(txn, tenant_key) + 1)
            document = identity.model_dump(mode="json", exclude={"key"}, exclude_none=True)
            document |= {"created_at": now.isoformat(), "updated_at": now.isoformat()}
            stored = txn.collection(col.PLANT_IDENTITIES).insert(document, return_new=True)["new"]
            created = IdentityChange(identity, SocialAuditAction.IDENTITY_CREATED, SocialAuditDetails())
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
        with (
            lock_timeout_as_conflict(_ENTITY),
            stream_transaction(
                self._db,
                write=PROFILE_WRITE,
                read=(col.PLANT_INSTANCES, col.SPECIES, col.TENANT_HAS_ACCESS),
                entity=_ENTITY,
            ) as txn,
        ):
            row, stored = self._read(txn, plant_key, tenant_key)
            if row is None:
                raise IdentityMissingError
            written = store_change(txn, stored, change(row), now=now_utc(), actor_key=actor_key)
        return replace(row, identity=PlantIdentity.model_validate(written))

    def purge_addresses(self, *, now: datetime) -> tuple[int, int]:
        identities: dict[str, Any] = {"@identities": col.PLANT_IDENTITIES}
        moment = now.isoformat()
        over = list(cast(Cursor, self._db.aql.execute(_DROP_OVER_ADDRESSES, bind_vars={**identities, "now": moment})))
        cutoff = (now - timedelta(days=TOMBSTONE_DAYS)).isoformat()
        bind_vars = {
            **identities,
            "deleted": IdentityStatus.DELETED.value,
            "cutoff": cutoff,
            "cutoff_slack": instant_prefilter_bound(cutoff),
        }
        return len(over), len(list(cast(Cursor, self._db.aql.execute(_DROP_TOMBSTONES, bind_vars=bind_vars))))

    def purge_audit(self, *, before: datetime) -> int:
        cutoff = before.isoformat()
        bind_vars: dict[str, Any] = {
            "@audit": col.SOCIAL_AUDIT_EVENTS,
            "cutoff": cutoff,
            "cutoff_slack": instant_prefilter_bound(cutoff),
        }
        return len(list(cast(Cursor, self._db.aql.execute(_DROP_AUDIT, bind_vars=bind_vars))))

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
        return (_row(found[0]), dict(found[0]["identity"])) if found else (None, {})

    def _count(self, db: StandardDatabase | StreamTransaction, tenant_key: str) -> int:
        bind_vars: dict[str, Any] = {
            "@identities": col.PLANT_IDENTITIES,
            "tenant_key": tenant_key,
            "deleted": IdentityStatus.DELETED.value,
        }
        return int(next(iter(cast(Cursor, db.aql.execute(_COUNT, bind_vars=bind_vars)))))


def _row(found: dict[str, Any]) -> IdentityRow:
    return IdentityRow(
        identity=PlantIdentity.model_validate(found["identity"]),
        scientific_name=found["scientific_name"],
        other_names=tuple(found["other_names"]),
        plant_removed=found["plant_removed"],
    )
