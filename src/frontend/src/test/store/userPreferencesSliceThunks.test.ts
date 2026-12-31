import { describe, it, expect, beforeEach, vi } from 'vitest';
import { authState, createTestStore } from '../helpers';

// REQ-042 — the persistence thunks branch on Light vs Full mode and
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
}));
vi.mock('@/lib/moduleVisibilityStorage', () => ({
  writeLocalModuleVisibility: storage.writeLocalModuleVisibility,
  readLocalModuleVisibility: storage.readLocalModuleVisibility,
  clearLocalModuleVisibility: storage.clearLocalModuleVisibility,
}));
const apiMock = vi.hoisted(() => ({ updatePreferences: vi.fn() }));
vi.mock('@/api/endpoints/userPreferences', () => ({
  updatePreferences: apiMock.updatePreferences,
  getPreferences: vi.fn(),
}));

import {
  saveModuleVisibility,
  migrateLocalModuleVisibility,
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

  it('nothing is adopted before the profile is known', async () => {
    storage.readLocalModuleVisibility.mockReturnValue({ pests: 'enabled' });
    const store = createTestStore({ userPreferences: { preferences: {}, loading: false, error: null } });

    await store.dispatch(migrateLocalModuleVisibility());

    expect(apiMock.updatePreferences).not.toHaveBeenCalled();
    expect(localStorage.getItem(OWNER_KEY)).toBeNull();
  });
});
