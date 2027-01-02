"""Which references of an archived garden belong to its past, so that the import may empty them (#3510).

A finished task, a finished workflow, a watering or a tank fill says what was done. The garden's history cannot be
changed where it comes from, and nobody can add a shared template or nutrient plan to an installation. So where such an
entry does not exist here, the import keeps the record in full and leaves only the link empty (REQ-056 §8.4, operator
decision 2027-01-01).

:data:`PAST_FIELDS` and :data:`PAST_EDGES` are the whole permission: a reference that is in neither refuses the
archive. :data:`CURRENT_FIELDS` and :data:`CURRENT_EDGES` decide nothing; they say of every other reference into
:data:`PAST_CATALOGUES` why it refuses, and a guard holds the four tables against the models and the named graph.

Only an entry that is **missing** is covered. One with several namesakes, a reused name or no name is there, or may be:
an admin has to settle it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.common.enums import TaskStatus
from app.domain.models.tenant_export import TenantArchive

#: The catalogues whose missing entries the past may do without.
PAST_CATALOGUES: frozenset[str] = frozenset(
    {"workflow_templates", "workflow_phases", "task_templates", "nutrient_plans"}
)

#: A task nothing is left to do for. ``failed`` is final: no transition leads out of it, and it cannot be deleted.
_SETTLED: frozenset[str] = frozenset({TaskStatus.COMPLETED.value, TaskStatus.SKIPPED.value, TaskStatus.FAILED.value})

#: A task whose reference may be emptied. Not a skipped one: it can be taken up again, and it can be deleted where the
#: garden comes from. A completed one can be reopened too, but not deleted; it stays as it is either way, because its
#: template is read for a dormant task alone, and nothing makes a task dormant again. The next task of a recurring one
#: never carried the template.
_PAST_TASK: frozenset[str] = _SETTLED - {TaskStatus.SKIPPED.value}


class GardenPast:
    """Answers for one archive whether a record of it is past."""

    def __init__(self, archive: TenantArchive) -> None:
        self._tasks: dict[str, dict[str, Any]] = {str(t["_key"]): t for t in archive.collections.get("tasks", [])}
        # A workflow's own record never says that it ended (nothing writes ``completed_at``); its tasks do.
        self._running: set[str] = {
            str(task["workflow_execution_key"])
            for task in self._tasks.values()
            if "workflow_execution_key" in task and not _has(task, _SETTLED)
        }
        for edge in archive.edges.get("wf_generated", []):
            execution, task_key = _key_of(str(edge["_from"])), _key_of(str(edge["_to"]))
            if not _has(self._tasks.get(task_key, {}), _SETTLED):
                self._running.add(execution)

    def may_lose_field(self, collection: str, path: str, document: Mapping[str, Any]) -> bool:
        """Whether *document* is a past record that may do without the reference at *path*."""
        if (collection, path) not in PAST_FIELDS:
            return False
        is_past = PAST_FIELDS[collection, path].past
        return is_past(self, document)

    def may_lose_edge(self, edge_collection: str, end: str, record_id: str) -> bool:
        """The same for the edge that ties the record *record_id* to the catalogue row at *end*."""
        if (edge_collection, end) not in PAST_EDGES:
            return False
        is_past = PAST_EDGES[edge_collection, end].past
        return is_past(self, record_id)

    def task(self, document: Mapping[str, Any]) -> bool:
        """A completed or failed task, also one that recurs or whose workflow is still running."""
        return _has(document, _PAST_TASK)

    def task_at(self, document_id: str) -> bool:
        return self.task(self._tasks.get(_key_of(document_id), {}))

    def workflow(self, document: Mapping[str, Any]) -> bool:
        """A started workflow without a task that is left to do; one whose tasks were all deleted as well."""
        return str(document.get("_key")) not in self._running


def _key_of(document_id: str) -> str:
    return document_id.partition("/")[2]


def _has(task: Mapping[str, Any], statuses: frozenset[str]) -> bool:
    """Whether the task states one of *statuses*. One that states none is pending, as the model reads it."""
    status = task.get("status")
    return isinstance(status, str) and status in statuses


@dataclass(frozen=True)
class PastField:
    """A reference field that may be emptied in a past record."""

    #: When the record is past.
    past: Callable[[GardenPast, Mapping[str, Any]], bool]
    #: What an emptied field holds: what the model takes and the app stores for a record without the entry.
    empty: str | None = None


@dataclass(frozen=True)
class PastEdge:
    """An edge that may be left out with a past record."""

    #: When the record at the edge's other end is past; it gets that end, ``<collection>/<archive key>``.
    past: Callable[[GardenPast, str], bool]


def _always(_garden: GardenPast, _record: object) -> bool:
    """A log entry: it was written when the thing had been done."""
    return True


#: ``(collection, field)`` -> when the import may empty it.
PAST_FIELDS: dict[tuple[str, str], PastField] = {
    ("tasks", "template_key"): PastField(past=GardenPast.task),
    ("workflow_executions", "workflow_template_key"): PastField(past=GardenPast.workflow, empty=""),
    ("watering_events", "nutrient_plan_key"): PastField(past=_always),
    ("watering_logs", "nutrient_plan_key"): PastField(past=_always),
    ("tank_fill_events", "nutrient_plan_key"): PastField(past=_always),
    # Named like a calculation, but ``TankService.record_fill_event`` takes a nutrient plan only.
    ("tank_fill_events", "mixing_result_key"): PastField(past=_always),
}


def emptied_value(collection: str, path: str) -> str | None:
    """What a cleared reference holds."""
    return PAST_FIELDS[collection, path].empty if (collection, path) in PAST_FIELDS else None


#: ``(edge collection, end at the catalogue)`` -> when the import may leave the edge out.
PAST_EDGES: dict[tuple[str, str], PastEdge] = {
    ("instance_of", "_to"): PastEdge(past=GardenPast.task_at),
    ("mixed_into", "_from"): PastEdge(past=_always),
}

#: Every other field of a garden's record that names one of the catalogues, and why it refuses.
CURRENT_FIELDS: dict[tuple[str, str], str] = {
    ("planting_runs", "nutrient_plan_key"): "what the run is fed by; a new run copies it from a finished one",
    ("species", "default_nutrient_plan_key"): "the plan proposed for every new plant of the species",
    ("nutrient_plan_phase_entries", "plan_key"): "a part of a plan, which travels with it",
    ("workflow_phases", "workflow_template_key"): "a part of a workflow, which travels with it",
    ("task_templates", "workflow_template_key"): "a step of a workflow that is still to be used",
    ("task_templates", "workflow_phase_key"): "the phase a step of a workflow is done in",
    ("bed_templates", "recurring_task_templates"): "the tasks every new bed of the template gets",
}

#: The same for edges, by the end at the catalogue.
CURRENT_EDGES: dict[tuple[str, str], str] = {
    ("follows_plan", "_to"): "what a plant is fed by; the assignment can be changed in the source",
    ("run_follows_plan", "_to"): "what a run is fed by; the assignment can be changed in the source",
    ("follows_workflow", "_to"): "the workflow a plant follows",
    ("has_phase_entry", "_from"): "a part of a plan",
    ("cloned_from", "_from"): "a plan of the garden itself",
    ("belongs_to_tenant", "_from"): "a plan of the garden itself",
    ("wf_contains", "_from"): "a step of a workflow",
    ("wf_contains", "_to"): "a step of a workflow",
    ("wf_has_phase", "_from"): "a phase of a workflow",
    ("wf_has_phase", "_to"): "a phase of a workflow",
    ("requires_phase", "_from"): "a step of a workflow",
    ("task_uses_activity", "_from"): "a step of a workflow",
    ("includes_template", "_to"): "what a starter kit sets up",
    ("includes_nutrient_plan", "_to"): "what a starter kit sets up",
}
