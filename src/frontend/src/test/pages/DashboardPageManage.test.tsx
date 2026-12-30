import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import DashboardPage from '@/pages/DashboardPage';
import type { UserDashboard } from '@/api/types';
import { resolveDefaultLayout } from '@/config/dashboardWidgetCatalog';
import { changeLocalDashboards, readLocalDashboards, writeLocalDashboardView } from '@/lib/dashboardLayoutStorage';
import { LOCAL_DASHBOARDS_KEY } from '@/lib/localDashboards';
import { fetchDashboards, saveDashboardLayout } from '@/store/slices/dashboardsSlice';
import { switchTenant } from '@/store/slices/tenantSlice';
import {
  createStoreWithExpertise,
  createTestStore,
  dashboardsState,
  dashboardWithViews,
  renderWithProviders,
} from '@/test/helpers';

/**
 * REQ-045 §3.10 — managing dashboards and views from their menus (F-23). The light-mode storage stands in for the
 * server: both keep the same rules (`localDashboards.test.ts`).
 */

const apiMock = vi.hoisted(() => ({ listDashboards: vi.fn(), updateDashboardView: vi.fn(), changeDashboards: vi.fn() }));
vi.mock('@/api/endpoints/dashboards', async (original) => ({ ...(await original<object>()), ...apiMock }));

const stored = () => readLocalDashboards();
const names = () => stored().map((d) => d.name);
const viewsOf = (key: string) => stored().find((d) => d.key === key)?.views ?? [];

const garden = (slug: string) => ({ key: `t-${slug}`, slug, name: slug, role: 'lead', tenant_type: 'personal' });

function renderAt(route: string, items: UserDashboard[]) {
  localStorage.setItem(LOCAL_DASHBOARDS_KEY, JSON.stringify(items));
  apiMock.listDashboards.mockImplementation(async () => stored());
  apiMock.changeDashboards.mockImplementation(async (change) => changeLocalDashboards(change));
  apiMock.updateDashboardView.mockImplementation(async (...args: Parameters<typeof writeLocalDashboardView>) =>
    writeLocalDashboardView(...args),
  );
  const store = createTestStore({
    ...createStoreWithExpertise('beginner').getState(),
    dashboards: dashboardsState(items),
    tenants: { activeTenant: garden('a'), myTenants: [garden('a'), garden('b')], isLoading: false, error: null },
  });
  return renderWithProviders(<DashboardPage />, { store, route, path: '/dashboard/:dashboardKey?/:viewId?' });
}

const HOME = dashboardWithViews('dash-home', 'Zuhause', { v1: 'Alles', v2: 'Pflege' }, true);
const BALCONY = dashboardWithViews('dash-balcony', 'Balkon', { b1: null });

async function choose(user: ReturnType<typeof userEvent.setup>, scope: 'dashboard' | 'view', action: string) {
  await user.click(await screen.findByTestId(`dashboard-manage-${scope}`));
  await user.click(await screen.findByTestId(`dashboard-manage-${scope}-${action}`));
}

async function submitName(user: ReturnType<typeof userEvent.setup>, name: string, start?: 'empty' | 'default') {
  const dialog = await screen.findByTestId('dashboard-name-dialog');
  const field = within(dialog).getByRole('textbox');
  await user.clear(field);
  if (name) await user.type(field, name);
  if (start) await user.click(within(within(dialog).getByTestId(`dashboard-start-${start}`)).getByRole('radio'));
  await user.click(within(dialog).getByTestId('form-submit-button'));
}

const confirm = async (user: ReturnType<typeof userEvent.setup>) =>
  user.click(within(await screen.findByTestId('confirm-dialog')).getByTestId('confirm-dialog-confirm'));

const title = () => screen.getByTestId('page-title').textContent;

beforeEach(async () => {
  await i18n.changeLanguage('de');
  localStorage.clear();
  vi.clearAllMocks();
});

describe('creating', () => {
  it('a dashboard that starts empty is opened', async () => {
    const user = userEvent.setup();
    const { router } = renderAt('/dashboard', [HOME]);

    await choose(user, 'dashboard', 'create');
    await submitName(user, 'Gewächshaus', 'empty');

    await waitFor(() => expect(title()).toBe('Gewächshaus'));
    const created = stored()[1];
    expect(created.views).toHaveLength(1);
    expect(created.views[0].layout?.widgets).toEqual([]);
    expect(router.state.location.pathname).toBe(`/dashboard/${created.key}`);
    // The focus is on what is new, not on the menu of what was left.
    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveFocus());
  });

  it('a dashboard that starts with the default holds a copy of the own experience level', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME]);

    await choose(user, 'dashboard', 'create');
    await submitName(user, 'Balkon', 'default');

    await waitFor(() => expect(names()).toEqual(['Zuhause', 'Balkon']));
    // A copy, not "follows the level" (`null`): a later change of the level leaves it alone.
    expect(stored()[1].views[0].layout?.widgets.map((w) => w.widget_key)).toEqual(
      resolveDefaultLayout('beginner').widgets.map((w) => w.widget_key),
    );
  });

  it('a view is opened and its tab has the focus', async () => {
    const user = userEvent.setup();
    const { router } = renderAt('/dashboard', [HOME]);

    await choose(user, 'view', 'create');
    await submitName(user, 'Ernte', 'empty');

    await waitFor(() => expect(screen.getByRole('tab', { selected: true })).toHaveTextContent('Ernte'));
    expect(router.state.location.pathname).toBe(`/dashboard/dash-home/${viewsOf('dash-home')[2].view_id}`);
    await waitFor(() => expect(screen.getByRole('tab', { selected: true })).toHaveFocus());
  });

  it('takes no empty name', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME]);

    await choose(user, 'dashboard', 'create');
    await submitName(user, '');

    await waitFor(() => expect(screen.getByRole('textbox')).toBeInvalid());
    expect(apiMock.changeDashboards).not.toHaveBeenCalled();
  });

  it('keeps what was entered when it fails', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME]);
    apiMock.changeDashboards.mockRejectedValueOnce(new Error('offline'));

    await choose(user, 'dashboard', 'create');
    await submitName(user, 'Gewächshaus');

    expect(await screen.findByText(i18n.t('dashboard.settings.saveFailed'))).toBeInTheDocument();
    expect(screen.getByRole('textbox')).toHaveValue('Gewächshaus');
  });
});

describe('at the limit', () => {
  const views = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`v${i}`, `V${i}`]));
  const dashboards = [
    dashboardWithViews('d0', 'D0', views, true),
    ...Array.from({ length: 9 }, (_, i) => dashboardWithViews(`d${i + 1}`, `D${i + 1}`, { v: null })),
  ];

  it.each(['dashboard', 'view'] as const)('the %s menu says why nothing more can be created', async (scope) => {
    const user = userEvent.setup();
    renderAt('/dashboard', dashboards);

    await user.click(await screen.findByTestId(`dashboard-manage-${scope}`));

    for (const action of ['create', 'duplicate']) {
      const item = await screen.findByTestId(`dashboard-manage-${scope}-${action}`);
      expect(item).toHaveTextContent('10');
      expect(item).toHaveAttribute('aria-disabled', 'true');
      await user.click(item);
    }
    expect(screen.queryByTestId('dashboard-name-dialog')).not.toBeInTheDocument();
    expect(apiMock.changeDashboards).not.toHaveBeenCalled();
  });
});

describe('renaming, copying, ordering', () => {
  it('renames the dashboard, and only the shown view', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard/dash-home/v2', [HOME, BALCONY]);

    await choose(user, 'dashboard', 'rename');
    await submitName(user, 'Wohnung');
    await waitFor(() => expect(title()).toBe('Wohnung – Pflege'));
    await waitFor(() => expect(screen.queryByTestId('dashboard-name-dialog')).not.toBeInTheDocument());
    await choose(user, 'view', 'rename');
    await submitName(user, 'Gießen');

    await waitFor(() => expect(title()).toBe('Wohnung – Gießen'));
    expect(viewsOf('dash-home').map((v) => v.name)).toEqual(['Alles', 'Gießen']);
    expect(names()).toEqual(['Wohnung', 'Balkon']);
  });

  it('opens the copy of a dashboard, named after the original', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME]);

    await choose(user, 'dashboard', 'duplicate');

    await waitFor(() => expect(title()).toBe('Zuhause (Kopie) – Alles'));
    expect(stored()[1].is_default).toBe(false);
  });

  it('opens the copy of a view, with a name that is not too long', async () => {
    const user = userEvent.setup();
    const long = 'x'.repeat(60);
    renderAt('/dashboard', [dashboardWithViews('d', 'D', { v1: long }, true)]);

    await choose(user, 'view', 'duplicate');

    await waitFor(() => expect(screen.getAllByRole('tab')).toHaveLength(2));
    const copy = viewsOf('d')[1].name!;
    expect(copy).toMatch(/^x+ \(Kopie\)$/);
    expect(copy).toHaveLength(60);
  });

  it('moves a view and keeps showing it, also at an address that means "the first one"', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME]);

    await choose(user, 'view', 'back');

    await waitFor(() => expect(viewsOf('dash-home').map((v) => v.name)).toEqual(['Pflege', 'Alles']));
    expect(title()).toBe('Zuhause – Alles');
    // The menu it was done from still has the focus: "forward again" is one key away.
    expect(screen.getByTestId('dashboard-manage-view')).toHaveFocus();
  });

  it('a view without a name keeps the one it was shown with', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [dashboardWithViews('d', 'D', { v1: null, v2: 'Pflege' }, true)]);

    await choose(user, 'view', 'back');

    await waitFor(() => expect(viewsOf('d').map((v) => v.name)).toEqual(['Pflege', 'Ansicht 1']));
  });

  it('moves a dashboard, and offers no step beyond the ends', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME, BALCONY]);

    await user.click(await screen.findByTestId('dashboard-manage-dashboard'));
    expect(await screen.findByTestId('dashboard-manage-dashboard-forward')).toHaveClass('Mui-disabled');
    await user.click(screen.getByTestId('dashboard-manage-dashboard-back'));

    await waitFor(() => expect(names()).toEqual(['Balkon', 'Zuhause']));
  });

  it('makes another dashboard the default; the default itself does not offer it', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard/dash-balcony', [HOME, BALCONY]);

    await choose(user, 'dashboard', 'default');

    await waitFor(() => expect(stored().map((d) => d.is_default)).toEqual([false, true]));
    await user.click(await screen.findByTestId('dashboard-manage-dashboard'));
    await screen.findByTestId('dashboard-manage-dashboard-rename');
    expect(screen.queryByTestId('dashboard-manage-dashboard-default')).not.toBeInTheDocument();
  });
});

describe('resetting and deleting', () => {
  it('the last dashboard and the last view can only be reset', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [BALCONY]);

    for (const scope of ['dashboard', 'view']) {
      await user.click(await screen.findByTestId(`dashboard-manage-${scope}`));
      expect(await screen.findByTestId(`dashboard-manage-${scope}-reset`)).toBeInTheDocument();
      expect(screen.queryByTestId(`dashboard-manage-${scope}-delete`)).not.toBeInTheDocument();
      await user.keyboard('{Escape}');
      await waitFor(() => expect(screen.queryByRole('menu')).not.toBeInTheDocument());
    }
  });

  it('nothing happens on "Cancel", and the focus returns to the menu', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME, BALCONY]);

    await choose(user, 'dashboard', 'delete');
    await user.click(within(await screen.findByTestId('confirm-dialog')).getByTestId('confirm-dialog-cancel'));

    await waitFor(() => expect(screen.getByTestId('dashboard-manage-dashboard')).toHaveFocus());
    expect(apiMock.changeDashboards).not.toHaveBeenCalled();
  });

  it('deleting the default dashboard at its own address leads to the next one, without a 404 page', async () => {
    const user = userEvent.setup();
    const seen: string[] = [];
    const { router } = renderAt('/dashboard/dash-home/v2', [HOME, BALCONY]);
    const observer = new MutationObserver(() => {
      if (document.querySelector('[data-testid="not-found-page"]')) seen.push('404');
    });
    observer.observe(document.body, { childList: true, subtree: true });

    await choose(user, 'dashboard', 'delete');
    // It says what goes with it.
    expect(await screen.findByTestId('confirm-dialog')).toHaveTextContent('2 Ansichten');
    await confirm(user);

    await waitFor(() => expect(title()).toBe('Balkon'));
    expect(router.state.location.pathname).toBe('/dashboard');
    expect(stored().map((d) => [d.key, d.is_default])).toEqual([['dash-balcony', true]]);
    expect(seen).toEqual([]);
    observer.disconnect();
    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveFocus());

    // Opened again later, the old address is a dead end like any other.
    await act(() => router.navigate('/dashboard/dash-home/v2'));
    expect(await screen.findByTestId('not-found-page')).toBeInTheDocument();
  });

  it('deleting a view shows the first one of its dashboard', async () => {
    const user = userEvent.setup();
    const views = { v1: 'Alles', v2: 'Pflege', v3: 'Ernte' };
    renderAt('/dashboard/dash-home/v2', [dashboardWithViews('dash-home', 'Zuhause', views, true)]);

    await choose(user, 'view', 'delete');
    await confirm(user);

    await waitFor(() => expect(title()).toBe('Zuhause – Alles'));
    expect(viewsOf('dash-home').map((v) => v.name)).toEqual(['Alles', 'Ernte']);
    await waitFor(() => expect(screen.getByRole('tab', { selected: true })).toHaveFocus());
  });

  it('resetting a dashboard names the other views it deletes', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard/dash-home/v2', [HOME]);

    await choose(user, 'dashboard', 'reset');
    expect(await screen.findByTestId('confirm-dialog')).toHaveTextContent('eine weitere Ansicht');
    await confirm(user);

    await waitFor(() => expect(viewsOf('dash-home')).toHaveLength(1));
    expect(viewsOf('dash-home')[0].layout).toBeNull();
    expect(screen.queryByTestId('not-found-page')).not.toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('tab')).not.toBeInTheDocument());
  });

  it('resetting a view leaves the others alone', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard/dash-home/v2', [HOME]);

    await choose(user, 'view', 'reset');
    expect(await screen.findByTestId('confirm-dialog')).toHaveTextContent('nicht rückgängig');
    await confirm(user);

    await waitFor(() => expect(viewsOf('dash-home')[1].layout).toBeNull());
    expect(viewsOf('dash-home')[0].layout).not.toBeNull();
  });

  it('a dashboard deleted elsewhere meanwhile is told, and what is stored is shown', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME, BALCONY]);
    localStorage.setItem(LOCAL_DASHBOARDS_KEY, JSON.stringify([{ ...BALCONY, is_default: true }]));

    await choose(user, 'dashboard', 'delete');
    await confirm(user);

    await waitFor(() => expect(title()).toBe('Balkon'));
    expect(screen.getByText(i18n.t('errors.notFound'))).toBeInTheDocument();
  });

  it('a garden change while the change was waiting is named as such', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard', [HOME, BALCONY]);
    let answer: () => void = () => {};
    apiMock.updateDashboardView.mockReturnValue(new Promise((resolve) => (answer = () => resolve(HOME))));
    void store.dispatch(saveDashboardLayout({ layout: null, dashboardKey: 'dash-home', viewId: 'v1' }));

    await choose(user, 'dashboard', 'duplicate');
    act(() => void store.dispatch(switchTenant('b')));
    answer();

    expect(await screen.findByText(i18n.t('dashboard.settings.gardenChanged'))).toBeInTheDocument();
    expect(apiMock.changeDashboards).not.toHaveBeenCalled();
  });
});

it('nothing is managed while a view is being edited', async () => {
  const user = userEvent.setup();
  renderAt('/dashboard', [HOME, BALCONY]);

  await user.click(screen.getByTestId('dashboard-edit-toggle'));

  expect(await screen.findByTestId('dashboard-manage-dashboard')).toBeDisabled();
  expect(screen.getByTestId('dashboard-manage-view')).toBeDisabled();
});

it('says why nothing can be managed while editing', async () => {
  const user = userEvent.setup();
  renderAt('/dashboard', [HOME, BALCONY]);
  expect(screen.queryByText(i18n.t('dashboard.views.locked'))).not.toBeInTheDocument();

  await user.click(screen.getByTestId('dashboard-edit-toggle'));

  expect(await screen.findByText(i18n.t('dashboard.views.locked'))).toBeInTheDocument();
});

it('the steps are called after the direction the list runs in: the tabs across, the dashboards down', async () => {
  const user = userEvent.setup();
  renderAt('/dashboard', [HOME, BALCONY]);

  await user.click(await screen.findByTestId('dashboard-manage-view'));
  expect(await screen.findByTestId('dashboard-manage-view-forward')).toHaveTextContent('Nach links');
  expect(screen.getByTestId('dashboard-manage-view-back')).toHaveTextContent('Nach rechts');
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('menu')).not.toBeInTheDocument());

  await user.click(screen.getByTestId('dashboard-manage-dashboard'));
  expect(await screen.findByTestId('dashboard-manage-dashboard-forward')).toHaveTextContent('Nach oben');
  expect(screen.getByTestId('dashboard-manage-dashboard-back')).toHaveTextContent('Nach unten');
});

describe('a dialog belongs to what it was opened for', () => {
  const elsewhere = (items: UserDashboard[]) => localStorage.setItem(LOCAL_DASHBOARDS_KEY, JSON.stringify(items));
  const closed = async () => {
    await waitFor(() => expect(screen.queryByTestId('dashboard-name-dialog')).not.toBeInTheDocument());
    expect(screen.getByText(/anderswo geändert/)).toBeInTheDocument();
  };

  it('renaming a dashboard that was deleted elsewhere does not go on with the next one', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME, BALCONY]);
    elsewhere([{ ...BALCONY, is_default: true }]);

    await choose(user, 'dashboard', 'rename');
    await submitName(user, 'Gewächshaus');

    await closed();
    expect(title()).toBe('Balkon');
    expect(names()).toEqual(['Balkon']);
  });

  it('renaming a view that was deleted elsewhere does not go on with the next one', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard', [HOME]);
    elsewhere([{ ...HOME, views: [HOME.views[1]] }]);

    await choose(user, 'view', 'rename');
    await submitName(user, 'Ernte');

    await closed();
    expect(viewsOf('dash-home').map((v) => v.name)).toEqual(['Pflege']);
  });

  it('a new view is not created in another dashboard', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard', [HOME, BALCONY]);
    await choose(user, 'view', 'create');
    expect(await screen.findByTestId('dashboard-name-dialog')).toBeInTheDocument();

    act(() => {
      store.dispatch(fetchDashboards.pending('later'));
      store.dispatch(fetchDashboards.fulfilled([{ ...BALCONY, is_default: true }], 'later'));
    });

    await closed();
  });

  it('a question about deleting is not asked again about another one', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard', [HOME, BALCONY]);
    await choose(user, 'dashboard', 'delete');
    expect(await screen.findByTestId('confirm-dialog')).toHaveTextContent('Zuhause');

    act(() => {
      store.dispatch(fetchDashboards.pending('later'));
      store.dispatch(fetchDashboards.fulfilled([{ ...BALCONY, is_default: true }], 'later'));
    });

    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());
  });

  it('closes without a word about changes elsewhere when the user went back', async () => {
    const user = userEvent.setup();
    const { router } = renderAt('/dashboard/dash-home', [HOME, BALCONY]);
    await act(() => router.navigate('/dashboard/dash-balcony'));
    await choose(user, 'dashboard', 'rename');
    expect(await screen.findByTestId('dashboard-name-dialog')).toBeInTheDocument();

    await act(() => router.navigate(-1));

    await waitFor(() => expect(screen.queryByTestId('dashboard-name-dialog')).not.toBeInTheDocument());
    expect(title()).toContain('Zuhause');
    expect(screen.queryByText(/anderswo geändert/)).not.toBeInTheDocument();
  });

  it('a new dashboard belongs to none: its dialog stays', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard', [HOME, BALCONY]);
    await choose(user, 'dashboard', 'create');
    expect(await screen.findByTestId('dashboard-name-dialog')).toBeInTheDocument();

    act(() => {
      store.dispatch(fetchDashboards.pending('later'));
      store.dispatch(fetchDashboards.fulfilled([{ ...BALCONY, is_default: true }], 'later'));
    });

    await waitFor(() => expect(title()).toBe('Balkon'));
    expect(screen.getByTestId('dashboard-name-dialog')).toBeInTheDocument();
  });
});

describe('after the user is done with it', () => {
  it('a dashboard that was reset, and later deleted elsewhere, is not found', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard/dash-home', [HOME, BALCONY]);
    await choose(user, 'dashboard', 'reset');
    await confirm(user);
    await waitFor(() => expect(viewsOf('dash-home')).toHaveLength(1));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());

    act(() => {
      store.dispatch(fetchDashboards.pending('later'));
      store.dispatch(fetchDashboards.fulfilled([{ ...BALCONY, is_default: true }], 'later'));
    });

    expect(await screen.findByTestId('not-found-page')).toBeInTheDocument();
  });

  it('the garden changed next does not load under the name of the deleted dashboard', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard', [HOME, BALCONY]);
    await choose(user, 'dashboard', 'delete');
    await confirm(user);
    await waitFor(() => expect(title()).toBe('Balkon'));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());
    apiMock.listDashboards.mockReturnValue(new Promise(() => {}));

    act(() => void store.dispatch(switchTenant('b')));

    await screen.findByTestId('dashboard-layout-loading');
    expect(title()).toBe(i18n.t('pages.dashboard.title'));
    expect(screen.queryByTestId('dashboard-manage-dashboard')).not.toBeInTheDocument();
  });

  /** Holds the answer to the next change back until the returned function is called. */
  function holdChange() {
    let answer: () => void = () => {};
    apiMock.changeDashboards.mockImplementationOnce(
      (change) => new Promise((resolve) => (answer = () => resolve(changeLocalDashboards(change)))),
    );
    return () => act(async () => answer());
  }

  it('staying for unsaved changes when a copy is ready does not hide a later deletion', async () => {
    const user = userEvent.setup();
    const { store } = renderAt('/dashboard/dash-home', [HOME, BALCONY]);
    const answer = holdChange();
    await choose(user, 'dashboard', 'duplicate');
    await user.click(screen.getByTestId('dashboard-manage-link'));
    await user.click(await screen.findByTestId('widget-catalog-add-quick_actions'));
    await user.click(screen.getByTestId('widget-catalog-close'));
    await answer();
    await user.click(await screen.findByTestId('confirm-dialog-cancel'));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());
    await user.click(screen.getByTestId('dashboard-edit-cancel'));

    act(() => {
      store.dispatch(fetchDashboards.pending('later'));
      store.dispatch(fetchDashboards.fulfilled([{ ...BALCONY, is_default: true }], 'later'));
    });

    expect(await screen.findByTestId('not-found-page')).toBeInTheDocument();
  });

  it('no edit starts on a dashboard that is being deleted', async () => {
    const user = userEvent.setup();
    renderAt('/dashboard/dash-home', [HOME, BALCONY]);
    const answer = holdChange();
    await choose(user, 'dashboard', 'delete');
    await confirm(user);

    expect(screen.getByTestId('dashboard-edit-toggle')).toBeDisabled();

    await answer();
    await waitFor(() => expect(title()).toBe('Balkon'));
    await waitFor(() => expect(screen.getByTestId('dashboard-edit-toggle')).toBeEnabled());
  });
});
