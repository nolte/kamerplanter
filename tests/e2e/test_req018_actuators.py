"""REQ-018 Actuators / environment control E2E.

Spec-TC Mapping (test -> spec/e2e-testcases/TC-REQ-018.md):
  test_environment_control_page_opens -> TC-018-073
"""

from __future__ import annotations

from collections.abc import Generator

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
