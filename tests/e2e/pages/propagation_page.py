"""Page object for the propagation page (REQ-017): route ``/vermehrung``, tabs "events" and "lineage"."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from .base_page import BasePage


class PropagationPage(BasePage):
    """The entry page: heading, create action and the two tabs."""

    PATH = "/vermehrung"

    PAGE = (By.CSS_SELECTOR, "[data-testid='propagation-page']")
    TITLE = (By.CSS_SELECTOR, "[data-testid='propagation-page'] [data-testid='page-title']")
    LINEAGE_TAB = (By.CSS_SELECTOR, "[data-testid='tab-lineage']")
    LINEAGE_PLANT = (By.CSS_SELECTOR, "[data-testid='lineage-plant-key']")

    def open(self) -> PropagationPage:
        self.navigate(self.PATH)
        self.wait_for_element_visible(self.PAGE)
        return self

    def title(self) -> str:
        return self.wait_for_element_visible(self.TITLE).text

    def open_lineage_tab(self) -> None:
        """Switch to "Abstammung & Veredelung"; returns once its plant picker is on screen."""
        self.wait_for_element_clickable(self.LINEAGE_TAB).click()
        self.wait_for_element_visible(self.LINEAGE_PLANT)
