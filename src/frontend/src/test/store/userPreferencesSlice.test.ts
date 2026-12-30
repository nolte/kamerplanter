import { describe, it, expect } from 'vitest';
import { configureStore } from '@reduxjs/toolkit';
import reducer, {
  clearError,
  fetchPreferences,
  updateUserPreferences,
  saveModuleVisibility,
  saveDashboardLayout,
  migrateLocalModuleVisibility,
  dashboardStored,
  fetchDashboards,
} from '@/store/slices/userPreferencesSlice';
import { clearAuth } from '@/store/slices/authSlice';
import { clearActiveTenant, clearTenants, switchTenant } from '@/store/slices/tenantSlice';
import { loadedDashboards, userDashboard } from '../helpers';
import type { UserPreference, DashboardLayout } from '@/api/types';

const prefWith = (over: Partial<UserPreference> = {}): UserPreference =>
  ({ experience_level: 'intermediate', ...over }) as UserPreference;

const stateWith = (pref: UserPreference | null) => ({
  preferences: pref,
  loading: false,
  error: null,
});

function createStore() {
  return configureStore({ reducer: { userPreferences: reducer } });
}

describe('userPreferencesSlice', () => {
  it('has the empty initial state', () => {
    const state = reducer(undefined, { type: 'unknown' });
    expect(state.preferences).toBeNull();
    expect(state.loading).toBe(false);
    expect(state.error).toBeNull();
  });

  it('clearError removes a stored error message', () => {
    const withError = { preferences: null, loading: false, error: 'Boom' };
    const state = reducer(withError, clearError());
    expect(state.error).toBeNull();
  });

  it('fetchPreferences.pending sets loading and clears prior error', () => {
    const withError = { preferences: null, loading: false, error: 'old' };
    const state = reducer(withError, { type: fetchPreferences.pending.type });
    expect(state.loading).toBe(true);
    expect(state.error).toBeNull();
  });

  it('fetchPreferences.fulfilled stores the preferences and stops loading', () => {
    const prefs = { experience_level: 'expert', locale: 'de', theme: 'dark' };
    const state = reducer(undefined, {
      type: fetchPreferences.fulfilled.type,
      payload: prefs,
    });
    expect(state.preferences).toEqual(prefs);
    expect(state.loading).toBe(false);
  });

  it('fetchPreferences.rejected stores the error message', () => {
    const state = reducer(undefined, {
      type: fetchPreferences.rejected.type,
      error: { message: 'Network down' },
    });
    expect(state.loading).toBe(false);
    expect(state.error).toBe('errors.preferencesLoadFailed');
  });

  it('fetchPreferences.rejected falls back to a default message when none is given', () => {
    const state = reducer(undefined, {
      type: fetchPreferences.rejected.type,
      error: {},
    });
    expect(state.error).toBe('errors.preferencesLoadFailed');
  });

  it('updateUserPreferences.fulfilled replaces the stored preferences', () => {
    const existing = { preferences: { theme: 'light' } as never, loading: false, error: null };
    const updated = { experience_level: 'beginner', theme: 'dark' };
    const state = reducer(existing, {
      type: updateUserPreferences.fulfilled.type,
      payload: updated,
    });
    expect(state.preferences).toEqual(updated);
  });

  it('updates state through the store when dispatching the update action', () => {
    const store = createStore();
    store.dispatch({
      type: updateUserPreferences.fulfilled.type,
      payload: { theme: 'dark' },
    });
    expect(store.getState().userPreferences.preferences).toEqual({ theme: 'dark' });
  });

  it('loads preferences via the fetchPreferences thunk against the mocked API', async () => {
    const store = createStore();
    await store.dispatch(fetchPreferences());
    const state = store.getState().userPreferences;
    expect(state.preferences?.experience_level).toBe('intermediate');
    expect(state.loading).toBe(false);
  });

  it('persists changes via the updateUserPreferences thunk', async () => {
    const store = createStore();
    await store.dispatch(updateUserPreferences({ updates: { theme: 'dark' } }));
    expect(store.getState().userPreferences.preferences?.theme).toBe('dark');
  });

  // REQ-042 module visibility
  describe('saveModuleVisibility.fulfilled', () => {
    it('replaces the module_visibility override set', () => {
      const start = stateWith(prefWith({ module_visibility: {} }));
      const overrides = { pests: 'enabled' as const };
      const next = reducer(start, {
        type: saveModuleVisibility.fulfilled.type,
        payload: overrides,
      });
      expect(next.preferences?.module_visibility).toEqual(overrides);
    });

    it('is a no-op when no preferences are loaded yet', () => {
      const next = reducer(stateWith(null), {
        type: saveModuleVisibility.fulfilled.type,
        payload: { pests: 'enabled' },
      });
      expect(next.preferences).toBeNull();
    });
  });

  describe('migrateLocalModuleVisibility.fulfilled', () => {
    it('adopts the migrated server preference', () => {
      const migrated = prefWith({ module_visibility: { pests: 'disabled' } });
      const next = reducer(stateWith(null), {
        type: migrateLocalModuleVisibility.fulfilled.type,
        payload: migrated,
      });
      expect(next.preferences).toEqual(migrated);
    });

    it('keeps existing preferences when the migration yields null', () => {
      const existing = prefWith({ theme: 'dark' });
      const next = reducer(stateWith(existing), {
        type: migrateLocalModuleVisibility.fulfilled.type,
        payload: null,
      });
      expect(next.preferences).toEqual(existing);
    });
  });

  // REQ-045 dashboards
  describe('saveDashboardLayout', () => {
    const layout = { widgets: [{ id: 'w1' }] } as unknown as DashboardLayout;
    const withLayout = (stored: DashboardLayout | null) => ({
      ...stateWith(prefWith()),
      dashboards: loadedDashboards(stored),
    });
    const shown = (state: ReturnType<typeof reducer>) => state.dashboards?.items[0]?.views[0].layout;

    it('optimistically applies the arg layout on pending', () => {
      const next = reducer(withLayout(null), saveDashboardLayout.pending('r1', layout));
      expect(shown(next)).toEqual(layout);
    });

    it('reconciles with the layout the server stored on fulfilled', () => {
      const stored = userDashboard({ widgets: [] } as unknown as DashboardLayout, 2);
      let next = reducer(withLayout(null), saveDashboardLayout.pending('r1', layout));
      next = reducer(next, dashboardStored(stored));
      next = reducer(next, saveDashboardLayout.fulfilled(stored, 'r1', layout));
      expect(next.dashboards?.items[0].views[0]).toEqual(stored.views[0]);
    });

    it('pending is a no-op without loaded dashboards', () => {
      const next = reducer(stateWith(null), saveDashboardLayout.pending('r1', layout));
      expect(next.dashboards?.items).toEqual([]);
      expect(next.dashboards?.saving).toEqual([]);
    });

    it.each([
      ['a sign-out', clearAuth()],
      ['a tenant switch', switchTenant('club')],
      ['a refused tenant', clearActiveTenant()],
      ['no tenant any more', clearTenants()],
    ])('forgets the dashboards on %s, and a late answer changes nothing', (_, action) => {
      let next = reducer(withLayout(null), saveDashboardLayout.pending('r1', layout));
      next = reducer(next, action);
      expect(next.dashboards).toMatchObject({ status: 'idle', items: [] });

      const other = { ...userDashboard(null), key: 'dash-of-the-other-tenant' };
      next = reducer(next, fetchDashboards.pending('load-2'));
      next = reducer(next, fetchDashboards.fulfilled([other], 'load-2'));
      next = reducer(next, dashboardStored(userDashboard(layout, 2)));
      next = reducer(next, saveDashboardLayout.fulfilled(userDashboard(layout, 2), 'r1', layout));
      expect(next.dashboards?.items).toEqual([other]);
    });
  });

  describe('fetchDashboards', () => {
    it('drops the answer of an earlier load', () => {
      const late = { ...userDashboard(null), key: 'late' };
      let next = reducer(undefined, fetchDashboards.pending('load-1'));
      next = reducer(next, fetchDashboards.pending('load-2'));
      next = reducer(next, fetchDashboards.fulfilled([late], 'load-1'));
      expect(next.dashboards).toMatchObject({ status: 'loading', items: [] });
      next = reducer(next, fetchDashboards.fulfilled([userDashboard(null)], 'load-2'));
      expect(next.dashboards).toMatchObject({ status: 'ready', items: [{ key: 'dash-1' }] });
    });

    it('says so when it fails, and keeps what a reload could not replace', () => {
      let next = reducer(undefined, fetchDashboards.pending('load-1'));
      next = reducer(next, fetchDashboards.rejected(new Error('down'), 'load-1'));
      expect(next.dashboards?.status).toBe('failed');

      next = { ...stateWith(null), dashboards: loadedDashboards(null) };
      next = reducer(next, fetchDashboards.pending('load-2'));
      next = reducer(next, fetchDashboards.rejected(new Error('down'), 'load-2'));
      expect(next.dashboards).toMatchObject({ status: 'ready', items: [{ key: 'dash-1' }] });
    });
  });
});
