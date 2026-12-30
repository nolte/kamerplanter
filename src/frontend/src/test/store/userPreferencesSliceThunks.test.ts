import { describe, it, expect, beforeEach, vi } from 'vitest';
import type { DashboardLayout } from '@/api/types';
import { ApiError } from '@/api/errors';
import { authState, createTestStore, loadedDashboards, shownDashboardLayout, userDashboard } from '../helpers';

// REQ-045 / REQ-042 — the persistence thunks branch on Light vs Full mode and
// touch localStorage + the preferences API. Mock all three so we can drive both
// branches deterministically without a real backend or storage.
const modeMock = vi.hoisted(() => ({ isLightMode: false }));
vi.mock('@/config/mode', () => ({
  get isLightMode() {
    return modeMock.isLightMode;
  },
}));

const storage = vi.hoisted(() => ({
  writeLocalModuleVisibility: vi.fn(),
  readLocalModuleVisibility: vi.fn(() => ({}) as Record<string, string>),
  clearLocalModuleVisibility: vi.fn(),
  writeLocalDashboardView: vi.fn(),
  readLocalDashboards: vi.fn(() => [] as unknown[]),
  clearLocalDashboards: vi.fn(),
}));
vi.mock('@/lib/moduleVisibilityStorage', () => ({
  writeLocalModuleVisibility: storage.writeLocalModuleVisibility,
  readLocalModuleVisibility: storage.readLocalModuleVisibility,
  clearLocalModuleVisibility: storage.clearLocalModuleVisibility,
}));
vi.mock('@/lib/dashboardLayoutStorage', () => ({
  writeLocalDashboardView: storage.writeLocalDashboardView,
  readLocalDashboards: storage.readLocalDashboards,
  clearLocalDashboards: storage.clearLocalDashboards,
}));

const apiMock = vi.hoisted(() => ({ updatePreferences: vi.fn() }));
vi.mock('@/api/endpoints/userPreferences', () => ({
  updatePreferences: apiMock.updatePreferences,
  getPreferences: vi.fn(),
}));

const systemApi = vi.hoisted(() => ({ getTakeoverStatus: vi.fn() }));
vi.mock('@/api/endpoints/system', () => systemApi);

const dashboardsApi = vi.hoisted(() => ({ listDashboards: vi.fn(), updateDashboardView: vi.fn() }));
vi.mock('@/api/endpoints/dashboards', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/endpoints/dashboards')>()),
  ...dashboardsApi,
}));

import {
  saveModuleVisibility,
  fetchDashboards,
  saveDashboardLayout,
  migrateLocalModuleVisibility,
  migrateLocalDashboardLayout,
} from '@/store/slices/userPreferencesSlice';

// Signed in as `user-1` (`authState`): the carry-over thunks only write into the
// profile of the account that owns the browser's leftovers (#2117).
function createStore(preloaded?: unknown) {
  return createTestStore({
    ...authState(),
    ...(preloaded ? { userPreferences: { preferences: preloaded, loading: false, error: null } } : {}),
  });
}

/** A store whose one dashboard is loaded with `layout` at revision 1. */
function storeShowing(layout: unknown) {
  return createTestStore({
    ...authState(),
    userPreferences: {
      preferences: {},
      loading: false,
      error: null,
      dashboards: loadedDashboards(layout as DashboardLayout | null),
    },
  });
}

/** The server's answer to a write: the view with that layout, one revision on. */
const stored = (layout: unknown, revision = 2) => userDashboard(layout as DashboardLayout | null, revision);

/** A change of the view `storeShowing` shows. */
const change = (layout: unknown) => ({
  layout: layout as DashboardLayout | null,
  dashboardKey: 'dash-1',
  viewId: 'view-1',
});

const conflict = () =>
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

const OWNER_KEY = 'kp_local_data_owner';

beforeEach(() => {
  localStorage.removeItem(OWNER_KEY);
  vi.clearAllMocks();
  modeMock.isLightMode = false;
  storage.readLocalModuleVisibility.mockReturnValue({});
  storage.readLocalDashboards.mockReturnValue([stored(null, 0)]);
  systemApi.getTakeoverStatus.mockReset().mockResolvedValue({ pending: false, eligible: false });
  dashboardsApi.listDashboards.mockReset();
  dashboardsApi.updateDashboardView.mockReset();
});

describe('saveModuleVisibility thunk body', () => {
  it('writes to localStorage and skips the API in Light mode', async () => {
    modeMock.isLightMode = true;
    const store = createStore({ module_visibility: {} });
    const overrides = { pests: 'enabled' as const };
    await store.dispatch(saveModuleVisibility(overrides));
    expect(storage.writeLocalModuleVisibility).toHaveBeenCalledWith(overrides);
    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
    expect(store.getState().userPreferences.preferences?.module_visibility).toEqual(overrides);
  });

  it('PATCHes the server in Full mode', async () => {
    apiMock.updatePreferences.mockResolvedValue({ module_visibility: { pests: 'enabled' } });
    const store = createStore({ module_visibility: {} });
    await store.dispatch(saveModuleVisibility({ pests: 'enabled' }));
    expect(apiMock.updatePreferences).toHaveBeenCalledWith({ module_visibility: { pests: 'enabled' } });
  });

  it('falls back to an empty object when the server omits module_visibility', async () => {
    apiMock.updatePreferences.mockResolvedValue({});
    const store = createStore({ module_visibility: { a: 'disabled' } });
    await store.dispatch(saveModuleVisibility({ a: 'disabled' }));
    expect(store.getState().userPreferences.preferences?.module_visibility).toEqual({});
  });
});

describe('saveDashboardLayout thunk body', () => {
  const layout = { widgets: [{ id: 'w1' }] } as unknown as Record<string, unknown>;

  it('writes to localStorage and skips the API in Light mode', async () => {
    modeMock.isLightMode = true;
    storage.writeLocalDashboardView.mockReturnValue(stored(layout));
    const store = storeShowing(null);
    await store.dispatch(saveDashboardLayout(change(layout)));
    expect(storage.writeLocalDashboardView).toHaveBeenCalledWith('dash-1', 'view-1', layout, 1);
    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
    expect(shownDashboardLayout(store)).toEqual(layout);
  });

  it('PATCHes the server and reconciles the sanitized layout in Full mode', async () => {
    dashboardsApi.updateDashboardView.mockResolvedValue(stored({ widgets: [] }));
    const store = storeShowing(null);
    await store.dispatch(saveDashboardLayout(change(layout)));
    expect(dashboardsApi.updateDashboardView).toHaveBeenCalledWith('dash-1', 'view-1', layout, 1);
    expect(shownDashboardLayout(store)).toEqual({ widgets: [] });
  });

  it('resets to "no own layout" with null', async () => {
    dashboardsApi.updateDashboardView.mockResolvedValue(stored(null));
    const store = storeShowing(layout);
    await store.dispatch(saveDashboardLayout(change(null)));
    expect(dashboardsApi.updateDashboardView).toHaveBeenCalledWith('dash-1', 'view-1', null, 1);
    expect(shownDashboardLayout(store)).toBeNull();
  });

  // REQ-045 §3.2 — quick changes on one device are no conflict with themselves.
  it('sends quick saves one after another, each on the revision the one before produced', async () => {
    const second = { widgets: [{ id: 'w2' }] };
    dashboardsApi.updateDashboardView.mockImplementation(async (_key, _view, sent, base) => stored(sent, base + 1));
    const store = storeShowing(null);

    const first = store.dispatch(saveDashboardLayout(change(layout)));
    const later = store.dispatch(saveDashboardLayout(change(second)));
    await Promise.all([first, later]);

    expect(dashboardsApi.updateDashboardView.mock.calls.map((call) => [call[2], call[3]])).toEqual([
      [layout, 1],
      [second, 2],
    ]);
    expect(shownDashboardLayout(store)).toEqual(second);
  });

  it('does not fall back to the first of two quick saves while the second is on its way', async () => {
    const second = { widgets: [{ id: 'w2' }] };
    let answer: (value: unknown) => void = () => {};
    dashboardsApi.updateDashboardView
      .mockResolvedValueOnce(stored(layout, 2))
      .mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const store = storeShowing(null);

    const first = store.dispatch(saveDashboardLayout(change(layout)));
    const later = store.dispatch(saveDashboardLayout(change(second)));
    await first;
    expect(shownDashboardLayout(store)).toEqual(second);
    answer(stored(second, 3));
    await later;
  });

  it('a change made elsewhere is loaded, not overwritten - also not by a save waiting behind', async () => {
    const elsewhere = { widgets: [{ id: 'elsewhere' }] };
    dashboardsApi.updateDashboardView.mockRejectedValue(conflict());
    dashboardsApi.listDashboards.mockResolvedValue([stored(elsewhere, 5)]);
    const store = storeShowing(null);

    const results = await Promise.all([
      store.dispatch(saveDashboardLayout(change(layout))),
      store.dispatch(saveDashboardLayout(change({ widgets: [{ id: 'w2' }] }))),
    ]);

    expect(results.map((r) => r.payload)).toEqual(['conflict', 'conflict']);
    expect(dashboardsApi.updateDashboardView).toHaveBeenCalledTimes(1);
    expect(shownDashboardLayout(store)).toEqual(elsewhere);

    // Saving again, now knowingly, builds on the version just loaded.
    dashboardsApi.updateDashboardView.mockResolvedValue(stored(layout, 6));
    await store.dispatch(saveDashboardLayout(change(layout)));
    expect(dashboardsApi.updateDashboardView).toHaveBeenLastCalledWith('dash-1', 'view-1', layout, 5);
  });

  it('refuses a layout made for another dashboard than the one shown', async () => {
    const store = storeShowing(layout);
    const other = { ...change({ widgets: [] }), dashboardKey: 'dash-of-the-garden-left' };

    const result = await store.dispatch(saveDashboardLayout(other));

    expect(result.payload).toBe('otherDashboard');
    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
    expect(shownDashboardLayout(store)).toEqual(layout);
  });

  it('another tab of a Light-mode browser is a conflict as well', async () => {
    modeMock.isLightMode = true;
    const elsewhere = { widgets: [{ id: 'elsewhere' }] };
    storage.writeLocalDashboardView.mockReturnValue(null);
    storage.readLocalDashboards.mockReturnValue([stored(elsewhere, 5)]);
    const store = storeShowing(null);

    const result = await store.dispatch(saveDashboardLayout(change(layout)));

    expect(result.payload).toBe('conflict');
    expect(shownDashboardLayout(store)).toEqual(elsewhere);
  });

  // #3371 — the optimistic write must not outlive a save the server refused.
  describe('a failed save', () => {
    const before = { widgets: [{ id: 'stored' }] } as unknown as Record<string, unknown>;
    const second = { widgets: [{ id: 'w2' }] } as unknown as Record<string, unknown>;
    const storedLayout = shownDashboardLayout;

    /** A request the test settles itself. */
    function request() {
      let resolve: (value: unknown) => void = () => {};
      let reject: (reason: unknown) => void = () => {};
      const promise = new Promise((res, rej) => {
        resolve = res;
        reject = rej;
      });
      return { promise, resolve, reject };
    }

    it('shows the new layout while the save is in flight and the stored one once it failed', async () => {
      const pending = request();
      dashboardsApi.updateDashboardView.mockReturnValue(pending.promise);
      const store = storeShowing(before);

      const save = store.dispatch(saveDashboardLayout(change(layout)));
      expect(storedLayout(store)).toEqual(layout);

      pending.reject(new Error('Network Error'));
      const result = await save;

      expect(result.meta.requestStatus).toBe('rejected');
      expect(storedLayout(store)).toEqual(before);
    });

    it('falls back to "no stored layout" when there was none', async () => {
      dashboardsApi.updateDashboardView.mockRejectedValue(new Error('Network Error'));
      const store = storeShowing(null);

      await store.dispatch(saveDashboardLayout(change(layout)));

      expect(storedLayout(store)).toBeNull();
    });

    it('rolls back in Light mode too, when the browser storage refuses the write', async () => {
      modeMock.isLightMode = true;
      storage.writeLocalDashboardView.mockImplementationOnce(() => {
        throw new Error('QuotaExceededError');
      });
      const store = storeShowing(before);

      await store.dispatch(saveDashboardLayout(change(layout)));

      expect(storedLayout(store)).toEqual(before);
    });

    it('leaves a later save that is still in flight in charge of the layout', async () => {
      const first = request();
      const later = request();
      dashboardsApi.updateDashboardView.mockReturnValueOnce(first.promise).mockReturnValueOnce(later.promise);
      const store = storeShowing(before);

      const firstSave = store.dispatch(saveDashboardLayout(change(layout)));
      const laterSave = store.dispatch(saveDashboardLayout(change(second)));
      first.reject(new Error('Network Error'));
      await firstSave;
      // The later save's optimistic value stands until it is settled itself.
      expect(storedLayout(store)).toEqual(second);

      later.reject(new Error('Network Error'));
      await laterSave;
      expect(storedLayout(store)).toEqual(before);
    });

    it('falls back to the layout a reload delivered while the save was in flight', async () => {
      const pending = request();
      dashboardsApi.updateDashboardView.mockReturnValue(pending.promise);
      const store = storeShowing(null);

      const save = store.dispatch(saveDashboardLayout(change(layout)));
      await vi.waitFor(() => expect(dashboardsApi.updateDashboardView).toHaveBeenCalled());
      dashboardsApi.listDashboards.mockResolvedValue([stored(before)]);
      await store.dispatch(fetchDashboards());
      pending.reject(new Error('Network Error'));
      await save;

      expect(storedLayout(store)).toEqual(before);
    });

    it('falls back to the last layout the server took, not to the one before it', async () => {
      const later = request();
      dashboardsApi.updateDashboardView
        .mockResolvedValueOnce(stored(layout))
        .mockReturnValueOnce(later.promise);
      const store = storeShowing(before);

      await store.dispatch(saveDashboardLayout(change(layout)));
      const laterSave = store.dispatch(saveDashboardLayout(change(second)));
      later.reject(new Error('Network Error'));
      await laterSave;

      expect(storedLayout(store)).toEqual(layout);
    });
  });
});

describe('migrateLocalModuleVisibility thunk body', () => {
  it('returns null in Light mode (nothing to migrate to the server)', async () => {
    modeMock.isLightMode = true;
    const store = createStore({ module_visibility: {} });
    const res = await store.dispatch(migrateLocalModuleVisibility());
    expect(res.payload).toBeNull();
    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
  });

  it('returns null when there are no local overrides', async () => {
    storage.readLocalModuleVisibility.mockReturnValue({});
    const store = createStore({ module_visibility: {} });
    const res = await store.dispatch(migrateLocalModuleVisibility());
    expect(res.payload).toBeNull();
  });

  it('merges local over server overrides, PATCHes, and clears local', async () => {
    storage.readLocalModuleVisibility.mockReturnValue({ pests: 'enabled' });
    apiMock.updatePreferences.mockResolvedValue({ module_visibility: { pests: 'enabled', tanks: 'disabled' } });
    const store = createStore({ module_visibility: { tanks: 'disabled' } });
    await store.dispatch(migrateLocalModuleVisibility());
    expect(apiMock.updatePreferences).toHaveBeenCalledWith({
      module_visibility: { tanks: 'disabled', pests: 'enabled' },
    });
    expect(storage.clearLocalModuleVisibility).toHaveBeenCalled();
  });
});

describe('migrateLocalDashboardLayout thunk body', () => {
  const layout = { widgets: [] } as unknown as Record<string, unknown>;

  beforeEach(() => {
    storage.readLocalDashboards.mockReturnValue([stored(layout, 3)]);
  });

  it('returns null in Light mode', async () => {
    modeMock.isLightMode = true;
    const res = await createStore().dispatch(migrateLocalDashboardLayout());
    expect(res.payload).toBeNull();
    expect(dashboardsApi.listDashboards).not.toHaveBeenCalled();
  });

  it('returns null when there is no local layout', async () => {
    storage.readLocalDashboards.mockReturnValue([stored(null, 0)]);
    const res = await createStore().dispatch(migrateLocalDashboardLayout());
    expect(res.payload).toBeNull();
    expect(dashboardsApi.listDashboards).not.toHaveBeenCalled();
  });

  it.each([
    ['a layout from before', [stored({ widgets: [{ id: 'x' }] }, 0)]],
    ['a dashboard already saved, also one set back to the default', [stored(null, 2)]],
    ['several dashboards', [stored(null, 0), { ...stored(null, 0), key: 'dash-2', is_default: false }]],
  ])('discards the local dashboard when the account already has %s', async (_, own) => {
    dashboardsApi.listDashboards.mockResolvedValue(own);
    const res = await createStore().dispatch(migrateLocalDashboardLayout());
    expect(res.payload).toBeNull();
    expect(storage.clearLocalDashboards).toHaveBeenCalled();
    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
  });

  it('saves the local layout as the first dashboard, clears local and shows it', async () => {
    dashboardsApi.listDashboards.mockResolvedValueOnce([stored(null, 0)]).mockResolvedValueOnce([stored(layout, 1)]);
    dashboardsApi.updateDashboardView.mockResolvedValue(stored(layout, 1));
    const store = createStore();

    await store.dispatch(migrateLocalDashboardLayout());

    expect(dashboardsApi.updateDashboardView).toHaveBeenCalledWith('dash-1', 'view-1', layout, 0);
    expect(storage.clearLocalDashboards).toHaveBeenCalled();
    expect(shownDashboardLayout(store)).toEqual(layout);
  });

  it.each([
    ['a decision about the former garden is open', () => systemApi.getTakeoverStatus.mockResolvedValue({ pending: true, eligible: true })],
    ['nobody knows whether one is open', () => systemApi.getTakeoverStatus.mockRejectedValue(new Error('down'))],
    ['the dashboards cannot be read', () => dashboardsApi.listDashboards.mockRejectedValue(new Error('down'))],
  ])('writes nothing and keeps the local dashboard while %s', async (_, given) => {
    dashboardsApi.listDashboards.mockResolvedValue([stored(null, 0)]);
    given();

    await createStore().dispatch(migrateLocalDashboardLayout());

    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
    expect(storage.clearLocalDashboards).not.toHaveBeenCalled();
  });

  it('does not wait for a decision another account has to make', async () => {
    systemApi.getTakeoverStatus.mockResolvedValue({ pending: true, eligible: false });
    dashboardsApi.listDashboards.mockResolvedValue([stored(null, 0)]);
    dashboardsApi.updateDashboardView.mockResolvedValue(stored(layout, 1));

    await createStore().dispatch(migrateLocalDashboardLayout());

    expect(dashboardsApi.updateDashboardView).toHaveBeenCalled();
  });

  it('goes only into the garden it was meant for', async () => {
    dashboardsApi.listDashboards.mockResolvedValue([stored(null, 0)]);

    await createStore().dispatch(migrateLocalDashboardLayout('a-garden-that-is-not-active'));

    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
    expect(storage.clearLocalDashboards).not.toHaveBeenCalled();
  });

  it('keeps the local dashboard for the next start when the take-over fails', async () => {
    dashboardsApi.listDashboards.mockResolvedValue([stored(null, 0)]);
    dashboardsApi.updateDashboardView.mockRejectedValue(new Error('Network Error'));

    await createStore().dispatch(migrateLocalDashboardLayout());

    expect(storage.clearLocalDashboards).not.toHaveBeenCalled();
  });
});

describe('leftovers of another account on this browser (#2117)', () => {
  it('module visibility stays local when another account owns it', async () => {
    localStorage.setItem(OWNER_KEY, 'user-0');
    storage.readLocalModuleVisibility.mockReturnValue({ pests: 'enabled' });
    const store = createStore({ module_visibility: {} });

    const res = await store.dispatch(migrateLocalModuleVisibility());

    expect(res.payload).toBeNull();
    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
    expect(storage.clearLocalModuleVisibility).not.toHaveBeenCalled();
  });

  it('the dashboard layout stays local when another account owns it', async () => {
    localStorage.setItem(OWNER_KEY, 'user-0');
    storage.readLocalDashboards.mockReturnValue([stored({ widgets: [] })]);
    const store = createStore();

    await store.dispatch(migrateLocalDashboardLayout());

    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
    expect(storage.clearLocalDashboards).not.toHaveBeenCalled();
  });

  it('nothing is adopted before the profile is known', async () => {
    storage.readLocalModuleVisibility.mockReturnValue({ pests: 'enabled' });
    const store = createTestStore({ userPreferences: { preferences: {}, loading: false, error: null } });

    await store.dispatch(migrateLocalModuleVisibility());

    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
    expect(localStorage.getItem(OWNER_KEY)).toBeNull();
  });
});
