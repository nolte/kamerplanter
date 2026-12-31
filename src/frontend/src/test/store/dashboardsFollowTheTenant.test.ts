import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { TenantWithRole } from '@/api/types';
import { rootReducer } from '@/store/rootReducer';
import { clearAuth } from '@/store/slices/authSlice';
import { clearActiveTenant, clearTenants, loadMyTenants, switchTenant } from '@/store/slices/tenantSlice';
import { fetchWidgetCatalog } from '@/store/slices/dashboardSlice';
import { fetchDashboards, saveDashboardLayout } from '@/store/slices/dashboardsSlice';
import { userDashboard } from '../helpers';

/**
 * REQ-045 §3.7 — the loaded dashboards belong to the active tenant. The rule sits on the outcome (the active
 * tenant is another one now), not on a list of actions: `loadMyTenants` re-picks a tenant as well (#1091 A-4).
 */

const garden = (slug: string) => ({ key: slug, slug, name: slug, role: 'lead' }) as unknown as TenantWithRole;
const loaded = (...slugs: string[]) => loadMyTenants.fulfilled(slugs.map(garden), 'tenants');

const persisted = new Map<string, string>();

beforeEach(() => {
  persisted.clear();
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => persisted.get(key) ?? null,
    setItem: (key: string, value: string) => void persisted.set(key, value),
    removeItem: (key: string) => void persisted.delete(key),
  });
});

function inGardenA() {
  let state = rootReducer(undefined, loaded('a', 'b'));
  state = rootReducer(state, fetchDashboards.pending('load-a'));
  return rootReducer(state, fetchDashboards.fulfilled([userDashboard(null)], 'load-a'));
}

describe('the dashboards follow the active tenant', () => {
  it.each([
    ['the tenant list no longer has the active one', () => loaded('b')],
    ['a tenant switch', () => switchTenant('b')],
    ['a refused tenant', () => clearActiveTenant()],
    ['no tenant any more', () => clearTenants()],
    ['a sign-out', () => clearAuth()],
  ])('drops them on: %s', (_, action) => {
    const state = rootReducer(inGardenA(), action());
    expect(state.dashboards ?? { status: 'idle', items: [] }).toMatchObject({ status: 'idle', items: [] });
  });

  it('reads the widget catalogue again: which widgets there are depends on the garden', () => {
    const known = rootReducer(inGardenA(), fetchWidgetCatalog.fulfilled([], 'catalogue-a'));
    expect(rootReducer(known, loaded('a', 'b', 'c')).dashboard.catalogLoaded).toBe(true);
    expect(rootReducer(known, switchTenant('b')).dashboard.catalogLoaded).toBe(false);
  });

  it('drops the late answers of the tenant left', () => {
    const layout = { schema_version: 2, widgets: [], placements: {} };
    const save = { layout, dashboardKey: 'dash-1', viewId: 'view-1' };
    let state = rootReducer(inGardenA(), saveDashboardLayout.pending('save-a', save));
    state = rootReducer(state, fetchDashboards.pending('reload-a'));
    state = rootReducer(state, loaded('b'));
    const ofB = { ...userDashboard(null), key: 'dash-b' };
    state = rootReducer(state, fetchDashboards.pending('load-b'));
    state = rootReducer(state, fetchDashboards.fulfilled([ofB], 'load-b'));

    state = rootReducer(state, fetchDashboards.fulfilled([userDashboard(null)], 'reload-a'));
    state = rootReducer(state, saveDashboardLayout.fulfilled(userDashboard(layout, 2), 'save-a', save));

    expect(state.dashboards?.items).toEqual([ofB]);
  });

  it('keeps them when the list is read again and the tenant stays', () => {
    const state = rootReducer(inGardenA(), loaded('a', 'b', 'c'));
    expect(state.dashboards?.items).toHaveLength(1);
  });

  it('keeps a load that began before the first tenant was known: it waits for that tenant', () => {
    let state = rootReducer(undefined, fetchDashboards.pending('early'));
    state = rootReducer(state, loaded('a'));
    state = rootReducer(state, fetchDashboards.fulfilled([userDashboard(null)], 'early'));
    expect(state.dashboards?.status).toBe('ready');
  });
});
