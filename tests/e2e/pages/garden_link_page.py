"""Page object for an address that names a garden (``/t/{slug}/…``, REQ-032 §2.7)."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from .base_page import BasePage
from .plant_instance_detail_page import PlantInstanceDetailPage


class GardenLinkPage(BasePage):
    """Open the address of a printed plant label and read what the app answers."""

    SWITCH_DIALOG = (By.CSS_SELECTOR, "[data-testid='confirm-dialog']")
    SWITCH_CONFIRM = (By.CSS_SELECTOR, "[data-testid='confirm-dialog-confirm']")
    UNKNOWN_GARDEN = (By.CSS_SELECTOR, "[data-testid='garden-link-unknown']")

    BRANCH_ASKS = "asks-to-switch"
    BRANCH_UNKNOWN = "unknown-garden"

    @staticmethod
    def label_path(slug: str, plant_key: str) -> str:
        """The path ``plant_label_url`` prints into the QR code."""
        return f"/t/{slug}/plants/{plant_key}"

    def scan(self, slug: str, plant_key: str, expected: str, what: str) -> None:
        """Open a label's address and require the *expected* answer of the app."""
        state = self.navigate_direct(
            self.label_path(slug, plant_key),
            PlantInstanceDetailPage.PAGE,
            what=what,
            extra={self.BRANCH_ASKS: self.SWITCH_DIALOG, self.BRANCH_UNKNOWN: self.UNKNOWN_GARDEN},
        )
        self.require_branch(state, expected, what)

    def switch_question(self) -> str:
        """The text of the question before the garden is switched."""
        return self.wait_for_element_visible(self.SWITCH_DIALOG).text

    def confirm_switch(self) -> None:
        """Switch the garden and wait until the plant page is open after the reload."""
        self.scroll_and_click(self.wait_for_element_clickable(self.SWITCH_CONFIRM))
        self.wait_for_url_contains(f"{PlantInstanceDetailPage.PATH_PREFIX}/")
        self.wait_for_element_visible(PlantInstanceDetailPage.PAGE)

    def unknown_garden_text(self) -> str:
        """The answer for a garden the person cannot open."""
        return self.wait_for_element_visible(self.UNKNOWN_GARDEN).text
