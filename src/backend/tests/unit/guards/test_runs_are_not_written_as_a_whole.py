"""#3440 — a stored planting run is never written back as a whole model.

A writer that reads the run, changes a field and stores the whole model takes back whatever another request wrote in
between, above all the phase an undo restored (REQ-013 §4.3c). ``IPlantingRunRepository`` therefore has no such write;
this guard keeps it from coming back, either on the interface or as a call of the ``update`` / ``update_fields`` that
the repository class still inherits from ``BaseArangoRepository``.
"""

from __future__ import annotations

import inspect
from pathlib import Path

from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.models.planting_run import PlantingRun
from tests.support.execution_guards import find_project_root
from tests.support.whole_model_writes import whole_model_writes

_APP = find_project_root(Path(__file__)) / "app"
_REPOSITORY = "IPlantingRunRepository"
#: The writes that take a run and name the fields they store, and the insert.
_ALLOWED = {"create", "write_fields", "write_at_revision", "enter_phase", "start_with_plants"}


def test_the_interface_takes_a_run_only_where_it_names_what_it_stores() -> None:
    taking_a_run = {
        name
        for name, method in inspect.getmembers(IPlantingRunRepository, inspect.isfunction)
        if any(parameter.annotation is PlantingRun for parameter in inspect.signature(method).parameters.values())
    }
    assert taking_a_run == _ALLOWED


def test_no_caller_writes_a_whole_run() -> None:
    found = {
        f"{path.relative_to(_APP)}:{line}"
        for path in sorted(_APP.rglob("*.py"))
        for line in whole_model_writes(path.read_text(encoding="utf-8"), _REPOSITORY)
    }
    assert found == set(), "use write_fields, or write_at_revision for the status and the phase"


def test_the_scan_sees_the_write_it_forbids() -> None:
    service = """
class Service:
    def __init__(self, run_repo: IPlantingRunRepository | None, plants: Plants) -> None:
        self._repo = run_repo
        self._plants = plants

    def rename(self, key, run):
        self._repo.{write}(key, run)
        self._plants.update(key, run)
"""
    assert whole_model_writes(service.format(write="update"), _REPOSITORY) == [8]
    assert whole_model_writes(service.format(write="write_fields"), _REPOSITORY) == []
    assert whole_model_writes(
        "def f(runs: IPlantingRunRepository):\n    runs.update_fields('k', {})\n", _REPOSITORY
    ) == [2]
