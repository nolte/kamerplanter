"""#3172: every continuous-aggregate refresh under ``app/`` goes through ``refresh_aggregate_bounded``.

A ``refresh_continuous_aggregate`` whose window reaches before the retention of the aggregate's
source level rebuilds the buckets there from rows the retention already dropped -- and deletes
every tenant's hourly (and, one level up, daily) history in that range. The bound lives in one
place, :mod:`app.data_access.timescale.aggregate_refresh`; this guard holds that nothing reaches
past it.

The predicate, read from the parse tree of every ``*.py`` under ``app/`` (comments are not nodes,
docstrings are skipped explicitly): a call whose function is named ``refresh_continuous_aggregate``
(``x.refresh_continuous_aggregate(...)`` or a bare name), or a string constant -- the SQL a cursor
executes, including the literal parts of an f-string -- that contains it. In ``*.sql`` files under
``app/`` (the Timescale migrations, run in autocommit mode) the SQL comments are stripped and a call
``refresh_continuous_aggregate(`` is looked for. Only ``data_access/timescale/aggregate_refresh.py``
may carry a site, and it carries exactly one.

Spellings this does not see: a name assembled at runtime from pieces (``"refresh_" + suffix``), SQL
read from a file outside ``app/``, and a refresh issued by the TimescaleDB policies themselves
(``add_continuous_aggregate_policy`` windows of 3 hours / 3 days, migration 002, far inside the
retention).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"
_NAME = "refresh_continuous_aggregate"
_OWNER = "data_access/timescale/aggregate_refresh.py"
_SQL_CALL = re.compile(rf"\b{_NAME}\s*\(", re.IGNORECASE)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """``id`` of every docstring constant (first statement of a module, class or function)."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                ids.add(id(first.value))
    return ids


def _python_sites(source: str) -> list[int]:
    """Line numbers of refresh calls and of non-docstring string constants naming the procedure."""
    tree = ast.parse(source)
    docstrings = _docstring_nodes(tree)
    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
            if name == _NAME:
                lines.add(node.lineno)
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings
            and _NAME in node.value.lower()
        ):
            lines.add(node.lineno)
    return sorted(lines)


def _strip_comments(sql: str) -> str:
    """Remove ``--`` line comments and ``/* */`` block comments, keeping the line structure."""
    without_blocks = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), sql, flags=re.DOTALL)
    return "\n".join(line.split("--", 1)[0] for line in without_blocks.splitlines())


def _sql_sites(sql: str) -> list[int]:
    code = _strip_comments(sql)
    return [code.count("\n", 0, m.start()) + 1 for m in _SQL_CALL.finditer(code)]


def _sweep() -> dict[str, list[int]]:
    sites: dict[str, list[int]] = {}
    for path in sorted(APP.rglob("*.py")):
        found = _python_sites(path.read_text(encoding="utf-8"))
        if found:
            sites[path.relative_to(APP).as_posix()] = found
    for path in sorted(APP.rglob("*.sql")):
        found = _sql_sites(path.read_text(encoding="utf-8"))
        if found:
            sites[path.relative_to(APP).as_posix()] = found
    return sites


def test_only_the_bounded_helper_refreshes_an_aggregate() -> None:
    sites = _sweep()
    outside = {path: lines for path, lines in sites.items() if path != _OWNER}

    assert not outside, (
        "refresh a continuous aggregate through refresh_aggregate_bounded() in "
        f"app/{_OWNER}, never directly -- an unbounded window deletes every tenant's history (#3172): {outside}"
    )
    # Not vacuous: the sweep sees the owner's own call.
    assert len(sites.get(_OWNER, [])) == 1, f"the sweep saw {sites.get(_OWNER)} sites in the owner, expected one"


# -- non-vacuity -----------------------------------------------------------------


def test_the_python_predicate_sees_every_spelling_it_claims() -> None:
    planted = (
        '"""Docstring naming refresh_continuous_aggregate is prose."""\n'
        "def a(conn):\n"
        '    conn.execute("CALL refresh_continuous_aggregate(%s, NULL, NULL)")\n'
        "def b(conn, view):\n"
        "    conn.execute(f\"CALL REFRESH_CONTINUOUS_AGGREGATE('{view}', NULL, NULL)\")\n"
        "def c(db):\n"
        "    db.refresh_continuous_aggregate('sensor_hourly', None, None)\n"
        "def d():\n"
        '    """Only a docstring: refresh_continuous_aggregate."""\n'
        "    # refresh_continuous_aggregate in a comment\n"
        '    return "refresh_aggregate_bounded"\n'
    )

    assert _python_sites(planted) == [3, 5, 7]


def test_the_sql_predicate_ignores_comments_and_sees_a_call() -> None:
    planted = (
        "-- CALL refresh_continuous_aggregate('sensor_hourly', NULL, NULL);\n"
        "/* refresh_continuous_aggregate(\n   in a block */\n"
        "SELECT 1;\n"
        "CALL refresh_continuous_aggregate('sensor_hourly', NULL, NULL);\n"
    )

    assert _sql_sites(planted) == [5]
