"""Which request schemas a router builds a domain model from, and whether the schema refuses what the model refuses.

Read by ``tests/unit/guards/test_request_schemas_refuse_what_their_model_refuses.py`` (#3496).
"""

from __future__ import annotations

import ast
import importlib
from collections.abc import Iterator
from enum import Enum
from pathlib import Path
from typing import Any, get_args

from pydantic import BaseModel

API = Path(__file__).resolve().parents[2] / "app" / "api"
_CONSTRAINTS = ("gt", "ge", "lt", "le", "min_length", "max_length", "pattern")


def _names(node: ast.AST) -> set[str]:
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)}


def _is_taken_from(value: ast.expr, names: set[str]) -> bool:
    """``body.model_dump()``, ``body.items``, ``{**data}``: what was sent, not what a service answered for it."""
    while isinstance(value, ast.Call | ast.Attribute | ast.Subscript):
        value = value.func if isinstance(value, ast.Call) else value.value
    if isinstance(value, ast.Dict):
        return any(k is None and _is_taken_from(v, names) for k, v in zip(value.keys, value.values, strict=True))
    return isinstance(value, ast.Name) and value.id in names


def constructions(tree: ast.Module) -> Iterator[tuple[str, str, int]]:
    """``(annotation of the parameter, class called, line)`` of every call with a value taken from a parameter."""
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]:
        for parameter in [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs]:
            if parameter.annotation is None:
                continue
            names, known = {parameter.arg}, 0
            while known != len(names):
                known = len(names)
                for node in ast.walk(fn):
                    if isinstance(node, ast.Assign) and _is_taken_from(node.value, names):
                        names |= {n for target in node.targets for n in _names(target)}
            for call in [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]:
                if any(_names(a) & names for a in (*call.args, *(k.value for k in call.keywords))):
                    for annotation in _names(parameter.annotation):
                        yield annotation, call.func.id, call.lineno


def built_from_requests() -> dict[tuple[type[BaseModel], type[BaseModel]], str]:
    """``{(request schema, domain model): "file:line"}`` for every model a router builds from a request."""
    found: dict[tuple[type[BaseModel], type[BaseModel]], str] = {}
    for path in sorted(API.rglob("*.py")):
        pairs = list(constructions(ast.parse(path.read_text(encoding="utf-8"))))
        if not pairs:
            continue
        module = importlib.import_module(".".join(("app", *path.relative_to(API.parent).with_suffix("").parts)))
        for annotation, called, line in pairs:
            schema, model = getattr(module, annotation, None), getattr(module, called, None)
            if _is_from(schema, "app.api.") and _is_from(model, "app.domain."):
                found.setdefault((schema, model), f"{path.relative_to(API)}:{line}")
    return found


def _is_from(candidate: Any, package: str) -> bool:
    return isinstance(candidate, type) and issubclass(candidate, BaseModel) and candidate.__module__.startswith(package)


def _classes(annotation: Any) -> set[type]:
    if isinstance(annotation, type) and not get_args(annotation):
        return {annotation} if issubclass(annotation, Enum | BaseModel) else set()
    return {found for argument in get_args(annotation) for found in _classes(argument)}


def _constraints(model: type[BaseModel], name: str) -> set[tuple[str, str]]:
    metadata = model.model_fields[name].metadata
    return {(c, str(getattr(m, c))) for m in metadata for c in _CONSTRAINTS if getattr(m, c, None) is not None}


def refusals_of_the_model_alone(schema: type[BaseModel], model: type[BaseModel]) -> list[str]:
    """What the model checks about the sent fields and the schema does not state itself."""
    shared = set(schema.model_fields) & set(model.model_fields)
    rules = model.__pydantic_decorators__
    return sorted(
        {name for name, rule in rules.model_validators.items() if rule.info.mode == "after"}
        | {name for name, rule in rules.field_validators.items() if set(rule.info.fields) & shared}
        | {name for name in shared if _constraints(model, name) - _constraints(schema, name)}
        | {
            name
            for name in shared
            if _classes(model.model_fields[name].annotation) - _classes(schema.model_fields[name].annotation)
        }
    )


def strict_as(schema: type[BaseModel]) -> dict[type[BaseModel], Any]:
    """``{model: fill}`` of every ``as_strict_as`` the schema carries."""
    checks = [rule.func for rule in schema.__pydantic_decorators__.model_validators.values()]
    return {check.strict_as: check.fill for check in checks if hasattr(check, "strict_as")}
