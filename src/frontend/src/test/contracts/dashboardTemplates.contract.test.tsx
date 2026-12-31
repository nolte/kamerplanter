import type { ReactNode } from 'react';
import { Provider } from 'react-redux';
import { renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { ExperienceLevel } from '@/api/types';
import { getWidgetComponent } from '@/components/dashboard/widgetRegistry';
import { DASHBOARD_TEMPLATES, resolveTemplate } from '@/config/dashboardTemplates';
import { GRID_COLS_BY_BREAKPOINT, widgetDefinition } from '@/config/dashboardWidgetCatalog';
import availability from '@/contracts/dashboard-template-availability.json';
import contract from '@/contracts/dashboard-widgets.json';
import { useDashboardLayout } from '@/hooks/useDashboardLayout';
import de from '@/i18n/locales/de/pages.json';
import en from '@/i18n/locales/en/pages.json';
import { configValueError } from '@/lib/widgetConfig';
import { createStoreWithModuleOverrides, createTestStore } from '@/test/helpers';

/**
 * REQ-045 §3.11 — the dashboard templates against the shared widget catalogue, and what is left out of them. The
 * backend half answers the same cases: ``src/backend/tests/contracts/test_dashboard_templates_contract.py``.
 */

const everything = () => null;
const templates = DASHBOARD_TEMPLATES.map((template) => [template.key, template] as const);
const uses = DASHBOARD_TEMPLATES.flatMap((template) => template.widgets.map((widget) => [template.key, widget] as const));

it('offers the five templates, each with a name and a description in both languages', () => {
  expect(DASHBOARD_TEMPLATES.map(({ key }) => key)).toEqual([
    'houseplants',
    'balcony',
    'vegetable_garden',
    'greenhouse',
    'hydroponics',
  ]);
  for (const { key } of DASHBOARD_TEMPLATES) {
    for (const texts of [de, en]) {
      expect(texts.dashboard.views.starts).toHaveProperty([key, 'label']);
      expect(texts.dashboard.views.starts).toHaveProperty([key, 'description']);
    }
  }
});

it.each(uses)('%s: a widget is known, shows data and takes its preset ($widget_key)', (_, widget) => {
  const def = widgetDefinition(widget.widget_key)!;
  expect(contract.widgets[def.key].shows_data).toBe(true);
  // The generic shell is what says "coming soon".
  expect(getWidgetComponent(widget.widget_key)).not.toBe(getWidgetComponent('onboarding_progress'));
  for (const [name, value] of Object.entries(widget.config)) {
    expect(def.configSchema, name).toHaveProperty([name]);
    expect(configValueError(def.configSchema[name], value), name).toBeNull();
  }
});

it.each(templates)('%s: every widget has a place of its own within its limits', (_, template) => {
  const { layout, leftOut } = resolveTemplate(template, everything);
  expect(leftOut).toEqual([]);
  expect(layout.widgets.map((w) => w.widget_key)).toEqual(template.widgets.map((w) => w.widget_key));
  expect(new Set(layout.widgets.map((w) => w.instance_id)).size).toBe(layout.widgets.length);

  const taken = new Set<string>();
  const places = layout.placements.lg!;
  expect(places.map((p) => p.instance_id)).toEqual(layout.widgets.map((w) => w.instance_id));
  places.forEach(({ x, y, w, h }, i) => {
    const { minSize, maxSize } = widgetDefinition(layout.widgets[i].widget_key)!;
    expect(w).toBeGreaterThanOrEqual(minSize.w);
    expect(w).toBeLessThanOrEqual(maxSize.w);
    expect(h).toBeGreaterThanOrEqual(minSize.h);
    expect(h).toBeLessThanOrEqual(maxSize.h);
    expect(x + w).toBeLessThanOrEqual(GRID_COLS_BY_BREAKPOINT.lg);
    for (let column = x; column < x + w; column += 1) {
      for (let line = y; line < y + h; line += 1) {
        expect(taken, `${column}/${line}`).not.toContain(`${column}/${line}`);
        taken.add(`${column}/${line}`);
      }
    }
  });
});

describe.each(availability.cases)('$name', ({ disabled_modules, left_out }) => {
  const reasons = left_out as Record<string, string>;

  it.each(['beginner', 'expert'] as ExperienceLevel[])('is left out alike for a %s', (level) => {
    // What only the server knows arrives with its catalogue; a hidden module this side has to see for itself.
    const catalog = Object.entries(reasons)
      .filter(([, reason]) => reason !== 'dashboard.gate.moduleHidden')
      .map(([widget_key, unavailable_reason]) => ({ widget_key, available: false, unavailable_reason }));
    const base = createStoreWithModuleOverrides(
      level,
      Object.fromEntries(disabled_modules.map((module) => [module, 'disabled' as const])),
    ).getState();
    const store = createTestStore({
      ...base,
      dashboard: { ...base.dashboard, catalog: catalog as never, catalogLoaded: true },
    });
    const wrapper = ({ children }: { children: ReactNode }) => <Provider store={store}>{children}</Provider>;
    const { result } = renderHook(() => useDashboardLayout(), { wrapper });
    const { widgetUnavailableReason, isWidgetRenderable } = result.current;

    for (const template of DASHBOARD_TEMPLATES) {
      const { layout, leftOut } = resolveTemplate(template, (key) => widgetUnavailableReason(key, true));
      expect(leftOut, template.key).toEqual(
        template.widgets
          .filter(({ widget_key }) => widget_key in reasons)
          .map(({ widget_key }) => ({ widgetKey: widget_key, reasonKey: reasons[widget_key] })),
      );
      expect(layout.widgets.length, template.key).toBeGreaterThan(0);
      // What was put in is shown afterwards too, at every level.
      expect(layout.widgets.every((w) => isWidgetRenderable(w.widget_key, w.shown_at_every_level))).toBe(true);
    }
  });
});
