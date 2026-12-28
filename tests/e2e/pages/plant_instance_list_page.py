"""Page object for the Plant Instance list page."""

from __future__ import annotations

from contextlib import suppress

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver

from .base_page import IMPLICIT_WAIT_EQUIVALENT, BasePage


class PlantInstanceListPage(BasePage):
    """Interact with the Plant Instances list (``/pflanzen/plant-instances``)."""

    PATH = "/pflanzen/plant-instances"

    # ── Page-level locators ────────────────────────────────────────────
    PAGE = (By.CSS_SELECTOR, "[data-testid='plant-instance-list-page']")
    CREATE_BUTTON = (By.CSS_SELECTOR, "[data-testid='create-button']")
    TABLE = (By.CSS_SELECTOR, "[data-testid='data-table']")
    TABLE_ROWS = (By.CSS_SELECTOR, "[data-row-key]")
    SEARCH_INPUT = (By.CSS_SELECTOR, "[data-testid='table-search-input'] input")
    SEARCH_CHIP = (By.CSS_SELECTOR, "[data-testid='search-chip']")
    SORT_CHIP = (By.CSS_SELECTOR, "[data-testid='sort-chip']")
    RESET_FILTERS = (By.CSS_SELECTOR, "[data-testid='reset-filters-button']")
    SHOWING_COUNT = (By.CSS_SELECTOR, "[data-testid='showing-count']")
    EMPTY_STATE = (By.CSS_SELECTOR, "[data-testid='empty-state']")

    # ── Create dialog locators ─────────────────────────────────────────
    CREATE_DIALOG = (By.CSS_SELECTOR, ".MuiDialog-root [role='dialog']")
    FORM_SPECIES = (By.CSS_SELECTOR, "[data-testid='form-field-species_key']")
    FORM_SPECIES_INPUT = (By.CSS_SELECTOR, "[data-testid='form-field-species_key'] input")
    FORM_PLANT_NAME = (By.CSS_SELECTOR, "[data-testid='form-field-plant_name'] input")
    FORM_INSTANCE_ID = (By.CSS_SELECTOR, "[data-testid='form-field-instance_id'] input")
    FORM_SUBMIT = (By.CSS_SELECTOR, "[data-testid='form-submit-button']")
    FORM_CANCEL = (By.CSS_SELECTOR, "[data-testid='form-cancel-button']")

    def __init__(self, driver: WebDriver, base_url: str) -> None:
        super().__init__(driver, base_url)

    def open(self) -> PlantInstanceListPage:
        """Navigate to the plant instances list and wait for it to load."""
        self.navigate(self.PATH)
        self.wait_for_element(self.PAGE)
        self.wait_for_loading_complete()
        return self

    # ── Table interactions ─────────────────────────────────────────────

    #: The three states this list settles into: rows, the terminal "no source
    #: data" `EmptyState`, or the terminal "search matched nothing" panel
    #: `DataTable` renders while the source rows are still there. `PAGE` mounts
    #: synchronously -- before the first fetch resolves -- so a read taken
    #: right after `open()` can land in a frame where none of the three has
    #: committed yet, the same just-navigated window `wait_for_dashboard_content`
    #: was built for (`pflege_dashboard_page.py`). `wait_for_loading_complete()`
    #: cannot close that window: it is satisfied whenever no skeleton has
    #: mounted *yet*, which is exactly true in that same frame.
    #:
    #: What this does **not** cover: a read taken while a specific search
    #: term's ~300 ms debounce is still in flight. The *previous*, unfiltered
    #: rows keep `TABLE_ROWS` satisfied throughout that window, so this anchor
    #: is a no-op there -- a caller reading after `search()` needs
    #: `wait_for_search_applied`/`wait_for_row_identity` first, which wait for
    #: a *new* thing rather than for "something, anything". Every search
    #: call site in this suite already does that (see `_journey_helpers.py`,
    #: `test_req001_plant_instance.py`).
    def wait_for_list_content(self, timeout: int = IMPLICIT_WAIT_EQUIVALENT) -> None:
        """Wait until the table has rows, its empty state, or its no-results panel.

        Deliberately does not raise: this is an *anchor* for the readers below,
        not an assertion of its own. A tenant with no plant instances is a
        state the caller's own assertion must still be able to observe.
        """
        with suppress(AssertionError):
            self.wait_for_any_present(
                (self.TABLE_ROWS, self.EMPTY_STATE, self.NO_SEARCH_RESULTS),
                "plant instance list content",
                timeout=timeout,
            )

    def get_row_count(self) -> int:
        """Return the number of visible table rows.

        Anchored on :meth:`wait_for_list_content`. Several call sites gate a
        `pytest.skip(...)` or a bidirectional count comparison on this,
        immediately after `open()` -- an unanchored `0` read in the pre-fetch
        window before `open()`'s data has arrived is indistinguishable from a
        table that genuinely has no rows, which is the `has_care_card` defect
        class this mirrors (#946).
        """
        self.wait_for_list_content()
        rows = self.driver.find_elements(*self.TABLE_ROWS)
        return len(rows)

    #: Column id of the identifying column (PlantInstanceListPage `columns`).
    INSTANCE_ID_COLUMN_ID = "instanceId"

    def get_first_column_texts(self) -> list[str]:
        """Return each visible row's identifying text.

        Addressed by column id, not by position: the leading ``<td>`` is the
        cover-photo column (empty text), so ``cells[0]`` yielded empty strings
        on the desktop table -- and an empty list in the mobile card layout,
        where there is no ``<td>`` at all. In the card layout this resolves to
        the card title (the plant's display name).
        """
        return self.get_column_texts(self.INSTANCE_ID_COLUMN_ID)

    def get_column_headers(self) -> list[str]:
        """Return all visible column header texts."""
        headers = self.driver.find_elements(By.CSS_SELECTOR, "[data-testid='data-table'] th")
        return [h.text for h in headers if h.text]

    #: Column the row is activated through. Deliberately not the row centre:
    #: the row carries a `location` link, a `plantingRun` link and an actions
    #: button, all of which `stopPropagation`. `instanceId` renders
    #: `r.instance_id` and carries no `hideBelowBreakpoint`.
    ROW_CLICK_COLUMN_ID = INSTANCE_ID_COLUMN_ID

    def click_row(self, index: int = 0) -> None:
        """Open the plant instance at *index* via its inert id cell."""
        self.click_data_table_row(
            index, self.ROW_CLICK_COLUMN_ID, self.TABLE_ROWS, "plant instance row"
        )

    # ── Search and filter ──────────────────────────────────────────────

    def search(self, term: str) -> None:
        """Type *term* into the search field.

        Uses ``clear_and_fill`` rather than ``WebElement.clear()``: the search
        box is a React-controlled input, where ``clear()`` empties the DOM value
        without notifying React, so the previous term survives and the new one is
        appended to it — the defect measured on the substrate list as #802.

        Typing is only half the post-condition. The `DataTable` filter is
        client-side behind a 300 ms debounce, so on return the table may still
        render the *previous* rows; a caller that then reads or clicks a row must
        gate on :meth:`BasePage.wait_for_search_applied` (and, when it knows
        which record it wants, :meth:`BasePage.wait_for_row_identity`). This
        method deliberately does not do that itself: several call sites search
        for a term that must match *nothing*, and a wait for a filtered row would
        be wrong there.

        It does wait for the list to be *complete* first
        (:meth:`wait_for_all_pages_loaded`): the list renders its first page at
        once and appends the rest while a "loading more" hint is up (#3032), and
        a client-side search typed before the last page landed cannot find a
        plant that only a later page holds -- the newest plant, since the
        backend pages by ``_key`` ascending.
        """
        self.wait_for_all_pages_loaded()
        self.fill_table_search(self.SEARCH_INPUT, term)

    #: The hint `PlantInstanceListPage` shows while later pages of its progressive
    #: load are still arriving (#3032).
    LOADING_MORE = (By.CSS_SELECTOR, "[data-testid='plant-list-loading-more']")
    #: Budget for the complete load. Larger than ``DEFAULT_TIMEOUT`` on purpose:
    #: the shared CI tenant holds many pages, and paging through all of them is
    #: exactly the wait that used to sit behind the skeleton.
    ALL_PAGES_TIMEOUT = 90

    def wait_for_all_pages_loaded(self, timeout: int = ALL_PAGES_TIMEOUT) -> None:
        """Wait until neither the first-page skeleton nor the loading-more hint is shown.

        Both, not just the hint: a refetch (after a create) starts on the
        skeleton and only then switches to the hint, so the hint alone is absent
        in that first window. The refetch is dispatched in the same handler that
        closes the create dialog, so once the dialog is gone one of the two is
        already up.
        """

        def _complete(driver: WebDriver) -> bool:
            busy = driver.find_elements(*self.LOADING_SKELETON) + driver.find_elements(
                *self.LOADING_MORE
            )
            return not any(e.is_displayed() for e in busy)

        self.poll(timeout).until(_complete)

    def clear_search(self) -> None:
        """Clear the search field."""
        search_input = self.wait_for_element_clickable(self.SEARCH_INPUT)
        search_input.clear()
        search_input.send_keys(Keys.BACKSPACE)

    def click_reset_filters(self) -> None:
        """Click the reset filters button."""
        self.wait_for_element_clickable(self.RESET_FILTERS).click()

    def has_reset_filters_button(self) -> bool:
        """Return True if the reset-filters button is visible."""
        return len(self.driver.find_elements(*self.RESET_FILTERS)) > 0

    def get_showing_count_text(self) -> str:
        """Return the text of the showing-count element."""
        el = self.wait_for_element(self.SHOWING_COUNT)
        return el.text

    # ── Create dialog ──────────────────────────────────────────────────

    def click_create(self) -> None:
        """Click the Create button and wait for the dialog."""
        self.wait_for_element_clickable(self.CREATE_BUTTON).click()
        self.wait_for_element_visible(self.CREATE_DIALOG)

    def is_create_dialog_open(self) -> bool:
        """Return True if the create dialog is currently open."""
        return len(self.driver.find_elements(*self.CREATE_DIALOG)) > 0

    def wait_for_create_dialog_closed(self) -> None:
        """Wait until the create dialog has finished fading out.

        The post-condition of :meth:`submit_create_form` for any caller that
        goes on to touch the page *underneath* the dialog. The MUI Dialog's
        backdrop outlives the submit by the length of its fade transition, and
        an element covered by it is not interactable — measured as an
        ``ElementNotInteractableException`` from ``search()`` on the ``full``
        profile of run 31113673507 (#835).
        """
        self.wait_for_element_hidden(self.CREATE_DIALOG)

    def select_species(self, search_text: str) -> None:
        """Select a species in the SpeciesAutocompleteField by typing and picking the first option.

        The MUI Autocomplete requires typing to filter, then clicking the
        matching option from the dropdown listbox.
        """
        import time

        species_input = self.wait_for_element_clickable(self.FORM_SPECIES_INPUT)
        species_input.clear()
        species_input.send_keys(search_text)
        # bounded: MUI Autocomplete filters with a ~300ms client-side debounce
        # that exposes no DOM transition, so allow it to settle before picking
        time.sleep(0.5)

        option = self.wait_for_element_clickable((By.CSS_SELECTOR, "li[role='option']"))
        self.click_menu_option(option)
        self.wait_for_element_hidden((By.CSS_SELECTOR, "li[role='option']"))

    def fill_plant_name(self, name: str) -> None:
        """Fill the plant_name field in the create dialog."""
        el = self.wait_for_element_clickable(self.FORM_PLANT_NAME)
        self.clear_and_fill(el, name)

    def get_instance_id_value(self) -> str:
        """Return the current value of the instance_id field."""
        el = self.wait_for_element(self.FORM_INSTANCE_ID)
        return el.get_attribute("value") or ""

    def set_instance_id(self, instance_id: str) -> None:
        """Overwrite the auto-generated instance_id with an explicit value.

        Used by the self-provisioning core-lifecycle journeys to give the
        freshly created plant a recognizable, unique instance id so a later
        search can locate exactly this row.
        """
        el = self.wait_for_element_clickable(self.FORM_INSTANCE_ID)
        self.clear_and_fill(el, instance_id)

    def select_current_phase_by_index(self, index: int) -> None:
        """Select an entry in the 'Aktuelle Phase' (current_phase_key) MUI Select.

        Picks the option at *index* from the rendered option list. Negative
        indices count from the end (e.g. ``-2`` selects the second-to-last
        phase, useful to start a plant in a late phase such as 'flowering'
        for the Ist-Stand journey).

        The phases load after the species is chosen, so this waits for them and
        raises when none appear: a plant that silently starts in its first phase
        makes the journey test something else.
        """
        field = self.wait_for_element_clickable(
            (By.CSS_SELECTOR, "[data-testid='form-field-current_phase_key'] .MuiSelect-select")
        )
        self.scroll_and_click(field)
        option_locator = (By.CSS_SELECTOR, "li[role='option']")
        self.poll().until(
            lambda d: len(d.find_elements(*option_locator)) > 1,
            "The current-phase select offers no phases",
        )
        self.click_menu_option(self.driver.find_elements(*option_locator)[index])
        # MUI auto-closes on option click; ensure the popover is fully gone
        self.close_mui_dropdown()

    def get_current_phase_option_count(self) -> int:
        """Return how many options the current-phase select currently offers."""

        field = self.wait_for_element_clickable(
            (By.CSS_SELECTOR, "[data-testid='form-field-current_phase_key'] .MuiSelect-select")
        )
        self.scroll_and_click(field)
        try:
            self.poll(5).until(
                lambda d: len(d.find_elements(By.CSS_SELECTOR, "li[role='option']")) > 0
            )
        except Exception:
            pass
        count = len(self.driver.find_elements(By.CSS_SELECTOR, "li[role='option']"))
        self.close_mui_dropdown()
        return count

    def submit_create_form(self) -> None:
        """Submit the create form."""
        self.wait_and_click(self.FORM_SUBMIT)

    def cancel_create_form(self) -> None:
        """Cancel the create dialog."""
        self.cancel_form_dialog(self.FORM_CANCEL)

    def has_validation_error(self, field_name: str) -> bool:
        """Return True if a validation error is visible for *field_name*."""
        locator = (
            By.CSS_SELECTOR,
            f"[data-testid='form-field-{field_name}'] .MuiFormHelperText-root.Mui-error",
        )
        elements = self.driver.find_elements(*locator)
        return len(elements) > 0
