from collections.abc import Collection, Mapping
from datetime import UTC, datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase

from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.document_reads import get_document
from app.data_access.arango.query_builder import escape_aql_like
from app.data_access.arango.tenant_scope import tenant_union_with_grants_predicate
from app.domain.interfaces.phase_sequence_repository import IPhaseSequenceRepository
from app.domain.models.phase_sequence import (
    PhaseDefinition,
    PhaseEntryOverride,
    PhaseSequence,
    PhaseSequenceEntry,
)

#: Who decided a ``has_phase_sequence`` binding (#1146). The reconciler may correct
#: anything machine-made and must never touch ``manual``.
#:
#: ``seed`` — written by the seed linker on a fresh install.
#: ``resolver`` — written at runtime by :class:`PhaseSequenceBinder` when a species
#: is minted (identify→create, CSV import).
#: ``migration:v00XX`` — written by a versioned rebind.
#: ``manual`` — a deliberate human override. Not yet writable (#1099 measured both
#: candidate endpoints silently dropping the field), which is why every *existing*
#: edge is unambiguously machine-made and the first repair has nothing to protect.
BOUND_BY_SEED = "seed"
BOUND_BY_RESOLVER = "resolver"
BOUND_BY_MANUAL = "manual"


class ArangoPhaseSequenceRepository(IPhaseSequenceRepository, BaseArangoRepository):
    def __init__(self, db: StandardDatabase) -> None:
        # Custom-AQL-only repository over several phase collections; never uses
        # the typed base CRUD. Explicit raw opt-in satisfies the fail-fast guard
        # for this legitimately unbound repository (FR-002 A3).
        BaseArangoRepository.__init__(self, db, col.PHASE_DEFINITIONS, raw=True)

    # ── PhaseDefinition ──

    def get_all_definitions(
        self,
        offset: int,
        limit: int,
        name_filter: str | None = None,
    ) -> tuple[list[PhaseDefinition], int]:
        items = self.list_definitions_window(offset, limit, name_filter)
        filt, bind_vars = self._definitions_filter(name_filter)
        count_query = f"FOR doc IN {col.PHASE_DEFINITIONS} {filt} COLLECT WITH COUNT INTO total RETURN total"
        count_cursor = self._db.aql.execute(count_query, bind_vars=bind_vars)
        total = next(count_cursor, 0)
        return items, total

    def list_definitions_window(
        self,
        offset: int,
        limit: int,
        name_filter: str | None = None,
    ) -> list[PhaseDefinition]:
        """The page of :meth:`get_all_definitions` without its count query (MT-035, #2131)."""
        filt, bind_vars = self._definitions_filter(name_filter)
        # ``_key`` breaks name ties so a pager walks a total order (BACKEND.md §6.4).
        query = f"FOR doc IN {col.PHASE_DEFINITIONS} {filt} SORT doc.name, doc._key LIMIT @offset, @limit RETURN doc"
        page_vars: dict[str, Any] = {**bind_vars, "offset": offset, "limit": limit}
        cursor = self._db.aql.execute(query, bind_vars=page_vars)
        return [PhaseDefinition(**self._from_doc(doc)) for doc in cursor]

    @staticmethod
    def _definitions_filter(name_filter: str | None) -> tuple[str, dict[str, Any]]:
        if not name_filter:
            return "", {}
        return "FILTER LIKE(doc.name, @name_filter, true)", {"name_filter": f"%{escape_aql_like(name_filter)}%"}

    def get_definition_by_key(self, key: str) -> PhaseDefinition | None:
        doc = get_document(self._db.collection(col.PHASE_DEFINITIONS), key)
        return PhaseDefinition(**self._from_doc(doc)) if doc else None

    def get_definition_by_name(self, name: str) -> PhaseDefinition | None:
        query = f"FOR doc IN {col.PHASE_DEFINITIONS} FILTER doc.name == @name LIMIT 1 RETURN doc"
        cursor = self._db.aql.execute(query, bind_vars={"name": name})
        doc = next(cursor, None)
        return PhaseDefinition(**self._from_doc(doc)) if doc else None

    def create_definition(self, defn: PhaseDefinition) -> PhaseDefinition:
        coll = self._db.collection(col.PHASE_DEFINITIONS)
        data = self._to_doc(defn)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        result = coll.insert(data, return_new=True)
        return PhaseDefinition(**self._from_doc(result["new"]))

    def update_definition(self, key: str, defn: PhaseDefinition) -> PhaseDefinition:
        coll = self._db.collection(col.PHASE_DEFINITIONS)
        data = self._to_doc(defn)
        data["updated_at"] = self._now()
        result = coll.update({"_key": key, **data}, return_new=True)
        return PhaseDefinition(**self._from_doc(result["new"]))

    def delete_definition(self, key: str) -> bool:
        try:
            self._db.collection(col.PHASE_DEFINITIONS).delete(key)
            return True
        except Exception:
            return False

    def get_definition_usage_count(self, key: str) -> int:
        query = (
            f"FOR doc IN {col.PHASE_SEQUENCE_ENTRIES} "
            f"FILTER doc.phase_definition_key == @key "
            f"COLLECT WITH COUNT INTO total RETURN total"
        )
        cursor = self._db.aql.execute(query, bind_vars={"key": key})
        return next(cursor, 0)

    def get_sequences_for_definition(self, key: str) -> list[PhaseSequence]:
        """Return all PhaseSequences that contain entries referencing this definition."""
        query = (
            f"FOR entry IN {col.PHASE_SEQUENCE_ENTRIES} "
            f"FILTER entry.phase_definition_key == @key "
            f"LET seq = DOCUMENT({col.PHASE_SEQUENCES}, entry.phase_sequence_key) "
            f"FILTER seq != null "
            f"COLLECT s = seq "
            f"RETURN s"
        )
        cursor = self._db.aql.execute(query, bind_vars={"key": key})
        return [PhaseSequence(**self._from_doc(doc)) for doc in cursor]

    # ── PhaseSequence ──

    def get_sequence_by_species(self, species_key: str) -> PhaseSequence | None:
        """Find the PhaseSequence linked to a species via HAS_PHASE_SEQUENCE edge."""
        query = (
            f"FOR v, e IN 1..1 OUTBOUND @species_id {col.HAS_PHASE_SEQUENCE} FILTER v != null "
            f"RETURN MERGE(v, {{ entry_overrides: e.entry_overrides || {{}} }})"
        )
        species_id = f"{col.SPECIES}/{species_key}"
        cursor = self._db.aql.execute(query, bind_vars={"species_id": species_id})
        doc = next(cursor, None)
        return PhaseSequence(**self._from_doc(doc)) if doc else None

    def get_premature_bolting_phases(self, species_key: str, *, tenant_key: str) -> list[str]:
        # The rule of SpeciesService.get_species: the tenant's own species, a global one, or a granted one.
        readable, tenant_vars = tenant_union_with_grants_predicate(tenant_key)
        query = (
            f"FOR doc IN {col.SPECIES} FILTER doc._key == @key AND {readable} RETURN doc.premature_bolting_from_phases"
        )
        cursor = self._db.aql.execute(query, bind_vars={"key": species_key, **tenant_vars})
        phases: list[str] | None = next(cast(Cursor, cursor), None)
        return phases or []

    def set_species_sequence(self, species_key: str, seq_key: str, *, bound_by: str = BOUND_BY_RESOLVER) -> str | None:
        """Re-point the species' HAS_PHASE_SEQUENCE edge at ``seq_key`` (issue #949).

        Every outbound edge is removed first so the species keeps exactly one
        binding — :meth:`get_sequence_by_species` takes the first vertex it finds,
        so a second edge would make resolution order-dependent and therefore
        unstable. Returns the previously bound sequence key, or ``None``.

        ``bound_by`` records **who** decided this binding (#1146). A reconciliation
        pass has to be able to tell a machine binding it may correct from a human
        one it must not touch, and the edge is the only place that fact can live:
        ``LifecycleConfig.phase_sequence_key`` answers a different question (*what
        does the master data declare*) and is null on exactly the species that
        motivated this — `Yucca gigantea` carries a wrong edge and a null field.

        Recorded now rather than when overrides become writable, because the
        moment #1099's silent drop is fixed, a repair pass with no provenance
        would start reverting deliberate user choices with nothing to warn it.
        """
        species_id = f"{col.SPECIES}/{species_key}"
        previous = self.get_sequence_by_species(species_key)
        data: dict[str, Any] = {"bound_by": bound_by, "bound_at": datetime.now(UTC).isoformat()}
        # The overrides (#3402) belong to the entries of one sequence: kept on a re-bind to the same one, else dropped.
        if previous is not None and previous.key == seq_key and previous.entry_overrides:
            data["entry_overrides"] = self._override_data(previous.entry_overrides)
        self.delete_edges(col.HAS_PHASE_SEQUENCE, from_id=species_id)
        self.create_edge(
            col.HAS_PHASE_SEQUENCE,
            species_id,
            f"{col.PHASE_SEQUENCES}/{seq_key}",
            data=data,
        )
        return previous.key if previous else None

    @staticmethod
    def _override_data(overrides: Mapping[str, PhaseEntryOverride]) -> dict[str, dict[str, Any]]:
        return {phase: override.model_dump(exclude_none=True) for phase, override in overrides.items()}

    def set_entry_overrides(self, species_key: str, seq_key: str, overrides: Mapping[str, PhaseEntryOverride]) -> bool:
        # ``mergeObjects: false``: a phase or value no longer stated must go, not survive in the stored object.
        query = f"""
        FOR e IN {col.HAS_PHASE_SEQUENCE}
          FILTER e._from == @species AND e._to == @sequence AND e.bound_by != @manual
          FILTER (e.entry_overrides || {{}}) != @overrides
          UPDATE e WITH {{ entry_overrides: @overrides }} IN {col.HAS_PHASE_SEQUENCE} OPTIONS {{ mergeObjects: false }}
          RETURN 1
        """
        bind_vars: dict[str, Any] = {
            "species": f"{col.SPECIES}/{species_key}",
            "sequence": f"{col.PHASE_SEQUENCES}/{seq_key}",
            "manual": BOUND_BY_MANUAL,
            "overrides": self._override_data(overrides),
        }
        return next(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars)), None) is not None

    def clear_entry_overrides_except(self, scientific_names: Collection[str]) -> int:
        query = f"""
        FOR e IN {col.HAS_PHASE_SEQUENCE}
          FILTER e.entry_overrides != null AND e.entry_overrides != {{}} AND e.bound_by != @manual
          LET species = DOCUMENT(e._from)
          FILTER species != null AND (species.tenant_key == null OR species.tenant_key == "")
          FILTER species.scientific_name NOT IN @names
          UPDATE e WITH {{ entry_overrides: null }} IN {col.HAS_PHASE_SEQUENCE} OPTIONS {{ keepNull: false }}
          RETURN 1
        """
        bind_vars: dict[str, Any] = {"manual": BOUND_BY_MANUAL, "names": sorted(scientific_names)}
        return len(list(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))))

    def get_species_for_sequence(self, seq_key: str, *, tenant_key: str) -> list[dict]:
        """Species linked to a PhaseSequence via HAS_PHASE_SEQUENCE, visible to ``tenant_key`` (#2102).

        The binder gives a tenant-owned species its edge too, so the traversal
        reaches the private species of every tenant; the vertex is filtered with
        the masterdata read rule — global, the caller's own, or granted to it — as
        the species catalogue's own reads are. An empty ``tenant_key`` yields the
        global species only.
        """
        predicate, predicate_vars = tenant_union_with_grants_predicate(tenant_key, doc_var="v")
        query = (
            f"FOR v, e IN 1..1 INBOUND @seq_id {col.HAS_PHASE_SEQUENCE} "
            f"FILTER v != null AND {predicate} "
            f"RETURN {{ key: v._key, scientific_name: v.scientific_name, "
            f"common_names: v.common_names || [], common_names_i18n: v.common_names_i18n || {{}}, "
            f"entry_overrides: e.entry_overrides || {{}} }}"
        )
        seq_id = f"{col.PHASE_SEQUENCES}/{seq_key}"
        return list(self._db.aql.execute(query, bind_vars={"seq_id": seq_id, **predicate_vars}))

    def get_all_sequences(
        self,
        offset: int,
        limit: int,
    ) -> tuple[list[PhaseSequence], int]:
        items = self.list_sequences_window(offset, limit)
        count_query = f"FOR doc IN {col.PHASE_SEQUENCES} COLLECT WITH COUNT INTO total RETURN total"
        count_cursor = self._db.aql.execute(count_query)
        total = next(count_cursor, 0)
        return items, total

    def list_sequences_window(self, offset: int, limit: int) -> list[PhaseSequence]:
        """The page of :meth:`get_all_sequences` without its count query (MT-035, #2131)."""
        # ``_key`` breaks name ties: names are not unique, and paging (read_all_pages,
        # #2025) is only sound over a total order.
        query = f"FOR doc IN {col.PHASE_SEQUENCES} SORT doc.name, doc._key LIMIT @offset, @limit RETURN doc"
        cursor = self._db.aql.execute(query, bind_vars={"offset": offset, "limit": limit})
        return [PhaseSequence(**self._from_doc(doc)) for doc in cursor]

    def get_sequence_by_key(self, key: str) -> PhaseSequence | None:
        doc = get_document(self._db.collection(col.PHASE_SEQUENCES), key)
        return PhaseSequence(**self._from_doc(doc)) if doc else None

    def create_sequence(self, seq: PhaseSequence) -> PhaseSequence:
        coll = self._db.collection(col.PHASE_SEQUENCES)
        data = self._to_doc(seq)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        result = self._write_row(col.PHASE_SEQUENCES, data, lambda row: coll.insert(row, return_new=True), model=seq)
        created = PhaseSequence(**self._from_doc(result["new"]))
        if seq.species_key:
            self.create_edge(
                col.HAS_PHASE_SEQUENCE,
                f"{col.SPECIES}/{seq.species_key}",
                f"{col.PHASE_SEQUENCES}/{created.key}",
            )
        return created

    def update_sequence(self, key: str, seq: PhaseSequence) -> PhaseSequence:
        coll = self._db.collection(col.PHASE_SEQUENCES)
        data = self._to_doc(seq)
        data["updated_at"] = self._now()
        result = self._write_row(
            col.PHASE_SEQUENCES,
            data,
            lambda row: coll.update({"_key": key, **row}, return_new=True),
            key=key,
            model=seq,
        )
        return PhaseSequence(**self._from_doc(result["new"]))

    def delete_sequence(self, key: str) -> bool:
        seq_id = f"{col.PHASE_SEQUENCES}/{key}"

        # Cascade delete: remove all entries and their edges
        entries_query = f"FOR doc IN {col.PHASE_SEQUENCE_ENTRIES} FILTER doc.phase_sequence_key == @key RETURN doc._key"
        entry_cursor = self._db.aql.execute(entries_query, bind_vars={"key": key})
        entry_keys = list(entry_cursor)

        for entry_key in entry_keys:
            entry_id = f"{col.PHASE_SEQUENCE_ENTRIES}/{entry_key}"
            # Delete entry_uses_definition edges
            edge_query = (
                f"FOR e IN {col.ENTRY_USES_DEFINITION} "
                f"FILTER e._from == @entry_id "
                f"REMOVE e IN {col.ENTRY_USES_DEFINITION}"
            )
            self._db.aql.execute(edge_query, bind_vars={"entry_id": entry_id})

        # Delete seq_has_entry edges from this sequence
        edge_query = f"FOR e IN {col.SEQ_HAS_ENTRY} FILTER e._from == @seq_id REMOVE e IN {col.SEQ_HAS_ENTRY}"
        self._db.aql.execute(edge_query, bind_vars={"seq_id": seq_id})

        # Delete all entry documents
        delete_entries_query = (
            f"FOR doc IN {col.PHASE_SEQUENCE_ENTRIES} "
            f"FILTER doc.phase_sequence_key == @key "
            f"REMOVE doc IN {col.PHASE_SEQUENCE_ENTRIES}"
        )
        self._db.aql.execute(delete_entries_query, bind_vars={"key": key})

        # Delete the sequence itself
        try:
            self._db.collection(col.PHASE_SEQUENCES).delete(key)
            return True
        except Exception:
            return False

    def get_sequence_usage_count(self, key: str) -> int:
        """Count references to this sequence in workflow_templates and lifecycle_configs."""
        query = (
            f"LET wf_count = LENGTH("
            f"  FOR doc IN {col.WORKFLOW_TEMPLATES} "
            f"  FILTER doc.phase_sequence_key == @key RETURN 1"
            f") "
            f"LET lc_count = LENGTH("
            f"  FOR doc IN {col.LIFECYCLE_CONFIGS} "
            f"  FILTER doc.phase_sequence_key == @key RETURN 1"
            f") "
            f"RETURN wf_count + lc_count"
        )
        cursor = self._db.aql.execute(query, bind_vars={"key": key})
        return next(cursor, 0)

    def clone_sequence(self, source_key: str, new_name: str) -> PhaseSequence:
        """Clone a sequence and its ordered entries into a new editable copy.

        The copy carries over all sequence metadata and every entry (with its overrides,
        terminal/harvest/recurring flags and order), but is always ``is_system=False`` so
        it is fully editable. The ``HAS_PHASE_SEQUENCE`` species edge is deliberately not
        duplicated: the source's ``species_key`` is preserved as metadata, yet the species
        keeps resolving to its original (system) sequence to avoid an ambiguous link.
        """
        source = self.get_sequence_by_key(source_key)
        if source is None:
            raise ValueError(f"Source phase sequence '{source_key}' not found")

        new_seq = PhaseSequence(
            name=new_name,
            display_name=source.display_name,
            display_name_de=source.display_name_de,
            description=source.description,
            description_de=source.description_de,
            species_key=source.species_key,
            cycle_type=source.cycle_type,
            is_repeating=source.is_repeating,
            cycle_restart_entry_order=source.cycle_restart_entry_order,
            typical_lifespan_years=source.typical_lifespan_years,
            dormancy_required=source.dormancy_required,
            vernalization_required=source.vernalization_required,
            vernalization_min_days=source.vernalization_min_days,
            photoperiod_type=source.photoperiod_type,
            critical_day_length_hours=source.critical_day_length_hours,
            is_system=False,
            tags=list(source.tags),
        )

        # Insert the sequence document directly (no species edge — see docstring).
        coll = self._db.collection(col.PHASE_SEQUENCES)
        data = self._to_doc(new_seq)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        result = self._write_row(
            col.PHASE_SEQUENCES, data, lambda row: coll.insert(row, return_new=True), model=new_seq
        )
        created = PhaseSequence(**self._from_doc(result["new"]))

        # Clone every entry in order; create_entry rebuilds the graph edges.
        for entry in self.get_entries_for_sequence(source_key):
            self.create_entry(
                PhaseSequenceEntry(
                    phase_sequence_key=created.key or "",
                    phase_definition_key=entry.phase_definition_key,
                    sequence_order=entry.sequence_order,
                    override_duration_days=entry.override_duration_days,
                    is_terminal=entry.is_terminal,
                    allows_harvest=entry.allows_harvest,
                    is_recurring=entry.is_recurring,
                    is_off_path=entry.is_off_path,
                )
            )

        return created

    # ── PhaseSequenceEntry ──

    def get_entries_for_sequence(self, seq_key: str) -> list[PhaseSequenceEntry]:
        query = (
            f"FOR doc IN {col.PHASE_SEQUENCE_ENTRIES} "
            f"FILTER doc.phase_sequence_key == @seq_key "
            f"SORT doc.sequence_order "
            f"RETURN doc"
        )
        cursor = self._db.aql.execute(query, bind_vars={"seq_key": seq_key})
        return [PhaseSequenceEntry(**self._from_doc(doc)) for doc in cursor]

    def get_entry_by_key(self, key: str) -> PhaseSequenceEntry | None:
        doc = get_document(self._db.collection(col.PHASE_SEQUENCE_ENTRIES), key)
        return PhaseSequenceEntry(**self._from_doc(doc)) if doc else None

    def create_entry(self, entry: PhaseSequenceEntry) -> PhaseSequenceEntry:
        coll = self._db.collection(col.PHASE_SEQUENCE_ENTRIES)
        data = self._to_doc(entry)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        result = self._write_row(
            col.PHASE_SEQUENCE_ENTRIES, data, lambda row: coll.insert(row, return_new=True), model=entry
        )
        created = PhaseSequenceEntry(**self._from_doc(result["new"]))

        # Create edges: sequence → entry, entry → definition
        if entry.phase_sequence_key:
            self.create_edge(
                col.SEQ_HAS_ENTRY,
                f"{col.PHASE_SEQUENCES}/{entry.phase_sequence_key}",
                f"{col.PHASE_SEQUENCE_ENTRIES}/{created.key}",
            )
        if entry.phase_definition_key:
            self.create_edge(
                col.ENTRY_USES_DEFINITION,
                f"{col.PHASE_SEQUENCE_ENTRIES}/{created.key}",
                f"{col.PHASE_DEFINITIONS}/{entry.phase_definition_key}",
            )

        return created

    def update_entry(self, key: str, entry: PhaseSequenceEntry) -> PhaseSequenceEntry:
        coll = self._db.collection(col.PHASE_SEQUENCE_ENTRIES)
        data = self._to_doc(entry)
        data["updated_at"] = self._now()
        result = self._write_row(
            col.PHASE_SEQUENCE_ENTRIES,
            data,
            lambda row: coll.update({"_key": key, **row}, return_new=True),
            key=key,
            model=entry,
        )
        return PhaseSequenceEntry(**self._from_doc(result["new"]))

    def delete_entry(self, key: str) -> bool:
        entry_id = f"{col.PHASE_SEQUENCE_ENTRIES}/{key}"

        # Delete edges first
        for edge_col in [col.ENTRY_USES_DEFINITION]:
            query = f"FOR e IN {edge_col} FILTER e._from == @entry_id REMOVE e IN {edge_col}"
            self._db.aql.execute(query, bind_vars={"entry_id": entry_id})

        for edge_col in [col.SEQ_HAS_ENTRY]:
            query = f"FOR e IN {edge_col} FILTER e._to == @entry_id REMOVE e IN {edge_col}"
            self._db.aql.execute(query, bind_vars={"entry_id": entry_id})

        try:
            self._db.collection(col.PHASE_SEQUENCE_ENTRIES).delete(key)
            return True
        except Exception:
            return False

    def reorder_entries(
        self,
        seq_key: str,
        orders: list[dict],
    ) -> list[PhaseSequenceEntry]:
        coll = self._db.collection(col.PHASE_SEQUENCE_ENTRIES)
        now = self._now()
        for item in orders:
            coll.update(
                {
                    "_key": item["key"],
                    "sequence_order": item["sequence_order"],
                    "updated_at": now,
                }
            )
        return self.get_entries_for_sequence(seq_key)
