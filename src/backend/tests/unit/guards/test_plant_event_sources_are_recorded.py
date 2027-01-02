"""REQ-055 PS-EVT-015, F-25 acceptance-4 — no write to a source of the plant event index goes past the recorder.

The shared write methods report every write (``BaseArangoRepository``, ``TransactionCollection``); what they report is
pinned by ``tests/integration/test_plant_event_sources.py``. What can still go past them is a statement of its own: AQL
that writes, or the driver's collection used directly. This guard finds each one that writes a source collection and
demands that it reports the write itself (:data:`REPORTS`) or is named here with the reason why nothing happened to a
plant (:data:`NO_EVENT`).

What it cannot see: a collection that only the caller knows (``@@collection`` from a parameter). Those writers are
listed in :data:`ANY_COLLECTION`, so that a new one is a decision, too.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import app
from app.common.source_changes import SOURCE_COLLECTIONS
from app.data_access.arango import collections as col

APP = Path(app.__file__).parent
ANY = "<any collection>"

#: Calls that hand the write to the recorder.
REPORTS = {"_report_change", "report_change", "_report_history", "_report_removed"}

#: module::function -> why this write to a source is no event and no edit of one.
NO_EVENT: dict[str, str] = {
    "data_access/arango/attachment_repository.py::update_quality_assessment": (
        "a machine's verdict on the image, not on the plant"
    ),
    "data_access/arango/attachment_repository.py::mark_renditions_failed": "state of the preview images",
    "data_access/arango/attachment_repository.py::anonymize_user_metadata": (
        "account erasure; the events have their own rule"
    ),
    "data_access/arango/attachment_repository.py::stamp_client_event": (
        "marks the upload as seen, for a repeated request"
    ),
    "data_access/arango/care_event_repository.py::redact": "the product name in a feeding, which no event carries",
    "data_access/arango/garden_plan_repository.py::_bind_underlay_attachment": (
        "a site plan's picture, never in a plant's gallery"
    ),
    "data_access/arango/location_photo_repository.py::_has_attachment": (
        "touches a bed's photo against a concurrent delete"
    ),
    "data_access/arango/pest_detection_repository.py::add_feedback": (
        "what the user thinks of the finding; the finding stays"
    ),
    "data_access/arango/plant_diagnosis_repository.py::mark_confirmed": "links the inspection, which has its own event",
    "data_access/arango/plant_diary_repository.py::update_fields_checked": "state of the AI analysis, not the entry",
    "data_access/arango/plant_instance_repository.py::increment_chill_days": "a daily counter of the weather job",
    "data_access/repositories/propagation_repository.py::update_plant_fields": (
        "flags of the mother plant; no event reads them"
    ),
}

#: Writers whose collection is a parameter -> who reports, or why nothing is reported.
ANY_COLLECTION: dict[str, str] = {
    "data_access/arango/catalogue_duplicate_repository.py::_remove": (
        "removes shared lifecycles, growth phases with profiles, and sequence entries; no record of a plant"
    ),
    "data_access/arango/base_repository.py::_insert_rows": "edges; documents through create_many, which reports each",
    "data_access/arango/base_repository.py::create_edge": "edges only",
    "data_access/arango/base_repository.py::delete_edges": "edges only",
    "data_access/arango/care_event_repository.py::withdraw_domain_document": (
        "its AQL removes edges; the document goes through the transaction, which reports it"
    ),
    "data_access/arango/erasure_executor.py::_run_step": "account erasure; the steps before a source name its events",
    "data_access/arango/erasure_executor.py::_anonymize": "account erasure; plant_events has its own rule",
    "data_access/arango/erasure_executor.py::_pseudonymize": "audit collections only",
    "data_access/arango/graph_edges.py::remove_edges": "edges only",
    "data_access/arango/guarded_update.py::update_if_unchanged": "called for the slots of the garden plan only",
    "data_access/arango/ha_publish_repository.py::upsert": "the publish switches of Home Assistant",
    "data_access/arango/legal_retention_repository.py::_purge_batch": (
        "rows of a tenant that is gone, and its events with it"
    ),
    "data_access/arango/morning_claim_repository.py::claim": "the claim of the morning run",
    "data_access/arango/morning_claim_repository.py::release": "the claim of the morning run",
    "data_access/arango/morning_claim_repository.py::finish": "the claim of the morning run",
    "data_access/arango/own_species_deletion.py::delete_own_species": "a species and what hangs on it; no source",
    "data_access/arango/social_connection_repository.py::replace_secret": "the secrets of linked accounts; no source",
    "data_access/arango/species_tree.py::clear_stamps": "rows below a species; no source",
    "data_access/arango/site_repository.py::_remove_rows": "locations, slots and what hangs on them; no source",
    "data_access/arango/system_settings_repository.py::upsert": "the settings of the installation",
    "data_access/arango/system_settings_repository.py::delete_settings": "the settings of the installation",
    "data_access/arango/tenant_erasure_executor.py::_delete_batch": "tenant erasure; plant_events is one of its rows",
    "data_access/arango/tenant_erasure_executor.py::_remove_tenant_document": "the tenant itself, last of the erasure",
    "data_access/arango/tenant_erasure_executor.py::_pseudonymize_batch": (
        "tenant erasure; the events are deleted before"
    ),
    "data_access/arango/tenant_export_store.py::insert_documents": (
        "tenant import: the archive leaves the derived index out and nothing happened today; F-26 derives the events"
    ),
    "data_access/arango/tenant_export_store.py::remove_documents": "rollback of a failed import, which made no event",
    "data_access/arango/tenant_export_store.py::remove_tenant_shell": (
        "rollback of a failed import, which made no event"
    ),
    "data_access/arango/tenant_repository.py::_insert_in": "tenant, membership and invitation documents",
}

_VERB = re.compile(r"\b(?:UPDATE|INSERT|REMOVE|REPLACE|UPSERT)\b")
_TARGET = re.compile(r"\b(?:IN|INTO)\s+(@@\w+|\w+)")
_RAW_WRITES = {
    "insert", "insert_many", "update", "update_many", "update_match", "replace", "replace_many", "replace_match",
    "delete", "delete_many", "delete_match", "import_bulk", "truncate",
}  # fmt: skip


@dataclass
class _Function:
    name: str
    node: ast.FunctionDef | ast.AsyncFunctionDef
    #: The collection the class was built on.
    own: str | None
    constants: dict[str, ast.expr] = field(default_factory=dict)
    #: ``self.<name>`` -> what the class assigned to it.
    attributes: dict[str, list[ast.expr]] = field(default_factory=dict)

    def values_of(self, node: ast.AST) -> list[ast.expr]:
        """What the function put into a local variable, or its class into ``self.<name>``, before using it."""
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
            return self.attributes.get(node.attr, [])
        if not isinstance(node, ast.Name):
            return []
        values: list[ast.expr] = []
        for part in ast.walk(self.node):
            if isinstance(part, ast.Assign):
                targets, value = part.targets, part.value
            elif isinstance(part, ast.AnnAssign | ast.NamedExpr):
                targets, value = [part.target], part.value
            elif isinstance(part, ast.For | ast.comprehension):
                targets, value = [part.target], part.iter
            else:
                continue
            if value is None or not any(isinstance(t, ast.Name) and t.id == node.id for t in targets):
                continue
            over = isinstance(part, ast.For | ast.comprehension) and isinstance(value, ast.Tuple | ast.List | ast.Set)
            values += value.elts if over else [value]
        return values

    def nodes(self) -> Iterator[ast.AST]:
        """The body and every module constant it uses, without the docstrings."""
        queue: list[ast.AST] = list(self.node.body)
        followed: set[str] = set()
        while queue:
            part = queue.pop()
            if isinstance(part, ast.Expr) and isinstance(part.value, ast.Constant):
                continue
            yield part
            for node in ast.walk(part):
                if isinstance(node, ast.Name) and node.id in self.constants and node.id not in followed:
                    followed.add(node.id)
                    queue.append(self.constants[node.id])


def _collection_of(node: ast.AST | None, function: _Function | None) -> str | None:
    """The collection an expression names: ``col.X``, an imported ``X``, a literal, or the class's own."""
    if isinstance(node, ast.Attribute) and node.attr == "_collection_name":
        return (function and function.own) or ANY
    name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None
    if name is not None and isinstance(value := getattr(col, name, None), str):
        return value
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _statement(node: ast.AST, function: _Function) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value)
            if isinstance(part, ast.Constant)
            else (_collection_of(getattr(part, "value", None), function) or "_unknown_")
            for part in node.values
        )
    return None


def _written(function: _Function) -> set[str]:
    """The collections ``function`` writes by a statement of its own or through the bare driver."""
    parts = [node for part in function.nodes() for node in ast.walk(part)]
    bound: dict[str, set[str]] = {}
    for node in parts:
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values, strict=True):
                if isinstance(key, ast.Constant) and str(key.value).startswith("@"):
                    bound.setdefault(f"@{key.value}", set()).add(_collection_of(value, function) or ANY)
    written: set[str] = set()
    for node in parts:
        if (statement := _statement(node, function)) is not None and " " in statement.strip():
            for match in _VERB.finditer(statement):
                following = _VERB.search(statement, match.end())
                segment = statement[match.end() : following.start() if following else None]
                for target in _TARGET.findall(segment):
                    written |= bound.get(target, {function.own or ANY}) if target.startswith("@@") else {target}
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _RAW_WRITES:
            written |= _bare_collections(node.func.value, function)
    return written


def _reporting_handles(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """The names of a :class:`StreamTransaction`, whose ``collection()`` is the reporting ``TransactionCollection``."""
    arguments = (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
    named = {a.arg for a in arguments if a.annotation is not None and "StreamTransaction" in ast.unparse(a.annotation)}
    opened = {
        item.optional_vars.id
        for block in ast.walk(node)
        if isinstance(block, ast.With)
        for item in block.items
        if isinstance(item.optional_vars, ast.Name) and "stream_transaction" in ast.unparse(item.context_expr)
    }
    return named | opened


def _bare_collections(receiver: ast.AST, function: _Function, depth: int = 0) -> set[str]:
    """The collections behind the receiver of a write: the driver's handle, also one kept in a variable first."""
    if isinstance(receiver, ast.Attribute) and receiver.attr == "collection":  # ``self.collection`` of the base
        return {function.own or ANY}
    if not (
        isinstance(receiver, ast.Call)
        and isinstance(receiver.func, ast.Attribute)
        and receiver.func.attr == "collection"
        and receiver.args
    ):
        if depth > 3:
            return set()
        return {
            name for value in function.values_of(receiver) for name in _bare_collections(value, function, depth + 1)
        }
    handle = receiver.func.value
    if isinstance(handle, ast.Name) and handle.id in _reporting_handles(function.node):
        return set()
    named = receiver.args[0]
    if (collection := _collection_of(named, function)) is not None:
        return {collection}
    return {_collection_of(value, function) or ANY for value in function.values_of(named)} or {ANY}


def _functions(tree: ast.Module) -> Iterator[_Function]:
    constants: dict[str, ast.expr] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            constants[node.targets[0].id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            constants[node.target.id] = node.value
    for scope in [tree, *(node for node in tree.body if isinstance(node, ast.ClassDef))]:
        own = _own_collection(scope) if isinstance(scope, ast.ClassDef) else None
        attributes: dict[str, list[ast.expr]] = {}
        for node in ast.walk(scope) if isinstance(scope, ast.ClassDef) else ():
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Attribute):
                attributes.setdefault(node.targets[0].attr, []).append(node.value)
        for node in scope.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                yield _Function(node.name, node, own, constants, attributes)


def _own_collection(scope: ast.ClassDef) -> str | None:
    """What the class hands ``super().__init__`` (or keeps as ``_collection_name``)."""
    for node in ast.walk(scope):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "super().__init__" and len(node.args) > 1:
            return _collection_of(node.args[1], None)
    return None


def _reports(function: _Function) -> bool:
    return any(
        isinstance(node, ast.Call) and ast.unparse(node.func).rsplit(".", 1)[-1] in REPORTS
        for node in ast.walk(function.node)
    )


def _writers(files: dict[str, str]) -> dict[str, tuple[set[str], bool]]:
    found: dict[str, tuple[set[str], bool]] = {}
    for module, source in files.items():
        for function in _functions(ast.parse(source)):
            if written := _written(function) & (SOURCE_COLLECTIONS | {ANY, col.PLANT_EVENTS}):
                found[f"{module}::{function.name}"] = (written, _reports(function))
    return found


@pytest.fixture(scope="module")
def writers() -> dict[str, tuple[set[str], bool]]:
    files = {
        str(path.relative_to(APP)): path.read_text(encoding="utf-8")
        for path in sorted(APP.rglob("*.py"))
        if "migrations" not in path.parts
    }
    return _writers(files)


def test_every_writer_of_a_source_reports_or_says_why_not(writers) -> None:
    silent = {name for name, (written, reports) in writers.items() if written & SOURCE_COLLECTIONS and not reports}
    assert silent == NO_EVENT.keys()


def test_every_writer_of_a_collection_it_is_handed_is_named(writers) -> None:
    unknown = {name for name, (written, reports) in writers.items() if ANY in written and not reports}
    assert unknown == ANY_COLLECTION.keys()


def test_the_recorder_is_the_only_writer_of_the_index(writers) -> None:
    index = {name for name, (written, _) in writers.items() if col.PLANT_EVENTS in written}
    assert {name.split("::")[0] for name in index} == {
        "data_access/arango/plant_event_repository.py",
        "data_access/arango/plant_instance_repository.py",  # a deleted plant takes its events with it
        "data_access/arango/person_text_repository.py",  # marks the texts that name somebody who leaves
        "data_access/arango/plant_identity_lifecycle.py",  # a deleted profile takes back what was released for it
    }


_NEW_WRITERS = """
class ArangoHarvestRepository(BaseArangoRepository):
    def __init__(self, db):
        super().__init__(db, col.HARVEST_BATCHES)
        self._events = db.collection(col.CARE_EVENTS)

    def by_statement(self, key):
        self._db.aql.execute("FOR d IN harvest_batches UPDATE d WITH {a: 1} IN harvest_batches")

    def by_bound_name(self, key):
        self._db.aql.execute(_CLOSE, bind_vars={"@batches": self._collection_name})

    def by_driver(self, key):
        self._db.collection(col.CARE_EVENTS).delete(key)

    def by_variable(self, key):
        batches = self._db.collection(col.HARVEST_BATCHES)
        batches.delete(key)

    def by_variable_name(self, key):
        name = col.HARVEST_BATCHES
        self._db.collection(name).delete(key)

    def by_attribute(self, key):
        self._events.delete(key)

    def by_loop(self, key):
        for name in (col.HARVEST_BATCHES, col.CARE_EVENTS):
            self._db.collection(name).delete(key)

    def by_variable_of_the_transaction(self, key):
        with stream_transaction(self._db, write=[col.CARE_EVENTS]) as txn:
            events = txn.collection(col.CARE_EVENTS)
            events.delete(key)

    def reading(self, key):
        return self._db.aql.execute("FOR d IN harvest_batches SORT d.a RETURN d")

    def through_the_transaction(self, key):
        with stream_transaction(self._db, write=[col.CARE_EVENTS]) as txn:
            txn.collection(col.CARE_EVENTS).delete(key)

    def by_statement_reported(self, key):
        self._db.aql.execute(_CLOSE, bind_vars={"@batches": self._collection_name})
        self._report_change(SourceAction.EDITED, key)


_CLOSE = "FOR d IN @@batches REMOVE d IN @@batches"
"""


def test_the_guard_sees_a_new_writer_and_only_a_writer() -> None:
    found = {name.split("::")[1]: reports for name, (_, reports) in _writers({"new.py": _NEW_WRITERS}).items()}
    assert found == {
        "by_statement": False,
        "by_bound_name": False,
        "by_driver": False,
        "by_variable": False,
        "by_variable_name": False,
        "by_attribute": False,
        "by_loop": False,
        "by_statement_reported": True,
    }
