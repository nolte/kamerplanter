"""A phase's climate and light targets are read through the one resolver (REQ-003 §3a, F-58 acceptance-6, #3460).

A garden can set own targets. Code that reads the catalogue's profile directly shows or uses the catalogue's value
instead, and nothing fails. The scan finds every function under ``app/`` (migrations aside) that

* names the collection or the edge of the profiles, as a constant of ``collections.py`` or in a string (AQL included),
* uses ``get_requirement_profile``, called or handed on.

Each is decided in :data:`DECIDED`: it lays the garden's values over the profile, or it maintains the catalogue or
moves rows without judging a target. A new reader takes ``PhaseTargetService``.

What it does not see: a traversal of the whole named graph, and a collection name built at run time.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"

_CONSTANTS = frozenset({"REQUIREMENT_PROFILES", "REQUIRES_PROFILE"})
_IN_TEXT = re.compile(r"\b(requirement_profiles|requires_profile)\b")
_READER = "get_requirement_profile"

_RESOLVES = "lays the garden's own values over the profile it reads"
_CATALOGUE = "catalogue maintenance: shows or writes the catalogue's own value"
_ROWS = "declares or removes rows, reads no target"
_REPO = "data_access/arango/lifecycle_repository.py"

DECIDED: dict[tuple[str, str], str] = {
    ("domain/services/phase_target_service.py", "PhaseTargetService.resolve"): _RESOLVES,
    ("domain/services/phase_target_service.py", "PhaseTargetService._view"): _RESOLVES,
    ("data_access/arango/garden_plan_repository.py", "ArangoGardenPlanRepository.load_location_photoperiods"): (
        _RESOLVES + " (effective_photoperiod)"
    ),
    ("domain/services/phase_service.py", "PhaseService.get_requirement_profile"): _CATALOGUE,
    ("api/v1/profiles/router.py", "get_requirement_profile"): _CATALOGUE,
    (_REPO, "_RequirementProfileRepository.__init__"): _CATALOGUE,
    (_REPO, "ArangoLifecycleRepository.get_requirement_profile"): "the read itself, handed to the two owners above",
    (_REPO, "ArangoLifecycleRepository.create_requirement_profile"): _CATALOGUE,
    (_REPO, "ArangoLifecycleRepository.update_requirement_profile"): _CATALOGUE,
    (_REPO, "<module>"): _ROWS,
    (_REPO, "ArangoLifecycleRepository._remove_phase"): _ROWS,
    (_REPO, "ArangoLifecycleRepository._owned_child_ids"): _ROWS,
    (_REPO, "ArangoLifecycleRepository._remove_unreferenced_children"): _ROWS,
    ("data_access/arango/catalogue_duplicate_repository.py", "<module>"): _ROWS,
    ("data_access/arango/collections.py", "<module>"): _ROWS,
    ("domain/engines/tenant_document_check.py", "<module>"): _ROWS,
    ("domain/engines/tenant_erasure_engine.py", "TenantErasureEngine"): _ROWS,
    ("domain/engines/tenant_export_engine.py", "TenantExportEngine"): _ROWS,
}


def _docstrings(tree: ast.AST) -> set[int]:
    """The ids of the string nodes that stand alone as a statement: docstrings and attribute comments."""
    return {
        id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }


def _reads(node: ast.AST, prose: set[int]) -> bool:
    if isinstance(node, ast.Attribute):
        return node.attr in _CONSTANTS or node.attr == _READER
    if isinstance(node, ast.Name):
        return node.id in _CONSTANTS
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in prose:
        return bool(_IN_TEXT.search(node.value)) or node.value == _READER
    return False


def sites_in(source: str) -> set[str]:
    """The qualified names of the functions (else classes, else ``<module>``) of ``source`` that reach a profile."""
    tree = ast.parse(source)
    prose = _docstrings(tree)
    found: set[str] = set()

    def visit(node: ast.AST, owner: tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                visit(child, (*owner, child.name))
                continue
            if _reads(child, prose):
                found.add(".".join(owner) or "<module>")
            visit(child, owner)

    visit(tree, ())
    return found


def scan(root: Path) -> set[tuple[str, str]]:
    return {
        (path.relative_to(root).as_posix(), site)
        for path in root.rglob("*.py")
        if "migrations" not in path.relative_to(root).parts
        for site in sites_in(path.read_text(encoding="utf-8"))
    }


def test_every_reader_of_a_requirement_profile_is_decided() -> None:
    found = scan(APP)

    assert not (found - DECIDED.keys()), (
        f"reads the catalogue's climate and light targets past the garden's own: {sorted(found - DECIDED.keys())}. "
        "Take PhaseTargetService."
    )
    assert not (DECIDED.keys() - found), f"decided but gone, remove: {sorted(DECIDED.keys() - found)}"


def test_the_scan_sees_every_spelling() -> None:
    assert sites_in("class S:\n    def f(self):\n        return self._repo.get_requirement_profile(k)") == {"S.f"}
    assert sites_in("def f(repo):\n    return map(repo.get_requirement_profile, keys)") == {"f"}
    assert sites_in("def f(repo):\n    return getattr(repo, 'get_requirement_profile')(k)") == {"f"}
    assert sites_in("def f():\n    return col.REQUIRES_PROFILE") == {"f"}
    assert sites_in("def f():\n    return f'FOR r IN 1..1 OUTBOUND {x} requires_profile RETURN r'") == {"f"}
    assert sites_in("Q = 'FOR r IN requirement_profiles RETURN r'") == {"<module>"}


def test_prose_is_no_reader() -> None:
    assert sites_in('def f():\n    """Reads requirement_profiles."""\n    return 1  # requires_profile') == set()
