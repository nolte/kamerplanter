import { describe, it, expect, beforeEach, vi } from 'vitest';
import {
  readLocalDashboards,
  writeLocalDashboardView,
  changeLocalDashboards,
  isUntouched,
  removeLocalDashboard,
  shouldReportLeftDashboards,
  isPersonalizationHintDismissed,
  dismissPersonalizationHint,
} from '@/lib/dashboardLayoutStorage';
import type { DashboardLayout } from '@/api/types';

const KEY = 'kp-dashboards';
const LEGACY_KEY = 'kp-dashboard-layout';
const HINT_KEY = 'dashboard_personalization_hint_dismissed';

// jsdom in this environment ships no native localStorage; the tests that touch
// it install a map-backed mock of their own. (This used to cite
// useLocalFavorites.test.ts, deleted in #1233 with the hook it covered.)
const storageMap = new Map<string, string>();
const mockLocalStorage = {
  getItem: vi.fn((key: string) => storageMap.get(key) ?? null),
  setItem: vi.fn((key: string, value: string) => storageMap.set(key, value)),
  removeItem: vi.fn((key: string) => storageMap.delete(key)),
  clear: vi.fn(() => storageMap.clear()),
};
Object.defineProperty(globalThis, 'localStorage', { value: mockLocalStorage, writable: true });

const layout: DashboardLayout = {
  schema_version: 2,
  widgets: [{ instance_id: 'w-1', widget_key: 'tasks_today', config: {} }],
  placements: { lg: [{ instance_id: 'w-1', x: 0, y: 0, w: 4, h: 4 }] },
};

const shownLayout = () => readLocalDashboards()[0].views[0].layout;
const write = (value: DashboardLayout | null, base: number) =>
  writeLocalDashboardView('local', 'view-1', value, base);

describe('dashboardLayoutStorage', () => {
  beforeEach(() => {
    storageMap.clear();
    vi.clearAllMocks();
    mockLocalStorage.getItem.mockImplementation((key: string) => storageMap.get(key) ?? null);
    mockLocalStorage.setItem.mockImplementation((key: string, value: string) => storageMap.set(key, value));
    mockLocalStorage.removeItem.mockImplementation((key: string) => storageMap.delete(key));
  });

  describe('readLocalDashboards', () => {
    it('derives one dashboard that follows the experience level when nothing is stored', () => {
      const [first, ...others] = readLocalDashboards();
      expect(others).toEqual([]);
      expect(first).toMatchObject({ key: 'local', is_default: true });
      expect(first.views).toEqual([{ view_id: 'view-1', name: null, revision: 0, layout: null }]);
    });

    it('takes the former layout over unchanged and writes nothing', () => {
      storageMap.set(LEGACY_KEY, JSON.stringify(layout));
      expect(shownLayout()).toEqual(layout);
      expect(mockLocalStorage.setItem).not.toHaveBeenCalled();
    });

    it('takes a former v1 layout over in the current shape', () => {
      storageMap.set(
        LEGACY_KEY,
        JSON.stringify({ columns: 12, widgets: [{ instance_id: 'w-1', widget_key: 'tasks_today', x: 0, y: 0, w: 4, h: 4 }] }),
      );
      expect(shownLayout()).toEqual(layout);
    });

    it('leaves out a config value the schema refuses and keeps an unknown widget as it is', () => {
      const widgets = [
        { instance_id: 'w-1', widget_key: 'harvest_forecast', config: { timeframe_days: 0 } },
        { instance_id: 'w-2', widget_key: 'experimental_x', config: { anything: 1 } },
      ];
      storageMap.set(LEGACY_KEY, JSON.stringify({ widgets, placements: {} }));
      expect(shownLayout()?.widgets).toEqual([{ ...widgets[0], config: {} }, widgets[1]]);
    });

    it('round-trips a written layout', () => {
      write(layout, 0);
      expect(shownLayout()).toEqual(layout);
    });

    it.each([
      ['a non-object JSON value', '123'],
      ['malformed JSON', '{not valid json'],
      ['dashboards without a view', '[{"key":"local","views":[]}]'],
    ])('falls back to the default instead of throwing for %s', (_, raw) => {
      storageMap.set(KEY, raw);
      expect(shownLayout()).toBeNull();
      storageMap.clear();
      storageMap.set(LEGACY_KEY, raw.startsWith('[') ? 'null' : raw);
      expect(shownLayout()).toBeNull();
    });

    it('falls back to the default (not a throw) when storage access fails', () => {
      mockLocalStorage.getItem.mockImplementation(() => {
        throw new Error('SecurityError');
      });
      expect(shownLayout()).toBeNull();
    });
  });

  describe('writeLocalDashboardView', () => {
    it('counts the revision, keeps a reset as null and leaves the former layout in place', () => {
      storageMap.set(LEGACY_KEY, JSON.stringify(layout));
      expect(write(layout, 0)?.views[0].revision).toBe(1);
      expect(write(null, 1)?.views[0].revision).toBe(2);
      expect(shownLayout()).toBeNull();
      expect(storageMap.get(LEGACY_KEY)).toBe(JSON.stringify(layout));
    });

    it('refuses a write made on a revision another tab has replaced', () => {
      write(layout, 0);
      expect(write(null, 0)).toBeNull();
      expect(shownLayout()).toEqual(layout);
    });

    it('lets the caller know when the storage refuses the write', () => {
      mockLocalStorage.setItem.mockImplementation(() => {
        throw new Error('QuotaExceeded');
      });
      expect(() => write(layout, 0)).toThrow('QuotaExceeded');
    });
  });

  // REQ-045 §3.2 — Light mode follows the rules of the server.
  describe('changeLocalDashboards', () => {
    const create = (name: string | null = 'Balkon') =>
      changeLocalDashboards({ type: 'create', name, views: [{ name: null, layout }] }).dashboard!;
    const all = () => readLocalDashboards();
    const code = (run: () => unknown) => {
      try {
        run();
      } catch (error) {
        return (error as { code?: string }).code;
      }
      return 'done';
    };

    it('stores the derived first dashboard together with the second one', () => {
      storageMap.set(LEGACY_KEY, JSON.stringify(layout));
      const created = create();
      expect(all().map((d) => [d.key, d.is_default, d.order, d.views[0].layout])).toEqual([
        ['local', true, 0, layout],
        [created.key, false, 1, layout],
      ]);
    });

    it('copies under new ids', () => {
      const original = create();
      const copy = changeLocalDashboards({ type: 'duplicate', key: original.key, name: 'Kopie' }).dashboard!;
      expect(copy.key).not.toBe(original.key);
      expect(copy.views[0].view_id).not.toBe(original.views[0].view_id);
      expect(copy.views[0].layout).toEqual(layout);
      const { dashboard } = changeLocalDashboards({
        type: 'duplicateView',
        key: copy.key,
        viewId: copy.views[0].view_id,
        name: 'V2',
      });
      expect(dashboard!.views.map((v) => [v.name, v.layout])).toEqual([[null, layout], ['V2', layout]]);
      expect(new Set(dashboard!.views.map((v) => v.view_id)).size).toBe(2);
    });

    it('renames, marks the only default and names and orders the views', () => {
      const { key } = create();
      changeLocalDashboards({ type: 'createView', key, view: { name: 'B', layout: null } });
      const [a, b] = all()[1].views.map((v) => v.view_id);
      changeLocalDashboards({
        type: 'update',
        key,
        name: 'Neu',
        isDefault: true,
        views: [{ view_id: b, name: null }, { view_id: a, name: 'A' }],
      });
      expect(all().map((d) => d.is_default)).toEqual([false, true]);
      expect(all()[1].name).toBe('Neu');
      expect(all()[1].views.map((v) => [v.view_id, v.name])).toEqual([[b, null], [a, 'A']]);
      changeLocalDashboards({ type: 'update', key, isDefault: true });
      expect(all()[1].name).toBe('Neu');
    });

    it('orders the dashboards and deletes the default in favour of the first remaining one', () => {
      const [b, c] = [create('B').key, create('C').key];
      changeLocalDashboards({ type: 'order', keys: [c, 'local', b] });
      expect(all().map((d) => d.key)).toEqual([c, 'local', b]);
      expect(code(() => changeLocalDashboards({ type: 'order', keys: [c, b, b] }))).toBe('DASHBOARD_STRUCTURE_CONFLICT');
      changeLocalDashboards({ type: 'delete', key: 'local' });
      expect(all().map((d) => [d.key, d.is_default])).toEqual([[c, true], [b, false]]);
    });

    it('resets a dashboard to its first view with the default', () => {
      const { key, views } = create();
      changeLocalDashboards({ type: 'createView', key, view: { name: 'B', layout } });
      const { dashboard } = changeLocalDashboards({ type: 'reset', key });
      expect(dashboard).toMatchObject({ name: 'Balkon', views: [{ view_id: views[0].view_id, revision: 2, layout: null }] });
      expect(dashboard!.views).toHaveLength(1);
      changeLocalDashboards({ type: 'createView', key, view: { name: 'B', layout } });
      const [first, second] = all()[1].views.map((v) => v.view_id);
      expect(changeLocalDashboards({ type: 'deleteView', key, viewId: first }).dashboard!.views[0].view_id).toBe(second);
    });

    it('refuses with the codes of the server and stores nothing', () => {
      expect(code(() => changeLocalDashboards({ type: 'delete', key: 'local' }))).toBe('LAST_DASHBOARD');
      const lastView = { type: 'deleteView', key: 'local', viewId: 'view-1' } as const;
      expect(code(() => changeLocalDashboards(lastView))).toBe('LAST_DASHBOARD_VIEW');
      expect(code(() => changeLocalDashboards({ type: 'reset', key: 'gone' }))).toBe('ENTITY_NOT_FOUND');
      for (const keys of [[], ['local', 'local'], ['x']]) {
        expect(code(() => changeLocalDashboards({ type: 'order', keys }))).toBe('DASHBOARD_STRUCTURE_CONFLICT');
      }
      expect(mockLocalStorage.setItem).not.toHaveBeenCalled();

      const view = { name: null, layout: null };
      for (let i = 0; i < 9; i += 1) {
        create();
        changeLocalDashboards({ type: 'createView', key: 'local', view });
      }
      const before = storageMap.get(KEY);
      expect(code(create)).toBe('DASHBOARD_LIMIT_REACHED');
      expect(code(() => changeLocalDashboards({ type: 'duplicate', key: 'local', name: null }))).toBe('DASHBOARD_LIMIT_REACHED');
      expect(code(() => changeLocalDashboards({ type: 'createView', key: 'local', view }))).toBe('DASHBOARD_VIEW_LIMIT_REACHED');
      expect(storageMap.get(KEY)).toBe(before);
    });
  });

  describe('the take-over into an account (§3.7)', () => {
    it('forgets one dashboard and keeps the others', () => {
      storageMap.set(LEGACY_KEY, JSON.stringify(layout));
      const other = changeLocalDashboards({ type: 'create', name: 'B', views: [{ name: null, layout }] }).dashboard!;
      removeLocalDashboard('local');
      expect(readLocalDashboards().map((d) => d.key)).toEqual([other.key]);
      removeLocalDashboard(other.key);
      expect([...storageMap.keys()]).toEqual([]);
    });

    it('forgets what holds nothing once the rest is moved', () => {
      const other = changeLocalDashboards({ type: 'create', name: 'B', views: [{ name: null, layout }] }).dashboard!;
      removeLocalDashboard(other.key);
      expect([...storageMap.keys()]).toEqual([]);
    });

    it('a dashboard without a layout, a name or a second view holds nothing', () => {
      const [first] = readLocalDashboards();
      const [view] = first.views;
      expect(isUntouched(first)).toBe(true);
      expect(isUntouched({ ...first, name: 'Balkon' })).toBe(false);
      expect(isUntouched({ ...first, views: [{ ...view, layout }] })).toBe(false);
      expect(isUntouched({ ...first, views: [{ ...view, name: 'Oben' }] })).toBe(false);
      expect(isUntouched({ ...first, views: [view, { ...view, view_id: 'b' }] })).toBe(false);
    });

    it('reports the same number of dashboards left only once', () => {
      expect([2, 2, 1, 0, 1].map(shouldReportLeftDashboards)).toEqual([true, false, true, false, true]);
    });
  });

  describe('personalization hint (U-005)', () => {
    it('is not dismissed by default', () => {
      expect(isPersonalizationHintDismissed()).toBe(false);
    });

    it('reports dismissed after dismissPersonalizationHint', () => {
      dismissPersonalizationHint();
      expect(storageMap.get(HINT_KEY)).toBe('true');
      expect(isPersonalizationHintDismissed()).toBe(true);
    });

    it('treats storage failure as dismissed (do not nag)', () => {
      mockLocalStorage.getItem.mockImplementation(() => {
        throw new Error('SecurityError');
      });
      expect(isPersonalizationHintDismissed()).toBe(true);
    });

    it('swallows storage errors when dismissing', () => {
      mockLocalStorage.setItem.mockImplementation(() => {
        throw new Error('QuotaExceeded');
      });
      expect(() => dismissPersonalizationHint()).not.toThrow();
    });
  });
});
