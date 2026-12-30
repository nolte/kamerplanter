import type { TFunction } from 'i18next';
import type { DashboardView, UserDashboard } from '@/api/types';

/** What an address names (REQ-045 §3.10). Without a view the first one is meant, without a dashboard the default. */
export interface DashboardAddress {
  dashboardKey?: string;
  viewId?: string;
}

/** Where the app starts: the first view of the default dashboard. */
export const DEFAULT_DASHBOARD_PATH = '/dashboard';

export function dashboardPath(dashboardKey: string, viewId?: string): string {
  const path = `${DEFAULT_DASHBOARD_PATH}/${encodeURIComponent(dashboardKey)}`;
  return viewId === undefined ? path : `${path}/${encodeURIComponent(viewId)}`;
}

export function dashboardName(t: TFunction, dashboard: UserDashboard): string {
  return dashboard.name ?? t('dashboard.views.unnamedDashboard');
}

export function viewName(t: TFunction, dashboard: UserDashboard, view: DashboardView): string {
  return view.name ?? t('dashboard.views.unnamedView', { number: dashboard.views.indexOf(view) + 1 });
}

/** What the page and the browser tab are called: the view is named once there is more than one. */
export function dashboardTitle(t: TFunction, dashboard: UserDashboard, view: DashboardView): string {
  const name = dashboardName(t, dashboard);
  if (dashboard.views.length < 2) return name;
  return t('dashboard.views.title', { dashboard: name, view: viewName(t, dashboard, view) });
}
