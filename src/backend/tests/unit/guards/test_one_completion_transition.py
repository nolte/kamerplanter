"""F-9 acceptance-1: done, skipped and confirmed have ONE transition (ADR-008).

The transition is ``ITaskCompletionRepository``: ``complete`` for the task list, ``transition`` for a skip, a
confirmation and the watering log. Every write that closes a task or stores a care confirmation therefore goes through
the repositories of a :class:`TransitionContext`. The scan names every other one, with its reason; a new half beside
the transition turns it red.
"""

from __future__ import annotations

import ast
import inspect
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from app.common import dependencies
from app.data_access.arango.care_reminder_repository import ArangoCareReminderRepository
from app.data_access.arango.task_repository import ArangoTaskRepository
from app.data_access.arango.watering_log_repository import ArangoWateringLogRepository
from app.domain.services.care_reminder_service import CareReminderService
from app.domain.services.task_service import TaskService
from app.domain.services.watering_log_service import WateringLogService
from tests.support.execution_guards import find_project_root

_APP = find_project_root(Path(__file__)) / "app"

#: Writes that exist only to close a task or to record a confirmation.
_CLOSING_WRITES = {
    "complete_task_unless_settled",
    "skip_pending_task",
    "create_confirmation",
    "create_confirmation_logged",
}
_CLOSED = {"COMPLETED", "SKIPPED"}

#: ``file:function`` -> why it is not one of "done, skipped, confirmed".
_OUTSIDE = {
    "services/care_reminder_service.py:snooze_reminder": "a postponement answers nothing: the task stays open",
    "services/care_reminder_service.py:_close_care_task_without_care": "the system: nobody did it, nothing is learned",
    "services/care_reminder_service.py:complete_generated_watering_task": "the plan watering of a run, see below",
    "services/plan_tasks_at_rest.py:adapt_open_plan_tasks": "the system: the run rests, nobody watered",
    "services/watering_deferral_service.py:_skip_superseded": "the system: rain made this plan watering superfluous",
    "services/task_service.py:dismiss_suggestion": "a declined suggestion was never a task to do",
    # The plan watering of a whole run is confirmed per run, not per task or reminder; F-9 does not name it.
    "services/run_watering_history.py:close_answered_plan_tasks": "the plan watering of a run",
    "services/watering_care_confirmation.py:confirm_care_of_watered_plants": "the plan watering of a run",
    "services/watering_log_service.py:confirm_watering": "the plan watering of a run",
    "services/watering_service.py:confirm_watering": "the plan watering of a run",
}


def _functions(tree: ast.AST) -> Iterator[ast.FunctionDef]:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            yield node


def _is_closed_status(node: ast.expr) -> bool:
    if isinstance(node, ast.Attribute) and node.attr == "value":
        node = node.value
    return isinstance(node, ast.Attribute) and node.attr in _CLOSED and ast.unparse(node.value) == "TaskStatus"


def _is_closed_word(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.upper() in _CLOSED


def _closings(function: ast.FunctionDef) -> list[str]:
    """What *function* writes to close a task or to confirm care, past a transition's repositories."""
    source = ast.unparse(function)
    in_transition = any(
        arg.annotation is not None and ast.unparse(arg.annotation) == "TransitionContext"
        for arg in (*function.args.args, *function.args.kwonlyargs)
    )
    found = []
    for node in ast.walk(function):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _CLOSING_WRITES
            and not (in_transition and ast.unparse(node.func.value).startswith("context."))
        ):
            found.append(node.func.attr)
        if isinstance(node, ast.Dict):
            entries = zip(node.keys, node.values, strict=True)
            if any(isinstance(k, ast.Constant) and k.value == "status" and _is_closed_status(v) for k, v in entries):
                found.append("status = closed")
        # On a model that ``update_task`` stores, a plain string is a task's status too.
        if isinstance(node, ast.Assign) and (_is_closed_status(node.value) or _is_closed_word(node.value)):
            # Set on the model; it is stored by whoever is handed the task.
            stores_itself = "self._repo.update_task(" in source or "self._task_repo.update_task(" in source
            if any(ast.unparse(target).endswith(".status") for target in node.targets) and stores_itself:
                found.append("status = closed")
    return found


def _all_closings() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for path in sorted((_APP / "domain" / "services").rglob("*.py")):
        for function in _functions(ast.parse(path.read_text(encoding="utf-8"))):
            if closings := _closings(function):
                found[f"services/{path.name}:{function.name}"] = closings
    return found


def test_nothing_is_done_skipped_or_confirmed_beside_the_transition() -> None:
    found = _all_closings()

    assert {where: what for where, what in found.items() if where not in _OUTSIDE} == {}, (
        "write it through ITaskCompletionRepository.complete / .transition (ADR-008, BACKEND.md 8a)"
    )
    assert set(_OUTSIDE) - set(found) == set(), "stale entries"


def test_the_scan_sees_a_half_beside_the_transition() -> None:
    own_half = ast.parse(
        "def skip(self, key):\n"
        "    task.status = TaskStatus.SKIPPED\n"
        "    self._repo.update_task(key, task)\n"
        "    self._care.create_confirmation(c)\n"
    ).body[0]
    in_transition = ast.parse("def f(self, context: TransitionContext):\n    context.care.create_confirmation(c)").body[
        0
    ]

    assert isinstance(own_half, ast.FunctionDef) and isinstance(in_transition, ast.FunctionDef)
    assert sorted(_closings(own_half)) == ["create_confirmation", "status = closed"]
    assert _closings(in_transition) == []


def test_there_is_no_second_transition_service() -> None:
    classes = {
        node.name
        for path in _APP.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ClassDef)
    }

    assert "TaskService" in classes
    assert {name for name in classes if "Transition" in name and name.endswith("Service")} == set()


@pytest.mark.parametrize("factory", ["get_task_service", "get_care_reminder_service"])
def test_the_factories_wire_the_transition(factory: str) -> None:
    """Without it a service falls back to single writes (``without_transaction``), which is for unit tests."""
    assert "completion=get_task_completion_repo()" in inspect.getsource(getattr(dependencies, factory))


def test_a_task_service_with_a_care_mirror_and_no_transition_is_refused() -> None:
    with pytest.raises(ValueError, match="completion"):
        TaskService(None, None, None, care_mirror=lambda: None)  # type: ignore[arg-type,return-value]


#: Service x what it cannot be built without as soon as its repository writes to the database (#1061).
_WITHOUT_THE_TRANSITION: dict[str, tuple[Callable[[Any], object], str]] = {
    "TaskService": (lambda db: TaskService(ArangoTaskRepository(db), MagicMock(), MagicMock()), "completion"),
    "CareReminderService": (
        lambda db: CareReminderService(ArangoCareReminderRepository(db), MagicMock()),
        "completion",
    ),
    "CareReminderService, only its tasks stored": (
        lambda db: CareReminderService(MagicMock(), MagicMock(), ArangoTaskRepository(db)),
        "completion",
    ),
    "WateringLogService": (
        lambda db: WateringLogService(ArangoWateringLogRepository(db), MagicMock(), MagicMock()),
        "care_service",
    ),
}


@pytest.mark.parametrize("service", _WITHOUT_THE_TRANSITION)
def test_a_service_over_the_database_is_not_built_without_it(service: str) -> None:
    """Built all the same, it stored task, log and confirmation one by one, and a refused one left the others."""
    build, missing = _WITHOUT_THE_TRANSITION[service]

    with pytest.raises(ValueError, match=missing):
        build(MagicMock())
