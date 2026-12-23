"""Unit tests for `ExpertiseLevelPage.wait_for_level_settled` (#3317).

The frontend's ``isNavVisible`` fails *open* while the experience level is not
loaded: every nav item is rendered. A "visible at level X" assertion taken in
that window passes for an item of any tier, so the REQ-021 nav tests must not
read the sidebar before the level is proven loaded. These tests pin the signal
the helper reads -- the beginner hint and an expert-only sentinel item -- against
the four DOM states ``Sidebar.tsx`` can be in, and pin that the wait really
waits instead of returning on the fail-open snapshot.
"""

from __future__ import annotations

import pytest

from tests.e2e.pages.expertise_level_page import ExpertiseLevelPage

from .fake_driver import FakeDriver, FakeElement

SIDEBAR = "[data-testid='sidebar']"
HINT = "[data-testid='nav-beginner-hint']"
SENTINEL = "[data-testid='nav-/pflanzenschutz/pests']"

#: What ``Sidebar.tsx`` renders per store state. ``UNKNOWN`` is the fail-open
#: window: the hint shows for the 'beginner' fallback, the sentinel because
#: ``isNavVisible`` returns ``true`` for everything.
UNKNOWN = {SIDEBAR, HINT, SENTINEL}
BEGINNER = {SIDEBAR, HINT}
INTERMEDIATE = {SIDEBAR}
EXPERT = {SIDEBAR, SENTINEL}


class TickingDriver(FakeDriver):
    """Shows one DOM snapshot per evaluation of the settle predicate.

    ``FakeDriver`` only advances on a *missing* selector, which the fail-open
    snapshot never produces (everything is present). Every evaluation of the
    predicate starts with the sidebar lookup, so that lookup is the clock: the
    n-th evaluation reads snapshot n in full, never half of one and half of the
    next.
    """

    evaluations = 0

    @property
    def present(self) -> frozenset[str]:
        return self.states[min(max(self.evaluations - 1, 0), len(self.states) - 1)]

    def find_elements(self, _by: str, value: str) -> list[FakeElement]:
        if value == SIDEBAR:
            self.evaluations += 1
        return [FakeElement(value, driver=self)] if value in self.present else []


def page(*states: set[str]) -> ExpertiseLevelPage:
    return ExpertiseLevelPage(TickingDriver(*states), "http://app.invalid")  # type: ignore[arg-type]


class TestIsLevelSettled:
    @pytest.mark.parametrize(
        ("dom", "settled_as"),
        [
            (UNKNOWN, None),
            (BEGINNER, "beginner"),
            (INTERMEDIATE, "intermediate"),
            (EXPERT, "expert"),
        ],
    )
    def test_each_dom_state_settles_exactly_one_level(
        self, dom: set[str], settled_as: str | None
    ) -> None:
        for level in ExpertiseLevelPage.LEVELS:
            assert page(dom).is_level_settled(level) is (level == settled_as), (
                f"DOM {sorted(dom)} asked for {level!r}"
            )

    def test_the_fail_open_window_settles_no_level(self) -> None:
        """The state the whole helper exists for: everything rendered, nothing known."""
        assert not any(page(UNKNOWN).is_level_settled(lv) for lv in ExpertiseLevelPage.LEVELS)

    def test_an_unmounted_sidebar_settles_no_level(self) -> None:
        """No hint and no sentinel must not read as 'intermediate' before the shell mounts."""
        assert not any(page(set()).is_level_settled(lv) for lv in ExpertiseLevelPage.LEVELS)

    def test_an_unknown_level_name_is_a_usage_error(self) -> None:
        with pytest.raises(ValueError, match="unknown experience level"):
            page(BEGINNER).is_level_settled("novice")


class TestWaitForLevelSettled:
    @pytest.mark.parametrize(
        ("level", "settled"),
        [("beginner", BEGINNER), ("intermediate", INTERMEDIATE), ("expert", EXPERT)],
    )
    def test_waits_out_the_fail_open_window(self, level: str, settled: set[str]) -> None:
        p = page(UNKNOWN, UNKNOWN, settled)
        assert p.wait_for_level_settled(level, timeout=5) is True
        # Returned on the settled snapshot, not on a fail-open one.
        assert p.driver.evaluations == 3  # type: ignore[attr-defined]

    def test_a_level_that_never_loads_times_out_as_false(self) -> None:
        assert page(UNKNOWN).wait_for_level_settled("expert", timeout=1) is False

    def test_the_wrong_level_times_out_as_false(self) -> None:
        """A beginner must not be accepted as the expert the test asked for."""
        assert page(UNKNOWN, BEGINNER).wait_for_level_settled("expert", timeout=1) is False

    def test_an_enabled_module_override_fails_loudly_below_expert(self) -> None:
        """The override renders the sentinel at every level: beginner looks like UNKNOWN."""
        assert page(UNKNOWN).wait_for_level_settled("beginner", timeout=1) is False

    def test_an_unknown_level_name_is_a_usage_error(self) -> None:
        with pytest.raises(ValueError, match="unknown experience level"):
            page(BEGINNER).wait_for_level_settled("novice", timeout=1)


class TestDescribeLevelSignal:
    def test_names_each_fact_the_predicate_reads(self) -> None:
        assert page(BEGINNER).describe_level_signal() == (
            "sidebar: present, beginner hint: present, sentinel /pflanzenschutz/pests: absent"
        )
