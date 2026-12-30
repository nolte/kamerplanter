import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { DashboardWidgetInstance } from '@/api/types';
import { widgetLabelKey } from '@/config/dashboardWidgetCatalog';

/**
 * REQ-045 §3.8 — what each widget of a view is called. Several of the same are numbered in the order of `widgets`, so
 * rearranging them does not rename them.
 */
export function useWidgetLabel(widgets: DashboardWidgetInstance[]): (instance: DashboardWidgetInstance) => string {
  const { t } = useTranslation();
  return useMemo(() => {
    const alike = new Map<string, string[]>();
    for (const { widget_key, instance_id } of widgets) {
      const key = widgetLabelKey(widget_key);
      alike.set(key, [...(alike.get(key) ?? []), instance_id]);
    }
    return ({ widget_key, instance_id }) => {
      const key = widgetLabelKey(widget_key);
      const instances = alike.get(key) ?? [];
      if (instances.length < 2) return t(key);
      return t('dashboard.numberedWidget', { widget: t(key), number: instances.indexOf(instance_id) + 1 });
    };
  }, [widgets, t]);
}
