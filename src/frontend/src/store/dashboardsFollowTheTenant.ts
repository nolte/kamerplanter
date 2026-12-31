interface TenantAndDashboards {
  tenants: { activeTenant: { slug: string } | null };
  dashboards?: unknown;
  dashboard: { catalogLoaded: boolean };
}

/**
 * Drops the loaded dashboards when the active tenant is another one after an action (REQ-045 §3.7), and has the
 * widget catalogue read again: which widgets are available depends on the garden.
 *
 * On the outcome, not on a list of actions: besides the switcher, `loadMyTenants` re-picks a tenant when the stored
 * one is gone (#1091 A-4). The first tenant of a session is no change: a load that began before it was known has
 * waited for it in the API client. Part of the initial bundle, so it knows nothing of the slice but its name.
 */
export function dashboardsFollowTheTenant<State extends TenantAndDashboards>(
  before: Partial<TenantAndDashboards> | undefined,
  after: State,
): State {
  const left = before?.tenants?.activeTenant?.slug;
  if (!left || left === after.tenants.activeTenant?.slug) return after;
  return { ...after, dashboards: undefined, dashboard: { ...after.dashboard, catalogLoaded: false } };
}
