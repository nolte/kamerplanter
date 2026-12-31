import type { AppDispatch } from '@/store/store';
import { isLightMode } from '@/config/mode';
import { captureHandledError } from '@/observability/errorTracking';

/** REQ-045 §3.7 — where an anonymous Light-mode user's dashboards are kept in this browser. */
export const LOCAL_DASHBOARDS_KEY = 'kp-dashboards';
/** The single layout of before REQ-045 v2.0. Only read, and removed once an account has taken the dashboards over. */
export const LEGACY_LAYOUT_KEY = 'kp-dashboard-layout';
/** The view opened last, per garden (`lastDashboardView.ts`). Ends with the session. */
export const LAST_VIEW_KEY = 'kp-dashboard-last-view';

function hasLocalDashboards(): boolean {
  try {
    return [LOCAL_DASHBOARDS_KEY, LEGACY_LAYOUT_KEY].some((key) => localStorage.getItem(key) !== null);
  } catch {
    return false;
  }
}

/**
 * Take this browser's dashboards over into the account that signed in. The code for it is loaded only when there are
 * some: this module is part of the initial bundle (UI-NFR-003 R-013). Never rejects; what fails is tried again at
 * the next start.
 */
export async function takeOverLocalDashboards(dispatch: AppDispatch, into?: string): Promise<void> {
  if (isLightMode || !hasLocalDashboards()) return;
  try {
    const { adoptLocalDashboards } = await import('./localDashboardTakeover');
    await adoptLocalDashboards(dispatch, into);
  } catch (error) {
    // The dashboards are still in this browser.
    captureHandledError(error, { source: 'takeOverLocalDashboards' });
  }
}
