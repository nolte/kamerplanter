"""E2E tests for REQ-045 §3.8 / §3.10 — several dashboards and views, and the widget catalog.

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-045.md):
  TC-REQ-045-007  ->  TC-045-007  Dashboards und Ansichten nur mit der Tastatur verwalten
  TC-REQ-045-008  ->  TC-045-008  Unbekannte Dashboard-Adresse zeigt die 404-Seite
  TC-REQ-045-009  ->  TC-045-009  Widget aus dem Katalog mehrfach hinzufügen
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable
from uuid import uuid4

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from .pages import DashboardPage
from .pages.field_mode_page import set_phone_viewport

#: UI-NFR-001 R-011 -- minimum touch target edge in CSS px.
MIN_TOUCH_TARGET_PX = 48


@pytest.fixture
def dashboard(browser: WebDriver, base_url: str) -> DashboardPage:
    return DashboardPage(browser, base_url)


class TestDashboardsAndViews:
    """Managing dashboards and views from their menus, at their own addresses."""

    def test_manage_by_keyboard_on_a_phone(
        self,
        browser: WebDriver,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-007: create, open by address, sort and delete with keys only, at 390 px.

        Spec: TC-045-007 -- Dashboards und Ansichten nur mit der Tastatur verwalten.

        Phones manage dashboards like every other width (operator decision
        2026-12-30), and the menus are the only way: nothing is sorted by
        dragging. Runs on every device profile at 390 x 844.

        The dashboard gets a unique name and is deleted at the end, which is the
        last step of the case itself.
        """
        set_phone_viewport(browser, 390, 844)
        name = f"E2E {uuid4().hex[:8]}"
        dashboard.open()

        dashboard.choose_by_keyboard("dashboard", "create")
        dashboard.name_by_keyboard(name)
        dashboard.wait_for_shown(name)
        created = dashboard.current_path()
        assert created.startswith("/dashboard/"), (
            f"TC-REQ-045-007 FAIL: the new dashboard has no address of its own: {created!r}"
        )

        try:
            dashboard.choose_by_keyboard("view", "rename")
            dashboard.name_by_keyboard("Erste")
            dashboard.choose_by_keyboard("view", "create")
            dashboard.name_by_keyboard("Zweite")
            dashboard.wait_for_view_names(["Erste", "Zweite"])
            dashboard.wait_for_focused_view("Zweite")
            second = dashboard.current_path()
            assert second.startswith(f"{created}/"), (
                f"TC-REQ-045-007 FAIL: the new view is not shown at its own address: {second!r}"
            )

            dashboard.choose_by_keyboard("view", "forward")
            dashboard.wait_for_view_names(["Zweite", "Erste"])

            # As a bookmark: the address alone leads back to the same view, in the stored order.
            dashboard.open_address(second)
            dashboard.wait_for_shown("Zweite")
            dashboard.wait_for_view_names(["Zweite", "Erste"])
            screenshot(
                "TC-REQ-045-007_dashboard-views-phone",
                "Second dashboard with two views at 390 x 844 — menus and tabs",
            )
            for control, box in dashboard.measure_view_controls().items():
                assert min(box["width"], box["height"]) >= MIN_TOUCH_TARGET_PX, (
                    f"TC-REQ-045-007 FAIL: {control!r} is {box['width']}x{box['height']}px, "
                    f"below the {MIN_TOUCH_TARGET_PX}px touch target"
                )
        finally:
            dashboard.open_address(created)
            dashboard.wait_for_shown(name)
            dashboard.choose_by_keyboard("dashboard", "delete")
            dashboard.confirm_by_keyboard()

        dashboard.poll().until(
            lambda _d: not dashboard.current_path().startswith(created),
            message="TC-REQ-045-007 FAIL: the address of the deleted dashboard is still shown",
        )
        assert dashboard.is_on_dashboard()

    def test_unknown_address_shows_not_found(
        self,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-008: an unknown dashboard address shows the 404 page, which leads back.

        Spec: TC-045-008 -- Unbekannte Dashboard-Adresse zeigt die 404-Seite.

        UI-NFR-005 R-018. A deleted dashboard and one of another garden look the
        same from here: the page says so and changes no garden by itself.
        """
        dashboard.open_address("/dashboard/gibt-es-nicht")

        shown = dashboard.is_not_found_shown()
        screenshot(
            "TC-REQ-045-008_dashboard-not-found", "Not-found page for an unknown dashboard address"
        )
        assert shown, "TC-REQ-045-008 FAIL: an unknown dashboard address shows no 404 page"

        dashboard.go_home_from_not_found()
        assert dashboard.is_on_dashboard(), (
            f"TC-REQ-045-008 FAIL: the link of the 404 page led to {dashboard.current_path()!r}"
        )


class TestWidgetCatalog:
    """Adding widgets on the dashboard itself, from 600 px."""

    def test_add_the_same_widget_twice(
        self,
        browser: WebDriver,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-045-009: a widget found by search is added twice, and each is named on its own.

        Spec: TC-045-009 -- Widget aus dem Katalog mehrfach hinzufügen.

        The catalog is offered from 600 px, so the case sets 1280 x 900 on every
        device profile. Nothing is saved: the edit session is cancelled.
        """
        set_phone_viewport(browser, 1280, 900)
        dashboard.open()
        dashboard.open_catalog()
        dashboard.search_catalog("Schnellzugriff", ["quick_actions"])
        dashboard.add_from_catalog("quick_actions")
        dashboard.add_from_catalog("quick_actions")
        # Viewport only: the full-page capture narrows the viewport for a moment, and the catalog closes below 600 px.
        screenshot(
            "TC-REQ-045-009_widget-catalog",
            "Widget catalog, searched, with the count of the widget on the dashboard",
            full_page=False,
        )
        dashboard.close_catalog()

        try:
            names = dashboard.widget_menu_names("quick_actions")
            assert len(names) >= 2, (
                f"TC-REQ-045-009 FAIL: the added widgets are not on the dashboard: {names}"
            )
            assert len(set(names)) == len(names), (
                f"TC-REQ-045-009 FAIL: widgets of the same kind share a name: {names}"
            )
        finally:
            dashboard.cancel_edit_mode()
