"""REQ-017 Propagation smoke E2E.

Spec-TC Mapping (test -> spec/e2e-testcases/TC-REQ-017.md):
  test_propagation_page_opens_with_its_lineage_tab -> TC-017-073
"""

import pytest

from .pages.propagation_page import PropagationPage


@pytest.mark.smoke
class TestPropagationRouteReachable:
    def test_propagation_page_opens_with_its_lineage_tab(self, browser, base_url):
        """TC-017-073: /vermehrung shows the propagation page, and the lineage can be reached from it.

        No skip: the route is wired. The test used to open /propagation, which never existed, and skipped itself (#3468).
        """
        page = PropagationPage(browser, base_url).open()

        assert "Vermehrung" in page.title()
        page.open_lineage_tab()
