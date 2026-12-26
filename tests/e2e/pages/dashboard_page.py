"""Page object for the Dashboard page."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.actions import interaction
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver

from .base_page import DEFAULT_TIMEOUT, BasePage


#: Measures every resize handle of the dashboard edit grid in the browser, where
#: react-grid-layout's and react-resizable's stylesheets are really loaded (jsdom
#: loads neither, so a component test cannot see which rule wins the cascade).
#:
#: Three independent readings per handle, because each one alone can be satisfied
#: by a handle that is still too small to touch:
#:
#: * ``width`` / ``height`` -- the *computed* size, i.e. the cascade's verdict.
#: * ``transform`` -- the library rotates the east handle by 315deg; a rotated
#:   48px square is a diamond, not a 48x48 target, although its computed size and
#:   its (enlarged) bounding box both look fine.
#: * ``missed`` -- hit-testing: the four corners and the centre of the handle's
#:   box, each asked through ``elementFromPoint``. This is what a finger meets,
#:   and it is the only reading that notices clipping or an element on top.
#:
#: ``overlapsKebab`` compares the handle's box with the widget menu button of the
#: same tile (DASH-1, #487: a tap on the menu must never start a resize).
_MEASURE_RESIZE_HANDLES_JS = """
const out = [];
for (const handle of document.querySelectorAll(arguments[0])) {
  handle.scrollIntoView({ block: 'center', inline: 'nearest' });
  const style = getComputedStyle(handle);
  const box = handle.getBoundingClientRect();
  const tile = handle.closest('.react-grid-item');
  const kebab = tile ? tile.querySelector("[data-testid^='widget-menu-']") : null;
  const kebabBox = kebab ? kebab.getBoundingClientRect() : null;
  const points = {
    topLeft: [box.left + 1, box.top + 1],
    topRight: [box.right - 1, box.top + 1],
    bottomLeft: [box.left + 1, box.bottom - 1],
    bottomRight: [box.right - 1, box.bottom - 1],
    centre: [box.left + box.width / 2, box.top + box.height / 2],
  };
  const missed = [];
  for (const [name, [x, y]] of Object.entries(points)) {
    const hit = document.elementFromPoint(x, y);
    if (hit !== handle) {
      const label = hit
        ? hit.tagName.toLowerCase() + '.' + String(hit.className).slice(0, 60)
        : 'nothing (outside the viewport)';
      missed.push(name + ' -> ' + label);
    }
  }
  out.push({
    axis: handle.className,
    width: parseFloat(style.width),
    height: parseFloat(style.height),
    transform: style.transform,
    missed: missed,
    hasKebab: kebabBox !== null,
    overlapsKebab:
      kebabBox !== null &&
      box.left < kebabBox.right &&
      kebabBox.left < box.right &&
      box.top < kebabBox.bottom &&
      kebabBox.top < box.bottom,
  });
}
return out;
"""


#: Reads how visible every resize handle is, in the browser, where the library
#: stylesheet that hides it is really loaded (#3359: react-grid-layout ships
#: ``opacity: 0`` and restores it on ``:hover`` / ``:focus`` only -- a touch
#: device has neither).
#:
#: * ``tileHovered`` -- whether the pointer is over the handle's tile. A reading
#:   on a hovered tile proves nothing: there the library shows the handle itself.
#: * ``opacity`` -- the handle's computed opacity, the cascade's verdict.
#: * ``glyphColor`` / ``color`` -- the chevron is the handle's ``::after`` border.
#:   The library paints it ``rgba(0, 0, 0, 0.4)`` regardless of the colour scheme;
#:   the app makes it follow the handle's own (theme) text colour.
#: * ``glyphWidth`` -- the border the chevron consists of; 0 would be no glyph.
_MEASURE_RESIZE_HANDLE_VISIBILITY_JS = """
const out = [];
for (const handle of document.querySelectorAll(arguments[0])) {
  const style = getComputedStyle(handle);
  const glyph = getComputedStyle(handle, '::after');
  const tile = handle.closest('.react-grid-item');
  out.push({
    axis: handle.className,
    tileHovered: tile !== null && tile.matches(':hover'),
    opacity: parseFloat(style.opacity),
    visibility: style.visibility,
    color: style.color,
    glyphColor: glyph.borderRightColor,
    glyphWidth: parseFloat(glyph.borderRightWidth),
  });
}
return out;
"""


#: One reading of "is the edit grid still moving": the box of every tile plus the
#: number of animations running on the tiles themselves (not on their content: a
#: widget's skeleton pulses forever). react-grid-layout
#: first lays the tiles out for an assumed 1280px container, learns the real
#: width in an effect and then animates ``transform``/``width``/``height`` for
#: 200ms; a content-height measurement landing later starts the same transition
#: again. A hit-test taken in between meets a tile that is still travelling.
_EDIT_GRID_MOTION_JS = """
const tiles = Array.from(document.querySelectorAll(arguments[0]));
let running = 0;
const boxes = [];
for (const tile of tiles) {
  running += tile.getAnimations().length;
  const box = tile.getBoundingClientRect();
  const top = box.top + window.scrollY;
  const left = box.left + window.scrollX;
  boxes.push([left, top, box.width, box.height].map((n) => n.toFixed(1)).join(','));
}
return { running: running, boxes: boxes.join('|') };
"""


#: Arms a one-shot probe for the next ``touchstart`` in the document (#3362).
#:
#: The listener sits on ``window`` in the bubble phase, so it runs after
#: react-draggable's own listener on the tile and reads that listener's verdict:
#: ``prevented`` is ``true`` when the touch was taken for a drag, and a browser
#: then sends no click for it. ``seen`` separates "the menu opened" from "the
#: driver never delivered a touch at all" -- without it a mouse-driven tap would
#: pass the case without testing anything.
_ARM_TOUCH_PROBE_JS = """
window.__kpTouchProbe = { seen: false, prevented: null, target: null };
window.addEventListener(
  'touchstart',
  (event) => {
    window.__kpTouchProbe = {
      seen: true,
      prevented: event.defaultPrevented,
      target: event.target instanceof Element
        ? event.target.closest("[data-testid^='widget-menu-']")?.dataset.testid ?? event.target.tagName
        : null,
    };
  },
  { once: true },
);
"""

_READ_TOUCH_PROBE_JS = (
    "return window.__kpTouchProbe || { seen: false, prevented: null, target: null };"
)


#: What lies ``arguments[1]`` x ``arguments[2]`` px into the element ``arguments[0]``: whether the
#: topmost element there belongs to it, and whether that element or an ancestor up to it is a control.
_TILE_SPOT_PROBE_JS = """
const [tile, dx, dy] = arguments;
const box = tile.getBoundingClientRect();
const top = document.elementFromPoint(box.left + dx, box.top + dy);
const inside = top !== null && tile.contains(top);
let interactive = false;
for (let el = top; inside && el && el !== tile; el = el.parentElement) {
  if (el.matches('a, button, input, select, textarea, [role="button"], [role="link"], [tabindex]:not([tabindex="-1"])')) {
    interactive = true;
  }
}
return { inside, interactive, tag: top ? top.tagName : null, text: top ? (top.textContent || '').slice(0, 40) : null };
"""


#: What the page says about the control ``arguments[0]`` before a pointer goes to it: whether it
#: lies in an inert subtree, whether it takes the focus when asked, and whether the topmost
#: element at its centre is the control itself (or a part of it).
_INERT_CONTROL_PROBE_JS = """
const control = arguments[0];
const box = control.getBoundingClientRect();
const top = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
control.focus();
const focused = document.activeElement === control;
if (focused) control.blur();
return {
  inert: control.closest('[inert]') !== null,
  focused,
  hit: top !== null && control.contains(top),
  label: (control.textContent || '').trim().slice(0, 40),
};
"""


class DashboardPage(BasePage):
    """Interact with the Dashboard page (``/dashboard``)."""

    PATH = "/dashboard"

    # Locators
    PAGE = (By.CSS_SELECTOR, "[data-testid='dashboard-page']")
    #: Removed in the REQ-045 widget-dashboard redesign (`DashboardPage.tsx` no
    #: longer renders a static welcome banner) -- kept only as documentation for
    #: `get_welcome_text` below, whose one call site permanently skips before
    #: ever reaching it.
    WELCOME = (By.CSS_SELECTOR, "[data-testid='dashboard-welcome']")
    QUICK_ACTIONS = (By.CSS_SELECTOR, "[data-testid^='quick-action-']")
    #: The `quick_actions` widget's own root. `widgetRegistry.ts` dynamically
    #: imports `QuickActionsWidget` (`lazy(() => import(...))`), and
    #: `WidgetFrame.tsx` renders it behind a bare, un-testid'd `<Skeleton>`
    #: while that chunk is in flight -- `wait_for_loading_complete()` cannot
    #: observe that fallback, it only polls `[data-testid='loading-skeleton']`.
    #: A read of `QUICK_ACTIONS` taken right after `open()` can therefore land
    #: in the window before the chunk resolves and report zero cards, the same
    #: pre-fetch-window defect `wait_for_list_content` guards against on the
    #: DataTable cluster (#946).
    WIDGET_QUICK_ACTIONS = (By.CSS_SELECTOR, "[data-testid='widget-quick_actions']")

    # REQ-045 §3.8 -- edit mode. The edit grid is a lazy chunk, mounted only
    # once the toggle is pressed; its resize handles are rendered by
    # react-grid-layout as children of each `.react-grid-item`.
    EDIT_TOGGLE = (By.CSS_SELECTOR, "[data-testid='dashboard-edit-toggle']")
    EDIT_CANCEL = (By.CSS_SELECTOR, "[data-testid='dashboard-edit-cancel']")
    EDIT_GRID = (By.CSS_SELECTOR, "[data-testid='dashboard-edit-grid']")
    RESIZE_HANDLES_CSS = "[data-testid='dashboard-edit-grid'] .react-resizable-handle"
    RESIZE_HANDLES = (By.CSS_SELECTOR, RESIZE_HANDLES_CSS)
    EDIT_GRID_TILES_CSS = "[data-testid='dashboard-edit-grid'] .react-grid-item"
    #: The per-tile kebab (WidgetFrame); its test id carries the widget key.
    WIDGET_MENU_BUTTONS = (
        By.CSS_SELECTOR,
        "[data-testid='dashboard-edit-grid'] [data-testid^='widget-menu-']",
    )
    FIRST_TILE_BODY = (
        By.CSS_SELECTOR,
        "[data-testid='dashboard-edit-grid'] .react-grid-item .widget-drag-handle",
    )
    #: A control of a widget's own inside the edit grid: the quick-access tile's
    #: buttons are links (#3375).
    EDIT_GRID_QUICK_ACTION_LINKS = (
        By.CSS_SELECTOR,
        "[data-testid='dashboard-edit-grid'] [data-testid^='quick-action-'] a",
    )
    CONFIRM_DIALOG = (By.CSS_SELECTOR, "[data-testid='confirm-dialog']")
    CONFIRM_DIALOG_CANCEL = (By.CSS_SELECTOR, "[data-testid='confirm-dialog-cancel']")
    #: The opened tile menu. MUI renders it in a portal, outside the grid.
    WIDGET_MENU = (By.CSS_SELECTOR, "[role='menu']")
    #: #3360 -- below 600 px the edit toggle is not rendered; this hint, which
    #: points to the order/size controls in the settings, takes its place.
    EDIT_PHONE_HINT = (By.CSS_SELECTOR, "[data-testid='dashboard-edit-phone-hint']")
    MANAGE_LINK = (By.CSS_SELECTOR, "[data-testid='dashboard-manage-link']")
    PAGE_TITLE = (By.CSS_SELECTOR, "[data-testid='dashboard-page'] [data-testid='page-title']")

    def __init__(self, driver: WebDriver, base_url: str) -> None:
        super().__init__(driver, base_url)

    def open(self) -> DashboardPage:
        self.navigate(self.PATH)
        self.wait_for_element(self.PAGE)
        self.wait_for_loading_complete()
        return self

    def wait_for_quick_actions_widget(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Wait until the quick-actions widget's lazy chunk has rendered.

        See :data:`WIDGET_QUICK_ACTIONS` for why this is needed -- the widget's
        own root is the durable signal, not its `quick-action-*` children,
        which do not exist at all until the same commit that mounts the root.
        """
        self.wait_for_element(self.WIDGET_QUICK_ACTIONS, timeout=timeout)

    def get_welcome_text(self) -> str:
        return self.wait_for_element_visible(self.WELCOME).text

    def get_quick_action_count(self) -> int:
        """Return the number of visible quick-action cards.

        Dead code (no call site) but fixed in passing: ``find_all_by_testid``
        builds an *exact* ``[data-testid='quick-action-']`` selector, which no
        real card testid (``quick-action-/stammdaten/species`` etc.) ever
        equals -- this always answered ``0``, independent of the anchor above.
        Reuses :data:`QUICK_ACTIONS`, the *prefix* locator, like
        :meth:`get_quick_actions` already does.
        """
        self.wait_for_quick_actions_widget()
        return len(self.driver.find_elements(*self.QUICK_ACTIONS))

    def get_quick_actions(self) -> list[str]:
        """Return ``data-testid`` values of all quick-action cards."""
        self.wait_for_quick_actions_widget()
        elements = self.driver.find_elements(*self.QUICK_ACTIONS)
        return [el.get_attribute("data-testid") or "" for el in elements]

    def click_quick_action(self, path: str) -> None:
        """Click the quick-action card whose testid ends with *path*."""
        locator = (By.CSS_SELECTOR, f"[data-testid='quick-action-{path}']")
        self.wait_for_element_clickable(locator).click()

    # ── Edit mode (REQ-045 §3.8) ──────────────────────────────────────────

    def enter_edit_mode(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Switch the dashboard to edit mode and wait for the grid's handles.

        Presence only: react-grid-layout renders tiles and handles in the same
        commit as the grid root, for an assumed container width, and moves them
        afterwards. A caller that reads geometry waits with
        :meth:`wait_for_edit_grid_settled` first.
        """
        self.wait_and_click(self.EDIT_TOGGLE, timeout=timeout)
        self.wait_for_element(self.EDIT_GRID, timeout=timeout)
        self.wait_for_element(self.RESIZE_HANDLES, timeout=timeout)

    def cancel_edit_mode(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Leave edit mode without saving; nothing is written to the profile."""
        self.wait_and_click(self.EDIT_CANCEL, timeout=timeout)
        self.wait_for_element(self.EDIT_TOGGLE, timeout=timeout)

    def wait_for_edit_grid_settled(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Wait until the edit grid's tiles have stopped moving.

        Settled means: no animation running on any tile, and the tile boxes
        identical in two consecutive samples (see :data:`_EDIT_GRID_MOTION_JS`).
        The wait is on the grid's motion only -- never on the outcome a caller
        is about to assert.
        """
        previous: list[str] = []

        def _settled(driver: WebDriver) -> bool:
            motion = driver.execute_script(_EDIT_GRID_MOTION_JS, self.EDIT_GRID_TILES_CSS)
            boxes = motion["boxes"]
            still = motion["running"] == 0 and bool(boxes) and previous[-1:] == [boxes]
            previous.append(boxes)
            return still

        self.poll(timeout).until(
            _settled,
            message="dashboard edit grid did not settle: a tile was still animating or moving",
        )

    def tap_first_widget_menu(self) -> dict[str, Any]:
        """Tap the first tile's kebab with a touch pointer and return the touch probe.

        A W3C *touch* pointer, not a click: the browser derives the click from
        the touch itself, which is exactly the step a drag start cancels (#3362).
        The returned probe (see :data:`_ARM_TOUCH_PROBE_JS`) says whether a touch
        reached the page and whether a listener claimed it. Taken on a settled
        grid, with the button scrolled clear of the sticky app bar.
        """
        self.wait_for_edit_grid_settled()
        kebab = self.wait_for_element_visible(self.WIDGET_MENU_BUTTONS)
        self.driver.execute_script(
            "arguments[0].scrollIntoView({ block: 'center', inline: 'nearest' });", kebab
        )
        self.wait_for_edit_grid_settled()
        self.driver.execute_script(_ARM_TOUCH_PROBE_JS)
        finger = PointerInput(interaction.POINTER_TOUCH, "finger")
        tap = ActionBuilder(self.driver, mouse=finger)
        tap.pointer_action.move_to(kebab).pointer_down().pause(0.05).pointer_up()
        tap.perform()
        return self.driver.execute_script(_READ_TOUCH_PROBE_JS)

    def is_widget_menu_open(self, timeout: int = DEFAULT_TIMEOUT) -> bool:
        """Whether a tile menu opened within *timeout*."""
        try:
            self.wait_for_element_visible(self.WIDGET_MENU, timeout=timeout)
        except TimeoutException:
            return False
        return True

    def close_widget_menu(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Close an open tile menu with Escape; a no-op when none is open.

        The menu is modal: while it is open its backdrop covers "Abbrechen".
        """
        menus = self.driver.find_elements(*self.WIDGET_MENU)
        if not menus:
            return
        menus[0].send_keys(Keys.ESCAPE)
        self.poll(timeout).until(
            lambda d: not d.find_elements(*self.WIDGET_MENU),
            message="the tile menu did not close on Escape",
        )

    def click_first_tile_body(self) -> None:
        """Click the first tile's content with the mouse, on a spot that does nothing by itself.

        A click that moves nothing: with the grid's zero drag threshold it is a
        drag start and stop in place. The spot is the tile's top-left corner,
        on its heading: clear of the kebab (top right) and the east resize
        handle, and not on a control of the widget. The first nightly run of
        TC-045-005 clicked the quick-access button "Arten" and left the page;
        a widget's own controls are inert in edit mode since #3375, which
        :meth:`click_widget_control_in_edit_mode` covers.

        Raises:
            AssertionError: the spot is an interactive element, or the click
                left the dashboard.
        """
        self.wait_for_edit_grid_settled()
        tile = self.wait_for_element_visible(self.FIRST_TILE_BODY)
        self.driver.execute_script(
            "arguments[0].scrollIntoView({ block: 'center', inline: 'nearest' });", tile
        )
        self.wait_for_edit_grid_settled()
        inset_x, inset_y = 40, 30
        hit = self.driver.execute_script(_TILE_SPOT_PROBE_JS, tile, inset_x, inset_y)
        assert hit["inside"] and not hit["interactive"], (
            f"the click spot {inset_x}x{inset_y} px into the first tile is not plain tile content: {hit}"
        )
        offset_x = inset_x - int(tile.size["width"] / 2)
        offset_y = inset_y - int(tile.size["height"] / 2)
        ActionChains(self.driver).move_to_element_with_offset(
            tile, offset_x, offset_y
        ).click().perform()
        path = urlparse(self.driver.current_url).path.rstrip("/")
        assert path.endswith(self.PATH), f"the click on the tile left the dashboard for {path!r}"

    def click_widget_control_in_edit_mode(self) -> dict[str, Any]:
        """Click a quick-access button inside the edit grid with the mouse; return the probe.

        A pointer at the button's centre, not ``WebElement.click()``: WebDriver
        refuses to click an element that would not receive the click, and that
        is exactly the outcome under test. The probe (see
        :data:`_INERT_CONTROL_PROBE_JS`) is read before the click, on a settled
        grid with the button scrolled clear of the sticky app bar.
        """
        self.wait_for_edit_grid_settled()
        control = self.wait_for_element(self.EDIT_GRID_QUICK_ACTION_LINKS)
        self.driver.execute_script(
            "arguments[0].scrollIntoView({ block: 'center', inline: 'nearest' });", control
        )
        self.wait_for_edit_grid_settled()
        probe = self.driver.execute_script(_INERT_CONTROL_PROBE_JS, control)
        ActionChains(self.driver).move_to_element(control).click().perform()
        return probe

    def is_on_dashboard(self) -> bool:
        """Whether the browser is still on the dashboard route."""
        return urlparse(self.driver.current_url).path.rstrip("/").endswith(self.PATH)

    def is_edit_session_open(self) -> bool:
        """Whether the edit grid and its "Abbrechen" button are rendered."""
        return bool(self.driver.find_elements(*self.EDIT_GRID)) and bool(
            self.driver.find_elements(*self.EDIT_CANCEL)
        )

    def leave_through_manage_link(self, timeout: int = DEFAULT_TIMEOUT) -> str:
        """Click "Widgets verwalten" and return how the navigation ended.

        ``"left"`` when the browser is off the dashboard, ``"asked"`` when the
        unsaved-changes dialog stopped it. Both are named outcomes; the wait
        ends on whichever comes first.
        """
        self.wait_and_click(self.MANAGE_LINK, timeout=timeout)

        def _outcome(driver: WebDriver) -> str | bool:
            if driver.find_elements(*self.CONFIRM_DIALOG):
                return "asked"
            if not urlparse(driver.current_url).path.rstrip("/").endswith(self.PATH):
                return "left"
            return False

        return self.poll(timeout).until(
            _outcome,
            message="clicking 'Widgets verwalten' neither left the dashboard nor asked",
        )

    def stay_on_page(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Answer the unsaved-changes dialog with "stay"; a no-op when none is open."""
        if not self.driver.find_elements(*self.CONFIRM_DIALOG):
            return
        self.wait_and_click(self.CONFIRM_DIALOG_CANCEL, timeout=timeout)
        self.poll(timeout).until(
            lambda d: not d.find_elements(*self.CONFIRM_DIALOG),
            message="the unsaved-changes dialog did not close",
        )

    def measure_resize_handles(self) -> list[dict[str, Any]]:
        """Return size, rotation, hit-test and kebab overlap of every resize handle.

        Taken on a settled grid. See :data:`_MEASURE_RESIZE_HANDLES_JS` for what
        each field proves.
        """
        self.wait_for_edit_grid_settled()
        return self.driver.execute_script(_MEASURE_RESIZE_HANDLES_JS, self.RESIZE_HANDLES_CSS)

    def measure_resize_handle_visibility(self) -> list[dict[str, Any]]:
        """Return opacity and glyph colour of every resize handle, pointer off the tiles.

        The pointer is parked on the page title first, so no tile is hovered --
        the state a touch device is always in. Each reading still reports
        ``tileHovered``, so a caller can tell a reading that proves nothing.
        See :data:`_MEASURE_RESIZE_HANDLE_VISIBILITY_JS`.
        """
        self.wait_for_edit_grid_settled()
        title = self.wait_for_element_visible(self.PAGE_TITLE)
        ActionChains(self.driver).move_to_element(title).perform()
        return self.driver.execute_script(
            _MEASURE_RESIZE_HANDLE_VISIBILITY_JS, self.RESIZE_HANDLES_CSS
        )

    def get_edit_phone_hint(self, timeout: int = DEFAULT_TIMEOUT) -> str:
        """Return the text of the hint shown in place of the edit toggle below 600 px."""
        return self.wait_for_element_visible(self.EDIT_PHONE_HINT, timeout=timeout).text

    def is_edit_toggle_offered(self) -> bool:
        """Whether the "Bearbeiten" entry point is in the document at all.

        A plain read: the caller first waits for whichever element the viewport
        renders in the toggle's place (:meth:`get_edit_phone_hint`), which lands
        in the same commit.
        """
        return bool(self.driver.find_elements(*self.EDIT_TOGGLE))

    def measure_manage_link(self) -> dict[str, Any]:
        """Return whether the "Widgets verwalten" link is shown, and its box size."""
        link = self.wait_for_element_visible(self.MANAGE_LINK)
        return {"displayed": link.is_displayed(), **link.size}
