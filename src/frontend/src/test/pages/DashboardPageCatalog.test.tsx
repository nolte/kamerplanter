import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import DashboardPage from '@/pages/DashboardPage';
import type { DashboardLayout, DashboardWidgetInstance } from '@/api/types';
import { fetchWidgetCatalog } from '@/store/slices/dashboardSlice';
import { gateTankWidgetBehindSmartHome } from '@/test/smartHomeWidget';
import { resizeViewport, restoreViewport, stubViewport } from '@/test/viewport';
import {
  createStoreWithExpertise,
  createTestStore,
  loadedDashboards,
  renderWithProviders,
  shownDashboardLayout,
} from '@/test/helpers';

/** REQ-045 §3.8 — the widget catalog on the dashboard, and the names of several widgets of the same kind (F-23). */

vi.mock('@/components/dashboard/DashboardEditGrid', () => ({
  default: ({
    layout,
    widgetProps,
  }: {
    layout: DashboardLayout;
    widgetProps: (w: DashboardWidgetInstance) => { label: string; onRemove: () => void; onMoveUp: () => void };
  }) => (
    <ul data-testid="edit-grid-stub">
      {layout.widgets.map((w) => {
        const { label, onRemove, onMoveUp } = widgetProps(w);
        return (
          <li key={w.instance_id} data-testid="tile">
            {label}
            <button onClick={onRemove}>{`remove ${label}`}</button>
            <button onClick={onMoveUp}>{`up ${label}`}</button>
          </li>
        );
      })}
    </ul>
  ),
}));

const layoutOf = (...keys: string[]): DashboardLayout => ({
  schema_version: 2,
  widgets: keys.map((widget_key, i) => ({ instance_id: `w-${i}`, widget_key, config: {} })),
  placements: { lg: keys.map((_, i) => ({ instance_id: `w-${i}`, x: 0, y: i * 2, w: 4, h: 2 })) },
});

function renderWith(layout: DashboardLayout, width = 600) {
  stubViewport({ width });
  const store = createTestStore({
    ...createStoreWithExpertise('expert').getState(),
    dashboards: loadedDashboards(layout),
  });
  return renderWithProviders(<DashboardPage />, {
    store,
    route: '/dashboard',
    path: '/dashboard/:dashboardKey?/:viewId?',
  });
}

const storedKeys = (store: ReturnType<typeof renderWith>['store']) =>
  shownDashboardLayout(store)?.widgets.map((w) => w.widget_key);
const offered = () =>
  within(screen.getByTestId('widget-catalog-dialog'))
    .queryAllByTestId(/^widget-catalog-item-/)
    .map((item) => item.dataset.testid?.replace('widget-catalog-item-', ''));
const tiles = () => screen.getAllByTestId('tile').map((tile) => tile.firstChild?.textContent);

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(restoreViewport);

describe('opening the catalog', () => {
  it('the gear starts editing with the catalog open', async () => {
    const user = userEvent.setup();
    const { router } = renderWith(layoutOf('quick_actions'));

    await user.click(screen.getByTestId('dashboard-manage-link'));

    expect(await screen.findByTestId('widget-catalog-dialog')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/dashboard');

    // The gear is gone; the focus goes to what opens the catalog now.
    await user.click(screen.getByTestId('widget-catalog-close'));
    await waitFor(() => expect(screen.getByTestId('dashboard-add-widget')).toHaveFocus());
    await user.click(screen.getByTestId('dashboard-add-widget'));
    expect(await screen.findByTestId('widget-catalog-dialog')).toBeInTheDocument();
  });

  it('the empty dashboard leads to it too, and does not reset behind an edit session', async () => {
    const user = userEvent.setup();
    renderWith(layoutOf());

    await user.click(screen.getByTestId('dashboard-empty-choose'));
    await user.click(await screen.findByTestId('widget-catalog-close'));

    expect(screen.queryByTestId('dashboard-empty-reset')).not.toBeInTheDocument();
    await user.click(screen.getByTestId('dashboard-empty-choose'));
    expect(await screen.findByTestId('widget-catalog-dialog')).toBeInTheDocument();
  });

  it('below 600px nothing is added on the dashboard: both lead to the settings, with the view', async () => {
    const user = userEvent.setup();
    for (const [layout, control] of [
      [layoutOf('quick_actions'), 'dashboard-manage-link'],
      [layoutOf(), 'dashboard-empty-choose'],
    ] as const) {
      const { router, unmount } = renderWith(layout, 599);
      expect(screen.queryByTestId('dashboard-add-widget')).not.toBeInTheDocument();

      await user.click(screen.getByTestId(control));

      expect(router.state.location.pathname + router.state.location.hash).toBe('/settings/display#dashboard');
      expect(router.state.location.state).toEqual({ dashboardView: { dashboardKey: 'dash-1', viewId: 'view-1' } });
      unmount();
    }
  });

  it('closes when the window gets narrower than 600px, and keeps what was added', async () => {
    const user = userEvent.setup();
    renderWith(layoutOf('quick_actions'));
    await user.click(screen.getByTestId('dashboard-manage-link'));
    await user.click(await screen.findByTestId('widget-catalog-add-tasks_today'));

    act(() => resizeViewport(599));

    await waitFor(() => expect(screen.queryByTestId('widget-catalog-dialog')).not.toBeInTheDocument());
    expect(screen.getByTestId('dashboard-edit-paused')).toBeInTheDocument();
  });
});

describe('finding a widget', () => {
  it('is grouped by category and searched by name and description', async () => {
    gateTankWidgetBehindSmartHome();
    const user = userEvent.setup();
    renderWith(layoutOf());
    await user.click(screen.getByTestId('dashboard-manage-link'));
    await screen.findByTestId('widget-catalog-dialog');

    expect(screen.getByRole('heading', { name: i18n.t('dashboard.categories.essentials') })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: i18n.t('dashboard.categories.cultivation') })).toBeInTheDocument();
    // Smart home is off (#587).
    expect(offered()).not.toContain('tank_status');

    const search = screen.getByTestId('widget-catalog-search');
    await user.type(search, i18n.t('dashboard.widgets.tasks_today.label').toUpperCase());
    expect(offered()).toEqual(['tasks_today']);

    await user.clear(search);
    await user.type(search, i18n.t('dashboard.widgets.daily_tip.description').slice(0, 20));
    expect(offered()).toEqual(['daily_tip']);

    await user.clear(search);
    await user.type(search, 'xyzxyz');
    expect(offered()).toEqual([]);
    expect(screen.getByTestId('widget-catalog-no-match')).toHaveTextContent('xyzxyz');
  });

  it('a widget that is not available says why and cannot be added', async () => {
    const user = userEvent.setup();
    const { store } = renderWith(layoutOf());
    act(() => {
      store.dispatch(
        fetchWidgetCatalog.fulfilled(
          [
            {
              widget_key: 'community_activity',
              available: false,
              unavailable_reason: 'dashboard.gate.lightMode',
            },
          ] as never,
          'r1',
        ),
      );
    });

    await user.click(screen.getByTestId('dashboard-manage-link'));

    expect(await screen.findByTestId('widget-catalog-item-community_activity')).toHaveTextContent(
      i18n.t('dashboard.gate.lightMode'),
    );
    expect(screen.getByTestId('widget-catalog-add-community_activity')).toBeDisabled();
  });
});

describe('adding', () => {
  it('adds the same widget twice into the working copy, and stores it only on "Save"', async () => {
    const user = userEvent.setup();
    const { store } = renderWith(layoutOf('quick_actions'));
    await user.click(screen.getByTestId('dashboard-manage-link'));

    const add = await screen.findByTestId('widget-catalog-add-tasks_today');
    await user.click(add);
    expect(screen.getByTestId('widget-catalog-status')).toHaveTextContent('Aufgaben');
    const first = screen.getByTestId('widget-catalog-status').textContent;
    await user.click(add);
    // Said again, though it is the same widget.
    expect(screen.getByTestId('widget-catalog-status').textContent).not.toBe(first);
    expect(storedKeys(store)).toEqual(['quick_actions']);

    await user.click(screen.getByTestId('widget-catalog-close'));
    const label = i18n.t('dashboard.widgets.tasks_today.label');
    await waitFor(() =>
      expect(tiles()).toEqual([i18n.t('dashboard.widgets.quick_actions.label'), `${label} (1)`, `${label} (2)`]),
    );

    await user.click(screen.getByTestId('dashboard-edit-save'));
    await waitFor(() => expect(storedKeys(store)).toEqual(['quick_actions', 'tasks_today', 'tasks_today']));
    const ids = shownDashboardLayout(store)!.widgets.map((w) => w.instance_id);
    expect(new Set(ids).size).toBe(3);
  });

  it('"Cancel" drops what was added', async () => {
    const user = userEvent.setup();
    const { store } = renderWith(layoutOf('quick_actions'));
    await user.click(screen.getByTestId('dashboard-manage-link'));
    await user.click(await screen.findByTestId('widget-catalog-add-tasks_today'));
    await user.click(screen.getByTestId('widget-catalog-close'));

    await user.click(await screen.findByTestId('dashboard-edit-cancel'));

    expect(storedKeys(store)).toEqual(['quick_actions']);
    expect(screen.queryByTestId('dashboard-edit-save')).not.toBeInTheDocument();
  });

  it('stops at 100 widgets and says why, without taking the focus away', async () => {
    const user = userEvent.setup();
    renderWith(layoutOf(...Array.from({ length: 99 }, () => 'daily_tip')));
    await user.click(screen.getByTestId('dashboard-manage-link'));
    const add = await screen.findByTestId('widget-catalog-add-quick_actions');
    expect(screen.queryByTestId('widget-catalog-full')).not.toBeInTheDocument();

    await user.click(add);
    expect(screen.getByTestId('widget-catalog-full')).toHaveTextContent('100');
    expect(add).toHaveFocus();
    await user.click(add);

    await user.click(screen.getByTestId('widget-catalog-close'));
    await waitFor(() => expect(tiles()).toHaveLength(100));
  });
});

describe('several widgets of the same kind', () => {
  it('keep their number when they are rearranged, and removing takes exactly the chosen one', async () => {
    const user = userEvent.setup();
    const { store } = renderWith(layoutOf('daily_tip', 'quick_actions', 'daily_tip'));
    const tip = i18n.t('dashboard.widgets.daily_tip.label');
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    await screen.findByTestId('edit-grid-stub');

    await user.click(screen.getByRole('button', { name: `up ${tip} (2)` }));
    expect(screen.getByRole('button', { name: `up ${tip} (2)` })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: `remove ${tip} (1)` }));
    // One is left: it needs no number.
    expect(tiles()).toEqual([i18n.t('dashboard.widgets.quick_actions.label'), tip]);
    await user.click(screen.getByTestId('dashboard-edit-save'));
    await waitFor(() => expect(shownDashboardLayout(store)?.widgets.map((w) => w.instance_id)).toEqual(['w-1', 'w-2']));
  });

  it('are told apart on the dashboard as well', async () => {
    renderWith(layoutOf('daily_tip', 'daily_tip', 'quick_actions'));
    const tip = i18n.t('dashboard.widgets.daily_tip.label');

    expect(await screen.findByText(`${tip} (1)`)).toBeInTheDocument();
    expect(screen.getByText(`${tip} (2)`)).toBeInTheDocument();
    expect(screen.queryByText(/ \(3\)$/)).not.toBeInTheDocument();
  });
});
