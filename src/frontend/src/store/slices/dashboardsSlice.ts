import { createSlice, createAsyncThunk, type PayloadAction } from '@reduxjs/toolkit';
import type { DashboardLayout, DashboardView, UserDashboard } from '@/api/types';
import {
  changeDashboards as changeOnServer,
  isDashboardConflict,
  listDashboards,
  updateDashboardView,
  type DashboardChange,
  type DashboardChangeResult,
} from '@/api/endpoints/dashboards';
import { getTakeoverStatus } from '@/api/endpoints/system';
import { getActiveTenantSlug } from '@/api/client';
import { isApiError } from '@/api/errors';
import { isLightMode } from '@/config/mode';
import {
  changeLocalDashboards,
  isUntouched,
  readLocalDashboards,
  removeLocalDashboard,
  writeLocalDashboardView,
} from '@/lib/dashboardLayoutStorage';
import type { DashboardAddress } from '@/lib/dashboardAddress';
import { mayAdoptLocalData } from '@/lib/localDataOwner';
import { registerLazySlice } from '@/store/lazySlices';
import type { RootState } from '@/store/store';

/**
 * REQ-045 §3.7 — the user's dashboards in the active tenant, and the bookkeeping of the optimistic layout writes.
 *
 * Not part of the initial bundle (UI-NFR-003 R-013): whoever imports this module mounts the slice. Until then, and
 * after the active tenant changed (`dashboardsFollowTheTenant`), `state.dashboards` is `undefined` = not loaded.
 */
export interface DashboardsState {
  status: 'idle' | 'loading' | 'ready' | 'failed';
  items: UserDashboard[];
  /** The latest load. A slower answer of an earlier one (another tenant's) is dropped. */
  loadId: string | null;
  /** The views with saves on their way, by {@link viewRef}. */
  saving: Record<string, SavingView>;
}

interface SavingView {
  requests: string[];
  /** The layout to fall back to when the last of them fails. */
  rollback: DashboardLayout | null;
}

const noDashboards: DashboardsState = { status: 'idle', items: [], loadId: null, saving: {} };

const viewRef = (dashboardKey: string, viewId: string) => `${dashboardKey}/${viewId}`;

export interface ShownDashboardView {
  dashboard: UserDashboard;
  view: DashboardView;
}

/** The view an address names, by default the first one of the default dashboard; `null` when there is no such view. */
export function shownDashboardView(
  items: UserDashboard[],
  { dashboardKey, viewId }: DashboardAddress = {},
): ShownDashboardView | null {
  const dashboard =
    dashboardKey === undefined
      ? (items.find((d) => d.is_default) ?? items[0])
      : items.find((d) => d.key === dashboardKey);
  const view = viewId === undefined ? dashboard?.views[0] : dashboard?.views.find((v) => v.view_id === viewId);
  return dashboard && view ? { dashboard, view } : null;
}

const dashboardsOf = (state: unknown) => (state as RootState).dashboards ?? noDashboards;

const accountOf = (state: unknown) => (state as RootState).auth?.user?.key;

/** Load the user's dashboards in the active tenant (Light mode: this browser's). */
export const fetchDashboards = createAsyncThunk('dashboards/fetch', async () =>
  isLightMode ? readLocalDashboards() : listDashboards(),
);

/** Released when the previous write has been answered: every save names the revision the one before it produced. */
let lastWrite: Promise<void> = Promise.resolve();

/** Run *write* once every write before it has been answered. */
async function inTurn<Result>(write: () => Promise<Result>): Promise<Result> {
  const previous = lastWrite;
  let release = () => {};
  lastWrite = new Promise((resolve) => {
    release = resolve;
  });
  try {
    await previous;
    return await write();
  } finally {
    release();
  }
}

/** A layout, and the view it was made for. */
export interface DashboardLayoutChange {
  layout: DashboardLayout | null;
  dashboardKey: string;
  viewId: string;
}

/**
 * Why a save was not made: the view was changed elsewhere, or the view the layout was made for is not among the
 * loaded ones any more (the garden changed, it was deleted).
 */
export type DashboardSaveRefusal = 'conflict' | 'otherDashboard';

function findView(items: UserDashboard[], dashboardKey: string, viewId: string): DashboardView | undefined {
  return items.find((d) => d.key === dashboardKey)?.views.find((v) => v.view_id === viewId);
}

/**
 * REQ-045 — write the layout of a view (set-semantics; ``null`` = experience-level default).
 *
 * Saves run one after another. A view changed elsewhere meanwhile is rejected with ``'conflict'`` after the stored
 * version was loaded; a save that was waiting behind it was made on the version nobody has any more and is rejected
 * the same way instead of overwriting the other device's change (§3.2).
 */
export const saveDashboardLayout = createAsyncThunk<
  UserDashboard,
  DashboardLayoutChange,
  { rejectValue: DashboardSaveRefusal }
>('dashboards/saveLayout', async ({ layout, dashboardKey, viewId }, { dispatch, getState, rejectWithValue }) => {
  const { loadId } = dashboardsOf(getState());
  return inTurn(async () => {
    const now = dashboardsOf(getState());
    const view = findView(now.items, dashboardKey, viewId);
    if (!view) return rejectWithValue('otherDashboard');
    if (now.loadId !== loadId) return rejectWithValue('conflict');
    try {
      const saved = isLightMode
        ? writeLocalDashboardView(dashboardKey, viewId, layout, view.revision)
        : await updateDashboardView(dashboardKey, viewId, layout, view.revision);
      if (saved) {
        // Before the next save runs, which reads the revision from the store.
        dispatch(viewStored({ dashboard: saved, viewId }));
        return saved;
      }
    } catch (error) {
      if (isApiError(error) && error.statusCode === 404) {
        // Deleted elsewhere. What is stored now shows whether the view or the whole dashboard is gone.
        await dispatch(fetchDashboards());
        return rejectWithValue('otherDashboard');
      }
      if (!isDashboardConflict(error)) throw error;
    }
    await dispatch(fetchDashboards());
    return rejectWithValue('conflict');
  });
});

/** Whether a change was refused because what is shown is not what is stored, by the server or by this browser. */
function isOutdated(error: unknown): boolean {
  if (isApiError(error)) return error.statusCode === 409 || error.statusCode === 404;
  const { code } = error as { code?: unknown };
  return code === 'DASHBOARD_STRUCTURE_CONFLICT' || code === 'NOT_FOUND';
}

/**
 * REQ-045 §3.2 — create, name, order, copy, reset or delete dashboards and views, in turn with the saves.
 *
 * Not optimistic. Refused because of a change made elsewhere (409), or for a dashboard that is gone (404), it loads
 * the stored ones before it rejects. A change still waiting when the garden or the account is another one is
 * rejected with ``'otherDashboard'``: it was not made for that one.
 */
export const changeDashboards = createAsyncThunk<
  DashboardChangeResult,
  DashboardChange,
  { rejectValue: 'otherDashboard' }
>(
  'dashboards/change',
  async (change, { dispatch, getState, rejectWithValue }) => {
    const before = dashboardsOf(getState()).loadId;
    const account = accountOf(getState());
    const garden = getActiveTenantSlug();
    return inTurn(async () => {
      if (accountOf(getState()) !== account || getActiveTenantSlug() !== garden) {
        return rejectWithValue('otherDashboard');
      }
      try {
        const result = isLightMode ? changeLocalDashboards(change) : await changeOnServer(change);
        const { status, loadId } = dashboardsOf(getState());
        if (status === 'ready' && loadId === before) dispatch(changeStored(result));
        // Loaded again meanwhile, perhaps from before this change: what is shown must not miss it.
        else await dispatch(fetchDashboards());
        return result;
      } catch (error) {
        if (isOutdated(error)) await dispatch(fetchDashboards());
        throw error;
      }
    });
  },
);

/** The browser's lock where it has one (secure contexts), so two tabs opened at once do not both move a dashboard. */
function oneTabAtATime<Result>(move: () => Promise<Result>): Promise<Result> {
  return navigator.locks ? navigator.locks.request('kp-dashboards-takeover', move) : move();
}

/**
 * REQ-045 §3.7 / REQ-027 — move this browser's dashboards into the active tenant after a Light-mode user signs up.
 * They are added to the account's own; the first one replaces a dashboard that was never changed.
 *
 * While the account still has to decide about the former Light-mode garden (#1855) nothing happens: they belong to
 * that garden if it is taken over, and `LightModeTakeoverDialog` calls this again after the decision, with the
 * garden taken over as `into`. Each one is removed here only once the server has stored it; every failure, also of
 * the question whether a decision is open, leaves the rest for the next start.
 *
 * Resolves to the number of dashboards the server refused (the limit of 10 is reached), `null` when none was sent.
 */
export const migrateLocalDashboards = createAsyncThunk(
  'dashboards/migrateLocal',
  async (into: string | undefined, { dispatch, getState }): Promise<number | null> => {
    if (isLightMode) return null;
    const local = () => readLocalDashboards().filter((dashboard) => !isUntouched(dashboard));
    if (local().length === 0) return null;
    // Another account's leftovers on a shared browser stay where they are (#2117).
    if (!mayAdoptLocalData(accountOf(getState()))) return null;
    const takeover = await getTakeoverStatus();
    if (takeover.pending && takeover.eligible) return null;

    const outcome = { moved: 0, refused: 0 };
    let garden = into;
    try {
      await oneTabAtATime(async () => {
        // The default first: it is the one that takes the place of an unchanged dashboard.
        for (const dashboard of local().sort((a, b) => Number(b.is_default) - Number(a.is_default))) {
          if (garden !== undefined && getActiveTenantSlug() !== garden) return;
          if (!mayAdoptLocalData(accountOf(getState()))) return;
          const views = dashboard.views.map(({ name, layout }) => ({ name, layout }));
          try {
            await changeOnServer({ type: 'create', name: dashboard.name, views, replaceUntouched: true });
          } catch (error) {
            if (!isApiError(error) || error.statusCode !== 422) throw error;
            outcome.refused += 1;
            continue;
          }
          outcome.moved += 1;
          removeLocalDashboard(dashboard.key);
          garden ??= getActiveTenantSlug() ?? undefined;
        }
      });
    } finally {
      // The page may have loaded, or be loading, the state from before the take-over.
      if (outcome.moved > 0) await dispatch(fetchDashboards());
    }
    return outcome.moved + outcome.refused > 0 ? outcome.refused : null;
  },
);

/** The stored state of a view. While saves of it are on their way, what is shown follows the last of them. */
function storeView(state: DashboardsState, dashboardKey: string, view: DashboardView, stored: DashboardView): void {
  const saving = state.saving[viewRef(dashboardKey, view.view_id)];
  if (saving) saving.rollback = stored.layout;
  else view.layout = stored.layout;
  view.revision = stored.revision;
}

function storeDashboard(state: DashboardsState, stored: UserDashboard): void {
  const index = state.items.findIndex((d) => d.key === stored.key);
  const before = state.items[index];
  const views = stored.views.map((view) => {
    const shown = before?.views.find((v) => v.view_id === view.view_id);
    const next = { ...view, layout: shown ? shown.layout : view.layout };
    storeView(state, stored.key, next, view);
    return next;
  });
  if (stored.is_default) for (const other of state.items) other.is_default = false;
  if (before) state.items[index] = { ...stored, views };
  else state.items.push({ ...stored, views });
}

/** The last save of a burst settles what is shown: the stored layout, also when that save itself failed. */
function settleSave(
  state: DashboardsState,
  { meta }: { meta: { requestId: string; arg: DashboardLayoutChange } },
): void {
  const { dashboardKey, viewId } = meta.arg;
  const saving = state.saving[viewRef(dashboardKey, viewId)];
  // A save of dashboards that are no longer loaded (sign-out, another tenant) settles nothing.
  if (!saving?.requests.includes(meta.requestId)) return;
  saving.requests = saving.requests.filter((id) => id !== meta.requestId);
  if (saving.requests.length > 0) return;
  const view = findView(state.items, dashboardKey, viewId);
  if (view) view.layout = saving.rollback;
  delete state.saving[viewRef(dashboardKey, viewId)];
}

const dashboardsSlice = createSlice({
  name: 'dashboards',
  initialState: noDashboards,
  reducers: {
    /** A save was answered. Only its view: the answer may be older than what was loaded of the others. */
    viewStored(state, { payload }: PayloadAction<{ dashboard: UserDashboard; viewId: string }>) {
      const { dashboard, viewId } = payload;
      const view = findView(state.items, dashboard.key, viewId);
      const stored = findView([dashboard], dashboard.key, viewId);
      if (view && stored) storeView(state, dashboard.key, view, stored);
    },
    changeStored(state, { payload }: PayloadAction<DashboardChangeResult>) {
      if (payload.dashboard) storeDashboard(state, payload.dashboard);
      if (payload.items) {
        for (const dashboard of payload.items) storeDashboard(state, dashboard);
        const shown = new Map(state.items.map((d) => [d.key, d]));
        state.items = payload.items.flatMap((d) => shown.get(d.key) ?? []);
      }
      if (payload.deletedKey) {
        state.items = state.items.filter((d) => d.key !== payload.deletedKey);
        // As the server does it (§3.2).
        if (state.items[0] && !state.items.some((d) => d.is_default)) state.items[0].is_default = true;
      }
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchDashboards.pending, (state, action) => {
        state.loadId = action.meta.requestId;
        // A reload keeps what is shown (and an edit session on it) until it is answered.
        if (state.status !== 'ready') state.status = 'loading';
      })
      .addCase(fetchDashboards.fulfilled, (state, action) => {
        if (state.loadId !== action.meta.requestId) return;
        state.status = 'ready';
        state.items = action.payload;
        for (const { key, views } of action.payload) {
          for (const view of views) {
            const saving = state.saving[viewRef(key, view.view_id)];
            if (saving) saving.rollback = view.layout;
          }
        }
      })
      .addCase(fetchDashboards.rejected, (state, action) => {
        if (state.loadId !== action.meta.requestId) return;
        if (state.status !== 'ready') state.status = 'failed';
      })
      // Optimistic, so rapid consecutive edits (add/reorder/resize) each read the latest layout instead of racing on
      // the value from before the write (lost-update bug).
      //
      // The first save of a burst remembers the layout it replaces; a save that succeeds moves that mark forward.
      // When a save fails and no other of its view is in flight, the view falls back to the mark (#3371) — without
      // it the dashboard showed a layout the server never took, until the next reload.
      .addCase(saveDashboardLayout.pending, (state, { meta }) => {
        const { dashboardKey, viewId, layout } = meta.arg;
        const view = findView(state.items, dashboardKey, viewId);
        if (!view) return;
        const saving = (state.saving[viewRef(dashboardKey, viewId)] ??= { requests: [], rollback: view.layout });
        saving.requests.push(meta.requestId);
        view.layout = layout;
      })
      .addCase(saveDashboardLayout.fulfilled, settleSave)
      .addCase(saveDashboardLayout.rejected, settleSave);
  },
});

registerLazySlice(dashboardsSlice);

export const { viewStored, changeStored } = dashboardsSlice.actions;
export default dashboardsSlice.reducer;
