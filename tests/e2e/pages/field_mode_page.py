"""Page object for field mode of the garden plan (REQ-053 WP 5.1, tested in WP 5.4).

:class:`FieldModePage` - ``/standorte/sites/:key/plan?mode=field``: the bed list, the bed sheet, "Erledigt" and its
dialog, the quick-protocol chips and the undo snackbar (``FieldModeView`` / ``FieldBedSheet``), plus
:func:`set_phone_viewport`, which puts the browser at exactly 390 x 844 CSS px.

Every hook is a ``data-testid`` that exists in ``src/frontend/src/features/gardenPlanner/field/`` - none is guessed.
State-changing helpers read their effect back and fail loudly when it never arrives (`e2e-test-stability` §D);
there is no retry loop and no sleep: a wait is a condition on the page (the sheet's task section, a closed dialog,
a gone row, the snackbar's own appear/disappear stamps).
"""

from __future__ import annotations

import os

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait

from .base_page import BasePage


def _tid(testid: str) -> tuple[str, str]:
    return (By.CSS_SELECTOR, f"[data-testid='{testid}']")


def _text(element: WebElement) -> str:
    return " ".join((element.get_attribute("textContent") or "").split())


#: Counts every ``click`` the page receives on a button (a tap is a click on a touch device) from the moment it is
#: installed; ``window.__kpTapProbe`` is read back by :meth:`FieldModePage.taps_since_reset`.
_TAP_COUNTER = """
if (!window.__kpTapProbe) {
  window.__kpTapProbe = { count: 0, targets: [] };
  document.addEventListener('click', function (event) {
    var button = event.target && event.target.closest ? event.target.closest('button, [role="button"]') : null;
    if (button && event.isTrusted) {
      window.__kpTapProbe.count += 1;
      window.__kpTapProbe.targets.push(button.getAttribute('data-testid') || button.textContent.trim());
    }
  }, true);
}
window.__kpTapProbe.count = 0;
window.__kpTapProbe.targets = [];
return true;
"""


#: Stamps ``shown`` / ``hidden`` (``performance.now()``) of the first "Rückgängig" button that comes and goes.
_UNDO_LIFETIME_PROBE = """
window.__kpUndoLife = { shown: null, hidden: null };
var check = function () {
  var present = !!document.querySelector("[data-testid='care-undo']");
  var now = performance.now();
  var life = window.__kpUndoLife;
  if (present && life.shown === null) { life.shown = now; }
  if (!present && life.shown !== null && life.hidden === null) { life.hidden = now; }
};
new MutationObserver(check).observe(document.body, { childList: true, subtree: true });
check();
return true;
"""


class FieldModePage(BasePage):
    """Field mode of the garden plan at phone size: bed list, bed sheet, chips, undo."""

    PATH = "/standorte/sites/{key}/plan?mode=field"
    ROOT = _tid("garden-plan-field-mode")
    BED_LIST = _tid("field-bed-list")
    SHEET = _tid("field-bed-sheet")
    TASKS = _tid("field-tasks")
    SNACKBAR_UNDO = _tid("care-undo")
    COMPLETE_DIALOG = _tid("care-complete-dialog")
    COMPLETE_SUBMIT = _tid("care-complete-submit")
    #: Notistack renders the message and the action in one snackbar; the message is the text before the button.
    SNACKBAR = (
        By.CSS_SELECTOR,
        "#notistack-snackbar, .notistack-SnackbarContainer .MuiSnackbarContent-message",
    )

    def open(self, site_key: str) -> FieldModePage:
        """Open the plan of *site_key* in field mode and return once the bed list is on screen."""
        self.navigate(self.PATH.format(key=site_key))
        self.wait_for_content(
            self.ROOT, f"field mode of site {site_key}", require_no_skeleton=False
        )
        self.wait_for_content(self.BED_LIST, f"bed list of site {site_key}")
        return self

    # ── Bed list and sheet ─────────────────────────────────────────────

    def bed_row_keys(self) -> list[str]:
        return [
            (row.get_attribute("data-testid") or "")[len("field-bed-row-") :]
            for row in self.driver.find_elements(By.CSS_SELECTOR, "[data-testid^='field-bed-row-']")
        ]

    def tap_bed(self, bed_key: str) -> None:
        """Tap a bed row; return once its sheet shows the task section (the data arrived)."""
        self.wait_and_click(_tid(f"field-bed-row-{bed_key}"))
        self.wait_for_element(self.SHEET)
        self.wait_for_element(self.TASKS)

    def close_sheet(self) -> None:
        self.wait_and_click(_tid("field-sheet-close"))
        self.wait_for_element_hidden(self.SHEET)

    # ── Taps ───────────────────────────────────────────────────────────

    def start_counting_taps(self) -> None:
        """Count the button clicks from now on (the bed was chosen before this call)."""
        self.driver.execute_script(_TAP_COUNTER)

    def taps_since_reset(self) -> tuple[int, list[str]]:
        probe = self.driver.execute_script("return window.__kpTapProbe;")
        return int(probe["count"]), list(probe["targets"])

    # ── Done ───────────────────────────────────────────────────────────

    def done_button(self, task_key: str) -> WebElement:
        return self.wait_for_element(_tid(f"field-done-{task_key}"))

    def element_size(self, element: WebElement) -> tuple[float, float]:
        """The rendered size of *element* in CSS px."""
        size = self.driver.execute_script(
            "var r = arguments[0].getBoundingClientRect(); return [r.width, r.height];", element
        )
        return float(size[0]), float(size[1])

    def computed_font_px(self, element: WebElement) -> float:
        return float(
            self.driver.execute_script(
                "return parseFloat(getComputedStyle(arguments[0]).fontSize);", element
            )
        )

    def tap_done(self, task_key: str) -> None:
        """First tap: "Erledigt" - opens the short dialog."""
        self.scroll_into_view(self.done_button(task_key))
        self.wait_and_click(_tid(f"field-done-{task_key}"))
        self.wait_for_element(self.COMPLETE_DIALOG)

    def double_tap_done(self, task_key: str) -> None:
        """Two clicks on "Erledigt" inside the 300 ms guard (GP-UX-023): one dialog, never two."""
        button = self.done_button(task_key)
        self.scroll_into_view(button)
        ActionChains(self.driver).move_to_element(button).click().click().perform()
        self.wait_for_element(self.COMPLETE_DIALOG)

    def dialogs_open(self) -> int:
        return len(self.driver.find_elements(*self.COMPLETE_DIALOG))

    def tap_finish(self, what: str) -> None:
        """Second tap: "Fertig" - the dialog closes after the server accepted the completion."""
        self.wait_and_click(self.COMPLETE_SUBMIT)
        try:
            self.wait_for_element_hidden(self.COMPLETE_DIALOG)
        except TimeoutException as exc:
            raise AssertionError(
                f"{what}: the completion dialog did not close after 'Fertig'"
            ) from exc

    def double_tap_finish(self, what: str) -> None:
        """Two clicks on "Fertig" inside the 300 ms guard: one completion, and the dialog closes."""
        button = self.wait_for_element(self.COMPLETE_SUBMIT)
        ActionChains(self.driver).move_to_element(button).click().click().perform()
        try:
            self.wait_for_element_hidden(self.COMPLETE_DIALOG)
        except TimeoutException as exc:
            raise AssertionError(f"{what}: the completion dialog did not close") from exc

    def wait_for_task_gone(self, task_key: str, what: str) -> None:
        try:
            self.wait_for_element_hidden(_tid(f"field-task-{task_key}"))
        except TimeoutException as exc:
            raise AssertionError(
                f"{what}: task {task_key} is still listed in the bed sheet"
            ) from exc

    # ── Quick protocol and undo ────────────────────────────────────────

    def tap_chip(self, chip_id: str) -> None:
        self.wait_and_click(_tid(f"field-chip-{chip_id}"))

    def wait_for_undo_offer(self, what: str) -> str:
        """Wait until the snackbar with "Rückgängig" is up; return its message."""
        try:
            self.wait_for_element(self.SNACKBAR_UNDO)
        except TimeoutException as exc:
            raise AssertionError(f"{what}: no 'Rückgängig' snackbar appeared") from exc
        return self.snackbar_text()

    def snackbar_text(self) -> str:
        for candidate in self.driver.find_elements(*self.SNACKBAR):
            text = _text(candidate)
            if text:
                return text
        return ""

    def wait_for_snackbar(self, fragment: str, what: str) -> str:
        """Wait until the notification snackbar names *fragment*; return its message."""
        try:
            self.poll().until(lambda _d: fragment in self.snackbar_text())
        except TimeoutException as exc:
            raise AssertionError(
                f"{what}: no snackbar named {fragment!r}; it reads {self.snackbar_text()!r}"
            ) from exc
        return self.snackbar_text()

    def is_undo_offered(self) -> bool:
        return bool(self.driver.find_elements(*self.SNACKBAR_UNDO))

    def watch_undo_lifetime(self) -> None:
        """Install an in-page observer that stamps when the "Rückgängig" button appears and when it is gone.

        The stamps are ``performance.now()`` values taken by the page itself, so the 8 s of GP-FR-149 is measured
        where it happens, and the test waits for a *state* (the button is gone) instead of for a duration.

        The observer starts only once no "Rückgängig" button is in the DOM at all. Invisible is not enough: a
        snackbar that was just dismissed (:meth:`tap_undo` waits for invisibility) stays mounted through its exit
        transition (MUI: 195 ms), and an observer installed then stamps that leaving button as "shown" and its
        unmount as "hidden" - TC-053-026 measured 259 ms instead of about 8 s.
        """
        try:
            self.poll().until(lambda _d: not self.driver.find_elements(*self.SNACKBAR_UNDO))
        except TimeoutException as exc:
            raise AssertionError(
                "a 'Rückgängig' snackbar is still mounted: its lifetime cannot be measured from a clean start"
            ) from exc
        self.driver.execute_script(_UNDO_LIFETIME_PROBE)

    def undo_lifetime_ms(self, what: str) -> float:
        """Wait until the watched snackbar button is gone again; return how long it was on screen."""

        def _life():
            probe = self.driver.execute_script("return window.__kpUndoLife;")
            if probe and probe.get("shown") is not None and probe.get("hidden") is not None:
                return float(probe["hidden"]) - float(probe["shown"])
            return False

        try:
            return self.poll(timeout=20).until(lambda _d: _life())
        except TimeoutException as exc:
            raise AssertionError(f"{what}: the 'Rückgängig' snackbar never went away") from exc

    def tap_undo(self) -> None:
        self.wait_and_click(self.SNACKBAR_UNDO)
        self.wait_for_element_hidden(self.SNACKBAR_UNDO)

    # ── Plants ─────────────────────────────────────────────────────────

    def open_plant_groups(self) -> None:
        """Expand every plant group of the sheet (a plant row exists only in an expanded group)."""
        for toggle in self.driver.find_elements(
            By.CSS_SELECTOR, "[data-testid^='field-plant-group-toggle-']"
        ):
            if toggle.get_attribute("aria-expanded") != "true":
                self.scroll_and_click(toggle)
                self.poll().until(lambda _d, t=toggle: t.get_attribute("aria-expanded") == "true")

    def correct_position(self, plant_key: str) -> None:
        """ "Position korrigieren" of one plant; return once its dialog is open."""
        self.wait_and_click(_tid(f"field-plant-correct-{plant_key}"))
        self.wait_for_element(_tid("position-dialog"))

    # ── Sun window chips (GP-FR-158/159, GP-UX-057, WP 7.20) ────────────
    #
    # ``SunWindowFields`` draws each chip as a ``<label>`` whose native radio covers it
    # completely at opacity 0 (``inset: 0``): a tap on the chip lands on that radio. The
    # tap is a real pointer click at the chip's centre, guarded by ``elementFromPoint``
    # resolving to the chip's own radio - not a script click, and not the label's text.

    SUN_SECTION = _tid("field-mode-sun-section")
    SUN_HOURS = _tid("field-mode-sun-profile-hours")

    def sun_chip(self, window: str) -> WebElement:
        return self.wait_for_element(_tid(f"field-mode-sun-profile-window-{window}"))

    def sun_chip_input(self, window: str) -> WebElement:
        return self.wait_for_element(_tid(f"field-mode-sun-profile-window-{window}-input"))

    def checked_sun_window(self) -> str | None:
        """The window whose radio is checked, read from the radios themselves."""
        self.wait_for_element(self.SUN_SECTION)
        checked = [
            radio.get_attribute("value")
            for radio in self.driver.find_elements(
                By.CSS_SELECTOR, "[data-testid='field-mode-sun-section'] input[type='radio']"
            )
            if radio.is_selected()
        ]
        if len(checked) > 1:
            raise AssertionError(f"more than one sun window is checked: {checked}")
        return checked[0] if checked else None

    def sun_chip_sizes(self) -> dict[str, tuple[float, float]]:
        """window -> rendered size (CSS px) of every chip of the section."""
        chips = self.driver.find_elements(
            By.CSS_SELECTOR,
            "[data-testid='field-mode-sun-section'] [data-testid^='field-mode-sun-profile-window-']",
        )
        sizes: dict[str, tuple[float, float]] = {}
        for chip in chips:
            testid = chip.get_attribute("data-testid") or ""
            if testid.endswith("-input"):
                continue
            sizes[testid[len("field-mode-sun-profile-window-") :]] = self.element_size(chip)
        if not sizes:
            raise AssertionError("the sun section shows no chip")
        return sizes

    def tap_sun_chip(self, window: str) -> None:
        """Tap a chip with a real pointer; return once its radio is checked."""
        chip = self.sun_chip(window)
        radio = self.sun_chip_input(window)
        self.scroll_into_view(chip)
        centre = self.driver.execute_script(
            "var r = arguments[0].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2];",
            chip,
        )
        hit = self.driver.execute_script(
            "return document.elementFromPoint(arguments[0], arguments[1]) === arguments[2];",
            centre[0],
            centre[1],
            radio,
        )
        if not hit:
            raise AssertionError(
                f"the centre {centre} of the chip {window!r} does not hit its radio"
            )
        ActionChains(self.driver).move_to_element(chip).click().perform()
        try:
            self.poll().until(lambda _d: radio.is_selected())
        except TimeoutException as exc:
            raise AssertionError(f"the chip {window!r} is not checked after the tap") from exc

    def sun_hours_text(self) -> str:
        return self.wait_for_element(self.SUN_HOURS).get_attribute("value") or ""

    def enter_sun_hours(self, text: str) -> None:
        """Type the summer sun hours and commit with Enter (the field commits on Enter or blur)."""
        field = self.wait_for_element(self.SUN_HOURS)
        self.scroll_into_view(field)
        field.click()
        field.send_keys(Keys.CONTROL, "a")
        field.send_keys(text)
        if field.get_attribute("value") != text:
            raise AssertionError(
                f"the hours field should hold {text!r}, it holds {field.get_attribute('value')!r}"
            )
        field.send_keys(Keys.ENTER)

    # ── Moisture and wind chips (GP-FR-162/163, GP-UX-057, WP 8.22) ─────
    #
    # ``FieldSiteSection`` draws ``ChipChoice`` groups: "Feuchte am Beet" (radios moist / fresh / dry) and "Wind" (one
    # checkbox ``windy``). Like the sun chips, each chip is a ``<label>`` covered by its native input at opacity 0; a
    # tap is a real pointer click at the chip's centre, guarded by ``elementFromPoint`` resolving to that input.

    SITE_SECTION = _tid("field-mode-site-section")
    MOISTURE = "field-mode-site-moisture"
    WIND = "field-mode-site-wind"

    def site_chip(self, group: str, value: str) -> WebElement:
        return self.wait_for_element(_tid(f"{group}-{value}"))

    def site_chip_input(self, group: str, value: str) -> WebElement:
        return self.wait_for_element(_tid(f"{group}-{value}-input"))

    def checked_site_values(self, group: str) -> list[str]:
        """The checked values of one chip group, read from the inputs themselves."""
        box = self.wait_for_element(_tid(group))
        return [
            i.get_attribute("value") or ""
            for i in box.find_elements(By.CSS_SELECTOR, "input")
            if i.is_selected()
        ]

    def site_section_controls(self) -> dict[str, int]:
        """What the site section holds: native inputs by type, text inputs and buttons (it must hold chips only)."""
        section = self.wait_for_element(self.SITE_SECTION)
        return self.driver.execute_script(
            "var s = arguments[0];"
            "return {radio: s.querySelectorAll(\"input[type='radio']\").length,"
            " checkbox: s.querySelectorAll(\"input[type='checkbox']\").length,"
            " text: s.querySelectorAll(\"input[type='text'], input:not([type]), textarea, select\").length,"
            " button: s.querySelectorAll('button').length};",
            section,
        )

    def site_chip_sizes(self) -> dict[str, tuple[float, float]]:
        """``group:value`` -> rendered size (CSS px) of every chip of the site section."""
        section = self.wait_for_element(self.SITE_SECTION)
        sizes: dict[str, tuple[float, float]] = {}
        for chip in section.find_elements(By.CSS_SELECTOR, "label[data-testid]"):
            testid = chip.get_attribute("data-testid") or ""
            sizes[testid] = self.element_size(chip)
        if not sizes:
            raise AssertionError("the site section shows no chip")
        return sizes

    def tap_site_chip(self, group: str, value: str) -> None:
        """Tap one chip with a real pointer once its input is enabled; return once the input flipped.

        The section locks its inputs while a write runs (``busy``), so the tap waits for the lock to lift first:
        a tap on a disabled input would be swallowed and read as "the chip did not store".
        """
        chip = self.site_chip(group, value)
        target = self.site_chip_input(group, value)
        try:
            self.poll().until(lambda _d: target.is_enabled())
        except TimeoutException as exc:
            raise AssertionError(
                f"the chip {group}-{value} stays locked (a write still running?)"
            ) from exc
        before = target.is_selected()
        self.scroll_into_view(chip)
        # The chips are the last part of the sheet, so they cannot scroll above the bottom edge, where the "Gespeichert."
        # snackbar of the previous tap sits for a few seconds (first browser run: the "Windig" chip under it). The tap
        # waits until the chip's centre resolves to its own input again - a state on the page, not a duration - and
        # names what still covers it when that never happens.
        locate = (
            "var r = arguments[0].getBoundingClientRect(); var x = r.left + r.width / 2, y = r.top + r.height / 2;"
            "var el = document.elementFromPoint(x, y);"
            "return {hit: el === arguments[1], x: x, y: y,"
            " cover: el ? el.tagName + '#' + (el.id || '') + '.' + (el.getAttribute('class') || '') : null};"
        )
        try:
            self.poll().until(lambda d: d.execute_script(locate, chip, target)["hit"])
        except TimeoutException as exc:
            probe = self.driver.execute_script(locate, chip, target)
            raise AssertionError(
                f"the centre ({probe['x']:.0f}, {probe['y']:.0f}) of the chip {group}-{value} stays covered by "
                f"{probe['cover']!r}"
            ) from exc
        ActionChains(self.driver).move_to_element(chip).click().perform()
        try:
            self.poll().until(lambda _d: target.is_selected() is not before)
        except TimeoutException as exc:
            raise AssertionError(f"the chip {group}-{value} stayed {before} after the tap") from exc
        # Lift the "finger": a mouse left resting on the chip ends up under the "Gespeichert." snackbar that the tap
        # brings up, and a hovered snackbar pauses its auto-hide (second browser run: it never left, and the next
        # tap on the same chip stayed covered). The pointer goes to the section heading, which nothing overlays.
        heading = self.wait_for_element(self.SITE_SECTION).find_element(By.CSS_SELECTOR, "h3")
        ActionChains(self.driver).move_to_element(heading).perform()

    def page_scrolls_sideways(self) -> bool:
        """Whether the document is wider than the viewport (a horizontal scroll bar on the phone)."""
        return bool(
            self.driver.execute_script(
                "return document.documentElement.scrollWidth > window.innerWidth;"
            )
        )

    # ── "Foto vom Beet" (GP-FR-051, §18.1 step 7) ──────────────────────

    BED_PHOTO = _tid("field-bed-photo")
    SHEET_COVER_IMAGE = _tid("field-sheet-cover-image")

    def bed_photo_button(self) -> WebElement:
        try:
            return self.wait_for_element(self.BED_PHOTO)
        except TimeoutException as exc:
            raise AssertionError("the bed sheet offers no 'Foto vom Beet' action") from exc

    def is_in_viewport_unscrolled(self, element: WebElement) -> bool:
        """Whether *element* lies fully inside the viewport as rendered - read before anything is scrolled.

        "Inside" ends at the top edge of the phone's bottom navigation (#3018), which covers the band below it.
        """
        return bool(
            self.driver.execute_script(
                "var r = arguments[0].getBoundingClientRect(), vb = " + self.VISIBLE_BOTTOM_JS + ";"
                "return r.top >= 0 && r.left >= 0 && r.bottom <= vb && r.right <= window.innerWidth;",
                element,
            )
        )

    def tap_bed_photo(self) -> None:
        """Tap "Foto vom Beet"; return once the upload dialog's capture panel is on screen."""
        button = self.bed_photo_button()
        self.scroll_and_click(button)
        self.wait_for_element_visible(_tid("plant-photo-upload-dialog"))
        self.wait_for_element_visible(_tid("image-capture-panel"))

    def plant_photo_button(self, plant_key: str) -> WebElement:
        try:
            return self.wait_for_element(_tid(f"field-plant-photo-{plant_key}"))
        except TimeoutException as exc:
            raise AssertionError(f"plant {plant_key!r} offers no photo action of its own") from exc

    def wait_for_sheet_cover(self, what: str) -> str:
        try:
            return self.wait_for_element(self.SHEET_COVER_IMAGE).get_attribute("src") or ""
        except TimeoutException as exc:
            raise AssertionError(
                f"{what}: the bed sheet shows no cover photo beside the name"
            ) from exc


def _device_emulation_active() -> bool:
    """Whether ``conftest`` pinned the viewport via CDP ``Emulation.setDeviceMetricsOverride``.

    ``start_browser_session`` applies that override for every device profile except ``desktop`` and exports the
    profile name as ``E2E_DEVICE``. While the override is active ``window.innerWidth`` follows the emulated
    metrics, not the window: resizing the window then leaves the viewport unchanged (mobile stays 393x852) or
    drives the correction below into a negative width (tablet: ``width out of range``) - #3032.
    """
    return os.environ.get("E2E_DEVICE", "desktop") != "desktop"


def _set_viewport_via_cdp(driver: WebDriver, width: int, height: int) -> bool:
    """Re-issue the device-metrics override at ``width`` x ``height``; False when CDP is unavailable.

    Keeps the active ``deviceScaleFactor`` (``window.devicePixelRatio`` reflects the override) so the profile's
    pixel density survives; falls back to 1 when it cannot be read.
    """
    execute_cdp_cmd = getattr(driver, "execute_cdp_cmd", None)
    if execute_cdp_cmd is None:
        return False
    ratio = driver.execute_script("return window.devicePixelRatio;")
    scale = float(ratio) if isinstance(ratio, (int, float)) and ratio > 0 else 1.0
    try:
        execute_cdp_cmd(
            "Emulation.setDeviceMetricsOverride",
            {"width": width, "height": height, "deviceScaleFactor": scale, "mobile": True},
        )
    except WebDriverException:
        return False
    return True


def set_phone_viewport(driver: WebDriver, width: int = 390, height: int = 844) -> tuple[int, int]:
    """Make the page's *inner* viewport exactly ``width`` x ``height`` CSS px, then read it back.

    Under a device profile (Chrome with CDP device emulation, see :func:`_device_emulation_active`) the size is
    set through ``Emulation.setDeviceMetricsOverride``, because the override - not the window - decides
    ``innerWidth``. Otherwise (desktop profile, or a browser without CDP) the window is resized: a window size is
    the outer size, so the difference to ``window.innerWidth`` / ``innerHeight`` (scrollbars, any browser chrome)
    is measured and added. The ``browser`` fixture is function-scoped, so the override dies with the session and
    needs no reset.

    Raises when the browser would not take the size - a "390 px" test that ran at another width would certify
    nothing.
    """
    if not (_device_emulation_active() and _set_viewport_via_cdp(driver, width, height)):
        driver.set_window_size(width, height)
        inner = driver.execute_script("return [window.innerWidth, window.innerHeight];")
        driver.set_window_size(width + (width - int(inner[0])), height + (height - int(inner[1])))
    # The read-back waits for the viewport to settle (#3032 family): under mobile emulation Chrome zooms the page
    # out until the document's content fits (``innerWidth`` grows, ``visualViewport.scale`` drops below 1) and
    # recomputes that on the next layout, so a read taken in the very frame of the override can still see the
    # content of the previous - wider - layout (nightly 2026-12-06, full-tablet: 445x964 = 390x844 / 0.876 in two
    # tests, a mobile-profile session at the same size passed). The wait polls the read-back only; the override is
    # not re-issued, and a viewport that never reaches the size still fails loudly below.
    read_inner = "return [window.innerWidth, window.innerHeight];"
    actual = (-1, -1)

    def _settled(d: WebDriver) -> bool:
        nonlocal actual
        inner = d.execute_script(read_inner)
        actual = (int(inner[0]), int(inner[1]))
        return actual == (width, height)

    try:
        WebDriverWait(driver, 5, poll_frequency=0.1).until(_settled)
    except TimeoutException as exc:
        probe = driver.execute_script(
            "var vv = window.visualViewport, w = 0, who = null;"
            "document.querySelectorAll('body *').forEach(function (e) {"
            " var r = e.getBoundingClientRect();"
            " if (r.right > w) { w = r.right; who = e.tagName + '#' + (e.id || '') + '.' + (e.getAttribute('class') || ''); }"
            "});"
            "return {dpr: window.devicePixelRatio, scale: vv ? vv.scale : null,"
            " scrollWidth: document.documentElement.scrollWidth, rightmost: w, who: who, url: location.href};"
        )
        raise AssertionError(
            f"the browser would not take a {width}x{height} viewport, it has {actual} after 5 s "
            f"(device emulation {_device_emulation_active()}; read-back from the page: {probe}) - a page scale "
            f"below 1 with scrollWidth near the width means the content is wider than the viewport and the mobile "
            f"emulation zoomed out to fit it; the widest element is named by 'who'"
        ) from exc
    return actual


__all__ = ["FieldModePage", "set_phone_viewport"]
