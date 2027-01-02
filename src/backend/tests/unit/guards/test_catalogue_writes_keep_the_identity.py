"""F-55: every write into a catalogue with a natural key goes through the one place that keeps the identity right.

``BaseArangoRepository._write_row`` checks the name, stores the identity and answers a lost race. A route, a seed
loader, the CSV import and a clone all end in a repository, so what this guard enumerates is the repositories' driver
calls and the AQL statements. A write that is not in ``_write_row`` is listed here with the reason it cannot change a
name or an owner.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel

import app
from app.common.enums import SharedCatalogue
from app.data_access.arango import collections as col
from app.data_access.arango.base_repository import BaseArangoRepository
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
    "data_access/arango/substrate_repository.py::mark_substrates_shipped": "writes the mark only",
    "data_access/arango/task_repository.py::_insert_in": "writes a task and its edges",
    "data_access/arango/task_repository.py::reorder_phases": "writes the order only",
    "data_access/arango/task_repository.py::delete_phase": "clears the identity with the phase it names",
}


#: Writers that get their collection from the caller -> why no shared row changes its name or its owner by them.
ANY_COLLECTION = {
    "data_access/arango/base_repository.py::_insert_rows": "refuses a catalogue, see the test below",
    "data_access/arango/base_repository.py::create_edge": "edges only",
    "data_access/arango/care_event_repository.py::write_domain_document": "the document of a care event and its edges",
    "data_access/arango/catalogue_duplicate_repository.py::_remove": "removes rows; updates a workflow template",
    "data_access/arango/erasure_executor.py::_anonymize": "replaces the reference to an account, never a name",
    "data_access/arango/erasure_executor.py::_pseudonymize": "audit collections only",
    "data_access/arango/guarded_update.py::update_if_unchanged": "called for the slots of the garden plan only",
    "data_access/arango/planting_run_repository.py::_insert_all": "a run, its plants and their edges",
    "data_access/arango/species_tree.py::clear_stamps": "rows below a species, no catalogue entries of their own",
    "data_access/arango/tenant_erasure_executor.py::_pseudonymize_batch": "replaces the reference to an account",
    "data_access/arango/tenant_export_store.py::insert_documents": (
        "tenant import: every document gets the garden's tenant_key or a parent of the garden, so it has no identity; "
        "test_an_archive_carries_neither_field keeps a stored one out"
    ),
    "data_access/arango/social_connection_repository.py::replace_secret": "the ciphertext of a linked account only",
    "data_access/arango/tenant_repository.py::_insert_in": "tenant, membership and invitation documents",
    "migrations/support/null_tenant_keys.py::normalise_null_tenant_keys": (
        "activities and workflow templates; null and empty mean the same owner"
    ),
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


def _texts(node: ast.AST) -> str:
    return " ".join(
        inner.value for inner in ast.walk(node) if isinstance(inner, ast.Constant) and isinstance(inner.value, str)
    )


def _takes_any_collection(function: ast.FunctionDef, module: ast.Module) -> bool:
    """A write whose collection is not written out where it happens: ``@@collection`` or ``db.collection(name)``."""
    queries = {
        target.id: _texts(node.value)
        for node in module.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assigned = {
        target.id: node.value
        for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    # ``self._collection_name`` is what the repository was built on: fixed, unless that is a catalogue.
    built_on_a_catalogue = any(
        isinstance(node, ast.Call)
        and ast.unparse(node.func) == "super().__init__"
        and any(isinstance(arg, ast.Attribute) and arg.attr in CONSTANTS for arg in node.args)
        for node in ast.walk(module)
    )

    def is_fixed(node: ast.expr) -> bool:
        """``col.TASKS``, ``TASKS``, ``"tasks"``."""
        name = node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")
        if name == "_collection_name":
            return not built_on_a_catalogue
        return isinstance(node, ast.Constant) or name.isupper()

    bound = [
        value
        for node in ast.walk(function)
        if isinstance(node, ast.Dict)
        for key, value in zip(node.keys, node.values, strict=True)
        if isinstance(key, ast.Constant) and str(key.value).startswith("@")
    ]
    named = " ".join(queries.get(node.id, "") for node in ast.walk(function) if isinstance(node, ast.Name))
    text = f"{_texts(function)} {named}"
    if "@@" in text and AQL_WRITE.search(text) and any(not is_fixed(value) for value in bound):
        return True
    for node in ast.walk(function):
        if not (isinstance(node, ast.Call) and getattr(node.func, "attr", None) in DRIVER_WRITES):
            continue
        receiver = node.func.value  # type: ignore[attr-defined]
        if isinstance(receiver, ast.Name):
            receiver = assigned.get(receiver.id, receiver)
        if (
            isinstance(receiver, ast.Call)
            and getattr(receiver.func, "attr", None) == "collection"
            and receiver.args
            and not is_fixed(receiver.args[0])
        ):
            return True
    return False


def _found(writes: Callable[[ast.FunctionDef, ast.Module], bool]) -> set[str]:
    found: set[str] = set()
    for path in sorted(APP.rglob("*.py")):
        relative = path.relative_to(APP).as_posix()
        # A migration states the shape of its own version; v0124 and later ones run after the ones before.
        if relative.startswith(("migrations/versions/", "migrations/migrate_")):
            continue
        module = ast.parse(path.read_text(encoding="utf-8"))
        for function in _functions(module):
            if writes(function, module):
                found.add(f"{relative}::{function.name}")
    return found


def test_every_write_of_a_catalogue_row_keeps_the_identity() -> None:
    assert _found(lambda function, _module: _names_a_catalogue(function) and _writes_outside(function)) == set(OUTSIDE)


def test_every_write_into_a_collection_named_elsewhere_says_why_it_is_safe() -> None:
    """The text of such a write names no catalogue, so the test above cannot see it."""
    assert _found(_takes_any_collection) == set(ANY_COLLECTION)


def test_the_generic_repository_writes_run_through_the_check() -> None:
    source = (APP / "data_access/arango/base_repository.py").read_text(encoding="utf-8")
    functions = {function.name: ast.unparse(function) for function in _functions(ast.parse(source))}
    for name in ("_insert_doc", "_update_doc", "_update_doc_fields"):
        assert "self._write_row(" in functions[name], name


@pytest.mark.parametrize("catalogue", sorted(NATURAL_KEYS))
def test_many_rows_at_once_are_never_a_catalogues(catalogue: str) -> None:
    db = MagicMock()
    with pytest.raises(ValueError, match="use create"):
        BaseArangoRepository(db, catalogue, BaseModel)._insert_rows(catalogue, [{"name": "Rose"}])
    db.collection.return_value.insert_many.assert_not_called()


def test_the_enum_of_the_admin_route_names_the_declared_catalogues() -> None:
    assert {member.value for member in SharedCatalogue} == set(NATURAL_KEYS)


def test_an_archive_carries_neither_field() -> None:
    """A garden's row has no identity, so one read from an archive could only take a shared name (tenant import)."""
    for collection in set(NATURAL_KEYS) & set(TenantExportEngine.exported_collections()):
        assert {IDENTITY_FIELD, SHIPPED_FIELD} <= set(TenantExportEngine.REDACTED_FIELDS[collection]), collection
