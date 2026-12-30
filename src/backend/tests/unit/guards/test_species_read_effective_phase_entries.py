"""Guard (#3402): nobody reads a species' phase duration or harvest permission off the shared template.

``get_entries_for_sequence`` returns the template. A species may deviate from it on its binding, and
:mod:`app.domain.engines.phase_entry_overrides` is the one owner of that rule. A function that takes the template's
entries and reads ``override_duration_days`` or ``allows_harvest`` from them would show every species the shared value -
the state of #3402 before the overrides. Order and keys may be read from the template: an override changes neither.

A repository can also read the values in AQL, so ``entry.allows_harvest`` inside a query string counts as a read.

The scan is per function and by name: it does not follow an entry handed to another function, nor see a query that
returns the whole entry document.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"
_LAYERS = ("domain", "data_access", "api", "mcp_server", "tasks")
_VALUES = {"override_duration_days", "allows_harvest"}
_IN_AQL = re.compile(rf"\.({'|'.join(sorted(_VALUES))})\b")

#: Functions that read the template on purpose.
ALLOWED = {
    # The owner of the rule.
    ("domain/engines/phase_entry_overrides.py", "entries_of_species"),
    # Serves the template itself without a species, the effective entries with one.
    ("domain/services/phase_sequence_service.py", "get_full_sequence"),
    # One template row for many species; lays each species' override over it through ``effective_entry_values``.
    ("domain/services/phase_sequence_service.py", "get_species_for_definition"),
    # Copies the template into a new sequence.
    ("data_access/arango/phase_sequence_repository.py", "clone_sequence"),
    # Reads the binding's overrides in the same query; ``_source`` lays them over through ``effective_entry_values``.
    ("data_access/arango/plant_state_repository.py", "_plants"),
    # Joins the template's entries and the binding's overrides into one row; ``with_effective_phases`` in the same
    # module lays them over through ``effective_entry_values`` before a repository returns the row (#3433).
    ("data_access/arango/species_phases.py", "SPECIES_PHASES"),
}


def _reads_in_aql(tree: ast.AST) -> bool:
    return any(
        isinstance(node, ast.Constant) and isinstance(node.value, str) and _IN_AQL.search(node.value)
        for node in ast.walk(tree)
    )


def template_value_readers(source: str) -> set[str]:
    """Functions in ``source`` that read a value an override can change, off the template.

    Off the entries of ``get_entries_for_sequence``, or in an AQL string; a query held in a module constant is reported
    under the constant's name.
    """
    tree = ast.parse(source)
    found = {
        ast.unparse(target)
        for node in tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign) and _reads_in_aql(node)
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
    }
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        attributes = {node.attr for node in ast.walk(function) if isinstance(node, ast.Attribute)}
        if ("get_entries_for_sequence" in attributes and attributes & _VALUES) or _reads_in_aql(function):
            found.add(function.name)
    return found


def test_no_other_function_reads_template_values() -> None:
    found = {
        (path.relative_to(APP).as_posix(), name)
        for layer in _LAYERS
        for path in (APP / layer).rglob("*.py")
        for name in template_value_readers(path.read_text(encoding="utf-8"))
    }
    assert found == ALLOWED


def test_the_scan_sees_the_shape_it_forbids() -> None:
    bad = "def f(repo, seq):\n    return [e.allows_harvest for e in repo.get_entries_for_sequence(seq.key)]\n"
    aql = 'def f(db):\n    return db.aql.execute(f"FOR e IN {ENTRIES} RETURN e.allows_harvest")\n'
    constant = '_QUERY = "FOR e IN phase_sequence_entries RETURN e.override_duration_days"\n'
    good = "def f(repo, seq):\n    return [e.key for e in repo.get_entries_for_sequence(seq.key)]\n"
    assert template_value_readers(bad) == {"f"}
    assert template_value_readers(aql) == {"f"}
    assert template_value_readers(constant) == {"_QUERY"}
    assert template_value_readers(good) == set()
