"""Guard (#3402): nobody reads a species' phase duration or harvest permission off the shared template.

``get_entries_for_sequence`` returns the template. A species may deviate from it on its binding, and
:mod:`app.domain.engines.phase_entry_overrides` is the one owner of that rule. A function that takes the template's
entries and reads ``override_duration_days`` or ``allows_harvest`` from them would show every species the shared value -
the state of #3402 before the overrides. Order and keys may be read from the template: an override changes neither.

The scan is per function and by name: it does not follow an entry handed to another function.
"""

from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"
_LAYERS = ("domain", "api", "mcp_server", "tasks")
_VALUES = {"override_duration_days", "allows_harvest"}

#: Functions that read the template on purpose.
ALLOWED = {
    # The owner of the rule.
    ("domain/engines/phase_entry_overrides.py", "entries_of_species"),
    # Serves the template itself without a species, the effective entries with one.
    ("domain/services/phase_sequence_service.py", "get_full_sequence"),
    # One template row for many species; lays each species' override over it through ``effective_entry_values``.
    ("domain/services/phase_sequence_service.py", "get_species_for_definition"),
}


def template_value_readers(source: str) -> set[str]:
    """Functions in ``source`` that call ``get_entries_for_sequence`` and read a value an override can change."""
    found = set()
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        attributes = {node.attr for node in ast.walk(function) if isinstance(node, ast.Attribute)}
        if "get_entries_for_sequence" in attributes and attributes & _VALUES:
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
    good = "def f(repo, seq):\n    return [e.key for e in repo.get_entries_for_sequence(seq.key)]\n"
    assert template_value_readers(bad) == {"f"}
    assert template_value_readers(good) == set()
