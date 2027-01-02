"""#3510 (REQ-056 §8.4) - a record of the garden's past does without a shared template or plan that is missing here.

The record stays as it is, the link is emptied and counted before the start and in the result. Whatever is still to be
done or controls future care refuses as before. Every row of the table and every state of a task is tried.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.common.async_bridge import run_async
from app.common.enums import TaskStatus
from app.domain.engines.tenant_import_engine import TenantImportEngine
from app.domain.engines.tenant_past_references import PAST_EDGES, PAST_FIELDS
from app.domain.models.tenant_export import TenantArchive, TenantImportRequest
from tests.support.catalogue_names import lines, shared_rows
from tests.unit.domain.services.test_tenant_export_service import (
    _archive_bytes,
    _CatalogueStore,
    _plant_row,
    _prechecked,
    _request,
    _run,
)
from tests.unit.domain.services.test_tenant_export_service import world as world  # noqa: PLC0414 - the fixture

#: Entry of the test catalogue per catalogue the past may do without, with the name the archive gives it.
_ENTRY = {
    "workflow_templates": ("wt", "Tomato care"),
    "task_templates": ("tt", "Tomato care / Spring / Prune"),
    "nutrient_plans": ("np", "Tomato on coco"),
}
_PAST = {TaskStatus.COMPLETED, TaskStatus.FAILED}
_STILL_TO_DO = [TaskStatus.PENDING, TaskStatus.IN_PROGRESS, TaskStatus.DORMANT]


class _WrittenStore(_CatalogueStore):
    """An installation with every shared entry but the *missing* ones; keeps what an import writes."""

    def __init__(self, *missing: str) -> None:
        ids = {f"{collection}/{key}" for collection, rows in shared_rows().items() for key in rows}
        super().__init__(*(ids - set(missing)))
        self.written: dict[str, list[dict[str, Any]]] = {}

    def insert_documents(self, collection: str, documents: list[dict[str, Any]]) -> list[str]:
        self.written.setdefault(collection, []).extend(documents)
        return [str(document["_key"]) for document in documents]


def _lacks(*catalogues: str) -> _WrittenStore:
    return _WrittenStore(*(f"{catalogue}/{_ENTRY[catalogue][0]}" for catalogue in catalogues))


def _task(key: str = "t1", **fields: Any) -> dict[str, Any]:
    return {"_key": key, "tenant_key": "t-src", "name": "Prune", "completion_notes": "done by hand", **fields}


def _execution(key: str = "we", **fields: Any) -> dict[str, Any]:
    return {"_key": key, "entity_type": "plant_instance", "entity_key": "p1", "workflow_template_key": "wt", **fields}


_WATERED = {"tenant_key": "t-src", "volume_liters": 1.5, "plant_keys": ["p1"], "notes": "by hand"}
_FILLED = {"tank_key": "tank", "fill_type": "full_change", "volume_liters": 40.0, "notes": "by hand"}

#: One past record per row of the table, without the reference itself.
_RECORDS: dict[tuple[str, str], dict[str, Any]] = {
    ("tasks", "template_key"): _task(status="completed"),
    ("workflow_executions", "workflow_template_key"): _execution(),
    ("watering_events", "nutrient_plan_key"): {"_key": "r", **_WATERED},
    ("watering_logs", "nutrient_plan_key"): {"_key": "r", **_WATERED},
    ("tank_fill_events", "nutrient_plan_key"): {"_key": "r", **_FILLED},
    ("tank_fill_events", "mixing_result_key"): {"_key": "r", **_FILLED},
}
_TARGETS = {
    ("tasks", "template_key"): "task_templates",
    ("workflow_executions", "workflow_template_key"): "workflow_templates",
}


def _archive(collections: dict[str, list[dict[str, Any]]], **kw: Any) -> bytes:
    tanks = [{"_key": "tank", "tenant_key": "t-src", "name": "Tank", "tank_type": "nutrient", "volume_liters": 50}]
    return _archive_bytes(plants=[_plant_row("p1")], collections={"tanks": tanks, **collections}, **kw)


@pytest.fixture
def writes(world, monkeypatch: pytest.MonkeyPatch) -> None:
    """A garden can be founded, so a run reaches its end."""
    monkeypatch.setattr(world.tenant_service, "found_imported_tenant", lambda **_: None)
    monkeypatch.setattr(world.tenant_service, "activate_imported_tenant", lambda _key: None, raising=False)


def _emptied(record: TenantImportRequest) -> list[tuple[str, str, int | None]]:
    return [(e.catalogue, e.name, e.affected_records) for e in record.emptied_catalogue_entries]


def _refused(record: TenantImportRequest) -> list[tuple[str, str, int | None]]:
    assert record.status == "failed", record
    return [(r.catalogue, r.reason, r.affected_records) for r in record.catalogue_refusals]


@pytest.mark.usefixtures("writes")
class TestEveryRowOfTheTable:
    def test_every_row_is_tried(self) -> None:
        assert set(_RECORDS) == set(PAST_FIELDS)

    @pytest.mark.parametrize("place", list(PAST_FIELDS), ids=[".".join(place) for place in PAST_FIELDS])
    def test_the_record_is_kept_and_only_its_link_is_empty(self, world, place: tuple[str, str]) -> None:
        collection, field = place
        catalogue = _TARGETS.get(place, "nutrient_plans")
        key, name = _ENTRY[catalogue]
        store = _lacks(catalogue)
        service = world.build(store=store)
        row = {**_RECORDS[place], field: key}

        finished = _run(service, _archive({collection: [row]}))

        assert finished.status == "completed", (finished.failure_reason, finished.failure_entries)
        assert _emptied(finished) == [(catalogue, name, 1)]
        assert (finished.emptied_catalogue_entries_total, finished.emptied_records) == (1, 1)
        (written,) = store.written[collection]
        assert written[field] == PAST_FIELDS[place].empty
        same = {name: value for name, value in row.items() if not name.endswith(("_key", "_keys"))}
        assert {name: written[name] for name in same} == same

    @pytest.mark.parametrize("place", list(PAST_FIELDS), ids=[".".join(place) for place in PAST_FIELDS])
    def test_an_entry_that_is_here_keeps_its_link(self, world, place: tuple[str, str]) -> None:
        collection, field = place
        key, _ = _ENTRY[_TARGETS.get(place, "nutrient_plans")]
        store = _lacks()
        finished = _run(world.build(store=store), _archive({collection: [{**_RECORDS[place], field: key}]}))
        assert (finished.status, _emptied(finished), finished.emptied_records) == ("completed", [], 0)
        assert store.written[collection][0][field] == key


class TestEveryStateOfATask:
    @pytest.mark.parametrize("status", list(TaskStatus), ids=[status.value for status in TaskStatus])
    def test_only_a_task_that_is_over_loses_its_template(self, world, status: TaskStatus) -> None:
        service = world.build(store=_lacks("task_templates"))
        record = _prechecked(service, _archive({"tasks": [_task(status=status.value, template_key="tt")]}))
        if status in _PAST:
            assert (record.status, _emptied(record)) == (
                "awaiting_start",
                [("task_templates", _ENTRY["task_templates"][1], 1)],
            )
        else:
            assert _refused(record) == [("task_templates", "missing", 1)]
            assert record.emptied_catalogue_entries == []

    @pytest.mark.parametrize(
        "fields",
        [{}, {"status": None}, {"status": ["completed"]}, {"status": "done"}],
        ids=["none", "null", "list", "new"],
    )
    def test_a_task_that_does_not_say_it_is_over_refuses(self, world, fields: dict[str, Any]) -> None:
        record = _prechecked(
            world.build(store=_lacks("task_templates")), _archive({"tasks": [_task(template_key="tt", **fields)]})
        )
        assert _refused(record) == [("task_templates", "missing", 1)]

    @pytest.mark.usefixtures("writes")
    def test_a_completed_task_may_recur_and_may_belong_to_a_running_workflow(self, world) -> None:
        """The next task never had the template; what is running is the workflow, and that one is here."""
        over = _task(status="completed", template_key="tt", recurrence_rule="FREQ=WEEKLY", workflow_execution_key="we")
        left = _task("t2", status="pending", workflow_execution_key="we")
        store = _lacks("task_templates")
        finished = _run(
            world.build(store=store), _archive({"tasks": [over, left], "workflow_executions": [_execution()]})
        )
        assert (finished.status, finished.emptied_records) == ("completed", 1)
        assert store.written["workflow_executions"][0]["workflow_template_key"] == "wt"
        assert store.written["tasks"][0]["recurrence_rule"] == "FREQ=WEEKLY"


class TestEveryStateOfAWorkflow:
    @pytest.mark.parametrize("status", list(TaskStatus), ids=[status.value for status in TaskStatus])
    def test_it_runs_while_one_of_its_tasks_is_left_to_do(self, world, status: TaskStatus) -> None:
        tasks = [
            _task("t1", status="completed", workflow_execution_key="we"),
            _task("t2", status=status.value, workflow_execution_key="we"),
        ]
        record = _prechecked(
            world.build(store=_lacks("workflow_templates")),
            _archive({"tasks": tasks, "workflow_executions": [_execution()]}),
        )
        if status in _STILL_TO_DO:
            assert _refused(record) == [("workflow_templates", "missing", 1)]
        else:
            assert _emptied(record) == [("workflow_templates", "Tomato care", 1)]

    def test_a_date_of_completion_does_not_outweigh_an_open_task(self, world) -> None:
        collections = {
            "tasks": [_task(status="dormant", workflow_execution_key="we")],
            "workflow_executions": [_execution(completed_at="2026-05-01T08:00:00+00:00")],
        }
        record = _prechecked(world.build(store=_lacks("workflow_templates")), _archive(collections))
        assert _refused(record) == [("workflow_templates", "missing", 1)]

    def test_an_open_task_known_only_by_its_edge_counts(self) -> None:
        engine = _engine(
            {"tasks": [_task(status="pending")], "workflow_executions": [_execution()]},
            {"wf_generated": [{"_from": "workflow_executions/we", "_to": "tasks/t1"}]},
        )
        assert engine.emptied_in_the_past({("workflow_templates", "wt")}) == {}


class TestPastAndPresentTogether:
    def test_an_entry_both_need_refuses_and_only_the_blocking_records_count(self, world) -> None:
        tasks = [_task(f"t{i}", status="completed", template_key="tt") for i in range(3)]
        tasks += [_task(f"o{i}", status="pending", template_key="tt") for i in range(2)]
        record = _prechecked(world.build(store=_lacks("task_templates")), _archive({"tasks": tasks}))
        assert _refused(record) == [("task_templates", "missing", 2)]
        assert (record.emptied_catalogue_entries, record.emptied_records) == ([], None)

    def test_a_missing_plan_a_run_is_fed_by_refuses_beside_its_waterings(self, world) -> None:
        run = {"_key": "run", "tenant_key": "t-src", "name": "R", "run_type": "monoculture", "status": "completed"}
        collections = {
            "planting_runs": [{**run, "nutrient_plan_key": "np"}],
            "watering_logs": [{"_key": "w", **_WATERED, "nutrient_plan_key": "np"}],
        }
        record = _prechecked(world.build(store=_lacks("nutrient_plans")), _archive(collections))
        assert _refused(record) == [("nutrient_plans", "missing", 1)]

    def test_an_emptied_entry_is_not_among_the_reasons_of_a_refusal(self, world) -> None:
        store = _WrittenStore("task_templates/tt", "nutrient_plans/np")
        tasks = [_task(status="completed", template_key="tt")]
        plants = [_plant_row("p1", nutrient_plan_key="np")]
        record = _prechecked(world.build(store=store), _archive_bytes(plants=plants, collections={"tasks": tasks}))
        assert _refused(record) == [("nutrient_plans", "missing", 1)]


class TestOnlyAMissingEntry:
    def test_one_with_two_namesakes_refuses_and_counts_the_past_records(self, world) -> None:
        """An admin can settle it, and the link can be kept."""
        twice = shared_rows()
        twice["nutrient_plans"]["twin"] = {**twice["nutrient_plans"]["np"], "_key": "twin"}
        row = {"_key": "w", **_WATERED, "nutrient_plan_key": "np"}
        record = _prechecked(world.build(store=_lacks()), _archive({"watering_logs": [row]}, catalogue=lines(twice)))
        assert _refused(record) == [("nutrient_plans", "ambiguous_in_source", 1)]

    def test_one_that_is_there_without_a_name_refuses(self, world) -> None:
        nameless = shared_rows()
        nameless["task_templates"]["tt"]["workflow_template_key"] = "gone"
        row = _task(status="completed", template_key="tt")
        record = _prechecked(world.build(store=_lacks()), _archive({"tasks": [row]}, catalogue=lines(nameless)))
        assert _refused(record) == [("task_templates", "unnamed", 1)]

    def test_one_the_source_had_deleted_is_emptied_without_showing_its_key(self, world) -> None:
        rows = [_task(f"t{i}", status="completed", template_key=f"4821{i}") for i in range(2)]
        record = _prechecked(world.build(), _archive({"tasks": rows}))
        assert [(e.catalogue, e.named, e.affected_records) for e in record.emptied_catalogue_entries] == [
            ("task_templates", False, 1),
            ("task_templates", False, 1),
        ]
        assert (record.status, record.emptied_records) == ("awaiting_start", 2)

    def test_another_catalogue_refuses_as_before(self, world) -> None:
        row = _task(status="completed", activity_key="activity")
        record = _prechecked(world.build(store=_WrittenStore("activities/activity")), _archive({"tasks": [row]}))
        assert _refused(record) == [("activities", "missing", 1)]


class TestTheNumbers:
    def test_a_record_counts_once_whatever_it_names(self, world) -> None:
        rows = shared_rows()
        rows["nutrient_plans"]["np-2"] = {"_key": "np-2", "name": "Second", "created_at": "2026-02-01T00:00:00+00:00"}
        fill = {"_key": "f", **_FILLED, "nutrient_plan_key": "np", "mixing_result_key": "np-2"}
        record = _prechecked(
            world.build(store=_lacks("nutrient_plans")), _archive({"tank_fill_events": [fill]}, catalogue=lines(rows))
        )
        assert _emptied(record) == [("nutrient_plans", "Tomato on coco", 1), ("nutrient_plans", "Second", 1)]
        assert (record.emptied_catalogue_entries_total, record.emptied_records) == (2, 1)

    def test_more_entries_than_a_record_keeps(self, world) -> None:
        rows = [_task(f"t{i:03d}", status="completed", template_key=f"gone-{i:03d}") for i in range(250)]
        record = _prechecked(world.build(), _archive({"tasks": rows}))
        assert len(record.emptied_catalogue_entries) == 200
        assert (record.emptied_catalogue_entries_total, record.emptied_records) == (250, 250)

    def test_a_record_from_before_is_read(self) -> None:
        stored = {
            "requested_by_user_key": "u",
            "source_format": "kamerplanter-tenant-export/2",
            "requested_at": "2026-12-31T08:00:00Z",
        }
        read = TenantImportRequest.model_validate(stored)
        assert (read.emptied_catalogue_entries, read.emptied_catalogue_entries_total, read.emptied_records) == (
            [],
            None,
            None,
        )


def _engine(collections: dict[str, list[Any]], edges: dict[str, list[Any]]) -> TenantImportEngine:
    archive = TenantArchive(
        format="kamerplanter-tenant-export/2",
        source_tenant_key="t-src",
        tenant={},
        collections={"plant_instances": [_plant_row("p1")], **collections},
        edges=edges,
    )
    return TenantImportEngine(archive, target_tenant_key="t-new", member_accounts={})


class TestTheSameReferenceAsAnEdge:
    def test_every_row_is_tried(self) -> None:
        assert set(PAST_EDGES) == {("instance_of", "_to"), ("mixed_into", "_from")}

    @pytest.mark.parametrize("status", list(TaskStatus), ids=[status.value for status in TaskStatus])
    def test_field_and_edge_of_a_task_are_one_record(self, status: TaskStatus) -> None:
        edge = {"_from": "tasks/t1", "_to": "task_templates/tt"}
        engine = _engine({"tasks": [_task(status=status.value, template_key="tt")]}, {"instance_of": [edge]})
        row = ("task_templates", "tt")
        assert engine.emptied_in_the_past({row}) == ({row: {"tasks/t1"}} if status in _PAST else {})
        assert engine.dependants({row}, missing={row}) == {row: set() if status in _PAST else {"tasks/t1"}}
        assert engine.remap_edge("instance_of", edge, catalogue={}) is None

    def test_a_tank_fill_and_the_plan_it_was_mixed_by(self) -> None:
        edge = {"_from": "nutrient_plans/np", "_to": "tank_fill_events/f"}
        engine = _engine({"tank_fill_events": [{"_key": "f", **_FILLED}]}, {"mixed_into": [edge]})
        assert engine.emptied_in_the_past({("nutrient_plans", "np")}) == {
            ("nutrient_plans", "np"): {"tank_fill_events/f"}
        }
        assert engine.remap_edge("mixed_into", edge, catalogue={}) is None

    @pytest.mark.parametrize("edge", ["follows_plan", "run_follows_plan", "follows_workflow"])
    def test_an_assignment_refuses_beside_a_past_record(self, edge: str) -> None:
        catalogue, key = ("workflow_templates", "wt") if edge == "follows_workflow" else ("nutrient_plans", "np")
        engine = _engine(
            {
                "watering_logs": [{"_key": "w", **_WATERED, "nutrient_plan_key": "np"}],
                "workflow_executions": [_execution()],
            },
            {edge: [{"_from": "plant_instances/p1", "_to": f"{catalogue}/{key}"}]},
        )
        assert engine.emptied_in_the_past({(catalogue, key)}) == {}

    def test_an_edge_between_two_shared_rows_still_needs_them(self) -> None:
        engine = _engine(
            {"tasks": [_task(status="completed", template_key="tt")]},
            {"wf_contains": [{"_from": "workflow_templates/wt", "_to": "task_templates/tt"}]},
        )
        assert engine.emptied_in_the_past({("task_templates", "tt")}) == {}


def test_a_garden_whose_history_names_a_deleted_plan_can_be_exported(world) -> None:
    """Deleting a plan leaves the log alone, and every import empties that link."""

    class _Log(_WrittenStore):
        def collection_names(self) -> set[str]:
            return {"sites", "plant_instances", "watering_logs"}

        def iter_tenant_rows(self, entry, *, tenant_key, parent_keys, page_size):
            rows = {
                "plant_instances": [_plant_row("p1")],
                "watering_logs": [{"_key": "w", **_WATERED, "nutrient_plan_key": "gone"}],
            }.get(entry.collection)
            if rows is None:
                yield from super().iter_tenant_rows(
                    entry, tenant_key=tenant_key, parent_keys=parent_keys, page_size=page_size
                )
            else:
                yield [{**row, "tenant_key": tenant_key} for row in rows]

    service = world.build(store=_Log())
    done = run_async(service.run_export(_request(service).key or ""))
    assert done is not None and (done.status, done.catalogue_notes) == ("completed", []), done
