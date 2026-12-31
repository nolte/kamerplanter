import { nanoid } from '@reduxjs/toolkit';
import type { DashboardChange, DashboardChangeResult, NewDashboardView } from '@/api/endpoints/dashboards';
import type { DashboardLayout, DashboardView, UserDashboard } from '@/api/types';
import { migrateLayout } from '@/config/dashboardWidgetCatalog';
import { MAX_DASHBOARDS, MAX_VIEWS } from '@/lib/dashboardAddress';
import { LEGACY_LAYOUT_KEY as LEGACY_KEY, LOCAL_DASHBOARDS_KEY as KEY } from '@/lib/localDashboards';
import { validWidgetConfig } from '@/lib/widgetConfig';

/**
 * REQ-045 §3.7 — the dashboards of an anonymous Light-mode user in localStorage, in the same shape the server
 * stores them, plus the one-time personalization coachmark flag (U-005).
 */

/** How many dashboards the last take-over left here, as told to the user. */
const LEFT_KEY = 'kp-dashboards-left';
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

/** The limits of an account (REQ-045 §2.1), so everything made here can be taken over. */

/** A refusal with the server's `error_code`, which `errorKey` turns into the same text. */
function refusal(code: string): Error {
  return Object.assign(new Error(code), { code });
}

function newView({ name, layout }: NewDashboardView): DashboardView {
  return { view_id: nanoid(), name, revision: 1, layout };
}

/** The entries in the order of *keys*, which must name each of them exactly once. */
function inOrder<Entry>(entries: Entry[], keyOf: (entry: Entry) => string, keys: string[]): Entry[] {
  const ordered = keys.flatMap((key) => entries.find((entry) => keyOf(entry) === key) ?? []);
  if (keys.length !== entries.length || new Set(ordered).size !== entries.length) {
    throw refusal('DASHBOARD_STRUCTURE_CONFLICT');
  }
  return ordered;
}

/**
 * Create, name, order, copy, reset or delete dashboards and views in this browser: the rules of the server
 * (REQ-045 §3.2), refused with its codes. Storing includes the derived first dashboard (§2.2).
 */
export function changeLocalDashboards(change: DashboardChange): DashboardChangeResult {
  let dashboards = readLocalDashboards();
  const find = (key: string) => {
    const dashboard = dashboards.find((d) => d.key === key);
    if (!dashboard) throw refusal('ENTITY_NOT_FOUND');
    return dashboard;
  };
  const findView = (dashboard: UserDashboard, viewId: string) => {
    const view = dashboard.views.find((v) => v.view_id === viewId);
    if (!view) throw refusal('ENTITY_NOT_FOUND');
    return view;
  };
  const append = (name: string | null, views: NewDashboardView[]) => {
    if (dashboards.length >= MAX_DASHBOARDS) throw refusal('DASHBOARD_LIMIT_REACHED');
    const added: UserDashboard = {
      key: nanoid(),
      schema_version: 3,
      name,
      order: 0,
      is_default: false,
      views: views.map(newView),
      created_at: null,
      updated_at: null,
    };
    dashboards.push(added);
    return added;
  };
  const appendView = (dashboard: UserDashboard, view: NewDashboardView) => {
    if (dashboard.views.length >= MAX_VIEWS) throw refusal('DASHBOARD_VIEW_LIMIT_REACHED');
    dashboard.views.push(newView(view));
    return dashboard;
  };

  let dashboard: UserDashboard | undefined;
  switch (change.type) {
    case 'create':
      dashboard = append(change.name, change.views);
      break;
    case 'duplicate':
      dashboard = append(change.name, find(change.key).views);
      break;
    case 'update': {
      dashboard = find(change.key);
      if (change.name !== undefined) dashboard.name = change.name;
      if (change.isDefault) for (const other of dashboards) other.is_default = other.key === change.key;
      if (change.views) {
        const names = new Map(change.views.map((v) => [v.view_id, v.name]));
        dashboard.views = inOrder(dashboard.views, (v) => v.view_id, change.views.map((v) => v.view_id));
        for (const view of dashboard.views) view.name = names.get(view.view_id) ?? null;
      }
      break;
    }
    case 'order':
      dashboards = inOrder(dashboards, (d) => d.key, change.keys);
      break;
    case 'delete':
      find(change.key);
      if (dashboards.length === 1) throw refusal('LAST_DASHBOARD');
      dashboards = dashboards.filter((d) => d.key !== change.key);
      if (!dashboards.some((d) => d.is_default)) dashboards[0].is_default = true;
      break;
    case 'reset': {
      dashboard = find(change.key);
      const [first] = dashboard.views;
      dashboard.views = [{ ...first, layout: null, revision: first.revision + 1 }];
      break;
    }
    case 'createView':
      dashboard = appendView(find(change.key), change.view);
      break;
    case 'duplicateView': {
      const original = find(change.key);
      dashboard = appendView(original, { name: change.name, layout: findView(original, change.viewId).layout });
      break;
    }
    case 'deleteView':
      dashboard = find(change.key);
      findView(dashboard, change.viewId);
      if (dashboard.views.length === 1) throw refusal('LAST_DASHBOARD_VIEW');
      dashboard.views = dashboard.views.filter((v) => v.view_id !== change.viewId);
      break;
  }
  dashboards.forEach((d, order) => (d.order = order));
  localStorage.setItem(KEY, JSON.stringify(dashboards));
  return { items: dashboards, dashboard };
}

// ── Take-over into an account (§3.7) ──────────────────────────────────

/** Whether there is nothing in the dashboard that could get lost: one view, no layout, no names. */
export function isUntouched({ name, views }: UserDashboard): boolean {
  return name === null && views.length === 1 && views[0].name === null && views[0].layout === null;
}

/** Forget a dashboard the account holds now. */
export function removeLocalDashboard(key: string): void {
  const rest = readLocalDashboards().filter((d) => d.key !== key);
  if (rest.every(isUntouched)) {
    localStorage.removeItem(KEY);
    localStorage.removeItem(LEGACY_KEY);
  } else {
    localStorage.setItem(KEY, JSON.stringify(rest));
  }
}

/** Whether the user has to be told that *left* dashboards stay here. Not again at every start for the same ones. */
export function shouldReportLeftDashboards(left: number): boolean {
  const told = localStorage.getItem(LEFT_KEY);
  if (left === 0) localStorage.removeItem(LEFT_KEY);
  else localStorage.setItem(LEFT_KEY, String(left));
  return left > 0 && told !== String(left);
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
