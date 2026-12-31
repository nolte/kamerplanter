import { onTestFinished } from 'vitest';
import { dashboardWidgetCatalog } from '@/config/dashboardWidgetCatalog';

/**
 * Makes `tank_status` a smart-home widget for the running test. No widget is one since F-54; the rule (#587) stays for
 * the sensor widgets to come.
 */
export function gateTankWidgetBehindSmartHome(): void {
  const widget = dashboardWidgetCatalog.tank_status;
  widget.requiresSmartHome = true;
  onTestFinished(() => {
    widget.requiresSmartHome = false;
  });
}
