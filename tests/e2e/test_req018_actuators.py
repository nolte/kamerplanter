"""REQ-018 Actuators / environment control E2E.

Spec-TC Mapping (test -> spec/e2e-testcases/TC-REQ-018.md):
  test_environment_control_page_opens -> TC-018-073
"""

import pytest

from .pages.environment_control_page import EnvironmentControlPage


@pytest.mark.smoke
class TestActuatorsRouteReachable:
    def test_environment_control_page_opens(self, browser, base_url):
        """TC-018-073: /umgebungssteuerung renders its title and the emergency stop.

        The route is wired, so a missing page is a failure and not a skip (#3463).
        """
        page = EnvironmentControlPage(browser, base_url).open()

        assert "Umgebungssteuerung" in page.title()
        assert page.is_emergency_stop_visible()
