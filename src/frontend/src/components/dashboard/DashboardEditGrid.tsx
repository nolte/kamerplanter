import { useMemo, useRef, type Ref } from 'react';
import Box from '@mui/material/Box';
import GlobalStyles from '@mui/material/GlobalStyles';
import useMediaQuery from '@mui/material/useMediaQuery';
// Only entry points and options that exist in both react-grid-layout v2 and v3
// are used here: v3 removed the `/legacy` subpath and its `WidthProvider` HOC.
import GridLayout, {
  useContainerWidth,
  verticalCompactor,
  type Layout,
  type ResizeHandleAxis,
} from 'react-grid-layout';
import { absoluteStrategy, transformStrategy } from 'react-grid-layout/core';
import 'react-grid-layout/css/styles.css';
import 'react-resizable/css/styles.css';
import WidgetFrame from '@/components/dashboard/WidgetFrame';
import {
  GRID_COLS_BY_BREAKPOINT,
  dashboardWidgetCatalog,
  type WidgetKey,
} from '@/config/dashboardWidgetCatalog';
import { deriveBreakpointPlacements, sortByReadingOrder } from '@/lib/dashboardLayoutOps';
import {
  EDIT_GRID_MARGIN as GRID_MARGIN,
  EDIT_GRID_ROW_HEIGHT as ROW_HEIGHT,
  RESIZE_HANDLE_MARGIN_TOP,
  RESIZE_HANDLE_SIZE,
  WIDGET_DRAG_CANCEL_CLASS,
} from '@/lib/dashboardEditGridGeometry';
import { useContentRowFloors } from '@/hooks/useContentRowFloors';
import type { DashboardLayout, DashboardWidgetInstance, WidgetPlacement } from '@/api/types';

/**
 * Selector for the grid's resize handles. One class more than the library's own
 * `.react-grid-item > .react-resizable-handle`, so overrides built on it win on
 * specificity instead of on stylesheet order (#3352). The overrides built on it
 * are complete for the east axis only — the one `resizeConfig` enables; another
 * axis would get the size but keep the library's 20px-calibrated offset and
 * rotation.
 */
const GRID_HANDLE_SELECTOR = '.react-grid-layout .react-grid-item > .react-resizable-handle';

/**
 * Plain, non-focusable resize handle (REQ-045 §3.8, U-001). react-grid-layout
 * v3's default handle is a focusable `role="slider"` with a hard-coded English
 * label; keyboard resizing lives in the WidgetFrame kebab menu instead, so the
 * handle stays pointer-only and out of the tab order.
 */
function renderResizeHandle(axis: ResizeHandleAxis, ref: Ref<HTMLElement>) {
  return <span ref={ref} className={`react-resizable-handle react-resizable-handle-${axis}`} />;
}

/**
 * REQ-045 §3.8 — the drag-and-drop / resize surface. Lazy-loaded (this module
 * is the only static importer of react-grid-layout, UI-NFR-003 K-001) and
 * mounted only when the user enters edit mode. Drag/resize handles are not
 * keyboard-focusable (`tabIndex={-1}` on the drag surface, `renderResizeHandle`
 * for the resize handle); keyboard parity lives in the WidgetFrame kebab menu
 * (UI-NFR-002 U-001). Motion is disabled under prefers-reduced-motion (O-003).
 *
 * Two layout concerns are handled here that the read-only grid gets "for free"
 * from CSS:
 *
 *  - **Content coverage + equal rows (no overlap, no ragged bottoms).**
 *    react-grid-layout boxes each tile to a fixed `h × ROW_HEIGHT` geometry, so
 *    content taller than the box overflows into the tile below and mixed-height
 *    content in a row leaves ragged bottoms. We measure each tile's real content
 *    height (`useContentRowFloors`), drive its `h` from that, and then equalise
 *    every tile in a row (same `y`) to the row's tallest content — the CSS
 *    `align-items: stretch` the read-only grid gets for free — while keeping the
 *    fixed-row geometry DnD/resize needs.
 *  - **md/sm re-pack.** A breakpoint without its own placements is derived from
 *    the 12-column `lg` layout; its `x/w` are re-packed into the active column
 *    count (`deriveBreakpointPlacements`) instead of leaving scattered gaps and
 *    overflows. `verticalCompactor` then keeps rows gap-free.
 */
export default function DashboardEditGrid({
  layout,
  breakpoint,
  onChange,
  widgetProps,
}: {
  layout: DashboardLayout;
  breakpoint: 'lg' | 'md' | 'sm';
  onChange: (placements: WidgetPlacement[]) => void;
  widgetProps: (instance: DashboardWidgetInstance) => {
    label?: string;
    isFirst: boolean;
    isLast: boolean;
    unavailableReasonKey?: string | null;
    hasConfig: boolean;
    onMoveUp: () => void;
    onMoveDown: () => void;
    onGrow: () => void;
    onShrink: () => void;
    onRemove: () => void;
    onConfigure: () => void;
  };
}) {
  const prefersReducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)');
  const cols = GRID_COLS_BY_BREAKPOINT[breakpoint];
  const draggable = breakpoint !== 'sm'; // Mobile: no DnD (UI-NFR-001)

  // Measures the grid element itself (passed as `innerRef` below).
  const { width, containerRef } = useContainerWidth();
  const gridConfig = useMemo(
    () => ({ cols, rowHeight: ROW_HEIGHT, margin: [GRID_MARGIN, GRID_MARGIN] as const }),
    [cols],
  );
  const dragConfig = useMemo(
    // `threshold: 0` starts the drag on pointer-down; the library default is 3px.
    // `cancel` exempts the kebab, which sits inside the handle: a drag start
    // swallows the touch, and the tile menu would never open on a tablet (#3362).
    () => ({
      enabled: draggable,
      handle: '.widget-drag-handle',
      cancel: `.${WIDGET_DRAG_CANCEL_CLASS}`,
      threshold: 0,
    }),
    [draggable],
  );
  const resizeConfig = useMemo(
    () => ({
      enabled: draggable,
      // Height follows content (see gridLayout below), so only the east edge
      // resizes width/columns — a vertical resize would just snap back.
      handles: ['e'] as const,
      handleComponent: renderResizeHandle,
    }),
    [draggable],
  );

  const { floors, getContentRef } = useContentRowFloors(ROW_HEIGHT, GRID_MARGIN);

  // Own placements win; a breakpoint derived from lg is re-packed into `cols`
  // (P2) so md/sm never inherit 12-column x-coordinates.
  const placements = useMemo(
    () => deriveBreakpointPlacements(layout, breakpoint, cols),
    [layout, breakpoint, cols],
  );

  const byId = useMemo(
    () => new Map<string, DashboardWidgetInstance>(layout.widgets.map((w) => [w.instance_id, w])),
    [layout.widgets],
  );

  const gridLayout: Layout = useMemo(() => {
    // 1. Per-tile *content* height (rows). react-grid-layout boxes each tile to a
    //    fixed `h × ROW_HEIGHT`, so a stored `h` larger than the content left dead
    //    space ("bloated") and one smaller clipped/overlapped. `contentFloor` is a
    //    natural measurement (the height:auto drag-handle below), so it shrinks as
    //    well as grows; never below the catalog `minH`. Before the first
    //    measurement lands, fall back to the stored `h` (avoids a paint flash).
    const items = placements.map((p) => {
      const widget = byId.get(p.instance_id);
      const def = widget ? dashboardWidgetCatalog[widget.widget_key as WidgetKey] : undefined;
      const minH = def?.minSize.h ?? 2;
      const contentFloor = floors[p.instance_id] ?? 0;
      const ownH = contentFloor > 0 ? Math.max(minH, contentFloor) : Math.max(minH, p.h);
      return { p, def, ownH };
    });

    // 2. Equalise every tile in a visual row (same start-`y`) to the row's tallest
    //    content. Unlike the read-only CSS grid (`align-items: stretch` gives a row
    //    a shared height for free), react-grid-layout renders each tile at its own
    //    `h` — so mixed-height content in one row produced ragged bottoms and a
    //    zig-zag next row. Rows share `y` because both derived placements
    //    (`packByReadingOrder`) and persisted drag results are vertically
    //    compacted, so grouping by `y` matches the rendered rows. `verticalCompactor`
    //    then keeps the equalised rows gap-free; the tallest tile fills exactly and
    //    the row below always starts on one line.
    const rowMaxH = new Map<number, number>();
    for (const it of items) {
      rowMaxH.set(it.p.y, Math.max(rowMaxH.get(it.p.y) ?? 0, it.ownH));
    }

    return items.map(({ p, def, ownH }) => {
      const h = rowMaxH.get(p.y) ?? ownH;
      return {
        i: p.instance_id,
        x: p.x,
        y: p.y,
        w: Math.min(p.w, cols),
        h,
        minW: def?.minSize.w ?? 2,
        minH: 1, // height is content-driven; don't let RGL inflate the tile
        maxW: Math.min(def?.maxSize.w ?? cols, cols),
        maxH: Math.max(def?.maxSize.h ?? 12, h),
      };
    });
  }, [placements, byId, cols, floors]);

  // DOM order follows reading order (y, x) for screenreaders (UI-NFR-002 U-002).
  // Derived from the same (packed) placements the grid renders, so DOM and
  // visual order stay in sync across breakpoints.
  const orderedInstances = useMemo(
    () =>
      sortByReadingOrder(placements)
        .map((p) => byId.get(p.instance_id))
        .filter((w): w is DashboardWidgetInstance => Boolean(w)),
    [placements, byId],
  );

  // The layout the grid showed when the current drag or resize began.
  const gestureStart = useRef<Layout | null>(null);
  const handleStart = (current: Layout) => {
    gestureStart.current = current;
  };

  const handleChange = (next: Layout) => {
    // With `threshold: 0` a plain click on a tile is a drag that goes nowhere.
    // The grid still reports its layout — whose `y` values are the rendered,
    // content-driven rows, not the stored ones — so comparing that report with
    // the stored placements would take the click for a change. The layout the
    // gesture started from says whether anything moved or was resized. The
    // gesture's own item does not: it carries the raw drop position before
    // compaction, and a drag can push a neighbour and return to where it began.
    const start = gestureStart.current;
    gestureStart.current = null;
    if (start !== null && start.length === next.length) {
      const startById = new Map(start.map((l) => [l.i, l]));
      const unchanged = next.every((l) => {
        const s = startById.get(l.i);
        return s !== undefined && s.x === l.x && s.y === l.y && s.w === l.w;
      });
      if (unchanged) return;
    }
    // Persist the *stored* `h`, not the rendered one. The rendered `h` is
    // content-driven and row-equalised (see gridLayout above), so writing it back
    // would let a short tile inherit a tall neighbour's height and creep upward on
    // every drag. Vertical resize is disabled (`handles: ['e']`), so the
    // user never changes `h` directly — the stored value is always the intent.
    const storedH = new Map(placements.map((p) => [p.instance_id, p.h]));
    onChange(next.map((l) => ({ instance_id: l.i, x: l.x, y: l.y, w: l.w, h: storedH.get(l.i) ?? l.h })));
  };

  return (
    <Box data-testid="dashboard-edit-grid">
      <GlobalStyles
        styles={(theme) => ({
          // U-006 / R-011 (#3352) — enlarge the resize-handle touch target to
          // ≥48px. Every handle selector below carries the `.react-grid-layout` root
          // class in front of the library's own selector, so it is strictly more
          // specific than the rule it overrides and wins regardless of the order
          // in which the two stylesheets and this <style> tag land in the
          // document. A bare `.react-resizable-handle` (0,1,0) loses against
          // react-grid-layout's `.react-grid-item > .react-resizable-handle`
          // (0,2,0, `width/height: 20px`): the handle stayed 20px.
          //
          // The visible glyph stays small: react-resizable's corner
          // background-image is dropped (react-grid-layout draws its own chevron
          // in `::after`), and with it the padding that only inset that image.
          [GRID_HANDLE_SELECTOR]: {
            width: `${RESIZE_HANDLE_SIZE}px`,
            height: `${RESIZE_HANDLE_SIZE}px`,
            padding: 0,
            backgroundImage: 'none',
            // #3359 — the library hides the handle (`opacity: 0`) and shows it on
            // `:hover` / `:focus` only. A touch tablet has no hover and the handle
            // is not focusable (U-001), so there it never appeared. In edit mode
            // the glyph is always visible; this component is mounted in edit mode
            // only. `color` feeds the glyph below.
            opacity: 1,
            color: theme.palette.text.secondary,
          },
          // #3359 — the library draws the chevron in a fixed `rgba(0, 0, 0, 0.4)`,
          // which disappears on a dark surface. It follows the theme's secondary
          // text colour instead, in both colour schemes.
          [`${GRID_HANDLE_SELECTOR}::after`]: {
            borderColor: 'currentColor',
          },
          // DASH-1 (#487) — the library positions the east handle at
          // `top: 50%; margin-top: -10px` (calibrated for its 20px handle) and
          // rotates the whole element by 315deg to turn the corner glyph into an
          // east-pointing chevron. On a 48px handle both would break the hit
          // area: the -10px lifts it into the kebab's 4…52px band on a
          // minimum-height (h=2 → 104px) tile, and the rotation turns the square
          // into a diamond that is only ~34px wide where it is 34px tall, pokes
          // ~10px above and below its own box, and is clipped at the tile edge.
          // So the handle itself is left unrotated with `margin-top: 0`: an
          // axis-aligned 48×48 box whose top edge sits on the tile's vertical
          // middle (`H/2` = 52px on an h=2 tile, level with the kebab's bottom
          // edge) — exactly the band `eastResizeHandleVerticalBand` models. The
          // #480 row-equalisation is untouched.
          [`${GRID_HANDLE_SELECTOR}.react-resizable-handle-e`]: {
            marginTop: `${RESIZE_HANDLE_MARGIN_TOP}px`,
            transform: 'none',
          },
          // …and only the glyph is rotated instead, centred on the handle's
          // right edge. The glyph box is 5px overall: the library's 5px
          // width/height include its 2px border, because CssBaseline lets
          // pseudo-elements inherit the handle's `border-box`.
          [`${GRID_HANDLE_SELECTOR}.react-resizable-handle-e::after`]: {
            top: '50%',
            bottom: 'auto',
            marginTop: '-2.5px',
            transform: 'rotate(315deg)',
          },
          // O-003 — respect reduced motion by dropping the grid transition.
          '@media (prefers-reduced-motion: reduce)': {
            '.react-grid-item.cssTransforms': { transition: 'none !important' },
            '.react-grid-item': { transition: 'none !important' },
          },
        })}
      />
      <GridLayout
        innerRef={containerRef}
        width={width}
        className="layout"
        layout={gridLayout}
        gridConfig={gridConfig}
        dragConfig={dragConfig}
        resizeConfig={resizeConfig}
        compactor={verticalCompactor}
        positionStrategy={prefersReducedMotion ? absoluteStrategy : transformStrategy}
        onDragStart={handleStart}
        onResizeStart={handleStart}
        onDragStop={handleChange}
        onResizeStop={handleChange}
      >
        {orderedInstances.map((widget) => (
          // `overflow: hidden` on the grid item is the hard no-overlap guarantee.
          // react-grid-layout already keeps the tile *boxes* from overlapping
          // (collision resolution), so the only way one widget can visually cover
          // another is content overflowing its fixed `h × ROW_HEIGHT` box. Clipping
          // at the tile edge makes that impossible regardless of whether the
          // content-height measurement below has caught up yet. When the
          // measurement has grown `h` to fit (the normal case) nothing is clipped;
          // this only bites during the first paint / a mis-measure, and then it
          // clips rather than overlaps.
          <div key={widget.instance_id} style={{ overflow: 'hidden' }}>
            <Box
              ref={getContentRef(widget.instance_id)}
              className="widget-drag-handle"
              // `height: 'auto'` (natural height) is load-bearing for the
              // content measurement above. A widget card that locks itself to
              // `height:100%` and clips (MUI `Card`'s default `overflow:hidden`)
              // resolves its percentage height against this auto-height box down
              // to its own content, so `scrollHeight` reports the *natural*
              // content height — independent of the current tile box. That lets
              // `useContentRowFloors` size the tile down to its content as well
              // as up (a `minHeight:100%` box instead fills to the tile and can
              // only ever grow, which left short tiles bloated with dead space).
              sx={{ cursor: draggable ? 'move' : 'default', height: 'auto' }}
              tabIndex={-1}
            >
              <WidgetFrame instance={widget} editMode {...widgetProps(widget)} />
            </Box>
          </div>
        ))}
      </GridLayout>
    </Box>
  );
}
