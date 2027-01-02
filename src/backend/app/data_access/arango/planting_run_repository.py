from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import DocumentUpdateError

from app.common.exceptions import NotFoundError, WriteConflictError
from app.common.types import PlantID, PlantingRunEntryKey, PlantingRunKey
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.conflicts import is_document_not_found
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.nutrient_plan_repository import readable_plan_or_null
from app.data_access.arango.query_builder import aql_field
from app.data_access.arango.species_phases import phase_name_of
from app.data_access.arango.species_use import holding_species, write_holding_species
from app.data_access.arango.tenant_ownership import verify_entities_ownership
from app.data_access.arango.transactions import StreamTransaction, lock_timeout_as_conflict, stream_transaction
from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.models.phase import PhaseHistory
from app.domain.models.planting_run import PlantDraft, PlantingRun, PlantingRunEntry, RunMembership, RunPhaseCounts

#: A run's stored plan, read under the run's own tenant (own or global) - the system-context schedule reads carry no
#: caller tenant, and a run written before #950/#2107 may name another tenant's private plan (#3293).
_RUN_READABLE_STORED_PLAN = readable_plan_or_null(doc_var="stored_plan", tenant_expr="run.tenant_key")

_POSITION = ("current_phase_key", "current_phase_started_at")
#: Fields another request may have moved on since the run was read; written only with a look at its revision.
_CHECKED_FIELDS = frozenset({"status", *_POSITION})


def _insert_all(txn: StreamTransaction, collection: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Insert the rows in one call, whatever their number; what the server stored them as, in the same order."""
    return cast(list[dict[str, Any]], txn.collection(collection).insert_many(rows)) if rows else []


class _PlantingRunEntryRepository(BaseArangoRepository[PlantingRunEntry]):
    """The entry sub-repository, with the owned-reference declaration (SEC-004, #1112).

    A named subclass rather than a bare ``BaseArangoRepository[...]`` instance,
    because :attr:`_owned_reference_fields` and
    :attr:`_verify_references_on_update` are **class** variables: setting them on
    an instance would type-check and do nothing. That is the same trap
    ``PropagationEvent`` documented when it grew the same declaration.

    The declaration only bites because ``PlantingRunEntry`` now carries a
    ``tenant_key`` of its own (stamped from the parent run in
    ``PlantingRunService``, backfilled by ``v0042``):
    :meth:`BaseArangoRepository._verify_owned_references` compares against the
    row's own tenant and *skips a row that has none*. Declared without the field,
    this guard would have looked implemented and never run — which is exactly the
    outcome the #1112 issue text warns about by name.
    """

    _owned_reference_fields = {"cultivar_key": col.CULTIVARS}
    #: A run entry's ``cultivar_key`` is reachable from a PATCH body
    #: (``EntryUpdate``), so the create-only half would leave the re-point path
    #: open — the #1090 C-9 shape.
    #:
    #: Note where this flag does and does not act. It gates the hook inside
    #: :meth:`BaseArangoRepository.update`, which the *live* update path does not
    #: use: ``ArangoPlantingRunRepository.update_entry`` writes to the collection
    #: directly and calls the verification explicitly instead. The flag is set
    #: anyway so that ``self._entries.update(...)`` — reachable, and the obvious
    #: thing for a future edit to reach for — is not the one write that skips the
    #: check. Neither mechanism is load-bearing on its own; the property is pinned
    #: by test, so it survives whichever of the two a later refactor keeps.
    _verify_references_on_update = True


class ArangoPlantingRunRepository(BaseArangoRepository[PlantingRun], IPlantingRunRepository):
    is_tenant_scoped = True
    _model_cls = PlantingRun

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.PLANTING_RUNS)
        self._entries = _PlantingRunEntryRepository(db, col.PLANTING_RUN_ENTRIES, PlantingRunEntry)

    # ── Run CRUD ──────────────────────────────────────────────────────

    def get_all(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        tenant_key: str | None = None,
        *,
        all_tenants: bool = False,
    ) -> tuple[list[PlantingRun], int]:
        self._enforce_tenant_scope(tenant_key, all_tenants)
        if filters:
            items = self._runs_page(offset, limit, filters, tenant_key=tenant_key, all_tenants=all_tenants)
            query = f"FOR doc IN {col.PLANTING_RUNS}"
            selection, count_vars = self._filtered_runs(filters, tenant_key)
            query += selection
            count_cursor = self._db.aql.execute(
                query + " COLLECT WITH COUNT INTO total RETURN total", bind_vars=count_vars
            )
            total = next(count_cursor, 0)
            return items, total
        return super().get_all(offset, limit, tenant_key=tenant_key, all_tenants=all_tenants)

    def get_runs_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
    ) -> list[PlantingRun]:
        """The page of :meth:`get_all` without its count query (MT-035, #2131).

        A request read: ``tenant_key`` is required and the empty sentinel refused;
        no ``all_tenants`` escape (review INFO-1 of #2272 — no caller needs one).
        Same predicates, ``_key`` order and ``LIMIT`` as :meth:`get_all`.
        """
        self._require_tenant_key(tenant_key, "get_runs_window")
        return self._runs_page(offset, limit, filters, tenant_key=tenant_key, all_tenants=False)

    def _runs_page(
        self,
        offset: int,
        limit: int,
        filters: dict[str, Any] | None,
        *,
        tenant_key: str | None,
        all_tenants: bool,
    ) -> list[PlantingRun]:
        """The page :meth:`get_all` counts and :meth:`get_runs_window` reads alone."""
        self._enforce_tenant_scope(tenant_key, all_tenants)
        if not filters:
            return self.list_window(offset=offset, limit=limit, tenant_key=tenant_key, all_tenants=all_tenants)
        query = f"FOR doc IN {col.PLANTING_RUNS}"
        selection, bind_vars = self._filtered_runs(filters, tenant_key)
        query += selection
        query += " SORT doc._key LIMIT @offset, @limit RETURN doc"
        page_vars: dict[str, Any] = {**bind_vars, "offset": offset, "limit": limit}
        cursor = self._db.aql.execute(query, bind_vars=page_vars)
        return [PlantingRun(**self._from_doc(doc)) for doc in cursor]

    @staticmethod
    def _filtered_runs(filters: dict[str, Any], tenant_key: str | None) -> tuple[str, dict[str, Any]]:
        """The ``FILTER`` clause (after ``FOR doc IN planting_runs``) the filtered count and window share.

        The ``FOR`` head stays at the call sites as a literal so the AQL guards can
        read which collection each query walks.
        """
        query = ""
        bind_vars: dict[str, Any] = {}
        filter_clauses = []
        if tenant_key:
            bind_vars["tenant_key"] = tenant_key
            filter_clauses.append("doc.tenant_key == @tenant_key")
        for i, (field, value) in enumerate(filters.items()):
            bind_vars[f"val{i}"] = value
            filter_clauses.append(f"doc.{aql_field(field)} == @val{i}")
        query += " FILTER " + " AND ".join(filter_clauses)
        return query, bind_vars

    def create(self, run: PlantingRun) -> PlantingRun:
        created = super().create(run)
        if run.location_key:
            self.link_run_to_location(created.key, run.location_key)
        if run.substrate_batch_key:
            self.link_run_to_substrate(created.key, run.substrate_batch_key)
        return created

    def revision(self, key: PlantingRunKey) -> str:
        doc = get_document(self.collection, key)
        if doc is None:
            raise NotFoundError("PlantingRun", key)
        return str(doc["_rev"])

    def write_fields(self, key: PlantingRunKey, run: PlantingRun, fields: Collection[str]) -> PlantingRun:
        if checked := sorted(_CHECKED_FIELDS.intersection(fields)):
            raise ValueError(f"{', '.join(checked)} of a planting run are written with write_at_revision")
        stored = self._to_doc(run, exclude_none=False)
        return self.update_fields(key, {name: stored[name] for name in fields})

    def enter_phase(
        self,
        key: PlantingRunKey,
        run: PlantingRun,
        *,
        revision: str,
        closed: Sequence[PhaseHistory] = (),
        opened: PhaseHistory | None = None,
    ) -> None:
        self.write_at_revision(key, run, _POSITION, revision=revision, closed=closed, opened=opened)

    def write_at_revision(
        self,
        key: PlantingRunKey,
        run: PlantingRun,
        fields: Collection[str],
        *,
        revision: str,
        closed: Sequence[PhaseHistory] = (),
        opened: PhaseHistory | None = None,
    ) -> None:
        now = self._now()
        written = [col.PLANTING_RUNS, col.PHASE_HISTORIES, col.PHASE_HISTORY_EDGE]
        with stream_transaction(self._db, write=written, entity=col.PLANTING_RUNS) as txn:
            self._write_run_at_revision(txn, key, run, fields, revision=revision)
            histories = txn.collection(col.PHASE_HISTORIES)
            for entry in closed:
                ended = self._to_doc(entry, exclude_none=False)
                end = {name: ended[name] for name in ("exited_at", "actual_duration_days", "transition_reason")}
                try:
                    histories.update({"_key": entry.key, **end, "updated_at": now})
                except DocumentUpdateError as error:
                    if is_document_not_found(error):
                        # The run is there; repeating the request reads its history again.
                        raise WriteConflictError(col.PHASE_HISTORIES, "an entry was deleted concurrently") from error
                    raise
            if opened is not None:
                begun = histories.insert(self._insert_payload(opened))
                txn.collection(col.PHASE_HISTORY_EDGE).insert(
                    {"_from": f"{col.PLANT_INSTANCES}/{key}", "_to": begun["_id"], "created_at": now}
                )

    def _write_run_at_revision(
        self, txn: StreamTransaction, key: PlantingRunKey, run: PlantingRun, fields: Collection[str], *, revision: str
    ) -> None:
        stored = self._to_doc(run, exclude_none=False)
        row = {"_key": key, "_rev": revision, **{name: stored[name] for name in fields}, "updated_at": self._now()}
        try:
            txn.collection(col.PLANTING_RUNS).update(row, check_rev=True)
        except DocumentUpdateError as error:
            if is_document_not_found(error):
                raise NotFoundError("PlantingRun", key) from error
            raise

    def start_with_plants(
        self,
        key: PlantingRunKey,
        run: PlantingRun,
        fields: Collection[str],
        *,
        revision: str,
        plants: Sequence[PlantDraft],
        opened: PhaseHistory | None = None,
    ) -> list[PlantID]:
        # The insert below passes ``PlantInstanceRepository.create`` by, and with it the reference check it runs (#948).
        cultivars = [draft.plant.cultivar_key for draft in plants if draft.plant.cultivar_key]
        verify_entities_ownership(self._db, col.CULTIVARS, cultivars, run.tenant_key, entity_name="Cultivar")
        now = self._now()
        written = [
            col.PLANTING_RUNS,
            col.PLANT_INSTANCES,
            col.RUN_CONTAINS,
            col.PLACED_IN,
            col.SLOTS,
            col.PHASE_HISTORIES,
            col.PHASE_HISTORY_EDGE,
            col.SPECIES,
        ]
        with (
            lock_timeout_as_conflict(col.PLANTING_RUNS),
            stream_transaction(self._db, write=written, entity=col.PLANTING_RUNS) as txn,
            holding_species(txn, [draft.plant.species_key for draft in plants]),
        ):
            # The claim: of two requests that start the run only one gets past it.
            self._write_run_at_revision(txn, key, run, fields, revision=revision)
            rows = [self._insert_payload(draft.plant) for draft in plants]
            stored_plants = cast(list[dict[str, Any]], txn.collection(col.PLANT_INSTANCES).insert_many(rows))
            keys = [str(row["_key"]) for row in stored_plants]
            ids = [f"{col.PLANT_INSTANCES}/{plant_key}" for plant_key in keys]
            run_id = f"{col.PLANTING_RUNS}/{key}"
            _insert_all(
                txn, col.RUN_CONTAINS, [{"_from": run_id, "_to": plant_id, "created_at": now} for plant_id in ids]
            )
            placed = [(plant_id, draft.plant.slot_key) for plant_id, draft in zip(ids, plants, strict=True)]
            _insert_all(
                txn,
                col.PLACED_IN,
                [
                    {"_from": plant_id, "_to": f"{col.SLOTS}/{slot_key}", "created_at": now}
                    for plant_id, slot_key in placed
                    if slot_key
                ],
            )
            txn.aql.execute(
                "FOR slot IN @@slots FILTER slot._key IN @keys "
                "UPDATE slot WITH {currently_occupied: true, updated_at: @now} IN @@slots",
                bind_vars={"@slots": col.SLOTS, "keys": sorted({slot for _, slot in placed if slot}), "now": now},
            )
            begun = [
                (plant_key, draft.history.model_copy(update={"plant_instance_key": plant_key}))
                for plant_key, draft in zip(keys, plants, strict=True)
                if draft.history is not None
            ]
            if opened is not None:
                begun.append((key, opened))
            stored = _insert_all(txn, col.PHASE_HISTORIES, [self._insert_payload(entry) for _, entry in begun])
            _insert_all(
                txn,
                col.PHASE_HISTORY_EDGE,
                [
                    {"_from": f"{col.PLANT_INSTANCES}/{owner}", "_to": entry["_id"], "created_at": now}
                    for (owner, _), entry in zip(begun, stored, strict=True)
                ],
            )
        return keys

    def delete(self, key: PlantingRunKey) -> bool:
        run_id = f"{col.PLANTING_RUNS}/{key}"
        self.delete_edges(col.RUN_CONTAINS, from_id=run_id)
        self.delete_edges(col.RUN_AT_LOCATION, from_id=run_id)
        self.delete_edges(col.RUN_USES_SUBSTRATE, from_id=run_id)
        self.delete_edges(col.HAS_ENTRY, from_id=run_id)
        # Delete entries and their edges
        entries = self.get_entries(key)
        for entry in entries:
            if entry.key:
                entry_id = f"{col.PLANTING_RUN_ENTRIES}/{entry.key}"
                self.delete_edges(col.ENTRY_FOR_SPECIES, from_id=entry_id)
                self._entries.delete(entry.key)
        return super().delete(key)

    # ── Entry CRUD ────────────────────────────────────────────────────

    def verify_entry_references(self, entry: PlantingRunEntry) -> None:
        """Run the entry's owned-reference check without writing (#1874 review).

        ``create_run`` checks every entry *before* the run is stored, so a
        foreign ``cultivar_key`` refuses the whole create instead of leaving a
        stored run with a partial set of entries behind.
        """
        self._entries._verify_owned_references(entry)

    def create_entry(self, entry: PlantingRunEntry) -> PlantingRunEntry:
        created = self._entries.create(entry)
        # Create edges
        if entry.run_key:
            self.link_run_to_entry(entry.run_key, created.key)
        self.link_entry_to_species(created.key, entry.species_key)
        return created

    def get_entries(self, run_key: PlantingRunKey) -> list[PlantingRunEntry]:
        return self._entries.find_by_field("run_key", run_key)

    def get_entry_by_key(self, entry_key: PlantingRunEntryKey) -> PlantingRunEntry | None:
        return self._entries.get_by_key(entry_key)

    def stored_entry_run(self, key: str) -> str | None:
        return self._entries.stored_field(key, "run_key")

    def get_entry_or_raise(self, entry_key: PlantingRunEntryKey) -> PlantingRunEntry:
        return self._entries.get_or_raise(entry_key)

    def update_entry(self, entry_key: PlantingRunEntryKey, entry: PlantingRunEntry) -> PlantingRunEntry:
        # This method writes through `self._db.collection(...).update(...)` rather
        # than `self._entries.update(...)`, so the base class's own
        # `_verify_references_on_update` hook never fires here. Declaring it on
        # `_PlantingRunEntryRepository` and stopping would therefore have covered
        # `create_entry` only and left the re-point path — the one that matters —
        # unguarded, while reading as if both were covered. The check is invoked
        # explicitly instead, before anything is written (SEC-004, #1112).
        self._entries._verify_changed_owned_references(entry_key, entry)

        # No exclude_none: the service passes a fully merged entry, and
        # explicitly cleared nullable fields (notes, cultivar_key, spacing_cm)
        # must be written as null — Arango's update() (keepNull=True) would
        # otherwise keep the previous value.
        data = entry.model_dump(by_alias=True, mode="json")
        data.pop("_key", None)
        data["updated_at"] = datetime.now(UTC).isoformat()

        old = get_document(self._db.collection(col.PLANTING_RUN_ENTRIES), entry_key)
        try:
            result = write_holding_species(
                self._db,
                col.PLANTING_RUN_ENTRIES,
                data,
                lambda: self._db.collection(col.PLANTING_RUN_ENTRIES).update(
                    {"_key": entry_key, **data}, return_new=True
                ),
                key=entry_key,
            )
        except DocumentUpdateError as error:
            if is_document_not_found(error):
                raise NotFoundError("PlantingRunEntry", entry_key) from error
            raise
        # Keep the entry_for_species edge in sync when the species changed
        # (create_entry links it, delete_entry drops it — update must re-point it).
        if old is not None and old.get("species_key") != entry.species_key:
            entry_id = f"{col.PLANTING_RUN_ENTRIES}/{entry_key}"
            self.delete_edges(col.ENTRY_FOR_SPECIES, from_id=entry_id)
            self.link_entry_to_species(entry_key, entry.species_key)
        return PlantingRunEntry(**self._from_doc(result["new"]))

    def delete_entry(self, entry_key: PlantingRunEntryKey) -> bool:
        entry_id = f"{col.PLANTING_RUN_ENTRIES}/{entry_key}"
        self.delete_edges(col.ENTRY_FOR_SPECIES, from_id=entry_id)
        # Remove has_entry edges pointing to this entry
        self.delete_edges(col.HAS_ENTRY, entry_id, direction="inbound")
        return self._entries.delete(entry_key)

    # ── Edge operations ───────────────────────────────────────────────

    def link_run_to_location(self, run_key: PlantingRunKey, location_key: str) -> None:
        from_id = f"{col.PLANTING_RUNS}/{run_key}"
        to_id = f"{col.LOCATIONS}/{location_key}"
        self.create_edge(col.RUN_AT_LOCATION, from_id, to_id)

    def link_run_to_substrate(self, run_key: PlantingRunKey, batch_key: str) -> None:
        from_id = f"{col.PLANTING_RUNS}/{run_key}"
        to_id = f"{col.SUBSTRATE_BATCHES}/{batch_key}"
        self.create_edge(col.RUN_USES_SUBSTRATE, from_id, to_id)

    def link_run_to_plant(self, run_key: PlantingRunKey, plant_key: PlantID) -> bool:
        """Attach the plant. One edge per pair: a plant that comes back to a run it left is attached again."""
        cursor = self._db.aql.execute(
            """
            UPSERT {_from: @run, _to: @plant}
              INSERT {_from: @run, _to: @plant, created_at: @now}
              UPDATE {detached_at: null, detach_reason: null, updated_at: @now}
              IN @@edges OPTIONS {keepNull: false}
              RETURN OLD == null
            """,
            bind_vars={
                "@edges": col.RUN_CONTAINS,
                "run": f"{col.PLANTING_RUNS}/{run_key}",
                "plant": f"{col.PLANT_INSTANCES}/{plant_key}",
                "now": self._now(),
            },
        )
        return bool(next(cast(Cursor, cursor)))

    def link_run_to_entry(self, run_key: PlantingRunKey, entry_key: PlantingRunEntryKey) -> None:
        from_id = f"{col.PLANTING_RUNS}/{run_key}"
        to_id = f"{col.PLANTING_RUN_ENTRIES}/{entry_key}"
        self.create_edge(col.HAS_ENTRY, from_id, to_id)

    def link_entry_to_species(self, entry_key: PlantingRunEntryKey, species_key: str) -> None:
        from_id = f"{col.PLANTING_RUN_ENTRIES}/{entry_key}"
        to_id = f"{col.SPECIES}/{species_key}"
        self.create_edge(col.ENTRY_FOR_SPECIES, from_id, to_id)

    # ── Queries ───────────────────────────────────────────────────────

    def get_membership(self, run_key: PlantingRunKey, *, tenant_key: str) -> RunMembership | None:
        self._require_tenant_key(tenant_key, "get_membership")
        query = """
        LET run = DOCUMENT(@run_id)
        FILTER run != null AND run.tenant_key == @tenant_key
        RETURN {
          status: run.status,
          plants: (
            FOR e IN @@contains
              FILTER e._from == @run_id AND e.detached_at == null
              LET plant = DOCUMENT(e._to)
              FILTER plant != null AND plant.tenant_key == @tenant_key
              RETURN [plant._key, plant.removed_on]
          )
        }
        """
        bind_vars: dict[str, Any] = {
            "run_id": f"{col.PLANTING_RUNS}/{run_key}",
            "tenant_key": tenant_key,
            "@contains": col.RUN_CONTAINS,
        }
        row = next(cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars)), None)
        if row is None:
            return None
        return RunMembership(status=row["status"], plants=dict(row["plants"]))

    def get_run_plants(self, run_key: PlantingRunKey, include_detached: bool = False) -> list[dict]:
        query = f"""
        FOR e IN {col.RUN_CONTAINS}
          FILTER e._from == @run_id
        """
        if not include_detached:
            query += "  FILTER e.detached_at == null\n"
        query += f"""  LET v = DOCUMENT(e._to)
          LET phase_name = {phase_name_of("v")}
          RETURN MERGE(v, {{
            _edge_detached_at: e.detached_at,
            _edge_detach_reason: e.detach_reason,
            current_phase: phase_name
          }})"""
        bind_vars = {
            "run_id": f"{col.PLANTING_RUNS}/{run_key}",
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [self._from_doc(doc) for doc in cursor]

    def detach_plant(self, run_key: PlantingRunKey, plant_key: PlantID, reason: str) -> None:
        now = datetime.now(UTC).isoformat()
        query = f"""
        FOR e IN {col.RUN_CONTAINS}
          FILTER e._from == @from_id AND e._to == @to_id AND e.detached_at == null
          UPDATE e WITH {{detached_at: @now, detach_reason: @reason}} IN {col.RUN_CONTAINS}
        """
        self._db.aql.execute(
            query,
            bind_vars={
                "from_id": f"{col.PLANTING_RUNS}/{run_key}",
                "to_id": f"{col.PLANT_INSTANCES}/{plant_key}",
                "now": now,
                "reason": reason,
            },
        )

    def get_taken_instance_ids(self, prefixes: Collection[str], *, tenant_key: str) -> set[str]:
        self._require_tenant_key(tenant_key, "get_taken_instance_ids")
        query = """
        FOR plant IN @@plants
          FILTER plant.tenant_key == @tenant_key
          FILTER LENGTH(FOR prefix IN @prefixes FILTER STARTS_WITH(plant.instance_id, prefix) RETURN 1) > 0
          RETURN plant.instance_id
        """
        bind_vars = {"@plants": col.PLANT_INSTANCES, "tenant_key": tenant_key, "prefixes": sorted(set(prefixes))}
        return set(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars)))

    def get_runs_for_plant(self, plant_key: PlantID, *, include_detached: bool) -> list[PlantingRun]:
        query = f"""
        FOR e IN {col.RUN_CONTAINS}
          FILTER e._to == @plant_id AND (@include_detached OR e.detached_at == null)
          LET run = DOCUMENT(e._from)
          FILTER run != null
          SORT DATE_TIMESTAMP(run.started_at) DESC
          RETURN run
        """
        bind_vars = {"plant_id": f"{col.PLANT_INSTANCES}/{plant_key}", "include_detached": include_detached}
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [PlantingRun(**self._from_doc(doc)) for doc in cursor]

    def get_run_refs_for_plants(self, plant_keys: list[PlantID], *, tenant_key: str) -> dict[str, list[dict[str, str]]]:
        """The attached runs of a page of plants in one query (#3015).

        The plant list showed each plant's run by reading the plants of every run of the tenant, one request per
        run. Here the ``run_contains`` edges of the listed plants are read once; the tenant predicate sits on the
        run (the edge carries none), so a foreign run holding one of the keys is not named.
        """
        self._require_tenant_key(tenant_key, "get_run_refs_for_plants")
        if not plant_keys:
            return {}
        query = f"""
        FOR e IN {col.RUN_CONTAINS}
          FILTER e._to IN @plant_ids AND e.detached_at == null
          LET run = DOCUMENT(e._from)
          FILTER run != null AND run.tenant_key == @tenant_key
          SORT DATE_TIMESTAMP(run.started_at) DESC, run._key ASC
          RETURN {{plant_key: PARSE_IDENTIFIER(e._to).key, run: {{key: run._key, name: run.name, status: run.status}}}}
        """
        bind_vars: dict[str, Any] = {
            "plant_ids": [f"{col.PLANT_INSTANCES}/{key}" for key in sorted(set(plant_keys))],
            "tenant_key": tenant_key,
        }
        cursor = cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars))
        refs: dict[str, list[dict[str, str]]] = {}
        for row in cursor:
            refs.setdefault(row["plant_key"], []).append(row["run"])
        return refs

    def get_runs_at_site(self, site_key: str, *, tenant_key: str) -> list[PlantingRun]:
        """Runs at a site's locations, **of one tenant** (#1870).

        Keyword-only without a default: the calendar passed a caller-chosen site
        key and read every tenant's runs there. The irrigation task passes the
        site's own tenant.
        """
        query = f"""
        FOR run IN {col.PLANTING_RUNS}
          FILTER run.tenant_key == @tenant_key
          FILTER run.location_key != null
          FILTER run.status IN ['active', 'harvesting', 'completed']
          LET loc = DOCUMENT(CONCAT('{col.LOCATIONS}/', run.location_key))
          FILTER loc != null AND loc.site_key == @site_key
          SORT DATE_TIMESTAMP(run.started_at) DESC
          RETURN run
        """
        cursor = self._db.aql.execute(query, bind_vars={"site_key": site_key, "tenant_key": tenant_key})
        return [PlantingRun(**self._from_doc(doc)) for doc in cursor]

    # ── Nutrient plan assignment ───────────────────────────────────────

    def assign_nutrient_plan(self, run_key: PlantingRunKey, plan_key: str, assigned_by: str) -> dict:
        # Remove existing assignment if any
        self.remove_nutrient_plan(run_key)
        # Create edge
        from_id = f"{col.PLANTING_RUNS}/{run_key}"
        to_id = f"{col.NUTRIENT_PLANS}/{plan_key}"
        edge = self.create_edge(col.RUN_FOLLOWS_PLAN, from_id, to_id, {"assigned_by": assigned_by})
        # Update run doc
        self.update_fields(run_key, {"nutrient_plan_key": plan_key})
        # Cascade FOLLOWS_PLAN edges for plants in the run
        plants = self.get_run_plants(run_key, include_detached=False)
        for plant in plants:
            plant_key = plant.get("_key", "")
            if plant_key:
                plant_id = f"{col.PLANT_INSTANCES}/{plant_key}"
                # Remove existing FOLLOWS_PLAN
                self.delete_edges(col.FOLLOWS_PLAN, from_id=plant_id, to_id=to_id)
                self.create_edge(col.FOLLOWS_PLAN, plant_id, to_id)
        return {"run_key": run_key, "plan_key": plan_key, "edge_key": edge.get("_key", "")}

    def get_run_nutrient_plan_key(self, run_key: PlantingRunKey) -> str | None:
        query = f"""
        FOR e IN {col.RUN_FOLLOWS_PLAN}
          FILTER e._from == @run_id
          LIMIT 1
          RETURN PARSE_IDENTIFIER(e._to).key
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "run_id": f"{col.PLANTING_RUNS}/{run_key}",
            },
        )
        return next(cursor, None)

    def remove_nutrient_plan(self, run_key: PlantingRunKey) -> bool:
        run_id = f"{col.PLANTING_RUNS}/{run_key}"
        # Get existing plan key before removing
        existing_plan_key = self.get_run_nutrient_plan_key(run_key)
        if existing_plan_key is None:
            return False
        # Remove RUN_FOLLOWS_PLAN edge
        self.delete_edges(col.RUN_FOLLOWS_PLAN, from_id=run_id)
        # Remove FOLLOWS_PLAN edges from plants to this plan
        plan_id = f"{col.NUTRIENT_PLANS}/{existing_plan_key}"
        plants = self.get_run_plants(run_key, include_detached=False)
        for plant in plants:
            plant_key = plant.get("_key", "")
            if plant_key:
                plant_id = f"{col.PLANT_INSTANCES}/{plant_key}"
                self.delete_edges(col.FOLLOWS_PLAN, from_id=plant_id, to_id=plan_id)
        # Clear run field
        self.update_fields(run_key, {"nutrient_plan_key": None})
        return True

    def get_active_runs_with_schedule(self, *, tenant_key: str | None = None) -> list[dict]:
        query = f"""
        FOR run IN {col.PLANTING_RUNS}
          FILTER run.status == 'active'
          FILTER @tenant_key == null OR run.tenant_key == @tenant_key
          FILTER run.nutrient_plan_key != null
          // System context: the plan is read under the run's own tenant, never unchecked (#3293).
          LET stored_plan = DOCUMENT(CONCAT('{col.NUTRIENT_PLANS}/', run.nutrient_plan_key))
          LET plan = {_RUN_READABLE_STORED_PLAN}
          FILTER plan != null
          FILTER plan.watering_schedule != null
          RETURN {{
            run_key: run._key,
            run_name: run.name,
            tenant_key: run.tenant_key,
            plan_key: run.nutrient_plan_key,
            watering_schedule: plan.watering_schedule,
            cycle_restart_from_sequence: plan.cycle_restart_from_sequence
          }}
        """
        cursor = self._db.aql.execute(query, bind_vars={"tenant_key": tenant_key})
        return list(cursor)

    def get_batch_phase_summaries(self, run_keys: list[str]) -> dict[str, RunPhaseCounts]:
        if not run_keys:
            return {}
        query = f"""
        FOR run IN {col.PLANTING_RUNS}
          FILTER run._key IN @run_keys
          LET phases = (
            FOR e IN {col.RUN_CONTAINS}
              FILTER e._from == run._id AND e.detached_at == null
              LET plant = DOCUMENT(e._to)
              // An edge is no proof of ownership: a legacy one can lead to another tenant's plant.
              FILTER plant != null AND plant.tenant_key == run.tenant_key AND plant.removed_on == null
              LET phase_name = {phase_name_of("plant")}
              FILTER phase_name != ''
              COLLECT phase = phase_name WITH COUNT INTO cnt
              RETURN [phase, cnt]
          )
          RETURN {{ run_key: run._key, own_phase: {phase_name_of("run")}, phases: phases }}
        """
        cursor = self._db.aql.execute(query, bind_vars={"run_keys": run_keys})
        return {
            row["run_key"]: RunPhaseCounts(own_phase=row["own_phase"] or None, plants_per_phase=dict(row["phases"]))
            for row in cursor
        }

    def get_plant_keys_with_active_schedule(self, run_keys: Sequence[str]) -> set[str]:
        """The attached plants of those of ``run_keys`` that are active and follow a plan with a watering schedule."""
        query = f"""
        FOR run IN {col.PLANTING_RUNS}
          FILTER run._key IN @run_keys
          FILTER run.status == 'active'
          FILTER run.nutrient_plan_key != null
          // System context: the plan is read under the run's own tenant, never unchecked (#3293).
          LET stored_plan = DOCUMENT(CONCAT('{col.NUTRIENT_PLANS}/', run.nutrient_plan_key))
          LET plan = {_RUN_READABLE_STORED_PLAN}
          FILTER plan != null
          FILTER plan.watering_schedule != null
          FOR e IN {col.RUN_CONTAINS}
            FILTER e._from == CONCAT('{col.PLANTING_RUNS}/', run._key)
            FILTER e.detached_at == null
            RETURN PARSE_IDENTIFIER(e._to).key
        """
        cursor = self._db.aql.execute(query, bind_vars={"run_keys": list(run_keys)})
        return {key for key in cursor if key}
