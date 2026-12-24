"""Page object for the Dashboard page."""

from __future__ import annotations

from typing import Any

from selenium.webdriver.common.by import By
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

    def measure_resize_handles(self) -> list[dict[str, Any]]:
        """Return size, rotation, hit-test and kebab overlap of every resize handle.

        Taken on a settled grid. See :data:`_MEASURE_RESIZE_HANDLES_JS` for what
        each field proves.
        """
        self.wait_for_edit_grid_settled()
        return self.driver.execute_script(_MEASURE_RESIZE_HANDLES_JS, self.RESIZE_HANDLES_CSS)
