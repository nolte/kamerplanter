"""#3274 — a stored species or plan reference followed in AQL, and a raw write of an owned reference, is decided.

A tenant's row carries keys into catalogues: ``species_key`` on a plant, ``planned_species_key`` on a reservation
edge, a ``follows_plan`` edge from a plant to a nutrient plan, ``cultivar_key`` on a plant draft. The row is the
tenant's; the key on it is not proof the tenant may read, or reference, the target — a row written before the
reference was verified (#948, #950, #1963) may name another tenant's private catalogue entry. Three guards, one per
spelling of that class that the existing guards do not see:

* **Guard A — stored species key followed in AQL.** Every AQL spelling under ``app/`` that turns a stored
  ``<var>.species_key`` / ``<var>.planned_species_key`` into a species handle —
  ``DOCUMENT(<species>, <var>.species_key)``, ``DOCUMENT(CONCAT(<species>…, <var>.species_key))``, and
  ``CONCAT(<species>…, <var>.species_key)`` used *as* a handle (traversal start, ``_from ==`` / ``_to ==``
  comparison, anything but the argument of ``DOCUMENT``). The species collection is recognised as
  ``{col.SPECIES}``, ``"species/"`` / ``'species/'`` and ``@species…``. The
  shape that passes: the join is a ``DOCUMENT()`` assigned to ``stored_species`` (or ``stored_sp``), the module calls
  ``readable_or_null(doc_var=<that name>)``, no AQL of the module reads the raw ``stored_*`` past its gate, and no
  traversal or edge comparison starts from a stored key (it starts from the gated document). Listed with its reason:
  :data:`_LISTED_SPECIES_JOINS`.
* **Guard B — the plan behind a ``follows_plan`` edge.** Every ``DOCUMENT(<edge>._to)`` of a ``follows_plan`` /
  ``run_follows_plan`` edge lands in ``stored_plan``, the module builds a plan gate on ``doc_var="stored_plan"``, and
  nothing reads ``stored_plan`` past it — or the site is listed (:data:`_LISTED_PLAN_DEREFS`).
* **Guard C — raw writes of rows with owned references.** ``BaseArangoRepository`` verifies
  ``_owned_reference_fields`` on its own create/update path. A raw ``.insert(`` / ``.update(`` through
  ``<db or txn>.collection(col.X)`` — directly or through a local variable — on a collection whose repository
  declares owned references skips that check. The collection set is derived from the repositories (class with a
  non-empty ``_owned_reference_fields`` and ``super().__init__(db, col.X)``); every such write sits in a function that
  calls an ownership check, or is listed with the mechanism that verifies it (:data:`_LISTED_RAW_WRITES`).

**How the source is read (#1456).** Every module is parsed with :mod:`ast`; the AQL scanned is the module's string
literals — constants and f-strings, a placeholder rendered as ``{<expression>}`` — never its comments or docstrings,
so prose explaining a former defect can neither satisfy nor falsify a guard. The gate calls are found as
:class:`ast.Call` nodes.

What this does not see: a species handle built through a bind variable whose name does not say ``species`` from a
key not named ``species_key`` / ``planned_species_key``; an AQL string assembled by ``+`` across a stored-key
boundary; a plan edge dereferenced through a traversal (``OUTBOUND p follows_plan``) rather than ``DOCUMENT``; a raw
write whose collection handle crosses a function boundary. The Python-API species lookups are
``test_stored_species_key_readers_are_decided.py``'s; the cultivar joins are
``test_cultivar_scope_consistency.py::TestEveryCultivarJoinIsReadUnderTheRowsTenant``'s. The behaviour of the sites
fixed in #3274 is held by ``tests/integration/test_stored_species_and_plan_tenant_scope.py``,
``tests/integration/test_location_tent_rules.py`` and ``tests/integration/test_slot_thinning_flow.py``.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[3] / "app"

#: The catalogue itself, and the migrations that rewrite stored data by design.
_EXCLUDED_PREFIXES = ("migrations/",)
_EXCLUDED_MODULES = {"data_access/arango/species_repository.py"}


@cache
def _app_modules() -> tuple[tuple[str, ast.Module], ...]:
    """Every scanned module under ``app/``, parsed once per session."""
    modules = []
    for path in sorted(APP.rglob("*.py")):
        relative = path.relative_to(APP).as_posix()
        if relative.startswith(_EXCLUDED_PREFIXES) or relative in _EXCLUDED_MODULES:
            continue
        modules.append((relative, ast.parse(path.read_text(encoding="utf-8"))))
    return tuple(modules)


# ── the AQL of a module: its string literals, never its prose ────────────────────────────────────────────────────


def _render(node: ast.JoinedStr) -> str:
    parts = []
    for value in node.values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            parts.append(value.value)
        elif isinstance(value, ast.FormattedValue):
            parts.append("{" + ast.unparse(value.value) + "}")
    return "".join(parts)


@cache
def _literals(tree: ast.AST) -> tuple[str, ...]:
    """Every string literal of ``tree`` that is a value — f-strings rendered — and no docstring or bare string."""
    skipped: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, (ast.Constant, ast.JoinedStr)):
            skipped.add(id(node.value))
        if isinstance(node, ast.JoinedStr):
            skipped.update(id(value) for value in node.values)
    texts = []
    for node in ast.walk(tree):
        if id(node) in skipped:
            continue
        if isinstance(node, ast.JoinedStr):
            texts.append(_render(node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            texts.append(node.value)
    return tuple(texts)


def _gate_calls(tree: ast.AST, *names: str) -> set[str]:
    """The ``doc_var`` of every call to one of ``names`` in ``tree``."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        name = function.id if isinstance(function, ast.Name) else getattr(function, "attr", None)
        if name not in names:
            continue
        for keyword in node.keywords:
            if keyword.arg == "doc_var" and isinstance(keyword.value, ast.Constant):
                found.add(str(keyword.value.value))
    return found


def _call_arguments(text: str, open_paren: int) -> str:
    """The text between the parenthesis at ``open_paren`` and its match (to the end when unbalanced)."""
    depth = 0
    for index in range(open_paren, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return text[open_paren + 1 : index]
    return text[open_paren + 1 :]


def _nearest_let(text: str, position: int) -> str | None:
    """The variable of the last ``LET <name> =`` before ``position``, or ``None``."""
    targets = re.findall(r"\bLET\s+(\w+)\s*=", text[:position])
    return targets[-1] if targets else None


# ── Guard A: a stored species key followed in AQL ────────────────────────────────────────────────────────────────

#: The species collection as an AQL query spells it: an f-string placeholder, a literal prefix, a bind variable.
_SPECIES_COLLECTION = re.compile(r"\{col\.SPECIES\}|[\"']species/?[\"']|@species\w*\b")
#: A key read from a stored row, not a bind variable: ``p.species_key``, ``edge.planned_species_key``.
_STORED_SPECIES_KEY = re.compile(r"\b\w+\.(?:planned_)?species_key\b")
_GATED_SPECIES_TARGETS = ("stored_species", "stored_sp")
_RAW_STORED_SPECIES = re.compile(r"\bstored_(?:species|sp)\s*[.\[]")


@dataclass(frozen=True)
class _SpeciesSite:
    kind: str  # "join" (a DOCUMENT) or "handle" (a CONCAT used as a vertex/id)
    target: str | None  # the LET a join is assigned to
    context: str  # the AQL around the site, for the failure message


def _names_a_stored_species(arguments: str) -> bool:
    return bool(_SPECIES_COLLECTION.search(arguments) and _STORED_SPECIES_KEY.search(arguments))


def _species_sites(text: str) -> list[_SpeciesSite]:
    """Every place ``text`` turns a stored species key into a species handle."""
    sites: list[_SpeciesSite] = []
    for match in re.finditer(r"\bDOCUMENT\s*\(", text):
        arguments = _call_arguments(text, match.end() - 1)
        if _names_a_stored_species(arguments):
            sites.append(_SpeciesSite("join", _nearest_let(text, match.start()), arguments.strip()))
    for match in re.finditer(r"\bCONCAT\s*\(", text):
        if re.search(r"\bDOCUMENT\s*\(\s*$", text[: match.start()]):
            continue  # the argument of a DOCUMENT join, counted above
        arguments = _call_arguments(text, match.end() - 1)
        if _names_a_stored_species(arguments):
            lead = text[max(0, match.start() - 30) : match.start()]
            sites.append(_SpeciesSite("handle", None, f"{lead}CONCAT({arguments})".strip()))
    return sites


def _species_problems(relative: str, tree: ast.AST) -> list[str]:
    texts = _literals(tree)
    sites = [site for text in texts for site in _species_sites(text)]
    gates = _gate_calls(tree, "readable_or_null")
    listed = _LISTED_SPECIES_JOINS.get(relative, {})
    problems = []
    for site in sites:
        if site.kind == "handle":
            problems.append(f"a stored species key is used as a vertex/id without a DOCUMENT gate: {site.context!r}")
        elif site.target in listed:
            continue
        elif site.target not in _GATED_SPECIES_TARGETS:
            problems.append(f"join assigned to ``{site.target}``: {site.context!r}")
        elif site.target not in gates:
            problems.append(f'no ``readable_or_null(doc_var="{site.target}")`` in the module')
    if sites and any(_RAW_STORED_SPECIES.search(text) for text in texts):
        problems.append("the raw ``stored_species`` / ``stored_sp`` is read past its gate")
    return problems


def _species_population(modules: Sequence[tuple[str, ast.Module]]) -> dict[str, int]:
    return {
        relative: count
        for relative, tree in modules
        if (count := sum(len(_species_sites(text)) for text in _literals(tree)))
    }


#: ``{module: {join target: reason}}`` — joins that are gated by another, equivalent spelling.
_LISTED_SPECIES_JOINS: dict[str, dict[str, str]] = {
    "data_access/arango/garden_plan_repository.py": {
        "sp": (
            "the bed-spacing read filters the join itself - `FILTER sp != null AND {visible}` with `visible` built"
            ' by tenant_union_with_grants_predicate(doc_var="sp"), own ∪ global ∪ granted; an unreadable species'
            " drops the row exactly as readable_or_null's null would (#3274 Q3; tests/integration/"
            "test_garden_plan_tenant_isolation.py)"
        ),
    },
}


class TestGuardA:
    @pytest.fixture(scope="class")
    def modules(self) -> Sequence[tuple[str, ast.Module]]:
        return _app_modules()

    def test_the_scan_finds_the_known_sites(self, modules) -> None:
        """Pinned so a scan that stopped matching cannot pass as "nothing to gate"."""
        assert _species_population(modules) == {
            "data_access/arango/calendar_source_repository.py": 2,
            "data_access/arango/garden_plan_repository.py": 2,
            "data_access/arango/plant_instance_repository.py": 2,
            "data_access/arango/plant_state_repository.py": 2,
            "data_access/arango/task_repository.py": 2,
        }

    def test_every_stored_species_join_is_read_under_the_rows_tenant(self, modules) -> None:
        problems = {relative: found for relative, tree in modules if (found := _species_problems(relative, tree))}

        assert problems == {}, (
            f"AQL that follows a stored species key unchecked: {problems}. Resolve it as "
            '`LET stored_species = DOCUMENT(...)`, `LET species = <readable_or_null(doc_var="stored_species")>` and '
            "start every lifecycle walk from `species`, never from the key - a stored species_key is no proof the "
            "row's tenant may read that species (#3274)."
        )

    def test_the_listed_joins_are_still_there_and_still_gated_their_way(self, modules) -> None:
        by_module = dict(modules)
        for relative, listed in _LISTED_SPECIES_JOINS.items():
            tree = by_module[relative]
            targets = {site.target for text in _literals(tree) for site in _species_sites(text)}
            assert set(listed) <= targets, f"{relative}: a listed join is gone - drop it from the list"
            assert set(listed) <= _gate_calls(tree, "tenant_union_with_grants_predicate"), (
                f"{relative}: the listed join lost the predicate its listing relies on"
            )


def _species_problems_of(source: str) -> list[str]:
    return _species_problems("selftest.py", ast.parse(source))


class TestGuardASelftest:
    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            pytest.param(
                'Q = f"""FOR e IN {col.HAS_LIFECYCLE} FILTER e._from == CONCAT("{col.SPECIES}/", pi.species_key)"""',
                "vertex/id",
                id="edge-from-with-f-string-placeholder",
            ),
            pytest.param(
                'Q = """FOR lc IN 1..1 OUTBOUND CONCAT(@species, "/", p.species_key) @@has_lifecycle RETURN lc"""',
                "vertex/id",
                id="outbound-concat-with-bind",
            ),
            pytest.param(
                'Q = """FOR e IN has_lifecycle FILTER e._to == CONCAT(\'species/\', r.planned_species_key)"""',
                "vertex/id",
                id="edge-to-with-literal-prefix-and-planned-key",
            ),
            pytest.param(
                'Q = f"""LET species = DOCUMENT(CONCAT("{col.SPECIES}/", pi.species_key))"""',
                "join assigned to ``species``",
                id="document-concat",
            ),
            pytest.param(
                'Q = """LET sp = p.species_key != null ? DOCUMENT(@species_col, p.species_key) : null"""',
                "join assigned to ``sp``",
                id="document-bind-collection",
            ),
            pytest.param(
                'Q = """LET stored_species = DOCUMENT(@species, p.species_key)"""',
                'no ``readable_or_null(doc_var="stored_species")``',
                id="named-right-never-gated",
            ),
            pytest.param(
                'G = readable_or_null(doc_var="stored_species")\n'
                'Q = """LET stored_species = DOCUMENT(@species, p.species_key) RETURN stored_species.name"""',
                "read past its gate",
                id="raw-read-past-gate",
            ),
        ],
    )
    def test_each_spelling_is_reported(self, source: str, expected: str) -> None:
        problems = _species_problems_of(source)

        assert len(problems) == 1 and expected in problems[0], problems

    def test_a_gated_join_and_a_walk_from_the_gated_document_are_clean(self) -> None:
        source = (
            '_GATE = readable_or_null(doc_var="stored_species")\n'
            'Q = f"""LET stored_species = DOCUMENT(CONCAT("{col.SPECIES}/", pi.species_key))\n'
            "LET species = {_GATE}\n"
            'FOR e IN {col.HAS_LIFECYCLE} FILTER e._from == species._id RETURN e"""'
        )

        assert _species_problems_of(source) == []

    def test_prose_neither_creates_nor_hides_a_site(self) -> None:
        """A docstring or comment spelling the old join is not AQL; the parse tree never shows it as a literal."""
        source = (
            'def f():\n    """Used to read DOCUMENT(@species, p.species_key) unchecked."""\n'
            "    # LET sp = DOCUMENT(@species, p.species_key)\n    return 1\n"
        )

        assert _species_problems_of(source) == []
        assert _species_population([("x.py", ast.parse(source))]) == {}

    def test_a_key_from_a_bind_variable_is_not_a_stored_key(self) -> None:
        source = 'Q = """FOR e IN has_lifecycle FILTER e._from == CONCAT("species/", @species_key) RETURN e"""'

        assert _species_problems_of(source) == []


# ── Guard B: the plan behind a follows_plan edge ─────────────────────────────────────────────────────────────────

_PLAN_EDGE_LOOP = re.compile(
    r"\bFOR\s+(?P<edge>\w+)\s+IN\s+(?:\{col\.(?:RUN_)?FOLLOWS_PLAN\}|(?:run_)?follows_plan\b|@@(?:run_)?follows_plan\w*)"
)
_PLAN_GATES = (
    "readable_plan_or_null",
    "readable_or_null",
    "tenant_union_predicate",
    "tenant_union_with_grants_predicate",
)
_RAW_STORED_PLAN = re.compile(r"\bstored_plan\s*[.\[]")


def _plan_derefs(text: str) -> list[tuple[str | None, str]]:
    """``(LET target, edge variable)`` of every ``DOCUMENT(<plan edge>._to)`` in ``text``."""
    found: list[tuple[str | None, str]] = []
    for loop in _PLAN_EDGE_LOOP.finditer(text):
        edge = loop.group("edge")
        # The loop's own body, up to its RETURN: a dereference of the loop variable there is of the plan edge.
        returned = re.search(r"\bRETURN\b", text[loop.end() :])
        body_end = loop.end() + returned.start() if returned else len(text)
        handles = {edge: (loop.end(), body_end)}
        # The LET that wraps the loop (``LET plan_edge = FIRST(FOR e IN follows_plan …)``) holds the edge after it.
        wrapper = re.search(r"\bLET\s+(\w+)\s*=\s*(?:FIRST\s*\(\s*)?\(?\s*$", text[: loop.start()])
        if wrapper:
            handles[wrapper.group(1)] = (body_end, len(text))
        for handle, (start, end) in handles.items():
            for deref in re.finditer(rf"\bDOCUMENT\s*\(\s*{re.escape(handle)}\._to\s*\)", text[start:end]):
                found.append((_nearest_let(text, start + deref.start()), handle))
    return found


def _plan_problems(relative: str, tree: ast.AST) -> list[str]:
    texts = _literals(tree)
    derefs = [deref for text in texts for deref in _plan_derefs(text)]
    listed = _LISTED_PLAN_DEREFS.get(relative, {})
    problems = []
    for target, edge in derefs:
        if target in listed:
            continue
        if target != "stored_plan":
            problems.append(f"the plan behind ``{edge}`` is assigned to ``{target}``")
        elif "stored_plan" not in _gate_calls(tree, *_PLAN_GATES):
            problems.append('no plan gate on ``doc_var="stored_plan"`` in the module')
    if derefs and any(_RAW_STORED_PLAN.search(text) for text in texts):
        problems.append("the raw ``stored_plan`` is read past its gate")
    return problems


#: ``{module: {LET target: reason}}``.
_LISTED_PLAN_DEREFS: dict[str, dict[str, str]] = {
    "data_access/arango/nutrient_plan_repository.py": {
        "plan": (
            "get_plant_plan is plant-anchored by design; the plan side is its callers' duty (#950) - the caller "
            "sweep is the open remainder of #3274"
        ),
    },
}


class TestGuardB:
    @pytest.fixture(scope="class")
    def modules(self) -> Sequence[tuple[str, ast.Module]]:
        return _app_modules()

    def test_the_scan_finds_the_known_derefs(self, modules) -> None:
        population = {
            relative: count
            for relative, tree in modules
            if (count := sum(len(_plan_derefs(text)) for text in _literals(tree)))
        }

        assert population == {
            "data_access/arango/calendar_source_repository.py": 1,
            "data_access/arango/nutrient_plan_repository.py": 1,
        }

    def test_every_plan_behind_a_follows_plan_edge_is_read_under_the_rows_tenant(self, modules) -> None:
        problems = {relative: found for relative, tree in modules if (found := _plan_problems(relative, tree))}

        assert problems == {}, (
            f"AQL that dereferences a follows_plan edge unchecked: {problems}. Assign it to `stored_plan` and read "
            'it through a gate built on doc_var="stored_plan" (own or global, the rule of get_readable_or_raise) - '
            "an edge written before #950 may point at another tenant's plan (#3274)."
        )

    def test_the_listed_derefs_are_still_there(self, modules) -> None:
        by_module = dict(modules)
        for relative, listed in _LISTED_PLAN_DEREFS.items():
            targets = {target for text in _literals(by_module[relative]) for target, _edge in _plan_derefs(text)}
            assert set(listed) <= targets, f"{relative}: a listed dereference is gone - drop it from the list"


class TestGuardBSelftest:
    def test_an_ungated_deref_through_a_wrapping_let_is_reported(self) -> None:
        source = (
            'Q = f"""LET plan_edge = FIRST(FOR e IN {col.FOLLOWS_PLAN} FILTER e._from == pi._id RETURN e)\n'
            'LET plan = plan_edge != null ? DOCUMENT(plan_edge._to) : null"""'
        )

        assert _plan_problems("x.py", ast.parse(source)) == ["the plan behind ``plan_edge`` is assigned to ``plan``"]

    def test_an_ungated_deref_in_the_loop_body_is_reported(self) -> None:
        source = 'Q = """FOR e IN follows_plan FILTER e._from == @pid LET plan = DOCUMENT(e._to) RETURN plan"""'

        assert _plan_problems("x.py", ast.parse(source)) == ["the plan behind ``e`` is assigned to ``plan``"]

    def test_a_named_but_ungated_and_a_raw_read_are_reported(self) -> None:
        named = 'Q = """FOR e IN follows_plan LET stored_plan = DOCUMENT(e._to) RETURN stored_plan.name"""'

        assert _plan_problems("x.py", ast.parse(named)) == [
            'no plan gate on ``doc_var="stored_plan"`` in the module',
            "the raw ``stored_plan`` is read past its gate",
        ]

    def test_a_gated_deref_and_another_edge_are_clean(self) -> None:
        gated = (
            '_P, _ = tenant_union_predicate("", doc_var="stored_plan")\n'
            'Q = f"""LET plan_edge = FIRST(FOR e IN {col.FOLLOWS_PLAN} FILTER e._from == pi._id RETURN e)\n'
            "LET stored_plan = plan_edge != null ? DOCUMENT(plan_edge._to) : null\n"
            "LET plan = {_GATE}\n"
            'FOR e IN {col.CONSISTS_OF} LET gp = DOCUMENT(e._to) RETURN gp"""'
        )

        assert _plan_problems("x.py", ast.parse(gated)) == []


# ── Guard C: raw writes of rows that carry owned references ──────────────────────────────────────────────────────

_WRITE_METHODS = {"insert", "update", "insert_many", "update_many", "replace", "replace_many"}
_VERIFIERS = {
    "_verify_owned_references",
    "_verify_changed_owned_references",
    "verify_entity_ownership",
    "verify_entities_ownership",
}
#: The create/update path that *runs* the check; a raw write there is the check's own.
_RAW_WRITE_EXCLUDED = {"data_access/arango/base_repository.py"}


def _col_attribute(node: ast.AST) -> str | None:
    """``X`` of ``col.X``."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "col":
        return node.attr
    return None


def _owned_collections(modules: Sequence[tuple[str, ast.Module]]) -> dict[str, str]:
    """``{col.X name: "module:Class"}`` of every repository declaring a non-empty ``_owned_reference_fields``.

    The collection is the one the class hands its base: ``super().__init__(db, col.X)`` in the class, or - for a
    sub-repository constructed by its owner - ``ClassName(db, col.X, Model)`` anywhere under ``app/``.
    """
    owned: dict[str, str] = {}
    declaring: dict[str, str] = {}
    for relative, tree in modules:
        for cls in (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)):
            declares = any(
                isinstance(stmt, (ast.Assign, ast.AnnAssign))
                and any(
                    isinstance(target, ast.Name) and target.id == "_owned_reference_fields"
                    for target in (stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target])
                )
                and isinstance(stmt.value, ast.Dict)
                and stmt.value.keys
                for stmt in cls.body
            )
            if not declares:
                continue
            declaring[cls.name] = f"{relative}:{cls.name}"
            for node in ast.walk(cls):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "__init__"
                    and isinstance(node.func.value, ast.Call)
                    and getattr(node.func.value.func, "id", None) == "super"
                    and len(node.args) >= 2
                    and (name := _col_attribute(node.args[1]))
                ):
                    owned[name] = f"{relative}:{cls.name}"
    for _relative, tree in modules:
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in declaring
                and len(node.args) >= 2
                and (name := _col_attribute(node.args[1]))
            ):
                owned[name] = declaring[node.func.id]
    return owned


def _collection_handle(node: ast.AST) -> str | None:
    """``X`` of ``<anything>.collection(col.X)``."""
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "collection"
        and node.args
    ):
        return _col_attribute(node.args[0])
    return None


def _functions(tree: ast.AST, prefix: str = ""):
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qualified = f"{prefix}{node.name}"
            yield qualified, node
            yield from _functions(node, f"{qualified}.")
        elif isinstance(node, ast.ClassDef):
            yield from _functions(node, f"{prefix}{node.name}.")


def _raw_writes(modules: Sequence[tuple[str, ast.Module]], owned: dict[str, str]) -> dict[str, bool]:
    """``{"module:function": verifies}`` of every function writing raw to an owned collection."""
    found: dict[str, bool] = {}
    for relative, tree in modules:
        if relative in _RAW_WRITE_EXCLUDED or not any(
            _collection_handle(node) in owned for node in ast.walk(tree) if isinstance(node, ast.Call)
        ):
            continue
        for qualified, function in _functions(tree):
            local = {
                target.id
                for node in ast.walk(function)
                if isinstance(node, ast.Assign) and _collection_handle(node.value) in owned
                for target in node.targets
                if isinstance(target, ast.Name)
            }
            writes = [
                node
                for node in ast.walk(function)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _WRITE_METHODS
                and (
                    _collection_handle(node.func.value) in owned
                    or (isinstance(node.func.value, ast.Name) and node.func.value.id in local)
                )
            ]
            if not writes:
                continue
            verifies = any(
                isinstance(node, ast.Call)
                and (getattr(node.func, "id", None) in _VERIFIERS or getattr(node.func, "attr", None) in _VERIFIERS)
                for node in ast.walk(function)
            )
            found[f"{relative}:{qualified}"] = verifies
    return found


_RUN_SERVICE_VERIFIES = (
    "PlantingRunService verifies each entry through verify_entry_references before the write is built "
    "(planting_run_service.py, quick planting and mixed culture)"
)

#: ``{"module:function": the mechanism that verifies the write}``.
_LISTED_RAW_WRITES: dict[str, str] = {
    "data_access/arango/planting_reservation_repository.py:ArangoPlantingReservationRepository.create_mixed_runs": (
        _RUN_SERVICE_VERIFIES
    ),
    "data_access/arango/planting_reservation_repository.py:ArangoPlantingReservationRepository.quick_plant": (
        _RUN_SERVICE_VERIFIES + "; its plants go through _insert_plants, which verifies them itself"
    ),
    # Field patches whose writers name only scalar fields - no owned reference can arrive through them.
    "data_access/arango/watering_log_repository.py:ArangoWateringLogRepository.update_fields": (
        "WateringLogService.update_log whitelists measurement/notes fields; plant_keys is not patchable"
    ),
    "data_access/repositories/propagation_repository.py:PropagationRepository.update_plant_fields": (
        "PropagationService writes only the mother flags (is_mother, mother_* fields), never cultivar_key"
    ),
}


class TestGuardC:
    @pytest.fixture(scope="class")
    def modules(self) -> Sequence[tuple[str, ast.Module]]:
        return _app_modules()

    @pytest.fixture(scope="class")
    def owned(self, modules) -> dict[str, str]:
        return _owned_collections(modules)

    @pytest.fixture(scope="class")
    def writes(self, modules, owned) -> dict[str, bool]:
        return _raw_writes(modules, owned)

    def test_the_owned_collections_are_derived(self, owned) -> None:
        """Pinned: a derivation that stopped finding the declarations would leave nothing to check."""
        assert sorted(owned) == [
            "FEEDING_EVENTS",
            "HARVEST_BATCHES",
            "PLANTING_RUN_ENTRIES",
            "PLANT_INSTANCES",
            "PROPAGATION_EVENTS",
            "SUCCESSION_PLANS",
            "WATERING_EVENTS",
            "WATERING_LOGS",
        ]

    def test_the_scan_finds_the_known_raw_writes(self, writes) -> None:
        reservation = "data_access/arango/planting_reservation_repository.py:ArangoPlantingReservationRepository"
        assert writes == {
            f"{reservation}._insert_plants": True,  # #3274
            f"{reservation}.create_mixed_runs": False,
            f"{reservation}.quick_plant": False,
            "data_access/arango/planting_run_repository.py:ArangoPlantingRunRepository.update_entry": True,
            "data_access/arango/watering_log_repository.py:ArangoWateringLogRepository.update_fields": False,
            "data_access/arango/watering_repository.py:ArangoWateringRepository.create": True,
            "data_access/repositories/propagation_repository.py:PropagationRepository.update_plant_fields": False,
        }

    def test_every_raw_write_of_an_owned_reference_is_verified_or_listed(self, writes) -> None:
        unverified = sorted(
            site for site, verifies in writes.items() if not verifies and site not in _LISTED_RAW_WRITES
        )

        assert unverified == [], (
            f"Raw writes past BaseArangoRepository's owned-reference check: {unverified}. Call "
            "verify_entity_ownership / _verify_owned_references for the row's references in the same function, "
            "or list the site with the mechanism that verifies it (#948, #3274)."
        )

    def test_the_listed_writes_still_need_listing(self, writes) -> None:
        stale = sorted(site for site in _LISTED_RAW_WRITES if writes.get(site, True))

        assert stale == [], f"Listed raw writes that are gone or now verify themselves - drop them: {stale}"


class TestGuardCSelftest:
    _REPO = (
        "class R(BaseArangoRepository):\n"
        '    _owned_reference_fields = {"cultivar_key": col.CULTIVARS}\n'
        "    def __init__(self, db):\n"
        "        super().__init__(db, col.PLANT_INSTANCES)\n"
    )

    def _writes(self, body: str) -> dict[str, bool]:
        modules = [("repo.py", ast.parse(self._REPO)), ("writer.py", ast.parse(body))]
        return _raw_writes(modules, _owned_collections(modules))

    def test_the_collection_is_derived_from_the_declaration(self) -> None:
        assert _owned_collections([("repo.py", ast.parse(self._REPO))]) == {"PLANT_INSTANCES": "repo.py:R"}

    def test_a_sub_repository_takes_the_collection_it_is_constructed_with(self) -> None:
        sub = 'class _E(BaseArangoRepository):\n    _owned_reference_fields = {"cultivar_key": col.CULTIVARS}\n'
        owner = "class O:\n    def __init__(self, db):\n        self._e = _E(db, col.PLANTING_RUN_ENTRIES, M)\n"

        assert _owned_collections([("sub.py", ast.parse(sub)), ("owner.py", ast.parse(owner))]) == {
            "PLANTING_RUN_ENTRIES": "sub.py:_E"
        }

    def test_a_raw_write_through_a_local_handle_without_a_check_is_seen(self) -> None:
        body = "def f(txn, doc):\n    plants = txn.collection(col.PLANT_INSTANCES)\n    plants.insert(doc)\n"

        assert self._writes(body) == {"writer.py:f": False}

    def test_a_direct_raw_update_is_seen_and_a_checked_one_verifies(self) -> None:
        body = (
            "def f(db, doc):\n    db.collection(col.PLANT_INSTANCES).update(doc)\n"
            "def g(db, doc):\n    verify_entities_ownership(db, col.CULTIVARS, [doc['c']], 't')\n"
            "    db.collection(col.PLANT_INSTANCES).update(doc)\n"
        )

        assert self._writes(body) == {"writer.py:f": False, "writer.py:g": True}

    def test_a_write_to_a_collection_without_owned_references_is_not_a_site(self) -> None:
        body = "def f(db, doc):\n    db.collection(col.SLOTS).insert(doc)\n"

        assert self._writes(body) == {}
