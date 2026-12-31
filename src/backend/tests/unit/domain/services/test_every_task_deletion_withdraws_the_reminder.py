"""Whoever deletes a task takes its notifications along: a reminder left behind links to a page that is gone (#3473)."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import MagicMock

import pytest

from app.domain.models.task import Task
from app.domain.services.plant_instance_service import PlantInstanceService
from tests.support.due_notice_world import TENANT, World

Delete = Callable[[World], object]


def _remove_the_plant(world: World) -> object:
    plants, runs, tasks = MagicMock(), MagicMock(), MagicMock(wraps=world.tasks)
    plant = MagicMock(slot_key=None, tenant_key=TENANT, removed_on=None, termination_type=None)
    plants.get_by_key.return_value = plants.get_or_raise.return_value = plants.write_fields.return_value = plant
    runs.get_runs_for_plant.return_value = [MagicMock(key="run1")]
    runs.get_run_plants.return_value = [{"removed_on": "2026-01-01"}]

    def stored(attribute: str, value: str) -> list[Task]:
        return [row for row in world.tasks.rows.values() if getattr(row, attribute) == value]

    tasks.get_tasks_for_plant = lambda key, *, tenant_key: stored("entity_key", key)
    tasks.get_tasks_for_run = lambda key, *, tenant_key: stored("planting_run_key", key)
    service = PlantInstanceService(
        plants,
        MagicMock(),
        MagicMock(),
        MagicMock(),
        task_repo=tasks,
        planting_run_repo=runs,
        notifications=world.notices,
    )
    return service.remove_plant("p1", tenant_key=TENANT)


#: path; the fields that make the task one this path deletes.
PATHS: dict[str, tuple[Delete, dict[str, str]]] = {
    "delete_task": (lambda world: world.service.delete_task("a", tenant_key=TENANT), {}),
    "batch_delete": (lambda world: world.service.batch_delete(["a"], tenant_key=TENANT), {}),
    "plant removed, its task": (_remove_the_plant, {"entity_type": "plant_instance", "entity_key": "p1"}),
    "last plant of a run removed, the run's task": (_remove_the_plant, {"planting_run_key": "run1"}),
}


@pytest.mark.parametrize(("delete", "fields"), PATHS.values(), ids=PATHS)
def test_the_reminder_of_every_recipient_goes_with_the_task(delete: Delete, fields: dict[str, str]) -> None:
    world = World()
    world.task(**fields)
    world.morning()
    assert world.told("a") == ["grower", "lead"]

    delete(world)

    assert "a" not in world.tasks.rows
    assert world.due_rows("a") == []


def test_a_failing_withdrawal_does_not_keep_the_plant(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World()
    world.task(entity_type="plant_instance", entity_key="p1")
    monkeypatch.setattr(world.notices, "on_task_deleted", MagicMock(side_effect=RuntimeError("db")))

    assert _remove_the_plant(world) is not None
    assert "a" not in world.tasks.rows
