import type { DashboardLayout } from '@/api/types';
import {
  DASHBOARD_LAYOUT_SCHEMA_VERSION,
  dashboardWidgetCatalog,
  newInstanceId,
  packWidgets,
  type WidgetKey,
  type WidgetSize,
} from '@/config/dashboardWidgetCatalog';
import contract from '@/contracts/dashboard-templates.json';
import { MAX_DASHBOARD_NAME_LENGTH } from '@/lib/dashboardAddress';

/**
 * REQ-045 §3.11 — the templates a new dashboard can start with, worded by `dashboard.views.starts.<key>`. Only the
 * create dialog imports this module, so the start of the app does not load it (UI-NFR-003).
 */
export type DashboardTemplateKey = 'houseplants' | 'balcony' | 'vegetable_garden' | 'greenhouse' | 'hydroponics';

interface DashboardTemplate {
  key: DashboardTemplateKey;
  widgets: { widget_key: WidgetKey; config: Record<string, unknown>; size?: WidgetSize }[];
}

export const DASHBOARD_TEMPLATES = contract.templates as DashboardTemplate[];

export interface LeftOutWidget {
  widgetKey: WidgetKey;
  /** i18n key of the reason. */
  reasonKey: string;
}

/**
 * The layout a dashboard from *template* begins with, and what it does without. The user chose the template on purpose,
 * so its widgets stay visible at every experience level (REQ-042 §1.1).
 */
export function resolveTemplate(
  template: DashboardTemplate,
  unavailableReason: (widgetKey: string) => string | null,
): { layout: DashboardLayout; leftOut: LeftOutWidget[] } {
  const leftOut: LeftOutWidget[] = [];
  const shown = template.widgets.filter(({ widget_key }) => {
    const reasonKey = unavailableReason(widget_key);
    if (reasonKey) leftOut.push({ widgetKey: widget_key, reasonKey });
    return !reasonKey;
  });
  const widgets = shown.map(({ widget_key, config }) => ({
    instance_id: newInstanceId(),
    widget_key,
    config: { ...config },
    shown_at_every_level: true,
  }));
  const lg = packWidgets(
    widgets.map(({ instance_id }, i) => ({
      instance_id,
      size: shown[i].size ?? dashboardWidgetCatalog[shown[i].widget_key].defaultSize,
    })),
  );
  return { layout: { schema_version: DASHBOARD_LAYOUT_SCHEMA_VERSION, widgets, placements: { lg } }, leftOut };
}

/** *name*, or with the first free number behind it when a dashboard is called that already. */
export function freeName(name: string, taken: readonly (string | null)[]): string {
  const numbered = (n: number) => (n === 1 ? name : `${name} ${n}`);
  let n = 1;
  while (taken.includes(numbered(n))) n += 1;
  return numbered(n).slice(0, MAX_DASHBOARD_NAME_LENGTH);
}
