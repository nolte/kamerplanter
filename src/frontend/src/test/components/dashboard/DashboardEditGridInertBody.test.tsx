import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import i18n from 'i18next';
import type { DashboardLayout, DashboardWidgetInstance } from '@/api/types';

/**
 * REQ-045 §3.8 / #3375 — in edit mode a widget's own controls are inert.
 *
 * The whole tile is the grid's drag handle and a drag starts on pointer-down,
 * so a tap on a control inside a widget — the quick-access tile's buttons are
 * links — used to leave the dashboard and end the edit session. The widget
 * body is `inert` now; the kebab menu is not.
 *
 * The grid, the frame and the quick-access widget are the real ones; only the
 * lazy lookup is made synchronous. jsdom carries the `inert` attribute but does
 * not act on it, so the reading here is which controls lie inside an inert
 * subtree. That a pointer on such a control really goes nowhere is read in the
 * built app (TC-045-006, `tests/e2e/test_req045_dashboard_edit_grid.py`).
 */

vi.mock('@/components/dashboard/widgetRegistry', async () => {
  const quickActions = await import('@/components/dashboard/widgets/QuickActionsWidget');
  return { getWidgetComponent: () => quickActions.default };
});

import DashboardEditGrid from '@/components/dashboard/DashboardEditGrid';
import WidgetFrame from '@/components/dashboard/WidgetFrame';
import { renderWithProviders } from '../../helpers';

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}

const QUICK_ACTIONS: DashboardWidgetInstance = { instance_id: 'qa', widget_key: 'quick_actions', config: {} };

const LAYOUT: DashboardLayout = {
  schema_version: 2,
  widgets: [QUICK_ACTIONS],
  placements: { lg: [{ instance_id: 'qa', x: 0, y: 0, w: 12, h: 4 }] },
};

const widgetProps = (_instance: DashboardWidgetInstance) => ({
  isFirst: true,
  isLast: true,
  hasConfig: false,
  onMoveUp: vi.fn(),
  onMoveDown: vi.fn(),
  onGrow: vi.fn(),
  onShrink: vi.fn(),
  onRemove: vi.fn(),
  onConfigure: vi.fn(),
});

/** Whether the element can take a pointer or the focus: not inside an inert subtree. */
const operable = (el: Element) => el.closest('[inert]') === null;

let originalRO: typeof ResizeObserver | undefined;

beforeEach(async () => {
  await i18n.changeLanguage('de');
  originalRO = globalThis.ResizeObserver;
  globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver;
});

afterEach(() => {
  globalThis.ResizeObserver = originalRO as typeof ResizeObserver;
});

describe('DashboardEditGrid — widget bodies are inert in edit mode (#3375)', () => {
  it('takes the quick-access links out of reach and leaves the kebab operable', () => {
    renderWithProviders(
      <DashboardEditGrid layout={LAYOUT} breakpoint="lg" onChange={vi.fn()} widgetProps={widgetProps} />,
    );

    const grid = screen.getByTestId('dashboard-edit-grid');
    const speciesLink = within(within(grid).getByTestId('quick-action-/stammdaten/species')).getByText(
      i18n.t('nav.species'),
    ).closest('a');
    expect(speciesLink).not.toBeNull();
    expect(operable(speciesLink as Element)).toBe(false);

    // Every control of the grid except the tile menus is out of reach.
    const controls = Array.from(grid.querySelectorAll('a, button, input, select, textarea, [tabindex="0"]'));
    const reachable = controls.filter(operable).map((el) => el.getAttribute('data-testid'));
    expect(reachable).toEqual(['widget-menu-quick_actions']);
  });

  it('keeps the tile a drag handle: the inert body lies inside it', () => {
    renderWithProviders(
      <DashboardEditGrid layout={LAYOUT} breakpoint="lg" onChange={vi.fn()} widgetProps={widgetProps} />,
    );

    const body = screen.getByTestId('widget-body-quick_actions');
    expect(body).toHaveAttribute('inert');
    // A pointer on an inert element lands on its nearest non-inert ancestor.
    const landsOn = body.parentElement as HTMLElement;
    expect(operable(landsOn)).toBe(true);
    expect(landsOn.closest('.widget-drag-handle')).not.toBeNull();
  });
});

describe('WidgetFrame — the body is inert in edit mode only (#3375)', () => {
  const frameProps = { instance: QUICK_ACTIONS, ...widgetProps(QUICK_ACTIONS) };

  it('leaves the widget operable outside edit mode', () => {
    renderWithProviders(<WidgetFrame {...frameProps} editMode={false} />);

    expect(screen.getByTestId('widget-body-quick_actions')).not.toHaveAttribute('inert');
    const link = screen.getByRole('link', { name: i18n.t('nav.species') });
    expect(operable(link)).toBe(true);
  });

  it('makes the body inert in edit mode, not the kebab', () => {
    renderWithProviders(<WidgetFrame {...frameProps} editMode />);

    expect(screen.getByTestId('widget-body-quick_actions')).toHaveAttribute('inert');
    expect(operable(screen.getByTestId('widget-menu-quick_actions'))).toBe(true);
  });
});
