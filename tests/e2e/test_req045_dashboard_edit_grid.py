"""E2E tests for REQ-045 §3.8 — the dashboard edit grid's resize handle.

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-045.md):
  TC-REQ-045-001  ->  TC-045-001  Resize-Handle ist ein 48 x 48 px grosses Touch-Ziel
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from .pages import DashboardPage

#: UI-NFR-001 R-011 / U-006 -- minimum touch target edge in CSS px. Mirrors
#: ``RESIZE_HANDLE_SIZE`` in ``src/frontend/src/lib/dashboardEditGridGeometry.ts``.
MIN_TOUCH_TARGET_PX = 48


@pytest.fixture
def dashboard(browser: WebDriver, base_url: str) -> DashboardPage:
    return DashboardPage(browser, base_url)


class TestDashboardEditGridResizeHandle:
    """The resize handle's touch target, measured where the stylesheets load."""

    @pytest.mark.smoke
    def test_resize_handle_is_a_48px_touch_target(
        self, dashboard: DashboardPage, screenshot: Callable[..., Path]
    ) -> None:
        """TC-045-001: the default layout's resize handles are 48x48 px targets.

        Spec: TC-045-001 -- Resize-Handle ist ein 48 x 48 px grosses Touch-Ziel.

        #3352: the component enlarged the handle with a selector that lost the
        cascade against react-grid-layout's own ``width/height: 20px`` rule, so
        the handle stayed 20 px. A component test cannot see that -- jsdom loads
        neither library stylesheet -- hence the reading is taken here, in the
        built app.

        Scope: the default layout, whose tiles are all wider than the handle. A
        tile narrower than 48 px (a two-column tile on a phone-wide ``lg`` grid)
        clips its handle; that limit is not what this case pins.

        Nothing is saved: edit mode works on a copy and is cancelled at the end.
        """
        dashboard.open()
        dashboard.enter_edit_mode()
        screenshot(
            "TC-REQ-045-001_dashboard-edit-mode",
            "Dashboard in edit mode — tiles with kebab menu and east resize handle",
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
