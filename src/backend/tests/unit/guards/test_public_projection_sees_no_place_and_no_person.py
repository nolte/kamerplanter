"""REQ-055 PS-PRI-010, PS-ACC-034, PS-NFR-050 (F-40) — what makes public views cannot reach places, readings, people.

Nor can it reach what reads the database or loads a module by name, and only the preview may choose a level itself.

An import is followed into every module of the application it leads to, also one inside a function or under
``TYPE_CHECKING``: a model that is two steps away is as reachable as one that is imported directly.
"""

from __future__ import annotations

import ast
import inspect
import re
from collections.abc import Callable
from pathlib import Path

from app.domain.engines.public_projection_engine import PublicProjectionEngine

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
#: Whole layers: with one of them everything else is one call away.
CLOSED_PACKAGES = ("app.data_access", "app.domain.services", "app.api", "app.common.dependencies")
AT_RUN_TIME = "app.<named at run time>"
_LOADERS = re.compile(r"(^|\.)(__import__|import_module|exec|eval)$|(^|\.)sys\.modules$|(^|\.)importlib(\.|$)")
#: The ways to a public view at a level somebody chose, and who may go them.
CHOOSE_A_LEVEL = frozenset({"profile_at_chosen_level", "event_at_chosen_level"})
_SERVICE = "app/domain/services/plant_identity_service.py"
_EVENTS = "app/domain/services/plant_profile_event_service.py"
#: The preview of a stored profile, the one in the wizard before there is a profile (F-43), and that of events (F-44).
PREVIEWS = {
    (_SERVICE, "PlantIdentityService.preview"),
    (_SERVICE, "PlantIdentityService.preview_unsaved"),
    (_EVENTS, "PlantProfileEventService.preview.project"),
}


def _source(module: str) -> str | None:
    path = BACKEND.joinpath(*module.split("."))
    for file in (path.with_suffix(".py"), path / "__init__.py"):
        if file.is_file():
            return file.read_text(encoding="utf-8")
    return None


def _is_package(module: str) -> bool:
    return BACKEND.joinpath(*module.split("."), "__init__.py").is_file()


def _imports(module: str, source: str, *, is_package: bool = False) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            # "." is the package a module is in, and for the ``__init__`` of a package that package itself.
            up = node.level - is_package
            package = (module.rsplit(".", up)[0] if up else module) if node.level else ""
            base = ".".join(filter(None, (package, node.module)))
            names |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
        elif isinstance(node, ast.Name | ast.Attribute) and _LOADERS.search(ast.unparse(node)):
            names.add(AT_RUN_TIME)
    if any(name.split(".")[0] == "importlib" or name == "sys.modules" for name in names):
        names.add(AT_RUN_TIME)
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
        for name in _imports(module, source, is_package=_is_package(module)):
            known = name.startswith("app.") and (source_of(name) is not None or "<" in name)
            if known and name not in reached:
                reached[name] = module
                waiting.append(name)
    return reached


def _forbidden(reached: dict[str, str]) -> set[str]:
    closed = {name for name in reached if name.startswith(tuple(f"{package}." for package in CLOSED_PACKAGES))}
    return ({*OUT_OF_REACH.values(), *CLOSED_PACKAGES, AT_RUN_TIME} & reached.keys()) | closed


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
        "from importlib import import_module as load\nload('app.domain.models.site')",
        "import importlib.util as tools",
        "import sys\nsys.modules['app.domain.models.site'].Site",
        "from sys import modules",
        "load = __import__",
        "exec('import app.domain.models.site')",
        "from app.data_access.arango import collections",
        "from app.domain.services.site_service import SiteService",
        "from app.common.dependencies import get_site_service",
    )
    for written in direct:
        for start, middle in ((written, ""), ("from app.domain.models.middle import thing", written)):
            modules = {"app.domain.models.start": start, "app.domain.models.middle": middle}
            reached = _reached("app.domain.models.start", lambda name, m=modules: m.get(name) or _source(name))
            assert _forbidden(reached), (written, middle)


def test_a_relative_import_is_read_from_where_it_stands() -> None:
    """Counter-probe: one dot is the package itself in an ``__init__``, and the package around it in a module."""
    for module, is_package, written in (
        ("app.domain.models", True, "from .site import Site"),
        ("app.domain.models", True, "from . import site"),
        ("app.domain.models.start", False, "from .site import Site"),
        ("app.domain.engines", True, "from ..models.site import Site"),
        ("app.domain.engines.start", False, "from ..models import site"),
    ):
        assert "app.domain.models.site" in _imports(module, written, is_package=is_package), (module, written)
    assert _is_package("app.domain.models")
    assert not _is_package("app.domain.models.site")


# ── Who may choose the level ──────────────────────────────────────────


def _choosers(tree: ast.Module) -> set[str]:
    """The functions of ``tree`` that name the preview's entry, also as a text for ``getattr``."""
    found: set[str] = set()

    def walk(node: ast.AST, path: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            is_scope = isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
            inner = (*path, child.name) if is_scope else path
            named = (getattr(child, "attr", None), getattr(child, "value", None), getattr(child, "id", None))
            if not CHOOSE_A_LEVEL.isdisjoint(name for name in named if isinstance(name, str)):
                found.add(".".join(inner) or "<module>")
            walk(child, inner)

    walk(tree, ())
    return found


def test_only_the_preview_chooses_the_level() -> None:
    callers = {
        (str(file.relative_to(BACKEND)), function)
        for file in (BACKEND / "app").rglob("*.py")
        for function in _choosers(ast.parse(file.read_text(encoding="utf-8")))
    }
    assert callers == PREVIEWS
    takes_a_level = {
        name
        for name, function in inspect.getmembers(PublicProjectionEngine, inspect.isfunction)
        if not name.startswith("_") and "level" in inspect.signature(function).parameters
    }
    assert takes_a_level == CHOOSE_A_LEVEL


def test_it_finds_a_chooser_however_it_is_written() -> None:
    """Counter-probe."""
    for body in (
        "engine.profile_at_chosen_level(s, l)",
        "f = e.profile_at_chosen_level",
        "getattr(e, 'profile_at_chosen_level')",
        "engine.event_at_chosen_level(e, s, l)",
    ):
        assert _choosers(ast.parse(f"class Public:\n    def page(self):\n        {body}")) == {"Public.page"}
    assert _choosers(ast.parse("engine.profile(source)")) == set()


def test_the_models_it_must_not_know_are_reached_from_where_they_are_used() -> None:
    """Counter-probe on the real tree: ``plant_instance`` imports the places."""
    assert "app.domain.models.site" in _forbidden(_reached("app.domain.models.plant_instance"))
