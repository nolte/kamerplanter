"""F-57 (#3393, REQ-056 §8.4) - an import refused for a shared care plan, and the plan generated from the message.

Two databases stand for the two installations, as in ``test_tenant_export_roundtrip.py``; the plans are written by the
real :class:`ActivityPlanService` on both sides.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.data_access.arango.activity_repository import ArangoActivityRepository
from app.data_access.arango.lifecycle_repository import ArangoLifecycleRepository
from app.data_access.arango.phase_sequence_repository import ArangoPhaseSequenceRepository
from app.data_access.arango.planting_run_repository import ArangoPlantingRunRepository
from app.data_access.arango.species_repository import ArangoSpeciesRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.domain.engines.activity_plan_engine import ActivityPlanEngine
from app.domain.services.activity_plan_service import ActivityPlanService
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
