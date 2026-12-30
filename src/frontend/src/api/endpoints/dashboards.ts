import { tenantClient as client } from '../client';
import { isApiError } from '../errors';
import type { DashboardLayout, UserDashboard } from '../types';

const BASE = '/dashboards';

/** The user's dashboards in the active tenant; the server derives the first one until it is saved (REQ-045 §2.2). */
export async function listDashboards(): Promise<UserDashboard[]> {
  const { data } = await client.get<UserDashboard[]>(BASE);
  return data;
}

/** Write one view's layout, made on top of `baseRevision`; a view changed meanwhile is a 409 (REQ-045 §3.2). */
export async function updateDashboardView(
  dashboardKey: string,
  viewId: string,
  layout: DashboardLayout | null,
  baseRevision: number,
): Promise<UserDashboard> {
  const { data } = await client.patch<UserDashboard>(
    `${BASE}/${encodeURIComponent(dashboardKey)}/views/${encodeURIComponent(viewId)}`,
    { layout, base_revision: baseRevision },
  );
  return data;
}

export function isDashboardConflict(error: unknown): boolean {
  return isApiError(error) && error.errorCode === 'DASHBOARD_REVISION_CONFLICT';
}
