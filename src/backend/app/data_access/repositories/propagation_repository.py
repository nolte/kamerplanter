"""REQ-017 Propagation / lineage repository.

Owns persistence for the propagation surface: events, batches, rooting-protocol
templates and phenotype notes, plus the genetic-lineage graph traversal over the
``descended_from`` edge (child -> mother).

All collections except the global rooting-protocol *templates* are tenant-scoped.
Every query is parametrised (``bind_vars``) and, where it reads tenant data,
strictly filtered on ``tenant_key`` — never an f-string value interpolation
(SEC-B4 tenant isolation). Cross-tenant / foreign-resource reads return ``None``
(the service maps that to a 404, no existence oracle).
"""

from __future__ import annotations

from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.common.exceptions import LineageCycleError, NotFoundError
from app.common.stored_documents import owned_or_conflict
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.transactions import (
    StreamTransaction,
    lock_timeout_as_conflict,
    stream_transaction,
)
from app.domain.models.plant_instance import PlantInstance
from app.domain.models.propagation import (
    LineageLink,
    PhenotypeNote,
    PropagationBatch,
    PropagationEvent,
    RootingProtocol,
)

#: The rooting protocols one tenant may read — the global templates
#: (``tenant_key == ""``) plus its own, narrowed by the optional filters. The one
#: filter body the page and the count of ``list_protocols`` share, so the two
#: cannot drift apart (review SEC-005 of #2272, MT-035 #2131).
_ROOTING_PROTOCOLS_SELECTION = """
        FOR p IN @@col
          FILTER p.tenant_key == "" OR p.tenant_key == @tenant_key
          FILTER @method == null OR p.method == @method
          FILTER @is_template == null OR p.is_template == @is_template
"""


class _PropagationEventRepository(BaseArangoRepository[PropagationEvent]):
    """The events collection, as a class rather than a configured instance.

    The sibling collections in :class:`PropagationRepository` are plain
    ``BaseArangoRepository`` instances with ``is_tenant_scoped`` set afterwards.
    Events need more than a public flag: :attr:`_owned_reference_fields` and
    :attr:`_verify_references_on_update` are private class variables, and setting
    those from the outside would put the security-relevant part of this
    repository's contract in a caller's constructor, where the next reader of
    ``base_repository`` would not find it.

    SEC-006 (#1112): ``cultivar_key`` arrives from the request body and was
    written unverified, so an event could reference a foreign tenant's cultivar.
    ``PropagationEvent`` carries its own ``tenant_key``, so the declared guard is
    live — unlike ``PlantingRunEntry``, which has none and would get an inert one.
    """

    is_tenant_scoped = True
    _model_cls = PropagationEvent
    _owned_reference_fields = {"cultivar_key": col.CULTIVARS}
    #: The key is reachable from the ``PUT`` body, so the update half is opted in
    #: (#1090 C-9); create-only verification would leave the edit path open.
    _verify_references_on_update = True


class PropagationRepository:
    """Multi-collection repository for the REQ-017 propagation domain."""

    def __init__(self, db: StandardDatabase) -> None:
        self._db = db
        self._events = _PropagationEventRepository(db, col.PROPAGATION_EVENTS, PropagationEvent)
        self._batches = BaseArangoRepository(db, col.PROPAGATION_BATCHES, PropagationBatch)
        self._batches.is_tenant_scoped = True
        self._protocols = BaseArangoRepository(db, col.ROOTING_PROTOCOLS, RootingProtocol)
        self._phenotypes = BaseArangoRepository(db, col.PHENOTYPE_NOTES, PhenotypeNote)
        self._phenotypes.is_tenant_scoped = True

    # ── Events ───────────────────────────────────────────────────────────────

    def create_event(self, event: PropagationEvent) -> PropagationEvent:
        """Store the event and, when it names both sides, its ``descended_from`` edges - all or nothing (#3468).

        A pair that is linked already (by another event or by the clonal-pup spawn) keeps its edge. The exclusive
        lock on the edges makes the cycle check hold for two events recorded at the same time, and keeps a plant from
        being deleted between the check and the write (its delete writes the same collection).

        Raises:
            NotFoundError: a named plant is not one of the event's tenant.
            LineageCycleError: a plant would become its own ancestor.
            WriteConflictError: another writer held the lineage for the whole lock wait.
        """
        links = event.lineage_links()
        if not links:
            return self._events.create(event)
        self._events._verify_owned_references(event)
        with (
            lock_timeout_as_conflict(col.PROPAGATION_EVENTS),
            stream_transaction(
                self._db,
                write=[col.PROPAGATION_EVENTS, col.DESCENDED_FROM],
                exclusive=[col.DESCENDED_FROM],
                read=[col.PLANT_INSTANCES],
                entity=col.PROPAGATION_EVENTS,
            ) as txn,
        ):
            self._require_plants(txn, links, event.tenant_key)
            self._require_acyclic(txn, links)
            stored = txn.collection(col.PROPAGATION_EVENTS).insert(self._events.insert_payload(event), return_new=True)[
                "new"
            ]
            self._insert_links(txn, links, event_key=str(stored["_key"]))
        return cast(PropagationEvent, self._events.wrap_document(stored))

    @staticmethod
    def _require_plants(txn: StreamTransaction, links: list[LineageLink], tenant_key: str) -> None:
        wanted = list(dict.fromkeys(key for link in links for key in (link.parent_key, link.child_key)))
        found = set(
            txn.aql.execute(
                "FOR p IN @@plants FILTER p._key IN @keys AND p.tenant_key == @tenant_key RETURN p._key",
                bind_vars={"@plants": col.PLANT_INSTANCES, "keys": wanted, "tenant_key": tenant_key},
            )
        )
        missing = next((key for key in wanted if key not in found), None)
        if missing is not None:
            raise NotFoundError("PlantInstance", missing)

    @staticmethod
    def _require_acyclic(txn: StreamTransaction, links: list[LineageLink]) -> None:
        """Refuse when a parent is, or already descends from, one of the children.

        Every child gets every parent, so one such path closes a cycle. The walk has no depth limit (the readers'
        ``max_depth`` caps what is shown, not what is true) and visits each plant once.
        """
        children = {f"{col.PLANT_INSTANCES}/{link.child_key}" for link in links}
        frontier = {f"{col.PLANT_INSTANCES}/{link.parent_key}" for link in links}
        seen: set[str] = set()
        while frontier:
            if frontier & children:
                raise LineageCycleError()
            seen |= frontier
            reached = txn.aql.execute(
                "FOR e IN @@edges FILTER e._from IN @ids RETURN DISTINCT e._to",
                bind_vars={"@edges": col.DESCENDED_FROM, "ids": sorted(frontier)},
            )
            frontier = set(reached) - seen

    def _insert_links(self, txn: StreamTransaction, links: list[LineageLink], *, event_key: str) -> None:
        now = self._events._now()
        rows = [
            {
                "_from": f"{col.PLANT_INSTANCES}/{link.child_key}",
                "_to": f"{col.PLANT_INSTANCES}/{link.parent_key}",
                "propagation_event_key": event_key,
                "created_at": now,
                **({"relationship": link.relationship} if link.relationship else {}),
            }
            for link in links
        ]
        linked = {
            (pair[0], pair[1])
            for pair in txn.aql.execute(
                "FOR e IN @@edges FILTER e._from IN @children AND e._to IN @parents RETURN [e._from, e._to]",
                bind_vars={
                    "@edges": col.DESCENDED_FROM,
                    "children": sorted({row["_from"] for row in rows}),
                    "parents": sorted({row["_to"] for row in rows}),
                },
            )
        }
        missing = [row for row in rows if (row["_from"], row["_to"]) not in linked]
        if missing:
            txn.collection(col.DESCENDED_FROM).insert_many(missing)

    def get_event(self, key: str, tenant_key: str) -> PropagationEvent | None:
        """Fetch one event, scoped to ``tenant_key`` (foreign -> ``None``)."""
        event = owned_or_conflict(
            lambda: self._events.get_by_key(key),
            lambda: self._events.stored_owner(key) == tenant_key,
            entity="PropagationEvent",
            key=key,
        )
        if event is None or event.tenant_key != tenant_key:
            return None
        return event

    def update_event(self, key: str, event: PropagationEvent) -> PropagationEvent:
        return self._events.update(key, event)

    def list_events(
        self,
        tenant_key: str,
        *,
        method: str | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[PropagationEvent], int]:
        filters: list[tuple[str, str, Any]] = [("tenant_key", "==", tenant_key)]
        if method:
            filters.append(("method", "==", method))
        if status:
            filters.append(("status", "==", status))
        return self._events.get_page(
            offset=offset,
            limit=limit,
            filters=filters,
            sort="created_at",
            sort_direction="DESC",
        )

    def list_events_window(
        self,
        *,
        tenant_key: str,
        method: str | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[PropagationEvent]:
        """The page of :meth:`list_events` without its count query (MT-035, #2131).

        Refuses the empty tenant: ``tenant_key == ""`` would otherwise match every
        row written without one instead of failing (review SEC-002 of #2272).
        """
        self._events._require_tenant_key(tenant_key, "list_events_window")
        filters: list[tuple[str, str, Any]] = [("tenant_key", "==", tenant_key)]
        if method:
            filters.append(("method", "==", method))
        if status:
            filters.append(("status", "==", status))
        return self._events.get_page_window(
            offset=offset,
            limit=limit,
            filters=filters,
            sort="created_at",
            sort_direction="DESC",
        )

    def list_events_for_plant(self, plant_key: str, tenant_key: str) -> list[PropagationEvent]:
        """Events where the plant is either a source (parent) or a result (child)."""
        query = """
        FOR e IN @@col
          FILTER e.tenant_key == @tenant_key
          FILTER @plant_key IN e.parent_plant_keys OR @plant_key IN e.child_plant_keys
          SORT DATE_TIMESTAMP(e.created_at) DESC
          RETURN e
        """
        bind_vars = {"@col": col.PROPAGATION_EVENTS, "tenant_key": tenant_key, "plant_key": plant_key}
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [PropagationEvent(**self._events._from_doc(doc)) for doc in cursor]

    def list_events_for_batch(self, batch_key: str, tenant_key: str) -> list[PropagationEvent]:
        """Every event of the batch, oldest first — not a first page of 500 (#2025)."""
        return self._events.find_by_field(
            "batch_key",
            batch_key,
            sort="created_at",
            sort_direction="ASC",
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    # ── Batches ──────────────────────────────────────────────────────────────

    def create_batch(self, batch: PropagationBatch) -> PropagationBatch:
        return self._batches.create(batch)

    def get_batch(self, key: str, tenant_key: str) -> PropagationBatch | None:
        batch = owned_or_conflict(
            lambda: self._batches.get_by_key(key),
            lambda: self._batches.stored_owner(key) == tenant_key,
            entity="PropagationBatch",
            key=key,
        )
        if batch is None or batch.tenant_key != tenant_key:
            return None
        return batch

    def update_batch(self, key: str, batch: PropagationBatch) -> PropagationBatch:
        return self._batches.update(key, batch)

    def list_batches(
        self,
        tenant_key: str,
        *,
        status: str | None = None,
        method: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[PropagationBatch], int]:
        filters: list[tuple[str, str, Any]] = [("tenant_key", "==", tenant_key)]
        if status:
            filters.append(("status", "==", status))
        if method:
            filters.append(("method", "==", method))
        return self._batches.get_page(
            offset=offset,
            limit=limit,
            filters=filters,
            sort="created_at",
            sort_direction="DESC",
        )

    def list_batches_window(
        self,
        *,
        tenant_key: str,
        status: str | None = None,
        method: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[PropagationBatch]:
        """The page of :meth:`list_batches` without its count query (MT-035, #2131).

        Refuses the empty tenant, as :meth:`list_events_window` does (review SEC-002 of #2272).
        """
        self._batches._require_tenant_key(tenant_key, "list_batches_window")
        filters: list[tuple[str, str, Any]] = [("tenant_key", "==", tenant_key)]
        if status:
            filters.append(("status", "==", status))
        if method:
            filters.append(("method", "==", method))
        return self._batches.get_page_window(
            offset=offset,
            limit=limit,
            filters=filters,
            sort="created_at",
            sort_direction="DESC",
        )

    # ── Rooting protocols (global templates + tenant-owned) ──────────────────

    def create_protocol(self, protocol: RootingProtocol) -> RootingProtocol:
        return self._protocols.create(protocol)

    def get_protocol(self, key: str, tenant_key: str) -> RootingProtocol | None:
        """Fetch a protocol visible to ``tenant_key`` (own or global template)."""
        protocol = owned_or_conflict(
            lambda: self._protocols.get_by_key(key),
            lambda: self._protocols.stored_owner(key) in ("", tenant_key),
            entity="RootingProtocol",
            key=key,
        )
        if protocol is None:
            return None
        if protocol.tenant_key not in ("", tenant_key):
            return None
        return protocol

    def update_protocol(self, key: str, protocol: RootingProtocol) -> RootingProtocol:
        return self._protocols.update(key, protocol)

    def delete_protocol(self, key: str) -> bool:
        return self._protocols.delete(key)

    def list_protocols(
        self,
        tenant_key: str,
        *,
        method: str | None = None,
        is_template: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[list[RootingProtocol], int]:
        """Union of global templates (``tenant_key == ""``) and the tenant's own."""
        items, total = self._read_protocols(tenant_key, method, is_template, offset, limit, count=True)
        return items, total or 0

    def list_protocols_window(
        self,
        *,
        tenant_key: str,
        method: str | None = None,
        is_template: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[RootingProtocol]:
        """The page of :meth:`list_protocols` without its count query (MT-035, #2131)."""
        return self._read_protocols(tenant_key, method, is_template, offset, limit, count=False)[0]

    def _read_protocols(
        self,
        tenant_key: str,
        method: str | None,
        is_template: bool | None,
        offset: int,
        limit: int,
        *,
        count: bool,
    ) -> tuple[list[RootingProtocol], int | None]:
        """One page and, with ``count``, the total of the protocols ``tenant_key`` may read.

        ``name`` is not unique (a tenant's copy of a global template), so ``_key``
        breaks the tie: offset paging over a partial order may show a row on two
        pages or none (BACKEND.md §6.4, MT-035 #2131).
        """
        query = (
            _ROOTING_PROTOCOLS_SELECTION
            + """
          SORT p.name ASC, p._key ASC
          LIMIT @offset, @limit
          RETURN p
        """
        )
        bind_vars = {
            "@col": col.ROOTING_PROTOCOLS,
            "tenant_key": tenant_key,
            "method": method,
            "is_template": is_template,
            "offset": int(offset),
            "limit": int(limit),
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        items = [RootingProtocol(**self._protocols._from_doc(doc)) for doc in cursor]
        if not count:
            return items, None

        count_query = (
            _ROOTING_PROTOCOLS_SELECTION
            + """
          COLLECT WITH COUNT INTO total
          RETURN total
        """
        )
        count_vars = {
            "@col": col.ROOTING_PROTOCOLS,
            "tenant_key": tenant_key,
            "method": method,
            "is_template": is_template,
        }
        return items, next(self._db.aql.execute(count_query, bind_vars=count_vars), 0)

    def account_display_names(self, account_keys: list[str]) -> dict[str, str]:
        """``account key -> display name`` of the accounts that still exist (#2976).

        The keys come from the ``author_user_key`` of protocols the caller's tenant may read; an erased account
        has no user document and is simply missing, which the caller shows as "anonymisiert".
        """
        keys = sorted({key for key in account_keys if key})
        if not keys:
            return {}
        query = """
        FOR u IN @@users
          FILTER u._key IN @keys
          RETURN { key: u._key, name: u.display_name }
        """
        bind_vars: dict[str, Any] = {"@users": col.USERS, "keys": keys}
        cursor = cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars))
        return {str(row["key"]): str(row["name"]) for row in cursor if row.get("name")}

    def protocol_in_use(self, protocol_key: str, tenant_key: str) -> bool:
        """Whether any of the tenant's events reference this protocol."""
        query = """
        FOR e IN @@col
          FILTER e.tenant_key == @tenant_key AND e.protocol_key == @protocol_key
          LIMIT 1
          RETURN 1
        """
        bind_vars = {"@col": col.PROPAGATION_EVENTS, "tenant_key": tenant_key, "protocol_key": protocol_key}
        return next(self._db.aql.execute(query, bind_vars=bind_vars), None) is not None

    # ── Phenotype notes ──────────────────────────────────────────────────────

    def create_phenotype(self, note: PhenotypeNote) -> PhenotypeNote:
        return self._phenotypes.create(note)

    def list_phenotypes_for_plant(self, plant_key: str, tenant_key: str) -> list[PhenotypeNote]:
        """Every phenotype note of the plant, newest first — not a first page of 500 (#2025)."""
        return self._phenotypes.find_by_field(
            "plant_key",
            plant_key,
            sort="created_at",
            sort_direction="DESC",
            extra_filters=[("tenant_key", "==", tenant_key)],
        )

    def get_phenotype(self, key: str, tenant_key: str) -> PhenotypeNote | None:
        note = owned_or_conflict(
            lambda: self._phenotypes.get_by_key(key),
            lambda: self._phenotypes.stored_owner(key) == tenant_key,
            entity="PhenotypeNote",
            key=key,
        )
        if note is None or note.tenant_key != tenant_key:
            return None
        return note

    def delete_phenotype(self, key: str) -> bool:
        return self._phenotypes.delete(key)

    # ── Lineage graph traversal (descended_from: child -> mother) ─────────────

    def get_plant(self, key: str, tenant_key: str) -> PlantInstance | None:
        """Fetch a plant instance scoped to ``tenant_key`` (foreign -> ``None``)."""
        doc = self.get_plant_raw(key, tenant_key)
        if doc is None:
            return None
        return owned_or_conflict(lambda: PlantInstance(**doc), lambda: True, entity="PlantInstance", key=key)

    def get_plant_raw(self, key: str, tenant_key: str) -> dict[str, Any] | None:
        """Raw plant document scoped to ``tenant_key`` (keeps denormalized mother flags)."""
        doc = get_document(self._db.collection(col.PLANT_INSTANCES), key)
        if doc is None or doc.get("tenant_key") != tenant_key:
            return None
        return self._events._from_doc(doc)

    def trace_ancestor_paths(self, plant_key: str, tenant_key: str, max_depth: int) -> list[list[str]]:
        """Return ancestor chains as key-lists (immediate parent -> root).

        Traverses ``descended_from`` outbound from the plant. ``uniqueVertices:
        'path'`` plus the ``max_depth`` cap guarantee termination even if the data
        contains a cycle (Zyklus-Schutz). The ``PRUNE v.tenant_key != @tenant_key``
        stops the traversal at the first foreign-tenant vertex so a cross-tenant
        ``descended_from`` edge is never followed (SEC-B4 tenant isolation), and the
        matching ``FILTER`` drops any such boundary vertex from the result. Each
        returned list excludes the starting plant and holds the ancestor keys
        ordered from nearest to furthest.
        """
        query = """
        FOR v, e, p IN 1..@max_depth OUTBOUND @start GRAPH 'kamerplanter_graph'
          PRUNE v.tenant_key != @tenant_key
          OPTIONS {edgeCollections: [@edge], uniqueVertices: "path", bfs: false}
          FILTER v.tenant_key == @tenant_key
          RETURN p.vertices[* FILTER CURRENT._key != @plant_key]._key
        """
        bind_vars = {
            "start": f"{col.PLANT_INSTANCES}/{plant_key}",
            "edge": col.DESCENDED_FROM,
            "tenant_key": tenant_key,
            "plant_key": plant_key,
            "max_depth": int(max_depth),
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        all_paths: list[list[str]] = [list(row) for row in cursor if row]
        # Keep only maximal chains: drop any path that is a prefix of a longer one.
        maximal: list[list[str]] = []
        for path in sorted(all_paths, key=len, reverse=True):
            if not any(longer[: len(path)] == path for longer in maximal):
                maximal.append(path)
        return maximal

    #: Non-sensitive vertex projection for lineage traversals — only the fields the
    #: :class:`PlantInstance` model and the ``LineageNode`` response actually need,
    #: so a traversal can never leak the full foreign plant document (SEC-B4 §2,
    #: defense-in-depth alongside the tenant PRUNE/FILTER).
    _LINEAGE_VERTEX_PROJECTION = (
        "{ _key: v._key, tenant_key: v.tenant_key, instance_id: v.instance_id, "
        "species_key: v.species_key, plant_name: v.plant_name, planted_on: v.planted_on }"
    )

    def list_ancestors(self, plant_key: str, tenant_key: str, max_depth: int) -> list[PlantInstance]:
        """Flat, de-duplicated ancestor list (nearest first).

        ``PRUNE v.tenant_key != @tenant_key`` keeps the traversal from ever crossing
        a tenant boundary via a ``descended_from`` edge, the matching ``FILTER`` drops
        the boundary vertex, and the projection returns only non-sensitive fields
        (SEC-B4 tenant isolation).
        """
        query = f"""
        FOR v IN 1..@max_depth OUTBOUND @start GRAPH 'kamerplanter_graph'
          PRUNE v.tenant_key != @tenant_key
          OPTIONS {{edgeCollections: [@edge], uniqueVertices: "global", bfs: true}}
          FILTER v.tenant_key == @tenant_key
          RETURN {self._LINEAGE_VERTEX_PROJECTION}
        """
        bind_vars = {
            "start": f"{col.PLANT_INSTANCES}/{plant_key}",
            "edge": col.DESCENDED_FROM,
            "tenant_key": tenant_key,
            "max_depth": int(max_depth),
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [PlantInstance(**self._events._from_doc(doc)) for doc in cursor]

    def list_descendants(self, plant_key: str, tenant_key: str, max_depth: int) -> list[PlantInstance]:
        """Flat, de-duplicated descendant list (clone tree, nearest first).

        ``PRUNE v.tenant_key != @tenant_key`` keeps the traversal from ever crossing
        a tenant boundary via a ``descended_from`` edge, the matching ``FILTER`` drops
        the boundary vertex, and the projection returns only non-sensitive fields
        (SEC-B4 tenant isolation).
        """
        query = f"""
        FOR v IN 1..@max_depth INBOUND @start GRAPH 'kamerplanter_graph'
          PRUNE v.tenant_key != @tenant_key
          OPTIONS {{edgeCollections: [@edge], uniqueVertices: "global", bfs: true}}
          FILTER v.tenant_key == @tenant_key
          RETURN {self._LINEAGE_VERTEX_PROJECTION}
        """
        bind_vars = {
            "start": f"{col.PLANT_INSTANCES}/{plant_key}",
            "edge": col.DESCENDED_FROM,
            "tenant_key": tenant_key,
            "max_depth": int(max_depth),
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [PlantInstance(**self._events._from_doc(doc)) for doc in cursor]

    # ── Mothers ──────────────────────────────────────────────────────────────

    def list_mothers(self, tenant_key: str, offset: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        """Raw plant documents flagged as mother plants (``is_mother == true``)."""
        query = """
        FOR p IN @@col
          FILTER p.tenant_key == @tenant_key AND p.is_mother == true
          SORT DATE_TIMESTAMP(p.created_at) DESC
          LIMIT @offset, @limit
          RETURN p
        """
        bind_vars = {
            "@col": col.PLANT_INSTANCES,
            "tenant_key": tenant_key,
            "offset": int(offset),
            "limit": int(limit),
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [self._events._from_doc(doc) for doc in cursor]

    def update_plant_fields(self, plant_key: str, fields: dict[str, Any]) -> dict[str, Any]:
        """Patch a small set of scalar fields on a plant instance (mother flags)."""
        result = self._db.collection(col.PLANT_INSTANCES).update(
            {"_key": plant_key, **fields}, return_new=True, keep_none=False
        )
        return self._events._from_doc(result["new"])

    # ── Statistics ───────────────────────────────────────────────────────────

    def stats(
        self, tenant_key: str, group_by: str, *, offset: int | None = None, limit: int | None = None
    ) -> list[dict[str, Any]]:
        """Success-rate aggregation grouped by ``method`` / ``species`` / ``protocol`` / ``cultivar``.

        ``group_by`` is a code-level whitelist key, mapped to a document field
        here; it is never taken from client input verbatim.

        ``offset``/``limit`` cut one window of the aggregated rows, ordered by the
        group key (MT-035, #2131) — one row per cultivar grows with the tenant's
        propagation history. Both ``None`` returns every group. The scan over the
        tenant's events is the aggregation itself; the window bounds the answer.
        """
        field_map = {
            "method": "method",
            "species": "species_key",
            "protocol": "protocol_key",
            "cultivar": "cultivar_key",
        }
        field = field_map[group_by]
        bind_vars: dict[str, Any] = {"@col": col.PROPAGATION_EVENTS, "tenant_key": tenant_key, "field": field}
        window = ""
        if offset is not None and limit is not None:
            window = "SORT bucket ASC LIMIT @offset, @limit"
            bind_vars["offset"] = offset
            bind_vars["limit"] = limit
        query = f"""
        FOR e IN @@col
          FILTER e.tenant_key == @tenant_key
          COLLECT bucket = e.@field INTO group
          {window}
          LET total_qty = SUM(group[*].e.quantity)
          LET total_survived = SUM(group[*].e.survived_count)
          RETURN {{
            key: bucket,
            event_count: LENGTH(group),
            total_quantity: total_qty,
            total_survived: total_survived,
            success_rate: total_qty > 0 ? (total_survived / total_qty) : null
          }}
        """
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return list(cursor)
