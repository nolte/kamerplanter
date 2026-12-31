"""E2E tests for REQ-009 §1.8 — care reminders answered on the dashboard itself (F-24).

Spec-TC Mapping (test TC -> spec/e2e-testcases/TC-REQ-009.md):
  TC-REQ-009-044  ->  TC-009-044  Pflege-Erinnerung im Widget bestätigen
  TC-REQ-009-045  ->  TC-009-045  Betrachter sieht die Erinnerung, aber keine Aktionen

Isolation: every test creates its own location with one plant and its own dashboard, whose only widget is limited to
that location. Nothing another test creates or waters can appear in it, and the dashboard is deleted at the end.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from .conftest import _fresh_access_token
from .pages import DashboardPage
from .test_req024_cross_tenant_probe import (
    _ACTIVE_TENANT_STORAGE_KEY,
    Gardener,
    _call,
    _create,
    _create_location,
    _create_plant,
    _create_site,
    _expect_2xx,
    _provision_gardener,
    _sign_in,
)

#: UI-NFR-001 R-011 -- minimum touch target edge in CSS px.
MIN_TOUCH_TARGET_PX = 44


@pytest.fixture
def dashboard(browser: WebDriver, base_url: str) -> DashboardPage:
    return DashboardPage(browser, base_url)


def _due_plant(owner: Gardener) -> tuple[str, str]:
    """A plant planted today in a location of its own; its first watering is due at once. ``(plant, location)``."""
    suffix = uuid4().hex[:8]
    site = _create_site(owner, f"E2E Garten {suffix}")
    location = _create_location(owner, site["key"], f"E2E Beet {suffix}")
    plant = _create_plant(owner, f"E2E Basilikum {suffix}", location_key=location["key"])
    return plant["key"], location["key"]


def _care_dashboard(member: Gardener, location_key: str) -> dict:
    """A dashboard with one care widget: watering at *location_key*, today only."""
    layout = {
        "schema_version": 3,
        "widgets": [
            {
                "instance_id": "care",
                "widget_key": "care_reminders",
                "config": {
                    "location_key": location_key,
                    "reminder_type": "watering",
                    "range_days": 0,
                },
            }
        ],
        "placements": {"lg": [{"instance_id": "care", "x": 0, "y": 0, "w": 6, "h": 4}]},
    }
    body = {"name": f"E2E {uuid4().hex[:8]}", "views": [{"layout": layout}]}
    return _create(member, "dashboards", body)


def _delete_dashboard(member: Gardener, key: str) -> None:
    status, payload = _call("DELETE", f"{member.tenant_api}/dashboards/{key}", token=member.token)
    _expect_2xx(status, payload, "delete the dashboard of the test")


class TestCareReminderWidget:
    """Answering a reminder on the dashboard (Spec: TC-009-044)."""

    @pytest.fixture
    def member(self, e2e_seed_data: dict, base_url: str) -> Gardener:
        """The account the browser is signed in as; light mode has no token."""
        return Gardener(
            "Demo",
            "",
            "",
            _fresh_access_token(e2e_seed_data, base_url),  # type: ignore[arg-type]
            e2e_seed_data.get("tenant_slug", "mein-garten"),
            f"{base_url.rstrip('/')}/api/v1",
        )

    @pytest.fixture
    def reminder(self, member: Gardener, dashboard: DashboardPage) -> Iterator[tuple[str, str]]:
        """A plant due for watering and the key of the dashboard that shows it."""
        plant_key, location_key = _due_plant(member)
        created = _care_dashboard(member, location_key)
        if member.token is None:
            # Light mode reads its dashboards from the browser (REQ-045 §3.7), in the shape the server answers.
            dashboard.keep_dashboard_locally(created)
        yield plant_key, created["key"]
        _delete_dashboard(member, created["key"])

    def test_confirm_a_reminder(
        self,
        dashboard: DashboardPage,
        reminder: tuple[str, str],
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-009-044: a watering due today is confirmed in the widget and leaves it.

        Spec: TC-009-044 -- Pflege-Erinnerung im Widget bestätigen.
        """
        plant_key, dashboard_key = reminder
        dashboard.open_address(f"/dashboard/{dashboard_key}")
        dashboard.wait_for_care_reminder(plant_key, "watering")
        screenshot(
            "TC-REQ-009-044_care-reminder-due",
            "Care widget with a watering due today, its photo place, date and both actions",
        )

        actions = dashboard.care_reminder_actions(plant_key, "watering")
        assert len(actions) == 2, (
            f"TC-REQ-009-044 FAIL: a due reminder offers done and later, found {actions}"
        )
        for name, (width, height) in actions.items():
            assert min(width, height) >= MIN_TOUCH_TARGET_PX, (
                f"TC-REQ-009-044 FAIL: {name!r} is {width}x{height}px, "
                f"below the {MIN_TOUCH_TARGET_PX}px touch target"
            )

        dashboard.confirm_care_reminder(plant_key, "watering")

        dashboard.wait_for_no_care_reminders()
        screenshot(
            "TC-REQ-009-044_care-reminder-done", "Care widget after confirming: nothing left to do"
        )
        # Not only gone from the page: the next load does not bring it back.
        dashboard.open_address(f"/dashboard/{dashboard_key}")
        dashboard.wait_for_no_care_reminders()


@pytest.mark.requires_auth
class TestCareReminderWidgetForViewers:
    """Reading rights only (Spec: TC-009-045). A second account exists in full mode only."""

    def test_a_viewer_gets_no_actions(
        self,
        browser: WebDriver,
        base_url: str,
        dashboard: DashboardPage,
        screenshot: Callable[..., Path],
    ) -> None:
        """TC-009-045: a viewer sees the due reminder without any action.

        Spec: TC-009-045 -- Betrachter sieht die Erinnerung, aber keine Aktionen.

        That the server refuses a viewer as well is held by the API tests.
        """
        anna = _provision_gardener(base_url, "Anna")
        guest = _provision_gardener(base_url, "Bernd")
        # A personal garden admits its owner only, so the two share one of their own.
        status, garden = _call(
            "POST",
            f"{anna.api}/tenants",
            token=anna.token,
            body={"name": f"E2E Gemeinschaftsgarten {uuid4().hex[:8]}"},
        )
        slug = _expect_2xx(status, garden, "Anna creates a shared garden")["slug"]
        owner = replace(anna, slug=slug)
        plant_key, location_key = _due_plant(owner)
        status, link = _call(
            "POST",
            f"{owner.api}/tenants/{owner.slug}/invitations/link",
            token=owner.token,
            body={"role": "viewer"},
        )
        token = _expect_2xx(status, link, "Anna invites a viewer")["token"]
        status, payload = _call(
            "POST",
            f"{guest.api}/tenants/invitations/accept",
            token=guest.token,
            body={"token": token},
        )
        _expect_2xx(status, payload, "Bernd accepts")
        key = _care_dashboard(replace(guest, slug=slug), location_key)["key"]

        _sign_in(dashboard, guest)
        browser.execute_script(
            "window.localStorage.setItem(arguments[0], arguments[1]);",
            _ACTIVE_TENANT_STORAGE_KEY,
            slug,
        )
        dashboard.open_address(f"/dashboard/{key}")
        dashboard.wait_for_care_reminder(plant_key, "watering")
        screenshot(
            "TC-REQ-009-045_care-reminder-viewer", "Care widget for a viewer: no action buttons"
        )

        actions = dashboard.care_reminder_actions(plant_key, "watering")
        assert actions == {}, f"TC-REQ-009-045 FAIL: a viewer is offered {sorted(actions)}"
