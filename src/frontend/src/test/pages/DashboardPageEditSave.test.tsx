import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { ApiError } from '@/api/errors';
import type { DashboardLayout, DashboardWidgetInstance, UserDashboard, WidgetPlacement } from '@/api/types';
import { restoreViewport, stubViewport } from '@/test/viewport';

/**
 * REQ-045 §3.8 / UI-NFR-008 R-009 / #3371 — "Save" ends the edit session only
 * once the layout is stored.
 *
 * The write goes the production way: `saveEdit` → `useDashboardLayout().save` →
 * the `saveDashboardLayout` thunk → `updateDashboardView`. Only that last call,
 * the HTTP request, is replaced. The edit grid is stubbed as in
 * DashboardPageEditViewport.test.tsx: react-grid-layout needs a measured DOM.
 */

vi.mock('@/config/mode', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/config/mode')>()),
  isLightMode: false,
}));

const apiMock = vi.hoisted(() => ({ updateDashboardView: vi.fn(), listDashboards: vi.fn() }));
vi.mock('@/api/endpoints/dashboards', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/endpoints/dashboards')>()),
  updateDashboardView: apiMock.updateDashboardView,
  listDashboards: apiMock.listDashboards,
}));

interface EditGridStub {
  layout: DashboardLayout;
  onChange: (placements: WidgetPlacement[]) => void;
  widgetProps: (instance: DashboardWidgetInstance) => {
    unavailableReasonKey?: string | null;
    onGrow: () => void;
    onShrink: () => void;
  };
}

vi.mock('@/components/dashboard/DashboardEditGrid', () => ({
  default: ({ layout, widgetProps, onChange }: EditGridStub) => (
    <div data-testid="edit-grid-stub">
      <button
        data-testid="grid-drag"
        onClick={() => onChange((layout.placements.lg ?? []).map((p, i) => (i === 0 ? { ...p, x: p.x + 1 } : p)))}
      >
        drag
      </button>
      {layout.widgets.map((w) => {
        const p = widgetProps(w);
        return (
          <div key={w.instance_id}>
            {p.unavailableReasonKey && (
              <span data-testid={`unavailable-${w.widget_key}`}>{p.unavailableReasonKey}</span>
            )}
            <button data-testid={`grow-${w.widget_key}`} onClick={p.onGrow}>
              grow
            </button>
            <button data-testid={`shrink-${w.widget_key}`} onClick={p.onShrink}>
              shrink
            </button>
          </div>
        );
      })}
    </div>
  ),
}));

import DashboardPage from '@/pages/DashboardPage';
import { clearActiveTenant, loadMyTenants, switchTenant } from '@/store/slices/tenantSlice';
import { renderWithProviders, createTestStore, loadedDashboards, shownDashboardLayout, userDashboard, type TestStore } from '@/test/helpers';

// `weather_forecast` sits at its maximum size (8 x 6), `quick_actions` at its minimum (4 x 2).
const LAYOUT: DashboardLayout = {
  schema_version: 2,
  widgets: [
    { instance_id: 'w-qa', widget_key: 'quick_actions', config: {} },
    { instance_id: 'w-wf', widget_key: 'weather_forecast', config: { location: 'Berlin' } },
  ],
  placements: {
    lg: [
      { instance_id: 'w-qa', x: 0, y: 0, w: 4, h: 2 },
      { instance_id: 'w-wf', x: 4, y: 0, w: 8, h: 6 },
    ],
  },
};

function storeWithLayout(layout: DashboardLayout) {
  return createTestStore({
    userPreferences: {
      preferences: {
        key: 'pref-1',
        user_key: 'user-1',
        experience_level: 'beginner',
        onboarding_completed: true,
        locale: 'de',
        theme: 'light',
        watering_can_liters: 5,
        smart_home_enabled: false,
        module_visibility: {},
      },
      dashboards: loadedDashboards(layout),
      loading: false,
      error: null,
    },
  });
}

async function openDirtySession() {
  const user = userEvent.setup();
  stubViewport({ width: 1024 });
  const store = storeWithLayout(LAYOUT);
  const { router } = renderWithProviders(<DashboardPage />, { store });
  await user.click(await screen.findByTestId('dashboard-edit-toggle'));
  await user.click(await screen.findByTestId('grid-drag'));
  const storedLayout = () => shownDashboardLayout(store);
  return { user, router, storedLayout };
}

const revisionConflict = () =>
  new ApiError(
    {
      error_id: 'err_1',
      error_code: 'DASHBOARD_REVISION_CONFLICT',
      message: 'changed elsewhere',
      details: [],
      timestamp: '',
      path: '',
      method: 'PATCH',
    },
    409,
  );

/** A request whose answer the test gives later. */
function pendingRequest() {
  let answer: (layout: DashboardLayout) => void = () => {};
  const promise = new Promise<UserDashboard>((resolve) => {
    answer = (layout) => resolve(userDashboard(layout, 2));
  });
  return { promise, answer };
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
  apiMock.updateDashboardView.mockReset();
});

afterEach(() => {
  restoreViewport();
});

describe('DashboardPage — a failed layout save (#3371)', () => {
  it('keeps the session open, says so, keeps the guard armed and the stored layout as it was', async () => {
    apiMock.updateDashboardView.mockRejectedValue(new Error('Network Error'));
    const { user, router, storedLayout } = await openDirtySession();

    await user.click(screen.getByTestId('dashboard-edit-save'));

    expect(await screen.findByTestId('dashboard-edit-save-failed')).toHaveTextContent(
      i18n.t('dashboard.edit.saveFailed'),
    );
    expect(apiMock.updateDashboardView).toHaveBeenCalledTimes(1);
    // The session and its working copy are still there.
    expect(screen.getByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeEnabled();
    expect(screen.queryByTestId('dashboard-edit-toggle')).not.toBeInTheDocument();
    // The optimistic store value is rolled back to what the server holds.
    expect(storedLayout()).toEqual(LAYOUT);

    // Still unsaved: leaving asks first (UI-NFR-008 R-007).
    await user.click(screen.getByTestId('dashboard-manage-link'));
    expect(await screen.findByTestId('confirm-dialog')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/');
    await user.click(screen.getByTestId('confirm-dialog-cancel'));
    expect(screen.getByTestId('edit-grid-stub')).toBeInTheDocument();
  });

  it('hands the focus back to "Save" when the browser dropped it while disabled', async () => {
    let fail: (error: Error) => void = () => {};
    apiMock.updateDashboardView.mockReturnValue(
      new Promise((_resolve, reject) => {
        fail = reject;
      }),
    );
    const { user } = await openDirtySession();
    await user.click(screen.getByTestId('dashboard-edit-save'));
    // jsdom keeps the focus on a disabled button, a browser moves it to <body>.
    const elsewhere = document.body.appendChild(document.createElement('input'));
    elsewhere.focus();
    elsewhere.remove();
    expect(document.body).toHaveFocus();

    fail(new Error('Network Error'));

    await waitFor(() => expect(screen.getByTestId('dashboard-edit-save')).toHaveFocus());
  });

  it('saves the same working copy on a second attempt and ends the session then', async () => {
    apiMock.updateDashboardView.mockRejectedValueOnce(new Error('Network Error'));
    apiMock.updateDashboardView.mockImplementation(
      async (_key: string, _view: string, layout: DashboardLayout, base: number) => userDashboard(layout, base + 1),
    );
    const { user, storedLayout } = await openDirtySession();

    await user.click(screen.getByTestId('dashboard-edit-save'));
    await screen.findByTestId('dashboard-edit-save-failed');
    await user.click(screen.getByTestId('dashboard-edit-save'));

    expect(await screen.findByTestId('dashboard-edit-toggle')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-save-failed')).not.toBeInTheDocument();
    expect(apiMock.updateDashboardView).toHaveBeenCalledTimes(2);
    expect(apiMock.updateDashboardView.mock.calls[1]).toEqual(apiMock.updateDashboardView.mock.calls[0]);
    expect(storedLayout()?.placements.lg?.[0]).toMatchObject({ instance_id: 'w-qa', x: 1 });
  });

  it('drops the message together with the session on "Cancel"', async () => {
    apiMock.updateDashboardView.mockRejectedValue(new Error('Network Error'));
    const { user } = await openDirtySession();
    await user.click(screen.getByTestId('dashboard-edit-save'));
    await screen.findByTestId('dashboard-edit-save-failed');

    await user.click(screen.getByTestId('dashboard-edit-cancel'));

    expect(screen.queryByTestId('dashboard-edit-save-failed')).not.toBeInTheDocument();
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    expect(await screen.findByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-save-failed')).not.toBeInTheDocument();
  });
});

describe('DashboardPage — a layout save in flight (#3371)', () => {
  it('keeps the session until the answer is in and takes no second "Save"', async () => {
    const request = pendingRequest();
    apiMock.updateDashboardView.mockReturnValue(request.promise);
    const { user } = await openDirtySession();

    await user.click(screen.getByTestId('dashboard-edit-save'));

    // Not stored yet: the session is still open, and neither button takes a click.
    expect(screen.getByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeDisabled();
    expect(screen.getByTestId('dashboard-edit-cancel')).toBeDisabled();
    // A raw click: `user.click` refuses a button that takes no pointer events.
    fireEvent.click(screen.getByTestId('dashboard-edit-save'));
    expect(apiMock.updateDashboardView).toHaveBeenCalledTimes(1);

    request.answer(LAYOUT);

    expect(await screen.findByTestId('dashboard-edit-toggle')).toBeInTheDocument();
    expect(screen.queryByTestId('edit-grid-stub')).not.toBeInTheDocument();
  });

  it('takes no further change: the copy being written is the one the session ends with', async () => {
    const request = pendingRequest();
    apiMock.updateDashboardView.mockReturnValue(request.promise);
    const { user, router } = await openDirtySession();
    const sent = () => apiMock.updateDashboardView.mock.calls[0][2] as DashboardLayout;

    await user.click(screen.getByTestId('dashboard-edit-save'));

    // The edit surface is out of reach while the write is in flight ...
    expect(screen.getByTestId('dashboard-edit-surface')).toHaveAttribute('inert');
    // ... and a change that gets through anyway (jsdom does not act on `inert`)
    // is not taken: it would be dropped with the session, unasked.
    fireEvent.click(screen.getByTestId('shrink-weather_forecast'));
    fireEvent.click(screen.getByTestId('grid-drag'));
    // Nothing is announced as done that the session will not keep.
    const shrank = i18n.t('dashboard.edit.shrank', { widget: i18n.t('dashboard.widgets.weather_forecast.label') });
    expect(screen.queryByText(shrank)).not.toBeInTheDocument();

    request.answer(sent());
    expect(await screen.findByTestId('dashboard-edit-toggle')).toBeInTheDocument();

    // What the next session starts from is what was written, nothing more.
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    await screen.findByTestId('edit-grid-stub');
    await user.click(screen.getByTestId('dashboard-manage-link'));
    await waitFor(() => expect(router.state.location.hash).toBe('#dashboard'));
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
    expect(sent().placements.lg).toEqual([
      { instance_id: 'w-qa', x: 1, y: 0, w: 4, h: 2 },
      { instance_id: 'w-wf', x: 4, y: 0, w: 8, h: 6 },
    ]);
  });
});

describe('DashboardPage — an action that changes nothing is no unsaved change (#3371)', () => {
  const SETTINGS_HASH = '#dashboard';

  it.each([
    ['"Larger" at the maximum size', 'grow-weather_forecast'],
    ['"Smaller" at the minimum size', 'shrink-quick_actions'],
  ])('%s does not make leaving ask', async (_name, control) => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const { router } = renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId(control));

    await user.click(screen.getByTestId('dashboard-manage-link'));

    await waitFor(() => expect(router.state.location.hash).toBe(SETTINGS_HASH));
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
  });

  it('a real size change still does', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const { router } = renderWithProviders(<DashboardPage />, { store: storeWithLayout(LAYOUT) });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('shrink-weather_forecast'));

    await user.click(screen.getByTestId('dashboard-manage-link'));

    expect(await screen.findByTestId('confirm-dialog')).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/');
  });

});

describe('DashboardPage — changed on another device meanwhile (REQ-045 §3.2)', () => {
  const ELSEWHERE: DashboardLayout = { ...LAYOUT, widgets: [LAYOUT.widgets[1]] };

  beforeEach(() => {
    apiMock.updateDashboardView.mockRejectedValueOnce(revisionConflict());
    apiMock.listDashboards.mockResolvedValue([userDashboard(ELSEWHERE, 7)]);
  });

  it('says so, keeps the working copy and replaces the other version only on "save anyway"', async () => {
    const { user, storedLayout } = await openDirtySession();
    apiMock.updateDashboardView.mockImplementation(
      async (_key: string, _view: string, layout: DashboardLayout, base: number) => userDashboard(layout, base + 1),
    );

    await user.click(screen.getByTestId('dashboard-edit-save'));

    expect(await screen.findByTestId('dashboard-edit-save-conflict')).toBeInTheDocument();
    expect(screen.getByTestId('edit-grid-stub')).toBeInTheDocument();
    expect(storedLayout()).toEqual(ELSEWHERE);
    const again = screen.getByTestId('dashboard-edit-save');
    expect(again).toHaveTextContent(i18n.t('dashboard.edit.saveAnyway'));

    await user.click(again);

    expect(await screen.findByTestId('dashboard-edit-toggle')).toBeInTheDocument();
    expect(apiMock.updateDashboardView.mock.calls.map((call) => call[3])).toEqual([1, 7]);
    expect(storedLayout()?.placements.lg?.[0]).toMatchObject({ instance_id: 'w-qa', x: 1 });
  });

  it('shows the other version on "Cancel"', async () => {
    const { user, storedLayout } = await openDirtySession();
    await user.click(screen.getByTestId('dashboard-edit-save'));
    await screen.findByTestId('dashboard-edit-save-conflict');

    await user.click(screen.getByTestId('dashboard-edit-cancel'));

    expect(storedLayout()).toEqual(ELSEWHERE);
    expect(await screen.findByTestId('widget-frame-weather_forecast')).toBeInTheDocument();
    expect(screen.queryByTestId('widget-frame-quick_actions')).not.toBeInTheDocument();
    expect(apiMock.updateDashboardView).toHaveBeenCalledTimes(1);
  });
});

describe('DashboardPage — loading the dashboards', () => {
  it('offers a retry when they cannot be loaded, and no editing until they are there', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    apiMock.listDashboards.mockReset();
    apiMock.listDashboards.mockRejectedValueOnce(new Error('Network Error'));
    apiMock.listDashboards.mockResolvedValue([userDashboard(LAYOUT)]);
    renderWithProviders(<DashboardPage />, { store: createTestStore() });

    expect(await screen.findByText(i18n.t('dashboard.loadFailed'))).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-toggle')).toBeDisabled();

    await user.click(screen.getByRole('button', { name: i18n.t('common.retry') }));

    expect(await screen.findByTestId('widget-frame-quick_actions')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-toggle')).toBeEnabled();
  });
});

describe('DashboardPage — widgets that are not available (REQ-045 §3.6)', () => {
  it('leaves them out in read mode, offers them for removal in edit mode and keeps them on a save', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const unknown = { instance_id: 'w-x', widget_key: 'experimental_x', config: { any: 1 } };
    const store = storeWithLayout({ ...LAYOUT, widgets: [...LAYOUT.widgets, unknown] });
    apiMock.updateDashboardView.mockImplementation(
      async (_key: string, _view: string, layout: DashboardLayout, base: number) => userDashboard(layout, base + 1),
    );
    renderWithProviders(<DashboardPage />, { store });

    expect(await screen.findByTestId('widget-frame-quick_actions')).toBeInTheDocument();
    expect(screen.queryByTestId('widget-frame-experimental_x')).not.toBeInTheDocument();

    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    expect(await screen.findByTestId('unavailable-experimental_x')).toHaveTextContent('dashboard.gate.unknownWidget');
    await user.click(screen.getByTestId('grid-drag'));
    await user.click(screen.getByTestId('dashboard-edit-save'));

    await screen.findByTestId('dashboard-edit-toggle');
    expect(shownDashboardLayout(store)?.widgets).toContainEqual(unknown);
  });

  it('a dashboard of nothing but unavailable widgets is empty to read and editable to clean up', async () => {
    const user = userEvent.setup();
    stubViewport({ width: 1024 });
    const store = storeWithLayout({
      schema_version: 2,
      widgets: [{ instance_id: 'w-x', widget_key: 'experimental_x', config: {} }],
      placements: { lg: [{ instance_id: 'w-x', x: 0, y: 0, w: 4, h: 4 }] },
    });
    renderWithProviders(<DashboardPage />, { store });

    expect(await screen.findByTestId('dashboard-empty-state')).toBeInTheDocument();
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    expect(await screen.findByTestId('unavailable-experimental_x')).toBeInTheDocument();
  });
});

describe('DashboardPage — the garden changes under an open edit session (REQ-045 §3.8)', () => {
  const garden = (slug: string) => ({ key: slug, slug, name: slug, role: 'lead', admin_scopes: [] });
  const B_LAYOUT: DashboardLayout = { ...LAYOUT, widgets: [LAYOUT.widgets[0]] };

  function storeInGardenA() {
    return createTestStore({
      userPreferences: { preferences: null, loading: false, error: null, dashboards: loadedDashboards(LAYOUT) },
      tenants: { myTenants: [garden('a'), garden('b')], activeTenant: garden('a'), isLoading: false, error: null },
    });
  }

  beforeEach(() => {
    stubViewport({ width: 1024 });
    apiMock.listDashboards.mockReset();
    apiMock.listDashboards.mockResolvedValue([{ ...userDashboard(B_LAYOUT, 4), key: 'dash-b' }]);
    apiMock.updateDashboardView.mockImplementation(
      async (key: string, _view: string, layout: DashboardLayout, base: number) => ({
        ...userDashboard(layout, base + 1),
        key,
      }),
    );
  });

  it.each([
    ['the switcher', (store: TestStore) => void store.dispatch(switchTenant('b'))],
    [
      'the recovery from a refused garden',
      (store: TestStore) => {
        store.dispatch(clearActiveTenant());
        store.dispatch(loadMyTenants.fulfilled([garden('b')] as never, 'r1'));
      },
    ],
  ])('%s ends the session, says so and writes nothing into the other garden', async (_, change) => {
    const user = userEvent.setup();
    const store = storeInGardenA();
    renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));

    act(() => change(store));

    expect(await screen.findByTestId('dashboard-edit-ended')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-save')).not.toBeInTheDocument();
    expect(apiMock.updateDashboardView).not.toHaveBeenCalled();
    expect(shownDashboardLayout(store)).toEqual(B_LAYOUT);

    // The next session is one on the garden shown.
    await user.click(screen.getByTestId('dashboard-edit-toggle'));
    expect(screen.queryByTestId('dashboard-edit-ended')).not.toBeInTheDocument();
    await user.click(await screen.findByTestId('grid-drag'));
    await user.click(screen.getByTestId('dashboard-edit-save'));
    await screen.findByTestId('dashboard-edit-toggle');
    expect(apiMock.updateDashboardView.mock.calls.map((call) => [call[0], call[3]])).toEqual([['dash-b', 4]]);
    expect(apiMock.updateDashboardView.mock.calls[0][2].widgets).toEqual(B_LAYOUT.widgets);
  });

  it('"save anyway" after a conflict does not reach the other garden either', async () => {
    const user = userEvent.setup();
    const store = storeInGardenA();
    apiMock.listDashboards.mockResolvedValueOnce([userDashboard(LAYOUT, 7)]);
    apiMock.updateDashboardView.mockRejectedValueOnce(revisionConflict());
    renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));
    await user.click(screen.getByTestId('dashboard-edit-save'));
    await screen.findByTestId('dashboard-edit-save-conflict');

    act(() => void store.dispatch(switchTenant('b')));

    expect(await screen.findByTestId('dashboard-edit-ended')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-edit-save')).not.toBeInTheDocument();
    expect(apiMock.updateDashboardView).toHaveBeenCalledTimes(1);
  });

  it('takes no save while the dashboards of the other garden are still loading', async () => {
    const user = userEvent.setup();
    const store = storeInGardenA();
    apiMock.listDashboards.mockReturnValue(new Promise(() => {}));
    renderWithProviders(<DashboardPage />, { store });
    await user.click(await screen.findByTestId('dashboard-edit-toggle'));
    await user.click(await screen.findByTestId('grid-drag'));

    act(() => void store.dispatch(switchTenant('b')));

    expect(await screen.findByTestId('dashboard-layout-loading')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-edit-save')).toBeDisabled();
  });
});
