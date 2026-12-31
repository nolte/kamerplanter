"""Page object for a garden's own climate and light targets on the plant page (REQ-003 §3a, F-59)."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from .base_page import BasePage


class GardenTargetsPage(BasePage):
    """Read and change the targets on the tab "Phasen". Every locator is a ``data-testid``."""

    PATH_PREFIX = "/pflanzen/plant-instances"

    CARD = (By.CSS_SELECTOR, "[data-testid='garden-targets-card']")
    EDIT = (By.CSS_SELECTOR, "[data-testid='edit-garden-targets-button']")
    DIALOG = (By.CSS_SELECTOR, "[data-testid='garden-targets-dialog'] [role='dialog']")
    SCOPE = (By.CSS_SELECTOR, "[data-testid='garden-targets-scope']")
    RESET_ALL = (By.CSS_SELECTOR, "[data-testid='reset-all-garden-targets']")
    SAVE = (
        By.CSS_SELECTOR,
        "[data-testid='garden-targets-dialog'] [data-testid='form-submit-button']",
    )

    def open(self, plant_key: str) -> GardenTargetsPage:
        """Deep-link to the tab "Phasen" (``#phases``) of the plant and wait for the targets."""
        self.navigate(f"{self.PATH_PREFIX}/{plant_key}#phases")
        self.wait_for_content(self.CARD, "climate and light targets of the plant")
        return self

    def _row(self, target: str) -> tuple[str, str]:
        return By.CSS_SELECTOR, f"[data-testid='garden-target-{target}']"

    def source_of(self, target: str) -> str:
        """Where the shown value comes from: ``garden``, ``catalogue``, ``climate`` or ``none``."""
        return self.wait_for_element(self._row(target)).get_attribute("data-source") or ""

    def text_of(self, target: str) -> str:
        return self.get_text_stable(self._row(target))

    def wait_for_source(self, target: str, source: str) -> None:
        self.poll().until(
            lambda _d: self.source_of(target) == source,
            f"the target {target!r} did not come from {source!r}",
        )

    def open_dialog(self) -> str:
        """Open the dialog; what it says about whose plants a change reaches."""
        self.click_clear_of_snackbars(self.EDIT, "edit own targets")
        self.wait_for_element_visible(self.DIALOG)
        return self.get_text_stable(self.SCOPE)

    def fill(self, target: str, value: str) -> None:
        field = (By.CSS_SELECTOR, f"[data-testid='form-field-{target}'] input")
        self.clear_and_fill(self.wait_for_element_clickable(field), value)

    def reset_all(self) -> None:
        self.scroll_and_click(self.wait_for_element_clickable(self.RESET_ALL))

    def save(self) -> None:
        self.scroll_and_click(self.wait_for_element_clickable(self.SAVE))
        self.wait_for_element_hidden(self.DIALOG)
