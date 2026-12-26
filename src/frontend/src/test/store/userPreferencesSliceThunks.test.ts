import { describe, it, expect, beforeEach, vi } from 'vitest';
import { authState, createTestStore } from '../helpers';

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
  writeLocalDashboardLayout: vi.fn(),
  readLocalDashboardLayout: vi.fn(() => null as unknown),
  clearLocalDashboardLayout: vi.fn(),
}));
vi.mock('@/lib/moduleVisibilityStorage', () => ({
  writeLocalModuleVisibility: storage.writeLocalModuleVisibility,
  readLocalModuleVisibility: storage.readLocalModuleVisibility,
  clearLocalModuleVisibility: storage.clearLocalModuleVisibility,
}));
vi.mock('@/lib/dashboardLayoutStorage', () => ({
  writeLocalDashboardLayout: storage.writeLocalDashboardLayout,
  readLocalDashboardLayout: storage.readLocalDashboardLayout,
  clearLocalDashboardLayout: storage.clearLocalDashboardLayout,
}));

const apiMock = vi.hoisted(() => ({ updatePreferences: vi.fn() }));
vi.mock('@/api/endpoints/userPreferences', () => ({
  updatePreferences: apiMock.updatePreferences,
  getPreferences: vi.fn(),
}));

import {
  saveModuleVisibility,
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

const OWNER_KEY = 'kp_local_data_owner';

beforeEach(() => {
  localStorage.removeItem(OWNER_KEY);
  vi.clearAllMocks();
  modeMock.isLightMode = false;
  storage.readLocalModuleVisibility.mockReturnValue({});
  storage.readLocalDashboardLayout.mockReturnValue(null);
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
    const store = createStore({ dashboard_layout: null });
    await store.dispatch(saveDashboardLayout(layout as never));
    expect(storage.writeLocalDashboardLayout).toHaveBeenCalledWith(layout);
    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
  });

  it('PATCHes the server and reconciles the sanitized layout in Full mode', async () => {
    apiMock.updatePreferences.mockResolvedValue({ dashboard_layout: { widgets: [] } });
    const store = createStore({ dashboard_layout: null });
    await store.dispatch(saveDashboardLayout(layout as never));
    expect(apiMock.updatePreferences).toHaveBeenCalledWith({ dashboard_layout: layout });
    expect(store.getState().userPreferences.preferences?.dashboard_layout).toEqual({ widgets: [] });
  });

  it('coerces a missing server layout to null', async () => {
    apiMock.updatePreferences.mockResolvedValue({});
    const store = createStore({ dashboard_layout: layout });
    await store.dispatch(saveDashboardLayout(null));
    expect(store.getState().userPreferences.preferences?.dashboard_layout).toBeNull();
  });

  // #3371 — the optimistic write must not outlive a save the server refused.
  describe('a failed save', () => {
    const stored = { widgets: [{ id: 'stored' }] } as unknown as Record<string, unknown>;
    const second = { widgets: [{ id: 'w2' }] } as unknown as Record<string, unknown>;
    const storedLayout = (store: ReturnType<typeof createStore>) =>
      store.getState().userPreferences.preferences?.dashboard_layout;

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
      apiMock.updatePreferences.mockReturnValue(pending.promise);
      const store = createStore({ dashboard_layout: stored });

      const save = store.dispatch(saveDashboardLayout(layout as never));
      expect(storedLayout(store)).toEqual(layout);

      pending.reject(new Error('Network Error'));
      const result = await save;

      expect(result.meta.requestStatus).toBe('rejected');
      expect(storedLayout(store)).toEqual(stored);
    });

    it('falls back to "no stored layout" when there was none', async () => {
      apiMock.updatePreferences.mockRejectedValue(new Error('Network Error'));
      const store = createStore({ dashboard_layout: null });

      await store.dispatch(saveDashboardLayout(layout as never));

      expect(storedLayout(store)).toBeNull();
    });

    it('rolls back in Light mode too, when the browser storage refuses the write', async () => {
      modeMock.isLightMode = true;
      storage.writeLocalDashboardLayout.mockImplementationOnce(() => {
        throw new Error('QuotaExceededError');
      });
      const store = createStore({ dashboard_layout: stored });

      await store.dispatch(saveDashboardLayout(layout as never));

      expect(storedLayout(store)).toEqual(stored);
    });

    it('leaves a later save that is still in flight in charge of the layout', async () => {
      const first = request();
      const later = request();
      apiMock.updatePreferences.mockReturnValueOnce(first.promise).mockReturnValueOnce(later.promise);
      const store = createStore({ dashboard_layout: stored });

      const firstSave = store.dispatch(saveDashboardLayout(layout as never));
      const laterSave = store.dispatch(saveDashboardLayout(second as never));
      first.reject(new Error('Network Error'));
      await firstSave;
      // The later save's optimistic value stands until it is settled itself.
      expect(storedLayout(store)).toEqual(second);

      later.reject(new Error('Network Error'));
      await laterSave;
      expect(storedLayout(store)).toEqual(stored);
    });

    it('falls back to the layout a preference reload delivered while the save was in flight', async () => {
      const pending = request();
      apiMock.updatePreferences.mockReturnValue(pending.promise);
      const store = createStore({ dashboard_layout: null });

      const save = store.dispatch(saveDashboardLayout(layout as never));
      store.dispatch({ type: 'userPreferences/fetch/fulfilled', payload: { dashboard_layout: stored } });
      pending.reject(new Error('Network Error'));
      await save;

      expect(storedLayout(store)).toEqual(stored);
    });

    it('falls back to the last layout the server took, not to the one before it', async () => {
      const later = request();
      apiMock.updatePreferences
        .mockResolvedValueOnce({ dashboard_layout: layout })
        .mockReturnValueOnce(later.promise);
      const store = createStore({ dashboard_layout: stored });

      await store.dispatch(saveDashboardLayout(layout as never));
      const laterSave = store.dispatch(saveDashboardLayout(second as never));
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

  it('returns null in Light mode', async () => {
    modeMock.isLightMode = true;
    const store = createStore({ dashboard_layout: null });
    const res = await store.dispatch(migrateLocalDashboardLayout());
    expect(res.payload).toBeNull();
  });

  it('returns null when there is no local layout', async () => {
    storage.readLocalDashboardLayout.mockReturnValue(null);
    const store = createStore({ dashboard_layout: null });
    const res = await store.dispatch(migrateLocalDashboardLayout());
    expect(res.payload).toBeNull();
  });

  it('discards the local layout when the server already has one', async () => {
    storage.readLocalDashboardLayout.mockReturnValue(layout);
    const store = createStore({ dashboard_layout: { widgets: [{ id: 'x' }] } });
    const res = await store.dispatch(migrateLocalDashboardLayout());
    expect(res.payload).toBeNull();
    expect(storage.clearLocalDashboardLayout).toHaveBeenCalled();
    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
  });

  it('PATCHes the local layout when the server has none, then clears local', async () => {
    storage.readLocalDashboardLayout.mockReturnValue(layout);
    apiMock.updatePreferences.mockResolvedValue({ dashboard_layout: layout });
    const store = createStore({ dashboard_layout: null });
    await store.dispatch(migrateLocalDashboardLayout());
    expect(apiMock.updatePreferences).toHaveBeenCalledWith({ dashboard_layout: layout });
    expect(storage.clearLocalDashboardLayout).toHaveBeenCalled();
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
    storage.readLocalDashboardLayout.mockReturnValue({ widgets: [] });
    const store = createStore({ dashboard_layout: null });

    await store.dispatch(migrateLocalDashboardLayout());

    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
    expect(storage.clearLocalDashboardLayout).not.toHaveBeenCalled();
  });

  it('nothing is adopted before the profile is known', async () => {
    storage.readLocalModuleVisibility.mockReturnValue({ pests: 'enabled' });
    const store = createTestStore({ userPreferences: { preferences: {}, loading: false, error: null } });

    await store.dispatch(migrateLocalModuleVisibility());

    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
    expect(localStorage.getItem(OWNER_KEY)).toBeNull();
  });
});
