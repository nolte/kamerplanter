"""Unit tests for `ExpertiseLevelPage.wait_for_level_settled` (#3317, #3345).

The frontend's ``isNavVisible`` fails *open* while the experience level is not
loaded: every nav item is rendered. A "visible at level X" assertion taken in
that window passes for an item of any tier, so the REQ-021 nav tests must not
read the sidebar before the level is proven loaded. These tests pin the signal
the helper reads -- the beginner hint and an expert-only sentinel item -- against
the four DOM states ``Sidebar.tsx`` can be in, and pin that the wait really
waits instead of returning on the fail-open snapshot.

The form-field tests need the same proof with the E2E force-enable override in
place, which renders most expert nav items at every level. ``TestTheSentinel``
pins that the sentinel is not one of them, against the two files that decide it.
"""

from __future__ import annotations

import ast
import pathlib
import re

import pytest

from tests.e2e.pages.expertise_level_page import ExpertiseLevelPage

from .fake_driver import FakeDriver, FakeElement

SIDEBAR = "[data-testid='sidebar']"
HINT = "[data-testid='nav-beginner-hint']"
SENTINEL = "[data-testid='nav-/phasen/definitionen']"
#: Expert as well, but force-enabled by the E2E override -- rendered at every level.
OVERRIDDEN = "[data-testid='nav-/pflanzenschutz/pests']"

_REPO = pathlib.Path(__file__).resolve().parents[2]
_CONFTEST = _REPO / "tests" / "e2e" / "conftest.py"
_CATALOG = _REPO / "src" / "frontend" / "src" / "config" / "moduleCatalog.ts"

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

    @pytest.mark.parametrize(
        ("dom", "settled_as"),
        [
            (UNKNOWN, None),
            (BEGINNER, "beginner"),
            (INTERMEDIATE, "intermediate"),
            (EXPERT, "expert"),
        ],
    )
    def test_the_force_enable_override_does_not_blur_the_levels(
        self, dom: set[str], settled_as: str | None
    ) -> None:
        """What the field tests see: every overridden module's item, at every level (#3345)."""
        for level in ExpertiseLevelPage.LEVELS:
            assert page(dom | {OVERRIDDEN}).is_level_settled(level) is (level == settled_as), (
                f"DOM {sorted(dom | {OVERRIDDEN})} asked for {level!r}"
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

    def test_an_unknown_level_name_is_a_usage_error(self) -> None:
        with pytest.raises(ValueError, match="unknown experience level"):
            page(BEGINNER).wait_for_level_settled("novice", timeout=1)


class TestDescribeLevelSignal:
    def test_names_each_fact_the_predicate_reads(self) -> None:
        assert page(BEGINNER).describe_level_signal() == (
            "sidebar: present, beginner hint: present, sentinel /phasen/definitionen: absent"
        )


def _force_enabled_modules() -> set[str]:
    """``conftest._E2E_TOGGLEABLE_MODULES``, read without importing the browser harness."""
    for node in ast.parse(_CONFTEST.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "_E2E_TOGGLEABLE_MODULES" for t in node.targets
        ):
            return set(ast.literal_eval(node.value))
    raise AssertionError(f"_E2E_TOGGLEABLE_MODULES not found in {_CONFTEST}")


#: ``key: def('key', 'category', 'level', core, ['/path', ...]`` -- the closing
#: bracket is followed by ``, true`` when the module needs the smart-home opt-in.
_MODULE = re.compile(
    r"^  (?P<key>\w+): def\(\s*'\w+',\s*'\w+',\s*'(?P<level>\w+)',\s*(?P<core>true|false),"
    r"\s*\[(?P<paths>.*?)\](?P<smart_home>,\s*true)?,?\s*\)",
    re.MULTILINE | re.DOTALL,
)


def _owning_module(path: str) -> re.Match[str]:
    """The catalog entry whose longest nav path covers *path* (``findModuleByPath``)."""
    owners = [
        (len(prefix), module)
        for module in _MODULE.finditer(_CATALOG.read_text(encoding="utf-8"))
        for prefix in re.findall(r"'(/[^']*)'", module["paths"])
        if path == prefix or path.startswith(f"{prefix}/")
    ]
    assert owners, f"no module in {_CATALOG} owns {path}"
    return max(owners, key=lambda owner: owner[0])[1]


class TestTheSentinel:
    """The two facts outside the page object that make the sentinel tell levels apart."""

    def test_only_the_expert_level_renders_it(self) -> None:
        module = _owning_module(ExpertiseLevelPage.LEVEL_SENTINEL_PATH)
        assert (module["level"], module["core"], module["smart_home"]) == (
            "expert",
            "false",
            None,
        ), f"sentinel module {module['key']!r} is not decided by the expert level alone"

    def test_the_force_enable_override_does_not_reach_it(self) -> None:
        """Otherwise a loaded intermediate would silently settle as expert."""
        enabled = _force_enabled_modules()
        module = _owning_module(ExpertiseLevelPage.LEVEL_SENTINEL_PATH)
        assert module["key"] not in enabled, (
            f"the E2E override force-enables {module['key']!r}: "
            f"{ExpertiseLevelPage.LEVEL_SENTINEL_PATH} is rendered at every level and no longer "
            "proves one -- pick an expert module outside _E2E_TOGGLEABLE_MODULES"
        )

    def test_the_lookup_sees_an_overridden_module(self) -> None:
        """Not vacuous: the sentinel #3317 used is found, and found force-enabled."""
        assert _owning_module("/pflanzenschutz/pests")["key"] in _force_enabled_modules()
