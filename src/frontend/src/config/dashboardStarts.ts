import type { DashboardLayout } from '@/api/types';
import type { DashboardTemplateKey } from '@/config/dashboardTemplates';
import { DASHBOARD_LAYOUT_SCHEMA_VERSION } from '@/config/dashboardWidgetCatalog';

/**
 * What a new dashboard or view can begin with (REQ-045 §3.10); a dashboard also with a template (§3.11). The create dialog offers this list in this order, worded
 * by `dashboard.views.starts.<key>`.
 */
export const DASHBOARD_STARTS = [
  /** A copy of the experience level's default: a later change of the level leaves it as it is. */
  { key: 'default', layout: (levelDefault: DashboardLayout) => levelDefault },
  {
    key: 'empty',
    layout: (): DashboardLayout => ({
      schema_version: DASHBOARD_LAYOUT_SCHEMA_VERSION,
      widgets: [],
      placements: {},
    }),
  },
] as const;

export type DashboardStart = (typeof DASHBOARD_STARTS)[number]['key'] | DashboardTemplateKey;
