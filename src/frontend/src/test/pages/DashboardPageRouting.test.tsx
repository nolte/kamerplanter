import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import DashboardPage from '@/pages/DashboardPage';
import type { DashboardLayout } from '@/api/types';
import { lastDashboardView } from '@/lib/lastDashboardView';
import { fetchDashboards } from '@/store/slices/dashboardsSlice';
import { switchTenant } from '@/store/slices/tenantSlice';
import { createTestStore, dashboardsState, dashboardWithViews, renderWithProviders } from '@/test/helpers';

/**
 * REQ-045 §3.10 — every dashboard and view has its own address (F-23).
 */

const apiMock = vi.hoisted(() => ({ listDashboards: vi.fn(), updateDashboardView: vi.fn(), changeDashboards: vi.fn() }));
vi.mock('@/api/endpoints/dashboards', async (original) => ({ ...(await original<object>()), ...apiMock }));

vi.mock('@/components/dashboard/DashboardEditGrid', () => ({
  default: ({ layout, onChange }: { layout: DashboardLayout; onChange: (p: unknown[]) => void }) => (
    <button
      data-testid="grid-drag"
      onClick={() => onChange((layout.placements.lg ?? []).map((p) => ({ ...p, x: p.x + 1 })))}
    >
      drag
    </button>
  ),
}));

const LAYOUT: DashboardLayout = {
  schema_version: 2,
  widgets: [{ instance_id: 'w-1', widget_key: 'quick_actions', config: {} }],
  placements: { lg: [{ instance_id: 'w-1', x: 0, y: 0, w: 4, h: 4 }] },
};

const HOME = dashboardWithViews('dash-home', 'Zuhause', { v1: 'Alles', v2: 'Pflege' });
const BALCONY = dashboardWithViews('dash-balcony', 'Balkon', { b1: null, b2: 'Kräuter' }, true);
BALCONY.views[1].layout = LAYOUT;

const garden = (slug: string) => ({ key: `t-${slug}`, slug, name: slug, role: 'lead', tenant_type: 'personal' });

function renderAt(route: string, items = [HOME, BALCONY]) {
  const store = createTestStore({
    dashboards: dashboardsState(items),
    tenants: { activeTenant: garden('a'), myTenants: [garden('a'), garden('b')], isLoading: false, error: null },
  });
  return renderWithProviders(<DashboardPage />, {
    store,
    route,
    path: '/dashboard/:dashboardKey?/:viewId?',
  });
}

const title = () => screen.getByTestId('page-title').textContent;
const selectedTab = () => screen.getByRole('tab', { selected: true }).textContent;

beforeEach(async () => {
  await i18n.changeLanguage('de');
  localStorage.clear();
  apiMock.listDashboards.mockReset().mockResolvedValue([HOME, BALCONY]);
});
afterEach(() => vi.restoreAllMocks());

describe('the view an address shows', () => {
  it.each([
    ['/dashboard', 'Balkon', 'Ansicht 1'],
    ['/dashboard/dash-home', 'Zuhause', 'Alles'],
    ['/dashboard/dash-home/v2', 'Zuhause', 'Pflege'],
    ['/dashboard/dash-balcony/b2', 'Balkon', 'Kräuter'],
  ])('%s', async (address, dashboard, view) => {
    const { router } = renderAt(address);

    expect(selectedTab()).toBe(view);
    expect(screen.getByRole('combobox', { name: 'Dashboard' })).toHaveTextContent(dashboard);
    // A screen reader and the browser's history hear and show which view it is.
    expect(title()).toBe(`${dashboard} – ${view}`);
    expect(document.title).toContain(view);
    // `/dashboard` is where the app starts; it stays.
    expect(router.state.location.pathname).toBe(address);
  });

  it('names a single dashboard without offering a choice, and shows no tabs for a single view', () => {
    renderAt('/dashboard', [dashboardWithViews('d', null, { v: null }, true)]);

    expect(title()).toBe('Mein Dashboard');
    expect(screen.queryByRole('combobox', { name: 'Dashboard' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab')).not.toBeInTheDocument();
  });
});

describe('changing the view', () => {
  it('each tab is a link to its view, and the page stays mounted', async () => {
    const user = userEvent.setup();
    const { router } = renderAt('/dashboard');
    const page = screen.getByTestId('dashboard-page');
    const tab = screen.getByRole('tab', { name: 'Kräuter' });
    expect(tab).toHaveAttribute('href', '/dashboard/dash-balcony/b2');

    await user.click(tab);

    expect(router.state.location.pathname).toBe('/dashboard/dash-balcony/b2');
    expect(selectedTab()).toBe('Kräuter');
    expect(screen.getByTestId('dashboard-page')).toBe(page);
  });

  it('works with the keyboard alone, with Enter and with the space bar', async () => {
    const user = userEvent.setup();
    const { router } = renderAt('/dashboard/dash-home/v1');
    screen.getByRole('tab', { name: 'Alles' }).focus();

    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('tab', { name: 'Pflege' })).toHaveFocus();
    await user.keyboard(' ');
    expect(router.state.location.pathname).toBe('/dashboard/dash-home/v2');
    await user.keyboard('{ArrowLeft}{Enter}');
    expect(router.state.location.pathname).toBe('/dashboard/dash-home/v1');
  });

  it('choosing another dashboard opens its first view', async () => {
    const user = userEvent.setup();
    const { router } = renderAt('/dashboard');

    await user.click(screen.getByRole('combobox', { name: 'Dashboard' }));
    await user.click(await screen.findByRole('option', { name: 'Zuhause' }));

    expect(router.state.location.pathname).toBe('/dashboard/dash-home');
    expect(title()).toBe('Zuhause – Alles');
  });

  it('asks about unsaved changes first, and drops them without blaming a garden change', async () => {
    const user = userEvent.setup();
    const { router } = renderAt('/dashboard/dash-balcony/b2');
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));

    await user.click(screen.getByRole('tab', { name: 'Ansicht 1' }));
    const dialog = await screen.findByTestId('confirm-dialog');
    expect(router.state.location.pathname).toBe('/dashboard/dash-balcony/b2');
    await user.click(within(dialog).getByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(selectedTab()).toBe('Ansicht 1'));
    expect(screen.queryByTestId('dashboard-edit-save')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-ended')).not.toBeInTheDocument();
  });
});

it('remembers per garden which view was opened last, for the settings', async () => {
  const user = userEvent.setup();
  renderAt('/dashboard');
  expect(lastDashboardView('a')).toEqual({ dashboardKey: 'dash-balcony', viewId: 'b1' });

  await user.click(screen.getByRole('tab', { name: 'Kräuter' }));

  expect(lastDashboardView('a')).toEqual({ dashboardKey: 'dash-balcony', viewId: 'b2' });
  expect(lastDashboardView('b')).toBeUndefined();
});

describe('an address that leads nowhere', () => {
  it.each(['/dashboard/gone', '/dashboard/dash-home/gone', '/dashboard/dash-home/b1'])(
    '%s shows the 404 page with a way to the default dashboard',
    async (address) => {
      const user = userEvent.setup();
      const { router } = renderAt(address);

      expect(await screen.findByTestId('not-found-page')).toHaveTextContent('anderen Garten');
      expect(screen.queryByTestId('dashboard-page')).not.toBeInTheDocument();

      await user.click(screen.getByTestId('error-go-home'));
      expect(router.state.location.pathname).toBe('/dashboard');
      expect(selectedTab()).toBe('Ansicht 1');
    },
  );

  it('a view deleted on another device meanwhile', async () => {
    const { store } = renderAt('/dashboard/dash-home/v2');

    act(() => {
      store.dispatch(fetchDashboards.pending('later'));
      store.dispatch(fetchDashboards.fulfilled([{ ...HOME, views: [HOME.views[0]] }, BALCONY], 'later'));
    });

    expect(await screen.findByTestId('not-found-page')).toBeInTheDocument();
  });

  it('is not claimed while the dashboards are loading, nor when they cannot be loaded', async () => {
    let fail: (reason: Error) => void = () => {};
    apiMock.listDashboards.mockReturnValue(new Promise((_, reject) => (fail = reject)));
    renderWithProviders(<DashboardPage />, {
      store: createTestStore(),
      route: '/dashboard/dash-home/v1',
      path: '/dashboard/:dashboardKey?/:viewId?',
    });

    expect(screen.getByTestId('dashboard-layout-loading')).toBeInTheDocument();
    expect(screen.queryByTestId('not-found-page')).not.toBeInTheDocument();

    act(() => fail(new Error('offline')));
    expect(await screen.findByTestId('error-display')).toBeInTheDocument();
    expect(screen.queryByTestId('not-found-page')).not.toBeInTheDocument();
  });

  it('keeps the working copy of a view that was deleted elsewhere until the user lets go of it', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard/dash-balcony/b2');
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));

    act(() => {
      store.dispatch(fetchDashboards.pending('later'));
      store.dispatch(fetchDashboards.fulfilled([HOME, { ...BALCONY, views: [BALCONY.views[0]] }], 'later'));
    });

    expect(await screen.findByTestId('dashboard-edit-gone')).toBeInTheDocument();
    expect(screen.getByTestId('grid-drag')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeDisabled();
    await user.click(screen.getByTestId('dashboard-edit-cancel'));
    expect(await screen.findByTestId('not-found-page')).toBeInTheDocument();
    // What the user pressed is gone with the page it was on (UI-NFR-002).
    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveFocus());
  });
});

describe('a garden change on the address of a view', () => {
  const OTHER = dashboardWithViews('dash-other', 'Anderer', { o1: null }, true);

  it('leads to the default dashboard of the other garden', async () => {
    const { store, router } = renderAt('/dashboard/dash-home/v2');
    apiMock.listDashboards.mockResolvedValue([OTHER]);

    act(() => void store.dispatch(switchTenant('b')));

    await waitFor(() => expect(title()).toBe('Anderer'));
    expect(router.state.location.pathname).toBe('/dashboard');
  });

  it('does not ask about unsaved changes, and says afterwards that they are gone', async () => {
    const user = userEvent.setup();
    const { store, router } = renderAt('/dashboard/dash-balcony/b2');
    apiMock.listDashboards.mockResolvedValue([OTHER]);
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));

    act(() => void store.dispatch(switchTenant('b')));

    const notice = await screen.findByTestId('dashboard-edit-ended');
    expect(notice).toHaveTextContent('Garten hat gewechselt');
    expect(router.state.location.pathname).toBe('/dashboard');
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();

    // Closing it must not drop the keyboard user to the top of the document.
    await user.click(within(notice).getByRole('button'));
    expect(screen.getByRole('heading', { level: 1 })).toHaveFocus();
  });
});
