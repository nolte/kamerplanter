"""#3444 — a stored plant is never written back as a whole model, and its phase only by a change of phase.

A writer that reads the plant, changes a field and stores the whole model takes back whatever another request wrote in
between, above all the phase an undo restored (REQ-013 §4.3c). ``IPlantInstanceRepository`` therefore names the fields
of each write; ``write_phase`` is the one that stores the phase. The counterpart for runs is
``test_runs_are_not_written_as_a_whole.py``.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from app.domain.interfaces.plant_instance_repository import IPlantInstanceRepository
from app.domain.models.plant_instance import PlantInstance
from tests.support.execution_guards import find_project_root
from tests.support.whole_model_writes import whole_model_writes

_APP = find_project_root(Path(__file__)) / "app"
_REPOSITORY = "IPlantInstanceRepository"
#: The writes that take a plant and name the fields they store, the insert, and the check that writes nothing.
_ALLOWED = {"create", "verify_references", "write_fields", "write_phase"}
#: Who changes the phase of a plant. The undo and the edits of the history write it inside their own transactions.
_PHASE_WRITERS = {
    "domain/engines/phase_transition_engine.py::_enter",
    "domain/services/planting_run_service.py::detach_plant",
}


def _phase_writers(source: str) -> set[str]:
    """The innermost functions that call ``write_phase``."""
    found: set[str] = set()

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "write_phase":
            found.add(function)
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), "<module>")
    return found


def test_the_interface_takes_a_plant_only_where_it_names_what_it_stores() -> None:
    taking_a_plant = {
        name
        for name, method in inspect.getmembers(IPlantInstanceRepository, inspect.isfunction)
        if any(parameter.annotation is PlantInstance for parameter in inspect.signature(method).parameters.values())
    }
    assert taking_a_plant == _ALLOWED


def test_no_caller_writes_a_whole_plant() -> None:
    found = {
        f"{path.relative_to(_APP)}:{line}"
        for path in sorted(_APP.rglob("*.py"))
        for line in whole_model_writes(path.read_text(encoding="utf-8"), _REPOSITORY)
    }
    assert found == set(), "use write_fields with the fields you change, or write_phase for a change of phase"


def test_only_a_change_of_phase_writes_the_phase() -> None:
    found = {
        f"{path.relative_to(_APP)}::{function}"
        for path in sorted(_APP.rglob("*.py"))
        for function in _phase_writers(path.read_text(encoding="utf-8"))
    }
    assert found == _PHASE_WRITERS


def test_the_scans_see_the_writes_they_forbid() -> None:
    service = """
class Service:
    def __init__(self, plant_repo: IPlantInstanceRepository) -> None:
        self._plants = plant_repo

    def rename(self, key, plant):
        self._plants.{write}(key, plant)
"""
    assert whole_model_writes(service.format(write="update"), _REPOSITORY) == [7]
    assert whole_model_writes(service.format(write="write_fields"), _REPOSITORY) == []
    assert _phase_writers(service.format(write="write_phase")) == {"rename"}
    assert _phase_writers(service.format(write="write_fields")) == set()
