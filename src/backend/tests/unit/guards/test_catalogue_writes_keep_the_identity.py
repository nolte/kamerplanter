"""F-55: every write into a catalogue with a natural key goes through the one place that keeps the identity right.

``BaseArangoRepository._write_row`` checks the name, stores the identity and answers a lost race. A route, a seed
loader, the CSV import and a clone all end in a repository, so what this guard enumerates is the repositories' driver
calls and the AQL statements. A write that is not in ``_write_row`` is listed here with the reason it cannot change a
name or an owner.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import app
from app.common.enums import SharedCatalogue
from app.data_access.arango import collections as col
from app.domain.engines.catalogue_identity import IDENTITY_FIELD, NATURAL_KEYS, SHIPPED_FIELD
from app.domain.engines.tenant_export_engine import TenantExportEngine

APP = Path(app.__file__).parent
CONSTANTS = {
    name for name, value in vars(col).items() if isinstance(value, str) and name.isupper() and value in NATURAL_KEYS
}
DRIVER_WRITES = {"insert", "update", "replace", "insert_many", "update_many", "replace_many", "import_bulk"}
AQL_WRITE = re.compile(r"\b(INSERT|UPDATE|UPSERT|REPLACE)\b")

#: ``file::function`` -> why the write needs no identity.
OUTSIDE = {
    "data_access/arango/phase_sequence_repository.py::reorder_entries": "writes the order only",
    "data_access/arango/phase_sequence_repository.py::set_entry_overrides": "writes the edge from a species",
    "data_access/arango/catalogue_duplicate_repository.py::_remove": "writes a workflow template, reads the rest",
    "data_access/arango/planting_run_repository.py::start_with_plants": "writes a run and its plants",
    "data_access/arango/task_repository.py::_insert_in": "writes a task and its edges",
    "data_access/arango/task_repository.py::reorder_phases": "writes the order only",
    "data_access/arango/task_repository.py::delete_phase": "clears the identity with the phase it names",
}


def _functions(tree: ast.AST) -> list[ast.FunctionDef]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]


def _names_a_catalogue(function: ast.AST) -> bool:
    for node in ast.walk(function):
        if isinstance(node, ast.Attribute) and node.attr in CONSTANTS:
            return True
        if isinstance(node, ast.Constant) and node.value in NATURAL_KEYS:
            return True
    return False


def _writes_outside(function: ast.AST) -> bool:
    """A driver write or a writing AQL text that is not an argument of ``_write_row`` / ``write_catalogue_row``."""
    inside = {
        id(inner)
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and (getattr(node.func, "attr", None) or getattr(node.func, "id", None))
        in {"_write_row", "write_catalogue_row"}
        for inner in ast.walk(node)
    }
    for node in ast.walk(function):
        if id(node) in inside:
            continue
        if isinstance(node, ast.Call) and getattr(node.func, "attr", None) in DRIVER_WRITES:
            receiver = ast.unparse(node.func.value)  # type: ignore[attr-defined]
            if "coll" in receiver or any(name in receiver for name in CONSTANTS):
                return True
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and AQL_WRITE.search(node.value):
            return True
    return False


def _found() -> set[str]:
    found: set[str] = set()
    for path in sorted(APP.rglob("*.py")):
        relative = path.relative_to(APP).as_posix()
        # A migration states the shape of its own version; v0124 and later ones run after the ones before.
        if relative.startswith(("migrations/versions/", "migrations/migrate_")):
            continue
        for function in _functions(ast.parse(path.read_text(encoding="utf-8"))):
            if _names_a_catalogue(function) and _writes_outside(function):
                found.add(f"{relative}::{function.name}")
    return found


def test_every_write_of_a_catalogue_row_keeps_the_identity() -> None:
    assert _found() == set(OUTSIDE)


def test_the_generic_repository_writes_run_through_the_check() -> None:
    source = (APP / "data_access/arango/base_repository.py").read_text(encoding="utf-8")
    functions = {function.name: ast.unparse(function) for function in _functions(ast.parse(source))}
    for name in ("_insert_doc", "_update_doc", "_update_doc_fields"):
        assert "self._write_row(" in functions[name], name


def test_the_enum_of_the_admin_route_names_the_declared_catalogues() -> None:
    assert {member.value for member in SharedCatalogue} == set(NATURAL_KEYS)


def test_an_archive_carries_neither_field() -> None:
    """A garden's row has no identity, so one read from an archive could only take a shared name (tenant import)."""
    for collection in set(NATURAL_KEYS) & set(TenantExportEngine.exported_collections()):
        assert {IDENTITY_FIELD, SHIPPED_FIELD} <= set(TenantExportEngine.REDACTED_FIELDS[collection]), collection
