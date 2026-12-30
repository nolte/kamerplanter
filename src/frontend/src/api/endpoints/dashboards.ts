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

export interface NewDashboardView {
  name: string | null;
  /** `null`: the experience-level default. */
  layout: DashboardLayout | null;
}

/** One step of managing dashboards and views (REQ-045 §3.2). */
export type DashboardChange =
  | { type: 'create'; name: string | null; views: NewDashboardView[]; replaceUntouched?: boolean }
  | { type: 'duplicate'; key: string; name: string | null }
  | {
      type: 'update';
      key: string;
      name?: string | null;
      isDefault?: true;
      /** Every view of the dashboard, in the new order. */
      views?: { view_id: string; name: string | null }[];
    }
  | { type: 'order'; keys: string[] }
  | { type: 'delete'; key: string }
  | { type: 'reset'; key: string }
  | { type: 'createView'; key: string; view: NewDashboardView }
  | { type: 'duplicateView'; key: string; viewId: string; name: string | null }
  | { type: 'deleteView'; key: string; viewId: string };

/** What a change led to: the whole list, or the one dashboard it concerned. */
export interface DashboardChangeResult {
  items?: UserDashboard[];
  /** The dashboard created or changed. */
  dashboard?: UserDashboard;
  deletedKey?: string;
}

export async function changeDashboards(change: DashboardChange): Promise<DashboardChangeResult> {
  switch (change.type) {
    case 'create': {
      const { name, views, replaceUntouched: replace_untouched } = change;
      const { data } = await client.post<UserDashboard>(BASE, { name, views, replace_untouched });
      return { dashboard: data };
    }
    case 'duplicate': {
      const { data } = await client.post<UserDashboard>(BASE, { name: change.name, copy_of: change.key });
      return { dashboard: data };
    }
    case 'order': {
      const { data } = await client.put<UserDashboard[]>(`${BASE}/order`, { keys: change.keys });
      return { items: data };
    }
  }
  const key = encodeURIComponent(change.key);
  switch (change.type) {
    case 'update': {
      const body = { name: change.name, is_default: change.isDefault, views: change.views };
      const { data } = await client.patch<UserDashboard>(`${BASE}/${key}`, body);
      return { dashboard: data };
    }
    case 'delete':
      await client.delete(`${BASE}/${key}`);
      return { deletedKey: change.key };
    case 'reset': {
      const { data } = await client.post<UserDashboard>(`${BASE}/${key}/reset`);
      return { dashboard: data };
    }
    case 'createView':
    case 'duplicateView': {
      const body = change.type === 'createView' ? change.view : { name: change.name, copy_of: change.viewId };
      const { data } = await client.post<UserDashboard>(`${BASE}/${key}/views`, body);
      return { dashboard: data };
    }
    case 'deleteView': {
      const { data } = await client.delete<UserDashboard>(`${BASE}/${key}/views/${encodeURIComponent(change.viewId)}`);
      return { dashboard: data };
    }
  }
}

export function isDashboardConflict(error: unknown): boolean {
  return isApiError(error) && error.errorCode === 'DASHBOARD_REVISION_CONFLICT';
}
