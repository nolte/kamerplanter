"""Lanes that skip a change to the backend's tests may do so only while no test is in the image.

``docker-lint-build.yml`` (build-backend), ``e2e-smoke.yml`` and ``api-docs.yml``
exclude ``src/backend/tests/**`` from their relevance filters. The first two build
the backend image, whose Dockerfile says ``COPY . .``: the exclusion is right
because ``src/backend/.dockerignore`` keeps ``tests`` out of the build context, and
it would become a blind spot the day that line goes. This holds both halves
together, and that nothing shipped in the image imports a test module.

WHAT THIS GUARD DOES NOT SEE: a file under ``tests/`` that shipped code opens by
path. The weekly lane-inputs recordings of these jobs measure that.

No TC-ID: CI configuration is not a user-facing case.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.support.repo_scripts import find_repo_root

_REPO_ROOT = find_repo_root(Path(__file__).resolve())
if _REPO_ROOT is None:  # pragma: no cover — unreachable inside a checkout
    raise RuntimeError("checkout root not found; this guard reads .github/ and cannot run without it")

_BACKEND = _REPO_ROOT / "src" / "backend"
_EXCLUSION = "!src/backend/tests/**"
_LANES = ("docker-lint-build.yml", "e2e-smoke.yml", "api-docs.yml")


def dockerignore_entries(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def path_patterns(node: Any) -> list[str]:
    """Every entry of a ``paths:`` list or of a paths-filter step's ``filters:`` in *node*."""
    if isinstance(node, list):
        return [pattern for child in node for pattern in path_patterns(child)]
    if not isinstance(node, dict):
        return []
    found: list[str] = []
    for key, value in node.items():
        if key == "paths" and isinstance(value, list):
            found += value
        elif key == "filters" and isinstance(value, str):
            found += [pattern for patterns in yaml.safe_load(value).values() for pattern in patterns]
        else:
            found += path_patterns(value)
    return found


def imported_test_modules(source: str) -> list[str]:
    """Every module under ``tests`` that *source* imports."""
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.append(node.module)
    return [name for name in names if name.partition(".")[0] == "tests"]


def test_the_build_context_carries_no_test() -> None:
    entries = dockerignore_entries((_BACKEND / ".dockerignore").read_text())
    assert "tests" in entries, (
        f"src/backend/.dockerignore no longer excludes `tests`, but {', '.join(_LANES)} skip changes there. "
        "Restore the line, or drop the exclusion from those filters."
    )
    assert not [entry for entry in entries if entry.startswith("!")], "a re-inclusion could bring tests back"


@pytest.mark.parametrize("lane", _LANES)
def test_the_exclusion_this_guard_justifies_is_still_there(lane: str) -> None:
    document = yaml.safe_load((_REPO_ROOT / ".github" / "workflows" / lane).read_text())
    assert _EXCLUSION in path_patterns(document), f"{lane} no longer excludes the backend tests; drop it from _LANES"


def test_nothing_in_the_image_imports_a_test_module() -> None:
    files = [path for name in ("app", "scripts") for path in (_BACKEND / name).rglob("*.py")]
    assert len(files) > 500
    offenders = {
        str(path.relative_to(_BACKEND)): found for path in files if (found := imported_test_modules(path.read_text()))
    }
    assert offenders == {}


def test_the_import_sweep_can_go_red() -> None:
    assert imported_test_modules("def f():\n    from tests.support import x\n    import tests.unit.y\n") == [
        "tests.support",
        "tests.unit.y",
    ]
    assert imported_test_modules("import testsuite\nfrom app import tests\n") == []
