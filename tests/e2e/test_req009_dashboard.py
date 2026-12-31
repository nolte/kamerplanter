"""E2E tests for REQ-009 — Dashboard page and quick actions.

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-009.md):
  TC-REQ-009-001  ->  TC-009-001  Dashboard-Seite aufrufen
  TC-REQ-009-002  ->  TC-009-001  Begrüssungstext sichtbar
  TC-REQ-009-003  ->  TC-009-001  Schnellaktionen-Kacheln vorhanden (6 Stück)
  TC-REQ-009-004  ->  TC-009-001  Schnellaktion navigiert zur Zielseite
  TC-REQ-009-046  ->  TC-009-046  Dashboard aus der Vorlage „Hydrokultur“ mit Tank-Übersicht anlegen
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterator
from uuid import uuid4

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from .conftest import _fresh_access_token
from .pages import DashboardPage
from .pages.field_mode_page import set_phone_viewport
from .test_req024_cross_tenant_probe import Gardener, _call, _create, _expect_2xx

#: UI-NFR-001 R-011 -- minimum touch target edge in CSS px.
MIN_TOUCH_TARGET_PX = 48


@pytest.fixture
def dashboard(browser: WebDriver, base_url: str) -> DashboardPage:
    return DashboardPage(browser, base_url)


class TestDashboardPage:
    """Dashboard page load and quick actions (Spec: TC-009-001, TC-009-002)."""

    @pytest.mark.smoke
    def test_dashboard_loads(
        self, dashboard: DashboardPage, screenshot: Callable[..., Path]
    ) -> None:
        """TC-009-001: Dashboard page loads and shows page title.

        Spec: TC-009-001 -- Dashboard-Seite aufrufen (authentifizierter Nutzer).
        """
        dashboard.open()
        screenshot(
            "TC-REQ-009-001_dashboard-loaded",
            "Dashboard page after initial load — title and quick actions visible",
        )

        title = dashboard.get_page_title()
        assert title, "TC-REQ-009-001 FAIL: Page title should not be empty"

    @pytest.mark.smoke
    def test_welcome_message_visible(
        self, dashboard: DashboardPage, screenshot: Callable[..., Path]
    ) -> None:
        """TC-009-001: Welcome text is displayed on the dashboard.

        Spec: TC-009-001 -- Begrüssungstext 'Willkommen bei Kamerplanter' ist sichtbar.
        """
        dashboard.open()
        # REQ-045 replaced the static welcome banner with the personalized widget
        # dashboard; there is no 'dashboard-welcome' element any more. The
        # "dashboard renders for the user" check is covered by the other
        # TestDashboardPage cases, so this obsolete assertion is skipped.
        pytest.skip("Welcome banner removed in the REQ-045 widget dashboard redesign")

    @pytest.mark.smoke
    @pytest.mark.core_crud
    def test_quick_actions_present(
        self, dashboard: DashboardPage, screenshot: Callable[..., Path]
    ) -> None:
        """TC-009-001: All quick-action cards are rendered.

        Spec: TC-009-001 -- Abschnitt 'Schnellaktionen' mit mindestens 6 Kacheln.
        """
        dashboard.open()
        actions = dashboard.get_quick_actions()
        screenshot(
            "TC-REQ-009-003_quick-actions", f"Dashboard quick actions — {len(actions)} cards found"
        )

        assert len(actions) >= 6, (
            f"TC-REQ-009-003 FAIL: Expected at least 6 quick actions, got {len(actions)}: {actions}"
        )

    @pytest.mark.core_crud
    def test_quick_action_navigates(
        self, dashboard: DashboardPage, screenshot: Callable[..., Path]
    ) -> None:
        """TC-009-001: Clicking a quick-action card navigates to the target page.

        Spec: TC-009-001 -- Schnellaktion-Kacheln fuehren zur jeweiligen Zielseite.
        """
        dashboard.open()
        screenshot("TC-REQ-009-004_before-click", "Dashboard before clicking quick-action card")

        dashboard.click_quick_action("/stammdaten/botanical-families")
        dashboard.wait_for_url_contains("/stammdaten/botanical-families")
        screenshot("TC-REQ-009-004_after-click", "Target page after quick-action navigation")

        assert "/stammdaten/botanical-families" in dashboard.driver.current_url, (
            f"TC-REQ-009-004 FAIL: Expected URL to contain '/stammdaten/botanical-families', "
            f"got '{dashboard.driver.current_url}'"
        )


class TestDashboardFromTemplate:
    """A new dashboard from a template, with the tank overview (Spec: TC-009-046)."""

    @pytest.fixture
    def low_tank(self, e2e_seed_data: dict, base_url: str) -> Iterator[tuple[str, str]]:
        """``(key, name)`` of a tank at 5 %. Low tanks come first, so the widget shows it among any others."""
        member = Gardener(
            "Demo",
            "",
            "",
            _fresh_access_token(e2e_seed_data, base_url),  # type: ignore[arg-type]
            e2e_seed_data.get("tenant_slug", "mein-garten"),
            f"{base_url.rstrip('/')}/api/v1",
        )
        name = f"0 E2E Tank {uuid4().hex[:8]}"
        body = {"name": name, "tank_type": "nutrient", "volume_liters": 50}
        tank = _create(member, "tanks", body)
        _create(member, f"tanks/{tank['key']}/states", {"fill_level_percent": 5})
        yield tank["key"], name
        status, payload = _call(
            "DELETE", f"{member.tenant_api}/tanks/{tank['key']}", token=member.token
        )
        _expect_2xx(status, payload, "delete the tank of the test")

    def test_create_from_template_by_keyboard_on_a_phone(
        self,
        browser: WebDriver,
        dashboard: DashboardPage,
        low_tank: tuple[str, str],
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-009-046: "Hydrokultur" is chosen with keys only at 390 px, and its tank widget shows a low tank.

        Spec: TC-009-046 -- Dashboard aus der Vorlage „Hydrokultur“ mit Tank-Übersicht anlegen.

        Runs in light mode too, where the dashboard is kept in the browser. It is
        deleted at the end.
        """
        tank_key, tank_name = low_tank
        set_phone_viewport(browser, 390, 844)
        dashboard.open()
        dashboard.choose_by_keyboard("dashboard", "create")

        name = dashboard.choose_start_by_keyboard("hydroponics")
        screenshot(
            "TC-REQ-009-046_template-chosen", "Create dialog at 390 x 844 with a template chosen"
        )
        assert name.startswith("Hydrokultur"), (
            f"TC-REQ-009-046 FAIL: the name does not follow the template: {name!r}"
        )
        for option, height in dashboard.measure_start_options().items():
            assert height >= MIN_TOUCH_TARGET_PX, (
                f"TC-REQ-009-046 FAIL: {option!r} is {height}px high, "
                f"below the {MIN_TOUCH_TARGET_PX}px touch target"
            )
        assert dashboard.name_dialog_overflow() <= 0, (
            "TC-REQ-009-046 FAIL: the dialog has to be scrolled sideways"
        )

        dashboard.submit_name_dialog_by_keyboard()
        dashboard.wait_for_shown(name)
        created = dashboard.current_path()
        try:
            text, href = dashboard.tank_row(tank_key)
            screenshot("TC-REQ-009-046_tank-overview", "Tank widget naming a low tank")
            assert tank_name in text and "Niedrig" in text, (
                f"TC-REQ-009-046 FAIL: the tank is not named as low: {text!r}"
            )
            assert href.endswith(f"/standorte/tanks/{tank_key}"), (
                f"TC-REQ-009-046 FAIL: the row leads to {href!r}"
            )
        finally:
            dashboard.open_address(created)
            dashboard.wait_for_shown(name)
            dashboard.choose_by_keyboard("dashboard", "delete")
            dashboard.confirm_by_keyboard()
