"""Page object for a plant profile as people without an account see it, ``/p/{address}`` (REQ-055 §23.6, F-42)."""

from __future__ import annotations

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from .._offline_helpers import cdp
from .base_page import BasePage, SettledState


class PublicPlantPage(BasePage):
    """A bundle of its own without the app around it. Every locator is a ``data-testid``."""

    PROFILE = (By.CSS_SELECTOR, "[data-testid='public-profile']")
    NOT_FOUND = (By.CSS_SELECTOR, "[data-testid='public-not-found']")
    REPORT = (By.CSS_SELECTOR, "[data-testid='public-report']")
    REPORT_DIALOG = (By.CSS_SELECTOR, "[data-testid='public-report-dialog']")
    REPORT_MESSAGE = (
        By.CSS_SELECTOR,
        "[data-testid='form-field-message'] textarea:not([aria-hidden])",
    )
    REPORT_SUBMIT = (By.CSS_SELECTOR, "[data-testid='public-report-dialog'] button[type='submit']")
    REPORT_SENT = (By.CSS_SELECTOR, "[data-testid='public-report-sent']")
    EVENTS = (By.CSS_SELECTOR, "[data-testid='public-profile'] li[data-testid^='public-event-']")
    #: The list is complete, or the server said that there is nothing. A failure is neither.
    EVENTS_SETTLED = (
        By.CSS_SELECTOR,
        "[data-testid='public-events-empty'], [data-testid='public-events-end']",
    )
    YEAR_REVIEW = (By.CSS_SELECTOR, "[data-testid='public-year-review']")
    COMPARISON = (By.CSS_SELECTOR, "[data-testid='public-before-after']")
    HEADING = (By.TAG_NAME, "h1")
    LINKS = (By.CSS_SELECTOR, "[data-testid='public-profile'] a[target='_blank']")
    APP_NAVIGATION = (By.CSS_SELECTOR, "nav, [data-testid^='nav-'], [data-testid='app-bar']")

    def open(self, address: str) -> SettledState:
        """Open a shared address as a messenger contact would; either the profile or "nothing to see" settles.

        Each time as somebody who was not here before: a browser may keep the page for a minute (PS-SEC-010).
        """
        cdp(self.driver, "Network.clearBrowserCache")
        return self.navigate_direct(
            f"/p/{address}",
            self.PROFILE,
            what="public plant profile",
            extra={"not_found": self.NOT_FOUND},
        )

    def name(self) -> str:
        return self.wait_for_element_visible(self.HEADING).text

    def text(self) -> str:
        return self.get_body_text()

    def events(self) -> list[str]:
        """What each event of the history says, newest first."""
        self.wait_for_element_visible(self.EVENTS_SETTLED)
        return [event.text for event in self.driver.find_elements(*self.EVENTS)]

    def event_photo_texts(self) -> list[str]:
        """The descriptions of the photos in the history."""
        return [
            image.get_attribute("alt") or ""
            for event in self.driver.find_elements(*self.EVENTS)
            for image in event.find_elements(By.TAG_NAME, "img")
        ]

    def has_extras(self) -> bool:
        """Whether the page has a year in review or a comparison. Asked once the history below them has settled, which
        needs one answer of the server more than they do."""
        self.wait_for_element_visible(self.EVENTS_SETTLED)
        return any(self.driver.find_elements(*part) for part in (self.YEAR_REVIEW, self.COMPARISON))

    def year_review(self) -> str:
        """The year in one sentence, under its heading."""
        return self.wait_for_element_visible(self.YEAR_REVIEW).text

    def compared_photos(self) -> list[tuple[str, str]]:
        """Caption and description of the two photos next to each other, the older one first."""
        return [
            (
                figure.find_element(By.TAG_NAME, "figcaption").text,
                figure.find_element(By.TAG_NAME, "img").get_attribute("alt") or "",
            )
            for figure in self.wait_for_element_visible(self.COMPARISON).find_elements(
                By.TAG_NAME, "figure"
            )
        ]

    def has_app_navigation(self) -> bool:
        return bool(self.driver.find_elements(*self.APP_NAVIGATION))

    def wait_for_address(self, address: str) -> None:
        """Until the address bar shows the address people can pass on, without what the shell added."""
        self.poll().until(EC.url_to_be(f"{self.base_url}/p/{address}"))

    def link_relations(self) -> list[str]:
        return [link.get_attribute("rel") or "" for link in self.driver.find_elements(*self.LINKS)]

    def report(self, reason: str, message: str) -> None:
        """Fill in and send the report form."""
        self.scroll_and_click(self.wait_for_element_clickable(self.REPORT))
        self.wait_for_element_visible(self.REPORT_DIALOG)
        self.open_select("reason")
        self.click_menu_option(
            self.wait_for_element_visible(
                (By.CSS_SELECTOR, f"li[role='option'][data-value='{reason}']")
            )
        )
        self.wait_for_element_visible(self.REPORT_MESSAGE).send_keys(message)

    def send_report(self) -> None:
        self.scroll_and_click(self.wait_for_element_clickable(self.REPORT_SUBMIT))
        self.wait_for_element_visible(self.REPORT_SENT)
