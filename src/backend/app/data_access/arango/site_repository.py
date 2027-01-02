from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

import structlog
from arango.cursor import Cursor
from arango.database import StandardDatabase
from pydantic import BaseModel

from app.common.enums import FrostRisk
from app.common.exceptions import NotFoundError, PlanError
from app.common.types import LocationKey, PlantInstanceKey, SiteKey, SlotKey
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.document_reads import model_or_conflict
from app.data_access.arango.graph_edges import EdgeEndpoint, edges_touching, remove_edges
from app.data_access.arango.transactions import StreamTransaction, stream_transaction
from app.domain.interfaces.site_repository import ISiteRepository, SiteDeletion
from app.domain.models.garden_plan import PlanAuditRecord
from app.domain.models.site import Location, Site, Slot

#: The one site column a ``None`` must clear (REQ-037 v1.6, F-29): written explicitly on every site update.
SOIL_WATER_CAPACITY_DEFAULT_FIELD = "soil_water_capacity_default_mm_per_dm"

logger = structlog.get_logger(__name__)

_SITE_EDGES = edges_touching(col.SITES)
_LOCATION_EDGES = edges_touching(col.LOCATIONS)
_SLOT_EDGES = edges_touching(col.SLOTS)
_OBJECT_EDGES = edges_touching(col.GARDEN_OBJECTS)

#: The rows that exist only for one site and go with it (REQ-046/047/037/053): selected by ``site_key``, never across
#: tenants. Care events and the plan's change log are history and stay (REQ-053 GP-FR-101, §20.13 SR-011, #2513).
_SITE_DEPENDENTS: tuple[str, ...] = (
    col.SEASON_STATES,
    col.WEATHER_FORECASTS,
    col.CLIMATE_NORMALS,
    col.WEATHER_SOURCE_CONFIGS,
    col.IRRIGATION_DEMANDS,
    col.IRRIGATION_ZONES,
)
#: Every edge a removed dependent row may carry, per dependent (``has_*`` from the site, ``demand_for_run`` on a
#: demand, ``ZONE_EDGES`` on a zone) — derived once; the write set and the delete's cut both read it.
_DEPENDENT_EDGE_PAIRS: dict[str, tuple[tuple[str, EdgeEndpoint], ...]] = {
    name: edges_touching(name) for name in _SITE_DEPENDENTS
}
_DEPENDENT_EDGES = tuple(pair for pairs in _DEPENDENT_EDGE_PAIRS.values() for pair in pairs)

#: What :meth:`ArangoSiteRepository._remove_locations` writes: the locations, their slots, every edge on either.
_LOCATION_REMOVAL_WRITE: tuple[str, ...] = tuple(
    dict.fromkeys((col.LOCATIONS, col.SLOTS, *(edge for edge, _ in (*_LOCATION_EDGES, *_SLOT_EDGES))))
)

#: What :meth:`ArangoSiteRepository.delete_slot` writes: the slot and every edge on it (#2560).
_SLOT_REMOVAL_WRITE: tuple[str, ...] = tuple(dict.fromkeys((col.SLOTS, *(edge for edge, _ in _SLOT_EDGES))))

#: What :meth:`ArangoSiteRepository.update_location` writes: the location and its ``contains`` edge (#2561).
_LOCATION_MOVE_WRITE: tuple[str, ...] = (col.LOCATIONS, col.CONTAINS)

#: What the site delete writes, deduplicated: the structure rows, the dependents, the audit row and every edge a
#: removed vertex may carry — derived, so a relation registered later is cut without touching this module.
_SITE_DELETE_WRITE: tuple[str, ...] = tuple(
    dict.fromkeys(
        (
            col.SITES,
            *_LOCATION_REMOVAL_WRITE,
            col.GARDEN_OBJECTS,
            *_SITE_DEPENDENTS,
            col.GARDEN_PLAN_AUDIT,
            *(edge for edge, _ in (*_SITE_EDGES, *_OBJECT_EDGES, *_DEPENDENT_EDGES)),
        )
    )
)
#: Read only: the plants standing on the site (V-09 one level up, #2513 WP-3).
_SITE_DELETE_READ: tuple[str, ...] = (col.PLANT_INSTANCES,)

#: The site as the delete needs it: its tenant, name and plan revision (the audit row's revision is the next one).
#: Read under the caller's tenant (MT-010, #2107): a key of another tenant finds no row and the delete is not found.
_SITE_FOR_DELETE = """
FOR s IN @@sites
    FILTER s._key == @site_key AND s.tenant_key == @tenant_key
    RETURN {
        tenant_key: s.tenant_key,
        name: s.name,
        revision: s.plan.plan_revision || 0,
        underlay_attachment_key: s.plan.underlay.attachment_key
    }
"""

#: A dependent row of the site (irrigation zones included). A row stamped with another tenant is never taken,
#: whatever its ``site_key`` says; an unstamped one (``tenant_key`` defaults to ``""`` on these models) belongs to the
#: site that names it — its edges are cut with the site, so keeping the row would leave it unreachable.
_DEPENDENTS_OF_SITE = """
FOR d IN @@col
    FILTER d.site_key == @site_key
        AND (d.tenant_key == null OR d.tenant_key == "" OR d.tenant_key == @tenant_key)
    RETURN d._id
"""


@dataclass(frozen=True)
class _SiteDeleteScope:
    """Everything one site delete removes, collected before its first write.

    Holds full document ids. ``location_ids``/``slot_ids`` are also what a refusal on standing plants checks against
    (``location_key``/``slot_key`` of a plant), so that check needs no second read.
    """

    site_id: str
    tenant_key: str
    name: str
    revision: int
    location_ids: list[str]
    slot_ids: list[str]
    object_ids: list[str]
    dependent_ids: dict[str, list[str]]
    #: The underlay picture of the site plan (REQ-053 GP-FR-033): not removed here, reported to the caller (#2545).
    underlay_attachment_key: str | None = None
    #: The photos of the locations (REQ-053 GP-FR-051, WP 8.18): not removed here, reported to the caller.
    location_photo_refs: tuple[str, ...] = ()


def _contains_parent_id(site_key: str, parent_location_key: str) -> str | None:
    """Where a location's ``contains`` edge starts: its parent location, else its site, else nowhere."""
    if parent_location_key:
        return f"{col.LOCATIONS}/{parent_location_key}"
    if site_key:
        return f"{col.SITES}/{site_key}"
    return None


def owning_site_keys(runner: StandardDatabase | StreamTransaction, location_ids: Sequence[str]) -> dict[str, str]:
    """The site each of *location_ids* belongs to — its own ``site_key``, else the nearest ancestor's (#2561, D1).

    The field decides (operator decision D1): a location naming a site belongs to it. A nested location written
    before the field was copied down names none; its site is the first one met walking ``contains`` upward — the
    first ancestor naming a site, or a site vertex itself. The walk has no depth limit (a seen set ends it on a
    cycle), so it agrees with :meth:`ArangoSiteRepository._location_ids_of_site` at every depth. A location that
    reaches no site is left out.

    Args:
        runner: The database, or a stream transaction that declares ``locations`` and ``contains`` for reading.
        location_ids: Full document ids (``"locations/<key>"``).

    Returns:
        ``{location id: site key}`` for every location whose site was found.
    """
    owners: dict[str, str] = {}
    #: location id -> the vertex the walk has reached for it
    pending: dict[str, str] = {doc_id: doc_id for doc_id in location_ids}
    seen: dict[str, set[str]] = {doc_id: set() for doc_id in location_ids}
    while pending:
        rows = list(
            cast(
                "Cursor",
                runner.aql.execute(
                    """
                FOR v IN @vertices
                    LET d = DOCUMENT(v)
                    LET own = IS_SAME_COLLECTION(@sites_name, v) ? PARSE_IDENTIFIER(v).key : (d.site_key || "")
                    RETURN {
                        vertex: v,
                        site_key: own,
                        parents: own != "" ? [] : (FOR e IN @@contains FILTER e._to == v RETURN e._from)
                    }
                """,
                    bind_vars={
                        "vertices": sorted(set(pending.values())),
                        "@contains": col.CONTAINS,
                        "sites_name": col.SITES,
                    },
                ),
            )
        )
        by_vertex = {row["vertex"]: row for row in rows}
        advanced: dict[str, str] = {}
        for location_id, vertex in pending.items():
            row = by_vertex.get(vertex)
            if row is None:
                continue
            if row["site_key"]:
                owners[location_id] = str(row["site_key"])
                continue
            seen[location_id].add(vertex)
            parent = next((str(p) for p in sorted(row["parents"]) if str(p) not in seen[location_id]), None)
            if parent is not None:
                advanced[location_id] = parent
        pending = advanced
    return owners


def _key_of(doc_id: str) -> str:
    return doc_id.split("/", 1)[1]


def _keys(ids: Sequence[str]) -> list[str]:
    return [_key_of(doc_id) for doc_id in ids]


class _LocationRepository(BaseArangoRepository[Location]):
    """Location view with a null-clearing update (Issue #714, P1).

    A stored ``Location.frost_exposed`` override (``true``/``false``) must be
    resettable to ``null`` ("inherit from the parent site") via an update. A
    *merging* update dumps with ``exclude_none=True`` and ArangoDB keeps nulls,
    so the explicit ``null`` never reaches the document and the stored value
    survives — the #714 defect.

    This view therefore selects the base class's full-replace mode: the model is
    dumped with ``exclude_none=False`` and ArangoDB is told ``keep_none=False``,
    so a null attribute is removed from the document and the Pydantic default
    reads back as ``None`` (= inherit).

    It used to hand-roll that write, which meant a ``Location`` — the entity
    every plant is placed in — reached ArangoDB without the base class's
    re-validation (#968 §2). Nothing is hand-rolled here any more: the semantics
    are a class attribute and the write is the inherited one, including the
    ``DocumentUpdateError`` → :class:`NotFoundError` mapping (error code 1202)
    and the ``created_at`` strip that stops a model without one erasing it.
    """

    _model_cls = Location
    _update_is_full_replace = True

    def update_leaving(
        self,
        key: str,
        location: Location,
        *,
        untouched: Collection[str],
        merged: dict[str, Any] | None,
    ) -> Location:
        """:meth:`update` without writing the ``untouched`` columns; ``merged`` is merged in (#2623)."""
        if self._verify_references_on_update:
            self._verify_changed_owned_references(key, location)
        return cast("Location", self._wrap(self._update_doc(key, location, untouched=untouched, merged=merged)))


class _SlotRepository(BaseArangoRepository[Slot]):
    """Slot view: a plain merge-mode repository with a write that leaves named columns alone (#2639)."""

    _model_cls = Slot

    def get_by_key(self, key: str) -> Slot | None:
        """The slot ``key``; a stored slot that fails :class:`Slot` validation raises a 409 (#2709).

        A read by key cannot leave the row out the way a display read does - that would answer 404 for a slot
        that exists - so it says what is wrong instead: :class:`StoredDocumentInvalidError` with the failing
        fields (never their values) and the raw document as ``stored``, which the ownership walk
        (``location_ownership.read_slot``) needs to answer a foreign tenant's row as absent before any 409.
        """
        doc = self._get_doc(key)
        return None if doc is None else model_or_conflict(Slot, doc, entity="Slot")

    def update_leaving(self, key: str, slot: Slot, *, untouched: Collection[str]) -> Slot:
        """:meth:`update` without writing the ``untouched`` columns (#2639, the slot sibling of #2623)."""
        if self._verify_references_on_update:
            self._verify_changed_owned_references(key, slot)
        return cast("Slot", self._wrap(self._update_doc(key, slot, untouched=untouched)))

    def set_occupied(self, key: str, occupied: bool) -> None:
        """Write ``currently_occupied`` (and ``updated_at``) alone — a field merge, no model round trip (#2727)."""
        self._update_doc_fields(key, {"currently_occupied": occupied})


class ArangoSiteRepository(BaseArangoRepository[Site], ISiteRepository):
    is_tenant_scoped = True
    _model_cls = Site

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.SITES)
        self._locations = _LocationRepository(db, col.LOCATIONS)
        self._slots = _SlotRepository(db, col.SLOTS)

    # ── Site CRUD ─────────────────────────────────────────────────────

    def get_all_sites(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> tuple[list[Site], int]:
        return super().get_all(offset, limit, tenant_key=tenant_key)

    def list_sites_window(self, offset: int = 0, limit: int = 50, *, tenant_key: str) -> list[Site]:
        """The page of :meth:`get_all_sites` without its count query (MT-035, #2131)."""
        self._require_tenant_key(tenant_key, "list_sites_window")
        return self.list_window(offset=offset, limit=limit, tenant_key=tenant_key)

    def find_site_docs_by_types(self, types: list[str]) -> list[dict]:
        """Return normalised site docs of the given ``type`` across all tenants.

        Yields already ``_from_doc``-normalised dicts (not ``Site`` models) so a
        cross-tenant batch consumer (e.g. the daily season task) can construct each
        model defensively — one schema-drift document must not abort the batch
        (REQ-047 AC-18). Keeps the AQL in the data-access layer (NFR-001).
        """
        cursor = self._db.aql.execute(
            "FOR s IN @@col FILTER s.type IN @types RETURN s",
            bind_vars={"@col": self._collection_name, "types": types},
        )
        return [self._from_doc(doc) for doc in cursor]

    def find_site_docs_by_keys(self, keys: list[str]) -> list[dict]:
        """Return normalised site docs for the given ``_key`` list across all tenants.

        Companion to :meth:`find_site_docs_by_types`: yields already
        ``_from_doc``-normalised dicts (not ``Site`` models) so the cross-tenant season
        task can union them with the type-based selection and construct each ``Site``
        defensively (one schema-drift document must not abort the batch, REQ-047 AC-18).
        An empty ``keys`` list short-circuits without a query.
        """
        if not keys:
            return []
        cursor = self._db.aql.execute(
            "FOR s IN @@col FILTER s._key IN @keys RETURN s",
            bind_vars={"@col": self._collection_name, "keys": keys},
        )
        return [self._from_doc(doc) for doc in cursor]

    def find_site_keys_with_frost_exposed_location(self) -> list[str]:
        """Return the distinct ``site_key``s that own ≥1 frost-exposed location.

        Selects only locations whose :attr:`Location.frost_exposed` override is
        explicitly ``true`` (Issue #706/#713) — never ``!= null`` — so a ``false``
        override on an indoor site does NOT pull that site into the season evaluation.
        Parametrised via ``bind_vars`` (no string interpolation); keeps the AQL in the
        data-access layer (NFR-001).
        """
        cursor = self._db.aql.execute(
            """
            FOR l IN @@col
                FILTER l.frost_exposed == true AND l.site_key != null AND l.site_key != ""
                RETURN DISTINCT l.site_key
            """,
            bind_vars={"@col": col.LOCATIONS},
        )
        return [key for key in cursor if key]

    def get_site_by_key(self, key: SiteKey) -> Site | None:
        return super().get_by_key(key)

    def get_site_or_raise(self, key: SiteKey) -> Site:
        return super().get_or_raise(key)

    def create_site(self, site: Site) -> Site:
        return super().create(site)

    def update_site(
        self,
        key: SiteKey,
        site: Site,
        *,
        write_soil_water_capacity_default: bool = False,
        cleared: Collection[str] = (),
        untouched: Collection[str] = (),
    ) -> Site:
        """Merge *site* into the stored one; the soil-water capacity default only when asked, then as given.

        The site view merges and drops a ``None`` (a body that does not know a field keeps it). The capacity default
        of REQ-037 v1.6 (F-29) must be clearable, so with ``write_soil_water_capacity_default`` it is written
        explicitly, ``None`` included: the service has decided its value. Without it the column is left out of the
        write (``untouched``), so the value the caller read is never written back over a parallel change.

        ``cleared`` names the fields to store as ``null`` (a frost date a member emptied, #3467): the merge above
        cannot express that.

        ``untouched`` names the fields left out of the write (the zone of an edit that does not change it, #3517): the
        value stored at write time stays, whatever *site* carries.
        """
        unknown = set(cleared) - set(Site.model_fields)
        if unknown:
            raise AttributeError(f"Site has no field {sorted(unknown)} to clear")
        written: dict[str, Any] = dict.fromkeys(cleared)
        if self._verify_references_on_update:
            self._verify_changed_owned_references(key, site)
        if not write_soil_water_capacity_default:
            doc = self._update_doc(key, site, untouched=(SOIL_WATER_CAPACITY_DEFAULT_FIELD, *untouched), merged=written)
            return cast("Site", self._wrap(doc))
        written[SOIL_WATER_CAPACITY_DEFAULT_FIELD] = site.soil_water_capacity_default_mm_per_dm
        return cast("Site", self._wrap(self._update_doc(key, site, untouched=untouched, merged=written)))

    def delete_site(self, key: SiteKey, *, tenant_key: str, user_key: str) -> SiteDeletion:
        """Remove the site and everything that exists only for it, in one stream transaction (#2513).

        Goes: the locations below the site (every location naming the site **and** the unsited ones of the
        ``contains`` tree below it — a bed re-homed to another site stays), their slots, the garden objects, the
        irrigation zones (unless stamped with another tenant), and the site's season state, forecasts, climate
        normals, weather-source config and irrigation demands — plus every graph edge on any of those vertices,
        derived from the graph definitions. Stays: ``care_events`` and the earlier ``garden_plan_audit`` rows (history,
        REQ-053 GP-FR-101 / §20.13 SR-011); their edges to a removed vertex are cut. Fields of other requirements'
        rows that name a removed key are left as they are. One audit row (``op="delete"``, ``entity="site"``)
        records the delete in the same transaction.

        Args:
            key: The site's document key.
            tenant_key: The caller's tenant. The site is read under it inside the transaction (MT-010, #2107), so a
                key of another tenant deletes nothing even when a caller skipped the service's ownership read.
            user_key: The account that deletes; stored on the audit row (pseudonymised on account erasure).

        Returns:
            The site was removed; :class:`SiteDeletion` names the underlay picture its plan held (read inside the
            transaction), which the caller discards after the commit (#2545). The attachment itself is not touched
            here.

        Raises:
            ValueError: ``tenant_key`` is empty.
            NotFoundError: The site does not exist (any more) in ``tenant_key`` when the transaction reads it.
            PlanError: ``site.has_active_plants`` (409) — a plant not yet removed stands on the site, one of its
                locations or one of their slots; nothing is written.
        """
        self._require_tenant_key(tenant_key, "delete_site")
        with stream_transaction(self._db, write=_SITE_DELETE_WRITE, read=_SITE_DELETE_READ, entity="site") as txn:
            scope = self._collect_site_delete_scope(txn, key, tenant_key)
            # Everything above only reads; everything below writes. A refusal of the whole delete belongs here, so
            # it holds against the transaction's snapshot and nothing has been written when it fires.
            self._refuse_active_plants(txn, key, scope)
            self._remove_site_scope(txn, scope)
            txn.check_budget()
            self._write_site_delete_audit(txn, key, scope, user_key)
            txn.collection(col.SITES).delete(key)
        return SiteDeletion(
            underlay_attachment_key=scope.underlay_attachment_key, location_photo_refs=scope.location_photo_refs
        )

    def _collect_site_delete_scope(self, txn: StreamTransaction, key: SiteKey, tenant_key: str) -> _SiteDeleteScope:
        rows = list(
            txn.aql.execute(
                _SITE_FOR_DELETE, bind_vars={"@sites": col.SITES, "site_key": key, "tenant_key": tenant_key}
            )
        )
        if not rows:
            raise NotFoundError("Site", key)
        location_ids = self._location_ids_of_site(txn, key)
        photo_refs: list[list[str] | None] = list(
            txn.aql.execute(
                "FOR l IN @@locations FILTER l._id IN @ids RETURN l.photo_refs",
                bind_vars={"@locations": col.LOCATIONS, "ids": location_ids},
            )
        )
        dependent_ids = {
            name: [
                str(doc_id)
                for doc_id in txn.aql.execute(
                    _DEPENDENTS_OF_SITE, bind_vars={"@col": name, "site_key": key, "tenant_key": tenant_key}
                )
            ]
            for name in _SITE_DEPENDENTS
        }
        return _SiteDeleteScope(
            site_id=f"{col.SITES}/{key}",
            tenant_key=tenant_key,
            name=str(rows[0]["name"] or ""),
            revision=int(rows[0]["revision"] or 0),
            location_ids=location_ids,
            slot_ids=self._slot_ids_of_locations(txn, location_ids),
            object_ids=self._object_ids_of_site(txn, key),
            dependent_ids=dependent_ids,
            underlay_attachment_key=rows[0].get("underlay_attachment_key"),
            location_photo_refs=tuple({str(ref): None for refs in photo_refs for ref in (refs or [])}),
        )

    @staticmethod
    def _refuse_active_plants(txn: StreamTransaction, key: SiteKey, scope: _SiteDeleteScope) -> None:
        """V-09 one level up (#2513): a site with a plant still standing on it is not deleted.

        A plant counts when ``removed_on`` is unset and it names the site, one of the removed locations or one of
        their slots — a plant written before v0100 carries no ``site_key``, so the location and slot match is not
        redundant. Read inside the transaction, so a plant placed after the service's read blocks the delete too.
        """
        active = next(
            iter(
                txn.aql.execute(
                    """
                    RETURN LENGTH(
                        FOR p IN @@plants
                            FILTER p.removed_on == null
                            FILTER p.site_key == @site_key
                                OR p.location_key IN @location_keys
                                OR p.slot_key IN @slot_keys
                            RETURN 1
                    )
                    """,
                    bind_vars={
                        "@plants": col.PLANT_INSTANCES,
                        "site_key": key,
                        "location_keys": _keys(scope.location_ids),
                        "slot_keys": _keys(scope.slot_ids),
                    },
                )
            )
        )
        if active:
            raise PlanError(
                "site.has_active_plants",
                "A site with active plants cannot be deleted.",
                status_code=409,
                active_plant_count=int(active),
            )

    @staticmethod
    def _location_ids_of_site(txn: StandardDatabase | StreamTransaction, key: SiteKey) -> list[str]:
        """The site's locations at every depth — **the** definition, read by the tree view and the delete (#2561).

        The location's ``site_key`` decides which site it belongs to (operator decision D1, #2561): every location
        naming the site is taken, at any depth, with or without a ``contains`` edge; a location naming another site
        never is, whatever edge still points at it. A nested location written before the field was copied down
        carries no ``site_key``; it is taken when the ``contains`` tree below the site or below one of its
        locations reaches it — the walk is :meth:`_contains_closure`, without a depth limit.
        """
        named = [
            str(doc_id)
            for doc_id in cast(
                "Cursor",
                txn.aql.execute(
                    "FOR l IN @@locations FILTER l.site_key == @site_key RETURN l._id",
                    bind_vars={"@locations": col.LOCATIONS, "site_key": key},
                ),
            )
        ]
        return ArangoSiteRepository._contains_closure(txn, f"{col.SITES}/{key}", named, site_key=key)

    @staticmethod
    def _contains_closure(
        txn: StandardDatabase | StreamTransaction, root_id: str, location_ids: Sequence[str], *, site_key: str
    ) -> list[str]:
        """*location_ids* plus every location the ``contains`` tree reaches below *root_id* or any of them.

        Walked level by level until no new location appears — no depth limit, and the seen set ends the walk on a
        cyclic edge too. *root_id* itself is returned only when it is one of *location_ids*.

        A location the walk reaches is taken only when its ``site_key`` is unset (``null``/``""``, a nested location
        written before the field was copied down) or *site_key*; the walk does not descend through any other — the
        field decides (D1, #2561). A bed re-homed before #2561 may still carry the ``contains`` edge from its old
        parent (``update_location`` moves the edge since); it is that other site's structure, and only the stale
        edge itself is cut with the removed parent (:func:`remove_edges`).
        """
        seen: dict[str, None] = {doc_id: None for doc_id in location_ids}
        frontier = [root_id, *seen]
        while frontier:
            children = [
                str(doc_id)
                for doc_id in cast(
                    "Cursor",
                    txn.aql.execute(
                        """
                    FOR e IN @@contains
                        FILTER e._from IN @parents AND IS_SAME_COLLECTION(@locations, e._to)
                        LET l = DOCUMENT(e._to)
                        FILTER l != null AND (l.site_key == null OR l.site_key == "" OR l.site_key == @site_key)
                        RETURN DISTINCT e._to
                    """,
                        bind_vars={
                            "@contains": col.CONTAINS,
                            "parents": frontier,
                            "locations": col.LOCATIONS,
                            "site_key": site_key,
                        },
                    ),
                )
            ]
            frontier = [doc_id for doc_id in children if doc_id not in seen]
            seen.update({doc_id: None for doc_id in frontier})
        return list(seen)

    @staticmethod
    def _slot_ids_of_locations(txn: StreamTransaction, location_ids: Sequence[str]) -> list[str]:
        """The slots of *location_ids*: by ``location_key`` ∪ by ``has_slot`` edge (either alone may be stale).

        A slot reached only by an edge counts when its ``location_key`` is unset (``null``/``""``); one naming another
        location — possibly of another tenant — is that location's slot, and only the stale edge is cut.
        """
        if not location_ids:
            return []
        rows = txn.aql.execute(
            """
            RETURN UNION_DISTINCT(
                (FOR s IN @@slots FILTER s.location_key IN @keys RETURN s._id),
                (FOR e IN @@has_slot FILTER e._from IN @ids AND IS_SAME_COLLECTION(@slots_name, e._to)
                    LET s = DOCUMENT(e._to)
                    FILTER s != null AND (s.location_key == null OR s.location_key == "")
                    RETURN e._to)
            )
            """,
            bind_vars={
                "@slots": col.SLOTS,
                "@has_slot": col.HAS_SLOT,
                "slots_name": col.SLOTS,
                "keys": _keys(location_ids),
                "ids": list(location_ids),
            },
        )
        return sorted(str(doc_id) for doc_id in next(iter(rows)))

    @staticmethod
    def _object_ids_of_site(txn: StreamTransaction, key: SiteKey) -> list[str]:
        """The site's garden objects: by ``site_key`` ∪ by ``has_garden_object`` edge (objects carry no tenant)."""
        rows = txn.aql.execute(
            """
            RETURN UNION_DISTINCT(
                (FOR o IN @@objects FILTER o.site_key == @site_key RETURN o._id),
                (FOR e IN @@has_object FILTER e._from == @site_id AND IS_SAME_COLLECTION(@objects_name, e._to)
                    RETURN e._to)
            )
            """,
            bind_vars={
                "@objects": col.GARDEN_OBJECTS,
                "@has_object": col.HAS_GARDEN_OBJECT,
                "objects_name": col.GARDEN_OBJECTS,
                "site_key": key,
                "site_id": f"{col.SITES}/{key}",
            },
        )
        return sorted(str(doc_id) for doc_id in next(iter(rows)))

    def _remove_site_scope(self, txn: StreamTransaction, scope: _SiteDeleteScope) -> None:
        """Cut every derived edge on the scope's vertices, then remove the rows (the site itself excepted)."""
        self._remove_locations(txn, scope.location_ids, slot_ids=scope.slot_ids)
        txn.check_budget()
        removals: tuple[tuple[str, list[str], tuple[tuple[str, EdgeEndpoint], ...]], ...] = (
            (col.GARDEN_OBJECTS, scope.object_ids, _OBJECT_EDGES),
            *((name, scope.dependent_ids[name], _DEPENDENT_EDGE_PAIRS[name]) for name in _SITE_DEPENDENTS),
        )
        for collection, ids, edges in removals:
            if not ids:
                continue
            for edge, field_name in edges:
                remove_edges(txn, edge, field_name, ids)
            self._remove_rows(txn, collection, ids)
        for edge, field_name in _SITE_EDGES:
            remove_edges(txn, edge, field_name, [scope.site_id])

    def _remove_locations(
        self, txn: StreamTransaction, location_ids: Sequence[str], *, slot_ids: Sequence[str] | None = None
    ) -> None:
        """Remove *location_ids*, their slots and every graph edge on either, inside *txn* (#2513).

        The edge sets are derived (:func:`edges_touching`), so ``care_event_at``, ``run_at_location``,
        ``placed_in`` and every relation registered later are cut with the vertex; the care events themselves
        stay. *txn* must declare :data:`_LOCATION_REMOVAL_WRITE` for writing. Callers pass the complete set —
        descendants included — this helper does not walk the tree.

        Args:
            txn: The open stream transaction.
            location_ids: Full document ids (``"locations/<key>"``) of the locations to remove.
            slot_ids: Their slots (:meth:`_slot_ids_of_locations`) when the caller already looked them up in *txn* —
                the site delete's scope holds them; ``None`` looks them up here.
        """
        if not location_ids:
            return
        if slot_ids is None:
            slot_ids = self._slot_ids_of_locations(txn, location_ids)
        if slot_ids:
            for edge, field_name in _SLOT_EDGES:
                remove_edges(txn, edge, field_name, slot_ids)
            self._remove_rows(txn, col.SLOTS, slot_ids)
        for edge, field_name in _LOCATION_EDGES:
            remove_edges(txn, edge, field_name, location_ids)
        self._remove_rows(txn, col.LOCATIONS, location_ids)
        self._detach_orphaned_children(txn, location_ids)

    @staticmethod
    def _detach_orphaned_children(txn: StreamTransaction, removed_ids: Sequence[str]) -> None:
        """A surviving location whose parent was just removed becomes a root of its own site (#2561).

        Only a location naming another site than the removed parent survives the removal (D1: its ``site_key``
        decides). Its ``contains`` edge from the parent went with the parent; its ``parent_location_key`` would
        dangle. It is unset, and the location hangs from its site as :meth:`create_location` writes a root.
        """
        txn.aql.execute(
            """
            FOR l IN @@locations
                FILTER l.parent_location_key IN @keys
                UPDATE l WITH {
                    parent_location_key: null, depth: 0, path: SUBSTITUTE(LOWER(l.name), " ", "_")
                } IN @@locations OPTIONS {keepNull: false}
                FILTER IS_STRING(l.site_key) AND l.site_key != ""
                INSERT {_from: CONCAT(@sites, l.site_key), _to: l._id, created_at: DATE_ISO8601(DATE_NOW())}
                    INTO @@contains
            """,
            bind_vars={
                "@locations": col.LOCATIONS,
                "@contains": col.CONTAINS,
                "keys": _keys(removed_ids),
                "sites": f"{col.SITES}/",
            },
        )

    @staticmethod
    def _remove_rows(txn: StreamTransaction, collection: str, ids: Sequence[str]) -> None:
        txn.aql.execute(
            "FOR d IN @@col FILTER d._id IN @ids REMOVE d IN @@col",
            bind_vars={"@col": collection, "ids": list(ids)},
        )

    @staticmethod
    def _write_site_delete_audit(txn: StreamTransaction, key: SiteKey, scope: _SiteDeleteScope, user_key: str) -> None:
        """The SR-011 row of the delete (REQ-053 §20.13): who removed which site, at the revision after the last."""
        # Typed as the pydantic base so `model_dump` resolves (the call-graph sweep's blind-spot ceiling).
        record: BaseModel = PlanAuditRecord(
            tenant_key=scope.tenant_key,
            site_key=key,
            revision=scope.revision + 1,
            user_key=user_key,
            op="delete",
            entity="site",
            key=key,
            summary=scope.name[:200],
            at=datetime.now(UTC),
        )
        doc: dict[str, Any] = record.model_dump(mode="json")
        txn.collection(col.GARDEN_PLAN_AUDIT).insert(doc)

    # ── Location CRUD ─────────────────────────────────────────────────

    def get_locations_by_site(self, site_key: SiteKey) -> list[Location]:
        """The site's top-level locations: no parent location, and the site's own by their ``site_key`` (D1, #2561).

        A root naming the site counts without a ``contains`` edge; a ``contains`` child of the site that names
        another site (a bed re-homed before ``update_location`` moved the edge) does not. An unsited legacy root
        counts when the site's ``contains`` edge reaches it.
        """
        cursor = self._db.aql.execute(
            """
            LET by_field = (
                FOR l IN @@locations
                    FILTER l.site_key == @site_key AND (l.parent_location_key == null OR l.parent_location_key == "")
                    RETURN l
            )
            LET by_edge = (
                FOR e IN @@contains
                    FILTER e._from == @site_id AND IS_SAME_COLLECTION(@locations_name, e._to)
                    LET l = DOCUMENT(e._to)
                    FILTER l != null AND (l.site_key == null OR l.site_key == "")
                    RETURN l
            )
            FOR l IN UNION_DISTINCT(by_field, by_edge)
                SORT l.name, l._key
                RETURN l
            """,
            bind_vars={
                "@locations": col.LOCATIONS,
                "@contains": col.CONTAINS,
                "locations_name": col.LOCATIONS,
                "site_key": site_key,
                "site_id": f"{col.SITES}/{site_key}",
            },
        )
        return [Location(**self._from_doc(doc)) for doc in cast("Cursor", cursor)]

    def get_location_by_key(self, key: LocationKey) -> Location | None:
        return self._locations.get_by_key(key)

    def stored_location_site(self, key: str) -> str | None:
        return self._locations.stored_field(key, "site_key")

    def get_locations_by_keys(self, keys: list[LocationKey]) -> list[Location]:
        if not keys:
            return []
        cursor = self._db.aql.execute(
            "FOR l IN @@locations FILTER l._key IN @keys SORT l._key RETURN l",
            bind_vars={"@locations": col.LOCATIONS, "keys": list(keys)},
        )
        return [Location(**self._from_doc(doc)) for doc in cast("Cursor", cursor)]

    def get_location_or_raise(self, key: LocationKey) -> Location:
        return self._locations.get_or_raise(key)

    def create_location(self, location: Location) -> Location:
        created = self._locations.create(location)
        parent_id = _contains_parent_id(location.site_key or "", location.parent_location_key or "")
        if parent_id is not None:
            self.create_edge(col.CONTAINS, parent_id, f"{col.LOCATIONS}/{created.key}")
        return created

    def update_location(
        self,
        key: LocationKey,
        location: Location,
        *,
        untouched: Collection[str],
        frost_risk: FrostRisk | None = None,
    ) -> Location:
        """Rewrite a location from *location*, leaving the ``untouched`` columns as they are stored (#2623).

        The ``untouched`` columns are validated with the model but not written, so a plan batch or a ``PATCH``
        that wrote them after the caller's read is not reverted. ``frost_risk`` is written as the one sub-path
        ``site_conditions.microclimate.frost_risk``, merged into the stored ``site_conditions`` (every sibling
        part stays; a location without ``site_conditions`` gets a value holding only that part). Every other
        column follows the full-replace mode of the location view (#714): a ``None`` removes the attribute.

        The location's ``contains`` edge moves with it (#2561, D1): when ``site_key`` or ``parent_location_key``
        changes, every ``contains`` edge into the location is replaced by the one :meth:`create_location` writes —
        from the new parent, or from the site for a root — in the same stream transaction as the document write.
        A re-homed bed used to keep the edge from its old site or parent, so the edge-based reads still showed it
        there while its ``site_key`` named the new site.

        Returns:
            The location as stored after the write — the untouched columns at their current values.
        """
        merged = (
            {"site_conditions": {"microclimate": {"frost_risk": frost_risk.value}}} if frost_risk is not None else None
        )
        location_id = f"{col.LOCATIONS}/{key}"
        with stream_transaction(self._db, write=_LOCATION_MOVE_WRITE, entity="location") as txn:
            stored = list(
                txn.aql.execute(
                    "LET l = DOCUMENT(@id) FILTER l != null RETURN [l.site_key || '', l.parent_location_key || '']",
                    bind_vars={"id": location_id},
                )
            )
            view = _LocationRepository(cast("StandardDatabase", txn), col.LOCATIONS)
            updated = view.update_leaving(key, location, untouched=untouched, merged=merged)
            moved_to = (location.site_key or "", location.parent_location_key or "")
            if stored and tuple(stored[0]) != moved_to:
                remove_edges(txn, col.CONTAINS, "_to", [location_id])
                parent_id = _contains_parent_id(*moved_to)
                if parent_id is not None:
                    txn.collection(col.CONTAINS).insert(
                        {"_from": parent_id, "_to": location_id, "created_at": datetime.now(UTC).isoformat()}
                    )
        return updated

    def delete_location(self, key: LocationKey) -> bool:
        """Remove the location, every location below it, their slots and every graph edge on any of them (#2513).

        One stream transaction over :data:`_LOCATION_REMOVAL_WRITE`. The descendants are the ``contains`` tree below
        the location; the edges are derived (:func:`edges_touching`), so ``care_event_at``, ``has_task``,
        ``run_at_location``, ``zone_covers``, ``placed_in`` and every relation registered later go with the vertex.
        The care events themselves stay (history, REQ-053 GP-FR-101). No refusal on standing plants here: the routed
        ``DELETE /locations/{key}`` refuses through the plan batch (V-09) before it gets this far.

        Args:
            key: The location's document key.

        Returns:
            ``True`` when the location was removed, ``False`` when it did not exist (nothing is written then).
        """
        location_id = f"{col.LOCATIONS}/{key}"
        with stream_transaction(self._db, write=_LOCATION_REMOVAL_WRITE, entity="location") as txn:
            rows = list(
                txn.aql.execute(
                    "LET l = DOCUMENT(@id) FILTER l != null RETURN l.site_key || ''", bind_vars={"id": location_id}
                )
            )
            if not rows:
                return False
            # A descendant goes only when it is unsited or names the same site as the bed (see _contains_closure).
            location_ids = self._contains_closure(txn, location_id, [location_id], site_key=str(rows[0]))
            self._remove_locations(txn, location_ids)
        return True

    def get_location_children(self, parent_key: LocationKey) -> list[Location]:
        parent_id = f"{col.LOCATIONS}/{parent_key}"
        results = self.get_edges(col.CONTAINS, parent_id, direction="outbound")
        return [
            Location(**self._from_doc(r["vertex"]))
            for r in results
            if r["vertex"]["_id"].startswith(f"{col.LOCATIONS}/")
        ]

    def get_location_tree(self, site_key: SiteKey, *, tenant_key: str) -> list[Location]:
        """A site's location hierarchy, **inside one tenant** (#927).

        Listed in #927 under "one line away": the endpoint resolves the site
        against the caller's tenant before asking, so a foreign ``site_key`` is
        already rejected today. The traversal itself named no tenant, though, so
        any new caller that skipped that check would walk another tenant's tree.

        **The predicate is on the site, not on the location — deliberately.** The
        obvious ``FILTER v.tenant_key == @tenant_key`` is wrong here and would not
        block foreign rows but *all* rows: ``Location.tenant_key`` defaults to
        ``""`` and no write path ever fills it. ``LocationCreate`` does not carry
        the field, ``create_location`` builds ``Location(**body.model_dump())``
        without it, and ``PUT /locations/{key}`` replaces the whole document — so
        it also wipes whatever the one-off ``v0004_backfill_tenant_key`` migration
        had put there. That is the documented design (see
        ``PlantInstanceService``: "Location documents are persisted with an empty
        tenant_key and are tenant-verified through their parent site"), and Issue
        #706 already lost a guard to the same assumption.

        Anchoring on the site instead is correct *and*
        cheaper: sites are stamped on every write path (both site routers, the
        onboarding service, the MCP ``CreateSite`` tool), and a location belongs
        to whatever tenant owns the site it hangs under — which is exactly how
        ``_verify_location_tenant`` in the locations router decides ownership.
        Same shape as ``ArangoTaskRepository.get_comments_for_task``, which takes
        a comment's tenant from its parent task.

        **Which locations (#2561).** The set is :meth:`_location_ids_of_site` — the
        one the site delete removes. The tree used to be a ``1..10 OUTBOUND contains``
        traversal of its own: a bed below depth 10 or one hanging only on its
        ``site_key`` was deleted with the site but never shown, and a bed re-homed to
        another site was shown under the old one through its stale edge. Ordered by
        ``depth``, ``name``, key.
        """
        self._require_tenant_key(tenant_key, "get_location_tree")
        owned = list(
            cast(
                "Cursor",
                self._db.aql.execute(
                    "FOR s IN @@sites FILTER s._key == @site_key AND s.tenant_key == @tenant_key RETURN 1",
                    bind_vars={"@sites": col.SITES, "site_key": site_key, "tenant_key": tenant_key},
                ),
            )
        )
        if not owned:
            return []
        location_ids = self._location_ids_of_site(self._db, site_key)
        if not location_ids:
            return []
        cursor = self._db.aql.execute(
            "FOR l IN DOCUMENT(@ids) FILTER l != null SORT l.depth, l.name, l._key RETURN l",
            bind_vars={"ids": location_ids},
        )
        return [Location(**self._from_doc(doc)) for doc in cast("Cursor", cursor)]

    # ── Slot CRUD ─────────────────────────────────────────────────────

    def get_slots_by_location(self, location_key: LocationKey) -> list[Slot]:
        location_id = f"{col.LOCATIONS}/{location_key}"
        results = self.get_edges(col.HAS_SLOT, location_id, direction="outbound")
        return [model_or_conflict(Slot, self._from_doc(r["vertex"]), entity="Slot") for r in results]

    def get_slot_by_key(self, key: SlotKey) -> Slot | None:
        return self._slots.get_by_key(key)

    def get_slot_refs(self, slot_keys: Sequence[SlotKey], *, tenant_key: str) -> dict[str, dict[str, str]]:
        """``slot_key`` → its ``{slot_id, location_key}`` for a page of plants, in one query (#3015).

        The plant list read ``GET /slots/{key}`` once per slotted plant to label its rows. A slot carries no
        ``tenant_key`` (#2107), so the tenant predicate sits on the site of the slot's location - the walk of
        ``location_ownership.resolve_owned_slot``, which that route answers with. A slot of another tenant, a
        slot without a location and a location without a site are left out, as that route answers them 404.
        So is a stored slot without a usable ``slot_id`` (that route answers it 409): one unreadable slot
        costs its row the label, not the tenant the page.
        """
        self._require_tenant_key(tenant_key, "get_slot_refs")
        # A key is one path segment. ``DOCUMENT`` also resolves a full document id, so ``slots/<key>`` handed in
        # as a key, or stored where a key belongs, would reach a document under a name the caller did not use.
        keys = sorted({key for key in slot_keys if key and "/" not in key})
        if not keys:
            return {}
        query = """
        FOR slot IN DOCUMENT(@slot_ids)
          FILTER slot != null AND IS_STRING(slot.slot_id) AND slot.slot_id != ""
          FILTER IS_STRING(slot.location_key) AND slot.location_key != ""
          LET location = DOCUMENT(@locations, slot.location_key)
          FILTER location != null AND location._key == slot.location_key
          FILTER IS_STRING(location.site_key) AND location.site_key != ""
          LET site = DOCUMENT(@sites, location.site_key)
          FILTER site != null AND site._key == location.site_key AND site.tenant_key == @tenant_key
          RETURN {key: slot._key, slot_id: slot.slot_id, location_key: slot.location_key}
        """
        bind_vars: dict[str, Any] = {
            "slot_ids": [f"{col.SLOTS}/{key}" for key in keys],
            "locations": col.LOCATIONS,
            "sites": col.SITES,
            "tenant_key": tenant_key,
        }
        cursor = cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars))
        return {row["key"]: {"slot_id": row["slot_id"], "location_key": row["location_key"]} for row in cursor}

    def create_slot(self, slot: Slot) -> Slot:
        created = self._slots.create(slot)
        if slot.location_key:
            location_id = f"{col.LOCATIONS}/{slot.location_key}"
            slot_id = f"{col.SLOTS}/{created.key}"
            self.create_edge(col.HAS_SLOT, location_id, slot_id)
        return created

    def update_slot(self, key: SlotKey, slot: Slot, *, untouched: Collection[str] = ()) -> Slot:
        """Rewrite a slot and keep its ``has_slot`` edge on ``slot.location_key`` (#1878).

        The ``untouched`` columns are validated with the model but not written (#2639): they keep the value
        stored at write time, so a ``PATCH /slots`` or an occupation write that landed after the caller's read
        is not reverted, and an object column such as ``geometry`` is not merged into a newer one. The return
        value is the slot as stored after the write — the untouched columns at their current values.

        The field and the edge are two spellings of the same fact — the field is
        read by the ownership anchor (``resolve_owned_slot``), the edge by
        ``get_slots_by_location`` — and this method used to write only the field,
        so a re-parented slot was listed under its old location and owned through
        its new one. The edge is re-pointed whenever the stored one does not
        already hang off the new location; an unchanged location writes nothing.

        The edge is **never** moved across a tenant boundary. A caller may hand
        back the slot it read, whose field on a pre-#1871 row may point into
        another tenant; following it would re-parent the owner's slot into the
        stranger's location. Such a row is left as it is for the v0067 migration
        to count. (The occupation writers no longer come through here; they write
        the flag alone through :meth:`set_slot_occupied`, #2727.)
        """
        updated = self._slots.update_leaving(key, slot, untouched=untouched)
        if updated.location_key:
            self._point_has_slot_at(key, updated.location_key)
        return updated

    def set_slot_occupied(self, key: SlotKey, occupied: bool) -> None:
        """Write only ``currently_occupied``; the ``has_slot`` edge is not touched — the location does not change."""
        self._slots.set_occupied(key, occupied)

    def _location_tenant(self, location_key: str) -> str | None:
        """The tenant of the site a location hangs off, ``None`` when the location or its site is missing."""
        rows = list(
            self._db.aql.execute(
                "LET l = DOCUMENT(CONCAT(@locations, @key)) "
                "LET s = (l == null OR l.site_key == null) ? null : DOCUMENT(CONCAT(@sites, l.site_key)) "
                "RETURN s == null ? null : (s.tenant_key == null ? '' : s.tenant_key)",
                bind_vars={"locations": f"{col.LOCATIONS}/", "sites": f"{col.SITES}/", "key": location_key},
            )
        )
        return rows[0] if rows else None

    def _point_has_slot_at(self, key: SlotKey, location_key: LocationKey) -> None:
        slot_id = f"{col.SLOTS}/{key}"
        location_id = f"{col.LOCATIONS}/{location_key}"
        current = list(
            self._db.aql.execute(
                "FOR e IN @@edges FILTER e._to == @slot_id RETURN e",
                bind_vars={"@edges": col.HAS_SLOT, "slot_id": slot_id},
            )
        )
        if len(current) == 1 and current[0]["_from"] == location_id:
            return
        if current:
            target_tenant = self._location_tenant(location_key)
            if target_tenant is None or any(
                self._location_tenant(edge["_from"].split("/", 1)[1]) != target_tenant for edge in current
            ):
                return
        # Ensure the target edge first, then drop the others: a concurrent reader
        # never finds the slot without a parent, and a lost race leaves a duplicate
        # the next update (or v0067's count) sees rather than an orphan.
        self._db.aql.execute(
            "UPSERT {_from: @loc, _to: @slot} INSERT {_from: @loc, _to: @slot, created_at: @now} UPDATE {} IN @@edges",
            bind_vars={"loc": location_id, "slot": slot_id, "now": self._now(), "@edges": col.HAS_SLOT},
        )
        self._db.aql.execute(
            "FOR e IN @@edges FILTER e._to == @slot AND e._from != @loc REMOVE e IN @@edges",
            bind_vars={"loc": location_id, "slot": slot_id, "@edges": col.HAS_SLOT},
        )

    def delete_slot(self, key: SlotKey) -> bool:
        return self._delete_slot_internal(key)

    def _delete_slot_internal(self, key: SlotKey) -> bool:
        """Remove the slot and every graph edge on it, in one stream transaction (#2560).

        The edge set is derived (:data:`_SLOT_EDGES`, :func:`edges_touching`), as on the location delete: the old
        hand list cut ``has_slot``, ``adjacent_to`` and ``filled_with`` and left ``placed_in``, ``log_slot``,
        ``run_planned_at`` and ``system_has_growbed`` dangling on a slot that was gone. Both ends of a
        self-referencing edge (``adjacent_to``, written in both directions) are in the derived set.

        Returns:
            ``True`` when the slot was removed, ``False`` when it did not exist (nothing is written then).
        """
        slot_id = f"{col.SLOTS}/{key}"
        with stream_transaction(self._db, write=_SLOT_REMOVAL_WRITE, entity="slot") as txn:
            if not list(txn.aql.execute("LET s = DOCUMENT(@id) FILTER s != null RETURN 1", bind_vars={"id": slot_id})):
                return False
            for edge, field_name in _SLOT_EDGES:
                remove_edges(txn, edge, field_name, [slot_id])
            self._remove_rows(txn, col.SLOTS, [slot_id])
        return True

    def get_slot_for_plant(self, plant_key: PlantInstanceKey, *, tenant_key: str) -> Slot | None:
        """The slot a plant is placed in, **inside one tenant** (#927).

        Listed in #927 under "one line away". The traversal starts at a
        caller-supplied plant key and named no tenant; both current callers sit in
        the watering service, which reaches this with a plant of the caller's own
        tenant. The predicate now belongs to the query instead of to that habit.

        **The predicate is on the plant, not on the slot — deliberately.**
        ``Slot.tenant_key`` has the same problem as ``Location.tenant_key``: it
        defaults to ``""``, ``SlotCreate`` does not carry it, ``create_slot``
        builds ``Slot(**body.model_dump())`` without it and ``PUT /slots/{key}``
        replaces the whole document. ``FILTER slot.tenant_key == @tenant_key``
        would therefore answer ``None`` for *every* slot rather than only for
        foreign ones — and both callers swallow a ``None`` silently:
        ``WateringService.create_event`` would lose the irrigation-dependent
        warnings of ``WateringEngine.validate_and_warn``, and
        ``_latest_soil_moisture_percent`` would never fire the REQ-005 sensor
        override on the volume recommendation again. A slot is tenant-resolved
        through its location's site, exactly as ``_verify_slot_tenant`` in the
        slots router resolves it.

        The plant is the anchor the application does maintain: the plant router's
        create, the onboarding service and the pup spawn in
        ``PlantInstanceService`` all stamp ``PlantInstance.tenant_key``, and the
        plant is where the caller's request starts anyway.

        One write path used not to stamp it: ``PlantingRunService.create_plants``
        built its batch ``PlantInstance``s without a ``tenant_key`` although
        ``run.tenant_key`` was right there. That was noted here as a pre-existing
        defect of the same family and is fixed under #951, with migration
        ``v0034`` binding the instances already written to their run's tenant.
        The predicate never depended on it — such a plant was already invisible to
        ``list_plants``/``get_plant`` and every other tenant-scoped read, so
        anchoring on it was no stricter than the rest of the application.

        The slot is the one the plant's own ``slot_key`` names, looked up directly and not through ``placed_in``:
        that edge stays on a slot the plant left, and a plant moved before #2948 has none to its current slot
        (#2774).
        """
        self._require_tenant_key(tenant_key, "get_slot_for_plant")
        query = """
        LET plant = DOCUMENT(@plant_id)
        FILTER plant != null AND plant.tenant_key == @tenant_key AND plant.slot_key != null
        LET slot = DOCUMENT(@slots, plant.slot_key)
        FILTER slot != null
        RETURN slot
        """
        plant_id = f"{col.PLANT_INSTANCES}/{plant_key}"
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "slots": col.SLOTS,
                "plant_id": plant_id,
                "tenant_key": tenant_key,
            },
        )
        doc = next(cursor, None)
        if doc is None:
            return None
        return model_or_conflict(Slot, self._from_doc(doc), entity="Slot")
