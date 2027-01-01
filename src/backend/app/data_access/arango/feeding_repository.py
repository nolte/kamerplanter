from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.types import FeedingEventKey
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.domain.interfaces.feeding_repository import IFeedingRepository
from app.domain.models.feeding_event import FeedingEvent


class ArangoFeedingRepository(BaseArangoRepository[FeedingEvent], IFeedingRepository):
    is_tenant_scoped = True
    _model_cls = FeedingEvent
    #: ``POST /t/{slug}/feeding-events`` takes ``plant_key`` from the request
    #: body and the create path wires a ``fed_by`` edge to it, so the reference
    #: is ownership-verified before the write (#948).
    _owned_reference_fields = {"plant_key": col.PLANT_INSTANCES}

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.FEEDING_EVENTS)

    # ── CRUD ─────────────────────────────────────────────────────────

    def create(self, event: FeedingEvent) -> FeedingEvent:
        created = super().create(event, default_now_fields=("timestamp",))
        self._link([created])
        return created

    def create_many(
        self, models: Sequence[FeedingEvent], *, default_now_fields: tuple[str, ...] = ("timestamp",)
    ) -> list[FeedingEvent]:
        created = super().create_many(models, default_now_fields=default_now_fields)
        self._link(created)
        return created

    def _link(self, events: Sequence[FeedingEvent]) -> None:
        """The edges of stored events: plant -> event (FED_BY) and event -> fertilizer (FEEDING_USED)."""
        self.insert_edges(
            col.FED_BY,
            [(f"{col.PLANT_INSTANCES}/{e.plant_key}", f"{col.FEEDING_EVENTS}/{e.key}", {}) for e in events],
        )
        self.insert_edges(
            col.FEEDING_USED,
            [
                (
                    f"{col.FEEDING_EVENTS}/{e.key}",
                    f"{col.FERTILIZERS}/{used.fertilizer_key}",
                    {"ml_applied": used.ml_applied},
                )
                for e in events
                for used in e.fertilizers_used
            ],
        )

    def delete(self, key: FeedingEventKey) -> bool:
        event_id = f"{col.FEEDING_EVENTS}/{key}"
        # Delete edges
        self.delete_edges(col.FEEDING_USED, event_id)
        self.delete_edges(col.FED_BY, event_id, direction="inbound")
        return super().delete(key)

    # ── Queries ──────────────────────────────────────────────────────

    def get_by_plant(
        self,
        plant_key: str,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
    ) -> list[FeedingEvent]:
        """One plant's feeding events **inside one tenant**, newest first (#927).

        ``tenant_key`` is keyword-only and has no default. The selection is a
        bare ``plant_key == @plant_key`` scan over a tenant-scoped collection, and
        ``plant_key`` comes from the URL of
        ``GET /t/{slug}/feeding-events/plant/{pk}``. Without the second predicate
        a member of tenant A read tenant B's fertigation record — EC/pH before
        and after, runoff, volumes, notes.

        The filter lives here rather than in the endpoint so that the isolation
        is a property of the data-access layer: the parameter cannot be omitted,
        and :meth:`BaseArangoRepository._require_tenant_key` rejects the empty
        sentinel that would otherwise re-open the scan.
        """
        self._require_tenant_key(tenant_key, "get_by_plant")
        return self.find_by_field(
            "plant_key",
            plant_key,
            sort="timestamp",
            sort_direction="DESC",
            offset=offset,
            limit=limit,
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    def get_latest_by_plant(self, plant_key: str, *, tenant_key: str) -> FeedingEvent | None:
        """Newest feeding event of a plant inside ``tenant_key`` (#927)."""
        events = self.get_by_plant(plant_key, offset=0, limit=1, tenant_key=tenant_key)
        return events[0] if events else None

    def get_recent_runoff_events(
        self, plant_key: str, limit: int = 5, *, tenant_key: str, since: datetime | None = None
    ) -> list[FeedingEvent]:
        """Last ``limit`` runoff-carrying feeding events of a plant, tenant-scoped (#927), taken after ``since``.

        Same ``plant_key`` scan as :meth:`get_by_plant`. Its only caller is a
        Celery sweep, which reads the owning tenant off the plant document and
        passes it in rather than querying across every tenant.

        ``since`` compares instants and is applied before ``limit``. An event
        without a timestamp has no age, so a bounded read leaves it out.
        """
        self._require_tenant_key(tenant_key, "get_recent_runoff_events")
        query = """
        FOR doc IN @@col
            FILTER doc.plant_key == @plant_key
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.runoff_ec != null
            FILTER @since == null OR DATE_TIMESTAMP(doc.timestamp) > DATE_TIMESTAMP(@since)
            SORT DATE_TIMESTAMP(doc.timestamp) DESC
            LIMIT @limit
            RETURN doc
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "plant_key": plant_key,
            "tenant_key": tenant_key,
            "since": since.isoformat() if since else None,
            "limit": limit,
        }
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        return [FeedingEvent(**self._from_doc(doc)) for doc in cursor]
