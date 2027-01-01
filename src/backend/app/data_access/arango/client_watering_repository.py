"""The ``client_event_id`` of a run's watering over the two collections that can hold it (#3493)."""

from __future__ import annotations

from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.exceptions import ClientEventDeletedError, DuplicateError, WriteConflictError
from app.data_access.arango import collections as col
from app.domain.interfaces.client_watering_repository import ClientWatering, IClientWateringRepository

#: Each half is served by the unique ``(tenant_key, client_event_id)`` index of its collection.
_STORED = """
LET events = (
    FOR e IN @@events
        FILTER e.tenant_key == @tenant_key AND e.client_event_id == @client_event_id
        LIMIT 1
        RETURN {
            collection: @events_name, key: e._key, digest: e.client_event_digest,
            closed_task: e.client_event_closed_task == true,
            fed_plants: e.nutrient_plan_key == null ? 0 : LENGTH(e.plant_keys)
        }
)
LET logs = (
    FOR l IN @@logs
        FILTER l.tenant_key == @tenant_key AND l.client_event_id == @client_event_id
        LIMIT 1
        RETURN {
            collection: @logs_name, key: l._key, digest: l.client_event_digest,
            closed_task: l.client_event_closed_task == true, fed_plants: 0
        }
)
RETURN FIRST(APPEND(events, logs))
"""


class ArangoClientWateringRepository(IClientWateringRepository):
    def __init__(self, db: StandardDatabase) -> None:
        self._db = db

    @staticmethod
    def _require(client_event_id: str, tenant_key: str) -> None:
        if not tenant_key or not client_event_id:
            raise ValueError("A client_event_id is looked up inside one tenant; both are required (#2107).")

    def find(self, client_event_id: str, *, tenant_key: str) -> ClientWatering | None:
        self._require(client_event_id, tenant_key)
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                _STORED,
                bind_vars={
                    "@events": col.WATERING_EVENTS,
                    "events_name": col.WATERING_EVENTS,
                    "@logs": col.WATERING_LOGS,
                    "logs_name": col.WATERING_LOGS,
                    "tenant_key": tenant_key,
                    "client_event_id": client_event_id,
                },
            ),
        )
        row = next(cursor, None)
        return ClientWatering(**cast("dict[str, Any]", row)) if row else None

    def claim(self, client_event_id: str, *, tenant_key: str) -> None:
        """Two collections share no unique index, so the one of the tombstones decides between two transactions.

        A tombstone is put in and taken out again, nothing of it is ever committed: the index entry stays locked
        until the end of the transaction, and another one that touches it meanwhile, or that began before, is refused
        as a write conflict. A tombstone that is there already says that the watering was deleted.
        """
        self._require(client_event_id, tenant_key)
        tombstones = self._db.collection(col.CLIENT_EVENT_TOMBSTONES)
        try:
            held = cast(
                "dict[str, Any]", tombstones.insert({"tenant_key": tenant_key, "client_event_id": client_event_id})
            )
        except DuplicateError as exc:
            raise ClientEventDeletedError() from exc
        except WriteConflictError:
            raise  # another transaction holds the id; the caller looks for what it has stored and tries again
        tombstones.delete(held["_key"])
        if self.find(client_event_id, tenant_key=tenant_key) is not None:
            raise DuplicateError("watering", "client_event_id", client_event_id)
