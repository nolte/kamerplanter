import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { DashboardChange } from '@/api/endpoints/dashboards';
import type { DashboardLayout, UserDashboard } from '@/api/types';
import { ApiError } from '@/api/errors';
import { setActiveTenantSlug } from '@/api/client';
import { clearAuth } from '@/store/slices/authSlice';
import { authState, createTestStore, loadedDashboards, shownDashboardLayout, userDashboard } from '../helpers';

// REQ-045 — the thunks branch on Light vs Full mode. The API is mocked; the browser storage is the real module over a
// map, so that what is still there after a failure is what a user would still have.
const modeMock = vi.hoisted(() => ({ isLightMode: false }));
vi.mock('@/config/mode', () => ({
  get isLightMode() {
    return modeMock.isLightMode;
  },
}));

const systemApi = vi.hoisted(() => ({ getTakeoverStatus: vi.fn() }));
vi.mock('@/api/endpoints/system', () => systemApi);

const dashboardsApi = vi.hoisted(() => ({
  listDashboards: vi.fn(),
  updateDashboardView: vi.fn(),
  changeDashboards: vi.fn(),
}));
vi.mock('@/api/endpoints/dashboards', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/endpoints/dashboards')>()),
  ...dashboardsApi,
}));

import {
  changeDashboards,
  fetchDashboards,
  migrateLocalDashboards,
  saveDashboardLayout,
} from '@/store/slices/dashboardsSlice';

const KEY = 'kp-dashboards';
const OWNER_KEY = 'kp_local_data_owner';
const browser = new Map<string, string>();
let storageFull = false;

/** A store whose one dashboard is loaded with `layout` at revision 1, signed in as `user-1`. */
function storeShowing(layout: unknown) {
  return createTestStore({ ...authState(), dashboards: loadedDashboards(layout as DashboardLayout | null) });
}

/** The server's answer to a write: the view with that layout, one revision on. */
const stored = (layout: unknown, revision = 2) => userDashboard(layout as DashboardLayout | null, revision);

/** A change of the view `storeShowing` shows. */
const change = (layout: unknown) => ({
  layout: layout as DashboardLayout | null,
  dashboardKey: 'dash-1',
  viewId: 'view-1',
});

const refused = (code: string, status: number) =>
  new ApiError(
    { error_id: 'err_1', error_code: code, message: code, details: [], timestamp: '', path: '', method: 'PATCH' },
    status,
  );
const conflict = () => refused('DASHBOARD_REVISION_CONFLICT', 409);

const keepInBrowser = (...dashboards: UserDashboard[]) => browser.set(KEY, JSON.stringify(dashboards));
const inBrowser = () => (JSON.parse(browser.get(KEY) ?? '[]') as UserDashboard[]).map((d) => d.key);

beforeEach(() => {
  browser.clear();
  storageFull = false;
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => browser.get(key) ?? null,
    setItem: (key: string, value: string) => {
      if (storageFull) throw new Error('QuotaExceededError');
      browser.set(key, value);
    },
    removeItem: (key: string) => void browser.delete(key),
  });
  modeMock.isLightMode = false;
  setActiveTenantSlug('mein-garten');
  systemApi.getTakeoverStatus.mockReset().mockResolvedValue({ pending: false, eligible: false });
  for (const call of Object.values(dashboardsApi)) call.mockReset();
  dashboardsApi.listDashboards.mockResolvedValue([]);
  return () => {
    vi.unstubAllGlobals();
    setActiveTenantSlug(null);
  };
});

describe('saveDashboardLayout thunk body', () => {
  const layout = { widgets: [{ id: 'w1' }] } as unknown as Record<string, unknown>;
  const local = { schema_version: 2, widgets: [{ instance_id: 'w-1', widget_key: 'tasks_today', config: {} }], placements: {} };

  it('writes to localStorage and skips the API in Light mode', async () => {
    modeMock.isLightMode = true;
    keepInBrowser(stored(null, 1));
    const store = storeShowing(null);
    await store.dispatch(saveDashboardLayout(change(local)));
    expect(JSON.parse(browser.get(KEY) ?? '')[0].views[0]).toMatchObject({ revision: 2, layout: local });
    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
    expect(shownDashboardLayout(store)).toEqual(local);
  });

  it('PATCHes the server and reconciles the sanitized layout in Full mode', async () => {
    dashboardsApi.updateDashboardView.mockResolvedValue(stored({ widgets: [] }));
    const store = storeShowing(null);
    await store.dispatch(saveDashboardLayout(change(layout)));
    expect(dashboardsApi.updateDashboardView).toHaveBeenCalledWith('dash-1', 'view-1', layout, 1);
    expect(shownDashboardLayout(store)).toEqual({ widgets: [] });
  });

  it('resets to "no own layout" with null', async () => {
    dashboardsApi.updateDashboardView.mockResolvedValue(stored(null));
    const store = storeShowing(layout);
    await store.dispatch(saveDashboardLayout(change(null)));
    expect(dashboardsApi.updateDashboardView).toHaveBeenCalledWith('dash-1', 'view-1', null, 1);
    expect(shownDashboardLayout(store)).toBeNull();
  });

  // REQ-045 §3.2 — quick changes on one device are no conflict with themselves.
  it('sends quick saves one after another, each on the revision the one before produced', async () => {
    const second = { widgets: [{ id: 'w2' }] };
    dashboardsApi.updateDashboardView.mockImplementation(async (_key, _view, sent, base) => stored(sent, base + 1));
    const store = storeShowing(null);

    const first = store.dispatch(saveDashboardLayout(change(layout)));
    const later = store.dispatch(saveDashboardLayout(change(second)));
    await Promise.all([first, later]);

    expect(dashboardsApi.updateDashboardView.mock.calls.map((call) => [call[2], call[3]])).toEqual([
      [layout, 1],
      [second, 2],
    ]);
    expect(shownDashboardLayout(store)).toEqual(second);
  });

  it('does not fall back to the first of two quick saves while the second is on its way', async () => {
    const second = { widgets: [{ id: 'w2' }] };
    let answer: (value: unknown) => void = () => {};
    dashboardsApi.updateDashboardView
      .mockResolvedValueOnce(stored(layout, 2))
      .mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const store = storeShowing(null);

    const first = store.dispatch(saveDashboardLayout(change(layout)));
    const later = store.dispatch(saveDashboardLayout(change(second)));
    await first;
    expect(shownDashboardLayout(store)).toEqual(second);
    answer(stored(second, 3));
    await later;
  });

  it('a change made elsewhere is loaded, not overwritten - also not by a save waiting behind', async () => {
    const elsewhere = { widgets: [{ id: 'elsewhere' }] };
    dashboardsApi.updateDashboardView.mockRejectedValue(conflict());
    dashboardsApi.listDashboards.mockResolvedValue([stored(elsewhere, 5)]);
    const store = storeShowing(null);

    const results = await Promise.all([
      store.dispatch(saveDashboardLayout(change(layout))),
      store.dispatch(saveDashboardLayout(change({ widgets: [{ id: 'w2' }] }))),
    ]);

    expect(results.map((r) => r.payload)).toEqual(['conflict', 'conflict']);
    expect(dashboardsApi.updateDashboardView).toHaveBeenCalledTimes(1);
    expect(shownDashboardLayout(store)).toEqual(elsewhere);

    // Saving again, now knowingly, builds on the version just loaded.
    dashboardsApi.updateDashboardView.mockResolvedValue(stored(layout, 6));
    await store.dispatch(saveDashboardLayout(change(layout)));
    expect(dashboardsApi.updateDashboardView).toHaveBeenLastCalledWith('dash-1', 'view-1', layout, 5);
  });

  it('refuses a layout made for another dashboard than the one shown', async () => {
    const store = storeShowing(layout);
    const other = { ...change({ widgets: [] }), dashboardKey: 'dash-of-the-garden-left' };

    const result = await store.dispatch(saveDashboardLayout(other));

    expect(result.payload).toBe('otherDashboard');
    expect(dashboardsApi.updateDashboardView).not.toHaveBeenCalled();
    expect(shownDashboardLayout(store)).toEqual(layout);
  });

  it('another tab of a Light-mode browser is a conflict as well', async () => {
    modeMock.isLightMode = true;
    keepInBrowser(stored(local, 5));
    const store = storeShowing(null);

    const result = await store.dispatch(saveDashboardLayout(change(layout)));

    expect(result.payload).toBe('conflict');
    expect(shownDashboardLayout(store)).toEqual(local);
  });

  // #3371 — the optimistic write must not outlive a save the server refused.
  describe('a failed save', () => {
    const before = { widgets: [{ id: 'stored' }] } as unknown as Record<string, unknown>;
    const second = { widgets: [{ id: 'w2' }] } as unknown as Record<string, unknown>;
    const storedLayout = shownDashboardLayout;

    /** A request the test settles itself. */
    function request() {
      let resolve: (value: unknown) => void = () => {};
      let reject: (reason: unknown) => void = () => {};
      const promise = new Promise((res, rej) => {
        resolve = res;
        reject = rej;
      });
      return { promise, resolve, reject };
    }

    it('shows the new layout while the save is in flight and the stored one once it failed', async () => {
      const pending = request();
      dashboardsApi.updateDashboardView.mockReturnValue(pending.promise);
      const store = storeShowing(before);

      const save = store.dispatch(saveDashboardLayout(change(layout)));
      expect(storedLayout(store)).toEqual(layout);

      pending.reject(new Error('Network Error'));
      const result = await save;

      expect(result.meta.requestStatus).toBe('rejected');
      expect(storedLayout(store)).toEqual(before);
    });

    it('falls back to "no stored layout" when there was none', async () => {
      dashboardsApi.updateDashboardView.mockRejectedValue(new Error('Network Error'));
      const store = storeShowing(null);

      await store.dispatch(saveDashboardLayout(change(layout)));

      expect(storedLayout(store)).toBeNull();
    });

    it('rolls back in Light mode too, when the browser storage refuses the write', async () => {
      modeMock.isLightMode = true;
      keepInBrowser(stored(null, 1));
      storageFull = true;
      const store = storeShowing(before);

      await store.dispatch(saveDashboardLayout(change(layout)));

      expect(storedLayout(store)).toEqual(before);
    });

    it('leaves a later save that is still in flight in charge of the layout', async () => {
      const first = request();
      const later = request();
      dashboardsApi.updateDashboardView.mockReturnValueOnce(first.promise).mockReturnValueOnce(later.promise);
      const store = storeShowing(before);

      const firstSave = store.dispatch(saveDashboardLayout(change(layout)));
      const laterSave = store.dispatch(saveDashboardLayout(change(second)));
      first.reject(new Error('Network Error'));
      await firstSave;
      // The later save's optimistic value stands until it is settled itself.
      expect(storedLayout(store)).toEqual(second);

      later.reject(new Error('Network Error'));
      await laterSave;
      expect(storedLayout(store)).toEqual(before);
    });

    it('falls back to the layout a reload delivered while the save was in flight', async () => {
      const pending = request();
      dashboardsApi.updateDashboardView.mockReturnValue(pending.promise);
      const store = storeShowing(null);

      const save = store.dispatch(saveDashboardLayout(change(layout)));
      await vi.waitFor(() => expect(dashboardsApi.updateDashboardView).toHaveBeenCalled());
      dashboardsApi.listDashboards.mockResolvedValue([stored(before)]);
      await store.dispatch(fetchDashboards());
      pending.reject(new Error('Network Error'));
      await save;

      expect(storedLayout(store)).toEqual(before);
    });

    it('falls back to the last layout the server took, not to the one before it', async () => {
      const later = request();
      dashboardsApi.updateDashboardView
        .mockResolvedValueOnce(stored(layout))
        .mockReturnValueOnce(later.promise);
      const store = storeShowing(before);

      await store.dispatch(saveDashboardLayout(change(layout)));
      const laterSave = store.dispatch(saveDashboardLayout(change(second)));
      later.reject(new Error('Network Error'));
      await laterSave;

      expect(storedLayout(store)).toEqual(layout);
    });
  });
});

describe('changeDashboards', () => {
  const second: UserDashboard = { ...stored(null, 1), key: 'dash-2', is_default: false };
  const keys = (store: ReturnType<typeof storeShowing>) => store.getState().dashboards.items.map((d) => d.key);

  it('shows what the server stored', async () => {
    dashboardsApi.changeDashboards.mockResolvedValue({ dashboard: second });
    const store = storeShowing(null);
    const create: DashboardChange = { type: 'create', name: 'Balkon', views: [{ name: null, layout: null }] };

    const result = await store.dispatch(changeDashboards(create)).unwrap();

    expect(dashboardsApi.changeDashboards).toHaveBeenCalledWith(create);
    expect(result.dashboard?.key).toBe('dash-2');
    expect(keys(store)).toEqual(['dash-1', 'dash-2']);
    expect(dashboardsApi.listDashboards).not.toHaveBeenCalled();
  });

  it('waits for the save before it', async () => {
    const sent: string[] = [];
    dashboardsApi.updateDashboardView.mockImplementation(async (_key, _view, layout, base) => {
      await Promise.resolve();
      sent.push('save');
      return stored(layout, base + 1);
    });
    dashboardsApi.changeDashboards.mockImplementation(async () => {
      sent.push('change');
      return { deletedKey: 'dash-1' };
    });
    const store = storeShowing(null);

    await Promise.all([
      store.dispatch(saveDashboardLayout(change({ widgets: [] }))),
      store.dispatch(changeDashboards({ type: 'delete', key: 'dash-1' })),
    ]);

    expect(sent).toEqual(['save', 'change']);
  });

  it.each([
    ['was changed elsewhere', refused('DASHBOARD_STRUCTURE_CONFLICT', 409)],
    ['is gone', refused('NOT_FOUND', 404)],
  ])('loads the stored dashboards when one %s, and says why', async (_, error) => {
    dashboardsApi.changeDashboards.mockRejectedValue(error);
    dashboardsApi.listDashboards.mockResolvedValue([second]);
    const store = storeShowing(null);

    const result = await store.dispatch(changeDashboards({ type: 'order', keys: ['dash-1'] }));

    expect(result).toMatchObject({ error: { code: error.errorCode } });
    expect(keys(store)).toEqual(['dash-2']);
  });

  it.each<DashboardChange>([
    { type: 'order', keys: ['dash-2', 'dash-1'] },
    { type: 'reset', key: 'dash-2' },
  ])('loads what another tab left in Light mode when it refuses: $type', async (outdated) => {
    modeMock.isLightMode = true;
    keepInBrowser(stored(null, 1), second);
    const store = storeShowing(null);
    await store.dispatch(fetchDashboards());
    keepInBrowser(stored(null, 1));

    const result = await store.dispatch(changeDashboards(outdated));

    expect(result).toHaveProperty('error');
    expect(keys(store)).toEqual(['dash-1']);
  });

  it.each([
    ['garden', () => setActiveTenantSlug('anderer-garten')],
    ['account', (store: ReturnType<typeof storeShowing>) => void store.dispatch(clearAuth())],
  ])('does not send a waiting change once the %s is another one', async (_, leave) => {
    let answer: (value: unknown) => void = () => {};
    dashboardsApi.updateDashboardView.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const store = storeShowing(null);
    const saving = store.dispatch(saveDashboardLayout(change(null)));
    const creating = store.dispatch(
      changeDashboards({ type: 'create', name: 'Balkon', views: [{ name: null, layout: null }] }),
    );
    leave(store);
    answer(stored(null));
    await saving;

    expect((await creating).payload).toBe('otherDashboard');
    expect(dashboardsApi.changeDashboards).not.toHaveBeenCalled();
  });

  it('keeps what is shown when the server cannot be reached', async () => {
    dashboardsApi.changeDashboards.mockRejectedValue(new Error('Network Error'));
    const store = storeShowing(null);
    await store.dispatch(changeDashboards({ type: 'delete', key: 'dash-1' }));
    expect(keys(store)).toEqual(['dash-1']);
    expect(dashboardsApi.listDashboards).not.toHaveBeenCalled();
  });

  it('loads them again when they were loaded while the change was on its way', async () => {
    let answer: (value: unknown) => void = () => {};
    dashboardsApi.changeDashboards.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const store = storeShowing(null);
    const deleting = store.dispatch(changeDashboards({ type: 'delete', key: 'dash-1' }));
    await store.dispatch(fetchDashboards());
    dashboardsApi.listDashboards.mockResolvedValue([second]);
    answer({ deletedKey: 'dash-1' });
    await deleting;
    expect(keys(store)).toEqual(['dash-2']);
  });

  it('changes the ones in the browser in Light mode, refused with the code of the server', async () => {
    modeMock.isLightMode = true;
    keepInBrowser(stored(null, 1));
    const store = storeShowing(null);

    const refusal = await store.dispatch(changeDashboards({ type: 'delete', key: 'dash-1' }));
    expect(refusal).toMatchObject({ error: { code: 'LAST_DASHBOARD' } });
    await store.dispatch(changeDashboards({ type: 'duplicate', key: 'dash-1', name: 'Kopie' }));

    expect(keys(store)).toEqual(inBrowser());
    expect(keys(store)).toHaveLength(2);
    expect(dashboardsApi.changeDashboards).not.toHaveBeenCalled();
  });
});

describe('migrateLocalDashboards', () => {
  const layout: DashboardLayout = { schema_version: 2, widgets: [], placements: {} };
  const own = (key: string, over: Partial<UserDashboard> = {}): UserDashboard => ({
    ...stored(layout, 3),
    key,
    name: key,
    is_default: false,
    ...over,
  });
  const sentNames = () => dashboardsApi.changeDashboards.mock.calls.map(([c]) => (c as { name: string }).name);
  const migrate = async (into?: string) => (await createTestStore(authState()).dispatch(migrateLocalDashboards(into))).payload;

  beforeEach(() => {
    dashboardsApi.changeDashboards.mockResolvedValue({ dashboard: stored(layout, 1) });
  });

  it('moves every dashboard with its views and names, the default first', async () => {
    const views = [
      { view_id: 'a', name: 'Oben', revision: 4, layout },
      { view_id: 'b', name: null, revision: 0, layout: null },
    ];
    keepInBrowser(own('one'), own('two', { is_default: true, views }), own('three'));
    dashboardsApi.listDashboards.mockResolvedValue([stored(layout, 1)]);
    const store = createTestStore(authState());

    expect((await store.dispatch(migrateLocalDashboards())).payload).toBe(0);

    expect(sentNames()).toEqual(['two', 'one', 'three']);
    expect(dashboardsApi.changeDashboards.mock.calls[0][0]).toEqual({
      type: 'create',
      name: 'two',
      views: [
        { name: 'Oben', layout },
        { name: null, layout: null },
      ],
      replaceUntouched: true,
    });
    expect(browser.has(KEY)).toBe(false);
    expect(shownDashboardLayout(store)).toEqual(layout);
  });

  it('keeps what the server has no room for', async () => {
    keepInBrowser(own('one'), own('two'), own('three'));
    dashboardsApi.changeDashboards
      .mockResolvedValueOnce({ dashboard: stored(layout, 1) })
      .mockRejectedValue(refused('DASHBOARD_LIMIT_REACHED', 422));

    expect(await migrate()).toBe(2);
    expect(inBrowser()).toEqual(['two', 'three']);
  });

  it('a failure half way keeps the rest, and the next start sends only the rest', async () => {
    keepInBrowser(own('one'), own('two'), own('three'));
    dashboardsApi.changeDashboards
      .mockResolvedValueOnce({ dashboard: stored(layout, 1) })
      .mockRejectedValueOnce(new Error('Network Error'));

    await migrate();
    expect(inBrowser()).toEqual(['two', 'three']);
    expect(dashboardsApi.listDashboards).toHaveBeenCalledTimes(1);

    dashboardsApi.changeDashboards.mockClear();
    await migrate();
    expect(sentNames()).toEqual(['two', 'three']);
    expect(browser.has(KEY)).toBe(false);
  });

  it('stops when the garden changes half way', async () => {
    keepInBrowser(own('one'), own('two'), own('three'));
    dashboardsApi.changeDashboards
      .mockResolvedValueOnce({ dashboard: stored(layout, 1) })
      .mockImplementationOnce(async () => {
        setActiveTenantSlug('anderer-garten');
        return { dashboard: stored(layout, 1) };
      });
    await migrate();
    expect(sentNames()).toEqual(['one', 'two']);
    expect(inBrowser()).toEqual(['three']);
  });

  it('stops when the account signs out half way', async () => {
    keepInBrowser(own('one'), own('two'));
    const store = createTestStore(authState());
    dashboardsApi.changeDashboards.mockImplementationOnce(async () => {
      store.dispatch(clearAuth());
      return { dashboard: stored(layout, 1) };
    });
    await store.dispatch(migrateLocalDashboards());
    expect(sentNames()).toEqual(['one']);
    expect(inBrowser()).toEqual(['two']);
  });

  it('does not send a dashboard another tab has moved while this one waited', async () => {
    keepInBrowser(own('one'), own('two'));
    const request = vi.fn(async (_name: string, move: () => Promise<void>) => {
      keepInBrowser(own('two'));
      await move();
    });
    vi.stubGlobal('navigator', { ...navigator, locks: { request } });
    await migrate();
    expect(request).toHaveBeenCalledWith('kp-dashboards-takeover', expect.any(Function));
    expect(sentNames()).toEqual(['two']);
  });

  it.each([
    ['in Light mode', () => (modeMock.isLightMode = true)],
    ['when the local one was never changed', () => keepInBrowser(stored(null, 0))],
    ['when another account owns what is in this browser (#2117)', () => browser.set(OWNER_KEY, 'user-0')],
    ['while a decision about the former garden is open', () => systemApi.getTakeoverStatus.mockResolvedValue({ pending: true, eligible: true })],
    ['while nobody knows whether one is open', () => systemApi.getTakeoverStatus.mockRejectedValue(new Error('down'))],
  ])('sends nothing %s', async (_, given) => {
    keepInBrowser(own('one'));
    given();
    const before = browser.get(KEY);
    await migrate();
    expect(dashboardsApi.changeDashboards).not.toHaveBeenCalled();
    expect(browser.get(KEY)).toBe(before);
  });

  it('does not wait for a decision another account has to make', async () => {
    keepInBrowser(own('one'));
    systemApi.getTakeoverStatus.mockResolvedValue({ pending: true, eligible: false });
    await migrate();
    expect(sentNames()).toEqual(['one']);
  });

  it('goes only into the garden it was meant for', async () => {
    keepInBrowser(own('one'));
    await migrate('a-garden-that-is-not-active');
    expect(dashboardsApi.changeDashboards).not.toHaveBeenCalled();
    expect(inBrowser()).toEqual(['one']);
  });
});
