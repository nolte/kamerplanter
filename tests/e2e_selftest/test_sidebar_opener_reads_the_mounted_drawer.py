"""``ensure_sidebar_open`` never closes a drawer that mounts while it looks.

``ensure_sidebar_open`` asked "is the paper visible?" and then "is there a sidebar?".
On a desktop the drawer mounts open. When the shell mounted between the two reads, the
first said "not open" and the second "present", so the helper clicked the toggle, closed
the open drawer and waited for a paper that never came back (e2e-smoke on develop,
2026-12-31: ``test_site_list_page_loads``; the screenshot shows the drawer closed).

The drawer below mounts before a chosen read. ``navigate_via_sidebar`` first waits for it, so a
late shell is neither toggled nor passed by with a URL navigation.
"""

from __future__ import annotations

import pytest

from tests.e2e.pages.base_page import BasePage


class _Paper:
    def __init__(self, driver: _MountingShell) -> None:
        self._driver = driver

    def is_displayed(self) -> bool:
        return self._driver.open


class _MountingShell:
    """A shell whose drawer is in the DOM from read number ``mounted_from`` on."""

    def __init__(self, *, mounted_from: int, opens: bool) -> None:
        self.reads = 0
        self.mounted_from = mounted_from
        self.open = opens
        self.clicks = 0
        self.current_url = ""

    def find_elements(self, by: str, selector: str) -> list[_Paper]:
        self.reads += 1
        if self.reads < self.mounted_from or selector == BasePage.BOTTOM_NAV_MORE[1]:
            return []
        return [_Paper(self)]

    def find_element(self, by: str, selector: str) -> _Paper:
        return _Paper(self)


def _page(shell: _MountingShell, monkeypatch: pytest.MonkeyPatch) -> BasePage:
    page = BasePage(shell, "http://app.invalid")  # type: ignore[arg-type]

    def toggle(_element: object) -> None:
        shell.clicks += 1
        shell.open = not shell.open

    monkeypatch.setattr(page, "wait_for_element_clickable", lambda *_a, **_k: object())
    monkeypatch.setattr(page, "scroll_and_click", toggle)
    return page


@pytest.mark.parametrize("mounted_from", [1, 2, 3, 99])
def test_a_drawer_that_mounts_open_is_left_open(
    monkeypatch: pytest.MonkeyPatch, mounted_from: int
) -> None:
    shell = _MountingShell(mounted_from=mounted_from, opens=True)

    _page(shell, monkeypatch).ensure_sidebar_open(timeout=1)

    assert (shell.open, shell.clicks) == (True, 0)


def test_a_closed_drawer_is_opened_once(monkeypatch: pytest.MonkeyPatch) -> None:
    shell = _MountingShell(mounted_from=1, opens=False)

    _page(shell, monkeypatch).ensure_sidebar_open(timeout=1)

    assert (shell.open, shell.clicks) == (True, 1)


@pytest.mark.parametrize("opens", [True, False])
@pytest.mark.parametrize("mounted_from", [1, 2, 3, 6])
def test_navigation_waits_for_a_late_shell_and_uses_the_drawer(
    monkeypatch: pytest.MonkeyPatch, mounted_from: int, opens: bool
) -> None:
    shell = _MountingShell(mounted_from=mounted_from, opens=opens)
    shell.current_url = "http://app.invalid/standorte/sites"
    page = _page(shell, monkeypatch)
    used: list[bool] = []
    ensure = page.ensure_sidebar_open
    monkeypatch.setattr(
        page, "ensure_sidebar_open", lambda **k: (ensure(**k), used.append(shell.open))
    )
    monkeypatch.setattr(page, "is_displayed_in_scroll_container", lambda _item: shell.open)
    monkeypatch.setattr(page, "navigate", lambda _path: pytest.fail("went by URL"))
    opener = page.scroll_and_click
    monkeypatch.setattr(page, "scroll_and_click", lambda e: opener(e) if not used else None)

    assert page.navigate_via_sidebar("/standorte/sites", timeout=5, strict=True)

    assert (shell.open, used) == (True, [True])
