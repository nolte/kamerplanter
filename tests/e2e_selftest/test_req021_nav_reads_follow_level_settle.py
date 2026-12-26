"""A REQ-021 visibility read taken before the level has settled proves nothing (#3317, #3345).

While the user-preferences fetch is in flight, ``useExpertiseLevel`` answers with
a fallback, and the two kinds of read are wrong in opposite directions:

* **nav items** -- ``isNavVisible`` fails *open*: the sidebar renders every item.
  "Visible at level X" passes whether or not the item belongs to the tier (#3317).
* **form fields** -- ``isFieldVisible`` falls back to *beginner*: every tiered
  field is absent. "Hidden at level X" passes just as blindly (#3345). The
  show-all-fields toggle is rendered for every level but expert, so it belongs to
  this group.

#3314 repaired one such assertion by moving it below a chain of hidden-waits;
four siblings in the same test stayed above it, and nothing said so, because a
vacuous assertion is green.

This guard pins the ordering the page object's ``wait_for_level_settled`` exists
for. In every function of the REQ-021 scenario module, each of these reads must
be preceded by an asserted ``wait_for_level_settled`` call, with no page load
between the two -- a full navigation starts from an empty store and re-opens the
window. Opening a dialog is not a page load: the store survives it.

Scope and honesty about it: the analysis is lexical (source order within one
function, calls identified by name). It does not follow helpers, aliases, loops
or branches, and it cannot tell whether the level passed to the settle call is
the level the test set. It refuses the mistakes that were actually made; it is
not a proof of the test's correctness.
"""

from __future__ import annotations

import ast
import pathlib
import textwrap
from collections import Counter
from typing import NamedTuple

import pytest

_SCENARIOS = pathlib.Path(__file__).resolve().parents[1] / "e2e" / "test_req021_experience_level.py"

_NAV_READS = frozenset(
    {"is_nav_item_visible", "wait_for_nav_item_visible", "wait_for_nav_item_hidden"}
)
_FIELD_READS = frozenset(
    {
        "is_form_field_visible",
        "wait_for_form_field_visible",
        "get_visible_form_field_names",
        "is_show_all_fields_visible",
    }
)
_SETTLE = "wait_for_level_settled"
#: Calls that load a page, i.e. reset the Redux store the level lives in.
_PAGE_LOAD_NAMES = frozenset(
    {"navigate", "navigate_direct", "refresh", "_set_experience_level", "_login_as"}
)
_PAGE_LOAD_PREFIX = "open_"
#: ``open_*`` calls that click a button on the loaded page instead.
_DIALOG_OPENERS = frozenset({"open_species_create_dialog", "open_planting_run_create_dialog"})
#: Page loads on the raw driver. Their names are too common to match on any
#: receiver (``dict.get``), so the receiver must be a driver by name.
_DRIVER_LOADS = frozenset({"get", "back", "forward"})
_DRIVER_NAMES = frozenset({"driver", "browser"})


class Inspection(NamedTuple):
    violations: list[str]
    #: Function name -> number of reads found in it, per kind.
    nav_reads: Counter[str]
    field_reads: Counter[str]


def _last_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


def _is_page_load(call: ast.Call, name: str) -> bool:
    if name in _DRIVER_LOADS:
        return isinstance(call.func, ast.Attribute) and (
            _last_name(call.func.value) in _DRIVER_NAMES
        )
    if name in _DIALOG_OPENERS:
        return False
    return name in _PAGE_LOAD_NAMES or name.startswith(_PAGE_LOAD_PREFIX)


def _implied_true(test: ast.expr) -> list[ast.expr]:
    """The sub-expressions an ``assert test`` that passed proves truthy.

    The expression itself, and through ``and`` its operands. Not through ``not``
    (proves the opposite), ``or`` (proves one of them) or anything else.
    """
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        return [leaf for value in test.values for leaf in _implied_true(value)]
    return [test]


def unsettled_level_reads(source: str) -> Inspection:
    """Inspect a scenario module for level-dependent reads above the settle."""
    violations: list[str] = []
    nav_reads: Counter[str] = Counter()
    field_reads: Counter[str] = Counter()
    for func in ast.walk(ast.parse(source)):
        if not isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        # ``wait_for_level_settled`` answers a timeout with ``False``, so only a
        # call an ``assert`` proves truthy has settled anything.
        proven = {
            id(leaf)
            for stmt in ast.walk(func)
            if isinstance(stmt, ast.Assert)
            for leaf in _implied_true(stmt.test)
        }
        # Ordered by where each call *ends*: that is evaluation order, also for a
        # chain like ``page.open_x().is_nav_item_visible(...)``, whose two calls
        # start at the same position.
        calls = sorted(
            (node for node in ast.walk(func) if isinstance(node, ast.Call)),
            key=lambda node: (node.end_lineno or node.lineno, node.end_col_offset or 0),
        )
        nav_reads[func.name] += sum(_last_name(c.func) in _NAV_READS for c in calls)
        field_reads[func.name] += sum(_last_name(c.func) in _FIELD_READS for c in calls)
        if not nav_reads[func.name] and not field_reads[func.name]:
            continue
        settled = False
        for call in calls:
            name = _last_name(call.func)
            if name is None:
                continue
            if name == _SETTLE:
                if id(call) in proven:
                    settled = True
                else:
                    violations.append(
                        f"{func.name}:{call.end_lineno} {_SETTLE}() is not asserted to be true -- "
                        "a timeout returns False and the reads below run anyway"
                    )
            elif _is_page_load(call, name):
                settled = False
            elif name in _NAV_READS | _FIELD_READS and not settled:
                violations.append(
                    f"{func.name}:{call.end_lineno} {name}() runs before {_SETTLE}() "
                    "(or after a page load that was not settled again)"
                )
    return Inspection(violations, +nav_reads, +field_reads)


def test_every_level_dependent_read_follows_a_level_settle() -> None:
    found = unsettled_level_reads(_SCENARIOS.read_text(encoding="utf-8"))
    # A guard that finds nothing to inspect is decoration. Nav: the persistence
    # test and the three tier tests. Fields: three species-dialog tests, three
    # planting-run ones, three for the show-all toggle.
    assert len(found.nav_reads) >= 4, f"functions with nav reads: {dict(found.nav_reads)}"
    assert len(found.field_reads) >= 9, f"functions with field reads: {dict(found.field_reads)}"
    assert found.field_reads.total() >= 39, f"field reads: {dict(found.field_reads)}"
    assert not found.violations, (
        "REQ-021 visibility reads taken while the level may still be a fallback -- call "
        "expertise_page.wait_for_level_settled(<level>) after the page load and "
        "before the read:\n  " + "\n  ".join(found.violations)
    )


class TestTheGuardItself:
    """The predicate is shown red on the shapes it must refuse."""

    @staticmethod
    def _check(body: str) -> list[str]:
        source = "def test_x(page):\n" + textwrap.indent(textwrap.dedent(body), "    ")
        return unsettled_level_reads(source).violations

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
        assert "is not asserted to be true" in violations[0]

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

    @pytest.mark.parametrize("read", sorted(_FIELD_READS))
    def test_refuses_the_shape_of_3345(self, read: str) -> None:
        """A field read with nothing but the dialog opening above it."""
        violations = self._check(
            f"""
            _set_experience_level(page, "beginner")
            page.open_species_list()
            page.open_species_create_dialog()
            assert not page.{read}("root_type")
            """
        )
        assert [v.split(" ")[1] for v in violations] == [f"{read}()"]

    def test_refuses_a_field_read_after_an_unsettled_second_page_load(self) -> None:
        assert self._check(
            """
            assert page.wait_for_level_settled("beginner")
            page.open_planting_run_list()
            page.open_planting_run_create_dialog()
            assert not page.is_form_field_visible("run_type")
            """
        )

    @pytest.mark.parametrize(
        "load",
        [
            "page.driver.get(url)",
            "driver.get(url)",
            "browser.get(url)",
            "page.driver.back()",
            "page.driver.forward()",
        ],
    )
    def test_refuses_a_read_after_a_raw_driver_page_load(self, load: str) -> None:
        violations = self._check(
            f"""
            page.navigate("/dashboard")
            assert page.wait_for_level_settled("beginner")
            {load}
            assert page.is_nav_item_visible("/kalender")
            """
        )
        assert [v.split(" ")[1] for v in violations] == ["is_nav_item_visible()"]

    @pytest.mark.parametrize(
        "statement",
        [
            'assert not page.wait_for_level_settled("beginner")',
            'assert ready or page.wait_for_level_settled("beginner")',
            'assert page.wait_for_level_settled("beginner") or ready',
            'assert not (ready and page.wait_for_level_settled("beginner"))',
            'assert page.wait_for_level_settled("beginner") is False',
            'assert [page.wait_for_level_settled("beginner")]',
        ],
    )
    def test_refuses_an_assert_that_does_not_prove_the_settle(self, statement: str) -> None:
        violations = self._check(
            f"""
            page.navigate("/dashboard")
            {statement}
            assert page.is_nav_item_visible("/kalender")
            """
        )
        assert len(violations) == 2
        assert "is not asserted to be true" in violations[0]
        assert "is_nav_item_visible() runs before" in violations[1]

    def test_accepts_a_settle_joined_with_and(self) -> None:
        assert not self._check(
            """
            page.navigate("/dashboard")
            assert ready and page.wait_for_level_settled("beginner")
            assert page.is_nav_item_visible("/kalender")
            """
        )

    def test_accepts_a_dialog_opened_after_the_settle(self) -> None:
        """Neither opening a dialog nor ``dict.get`` resets the store."""
        assert not self._check(
            """
            page.open_species_list()
            assert page.wait_for_level_settled("beginner")
            page.open_species_create_dialog()
            labels.get("root_type")
            assert not page.is_form_field_visible("root_type")
            """
        )
