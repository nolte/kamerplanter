import type { KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import Box from '@mui/material/Box';
import MenuItem from '@mui/material/MenuItem';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import type { UserDashboard } from '@/api/types';
import { dashboardName, dashboardPath, viewName } from '@/lib/dashboardAddress';
import type { ShownDashboardView } from '@/store/slices/dashboardsSlice';

/** What the tabs switch; a tab names it, and is its name. */
export const DASHBOARD_PANEL_ID = 'dashboard-view-panel';
export const dashboardTabId = (viewId: string) => `dashboard-tab-${viewId}`;

/** A tab is a link, which the browser follows on Enter; a tab answers to the space bar too. */
const openOnSpace = (event: KeyboardEvent<HTMLElement>) => {
  if (event.key !== ' ') return;
  event.preventDefault();
  event.currentTarget.click();
};

/** REQ-045 §3.10 — which dashboard, and which of its views; each choice is an address of its own. */
export default function DashboardViewNav({
  shown,
  dashboards,
}: {
  shown: ShownDashboardView;
  dashboards: UserDashboard[];
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { dashboard, view } = shown;

  return (
    <Box sx={{ mb: 2 }}>
      {dashboards.length > 1 && (
        <TextField
          select
          size="small"
          label={t('dashboard.views.dashboard')}
          value={dashboard.key}
          onChange={({ target }) => navigate(dashboardPath(target.value))}
          sx={{ minWidth: 200, maxWidth: '100%', '& .MuiInputBase-root': { minHeight: 48 } }}
          data-testid="dashboard-select"
        >
          {dashboards.map((d) => (
            <MenuItem key={d.key} value={d.key} sx={{ minHeight: 48, whiteSpace: 'normal' }}>
              {dashboardName(t, d)}
            </MenuItem>
          ))}
        </TextField>
      )}
      {dashboard.views.length > 1 && (
        <Tabs
          value={view.view_id}
          variant="scrollable"
          allowScrollButtonsMobile
          aria-label={t('dashboard.views.tabs')}
          sx={{ borderBottom: 1, borderColor: 'divider' }}
          data-testid="dashboard-tabs"
        >
          {dashboard.views.map((v) => (
            <Tab
              key={v.view_id}
              id={dashboardTabId(v.view_id)}
              value={v.view_id}
              label={viewName(t, dashboard, v)}
              component={RouterLink}
              to={dashboardPath(dashboard.key, v.view_id)}
              onKeyDown={openOnSpace}
              aria-controls={v.view_id === view.view_id ? DASHBOARD_PANEL_ID : undefined}
              sx={{ minHeight: 48, textTransform: 'none' }}
            />
          ))}
        </Tabs>
      )}
    </Box>
  );
}
