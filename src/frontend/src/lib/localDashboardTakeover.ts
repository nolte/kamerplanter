import i18n from 'i18next';
import { enqueueSnackbar } from 'notistack';
import type { AppDispatch } from '@/store/store';
import { migrateLocalDashboards } from '@/store/slices/dashboardsSlice';
import { shouldReportLeftDashboards } from '@/lib/dashboardLayoutStorage';

/** Move the local dashboards and say how many stay in this browser (REQ-045 §3.7). */
export async function adoptLocalDashboards(dispatch: AppDispatch, into?: string): Promise<void> {
  const left = await dispatch(migrateLocalDashboards(into)).unwrap();
  if (left !== null && shouldReportLeftDashboards(left)) {
    enqueueSnackbar(i18n.t('dashboard.takeover.left', { count: left }), { variant: 'warning', autoHideDuration: null });
  }
}
