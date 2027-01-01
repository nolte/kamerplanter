"""REQ-055 PS-PI-015, F-39 acceptance-5 — no plant leaves the garden and leaves its profile behind.

Two sweeps over ``app/``. The first finds every function that writes ``plant_instances``: it takes the profile along in
the same transaction, or is named here with the reason why no plant leaves by it. The second finds every place that
sets ``removed_on``: each hands the plant to one of the writers of the first list, and none takes the date back - there
is no way for a removed plant to return, so nothing has to bring a profile back.

What the paths do is measured in ``tests/integration/test_plant_identity_lifecycle.py``.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

import app

APP = Path(app.__file__).parent

#: Taking the profile along.
_CARRIES = {"archive_profiles_of", "delete_profile_of", "_with_profile"}

_WRITE_CALLS = {
    "update",
    "replace",
    "insert",
    "delete",
    "insert_many",
    "update_many",
    "replace_many",
    "delete_many",
    "import_bulk",
    "update_match",
    "delete_match",
    "replace_match",
}
_WRITE_AQL = re.compile(r"\b(?:UPDATE|REPLACE|REMOVE|UPSERT)\b[^\n]*\b(?:WITH|IN|INSERT)\b")

#: The same with the collection written into the query, as ``{col.PLANT_INSTANCES}`` in an f-string or by its name:
#: from the keyword to the collection it writes, with no other statement in between.
_WRITE_AQL_NAMES_PLANTS = re.compile(
    r"\b(?:UPDATE|REPLACE|REMOVE|UPSERT|INSERT)\b(?:(?!\b(?:UPDATE|REPLACE|REMOVE|UPSERT|FOR)\b).)*?"
    r"\b(?:IN|INTO)\s+(?:PLANT_INSTANCES|plant_instances)\b",
    re.DOTALL,
)

#: Writers of ``plant_instances`` by which no plant leaves the garden.
NOBODY_LEAVES: dict[str, str] = {
    "data_access/arango/lifecycle_repository.py::_write_plant_phase": "the phase and its start",
    "data_access/arango/plant_instance_repository.py::increment_chill_days": "a counter",
    "data_access/arango/planting_reservation_repository.py::_insert_plants": "creates plants",
    "data_access/arango/planting_reservation_repository.py::mark_slot_sown": "writes the slot; reads the plants",
    "data_access/arango/planting_run_repository.py::detach_plant": "ends the edge to the run; the plant stays",
    "data_access/arango/planting_run_repository.py::start_with_plants": "creates the plants of a run",
    "data_access/arango/run_phase_undo_repository.py::undo": "the phase before; only plants that are in the garden",
    "data_access/repositories/propagation_repository.py::update_plant_fields": "the flags of a mother plant",
}

#: Every place that sets the date a plant left, and the writer it goes to.
LEAVES: dict[str, str] = {
    "domain/engines/phase_transition_engine.py::terminate": "write_fields (a plant that died, a harvest)",
    "domain/services/plant_instance_service.py::remove_plant": "write_fields",
    "domain/services/planting_run_service.py::batch_remove": "write_fields",
    "domain/services/planting_reservation_service.py::clear_bed": "ClearBedWrite, stored by clear_bed",
    "data_access/arango/planting_reservation_repository.py::clear_bed": "takes the profiles along itself",
}


def _functions(source: str) -> Iterator[tuple[str, ast.AST, dict[str, ast.expr]]]:
    tree = ast.parse(source)
    constants = {
        node.targets[0].id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    for scope in [tree, *(node for node in tree.body if isinstance(node, ast.ClassDef))]:
        for node in scope.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                yield node.name, node, constants


def _sources() -> dict[str, str]:
    return {
        str(path.relative_to(APP)): path.read_text(encoding="utf-8")
        for path in sorted(APP.rglob("*.py"))
        if "migrations" not in path.parts
    }


def _plant_writers(sources: dict[str, str]) -> dict[str, bool]:
    """``module::function`` of each writer, and whether it takes the profile along."""
    found: dict[str, bool] = {}
    for module, source in sources.items():
        if "PLANT_INSTANCES" not in source and "plant_instances" not in source:
            continue
        for name, function, constants in _functions(source):
            nodes = list(ast.walk(function))
            used = {n.id for n in nodes if isinstance(n, ast.Name)} & constants.keys()
            nodes += [n for constant in used for n in ast.walk(constants[constant])]
            called = {ast.unparse(n.func).rsplit(".", 1)[-1] for n in nodes if isinstance(n, ast.Call)}
            if called & _CARRIES:
                found[f"{module}::{name}"] = True
            elif _writes_plants(nodes, function, constants):
                found[f"{module}::{name}"] = False
    return found


def _names_plants(node: ast.AST) -> bool:
    return any(
        (isinstance(n, ast.Attribute) and n.attr == "PLANT_INSTANCES")
        or (isinstance(n, ast.Name) and n.id == "PLANT_INSTANCES")
        or (isinstance(n, ast.Constant) and n.value == "plant_instances")
        for n in ast.walk(node)
    )


def _text(node: ast.AST, constants: dict[str, ast.expr]) -> str:
    """A query as it is written, with the last name of each thing filled into it: ``{col.TASKS}`` -> ``TASKS``."""
    match node:
        case ast.Constant(value=str() as value):
            return value
        case ast.JoinedStr(values=parts):
            return "".join(_text(part, constants) for part in parts)
        case ast.FormattedValue(value=value):
            return _text(value, constants)
        case ast.Name(id=name) if name in constants:
            return _text(constants[name], constants)
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
        case ast.BinOp(left=left, right=right):
            return _text(left, constants) + _text(right, constants)
    return ""


def _writes_plants(nodes: list[ast.AST], function: ast.AST, constants: dict[str, ast.expr]) -> bool:
    handles = {
        node.targets[0].id
        for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Call)
        and ast.unparse(node.value.func).endswith("collection")
        and _names_plants(node.value)
    }
    for node in nodes:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _WRITE_CALLS:
            receiver = node.func.value
            if (isinstance(receiver, ast.Name) and receiver.id in handles) or (
                isinstance(receiver, ast.Call) and _names_plants(receiver)
            ):
                return True
        if isinstance(node, ast.Constant | ast.JoinedStr) and _WRITE_AQL_NAMES_PLANTS.search(_text(node, constants)):
            return True
        if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("execute"):
            text = "".join(
                str(n.value)
                for argument in node.args
                for part in (constants.get(argument.id, argument) if isinstance(argument, ast.Name) else argument,)
                for n in ast.walk(part)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
            )
            local = [
                str(n.value)
                for argument in node.args
                if isinstance(argument, ast.Name)
                for assigned in ast.walk(function)
                if isinstance(assigned, ast.Assign) and ast.unparse(assigned.targets[0]) == argument.id
                for n in ast.walk(assigned.value)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
            ]
            if _WRITE_AQL.search("\n".join([text, *local])) and (
                any(_names_plants(k.value) for k in node.keywords)
                or any(
                    _names_plants(a.value)
                    for a in ast.walk(function)
                    if isinstance(a, ast.Assign) and ast.unparse(a.targets[0]) == "bind_vars"
                )
            ):
                return True
    return False


def _given_by_keyword(call: ast.Call) -> list[ast.expr]:
    """``removed_on`` handed to a call. Any other class than a plant or an order to write only reads it."""
    name = ast.unparse(call.func).rsplit(".", 1)[-1]
    if name == "setattr" and len(call.args) == 3 and ast.unparse(call.args[1]) == "'removed_on'":
        return [call.args[2]]
    if (name == "cls" or name[:1].isupper()) and not name.endswith(("Write", "PlantInstance")):
        return []
    return [keyword.value for keyword in call.keywords if keyword.arg == "removed_on"]


def _date_setters(sources: dict[str, str]) -> dict[str, bool]:
    """``module::function`` that sets ``removed_on``, and whether it ever sets it to nothing."""
    found: dict[str, bool] = {}
    for module, source in sources.items():
        if "removed_on" not in source or not module.startswith(("domain/", "tasks/", "api/", "data_access/")):
            continue
        for name, function, _ in _functions(source):
            for node in ast.walk(function):
                values: list[ast.expr] = []
                if (
                    isinstance(node, ast.Assign)
                    and any(isinstance(t, ast.Attribute) and t.attr == "removed_on" for t in node.targets)
                    or isinstance(node, ast.Assign)
                    and any(
                        isinstance(t, ast.Subscript) and ast.unparse(t.slice) == "'removed_on'" for t in node.targets
                    )
                ):
                    values = [node.value]
                elif isinstance(node, ast.Dict):
                    values = [
                        value
                        for key, value in zip(node.keys, node.values, strict=True)
                        if isinstance(key, ast.Constant) and key.value == "removed_on"
                    ]
                elif isinstance(node, ast.Call):
                    values = _given_by_keyword(node)
                for value in values:
                    empties = isinstance(value, ast.Constant) and value.value is None
                    found[f"{module}::{name}"] = found.get(f"{module}::{name}", False) or empties
    return found


@pytest.fixture(scope="module")
def sources() -> dict[str, str]:
    return _sources()


def test_every_writer_of_plants_takes_the_profile_along_or_says_why_not(sources: dict[str, str]) -> None:
    writers = _plant_writers(sources)
    assert {name for name, carries in writers.items() if not carries} == NOBODY_LEAVES.keys()
    assert {name for name, carries in writers.items() if carries} == {
        # No writer of plants: the night after an older version deleted one without its profile.
        "data_access/arango/plant_identity_repository.py::_end_with_its_plant",
        "data_access/arango/plant_instance_repository.py::_update_doc",
        "data_access/arango/plant_instance_repository.py::_update_doc_fields",
        "data_access/arango/plant_instance_repository.py::_with_profile",
        "data_access/arango/plant_instance_repository.py::delete",
        "data_access/arango/planting_reservation_repository.py::clear_bed",
    }


def test_every_place_that_removes_a_plant_is_known_and_none_brings_one_back(sources: dict[str, str]) -> None:
    assert _date_setters(sources) == dict.fromkeys(LEAVES, False)


@pytest.mark.parametrize(
    "body",
    [
        "self._db.collection(col.PLANT_INSTANCES).update({})",
        "plants = txn.collection(col.PLANT_INSTANCES)\n    plants.delete('p')",
        "txn.aql.execute('FOR p IN @@p REMOVE p IN @@p', bind_vars={'@p': col.PLANT_INSTANCES})",
        "query = 'UPDATE @k WITH {} IN @@p'\n    db.aql.execute(query, bind_vars={'@p': 'plant_instances'})",
        "db.aql.execute(f'FOR p IN {col.PLANT_INSTANCES} UPDATE p WITH {{}} IN {col.PLANT_INSTANCES}')",
        "db.aql.execute(_QUERY)",
        "db.aql.execute(_LONGER)",
    ],
)
def test_the_sweep_sees_a_new_writer(body: str) -> None:
    constants = (
        '_QUERY = f"""FOR p IN @p\n  UPDATE p WITH {{\n    a: 1\n  }} IN {col.PLANT_INSTANCES}"""\n'
        "_LONGER = f'{_QUERY} RETURN NEW'\n"
    )
    source = f"{constants}def leave(self, txn, db):\n    {body}\n"
    assert _plant_writers({"new.py": source}) == {"new.py::leave": False}


def test_a_query_that_only_reads_the_plants_is_no_writer() -> None:
    source = "def read(db):\n    db.aql.execute(f'FOR p IN {col.PLANT_INSTANCES} UPDATE p WITH {{}} IN {col.TASKS}')\n"
    assert _plant_writers({"new.py": source}) == {}


def test_the_sweep_sees_a_new_removal_and_a_return() -> None:
    source = "def back(plant):\n    plant.removed_on = None\n"
    assert _date_setters({"domain/new.py": source}) == {"domain/new.py::back": True}


@pytest.mark.parametrize(
    "body",
    [
        "repo.update_fields(k, {'removed_on': day})",
        "repo.update_fields(k, dict(removed_on=day))",
        "setattr(repo.get(k), 'removed_on', day)",
        "repo.update_fields(k, removed_on=day)",
        "repo.update(plant.model_copy(update=dict(plant, removed_on=day)))",
        "fields = {'phase': 1}\n    fields['removed_on'] = day\n    repo.update_fields(k, fields)",
    ],
)
def test_the_sweep_sees_a_removal_by_field_name(body: str) -> None:
    source = f"def leave(repo, k):\n    {body}\n"
    assert _date_setters({"domain/new.py": source}) == {"domain/new.py::leave": False}
    assert _date_setters({"domain/new.py": source.replace("day", "None")}) == {"domain/new.py::leave": True}
