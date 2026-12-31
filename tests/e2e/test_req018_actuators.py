"""REQ-018 Actuators / environment control E2E.

Spec-TC Mapping (test -> spec/e2e-testcases/TC-REQ-018.md):
  test_environment_control_page_opens -> TC-018-073
  test_an_active_emergency_stop_is_shown_and_lifted -> TC-018-074
"""

from __future__ import annotations

from collections.abc import Callable, Generator

import pytest

from .conftest import _api_helpers, _api_patch, _fresh_access_token
from .pages.environment_control_page import EnvironmentControlPage


@pytest.fixture
def smart_home_enabled(e2e_seed_data: dict, base_url: str) -> Generator[None]:
    """Switch the smart-home functions on for the demo user and restore the setting afterwards.

    ``/umgebungssteuerung`` sits behind them (issue #587): without the setting ``ModuleGuard`` renders its
    hint, and the ``module_visibility`` override of the session seed does not lift that gate. The frontend
    reads the setting from the server in both modes. The seed leaves it off, so it is set here only.
    """
    url = f"{base_url.rstrip('/')}/api/v1/t/{e2e_seed_data['tenant_slug']}/user-preferences"
    token = _fresh_access_token(e2e_seed_data, base_url)
    _, _get = _api_helpers(token)
    status, before = _get(url)
    assert status == 200, f"could not read the user preferences: {status} {before}"

    status, after = _api_patch(url, {"smart_home_enabled": True}, token)
    assert status == 200 and after["smart_home_enabled"] is True, (
        f"could not enable the smart-home functions: {status} {after}"
    )
    yield
    status, restored = _api_patch(url, {"smart_home_enabled": before["smart_home_enabled"]}, token)
    assert status == 200 and restored["smart_home_enabled"] == before["smart_home_enabled"], (
        f"could not restore the smart-home setting: {status} {restored}"
    )


@pytest.mark.smoke
class TestActuatorsRouteReachable:
    def test_environment_control_page_opens(self, smart_home_enabled, browser, base_url):
        """TC-018-073: /umgebungssteuerung renders its title and the emergency stop.

        The route is wired, so a missing page is a failure and not a skip (#3463).
        """
        page = EnvironmentControlPage(browser, base_url).open()

        assert "Umgebungssteuerung" in page.title()
        assert page.is_emergency_stop_visible()


@pytest.fixture
def active_emergency_stop(e2e_seed_data: dict, base_url: str) -> Generator[Callable[[], dict]]:
    """Trigger a water-leak stop over the API, yield a reader of the status, and lift whatever is left."""
    url = f"{base_url.rstrip('/')}/api/v1/t/{e2e_seed_data['tenant_slug']}/emergency-stop"
    _post, _get = _api_helpers(_fresh_access_token(e2e_seed_data, base_url))

    def status() -> dict:
        code, body = _get(url)
        assert code == 200, f"could not read the emergency stop: {code} {body}"
        return body

    code, triggered = _post(url, {"scenario": "water_leak"})
    assert code == 200 and triggered["automation_locked"] is True, (
        f"could not trigger: {code} {triggered}"
    )
    yield status
    left = [stop["key"] for stop in status()["stops"]]
    if left:
        code, body = _post(f"{url}/lift", {"stop_keys": left})
        assert code == 200, f"could not lift the emergency stop: {code} {body}"


class TestActiveEmergencyStop:
    def test_an_active_emergency_stop_is_shown_and_lifted(
        self, smart_home_enabled, active_emergency_stop, browser, base_url, screenshot
    ):
        """TC-018-074: the page names scenario and time of an active stop and lifts it after a confirmation."""
        page = EnvironmentControlPage(browser, base_url).open()

        assert "Wasseraustritt, ausgelöst am" in page.active_stop_text()
        assert active_emergency_stop()["active"] is True
        screenshot("TC-REQ-018-074_stop-active", "Active emergency stop with its scenario and time")

        page.lift_emergency_stop()
        assert active_emergency_stop()["active"] is False
        screenshot("TC-REQ-018-074_stop-lifted", "Environment page after the stop was lifted")
