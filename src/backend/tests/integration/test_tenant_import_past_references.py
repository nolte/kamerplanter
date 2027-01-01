"""#3510 (REQ-056 §8.4) - a garden's history moves to an installation that lacks the templates and plans it names.

Two databases stand for the two installations. The history is written and read back by the real services, and the
imported garden is worked with and exported once more.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from app.common import dependencies as deps
from app.common.async_bridge import run_async
from app.data_access.arango.nutrient_plan_repository import ArangoNutrientPlanRepository
from app.domain.models.tank import TankFillEvent
from app.domain.models.watering_event import WateringEvent
from app.domain.models.watering_log import WateringLog
from app.domain.services.tenant_export_service import StepUpFactors
from tests.integration.test_tenant_export_roundtrip import (  # noqa: F401 - the two databases are fixtures
    ADMIN,
    A,
    _export,
    _person,
    _prechecked,
    _request_and_run,
    _seed_tenant,
    _service,
    source,
    target,
)

pytestmark = [
    pytest.mark.usefixtures("arango_db"),
    pytest.mark.allow_db_connection("two databases of a real server stand for the two installations"),
]

_WATERED = {"volume_liters": 1.5, "notes": "by hand"}


@contextmanager
def _installation(db: Any) -> Iterator[Any]:
    """The services as the application wires them, over *db*."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(deps, "get_db", lambda: db)
        yield deps


@pytest.fixture
def garden(source) -> Any:  # noqa: F811
    """A garden that finished a shared workflow, and watered and mixed by a shared plan."""
    seeded = _seed_tenant(source, A)
    plant = seeded["plant"]
    source.collection("workflow_templates").insert({"_key": "wf", "name": "Pinch out", "tenant_key": ""})
    source.collection("workflow_phases").insert({"_key": "wp", "name": "Early", "workflow_template_key": "wf"})
    source.collection("task_templates").insert(
        {
            "_key": "tt",
            "name": "First pinch",
            "workflow_template_key": "wf",
            "workflow_phase_key": "wp",
            "tenant_key": "",
        }
    )
    source.collection("nutrient_plans").insert({"_key": "np", "name": "Coco", "tenant_key": ""})
    source.collection("tanks").insert(
        {"_key": "tank", "tenant_key": A, "name": "Tank", "tank_type": "nutrient", "volume_liters": 50.0}
    )
    fill = TankFillEvent(fill_type="full_change", volume_liters=40.0, nutrient_plan_key="np", mixing_result_key="np")
    with _installation(source) as app:
        tasks = app.get_task_service()
        tasks.instantiate_workflow("wf", plant, "plant_instance", tenant_key=A)
        (task,) = source.collection("tasks").find({"template_key": "tt"})
        tasks.complete_task(task["_key"], "pinched twice", tenant_key=A)
        app.get_watering_log_service().create_log(
            WateringLog(tenant_key=A, plant_keys=[plant], nutrient_plan_key="np", **_WATERED), tenant_key=A
        )
        app.get_watering_service().create_event(
            WateringEvent(tenant_key=A, plant_keys=[plant], nutrient_plan_key="np", **_WATERED), tenant_key=A
        )
        app.get_tank_service().record_fill_event("tank", fill, tenant_key=A)
    assert source.collection("instance_of").count() == source.collection("mixed_into").count() == 1
    return source


_LOST = [
    ("nutrient_plans", "Coco", 3),
    ("task_templates", "Pinch out / Early / First pinch", 1),
    ("workflow_templates", "Pinch out", 1),
]


def _lost(record: Any) -> list[tuple[str, str, int | None]]:
    return sorted((e.catalogue, e.name, e.affected_records) for e in record.emptied_catalogue_entries)


def _export_as_admin(service: Any, tenant_key: str) -> bytes:
    request = service.request_export(
        requester=_person(ADMIN),
        authenticated_with_api_key=False,
        origin="platform_admin",
        factors=StepUpFactors(password="pw"),
        client_ip=None,
        tenant_key=tenant_key,
    )
    done = run_async(service.run_export(request.key or ""))
    assert done is not None and (done.status, done.catalogue_notes) == ("completed", []), done
    stream = run_async(service.open_download(done))

    async def read() -> bytes:
        return b"".join([chunk async for chunk in stream])

    return run_async(read())


def test_the_history_arrives_is_read_back_and_travels_on(garden, target, tmp_path) -> None:  # noqa: F811
    importer = _service(target, tmp_path / "dst")
    archive = _export(_service(garden, tmp_path / "src"), garden, A)
    checked = _prechecked(importer, archive)
    assert (checked.status, _lost(checked), checked.emptied_records) == ("awaiting_start", _LOST, 5)

    finished = _request_and_run(importer, archive, {})

    assert (finished.status, _lost(finished), finished.emptied_records) == ("completed", _LOST, 5), finished
    new = finished.target_tenant_key or ""
    assert target.collection("instance_of").count() == target.collection("mixed_into").count() == 0
    assert [target.collection(name).count() for name in ("workflow_templates", "task_templates", "nutrient_plans")] == [
        0,
        0,
        0,
    ]

    with _installation(target) as app:
        tasks = app.get_task_service()
        done = next(
            t
            for t in (tasks.get_task(key, tenant_key=new) for key in _keys(target, "tasks"))
            if t.status == "completed"
        )
        assert (done.template_key, done.name, done.completion_notes) == (None, "First pinch", "pinched twice")
        execution = tasks.get_workflow_execution(done.workflow_execution_key or "", tenant_key=new)
        assert execution.workflow_template_key == ""
        (log,) = app.get_watering_log_service().list_logs(tenant_key=new)[0]
        assert (log.nutrient_plan_key, log.volume_liters, log.notes) == (None, 1.5, "by hand")
        (event,) = app.get_watering_service().list_events(tenant_key=new)[0]
        assert (event.nutrient_plan_key, event.volume_liters, event.notes) == (None, 1.5, "by hand")
        (tank,) = _keys(target, "tanks")
        (fill,) = app.get_tank_service().get_fill_history(tank)
        assert (fill.nutrient_plan_key, fill.mixing_result_key, fill.volume_liters) == (None, None, 40.0)
        tasks.reopen_task(done.key or "", tenant_key=new)
        again = tasks.complete_task(done.key or "", "pinched again", tenant_key=new)
        assert (again.status, again.template_key, again.completion_notes) == ("completed", None, "pinched again")

    assert _export_as_admin(importer, new)


def _keys(db: Any, collection: str) -> list[str]:
    return [row["_key"] for row in db.collection(collection)]


@pytest.mark.parametrize("status", ["pending", "dormant", "skipped"])
def test_one_task_that_is_not_over_refuses_the_garden(garden, target, tmp_path, status: str) -> None:  # noqa: F811
    (task,) = garden.collection("tasks").find({"template_key": "tt"})
    garden.collection("tasks").update({"_key": task["_key"], "status": status})
    refused = _prechecked(_service(target, tmp_path / "dst"), _export(_service(garden, tmp_path / "src"), garden, A))
    workflow = [] if status == "skipped" else [("workflow_templates", 1)]
    assert refused.status == "failed"
    assert sorted((r.catalogue, r.affected_records) for r in refused.catalogue_refusals) == [
        ("task_templates", 1),
        *workflow,
    ]


def test_a_plan_deleted_where_the_garden_comes_from(garden, target, tmp_path) -> None:  # noqa: F811
    """Until #3510 the history named a plan that was nowhere, and the garden could not even be exported."""
    ArangoNutrientPlanRepository(garden).delete("np")
    finished = _request_and_run(
        _service(target, tmp_path / "dst"), _export(_service(garden, tmp_path / "src"), garden, A), {}
    )
    assert finished.status == "completed", finished
    (plan,) = [e for e in finished.emptied_catalogue_entries if e.catalogue == "nutrient_plans"]
    assert (plan.named, plan.affected_records) == (False, 3)
