"""#3440 — a stored planting run is never written back as a whole model.

A writer that reads the run, changes a field and stores the whole model takes back whatever another request wrote in
between, above all the phase an undo restored (REQ-013 §4.3c). ``IPlantingRunRepository`` therefore has no such write;
this guard keeps it from coming back, either on the interface or as a call of the ``update`` / ``update_fields`` that
the repository class still inherits from ``BaseArangoRepository``.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from app.domain.interfaces.planting_run_repository import IPlantingRunRepository
from app.domain.models.planting_run import PlantingRun
from tests.support.execution_guards import find_project_root

_APP = find_project_root(Path(__file__)) / "app"
_REPOSITORY = "IPlantingRunRepository"
#: The writes that take a run and name the fields they store, and the insert.
_ALLOWED = {"create", "write_fields", "write_at_revision", "enter_phase"}
_INHERITED = {"update", "update_fields", "_update_doc", "_update_doc_fields"}


def _whole_run_writes(source: str) -> list[int]:
    """The lines that call an inherited write on a parameter or attribute annotated with the run repository."""
    tree = ast.parse(source)
    names = {
        arg.arg
        for arg in ast.walk(tree)
        if isinstance(arg, ast.arg)
        and arg.annotation
        and any(isinstance(part, ast.Name) and part.id == _REPOSITORY for part in ast.walk(arg.annotation))
    }
    # ``self._repo = run_repo``, per class: another class of the module may use the same attribute for something else.
    lines: list[int] = []
    for scope in (node for node in tree.body if isinstance(node, ast.ClassDef | ast.FunctionDef)):
        held = set(names)
        for node in ast.walk(scope):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in names:
                held |= {ast.unparse(target) for target in node.targets}
        lines += [
            node.lineno
            for node in ast.walk(scope)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _INHERITED
            and ast.unparse(node.func.value) in held
        ]
    return lines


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
        for line in _whole_run_writes(path.read_text(encoding="utf-8"))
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
    assert _whole_run_writes(service.format(write="update")) == [8]
    assert _whole_run_writes(service.format(write="write_fields")) == []
    assert _whole_run_writes("def f(runs: IPlantingRunRepository):\n    runs.update_fields('k', {})\n") == [2]
