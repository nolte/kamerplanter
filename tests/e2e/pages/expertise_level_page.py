"""Page object for REQ-021 Experience Level (UI-Erfahrungsstufen) interactions."""

from __future__ import annotations

import time

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC

from .base_page import DEFAULT_TIMEOUT, DIALOG_SELECTOR, BasePage


class ExpertiseLevelPage(BasePage):
    """Interact with experience-level UI across AccountSettings, Sidebar, and dialogs.

    Covers:
    - ExperienceLevelSwitcher (AccountSettingsPage, group ``display``, section ``experience``)
    - Navigation tiering in the Sidebar
    - ShowAllFieldsToggle in create dialogs
    - ExpertiseFieldWrapper field visibility
    """

    ACCOUNT_SETTINGS_PATH = "/settings"

    # ── Experience toggle buttons (AccountSettingsPage) ──────────────
    TOGGLE_BEGINNER = (By.CSS_SELECTOR, "[data-testid='experience-toggle-beginner']")
    TOGGLE_INTERMEDIATE = (By.CSS_SELECTOR, "[data-testid='experience-toggle-intermediate']")
    TOGGLE_EXPERT = (By.CSS_SELECTOR, "[data-testid='experience-toggle-expert']")
    TOGGLE_BUTTON_GROUP = (By.CSS_SELECTOR, ".MuiToggleButtonGroup-root")

    # ── AccountSettingsPage ──────────────────────────────────────────
    ACCOUNT_SETTINGS_PAGE = (By.CSS_SELECTOR, "[data-testid='account-settings-page']")

    # ── Sidebar ──────────────────────────────────────────────────────
    SIDEBAR = (By.CSS_SELECTOR, "[data-testid='sidebar']")
    #: ``Sidebar.tsx`` renders this hint iff ``level === 'beginner'`` -- and
    #: ``useExpertiseLevel`` reports ``'beginner'`` as the *fallback* while the
    #: preferences are not loaded. So after a full page load the hint is there
    #: until a level other than beginner has arrived from the server.
    NAV_BEGINNER_HINT = (By.CSS_SELECTOR, "[data-testid='nav-beginner-hint']")
    #: A nav item only the expert tier renders (module ``phases`` is ``expert`` in
    #: ``moduleCatalog.ts``). Rendered while the level is unknown too, because
    #: ``isNavVisible`` fails open -- which is what makes it a settle sentinel.
    #: Its module must stay out of ``conftest._E2E_TOGGLEABLE_MODULES``: the
    #: force-enable override renders an item at *every* level, and the field
    #: tests run with that override (#3345). Both halves are pinned by
    #: ``tests/e2e_selftest/test_level_settled.py``.
    LEVEL_SENTINEL_PATH = "/phasen/definitionen"
    LEVELS = ("beginner", "intermediate", "expert")

    # ── Snackbar ─────────────────────────────────────────────────────
    SNACKBAR_SUCCESS = (
        By.CSS_SELECTOR,
        "#notistack-snackbar, "
        ".SnackbarItem-variantSuccess, "
        "[class*='notistack-MuiContent-success'], "
        "[class*='notistack-MuiContent'] .MuiTypography-root",
    )

    # ── ShowAllFieldsToggle ──────────────────────────────────────────
    SHOW_ALL_FIELDS_BUTTON = (By.CSS_SELECTOR, "button:has(> .MuiSvgIcon-root)")

    # ── Create dialog ────────────────────────────────────────────────
    # SpeciesCreateDialog has data-testid='species-create-dialog'.
    # PlantingRunCreateDialog has no custom testid, only role='dialog'.
    #
    # The former fallback chain "[data-testid='species-create-dialog'],
    # div[role='dialog']" was NOT protection: a CSS selector list matches in
    # document order, not in listed order, so below the `md` breakpoint the
    # keepMounted sidebar Drawer paper (which also carries role='dialog') still
    # won. Both alternatives are scoped to the MuiDialog subtree instead.
    CREATE_DIALOG = (
        By.CSS_SELECTOR,
        f"[data-testid='species-create-dialog'], {DIALOG_SELECTOR}",
    )
    CREATE_BUTTON = (By.CSS_SELECTOR, "[data-testid='create-button']")

    # ── Species list page ────────────────────────────────────────────
    SPECIES_LIST_PAGE = (By.CSS_SELECTOR, "[data-testid='species-list-page']")
    SPECIES_CREATE_BUTTON = (By.CSS_SELECTOR, "[data-testid='create-button']")

    # ── Planting run list page ───────────────────────────────────────
    PLANTING_RUN_LIST_PAGE = (By.CSS_SELECTOR, "[data-testid='planting-run-list-page']")

    def __init__(self, driver: WebDriver, base_url: str) -> None:
        super().__init__(driver, base_url)

    # ── Navigation ───────────────────────────────────────────────────

    def open_experience_tab(self) -> ExpertiseLevelPage:
        """Navigate to the settings group "Display & behaviour" at its experience section (F-11)."""
        self.navigate(f"{self.ACCOUNT_SETTINGS_PATH}/display#experience")
        self.wait_for_element(self.ACCOUNT_SETTINGS_PAGE)
        self.wait_for_element(self.TOGGLE_BEGINNER)
        return self

    def open_species_list(self) -> ExpertiseLevelPage:
        """Navigate to the species list page."""
        self.navigate("/stammdaten/species")
        self.wait_for_element(self.SPECIES_LIST_PAGE)
        self.wait_for_loading_complete()
        return self

    def open_planting_run_list(self) -> ExpertiseLevelPage:
        """Navigate to the planting run list page."""
        self.navigate("/durchlaeufe/planting-runs")
        self.wait_for_element(self.PLANTING_RUN_LIST_PAGE)
        self.wait_for_loading_complete()
        return self

    # ── Experience level switching ───────────────────────────────────

    def get_active_toggle_level(self) -> str:
        """Return the currently selected experience level ('beginner', 'intermediate', 'expert').

        Detects MUI ToggleButton selected state via the ``Mui-selected`` class.
        """
        for level in ("beginner", "intermediate", "expert"):
            locator = (By.CSS_SELECTOR, f"[data-testid='experience-toggle-{level}']")
            el = self.wait_for_element(locator)
            classes = el.get_attribute("class") or ""
            if "Mui-selected" in classes:
                return level
        return "unknown"

    def click_level(self, level: str) -> None:
        """Click one of the three experience level toggle buttons.

        Args:
            level: One of 'beginner', 'intermediate', 'expert'.
        """
        locator = (By.CSS_SELECTOR, f"[data-testid='experience-toggle-{level}']")
        btn = self.wait_for_element_clickable(locator)
        self.scroll_and_click(btn)

    def is_toggle_visible(self) -> bool:
        """Check if the experience toggle button group is visible."""
        elements = self.driver.find_elements(*self.TOGGLE_BUTTON_GROUP)
        return len(elements) > 0 and elements[0].is_displayed()

    # ── Snackbar ─────────────────────────────────────────────────────

    def wait_for_saved_snackbar(self, timeout: int = DEFAULT_TIMEOUT) -> str:
        """Wait for a success snackbar and return its text.

        Falls back to a short sleep if the snackbar is not detectable (notistack
        auto-dismiss or non-standard rendering).
        """
        import time

        try:
            el = self.poll(timeout).until(EC.visibility_of_element_located(self.SNACKBAR_SUCCESS))
            return el.text
        except Exception:
            # Snackbar may have auto-dismissed or uses a non-matching selector.
            # Brief pause to let the state settle.
            time.sleep(1)
            return ""

    # ── Sidebar / Navigation tiering ─────────────────────────────────

    #: Bound for the settle poll in :meth:`is_nav_item_visible`. Short by
    #: design: the tier-load window is polled by the ``wait_for_nav_item_*``
    #: wrappers, this only rides out a re-render between lookup and read.
    NAV_ITEM_SETTLE_TIMEOUT = 2.0

    def is_nav_item_visible(self, path: str, timeout: float = NAV_ITEM_SETTLE_TIMEOUT) -> bool:
        """Check whether the sidebar renders the nav item for *path* in this tier.

        Opens the drawer first. Below the `md` breakpoint (mobile AND tablet)
        the sidebar is a *temporary*, `keepMounted` Drawer that `uiSlice` seeds
        closed at narrow widths, so every nav item -- ``/dashboard`` included --
        reads as not displayed while it is shut. Without this the assertion
        measures the drawer's open state, not experience-level nav tiering.

        Two further mechanics this must not conflate with "hidden for this
        tier", because `Sidebar` expresses tiering by *not rendering* an item
        (``isItemVisible`` returns ``null``) -- so "not in the DOM" is the only
        truthful hidden signal:

        * The drawer's nav is a scroll container (``Sidebar.tsx``: ``<Box
          component="nav" sx={{ overflow: 'auto', flex: 1 }}>``). An item far
          down the expert-tier list -- ``/pflanzenschutz/pests`` sits roughly
          400 px below the fold -- is rendered but clipped, and Selenium reports
          ``is_displayed() == False`` for an element hidden by an ancestor's
          overflow. Hence the scroll-into-view before the read.
        * The read is polled rather than single-shot. The drawer's ~225 ms slide
          used to act as an implicit settle barrier between
          ``visibility_of_element_located(SIDEBAR_PAPER)`` and the immediately
          following read; that is an accident of animation timing, not a
          synchronisation primitive, and it vanished the moment the harness
          asked the app for reduced motion. A durable condition-based poll does
          not depend on how long an animation happens to take.

        A missing element returns ``False`` at once: that is already a settled
        answer, and polling it would make every ``wait_for_nav_item_hidden``
        call pay this timeout.
        """
        self.ensure_sidebar_open()
        locator = (By.CSS_SELECTOR, f"[data-testid='nav-{path}']")
        deadline = time.time() + timeout
        while True:
            elements = self.driver.find_elements(*locator)
            if not elements:
                return False
            if self.is_displayed_in_scroll_container(elements[0]):
                return True
            if time.time() >= deadline:
                return False
            time.sleep(0.1)  # poll interval for the explicit visibility condition

    def wait_for_nav_item_visible(self, path: str, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """Poll until a sidebar nav item becomes visible, then return True (or False on timeout).

        Rides out a render in progress (drawer opening, route mounting). It does
        **not** prove a tier: ``isNavVisible`` fails *open* while ``levelKnown``
        is false, so during the preferences fetch every item is visible and this
        returns ``True`` at once. Call :meth:`wait_for_level_settled` first.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.is_nav_item_visible(path):
                return True
            time.sleep(0.3)
        return False

    def wait_for_nav_item_hidden(self, path: str, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """Poll until a sidebar nav item becomes hidden, then return True (or False on timeout).

        The counterpart to ``wait_for_nav_item_visible``. ``isNavVisible`` fails
        *open* (shows every item) while ``levelKnown`` is still false, so this
        does ride out the load window -- but it only proves the tier of the one
        item it names. Call :meth:`wait_for_level_settled` first; after it a
        plain ``not is_nav_item_visible(...)`` is enough.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self.is_nav_item_visible(path):
                return True
            time.sleep(0.3)
        return not self.is_nav_item_visible(path)

    def is_level_settled(self, level: str) -> bool:
        """Return whether *level* is loaded, not a fallback -- read off the sidebar.

        One instantaneous, non-throwing read of two DOM facts that
        ``Sidebar.tsx`` derives from the same ``useExpertiseLevel()`` call the
        nav tiering uses:

        * the beginner hint (:attr:`NAV_BEGINNER_HINT`) -- rendered iff
          ``level === 'beginner'``, where ``level`` falls back to ``'beginner'``
          while no preferences are loaded;
        * the expert-only sentinel item (:attr:`LEVEL_SENTINEL_PATH`) -- rendered
          iff ``!levelKnown || level === 'expert'``, because ``isNavVisible``
          fails open.

        Together they separate the states a nav assertion must not confuse:

        ==========  ========  =====================================================
        hint        sentinel  state
        ==========  ========  =====================================================
        present     present   level unknown: preferences in flight, nav fails open
        present     absent    **beginner**, known
        absent      absent    **intermediate**, known
        absent      present   **expert** loaded
        ==========  ========  =====================================================

        The expert row is the one a "wait for a hidden item" cannot reach: expert
        hides nothing. Its signal is the hint *leaving* -- the store then holds a
        level from the server that is not beginner -- while the sentinel is still
        rendered. For expert the fail-open branch and the settled branch render
        the same nav, so nothing further has to be waited out.

        Limit of the expert row: an *intermediate* user shows it too during a
        preferences *re*-fetch (``loading`` true with the old value still in the
        store), and the visible-only asserts of an expert test would pass on it.
        The DOM cannot tell the two apart. What excludes it is the callers'
        order: a full page load starts from an empty store and fetches once
        (``AuthProvider``), so "navigate, then settle" never passes through a
        re-fetch.

        DOM presence is the right read for both: ``Sidebar`` expresses hiding by
        not rendering, and below ``md`` the ``keepMounted`` drawer keeps its
        content in the DOM while closed -- so this neither needs the drawer open
        nor mistakes a closed drawer for a tier.

        The E2E force-enable override does not disturb the signal: the
        sentinel's module is not in ``conftest._E2E_TOGGLEABLE_MODULES``, so the
        level alone decides whether it is rendered. A user who enables that
        module by hand would break it -- beginner and intermediate then time
        out loudly, while a loaded intermediate reads as expert.

        That the level is loaded says nothing about the *nav items* under the
        override, which stay visible at every level: a nav-tiering test still
        needs :meth:`clear_module_overrides` (and in full mode a user without
        server-side overrides).
        """
        if level not in self.LEVELS:
            raise ValueError(f"unknown experience level {level!r}; expected one of {self.LEVELS}")
        if not self.is_present(self.SIDEBAR):
            return False
        hint = self.is_present(self.NAV_BEGINNER_HINT)
        sentinel = self.is_present(
            (By.CSS_SELECTOR, f"[data-testid='nav-{self.LEVEL_SENTINEL_PATH}']")
        )
        if level == "beginner":
            return hint and not sentinel
        if level == "intermediate":
            return not hint and not sentinel
        return not hint and sentinel

    def describe_level_signal(self) -> str:
        """The raw facts :meth:`is_level_settled` reads, for a failure message.

        "Never settled" alone does not say whether the preferences fetch failed
        (hint and sentinel both present), the level is a different one, or the
        shell never mounted.
        """
        sentinel = (By.CSS_SELECTOR, f"[data-testid='nav-{self.LEVEL_SENTINEL_PATH}']")
        facts = {
            "sidebar": self.is_present(self.SIDEBAR),
            "beginner hint": self.is_present(self.NAV_BEGINNER_HINT),
            f"sentinel {self.LEVEL_SENTINEL_PATH}": self.is_present(sentinel),
        }
        return ", ".join(f"{k}: {'present' if v else 'absent'}" for k, v in facts.items())

    def wait_for_level_settled(self, level: str, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """Poll until the app tiers on the *loaded* level; ``False`` on timeout.

        Call this after every full page load and **before** any read of nav or
        form-field visibility. Until it returns ``True`` both are vacuous, in
        opposite directions: ``isNavVisible`` fails *open*, so every nav item is
        rendered and "visible at level X" passes for an item of any tier
        (#3317); ``isFieldVisible`` falls back to *beginner*, so every tiered
        field is absent and "hidden at level X" passes likewise (#3345).
        See :meth:`is_level_settled` for the signal and its limits.

        The ordering is pinned by
        ``tests/e2e_selftest/test_req021_nav_reads_follow_level_settle.py``.
        """
        if level not in self.LEVELS:
            raise ValueError(f"unknown experience level {level!r}; expected one of {self.LEVELS}")
        try:
            self.poll(timeout).until(lambda _driver: self.is_level_settled(level))
        except TimeoutException:
            return False
        return True

    def clear_module_overrides(self) -> None:
        """Drop the E2E per-module visibility override (REQ-042 / REQ-021).

        The browser fixture seeds ``kp-module-visibility`` in localStorage with
        every module ``enabled`` so module-guarded pages are reachable. That
        override short-circuits the experience-level check, so nav-tiering tests
        (which assert that advanced items are *hidden* at lower levels) must
        remove it first. The next full navigation re-reads localStorage, so the
        sidebar then reflects pure experience-level tiering.
        """
        self.driver.execute_script("window.localStorage.removeItem('kp-module-visibility');")

    # ── Confirm dialog (window.confirm for downgrade) ────────────────

    def accept_confirm_dialog(self) -> None:
        """Accept a browser-native window.confirm dialog."""
        alert = self.poll(DEFAULT_TIMEOUT).until(EC.alert_is_present())
        alert.accept()

    def dismiss_confirm_dialog(self) -> None:
        """Dismiss (cancel) a browser-native window.confirm dialog."""
        alert = self.poll(DEFAULT_TIMEOUT).until(EC.alert_is_present())
        alert.dismiss()

    def is_confirm_dialog_present(self) -> bool:
        """Check if a browser-native alert/confirm dialog is present."""
        try:
            self.poll(3).until(EC.alert_is_present())
            return True
        except Exception:
            return False

    # ── ShowAllFieldsToggle ──────────────────────────────────────────

    def find_show_all_fields_button(self) -> WebElement | None:
        """Find the ShowAllFieldsToggle button in the current dialog.

        The button text is either 'Alle Felder anzeigen' or 'Weniger Felder anzeigen' (DE).
        Searches within the currently open dialog to avoid matching buttons outside.
        """
        import time

        time.sleep(0.3)  # Wait for React re-render

        # Search within dialog first, then fallback to page-wide search
        containers = self.driver.find_elements(By.CSS_SELECTOR, DIALOG_SELECTOR)
        if not containers:
            containers = [self.find_present((By.TAG_NAME, "body"))]

        for container in containers:
            buttons = container.find_elements(By.CSS_SELECTOR, "button.MuiButton-root")
            for btn in buttons:
                if not btn.is_displayed():
                    continue
                text = btn.text.strip().lower()
                if any(
                    kw in text
                    for kw in (
                        "alle felder",
                        "weniger felder",
                        "show all fields",
                        "show fewer fields",
                        "all fields",
                        "fewer fields",
                    )
                ):
                    return btn

        # Fallback: search by icon presence (ExpandMore/ExpandLess)
        for container in containers:
            buttons = container.find_elements(
                By.CSS_SELECTOR,
                "button.MuiButton-root:has(svg[data-testid='ExpandMoreIcon']), "
                "button.MuiButton-root:has(svg[data-testid='ExpandLessIcon'])",
            )
            for btn in buttons:
                if btn.is_displayed():
                    return btn

        return None

    def click_show_all_fields(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Click the ShowAllFieldsToggle and return only once its state has flipped (#1902).

        The toggle is a disclosure button: ``aria-expanded`` flips with the global
        ``showAllFieldsOverride`` flag, in the same commit that shows or hides the
        gated fields. The click used to be followed by ``time.sleep(0.5)`` and a
        return, whatever had happened. It now reads the state before the click and
        waits for it to change, so a click that did not land fails *here*, naming
        the state, instead of a later field assertion failing with no reason.

        The toggle is re-found on every poll: the dialog re-renders on the flip.
        """
        btn = self.find_show_all_fields_button()
        if btn is None:
            raise ValueError("ShowAllFieldsToggle button not found in the dialog")
        before = btn.get_attribute("aria-expanded")
        if before not in ("true", "false"):
            raise AssertionError(
                f"ShowAllFieldsToggle exposes no aria-expanded state (got {before!r}); "
                "its effect cannot be waited for"
            )
        self.scroll_and_click(btn)

        def _flipped(_driver: WebDriver) -> bool:
            current = self.find_show_all_fields_button()
            return current is not None and current.get_attribute("aria-expanded") != before

        try:
            self.poll(timeout).until(_flipped)
        except TimeoutException as exc:
            raise AssertionError(
                f"ShowAllFieldsToggle did not change state within {timeout}s "
                f"(aria-expanded stayed {before!r})"
            ) from exc

    def get_show_all_fields_text(self) -> str:
        """Return the current text of the ShowAllFieldsToggle button."""
        btn = self.find_show_all_fields_button()
        if btn is None:
            return ""
        return btn.text.strip()

    def is_show_all_fields_visible(self) -> bool:
        """Check if the ShowAllFieldsToggle button is visible."""
        btn = self.find_show_all_fields_button()
        return btn is not None and btn.is_displayed()

    # ── Form field visibility ────────────────────────────────────────

    def is_form_field_visible(self, field_name: str) -> bool:
        """Check if a form field with the given name is visible in the current dialog.

        Uses the ``data-testid='form-field-{field_name}'`` pattern.
        ExpertiseFieldWrapper returns null (removes element from DOM) when field
        is hidden, so we check element existence AND visibility.

        ``False`` proves a tier only once the level is loaded: before that every
        tiered field is absent. Call :meth:`wait_for_level_settled` first.
        """
        import time

        time.sleep(0.2)  # Brief pause for React re-render after toggle
        locator = (By.CSS_SELECTOR, f"[data-testid='form-field-{field_name}']")
        elements = self.driver.find_elements(*locator)
        if not elements:
            return False
        # Check if any matching element is displayed (there may be multiple in nested dialogs)
        return any(el.is_displayed() for el in elements)

    def wait_for_form_field_visible(self, field_name: str, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """Poll until a form field becomes visible, then return True (or False on timeout).

        Rides out a render in progress. It does not prove which level is loaded;
        call :meth:`wait_for_level_settled` first, as for every field read.
        """
        import time

        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.is_form_field_visible(field_name):
                return True
            time.sleep(0.3)  # poll interval for the explicit field-visibility condition
        return False

    def get_visible_form_field_names(self) -> list[str]:
        """Return a list of all visible form field names in the current dialog."""
        elements = self.driver.find_elements(By.CSS_SELECTOR, "[data-testid^='form-field-']")
        names = []
        for el in elements:
            if el.is_displayed():
                testid = el.get_attribute("data-testid") or ""
                name = testid.replace("form-field-", "")
                if name:
                    names.append(name)
        return names

    # ── Create dialog interactions ───────────────────────────────────

    def open_species_create_dialog(self) -> None:
        """Open the SpeciesCreateDialog from the species list page."""
        btn = self.wait_for_element_clickable(self.SPECIES_CREATE_BUTTON)
        self.scroll_and_click(btn)
        # SpeciesCreateDialog has data-testid='species-create-dialog'
        self.wait_for_element_visible((By.CSS_SELECTOR, "[data-testid='species-create-dialog']"))

    def open_planting_run_create_dialog(self) -> None:
        """Open the PlantingRunCreateDialog from the planting run list page."""
        btn = self.wait_for_element_clickable(self.CREATE_BUTTON)
        self.scroll_and_click(btn)
        # PlantingRunCreateDialog uses MUI Dialog without custom data-testid
        self.wait_for_element_visible((By.CSS_SELECTOR, DIALOG_SELECTOR))

    def close_create_dialog(self) -> None:
        """Close an open create dialog via the cancel button.

        Through :meth:`cancel_form_dialog`: a dialog that pre-fills defaults or
        was touched by the test is dirty and asks "discard changes?" first
        (#3019); that prompt is confirmed there.
        """
        self.cancel_form_dialog((By.CSS_SELECTOR, "[data-testid='form-cancel-button']"))
        # Wait for any dialog to close
        self.poll(DEFAULT_TIMEOUT).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, DIALOG_SELECTOR))
        )

    def is_create_dialog_open(self) -> bool:
        """Check if a create dialog is currently open."""
        # Check for both data-testid and role-based selectors
        for sel in ["[data-testid='species-create-dialog']", DIALOG_SELECTOR]:
            elements = self.driver.find_elements(By.CSS_SELECTOR, sel)
            if elements and elements[0].is_displayed():
                return True
        return False

    # ── Direct URL navigation (for testing no-access-control) ────────

    def navigate_direct(self, path: str, settled: tuple[str, str]) -> None:
        """Navigate to an arbitrary *path* and wait until *settled* is rendered.

        *settled* is mandatory rather than optional: every caller asserts that
        the target route rendered *without* an error, and "no error is on
        screen" is trivially true of a route that has not mounted yet -- a
        lazily-imported chunk still in flight leaves the app chrome alone in the
        DOM, so an unwaited negative assertion cannot fail. Naming the route's
        own root turns that into a real check.
        """
        self.navigate(path)
        self.wait_for_element(settled)
