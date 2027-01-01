"""Handlers that wait for the model's error around a read that answers an unreadable own record with the 409 (#3496).

``owned_or_conflict`` turns the model's ``ValidationError`` into ``StoredDocumentInvalidError``. Whoever caught the
first around such a read - a nightly run that skips one damaged record and goes on - no longer catches anything: the
second passes, and one record ends the whole run.

Derived from the typed call graph: every function that can let ``StoredDocumentInvalidError`` out (it calls one of the
helpers, raises it, or calls such a function outside a ``try`` that catches it), and every ``try`` around one of them
whose handlers name the model's error and not the conflict. ``ValueError`` counts as the model's error where nothing
else says so: pydantic's is one, and the conflict is not.

**What it cannot see:** a call the graph does not resolve, and a broad ``except`` that now takes the conflict for
something else.
"""

from __future__ import annotations

import ast

from tests.support.keyed_tenant_reads import HELPERS, KeyedReads
from tests.unit.api._write_call_graph import FunctionNode

_CONFLICT = "StoredDocumentInvalidError"
#: Each catches the conflict.
_CATCHES_THE_CONFLICT = frozenset({_CONFLICT, "KamerplanterError", "Exception", "BaseException"})


def _caught(handler: ast.ExceptHandler) -> set[str]:
    if handler.type is None:
        return {"BaseException"}
    names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return {ast.unparse(name).split(".")[-1] for name in names}


def _names_of_the_models_error(tree: ast.Module) -> set[str]:
    """What a module calls pydantic's ``ValidationError``."""
    return {"ValueError"} | {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("pydantic")
        for alias in node.names
        if alias.name == "ValidationError"
    }


def _tries_around(node: ast.AST) -> dict[int, list[ast.Try]]:
    """``id(call)`` -> the ``try`` statements whose body it is in, innermost first."""
    around: dict[int, list[ast.Try]] = {}

    def visit(child: ast.AST, tries: list[ast.Try]) -> None:
        if isinstance(child, ast.Call):
            around[id(child)] = tries
        if isinstance(child, ast.Try):
            for statement in child.body:
                visit(statement, [child, *tries])
            for other in (*child.handlers, *child.orelse, *child.finalbody):
                visit(other, tries)
            return
        for grandchild in ast.iter_child_nodes(child):
            visit(grandchild, tries)

    visit(node, [])
    return around


def _is_only_declared(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return all(isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) for statement in node.body)


def handlers_the_conflict_passes(reads: KeyedReads) -> list[str]:
    """``function: call``, for each call whose conflict passes a handler that waits for the model's error."""
    graph = reads.graph
    names = {module: _names_of_the_models_error(tree) for module, tree in graph.modules}
    tries = {fn.id: _tries_around(graph.nodes[fn.id]) for fn in graph.functions}
    calls = {fn.id: [(c, graph._call_targets(c, fn)) for c in fn._call_nodes] for fn in graph.functions}

    def lets_out(fn_id: str, call: ast.Call) -> bool:
        return not any(
            _caught(handler) & _CATCHES_THE_CONFLICT
            for statement in tries[fn_id].get(id(call), ())
            for handler in statement.handlers
        )

    def is_source(call: ast.Call) -> bool:
        name = ast.unparse(call.func).split(".")[-1]
        return name == _CONFLICT or (name in HELPERS and name != "read_if_owned")

    def reaches(fn: FunctionNode, call: ast.Call, targets: list[FunctionNode]) -> bool:
        """A method without a body stands for every repository's of its name: a ``Protocol`` names no implementation."""
        if any(t.id in raising for t in targets):
            return True
        typed = isinstance(call.func, ast.Attribute) and bool(graph._types_of(call.func.value, fn))
        return typed and any(t.id in declared and t.name in raising_names for t in targets)

    declared = {fn.id for fn in graph.functions if "app.domain." in fn.id and _is_only_declared(graph.nodes[fn.id])}
    raising: set[str] = set()
    raising_names: set[str] = set()
    changed = True
    while changed:
        changed = False
        for fn in graph.functions:
            if fn.id in raising:
                continue
            if any(
                (is_source(call) or reaches(fn, call, targets)) and lets_out(fn.id, call)
                for call, targets in calls[fn.id]
            ):
                raising.add(fn.id)
                if fn.module.startswith("app.data_access"):
                    raising_names.add(fn.name)
                changed = True

    found = set()
    for fn in graph.functions:
        if fn.module.startswith("app.api"):
            continue  # there the conflict is the answer
        for call, targets in calls[fn.id]:
            if not (is_source(call) or reaches(fn, call, targets)):
                continue
            for statement in tries[fn.id].get(id(call), ()):
                caught = {name for handler in statement.handlers for name in _caught(handler)}
                if caught & _CATCHES_THE_CONFLICT:
                    break
                if caught & names.get(fn.module, set()):
                    found.add(f"{fn.id.removeprefix('app.')}: {ast.unparse(call.func)}")
    return sorted(found)
