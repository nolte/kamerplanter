import type { DashboardAddress } from '@/lib/dashboardAddress';
import { LAST_VIEW_KEY } from '@/lib/localDashboards';
import { captureHandledError } from '@/observability/errorTracking';

/**
 * REQ-045 §3.8 — the view opened last, per garden, for the settings section when it is opened directly. A convenience of
 * this browser: without storage, or with something else in it, there simply is none. Removed with the session
 * (`store/sessionListener.ts`).
 */
type LastViews = Record<string, DashboardAddress>;

function readAll(): LastViews {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(LAST_VIEW_KEY) ?? 'null');
    return typeof stored === 'object' && stored !== null ? (stored as LastViews) : {};
  } catch {
    return {};
  }
}

export function lastDashboardView(garden = ''): DashboardAddress | undefined {
  return readAll()[garden];
}

export function rememberDashboardView(garden: string | undefined, view: Required<DashboardAddress>): void {
  try {
    localStorage.setItem(LAST_VIEW_KEY, JSON.stringify({ ...readAll(), [garden ?? '']: view }));
  } catch (error) {
    // Storage unavailable (private mode): the settings then open the default dashboard.
    captureHandledError(error, { source: 'rememberDashboardView' });
  }
}
