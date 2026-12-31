import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { axe } from 'vitest-axe';
import { ApiError } from '@/api/errors';
import DashboardPage from '@/pages/DashboardPage';
import type { UserDashboard } from '@/api/types';
import { DASHBOARD_TEMPLATES } from '@/config/dashboardTemplates';
import { changeLocalDashboards, readLocalDashboards } from '@/lib/dashboardLayoutStorage';
import { LOCAL_DASHBOARDS_KEY } from '@/lib/localDashboards';
import { restoreViewport, stubViewport } from '@/test/viewport';
import {
  createStoreWithModuleOverrides,
  createTestStore,
  dashboardsState,
  dashboardWithViews,
  renderWithProviders,
} from '@/test/helpers';

/** REQ-045 §3.11 (F-53) — a new dashboard from a template. The light-mode storage stands in for the server. */

const apiMock = vi.hoisted(() => ({ listDashboards: vi.fn(), updateDashboardView: vi.fn(), changeDashboards: vi.fn() }));
vi.mock('@/api/endpoints/dashboards', async (original) => ({ ...(await original<object>()), ...apiMock }));
const getWidgetCatalog = vi.hoisted(() => vi.fn());
vi.mock('@/api/endpoints/dashboard', async (original) => ({ ...(await original<object>()), getWidgetCatalog }));
// The widgets load for themselves; what each shows has tests of its own.
vi.mock('@/components/dashboard/widgetRegistry', () => {
  const Shown = ({ widgetKey }: { widgetKey: string }) => <div data-testid={`shown-${widgetKey}`} />;
  return { getWidgetComponent: () => Shown };
});

const stored = () => readLocalDashboards();
const start = (key: string) => within(screen.getByTestId(`dashboard-start-${key}`)).getByRole('radio');
const nameField = () => within(screen.getByTestId('dashboard-name-dialog')).getByRole('textbox');
const templateName = (key: string) => i18n.t(`dashboard.views.starts.${key}.label`);
const HOME = dashboardWithViews('dash-home', 'Zuhause', { v1: null }, true);

async function openDialog(
  user: ReturnType<typeof userEvent.setup>,
  items: UserDashboard[] = [HOME],
  disabled: Record<string, 'disabled'> = {},
  catalogLoaded = true,
) {
  localStorage.setItem(LOCAL_DASHBOARDS_KEY, JSON.stringify(items));
  apiMock.listDashboards.mockImplementation(async () => stored());
  apiMock.changeDashboards.mockImplementation(async (change) => changeLocalDashboards(change));
  const base = createStoreWithModuleOverrides('beginner', disabled).getState();
  const store = createTestStore({
    ...base,
    dashboards: dashboardsState(items),
    dashboard: { ...base.dashboard, catalogLoaded },
  });
  const rendered = renderWithProviders(<DashboardPage />, { store, route: '/dashboard', path: '/dashboard/:dashboardKey?/:viewId?' });
  await user.click(await screen.findByTestId('dashboard-manage-dashboard'));
  await user.click(await screen.findByTestId('dashboard-manage-dashboard-create'));
  await screen.findByTestId('dashboard-name-dialog');
  return rendered;
}
const submit = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(within(screen.getByTestId('dashboard-name-dialog')).getByTestId('form-submit-button'));

beforeEach(async () => {
  await i18n.changeLanguage('de');
  localStorage.clear();
  vi.clearAllMocks();
});

afterEach(restoreViewport);

it.each(DASHBOARD_TEMPLATES.map(({ key, widgets }) => [key, widgets] as const))(
  '%s becomes a dashboard of its own with one view, at the first experience level too',
  async (key, widgets) => {
    const user = userEvent.setup();
    await openDialog(user);

    await user.click(start(key));
    expect(nameField()).toHaveValue(templateName(key));
    await submit(user);

    await waitFor(() => expect(screen.getByTestId('page-title')).toHaveTextContent(templateName(key)));
    const created = stored()[1];
    expect(created.name).toBe(templateName(key));
    expect(created.views).toHaveLength(1);
    expect(created.views[0].layout?.widgets.map((w) => [w.widget_key, w.config])).toEqual(
      widgets.map((w) => [w.widget_key, w.config]),
    );
    // A copy: nothing in what is stored leads back to the template.
    expect(JSON.stringify(created)).not.toContain('template');
    for (const { widget_key } of widgets) expect(await screen.findByTestId(`shown-${widget_key}`)).toBeInTheDocument();
  },
);

describe('what is left out', () => {
  it('is named with its reason before the dashboard is created', async () => {
    const user = userEvent.setup();
    await openDialog(user, [HOME], { tanks: 'disabled' });

    expect(screen.queryByTestId('dashboard-template-left-out')).not.toBeInTheDocument();
    await user.click(start('hydroponics'));

    const hint = screen.getByTestId('dashboard-template-left-out');
    expect(hint).toHaveTextContent(i18n.t('dashboard.widgets.tank_status.label'));
    expect(hint).toHaveTextContent(i18n.t('dashboard.gate.moduleHidden'));
    expect(hint.closest('[role="status"]')).not.toBeNull();

    await submit(user);
    await waitFor(() => expect(stored()).toHaveLength(2));
    const layout = stored()[1].views[0].layout!;
    expect(layout.widgets.map((w) => w.widget_key)).not.toContain('tank_status');
    // The rest closes the gap.
    expect(layout.placements.lg![0]).toMatchObject({ x: 0, y: 0 });
  });

  it('is not mentioned when a template is complete', async () => {
    const user = userEvent.setup();
    await openDialog(user);
    await user.click(start('balcony'));
    expect(screen.queryByTestId('dashboard-template-left-out')).not.toBeInTheDocument();
  });
});

describe('the name', () => {
  it('follows the choice until the user writes one', async () => {
    const user = userEvent.setup();
    await openDialog(user);
    const first = (nameField() as HTMLInputElement).value;

    await user.click(start('balcony'));
    await user.click(start('empty'));
    expect(nameField()).toHaveValue(first);

    await user.clear(nameField());
    await user.type(nameField(), 'Südseite');
    await user.click(start('greenhouse'));
    expect(nameField()).toHaveValue('Südseite');
  });

  it('is kept when the user writes it before choosing anything', async () => {
    const user = userEvent.setup();
    await openDialog(user);
    await user.clear(nameField());
    await user.type(nameField(), 'Südseite');
    await user.click(start('balcony'));
    expect(nameField()).toHaveValue('Südseite');
  });

  it('gets the next free number when a dashboard has it already', async () => {
    const user = userEvent.setup();
    const taken = ['Balkon', 'Balkon 2'].map((name, i) => dashboardWithViews(`d${i}`, name, { [`x${i}`]: null }));
    await openDialog(user, [HOME, ...taken]);
    await user.click(start('balcony'));
    expect(nameField()).toHaveValue('Balkon 3');
  });
});

describe('while it is not known which widgets there are', () => {
  const NO_AI = { widgets: [{ widget_key: 'daily_tip', available: false, unavailable_reason: 'dashboard.gate.aiOff' }] };
  const templateRadios = () => DASHBOARD_TEMPLATES.map(({ key }) => start(key));

  it('offers no template, says so, and names what is left out once it is known', async () => {
    let answer!: (catalog: typeof NO_AI) => void;
    getWidgetCatalog.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const user = userEvent.setup();
    await openDialog(user, [HOME], {}, false);

    for (const radio of templateRadios()) expect(radio).toBeDisabled();
    expect(start('empty')).toBeEnabled();
    expect(screen.getByText(i18n.t('dashboard.views.templates.loading')).closest('[role="status"]')).not.toBeNull();

    answer(NO_AI);
    await waitFor(() => expect(start('houseplants')).toBeEnabled());
    expect(screen.queryByText(i18n.t('dashboard.views.templates.loading'))).not.toBeInTheDocument();
    await user.click(start('houseplants'));
    expect(screen.getByTestId('dashboard-template-left-out')).toHaveTextContent(i18n.t('dashboard.gate.aiOff'));
  });

  it('lets the user try again after a failure and puts the focus on the first template', async () => {
    getWidgetCatalog.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(NO_AI);
    const user = userEvent.setup();
    await openDialog(user, [HOME], {}, false);

    const failure = await screen.findByTestId('dashboard-templates-load-error');
    expect(failure).toHaveTextContent(i18n.t('dashboard.views.templates.loadFailed'));
    for (const radio of templateRadios()) expect(radio).toBeDisabled();
    expect(await axe(screen.getByTestId('dashboard-name-dialog'))).toHaveNoViolations();

    await user.click(screen.getByTestId('dashboard-templates-load-error-retry'));
    await waitFor(() => expect(start(DASHBOARD_TEMPLATES[0].key)).toHaveFocus());
    expect(screen.queryByTestId('dashboard-templates-load-error')).not.toBeInTheDocument();
  });

  it('does not create a template chosen before', async () => {
    const user = userEvent.setup();
    const { store } = await openDialog(user);
    await user.click(start('houseplants'));

    getWidgetCatalog.mockReturnValue(new Promise(() => {}));
    act(() => void store.dispatch({ type: 'userPreferences/saveModuleVisibility/fulfilled', payload: {} }));

    const create = within(screen.getByTestId('dashboard-name-dialog')).getByTestId('form-submit-button');
    expect(create).toBeDisabled();
    await user.click(start('empty'));
    expect(create).toBeEnabled();
  });
});

it('says at the limit what it says for every other start', async () => {
  const user = userEvent.setup();
  await openDialog(user);
  // The tenth was created elsewhere meanwhile; the menu blocks what this page knows about.
  apiMock.changeDashboards.mockRejectedValueOnce(
    new ApiError(
      { error_id: 'e', error_code: 'DASHBOARD_LIMIT_REACHED', message: 'x', details: [], timestamp: '', path: '', method: 'POST' },
      422,
    ),
  );
  await user.click(start('balcony'));
  await submit(user);
  expect(await screen.findByText(i18n.t('errors.DASHBOARD_LIMIT_REACHED'))).toBeInTheDocument();
});

it('is chosen with the keyboard alone', async () => {
  const user = userEvent.setup();
  await openDialog(user);
  // The dialog begins in the name.
  await waitFor(() => expect(nameField()).toHaveFocus());
  await user.tab();
  expect(start('default')).toHaveFocus();
  await user.keyboard('{ArrowDown}{ArrowDown}{ArrowDown}');
  expect(start('balcony')).toBeChecked();
  await user.keyboard('{Enter}');
  await waitFor(() => expect(stored()[1]?.name).toBe('Balkon'));
});

it('has no accessibility findings, also with a hint shown', async () => {
  const user = userEvent.setup();
  await openDialog(user, [HOME], { tanks: 'disabled' });
  await user.click(start('hydroponics'));
  expect(await axe(screen.getByTestId('dashboard-name-dialog'))).toHaveNoViolations();
});

it('works below 600px', async () => {
  stubViewport({ width: 599 });
  const user = userEvent.setup();
  await openDialog(user);
  await user.click(start('houseplants'));
  await submit(user);
  await waitFor(() => expect(stored()).toHaveLength(2));
});

it('is not offered for a view', async () => {
  const user = userEvent.setup();
  await openDialog(user);
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByTestId('dashboard-name-dialog')).not.toBeInTheDocument());
  await user.click(await screen.findByTestId('dashboard-manage-view'));
  await user.click(await screen.findByTestId('dashboard-manage-view-create'));
  await screen.findByTestId('dashboard-start-empty');
  expect(screen.queryByTestId('dashboard-start-balcony')).not.toBeInTheDocument();
});
