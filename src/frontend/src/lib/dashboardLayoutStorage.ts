import type { DashboardLayout, UserDashboard } from '@/api/types';
import { migrateLayout } from '@/config/dashboardWidgetCatalog';
import { validWidgetConfig } from '@/lib/widgetConfig';

/**
 * REQ-045 §3.7 — the dashboards of an anonymous Light-mode user in localStorage, in the same shape the server
 * stores them, plus the one-time personalization coachmark flag (U-005).
 */

const KEY = 'kp-dashboards';
/** The single layout of before REQ-045 v2.0. Only read, and removed once an account has taken the dashboards over. */
const LEGACY_KEY = 'kp-dashboard-layout';
const HINT_KEY = 'dashboard_personalization_hint_dismissed';

function readJson(key: string): unknown {
  try {
    return JSON.parse(localStorage.getItem(key) ?? 'null');
  } catch {
    return null;
  }
}

function isDashboard(value: unknown): value is UserDashboard {
  const views = (value as UserDashboard | null)?.views;
  return Array.isArray(views) && views.length > 0;
}

/** A stored layout as this version reads it: v1 shape converted, config values its schema refuses left out (§3.3a). */
function readable(raw: unknown): DashboardLayout | null {
  const layout = migrateLayout(raw);
  if (!layout) return null;
  return {
    ...layout,
    widgets: layout.widgets.map((w) => ({ ...w, config: validWidgetConfig(w.widget_key, w.config ?? {}) })),
  };
}

/** The local dashboards; without stored ones, the first one derived from the former layout. Never writes (§2.2). */
export function readLocalDashboards(): UserDashboard[] {
  const stored = readJson(KEY);
  if (Array.isArray(stored) && stored.length > 0 && stored.every(isDashboard)) {
    return stored.map((d) => ({ ...d, views: d.views.map((v) => ({ ...v, layout: readable(v.layout) })) }));
  }
  return [
    {
      key: 'local',
      schema_version: 3,
      name: null,
      order: 0,
      is_default: true,
      views: [{ view_id: 'view-1', name: null, revision: 0, layout: readable(readJson(LEGACY_KEY)) }],
      created_at: null,
      updated_at: null,
    },
  ];
}

/**
 * Write one view's layout, made on top of `baseRevision`. `null` when the view moved on meanwhile (another tab) —
 * the local form of the server's 409. A storage that refuses the write throws, so the caller can say so.
 */
export function writeLocalDashboardView(
  dashboardKey: string,
  viewId: string,
  layout: DashboardLayout | null,
  baseRevision: number,
): UserDashboard | null {
  const dashboards = readLocalDashboards();
  const dashboard = dashboards.find((d) => d.key === dashboardKey);
  const view = dashboard?.views.find((v) => v.view_id === viewId);
  if (!dashboard || !view || view.revision !== baseRevision) return null;
  view.layout = layout;
  view.revision += 1;
  localStorage.setItem(KEY, JSON.stringify(dashboards));
  return dashboard;
}

export function clearLocalDashboards(): void {
  try {
    localStorage.removeItem(KEY);
    localStorage.removeItem(LEGACY_KEY);
  } catch {
    // ignore
  }
}

// ── First-use coachmark (U-005) ──────────────────────────────────────
export function isPersonalizationHintDismissed(): boolean {
  try {
    return localStorage.getItem(HINT_KEY) === 'true';
  } catch {
    return true; // storage unavailable → don't nag
  }
}

export function dismissPersonalizationHint(): void {
  try {
    localStorage.setItem(HINT_KEY, 'true');
  } catch {
    // ignore
  }
}
