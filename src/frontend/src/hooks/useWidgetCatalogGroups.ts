import { useMemo } from 'react';
import {
  dashboardWidgetCatalog,
  WIDGET_CATEGORIES,
  type DashboardWidgetDefinition,
} from '@/config/dashboardWidgetCatalog';
import { useSmartHomeEnabled } from '@/hooks/useSmartHomeEnabled';

/** The widgets a user can add, by category. */
export function useWidgetCatalogGroups(): { category: string; widgets: DashboardWidgetDefinition[] }[] {
  const { isSmartHomeEnabled } = useSmartHomeEnabled();
  return useMemo(
    () =>
      WIDGET_CATEGORIES.map((category) => ({
        category,
        widgets: Object.values(dashboardWidgetCatalog).filter(
          (w) =>
            w.category === category &&
            // Issue #587: hide sensor/monitoring widgets from the picker entirely
            // while smart home is off (AC: "weder gerendert noch im Picker").
            (!w.requiresSmartHome || isSmartHomeEnabled),
        ),
      })).filter((group) => group.widgets.length > 0),
    [isSmartHomeEnabled],
  );
}
