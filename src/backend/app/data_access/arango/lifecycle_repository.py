from collections.abc import Collection
from typing import Any, ClassVar, Final, cast

from arango.aql import AQL
from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError, DocumentUpdateError

from app.common.exceptions import CatalogueEntryInUseError, NotFoundError, WriteConflictError
from app.common.source_changes import SourceAction, SourceChange
from app.common.types import PhaseKey, PlantID, ProfileKey
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.conflicts import conflict_error_for, is_document_not_found
from app.data_access.arango.species_phases import growth_phase_named, growth_phase_of, phase_names_of_species
from app.data_access.arango.species_tree import BELOW_A_SPECIES, NAMED_BY_FIELD, count_users_outside
from app.data_access.arango.transactions import (
    StreamTransaction,
    TransactionAql,
    lock_timeout_as_conflict,
    stream_transaction,
)
from app.domain.interfaces.phase_repository import IPhaseRepository
from app.domain.models.lifecycle import GrowthPhase, LifecycleConfig
from app.domain.models.phase import (
    NutrientProfile,
    PhaseHistory,
    PhaseTransitionRule,
    RequirementProfile,
)

#: What the deletion of a phase writes.
_PHASE_WRITE: Final = (
    col.GROWTH_PHASES,
    col.REQUIREMENT_PROFILES,
    col.NUTRIENT_PROFILES,
    col.PHASE_TRANSITION_RULES,
    col.CONSISTS_OF,
    col.NEXT_PHASE,
    col.REQUIRES_PROFILE,
    col.USES_NUTRIENTS,
    col.GOVERNED_BY,
)


class _PhaseHistoryRepository(BaseArangoRepository[PhaseHistory]):
    """The ``phase_histories`` collection, with full-replace null semantics (#1516).

    A dedicated class rather than a bare ``BaseArangoRepository`` instance because
    :attr:`BaseArangoRepository._update_is_full_replace` is a ``ClassVar`` — the
    null semantics belong to the collection, not to one call site.

    **What it repairs.** In the inherited merge mode a ``None`` never reached the
    store, so:

    * ``PhaseService.delete_phase_history`` reopens the previous phase by nulling
      ``exited_at`` and ``actual_duration_days`` — the reopened phase stayed
      closed, while its sibling clears on the ``PlantInstance``
      (``current_phase_key`` / ``current_phase_started_at``) *did* land because
      ``ArangoPlantInstanceRepository`` is already full-replace. That is why the
      function looked half-correct.
    * ``PhaseService.update_phase_history_dates`` and
      ``PlantingRunService.batch_update_phase_dates`` null
      ``actual_duration_days`` when the exit date is removed — the duration
      computed from the deleted exit date stayed.

    **Since #3440 an update goes through** :meth:`write_changes`, which writes only what the caller changed, a cleared
    field as an explicit ``null``. The flag still holds for the inherited :meth:`update`.

    **Every writer starts from the stored entry**, so none can lose a field it
    never mentioned (measured 2026-09-18 over all five ``update_phase_history``
    call sites): the three above load through ``get_phase_history`` and mutate
    attributes, and the two in ``PhaseTransitionEngine`` (``transition`` and
    ``terminate``) derive their model with ``model_copy(update=...)`` off the
    stored one — which is what #1516 changed them to. They used to re-list ten
    fields into a fresh :class:`PhaseHistory`, and that list had already drifted:
    ``performance_score`` was missing from it, so under full-replace closing a
    phase would have erased it — measured per field, against the engine's own call,
    in ``tests/unit/domain/engines/test_phase_history_close_carries_the_whole_entry.py``.

    Shaped like every other repository in this package (#1525 SCR-013): bound model on
    the class, collection name in ``__init__``, so a caller cannot construct it
    against the wrong collection.
    """

    _model_cls = PhaseHistory
    _update_is_full_replace = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.PHASE_HISTORIES)

    def write_changes(
        self, key: str, history: PhaseHistory, *, before: PhaseHistory, aql: AQL | TransactionAql | None = None
    ) -> PhaseHistory:
        """Write the fields that differ from ``before``, if the entry is still open or closed as it was read (#3440).

        One statement decides and writes, so a run transition undone in between is seen or conflicts. ``aql`` runs it
        inside the transaction of the caller. A cleared field is removed, as the full write of the repository does.
        """
        read = before.model_dump(by_alias=True, mode="json")
        changed = {
            name: value for name, value in self._to_doc(history, exclude_none=False).items() if value != read[name]
        }
        query = """
        FOR entry IN @@histories
          FILTER entry._key == @key AND entry.undone_at == null AND (entry.exited_at == null) == @was_open
          UPDATE entry WITH @changed IN @@histories OPTIONS {keepNull: false}
          RETURN NEW
        """
        changes = {**changed, "updated_at": self._now()}
        stored = self._unchanged_row(aql, query, key, before, changed=changes)
        self._report_history(
            SourceAction.EDITED, key, aql, stored, {**stored, **{name: read[name] for name in changed}}
        )
        return PhaseHistory(**self._from_doc(stored))

    def delete_unchanged(self, key: str, *, before: PhaseHistory, aql: AQL | TransactionAql) -> None:
        """Remove the entry under the condition of :meth:`write_changes`."""
        query = """
        FOR entry IN @@histories
          FILTER entry._key == @key AND entry.undone_at == null AND (entry.exited_at == null) == @was_open
          REMOVE entry IN @@histories
          RETURN OLD
        """
        self._unchanged_row(aql, query, key, before)
        self._report_history(SourceAction.DELETED, key, aql)

    def _report_history(
        self,
        action: SourceAction,
        key: str,
        aql: AQL | TransactionAql | None,
        document: dict[str, Any] | None = None,
        previous: dict[str, Any] | None = None,
    ) -> None:
        """Report the write, inside a transaction only once it is committed (REQ-055 PS-EVT-015)."""
        if isinstance(aql, TransactionAql):
            aql.report_change(SourceChange(col.PHASE_HISTORIES, key, action, document, previous))
        else:
            self._report_change(action, key, document, previous)

    def _unchanged_row(
        self, aql: AQL | TransactionAql | None, query: str, key: str, before: PhaseHistory, **values: Any
    ) -> dict[str, Any]:
        """Run a statement that writes the entry only as it was read; the row it answers, else 409 or 404."""
        bind_vars: dict[str, Any] = {
            "@histories": col.PHASE_HISTORIES,
            "key": key,
            "was_open": before.exited_at is None,
            **values,
        }
        try:
            stored = next(cast(Cursor, (aql or self._db.aql).execute(query, bind_vars=bind_vars)), None)
        except AQLQueryExecuteError as error:
            conflict = conflict_error_for(error, entity=col.PHASE_HISTORIES)
            if conflict is None:
                raise
            raise conflict from error
        if stored is None:
            self.get_or_raise(key)
            raise WriteConflictError(col.PHASE_HISTORIES, "the entry was closed, reopened or undone concurrently")
        return cast(dict[str, Any], stored)


class _RequirementProfileRepository(BaseArangoRepository[RequirementProfile]):
    """The ``requirement_profiles`` collection, whose editable optional targets can be cleared (#3417).

    In the inherited merge mode a ``None`` never reaches the store, so a phase kept the target its Steckbrief does not
    state. Not full-replace: the ``PUT`` body carries neither ``vpd_threshold_kpa`` nor the other physiology fields, so
    a full replace would erase them on every save in the profile editor. Only the fields the editor and the seed files
    can empty are written as an explicit ``null``, and only when the caller set them: a ``None`` nobody set
    (``model_fields_set``) means "not mentioned" and leaves the stored value alone.
    """

    _model_cls = RequirementProfile
    _CLEARABLE: ClassVar[tuple[str, ...]] = ("vpd_target_kpa", "co2_ppm", "irrigation_frequency_days")

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.REQUIREMENT_PROFILES)

    def update(self, key: str, model: RequirementProfile) -> RequirementProfile:
        cleared = {
            name: None for name in self._CLEARABLE if name in model.model_fields_set and getattr(model, name) is None
        }
        updated: RequirementProfile = self._wrap(self._update_doc(key, model, merged=cleared))
        return updated


class ArangoLifecycleRepository(BaseArangoRepository[LifecycleConfig], IPhaseRepository):
    _model_cls = LifecycleConfig

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.LIFECYCLE_CONFIGS)
        self._phases = BaseArangoRepository[GrowthPhase](db, col.GROWTH_PHASES, GrowthPhase)
        self._requirement_profiles = _RequirementProfileRepository(db)
        self._nutrient_profiles = BaseArangoRepository[NutrientProfile](db, col.NUTRIENT_PROFILES, NutrientProfile)
        self._transition_rules = BaseArangoRepository[PhaseTransitionRule](
            db, col.PHASE_TRANSITION_RULES, PhaseTransitionRule
        )
        self._phase_histories = _PhaseHistoryRepository(db)

    # ── Lifecycle CRUD ────────────────────────────────────────────────

    def get_lifecycle_by_key(self, key: str) -> LifecycleConfig | None:
        return super().get_by_key(key)

    def get_lifecycle_or_raise(self, key: str) -> LifecycleConfig:
        return super().get_or_raise(key)

    def get_lifecycle_by_species(self, species_key: str) -> LifecycleConfig | None:
        results = self.get_edges(col.HAS_LIFECYCLE, f"{col.SPECIES}/{species_key}", direction="outbound")
        if not results:
            return None
        return LifecycleConfig(**self._from_doc(results[0]["vertex"]))

    def create_lifecycle(self, config: LifecycleConfig) -> LifecycleConfig:
        created = super().create(config)
        if config.species_key:
            species_id = f"{col.SPECIES}/{config.species_key}"
            lifecycle_id = f"{col.LIFECYCLE_CONFIGS}/{created.key}"
            self.create_edge(col.HAS_LIFECYCLE, species_id, lifecycle_id)
        return created

    def update_lifecycle(self, key: str, config: LifecycleConfig) -> LifecycleConfig:
        return super().update(key, config)

    # ── Growth Phase CRUD ─────────────────────────────────────────────

    def get_phases_by_lifecycle(self, lifecycle_key: str) -> list[GrowthPhase]:
        lifecycle_id = f"{col.LIFECYCLE_CONFIGS}/{lifecycle_key}"
        results = self.get_edges(col.CONSISTS_OF, lifecycle_id, direction="outbound")
        phases = [GrowthPhase(**self._from_doc(r["vertex"])) for r in results if r["vertex"] is not None]
        return sorted(phases, key=lambda p: p.sequence_order)

    def get_phase_by_key(self, key: PhaseKey) -> GrowthPhase | None:
        return self._phases.get_by_key(key)

    def get_phase_names(self, keys: Collection[PhaseKey]) -> dict[PhaseKey, str]:
        """The names of the growth phases among ``keys`` in one statement (#2489), by primary index.

        ``DOCUMENT`` answers ``null`` for an absent key and for a string that is no valid document key, so an entry
        key of a phase sequence simply drops out.
        """
        wanted = sorted({key for key in keys if key})
        if not wanted:
            return {}
        query = """
        FOR k IN @keys
          LET phase = DOCUMENT(@phases, k)
          FILTER phase != null AND IS_STRING(phase.name) AND phase.name != ""
          RETURN {key: k, name: phase.name}
        """
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars={"phases": col.GROWTH_PHASES, "keys": wanted}))
        return {row["key"]: row["name"] for row in cursor}

    def get_phase_or_raise(self, key: PhaseKey) -> GrowthPhase:
        return self._phases.get_or_raise(key)

    def create_phase(self, phase: GrowthPhase) -> GrowthPhase:
        created_phase = self._phases.create(phase)
        if phase.lifecycle_key:
            lifecycle_id = f"{col.LIFECYCLE_CONFIGS}/{phase.lifecycle_key}"
            phase_id = f"{col.GROWTH_PHASES}/{created_phase.key}"
            self.create_edge(col.CONSISTS_OF, lifecycle_id, phase_id)
        return created_phase

    def update_phase(self, key: PhaseKey, phase: GrowthPhase) -> GrowthPhase:
        return self._phases.update(key, phase)

    def delete_phase(self, key: PhaseKey, *, refuse_used: bool = False) -> bool:
        """Delete the phase with what it alone owns, in one transaction.

        Args:
            refuse_used: Refuse while a plant, a run or a history names it. Counted in the same transaction, which
                waits for every writer of such a row first and keeps the next one out. A seed that replaces the phases
                of a shared species leaves it ``False``.

        Raises:
            CatalogueEntryInUseError: ``refuse_used`` and somebody uses it.
        """
        phase_id = f"{col.GROWTH_PHASES}/{key}"
        naming = sorted({source for source, _field, target in NAMED_BY_FIELD if target == col.GROWTH_PHASES})
        with (
            lock_timeout_as_conflict("GrowthPhase"),
            stream_transaction(
                self._db,
                write=_PHASE_WRITE,
                exclusive=[name for name in naming if name not in BELOW_A_SPECIES] if refuse_used else [],
                entity="GrowthPhase",
                allow_implicit=True,
            ) as txn,
        ):
            if refuse_used and (users := count_users_outside(txn, phase_id)):
                raise CatalogueEntryInUseError("GrowthPhase", users)
            return ArangoLifecycleRepository._remove_phase(type(self)(cast(StandardDatabase, txn)), key)

    def _remove_phase(self, key: PhaseKey) -> bool:
        """The steps of :meth:`delete_phase`, on the repository bound to its transaction."""
        phase_id = f"{col.GROWTH_PHASES}/{key}"
        # The phase's requirement and nutrient profiles are its children (the erasure
        # inventory says so: "children of a growth phase") and go with it. Detaching
        # only the edges left them behind unreachable — 155 orphans of each on a fresh
        # install, and 5 more on every boot while two seeds traded one species' phases
        # (#2002). Which profiles are owned is read FIRST: the edges say so.
        #
        # A transition rule is its first phase's (``from_phase_key``, edge ``governed_by``)
        # and goes the same way: left behind, no garden owned it and no deletion found it
        # (F-62, #3393). A rule that ends at the phase leads nowhere without it and goes too,
        # whichever phase it starts from (REQ-001 §3, as when a duplicated phase is removed).
        owned = self._owned_child_ids(key, phase_id)
        ending = self._rules_ending_at(key)
        self.delete_edges(col.CONSISTS_OF, phase_id, direction="inbound")
        # `next_phase` is a chain (`create_transition_rule` writes
        # from_phase → to_phase), so a phase in the middle carries one edge on each
        # end. Detaching only the outbound half left the predecessor's edge pointing
        # at a deleted document — the #1535 defect, found here by the R5 rule of
        # `tests/unit/guards/test_arango_call_surface_scoping.py` (#1573 review
        # SCR-001).
        self.delete_edges(col.NEXT_PHASE, vertex_id=phase_id, direction="any")
        self.delete_edges(col.REQUIRES_PROFILE, from_id=phase_id)
        self.delete_edges(col.USES_NUTRIENTS, from_id=phase_id)
        self.delete_edges(col.GOVERNED_BY, from_id=phase_id)
        for rule in ending:
            self.delete_edges(col.GOVERNED_BY, vertex_id=f"{col.PHASE_TRANSITION_RULES}/{rule}", direction="inbound")
        owned["rules"] = sorted({*owned["rules"], *ending})
        self._remove_unreferenced_children(owned)
        # Not ``self._phases.delete``: that answers a refused removal with ``False``, and the rest would be committed.
        return self._db.collection(col.GROWTH_PHASES).delete(key, ignore_missing=True) is not False

    def _rules_ending_at(self, key: PhaseKey) -> list[str]:
        cursor = self._db.aql.execute(
            "FOR r IN @@rules FILTER r.to_phase_key == @key RETURN r._key",
            bind_vars={"@rules": col.PHASE_TRANSITION_RULES, "key": key},
        )
        return [str(rule) for rule in cast(Cursor, cursor)]

    def _owned_child_ids(self, key: PhaseKey, phase_id: str) -> dict[str, list[str]]:
        """``{"req": ids, "nut": ids, "rules": ids}`` — what phase ``key`` alone owns (read-only).

        Owned means reached by this phase's own edge or naming it in ``phase_key``
        (a rule: ``from_phase_key``), the attribute written beside the edge, and reached by no
        other phase's edge, so a row some other phase still points at is kept.
        """
        cursor = self._db.aql.execute(
            """
            LET req = (
                FOR id IN UNION_DISTINCT(
                    (FOR e IN @@req_edges FILTER e._from == @phase_id RETURN e._to),
                    (FOR p IN @@req FILTER p.phase_key == @key RETURN p._id)
                )
                FILTER PARSE_IDENTIFIER(id).collection == @req_name
                FILTER LENGTH(FOR e IN @@req_edges FILTER e._to == id AND e._from != @phase_id LIMIT 1 RETURN 1) == 0
                RETURN PARSE_IDENTIFIER(id).key
            )
            LET nut = (
                FOR id IN UNION_DISTINCT(
                    (FOR e IN @@nut_edges FILTER e._from == @phase_id RETURN e._to),
                    (FOR p IN @@nut FILTER p.phase_key == @key RETURN p._id)
                )
                FILTER PARSE_IDENTIFIER(id).collection == @nut_name
                FILTER LENGTH(FOR e IN @@nut_edges FILTER e._to == id AND e._from != @phase_id LIMIT 1 RETURN 1) == 0
                RETURN PARSE_IDENTIFIER(id).key
            )
            LET rules = (
                FOR id IN UNION_DISTINCT(
                    (FOR e IN @@rule_edges FILTER e._from == @phase_id RETURN e._to),
                    (FOR r IN @@rules FILTER r.from_phase_key == @key RETURN r._id)
                )
                FILTER PARSE_IDENTIFIER(id).collection == @rules_name
                FILTER LENGTH(FOR e IN @@rule_edges FILTER e._to == id AND e._from != @phase_id LIMIT 1 RETURN 1) == 0
                RETURN PARSE_IDENTIFIER(id).key
            )
            RETURN {req: req, nut: nut, rules: rules}
            """,
            bind_vars={
                "@req": col.REQUIREMENT_PROFILES,
                "@req_edges": col.REQUIRES_PROFILE,
                "req_name": col.REQUIREMENT_PROFILES,
                "@nut": col.NUTRIENT_PROFILES,
                "@nut_edges": col.USES_NUTRIENTS,
                "nut_name": col.NUTRIENT_PROFILES,
                "@rules": col.PHASE_TRANSITION_RULES,
                "@rule_edges": col.GOVERNED_BY,
                "rules_name": col.PHASE_TRANSITION_RULES,
                "phase_id": phase_id,
                "key": key,
            },
        )
        owned: dict[str, list[str]] = next(iter(cursor), None) or {"req": [], "nut": [], "rules": []}
        return owned

    def _remove_unreferenced_children(self, owned: dict[str, list[str]]) -> None:
        """Remove the owned profiles and rules no edge reaches any more — one query, all three collections."""
        if not any(owned.values()):
            return
        self._db.aql.execute(
            """
            LET req = (
                FOR k IN @req_keys
                    FILTER LENGTH(FOR e IN @@req_edges FILTER e._to == CONCAT(@req_name, "/", k) LIMIT 1 RETURN 1) == 0
                    REMOVE k IN @@req OPTIONS { ignoreErrors: true }
            )
            LET nut = (
                FOR k IN @nut_keys
                    FILTER LENGTH(FOR e IN @@nut_edges FILTER e._to == CONCAT(@nut_name, "/", k) LIMIT 1 RETURN 1) == 0
                    REMOVE k IN @@nut OPTIONS { ignoreErrors: true }
            )
            LET rules = (
                FOR k IN @rule_keys
                    FILTER LENGTH(
                        FOR e IN @@rule_edges FILTER e._to == CONCAT(@rules_name, "/", k) LIMIT 1 RETURN 1
                    ) == 0
                    REMOVE k IN @@rules OPTIONS { ignoreErrors: true }
            )
            RETURN 1
            """,
            bind_vars={
                "req_keys": owned["req"],
                "nut_keys": owned["nut"],
                "rule_keys": owned["rules"],
                "@req": col.REQUIREMENT_PROFILES,
                "@req_edges": col.REQUIRES_PROFILE,
                "req_name": col.REQUIREMENT_PROFILES,
                "@nut": col.NUTRIENT_PROFILES,
                "@nut_edges": col.USES_NUTRIENTS,
                "nut_name": col.NUTRIENT_PROFILES,
                "@rules": col.PHASE_TRANSITION_RULES,
                "@rule_edges": col.GOVERNED_BY,
                "rules_name": col.PHASE_TRANSITION_RULES,
            },
        )

    def get_growth_phase_for_targets(
        self, phase_key: PhaseKey, *, species_key: str | None, tenant_key: str
    ) -> GrowthPhase | None:
        cursor = self._db.aql.execute(
            f"""
                    {growth_phase_of("@phase_key", "@species_key")}
                    RETURN growth_phase
            """,
            bind_vars={"phase_key": phase_key, "species_key": species_key, "tenant_key": tenant_key},
        )
        row = next(iter(cursor), None)
        return GrowthPhase(**self._from_doc(row)) if row else None

    def get_growth_phase_by_name(self, phase_name: str, *, species_key: str, tenant_key: str) -> GrowthPhase | None:
        cursor = self._db.aql.execute(
            f"""
                    {growth_phase_named("@phase_name", "@species_key")}
                    RETURN growth_phase
            """,
            bind_vars={"phase_name": phase_name, "species_key": species_key, "tenant_key": tenant_key},
        )
        row = next(iter(cast(Cursor, cursor)), None)
        return GrowthPhase(**self._from_doc(row)) if row else None

    def has_two_growth_phases_named(self, phase_name: str, *, species_key: str, tenant_key: str) -> bool:
        cursor = self._db.aql.execute(
            f"""
                    {growth_phase_named("@phase_name", "@species_key")}
                    RETURN LENGTH(candidates) > 1
            """,
            bind_vars={"phase_name": phase_name, "species_key": species_key, "tenant_key": tenant_key},
        )
        return bool(next(iter(cast(Cursor, cursor)), False))

    def get_phase_names_of_species(self, species_key: str, *, tenant_key: str) -> frozenset[str]:
        cursor = self._db.aql.execute(
            f"""
                    {phase_names_of_species("@species_key")}
                    FOR name IN phase_names
                        RETURN name
            """,
            bind_vars={"species_key": species_key, "tenant_key": tenant_key},
        )
        return frozenset(name for name in cast(Cursor, cursor) if name)

    def _first_profile(self, edges: str, phase_id: str) -> dict[str, Any] | None:
        """The phase's profile; of several the one with the lowest key, as the garden planner reads it (#3477)."""
        profiles = [row["vertex"] for row in self.get_edges(edges, phase_id, direction="outbound") if row["vertex"]]
        return min(profiles, key=lambda profile: str(profile["_key"]), default=None)

    def _with_its_phase[P: (RequirementProfile, NutrientProfile)](
        self, sent: P, stored: P, *, edges: str, collection: str
    ) -> P:
        """A profile stays with the phase it was created for.

        The edge beside ``phase_key`` is written once. A change that named another phase, or none, moved only the
        field: the phase kept reading the profile, while its garden's export and deletion did not find it (F-62). None
        keeps the stored phase, another one is refused; the phase the edge comes from is always accepted.
        """
        if not sent.phase_key or sent.phase_key == stored.phase_key:
            return sent.model_copy(update={"phase_key": stored.phase_key})
        profile_id = f"{collection}/{stored.key}"
        owners = {str(row["edge"]["_from"]) for row in self.get_edges(edges, profile_id, direction="inbound")}
        if f"{col.GROWTH_PHASES}/{sent.phase_key}" not in owners:
            raise NotFoundError(type(stored).__name__, stored.key or "")
        return sent

    # ── Requirement Profile ───────────────────────────────────────────

    def get_requirement_profile(self, phase_key: PhaseKey) -> RequirementProfile | None:
        phase_id = f"{col.GROWTH_PHASES}/{phase_key}"
        profile = self._first_profile(col.REQUIRES_PROFILE, phase_id)
        return RequirementProfile(**self._from_doc(profile)) if profile else None

    def create_requirement_profile(self, profile: RequirementProfile) -> RequirementProfile:
        created = self._requirement_profiles.create(profile)
        if profile.phase_key:
            phase_id = f"{col.GROWTH_PHASES}/{profile.phase_key}"
            profile_id = f"{col.REQUIREMENT_PROFILES}/{created.key}"
            self.create_edge(col.REQUIRES_PROFILE, phase_id, profile_id)
        return created

    def update_requirement_profile(self, key: ProfileKey, profile: RequirementProfile) -> RequirementProfile:
        return self._requirement_profiles.update(
            key,
            self._with_its_phase(
                profile,
                self._requirement_profiles.get_or_raise(key),
                edges=col.REQUIRES_PROFILE,
                collection=col.REQUIREMENT_PROFILES,
            ),
        )

    # ── Nutrient Profile ──────────────────────────────────────────────

    def get_nutrient_profile(self, phase_key: PhaseKey) -> NutrientProfile | None:
        phase_id = f"{col.GROWTH_PHASES}/{phase_key}"
        profile = self._first_profile(col.USES_NUTRIENTS, phase_id)
        return NutrientProfile(**self._from_doc(profile)) if profile else None

    def create_nutrient_profile(self, profile: NutrientProfile) -> NutrientProfile:
        created = self._nutrient_profiles.create(profile)
        if profile.phase_key:
            phase_id = f"{col.GROWTH_PHASES}/{profile.phase_key}"
            profile_id = f"{col.NUTRIENT_PROFILES}/{created.key}"
            self.create_edge(col.USES_NUTRIENTS, phase_id, profile_id)
        return created

    def update_nutrient_profile(self, key: ProfileKey, profile: NutrientProfile) -> NutrientProfile:
        return self._nutrient_profiles.update(
            key,
            self._with_its_phase(
                profile,
                self._nutrient_profiles.get_or_raise(key),
                edges=col.USES_NUTRIENTS,
                collection=col.NUTRIENT_PROFILES,
            ),
        )

    # ── Transition Rules ──────────────────────────────────────────────

    def get_transition_rules(self, from_phase_key: PhaseKey) -> list[PhaseTransitionRule]:
        phase_id = f"{col.GROWTH_PHASES}/{from_phase_key}"
        results = self.get_edges(col.GOVERNED_BY, phase_id, direction="outbound")
        return [PhaseTransitionRule(**self._from_doc(r["vertex"])) for r in results]

    def create_transition_rule(self, rule: PhaseTransitionRule) -> PhaseTransitionRule:
        created_rule = self._transition_rules.create(rule)

        if rule.from_phase_key:
            from_id = f"{col.GROWTH_PHASES}/{rule.from_phase_key}"
            rule_id = f"{col.PHASE_TRANSITION_RULES}/{created_rule.key}"
            self.create_edge(col.GOVERNED_BY, from_id, rule_id)

        if rule.from_phase_key and rule.to_phase_key:
            from_phase_id = f"{col.GROWTH_PHASES}/{rule.from_phase_key}"
            to_phase_id = f"{col.GROWTH_PHASES}/{rule.to_phase_key}"
            self.create_edge(
                col.NEXT_PHASE,
                from_phase_id,
                to_phase_id,
                data={
                    "transition_rule_key": created_rule.key,
                },
            )

        return created_rule

    # ── Phase History ─────────────────────────────────────────────────

    def get_phase_history(self, plant_key: PlantID, *, include_undone: bool = False) -> list[PhaseHistory]:
        plant_id = f"{col.PLANT_INSTANCES}/{plant_key}"
        results = self.get_edges(col.PHASE_HISTORY_EDGE, plant_id, direction="outbound")
        histories = [PhaseHistory(**self._from_doc(r["vertex"])) for r in results]
        shown = histories if include_undone else [h for h in histories if h.undone_at is None]
        return sorted(shown, key=lambda h: h.entered_at)

    def get_active_phase_histories(self, plant_keys: Collection[PlantID]) -> dict[PlantID, PhaseHistory]:
        """The earliest-entered open history entry per plant, for a whole page of plants in one query.

        Walks the ``phase_history_edge`` collection by its ``_from`` edge index — the
        same edges :meth:`get_phase_history` traverses one plant at a time — and keeps
        only the entries without ``exited_at`` (a missing field reads as ``null``,
        like the ``None`` the per-plant read compares against). The earliest
        ``entered_at`` wins, which is the entry ``next(h for h in sorted(...) if
        h.exited_at is None)`` picks there (MT-032, #2128).
        """
        ids = sorted({f"{col.PLANT_INSTANCES}/{key}" for key in plant_keys if key})
        if not ids:
            return {}
        query = """
        FOR edge IN @@edge
          FILTER edge._from IN @ids
          LET history = DOCUMENT(edge._to)
          FILTER history != null AND history.exited_at == null
          RETURN {plant_id: edge._from, history: history}
        """
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars={"@edge": col.PHASE_HISTORY_EDGE, "ids": ids}))
        open_by_plant: dict[PlantID, list[PhaseHistory]] = {}
        for row in cursor:
            plant_key = str(row["plant_id"]).split("/", 1)[1]
            open_by_plant.setdefault(plant_key, []).append(PhaseHistory(**self._from_doc(row["history"])))
        return {key: min(entries, key=lambda h: h.entered_at) for key, entries in open_by_plant.items()}

    def create_phase_history(self, history: PhaseHistory) -> PhaseHistory:
        created = self._phase_histories.create(history)
        if history.plant_instance_key:
            plant_id = f"{col.PLANT_INSTANCES}/{history.plant_instance_key}"
            history_id = f"{col.PHASE_HISTORIES}/{created.key}"
            self.create_edge(col.PHASE_HISTORY_EDGE, plant_id, history_id)
        return created

    def update_phase_history(
        self, key: str, history: PhaseHistory, *, before: PhaseHistory, plant_key: PlantID | None = None
    ) -> PhaseHistory:
        if plant_key is None:
            return self._phase_histories.write_changes(key, history, before=before)
        written = [col.PHASE_HISTORIES, col.PLANT_INSTANCES]
        with stream_transaction(self._db, write=written, entity=col.PHASE_HISTORIES) as txn:
            stored = self._phase_histories.write_changes(key, history, before=before, aql=txn.aql)
            self._write_plant_phase(txn, plant_key, {"current_phase_started_at": history.entered_at.isoformat()})
        return stored

    def delete_phase_history(
        self,
        key: str,
        *,
        before: PhaseHistory,
        reopened: tuple[PhaseHistory, PhaseHistory] | None = None,
        plant_key: PlantID | None = None,
    ) -> None:
        history_id = f"{col.PHASE_HISTORIES}/{key}"
        # The edge points *at* the history entry (plant → history), so the vertex to
        # detach is the inbound end. The entry itself goes first: refused, nothing else is written (#3440).
        written = [col.PHASE_HISTORIES, col.PHASE_HISTORY_EDGE, *([col.PLANT_INSTANCES] if plant_key else [])]
        with stream_transaction(self._db, write=written, entity=col.PHASE_HISTORIES) as txn:
            self._phase_histories.delete_unchanged(key, before=before, aql=txn.aql)
            if reopened is not None:
                read, history = reopened
                self._phase_histories.write_changes(read.key or "", history, before=read, aql=txn.aql)
            txn.aql.execute(
                "FOR edge IN @@edge FILTER edge._to == @history REMOVE edge IN @@edge",
                bind_vars={"@edge": col.PHASE_HISTORY_EDGE, "history": history_id},
            )
            if plant_key is not None:
                current = reopened[1] if reopened is not None else None
                position = {
                    "current_phase_key": current.phase_key if current else None,
                    "current_phase_started_at": current.entered_at.isoformat() if current else None,
                }
                self._write_plant_phase(txn, plant_key, position)

    def _write_plant_phase(self, txn: StreamTransaction, plant_key: PlantID, position: dict[str, Any]) -> None:
        """The phase fields of a plant that follow from a write to its history; a cleared one is removed."""
        try:
            txn.collection(col.PLANT_INSTANCES).update(
                {"_key": plant_key, **position, "updated_at": self._now()}, keep_none=False
            )
        except DocumentUpdateError as error:
            if is_document_not_found(error):
                raise NotFoundError("PlantInstance", plant_key) from error
            raise
