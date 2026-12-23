"""A REQ-021 nav read taken before the level has settled proves nothing (#3317).

``useExpertiseLevel.isNavVisible`` fails *open* while the user-preferences fetch
is in flight: the sidebar renders every item. A "visible at level X" assertion
read in that window passes whether or not the item belongs to the tier, and a
"hidden" one fails spuriously. #3314 repaired one such assertion by moving it
below a chain of hidden-waits; four siblings in the same test stayed above it,
and nothing said so, because a vacuous assertion is green.

This guard pins the ordering the page object's ``wait_for_level_settled`` exists
for. In every function of the REQ-021 scenario module, each nav-visibility read
must be preceded by a ``wait_for_level_settled`` call, with no page load between
the two -- a full navigation starts from an empty store and re-opens the window.

Scope and honesty about it: the analysis is lexical (source order within one
function, calls identified by name). It does not follow helpers, loops or
branches, and it cannot tell whether the level passed to the settle call is the
level the test set. It refuses the mistake that was actually made; it is not a
proof of the test's correctness.
"""

from __future__ import annotations

import ast
import pathlib
import textwrap

_SCENARIOS = pathlib.Path(__file__).resolve().parents[1] / "e2e" / "test_req021_experience_level.py"

_NAV_READS = frozenset(
    {"is_nav_item_visible", "wait_for_nav_item_visible", "wait_for_nav_item_hidden"}
)
_SETTLE = "wait_for_level_settled"
#: Calls that load a page, i.e. reset the Redux store the level lives in.
_PAGE_LOAD_NAMES = frozenset(
    {"navigate", "navigate_direct", "refresh", "_set_experience_level", "_login_as"}
)
_PAGE_LOAD_PREFIX = "open_"


def _call_name(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def _is_page_load(name: str) -> bool:
    return name in _PAGE_LOAD_NAMES or name.startswith(_PAGE_LOAD_PREFIX)


def unsettled_nav_reads(source: str) -> tuple[list[str], int]:
    """Return ``(violations, functions_with_nav_reads)`` for a scenario module."""
    violations: list[str] = []
    functions = 0
    for func in ast.walk(ast.parse(source)):
        if not isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        # ``wait_for_level_settled`` answers a timeout with ``False``, so only a
        # call whose result an ``assert`` consumes has settled anything.
        asserted = {
            id(node)
            for stmt in ast.walk(func)
            if isinstance(stmt, ast.Assert)
            for node in ast.walk(stmt.test)
        }
        # Ordered by where each call *ends*: that is evaluation order, also for a
        # chain like ``page.open_x().is_nav_item_visible(...)``, whose two calls
        # start at the same position.
        calls = sorted(
            (
                (node.end_lineno or node.lineno, node.end_col_offset or 0, name, id(node))
                for node in ast.walk(func)
                if isinstance(node, ast.Call) and (name := _call_name(node)) is not None
            ),
        )
        if not any(name in _NAV_READS for _, _, name, _ in calls):
            continue
        functions += 1
        settled = False
        for lineno, _, name, node_id in calls:
            if name == _SETTLE:
                if node_id in asserted:
                    settled = True
                else:
                    violations.append(
                        f"{func.name}:{lineno} {_SETTLE}() is not asserted -- "
                        "a timeout returns False and the reads below run anyway"
                    )
            elif _is_page_load(name):
                settled = False
            elif name in _NAV_READS and not settled:
                violations.append(
                    f"{func.name}:{lineno} {name}() runs before {_SETTLE}() "
                    "(or after a page load that was not settled again)"
                )
    return violations, functions


def test_every_nav_read_follows_a_level_settle() -> None:
    violations, functions = unsettled_nav_reads(_SCENARIOS.read_text(encoding="utf-8"))
    # A guard that finds nothing to inspect is decoration: the module holds the
    # persistence test and the three tier tests.
    assert functions >= 4, f"expected >= 4 functions with nav reads, inspected {functions}"
    assert not violations, (
        "REQ-021 nav reads taken while the nav may still fail open -- call "
        "expertise_page.wait_for_level_settled(<level>) after the page load and "
        "before the read:\n  " + "\n  ".join(violations)
    )


class TestTheGuardItself:
    """The predicate is shown red on the shapes it must refuse."""

    @staticmethod
    def _check(body: str) -> list[str]:
        source = "def test_x(page):\n" + textwrap.indent(textwrap.dedent(body), "    ")
        return unsettled_nav_reads(source)[0]

    def test_refuses_the_shape_of_3317(self) -> None:
        """Visible reads above the hidden chain -- the assertions #3314 left behind."""
        violations = self._check(
            """
            page.navigate("/dashboard")
            assert page.is_nav_item_visible("/kalender")
            assert page.wait_for_nav_item_hidden("/standorte/tanks")
            """
        )
        assert [v.split(" ")[1] for v in violations] == [
            "is_nav_item_visible()",
            "wait_for_nav_item_hidden()",
        ]

    def test_refuses_a_settle_that_comes_after_the_read(self) -> None:
        assert self._check(
            """
            page.navigate("/dashboard")
            assert page.is_nav_item_visible("/kalender")
            assert page.wait_for_level_settled("beginner")
            """
        )

    def test_refuses_a_read_after_an_unsettled_second_page_load(self) -> None:
        assert self._check(
            """
            page.navigate("/dashboard")
            assert page.wait_for_level_settled("beginner")
            page.open_experience_tab()
            assert page.is_nav_item_visible("/kalender")
            """
        )

    def test_refuses_a_settle_whose_result_is_discarded(self) -> None:
        violations = self._check(
            """
            page.navigate("/dashboard")
            page.wait_for_level_settled("beginner")
            assert page.is_nav_item_visible("/kalender")
            """
        )
        assert len(violations) == 2
        assert "is not asserted" in violations[0]

    def test_refuses_a_read_chained_onto_a_page_load(self) -> None:
        assert self._check(
            """
            page.navigate("/dashboard")
            assert page.wait_for_level_settled("beginner")
            assert page.open_experience_tab().is_nav_item_visible("/kalender")
            """
        )

    def test_refuses_a_read_after_a_browser_refresh(self) -> None:
        assert self._check(
            """
            page.navigate("/dashboard")
            assert page.wait_for_level_settled("beginner")
            page.driver.refresh()
            assert page.is_nav_item_visible("/kalender")
            """
        )

    def test_accepts_settle_then_read(self) -> None:
        assert not self._check(
            """
            _set_experience_level(page, "beginner")
            page.navigate("/dashboard")
            assert page.wait_for_level_settled("beginner")
            assert page.is_nav_item_visible("/kalender")
            assert not page.is_nav_item_visible("/standorte/tanks")
            """
        )
