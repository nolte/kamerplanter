import hashlib
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from typing import Any, cast

from arango.cursor import Cursor
from arango.database import StandardDatabase
from arango.exceptions import AQLQueryExecuteError, DocumentInsertError, DocumentUpdateError

from app.common.enums import ReminderType, TaskCategory, TaskStatus
from app.common.exceptions import NotFoundError, WriteConflictError
from app.common.types import TaskKey, WorkflowExecutionKey, WorkflowTemplateKey
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
from app.data_access.arango.client_event_tombstones import record_tombstone, tombstoned_ids
from app.data_access.arango.conflicts import UNIQUE_CONSTRAINT_VIOLATED, WRITE_WRITE_CONFLICT, conflict_error_for
from app.data_access.arango.document_reads import get_document, readable_rows
from app.data_access.arango.query_builder import aql_field
from app.data_access.arango.tenant_scope import readable_or_null, tenant_union_predicate
from app.data_access.arango.transactions import StreamTransaction, stream_transaction
from app.domain.engines.catalogue_identity import IDENTITY_FIELD
from app.domain.interfaces.task_repository import ITaskRepository
from app.domain.models.species_names import CANONICAL_NAME_LANGUAGE, localized_common_name
from app.domain.models.task import (
    Task,
    TaskAuditEntry,
    TaskComment,
    TaskTemplate,
    WateringDeferral,
    WorkflowExecution,
    WorkflowPhase,
    WorkflowTemplate,
)

ENTITY_TYPE_TO_COLLECTION: dict[str, str] = {
    "plant_instance": col.PLANT_INSTANCES,
    "planting_run": col.PLANTING_RUNS,
    "location": col.LOCATIONS,
    "tank": col.TANKS,
}

#: Entity types a **task** may hang off but a workflow execution may not (REQ-053 §20.9, K-5). Kept apart from
#: :data:`ENTITY_TYPE_TO_COLLECTION` because that map doubles as the closed
#: :class:`~app.common.enums.WorkflowTargetType` set (``wf_executing`` edge), and a garden object is never a workflow
#: target. A plain string allowlist, not an enum: ``Task.entity_type`` stays a free string (Enum-Retirement trap).
TASK_ONLY_ENTITY_TYPE_TO_COLLECTION: dict[str, str] = {
    "garden_object": col.GARDEN_OBJECTS,
}

#: The full set a task's ``has_task`` edge can start from; the entity guard verifies exactly this set.
TASK_ENTITY_TYPE_TO_COLLECTION: dict[str, str] = {**ENTITY_TYPE_TO_COLLECTION, **TASK_ONLY_ENTITY_TYPE_TO_COLLECTION}


#: The owner of a ``WorkflowExecution`` (bound to ``we``), as AQL ``LET``\ s.
#:
#: An execution carries no ``tenant_key``; it belongs to the entity it runs on —
#: that entity's own ``tenant_key``, or for a location its site's
#: (``Location.tenant_key`` is never written, #1397). An execution whose entity
#: no longer resolves, or whose type names no collection, has ``owner == null``
#: and so belongs to nobody. Shared by every read that selects executions for a
#: tenant (#1708 listing, #1714 by key), so the two cannot disagree on whose an
#: execution is. Built from collection constants only — no request value is
#: interpolated; the tenant is always bound as ``@tenant_key`` by the caller.
_EXECUTION_OWNER = f"""
          LET etype = we.entity_type
          LET ekey = we.entity_key
          LET plant = etype == 'plant_instance'
            ? DOCUMENT(CONCAT('{col.PLANT_INSTANCES}/', ekey))
            : null
          LET loc = etype == 'location'
            ? DOCUMENT(CONCAT('{col.LOCATIONS}/', ekey))
            : null
          LET tank = etype == 'tank'
            ? DOCUMENT(CONCAT('{col.TANKS}/', ekey))
            : null
          LET run_doc = etype == 'planting_run'
            ? DOCUMENT(CONCAT('{col.PLANTING_RUNS}/', ekey))
            : null
          LET loc_site = loc != null ? DOCUMENT(CONCAT('{col.SITES}/', loc.site_key)) : null
          LET owner = plant != null ? plant.tenant_key
            : (tank != null ? tank.tenant_key
            : (run_doc != null ? run_doc.tenant_key
            : (loc_site != null ? loc_site.tenant_key : null)))
"""

#: The species ``stored_sp`` a row names by a stored key, when ``@tenant_key`` may read it (own, global or granted),
#: else ``null``: a key on a row is not proof of read access (#1963, #2082).
_READABLE_STORED_SPECIES = readable_or_null(doc_var="stored_sp")

#: The name fields of the species ``sp`` a row projection joined, for :func:`_pop_species_display_name`. The query
#: only carries them; the display rule (#2902) is applied once, in Python - not re-spelled per query in AQL.
_SPECIES_NAME_FIELDS = (
    "sp_found: sp != null, "
    "sp_common_names: sp != null ? sp.common_names : null, "
    "sp_common_names_i18n: sp != null ? sp.common_names_i18n : null, "
    "sp_scientific_name: sp != null ? sp.scientific_name : null"
)
_SPECIES_NAME_KEYS = ("sp_found", "sp_common_names", "sp_common_names_i18n", "sp_scientific_name")


def _pop_species_display_name(row: dict[str, Any], language: str) -> str:
    """Take the :data:`_SPECIES_NAME_FIELDS` off ``row`` and return the species' display name ('' without a species).

    In ``language``, the request's (#2902).
    """
    name = (
        localized_common_name(row["sp_common_names"], row["sp_common_names_i18n"], row["sp_scientific_name"], language)
        if row["sp_found"]
        else ""
    )
    for field in _SPECIES_NAME_KEYS:
        del row[field]
    return name


#: The tasks buffered completions closed (REQ-053 WP 9.3), one query for a whole batch. ``SORT`` keeps the answer
#: deterministic on a volume where v0106 could not create the unique index (two rows under one id).
_TASKS_BY_COMPLETION_CLIENT_IDS = """
FOR t IN @@tasks
    FILTER t.tenant_key == @tenant_key AND t.completion_client_event_id IN @client_event_ids
    SORT t._key
    LIMIT @limit
    RETURN t
"""

#: The next occurrence a recurring task spawned, whatever became of it since (#3367).
_RECURRENCE_FOLLOW_UP = """
FOR t IN @@tasks
    FILTER t.tenant_key == @tenant_key AND t.parent_recurring_task_key == @parent_key
    LIMIT 1
    RETURN t._key
"""


class ArangoTaskRepository(BaseArangoRepository[Task], ITaskRepository):
    # Base collection TASKS is tenant-scoped.  Tenant listings use get_all_tasks
    # (which filters explicitly); the inherited get_all is only reached from
    # system Celery tasks that must opt in via all_tenants=True.
    is_tenant_scoped = True
    _model_cls = Task

    #: Full-replace null semantics for ``tasks`` (#1516).
    #:
    #: ``TaskService.reopen_task`` nulls the whole completion record —
    #: ``completed_at``, ``actual_duration_minutes``, ``completion_notes``,
    #: ``difficulty_rating``, ``quality_rating`` — and in the inherited merge mode
    #: all five survived: a task back in ``pending`` still carried the completion
    #: it was reopened out of, and the next completion overwrote only the fields it
    #: happened to set.
    #:
    #: **Every writer starts from the stored task**, so none can lose a field it
    #: never mentioned (measured 2026-09-18 over all eleven ``update_task`` call
    #: sites):
    #:
    #: * ``TaskService`` — ``start_task``, ``complete_task``, ``skip_task``,
    #:   ``reopen_task``, ``_reschedule_dependents``, ``batch_assign``,
    #:   ``activate_phase_tasks``, ``create_or_refresh_task`` all load through
    #:   ``get_task`` / ``get_task_by_key`` and mutate attributes
    #: * ``TaskService.update_task`` — the router loads the task, deep-copies it for
    #:   ``previous`` and ``setattr``s a ``TaskUpdate.model_dump(exclude_none=True)``
    #:   onto it
    #: * ``CareReminderService`` (×2) — ``find_open_care_task`` then attribute
    #:   assignment
    #:
    #: One of those writers had to change with the flag: ``create_or_refresh_task``'s
    #: ``_apply_freestyle_refresh`` copied ``due_date``/``scheduled_time``/
    #: ``source_run_ref`` from the incoming model unconditionally, and a producer that
    #: omits them yields ``None`` from the model default. Dormant under merge mode;
    #: data loss on the #1082 AC-3 upsert path under this flag. It now only *sets*
    #: those three, never clears them (#1525 SCR-004).
    #:
    #: The scope is this collection only: the workflow-template, phase,
    #: task-template, execution and comment updaters below drive
    #: ``collection.update`` themselves with ``self._to_doc(...)``'s default
    #: ``exclude_none=True``, so they keep merge semantics and are untouched by
    #: this flag.
    _update_is_full_replace = True

    def __init__(self, db: StandardDatabase) -> None:
        super().__init__(db, col.TASKS)

    # ── WorkflowTemplate ──

    def get_all_workflow_templates(
        self,
        offset: int = 0,
        limit: int = 50,
        species_key: str | None = None,
        tenant_key: str | None = None,
        target_entity_type: str | None = None,
    ) -> tuple[list[WorkflowTemplate], int]:
        items, total = self._read_workflow_templates(
            offset, limit, species_key, tenant_key, target_entity_type, count=True
        )
        return items, total or 0

    def list_workflow_templates_window(
        self,
        offset: int = 0,
        limit: int = 50,
        species_key: str | None = None,
        target_entity_type: str | None = None,
        *,
        tenant_key: str,
    ) -> list[WorkflowTemplate]:
        """The page of :meth:`get_all_workflow_templates` without its count query (MT-035, #2131).

        A request read: ``tenant_key`` is required and the empty sentinel refused, the
        own ∪ global union and the fork suppression are those of the counted method.
        """
        self._require_tenant_key(tenant_key, "list_workflow_templates_window")
        return self._read_workflow_templates(offset, limit, species_key, tenant_key, target_entity_type, count=False)[0]

    def _read_workflow_templates(
        self,
        offset: int,
        limit: int,
        species_key: str | None,
        tenant_key: str | None,
        target_entity_type: str | None,
        *,
        count: bool,
    ) -> tuple[list[WorkflowTemplate], int | None]:
        """One page and, with ``count``, the total of the workflow-template catalogue.

        One body for the counted and the count-free read (MT-035, #2131); the query
        text stays in the function that executes it, where the catalogue guard reads it.
        """
        filter_parts: list[str] = []
        bind_vars: dict[str, Any] = {}
        let_clause = ""
        if species_key:
            filter_parts.append("doc.species_key == @species_key")
            bind_vars["species_key"] = species_key
        if tenant_key:
            # Workflow templates are a hybrid catalog: globally seeded system
            # templates (is_system, empty tenant_key) PLUS per-tenant custom
            # templates. Mirror the fertilizer/nutrient-plan repositories and
            # union the caller's own rows with the global rows; a foreign
            # tenant's rows stay excluded (SEC-B4). A strict equality filter
            # here (PR #324) hid every system template from real tenants.
            predicate, predicate_vars = tenant_union_predicate(tenant_key)
            filter_parts.append(predicate)
            bind_vars.update(predicate_vars)
            # Copy-on-write dedup (#1030). Once this tenant has forked a shared
            # generated plan (#1003/#1029), the union above would surface BOTH
            # the shared original and the tenant's private copy under the same
            # name. The fork carries ``source_workflow_key`` pointing at the
            # shared row it was copied from; suppress exactly that shared row for
            # this caller so N shared plans yield N rows, not N+1, and the row
            # the caller keeps is their editable fork.
            #
            # The suppression is expressed in AQL (a ``LET`` collecting this
            # tenant's fork sources, then ``doc._key NOT IN`` it) rather than a
            # post-fetch Python filter, so it happens BEFORE ``LIMIT`` and the
            # COLLECT count. Filtering after the fetch would miscount a page (a
            # 25-row page could silently return 24) and could hide a fork whose
            # source sits on a different page. A tenant that has not forked has
            # an empty ``forked_source_keys`` and nothing is suppressed.
            let_clause = (
                f"LET forked_source_keys = ("
                f"FOR fork IN {col.WORKFLOW_TEMPLATES} "
                f"FILTER fork.tenant_key == @tenant_key AND fork.source_workflow_key != null "
                f"RETURN fork.source_workflow_key) "
            )
            filter_parts.append("doc._key NOT IN forked_source_keys")
        if target_entity_type:
            filter_parts.append("(@target_entity_type IN doc.target_entity_types)")
            bind_vars["target_entity_type"] = target_entity_type
        filt = ("FILTER " + " AND ".join(filter_parts)) if filter_parts else ""
        # ``name`` is not unique (a tenant's fork of a shared template keeps its
        # name until edited), so ``_key`` breaks the tie (BACKEND.md §6.4).
        query = (
            f"{let_clause}FOR doc IN {col.WORKFLOW_TEMPLATES} {filt} "
            "SORT doc.name, doc._key LIMIT @offset, @limit RETURN doc"
        )
        count_query = (
            f"{let_clause}FOR doc IN {col.WORKFLOW_TEMPLATES} {filt} COLLECT WITH COUNT INTO total RETURN total"
        )
        count_vars = dict(bind_vars)
        bind_vars["offset"] = offset
        bind_vars["limit"] = limit
        cursor = cast("Cursor", self._db.aql.execute(query, bind_vars=bind_vars))
        items = [WorkflowTemplate(**self._from_doc(doc)) for doc in cursor]
        if not count:
            return items, None
        count_cursor = self._db.aql.execute(count_query, bind_vars=count_vars)
        return items, next(count_cursor, 0)

    def get_global_workflow_templates(self) -> list[WorkflowTemplate]:
        """Every global workflow template, the whole catalogue, no row limit (#2027).

        The workflow seed matches a seed template to its row through this and nothing
        wider — the twin of ``ArangoNutrientPlanRepository.get_global_plans`` (#1957).
        A row is global when its ``tenant_key`` is empty or absent, so a tenant's own
        template that carries a seed's name is never returned: the seed can neither
        rewrite it as a global system template nor hang its phases and task templates
        on the tenant's key. Deliberately not :meth:`get_all_workflow_templates`,
        which is paged and, without a ``tenant_key``, reads every tenant's rows.
        Ordered by ``_key`` so a lookup by name resolves the same way on every boot.
        """
        cursor = self._db.aql.execute(
            f"""
            FOR doc IN {col.WORKFLOW_TEMPLATES}
                FILTER doc.tenant_key == "" OR doc.tenant_key == null
                SORT doc._key
                RETURN doc
            """
        )
        return [WorkflowTemplate(**self._from_doc(doc)) for doc in cursor]

    def get_workflow_template_by_key(self, key: WorkflowTemplateKey) -> WorkflowTemplate | None:
        doc = get_document(self._db.collection(col.WORKFLOW_TEMPLATES), key)
        return WorkflowTemplate(**self._from_doc(doc)) if doc else None

    def stored_workflow_template_owner(self, key: str) -> str | None:
        doc = get_document(self._db.collection(col.WORKFLOW_TEMPLATES), key)
        return None if doc is None else str(doc.get("tenant_key") or "")

    def get_workflow_template_or_raise(self, key: WorkflowTemplateKey) -> WorkflowTemplate:
        return self.get_or_raise_by(self.get_workflow_template_by_key, "WorkflowTemplate", key)

    def create_workflow_template(self, template: WorkflowTemplate) -> WorkflowTemplate:
        """Insert a workflow template; a name the tenant already holds is a ``DuplicateError``.

        The unique index is ``(tenant_key, name)`` (#2027). The raw insert used to let the
        driver's ``1210`` through, so a create, a duplicate or a copy-on-write fork onto a
        name the tenant already uses answered a generic 500. Mapped through the shared
        :meth:`_mapped_insert_error`, the conflict names the field (``name``), never the
        tenant scope.
        """
        coll = self._db.collection(col.WORKFLOW_TEMPLATES)
        data = self._to_doc(template)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        try:
            result = coll.insert(data, return_new=True)
        except DocumentInsertError as e:
            mapped = self._mapped_insert_error(e, col.WORKFLOW_TEMPLATES, data)
            if mapped is not None:
                raise mapped from e
            raise
        return WorkflowTemplate(**self._from_doc(result["new"]))

    def update_workflow_template(self, key: str, template: WorkflowTemplate) -> WorkflowTemplate:
        """Rewrite a workflow template; a rename onto a held name is a ``DuplicateError`` (#2027)."""
        coll = self._db.collection(col.WORKFLOW_TEMPLATES)
        data = self._to_doc(template)
        data["updated_at"] = self._now()
        try:
            result = coll.update({"_key": key, **data}, return_new=True)
        except DocumentUpdateError as e:
            if e.error_code == 1202:  # document not found
                raise NotFoundError("WorkflowTemplate", key) from e
            mapped = self._mapped_insert_error(e, col.WORKFLOW_TEMPLATES, data)
            if mapped is not None:
                raise mapped from e
            raise
        return WorkflowTemplate(**self._from_doc(result["new"]))

    def delete_workflow_template(self, key: str) -> bool:
        wf_id = f"{col.WORKFLOW_TEMPLATES}/{key}"
        # Delete wf_contains edges
        query = f"FOR e IN {col.WF_CONTAINS} FILTER e._from == @wf_id REMOVE e IN {col.WF_CONTAINS}"
        self._db.aql.execute(query, bind_vars={"wf_id": wf_id})
        # Delete wf_has_phase edges and phases
        query = f"FOR e IN {col.WF_HAS_PHASE} FILTER e._from == @wf_id REMOVE e IN {col.WF_HAS_PHASE}"
        self._db.aql.execute(query, bind_vars={"wf_id": wf_id})
        query = (
            f"FOR doc IN {col.WORKFLOW_PHASES} "
            f"FILTER doc.workflow_template_key == @key "
            f"REMOVE doc IN {col.WORKFLOW_PHASES}"
        )
        self._db.aql.execute(query, bind_vars={"key": key})
        # Delete associated task templates
        query = (
            f"FOR doc IN {col.TASK_TEMPLATES} "
            f"FILTER doc.workflow_template_key == @key "
            f"REMOVE doc IN {col.TASK_TEMPLATES}"
        )
        self._db.aql.execute(query, bind_vars={"key": key})
        try:
            self._db.collection(col.WORKFLOW_TEMPLATES).delete(key)
            return True
        except Exception:
            return False

    # ── WorkflowPhase ──

    def get_phases_for_workflow(self, wf_key: WorkflowTemplateKey) -> list[WorkflowPhase]:
        query = (
            f"FOR doc IN {col.WORKFLOW_PHASES} "
            f"FILTER doc.workflow_template_key == @wf_key "
            f"SORT doc.phase_order "
            f"RETURN doc"
        )
        cursor = self._db.aql.execute(query, bind_vars={"wf_key": wf_key})
        return [WorkflowPhase(**self._from_doc(doc)) for doc in cursor]

    def get_phase_by_key(self, key: str) -> WorkflowPhase | None:
        doc = get_document(self._db.collection(col.WORKFLOW_PHASES), key)
        return WorkflowPhase(**self._from_doc(doc)) if doc else None

    def get_phase_or_raise(self, key: str) -> WorkflowPhase:
        return self.get_or_raise_by(self.get_phase_by_key, "WorkflowPhase", key)

    def create_phase(self, phase: WorkflowPhase) -> WorkflowPhase:
        coll = self._db.collection(col.WORKFLOW_PHASES)
        data = self._to_doc(phase)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        result = self._write_row(col.WORKFLOW_PHASES, data, lambda row: coll.insert(row, return_new=True), model=phase)
        created = WorkflowPhase(**self._from_doc(result["new"]))
        if phase.workflow_template_key:
            self.create_edge(
                col.WF_HAS_PHASE,
                f"{col.WORKFLOW_TEMPLATES}/{phase.workflow_template_key}",
                f"{col.WORKFLOW_PHASES}/{created.key}",
            )
        return created

    def update_phase(self, key: str, phase: WorkflowPhase) -> WorkflowPhase:
        coll = self._db.collection(col.WORKFLOW_PHASES)
        data = self._to_doc(phase)
        data["updated_at"] = self._now()
        result = self._write_row(
            col.WORKFLOW_PHASES,
            data,
            lambda row: coll.update({"_key": key, **row}, return_new=True),
            key=key,
            model=phase,
        )
        return WorkflowPhase(**self._from_doc(result["new"]))

    def delete_phase(self, key: str) -> bool:
        phase_id = f"{col.WORKFLOW_PHASES}/{key}"
        # Remove wf_has_phase edges
        query = f"FOR e IN {col.WF_HAS_PHASE} FILTER e._to == @phase_id REMOVE e IN {col.WF_HAS_PHASE}"
        self._db.aql.execute(query, bind_vars={"phase_id": phase_id})
        # Null out workflow_phase_key on task templates
        query = (
            f"FOR doc IN {col.TASK_TEMPLATES} "
            f"FILTER doc.workflow_phase_key == @key "
            # The phase is part of the natural key (F-55); the next write of the step states the new one.
            f"UPDATE doc WITH {{ workflow_phase_key: null, {IDENTITY_FIELD}: null }} IN {col.TASK_TEMPLATES}"
        )
        self._db.aql.execute(query, bind_vars={"key": key})
        try:
            self._db.collection(col.WORKFLOW_PHASES).delete(key)
            return True
        except Exception:
            return False

    def reorder_phases(self, phase_orders: list[dict]) -> list[WorkflowPhase]:
        coll = self._db.collection(col.WORKFLOW_PHASES)
        now = self._now()
        for item in phase_orders:
            coll.update({"_key": item["key"], "phase_order": item["phase_order"], "updated_at": now})
        if phase_orders:
            first = get_document(coll, phase_orders[0]["key"])
            if first:
                wf_key = first.get("workflow_template_key", "")
                return self.get_phases_for_workflow(wf_key)
        return []

    def get_phase_suggestions(self, *, tenant_key: str) -> list[dict]:
        """Aggregate distinct phase names across the workflows ``tenant_key`` may read.

        Phase names are text a tenant typed into its own workflow. Aggregated
        over every template they reached every other tenant's builder (#1708);
        the workflow-template catalogue's own ∪ global union now bounds the set.
        """
        predicate, predicate_vars = tenant_union_predicate(tenant_key, doc_var="wf")
        query = (
            f"FOR p IN {col.WORKFLOW_PHASES} "
            f"  LET wf = DOCUMENT({col.WORKFLOW_TEMPLATES}, p.workflow_template_key) "
            f"  FILTER wf != null AND {predicate} "
            f"  COLLECT name = p.name, trigger = p.trigger_phase "
            f"  AGGREGATE dur = MAX(p.duration_days), stress = MAX(p.stress_tolerance), "
            f"    cnt = LENGTH(1), species = UNIQUE(wf.species_compatible) "
            f"  SORT cnt DESC "
            f"  RETURN {{ "
            f"    name: name, duration_days: dur, stress_tolerance: stress, "
            f"    trigger_phase: trigger, usage_count: cnt, "
            f"    used_by_species: FLATTEN(species) "
            f"  }}"
        )
        return list(self._db.aql.execute(query, bind_vars=predicate_vars))

    # ── TaskTemplate ──

    def get_task_templates_for_workflow(self, wf_key: WorkflowTemplateKey) -> list[TaskTemplate]:
        query = (
            f"FOR doc IN {col.TASK_TEMPLATES} "
            f"FILTER doc.workflow_template_key == @wf_key "
            f"SORT doc.sequence_order "
            f"RETURN doc"
        )
        cursor = self._db.aql.execute(query, bind_vars={"wf_key": wf_key})
        return [TaskTemplate(**self._from_doc(doc)) for doc in cursor]

    def get_task_template_by_key(self, key: str) -> TaskTemplate | None:
        doc = get_document(self._db.collection(col.TASK_TEMPLATES), key)
        return TaskTemplate(**self._from_doc(doc)) if doc else None

    def stored_task_template_owner(self, key: str) -> str | None:
        doc = get_document(self._db.collection(col.TASK_TEMPLATES), key)
        return None if doc is None else str(doc.get("tenant_key") or "")

    def stored_task_template_plan(self, key: str) -> str | None:
        doc = get_document(self._db.collection(col.TASK_TEMPLATES), key)
        return None if doc is None else str(doc.get("workflow_template_key") or "")

    def get_task_template_or_raise(self, key: str) -> TaskTemplate:
        return self.get_or_raise_by(self.get_task_template_by_key, "TaskTemplate", key)

    def create_task_template(self, template: TaskTemplate) -> TaskTemplate:
        coll = self._db.collection(col.TASK_TEMPLATES)
        data = self._to_doc(template)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        result = self._write_row(
            col.TASK_TEMPLATES, data, lambda row: coll.insert(row, return_new=True), model=template
        )
        tt = TaskTemplate(**self._from_doc(result["new"]))

        if template.workflow_template_key:
            self.create_edge(
                col.WF_CONTAINS,
                f"{col.WORKFLOW_TEMPLATES}/{template.workflow_template_key}",
                f"{col.TASK_TEMPLATES}/{tt.key}",
            )
        return tt

    def update_task_template(self, key: str, template: TaskTemplate) -> TaskTemplate:
        coll = self._db.collection(col.TASK_TEMPLATES)
        data = self._to_doc(template)
        data["updated_at"] = self._now()
        result = self._write_row(
            col.TASK_TEMPLATES,
            data,
            lambda row: coll.update({"_key": key, **row}, return_new=True),
            key=key,
            model=template,
        )
        return TaskTemplate(**self._from_doc(result["new"]))

    def delete_task_template(self, key: str) -> bool:
        tt_id = f"{col.TASK_TEMPLATES}/{key}"
        # Delete wf_contains edges pointing to this template
        query = f"FOR e IN {col.WF_CONTAINS} FILTER e._to == @tt_id REMOVE e IN {col.WF_CONTAINS}"
        self._db.aql.execute(query, bind_vars={"tt_id": tt_id})
        # Delete instance_of edges from tasks
        query = f"FOR e IN {col.INSTANCE_OF} FILTER e._to == @tt_id REMOVE e IN {col.INSTANCE_OF}"
        self._db.aql.execute(query, bind_vars={"tt_id": tt_id})
        try:
            self._db.collection(col.TASK_TEMPLATES).delete(key)
            return True
        except Exception:
            return False

    # ── Task ──

    def get_all_tasks(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict | None = None,
        *,
        tenant_key: str,
        origins: Sequence[str] | None = None,
    ) -> tuple[list[Task], int]:
        """Page the tenant's tasks, narrowed by every predicate given.

        ``tenant_key`` is **keyword-only and has no default** (#1533). It used to
        be ``tenant_key: str | None = None`` with an ``if tenant_key:`` predicate,
        which made "page of one tenant" and "page of the whole installation" the
        same call with one argument dropped — and the two tank beat tasks dropped
        it. A signature that cannot be called unscoped closes that class at the
        surface rather than at each call site; the empty-string sentinel is
        rejected as well, since it is the same silence spelled differently.

        ``origins`` is a *set* membership rather than another entry in
        ``filters`` because the UI's provenance filter is a partition, not a
        single value: "machine-generated" is ``system`` **and** ``pipeline``
        (REQ-006 §FreeStyle). Expressing it as one ``IN`` predicate keeps the
        narrowing in front of the ``LIMIT``, which is the whole point of #1503 —
        a client filter over a capped page cannot see what the cap dropped.

        An **empty** sequence is a predicate nothing satisfies, and is passed
        through as such: silently treating it as "no filter" would widen the
        answer to every origin, the #324 direction of this class of bug.
        """
        self._require_tenant_key(tenant_key, "get_all_tasks")
        items = self.get_tasks_window(offset, limit, filters, tenant_key=tenant_key, origins=origins)
        query = f"FOR doc IN {col.TASKS}"
        selection, bind_vars = self._tasks_selection(filters, tenant_key=tenant_key, origins=origins)
        query += selection
        count_cursor = self._db.aql.execute(query + " COLLECT WITH COUNT INTO total RETURN total", bind_vars=bind_vars)
        total = next(count_cursor, 0)
        return items, total

    def get_tasks_window(
        self,
        offset: int = 0,
        limit: int = 50,
        filters: dict[str, Any] | None = None,
        *,
        tenant_key: str,
        origins: Sequence[str] | None = None,
    ) -> list[Task]:
        """The page of :meth:`get_all_tasks` without its count query (MT-035, #2131).

        Same predicates, same ``due_date`` order, same ``LIMIT``. The list route
        answers a bare array and never read the ``total`` the second scan of the
        tenant's matching tasks produced on every page.
        """
        self._require_tenant_key(tenant_key, "get_tasks_window")
        query = f"FOR doc IN {col.TASKS}"
        selection, bind_vars = self._tasks_selection(filters, tenant_key=tenant_key, origins=origins)
        query += selection
        query += " SORT DATE_TIMESTAMP(doc.due_date) ASC, doc._key ASC LIMIT @offset, @limit RETURN doc"
        page_vars: dict[str, Any] = {**bind_vars, "offset": offset, "limit": limit}
        cursor = self._db.aql.execute(query, bind_vars=page_vars)
        return [Task(**self._from_doc(doc)) for doc in cursor]

    @staticmethod
    def _tasks_selection(
        filters: dict[str, Any] | None, *, tenant_key: str, origins: Sequence[str] | None
    ) -> tuple[str, dict[str, Any]]:
        """The ``FILTER`` clauses after ``FOR doc IN tasks``, shared by the count and the window.

        The ``FOR`` head stays at the two call sites as a literal so the AQL guards
        can read which collection each query walks.
        """
        query = ""
        bind_vars: dict[str, Any] = {"tenant_key": tenant_key}
        filter_clauses: list[str] = ["doc.tenant_key == @tenant_key"]

        if filters:
            for i, (field, value) in enumerate(filters.items()):
                bind_vars[f"val{i}"] = value
                filter_clauses.append(f"doc.{aql_field(field)} == @val{i}")

        if origins is not None:
            bind_vars["origins"] = list(origins)
            filter_clauses.append("doc.origin IN @origins")

        if filter_clauses:
            query += " FILTER " + " AND ".join(filter_clauses)

        # Defensive guard: never surface tasks whose plant_instance was removed
        # (soft-delete via ``removed_on``) or no longer exists. Task generators or
        # legacy data created before the removal-cascade can leave such orphans
        # behind; the cascade only deletes a snapshot at removal time, so the queue
        # must re-filter rather than trust that orphans never exist.
        query += (
            f" LET _plant = doc.entity_type == 'plant_instance'"
            f" ? DOCUMENT(CONCAT('{col.PLANT_INSTANCES}/', doc.entity_key))"
            f" : null"
            f" FILTER doc.entity_type != 'plant_instance'"
            f" OR (_plant != null AND _plant.removed_on == null)"
        )
        return query, bind_vars

    def get_task_by_key(self, key: TaskKey) -> Task | None:
        return super().get_by_key(key)

    def get_task_or_raise(self, key: TaskKey) -> Task:
        return super().get_or_raise(key)

    def create_task(self, task: Task) -> Task:
        t = super().create(task)

        # Create has_task edge from entity to task
        entity_collection = None
        entity_key = None
        target_type = None
        if task.entity_key and task.entity_type:
            entity_collection = TASK_ENTITY_TYPE_TO_COLLECTION.get(task.entity_type)
            entity_key = task.entity_key
            target_type = task.entity_type

        if entity_collection and entity_key:
            self.create_edge(
                col.HAS_TASK,
                f"{entity_collection}/{entity_key}",
                f"{col.TASKS}/{t.key}",
                data={"target_type": target_type},
            )
        if task.template_key:
            self.create_edge(col.INSTANCE_OF, f"{col.TASKS}/{t.key}", f"{col.TASK_TEMPLATES}/{task.template_key}")
        if task.workflow_execution_key:
            wfe_id = f"{col.WORKFLOW_EXECUTIONS}/{task.workflow_execution_key}"
            self.create_edge(col.WF_GENERATED, wfe_id, f"{col.TASKS}/{t.key}")

        return t

    def find_task_by_external_ref(self, *, tenant_key: str, source: str, external_ref: str) -> Task | None:
        """Tenant+source-scoped FreeStyle idempotency lookup (#1082 AC-3).

        Returns the newest task whose ``(tenant_key, source, external_ref)`` match
        the arguments, or ``None`` when none exists. This is THE single FreeStyle
        dedup predicate, mirroring :meth:`find_open_care_task`'s discipline:

        * The predicate is anchored on ``tenant_key`` **and** ``source`` in the DB,
          so a producer scoped to tenant A can never discover, read or collide with
          a task in tenant B (the negative test in ``test_freestyle_idempotency``),
          and two producers sharing an ``external_ref`` string stay in separate
          dedup namespaces by their distinct ``source`` ids — it is never a
          cross-tenant existence oracle (#1082 AC-6).
        * ``tenant_key`` is required and rejected when empty (GHSA-h5wp-r68x-97g8):
          an empty key would match only legacy tenantless rows rather than scan
          across tenants, but the guard keeps the intent explicit and fails closed.
        * A missing ``source`` or ``external_ref`` yields ``None`` — dedup is opt-in
          and only ever within a fully-qualified ``(tenant, source, external_ref)``
          triple, never on a partial key.

        Newest is ``created_at`` descending, so a re-post resolves to the most
        recent task under the reference.
        """
        self._require_tenant_key(tenant_key, "find_task_by_external_ref")
        if not source or not external_ref:
            return None
        query = (
            f"FOR doc IN {col.TASKS} "
            f"FILTER doc.tenant_key == @tenant_key "
            f"FILTER doc.source == @source "
            f"FILTER doc.external_ref == @external_ref "
            f"SORT DATE_TIMESTAMP(doc.created_at) DESC LIMIT 1 RETURN doc"
        )
        bind_vars = {"tenant_key": tenant_key, "source": source, "external_ref": external_ref}
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        doc = next(cursor, None)
        return Task(**self._from_doc(doc)) if doc else None

    def has_recurrence_follow_up(self, parent_key: TaskKey, *, tenant_key: str) -> bool:
        """Tenant-anchored; asked only when a reopened recurring task is completed, so it rides the tenant index."""
        self._require_tenant_key(tenant_key, "has_recurrence_follow_up")
        if not parent_key:
            return False
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                _RECURRENCE_FOLLOW_UP,
                bind_vars=cast(
                    "dict[str, Any]", {"@tasks": col.TASKS, "tenant_key": tenant_key, "parent_key": parent_key}
                ),
            ),
        )
        return next(iter(cursor), None) is not None

    def find_tasks_by_completion_client_event_ids(self, client_event_ids: list[str], *, tenant_key: str) -> list[Task]:
        """Served by the unique ``(tenant_key, completion_client_event_id)`` index (v0106); tenant-anchored, bounded."""
        self._require_tenant_key(tenant_key, "find_tasks_by_completion_client_event_ids")
        if not client_event_ids:
            return []
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                _TASKS_BY_COMPLETION_CLIENT_IDS,
                bind_vars=cast(
                    "dict[str, Any]",
                    {
                        "@tasks": col.TASKS,
                        "tenant_key": tenant_key,
                        "client_event_ids": list(client_event_ids),
                        "limit": len(client_event_ids),
                    },
                ),
            ),
        )
        # A task that can no longer be read is left out: the completion then reads it by key and refuses it by name.
        return readable_rows(Task, (self._from_doc(doc) for doc in cursor), read="completion_replays")

    def client_event_tombstones(self, client_event_ids: list[str], *, tenant_key: str) -> set[str]:
        self._require_tenant_key(tenant_key, "client_event_tombstones")
        return tombstoned_ids(self._db, client_event_ids, tenant_key=tenant_key)

    def update_task(self, key: TaskKey, task: Task) -> Task:
        return super().update(key, task)

    def resolve_suggestion(
        self,
        key: TaskKey,
        *,
        tenant_key: str,
        changes: dict[str, Any],
        open_statuses: Sequence[str] | None = None,
    ) -> Task | None:
        self._require_tenant_key(tenant_key, "resolve_suggestion")
        if not changes:
            raise ValueError("resolve_suggestion needs at least one field to write.")
        query = (
            f"FOR doc IN {col.TASKS} "
            "FILTER doc._key == @key AND doc.tenant_key == @tenant_key AND doc.suggested == true "
            "FILTER @open_statuses == null OR doc.status IN @open_statuses "
            f"UPDATE doc WITH MERGE(@changes, {{ updated_at: @now }}) IN {col.TASKS} "
            "OPTIONS { keepNull: true, mergeObjects: false } "
            "RETURN NEW"
        )
        bind_vars: dict[str, Any] = {
            "key": key,
            "tenant_key": tenant_key,
            # System attributes never ride along: ``_key``/``_id``/``_rev`` of the caller cannot redirect the write.
            "changes": {name: value for name, value in changes.items() if not name.startswith("_")},
            "open_statuses": list(open_statuses) if open_statuses is not None else None,
            "now": self._now(),
        }
        try:
            cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        except AQLQueryExecuteError as exc:
            if exc.error_code == 1200:  # write-write conflict: another writer held the task
                raise WriteConflictError(col.TASKS, "the task was changed at the same time") from exc
            raise
        doc = next(iter(cursor), None)
        return Task(**self._from_doc(doc)) if doc else None

    def clear_parked_recurrence(self, key: TaskKey) -> None:
        # ``keep_none=False`` removes an attribute set to ``null``; the field is no model field, so no other writer
        # of the task touches it. Absent attribute: the update is a no-op apart from the unchanged document.
        self.collection.update({"_key": key, "recurrence_rule_unconvertible": None}, keep_none=False)

    def delete_task(self, key: TaskKey) -> bool:
        task_id = f"{col.TASKS}/{key}"
        # A task a buffered completion closed leaves a tombstone, so a late replay does not report it done (WP 9.3).
        stored = get_document(self.collection, key)
        # Cascade-delete comments and audit entries for this task
        self.delete_comments_for_task(key)
        self._delete_audit_entries_for_task(key)
        # Delete outbound edges (instance_of, task_blocks from this task)
        for edge_col in [col.INSTANCE_OF, col.TASK_BLOCKS, col.TASK_CLONED_FROM]:
            self.delete_edges(edge_col, task_id)
        # Delete inbound edges (has_task, wf_generated, task_blocks, task_cloned_from to this task)
        for edge_col in [col.HAS_TASK, col.WF_GENERATED, col.TASK_BLOCKS, col.TASK_CLONED_FROM]:
            self.delete_edges(edge_col, task_id, direction="inbound")
        deleted = super().delete(key)
        if deleted and stored and stored.get("completion_client_event_id"):
            record_tombstone(
                self._db,
                tenant_key=str(stored.get("tenant_key") or ""),
                client_event_id=str(stored["completion_client_event_id"]),
                kind="task_completion",
            )
        return deleted

    def clear_assignee(self, *, tenant_key: str, user_key: str) -> int:
        """Unassign *user_key* from every task of *tenant_key* (#2114), also as its acting user (#3473).

        Returns the count of tasks changed.
        """
        if not tenant_key or not user_key:
            # An empty key would match every unassigned task of every tenant (``assigned_to_user_key`` may be
            # empty): refuse instead of rewriting rows that were never the account's.
            return 0
        query = f"""
        FOR doc IN {col.TASKS}
          FILTER doc.tenant_key == @tenant_key
          FILTER doc.assigned_to_user_key == @user_key OR doc.acting_user_key == @user_key
          UPDATE doc WITH {{
            assigned_to_user_key: doc.assigned_to_user_key == @user_key ? null : doc.assigned_to_user_key,
            acting_user_key: doc.acting_user_key == @user_key ? null : doc.acting_user_key,
            updated_at: @now
          }} IN {col.TASKS}
            OPTIONS {{ keepNull: true }}
          COLLECT WITH COUNT INTO cleared
          RETURN cleared
        """
        cursor = cast(
            Cursor,
            self._db.aql.execute(query, bind_vars={"tenant_key": tenant_key, "user_key": user_key, "now": self._now()}),
        )
        return int(next(iter(cursor), 0))

    def get_tasks_for_plant(
        self,
        plant_key: str,
        status: str | None = None,
        *,
        tenant_key: str,
        category: str | None = None,
        origins: Sequence[str] | None = None,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[Task]:
        """A plant's tasks **inside one tenant** (#927).

        This method selected on ``entity_key`` alone while its tenant-aware twin
        :meth:`get_tasks_for_entity` stood directly below it and did the same job
        correctly. ``plant_key`` comes from the URL of
        ``GET /t/{slug}/tasks/plants/{plant_key}``, so a member of tenant A read
        tenant B's task list — names, instructions, due dates, assignees.

        It is now a thin delegate to :meth:`get_tasks_for_entity` rather than a
        second copy of the same AQL: one predicate, one place to get it wrong.
        """
        self._require_tenant_key(tenant_key, "get_tasks_for_plant")
        return self.get_tasks_for_entity(
            "plant_instance",
            plant_key,
            tenant_key,
            status,
            category=category,
            origins=origins,
            offset=offset,
            limit=limit,
        )

    def get_tasks_for_run(self, run_key: str, status: str | None = None, *, tenant_key: str) -> list[Task]:
        """A run's tasks **inside one tenant** (#952).

        This was the last query in this repository still scanning ``tasks`` with
        no tenant predicate at all, sitting directly beside the ones #947
        hardened. Only internally reachable today (through
        ``PlantInstanceService._delete_orphaned_run_tasks``), which is precisely
        why it is worth closing now rather than when an endpoint reaches it:
        ``tenant_key`` is required and keyword-only, so a future caller cannot
        route a forgotten tenant through here.
        """
        self._require_tenant_key(tenant_key, "get_tasks_for_run")
        query = f"FOR doc IN {col.TASKS} FILTER doc.planting_run_key == @run_key AND doc.tenant_key == @tenant_key"
        bind_vars: dict = {"run_key": run_key, "tenant_key": tenant_key}
        if status:
            query += " FILTER doc.status == @status"
            bind_vars["status"] = status
        query += " SORT DATE_TIMESTAMP(doc.due_date) ASC RETURN doc"
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [Task(**self._from_doc(doc)) for doc in cursor]

    def get_tasks_for_entity(
        self,
        entity_type: str,
        entity_key: str,
        tenant_key: str,
        status: str | None = None,
        *,
        category: str | None = None,
        origins: Sequence[str] | None = None,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[Task]:
        """The single tenant-scoped "tasks of an entity" predicate (#927).

        Both entity keys and tenant keys arrive from request URLs, so the empty
        sentinel is rejected up front: an empty ``tenant_key`` would match only
        legacy tenantless tasks in AQL, but the guard keeps the *intent* explicit
        and stops a caller from routing a forgotten tenant through here.

        ``limit`` reads one window of ``offset``/``limit`` rows (MT-035, #2131),
        ordered by due date with ``_key`` breaking ties so pages never overlap;
        without it every matching task is returned, as the internal callers need.
        """
        self._require_tenant_key(tenant_key, "get_tasks_for_entity")
        query = (
            f"FOR doc IN {col.TASKS} "
            f"FILTER doc.entity_type == @entity_type AND doc.entity_key == @entity_key "
            f"AND doc.tenant_key == @tenant_key"
        )
        bind_vars: dict = {
            "entity_type": entity_type,
            "entity_key": entity_key,
            "tenant_key": tenant_key,
        }
        if status:
            query += " FILTER doc.status == @status"
            bind_vars["status"] = status
        # The same two optional narrowings the capped queue branch takes (#1503),
        # so a filter the page offers holds on both branches rather than on
        # whichever one the current scope happens to select.
        if category:
            query += " FILTER doc.category == @category"
            bind_vars["category"] = category
        if origins is not None:
            query += " FILTER doc.origin IN @origins"
            bind_vars["origins"] = list(origins)
        if limit is None:
            query += " SORT DATE_TIMESTAMP(doc.due_date) ASC RETURN doc"
        else:
            query += " SORT DATE_TIMESTAMP(doc.due_date) ASC, doc._key ASC LIMIT @offset, @limit RETURN doc"
            bind_vars["offset"] = offset or 0
            bind_vars["limit"] = limit
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [Task(**self._from_doc(doc)) for doc in cursor]

    def get_pending_tasks(
        self,
        offset: int = 0,
        limit: int = 50,
        *,
        tenant_key: str,
        category: str | None = None,
        origins: Sequence[str] | None = None,
    ) -> tuple[list[Task], int]:
        """Pending tasks **of one tenant** (#927, found alongside the five).

        Not one of the reported five: this one needed no foreign key at all.
        ``GET /t/{slug}/tasks/queue`` handed the *whole installation's* pending
        queue to any authenticated member, because the underlying
        :meth:`get_all_tasks` only filters by tenant when it is given one and the
        queue never gave it one.
        """
        self._require_tenant_key(tenant_key, "get_pending_tasks")
        filters: dict[str, str] = {"status": "pending"}
        if category:
            filters["category"] = category
        return self.get_all_tasks(offset, limit, filters, tenant_key=tenant_key, origins=origins)

    def get_pending_tasks_in_locations(
        self,
        location_keys: Sequence[str],
        limit: int,
        *,
        tenant_key: str,
        category: str | None = None,
        origins: Sequence[str] | None = None,
    ) -> list[Task]:
        """Pending tasks bound to one of ``location_keys`` or to a plant standing in one (GP-FR-080, GP-API-030).

        The same two bindings the plan's badge counter adds up (``garden_plan_repository._task_counters``). The list
        differs from the badge in two deliberate ways: it is the queue's ``pending`` set (a started task is not in
        ``/tasks/queue`` either) and it keeps suggestions, which the care tab shows in a section of their own
        (GP-FR-086) while the badge does not count them. The keys are the caller's already-verified subtree;
        the tenant predicate is still in the query, and a removed plant's task does not surface.
        An empty ``location_keys`` matches nothing (never "no filter").
        """
        self._require_tenant_key(tenant_key, "get_pending_tasks_in_locations")
        if not location_keys:
            return []
        query = (
            f"FOR doc IN {col.TASKS} "
            "FILTER doc.tenant_key == @tenant_key AND doc.status == 'pending' "
            "LET _plant = doc.entity_type == 'plant_instance' "
            f"? DOCUMENT(CONCAT('{col.PLANT_INSTANCES}/', doc.entity_key)) : null "
            "FILTER (doc.entity_type == 'location' AND doc.entity_key IN @location_keys) "
            "OR (_plant != null AND _plant.tenant_key == @tenant_key AND _plant.removed_on == null "
            "AND _plant.location_key IN @location_keys)"
        )
        bind_vars: dict[str, Any] = {"tenant_key": tenant_key, "location_keys": list(location_keys)}
        if category:
            query += " FILTER doc.category == @category"
            bind_vars["category"] = category
        if origins is not None:
            query += " FILTER doc.origin IN @origins"
            bind_vars["origins"] = list(origins)
        query += " SORT DATE_TIMESTAMP(doc.due_date) ASC, doc._key ASC LIMIT @limit RETURN doc"
        bind_vars["limit"] = limit
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [Task(**self._from_doc(doc)) for doc in cursor]

    def get_clone_entity_keys(self, source_key: str, *, tenant_key: str) -> set[str]:
        """The entities that already hold a clone of ``source_key`` (``task_cloned_from``), inside ``tenant_key``."""
        self._require_tenant_key(tenant_key, "get_clone_entity_keys")
        cursor = cast(
            "Cursor",
            self._db.aql.execute(
                f"FOR e IN {col.TASK_CLONED_FROM} FILTER e._to == @source "
                "LET clone = DOCUMENT(e._from) "
                "FILTER clone != null AND clone.tenant_key == @tenant_key AND clone.entity_key != null "
                "RETURN DISTINCT clone.entity_key",
                bind_vars={"source": f"{col.TASKS}/{source_key}", "tenant_key": tenant_key},
            ),
        )
        return {str(key) for key in cursor}

    def create_task_cloned_from_edge(self, clone_key: str, source_key: str) -> None:
        """Record that ``clone_key`` was cloned from ``source_key`` (``task_cloned_from``, clone → source)."""
        self.create_edge(col.TASK_CLONED_FROM, f"{col.TASKS}/{clone_key}", f"{col.TASKS}/{source_key}")

    def create_tasks_atomic(self, tasks: Sequence[Task], *, tenant_key: str) -> list[Task]:
        """The tasks with their ``has_task`` and ``instance_of`` edges in one stream transaction (#2462): all, or none.

        ``instance_of`` (task → task template) is written for a task that names its template, as
        :meth:`create_task` does: the tasks a bed template brings (GP-FR-087, #2897) keep the same link to their
        template as the tasks of a workflow run.
        """
        self._require_tenant_key(tenant_key, "create_tasks_atomic")
        if any(task.tenant_key != tenant_key for task in tasks):
            raise ValueError("create_tasks_atomic writes only tasks of the given tenant.")
        with stream_transaction(self._db, write=(col.TASKS, col.HAS_TASK, col.INSTANCE_OF), entity="task") as txn:
            stored_docs = [self._insert_in(txn, task) for task in tasks]
        return [self.wrap_document(doc) for doc in stored_docs]

    def _insert_in(self, txn: StreamTransaction, task: Task) -> dict[str, Any]:
        """One task and its edges inside the transaction; the stored task document."""
        txn.check_budget()
        stored: dict[str, Any] = txn.collection(col.TASKS).insert(self.insert_payload(task), return_new=True)["new"]
        task_id = f"{col.TASKS}/{stored['_key']}"
        entity_type = task.entity_type or ""
        if task.entity_key and entity_type in TASK_ENTITY_TYPE_TO_COLLECTION:
            txn.collection(col.HAS_TASK).insert(
                {
                    "_from": f"{TASK_ENTITY_TYPE_TO_COLLECTION[entity_type]}/{task.entity_key}",
                    "_to": task_id,
                    "created_at": stored["created_at"],
                    "target_type": entity_type,
                }
            )
        if task.template_key:
            txn.collection(col.INSTANCE_OF).insert(
                {
                    "_from": task_id,
                    "_to": f"{col.TASK_TEMPLATES}/{task.template_key}",
                    "created_at": stored["created_at"],
                }
            )
        return stored

    def get_overdue_tasks(self, *, tenant_key: str) -> list[Task]:
        """Overdue tasks **of one tenant** (#927, found alongside the five).

        Same shape as :meth:`get_pending_tasks`: ``GET /t/{slug}/tasks/overdue``
        selected on status and due date only, so it listed every tenant's overdue
        work.
        """
        self._require_tenant_key(tenant_key, "get_overdue_tasks")
        now = datetime.now(UTC).isoformat()
        query = (
            f"FOR doc IN {col.TASKS} "
            f"FILTER doc.tenant_key == @tenant_key "
            f"AND doc.status == 'pending' "
            f"AND DATE_TIMESTAMP(doc.due_date) != null "
            f"AND DATE_TIMESTAMP(doc.due_date) < DATE_TIMESTAMP(@now) "
            f"SORT DATE_TIMESTAMP(doc.due_date) ASC RETURN doc"
        )
        cursor = self._db.aql.execute(query, bind_vars={"now": now, "tenant_key": tenant_key})
        return [Task(**self._from_doc(doc)) for doc in cursor]

    #: Statuses under which a task still counts as "already there": the dedup
    #: predicates (care reminders, task names), the dashboard's "open" tiles.
    #:
    #: ONE definition for the class (#1573 review SCR-003). There were two class
    #: attributes with this value before — ``_CARE_OPEN_STATUSES`` here and
    #: ``_OPEN_STATUSES`` at the dashboard-counts section — and #1533 was about to
    #: add a third, which would have been *shadowed* by the later one anyway since
    #: both live in the same class body. A third copy is also how the set silently
    #: diverges: a future open status added in one place leaves the other predicate
    #: answering the old question. ``collections.CARE_TASK_OPEN_STATUSES`` (the
    #: unique index behind care-task dedup) is held equal to this by
    #: ``tests/unit/data_access/test_care_task_dedup_index.py`` — index and lookup
    #: must agree on "open" or one of them is inert.
    _OPEN_STATUSES = [TaskStatus.PENDING.value, TaskStatus.IN_PROGRESS.value]

    #: Care-reminder spelling of the same set — an alias, not a copy.
    _CARE_OPEN_STATUSES = _OPEN_STATUSES

    def list_open_tasks_due(self, *, tenant_key: str, due_from: datetime, due_before: datetime) -> list[Task]:
        """Open tasks of one tenant due in ``[due_from, due_before)`` whose reminder is a ``task.due`` (#3473).

        The bounds are compared as instants, like in :meth:`list_open_care_reminders_due`. The result is bounded by
        the window, so it is read in one cursor.
        """
        self._require_tenant_key(tenant_key, "list_open_tasks_due")
        query = """
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.status IN @open_statuses
            FILTER doc.suggested != true
            LET due = DATE_TIMESTAMP(doc.due_date)
            FILTER due != null
            FILTER due >= DATE_TIMESTAMP(@due_from) AND due < DATE_TIMESTAMP(@due_before)
            SORT doc._key
            RETURN doc
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "open_statuses": self._CARE_OPEN_STATUSES,
            "due_from": due_from.isoformat(),
            "due_before": due_before.isoformat(),
        }
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        # The model decides, not a second spelling of the rule in AQL (#3473).
        tasks = (self.wrap_document(dict(doc)) for doc in cursor)
        return [task for task in tasks if not task.is_told_by_the_care_path]

    def list_open_care_reminders_due(
        self,
        *,
        tenant_key: str,
        due_until: datetime,
        due_from: datetime | None = None,
    ) -> list[Task]:
        """Open care reminders of ONE tenant whose due date lies in ``[due_from, due_until]`` (MT-032, #2128).

        The notification beats (``notifications.dispatch_due_care``,
        ``notifications.send_daily_summary``) used to read the WHOLE ``tasks``
        collection of every tenant into the worker and pick out the open care
        reminders of the day in Python — worker memory grew with the installation's
        total task count. The selection now runs in the database, per tenant:
        category, open status and due window are AQL filters, so the worker holds one
        tenant's due reminders at a time.

        ``due_from=None`` leaves the window open towards the past (overdue
        reminders included, the daily summary's question). Both bounds are
        inclusive and compared as instants: ``DATE_TIMESTAMP`` parses the stored ISO
        string with its offset, and reads one stored without an offset as UTC —
        the same reading the beats apply (``due_dt.replace(tzinfo=UTC)``). A row
        without a parseable due date is not due.

        The result is bounded by one tenant's open care reminders, of which the
        unique dedup index (``CARE_TASK_DEDUP_INDEX_FIELDS``) admits at most one per
        (plant, reminder type), so it is read in one cursor rather than paged.
        """
        self._require_tenant_key(tenant_key, "list_open_care_reminders_due")
        query = """
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.category == @care_category
            FILTER doc.status IN @open_statuses
            LET due = DATE_TIMESTAMP(doc.due_date)
            FILTER due != null
            FILTER due <= DATE_TIMESTAMP(@due_until)
            FILTER @due_from == null OR due >= DATE_TIMESTAMP(@due_from)
            SORT doc._key
            RETURN doc
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "care_category": self._CARE_CATEGORY,
            "open_statuses": self._CARE_OPEN_STATUSES,
            "due_until": due_until.isoformat(),
            "due_from": due_from.isoformat() if due_from is not None else None,
        }
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        return [Task(**self._from_doc(doc)) for doc in cursor]

    def _read_watering_reminders(self, condition: str, tenant_key: str, bind_vars: dict[str, Any]) -> list[Task]:
        """Open watering reminders of one tenant under *condition* (a constant of this class, never request input).

        Bounded like :meth:`list_open_care_reminders_due`: the dedup index admits one open row per plant.
        """
        query = f"""
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.category == @care_category
            FILTER doc.entity_type == 'plant_instance' AND doc.entity_key != null
            FILTER {col.care_task_type_aql("doc")} == @reminder_type
            {condition}
            SORT doc._key
            RETURN doc
        """
        binds: dict[str, Any] = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "care_category": self._CARE_CATEGORY,
            "reminder_type": ReminderType.WATERING.value,
            **bind_vars,
        }
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=binds))
        return [Task(**self._from_doc(doc)) for doc in cursor]

    def list_deferrable_watering_tasks(self, *, tenant_key: str, due_until: datetime) -> list[Task]:
        self._require_tenant_key(tenant_key, "list_deferrable_watering_tasks")
        return self._read_watering_reminders(
            """FILTER doc.status == @pending
            LET due = DATE_TIMESTAMP(doc.due_date)
            FILTER due != null
            FILTER due <= DATE_TIMESTAMP(@due_until) OR doc.watering_deferral != null""",
            tenant_key,
            {"pending": TaskStatus.PENDING.value, "due_until": due_until.isoformat()},
        )

    def list_deferred_watering_tasks(self, *, tenant_key: str) -> list[Task]:
        self._require_tenant_key(tenant_key, "list_deferred_watering_tasks")
        return self._read_watering_reminders(
            "FILTER doc.status IN @open_statuses AND doc.watering_deferral != null",
            tenant_key,
            {"open_statuses": self._CARE_OPEN_STATUSES},
        )

    def list_deferrable_plan_watering_tasks(self, *, tenant_key: str, due_until: datetime) -> list[Task]:
        self._require_tenant_key(tenant_key, "list_deferrable_plan_watering_tasks")
        query = """
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.category == @category AND doc.status == @pending
            FILTER doc.planting_run_key != null AND doc.name != null
            FILTER STARTS_WITH(doc.name, CONCAT('watering:', doc.planting_run_key, ':'))
            LET due = DATE_TIMESTAMP(doc.due_date)
            FILTER due != null
            FILTER due <= DATE_TIMESTAMP(@due_until) OR doc.watering_deferral != null
            SORT due, doc._key
            RETURN doc
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "category": TaskCategory.FEEDING.value,
            "pending": TaskStatus.PENDING.value,
            "due_until": due_until.isoformat(),
        }
        cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        return [Task(**self._from_doc(doc)) for doc in cursor]

    def skip_pending_task(self, task: Task, *, tenant_key: str) -> Task | None:
        self._require_tenant_key(tenant_key, "skip_pending_task")
        now = self._now()
        return self._write_while_pending(
            task, tenant_key=tenant_key, changes={"status": TaskStatus.SKIPPED.value, "completed_at": now}, now=now
        )

    def write_pending_instruction(self, task: Task, *, tenant_key: str, instruction: str) -> Task | None:
        self._require_tenant_key(tenant_key, "write_pending_instruction")
        return self._write_while_pending(
            task, tenant_key=tenant_key, changes={"instruction": instruction}, now=self._now()
        )

    def write_pending_due_date(
        self, task: Task, *, tenant_key: str, due_date: datetime, instruction: str
    ) -> Task | None:
        self._require_tenant_key(tenant_key, "write_pending_due_date")
        serialised = self._to_doc(task.model_copy(update={"due_date": due_date}), exclude_none=False)
        return self._write_while_pending(
            task,
            tenant_key=tenant_key,
            changes={"due_date": serialised["due_date"], "instruction": instruction},
            now=self._now(),
        )

    def complete_task_unless_settled(self, task: Task, *, tenant_key: str, completed_at: datetime) -> Task | None:
        self._require_tenant_key(tenant_key, "complete_task_unless_settled")
        query = """
        FOR doc IN @@col
            FILTER doc._key == @key AND doc.tenant_key == @tenant_key AND doc.status NOT IN @settled
            UPDATE doc WITH { status: @completed, completed_at: @completed_at, updated_at: @now } IN @@col
            RETURN NEW
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "key": task.key,
            "tenant_key": tenant_key,
            "settled": [TaskStatus.COMPLETED.value, TaskStatus.SKIPPED.value],
            "completed": TaskStatus.COMPLETED.value,
            "completed_at": completed_at.isoformat(),
            "now": self._now(),
        }
        return self._first_written(lambda: self._db.aql.execute(query, bind_vars=bind_vars))

    def complete_tasks_unless_settled(
        self, tasks: Sequence[Task], *, tenant_key: str, completed_at: datetime
    ) -> list[Task]:
        self._require_tenant_key(tenant_key, "complete_tasks_unless_settled")
        if not tasks:
            return []
        query = """
        FOR doc IN @@col
            FILTER doc._key IN @keys AND doc.tenant_key == @tenant_key AND doc.status NOT IN @settled
            UPDATE doc WITH { status: @completed, completed_at: @completed_at, updated_at: @now } IN @@col
            RETURN NEW
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "keys": [task.key for task in tasks],
            "tenant_key": tenant_key,
            "settled": [TaskStatus.COMPLETED.value, TaskStatus.SKIPPED.value],
            "completed": TaskStatus.COMPLETED.value,
            "completed_at": completed_at.isoformat(),
            "now": self._now(),
        }
        try:
            cursor = cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars))
        except AQLQueryExecuteError as exc:
            mapped = conflict_error_for(exc, entity=self._collection_name)
            if mapped is None:
                raise
            raise mapped from exc
        return [Task(**self._from_doc(doc)) for doc in cursor]

    def create_plan_task(self, task: Task) -> Task | None:
        # The name is free text (it holds a channel id), a document key is not.
        name_key = hashlib.sha256(f"{task.tenant_key}\n{task.name}".encode()).hexdigest()
        payload = self.insert_payload(task) | {"_key": f"plan-{name_key}"}
        try:
            result = cast(dict[str, Any], self.collection.insert(payload, return_new=True))
        except DocumentInsertError as exc:
            if exc.error_code in (WRITE_WRITE_CONFLICT, UNIQUE_CONSTRAINT_VIOLATED):
                return None
            raise
        return Task(**self._from_doc(result["new"]))

    def write_watering_deferral(
        self,
        task: Task,
        *,
        tenant_key: str,
        due_date: datetime,
        deferral: WateringDeferral | None,
        restored_on: date | None,
        status: TaskStatus = TaskStatus.PENDING,
    ) -> Task | None:
        self._require_tenant_key(tenant_key, "write_watering_deferral")
        # Serialised (and validated) by the house helper, so the stored instants have the shape every reader knows.
        serialised = self._to_doc(
            task.model_copy(
                update={"due_date": due_date, "watering_deferral": deferral, "deferral_restored_on": restored_on}
            ),
            exclude_none=False,
        )
        return self._write_while_pending(
            task,
            tenant_key=tenant_key,
            changes={
                name: serialised[name]
                for name in ("due_date", "watering_deferral", "deferral_restored_on", "postponed_from")
            },
            now=self._now(),
            status=status,
        )

    def _write_while_pending(
        self,
        task: Task,
        *,
        tenant_key: str,
        changes: dict[str, Any],
        now: str,
        status: TaskStatus = TaskStatus.PENDING,
    ) -> Task | None:
        """Write *changes* while the stored task has *status* and stands where *task* was read; else ``None``."""
        query = """
        FOR doc IN @@col
            FILTER doc._key == @key AND doc.tenant_key == @tenant_key AND doc.status == @expected_status
            FILTER DATE_TIMESTAMP(doc.due_date) == DATE_TIMESTAMP(@expected_due)
            FILTER doc.deferral_restored_on == @expected_restored_on
            UPDATE doc WITH MERGE(@changes, { updated_at: @now }) IN @@col
            OPTIONS { keepNull: true, mergeObjects: false }
            RETURN NEW
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "key": task.key,
            "tenant_key": tenant_key,
            "expected_status": TaskStatus(status).value,
            "expected_due": task.due_date.isoformat() if task.due_date is not None else None,
            "expected_restored_on": task.deferral_restored_on.isoformat() if task.deferral_restored_on else None,
            "changes": changes,
            "now": now,
        }
        return self._first_written(lambda: self._db.aql.execute(query, bind_vars=bind_vars))

    def _first_written(self, execute: Callable[[], Any]) -> Task | None:
        """The task a conditional update wrote; ``None`` when its condition no longer held.

        The caller executes, so the query text stays beside its ``execute`` for the guards that read it.
        """
        try:
            cursor = cast(Cursor, execute())
        except AQLQueryExecuteError as exc:
            if exc.error_code == 1200:  # write-write conflict: the other writer of the task wins
                return None
            raise
        doc = next(iter(cursor), None)
        return Task(**self._from_doc(doc)) if doc else None

    def find_open_care_task(
        self,
        entity_key: str,
        reminder_type: ReminderType,
        tenant_key: str,
        *,
        include_completed_today: bool = True,
    ) -> Task | None:
        """Single tenant-scoped care-reminder idempotency lookup (#509).

        Returns the newest care-reminder task that still "satisfies" the reminder
        for ``(tenant_key, entity_key, reminder_type)``, or ``None`` when none
        exists. A task satisfies the reminder while it is still open
        (``PENDING``/``IN_PROGRESS``) or — when ``include_completed_today`` — was
        completed on the current **UTC** day (the recency rule that stops a
        reminder confirmed earlier the same day from re-materializing).

        **Clock: UTC, on both sides of the comparison.** ``completed_at`` is
        always stamped with ``datetime.now(UTC)`` and persisted as an ISO string,
        so ``LEFT(doc.completed_at, 10)`` is a *UTC* calendar date. The ``@today``
        bind var is therefore derived from ``datetime.now(UTC).date()`` — never
        from ``date.today()``, which is the *local server* date. The two agree
        only on a UTC host; anywhere else they diverge for part of the day and the
        recency rule silently evaluates the wrong day, either failing to suppress
        a duplicate or suppressing a legitimate reminder depending on the offset
        direction (#772). Same UTC convention as the care notification producers
        in ``app.tasks.notification_tasks``. Pinned by
        ``test_find_open_care_task_repo.py::test_recency_rule_uses_utc_not_local_date``.

        This is THE single care-task dedup predicate: the service creation paths
        (:meth:`CareReminderService._ensure_care_task`,
        :meth:`CareReminderService.ensure_next_watering_task`), the dashboard
        auto-complete (:meth:`CareReminderService._complete_pending_care_task`)
        and the daily ``generate_due_care_reminders`` Celery producer all route
        through it, so no path can drift. Crucially the filter is scoped by
        ``tenant_key`` in the DB, so a care task in another tenant can never
        match — closing the tenant-blind gap the old
        ``find_by_field("entity_key", …)`` scans left open (#509).

        The reminder type is matched on the task's ``reminder_type`` through
        :func:`~app.data_access.arango.collections.care_task_type_aql`, the
        expression the dedup index uses too (#3398); newest is
        ``due_date`` then ``created_at`` descending, so ties keep the latest task.
        """
        query = f"""
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.entity_key == @entity_key
            FILTER doc.category == @care_category
            FILTER {col.care_task_type_aql("doc")} == @reminder_type
            FILTER doc.status IN @open_statuses
                OR (@include_completed_today
                    AND doc.status == @completed_status
                    AND doc.completed_at != null
                    AND LEFT(doc.completed_at, 10) >= @today)
            SORT DATE_TIMESTAMP(doc.due_date) DESC, DATE_TIMESTAMP(doc.created_at) DESC
            LIMIT 1
            RETURN doc
        """
        bind_vars = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "entity_key": entity_key,
            "care_category": TaskCategory.CARE_REMINDER.value,
            "reminder_type": reminder_type.value,
            "open_statuses": self._CARE_OPEN_STATUSES,
            "completed_status": TaskStatus.COMPLETED.value,
            "include_completed_today": include_completed_today,
            # UTC, matching the UTC ``completed_at`` this is compared against.
            # ``date.today()`` (local server date) would drift by a day (#772).
            "today": datetime.now(UTC).date().isoformat(),
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        doc = next(cursor, None)
        return Task(**self._from_doc(doc)) if doc is not None else None

    def find_open_care_tasks(
        self, entity_keys: Sequence[str], reminder_type: ReminderType, *, tenant_key: str
    ) -> dict[str, Task]:
        self._require_tenant_key(tenant_key, "find_open_care_tasks")
        if not entity_keys:
            return {}
        query = f"""
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.entity_key IN @entity_keys
            FILTER doc.category == @care_category
            FILTER {col.care_task_type_aql("doc")} == @reminder_type
            FILTER doc.status IN @open_statuses
            SORT DATE_TIMESTAMP(doc.due_date) DESC, DATE_TIMESTAMP(doc.created_at) DESC
            RETURN doc
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "@col": self._collection_name,
                "tenant_key": tenant_key,
                "entity_keys": list(entity_keys),
                "care_category": TaskCategory.CARE_REMINDER.value,
                "reminder_type": reminder_type.value,
                "open_statuses": self._CARE_OPEN_STATUSES,
            },
        )
        newest: dict[str, dict[str, Any]] = {}
        for doc in cast(Cursor, cursor):
            newest.setdefault(doc["entity_key"], doc)
        return {key: Task(**self._from_doc(doc)) for key, doc in newest.items()}

    def find_open_task_by_name(self, name: str, *, tenant_key: str) -> Task | None:
        """The single tenant-scoped "is this task already there?" lookup (#1533).

        Returns the tenant's newest still-open (``pending``/``in_progress``) task
        with exactly this ``name``, or ``None``. Task names of the generators that
        use this are deterministic keys (``maintenance:<type>:<tank_key>``,
        ``flush:runoff_trend:<plant_key>``), so name equality *is* the idempotency
        question — the shape :meth:`find_open_care_task` already answers for care
        reminders.

        Both properties matter and neither was true of what this replaces
        (``get_all_tasks(0, 200, {"category": ...})`` narrowed in Python):

        * **Tenant-scoped in the store.** ``get_all_tasks`` filters by tenant only
          when it is given one, and the two beat tasks gave it none, so one
          tenant's idempotency was decided from every tenant's rows.
        * **No cap to fall off.** A client-side narrowing over a 200-row page stops
          seeing the match once the installation holds more maintenance tasks than
          the page, and the beat run then creates a duplicate on every pass — the
          #1503 class one layer down. The predicate sits in front of the
          ``LIMIT 1`` here, so the answer does not depend on a page size.
        """
        self._require_tenant_key(tenant_key, "find_open_task_by_name")
        query = """
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.name == @name
            FILTER doc.status IN @open_statuses
            SORT DATE_TIMESTAMP(doc.due_date) DESC, DATE_TIMESTAMP(doc.created_at) DESC
            LIMIT 1
            RETURN doc
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "@col": self._collection_name,
                "tenant_key": tenant_key,
                "name": name,
                "open_statuses": self._OPEN_STATUSES,
            },
        )
        doc = next(cursor, None)
        return Task(**self._from_doc(doc)) if doc is not None else None

    def find_last_settled_task_by_name(self, name: str, *, tenant_key: str) -> Task | None:
        """The tenant's task with exactly this ``name`` that was completed or skipped last (#3433).

        The counterpart of :meth:`find_open_task_by_name`: a generator that derives
        its task from readings asks it which readings the last task has answered.
        """
        self._require_tenant_key(tenant_key, "find_last_settled_task_by_name")
        query = """
        FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.name == @name
            FILTER doc.status IN @settled_statuses
            FILTER DATE_TIMESTAMP(doc.completed_at) != null
            SORT DATE_TIMESTAMP(doc.completed_at) DESC
            LIMIT 1
            RETURN doc
        """
        cursor = cast(
            Cursor,
            self._db.aql.execute(
                query,
                bind_vars={
                    "@col": self._collection_name,
                    "tenant_key": tenant_key,
                    "name": name,
                    "settled_statuses": [TaskStatus.COMPLETED.value, TaskStatus.SKIPPED.value],
                },
            ),
        )
        doc = next(cursor, None)
        return Task(**self._from_doc(doc)) if doc is not None else None

    def get_blocking_tasks(self, task_key: TaskKey) -> list[dict]:
        task_id = f"{col.TASKS}/{task_key}"
        query = f"""
        FOR e IN {col.TASK_BLOCKS}
            FILTER e._to == @task_id
            FOR t IN {col.TASKS}
                FILTER t._key == PARSE_IDENTIFIER(e._from).key
                FILTER t.status NOT IN ['completed', 'skipped']
                RETURN {{key: t._key, name: t.name, status: t.status}}
        """
        cursor = self._db.aql.execute(query, bind_vars={"task_id": task_id})
        return list(cursor)

    # ── WorkflowExecution ──

    def create_workflow_execution(self, execution: WorkflowExecution) -> WorkflowExecution:
        coll = self._db.collection(col.WORKFLOW_EXECUTIONS)
        data = self._to_doc(execution)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        if not data.get("started_at"):
            data["started_at"] = now
        result = coll.insert(data, return_new=True)
        we = WorkflowExecution(**self._from_doc(result["new"]))

        # Create wf_executing edge from entity to execution
        entity_collection = None
        entity_key = None
        target_type = None
        if execution.entity_key and execution.entity_type:
            entity_collection = ENTITY_TYPE_TO_COLLECTION.get(execution.entity_type)
            entity_key = execution.entity_key
            target_type = execution.entity_type

        if entity_collection and entity_key:
            wfe_id = f"{col.WORKFLOW_EXECUTIONS}/{we.key}"
            self.create_edge(
                col.WF_EXECUTING,
                f"{entity_collection}/{entity_key}",
                wfe_id,
                data={"target_type": target_type},
            )
        return we

    def get_workflow_execution_by_key(self, key: WorkflowExecutionKey, *, tenant_key: str) -> WorkflowExecution | None:
        """The execution ``key`` if ``tenant_key`` owns it, else ``None`` (#1714).

        The owner is resolved exactly as the listing resolves it
        (:data:`_EXECUTION_OWNER`). A foreign execution and an orphaned one (its
        entity gone, or a type that names no collection) come back as ``None``,
        the same as an unknown key — the caller cannot tell them apart, which is
        the point: Arango keys ascend, and a distinguishable answer would be an
        existence oracle over every other tenant's executions.
        """
        self._require_tenant_key(tenant_key, "get_workflow_execution_by_key")
        query = f"""
        FOR we IN {col.WORKFLOW_EXECUTIONS}
          FILTER we._key == @key
          {_EXECUTION_OWNER}
          FILTER owner == @tenant_key
          LIMIT 1
          RETURN we
        """
        cursor = self._db.aql.execute(query, bind_vars={"key": key, "tenant_key": tenant_key})
        doc = next(iter(cursor), None)
        return WorkflowExecution(**self._from_doc(doc)) if doc else None

    def get_workflow_execution_or_raise(self, key: WorkflowExecutionKey, *, tenant_key: str) -> WorkflowExecution:
        return self.get_or_raise_by(
            lambda k: self.get_workflow_execution_by_key(k, tenant_key=tenant_key), "WorkflowExecution", key
        )

    def update_workflow_execution(self, key: WorkflowExecutionKey, execution: WorkflowExecution) -> WorkflowExecution:
        coll = self._db.collection(col.WORKFLOW_EXECUTIONS)
        data = self._to_doc(execution)
        data["updated_at"] = self._now()
        data["_key"] = key
        result = coll.update(data, return_new=True)
        return WorkflowExecution(**self._from_doc(result["new"]))

    # ── Comments ──

    def create_comment(self, comment: TaskComment) -> TaskComment:
        coll = self._db.collection(col.TASK_COMMENTS)
        data = self._to_doc(comment)
        now = self._now()
        data["created_at"] = now
        data["updated_at"] = now
        result = coll.insert(data, return_new=True)
        tc = TaskComment(**self._from_doc(result["new"]))

        self.create_edge(
            col.TASK_HAS_COMMENT,
            f"{col.TASKS}/{comment.task_key}",
            f"{col.TASK_COMMENTS}/{tc.key}",
        )
        return tc

    def get_comments_for_task(self, task_key: str, *, tenant_key: str) -> list[TaskComment]:
        """A task's comments **inside one tenant** (#927).

        ``TaskComment`` carries no ``tenant_key`` of its own, so the predicate is
        taken from the parent task: a comment belongs to whatever tenant its task
        belongs to. That is a genuine data-access-layer filter — no schema change,
        no migration — and it means the tenant scope no longer depends on the
        caller having verified the task first. It had (``TaskService.list_comments``
        loads the task before asking), which is why this was not exploitable; it
        was one careless new caller away from being so.
        """
        self._require_tenant_key(tenant_key, "get_comments_for_task")
        # The ``LET`` sits inside the ``FOR`` because AQL has no top-level
        # ``FILTER``; it is loop-invariant, so the optimiser hoists it out
        # (``move-calculations-up``) and the parent document is read once.
        query = f"""
        FOR doc IN {col.TASK_COMMENTS}
          FILTER doc.task_key == @task_key
          LET task = DOCUMENT(CONCAT(@task_collection, "/", @task_key))
          FILTER task != null AND task.tenant_key == @tenant_key
          SORT DATE_TIMESTAMP(doc.created_at) ASC
          RETURN doc
        """
        cursor = self._db.aql.execute(
            query,
            bind_vars={
                "task_collection": col.TASKS,
                "task_key": task_key,
                "tenant_key": tenant_key,
            },
        )
        return [TaskComment(**self._from_doc(doc)) for doc in cursor]

    def get_comment_by_key(self, key: str) -> TaskComment | None:
        doc = get_document(self._db.collection(col.TASK_COMMENTS), key)
        return TaskComment(**self._from_doc(doc)) if doc else None

    def stored_comment_task(self, key: str) -> str | None:
        doc = get_document(self._db.collection(col.TASK_COMMENTS), key)
        return None if doc is None else str(doc.get("task_key") or "")

    def get_comment_or_raise(self, key: str) -> TaskComment:
        return self.get_or_raise_by(self.get_comment_by_key, "TaskComment", key)

    def update_comment(self, key: str, comment: TaskComment) -> TaskComment:
        coll = self._db.collection(col.TASK_COMMENTS)
        data = self._to_doc(comment)
        data["updated_at"] = self._now()
        result = coll.update({"_key": key, **data}, return_new=True)
        return TaskComment(**self._from_doc(result["new"]))

    def delete_comment(self, key: str) -> bool:
        comment_id = f"{col.TASK_COMMENTS}/{key}"
        # Delete task_has_comment edges pointing to this comment
        query = f"FOR e IN {col.TASK_HAS_COMMENT} FILTER e._to == @comment_id REMOVE e IN {col.TASK_HAS_COMMENT}"
        self._db.aql.execute(query, bind_vars={"comment_id": comment_id})
        try:
            self._db.collection(col.TASK_COMMENTS).delete(key)
            return True
        except Exception:
            return False

    def delete_comments_for_task(self, task_key: str) -> int:
        task_id = f"{col.TASKS}/{task_key}"
        # Delete edges from task to comments
        query = f"FOR e IN {col.TASK_HAS_COMMENT} FILTER e._from == @task_id REMOVE e IN {col.TASK_HAS_COMMENT}"
        self._db.aql.execute(query, bind_vars={"task_id": task_id})
        # Delete comment documents
        count_query = (
            f"FOR doc IN {col.TASK_COMMENTS} "
            f"FILTER doc.task_key == @task_key "
            f"COLLECT WITH COUNT INTO total "
            f"RETURN total"
        )
        count_cursor = self._db.aql.execute(count_query, bind_vars={"task_key": task_key})
        count = next(count_cursor, 0)
        delete_query = (
            f"FOR doc IN {col.TASK_COMMENTS} FILTER doc.task_key == @task_key REMOVE doc IN {col.TASK_COMMENTS}"
        )
        self._db.aql.execute(delete_query, bind_vars={"task_key": task_key})
        return count

    # ── Audit ──

    def create_audit_entry(self, entry: TaskAuditEntry) -> TaskAuditEntry:
        coll = self._db.collection(col.TASK_AUDIT_ENTRIES)
        data = self._to_doc(entry)
        if not data.get("changed_at"):
            data["changed_at"] = self._now()
        result = coll.insert(data, return_new=True)
        ae = TaskAuditEntry(**self._from_doc(result["new"]))

        self.create_edge(
            col.TASK_HAS_AUDIT,
            f"{col.TASKS}/{entry.task_key}",
            f"{col.TASK_AUDIT_ENTRIES}/{ae.key}",
        )
        return ae

    def get_audit_entries_for_task(self, task_key: str) -> list[TaskAuditEntry]:
        query = (
            f"FOR doc IN {col.TASK_AUDIT_ENTRIES} FILTER doc.task_key == @task_key "
            "SORT DATE_TIMESTAMP(doc.changed_at) DESC RETURN doc"
        )
        cursor = self._db.aql.execute(query, bind_vars={"task_key": task_key})
        return [TaskAuditEntry(**self._from_doc(doc)) for doc in cursor]

    def _delete_audit_entries_for_task(self, task_key: str) -> None:
        """Internal helper to cascade-delete audit entries for a task."""
        task_id = f"{col.TASKS}/{task_key}"
        query = f"FOR e IN {col.TASK_HAS_AUDIT} FILTER e._from == @task_id REMOVE e IN {col.TASK_HAS_AUDIT}"
        self._db.aql.execute(query, bind_vars={"task_id": task_id})
        delete_query = (
            f"FOR doc IN {col.TASK_AUDIT_ENTRIES} "
            f"FILTER doc.task_key == @task_key "
            f"REMOVE doc IN {col.TASK_AUDIT_ENTRIES}"
        )
        self._db.aql.execute(delete_query, bind_vars={"task_key": task_key})

    # ── Dormant ──

    def get_dormant_tasks_for_phase(self, plant_key: str, phase_name: str) -> list[Task]:
        query = (
            f"FOR plant IN {col.PLANT_INSTANCES} FILTER plant._key == @plant_key "
            f"FOR t IN {col.TASKS} "
            f"FILTER t.status == 'dormant' AND (t.tenant_key || '') == (plant.tenant_key || '') "
            f"AND t.entity_type == 'plant_instance' AND t.entity_key == @plant_key "
            f"AND (t.trigger_phase_override == @phase "
            f"OR (t.trigger_phase_override == null AND t.trigger_phase == @phase)) "
            f"RETURN t"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={"plant_key": plant_key, "phase": phase_name},
        )
        return [Task(**self._from_doc(doc)) for doc in cursor]

    # ── Activity edge ──

    def create_task_activity_edge(self, task_key: str, activity_key: str) -> None:
        self.create_edge(
            col.TASK_USES_ACTIVITY,
            f"{col.TASKS}/{task_key}",
            f"{col.ACTIVITIES}/{activity_key}",
        )

    # ── Auto-generated workflow lookup ──

    def get_auto_generated_workflow_for_species(
        self,
        species_key: str,
        tenant_key: str = "",
    ) -> WorkflowTemplate | None:
        """Return the caller's generated activity plan for a species (#1003).

        A generated plan is a **hybrid** row, and both halves have to be served
        or the feature breaks in one direction or the other:

        * The plan the generator persists is **global** — ``tenant_key == ""``,
          ``is_system == False`` — and is the shared template every tenant reads
          until they have edited it.
        * A tenant that *has* edited it owns a private copy carrying their own
          ``tenant_key``, and from then on that copy is their plan.

        So the predicate is a union, never an equality. ``doc.tenant_key ==
        @tenant_key`` on its own would match **nothing at all** for every tenant
        that has not forked yet — every generated plan in an existing
        installation is global — and would pass every cross-tenant negative test
        by killing the feature outright. That is PR #324's regression class, and
        PR #999 records that it was live on exactly this query.

        The ``SORT`` is what makes the union unambiguous: the caller's own row
        sorts ahead of the shared one, so a tenant with a copy gets the copy and
        everybody else gets the template. ``created_at DESC`` then breaks ties
        within a tier, as before.

        ``tenant_key == ""`` (no tenant in play — an internal caller rather than
        a route) collapses the union onto the global rows and reproduces the
        pre-#1003 answer exactly.
        """
        # Shared hybrid-catalog union (SEC-B4 / #324). The SORT tie-break below
        # is what disambiguates the union — the caller's own row sorts ahead of
        # the shared one — and MUST be preserved.
        predicate, predicate_vars = tenant_union_predicate(tenant_key)
        query = (
            f"FOR doc IN {col.WORKFLOW_TEMPLATES} "
            f"FILTER doc.auto_generated == true AND doc.species_key == @species_key "
            f"FILTER {predicate} "
            f"SORT (doc.tenant_key == @tenant_key ? 0 : 1) ASC, DATE_TIMESTAMP(doc.created_at) DESC "
            f"LIMIT 1 "
            f"RETURN doc"
        )
        cursor = self._db.aql.execute(
            query,
            bind_vars={"species_key": species_key, **predicate_vars},
        )
        doc = next(cursor, None)
        return WorkflowTemplate(**self._from_doc(doc)) if doc else None

    def delete_task_templates_for_workflow(self, wf_key: str) -> int:
        wf_id = f"{col.WORKFLOW_TEMPLATES}/{wf_key}"
        # Delete wf_contains edges
        query = f"FOR e IN {col.WF_CONTAINS} FILTER e._from == @wf_id REMOVE e IN {col.WF_CONTAINS}"
        self._db.aql.execute(query, bind_vars={"wf_id": wf_id})
        # Count and delete task templates
        count_query = (
            f"FOR doc IN {col.TASK_TEMPLATES} "
            f"FILTER doc.workflow_template_key == @key "
            f"COLLECT WITH COUNT INTO total "
            f"RETURN total"
        )
        count_cursor = self._db.aql.execute(count_query, bind_vars={"key": wf_key})
        count = next(count_cursor, 0)
        delete_query = (
            f"FOR doc IN {col.TASK_TEMPLATES} "
            f"FILTER doc.workflow_template_key == @key "
            f"REMOVE doc IN {col.TASK_TEMPLATES}"
        )
        self._db.aql.execute(delete_query, bind_vars={"key": wf_key})
        return count

    def get_workflow_usage_stats(
        self, wf_keys: list[str], *, tenant_key: str, language: str = CANONICAL_NAME_LANGUAGE
    ) -> dict[str, dict]:
        """Return species_name (in ``language``, #2902) and the tenant's assigned entity count per workflow key.

        A system template is shared, its tasks are not: counted over every tenant,
        ``entity_count`` told each tenant how many entities *all* tenants ran the
        template on (#1708). Only ``tenant_key``'s tasks count.

        The template's species is named only when the tenant may read it: a template may
        carry a stored key to another tenant's private species (#1963).
        """
        self._require_tenant_key(tenant_key, "get_workflow_usage_stats")
        if not wf_keys:
            return {}
        query = f"""
        FOR wf_key IN @wf_keys
          LET wf = DOCUMENT(CONCAT('{col.WORKFLOW_TEMPLATES}/', wf_key))
          LET stored_sp = wf.species_key != null
            ? DOCUMENT(CONCAT('{col.SPECIES}/', wf.species_key))
            : null
          LET sp = {_READABLE_STORED_SPECIES}
          LET tt_keys = (
            FOR tt IN {col.TASK_TEMPLATES}
              FILTER tt.workflow_template_key == wf_key
              RETURN tt._key
          )
          LET entity_keys = (
            FOR t IN {col.TASKS}
              FILTER t.template_key IN tt_keys AND t.entity_key != null
              FILTER t.tenant_key == @tenant_key
              RETURN DISTINCT t.entity_key
          )
          RETURN {{
            wf_key: wf_key,
            {_SPECIES_NAME_FIELDS},
            entity_count: LENGTH(entity_keys)
          }}
        """
        cursor = self._db.aql.execute(query, bind_vars={"wf_keys": wf_keys, "tenant_key": tenant_key})
        result: dict[str, dict] = {}
        for row in cursor:
            result[row["wf_key"]] = {
                "species_name": _pop_species_display_name(row, language),
                "entity_count": row["entity_count"],
            }
        return result

    def get_executions_for_template(
        self,
        template_key: str,
        *,
        tenant_key: str,
        offset: int = 0,
        limit: int = 50,
        language: str = CANONICAL_NAME_LANGUAGE,
    ) -> list[dict]:
        """Return ``tenant_key``'s executions of a template, newest first, with enriched entity info.

        ``species_name`` is the plant's species display name in ``language`` (#2902).

        ``WorkflowExecution`` carries no ``tenant_key``; it belongs to the entity
        it runs on. A shared system template is readable by every tenant, so
        before #1708 this list handed every tenant every other tenant's
        executions of it — with plant, location, tank and run names. The owner is
        read off the entity: its own ``tenant_key``, or for a location its site's
        (``Location.tenant_key`` is never written, #1397). An execution whose
        entity no longer resolves belongs to nobody and is not listed.

        ``offset``/``limit`` read one window inside the query (MT-035, #2131): the
        window is cut right after the owner filter, so only its rows are enriched
        with species and entity names. The order breaks ``created_at`` ties on
        ``_key`` so a pager walks a total order.
        """
        self._require_tenant_key(tenant_key, "get_executions_for_template")
        bind_vars: dict[str, Any] = {
            "template_key": template_key,
            "tenant_key": tenant_key,
            "offset": offset,
            "limit": limit,
        }
        query = f"""
        FOR we IN {col.WORKFLOW_EXECUTIONS}
          FILTER we.workflow_template_key == @template_key
          {_EXECUTION_OWNER}
          FILTER owner == @tenant_key
          SORT DATE_TIMESTAMP(we.created_at) DESC, we._key DESC
          LIMIT @offset, @limit
          LET stored_sp = plant != null AND plant.species_key != null
            ? DOCUMENT(CONCAT('{col.SPECIES}/', plant.species_key))
            : null
          LET sp = {_READABLE_STORED_SPECIES}
          LET entity_name = plant != null
            ? (plant.plant_name || plant.instance_id || ekey)
            : (loc != null ? loc.name : (tank != null ? tank.name : (run_doc != null ? run_doc.name : ekey)))
          RETURN {{
            key: we._key,
            entity_key: ekey,
            entity_type: etype,
            entity_name: entity_name,
            plant_removed: plant != null AND plant.removed_on != null,
            {_SPECIES_NAME_FIELDS},
            completion_percentage: we.completion_percentage,
            on_schedule: we.on_schedule,
            started_at: we.started_at,
            completed_at: we.completed_at
          }}
        """
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        rows: list[dict[str, Any]] = list(cursor)
        for row in rows:
            row["species_name"] = _pop_species_display_name(row, language)
        return rows

    # ── Dashboard counts (REQ-009) ──

    # The dashboard's "open" (still actionable: neither completed nor
    # skipped/failed/dormant) is the same set as the dedup predicates', and is
    # ``_OPEN_STATUSES`` above — it used to be re-declared here, in the same class
    # body, which made the earlier declaration dead (#1573 review SCR-003).

    #: Care reminders are persisted as ``category == "care_reminder"`` tasks and
    #: already own the dedicated ``care_reminders_due`` tile (REQ-009 §1.4, fed by
    #: ``ArangoCareReminderRepository.count_due_on``). The generic task surfaces
    #: therefore EXCLUDE this category so a care reminder due today/overdue is
    #: counted in exactly one tile instead of being double-counted (#508).
    _CARE_CATEGORY = TaskCategory.CARE_REMINDER.value

    #: Shared orphan guard mirroring ``get_all_tasks``: a plant_instance task
    #: whose plant was soft-removed (``removed_on``) or no longer exists must not
    #: surface — otherwise the dashboard counts drift from the user-facing queue.
    _ORPHAN_GUARD = (
        " LET _plant = doc.entity_type == 'plant_instance'"
        " ? DOCUMENT(CONCAT(@plant_col, '/', doc.entity_key))"
        " : null"
        " FILTER doc.entity_type != 'plant_instance'"
        " OR (_plant != null AND _plant.removed_on == null)"
    )

    def count_open_due_on(self, tenant_key: str, today: date) -> int:
        """Count open tasks of ``tenant_key`` whose due date falls on ``today``.

        ``due_date`` is a datetime persisted as an ISO string; the first ten
        characters are its calendar date, compared against ``today`` so the count
        is timezone-offset agnostic. Orphaned plant tasks are excluded to match
        the user-facing queue (``get_all_tasks``). Care-reminder tasks are
        excluded so they are counted only in ``care_reminders_due`` (#508).
        """
        self._require_tenant_key(tenant_key, "count_open_due_on")
        query = f"""
        RETURN LENGTH(
          FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.category != @care_category
            FILTER doc.status IN @open_statuses
            FILTER doc.due_date != null
            FILTER LEFT(doc.due_date, 10) == @today
            {self._ORPHAN_GUARD}
            RETURN 1
        )
        """
        bind_vars = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "care_category": self._CARE_CATEGORY,
            "open_statuses": self._OPEN_STATUSES,
            "today": today.isoformat(),
            "plant_col": col.PLANT_INSTANCES,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return int(next(cursor, 0) or 0)

    def count_overdue(self, tenant_key: str, today: date) -> int:
        """Count open tasks of ``tenant_key`` whose due date is before ``today``.

        Care-reminder tasks are excluded so an overdue care reminder is counted
        only in ``care_reminders_due`` and never double-counted here (#508).
        """
        self._require_tenant_key(tenant_key, "count_overdue")
        query = f"""
        RETURN LENGTH(
          FOR doc IN @@col
            FILTER doc.tenant_key == @tenant_key
            FILTER doc.category != @care_category
            FILTER doc.status IN @open_statuses
            FILTER doc.due_date != null
            FILTER LEFT(doc.due_date, 10) < @today
            {self._ORPHAN_GUARD}
            RETURN 1
        )
        """
        bind_vars = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "care_category": self._CARE_CATEGORY,
            "open_statuses": self._OPEN_STATUSES,
            "today": today.isoformat(),
            "plant_col": col.PLANT_INSTANCES,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return int(next(cursor, 0) or 0)

    def list_upcoming(
        self,
        tenant_key: str,
        today: date,
        window_end: date,
        limit: int,
    ) -> list[dict]:
        """List open tasks of ``tenant_key`` due within ``[today, window_end]``.

        Sorted by due date ascending and capped at ``limit``. Returns raw
        document dicts; the dashboard service consumes them directly.
        Care-reminder tasks are excluded — they surface in the dedicated care
        section, so the generic upcoming-tasks list stays disjoint (#508).
        """
        self._require_tenant_key(tenant_key, "list_upcoming")
        query = f"""
        FOR doc IN @@col
          FILTER doc.tenant_key == @tenant_key
          FILTER doc.category != @care_category
          FILTER doc.status IN @open_statuses
          FILTER doc.due_date != null
          FILTER LEFT(doc.due_date, 10) >= @today
            AND LEFT(doc.due_date, 10) <= @window_end
          {self._ORPHAN_GUARD}
          SORT DATE_TIMESTAMP(doc.due_date) ASC
          LIMIT @limit
          RETURN doc
        """
        bind_vars = {
            "@col": self._collection_name,
            "tenant_key": tenant_key,
            "care_category": self._CARE_CATEGORY,
            "open_statuses": self._OPEN_STATUSES,
            "today": today.isoformat(),
            "window_end": window_end.isoformat(),
            "limit": limit,
            "plant_col": col.PLANT_INSTANCES,
        }
        cursor = self._db.aql.execute(query, bind_vars=bind_vars)
        return [self._from_doc(doc) for doc in cursor]

    #: A task waiting for another one cannot be done yet (``get_blocking_tasks``).
    _NOT_BLOCKED = (
        " FILTER LENGTH("
        "FOR edge IN @@blocks_col FILTER edge._to == doc._id"
        " LET blocker = DOCUMENT(edge._from)"
        " FILTER blocker != null AND blocker.status NOT IN @closed_statuses"
        " LIMIT 1 RETURN 1) == 0"
    )

    def list_due_for_dashboard(
        self,
        today: date,
        *,
        tenant_key: str,
        include_overdue: bool,
        location_keys: list[str] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Open tasks due today, and overdue ones when asked, the longest due first, with plant and location names.

        Care reminders, orphaned and blocked tasks are left out in the query, before ``limit`` (#508, REQ-009 §1.8).
        ``location_keys`` keeps the tasks of those locations and of the plants standing in them. A task of a planting
        run - a watering of its plan names nothing else - stands at the run's location and wherever its plants stand.
        A name is joined only for a document of the tenant; a location's tenant is its site's. With several
        locations ``location_name`` lists them and ``location_key`` is null.
        """
        self._require_tenant_key(tenant_key, "list_due_for_dashboard")
        query = f"""
        FOR doc IN @@col
          FILTER doc.tenant_key == @tenant_key
          FILTER doc.category != @care_category
          FILTER doc.status IN @open_statuses
          FILTER doc.due_date != null
          FILTER LEFT(doc.due_date, 10) == @today
            OR (@include_overdue AND LEFT(doc.due_date, 10) < @today)
          {self._ORPHAN_GUARD}
          LET plant = _plant != null AND _plant.tenant_key == @tenant_key ? _plant : null
          LET stored_run = doc.planting_run_key != null
            ? DOCUMENT(CONCAT(@run_col, '/', doc.planting_run_key)) : null
          LET run = stored_run != null AND stored_run.tenant_key == @tenant_key ? stored_run : null
          LET run_location_keys = run == null ? [] : PUSH((
            FOR edge IN @@contains_col
              FILTER edge._from == run._id AND edge.detached_at == null
              LET member = DOCUMENT(edge._to)
              FILTER member != null AND member.tenant_key == @tenant_key AND member.removed_on == null
              RETURN DISTINCT member.location_key
          ), run.location_key, true)
          LET stored_location_keys = REMOVE_VALUE(
            PUSH(run_location_keys, doc.entity_type == 'location' ? doc.entity_key : plant.location_key, true), null
          )
          FILTER @location_keys == null OR stored_location_keys ANY IN @location_keys
          {self._NOT_BLOCKED}
          SORT DATE_TIMESTAMP(doc.due_date) ASC, doc._key ASC
          LIMIT @limit
          LET locations = (
            FOR location_key IN stored_location_keys
              LET location = DOCUMENT(CONCAT(@location_col, '/', location_key))
              LET site = location != null ? DOCUMENT(CONCAT(@site_col, '/', location.site_key)) : null
              FILTER site != null AND site.tenant_key == @tenant_key
              SORT location.name, location._key
              RETURN {{ key: location._key, name: location.name }}
          )
          LET plan_prefix = CONCAT('watering:', doc.planting_run_key, ':')
          LET is_planned = doc.planting_run_key != null AND STARTS_WITH(doc.name, plan_prefix)
          LET channel = is_planned
            ? SUBSTRING(doc.name, LENGTH(plan_prefix), MAX([LENGTH(doc.name) - LENGTH(plan_prefix) - 11, 0])) : ''
          RETURN {{
            key: doc._key,
            name: doc.name,
            name_de: doc.name_de,
            is_planned_watering: is_planned,
            planned_run: is_planned ? run.name : null,
            planned_channel: channel != '' ? channel : null,
            due_date: LEFT(doc.due_date, 10),
            plant_key: plant._key,
            plant_name: plant != null ? (plant.plant_name || plant.instance_id) : null,
            location_key: LENGTH(locations) == 1 ? locations[0].key : null,
            location_name: LENGTH(locations) > 0 ? CONCAT_SEPARATOR(', ', locations[*].name) : null
          }}
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "@blocks_col": col.TASK_BLOCKS,
            "tenant_key": tenant_key,
            "care_category": self._CARE_CATEGORY,
            "open_statuses": self._OPEN_STATUSES,
            "closed_statuses": [TaskStatus.COMPLETED.value, TaskStatus.SKIPPED.value],
            "today": today.isoformat(),
            "include_overdue": include_overdue,
            "location_keys": location_keys,
            "limit": limit,
            "plant_col": col.PLANT_INSTANCES,
            "run_col": col.PLANTING_RUNS,
            "@contains_col": col.RUN_CONTAINS,
            "location_col": col.LOCATIONS,
            "site_col": col.SITES,
        }
        return list(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars)))

    def list_plants_with_overdue_tasks(self, today: date, *, tenant_key: str) -> list[dict[str, Any]]:
        """The tenant's living plants with an overdue task that is no care reminder and not blocked, and how many.

        At most one row per living plant of the tenant.
        """
        self._require_tenant_key(tenant_key, "list_plants_with_overdue_tasks")
        query = f"""
        FOR doc IN @@col
          FILTER doc.tenant_key == @tenant_key
          FILTER doc.category != @care_category
          FILTER doc.status IN @open_statuses
          FILTER doc.entity_type == 'plant_instance'
          FILTER doc.due_date != null
          FILTER LEFT(doc.due_date, 10) < @today
          {self._ORPHAN_GUARD}
          FILTER _plant.tenant_key == @tenant_key
          {self._NOT_BLOCKED}
          COLLECT plant_key = _plant._key, plant_name = (_plant.plant_name || _plant.instance_id)
            WITH COUNT INTO overdue_tasks
          RETURN {{ plant_key, plant_name, overdue_tasks }}
        """
        bind_vars: dict[str, Any] = {
            "@col": self._collection_name,
            "@blocks_col": col.TASK_BLOCKS,
            "tenant_key": tenant_key,
            "care_category": self._CARE_CATEGORY,
            "open_statuses": self._OPEN_STATUSES,
            "closed_statuses": [TaskStatus.COMPLETED.value, TaskStatus.SKIPPED.value],
            "today": today.isoformat(),
            "plant_col": col.PLANT_INSTANCES,
        }
        return list(cast(Cursor, self._db.aql.execute(query, bind_vars=bind_vars)))

    # ── Batch ──

    def batch_get_tasks(self, task_keys: list[str]) -> list[Task]:
        if not task_keys:
            return []
        query = f"FOR t IN {col.TASKS} FILTER t._key IN @keys RETURN t"
        cursor = self._db.aql.execute(query, bind_vars={"keys": task_keys})
        return [Task(**self._from_doc(doc)) for doc in cursor]
