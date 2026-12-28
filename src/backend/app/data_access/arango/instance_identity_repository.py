"""The installation's own id in ``system_meta`` (#3400).

One document (``instance_id``) under a fixed key, so the primary index decides which of several
starting processes wins. Not in the ``system_settings`` singleton: that one holds what an admin
edits, and its save is a read-modify-write.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any, cast

from arango.collection import StandardCollection
from arango.database import StandardDatabase
from arango.exceptions import DocumentInsertError

from app.common.exceptions import WriteConflictError
from app.data_access.arango import collections as col
from app.domain.interfaces.instance_identity_repository import IInstanceIdentityRepository

INSTANCE_ID_KEY = "instance_id"

#: ArangoDB: write-write conflict / unique constraint - another process stores the id.
_LOST_RACE = frozenset({1200, 1210})

#: After a 1200 the winner's document may not be visible yet, or never come: read again, then retry the insert.
_ATTEMPTS = 10
_RETRY_DELAY_SECONDS = 0.05


class ArangoInstanceIdentityRepository(IInstanceIdentityRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    @property
    def _meta(self) -> StandardCollection:
        return self._db.collection(col.SYSTEM_META)

    def get_or_create(self, candidate: str) -> str:
        for attempt in range(_ATTEMPTS):
            if attempt:
                time.sleep(_RETRY_DELAY_SECONDS)
            stored = self._stored()
            if stored is not None:
                return stored
            try:
                self._meta.insert(
                    {"_key": INSTANCE_ID_KEY, "instance_id": candidate, "created_at": datetime.now(UTC).isoformat()}
                )
            except DocumentInsertError as exc:
                if exc.error_code not in _LOST_RACE:
                    raise
                continue
            return candidate
        raise WriteConflictError(col.SYSTEM_META)

    def _stored(self) -> str | None:
        doc = cast(dict[str, Any] | None, self._meta.get(INSTANCE_ID_KEY))
        return None if doc is None else str(doc["instance_id"])
