from collections.abc import Callable, Collection
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from pydantic import BaseModel

from app.common.datetimes import now_utc, replace_year, today_utc
from app.common.enums import TaskStatus, TerminationType
from app.common.types import PlantID, SlotKey
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository, FilterTriple
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.graph_edges import edges_touching, remove_edges
from app.data_access.arango.plant_identity_lifecycle import PROFILE_WRITE, archive_profiles_of, delete_profile_of
from app.data_access.arango.tenant_scope import readable_or_null
from app.data_access.arango.transactions import lock_timeout_as_conflict, stream_transaction
from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.models.plant_instance import PHASE_FIELDS, PlantInstance
from app.domain.models.species_names import CANONICAL_NAME_LANGUAGE, localized_vernacular_name

#: The stored species a plant names, when its tenant may read it (own, global or granted), else ``null``.
_READABLE_STORED_SPECIES = readable_or_null(doc_var="stored_species")

#: The stored cultivar a row names, when its tenant may read it (own, global or granted), else ``null``. The row is
#: the tenant's, the key on it is not proof of read access: a row written before the reference was verified (#948) may
#: name another tenant's private cultivar (#3254).
_READABLE_STORED_CULTIVAR = readable_or_null(doc_var="stored_cultivar")


#: Every named-graph edge that can end at a plant — derived, so a relation registered later goes with the plant (#2560).
_PLANT_EDGES = edges_touching(col.PLANT_INSTANCES)
_PLANT_DELETE_WRITE: tuple[str, ...] = tuple(
    dict.fromkeys(
        (col.PLANT_INSTANCES, col.PLANT_EVENTS, *PROFILE_WRITE, col.USER_PREFERENCES, *(e for e, _ in _PLANT_EDGES))
    )
)

#: Nobody can be pointed to the profile of a plant that is gone (REQ-055 PS-UX-014). One row for each account.
_FORGET_DISMISSED_HINTS = """
FOR p IN @@preferences
  FILTER HAS(p.profile_nudges_dismissed || {}, @key)
  UPDATE p WITH {profile_nudges_dismissed: {[@key]: null}} IN @@preferences OPTIONS {keepNull: false}
"""


class ArangoPlantInstanceRepository(BaseArangoRepository[PlantInstance], IPlantInstanceRepository):
    is_tenant_scoped = True
    _model_cls = PlantInstance
    #: A PUT must be able to *clear* a nullable field: ``location_key``/``slot_key``
    #: set to ``null`` means "not placed anywhere", and a merging update would keep
    #: the stale placement. See
    #: :attr:`BaseArangoRepository._update_is_full_replace`.
    _update_is_full_replace = True

    #: ``cultivar_key`` is caller-supplied — it arrives in the ``POST``/``PUT
    #: /t/{slug}/plant-instances`` body — and since #1090 a ``Cultivar`` can belong
    #: to a tenant. Declaring it here, rather than checking it by hand in
    #: ``create_plant``, makes the #948 mechanism verify it before every write:
    #: another tenant's cultivar answers 404, a global one — which is what the whole
    #: legacy catalogue still is after ``v0038`` — stays bindable. This is the last
    #: route by which a foreign cultivar key can enter a tenant's data, and it
    #: matters because the key is dereferenced in *system* context downstream (print
    #: labels, care reminders, watering, the calendar's ``DOCUMENT()`` join), which
    #: would carry the foreign cultivar's name and traits back out through the
    #: referencing tenant's own views.
    _owned_reference_fields = {"cultivar_key": col.CULTIVARS}

    #: …and a ``PUT`` re-points that reference, which ``create``'s guard never sees.
    #: See :meth:`BaseArangoRepository._verify_changed_owned_references`.
    _verify_references_on_update = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.PLANT_INSTANCES)

    def _resolve_phase_name(self, doc: dict) -> dict:
        """Strip legacy current_phase string; the key is the single source of truth."""
        doc.pop("current_phase", None)
        return doc

    # ── Basic CRUD ────────────────────────────────────────────────────

    def list_window_at_location(
        self,
        *,
        tenant_key: str,
        location_key: str,
        offset: int = 0,
        limit: int = 50,
        after: str | None = None,
    ) -> list[PlantInstance]:
        """One ``_key``-ordered page of the tenant's plants at ``location_key`` (#3015).

        The tenant predicate sits on the plant itself (a location carries no ``tenant_key``), so a location key of
        another tenant lists nothing rather than that tenant's plants.
        """
        self._require_tenant_key(tenant_key, "list_window_at_location")
        filters: list[FilterTriple] = [("tenant_key", "==", tenant_key), ("location_key", "==", location_key)]
        if after is not None:
            filters.append(("_key", ">", after))
        return self.get_page_window(offset=offset, limit=limit, filters=filters)

    def get_by_instance_id(self, instance_id: str, *, tenant_key: str) -> PlantInstance | None:
        """Look up a plant by its ``instance_id`` within ``tenant_key``.

        ``instance_id`` is unique per tenant since #2065 (``(tenant_key,
        instance_id)``): two tenants may hold the same id, so the tenant filter is
        what makes the answer unique. An empty ``tenant_key`` matches only rows whose
        tenant is empty, never another tenant's row.
        """
        return self.find_one_by_field("instance_id", instance_id, extra_filters=[("tenant_key", "==", tenant_key)])

    def create(self, plant: PlantInstance) -> PlantInstance:
        created = super().create(plant)
        if plant.slot_key:
            plant_id = f"{col.PLANT_INSTANCES}/{created.key}"
            slot_id = f"{col.SLOTS}/{plant.slot_key}"
            self.create_edge(col.PLACED_IN, plant_id, slot_id)
        return created

    def verify_references(self, plant: PlantInstance) -> None:
        """The owned-reference check :meth:`create` runs before its write, alone (MCP dry run, #2719)."""
        self._verify_owned_references(plant)

    def write_fields(self, key: PlantID, plant: PlantInstance, fields: Collection[str]) -> PlantInstance:
        """See the interface. The model is validated as a whole (#968); a field set to ``None`` is removed.

        A plant that stood on a slot has a ``placed_in`` edge to it, whichever write put it there: crop-rotation
        history (``get_history_by_slot``) reads the edge, and only ``create`` wrote one - a plant *moved* onto a
        slot (``PUT``/``PATCH``/MCP, a run relocation) was missing from that slot's history. The edge to a slot it
        left stays: it is that slot's history. Where a plant stands *now* is its own ``slot_key``, which the
        occupancy reads select by (``get_active_by_slot``, #2774).
        """
        if phase := sorted(set(PHASE_FIELDS).intersection(fields)):
            raise ValueError(f"{', '.join(phase)} of a plant are written with write_phase")
        if not self._owned_reference_fields.keys().isdisjoint(fields):
            self._verify_changed_owned_references(key, plant)
        updated = self._write_only(key, plant, fields)
        if plant.slot_key and "slot_key" in fields:
            self.create_edge_if_absent(col.PLACED_IN, f"{col.PLANT_INSTANCES}/{key}", f"{col.SLOTS}/{plant.slot_key}")
        return updated

    def write_phase(self, key: PlantID, plant: PlantInstance) -> PlantInstance:
        return self._write_only(key, plant, PHASE_FIELDS)

    def _write_only(self, key: PlantID, plant: PlantInstance, fields: Collection[str]) -> PlantInstance:
        if unknown := sorted(set(fields).difference(PlantInstance.model_fields)):
            raise ValueError(f"PlantInstance has no field {', '.join(unknown)}")
        untouched = PlantInstance.model_fields.keys() - set(fields)
        return cast(PlantInstance, self._wrap(self._update_doc(key, plant, untouched=untouched)))

    def _update_doc(
        self,
        key: str,
        model: BaseModel,
        *,
        untouched: Collection[str] = (),
        merged: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """As inherited; a write that takes the plant out of the garden archives its profile with it."""

        def write(repo: BaseArangoRepository[PlantInstance]) -> dict[str, Any]:
            return BaseArangoRepository._update_doc(repo, key, model, untouched=untouched, merged=merged)

        leaves = "removed_on" not in untouched and getattr(model, "removed_on", None) is not None
        return self._with_profile(key, write) if leaves else write(self)

    def _update_doc_fields(self, key: str, fields: dict[str, Any]) -> dict[str, Any]:
        """See :meth:`_update_doc`."""

        def write(repo: BaseArangoRepository[PlantInstance]) -> dict[str, Any]:
            return BaseArangoRepository._update_doc_fields(repo, key, fields)

        return self._with_profile(key, write) if fields.get("removed_on") is not None else write(self)

    def _with_profile(
        self, key: PlantID, write: Callable[[BaseArangoRepository[PlantInstance]], dict[str, Any]]
    ) -> dict[str, Any]:
        """Run ``write`` and archive the plant's profile, both or neither (REQ-055 PS-PI-015)."""
        with (
            lock_timeout_as_conflict("plant_instance"),
            # ``species``: the same write may name another one (species_use.holding_species).
            stream_transaction(
                self._db, write=(col.PLANT_INSTANCES, col.SPECIES, *PROFILE_WRITE), entity="plant_instance"
            ) as txn,
        ):
            written = write(ArangoPlantInstanceRepository(cast(StandardDatabase, txn)))
            archive_profiles_of(txn, [key], now=now_utc())
        return written

    def increment_chill_days(self, key: PlantID) -> int | None:
        """One AQL statement: the liveness check and the increment cannot be interleaved (#1970)."""
        query = (
            "FOR doc IN @@collection FILTER doc._key == @key AND doc.removed_on == null "
            "UPDATE doc WITH {chill_days_accumulated: (doc.chill_days_accumulated || 0) + 1, updated_at: @now} "
            "IN @@collection RETURN NEW.chill_days_accumulated"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={"@collection": col.PLANT_INSTANCES, "key": key, "now": self._now()},
        )
        return next(iter(cursor), None)

    def delete(self, key: PlantID) -> bool:
        """Remove the plant and every graph edge on it, in one stream transaction (#2560).

        The edge set is derived (:data:`_PLANT_EDGES`, :func:`edges_touching`). The hand list it replaces cut
        ``placed_in``, ``phase_history_edge``, ``current_phase`` and ``descended_from`` and left the other relations
        of the graph (``run_contains``, ``care_event_for``, ``watered_plant``, ``has_task`` …) on a plant that was
        gone. ``descended_from`` (REQ-017 / D10 lineage) is in the set on both ends: a plant can be the child or the
        mother, and an orphaned inbound edge would keep ``has_clonal_pup(mother)`` true and block a re-spawn.

        Returns:
            ``True`` when the plant was removed, ``False`` when it did not exist (nothing is written then).
        """
        plant_id = f"{col.PLANT_INSTANCES}/{key}"
        with (
            lock_timeout_as_conflict("plant_instance"),
            stream_transaction(self._db, write=_PLANT_DELETE_WRITE, entity="plant_instance") as txn,
        ):
            if not list(txn.aql.execute("LET p = DOCUMENT(@id) FILTER p != null RETURN 1", bind_vars={"id": plant_id})):
                return False
            for edge, field_name in _PLANT_EDGES:
                remove_edges(txn, edge, field_name, [plant_id])
            # The event index names the plant by key, not by an edge (REQ-055 PS-EVT-016).
            txn.aql.execute(
                "FOR e IN @@events FILTER e.plant_instance_key == @key REMOVE e IN @@events",
                bind_vars={"@events": col.PLANT_EVENTS, "key": key},
            )
            delete_profile_of(txn, key, now=now_utc())
            txn.aql.execute(_FORGET_DISMISSED_HINTS, bind_vars={"@preferences": col.USER_PREFERENCES, "key": key})
            txn.collection(col.PLANT_INSTANCES).delete(key)
        return True

    # ── Slot-based queries ────────────────────────────────────────────

    def get_active_by_slot(self, slot_key: SlotKey, *, tenant_key: str) -> list[PlantInstance]:
        """Plants currently occupying a slot, **inside one tenant** (#927).

        Listed in #927 under "one line away". The traversal starts at a
        caller-supplied slot key and named no tenant; the companion-planting
        engine reads it to decide whether a neighbouring plant conflicts, so an
        unscoped answer would describe another tenant's bed in a warning message.

        "Currently" means the plant's own ``slot_key`` names the slot, so the plants are selected by it and not
        through ``placed_in``: that edge stays on a slot a plant left (it is the slot's crop-rotation history,
        :meth:`get_history_by_slot`), and a plant moved before #2948 has none to its current slot (#2774).
        """
        self._require_tenant_key(tenant_key, "get_active_by_slot")
        query = """
        FOR v IN @@plants
          FILTER v.slot_key == @slot_key
          FILTER v.tenant_key == @tenant_key
          FILTER v.removed_on == null
          RETURN v
        """
        bind_vars = {
            "@plants": col.PLANT_INSTANCES,
            "slot_key": slot_key,
            "tenant_key": tenant_key,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [PlantInstance(**self._resolve_phase_name(self._from_doc(doc))) for doc in cursor]

    def get_history_by_slot(self, slot_key: SlotKey, years: int = 3, *, tenant_key: str) -> list[PlantInstance]:
        """Past plantings of a slot within ``years``, **inside one tenant** (#927).

        Tenant-scoped like :meth:`get_active_by_slot`, but read through the
        ``placed_in`` edges, not ``slot_key``: this is the crop-rotation history,
        which says which botanical families were grown in that bed, including plants
        that have since moved on.
        """
        self._require_tenant_key(tenant_key, "get_history_by_slot")
        # ``planted_on`` is a ``date`` stored as ``YYYY-MM-DD``: bind the cutoff as a
        # date too. A datetime string (``…T00:00:00+00:00``) collates *after* the
        # bare date of the same day, which dropped a planting made on the cutoff
        # day from the rotation history (#1799).
        today = today_utc()
        cutoff_iso = replace_year(today, today.year - years).isoformat()
        query = """
        FOR v, e IN 1..1 INBOUND @slot_id GRAPH 'kamerplanter_graph'
          OPTIONS {edgeCollections: [@edge_col]}
          FILTER v.planted_on >= @cutoff
          FILTER v.tenant_key == @tenant_key
          SORT v.planted_on DESC
          RETURN v
        """
        bind_vars = {
            "slot_id": f"{col.SLOTS}/{slot_key}",
            "edge_col": col.PLACED_IN,
            "cutoff": cutoff_iso,
            "tenant_key": tenant_key,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [PlantInstance(**self._resolve_phase_name(self._from_doc(doc))) for doc in cursor]

    # ── Genetic lineage (REQ-017 / REQ-003 D10) ───────────────────────

    def create_descended_from_edge(self, child_key: PlantID, mother_key: PlantID) -> None:
        """Link a clonal pup back to its mother: child (descendant) → mother (ancestor)."""
        child_id = f"{col.PLANT_INSTANCES}/{child_key}"
        mother_id = f"{col.PLANT_INSTANCES}/{mother_key}"
        self.create_edge(col.DESCENDED_FROM, child_id, mother_id, {"relationship": "clone"})

    def has_clonal_pup(self, mother_key: PlantID) -> bool:
        """Whether the clonal-pup spawn already gave ``mother_key`` a linked pup (D10 idempotency guard).

        The mother may have other descendants: a cutting recorded by hand is linked too (#3468) and must not keep her
        pup from being spawned. The spawn's own edge names no propagation event; where a recorded event made the edge
        to the pup, the pup's ``mother_key`` - which only the spawn writes - still tells.
        """
        query = """
        FOR v, e IN 1..1 INBOUND @mother_id GRAPH 'kamerplanter_graph'
          OPTIONS {edgeCollections: [@edge_col]}
          FILTER e.propagation_event_key == null OR v.mother_key == @mother_key
          LIMIT 1
          RETURN 1
        """
        bind_vars = {
            "mother_id": f"{col.PLANT_INSTANCES}/{mother_key}",
            "mother_key": mother_key,
            "edge_col": col.DESCENDED_FROM,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return next(cursor, None) is not None

    def resolve_phase_name(self, phase_key: str) -> str:
        """The phase name behind a sequence-entry key or a growth-phase key; empty when unknown (#3433)."""
        if not phase_key:
            return ""
        entry = get_document(self._db.collection(col.PHASE_SEQUENCE_ENTRIES), phase_key)
        if entry:
            definition = get_document(self._db.collection(col.PHASE_DEFINITIONS), entry["phase_definition_key"])
            return definition.get("name", "") if definition else ""
        doc = get_document(self._db.collection(col.GROWTH_PHASES), phase_key)
        return doc.get("name", "") if doc else ""

    # ── Survival / failure-cause analytics (REQ-003 G1) ───────────────

    def get_survival_stats(self, tenant_key: str) -> dict[str, Any]:
        """Aggregate the tenant's plant instances for survival analytics.

        A single AQL statement computes the totals and the three COLLECT
        breakdowns. Every sub-query filters on ``p.tenant_key == @tenant_key``,
        and the collection name is bound via ``@@col`` (never interpolated), so
        the query is both injection-safe and strictly tenant-scoped (SEC-B4).
        The empty ``tenant_key`` sentinel is rejected up-front to avoid an
        unscoped cross-tenant read.
        """
        if not tenant_key:
            raise ValueError(
                f"Collection '{self._collection_name}' is tenant-scoped: "
                "get_survival_stats requires a non-empty tenant_key (SEC-B4)."
            )
        query = """
        LET rows = (
          FOR p IN @@col
            FILTER p.tenant_key == @tenant_key
            RETURN {
              termination_type: p.termination_type,
              termination_cause: p.termination_cause,
              phase_key: p.current_phase_key,
              removed_on: p.removed_on
            }
        )
        LET total = LENGTH(rows)
        LET terminated = LENGTH(FOR r IN rows FILTER r.removed_on != null RETURN 1)
        LET died = LENGTH(FOR r IN rows FILTER r.termination_type == @died RETURN 1)
        LET by_type = (
          FOR r IN rows
            FILTER r.termination_type != null
            COLLECT value = r.termination_type WITH COUNT INTO count
            RETURN {value, count}
        )
        LET by_cause = (
          FOR r IN rows
            FILTER r.termination_type == @died AND r.termination_cause != null
            COLLECT value = r.termination_cause WITH COUNT INTO count
            RETURN {value, count}
        )
        LET by_phase = (
          FOR r IN rows
            FILTER r.termination_type == @died
            COLLECT value = r.phase_key WITH COUNT INTO count
            RETURN {value, count}
        )
        RETURN {total, terminated, died, by_type, by_cause, by_phase}
        """
        bind_vars = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "died": TerminationType.DIED.value,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return next(cursor, {})

    # ── Phase-definition detail lists (FIX-01 R1/R8) ──────────────────

    def list_active_in_phase_definition(self, tenant_key: str, phase_definition_key: str) -> list[dict[str, Any]]:
        """Return the tenant's *active* instances currently in a phase definition (FIX-01 R1/R8).

        The phase indirection (A1) is resolved inside a single AQL statement: a
        plant's ``current_phase_key`` points at a ``PhaseSequenceEntry`` (the
        preferred path) or — for legacy data — at a ``GrowthPhase``. There is no
        ``phase_definition_key`` on ``GrowthPhase``, so the only stable legacy
        bridge is the shared canonical phase ``name`` (``GrowthPhase.name ==
        PhaseDefinition.name``); it is applied best-effort alongside the entry
        keys. "Active" mirrors the codebase-wide alive marker ``removed_on ==
        null`` (A2), consistent with ``count_active_for_tenant`` / survival stats.

        Security (SEC-001 / SEC-B4): every plant row is filtered on
        ``p.tenant_key == @tenant_key`` and the empty-tenant sentinel is rejected
        up-front, so the list can never span tenants; the denormalised location /
        slot labels are additionally gated on the *same* tenant so a cross-tenant
        foreign reference can never leak a name. All collection names travel as
        binds (``@@col`` / ``DOCUMENT(@…_col, …)``), never interpolated.
        """
        self._require_tenant_key(tenant_key, "list_active_in_phase_definition")
        query = (
            """
        LET defn = DOCUMENT(@defn_col, @phase_definition_key)
        LET seq_entry_keys = (
          FOR e IN @@entry_col
            FILTER e.phase_definition_key == @phase_definition_key
            RETURN e._key
        )
        LET legacy_phase_keys = defn == null ? [] : (
          FOR gp IN @@growth_phase_col
            FILTER gp.name == defn.name
            RETURN gp._key
        )
        LET phase_keys = APPEND(seq_entry_keys, legacy_phase_keys)
        FOR p IN @@col
          FILTER p.tenant_key == @tenant_key
            AND p.removed_on == null
            AND p.current_phase_key != null
            AND p.current_phase_key IN phase_keys
          SORT DATE_TIMESTAMP(p.current_phase_started_at) DESC, p._key ASC
          // A plant written before its species reference was verified may name a species its tenant
          // cannot read (#2082): the names are joined only for a readable one (own, global or granted).
          LET stored_species = p.species_key != null ? DOCUMENT(@species_col, p.species_key) : null
          LET species = """
            + _READABLE_STORED_SPECIES
            + """
          LET location = p.location_key != null ? DOCUMENT(@location_col, p.location_key) : null
          LET slot = p.slot_key != null ? DOCUMENT(@slot_col, p.slot_key) : null
          // The label guards below anchor on the parent SITE, not on
          // ``location.tenant_key`` / ``slot.tenant_key`` (#1397). Those fields exist
          // on the documents but the write path never fills them: ``POST
          // /t/{slug}/locations`` builds ``Location(**body.model_dump())`` and
          // ``LocationCreate`` may not carry a tenant key (#1000), so every location
          // created through the API stores "". The comparison was therefore false for
          // them and both labels came back null for locations the caller owns.
          //
          // It was not false for *every* row, which is why this survived review:
          // migration ``v0004_backfill_tenant_key`` propagated site -> locations ->
          // slots once, so rows predating it compare true and rows created since do
          // not. A projection whose correctness depends on the age of the document.
          LET location_site = location != null ? DOCUMENT(@site_col, location.site_key) : null
          LET slot_location = slot != null ? DOCUMENT(@location_col, slot.location_key) : null
          LET slot_site = slot_location != null ? DOCUMENT(@site_col, slot_location.site_key) : null
          RETURN {
            key: p._key,
            instance_id: p.instance_id,
            plant_name: p.plant_name,
            species_key: p.species_key,
            species_scientific_name: species != null ? species.scientific_name : null,
            species_common_names: species != null ? (species.common_names || []) : [],
            species_common_names_i18n: species != null ? (species.common_names_i18n || {}) : {},
            location_key: p.location_key,
            location_name: (location_site != null AND location_site.tenant_key == @tenant_key) ? location.name : null,
            slot_key: p.slot_key,
            slot_label: (slot_site != null AND slot_site.tenant_key == @tenant_key) ? slot.slot_id : null,
            current_phase_key: p.current_phase_key,
            current_phase_started_at: p.current_phase_started_at
          }
        """
        )
        bind_vars = {
            "@col": self._collection_name,
            "@entry_col": col.PHASE_SEQUENCE_ENTRIES,
            "@growth_phase_col": col.GROWTH_PHASES,
            "tenant_key": tenant_key,
            "phase_definition_key": phase_definition_key,
            "defn_col": col.PHASE_DEFINITIONS,
            "species_col": col.SPECIES,
            "location_col": col.LOCATIONS,
            "slot_col": col.SLOTS,
            "site_col": col.SITES,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return list(cursor)

    # ── Dashboard counts (REQ-009) ────────────────────────────────────

    def count_for_tenant(self, tenant_key: str) -> int:
        """Count all plant instances owned by ``tenant_key`` (REQ-009).

        The collection is bound via ``@@col`` (never interpolated) and every row
        is filtered on ``p.tenant_key == @tenant_key``; the empty-tenant sentinel
        is rejected up-front so the count can never span tenants (SEC-B4).
        """
        self._require_tenant_key(tenant_key, "count_for_tenant")
        query = """
        RETURN LENGTH(
          FOR p IN @@col
            FILTER p.tenant_key == @tenant_key
            RETURN 1
        )
        """
        bind_vars = {"@col": self._collection_name, "tenant_key": tenant_key}
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return int(next(cursor, 0) or 0)

    def count_active_for_tenant(self, tenant_key: str) -> int:
        """Count *alive* plant instances of ``tenant_key`` (REQ-009).

        "Alive" mirrors the codebase-wide marker: a plant is active while it has
        not been removed (``removed_on == null``) — the same predicate used by
        ``get_active_by_slot`` and by ``get_survival_stats`` (``terminated =
        removed_on != null``).
        """
        self._require_tenant_key(tenant_key, "count_active_for_tenant")
        query = """
        RETURN LENGTH(
          FOR p IN @@col
            FILTER p.tenant_key == @tenant_key AND p.removed_on == null
            RETURN 1
        )
        """
        bind_vars = {"@col": self._collection_name, "tenant_key": tenant_key}
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return int(next(cursor, 0) or 0)

    def count_active_by_phase(self, *, tenant_key: str) -> list[dict[str, Any]]:
        """Living plants of the tenant per growth phase, the largest group first (REQ-009 §1.8).

        ``current_phase_key`` names a phase-sequence entry or, on older plants, a growth phase; both lead to the
        phase's name. A plant without a readable phase counts under ``key = null``.
        """
        self._require_tenant_key(tenant_key, "count_active_by_phase")
        query = """
        FOR p IN @@col
          FILTER p.tenant_key == @tenant_key AND p.removed_on == null
          COLLECT phase_key = p.current_phase_key WITH COUNT INTO plants
          LET entry = phase_key != null ? DOCUMENT(@entry_col, phase_key) : null
          LET definition = entry != null ? DOCUMENT(@definition_col, entry.phase_definition_key) : null
          LET phase = definition != null
            ? definition : (phase_key != null ? DOCUMENT(@phase_col, phase_key) : null)
          COLLECT name = phase.name INTO groups KEEP plants, phase
          LET total = SUM(groups[*].plants)
          SORT total DESC, name ASC
          LET labels = groups[* FILTER CURRENT.phase.display_name].phase.display_name
          RETURN { key: name, name: FIRST(labels) || name, count: total }
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "entry_col": col.PHASE_SEQUENCE_ENTRIES,
            "definition_col": col.PHASE_DEFINITIONS,
            "phase_col": col.GROWTH_PHASES,
        }
        return list(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars)))

    def count_active_by_location(self, *, tenant_key: str) -> list[dict[str, Any]]:
        """Living plants of the tenant per location, the largest group first (REQ-009 §1.8).

        A plant without a location of the tenant (its site's tenant decides) counts under ``key = null``.
        """
        self._require_tenant_key(tenant_key, "count_active_by_location")
        query = """
        FOR p IN @@col
          FILTER p.tenant_key == @tenant_key AND p.removed_on == null
          COLLECT location_key = p.location_key WITH COUNT INTO plants
          LET location = location_key != null ? DOCUMENT(@location_col, location_key) : null
          LET site = location != null ? DOCUMENT(@site_col, location.site_key) : null
          LET owned = site != null AND site.tenant_key == @tenant_key ? location : null
          COLLECT key = owned._key, name = owned.name AGGREGATE total = SUM(plants)
          SORT total DESC, name ASC
          RETURN { key, name, count: total }
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "location_col": col.LOCATIONS,
            "site_col": col.SITES,
        }
        return list(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars)))

    def list_active_for_tenant(
        self, tenant_key: str, limit: int, *, language: str = CANONICAL_NAME_LANGUAGE
    ) -> list[dict[str, Any]]:
        """Return the newest *alive* plant instances of ``tenant_key``, enriched (REQ-009).

        ``species_common_name`` is resolved by the display rule in ``language`` (#2902).

        Feeds the ``plant_grid`` dashboard widget (#461 / #488): a newest-first list of
        active plants, each carrying its ``_key`` for a deep link to the plant detail
        view plus the per-card status fields the rich grid renders — the human-readable
        ``instance_id`` reference, the species common/scientific name (for the speaking
        card title, FIX-02 R2), cultivar name, current growth phase with its
        ``phase_definition_key`` (for the phase deep link, FIX-02 R5), location and an
        open-task marker with the earliest due date. "Alive" mirrors
        ``count_active_for_tenant`` (``removed_on == null``).

        Efficiency (no N+1): everything is resolved server-side in a *single* AQL
        round-trip. The related documents (species / cultivar / growth phase / phase
        sequence entry / location) are pulled with :func:`DOCUMENT` primary-key lookups
        (O(1) each), and the open-task marker is a correlated sub-query over the tasks
        collection filtered on the same ``tenant_key`` — so the whole enriched grid
        costs one query regardless of how many plants it returns.

        Security: the plant and task collections are bound via ``@@col`` / ``@@task_col``
        (never interpolated); the related-collection names travel as plain string binds
        to :func:`DOCUMENT`. Every plant row *and* every open-task row is filtered on
        ``… .tenant_key == @tenant_key``, and the empty-tenant sentinel is rejected
        up-front, so neither the list nor the task marker can ever span tenants (SEC-B4).
        The plant's ``species_key`` is a stored reference, not proof of read access: a row
        written before the reference was verified may name another tenant's private species
        (#2082), and its ``cultivar_key`` another tenant's private cultivar (#3254). Each name is
        therefore joined only for a document the tenant may read
        (:func:`~app.data_access.arango.tenant_scope.readable_or_null`); the location
        label is additionally gated on the same ``tenant_key`` (defence in
        depth), mirroring ``list_active_in_phase_definition``. ``@limit`` is a bound
        integer, never interpolated.
        """
        self._require_tenant_key(tenant_key, "list_active_for_tenant")
        query = (
            """
        FOR p IN @@col
          FILTER p.tenant_key == @tenant_key AND p.removed_on == null
          SORT p.planted_on DESC, p._key ASC
          LIMIT @limit
          // A plant written before its species reference was verified may name a species its tenant
          // cannot read (#2082): the names are joined only for a readable one (own, global or granted).
          LET stored_species = p.species_key != null ? DOCUMENT(@species_col, p.species_key) : null
          LET species = """
            + _READABLE_STORED_SPECIES
            + """
          // The cultivar key is a stored reference as well (#3254): its name is joined only for a readable one.
          LET stored_cultivar = species != null AND p.cultivar_key != null
            ? DOCUMENT(@cultivar_col, p.cultivar_key) : null
          LET cultivar = """
            + _READABLE_STORED_CULTIVAR
            + """
          // #488 FIX-02 (R5): resolve the phase-definition key for the card's phase
          // deep link. ``current_phase_key`` points at a ``PhaseSequenceEntry`` on the
          // preferred path; ``DOCUMENT`` returns null for the legacy ``GrowthPhase``
          // path (whose key lives in a different collection), leaving
          // ``phase_definition_key`` null so the chip renders without a link (A4).
          LET phase_entry = p.current_phase_key != null ? DOCUMENT(@entry_col, p.current_phase_key) : null
          // The name comes from the entry's definition; a growth phase that shares the entry's key is another
          // phase (#3477). A growth phase has no German name of its own.
          LET phase_definition = phase_entry != null
            ? DOCUMENT(@definition_col, phase_entry.phase_definition_key) : null
          LET phase = p.current_phase_key == null OR phase_entry != null
            ? null : DOCUMENT(@phase_col, p.current_phase_key)
          LET location = p.location_key != null ? DOCUMENT(@location_col, p.location_key) : null
          // Anchored on the parent site, for the reason spelled out on the sibling
          // query above: ``location.tenant_key`` is persisted empty by the write
          // path, so this label was null for every location created since migration
          // ``v0004`` (#1397).
          LET location_site = location != null ? DOCUMENT(@site_col, location.site_key) : null
          LET open_task_due_dates = (
            FOR tsk IN @@task_col
              FILTER tsk.tenant_key == @tenant_key
                AND tsk.entity_type == @plant_entity_type
                AND tsk.entity_key == p._key
                AND tsk.status IN @open_statuses
              RETURN tsk.due_date
          )
          // #548 — "open task" means *due now / overdue*, consistent with the task
          // queue's bucketing and the activity plan. A task merely scheduled in the
          // future must not raise the dashboard alarm, so ``has_open_task`` only
          // counts open tasks whose due date is today-or-earlier (an undated open
          // task is always actionable). ``next_due_date`` still surfaces the earliest
          // scheduled date for glanceable "next due" info, alarm or not.
          LET due_now_task_count = LENGTH(
            FOR d IN open_task_due_dates
              FILTER d == null OR LEFT(d, 10) <= @today
              RETURN 1
          )
          LET has_open_task = due_now_task_count > 0
          RETURN {
            _key: p._key,
            instance_id: p.instance_id,
            plant_name: p.plant_name,
            species_key: p.species_key,
            // Both name fields, resolved to one name below by the one display rule (#2902).
            species_common_names: species != null ? species.common_names : null,
            species_common_names_i18n: species != null ? species.common_names_i18n : null,
            species_scientific_name: species != null ? species.scientific_name : null,
            cultivar_key: p.cultivar_key,
            cultivar_name: cultivar != null ? cultivar.name : null,
            phase_key: p.current_phase_key,
            phase_definition_key: phase_entry != null ? phase_entry.phase_definition_key : null,
            phase_name: phase_entry != null
              ? ((@german ? phase_definition.display_name_de : null)
                || phase_definition.display_name || phase_definition.name)
              : (phase != null ? (phase.display_name != "" ? phase.display_name : phase.name) : null),
            location_key: p.location_key,
            location_name: location_site != null AND location_site.tenant_key == @tenant_key ? location.name : null,
            has_open_task: has_open_task,
            next_due_date: LENGTH(open_task_due_dates) > 0 ? MIN(open_task_due_dates) : null
          }
        """
        )
        bind_vars = {
            "@col": self._collection_name,
            "@task_col": col.TASKS,
            "tenant_key": tenant_key,
            "limit": int(limit),
            "cultivar_col": col.CULTIVARS,
            "species_col": col.SPECIES,
            "phase_col": col.GROWTH_PHASES,
            "entry_col": col.PHASE_SEQUENCE_ENTRIES,
            "definition_col": col.PHASE_DEFINITIONS,
            "german": language == "de",
            "location_col": col.LOCATIONS,
            "site_col": col.SITES,
            "plant_entity_type": "plant_instance",
            "open_statuses": [TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value],
            # UTC, not the local server date (#812): this flag sits next to
            # dashboard counters resolved from `datetime.now(UTC)`, and a local
            # date made the two disagree about which day "today" is for part of
            # every day on any non-UTC host.
            "today": today_utc().isoformat(),
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        rows: list[dict[str, Any]] = list(cursor)
        for row in rows:
            # One name for the card title by the one display rule, in the request's language (#2902).
            # The scientific name has its own field.
            row["species_common_name"] = localized_vernacular_name(
                row["species_common_names"], row["species_common_names_i18n"], language
            )
            del row["species_common_names"], row["species_common_names_i18n"]
        return rows
