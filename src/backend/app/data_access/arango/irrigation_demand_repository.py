"""REQ-037 — ArangoDB repository for ``:IrrigationDemand`` records."""

import hashlib
from datetime import date
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import DocumentInsertError

from app.common.exceptions import DuplicateError, WriteConflictError
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.graph_edges import remove_edges
from app.data_access.arango.transactions import stream_transaction
from app.domain.interfaces.irrigation_demand_repository import IIrrigationDemandRepository
from app.domain.models.irrigation_demand import IrrigationDemand

_LOOKAHEAD_DELETE_WRITE: tuple[str, ...] = (col.IRRIGATION_DEMANDS, col.HAS_IRRIGATION_DEMAND, col.DEMAND_FOR_RUN)


class ArangoIrrigationDemandRepository(BaseArangoRepository[IrrigationDemand], IIrrigationDemandRepository):
    """REQ-037 §7 — ``irrigation_demands`` repository (tenant-scoped).

    Upserts are idempotent on ``(site_key, run_key, demand_date)`` within a tenant,
    so re-running ``compute_irrigation_demand`` for the same day overwrites the
    record instead of accumulating duplicates. Edges (``has_irrigation_demand`` and,
    for a run-bound demand, ``demand_for_run``) are created once on first insert.

    **Full replace** (REQ-037 v1.6 §2.2): the task writes every field on every run, and a ``None`` must clear the
    stored value — a location that leaves the store has no capacity and no store level any more. In merge mode a
    ``None`` would be dropped and the previous run's values would stay.

    A new record's ``_key`` is derived from that identity: two computations that overlap (the one behind a weather
    fetch and the morning chain's, F-30) both find nothing and both insert, and the second insert is refused instead
    of storing the day twice. Records from before keep the key they have; they are found by the query.
    """

    _model_cls = IrrigationDemand
    is_tenant_scoped = True
    _update_is_full_replace = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.IRRIGATION_DEMANDS)

    def upsert(self, demand: IrrigationDemand) -> IrrigationDemand:
        # The match below filters on the record's tenant; an empty one would find nothing and insert an ownerless row.
        self._require_tenant_key(demand.tenant_key, "irrigation_demand_upsert")
        existing = self._find_existing(demand)
        if existing is not None and existing.key:
            return super().update(existing.key, demand)

        try:
            created = self._insert(demand)
        except (DuplicateError, WriteConflictError) as lost_race:
            existing = self._find_existing(demand)
            if existing is None or not existing.key:
                raise lost_race
            return super().update(existing.key, demand)
        if demand.site_key and created.key:
            self.create_edge(
                col.HAS_IRRIGATION_DEMAND,
                f"{col.SITES}/{demand.site_key}",
                f"{col.IRRIGATION_DEMANDS}/{created.key}",
            )
        if demand.run_key and created.key:
            self.create_edge(
                col.DEMAND_FOR_RUN,
                f"{col.PLANTING_RUNS}/{demand.run_key}",
                f"{col.IRRIGATION_DEMANDS}/{created.key}",
            )
        return created

    def _insert(self, demand: IrrigationDemand) -> IrrigationDemand:
        """Insert under the key of the record's identity (the base insert lets the server choose one)."""
        identity = "\x1f".join(
            (demand.tenant_key, demand.site_key, demand.run_key or "", demand.demand_date.isoformat())
        )
        data = {**self._insert_payload(demand), "_key": hashlib.sha256(identity.encode()).hexdigest()[:32]}
        try:
            result = cast("dict[str, Any]", self.collection.insert(data, return_new=True))
        except DocumentInsertError as exc:
            mapped = self._mapped_insert_error(exc, self._collection_name, data)
            if mapped is not None:
                raise mapped from exc
            raise
        return IrrigationDemand(**self._from_doc(result["new"]))

    def _find_existing(self, demand: IrrigationDemand) -> IrrigationDemand | None:
        self._require_tenant_key(demand.tenant_key, "irrigation_demand_find_existing")
        query = """
        FOR d IN @@collection
          FILTER d.site_key == @site_key
             AND d.tenant_key == @tenant_key
             AND d.run_key == @run_key
             AND d.demand_date == @demand_date
          LIMIT 1
          RETURN d
        """
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                query,
                bind_vars={
                    "@collection": col.IRRIGATION_DEMANDS,
                    "site_key": demand.site_key,
                    "tenant_key": demand.tenant_key,
                    "run_key": demand.run_key,
                    "demand_date": demand.demand_date.isoformat(),
                },
            ),
        )
        docs = [IrrigationDemand(**self._from_doc(doc)) for doc in cursor]
        return docs[0] if docs else None

    def get_latest_for_run(self, run_key: str, tenant_key: str, *, on_or_before: date) -> IrrigationDemand | None:
        self._require_tenant_key(tenant_key, "get_latest_for_run")
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                """
            FOR d IN @@collection
              FILTER d.run_key == @run_key AND d.tenant_key == @tenant_key AND d.demand_date <= @on_or_before
                 AND d.is_lookahead != true
              SORT d.demand_date DESC
              LIMIT 1
              RETURN d
            """,
                bind_vars={
                    "@collection": col.IRRIGATION_DEMANDS,
                    "run_key": run_key,
                    "tenant_key": tenant_key,
                    "on_or_before": on_or_before.isoformat(),
                },
            ),
        )
        docs = [IrrigationDemand(**self._from_doc(doc)) for doc in cursor]
        return docs[0] if docs else None

    def get_latest_actual_before(
        self, site_key: str, run_key: str, tenant_key: str, *, before: date
    ) -> IrrigationDemand | None:
        self._require_tenant_key(tenant_key, "irrigation_demand_latest_actual_before")
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                """
            FOR d IN @@collection
              FILTER d.tenant_key == @tenant_key AND d.site_key == @site_key AND d.run_key == @run_key
                 AND d.demand_date < @before AND d.is_lookahead != true
              SORT d.demand_date DESC
              LIMIT 1
              RETURN d
            """,
                bind_vars={
                    "@collection": col.IRRIGATION_DEMANDS,
                    "tenant_key": tenant_key,
                    "site_key": site_key,
                    "run_key": run_key,
                    "before": before.isoformat(),
                },
            ),
        )
        docs = [IrrigationDemand(**self._from_doc(doc)) for doc in cursor]
        return docs[0] if docs else None

    def list_for_site_from(self, site_key: str, *, tenant_key: str, from_day: date) -> list[IrrigationDemand]:
        self._require_tenant_key(tenant_key, "irrigation_demand_list_for_site")
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                """
            FOR d IN @@collection
              FILTER d.tenant_key == @tenant_key AND d.site_key == @site_key AND d.demand_date >= @from_day
              SORT d.run_key, d.demand_date
              RETURN d
            """,
                bind_vars={
                    "@collection": col.IRRIGATION_DEMANDS,
                    "tenant_key": tenant_key,
                    "site_key": site_key,
                    "from_day": from_day.isoformat(),
                },
            ),
        )
        return [IrrigationDemand(**self._from_doc(doc)) for doc in cursor]

    def delete_stale_lookahead(
        self, site_key: str, run_key: str, tenant_key: str, *, keep_from: date, keep_to: date
    ) -> int:
        self._require_tenant_key(tenant_key, "irrigation_demand_delete_lookahead")
        with stream_transaction(self._db, write=_LOOKAHEAD_DELETE_WRITE, entity="irrigation_demand") as txn:
            ids = [
                str(doc_id)
                for doc_id in cast(
                    "Cursor",
                    txn.aql.execute(
                        """
                        FOR d IN @@collection
                          FILTER d.tenant_key == @tenant_key AND d.site_key == @site_key AND d.run_key == @run_key
                             AND d.is_lookahead == true
                             AND (d.demand_date < @keep_from OR d.demand_date > @keep_to)
                          RETURN d._id
                        """,
                        bind_vars={
                            "@collection": col.IRRIGATION_DEMANDS,
                            "tenant_key": tenant_key,
                            "site_key": site_key,
                            "run_key": run_key,
                            "keep_from": keep_from.isoformat(),
                            "keep_to": keep_to.isoformat(),
                        },
                    ),
                )
            ]
            if not ids:
                return 0
            remove_edges(txn, col.HAS_IRRIGATION_DEMAND, "_to", ids)
            remove_edges(txn, col.DEMAND_FOR_RUN, "_to", ids)
            txn.aql.execute(
                "FOR doc_id IN @ids REMOVE PARSE_IDENTIFIER(doc_id).key IN @@collection",
                bind_vars={"@collection": col.IRRIGATION_DEMANDS, "ids": ids},
            )
        return len(ids)
