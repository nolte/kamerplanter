"""Which reads of tenant data by key build the model before the tenant was compared (#3496).

The model refuses a broken document before anyone can compare its ``tenant_key``. A service that
reads first and compares second therefore answers a **broken** document of another garden with a 500
or with an error that names its fields, where a missing one is a 404: the answer says the key exists.
``require_owned_document`` / ``read_if_owned`` / ``owned_or_conflict`` ask the stored document first.

This module derives the reads from the code. Nothing here is a list of services.

**A keyed read** is a function that hands out one model of a tenant-owned collection and takes a key
but no tenant: a method of a repository, of its interface or of a ``Protocol`` that stands for it,
and - followed to a fixed point - every function that forwards such a read without having a tenant to
compare (``def _load(self, key): return self._repo.get_by_key(key)``). A function that reads
unscoped only when it was given no tenant (``if not tenant_key: return repo.get_or_raise(key)``) is
one for the callers that give it none. Which models are tenant-owned
comes from the same derivation as ``test_tenant_scoped_reads_are_derived.py``: the model declares
``tenant_key``, or its parent does.

**A use** is any mention of a keyed read, called or not (``read = self._repo.get_by_key``,
``map(repo.get_by_key, keys)``, ``to_thread(repo.get, key)``), and a model built from a stored
document by hand (``Task(**doc)``, ``Task.model_validate(doc)``, ``self._wrap(doc)``).

**A use is a finding** when it is not handed to one of the three helpers and

* ``late``    - the tenant of what it returned is compared afterwards, here or in a function it is
  handed to; or
* ``never``   - its key comes from the caller and nothing established before that this key is the
  tenant's own; or
* ``no-tenant`` - the same, in a request handler (or a function nothing calls) that has no tenant.

**Where a key comes from.** A key read off a document the function already holds is that document's
word, not the caller's: ``plant.site_key`` after ``plant`` was resolved. A parameter is the caller's
as soon as one call site outside the worker passes something the caller said; a request body
(``Model(**body.model_dump())``) is the caller's in every field. Celery tasks answer no request:
neither their own reads nor the keys they pass count, and neither does a route behind
``require_platform_admin``, who may list every garden's documents.

**What it cannot see:** a key read off a document that is held but was not judged yet (a template whose
plan names the garden), a receiver nothing types whose method is not named like a keyed read, a call
through ``getattr`` or a registry, and a comparison written in AQL over a document that was wrapped before.
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from tests.unit.api._write_call_graph import CallGraph, FunctionNode

#: The one way to read a document that may be another tenant's, and the two catalogue reads built on it that take
#: the read as an argument (their own bodies are judged like any other function).
HELPERS = frozenset(
    {"require_owned_document", "read_if_owned", "owned_or_conflict", "readable_species", "readable_cultivar"}
)
_HELPER_HOMES = ("app.common.stored_documents", "app.common.tenant_guard")

_DATA = "app.data_access"
_INTERFACES = "app.domain.interfaces"
#: No request waits for their answer.
_WORKERS = ("app.tasks", "app.migrations")

#: How a keyed read is spelled where nothing types the receiver.
_KEYED_NAME = re.compile(r"get(?:_\w+)?_(?:by_key|or_raise)")
#: Who passed this gate may list every garden's documents; an answer tells them nothing about a key.
_PLATFORM_GATE = "require_platform_admin"
_TENANT_NAME = re.compile(r"(?:^|_)tenant_key$")
_BASE_REPOSITORY = "BaseArangoRepository"
#: Builtins and container methods that hand on what they were given.
_BUILTINS = frozenset(
    {"str", "list", "set", "dict", "tuple", "sorted", "iter", "next", "enumerate", "zip", "frozenset"}
)


@dataclass(frozen=True)
class Finding:
    function: str
    lineno: int
    read: str
    model: str
    kind: str

    @property
    def site(self) -> str:
        """What an exception names: no line number, an unrelated edit must not move it."""
        return f"{self.function.removeprefix('app.')} -> {self.read}"

    def __str__(self) -> str:
        return f"{self.site} [{self.model}, {self.kind}] line {self.lineno}"


class _Graph(CallGraph):
    """The typed call graph, keeping the ``def`` of every function."""

    def __init__(self) -> None:
        super().__init__()
        self.nodes: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        self.modules: list[tuple[str, ast.Module]] = []

    def _parse_module(self, module: str, tree: ast.Module) -> None:
        self.modules.append((module, tree))
        super()._parse_module(module, tree)

    def _scan_function(self, node, fn, docstrings, query_write_globals) -> None:  # type: ignore[no-untyped-def]
        super()._scan_function(node, fn, docstrings, query_write_globals)
        self.nodes[fn.id] = node


def _single_model(annotation: ast.expr | None) -> str | None:
    """``Plant`` for ``Plant``, ``Plant | None``, ``Optional[Plant]``, ``tuple[Plant, str]`` and strings; not a list."""
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        annotation = ast.parse(annotation.value, mode="eval").body
    if isinstance(annotation, ast.Subscript) and ast.unparse(annotation.value).split(".")[-1] == "Optional":
        annotation = annotation.slice
    if isinstance(annotation, ast.Subscript) and ast.unparse(annotation.value).split(".")[-1].lower() == "tuple":
        parts = annotation.slice.elts if isinstance(annotation.slice, ast.Tuple) else []
        several = any(isinstance(part, ast.Constant) and part.value is Ellipsis for part in parts)
        return _single_model(parts[0]) if parts and not several else None
    if isinstance(annotation, ast.BinOp):
        sides = [annotation.left, annotation.right]
        models = [s for s in sides if not (isinstance(s, ast.Constant) and s.value is None)]
        return _single_model(models[0]) if len(models) == 1 else None
    if isinstance(annotation, ast.Name | ast.Attribute):
        return ast.unparse(annotation).split(".")[-1]
    return None


def _parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    return [a for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs] if a.arg not in ("self", "cls")]


def _callee(call: ast.Call) -> str:
    return (
        call.func.attr
        if isinstance(call.func, ast.Attribute)
        else call.func.id
        if isinstance(call.func, ast.Name)
        else ""
    )


def _names(expression: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(expression) if isinstance(n, ast.Name)}


def _is_tenant(expression: ast.AST) -> bool:
    """``tenant_key``, ``ctx.tenant_key``, ``ctx``: the tenant a function was given or read."""
    if isinstance(expression, ast.Name):
        return bool(_TENANT_NAME.search(expression.id)) or expression.id in ("ctx", "context")
    return isinstance(expression, ast.Attribute) and bool(_TENANT_NAME.search(expression.attr))


def _owners_named_in(expression: ast.AST) -> set[str]:
    """``plant`` in ``plant.tenant_key`` and in ``getattr(plant, "tenant_key", "")``."""
    owners = set()
    for child in ast.walk(expression):
        if isinstance(child, ast.Attribute) and child.attr == "tenant_key" and isinstance(child.value, ast.Name):
            owners.add(child.value.id)
        elif isinstance(child, ast.Call) and _callee(child) == "getattr" and len(child.args) > 1:
            field = child.args[1]
            if isinstance(field, ast.Constant) and field.value == "tenant_key" and isinstance(child.args[0], ast.Name):
                owners.add(child.args[0].id)
    return owners


def _is_one_document(expression: ast.expr) -> bool:
    """``doc``, ``rows[0]``, ``self._from_doc(doc)``, ``{k: v for k, v in doc.items() if …}``, ``{**doc}``.

    Not ``{**stored.model_dump(), **changes}`` (a record that was read before) nor one whose ``tenant_key`` is given.
    """
    if isinstance(expression, ast.DictComp):
        source = expression.generators[0].iter
        return isinstance(source, ast.Call) and _callee(source) == "items" and not source.args
    if isinstance(expression, ast.Dict):
        given = {k.value for k in expression.keys if isinstance(k, ast.Constant)}
        spread = [v for k, v in zip(expression.keys, expression.values, strict=True) if k is None]
        return (
            len(spread) == 1
            and _is_one_document(spread[0])
            and "tenant_key" not in given
            and not any(isinstance(n, ast.Call) and "dump" in _callee(n) for n in ast.walk(spread[0]))
        )
    return isinstance(expression, ast.Name | ast.Attribute | ast.Subscript | ast.Call)


def _says_no_tenant(test: ast.expr) -> bool | None:
    """``True`` for ``not tenant_key`` / ``tenant_key is None``, ``False`` for their opposites, else ``None``."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not) and _is_tenant(test.operand):
        return True
    if isinstance(test, ast.Compare) and _is_tenant(test.left) and ast.unparse(test.comparators[0]) == "None":
        return isinstance(test.ops[0], ast.Is)
    return False if _is_tenant(test) else None


class KeyedReads:
    """The analysis over one source tree. ``models`` are the names of the tenant-owned models."""

    def __init__(self, root: Path, models: set[str]) -> None:
        self.models = models
        self.graph = _Graph()
        self.graph.parse_tree(root)
        self.graph.link()
        #: ``str`` and its aliases (``type PlantID = str``)
        self._key_types = {"str"} | {
            node.name.id
            for tree in self.graph._trees
            for node in ast.walk(tree)
            if isinstance(node, ast.TypeAlias) and ast.unparse(node.value) == "str"
        }
        self._writers = self.graph.writers()
        self._bound = self._bindings()
        self._returns = {f.id: _single_model(f._return_annotation) for f in self.graph.functions}
        #: keyed read -> the model it hands out (``""``: whatever the repository it is called on is bound to)
        self.reads: dict[str, str] = self._seeds()
        self._keyed_names = {self.graph.by_id[i].name for i in self.reads} | {"get_by_key", "get_or_raise"}
        self._unscoped_names: set[str] = set()
        self._build_sites()
        self._routers = self._find_routers()
        self._find_checkers()
        self._find_comparers()
        self._find_given()
        self._forward()

    # ── what is read ──────────────────────────────────────────────────────

    def _bindings(self) -> dict[tuple[str, str], str]:
        """``(class, attribute)`` (``""``: the class itself) -> the model a base repository is bound to there."""
        bound: dict[tuple[str, str], str] = {}

        def model_of(expression: ast.AST) -> str | None:
            for node in ast.walk(expression):
                if isinstance(node, ast.Subscript) and ast.unparse(node.value).split(".")[-1] == _BASE_REPOSITORY:
                    return ast.unparse(node.slice)
            return None

        for tree in self.graph._trees:
            for klass in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
                for base in klass.bases:
                    if (model := model_of(base)) is not None:
                        bound[(klass.name, "")] = model
                for node in ast.walk(klass):
                    target = node.target if isinstance(node, ast.AnnAssign) else None
                    source: ast.expr | None = None
                    if isinstance(node, ast.Assign):
                        target, source = node.targets[0], node.value
                    elif isinstance(node, ast.AnnAssign):
                        source = node.annotation
                    if source is None:
                        continue
                    if isinstance(target, ast.Name) and target.id == "_model_cls" and isinstance(node, ast.Assign):
                        bound[(klass.name, "")] = ast.unparse(source)
                    elif isinstance(target, ast.Attribute) and (model := model_of(source)) is not None:
                        bound[(klass.name, target.attr)] = model
        return bound

    def _is_store(self, fn: FunctionNode) -> bool:
        if fn.module.startswith((_DATA, _INTERFACES)):
            return fn.owner is not None
        return fn.owner is not None and any("Protocol" in k.bases for k in self.graph.classes.get(fn.owner, ()))

    def _seeds(self) -> dict[str, str]:
        seeds: dict[str, str] = {}
        for fn in self.graph.functions:
            model = self._returns[fn.id]
            if not self._is_store(fn) or fn.name.startswith("_"):
                continue
            generic = fn.owner == _BASE_REPOSITORY and fn.name in ("get_by_key", "get_or_raise", "find_one_by_field")
            if model not in self.models and not generic:
                continue
            if self._implementation_writes(fn) or self._has_tenant(fn) or not self._key_parameters(fn):
                continue
            seeds[fn.id] = "" if generic else str(model)
        return seeds

    def _implementation_writes(self, fn: FunctionNode) -> bool:
        owner = fn.owner or ""
        related = {m.id for k in self.graph._related_classes(owner) for m in k.methods.get(fn.name, ())}
        return bool((related | {fn.id}) & self._writers) or fn.name.startswith(("create", "update", "insert", "upsert"))

    def _key_parameters(self, fn: FunctionNode) -> set[str]:
        """``key``, ``plant_key: PlantID | None``: never a list, a mapping or a date."""
        allowed = self._key_types | {"Optional"}
        return {
            a.arg
            for a in _parameters(self.graph.nodes[fn.id])
            if not _TENANT_NAME.search(a.arg)
            and (a.annotation is None or (names := _names(a.annotation)) and names <= allowed)
        }

    def _has_tenant(self, fn: FunctionNode) -> bool:
        node = self.graph.nodes[fn.id]
        for arg in _parameters(node):
            annotation = ast.unparse(arg.annotation) if arg.annotation is not None else ""
            if _TENANT_NAME.search(arg.arg) or annotation.endswith("TenantContext"):
                return True
        return False

    # ── where it is read ──────────────────────────────────────────────────

    def _build_sites(self) -> None:
        self._parents: dict[int, ast.AST] = {}
        self._resolved: dict[int, list[FunctionNode]] = {}
        self._inside_helper: dict[str, set[int]] = {}
        self._attributes: dict[str, list[ast.Attribute | ast.Name]] = {}
        self._bindings_of: dict[str, dict[str, list[ast.expr]]] = {}
        self._calls: dict[str, list[tuple[ast.Call, list[FunctionNode]]]] = {}
        self._callers: dict[str, list[tuple[FunctionNode, ast.Call]]] = defaultdict(list)
        self._comparisons: dict[str, list[ast.Compare]] = defaultdict(list)
        for fn in self.graph.functions:
            node = self.graph.nodes[fn.id]
            inside: set[int] = set()
            mentions: list[ast.Attribute | ast.Name] = []
            for child in ast.walk(node):
                for grandchild in ast.iter_child_nodes(child):
                    self._parents[id(grandchild)] = child
                if isinstance(child, ast.Call) and _callee(child) in HELPERS:
                    inside |= {id(n) for a in [*child.args, *(k.value for k in child.keywords)] for n in ast.walk(a)}
                if isinstance(child, ast.Compare):
                    self._comparisons[fn.id].append(child)
                if isinstance(child, ast.Attribute | ast.Name) and isinstance(child.ctx, ast.Load):
                    mentions.append(child)
            self._inside_helper[fn.id] = inside
            self._attributes[fn.id] = mentions
            self._bindings_of[fn.id] = self._local_bindings(node)
            calls = [(c, self.graph._call_targets(c, fn)) for c in fn._call_nodes]
            self._calls[fn.id] = calls
            for call, targets in calls:
                for target in targets:
                    self._callers[target.id].append((fn, call))

    @staticmethod
    def _local_bindings(node: ast.AST) -> dict[str, list[ast.expr]]:
        bindings: dict[str, list[ast.expr]] = defaultdict(list)

        def bind(target: ast.AST, value: ast.expr) -> None:
            for name in ast.walk(target):
                if isinstance(name, ast.Name):
                    bindings[name.id].append(value)

        for child in ast.walk(node):
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    bind(target, child.value)
            elif isinstance(child, ast.AnnAssign | ast.NamedExpr) and child.value is not None:
                bind(child.target, child.value)
            elif isinstance(child, ast.For | ast.AsyncFor | ast.comprehension):
                bind(child.target, child.iter)
            elif isinstance(child, ast.withitem) and child.optional_vars is not None:
                bind(child.optional_vars, child.context_expr)
        return bindings

    def _model_read_at(self, mention: ast.Attribute | ast.Name, fn: FunctionNode) -> tuple[str, str] | None:
        """``(read, model)`` when *mention* names a keyed read."""
        if (mention.attr if isinstance(mention, ast.Attribute) else mention.id) not in self._keyed_names:
            return None
        targets = [t for t in self._targets_of(mention, fn) if t.id in self.reads]
        if any(self.reads[t.id] == "" for t in targets):
            # A base repository's own read: what it hands out is what the receiver is bound to, never what a
            # sibling repository that overrides the method declares.
            bound = self._bound_model(mention, fn)
            if bound is not None:
                return (targets[0].name, bound) if bound in self.models else None
        for target in targets:
            if self.reads[target.id]:
                return target.name, self.reads[target.id]
        if (
            isinstance(mention, ast.Attribute)
            and mention.attr in self._keyed_names
            and _KEYED_NAME.fullmatch(mention.attr)
            and not set(self.graph._types_of(mention.value, fn)) - {"Any", "object"}
            and not (isinstance(mention.value, ast.Call) and _callee(mention.value) == "super")
        ):
            return mention.attr, "?"
        return None

    def _targets_of(self, mention: ast.expr, fn: FunctionNode) -> list[FunctionNode]:
        if id(mention) not in self._resolved:
            self._resolved[id(mention)] = self.graph._callable_targets(mention, fn)
        return self._resolved[id(mention)]

    def _bound_model(self, mention: ast.expr, fn: FunctionNode) -> str | None:
        if not isinstance(mention, ast.Attribute):
            return None
        receiver = mention.value
        if isinstance(receiver, ast.Call) and _callee(receiver) == "super":
            return self._bound.get((fn.owner or "", ""))
        if (
            isinstance(receiver, ast.Attribute)
            and isinstance(receiver.value, ast.Name)
            and receiver.value.id == "self"
            and (model := self._bound.get((fn.owner or "", receiver.attr))) is not None
        ):
            return model
        for name in self.graph._types_of(receiver, fn):
            related = [*self.graph._ancestors(name), *self.graph._implementors(name)]
            for klass in [name, *(k.name for k in related)]:
                if (model := self._bound.get((klass, ""))) is not None:
                    return model
        return None

    def _built_by_hand(self, call: ast.Call, fn: FunctionNode) -> str | None:
        """The model a stored document is turned into at *call* (``Task(**doc)``), else ``None``."""
        func = call.func
        if isinstance(func, ast.Name) and func.id in self.models:
            whole = not call.args and len(call.keywords) == 1 and call.keywords[0].arg is None
            return func.id if whole and _is_one_document(call.keywords[0].value) else None
        if isinstance(func, ast.Attribute) and func.attr == "model_validate":
            name = ast.unparse(func.value)
            return name if name in self.models else None
        if isinstance(func, ast.Attribute) and func.attr == "_wrap" and fn.module.startswith(_DATA):
            return self._bound_model(func, fn)
        return None

    # ── who establishes ownership, who compares it ────────────────────────

    def _find_routers(self) -> dict[tuple[str, str], ast.Call]:
        """``(module, name)`` -> the ``APIRouter(...)`` bound to it."""
        routers: dict[tuple[str, str], ast.Call] = {}
        for path, tree in self.graph.modules:
            for node in tree.body:
                if (
                    isinstance(node, ast.Assign)
                    and isinstance(node.targets[0], ast.Name)
                    and isinstance(node.value, ast.Call)
                    and _callee(node.value) == "APIRouter"
                ):
                    routers[(path, node.targets[0].id)] = node.value
        return routers

    def _find_checkers(self) -> None:
        """Functions that, given a key and a tenant, do not return for a key of somebody else."""
        #: function id -> the parameters it vouches for
        self.checkers: dict[str, set[str]] = defaultdict(set)
        #: function id -> expression -> the lines at which it is established to name a document of the tenant
        self._vouched: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
        pending: list[tuple[str, str]] = []

        def vouch(fn: FunctionNode, expression: str, lineno: int) -> None:
            self._vouched[fn.id][expression].append(lineno)
            if self._is_store(fn) or not self._has_tenant(fn) or expression in self.checkers[fn.id]:
                return
            if expression in {a.arg for a in _parameters(self.graph.nodes[fn.id])}:
                self.checkers[fn.id].add(expression)
                pending.append((fn.id, expression))

        for fn in self.graph.functions:
            if self._is_store(fn) and self._has_tenant(fn):
                # A repository read or write under a tenant answers for its key; that it does so before it
                # builds the model is judged at its own body.
                for parameter in self._key_parameters(fn):
                    self.checkers[fn.id].add(parameter)
                    pending.append((fn.id, parameter))
            for call in fn._call_nodes:
                if _callee(call) in HELPERS:
                    for node in ast.walk(call):
                        if isinstance(node, ast.Name | ast.Attribute):
                            vouch(fn, ast.unparse(node), call.lineno)
        while pending:
            target_id, parameter = pending.pop()
            target = self.graph.by_id[target_id]
            for fn, call in self._callers.get(target_id, ()):
                for name, value in self._arguments(call, target):
                    if name == parameter:
                        vouch(fn, ast.unparse(value), call.lineno)

    def _is_vouched(self, fn: FunctionNode, expression: ast.expr, lineno: int) -> bool:
        """Was *expression* established as the tenant's own before *lineno*, itself or by the key read off it?"""
        text = ast.unparse(expression)
        for vouched, lines in self._vouched.get(fn.id, {}).items():
            bound = self._bindings_of[fn.id].get(vouched, [])
            spelled = {vouched, ast.unparse(bound[0]) if len(bound) == 1 else vouched}
            if any(each == text or each.startswith(f"{text}.") for each in spelled) and min(lines) < lineno:
                return True
        return False

    def _arguments(self, call: ast.Call, target: FunctionNode) -> list[tuple[str, ast.expr]]:
        node = self.graph.nodes[target.id]
        positional = [a.arg for a in [*node.args.posonlyargs, *node.args.args]]
        if positional and positional[0] in ("self", "cls"):
            positional = positional[1:]
        arguments = list(call.args)
        if arguments and not self._calls_directly(call, target):
            arguments = arguments[1:]  # ``to_thread(repo.get, key)``
        pairs = list(zip(positional, arguments, strict=False))
        return pairs + [(k.arg, k.value) for k in call.keywords if k.arg is not None]

    @staticmethod
    def _calls_directly(call: ast.Call, target: FunctionNode) -> bool:
        return _callee(call) == target.name or not isinstance(call.func, ast.Attribute)

    def _find_comparers(self) -> None:
        """Functions that compare the tenant of a document handed to them."""
        #: function id -> the names whose ``tenant_key`` it compares, itself or through what it hands them to
        self._compared: dict[str, set[str]] = defaultdict(set)
        self.comparers: dict[str, set[str]] = defaultdict(set)
        pending: list[tuple[str, str]] = []

        def compare(fn: FunctionNode, name: str) -> None:
            if name in self._compared[fn.id]:
                return
            self._compared[fn.id].add(name)
            if name in {a.arg for a in _parameters(self.graph.nodes[fn.id])}:
                self.comparers[fn.id].add(name)
                pending.append((fn.id, name))

        for fn in self.graph.functions:
            for child in ast.walk(self.graph.nodes[fn.id]):
                for name in _owners_named_in(child) if isinstance(child, ast.Compare) else ():
                    compare(fn, name)
            # ``owner = _owner_of(resource)``, then ``owner != tenant_key``: one hop through a local.
            for name, values in self._bindings_of[fn.id].items():
                if self._is_compared_to_a_tenant(fn, name):
                    for value in values:
                        for owner in _owners_named_in(value) | self._owners_returned_by(value, fn):
                            compare(fn, owner)
        while pending:
            target_id, parameter = pending.pop()
            target = self.graph.by_id[target_id]
            for fn, call in self._callers.get(target_id, ()):
                if _callee(call) in HELPERS:
                    continue
                for name, value in self._arguments(call, target):
                    if name == parameter and isinstance(value, ast.Name):
                        compare(fn, value.id)

    def _is_compared_to_a_tenant(self, fn: FunctionNode, name: str) -> bool:
        return any(
            isinstance(c, ast.Compare) and name in _names(c) and any(_is_tenant(n) for n in ast.walk(c))
            for c in self._comparisons.get(fn.id, ())
        )

    def _owners_returned_by(self, value: ast.expr, fn: FunctionNode) -> set[str]:
        """``resource`` in ``_owner_of(resource)`` when that function returns ``resource.tenant_key``."""
        if not isinstance(value, ast.Call):
            return set()
        owners = set()
        for target in self.graph._call_targets(value, fn):
            returned = {
                name
                for child in ast.walk(self.graph.nodes[target.id])
                if isinstance(child, ast.Return) and child.value is not None
                for name in _owners_named_in(child.value)
            }
            owners |= {v.id for p, v in self._arguments(value, target) if p in returned and isinstance(v, ast.Name)}
        return owners

    # ── whose word a key is ───────────────────────────────────────────────

    def _find_given(self) -> None:
        """The parameters a caller outside the worker fills with something it was told."""
        self.given: dict[str, set[str]] = defaultdict(set)
        #: ``(function, parameter)`` -> the call that said so, for whoever reads a finding
        self.given_by: dict[tuple[str, str], str] = {}
        for fn in self.graph.functions:
            if fn.module.startswith(_WORKERS) or self._has_nested_home(fn) or self._is_for_platform_admins(fn):
                continue
            if not self._callers.get(fn.id) and not self._called_through_interface(fn):
                self.given[fn.id] = {a.arg for a in _parameters(self.graph.nodes[fn.id])}
        pending = [i for i, parameters in self.given.items() if parameters]
        while pending:
            fn = self.graph.by_id[pending.pop()]
            if fn.module.startswith(_WORKERS):
                continue
            for call, targets in self._calls[fn.id]:
                for target in targets:
                    for parameter, value in self._arguments(call, target):
                        if parameter in self.given[target.id] or not self._is_given(value, fn, call.lineno):
                            continue
                        self.given[target.id].add(parameter)
                        self.given_by[(target.id, parameter)] = f"{fn.id}:{call.lineno}"
                        pending.append(target.id)

    def _has_nested_home(self, fn: FunctionNode) -> bool:
        return ".<locals>." in fn.qualname

    def _called_through_interface(self, fn: FunctionNode) -> bool:
        return any(
            self._callers.get(m.id) for k in self.graph._ancestors(fn.owner or "") for m in k.methods.get(fn.name, ())
        )

    def _is_given(
        self, expression: ast.expr, fn: FunctionNode, lineno: int, seen: frozenset[str] = frozenset()
    ) -> bool:
        """Does *expression* carry something the caller of *fn* said, unchecked at *lineno*?"""
        if self._is_vouched(fn, expression, lineno) or _is_tenant(expression):
            return False
        if isinstance(expression, ast.Attribute) and expression.attr == "key":
            return False  # a document's own key: a body never carries one, and holding it means it was read
        if isinstance(expression, ast.Name):
            name = expression.id
            if name in seen:
                return False
            bound = self._bindings_of[fn.id].get(name, [])
            if any(self._is_given(value, fn, lineno, seen | {name}) for value in bound):
                return True
            return name in self.given.get(fn.id, ()) and not self._is_dependency(fn, name)
        if isinstance(expression, ast.Call):
            return self._answer_is_given(expression, fn, lineno, seen)
        if isinstance(expression, ast.Attribute):
            return self._is_given(expression.value, fn, lineno, seen)
        if isinstance(expression, ast.Compare | ast.Constant | ast.Lambda):
            return False
        if isinstance(expression, ast.IfExp):
            return any(self._is_given(e, fn, lineno, seen) for e in (expression.body, expression.orelse))
        return any(
            self._is_given(child, fn, lineno, seen)
            for child in ast.iter_child_nodes(expression)
            if isinstance(child, ast.expr)
        ) or any(
            self._is_given(child.iter, fn, lineno, seen)
            for child in ast.iter_child_nodes(expression)
            if isinstance(child, ast.comprehension)
        )

    def _answer_is_given(self, call: ast.Call, fn: FunctionNode, lineno: int, seen: frozenset[str]) -> bool:
        arguments = [*call.args, *(k.value for k in call.keywords)]
        targets = self.graph._call_targets(call, fn)
        name = _callee(call)
        stored = bool(targets) and all(self._is_store(t) or self._returns[t.id] in self.models for t in targets)
        if stored or name in HELPERS:
            return False
        if targets and all(self._has_tenant(t) for t in targets):
            # What a function answers that established itself whose the argument is: ``(plant_key, profile)``.
            arguments = [
                value
                for target in targets
                for parameter, value in self._arguments(call, target)
                if not self._vouches_within(target, parameter)
            ]
        if isinstance(call.func, ast.Attribute) and not targets:
            arguments.append(call.func.value)  # ``body.model_dump()``, ``keys.split(",")``
        elif isinstance(call.func, ast.Name) and name not in _BUILTINS and not targets and not name[:1].isupper():
            return False
        return any(self._is_given(a, fn, lineno, seen) for a in arguments)

    def _vouches_within(self, fn: FunctionNode, parameter: str) -> bool:
        """Does *fn* establish whose *parameter* is, or a key it reads off it (``plant_key = task.entity_key``)?"""
        mine = {parameter}
        for name, values in self._bindings_of[fn.id].items():
            if any(parameter in _names(value) for value in values):
                mine.add(name)
        return any(expression.split(".")[0] in mine for expression in self._vouched.get(fn.id, ()))

    def _gate_targets(self, gate: ast.expr, fn: FunctionNode) -> list[FunctionNode]:
        return self.graph._callable_targets(gate, fn)

    def _gates_of(self, fn: FunctionNode) -> list[ast.expr]:
        """What the route decorators of *fn* and the router they belong to depend on."""
        gates: list[ast.expr] = []
        for decorator in self.graph.nodes[fn.id].decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            router = self._routers.get((fn.module, ast.unparse(decorator.func.value)))
            for call in (decorator, router):
                for keyword in call.keywords if call is not None else ():
                    if keyword.arg == "dependencies":
                        gates += [
                            c.args[0]
                            for c in ast.walk(keyword.value)
                            if isinstance(c, ast.Call) and _callee(c) in ("Depends", "Security") and c.args
                        ]
        return gates

    def _is_for_platform_admins(self, fn: FunctionNode) -> bool:
        args = self.graph.nodes[fn.id].args
        injected = [d.args[0] for d in [*args.defaults, *args.kw_defaults] if isinstance(d, ast.Call) and d.args]
        return any(ast.unparse(g).split(".")[-1] == _PLATFORM_GATE for g in [*injected, *self._gates_of(fn)])

    def _is_dependency(self, fn: FunctionNode, parameter: str) -> bool:
        """A request handler's parameter that a dependency resolved, or whose key one of them vouched for."""
        args = self.graph.nodes[fn.id].args
        positional = [*args.posonlyargs, *args.args]
        defaults = dict(
            zip([a.arg for a in positional][len(positional) - len(args.defaults) :], args.defaults, strict=True)
        )
        defaults |= {a.arg: d for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True) if d is not None}
        if fn.module.startswith("app.api") and any(
            parameter in self.checkers.get(t.id, ()) for g in self._gates_of(fn) for t in self._gate_targets(g, fn)
        ):
            return True
        for name, default in defaults.items():
            if not (isinstance(default, ast.Call) and _callee(default) in ("Depends", "Security") and default.args):
                continue
            if name == parameter:
                return True
            if any(parameter in self.checkers.get(t.id, ()) for t in self.graph._callable_targets(default.args[0], fn)):
                return True
        return False

    # ── the fixed point over forwarding functions, and the findings ───────

    def _forward(self) -> None:
        """A function that hands on a read without a tenant to compare is a keyed read itself."""
        #: function with an optional tenant -> the model its branch for "no tenant given" reads: judged at the callers
        self.unscoped: dict[str, str] = {}
        changed = True
        while changed:
            changed = False
            for fn in self.graph.functions:
                if fn.id not in self.unscoped and self._has_tenant(fn) and not self._is_store(fn):
                    for mention, _name, model in self._open_uses(fn):
                        if self._is_without_tenant(mention, fn):
                            self.unscoped[fn.id] = model
                            self._unscoped_names = {self.graph.by_id[i].name for i in self.unscoped}
                            changed = True
                            break
                if fn.id in self.reads or not self._forwards(fn):
                    continue
                for _mention, _name, model in self._open_uses(fn):
                    if self._returns[fn.id] in (model, *self.models):
                        self.reads[fn.id] = model
                        self._keyed_names.add(fn.name)
                        changed = True
                        break

    def _forwards(self, fn: FunctionNode) -> bool:
        return (
            not self._has_tenant(fn)
            and not (self._is_store(fn) and self._implementation_writes(fn))
            and fn.owner != _BASE_REPOSITORY
            and not fn.module.startswith((*_WORKERS, *_HELPER_HOMES, "app.api"))
            and bool(self._key_parameters(fn))
            and self._returns[fn.id] is not None
        )

    def _open_uses(self, fn: FunctionNode) -> list[tuple[ast.expr, str, str]]:
        """``(mention, name, model)`` of every use in *fn* that no helper guards."""
        inside = self._inside_helper[fn.id]
        uses: list[tuple[ast.expr, str, str]] = []
        for mention in self._attributes[fn.id]:
            if id(mention) in inside:
                continue
            read = self._model_read_at(mention, fn) or self._read_without_tenant(mention, fn)
            if read is not None:
                uses.append((mention, *read))
        for call in fn._call_nodes:
            if id(call) not in inside and (model := self._built_by_hand(call, fn)) is not None:
                uses.append((call, f"{model}(**)", model))
        return uses

    def _is_without_tenant(self, mention: ast.expr, fn: FunctionNode) -> bool:
        """Is *mention* in the branch a function takes when it was given no tenant (``if not tenant_key:``)?"""
        child: ast.AST = mention
        while (parent := self._parents.get(id(child))) is not None and child is not self.graph.nodes[fn.id]:
            if isinstance(parent, ast.If | ast.IfExp):
                body = parent.body if isinstance(parent.body, list) else [parent.body]
                absent = _says_no_tenant(parent.test)
                if absent is not None and absent == any(child is b for b in body) and child is not parent.test:
                    return True
            child = parent
        return False

    def _read_without_tenant(self, mention: ast.Attribute | ast.Name, fn: FunctionNode) -> tuple[str, str] | None:
        """``(read, model)`` when *mention* calls a function with an optional tenant and gives it none."""
        name = mention.attr if isinstance(mention, ast.Attribute) else mention.id
        call = self._parents.get(id(mention))
        if name not in self._unscoped_names or not isinstance(call, ast.Call) or call.func is not mention:
            return None
        for target in self._targets_of(mention, fn):
            if target.id in self.unscoped and not any(_TENANT_NAME.search(p) for p, _ in self._arguments(call, target)):
                return target.name, self.unscoped[target.id]
        return None

    def _use_call(self, mention: ast.expr) -> ast.Call | None:
        """The call that performs the read, or hands it on."""
        if isinstance(mention, ast.Call):
            return mention
        parent = self._parents.get(id(mention))
        return parent if isinstance(parent, ast.Call) else None

    def _result_names(self, fn: FunctionNode, mention: ast.expr) -> set[str]:
        """The local variables that hold what *mention* returned."""
        return {
            name
            for name, values in self._bindings_of[fn.id].items()
            if any(any(n is mention for n in ast.walk(v)) for v in values)
        }

    def _is_compared(self, fn: FunctionNode, mention: ast.expr) -> bool:
        names = self._result_names(fn, mention)
        if names & self._compared.get(fn.id, set()):
            return True
        # ``verify_tenant_ownership(repo.get_or_raise(key), ...)``, ``repo.get(key).tenant_key == tenant_key``
        call = self._use_call(mention)
        outer = self._parents.get(id(call)) if call is not None else None
        if isinstance(outer, ast.Attribute) and outer.attr == "tenant_key":
            return True
        if isinstance(outer, ast.Call):
            return any(
                value is call and parameter in self.comparers.get(t.id, ())
                for t in self.graph._call_targets(outer, fn)
                for parameter, value in self._arguments(outer, t)
            )
        return False

    def _key_is_given(self, fn: FunctionNode, mention: ast.expr) -> bool:
        call = self._use_call(mention)
        if call is None:
            return True  # the read is handed on without its key
        if isinstance(mention, ast.Call):
            return False  # a model built from a document: only a late comparison speaks against it
        targets = [t for t in self._targets_of(mention, fn) if t.id in self.reads]
        arguments = [*call.args, *(k.value for k in call.keywords)]
        keys = [a for a in arguments if a is not mention and not _is_tenant(a)]
        if targets:
            # A filter next to the key (``reminder_type``) says nothing about whose document it is.
            named = {id(v) for t in targets for p, v in self._arguments(call, t) if p in self._key_parameters(t)}
            keys = [k for k in keys if id(k) in named] or keys
        given = [self._is_given(k, fn, call.lineno) for k in keys]
        if targets and all(self._is_store(t) for t in targets):
            return bool(given) and all(given)  # a store asked below an owned parent answers only from there
        return any(given)

    def findings(self) -> list[Finding]:
        found: list[Finding] = []
        for fn in self.graph.functions:
            if fn.module.startswith((*_WORKERS, *_HELPER_HOMES)):
                continue
            forwards = fn.id in self.reads
            for mention, name, model in self._open_uses(fn):
                if fn.id in self.unscoped and self._is_without_tenant(mention, fn):
                    continue
                if self._is_compared(fn, mention):
                    kind = "late"
                elif forwards or not self._key_is_given(fn, mention):
                    continue
                else:
                    kind = "never" if self._has_tenant(fn) else "no-tenant"
                found.append(Finding(fn.id, mention.lineno, name, model, kind))
        return found
