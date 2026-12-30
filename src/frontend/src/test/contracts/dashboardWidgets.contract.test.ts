import { describe, it, expect } from 'vitest';
import contract from '@/contracts/dashboard-widgets.json';
import {
  DEFAULT_WIDGETS_BY_LEVEL,
  WIDGET_CATEGORIES,
  dashboardWidgetCatalog,
} from '@/config/dashboardWidgetCatalog';
import { moduleCatalog } from '@/config/moduleCatalog';
import de from '@/i18n/locales/de/pages.json';
import en from '@/i18n/locales/en/pages.json';

/**
 * REQ-045 §3.3a — one widget catalog for frontend and backend. The frontend
 * reads the contract file, so its values cannot drift; what can go wrong here is
 * that the file names something the frontend does not have. The backend half
 * compares every field:
 * ``src/backend/tests/contracts/test_dashboard_widgets_contract.py``.
 */
describe('dashboard widget catalog contract', () => {
  const contractKeys = Object.keys(contract.widgets).sort();
  const catalogKeys = Object.keys(dashboardWidgetCatalog).sort();

  it('catalog keys equal the shared contract', () => {
    expect(catalogKeys).toEqual(contractKeys);
  });

  it('every catalog entry keys its own record', () => {
    for (const [key, def] of Object.entries(dashboardWidgetCatalog)) {
      expect(def.key).toBe(key);
    }
  });

  it('every widget has texts, a known category and a known module', () => {
    for (const def of Object.values(dashboardWidgetCatalog)) {
      expect(de.dashboard.widgets, def.key).toHaveProperty([def.key, 'label']);
      expect(en.dashboard.widgets, def.key).toHaveProperty([def.key, 'label']);
      expect(WIDGET_CATEGORIES, def.key).toContain(def.category);
      if (def.requiredModule) expect(moduleCatalog, def.key).toHaveProperty([def.requiredModule]);
      for (const name of Object.keys(def.configSchema)) {
        expect(de.dashboard.config.fields, name).toHaveProperty([name]);
        expect(en.dashboard.config.fields, name).toHaveProperty([name]);
      }
    }
  });

  it('every widget is in the default set of its level', () => {
    for (const def of Object.values(dashboardWidgetCatalog)) {
      expect(DEFAULT_WIDGETS_BY_LEVEL[def.defaultLevel], def.key).toContain(def.key);
    }
    expect(DEFAULT_WIDGETS_BY_LEVEL.expert).toHaveLength(contractKeys.length);
  });
});
