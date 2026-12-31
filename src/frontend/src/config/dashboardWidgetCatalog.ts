import type { ExperienceLevel, DashboardLayout, WidgetPlacement } from '@/api/types';
import type { ModuleKey } from '@/config/moduleCatalog';
import contract from '@/contracts/dashboard-widgets.json';

/**
 * REQ-045 — the dashboard widget catalog.
 *
 * The metadata of every widget comes from `contracts/dashboard-widgets.json`, the one source the backend is held
 * against too (REQ-045 §3.3a); this module adds what only the UI knows (labels, navigation target). Availability
 * (module/light-mode gating) is server-authoritative and layered on top at runtime (`useDashboardLayout`).
 */

export type WidgetKey = keyof typeof contract.widgets;

/** The rule for one configuration value of a widget; every value is optional. */
export interface WidgetConfigRule {
  type: 'string' | 'integer' | 'boolean';
  max_length?: number;
  minimum?: number;
  maximum?: number;
  /** The only values allowed; the dialog offers them for choosing. */
  choices?: (string | number)[];
  /** What applies without the setting. */
  default?: string | number | boolean;
  /** `location`: the key of a location; it may have been deleted since. */
  format?: 'location';
}

interface ContractWidget {
  category: string;
  default_level: ExperienceLevel;
  default_size: WidgetSize;
  min_size: WidgetSize;
  max_size: WidgetSize;
  required_module: ModuleKey | null;
  requires_smart_home: boolean;
  config_schema: Record<string, WidgetConfigRule>;
}

export interface WidgetSize {
  w: number;
  h: number;
}

export interface DashboardWidgetDefinition {
  key: WidgetKey;
  /** i18n key for the label, e.g. 'dashboard.widgets.tasks_today.label' */
  labelKey: string;
  /** i18n key for the explanatory description in the settings tab (UI-NFR-011) */
  descriptionKey: string;
  /** Grouping in the settings tab */
  category: string;
  /** Default set membership (REQ-021) */
  defaultLevel: ExperienceLevel;
  defaultSize: WidgetSize;
  minSize: WidgetSize;
  maxSize: WidgetSize;
  /** Gated via REQ-042; null = bound to core (always visible) */
  requiredModule: ModuleKey | null;
  /**
   * Issue #587 — widget surfaces sensor/actuator data (monitoring/telemetry) and
   * is additionally gated behind the per-user `smart_home_enabled` toggle. When
   * smart home is off the widget is neither rendered nor offered in the picker.
   */
  requiresSmartHome: boolean;
  configSchema: Record<string, WidgetConfigRule>;
  /** true → offers a per-widget config dialog */
  hasConfig: boolean;
  /**
   * Panel-level navigation target (issue #439). When set, the whole widget panel
   * becomes a link to this route in read-only mode (gated by module visibility,
   * REQ-042). null/undefined → the panel is non-interactive (read-only overview).
   */
  navigateTo?: string;
}

/** Grid columns per breakpoint (UI-NFR-001): Desktop / Tablet / Mobile. */
export const GRID_COLS_BY_BREAKPOINT = { lg: 12, md: 8, sm: 4 } as const;
export const DASHBOARD_LAYOUT_SCHEMA_VERSION = 2;

/** The page a widget panel links to (issue #439). A widget without an entry is a read-only overview. */
const NAVIGATE_TO: Partial<Record<WidgetKey, string>> = {
  tasks_today: '/aufgaben/queue',
  care_reminders: '/aufgaben/queue',
  active_plants_summary: '/pflanzen/plant-instances',
  onboarding_progress: '/onboarding',
  harvest_forecast: '/ernte/batches',
  winter_protection: '/ueberwinterung/profile',
  ipm_alerts: '/pflanzenschutz/pests',
  next_calendar_events: '/kalender',
  phase_timeline: '/phasen/ablaeufe',
  plant_grid: '/pflanzen/plant-instances',
  tank_status: '/standorte/tanks',
};

function define(key: WidgetKey, widget: ContractWidget): DashboardWidgetDefinition {
  return {
    key,
    labelKey: `dashboard.widgets.${key}.label`,
    descriptionKey: `dashboard.widgets.${key}.description`,
    category: widget.category,
    defaultLevel: widget.default_level,
    defaultSize: widget.default_size,
    minSize: widget.min_size,
    maxSize: widget.max_size,
    requiredModule: widget.required_module,
    requiresSmartHome: widget.requires_smart_home,
    configSchema: widget.config_schema,
    hasConfig: Object.keys(widget.config_schema).length > 0,
    navigateTo: NAVIGATE_TO[key],
  };
}

export const dashboardWidgetCatalog = Object.fromEntries(
  Object.entries(contract.widgets).map(([key, widget]) => [
    key,
    define(key as WidgetKey, widget as unknown as ContractWidget),
  ]),
) as Record<WidgetKey, DashboardWidgetDefinition>;

const definitions = new Map<string, DashboardWidgetDefinition>(Object.entries(dashboardWidgetCatalog));

/** The definition of a stored `widget_key`; `undefined` for a widget this version does not know (REQ-045 §3.6). */
export function widgetDefinition(widgetKey: string): DashboardWidgetDefinition | undefined {
  return definitions.get(widgetKey);
}

/** i18n key of a stored widget's name, also for one this version does not know. */
export function widgetLabelKey(widgetKey: string): string {
  return widgetDefinition(widgetKey)?.labelKey ?? 'dashboard.unknownWidget';
}

/** Ordered list of categories for grouping in the settings tab. */
export const WIDGET_CATEGORIES: string[] = ['essentials', 'insights', 'cultivation', 'monitoring'];

/**
 * REQ-021 — default widget set per experience level. Higher levels are
 * additive (each includes all widgets of the levels below it).
 */
const BEGINNER_WIDGETS: WidgetKey[] = [
  'quick_actions',
  'tasks_today',
  'care_reminders',
  'active_plants_summary',
  'plant_grid',
  'daily_tip',
  'winter_protection',
  'weather_forecast',
  'onboarding_progress',
];
const INTERMEDIATE_WIDGETS: WidgetKey[] = [
  ...BEGINNER_WIDGETS,
  'ipm_alerts',
  'harvest_forecast',
  'next_calendar_events',
  'community_activity',
];
const EXPERT_WIDGETS: WidgetKey[] = [
  ...INTERMEDIATE_WIDGETS,
  'tank_status',
  'phase_timeline',
];

export const DEFAULT_WIDGETS_BY_LEVEL: Record<ExperienceLevel, WidgetKey[]> = {
  beginner: BEGINNER_WIDGETS,
  intermediate: INTERMEDIATE_WIDGETS,
  expert: EXPERT_WIDGETS,
};

let instanceCounter = 0;
/** Unique instance id for a *newly user-added* widget. NOT for the derived
 *  default layout — that must use deterministic ids (see resolveDefaultLayout)
 *  so re-deriving it across renders keeps stable React keys. */
export function newInstanceId(): string {
  instanceCounter += 1;
  return `w-${instanceCounter.toString(36)}-${Math.floor(performance.now()).toString(36)}`;
}

/** Place widgets row by row, in their order, into the 12-column ``lg`` grid. */
export function packWidgets(widgets: { instance_id: string; size: WidgetSize }[]): WidgetPlacement[] {
  const cols = GRID_COLS_BY_BREAKPOINT.lg;
  let x = 0;
  let y = 0;
  let rowHeight = 0;
  return widgets.map(({ instance_id, size }) => {
    const w = Math.min(size.w, cols);
    if (x + w > cols) {
      x = 0;
      y += rowHeight;
      rowHeight = 0;
    }
    const placement = { instance_id, x, y, w, h: size.h };
    x += w;
    rowHeight = Math.max(rowHeight, size.h);
    return placement;
  });
}

/**
 * The default layout of an experience level: its widgets in their ``defaultSize``,
 * packed by {@link packWidgets}. Produces a full layout (widgets + lg placements);
 * md/sm are left empty and derived client-side from lg by react-grid-layout.
 *
 * ``availableKeys`` (when provided) filters out server-unavailable widgets so a
 * fresh default never renders a gated widget.
 */
export function resolveDefaultLayout(level: ExperienceLevel, availableKeys?: ReadonlySet<string>): DashboardLayout {
  const keys = DEFAULT_WIDGETS_BY_LEVEL[level].filter((k) => !availableKeys || availableKeys.has(k));

  // Deterministic ids: re-deriving the default across renders yields identical
  // React keys, so widgets reconcile instead of remounting (no dispatch loop).
  const widgets = keys.map((key) => ({ instance_id: `d-${key}`, widget_key: key, config: {} }));
  const lg = packWidgets(widgets.map(({ instance_id }, i) => ({ instance_id, size: dashboardWidgetCatalog[keys[i]].defaultSize })));
  return { schema_version: DASHBOARD_LAYOUT_SCHEMA_VERSION, widgets, placements: { lg } };
}

/**
 * Migrate a possibly-v1 layout (schema_version 1 with widgets[].x/y/w/h and a
 * top-level ``columns``) to the v2 shape. Tolerant: unknown shapes fall back to
 * an empty layout. Idempotent for already-v2 layouts.
 */
export function migrateLayout(raw: unknown): DashboardLayout | null {
  if (!raw || typeof raw !== 'object') return null;
  const layout = raw as Record<string, unknown>;
  const widgets = Array.isArray(layout.widgets) ? (layout.widgets as Record<string, unknown>[]) : [];

  // Already v2: has a placements map.
  if (layout.placements && typeof layout.placements === 'object' && !Array.isArray(layout.placements)) {
    return {
      schema_version: DASHBOARD_LAYOUT_SCHEMA_VERSION,
      widgets: widgets.map((w, i) => ({
        instance_id: String(w.instance_id ?? `m-${w.widget_key}-${i}`),
        widget_key: String(w.widget_key),
        config: (w.config as Record<string, unknown>) ?? {},
        ...(w.shown_at_every_level === true ? { shown_at_every_level: true } : {}),
      })),
      placements: layout.placements as DashboardLayout['placements'],
    };
  }

  // v1: positions live on the widgets themselves → read them as lg placements.
  const lg: WidgetPlacement[] = [];
  const migratedWidgets = widgets.map((w, i) => {
    // Deterministic fallback id (stable React keys across renders).
    const instanceId = String(w.instance_id ?? `m-${w.widget_key}-${i}`);
    if (typeof w.x === 'number' && typeof w.y === 'number') {
      lg.push({
        instance_id: instanceId,
        x: w.x as number,
        y: w.y as number,
        w: (w.w as number) ?? 4,
        h: (w.h as number) ?? 4,
      });
    }
    return {
      instance_id: instanceId,
      widget_key: String(w.widget_key),
      config: (w.config as Record<string, unknown>) ?? {},
    };
  });

  return {
    schema_version: DASHBOARD_LAYOUT_SCHEMA_VERSION,
    widgets: migratedWidgets,
    placements: lg.length ? { lg } : {},
  };
}

/**
 * Derive placements for a breakpoint. A breakpoint with its own placements
 * wins; otherwise fall back to lg (react-grid-layout auto-stacks narrower
 * breakpoints from lg). Widgets present in ``widgets`` but missing a placement
 * are appended in a single stacked column so nothing is ever dropped.
 */
export function placementsForBreakpoint(
  layout: DashboardLayout,
  breakpoint: 'lg' | 'md' | 'sm',
): WidgetPlacement[] {
  const own = layout.placements[breakpoint];
  const base = own && own.length ? own : (layout.placements.lg ?? []);
  const placed = new Set(base.map((p) => p.instance_id));
  const maxY = base.reduce((m, p) => Math.max(m, p.y + p.h), 0);
  const appended: WidgetPlacement[] = [];
  let y = maxY;
  for (const w of layout.widgets) {
    if (!placed.has(w.instance_id)) {
      appended.push({ instance_id: w.instance_id, x: 0, y, w: 4, h: 4 });
      y += 4;
    }
  }
  return [...base, ...appended];
}
