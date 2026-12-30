"""#3444 — a reader of ``run_contains`` decides what a detached plant means to it.

``detach_plant`` keeps the edge and stamps ``detached_at``, so the edge alone does not say that a plant belongs to a
run: a detached plant can stand in another run, or in none, while its former run is still active. Every AQL loop over
the edges therefore names ``detached_at`` before the next loop begins, or is listed in :data:`_DECIDED_ELSEWHERE`.

Not seen: a loop that binds the collection under another name than ``@@run_contains``. The behaviour itself is held by
``test_run_phase_undo_reach.py`` and ``test_planting_reservation_flow.py`` in ``tests/integration``.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from tests.support.execution_guards import find_project_root

_APP = find_project_root(Path(__file__)) / "app"
#: A loop over the edges, direct or as a traversal, up to the next loop.
_LOOP = re.compile(
    r"\bFOR\s+\w+(?:\s*,\s*\w+)?\s+IN\s+(?:[\d.]+\s+\w+\s+\S+\s+)?(?:@@run_contains|\{(?:\w+\.)?RUN_CONTAINS\})"
    r"(?:(?!\bFOR\b).)*",
    re.DOTALL,
)
_DECIDED_ELSEWHERE = {
    "data_access/arango/planting_run_repository.py::get_run_plants": (
        "appends the filter as a string of its own unless the caller asks for detached plants"
    ),
}


def _rendered(node: ast.JoinedStr) -> str:
    return "".join(
        str(part.value) if isinstance(part, ast.Constant) else f"{{{ast.unparse(part.value)}}}"
        for part in node.values
        if isinstance(part, ast.Constant | ast.FormattedValue)
    )


def _loops(source: str) -> list[tuple[str, bool]]:
    """``(function, names detached_at)`` for every loop over the edges."""
    found: list[tuple[str, bool]] = []

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        text = None
        if isinstance(node, ast.JoinedStr):
            text = _rendered(node)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        if text is not None:
            found.extend((function, "detached_at" in loop) for loop in _LOOP.findall(text))
            return
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(source), "<module>")
    return found


def _app_loops() -> list[tuple[str, bool]]:
    return [
        (f"{path.relative_to(_APP)}::{function}", decided)
        for path in sorted((_APP / "data_access").rglob("*.py"))
        for function, decided in _loops(path.read_text(encoding="utf-8"))
    ]


def test_every_reader_decides_about_detached_plants() -> None:
    undecided = {where for where, decided in _app_loops() if not decided}
    assert undecided == set(_DECIDED_ELSEWHERE), "filter `detached_at == null`, or say why a former run counts here"


def test_the_scan_reaches_both_spellings() -> None:
    readers = {where.split("::")[0].rsplit("/", 1)[1] for where, _ in _app_loops()}
    assert {
        "bed_history_repository.py",  # a traversal
        "calendar_source_repository.py",  # an f-string
        "planting_reservation_repository.py",  # a bound collection
        "run_phase_undo_repository.py",
    } <= readers


def test_the_scan_sees_the_loop_it_forbids() -> None:
    nested = "FOR e IN @@run_contains FILTER e._to == p._id FOR x IN y FILTER x.detached_at == null RETURN x"
    assert _loops(f"def f():\n    q = '{nested}'") == [("f", False)]
    assert _loops("q = f'FOR e IN {col.RUN_CONTAINS} FILTER e._to == @p RETURN e'") == [("<module>", False)]
    assert _loops("q = 'FOR r, e IN 1..1 INBOUND p._id @@run_contains FILTER e.detached_at == null RETURN r'") == [
        ("<module>", True)
    ]
