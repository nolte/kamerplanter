import { noDashboards } from './slices/userPreferencesSlice';

interface TenantAndDashboards {
  tenants: { activeTenant: { slug: string } | null };
  userPreferences: { dashboards?: typeof noDashboards };
}

/**
 * Drops the loaded dashboards when the active tenant is another one after an action (REQ-045 §3.7).
 *
 * On the outcome, not on a list of actions: besides the switcher, `loadMyTenants` re-picks a tenant when the stored
 * one is gone (#1091 A-4). The first tenant of a session is no change: a load that began before it was known has
 * waited for it in the API client.
 */
export function dashboardsFollowTheTenant<State extends TenantAndDashboards>(
  before: Partial<TenantAndDashboards> | undefined,
  after: State,
): State {
  const left = before?.tenants?.activeTenant?.slug;
  if (!left || left === after.tenants.activeTenant?.slug) return after;
  return { ...after, userPreferences: { ...after.userPreferences, dashboards: noDashboards } };
}
