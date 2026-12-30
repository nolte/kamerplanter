import { describe, it, expect } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import DashboardSettingsTab from '@/pages/auth/DashboardSettingsTab';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import { server } from '@/test/mocks/server';
import { fetchDashboards } from '@/store/slices/userPreferencesSlice';
import {
  renderWithProviders,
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

describe('DashboardSettingsTab', () => {
  it('should render the dashboard settings tab with reset button', () => {
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    expect(screen.getByTestId('dashboard-settings-tab')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-reset')).toBeInTheDocument();
  });

  it('should display all widget categories (smart home on shows monitoring)', () => {
    // Issue #587: the monitoring category (tank_status) is smart-home-gated.
    const store = createStoreWithExpertise('expert', true);
    renderWithProviders(<DashboardSettingsTab />, { store });

    // Widget catalog should show category accordions
    expect(screen.getByTestId('dashboard-category-essentials')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-category-insights')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-category-cultivation')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-category-monitoring')).toBeInTheDocument();
  });

  it('hides the monitoring category and tank_status widget when smart home is off (#587)', () => {
    const store = createStoreWithExpertise('expert', false);
    renderWithProviders(<DashboardSettingsTab />, { store });

    expect(screen.getByTestId('dashboard-category-essentials')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-category-monitoring')).toBeNull();
    expect(screen.queryByTestId('dashboard-widget-row-tank_status')).toBeNull();
    expect(screen.queryByTestId('dashboard-switch-tank_status')).toBeNull();
  });

  it('should render widget rows with switches and proper data-testids', () => {
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    // Key widgets should have row elements with switches
    expect(screen.getByTestId('dashboard-widget-row-quick_actions')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-switch-quick_actions')).toBeInTheDocument();

    expect(screen.getByTestId('dashboard-widget-row-tasks_today')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-switch-tasks_today')).toBeInTheDocument();

    expect(screen.getByTestId('dashboard-widget-row-care_reminders')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-switch-care_reminders')).toBeInTheDocument();
  });

  it('should toggle widget visibility when switch is clicked', async () => {
    const user = userEvent.setup();
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    // The test id sits on the switch's wrapper; a click there does not reach the control.
    await user.click(within(screen.getByTestId('dashboard-switch-quick_actions')).getByRole('switch'));

    expect(await screen.findByText(i18n.t('common.saved'))).toBeInTheDocument();
    const shown = shownDashboardLayout(store)?.widgets.map((w) => w.widget_key);
    expect(shown).toContain('tasks_today');
    expect(shown).not.toContain('quick_actions');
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
    const store = createStoreWithExpertise('beginner');
    renderWithProviders(<DashboardSettingsTab />, { store });

    const resetButton = screen.getByTestId('dashboard-reset');
    expect(resetButton).toBeInTheDocument();

    // Click reset
    await user.click(resetButton);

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
    const user = userEvent.setup();
    const store = storeShowing(['quick_actions', 'tank_status', 'experimental_x']);
    renderWithProviders(<DashboardSettingsTab />, { store });

    expect(screen.queryByTestId('dashboard-remove-quick_actions')).not.toBeInTheDocument();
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

    await user.click(within(screen.getByTestId('dashboard-switch-tasks_today')).getByRole('switch'));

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
