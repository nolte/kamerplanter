"""Page object for the "Verlauf" tab of a plant (REQ-055 §10, F-27, F-45)."""

from __future__ import annotations

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC

from .base_page import BasePage


class PlantTimelinePage(BasePage):
    """Read, filter and extend the timeline of one plant. Every locator is a ``data-testid``."""

    PATH_PREFIX = "/pflanzen/plant-instances"

    TAB = (By.CSS_SELECTOR, "[data-testid='timeline-tab']")
    LIST = (By.CSS_SELECTOR, "[data-testid='timeline-list']")
    ITEMS = (By.CSS_SELECTOR, "[data-testid^='timeline-item-']")
    END = (By.CSS_SELECTOR, "[data-testid='timeline-end']")
    VISIBILITY_DIALOG = (By.CSS_SELECTOR, "[data-testid='event-visibility-dialog']")
    COMPARISON = (By.CSS_SELECTOR, "[data-testid='identity-before-after']")
    TOOLTIP = (By.CSS_SELECTOR, "[role='tooltip']")

    def open(self, plant_key: str) -> PlantTimelinePage:
        """Deep-link to the tab (``#timeline``) and wait for its first page of events."""
        # The same document with another fragment only would not be loaded again.
        self.driver.get("about:blank")
        self.navigate(f"{self.PATH_PREFIX}/{plant_key}#timeline")
        self.wait_for_content(self.LIST, "plant timeline")
        return self

    def is_tab_selected(self) -> bool:
        return self.wait_for_element(self.TAB).get_attribute("aria-selected") == "true"

    def item_keys(self) -> list[str]:
        """The event keys in the order of the page."""
        return [
            (item.get_attribute("data-testid") or "").removeprefix("timeline-item-")
            for item in self.driver.find_elements(*self.ITEMS)
        ]

    def instants(self) -> list[str]:
        """The ``datetime`` of every row, in the order of the page."""
        return [
            item.find_element(By.TAG_NAME, "time").get_attribute("datetime") or ""
            for item in self.driver.find_elements(*self.ITEMS)
        ]

    def item(self, event_key: str) -> WebElement:
        return self.wait_for_element(
            (By.CSS_SELECTOR, f"[data-testid='timeline-item-{event_key}']")
        )

    def has_type_icon(self, event_key: str, event_type: str) -> bool:
        """The symbol of the kind; every row has other symbols too (origin, lock). A group card has it once, on top."""
        card = self.item(event_key).find_element(
            By.XPATH,
            "./ancestor::*[starts-with(@data-testid,'timeline-card-') or starts-with(@data-testid,'timeline-group-')][1]",
        )
        return bool(
            card.find_elements(By.CSS_SELECTOR, f"[data-testid='timeline-type-icon-{event_type}']")
        )

    def origin(self, event_key: str) -> WebElement:
        return self._part("origin", event_key)

    def time(self, event_key: str) -> WebElement:
        return self._part("time", event_key)

    def status(self, event_key: str) -> WebElement:
        return self._part("status", event_key)

    def wait_for_status(self, event_key: str, text: str) -> None:
        self.poll().until(
            lambda _d: self.status(event_key).text.strip() == text,
            f"the row of {event_key} does not say {text!r}",
        )

    def choose_who_sees(self, event_key: str, choice: str, *, confirms_texts: bool = False) -> None:
        """Choose for one event: ``rule``, ``public`` or ``internal``. Needs a plant with a profile.

        With ``confirms_texts`` the question about its texts has to come, and is answered with "keep".
        """
        opens = (By.CSS_SELECTOR, f"button[data-testid='timeline-status-{event_key}']")
        option = (By.CSS_SELECTOR, f"[data-testid='event-visibility-{choice}']")
        save = (By.CSS_SELECTOR, "[data-testid='event-visibility-save']")
        keep = (By.CSS_SELECTOR, "[data-testid='identity-hints-keep']")
        for locator in (opens, option, save, *([keep] if confirms_texts else [])):
            self.scroll_and_click(self.wait_for_element_clickable(locator), locator=locator)
        self.wait_for_element_hidden(self.VISIBILITY_DIALOG)

    def _part(self, part: str, event_key: str) -> WebElement:
        return self.wait_for_element(
            (By.CSS_SELECTOR, f"[data-testid='timeline-{part}-{event_key}']")
        )

    def tooltip_of(self, element: WebElement) -> str:
        """Hover *element* and return what its tooltip says; the tooltip before it has to be gone."""
        ActionChains(self.driver).move_to_element(self.wait_for_element_visible(self.TAB)).perform()
        self.poll().until(EC.invisibility_of_element_located(self.TOOLTIP))
        ActionChains(self.driver).move_to_element(element).perform()
        return self.wait_for_element_visible(self.TOOLTIP).text

    def compared_photos(self) -> list[tuple[str, str]]:
        """Caption and description of the two photos above the history, the older one first (F-45)."""
        photos = (By.CSS_SELECTOR, f"{self.COMPARISON[1]} figure img")
        self.poll(20).until(
            lambda d: len(d.find_elements(*photos)) == 2, "the two photos do not appear"
        )
        return [
            (
                figure.find_element(By.TAG_NAME, "figcaption").text,
                figure.find_element(By.TAG_NAME, "img").get_attribute("alt") or "",
            )
            for figure in self.wait_for_element_visible(self.COMPARISON).find_elements(
                By.TAG_NAME, "figure"
            )
        ]

    def wait_for_no_comparison(self) -> None:
        self.wait_for_element_hidden(self.COMPARISON)

    def filter_by(self, event_type: str, expected_keys: list[str]) -> None:
        """Press the filter of *event_type* and wait until exactly *expected_keys* are listed."""
        chip = (By.CSS_SELECTOR, f"[data-testid='timeline-filter-{event_type}']")
        self.scroll_and_click(self.wait_for_element_clickable(chip))
        self.poll().until(
            lambda _d: self.item_keys() == expected_keys,
            f"filter {event_type!r} did not lead to the rows {expected_keys}",
        )
