import { useEffect, useMemo, useRef, useCallback } from 'react';

import { captureHandledError } from '@/observability/errorTracking';
import { useAppSelector, useAppDispatch } from '@/store/hooks';
import { useExpertiseLevel } from '@/hooks/useExpertiseLevel';
import { useModuleVisibility } from '@/hooks/useModuleVisibility';
import {
  fetchDashboards,
  saveDashboardLayout,
  shownDashboardView,
} from '@/store/slices/dashboardsSlice';
import {
  resolveDefaultLayout,
  migrateLayout,
  widgetDefinition,
} from '@/config/dashboardWidgetCatalog';
import type { DashboardAddress } from '@/lib/dashboardAddress';
import type { DashboardLayout, DashboardWidgetCatalogEntry, UserDashboard } from '@/api/types';

const DEBOUNCE_MS = 500;
const NO_DASHBOARDS: UserDashboard[] = [];

/**
 * REQ-045 — effective dashboard layout + availability resolution.
 *
 * Loads the user's dashboards of the active tenant when they are not loaded yet
 * and combines the layout of the view at *address* (or the experience-level default
 * when it has none) with the server-authoritative widget catalog (REQ-042/024/027
 * gating) and the client-side module visibility. Returns a `useMemo`-stabilized
 * object (hook convention).
 */
export function useDashboardLayout(address: DashboardAddress = {}) {
  const dispatch = useAppDispatch();
  const { level } = useExpertiseLevel();
  const { isModuleVisible, isModuleDisabled, isSmartHomeEnabled } = useModuleVisibility();
  const dashboards = useAppSelector((s) => s.dashboards);
  const status = dashboards?.status ?? 'idle';
  const items = dashboards?.items;
  const { dashboardKey: addressedDashboard, viewId: addressedView } = address;
  const shown = useMemo(
    () => (items ? shownDashboardView(items, { dashboardKey: addressedDashboard, viewId: addressedView }) : null),
    [items, addressedDashboard, addressedView],
  );
  const stored = shown?.view.layout ?? null;
  const dashboardKey = shown?.dashboard.key;
  const viewId = shown?.view.view_id;
  const catalog = useAppSelector((s) => s.dashboard.catalog);
  const catalogLoaded = useAppSelector((s) => s.dashboard.catalogLoaded);

  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // `idle` again after a sign-out or a tenant switch: another tenant has other dashboards.
  const reload = useCallback(() => void dispatch(fetchDashboards()), [dispatch]);
  useEffect(() => {
    if (status === 'idle') reload();
  }, [status, reload]);

  /**
   * Every save names the view of the render it comes from. The garden may change before it is made (a debounced
   * one, a dialog left open): the store then refuses it instead of writing into the other garden's dashboard.
   */
  const store = useCallback(
    async (layout: DashboardLayout | null) => {
      if (!dashboardKey || !viewId) throw new Error('No dashboard is loaded');
      await dispatch(saveDashboardLayout({ layout, dashboardKey, viewId })).unwrap();
    },
    [dispatch, dashboardKey, viewId],
  );

  // The store has put the last stored layout back already; nobody waits for the answer here.
  const storeInBackground = useCallback(
    (layout: DashboardLayout | null) => void store(layout).catch((err: unknown) => captureHandledError(err)),
    [store],
  );

  const persist = useCallback(
    (layout: DashboardLayout | null, options?: { debounce?: boolean }) => {
      if (timer.current) {
        clearTimeout(timer.current);
        timer.current = null;
      }
      if (options?.debounce) {
        timer.current = setTimeout(() => {
          storeInBackground(layout);
          timer.current = null;
        }, DEBOUNCE_MS);
        return;
      }
      storeInBackground(layout);
    },
    [storeInBackground],
  );

  /**
   * Saves now and tells the caller how it went: the promise rejects when the
   * write fails (#3371). `persist` stays fire-and-forget for callers that have
   * nothing to keep open; the store rolls a failed write back either way.
   */
  const save = useCallback(
    async (layout: DashboardLayout | null): Promise<void> => {
      if (timer.current) {
        clearTimeout(timer.current);
        timer.current = null;
      }
      await store(layout);
    },
    [store],
  );

  return useMemo(() => {
    const catalogByKey = new Map<string, DashboardWidgetCatalogEntry>(catalog.map((e) => [e.widget_key, e]));
    const availableKeys = new Set(
      catalog.filter((e) => e.available).map((e) => e.widget_key),
    );

    const isCustomized = stored != null;
    const levelDefault = resolveDefaultLayout(level, catalogLoaded ? availableKeys : undefined);
    const layout: DashboardLayout = migrateLayout(stored) ?? levelDefault;

    /** Why a widget is not available (i18n key), or `null` when it is: this
     *  version does not know it, the server refuses it, smart home is off (#587)
     *  or its module is hidden (REQ-042). Before the catalog loads we stay
     *  optimistic (O-001 parallel load) so rendering is not blocked.
     *  `atEveryLevel`: the widget came with a template, where only a module hidden
     *  explicitly counts, not the experience level (REQ-042 §1.1). */
    const widgetUnavailableReason = (widgetKey: string, atEveryLevel = false): string | null => {
      const def = widgetDefinition(widgetKey);
      if (!def) return 'dashboard.gate.unknownWidget';
      const entry = catalogByKey.get(widgetKey);
      if (entry && !entry.available) return entry.unavailable_reason ?? 'dashboard.gate.moduleHidden';
      if (def.requiresSmartHome && !isSmartHomeEnabled) return 'dashboard.gate.smartHomeOff';
      const module = def.requiredModule;
      if (module && (atEveryLevel ? isModuleDisabled(module) : !isModuleVisible(module))) {
        return 'dashboard.gate.moduleHidden';
      }
      return null;
    };
    const isWidgetRenderable = (widgetKey: string, atEveryLevel?: boolean): boolean =>
      widgetUnavailableReason(widgetKey, atEveryLevel) === null;

    const activeWidgets = layout.widgets.filter((w) => isWidgetRenderable(w.widget_key, w.shown_at_every_level));

    return {
      layout,
      /** The experience level's default, which a view without a layout of its own shows. */
      levelDefault,
      isCustomized,
      catalog,
      catalogByKey,
      catalogLoaded,
      availableKeys,
      /** Which view is shown; `null` while none is loaded. Another value: another dashboard, another garden. */
      viewKey: dashboardKey && viewId ? `${dashboardKey}/${viewId}` : null,
      /** The dashboard and the view at the address; `null` while they are loading and when there is no such view. */
      shown,
      dashboards: items ?? NO_DASHBOARDS,
      status,
      reload,
      widgetUnavailableReason,
      isWidgetRenderable,
      activeWidgets,
      persist,
      save,
    };
  }, [shown, items, dashboardKey, viewId, status, reload, stored, catalog, catalogLoaded, level, isModuleVisible, isModuleDisabled, isSmartHomeEnabled, persist, save]);
}
