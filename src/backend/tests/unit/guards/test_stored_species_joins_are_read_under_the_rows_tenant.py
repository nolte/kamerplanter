"""#3274 — a stored species or plan reference followed in AQL, and a raw write of an owned reference, is decided.

A tenant's row carries keys into catalogues: ``species_key`` on a plant, ``planned_species_key`` on a reservation
edge, a ``follows_plan`` edge or a ``nutrient_plan_key`` pointing at a nutrient plan, ``cultivar_key`` on a plant
draft. The row is the tenant's; the key on it is not proof the tenant may read, or reference, the target — a row
written before the reference was verified (#948, #950, #1963) may name another tenant's private catalogue entry. Three
guards, one per spelling of that class that the existing guards do not see:

* **Guard A — stored species key followed in AQL.** Every AQL spelling under ``app/`` that turns a stored
  ``<var>.species_key`` / ``<var>.planned_species_key`` into a species handle —
  ``DOCUMENT(<species>, <var>.species_key)``, ``DOCUMENT(CONCAT(<species>…, <var>.species_key))``, and
  ``CONCAT(<species>…, <var>.species_key)`` used *as* a handle (traversal start, ``_from ==`` / ``_to ==``
  comparison, anything but the argument of ``DOCUMENT``). The species collection is recognised as
  ``{col.SPECIES}``, ``"species/"`` / ``'species/'`` and ``@species…``. The shape that passes: the join is a
  ``DOCUMENT()`` assigned to ``stored_species`` (or ``stored_sp``), **the same query** reads it through a gate built by
  ``readable_or_null(doc_var=<that name>)`` placed after the join, and no query reads the raw ``stored_*`` anywhere
  but in its own ``LET … =``. No traversal or edge comparison starts from a stored key (it starts from the gated
  document). Listed with its reason: :data:`_LISTED_SPECIES_JOINS`.
* **Guard B — a stored plan reference followed in AQL.** Every ``DOCUMENT(<edge>._to)`` of a ``follows_plan`` /
  ``run_follows_plan`` edge, and every ``DOCUMENT`` of a stored ``<var>.plan_key`` / ``<var>.nutrient_plan_key``
  (collection ``{col.NUTRIENT_PLANS}``, ``"nutrient_plans/"`` or a ``@…plan…`` bind variable), lands in
  ``stored_plan`` and the same query reads it through a plan gate on ``doc_var="stored_plan"`` placed after it;
  nothing reads ``stored_plan`` raw — or the site is listed (:data:`_LISTED_PLAN_DEREFS`).
* **Guard C — raw writes of rows with owned references.** ``BaseArangoRepository`` verifies
  ``_owned_reference_fields`` on its own create/update path. A raw ``.insert(`` / ``.update(`` through
  ``<db or txn>.collection(col.X)`` — directly or through a local variable — on a collection whose repository
  declares owned references skips that check. The collection set is derived from the repositories (class with a
  non-empty ``_owned_reference_fields`` and ``super().__init__(db, col.X)``); every such write sits in a function that
  calls an ownership check, or is listed with the mechanism that verifies it (:data:`_LISTED_RAW_WRITES`).

**How the source is read (#1456).** Every module is parsed with :mod:`ast`; the AQL scanned is the module's string
literals — constants and f-strings, a placeholder rendered as ``{<expression>}`` — never its comments or docstrings,
so prose explaining a former defect can neither satisfy nor falsify a guard. A *gate* is a name assigned from a gate
call (``readable_or_null``, ``readable_plan_or_null``, ``tenant_union_predicate``,
``tenant_union_with_grants_predicate``) with a constant ``doc_var`` — or an f-string built from such a name — found as
:class:`ast.Assign` nodes. The f-string that *defines* a gate is still scanned: only the gate's own
``(<doc> != null AND {gate} ? <doc> : null)`` form is exempt from the raw-read check. A query reads a join through its
gate when the gate appears in the same literal as a ``{placeholder}`` after the join's ``LET``, inside the same
parenthesised scope (subquery) and before the next ``LET`` of that name - one gate covers one join. AQL keywords are
matched case-insensitively. A listed site is bound to the function holding its query and to a count of dereferences.

What this does not see: a species handle built through a bind variable whose name does not say ``species`` from a
key not named ``species_key`` / ``planned_species_key`` (likewise a plan key not named ``plan_key`` /
``nutrient_plan_key``); a query assembled across function calls or by ``+`` with something other than literals and
names (a ``"…" + GATE + "…"`` chain is read as one query); a gate placeholder that is
present but whose result the query then ignores; a plan edge dereferenced through a traversal
(``OUTBOUND p follows_plan``) rather than ``DOCUMENT``; a raw write whose collection handle crosses a function
boundary. The Python-API species lookups are ``test_stored_species_key_readers_are_decided.py``'s; the cultivar joins
are ``test_cultivar_scope_consistency.py::TestEveryCultivarJoinIsReadUnderTheRowsTenant``'s. The behaviour of the
sites fixed in #3274 is held by ``tests/integration/test_stored_species_and_plan_tenant_scope.py``,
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

#: The calls that build a read gate on a joined document; ``doc_var`` names the document they gate.
_GATE_FUNCTIONS = frozenset(
    {"readable_or_null", "readable_plan_or_null", "tenant_union_predicate", "tenant_union_with_grants_predicate"}
)


def _render(node: ast.JoinedStr) -> str:
    parts = []
    for value in node.values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            parts.append(value.value)
        elif isinstance(value, ast.FormattedValue):
            parts.append("{" + ast.unparse(value.value) + "}")
    return "".join(parts)


def _gate_call_var(node: ast.AST) -> str | None:
    """``doc_var`` of a gate call ``node``, or ``None`` when it is not one."""
    if not isinstance(node, ast.Call):
        return None
    function = node.func
    name = function.id if isinstance(function, ast.Name) else getattr(function, "attr", None)
    if name not in _GATE_FUNCTIONS:
        return None
    for keyword in node.keywords:
        if keyword.arg == "doc_var" and isinstance(keyword.value, ast.Constant):
            return str(keyword.value.value)
    return None


def _assigned_names(target: ast.AST) -> list[str]:
    """``x`` of ``x = …``; the first element of ``x, _ = …`` (what ``tenant_union_predicate`` returns first)."""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Tuple) and target.elts and isinstance(target.elts[0], ast.Name):
        return [target.elts[0].id]
    return []


#: A query, as opposed to an expression: an f-string with a statement keyword is never a gate definition. AQL
#: keywords are case-insensitive, so every keyword this guard matches is too.
_AQL_STATEMENT = re.compile(r"\b(?:FOR|LET|RETURN|FILTER|SORT|LIMIT|COLLECT)\b", re.IGNORECASE)


@cache
def _gates(tree: ast.AST) -> dict[str, frozenset[str]]:
    """``{gate name: its doc_vars}`` of ``tree``.

    A gate is a name assigned from a gate call, or from an f-string without a statement keyword that interpolates a
    gate (the ``? doc : null`` wrapper around a ``tenant_union_predicate`` fragment). Resolved to a fixpoint, so the
    order of definition does not matter. One name may gate several documents (a local ``predicate`` reused per
    function): its doc_vars are a set, which only grows, so the fixpoint terminates. The text of a gate definition
    stays a scanned literal: only the gate's own ``(<doc> != null AND {gate} ? <doc> : null)`` form is exempt from the
    raw-read check (:func:`_raw_reads`), so a definition cannot carry a raw read past the guard.
    """
    assigns = [node for node in ast.walk(tree) if isinstance(node, ast.Assign)]
    gates: dict[str, set[str]] = {}
    changed = True
    while changed:
        changed = False
        for node in assigns:
            doc_vars: set[str] = set()
            if (doc_var := _gate_call_var(node.value)) is not None:
                doc_vars.add(doc_var)
            elif isinstance(node.value, ast.JoinedStr) and not _AQL_STATEMENT.search(_render(node.value)):
                # An expression that wraps a gate (``(doc != null AND {pred} ? doc : null)``), not a query using it.
                for value in node.value.values:
                    if (
                        isinstance(value, ast.FormattedValue)
                        and isinstance(value.value, ast.Name)
                        and value.value.id in gates
                    ):
                        doc_vars |= gates[value.value.id]
            for name in _assigned_names(node.targets[0]):
                known = gates.setdefault(name, set())
                if not doc_vars <= known:
                    known |= doc_vars
                    changed = True
    return {name: frozenset(found) for name, found in gates.items() if found}


def _is_text(node: ast.AST) -> bool:
    return isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str))


def _concatenated(node: ast.BinOp) -> list[ast.AST]:
    """The operands of a ``a + b + c`` chain, left to right."""
    operands: list[ast.AST] = []
    for side in (node.left, node.right):
        if isinstance(side, ast.BinOp) and isinstance(side.op, ast.Add):
            operands.extend(_concatenated(side))
        else:
            operands.append(side)
    return operands


def _text_of(node: ast.AST) -> str:
    if isinstance(node, ast.JoinedStr):
        return _render(node)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return "{" + ast.unparse(node) + "}"


def _owners(tree: ast.AST) -> dict[int, str]:
    """``{id(node): qualname of the function or class enclosing it}``; ``<module>`` at module level."""
    owners: dict[int, str] = {}

    def visit(node: ast.AST, scope: str) -> None:
        for child in ast.iter_child_nodes(node):
            inner = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = child.name if scope == "<module>" else f"{scope}.{child.name}"
            owners[id(child)] = inner
            visit(child, inner)

    visit(tree, "<module>")
    return owners


@dataclass(frozen=True)
class _Query:
    owner: str  # qualname of the function holding the literal, ``<module>`` at module level
    text: str


@cache
def _queries(tree: ast.AST) -> tuple[_Query, ...]:
    """Every string value of ``tree`` — f-strings rendered — and no docstring, bare string or ``doc_var``.

    A ``"…" + NAME + "…"`` chain is one query: it is rendered as one text, the non-literal operands as
    ``{placeholder}``, so a gate spliced in by ``+`` reads like one interpolated into an f-string.
    """
    owners = _owners(tree)
    skipped: set[int] = set()
    chains: list[ast.BinOp] = []
    inner: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and _is_text(node.value):
            skipped.add(id(node.value))
        if isinstance(node, ast.JoinedStr):
            skipped.update(id(value) for value in node.values)
        if isinstance(node, ast.keyword) and node.arg == "doc_var":
            skipped.add(id(node.value))  # the name a gate is built on, not a query
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            chains.append(node)
            inner.update(id(side) for side in (node.left, node.right) if isinstance(side, ast.BinOp))
    queries = []
    for chain in chains:
        if id(chain) in inner or id(chain) in skipped:
            continue
        operands = _concatenated(chain)
        if any(_is_text(operand) for operand in operands):
            queries.append(_Query(owners[id(chain)], "".join(_text_of(operand) for operand in operands)))
            skipped.update(id(operand) for operand in operands)
    for node in ast.walk(tree):
        if id(node) not in skipped and _is_text(node):
            queries.append(_Query(owners[id(node)], _text_of(node)))
    return tuple(queries)


def _aql(tree: ast.AST) -> tuple[str, ...]:
    """The texts of :func:`_queries`."""
    return tuple(query.text for query in _queries(tree))


_PLACEHOLDER = re.compile(r"\{(?P<expression>[^{}]+)\}")


def _gate_placeholders(text: str, gates: dict[str, frozenset[str]]) -> list[tuple[int, int, str]]:
    """``(start, end, doc_var)`` of every gate placeholder in ``text`` - a gate name or an inline gate call."""
    found = []
    for match in _PLACEHOLDER.finditer(text):
        expression = match.group("expression").strip()
        if expression in gates:
            found.extend((match.start(), match.end(), doc_var) for doc_var in gates[expression])
            continue
        try:
            parsed = ast.parse(expression, mode="eval").body
        except SyntaxError:
            continue
        if (doc_var := _gate_call_var(parsed)) is not None:
            found.append((match.start(), match.end(), doc_var))
    return found


def _blank(text: str, spans: Sequence[tuple[int, int]]) -> str:
    """``text`` with every ``(start, end)`` span overwritten by spaces - positions stay where they were."""
    for start, end in sorted(set(spans), reverse=True):
        text = text[:start] + " " * (end - start) + text[end:]
    return text


def _let_of(name: str) -> re.Pattern[str]:
    return re.compile(rf"\bLET\s+{re.escape(name)}\s*=", re.IGNORECASE)


def _scope_end(text: str, position: int) -> int:
    """Where the parenthesised scope (subquery) holding ``position`` closes; the end of ``text`` at top level.

    Placeholders are blanked first, so an inline gate call's own parentheses do not count.
    """
    blanked = _blank(text, [match.span() for match in _PLACEHOLDER.finditer(text)])
    depth = 0
    for index in range(position, len(blanked)):
        if blanked[index] == "(":
            depth += 1
        elif blanked[index] == ")":
            depth -= 1
            if depth < 0:
                return index
    return len(blanked)


def _gated_in_scope(text: str, position: int, doc_var: str, gates: dict[str, frozenset[str]]) -> bool:
    """Whether a gate on ``doc_var`` reads the join at ``position`` - after it, in its own scope, before a rebind.

    The join is anchored at its ``LET <doc_var> =`` (the last one before ``position``; ``position`` itself when there
    is none). The gate must follow that anchor inside the same parenthesised scope and before the next
    ``LET <doc_var> =``, so one gate cannot cover the join of a sibling subquery or of a later rebind.
    """
    lets = [match for match in _let_of(doc_var).finditer(text) if match.start() < position]
    anchor = lets[-1].start() if lets else position
    end = _scope_end(text, anchor)
    rebind = _let_of(doc_var).search(text, position)
    if rebind and rebind.start() < end:
        end = rebind.start()
    return any(anchor < start < end and var == doc_var for start, _end, var in _gate_placeholders(text, gates))


#: The gate's own form, ``(<doc> != null AND {<gate>} ? <doc> : null)`` - its two reads of ``<doc>`` are the gate's.
_GATE_FORM = re.compile(
    r"\(\s*(?P<doc>\w+)\s*!=\s*null\s+AND\s+\{[^{}]+\}\s*\?\s*(?P=doc)\s*:\s*null\s*\)", re.IGNORECASE
)


def _raw_reads(text: str, names: Sequence[str], gates: dict[str, frozenset[str]]) -> list[str]:
    """Every read of one of ``names`` in ``text`` but its own ``LET … =``, the gate placeholders and gate forms.

    A gate form counts only when the placeholder inside it is a gate on the very document it wraps.
    """
    placeholders = _gate_placeholders(text, gates)
    spans = [(start, end) for start, end, _var in placeholders]
    for form in _GATE_FORM.finditer(text):
        if any(
            form.start() < start and end < form.end() and var == form.group("doc") for start, end, var in placeholders
        ):
            spans.append(form.span())
    stripped = _blank(text, spans)
    reads = []
    for name in names:
        for match in re.finditer(rf"\b{re.escape(name)}\b", stripped):
            if re.search(r"\bLET\s+$", stripped[: match.start()], re.IGNORECASE) and re.match(
                r"\s*=", stripped[match.end() :]
            ):
                continue
            reads.append(f"{name}: {stripped[max(0, match.start() - 25) : match.end() + 25].strip()!r}")
    return reads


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
    targets = re.findall(r"\bLET\s+(\w+)\s*=", text[:position], re.IGNORECASE)
    return targets[-1] if targets else None


# ── Guard A: a stored species key followed in AQL ────────────────────────────────────────────────────────────────

#: The species collection as an AQL query spells it: an f-string placeholder, a literal prefix, a bind variable.
_SPECIES_COLLECTION = re.compile(r"\{col\.SPECIES\}|[\"']species/?[\"']|@species\w*\b")
#: A key read from a stored row, not a bind variable: ``p.species_key``, ``edge.planned_species_key``, or the
#: ``{species_key}`` of a shared AQL fragment, which its callers fill with such a field.
_STORED_SPECIES_KEY = re.compile(r"\b\w+\.(?:planned_)?species_key\b|\{species_key\}")
_GATED_SPECIES_TARGETS = ("stored_species", "stored_sp")


@dataclass(frozen=True)
class _SpeciesSite:
    kind: str  # "join" (a DOCUMENT) or "handle" (a CONCAT used as a vertex/id)
    target: str | None  # the LET a join is assigned to
    position: int  # where the site starts in its literal
    context: str  # the AQL around the site, for the failure message


def _names_a_stored_species(arguments: str) -> bool:
    return bool(_SPECIES_COLLECTION.search(arguments) and _STORED_SPECIES_KEY.search(arguments))


def _species_sites(text: str) -> list[_SpeciesSite]:
    """Every place ``text`` turns a stored species key into a species handle."""
    sites: list[_SpeciesSite] = []
    for match in re.finditer(r"\bDOCUMENT\s*\(", text, re.IGNORECASE):
        arguments = _call_arguments(text, match.end() - 1)
        if _names_a_stored_species(arguments):
            sites.append(_SpeciesSite("join", _nearest_let(text, match.start()), match.start(), arguments.strip()))
    for match in re.finditer(r"\bCONCAT\s*\(", text, re.IGNORECASE):
        if re.search(r"\bDOCUMENT\s*\(\s*$", text[: match.start()], re.IGNORECASE):
            continue  # the argument of a DOCUMENT join, counted above
        arguments = _call_arguments(text, match.end() - 1)
        if _names_a_stored_species(arguments):
            lead = text[max(0, match.start() - 30) : match.start()]
            sites.append(_SpeciesSite("handle", None, match.start(), f"{lead}CONCAT({arguments})".strip()))
    return sites


def _species_problems(relative: str, tree: ast.AST) -> list[str]:
    gates = _gates(tree)
    listed = _LISTED_SPECIES_JOINS.get(relative, {})
    problems = []
    for text in _aql(tree):
        for site in _species_sites(text):
            if site.kind == "handle":
                problems.append(
                    f"a stored species key is used as a vertex/id without a DOCUMENT gate: {site.context!r}"
                )
            elif site.target in listed:
                continue
            elif site.target not in _GATED_SPECIES_TARGETS:
                problems.append(f"join assigned to ``{site.target}``: {site.context!r}")
            elif not _gated_in_scope(text, site.position, site.target, gates):
                problems.append(
                    f'``{site.target}`` is not read through ``readable_or_null(doc_var="{site.target}")`` in the '
                    f"same query: {site.context!r}"
                )
        problems.extend(
            f"the raw stored species is read past its gate - {read}"
            for read in _raw_reads(text, _GATED_SPECIES_TARGETS, gates)
        )
    return problems


def _species_population(modules: Sequence[tuple[str, ast.Module]]) -> dict[str, int]:
    return {
        relative: count
        for relative, tree in modules
        if (count := sum(len(_species_sites(text)) for text in _aql(tree)))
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
            "data_access/arango/person_text_repository.py": 1,
            "data_access/arango/calendar_source_repository.py": 2,
            "data_access/arango/garden_plan_repository.py": 1,
            "data_access/arango/plant_identity_repository.py": 1,
            "data_access/arango/plant_instance_repository.py": 2,
            "data_access/arango/plant_state_repository.py": 2,
            "data_access/arango/species_phases.py": 1,
            "data_access/arango/task_repository.py": 2,
        }

    def test_every_stored_species_join_is_read_under_the_rows_tenant(self, modules) -> None:
        problems = {relative: found for relative, tree in modules if (found := _species_problems(relative, tree))}

        assert problems == {}, (
            f"AQL that follows a stored species key unchecked: {problems}. Resolve it as "
            '`LET stored_species = DOCUMENT(...)`, `LET species = <readable_or_null(doc_var="stored_species")>` in '
            "the same query and start every lifecycle walk from `species`, never from the key or the raw "
            "`stored_species` - a stored species_key is no proof the row's tenant may read that species (#3274)."
        )

    def test_the_listed_joins_are_still_there_and_still_gated_their_way(self, modules) -> None:
        by_module = dict(modules)
        for relative, listed in _LISTED_SPECIES_JOINS.items():
            tree = by_module[relative]
            gates = _gates(tree)
            for text in _aql(tree):
                for site in _species_sites(text):
                    if site.target in listed:
                        assert _gated_in_scope(text, site.position, site.target, gates), (
                            f"{relative}: the listed join ``{site.target}`` lost the predicate its listing relies on"
                        )
            targets = {site.target for text in _aql(tree) for site in _species_sites(text)}
            assert set(listed) <= targets, f"{relative}: a listed join is gone - drop it from the list"


def _species_problems_of(source: str) -> list[str]:
    return _species_problems("selftest.py", ast.parse(source))


_SPECIES_GATE = 'G = readable_or_null(doc_var="stored_species")\n'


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
                "not read through",
                id="named-right-never-gated",
            ),
            pytest.param(
                _SPECIES_GATE + 'Q = f"""LET species = {G}\nLET stored_species = DOCUMENT(@species, p.species_key)"""',
                "not read through",
                id="gate-before-the-join",
            ),
            # F-2 (#3274 review): every read of the raw join, not only a field access.
            pytest.param(
                _SPECIES_GATE
                + 'Q = f"""LET stored_species = DOCUMENT(@species, p.species_key) LET species = {G}\n'
                + 'RETURN stored_species.name"""',
                "read past its gate",
                id="raw-field-read",
            ),
            pytest.param(
                _SPECIES_GATE
                + 'Q = f"""LET stored_species = DOCUMENT(@species, p.species_key) LET species = {G}\n'
                + 'FOR lc IN 1..1 OUTBOUND stored_species @@has_lifecycle RETURN lc"""',
                "read past its gate",
                id="raw-traversal-start",
            ),
            pytest.param(
                _SPECIES_GATE
                + 'Q = f"""LET stored_species = DOCUMENT(@species, p.species_key) LET species = {G}\n'
                + 'LET name = stored_species"""',
                "read past its gate",
                id="raw-reassignment",
            ),
            pytest.param(
                'S = readable_or_null(doc_var="stored_sp")\n'
                'Q = f"""LET stored_sp = DOCUMENT(@species, p.species_key) LET sp = {S} RETURN stored_sp"""',
                "read past its gate",
                id="raw-return-stored-sp",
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

    def test_an_inline_gate_call_counts(self) -> None:
        source = (
            'Q = f"""LET stored_species = DOCUMENT(@species, p.species_key)\n'
            'LET species = {readable_or_null(doc_var="stored_species")} RETURN species"""'
        )

        assert _species_problems_of(source) == []

    def test_a_module_with_one_gated_and_one_ungated_query_is_reported(self) -> None:
        """F-3 (#3274 review): the gate is decided per query, not by its presence somewhere in the module."""
        source = (
            _SPECIES_GATE
            + 'GATED = f"""LET stored_species = DOCUMENT(@species, p.species_key) LET species = {G} RETURN species"""\n'
            + 'UNGATED = """LET stored_species = DOCUMENT(@species, q.species_key) RETURN 1"""\n'
        )

        problems = _species_problems_of(source)

        assert len(problems) == 1 and "not read through" in problems[0] and "q.species_key" in problems[0], problems

    def test_a_gate_spliced_in_by_concatenation_counts_and_its_doc_var_is_no_query(self) -> None:
        """``"…" + GATE + "…"`` is one query; the ``doc_var="stored_species"`` constant itself is not a raw read."""
        source = (
            _SPECIES_GATE
            + 'Q = """LET stored_species = DOCUMENT(@species, p.species_key)\nLET species = """ + G + """ RETURN 1"""\n'
        )

        assert _species_problems_of(source) == []

    def test_a_query_using_a_gate_is_not_mistaken_for_a_gate_definition(self) -> None:
        source = _SPECIES_GATE + 'Q = f"""LET stored_species = DOCUMENT(@species, p.species_key) RETURN {G}.x"""\n'

        assert _species_population([("x.py", ast.parse(source))]) == {"x.py": 1}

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


class TestGuardADeltaReview:
    """Blind spots of the per-query gate found in the delta review of b86ed7380 (#3274)."""

    def test_a_gate_definition_does_not_hide_a_raw_read(self) -> None:
        """Finding 1: an f-string interpolating a gate is exempt only for the gate's own ``? doc : null`` form."""
        source = _SPECIES_GATE + 'X = f"stored_species.name, {G}"\n'

        problems = _species_problems_of(source)

        assert len(problems) == 1 and "read past its gate" in problems[0], problems

    def test_the_canonical_gate_form_stays_exempt(self) -> None:
        source = (
            '_P, _ = tenant_union_predicate("", doc_var="stored_species")\n'
            '_GATE = f"(stored_species != null AND {_P} ? stored_species : null)"\n'
        )

        assert _species_problems_of(source) == []

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            pytest.param(
                'Q = """for e in has_lifecycle filter e._from == concat(@species, "/", p.species_key) return e"""',
                "vertex/id",
                id="lowercase-edge-from-concat",
            ),
            pytest.param(
                'Q = """let sp = document(@species, p.species_key) return sp"""',
                "join assigned to ``sp``",
                id="lowercase-document-join",
            ),
            pytest.param(
                _SPECIES_GATE + 'Q = f"""let stored_species = document(@species, p.species_key) return {G}"""',
                None,
                id="lowercase-gated-join-is-clean",
            ),
            pytest.param(
                _SPECIES_GATE
                + 'Q = f"""let stored_species = document(@species, p.species_key) let species = {G}\n'
                + 'for lc in 1..1 outbound stored_species has_lifecycle return lc"""',
                "read past its gate",
                id="lowercase-query-is-no-gate-definition",
            ),
        ],
    )
    def test_keywords_are_matched_case_insensitively(self, source: str, expected: str | None) -> None:
        """Finding 2: AQL keywords are case-insensitive, so the guard's are too."""
        problems = _species_problems_of(source)

        if expected is None:
            assert problems == []
        else:
            assert len(problems) == 1 and expected in problems[0], problems

    def test_a_gate_covers_only_its_own_join(self) -> None:
        """Finding 3: two subqueries, only the second gated - the first join is reported."""
        source = _SPECIES_GATE + (
            'Q = f"""LET a = (FOR p IN plants LET stored_species = DOCUMENT(@species, p.species_key) RETURN 1)\n'
            "LET b = (FOR q IN plants LET stored_species = DOCUMENT(@species, q.species_key)\n"
            '  LET species = {G} RETURN species)"""'
        )

        problems = _species_problems_of(source)

        assert len(problems) == 1 and "p.species_key" in problems[0], problems


# ── Guard B: a stored plan reference followed in AQL ─────────────────────────────────────────────────────────────

_PLAN_EDGE_LOOP = re.compile(
    r"\bFOR\s+(?P<edge>\w+)\s+IN\s+(?:\{col\.(?:RUN_)?FOLLOWS_PLAN\}|(?:run_)?follows_plan\b|@@(?:run_)?follows_plan\w*)",
    re.IGNORECASE,
)
#: The plan collection as an AQL query spells it; a ``@…plan…`` bind variable, but not a bound key (``@plan_key``).
_PLAN_COLLECTION = re.compile(r"\{col\.NUTRIENT_PLANS\}|[\"']nutrient_plans/?[\"']|@@?(?!\w*_key\b)\w*plan\w*")
#: A plan key read from a stored row: ``entry.plan_key``, ``run.nutrient_plan_key``.
_STORED_PLAN_KEY = re.compile(r"\b\w+\.(?:nutrient_)?plan_key\b")


@dataclass(frozen=True)
class _PlanSite:
    target: str | None  # the LET the plan is assigned to
    source: str  # the edge variable or the stored key it was followed from
    position: int


def _plan_derefs(text: str) -> list[_PlanSite]:
    """Every ``DOCUMENT`` of a plan reached through a stored reference in ``text``.

    ``DOCUMENT(<edge>._to)`` of a ``follows_plan`` / ``run_follows_plan`` edge, and ``DOCUMENT`` of the plan
    collection with a stored ``plan_key`` / ``nutrient_plan_key`` (directly or through ``CONCAT``).
    """
    found: list[_PlanSite] = []
    for loop in _PLAN_EDGE_LOOP.finditer(text):
        edge = loop.group("edge")
        # The loop's own body, up to its RETURN: a dereference of the loop variable there is of the plan edge.
        returned = re.search(r"\bRETURN\b", text[loop.end() :], re.IGNORECASE)
        body_end = loop.end() + returned.start() if returned else len(text)
        handles = {edge: (loop.end(), body_end)}
        # The LET that wraps the loop (``LET plan_edge = FIRST(FOR e IN follows_plan …)``) holds the edge after it.
        wrapper = re.search(r"\bLET\s+(\w+)\s*=\s*(?:FIRST\s*\(\s*)?\(?\s*$", text[: loop.start()], re.IGNORECASE)
        if wrapper:
            handles[wrapper.group(1)] = (body_end, len(text))
        for handle, (start, end) in handles.items():
            for deref in re.finditer(
                rf"\bDOCUMENT\s*\(\s*{re.escape(handle)}\._to\s*\)", text[start:end], re.IGNORECASE
            ):
                position = start + deref.start()
                found.append(_PlanSite(_nearest_let(text, position), f"{handle}._to", position))
    for match in re.finditer(r"\bDOCUMENT\s*\(", text, re.IGNORECASE):
        arguments = _call_arguments(text, match.end() - 1)
        key = _STORED_PLAN_KEY.search(arguments)
        if key and _PLAN_COLLECTION.search(arguments):
            found.append(_PlanSite(_nearest_let(text, match.start()), key.group(0), match.start()))
    return found


def _plan_problems(relative: str, tree: ast.AST) -> list[str]:
    gates = _gates(tree)
    listed = _LISTED_PLAN_DEREFS.get(relative, {})
    excused: dict[str, int] = {}
    problems = []
    for owner, text in ((query.owner, query.text) for query in _queries(tree)):
        for site in _plan_derefs(text):
            listing = listed.get(owner)
            if listing and site.target == listing.target and excused.get(owner, 0) < listing.count:
                excused[owner] = excused.get(owner, 0) + 1
                continue
            if site.target != "stored_plan":
                problems.append(f"the plan behind ``{site.source}`` is assigned to ``{site.target}``")
            elif not _gated_in_scope(text, site.position, "stored_plan", gates):
                problems.append(
                    f"``stored_plan`` (from ``{site.source}``) is not read through a plan gate on "
                    'doc_var="stored_plan" in the same query'
                )
        problems.extend(
            f"the raw stored plan is read past its gate - {read}" for read in _raw_reads(text, ("stored_plan",), gates)
        )
    return problems


@dataclass(frozen=True)
class _PlanListing:
    target: str  # the LET the listed dereference is assigned to
    count: int  # how many dereferences of that target the function holds - one more is not excused
    reason: str


#: ``{module: {qualname of the function holding the query: listing}}`` - a listing excuses its own query only.
_LISTED_PLAN_DEREFS: dict[str, dict[str, _PlanListing]] = {
    "data_access/arango/nutrient_plan_repository.py": {
        "ArangoNutrientPlanRepository.get_plant_plan": _PlanListing(
            "plan",
            1,
            "plant-anchored by design; the plan side is its callers' duty (#950) - the caller sweep is the open "
            "remainder of #3274",
        ),
    },
    "data_access/arango/fertilizer_repository.py": {
        "ArangoFertilizerRepository.get_nutrient_plan_usage": _PlanListing(
            "plan",
            1,
            "filters the join itself - `FILTER plan != null AND {plan_scope}` with `plan_scope` built by"
            ' tenant_union_predicate(tenant_key, doc_var="plan"), own ∪ global (#2099)',
        ),
    },
}


class TestGuardB:
    @pytest.fixture(scope="class")
    def modules(self) -> Sequence[tuple[str, ast.Module]]:
        return _app_modules()

    def test_the_scan_finds_the_known_derefs(self, modules) -> None:
        population = {
            relative: sorted(site.source for text in _aql(tree) for site in _plan_derefs(text))
            for relative, tree in modules
            if any(_plan_derefs(text) for text in _aql(tree))
        }

        assert population == {
            "data_access/arango/calendar_source_repository.py": ["plan_edge._to"],
            "data_access/arango/fertilizer_repository.py": ["entry.plan_key"],
            "data_access/arango/nutrient_plan_repository.py": ["e._to"],
            "data_access/arango/planting_run_repository.py": ["run.nutrient_plan_key", "run.nutrient_plan_key"],
            "data_access/arango/tank_repository.py": ["run.nutrient_plan_key"],
        }

    def test_every_stored_plan_reference_is_read_under_the_rows_tenant(self, modules) -> None:
        problems = {relative: found for relative, tree in modules if (found := _plan_problems(relative, tree))}

        assert problems == {}, (
            f"AQL that follows a stored plan reference unchecked: {problems}. Assign it to `stored_plan` and read it "
            'through a gate built on doc_var="stored_plan" in the same query (own or global, the rule of '
            "get_readable_or_raise, readable_plan_or_null) - a reference written before #950 may point at another "
            "tenant's plan (#3274)."
        )

    def test_the_listed_derefs_are_still_there_in_their_functions(self, modules) -> None:
        by_module = dict(modules)
        for relative, listed in _LISTED_PLAN_DEREFS.items():
            for owner, listing in listed.items():
                found = [
                    site.target
                    for query in _queries(by_module[relative])
                    if query.owner == owner
                    for site in _plan_derefs(query.text)
                ]
                assert found.count(listing.target) == listing.count, (
                    f"{relative}::{owner}: expected {listing.count} listed ``{listing.target}`` dereference(s), "
                    f"found {found} - update or drop the listing"
                )

    def test_the_listed_fertilizer_join_still_filters_on_its_predicate(self, modules) -> None:
        tree = dict(modules)["data_access/arango/fertilizer_repository.py"]
        gates = _gates(tree)
        sites = [(text, site) for text in _aql(tree) for site in _plan_derefs(text)]

        assert sites and all(_gated_in_scope(text, site.position, "plan", gates) for text, site in sites)

    def test_the_system_context_plan_gate_reads_under_the_runs_tenant(self, modules) -> None:
        """#3293: the schedule reads have no caller tenant, so their gate names the run's - not a bind, not another row.

        Guard B only sees *that* a ``stored_plan`` gate is there; which tenant it compares against is pinned here.
        """
        tree = dict(modules)["data_access/arango/planting_run_repository.py"]
        calls = [
            node for node in ast.walk(tree) if isinstance(node, ast.Call) and _gate_call_var(node) == "stored_plan"
        ]

        assert calls and all(
            any(
                k.arg == "tenant_expr" and isinstance(k.value, ast.Constant) and k.value.value == "run.tenant_key"
                for k in call.keywords
            )
            for call in calls
        )

    def test_the_tank_plan_read_binds_the_tanks_tenant(self, modules) -> None:
        """#3293: the tank's run, plan and fertilizers are read under the bound caller tenant the tank is pinned to."""
        tree = dict(modules)["data_access/arango/tank_repository.py"]
        texts = [
            query.text
            for query in _queries(tree)
            if query.owner == "ArangoTankRepository.get_active_nutrient_plans" and _plan_derefs(query.text)
        ]

        assert texts and all(
            re.search(r"\btank\.tenant_key\s*==\s*@tenant_key\b", text)
            and re.search(r"\brun\.tenant_key\s*==\s*tank\.tenant_key\b", text)
            # The plan's fertilizers: own or global under the same bound tenant (review SEC-002).
            and re.search(
                r"LET\s+f\s*=\s*DOCUMENT\([^)]*fk\)\)(?:\s*//[^\n]*)*\s*FILTER\s+f\s*!=\s*null\s+AND\s+\{fertilizer_scope\}",
                text,
            )
            for text in texts
        )
        assigned = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and "fertilizer_scope" in _assigned_names(node.targets[0])
            and _gate_call_var(node.value) == "f"
        ]
        assert assigned, 'fertilizer_scope must be built by tenant_union_predicate(tenant_key, doc_var="f")'


def _plan_problems_of(source: str) -> list[str]:
    return _plan_problems("x.py", ast.parse(source))


_PLAN_GATE = 'P = readable_plan_or_null(doc_var="stored_plan")\n'


class TestGuardBSelftest:
    def test_an_ungated_deref_through_a_wrapping_let_is_reported(self) -> None:
        source = (
            'Q = f"""LET plan_edge = FIRST(FOR e IN {col.FOLLOWS_PLAN} FILTER e._from == pi._id RETURN e)\n'
            'LET plan = plan_edge != null ? DOCUMENT(plan_edge._to) : null"""'
        )

        assert _plan_problems_of(source) == ["the plan behind ``plan_edge._to`` is assigned to ``plan``"]

    def test_an_ungated_deref_in_the_loop_body_is_reported(self) -> None:
        source = 'Q = """FOR e IN follows_plan FILTER e._from == @pid LET plan = DOCUMENT(e._to) RETURN plan"""'

        assert _plan_problems_of(source) == ["the plan behind ``e._to`` is assigned to ``plan``"]

    @pytest.mark.parametrize(
        ("source", "key"),
        [
            pytest.param(
                'Q = f"""LET plan = DOCUMENT(CONCAT(\'{col.NUTRIENT_PLANS}/\', run.nutrient_plan_key))"""',
                "run.nutrient_plan_key",
                id="document-concat-placeholder",
            ),
            pytest.param(
                'Q = """LET plan = DOCUMENT(CONCAT(@nutrient_plans, \'/\', run.nutrient_plan_key))"""',
                "run.nutrient_plan_key",
                id="document-concat-bind",
            ),
            pytest.param(
                'Q = """LET plan = DOCUMENT(@plans_col, entry.plan_key)"""',
                "entry.plan_key",
                id="document-bind-collection",
            ),
        ],
    )
    def test_a_stored_plan_key_followed_ungated_is_reported(self, source: str, key: str) -> None:
        """F-4 (#3274 review): a stored plan key is the same reference as the edge."""
        assert _plan_problems_of(source) == [f"the plan behind ``{key}`` is assigned to ``plan``"]

    def test_a_bound_plan_key_is_not_a_stored_one(self) -> None:
        source = 'Q = """LET plan = DOCUMENT(@@plans, @plan_key) RETURN plan"""'

        assert _plan_problems_of(source) == []

    def test_a_named_but_ungated_join_is_reported(self) -> None:
        named = 'Q = """FOR e IN follows_plan LET stored_plan = DOCUMENT(e._to) RETURN 1"""'

        assert len(problems := _plan_problems_of(named)) == 1 and "not read through" in problems[0], problems

    @pytest.mark.parametrize(
        "tail",
        [
            pytest.param("RETURN stored_plan.name", id="field"),
            pytest.param("RETURN stored_plan", id="return"),
            pytest.param("RETURN MERGE(stored_plan, {{x: 1}})", id="merge"),
            pytest.param("LET other = stored_plan", id="reassignment"),
        ],
    )
    def test_each_raw_read_past_the_gate_is_reported(self, tail: str) -> None:
        """F-2 (#3274 review): every read of the raw join, not only a field access."""
        source = (
            _PLAN_GATE
            + 'Q = f"""FOR e IN follows_plan LET stored_plan = DOCUMENT(e._to) LET plan = {P}\n'
            + tail
            + '"""'
        )

        assert len(problems := _plan_problems_of(source)) == 1 and "read past its gate" in problems[0], problems

    def test_a_module_with_one_gated_and_one_ungated_query_is_reported(self) -> None:
        """F-3 (#3274 review): the gate is decided per query."""
        source = (
            _PLAN_GATE
            + 'GATED = f"""FOR e IN follows_plan LET stored_plan = DOCUMENT(e._to) LET plan = {P} RETURN plan"""\n'
            + 'UNGATED = """LET stored_plan = DOCUMENT(@nutrient_plans, run.nutrient_plan_key) RETURN 1"""\n'
        )

        problems = _plan_problems_of(source)

        assert len(problems) == 1 and "run.nutrient_plan_key" in problems[0], problems

    def test_a_gated_deref_a_composite_gate_and_another_edge_are_clean(self) -> None:
        gated = (
            '_P, _ = tenant_union_predicate("", doc_var="stored_plan")\n'
            '_GATE = f"(stored_plan != null AND {_P} ? stored_plan : null)"\n'
            'Q = f"""LET plan_edge = FIRST(FOR e IN {col.FOLLOWS_PLAN} FILTER e._from == pi._id RETURN e)\n'
            "LET stored_plan = plan_edge != null ? DOCUMENT(plan_edge._to) : null\n"
            "LET plan = {_GATE}\n"
            'FOR e IN {col.CONSISTS_OF} LET gp = DOCUMENT(e._to) RETURN gp"""'
        )

        assert _plan_problems_of(gated) == []


class TestGuardBDeltaReview:
    """Blind spots of Guard B found in the delta review of b86ed7380 (#3274)."""

    def test_a_gate_definition_does_not_hide_a_raw_plan_read(self) -> None:
        source = _PLAN_GATE + 'X = f"MERGE(stored_plan, {{}}) {P}"\n'

        problems = _plan_problems_of(source)

        assert len(problems) == 1 and "read past its gate" in problems[0], problems

    def test_a_lowercase_follows_plan_deref_is_reported(self) -> None:
        source = 'Q = """for e in follows_plan filter e._from == @pid let plan = document(e._to) return plan"""'

        assert _plan_problems_of(source) == ["the plan behind ``e._to`` is assigned to ``plan``"]

    def test_a_plan_gate_covers_only_its_own_join(self) -> None:
        source = _PLAN_GATE + (
            'Q = f"""LET a = (FOR r IN runs LET stored_plan = DOCUMENT(@plans_col, r.plan_key) RETURN 1)\n'
            "LET b = (FOR s IN runs LET stored_plan = DOCUMENT(@plans_col, s.plan_key)\n"
            '  LET plan = {P} RETURN plan)"""'
        )

        problems = _plan_problems_of(source)

        assert len(problems) == 1 and "r.plan_key" in problems[0], problems

    def test_a_listed_remainder_excuses_only_its_own_query(self) -> None:
        """Finding 4: a listing names the function holding the query, not just the module and the LET target."""
        source = (
            "class ArangoNutrientPlanRepository:\n"
            "    def get_plant_plan(self):\n"
            '        return """LET plan = DOCUMENT(CONCAT(@nutrient_plans, "/", run.nutrient_plan_key))"""\n'
            "    def a_new_reader(self):\n"
            '        return """LET plan = DOCUMENT(CONCAT(@nutrient_plans, "/", other.nutrient_plan_key))"""\n'
        )

        problems = _plan_problems("data_access/arango/nutrient_plan_repository.py", ast.parse(source))

        assert problems == ["the plan behind ``other.nutrient_plan_key`` is assigned to ``plan``"], problems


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
    "data_access/arango/lifecycle_repository.py:ArangoLifecycleRepository._write_plant_phase": (
        "writes current_phase_key / current_phase_started_at of a stored plant and no reference"
    ),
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
            "data_access/arango/lifecycle_repository.py:ArangoLifecycleRepository._write_plant_phase": False,
            "data_access/arango/planting_run_repository.py:ArangoPlantingRunRepository.start_with_plants": True,
            "data_access/arango/planting_run_repository.py:ArangoPlantingRunRepository.update_entry": True,
            "data_access/arango/watering_log_repository.py:ArangoWateringLogRepository.update_fields": False,
            "data_access/arango/watering_repository.py:ArangoWateringRepository.create": True,
            "data_access/repositories/propagation_repository.py:PropagationRepository.create_event": True,  # #3468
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
