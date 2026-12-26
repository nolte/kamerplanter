"""E2E tests for REQ-045 §3.8 — the dashboard edit mode on touch and small viewports.

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-045.md):
  TC-REQ-045-001  ->  TC-045-001  Resize-Handle ist ein 48 x 48 px grosses Touch-Ziel
  TC-REQ-045-002  ->  TC-045-002  Resize-Handle ist ohne Hover sichtbar
  TC-REQ-045-003  ->  TC-045-003  Unter 600 px wird der Bearbeiten-Modus nicht angeboten
  TC-REQ-045-004  ->  TC-045-004  Kachel-Menü öffnet sich per Touch
  TC-REQ-045-005  ->  TC-045-005  Ein Klick auf eine Kachel ist keine ungespeicherte Änderung
  TC-REQ-045-006  ->  TC-045-006  Schaltflächen im Widget sind im Bearbeiten-Modus nicht bedienbar
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from .pages import DashboardPage
from .pages.field_mode_page import set_phone_viewport

#: UI-NFR-001 R-011 / U-006 -- minimum touch target edge in CSS px. Mirrors
#: ``RESIZE_HANDLE_SIZE`` in ``src/frontend/src/lib/dashboardEditGridGeometry.ts``.
MIN_TOUCH_TARGET_PX = 48

#: UI-NFR-001 -- the mobile breakpoint. Below it the edit mode is not offered (#3360).
MOBILE_BREAKPOINT_PX = 600


@pytest.fixture
def dashboard(browser: WebDriver, base_url: str) -> DashboardPage:
    return DashboardPage(browser, base_url)


@pytest.fixture
def edit_capable_viewport(device_profile: dict) -> None:
    """Skip a case that needs the edit mode on a profile that does not get one.

    Below 600 px the "Bearbeiten" entry point is not rendered (#3360, covered by
    TC-045-003), so the edit grid cannot be reached on the ``mobile`` profile.
    """
    if device_profile["width"] < MOBILE_BREAKPOINT_PX:
        pytest.skip(
            f"the edit mode is not offered below {MOBILE_BREAKPOINT_PX}px "
            f"(profile {device_profile['name']}: {device_profile['width']}px); see TC-045-003"
        )


class TestDashboardEditGridResizeHandle:
    """The resize handle's touch target, measured where the stylesheets load."""

    @pytest.mark.smoke
    def test_resize_handle_is_a_48px_touch_target(
        self,
        edit_capable_viewport: None,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-001: the default layout's resize handles are 48x48 px targets.

        Spec: TC-045-001 -- Resize-Handle ist ein 48 x 48 px grosses Touch-Ziel.

        #3352: the component enlarged the handle with a selector that lost the
        cascade against react-grid-layout's own ``width/height: 20px`` rule, so
        the handle stayed 20 px. A component test cannot see that -- jsdom loads
        neither library stylesheet -- hence the reading is taken here, in the
        built app.

        Scope: the default layout, whose tiles are all wider than the handle.
        The edit mode is not offered below 600 px (#3360), so a tile narrower
        than the handle does not occur.

        Nothing is saved: edit mode works on a copy and is cancelled at the end.
        """
        dashboard.open()
        dashboard.enter_edit_mode()
        # Viewport only: the full-page capture narrows the viewport for a moment,
        # and an edit session without changes ends below 600 px (#3360).
        screenshot(
            "TC-REQ-045-001_dashboard-edit-mode",
            "Dashboard in edit mode — tiles with kebab menu and east resize handle",
            full_page=False,
        )

        try:
            handles = dashboard.measure_resize_handles()

            assert handles, "TC-REQ-045-001 FAIL: edit mode rendered no resize handle"
            for handle in handles:
                where = f"handle '{handle['axis']}'"
                assert handle["width"] >= MIN_TOUCH_TARGET_PX, (
                    f"TC-REQ-045-001 FAIL: {where} computes to {handle['width']}px wide, "
                    f"below the {MIN_TOUCH_TARGET_PX}px touch target (U-006)"
                )
                assert handle["height"] >= MIN_TOUCH_TARGET_PX, (
                    f"TC-REQ-045-001 FAIL: {where} computes to {handle['height']}px high, "
                    f"below the {MIN_TOUCH_TARGET_PX}px touch target (U-006)"
                )
                assert handle["transform"] == "none", (
                    f"TC-REQ-045-001 FAIL: {where} is transformed ({handle['transform']}); "
                    "a rotated square is not an axis-aligned 48x48 touch target"
                )
                assert not handle["missed"], (
                    f"TC-REQ-045-001 FAIL: {where} does not receive the pointer over its "
                    f"whole box: {handle['missed']}"
                )
                assert handle["hasKebab"], (
                    f"TC-REQ-045-001 FAIL: {where} sits on a tile without a widget menu "
                    "button, so the DASH-1 separation cannot be checked"
                )
                assert not handle["overlapsKebab"], (
                    f"TC-REQ-045-001 FAIL: {where} overlaps the widget menu button of "
                    "its tile (DASH-1, #487)"
                )
        finally:
            dashboard.cancel_edit_mode()

    def test_resize_handle_is_visible_without_hover(
        self,
        edit_capable_viewport: None,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-002: in edit mode every tile shows its resize handle without hover.

        Spec: TC-045-002 -- Resize-Handle ist ohne Hover sichtbar.

        #3359: react-grid-layout hides the handle (``opacity: 0``) until its tile
        is hovered or the handle focused. A touch tablet has no hover and the
        handle is not focusable, so it never appeared. The reading is the
        computed opacity with the pointer parked off the tiles -- the cascade
        between the library stylesheet and the app's override exists only here,
        in the built app.

        The glyph's colour is read too: the library paints it a fixed
        translucent black, which vanishes on a dark surface; it has to follow
        the handle's own theme colour.

        Nothing is saved: edit mode works on a copy and is cancelled at the end.
        """
        dashboard.open()
        dashboard.enter_edit_mode()

        try:
            handles = dashboard.measure_resize_handle_visibility()
            # Viewport only, for the reason given in TC-045-001: the full-page
            # capture ended this edit session, so the nightly run showed a
            # read-only dashboard here and then failed on the cancel button
            # (run 51751052795, all profiles).
            screenshot(
                "TC-REQ-045-002_resize-handles-without-hover",
                "Dashboard in edit mode, pointer off the tiles — every tile shows its resize glyph",
                full_page=False,
            )

            assert handles, "TC-REQ-045-002 FAIL: edit mode rendered no resize handle"
            hovered = [h["axis"] for h in handles if h["tileHovered"]]
            assert not hovered, (
                "TC-REQ-045-002 FAIL: the pointer is over a tile, so the reading cannot "
                f"tell the app's rule from the library's :hover rule: {hovered}"
            )
            for handle in handles:
                where = f"handle '{handle['axis']}'"
                assert handle["opacity"] == 1, (
                    f"TC-REQ-045-002 FAIL: {where} computes to opacity {handle['opacity']} "
                    "on a tile that is not hovered; a touch device never shows it (#3359)"
                )
                assert handle["visibility"] == "visible", (
                    f"TC-REQ-045-002 FAIL: {where} computes to visibility {handle['visibility']}"
                )
                assert handle["glyphWidth"] > 0, (
                    f"TC-REQ-045-002 FAIL: {where} has no glyph (::after border is 0px wide)"
                )
                assert handle["glyphColor"] == handle["color"], (
                    f"TC-REQ-045-002 FAIL: the glyph of {where} is {handle['glyphColor']}, not "
                    f"the handle's theme colour {handle['color']}; a fixed colour does not "
                    "survive the dark theme"
                )
        finally:
            dashboard.cancel_edit_mode()


class TestDashboardEditGridTileMenu:
    """The tile's kebab menu, the full alternative to drag and resize."""

    def test_tile_menu_opens_by_touch(
        self,
        edit_capable_viewport: None,
        browser: WebDriver,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-004: a touch tap on a tile's kebab opens its menu.

        Spec: TC-045-004 -- Kachel-Menü öffnet sich per Touch.

        #3362: the whole tile content is the grid's drag handle, and the kebab
        sits inside it. react-draggable cancels the default of a ``touchstart``
        it takes for a drag, after which the browser sends no click -- so a
        finger never opened the menu, while a mouse (every other E2E case) did.
        The tap here is a W3C touch pointer, and the case first proves that a
        touch reached the page: a tap delivered as a mouse click would pass
        without testing the defect.

        Chrome only: geckodriver does not turn a touch pointer into touch events
        on a desktop Firefox, so there is nothing to observe.

        Nothing is saved: the menu is closed again and the edit mode cancelled.
        """
        if browser.capabilities.get("browserName") == "firefox":
            pytest.skip("desktop Firefox delivers no touch events for a W3C touch pointer")

        dashboard.open()
        dashboard.enter_edit_mode()

        try:
            probe = dashboard.tap_first_widget_menu()
            opened = dashboard.is_widget_menu_open()
            # Viewport only, for the reason given in TC-045-001.
            screenshot(
                "TC-REQ-045-004_tile-menu-opened-by-touch",
                "Dashboard in edit mode — tile menu opened with a touch tap on the kebab",
                full_page=False,
            )

            assert probe["seen"], (
                "TC-REQ-045-004 FAIL: the tap reached the page without a touchstart, so "
                "the case did not exercise the touch path at all"
            )
            assert str(probe["target"]).startswith("widget-menu-"), (
                f"TC-REQ-045-004 FAIL: the touch landed on {probe['target']!r}, not on a "
                "tile's menu button"
            )
            assert not probe["prevented"], (
                "TC-REQ-045-004 FAIL: the touch on the menu button was taken for a drag "
                "(touchstart default prevented); the browser sends no click for it (#3362)"
            )
            assert opened, (
                "TC-REQ-045-004 FAIL: the tile menu did not open after a touch tap on its kebab"
            )
        finally:
            try:
                dashboard.close_widget_menu()
            finally:
                dashboard.cancel_edit_mode()

    def test_click_on_a_tile_is_not_an_unsaved_change(
        self,
        edit_capable_viewport: None,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-005: clicking a tile without moving it does not make leaving ask.

        Spec: TC-045-005 -- Ein Klick auf eine Kachel ist keine ungespeicherte Änderung.

        #3363: leaving an edit session with unsaved changes asks first
        (UI-NFR-008 R-007). The grid starts a drag on pointer-down, so a click
        is a drag that goes nowhere -- and the layout it reports carries the
        rendered rows, not the stored ones. Only the built app has real tile
        heights, so only here can a click be told from a move.

        Nothing is saved: the session holds no change, and the page is left.
        """
        dashboard.open()
        dashboard.enter_edit_mode()
        dashboard.click_first_tile_body()
        # Viewport only, for the reason given in TC-045-001.
        screenshot(
            "TC-REQ-045-005_edit-mode-after-tile-click",
            "Dashboard in edit mode after a click on a tile that moved nothing",
            full_page=False,
        )

        outcome = dashboard.leave_through_manage_link()

        if outcome == "asked":
            dashboard.stay_on_page()
            dashboard.cancel_edit_mode()
        assert outcome == "left", (
            "TC-REQ-045-005 FAIL: leaving the dashboard asked about unsaved changes "
            "although the tile was only clicked, not moved"
        )

    def test_widget_controls_are_inert_in_edit_mode(
        self,
        edit_capable_viewport: None,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-006: a click on a quick-access button in edit mode stays on the dashboard.

        Spec: TC-045-006 -- Schaltflächen im Widget sind im Bearbeiten-Modus nicht bedienbar.

        #3375: the whole tile is the grid's drag handle, and a widget's own
        controls stayed live inside it. The quick-access tile's buttons are
        links, so a tap on one while arranging tiles left the page and ended
        the edit session (nightly run 51875994155 landed on the species list).
        The widget body is inert in edit mode (operator decision 2026-12-26):
        no click, no focus. The tile menu stays operable (TC-045-004).

        Only a browser acts on ``inert``; jsdom carries the attribute and
        ignores it, so the click itself is read here.

        Nothing is saved: the click changes nothing and the edit mode is cancelled.
        """
        dashboard.open()
        dashboard.enter_edit_mode()

        probe = dashboard.click_widget_control_in_edit_mode()
        stayed = dashboard.is_on_dashboard()
        session_open = dashboard.is_edit_session_open()
        # Viewport only, for the reason given in TC-045-001.
        screenshot(
            "TC-REQ-045-006_edit-mode-after-click-on-widget-button",
            "Dashboard in edit mode after a click on a quick-access button — still the dashboard",
            full_page=False,
        )
        if stayed and session_open:
            dashboard.cancel_edit_mode()

        assert stayed, (
            f"TC-REQ-045-006 FAIL: a click on the quick-access button {probe['label']!r} in "
            "edit mode left the dashboard"
        )
        assert session_open, (
            "TC-REQ-045-006 FAIL: the edit session ended after a click on a widget's own button"
        )
        assert probe["inert"], (
            f"TC-REQ-045-006 FAIL: the quick-access button {probe['label']!r} is not inside an "
            "inert widget body"
        )
        assert not probe["hit"], (
            f"TC-REQ-045-006 FAIL: the quick-access button {probe['label']!r} still receives "
            "the pointer in edit mode"
        )
        assert not probe["focused"], (
            f"TC-REQ-045-006 FAIL: the quick-access button {probe['label']!r} still takes the "
            "keyboard focus in edit mode"
        )


class TestDashboardEditModeOnPhone:
    """The edit mode is withheld below 600 px (UI-NFR-001 mobile breakpoint)."""

    def test_edit_mode_is_not_offered_below_600px(
        self,
        browser: WebDriver,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-003: on a phone the dashboard offers no edit mode, but a hint.

        Spec: TC-045-003 -- Unter 600 px wird der Bearbeiten-Modus nicht angeboten.

        #3360 (operator decision 2026-12-24): the edit grid cannot work below
        600 px, so its entry point is not rendered there; a hint points to the
        order and size controls in the settings, and the link to them stays.

        Runs on every device profile: the viewport is set to 390 x 844 here and
        read back, so the case never certifies another width.
        """
        width, _height = set_phone_viewport(browser, 390, 844)
        assert width < MOBILE_BREAKPOINT_PX

        dashboard.open()
        hint = dashboard.get_edit_phone_hint()
        screenshot(
            "TC-REQ-045-003_dashboard-phone-no-edit-mode",
            "Dashboard at 390 × 844 — no edit toggle, hint to the settings instead",
        )

        assert "Einstellungen" in hint, (
            f"TC-REQ-045-003 FAIL: the hint does not point to the settings: {hint!r}"
        )
        assert not dashboard.is_edit_toggle_offered(), (
            "TC-REQ-045-003 FAIL: the edit toggle is offered at a 390px viewport"
        )
        link = dashboard.measure_manage_link()
        assert link["displayed"], (
            "TC-REQ-045-003 FAIL: the hint points to 'Widgets verwalten', which is not shown"
        )
        assert min(link["width"], link["height"]) >= MIN_TOUCH_TARGET_PX, (
            f"TC-REQ-045-003 FAIL: 'Widgets verwalten' is {link['width']}x{link['height']}px, "
            f"below the {MIN_TOUCH_TARGET_PX}px touch target"
        )
