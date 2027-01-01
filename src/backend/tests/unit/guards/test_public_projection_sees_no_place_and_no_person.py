"""REQ-055 PS-PRI-010, PS-ACC-034, PS-NFR-050 (F-40) — what makes public views cannot reach places, readings, people.

An import is followed into every module of the application it leads to, also one inside a function or under
``TYPE_CHECKING``: a model that is two steps away is as reachable as one that is imported directly.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
PROJECTION = ("app.domain.engines.public_projection_engine", "app.domain.models.public_projection")
#: The models that hold a place, a reading or a person, and where they are defined.
OUT_OF_REACH = {
    "Site": "app.domain.models.site",
    "Location": "app.domain.models.site",
    "Slot": "app.domain.models.site",
    "SensorReading": "app.domain.models.observation",
    "User": "app.domain.models.user",
    "Membership": "app.domain.models.membership",
}


def _source(module: str) -> str | None:
    path = BACKEND.joinpath(*module.split("."))
    for file in (path.with_suffix(".py"), path / "__init__.py"):
        if file.is_file():
            return file.read_text(encoding="utf-8")
    return None


def _imports(module: str, source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            package = module.rsplit(".", node.level)[0] if node.level else ""
            base = ".".join(filter(None, (package, node.module)))
            names |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
        elif isinstance(node, ast.Call) and ast.unparse(node.func).endswith(("import_module", "__import__")):
            names.add("app.<named at run time>")
    # Importing a module runs the packages above it too.
    return {".".join(name.split(".")[:end]) for name in names for end in range(1, name.count(".") + 2)}


def _reached(start: str, source_of: Callable[[str], str | None] = _source) -> dict[str, str]:
    """Every module of the application that ``start`` leads to, each with the one that imports it."""
    reached = {start: ""}
    waiting = [start]
    while waiting:
        module = waiting.pop()
        source = source_of(module)
        if source is None:
            continue
        for name in _imports(module, source):
            known = name.startswith("app.") and (source_of(name) is not None or "<" in name)
            if known and name not in reached:
                reached[name] = module
                waiting.append(name)
    return reached


def _forbidden(reached: dict[str, str]) -> set[str]:
    return {*OUT_OF_REACH.values(), "app.<named at run time>"} & reached.keys()


def test_the_projection_reaches_none_of_them() -> None:
    for module in PROJECTION:
        reached = _reached(module)
        assert {"app.domain.models.plant_identity", "app.common.enums"} <= reached.keys(), "the walk went nowhere"
        assert {name: reached[name] for name in _forbidden(reached)} == {}


def test_the_models_are_where_this_guard_looks_for_them() -> None:
    for name, module in OUT_OF_REACH.items():
        tree = ast.parse(_source(module) or "")
        assert name in {node.name for node in tree.body if isinstance(node, ast.ClassDef)}


def test_it_finds_an_import_however_it_is_written_and_however_far_away() -> None:
    """Counter-probe."""
    direct = (
        "from app.domain.models.site import Site",
        "from app.domain.models import site",
        "import app.domain.models.site as places",
        "from .site import Location",
        "def later():\n    from app.domain.models.site import Slot",
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from app.domain.models.site import Site",
        "from importlib import import_module\nimport_module('app.domain.models.site')",
    )
    for written in direct:
        for start, middle in ((written, ""), ("from app.domain.models.middle import thing", written)):
            modules = {"app.domain.models.start": start, "app.domain.models.middle": middle}
            reached = _reached("app.domain.models.start", lambda name, m=modules: m.get(name) or _source(name))
            assert _forbidden(reached), (written, middle)


def test_the_models_it_must_not_know_are_reached_from_where_they_are_used() -> None:
    """Counter-probe on the real tree: ``plant_instance`` imports the places."""
    assert "app.domain.models.site" in _forbidden(_reached("app.domain.models.plant_instance"))
