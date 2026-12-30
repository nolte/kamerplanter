import { describe, it, expect, beforeEach, vi } from 'vitest';
import {
  readLocalDashboards,
  writeLocalDashboardView,
  clearLocalDashboards,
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

  describe('clearLocalDashboards', () => {
    it('removes the dashboards and the former layout', () => {
      storageMap.set(LEGACY_KEY, JSON.stringify(layout));
      write(layout, 0);
      clearLocalDashboards();
      expect([...storageMap.keys()]).toEqual([]);
    });

    it('swallows storage errors silently', () => {
      mockLocalStorage.removeItem.mockImplementation(() => {
        throw new Error('SecurityError');
      });
      expect(() => clearLocalDashboards()).not.toThrow();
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
