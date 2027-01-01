"""The locked addresses of erased gardens in ArangoDB (REQ-055 PS-PI-018, F-42).

The key of a row is the digest of its address, so a repeated erasure finds its own rows. A row names no garden, no
plant, no profile and no person, and neither does a log line.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import datetime
from itertools import batched
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.datetimes import now_utc
from app.config.settings import settings
from app.data_access.arango import collections as col
from app.domain.engines.plant_address_lock_engine import PlantAddressLockEngine

_BATCH = 500

_OF_GARDEN = """
FOR i IN @@identities
  FILTER i.tenant_key == @tenant_key
  RETURN KEEP(i, "public_slug", "slug_history", "status", "deleted_at")
"""

#: A lock that is still running keeps its end: an erasure that is run again would move it otherwise.
_LOCK = """
FOR lock IN @locks
  UPSERT {_key: lock._key}
  INSERT lock
  UPDATE {expires_at: DATE_TIMESTAMP(OLD.expires_at) > DATE_TIMESTAMP(@now) ? OLD.expires_at : lock.expires_at}
  IN @@locks
"""

_LOCKED = """
FOR l IN @@locks
  FILTER l._key IN @marks AND DATE_TIMESTAMP(l.expires_at) > DATE_TIMESTAMP(@now)
  RETURN l._key
"""

_DROP_EXPIRED = """
FOR l IN @@locks
  FILTER DATE_TIMESTAMP(l.expires_at) == null OR DATE_TIMESTAMP(l.expires_at) <= DATE_TIMESTAMP(@now)
  LIMIT @batch
  REMOVE l IN @@locks
  RETURN 1
"""


def _engine() -> PlantAddressLockEngine:
    """Without the salt no garden is erased (``TenantService`` refuses it), so there is no lock either."""
    return PlantAddressLockEngine(settings.erasure_tombstone_salt)


def locked_addresses(db: StandardDatabase, slugs: Collection[str]) -> set[str]:
    """Which of ``slugs`` an erased garden still keeps from everybody."""
    engine = _engine()
    by_mark = {engine.mark_of(slug): slug for slug in slugs}
    bind_vars: dict[str, Any] = {
        "@locks": col.PLANT_ADDRESS_LOCKS,
        "marks": list(by_mark),
        "now": now_utc().isoformat(),
    }
    return {by_mark[mark] for mark in cast(Cursor, db.aql.execute(_LOCKED, bind_vars=bind_vars))}


def lock_addresses_of(db: StandardDatabase, tenant_key: str, *, now: datetime) -> None:
    """Lock every address the garden's profiles and tombstones hold. Before they go, and as often as needed."""
    engine = _engine()
    bind_vars: dict[str, Any] = {"@identities": col.PLANT_IDENTITIES, "tenant_key": tenant_key}
    profiles: Iterable[dict[str, Any]] = cast(Cursor, db.aql.execute(_OF_GARDEN, bind_vars=bind_vars))
    for page in batched(profiles, _BATCH, strict=False):
        locks = [
            {"_key": engine.mark_of(slug), "expires_at": until.isoformat()}
            for profile in page
            for slug, until in engine.left_by(profile, now=now).items()
        ]
        to_lock: dict[str, Any] = {"@locks": col.PLANT_ADDRESS_LOCKS, "locks": locks, "now": now.isoformat()}
        db.aql.execute(_LOCK, bind_vars=to_lock)


def drop_expired_locks(db: StandardDatabase, *, now: datetime) -> Cursor:
    """One batch; the caller repeats it until nothing is left."""
    bind_vars: dict[str, Any] = {"@locks": col.PLANT_ADDRESS_LOCKS, "now": now.isoformat(), "batch": _BATCH}
    return cast(Cursor, db.aql.execute(_DROP_EXPIRED, bind_vars=bind_vars))
