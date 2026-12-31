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

    STOP_BANNER = (By.CSS_SELECTOR, "[data-testid='emergency-stop-banner']")
    STOP_SCENARIO = (
        By.CSS_SELECTOR,
        "[data-testid='emergency-stop-banner'] [data-testid^='emergency-stop-scenario-']",
    )
    STOP_LIFT_BUTTON = (By.CSS_SELECTOR, "[data-testid='emergency-stop-lift-button']")
    CONFIRM_BUTTON = (By.CSS_SELECTOR, "[data-testid='confirm-dialog-confirm']")

    def open(self) -> EnvironmentControlPage:
        self.navigate(self.PATH)
        self.wait_for_element_visible(self.PAGE)
        return self

    def title(self) -> str:
        return self.wait_for_element_visible(self.TITLE).text

    def is_emergency_stop_visible(self) -> bool:
        return self.wait_for_element_visible(self.EMERGENCY_STOP_BUTTON).is_displayed()

    def active_stop_text(self) -> str:
        """The scenario line of the banner: what was triggered, and when."""
        self.wait_for_element_visible(self.STOP_BANNER)
        return self.wait_for_element_visible(self.STOP_SCENARIO).text

    def lift_emergency_stop(self) -> None:
        self.wait_and_click(self.STOP_LIFT_BUTTON)
        self.wait_and_click(self.CONFIRM_BUTTON)
        self.wait_for_element_hidden(self.STOP_BANNER)
