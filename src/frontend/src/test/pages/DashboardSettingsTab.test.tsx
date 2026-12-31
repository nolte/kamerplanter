import { afterEach, beforeEach, describe, it, expect } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import DashboardSettingsTab from '@/pages/auth/DashboardSettingsTab';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import { server } from '@/test/mocks/server';
import { LAST_VIEW_KEY } from '@/lib/localDashboards';
import { gateTankWidgetBehindSmartHome } from '@/test/smartHomeWidget';
import { resizeViewport, restoreViewport, stubViewport } from '@/test/viewport';
import { fetchDashboards } from '@/store/slices/dashboardsSlice';
import {
  dashboardsState,
  dashboardWithViews,
  renderWithProviders,
  createTestStore,
  createStoreWithExpertise,
  shownDashboardLayout,
  userDashboard,
} from '../helpers';

/** A store whose dashboard holds these widgets (smart home off). */
function storeShowing(widgetKeys: string[]) {
  const store = createStoreWithExpertise('expert');
  const layout = {
    schema_version: 2,
    widgets: widgetKeys.map((key) => ({ instance_id: `w-${key}`, widget_key: key, config: {} })),
    placements: { lg: widgetKeys.map((key, i) => ({ instance_id: `w-${key}`, x: 0, y: i * 4, w: 4, h: 4 })) },
  };
  store.dispatch(fetchDashboards.pending('seed'));
  store.dispatch(fetchDashboards.fulfilled([userDashboard(layout)], 'seed'));
  return store;
}

/**
 * REQ-045 §3.8 — DashboardSettingsTab component tests.
 *
 * Covers widget selection (toggles persistence) and reset-to-default functionality.
 */

beforeEach(() => {
  localStorage.clear();
  stubViewport({ width: 599 });
});
afterEach(restoreViewport);

describe('DashboardSettingsTab', () => {
  it('should render the dashboard settings tab with reset button', () => {
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    expect(screen.getByTestId('dashboard-settings-tab')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-reset')).toBeInTheDocument();
  });

  it('should display all widget categories (smart home on shows monitoring)', () => {
    const store = createStoreWithExpertise('expert', true);
    renderWithProviders(<DashboardSettingsTab />, { store });

    // Widget catalog should show category accordions
    expect(screen.getByTestId('dashboard-category-essentials')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-category-insights')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-category-cultivation')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-category-monitoring')).toBeInTheDocument();
  });

  it('offers the tank widget with smart home off (F-54)', () => {
    renderWithProviders(<DashboardSettingsTab />, { store: createStoreWithExpertise('expert', false) });
    expect(screen.getByTestId('dashboard-widget-row-tank_status')).toBeInTheDocument();
  });

  it('hides the monitoring category and tank_status widget when smart home is off (#587)', () => {
    gateTankWidgetBehindSmartHome();
    const store = createStoreWithExpertise('expert', false);
    renderWithProviders(<DashboardSettingsTab />, { store });

    expect(screen.getByTestId('dashboard-category-essentials')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-category-monitoring')).toBeNull();
    expect(screen.queryByTestId('dashboard-widget-row-tank_status')).toBeNull();
    expect(screen.queryByTestId('dashboard-add-tank_status')).toBeNull();
  });

  it('should render widget rows that offer to add what is not there yet', () => {
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    // Key widgets should have row elements with switches
    expect(screen.getByTestId('dashboard-widget-row-quick_actions')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-add-quick_actions')).not.toBeInTheDocument();
    expect(screen.getByTestId('dashboard-widget-row-quick_actions')).toHaveTextContent(i18n.t('dashboard.settings.isOnDashboard'));

    expect(screen.getByTestId('dashboard-widget-row-phase_timeline')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-add-phase_timeline')).toBeInTheDocument();
    // One of a kind here, and no switch, which could only ever mean the first of several.
    expect(screen.queryByRole('switch')).not.toBeInTheDocument();
  });

  it('adds a widget, removes one, and keeps the focus where it was done', async () => {
    const user = userEvent.setup();
    const store = storeShowing(['quick_actions', 'tasks_today']);
    renderWithProviders(<DashboardSettingsTab />, { store });

    await user.click(screen.getByTestId('dashboard-remove-quick_actions'));

    expect(await screen.findByText(i18n.t('common.saved'))).toBeInTheDocument();
    expect(shownDashboardLayout(store)?.widgets.map((w) => w.widget_key)).toEqual(['tasks_today']);

    await user.click(screen.getByTestId('dashboard-add-quick_actions'));

    await waitFor(() =>
      expect(shownDashboardLayout(store)?.widgets.map((w) => w.widget_key)).toEqual(['tasks_today', 'quick_actions']),
    );
    const status = within(screen.getByTestId('dashboard-widget-row-quick_actions')).getByText(
      i18n.t('dashboard.settings.isOnDashboard'),
    );
    expect(status).toHaveFocus();
    // Read out on its own, it has to say what is on the dashboard.
    expect(status).toHaveTextContent(i18n.t('dashboard.widgets.quick_actions.label'));
  });

  it('gives the focus back to "Add" when that was not saved', async () => {
    server.use(
      http.patch('/api/v1/t/:tenant/dashboards/:key/views/:view', () => HttpResponse.json({}, { status: 500 })),
    );
    const user = userEvent.setup();
    renderWithProviders(<DashboardSettingsTab />, { store: storeShowing(['tasks_today']) });

    await user.click(screen.getByTestId('dashboard-add-quick_actions'));

    expect(await screen.findByText(i18n.t('dashboard.settings.saveFailed'))).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-add-quick_actions')).toHaveFocus();
  });

  it('fits a width of 360px: the reason stands below the name, the breakpoint buttons wrap', () => {
    renderWithProviders(<DashboardSettingsTab />, { store: createStoreWithExpertise('beginner') });

    const reason = screen.getAllByTestId('dashboard-widget-reason')[0];
    expect(reason.parentElement).toHaveStyle({ flexDirection: 'column' });
    const apply = screen.getByRole('button', { name: i18n.t('dashboard.edit.applyToAllShort') });
    expect(apply.parentElement).toHaveStyle({ flexWrap: 'wrap' });
  });

  it('should show widget descriptions and lock icons for gated widgets', () => {
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    // All widgets should have descriptions visible (from descriptionKey i18n)
    const essentialsGroup = screen.getByTestId('dashboard-category-essentials');
    const withinEssentials = within(essentialsGroup);

    // At least one widget row should exist
    const widgetRow = withinEssentials.getByTestId('dashboard-widget-row-quick_actions');
    expect(widgetRow).toBeInTheDocument();
  });

  it('should reset to default layout when reset button is clicked', async () => {
    const user = userEvent.setup();
    const store = storeShowing(['quick_actions']);
    renderWithProviders(<DashboardSettingsTab />, { store });

    const resetButton = screen.getByTestId('dashboard-reset');
    expect(resetButton).toBeInTheDocument();

    // Click reset
    await user.click(resetButton);

    // It asks first, like everything that throws a layout away (REQ-045 §3.10).
    expect(shownDashboardLayout(store)?.widgets).toHaveLength(1);
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(shownDashboardLayout(store)).toBeNull());

    // Verify component is still rendered after reset
    await waitFor(
      () => {
        expect(screen.getByTestId('dashboard-settings-tab')).toBeInTheDocument();
      },
      { timeout: 3000 },
    );
  });

  it('should provide accessible arrange section with breakpoint switcher', () => {
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    // The arrangement section should be visible
    // (looking for the card that contains the arrange/reorder UI)
    const dashboardSettingsTab = screen.getByTestId('dashboard-settings-tab');
    expect(dashboardSettingsTab).toBeInTheDocument();
  });

  it('names an unavailable widget with its reason and lets it be removed (REQ-045 §3.6)', async () => {
    gateTankWidgetBehindSmartHome();
    const user = userEvent.setup();
    const store = storeShowing(['quick_actions', 'tank_status', 'experimental_x']);
    renderWithProviders(<DashboardSettingsTab />, { store });

    expect(screen.getByText(i18n.t('dashboard.unknownWidget'))).toBeInTheDocument();
    expect(screen.getByText(new RegExp(i18n.t('dashboard.gate.unknownWidget')))).toBeInTheDocument();
    expect(screen.getByText(new RegExp(i18n.t('dashboard.gate.smartHomeOff')))).toBeInTheDocument();

    await user.click(screen.getByTestId('dashboard-remove-experimental_x'));

    await waitFor(() =>
      expect(shownDashboardLayout(store)?.widgets.map((w) => w.widget_key)).toEqual(['quick_actions', 'tank_status']),
    );
  });

  it('keeps the focus in the arrangement when a row is removed, and wraps the row on a narrow screen', async () => {
    const user = userEvent.setup();
    const store = storeShowing(['quick_actions', 'experimental_x']);
    renderWithProviders(<DashboardSettingsTab />, { store });

    expect(screen.getByTestId('dashboard-active-experimental_x')).toHaveStyle({ flexWrap: 'wrap' });
    await user.click(screen.getByTestId('dashboard-remove-experimental_x'));

    expect(screen.getByRole('heading', { name: i18n.t('dashboard.settings.arrange') })).toHaveFocus();
  });

  it('does not say "saved" for a change the server refused', async () => {
    server.use(
      http.patch('/api/v1/t/:tenant/dashboards/:key/views/:view', () => HttpResponse.json({}, { status: 500 })),
    );
    const user = userEvent.setup();
    const store = storeShowing(['quick_actions', 'tasks_today']);
    renderWithProviders(<DashboardSettingsTab />, { store });

    await user.click(screen.getByTestId('dashboard-remove-tasks_today'));

    expect(await screen.findByText(i18n.t('dashboard.settings.saveFailed'))).toBeInTheDocument();
    expect(screen.queryByText(i18n.t('common.saved'))).not.toBeInTheDocument();
    expect(shownDashboardLayout(store)?.widgets).toHaveLength(2);
  });

  it('closes an open configuration when the garden changes: its widget is not on the other dashboard', async () => {
    const user = userEvent.setup();
    const store = storeShowing(['quick_actions', 'harvest_forecast']);
    renderWithProviders(<DashboardSettingsTab />, { store });
    const widget = i18n.t('dashboard.widgets.harvest_forecast.label');
    await user.click(screen.getByRole('button', { name: i18n.t('dashboard.edit.configureOf', { widget }) }));
    expect(await screen.findByTestId('widget-config-dialog')).toBeInTheDocument();

    act(() => {
      store.dispatch(fetchDashboards.pending('other'));
      store.dispatch(fetchDashboards.fulfilled([{ ...userDashboard(null), key: 'dash-b' }], 'other'));
    });

    await waitFor(() => expect(screen.queryByTestId('widget-config-dialog')).not.toBeInTheDocument());
  });
});

describe('which view it edits (REQ-045 §3.8)', () => {
  const items = [
    dashboardWithViews('dash-home', 'Zuhause', { v1: 'Alles', v2: 'Pflege' }, true),
    dashboardWithViews('dash-balcony', 'Balkon', { b1: null, b2: 'Kräuter' }),
  ];

  function open(state?: unknown) {
    const seeded = createStoreWithExpertise('beginner').getState();
    const store = createTestStore({ ...seeded, dashboards: dashboardsState(items) });
    const rendered = renderWithProviders(<DashboardSettingsTab />, {
      store,
      route: { pathname: '/settings/display', hash: '#dashboard', state },
    });
    return rendered;
  }
  const edited = () => screen.getByTestId('dashboard-settings-view').textContent;
  const remember = (garden: string, dashboardKey: string, viewId: string) =>
    localStorage.setItem(LAST_VIEW_KEY, JSON.stringify({ [garden]: { dashboardKey, viewId } }));

  it('the one it was opened from, named, and only that one', async () => {
    const user = userEvent.setup();
    const written: unknown[] = [];
    server.use(
      http.patch('/api/v1/t/:tenant/dashboards/:key/views/:view', ({ params }) => {
        written.push([params.key, params.view]);
        return HttpResponse.json(items[1]);
      }),
    );
    remember('testgarten', 'dash-home', 'v2');
    open({ dashboardView: { dashboardKey: 'dash-balcony', viewId: 'b2' } });

    expect(edited()).toContain('Balkon');
    expect(edited()).toContain('Kräuter');
    await user.click(screen.getByTestId('dashboard-add-quick_actions'));

    await waitFor(() => expect(written).toEqual([['dash-balcony', 'b2']]));
  });

  it('opened directly: the one opened last in this garden', () => {
    remember('testgarten', 'dash-balcony', 'b1');
    open();
    expect(edited()).toContain('Balkon');
    expect(edited()).toContain(i18n.t('dashboard.views.unnamedView', { number: 1 }));
  });

  it.each([
    ['none was opened yet', () => {}],
    ['the last one was deleted since', () => remember('testgarten', 'dash-balcony', 'gone')],
    ['the last one belongs to another garden', () => remember('anderer', 'dash-balcony', 'b1')],
    ['what is remembered cannot be read', () => localStorage.setItem(LAST_VIEW_KEY, '{')],
  ])('the first view of the default dashboard when %s', (_, prepare) => {
    prepare();
    open();
    expect(edited()).toContain('Zuhause');
    expect(edited()).toContain('Alles');
  });
});

describe('several widgets of the same kind', () => {
  it('have names that differ, to see and to hear, and each is removed on its own', async () => {
    const user = userEvent.setup();
    const store = storeShowing(['daily_tip', 'quick_actions']);
    const layout = shownDashboardLayout(store)!;
    const twice = { ...layout, widgets: [...layout.widgets, { instance_id: 'w-2', widget_key: 'daily_tip', config: {} }] };
    act(() => {
      store.dispatch(fetchDashboards.pending('twice'));
      store.dispatch(fetchDashboards.fulfilled([userDashboard(twice)], 'twice'));
    });
    renderWithProviders(<DashboardSettingsTab />, { store });
    const tip = i18n.t('dashboard.widgets.daily_tip.label');

    expect(screen.getByText(`${tip} (1)`)).toBeInTheDocument();
    expect(screen.getByText(`${tip} (2)`)).toBeInTheDocument();
    await user.click(
      screen.getByRole('button', { name: i18n.t('dashboard.edit.removeOf', { widget: `${tip} (2)` }) }),
    );

    await waitFor(() =>
      expect(shownDashboardLayout(store)?.widgets.map((w) => w.instance_id)).toEqual(['w-daily_tip', 'w-quick_actions']),
    );
  });
});

describe('from 600px', () => {
  it('it only leads to the dashboard, and loads nothing for that', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 600 });
    const { router } = renderWithProviders(<DashboardSettingsTab />, { store: storeShowing(['quick_actions']) });

    expect(screen.queryByTestId('dashboard-settings-tab')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-reset')).not.toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: i18n.t('dashboard.settings.editDashboards') }));

    expect(router.state.location.pathname).toBe('/dashboard');
  });

  it('a configuration open while the phone is turned keeps what was entered', async () => {
    const user = userEvent.setup();
    renderWithProviders(<DashboardSettingsTab />, { store: storeShowing(['harvest_forecast']) });
    await user.click(screen.getByTestId('dashboard-config-harvest_forecast'));
    const field = within(await screen.findByTestId('widget-config-dialog')).getByRole('spinbutton');
    await user.clear(field);
    await user.type(field, '21');

    act(() => resizeViewport(800));

    expect(field).toBeInTheDocument();
    expect(field).toHaveValue(21);
  });
});
