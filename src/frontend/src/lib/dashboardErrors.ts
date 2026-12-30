import { errorKey } from '@/api/errors';
import type { DashboardSaveRefusal } from '@/store/slices/dashboardsSlice';

const REFUSALS: Record<DashboardSaveRefusal, string> = {
  conflict: 'dashboard.settings.saveConflict',
  gone: 'dashboard.settings.viewGone',
  otherDashboard: 'dashboard.settings.gardenChanged',
};

const refusalKey = (error: unknown) =>
  typeof error === 'string' && error in REFUSALS ? REFUSALS[error as DashboardSaveRefusal] : null;

/** i18n key for a layout that was not saved; *error* is what `unwrap()` threw. */
export function dashboardSaveErrorKey(error: unknown): string {
  return refusalKey(error) ?? 'dashboard.settings.saveFailed';
}

/** i18n key for a refused `changeDashboards`, whose code says which rule it broke. */
export function dashboardChangeErrorKey(error: unknown): string {
  return refusalKey(error) ?? errorKey(error, 'dashboard.settings.saveFailed');
}
