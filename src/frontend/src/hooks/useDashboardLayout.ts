import { useEffect, useMemo, useRef, useCallback } from 'react';

import { useAppSelector, useAppDispatch } from '@/store/hooks';
import { useExpertiseLevel } from '@/hooks/useExpertiseLevel';
import { useModuleVisibility } from '@/hooks/useModuleVisibility';
import {
  fetchDashboards,
  saveDashboardLayout,
  shownDashboardView,
} from '@/store/slices/userPreferencesSlice';
import {
  resolveDefaultLayout,
  migrateLayout,
  widgetDefinition,
} from '@/config/dashboardWidgetCatalog';
import type { DashboardLayout, DashboardWidgetCatalogEntry } from '@/api/types';

const DEBOUNCE_MS = 500;

/**
 * REQ-045 — effective dashboard layout + availability resolution.
 *
 * Loads the user's dashboards of the active tenant when they are not loaded yet
 * and combines the layout of the shown view (or the experience-level default
 * when it has none) with the server-authoritative widget catalog (REQ-042/024/027
 * gating) and the client-side module visibility. Returns a `useMemo`-stabilized
 * object (hook convention).
 */
export function useDashboardLayout() {
  const dispatch = useAppDispatch();
  const { level } = useExpertiseLevel();
  const { isModuleVisible, isSmartHomeEnabled } = useModuleVisibility();
  const dashboards = useAppSelector((s) => s.userPreferences.dashboards);
  const status = dashboards?.status ?? 'idle';
  const stored = dashboards ? (shownDashboardView(dashboards.items)?.view.layout ?? null) : null;
  const catalog = useAppSelector((s) => s.dashboard.catalog);
  const catalogLoaded = useAppSelector((s) => s.dashboard.catalogLoaded);

  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // `idle` again after a sign-out or a tenant switch: another tenant has other dashboards.
  const reload = useCallback(() => void dispatch(fetchDashboards()), [dispatch]);
  useEffect(() => {
    if (status === 'idle') reload();
  }, [status, reload]);

  const persist = useCallback(
    (layout: DashboardLayout | null, options?: { debounce?: boolean }) => {
      if (timer.current) {
        clearTimeout(timer.current);
        timer.current = null;
      }
      if (options?.debounce) {
        timer.current = setTimeout(() => {
          void dispatch(saveDashboardLayout(layout));
          timer.current = null;
        }, DEBOUNCE_MS);
        return;
      }
      void dispatch(saveDashboardLayout(layout));
    },
    [dispatch],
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
      await dispatch(saveDashboardLayout(layout)).unwrap();
    },
    [dispatch],
  );

  const reset = useCallback(() => persist(null), [persist]);

  return useMemo(() => {
    const catalogByKey = new Map<string, DashboardWidgetCatalogEntry>(catalog.map((e) => [e.widget_key, e]));
    const availableKeys = new Set(
      catalog.filter((e) => e.available).map((e) => e.widget_key),
    );

    const isCustomized = stored != null;
    const layout: DashboardLayout =
      migrateLayout(stored) ?? resolveDefaultLayout(level, catalogLoaded ? availableKeys : undefined);

    /** Why a widget is not available (i18n key), or `null` when it is: this
     *  version does not know it, the server refuses it, smart home is off (#587)
     *  or its module is hidden (REQ-042). Before the catalog loads we stay
     *  optimistic (O-001 parallel load) so rendering is not blocked. */
    const widgetUnavailableReason = (widgetKey: string): string | null => {
      const def = widgetDefinition(widgetKey);
      if (!def) return 'dashboard.gate.unknownWidget';
      const entry = catalogByKey.get(widgetKey);
      if (entry && !entry.available) return entry.unavailable_reason ?? 'dashboard.gate.moduleHidden';
      if (def.requiresSmartHome && !isSmartHomeEnabled) return 'dashboard.gate.smartHomeOff';
      if (def.requiredModule && !isModuleVisible(def.requiredModule)) return 'dashboard.gate.moduleHidden';
      return null;
    };
    const isWidgetRenderable = (widgetKey: string): boolean => widgetUnavailableReason(widgetKey) === null;

    const activeWidgets = layout.widgets.filter((w) => isWidgetRenderable(w.widget_key));

    return {
      layout,
      isCustomized,
      catalog,
      catalogByKey,
      catalogLoaded,
      availableKeys,
      status,
      reload,
      widgetUnavailableReason,
      isWidgetRenderable,
      activeWidgets,
      persist,
      save,
      reset,
    };
  }, [status, reload, stored, catalog, catalogLoaded, level, isModuleVisible, isSmartHomeEnabled, persist, save, reset]);
}
