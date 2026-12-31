import { lazy, Suspense, useCallback, useRef, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import Box from '@mui/material/Box';
import MenuItem from '@mui/material/MenuItem';
import Skeleton from '@mui/material/Skeleton';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import type { DashboardLayout, UserDashboard } from '@/api/types';
import { dashboardName, dashboardPath, viewName } from '@/lib/dashboardAddress';
import type { ShownDashboardView } from '@/store/slices/dashboardsSlice';

const DashboardManagement = lazy(() => import('@/components/dashboard/DashboardManagement'));

/** What the tabs switch; a tab names it, and is its name. */
export const DASHBOARD_PANEL_ID = 'dashboard-view-panel';
export const dashboardTabId = (viewId: string) => `dashboard-tab-${viewId}`;

/** A tab is a link, which the browser follows on Enter; a tab answers to the space bar too. */
const openOnSpace = (event: KeyboardEvent<HTMLElement>) => {
  if (event.key !== ' ') return;
  event.preventDefault();
  event.currentTarget.click();
};

/** REQ-045 §3.10 — which dashboard and which of its views, each choice an address of its own, and their menus. */
export default function DashboardViewNav({
  focusTitle,
  ...management
}: {
  shown: ShownDashboardView;
  dashboards: UserDashboard[];
  /** The experience level's default layout: one of the starts of a new dashboard. */
  levelDefault: DashboardLayout;
  /** Why a widget is not available, and whether for a template, which the experience level does not narrow. */
  unavailableReason: (widgetKey: string, atEveryLevel: boolean) => string | null;
  /** An edit session is open: nothing is managed then, only looked at (§3.8). */
  locked: boolean;
  /** Called before the shown view may vanish by the user's own doing, and with `false` if it did not. */
  onLeaving: (leaving: boolean) => void;
  focusTitle: () => void;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { shown, dashboards } = management;
  const { dashboard, view } = shown;
  const { views } = dashboard;

  // UI-NFR-002 — the shown view is its tab, or the title when it has none.
  const selectedTab = useRef<HTMLAnchorElement>(null);
  const focusShown = useCallback(() => {
    if (selectedTab.current) selectedTab.current.focus();
    else focusTitle();
  }, [focusTitle]);

  return (
    <Box sx={{ mb: 2 }}>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1, minHeight: 48 }}>
        {dashboards.length > 1 && (
          <TextField
            select
            size="small"
            label={t('dashboard.views.dashboard')}
            value={dashboard.key}
            onChange={({ target }) => navigate(dashboardPath(target.value))}
            sx={{ flex: '1 1 200px', maxWidth: 360, minWidth: 0, '& .MuiInputBase-root': { minHeight: 48 } }}
            data-testid="dashboard-select"
          >
            {dashboards.map((d) => (
              <MenuItem key={d.key} value={d.key} sx={{ minHeight: 48, whiteSpace: 'normal' }}>
                {dashboardName(t, d)}
              </MenuItem>
            ))}
          </TextField>
        )}
        <Suspense fallback={<Skeleton variant="rounded" width={240} height={48} />}>
          <DashboardManagement {...management} focusShown={focusShown} />
        </Suspense>
      </Box>
      {views.length > 1 && (
        <Tabs
          value={view.view_id}
          variant="scrollable"
          allowScrollButtonsMobile
          aria-label={t('dashboard.views.tabs')}
          sx={{ mt: 1, borderBottom: 1, borderColor: 'divider', '& .MuiTabs-scrollButtons': { width: 48 } }}
          data-testid="dashboard-tabs"
        >
          {views.map((v) => (
            <Tab
              key={v.view_id}
              ref={v === view ? selectedTab : undefined}
              id={dashboardTabId(v.view_id)}
              value={v.view_id}
              label={viewName(t, dashboard, v)}
              component={RouterLink}
              to={dashboardPath(dashboard.key, v.view_id)}
              onKeyDown={openOnSpace}
              aria-controls={v === view ? DASHBOARD_PANEL_ID : undefined}
              sx={{ minHeight: 48, textTransform: 'none' }}
            />
          ))}
        </Tabs>
      )}
    </Box>
  );
}
