"""Whoever creates or activates a task announces it, whoever deletes one withdraws it (REQ-030 §3.8b, #3473).

The rule was forgotten path by path: a workflow, a clone, a fan-out, an activated task and every task of a beat were
stored without a ``task.due``. This scan finds each function that stores a new task or opens a stored one through the
task repository, and expects the announcement in the same function. A function that deletes a task through the
repository must withdraw its notifications the same way.

Limit: one announcing call satisfies the whole function. A function with two writes of which only one is announced
passes; the path tables (``test_every_task_path_announces_the_due_day.py`` and
``test_every_task_deletion_withdraws_the_reminder.py``) cover the paths one by one.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[3] / "app"
#: The repository that is being called, and migrations, which create no tasks for a garden.
_NOT_SCANNED = ("data_access", "migrations")

_CREATES = frozenset({"create_task", "create_tasks_atomic", "create_plan_task"})
#: ``_propagate_created`` announces the task and also tells the assignee.
_ANNOUNCES = frozenset({"announce_task", "_propagate_created", "sync_task_due_notification"})
_WITHDRAWS = frozenset({"forget_task", "on_task_deleted"})

EXEMPT = {
    "domain/services/care_reminder_service.py::create_care_reminder_task": (
        "a plant-scoped care reminder: the care path announces it as care.<type>"
    ),
    "domain/services/activity_plan_service.py::_create_plan_tasks": (
        "writes dormant tasks only; the activation announces them"
    ),
}


def _is_repository(node: ast.expr) -> bool:
    name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""
    return name.endswith("repo") or name == "repository"


def _opens_a_task(node: ast.AST) -> bool:
    """``<task>.status = "pending"`` or ``TaskStatus.PENDING``."""
    if not isinstance(node, ast.Assign):
        return False
    value = node.value
    pending = (isinstance(value, ast.Constant) and value.value == "pending") or (
        isinstance(value, ast.Attribute) and ast.unparse(value).startswith("TaskStatus.PENDING")
    )
    return pending and any(isinstance(target, ast.Attribute) and target.attr == "status" for target in node.targets)


def _writers(source: str) -> dict[str, bool]:
    """Each function that creates or opens a task, and whether it announces it."""
    found: dict[str, bool] = {}
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        nodes = list(ast.walk(function))
        calls = [node.func for node in nodes if isinstance(node, ast.Call)]
        called = {func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "") for func in calls}
        creates = any(
            isinstance(func, ast.Attribute) and func.attr in _CREATES and _is_repository(func.value) for func in calls
        )
        opens = "update_task" in called and any(_opens_a_task(node) for node in nodes)
        if creates or opens:
            found[function.name] = bool(called & _ANNOUNCES)
    return found


def _deleters(source: str) -> dict[str, bool]:
    """Each function that deletes a task through a repository, and whether it withdraws the notifications."""
    found: dict[str, bool] = {}
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        calls = [node.func for node in ast.walk(function) if isinstance(node, ast.Call)]
        methods = [func for func in calls if isinstance(func, ast.Attribute)]
        if any(func.attr == "delete_task" and _is_repository(func.value) for func in methods):
            found[function.name] = any(func.attr in _WITHDRAWS for func in methods)
    return found


def _app_writers(scan: Callable[[str], dict[str, bool]] = _writers) -> dict[str, bool]:
    return {
        f"{path.relative_to(APP)}::{name}": announces
        for path in sorted(APP.rglob("*.py"))
        if path.relative_to(APP).parts[0] not in _NOT_SCANNED
        for name, announces in scan(path.read_text(encoding="utf-8")).items()
    }


def test_every_writer_announces_the_task_or_says_why_not() -> None:
    silent = {name for name, announces in _app_writers().items() if not announces}
    assert silent - EXEMPT.keys() == set(), "Announce the task (TaskService.announce_task) or add a reasoned exemption."


def test_every_deletion_withdraws_the_reminder() -> None:
    deleters = _app_writers(_deleters)
    assert {
        "domain/services/task_service.py::delete_task",
        "domain/services/plant_instance_service.py::_delete_open_tasks_for_plant",
    } <= deleters.keys(), "The scan no longer sees the known deletions."
    silent = {name for name, withdraws in deleters.items() if not withdraws}
    assert silent == set(), (
        "Withdraw the notifications of the deleted task (NotificationPropagationService.forget_task)."
    )


def test_no_exemption_outlives_its_writer() -> None:
    silent = {name for name, announces in _app_writers().items() if not announces}
    assert EXEMPT.keys() - silent == set()


def test_the_scan_sees_the_known_writers() -> None:
    """A renamed repository method must not empty the scan."""
    assert {
        "domain/services/task_service.py::create_task",
        "domain/services/task_service.py::instantiate_workflow",
        "domain/services/task_service.py::activate_dormant_tasks_for_phase",
        "domain/services/task_service.py::reopen_task",
        "domain/services/actuator_service.py::_ensure_fallback_task",
        "tasks/tank_maintenance_tasks.py::generate_tank_maintenance_tasks",
        "tasks/watering_tasks.py::generate_watering_tasks",
    } <= _app_writers().keys()


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("self._repo.create_task(task)", {"f": False}),
        ("task_repo.create_plan_task(Task())", {"f": False}),
        ("self.announce_task(self._repo.create_task(task))", {"f": True}),
        ("task.status = 'pending'; self._repo.update_task(k, task)", {"f": False}),
        ("task.status = TaskStatus.PENDING; self._repo.update_task(k, task)", {"f": False}),
        ("task.status = 'skipped'; self._repo.update_task(k, task)", {}),
        ("service.create_task(task)", {}),
    ],
)
def test_the_scan_tells_a_silent_writer_from_an_announcing_one(body: str, expected: dict[str, bool]) -> None:
    assert _writers(f"def f(self): {body}") == expected
