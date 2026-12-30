"""Page object for the environment control page (REQ-018)."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from .base_page import BasePage


class EnvironmentControlPage(BasePage):
    """Interact with the environment control page (``/umgebungssteuerung``)."""

    PATH = "/umgebungssteuerung"

    PAGE = (By.CSS_SELECTOR, "[data-testid='environment-control-page']")
    TITLE = (By.CSS_SELECTOR, "[data-testid='environment-control-page'] [data-testid='page-title']")
    EMERGENCY_STOP_BUTTON = (By.CSS_SELECTOR, "[data-testid='emergency-stop-button']")

    def open(self) -> EnvironmentControlPage:
        self.navigate(self.PATH)
        self.wait_for_element_visible(self.PAGE)
        return self

    def title(self) -> str:
        return self.wait_for_element_visible(self.TITLE).text

    def is_emergency_stop_visible(self) -> bool:
        return self.wait_for_element_visible(self.EMERGENCY_STOP_BUTTON).is_displayed()
