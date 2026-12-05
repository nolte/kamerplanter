"""Guard against FastAPI lazy route builds colliding with autouse ``freeze_time`` (#3168).

FastAPI builds route dependants and Pydantic schemas lazily on first use. When
an API test module defines a function-scoped ``autouse=True`` ``freeze_time``
fixture and runs standalone, ``freezegun`` replaces ``datetime.date`` with
``FakeDate`` before routes are built, failing Pydantic schema generation for
``date`` query parameters.

``tests/api/conftest.py`` must expose a session-scoped ``autouse=True`` fixture
that builds the app's OpenAPI/route schemas before any function-scoped
``freeze_time`` fixture executes.
"""

from __future__ import annotations

import ast
from pathlib import Path

_TESTS_ROOT = Path(__file__).resolve().parents[2]
_API_CONFTEST = _TESTS_ROOT / "api" / "conftest.py"
_API_TESTS_DIR = _TESTS_ROOT / "api"


def _is_autouse_session_fixture(node: ast.FunctionDef) -> bool:
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        func = decorator.func
        is_fixture = (isinstance(func, ast.Name) and func.id == "fixture") or (
            isinstance(func, ast.Attribute) and func.attr == "fixture"
        )
        if not is_fixture:
            continue
        kw = {k.arg: k.value for k in decorator.keywords if k.arg is not None}
        autouse = isinstance(kw.get("autouse"), ast.Constant) and kw["autouse"].value is True
        scope = isinstance(kw.get("scope"), ast.Constant) and kw["scope"].value == "session"
        if autouse and scope:
            return True
    return False


def test_api_conftest_builds_routes_at_session_start() -> None:
    """``tests/api/conftest.py`` must build FastAPI routes in a session autouse fixture."""
    source = _API_CONFTEST.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(_API_CONFTEST))

    session_autouse_fns = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and _is_autouse_session_fixture(node)
    ]
    assert session_autouse_fns, (
        "tests/api/conftest.py must define a session-scoped autouse=True fixture "
        "to build FastAPI routes before any function-scoped freeze_time fixture runs (#3168)"
    )

    calls_openapi = any(
        isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) and child.func.attr == "openapi"
        for fn in session_autouse_fns
        for child in ast.walk(fn)
    )
    assert calls_openapi, (
        "Session-scoped autouse fixture in tests/api/conftest.py must call app.openapi() "
        "so route dependants are built against real datetime.date (#3168)"
    )


def test_api_freeze_time_files_do_not_freeze_at_module_or_session_scope() -> None:
    """API tests using ``freeze_time`` must not freeze before the session route build runs."""
    freeze_files = [
        path for path in sorted(_API_TESTS_DIR.glob("test_*.py")) if "freeze_time" in path.read_text(encoding="utf-8")
    ]
    assert freeze_files, "Expected at least test_bed_rotation_api.py to use freeze_time"

    for path in freeze_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call):
                    continue
                kw = {k.arg: k.value for k in decorator.keywords if k.arg is not None}
                scope = kw.get("scope")
                if isinstance(scope, ast.Constant) and scope.value in {"session", "package", "module"}:
                    body_src = ast.get_source_segment(path.read_text(encoding="utf-8"), node) or ""
                    assert "freeze_time" not in body_src, (
                        f"{path.name}:{node.lineno} freezes time at {scope.value!r} scope, "
                        "which runs before or alongside session route construction (#3168)"
                    )
