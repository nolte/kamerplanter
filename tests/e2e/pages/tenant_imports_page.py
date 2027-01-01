"""Page object for the garden import of the platform admin, ``/admin/tenant-imports`` (REQ-056 §8.4)."""

from __future__ import annotations

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver

from .base_page import DEFAULT_TIMEOUT, BasePage

#: The pre-check runs in a background worker; the page asks for its state every three seconds.
PRE_CHECK_TIMEOUT = 90


class TenantImportsPage(BasePage):
    """Upload an archive and read what its pre-check found."""

    PATH = "/admin/tenant-imports"

    PAGE = (By.CSS_SELECTOR, "[data-testid='tenant-import-admin-page']")
    FILE_INPUT = (By.CSS_SELECTOR, "[data-testid='tenant-import-file-input']")
    FILE_INFO = (By.CSS_SELECTOR, "[data-testid='tenant-import-file-info']")
    SUBMIT = (
        By.CSS_SELECTOR,
        "[data-testid='tenant-import-upload-form'] [data-testid='form-submit-button']",
    )
    PASSWORD = (By.CSS_SELECTOR, "[data-testid='tenant-import-dialog'] input[type='password']")
    CONFIRM = (By.CSS_SELECTOR, "[data-testid='tenant-import-confirm']")
    FAILED = (By.CSS_SELECTOR, "[data-testid='tenant-import-failed']")
    ENTRIES = (By.CSS_SELECTOR, "[data-testid='tenant-import-missing-entries'] li")
    ADVICE = (By.CSS_SELECTOR, "[data-testid='tenant-import-advice']")

    def __init__(self, driver: WebDriver, base_url: str) -> None:
        super().__init__(driver, base_url)

    def open(self) -> TenantImportsPage:
        """Navigate to the page and wait until it rendered."""
        self.navigate(self.PATH)
        self.wait_for_content(self.PAGE, "garden import page")
        return self

    def upload(self, archive_path: str, file_name: str, password: str) -> None:
        """Choose the archive and confirm the upload with the admin's password."""
        file_input = self.wait_for_element(self.FILE_INPUT)
        # The input is hidden behind its button; the driver only types into a displayed one.
        self.driver.execute_script("arguments[0].hidden = false;", file_input)
        file_input.send_keys(archive_path)
        self.poll(DEFAULT_TIMEOUT).until(
            lambda _driver: file_name in self.wait_for_element(self.FILE_INFO).text
        )
        self.scroll_and_click(self.wait_for_element_clickable(self.SUBMIT))
        self.clear_and_fill(self.wait_for_element_visible(self.PASSWORD), password)
        self.scroll_and_click(self.wait_for_element_clickable(self.CONFIRM))

    def refusal_text(self) -> str:
        """Wait for the pre-check to refuse the archive; the whole message."""
        message = self.wait_for_element_visible(self.FAILED, timeout=PRE_CHECK_TIMEOUT)
        self.scroll_into_view(message)
        return message.text

    def refused_entries(self) -> list[str]:
        """The entries the message names, one line each."""
        return [entry.text for entry in self.driver.find_elements(*self.ENTRIES)]

    def advice(self) -> list[str]:
        """The next steps the message gives."""
        return [step.text for step in self.driver.find_elements(*self.ADVICE)]

    def message_fits_its_width(self) -> bool:
        """Whether the message needs no horizontal scrolling."""
        message = self.wait_for_element_visible(self.FAILED)
        return bool(
            self.driver.execute_script(
                "return arguments[0].scrollWidth <= arguments[0].clientWidth + 1;", message
            )
        )
