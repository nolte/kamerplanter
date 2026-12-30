import { describe, expect, it } from 'vitest';
import reducer, {
  changeStored,
  fetchDashboards,
  saveDashboardLayout,
  viewStored,
} from '@/store/slices/dashboardsSlice';
import type { DashboardLayout, UserDashboard } from '@/api/types';
import { loadedDashboards, userDashboard } from '../helpers';

/** REQ-045 §3.7 — the reducer of the dashboards; the thunks are in `dashboardsSliceThunks.test.ts`. */
describe('dashboardsSlice', () => {
  describe('saveDashboardLayout', () => {
    const layout = { widgets: [{ id: 'w1' }] } as unknown as DashboardLayout;
    const change = { layout, dashboardKey: 'dash-1', viewId: 'view-1' };
    const shown = (state: ReturnType<typeof reducer>) => state.items[0]?.views[0].layout;

    it('optimistically applies the arg layout on pending', () => {
      const next = reducer(loadedDashboards(null), saveDashboardLayout.pending('r1', change));
      expect(shown(next)).toEqual(layout);
    });

    it('reconciles with the layout the server stored on fulfilled', () => {
      const stored = userDashboard({ widgets: [] } as unknown as DashboardLayout, 2);
      let next = reducer(loadedDashboards(null), saveDashboardLayout.pending('r1', change));
      next = reducer(next, viewStored({ dashboard: stored, viewId: 'view-1' }));
      next = reducer(next, saveDashboardLayout.fulfilled(stored, 'r1', change));
      expect(next.items[0].views[0]).toEqual(stored.views[0]);
    });

    it('pending is a no-op without loaded dashboards', () => {
      const next = reducer(undefined, saveDashboardLayout.pending('r1', change));
      expect(next.items).toEqual([]);
      expect(next.saving).toEqual({});
    });
  });

  describe('fetchDashboards', () => {
    it('drops the answer of an earlier load', () => {
      const late = { ...userDashboard(null), key: 'late' };
      let next = reducer(undefined, fetchDashboards.pending('load-1'));
      next = reducer(next, fetchDashboards.pending('load-2'));
      next = reducer(next, fetchDashboards.fulfilled([late], 'load-1'));
      expect(next).toMatchObject({ status: 'loading', items: [] });
      next = reducer(next, fetchDashboards.fulfilled([userDashboard(null)], 'load-2'));
      expect(next).toMatchObject({ status: 'ready', items: [{ key: 'dash-1' }] });
    });

    it('says so when it fails, and keeps what a reload could not replace', () => {
      let next = reducer(undefined, fetchDashboards.pending('load-1'));
      next = reducer(next, fetchDashboards.rejected(new Error('down'), 'load-1'));
      expect(next.status).toBe('failed');

      next = loadedDashboards(null);
      next = reducer(next, fetchDashboards.pending('load-2'));
      next = reducer(next, fetchDashboards.rejected(new Error('down'), 'load-2'));
      expect(next).toMatchObject({ status: 'ready', items: [{ key: 'dash-1' }] });
    });
  });

  describe('several views', () => {
    const layout = (id: string) => ({ widgets: [{ id }] }) as unknown as DashboardLayout;
    const two: UserDashboard = {
      ...userDashboard(null),
      views: [
        { view_id: 'a', name: null, revision: 1, layout: layout('a') },
        { view_id: 'b', name: null, revision: 1, layout: layout('b') },
      ],
    };
    const other: UserDashboard = { ...userDashboard(layout('o')), key: 'dash-2', is_default: false };
    const loaded = () => ({ ...loadedDashboards(null), items: [two, other] });
    const save = (viewId: string, dashboardKey = 'dash-1') => ({ layout: layout(`${viewId}-new`), dashboardKey, viewId });

    it('a save reaches a view that is not the shown one, and each view falls back to its own layout', () => {
      let next = reducer(loaded(), saveDashboardLayout.pending('r1', save('b')));
      next = reducer(next, saveDashboardLayout.pending('r2', save('view-1', 'dash-2')));
      expect(next.items[0].views.map((v) => v.layout)).toEqual([layout('a'), layout('b-new')]);

      next = reducer(next, saveDashboardLayout.rejected(new Error('down'), 'r1', save('b')));
      expect(next.items[0].views[1].layout).toEqual(layout('b'));
      expect(next.items[1].views[0].layout).toEqual(layout('view-1-new'));
      next = reducer(next, saveDashboardLayout.rejected(new Error('down'), 'r2', save('view-1', 'dash-2')));
      expect(next.items[1].views[0].layout).toEqual(layout('o'));
      expect(next.saving).toEqual({});
    });

    it('the answer to a save touches its view only', () => {
      const answer = {
        ...two,
        views: [{ ...two.views[0], revision: 0, layout: null }, { ...two.views[1], revision: 2 }],
      };
      const next = reducer(loaded(), viewStored({ dashboard: answer, viewId: 'b' }));
      expect(next.items[0].views.map((v) => v.revision)).toEqual([1, 2]);
      expect(next.items[0].views[0].layout).toEqual(layout('a'));
    });

    it('a changed dashboard replaces the shown one, but not a layout whose save is on its way', () => {
      let next = reducer(loaded(), saveDashboardLayout.pending('r1', save('b')));
      const renamed = { ...two, name: 'Balkon', views: [{ ...two.views[1], revision: 5 }, two.views[0]] };
      next = reducer(next, changeStored({ dashboard: renamed }));
      expect(next.items[0]).toMatchObject({ name: 'Balkon', views: [{ view_id: 'b', revision: 5 }, { view_id: 'a' }] });
      expect(next.items[0].views[0].layout).toEqual(layout('b-new'));
      next = reducer(next, saveDashboardLayout.rejected(new Error('down'), 'r1', save('b')));
      expect(next.items[0].views[0].layout).toEqual(layout('b'));
    });

    it('a new default takes the mark from the former one', () => {
      const next = reducer(loaded(), changeStored({ dashboard: { ...other, is_default: true } }));
      expect(next.items.map((d) => d.is_default)).toEqual([false, true]);
    });

    it('takes a new order over and appends a new dashboard', () => {
      let next = reducer(loaded(), changeStored({ items: [other, two] }));
      expect(next.items.map((d) => d.key)).toEqual(['dash-2', 'dash-1']);
      next = reducer(next, changeStored({ dashboard: { ...other, key: 'dash-3' } }));
      expect(next.items.map((d) => d.key)).toEqual(['dash-2', 'dash-1', 'dash-3']);
    });

    it('the first remaining dashboard becomes the default when the default is deleted', () => {
      const next = reducer(loaded(), changeStored({ deletedKey: 'dash-1' }));
      expect(next.items.map((d) => [d.key, d.is_default])).toEqual([['dash-2', true]]);
    });
  });
});
