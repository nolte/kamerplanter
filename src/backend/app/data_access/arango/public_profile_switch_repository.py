"""The switch of the public plant profiles in ``system_meta``, beside the instance id (REQ-055 §9.5, F-42)."""

from __future__ import annotations

from typing import cast

from arango.collection import StandardCollection
from arango.database import StandardDatabase

from app.common.datetimes import now_utc
from app.data_access.arango import collections as col
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.transactions import lock_timeout_as_conflict, stream_transaction
from app.domain.interfaces.public_profile_switch_repository import IPublicProfileSwitchRepository

SWITCH_KEY = "public_plant_profiles"


class ArangoPublicProfileSwitchRepository(IPublicProfileSwitchRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    def current_period(self) -> str | None:
        stored = get_document(self._db.collection(col.SYSTEM_META), SWITCH_KEY)
        return str(stored["period"]) if stored is not None and stored.get("period") else None

    def record(self, *, enabled: bool, new_period: str) -> None:
        # Exclusive: reading and starting a period are one step for all processes that start at once.
        with (
            lock_timeout_as_conflict(SWITCH_KEY),
            stream_transaction(
                self._db, write=(col.SYSTEM_META,), exclusive=(col.SYSTEM_META,), entity=SWITCH_KEY
            ) as txn,
        ):
            meta = cast(StandardCollection, txn.collection(col.SYSTEM_META))
            stored = get_document(meta, SWITCH_KEY)
            running = stored.get("period") if stored else None
            if stored is not None and bool(running) == enabled:
                return
            document = {
                "_key": SWITCH_KEY,
                "period": new_period if enabled else None,
                "changed_at": now_utc().isoformat(),
            }
            meta.insert(document, overwrite=True)
