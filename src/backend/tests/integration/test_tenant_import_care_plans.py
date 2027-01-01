"""F-57 (#3393, REQ-056 §8.4) - an import refused for a shared care plan, and the plan generated from the message.

Two databases stand for the two installations, as in ``test_tenant_export_roundtrip.py``; the plans are written by the
real :class:`ActivityPlanService` on both sides.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.common.exceptions import ValidationError
from app.data_access.arango.activity_repository import ArangoActivityRepository
from app.data_access.arango.fertilizer_repository import ArangoFertilizerRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.plant_instance_repository import ArangoPlantInstanceRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.task_completion_repository import ArangoTaskCompletionRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.engines.activity_plan_engine import ActivityPlanEngine
from app.domain.engines.dependency_resolver import DependencyResolver
from app.domain.engines.hst_validator import HSTValidator
from app.domain.engines.nutrient_plan_engine import NutrientPlanValidator
from app.domain.models.activity import Activity
from app.domain.services.activity_plan_service import ActivityPlanService
from app.domain.services.nutrient_plan_service import NutrientPlanService
from app.domain.services.task_service import TaskService
from app.domain.services.tenant_export_service import TenantExportService
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
    ADMIN,
    A,
    _export,
    _person,
    _request_and_run,
    _seed_tenant,
    _sequenced_species,
    _service,
    source,
    target,
)

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two databases of a real server stand for the two installations"),
]

_PLAN = "Solanum lycopersicum"


def _plans(db: Any) -> ActivityPlanService:
    return ActivityPlanService(
        ActivityPlanEngine(),
        ArangoActivityRepository(db),
        ArangoLifecycleRepository(db),
        ArangoTaskRepository(db),
        ArangoPlantingRunRepository(db),
        species_repo=ArangoSpeciesRepository(db),
        phase_seq_repo=ArangoPhaseSequenceRepository(db),
    )


def _importer(db: Any, tmp_path: Any) -> TenantExportService:
    service = _service(db, tmp_path / "dst")
    service._activity_plans = _plans(db)
    return service


@pytest.fixture
def archive(source, target, tmp_path) -> bytes:  # noqa: F811
    """A garden whose two tasks came from the shared plan of a species; the target has the species, not the plan."""
    seeded = _seed_tenant(source, A)
    for db in (source, target):
        _sequenced_species(db)
        for key, name in (("act-1", "Tie up"), ("act-2", "Feed")):
            db.collection("activities").insert({"_key": key, "name": name, "category": "general"})
    plan = _plans(source).get_or_generate_for_species("sp-global", tenant_key=A)
    steps = ArangoTaskRepository(source).get_task_templates_for_workflow(plan.key or "")
    assert (plan.name, sorted(step.name for step in steps)) == (_PLAN, ["Feed", "Tie up"])
    for step in steps:
        source.collection("tasks").insert(
            {
                "tenant_key": A,
                "entity_type": "plant_instance",
                "entity_key": seeded["plant"],
                "name": step.name,
                "template_key": step.key,
            }
        )
    return _export(_service(source, tmp_path / "src"), source, A)


def _plan_rows(db: Any) -> dict[str, dict[str, str]]:
    return {
        name: {r["_key"]: r["_rev"] for r in db.collection(name)} for name in ("workflow_templates", "task_templates")
    }


@pytest.mark.parametrize("own_copy", [False, True], ids=["no-copy", "the-admins-garden-has-its-own-copy"])
def test_refused_generated_and_imported(target, tmp_path, archive, own_copy: bool) -> None:  # noqa: F811
    if own_copy:
        # Opening the plan would answer this copy and generate nothing.
        _plans(target).regenerate_for_species("sp-global", tenant_key="ten-admin")
    service = _importer(target, tmp_path)
    refused = _request_and_run(service, archive, {})
    assert (refused.status, refused.failure_reason) == ("failed", "IMPORT_MISSING_CATALOG_ENTRIES")
    assert [(r.catalogue, r.name, r.care_plan, r.affected_records) for r in refused.catalogue_refusals] == [
        ("task_templates", f"{_PLAN} / {step}", _PLAN, 1) for step in ("Feed", "Tie up")
    ]
    before = _plan_rows(target)

    def generate() -> list[tuple[str, str]]:
        results = service.generate_missing_care_plans(
            refused.key or "", requester=_person(ADMIN), authenticated_with_api_key=False
        )
        return [(result.name, result.outcome) for result in results]

    assert generate() == [(_PLAN, "created")]
    after = _plan_rows(target)
    assert all(before[name].items() <= after[name].items() for name in before), "a row that was there was changed"
    assert generate() == [(_PLAN, "exists")]
    assert _plan_rows(target) == after

    finished = _request_and_run(service, archive, {})

    assert finished.status == "completed", finished
    (plan,) = target.collection("workflow_templates").find({"tenant_key": "", "species_key": "sp-global"})
    shared = {row["_key"]: row["name"] for row in target.collection("task_templates") if not row.get("tenant_key")}
    tasks = [
        row
        for row in target.collection("tasks").find({"tenant_key": finished.target_tenant_key})
        if row.get("template_key")
    ]
    assert sorted((shared[task["template_key"]], task["name"]) for task in tasks) == [
        ("Feed", "Feed"),
        ("Tie up", "Tie up"),
    ]
    assert plan["auto_generated"] is True


def test_a_plan_of_a_species_the_target_lacks_is_not_offered(target, tmp_path, archive) -> None:  # noqa: F811
    """The species comes first; a plan for it could not be generated yet."""
    target.collection("species").update({"_key": "sp-global", "scientific_name": "Ocimum basilicum"})
    refused = _request_and_run(_importer(target, tmp_path), archive, {})
    assert {r.care_plan for r in refused.catalogue_refusals} == {None}
    assert ("species", "Solanum lycopersicum") in {(r.catalogue, r.name) for r in refused.catalogue_refusals}


def _tasks(db: Any) -> TaskService:
    return TaskService(
        ArangoTaskRepository(db),
        HSTValidator(),
        DependencyResolver(),
        completion=ArangoTaskCompletionRepository(db),
    )


def _refusals(record: Any) -> list[tuple[str, str]]:
    return [(refusal.catalogue, refusal.reason) for refusal in record.catalogue_refusals]


@pytest.mark.parametrize("used", ["applied", "one-task-done", "started-as-workflow"])
def test_a_missing_template_is_settled_by_the_gardens_own_copy(
    source,  # noqa: F811
    target,  # noqa: F811
    tmp_path,
    used: str,
) -> None:
    """What the page advises for a template nobody can add to the shared catalogue here.

    The copy is the garden's and travels. A done task and the record of a started workflow cannot be deleted; they are
    the past and travel without their template (#3510).
    """
    plant = _seed_tenant(source, A)["plant"]
    source.collection("workflow_templates").insert({"_key": "wf", "name": "Pinch out", "tenant_key": ""})
    for key in ("tt-1", "tt-2"):
        source.collection("task_templates").insert(
            {"_key": key, "name": f"Step {key}", "workflow_template_key": "wf", "tenant_key": ""}
        )
    tasks, plans = _tasks(source), _plans(source)
    plans._plant_repo = ArangoPlantInstanceRepository(source)
    if used == "started-as-workflow":
        tasks.instantiate_workflow("wf", plant, "plant_instance", tenant_key=A)
        open_tasks = [
            row["_key"] for row in source.collection("tasks").find({"tenant_key": A}) if row.get("template_key")
        ]
    else:
        open_tasks = plans.apply_plan_to_plant("wf", plant, tenant_key=A)["task_keys"]
    if used == "one-task-done":
        done = open_tasks.pop()
        source.collection("tasks").update({"_key": done, "status": "completed"})
        with pytest.raises(ValidationError, match="Cannot delete task"):
            tasks.delete_task(done, tenant_key=A)
    exporter, importer = _service(source, tmp_path / "src"), _importer(target, tmp_path)
    assert ("task_templates", "missing") in _refusals(_request_and_run(importer, _export(exporter, source, A), {}))

    copy = tasks.duplicate_workflow_template("wf", "My pinch out", tenant_key=A)
    tasks.instantiate_workflow(copy.key or "", plant, "plant_instance", tenant_key=A)
    for key in open_tasks:
        tasks.delete_task(key, tenant_key=A)
    finished = _request_and_run(importer, _export(exporter, source, A), {})

    assert finished.status == "completed", finished
    emptied = {"one-task-done": ["task_templates"], "started-as-workflow": ["workflow_templates"]}.get(used, [])
    assert [entry.catalogue for entry in finished.emptied_catalogue_entries] == emptied
    (travelled,) = target.collection("workflow_templates").find({"tenant_key": finished.target_tenant_key})
    assert travelled["name"] == "My pinch out"


@pytest.mark.parametrize("watered", [False, True], ids=["only-assigned", "a-watering-names-it"])
def test_a_missing_nutrient_plan_is_settled_by_the_gardens_own_copy(
    source,  # noqa: F811
    target,  # noqa: F811
    tmp_path,
    watered: bool,
) -> None:
    """As above for a nutrient plan: an assignment is changed, the log of a watering travels without the plan."""
    plant = _seed_tenant(source, A)["plant"]
    source.collection("nutrient_plans").insert({"_key": "np", "name": "Coco", "tenant_key": ""})
    source.collection("planting_runs").insert(
        {"_key": "run", "tenant_key": A, "name": "Run", "run_type": "monoculture", "status": "active"}
    )
    source.collection("run_contains").insert(
        {"_from": "planting_runs/run", "_to": f"plant_instances/{plant}", "detached_at": None}
    )
    runs = ArangoPlantingRunRepository(source)
    plans = NutrientPlanService(
        ArangoNutrientPlanRepository(source), ArangoFertilizerRepository(source), NutrientPlanValidator()
    )
    plans.assign_to_plant(plant, "np", tenant_key=A)
    runs.assign_nutrient_plan("run", "np", "")
    if watered:
        source.collection("watering_logs").insert(
            {
                "tenant_key": A,
                "plant_keys": [plant],
                "nutrient_plan_key": "np",
                "logged_at": "2026-05-01T08:00:00+00:00",
                "application_method": "drench",
                "volume_liters": 1.0,
            }
        )
    exporter, importer = _service(source, tmp_path / "src"), _importer(target, tmp_path)
    assert _refusals(_request_and_run(importer, _export(exporter, source, A), {})) == [("nutrient_plans", "missing")]

    copy = plans.clone_plan("np", "My coco", tenant_key=A)
    runs.assign_nutrient_plan("run", copy.key or "", "")
    plans.assign_to_plant(plant, copy.key or "", tenant_key=A)
    finished = _request_and_run(importer, _export(exporter, source, A), {})

    assert finished.status == "completed", finished
    assert [(e.name, e.affected_records) for e in finished.emptied_catalogue_entries] == (
        [("Coco", 1)] if watered else []
    )
    (travelled,) = target.collection("nutrient_plans").find({"tenant_key": finished.target_tenant_key})
    assert travelled["name"] == "My coco"


def test_an_activity_added_before_the_plan_is_generated_gives_it_its_step(target, tmp_path, archive) -> None:  # noqa: F811
    """The plan is made of the activities here; afterwards nobody can add a step to it."""
    target.collection("activities").delete("act-2")
    importer = _importer(target, tmp_path)
    refused = _request_and_run(importer, archive, {})
    ArangoActivityRepository(target).create(Activity(name="Feed", category="general"))

    importer.generate_missing_care_plans(refused.key or "", requester=_person(ADMIN), authenticated_with_api_key=False)

    assert _request_and_run(importer, archive, {}).status == "completed"
