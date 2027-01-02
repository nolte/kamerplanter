"""What a plant's profile does when the plant leaves the garden or is deleted (REQ-055 PS-PI-015, §9.5; F-39).

The writes that remove a plant call this inside their own transaction, so there is no moment, and no failure, that
leaves a visible profile of a plant that is gone. ``tests/unit/guards/test_plant_identities_follow_their_plant.py``
finds every such write.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.enums import EventVisibility, IdentityStatus, IdentityStatusReason
from app.data_access.arango import collections as col
from app.data_access.arango.query_builder import aql_field
from app.data_access.arango.social_connection_lifecycle import end_connections
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction
from app.domain.engines.plant_identity_engine import PlantIdentityEngine
from app.domain.models.plant_identity import PHOTO_FIELDS, IdentityChange, PlantIdentity

#: What a transaction that writes profiles, or removes plants, declares for writing on top of its own collections.
PROFILE_WRITE: tuple[str, ...] = (
    col.PLANT_IDENTITIES,
    col.SOCIAL_AUDIT_EVENTS,
    col.PLANT_EVENTS,
    col.SOCIAL_CONNECTIONS,
)

_OF_PLANTS = "FOR i IN @@identities FILTER i.plant_instance_key IN @plants RETURN i"

_SHOWING = f"""
FOR i IN @@identities
  FILTER i.tenant_key == @tenant_key AND i.plant_instance_key != null
  FILTER {" OR ".join(f"i.{aql_field(name)} == @photo" for name in PHOTO_FIELDS)}
  RETURN i.plant_instance_key
"""

_LIFT_BLOCK = """
FOR i IN @@identities
  FILTER i.former_plant_instance_key == @plant AND i.status == @deleted AND i.status_reason == @operator
  UPDATE i WITH {status_reason: null} IN @@identities OPTIONS {keepNull: false}
  RETURN 1
"""

#: PS-PI-019 — what was released was released for the profile that is deleted. A level chosen by hand that shows nothing
#: stays. Also of hidden events: their source may come back.
_TAKE_BACK_RELEASES = """
FOR e IN @@events
  FILTER e.plant_instance_key == @plant AND e.tenant_key == @tenant_key
  LET is_released = e.visibility_set_by_hand == true AND e.visibility != @internal
  FILTER is_released OR e.released_by_own_action == true OR LENGTH(e.checked_texts || []) > 0
  UPDATE e WITH {
    visibility: @internal,
    visibility_set_by_hand: e.visibility_set_by_hand == true AND NOT is_released,
    released_by_own_action: false,
    checked_texts: [],
    updated_at: @now
  } IN @@events
"""


def store_change(
    txn: StreamTransaction, stored: dict[str, Any], change: IdentityChange, *, now: datetime, actor_key: str | None
) -> dict[str, Any]:
    """Write ``change`` over ``stored`` at the revision it was read at, with its audit row; returns the document."""
    if change.details is None:
        return stored
    identity = change.identity
    deleted = identity.status == IdentityStatus.DELETED
    # A tombstone keeps nothing the profile said, not even as a default.
    document = identity.model_dump(mode="json", exclude={"key", "created_at"}, exclude_defaults=deleted)
    document |= {"_key": stored["_key"], "_rev": stored["_rev"], "updated_at": now.isoformat()}
    identities = txn.collection(col.PLANT_IDENTITIES)
    if deleted:
        if stored.get("plant_instance_key") is not None:
            _take_back_releases(txn, stored["plant_instance_key"], tenant_key=identity.tenant_key, now=now)
        # F-46: the permission for its account at a foreign service ends with it. The service is not told from here.
        end_connections(txn, "identity_key", stored["_key"], now=now)
        written = identities.replace(document, check_rev=True, return_new=True)
    else:
        written = identities.update(document, check_rev=True, keep_none=False, merge=False, return_new=True)
    write_audit(txn, stored["_key"], change, tenant_key=identity.tenant_key, now=now, actor_key=actor_key)
    return dict(written["new"])


def _take_back_releases(txn: StreamTransaction, plant_key: str, *, tenant_key: str, now: datetime) -> None:
    """In the transaction that deletes the profile: both happen or neither, so no release outlives its profile."""
    bind_vars: dict[str, Any] = {
        "@events": col.PLANT_EVENTS,
        "plant": plant_key,
        "tenant_key": tenant_key,
        "internal": EventVisibility.INTERNAL.value,
        "now": now.isoformat(),
    }
    txn.aql.execute(_TAKE_BACK_RELEASES, bind_vars=bind_vars)


def write_audit(
    txn: StreamTransaction,
    identity_key: str,
    change: IdentityChange,
    *,
    tenant_key: str,
    now: datetime,
    actor_key: str | None,
) -> None:
    event = PlantIdentityEngine.audit_event(change, identity_key, tenant_key=tenant_key, now=now, actor_key=actor_key)
    txn.collection(col.SOCIAL_AUDIT_EVENTS).insert(event.model_dump(mode="json", exclude={"key"}, exclude_none=True))


def archive_profiles_of(txn: StreamTransaction, plant_keys: Sequence[str], *, now: datetime) -> None:
    """The plants left the garden: their profiles go to the archive."""
    for stored in _profiles_of(txn, plant_keys):
        change = PlantIdentityEngine.archive_for_removed_plant(PlantIdentity.model_validate(stored))
        if change is not None:
            store_change(txn, stored, change, now=now, actor_key=None)


def delete_profile_of(txn: StreamTransaction, plant_key: str, *, now: datetime) -> None:
    """The plant is deleted: its profile leaves only its blocked addresses, and the platform's block ends."""
    for stored in _profiles_of(txn, [plant_key]):
        change = PlantIdentityEngine.tombstone(PlantIdentity.model_validate(stored), now=now, plant_removed=True)
        store_change(txn, stored, change, now=now, actor_key=None)
    lift_block_left_by_deletion(txn, plant_key)


def lift_block_left_by_deletion(txn: StreamTransaction, plant_key: str) -> bool:
    """Make the marker of a deleted, blocked profile an ordinary tombstone; whether there was one.

    The block of a plant has one bearer: the profile, or what is left of a deleted one.
    """
    bind_vars: dict[str, Any] = {
        "@identities": col.PLANT_IDENTITIES,
        "plant": plant_key,
        "deleted": IdentityStatus.DELETED.value,
        "operator": IdentityStatusReason.OPERATOR.value,
    }
    return bool(list(txn.aql.execute(_LIFT_BLOCK, bind_vars=bind_vars)))


def let_go_of_photo(db: StandardDatabase, attachment_id: str, *, tenant_key: str, now: datetime) -> None:
    """The photo is about to be deleted: a profile that has it as its photo or title image has none there (F-41)."""
    bind_vars: dict[str, Any] = {"@identities": col.PLANT_IDENTITIES, "tenant_key": tenant_key, "photo": attachment_id}
    for plant_key in list(cast(Cursor, db.aql.execute(_SHOWING, bind_vars=bind_vars))):
        with (
            lock_timeout_as_conflict(col.PLANT_IDENTITIES),
            stream_transaction(db, write=PROFILE_WRITE, entity=col.PLANT_IDENTITIES) as txn,
        ):
            let_go_of_photos(txn, plant_key, [attachment_id], now=now)


def let_go_of_photos(txn: StreamTransaction, plant_key: str, gone: Collection[str], *, now: datetime) -> None:
    for stored in _profiles_of(txn, [plant_key]):
        change = PlantIdentityEngine.without_photos(PlantIdentity.model_validate(stored), gone)
        store_change(txn, stored, change, now=now, actor_key=None)


def _profiles_of(txn: StreamTransaction, plant_keys: Sequence[str]) -> list[dict[str, Any]]:
    if not plant_keys:
        return []
    bind_vars: dict[str, Any] = {"@identities": col.PLANT_IDENTITIES, "plants": list(plant_keys)}
    return [dict(row) for row in txn.aql.execute(_OF_PLANTS, bind_vars=bind_vars)]
