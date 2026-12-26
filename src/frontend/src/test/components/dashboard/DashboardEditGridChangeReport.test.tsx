import { describe, it, expect, beforeEach, vi } from 'vitest';
import type { ReactNode } from 'react';
import type { Layout, LayoutItem } from 'react-grid-layout';
import type { DashboardLayout, DashboardWidgetInstance } from '@/api/types';

/**
 * REQ-045 §3.8 / #3363 — what the edit grid reports as a change.
 *
 * With `threshold: 0` every click on a tile is a drag that goes nowhere, and
 * react-grid-layout ends it with `onDragStop(layout, oldItem, newItem)` like
 * any other. The layout it hands over carries the rendered rows (content-driven
 * heights, compacted), not the stored ones, so the page cannot tell a click
 * from a move by comparing placements — and an edit session that only saw a
 * click would ask before leaving (UI-NFR-008 R-007) with nothing to lose.
 *
 * jsdom has no layout, so a pointer gesture on the real grid lands on made-up
 * coordinates. The library is replaced by a stand-in that hands the component's
 * own start and stop callbacks back; the test calls them with the argument
 * shape the library uses (`chunk-*.mjs`: `onDragStartProp(layout, …)`,
 * `onDragStopProp(finalLayout, oldItem, moved, …)`).
 *
 * The gesture's own item is no measure: it is the raw drop position before
 * compaction, and a drag pushes neighbours step by step. The component compares
 * the final layout with the one the gesture started from.
 */

type StopCallback = (layout: Layout, oldItem: LayoutItem | null, newItem: LayoutItem | null) => void;
type StartCallback = (layout: Layout) => void;
const grid = vi.hoisted(() => ({
  onDragStart: undefined as StartCallback | undefined,
  onResizeStart: undefined as StartCallback | undefined,
  onDragStop: undefined as StopCallback | undefined,
  onResizeStop: undefined as StopCallback | undefined,
}));

vi.mock('react-grid-layout', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-grid-layout')>();
  return {
    ...actual,
    default: (props: {
      children: ReactNode;
      onDragStart: StartCallback;
      onResizeStart: StartCallback;
      onDragStop: StopCallback;
      onResizeStop: StopCallback;
    }) => {
      grid.onDragStart = props.onDragStart;
      grid.onResizeStart = props.onResizeStart;
      grid.onDragStop = props.onDragStop;
      grid.onResizeStop = props.onResizeStop;
      return <div>{props.children}</div>;
    },
  };
});

vi.mock('@/components/dashboard/widgetRegistry', () => ({
  getWidgetComponent: () => () => <div>body</div>,
}));

import DashboardEditGrid from '@/components/dashboard/DashboardEditGrid';
import { renderWithProviders } from '../../helpers';

const LAYOUT: DashboardLayout = {
  schema_version: 2,
  widgets: [
    { instance_id: 'a', widget_key: 'winter_protection', config: {} },
    { instance_id: 'b', widget_key: 'onboarding_progress', config: {} },
  ],
  placements: {
    lg: [
      { instance_id: 'a', x: 0, y: 0, w: 6, h: 4 },
      { instance_id: 'b', x: 0, y: 4, w: 6, h: 3 },
    ],
  },
};

const widgetProps = (_instance: DashboardWidgetInstance) => ({
  isFirst: false,
  isLast: false,
  hasConfig: false,
  onMoveUp: vi.fn(),
  onMoveDown: vi.fn(),
  onGrow: vi.fn(),
  onShrink: vi.fn(),
  onRemove: vi.fn(),
  onConfigure: vi.fn(),
});

// What the grid renders when the first row's content is taller than its stored
// `h: 4`: the row is 7 high, and the second row starts at 7 instead of 4.
const A: LayoutItem = { i: 'a', x: 0, y: 0, w: 6, h: 7 };
const B: LayoutItem = { i: 'b', x: 0, y: 7, w: 6, h: 3 };

function renderGrid() {
  const onChange = vi.fn();
  renderWithProviders(
    <DashboardEditGrid layout={LAYOUT} breakpoint="lg" onChange={onChange} widgetProps={widgetProps} />,
  );
  return onChange;
}

beforeEach(() => {
  grid.onDragStart = undefined;
  grid.onResizeStart = undefined;
  grid.onDragStop = undefined;
  grid.onResizeStop = undefined;
});

describe('DashboardEditGrid — what counts as a change', () => {
  it('reports nothing for a click that leaves the tile where it was', () => {
    const onChange = renderGrid();

    grid.onDragStart?.([A, B]);
    grid.onDragStop?.([A, B], { ...A }, { ...A });

    expect(onChange).not.toHaveBeenCalled();
  });

  it('reports a tile that was moved, with the stored heights', () => {
    const onChange = renderGrid();
    const moved = { ...A, x: 6 };

    grid.onDragStart?.([A, B]);
    grid.onDragStop?.([moved, { ...B, y: 0 }], { ...A }, moved);

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0]).toEqual([
      { instance_id: 'a', x: 6, y: 0, w: 6, h: 4 },
      { instance_id: 'b', x: 0, y: 0, w: 6, h: 3 },
    ]);
  });

  it('reports a neighbour the drag pushed, although the dragged tile is back where it began', () => {
    const onChange = renderGrid();

    grid.onDragStart?.([A, B]);
    // The drag pushed `b` beside `a` and returned: the dragged item is unchanged.
    grid.onDragStop?.([A, { ...B, x: 6, y: 0 }], { ...A }, { ...A });

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0][1]).toEqual({ instance_id: 'b', x: 6, y: 0, w: 6, h: 3 });
  });

  it('reports nothing for a drop into empty space that compaction takes back', () => {
    const onChange = renderGrid();

    grid.onDragStart?.([A, B]);
    // The raw drop position is one row down; the compacted layout is the old one.
    grid.onDragStop?.([A, B], { ...B }, { ...B, y: 11 });

    expect(onChange).not.toHaveBeenCalled();
  });

  it('reports nothing for a resize handle that was pressed and released in place', () => {
    const onChange = renderGrid();

    grid.onResizeStart?.([A, B]);
    grid.onResizeStop?.([A, B], { ...A }, { ...A });

    expect(onChange).not.toHaveBeenCalled();
  });

  it('reports a tile that was resized', () => {
    const onChange = renderGrid();
    const resized = { ...A, w: 4 };

    grid.onResizeStart?.([A, B]);
    grid.onResizeStop?.([resized, B], { ...A }, resized);

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange.mock.calls[0][0][0]).toEqual({ instance_id: 'a', x: 0, y: 0, w: 4, h: 4 });
  });
});
