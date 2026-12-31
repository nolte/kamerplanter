"""E2E test for the duplicated shared catalogue entries on ``/admin/platform`` (F-55, issue #3393).

Spec-TC Mapping (test -> spec/e2e-testcases/TC-REQ-023.md, Abschnitt 12):
  test_shipped_catalogue_has_no_duplicates  ->  TC-023-086  Doppelte Katalogeinträge in der Plattform-Verwaltung

Runs in both modes: in light mode the sole operator is the platform admin, in full mode the marker switches the
session browser to the seeded one. The API refuses a second shared entry with a taken name, so a stack started from
the seeds can only show the empty state; listing, renaming and removing are covered by the integration and vitest
suites, which can write a duplicate past the service.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from .pages.platform_admin_page import PlatformAdminPage


@pytest.fixture
def hub(browser: WebDriver, base_url: str) -> PlatformAdminPage:
    return PlatformAdminPage(browser, base_url)


@pytest.mark.platform_admin
class TestCatalogueDuplicates:
    """The platform admin sees whether shared entries share a name (F-55 acceptance-4)."""

    def test_shipped_catalogue_has_no_duplicates(
        self, hub: PlatformAdminPage, screenshot: Callable[..., Path]
    ) -> None:
        """TC-023-086: the card loads and reports that no shared entry carries a name twice."""
        hub.open()

        settled_empty = hub.reports_no_catalogue_duplicates()
        screenshot(
            "TC-023-086_catalogue-duplicates",
            "Duplicate catalogue entries on the platform admin hub",
        )

        assert settled_empty, (
            "TC-023-086 FAIL: the card must report that no shared catalogue entry carries a name twice; "
            "it shows duplicates or a load error instead"
        )
