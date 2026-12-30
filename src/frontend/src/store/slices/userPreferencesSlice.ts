import { createSlice, createAsyncThunk, type PayloadAction } from '@reduxjs/toolkit';
import type {
  UserPreference,
  ExperienceLevel,
  ModuleVisibilityState,
  DashboardLayout,
  DashboardView,
  UserDashboard,
} from '@/api/types';
import * as api from '@/api/endpoints/userPreferences';
import {
  isDashboardConflict,
  listDashboards,
  updateDashboardView,
} from '@/api/endpoints/dashboards';
import { getTakeoverStatus } from '@/api/endpoints/system';
import { getActiveTenantSlug } from '@/api/client';
import { isLightMode } from '@/config/mode';
import {
  readLocalModuleVisibility,
  writeLocalModuleVisibility,
  clearLocalModuleVisibility,
} from '@/lib/moduleVisibilityStorage';
import type { RootState } from '@/store/store';
import { mayAdoptLocalData } from '@/lib/localDataOwner';
import { errorKey } from '@/api/errors';

/**
 * REQ-045 §3.7 — the user's dashboards in the active tenant, and the bookkeeping of the optimistic layout write.
 */
interface DashboardsState {
  status: 'idle' | 'loading' | 'ready' | 'failed';
  items: UserDashboard[];
  /** The latest load. A slower answer of an earlier one (another tenant's) is dropped. */
  loadId: string | null;
  /** The saves on their way, by request id. */
  saving: string[];
  /** The layout to fall back to when the last of them fails. */
  rollback: DashboardLayout | null;
}

interface UserPreferencesState {
  preferences: UserPreference | null;
  loading: boolean;
  error: string | null;
  /** Optional so a store seeded without it (tests) still works. */
  dashboards?: DashboardsState;
}

/** Not loaded. `rootReducer` returns to it when the active tenant changes. */
export const noDashboards: DashboardsState = {
  status: 'idle',
  items: [],
  loadId: null,
  saving: [],
  rollback: null,
};

const initialState: UserPreferencesState = {
  preferences: null,
  loading: false,
  error: null,
  dashboards: noDashboards,
};

/** The view the dashboard page shows and the settings section edits: the first one of the default dashboard. */
export function shownDashboardView(
  items: UserDashboard[],
): { dashboard: UserDashboard; view: DashboardView } | null {
  const dashboard = items.find((d) => d.is_default) ?? items[0];
  return dashboard ? { dashboard, view: dashboard.views[0] } : null;
}

/**
 * Light mode's dashboards in this browser, with the widget catalog that reads them. Loaded on demand: the store is
 * part of the initial bundle, which has no room for the catalog (UI-NFR-003 R-013).
 */
const localDashboards = () => import('@/lib/dashboardLayoutStorage');

const dashboardsOf = (state: RootState) => state.userPreferences.dashboards ?? noDashboards;

export const fetchPreferences = createAsyncThunk(
  'userPreferences/fetch',
  async () => {
    return api.getPreferences();
  },
);

export const updateUserPreferences = createAsyncThunk(
  'userPreferences/update',
  async (payload: {
    updates: {
      experience_level?: ExperienceLevel;
      locale?: string;
      theme?: string;
      onboarding_completed?: boolean;
      watering_can_liters?: number;
      smart_home_enabled?: boolean;
      kiosk_enabled?: boolean;
      high_contrast?: boolean;
      module_visibility?: Record<string, ModuleVisibilityState>;
    };
  }) => {
    return api.updatePreferences(payload.updates);
  },
);

/**
 * REQ-042 — persist the full override set (set-semantics). In Light mode the
 * overrides live in localStorage; in Full mode they are PATCHed to the server.
 */
export const saveModuleVisibility = createAsyncThunk(
  'userPreferences/saveModuleVisibility',
  async (overrides: Record<string, ModuleVisibilityState>) => {
    if (isLightMode) {
      writeLocalModuleVisibility(overrides);
      return overrides;
    }
    const pref = await api.updatePreferences({ module_visibility: overrides });
    return pref.module_visibility ?? {};
  },
);

/**
 * REQ-042 / REQ-027 — migrate localStorage overrides into the server-side
 * preference after a Light-mode user signs up. Local entries win on conflict.
 */
export const migrateLocalModuleVisibility = createAsyncThunk(
  'userPreferences/migrateLocalModuleVisibility',
  async (_: void, { getState }) => {
    if (isLightMode) return null;
    const local = readLocalModuleVisibility();
    if (Object.keys(local).length === 0) return null;
    const state = getState() as RootState;
    // Another account's leftovers on a shared browser stay where they are (#2117).
    if (!mayAdoptLocalData(state.auth?.user?.key)) return null;
    const current = state.userPreferences.preferences?.module_visibility ?? {};
    const merged = { ...current, ...local };
    const pref = await api.updatePreferences({ module_visibility: merged });
    clearLocalModuleVisibility();
    return pref;
  },
);

/** REQ-045 §3.7 — load the user's dashboards in the active tenant (Light mode: this browser's). */
export const fetchDashboards = createAsyncThunk('userPreferences/fetchDashboards', async () =>
  isLightMode ? (await localDashboards()).readLocalDashboards() : listDashboards(),
);

/** Released when the previous save has been answered: every save names the revision the one before it produced. */
let lastSave: Promise<void> = Promise.resolve();

/** A layout, and the view it was made for. */
export interface DashboardLayoutChange {
  layout: DashboardLayout | null;
  dashboardKey: string;
  viewId: string;
}

/**
 * Why a save was not made: the view was changed elsewhere, or another dashboard than the one the layout was made
 * for is shown by now (the garden changed).
 */
export type DashboardSaveRefusal = 'conflict' | 'otherDashboard';

/** The shown view, if it is the one *change* was made for. */
function targetOf(items: UserDashboard[], change: DashboardLayoutChange): DashboardView | null {
  const shown = shownDashboardView(items);
  return shown?.dashboard.key === change.dashboardKey && shown.view.view_id === change.viewId ? shown.view : null;
}

/**
 * REQ-045 — write the layout of the shown view (set-semantics; ``null`` = experience-level default).
 *
 * Saves run one after another. A view changed elsewhere meanwhile is rejected with ``'conflict'`` after the stored
 * version was loaded; a save that was waiting behind it was made on the version nobody has any more and is rejected
 * the same way instead of overwriting the other device's change (§3.2).
 */
export const saveDashboardLayout = createAsyncThunk<
  UserDashboard,
  DashboardLayoutChange,
  { rejectValue: DashboardSaveRefusal }
>('userPreferences/saveDashboardLayout', async (change, { dispatch, getState, rejectWithValue }) => {
  const read = () => dashboardsOf(getState() as RootState);
  const { loadId } = read();
  const { layout, dashboardKey, viewId } = change;

  const previous = lastSave;
  let release = () => {};
  lastSave = new Promise((resolve) => {
    release = resolve;
  });
  try {
    await previous;
    const now = read();
    const view = targetOf(now.items, change);
    if (!view) return rejectWithValue('otherDashboard');
    if (now.loadId !== loadId) return rejectWithValue('conflict');
    const saved = isLightMode
      ? (await localDashboards()).writeLocalDashboardView(dashboardKey, viewId, layout, view.revision)
      : await updateDashboardView(dashboardKey, viewId, layout, view.revision);
    if (saved) {
      // Before the next save is released, which reads the revision from the store.
      dispatch(dashboardStored(saved));
      return saved;
    }
  } catch (error) {
    if (!isDashboardConflict(error)) throw error;
  } finally {
    release();
  }
  await dispatch(fetchDashboards());
  return rejectWithValue('conflict');
});

/**
 * REQ-045 §3.7 / REQ-027 — take this browser's dashboard over into the active tenant after a Light-mode user signs
 * up. Only when there is no layout of the account's own yet; otherwise the server's wins.
 *
 * While the account still has to decide about the former Light-mode garden (#1855) nothing happens: the dashboard
 * belongs to that garden if it is taken over, and `LightModeTakeoverDialog` dispatches this again after the
 * decision, with the garden taken over as `into`. The local copy goes only once the server holds a layout; every
 * failure, also of the question whether a decision is open, leaves it for the next start.
 */
export const migrateLocalDashboardLayout = createAsyncThunk(
  'userPreferences/migrateLocalDashboardLayout',
  async (into: string | undefined, { dispatch, getState }) => {
    if (isLightMode) return null;
    const { readLocalDashboards, clearLocalDashboards } = await localDashboards();
    const local = shownDashboardView(readLocalDashboards());
    if (!local?.view.layout) return null;
    // Another account's leftovers on a shared browser stay where they are (#2117).
    if (!mayAdoptLocalData((getState() as RootState).auth?.user?.key)) return null;
    const takeover = await getTakeoverStatus();
    if (takeover.pending && takeover.eligible) return null;
    if (into !== undefined && getActiveTenantSlug() !== into) return null;
    const own = await listDashboards();
    const target = shownDashboardView(own);
    const untouched =
      own.length === 1 && target !== null && target.view.revision === 0 && target.view.layout === null;
    if (!untouched) {
      clearLocalDashboards();
      return null;
    }
    // Its key names the tenant too: written into another one it is a 404, and the local copy stays.
    const saved = await updateDashboardView(
      target.dashboard.key,
      target.view.view_id,
      local.view.layout,
      target.view.revision,
    );
    clearLocalDashboards();
    // The page may have loaded, or be loading, the state from before the take-over.
    await dispatch(fetchDashboards());
    return saved;
  },
);

function draftDashboards(state: UserPreferencesState): DashboardsState {
  state.dashboards ??= { ...noDashboards, items: [], saving: [] };
  return state.dashboards;
}

/** The last save of a burst settles what is shown: the stored layout, also when that save itself failed. */
function settleSave(state: UserPreferencesState, action: { meta: { requestId: string } }): void {
  const dashboards = state.dashboards;
  if (!dashboards?.saving.includes(action.meta.requestId)) return;
  dashboards.saving = dashboards.saving.filter((id) => id !== action.meta.requestId);
  const shown = shownDashboardView(dashboards.items);
  if (dashboards.saving.length === 0 && shown) shown.view.layout = dashboards.rollback;
}

const userPreferencesSlice = createSlice({
  name: 'userPreferences',
  initialState,
  reducers: {
    clearError(state) {
      state.error = null;
    },
    /** A save was answered: its revision and layout are the stored ones; what is shown follows the last save. */
    dashboardStored(state, action: PayloadAction<UserDashboard>) {
      const dashboards = draftDashboards(state);
      const shown = shownDashboardView(dashboards.items);
      const stored = action.payload.views.find((v) => v.view_id === shown?.view.view_id);
      if (shown?.dashboard.key !== action.payload.key || !stored) return;
      shown.view.revision = stored.revision;
      dashboards.rollback = stored.layout;
    },
  },
  extraReducers: (builder) => {
    builder
      // Fetch
      .addCase(fetchPreferences.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(fetchPreferences.fulfilled, (state, action) => {
        state.loading = false;
        state.preferences = action.payload;
        // In Light mode localStorage is the source of truth for overrides.
        if (isLightMode && state.preferences) {
          state.preferences.module_visibility = readLocalModuleVisibility();
        }
      })
      .addCase(fetchPreferences.rejected, (state, action) => {
        state.loading = false;
        state.error = errorKey(action.error, 'errors.preferencesLoadFailed');
      })
      // Update
      .addCase(updateUserPreferences.fulfilled, (state, action) => {
        state.preferences = action.payload;
      })
      // REQ-042 module visibility
      .addCase(saveModuleVisibility.fulfilled, (state, action) => {
        if (state.preferences) {
          state.preferences.module_visibility = action.payload;
        }
      })
      .addCase(migrateLocalModuleVisibility.fulfilled, (state, action) => {
        if (action.payload) {
          state.preferences = action.payload;
        }
      })
      // REQ-045 §3.7 — the dashboards of the active tenant
      .addCase(fetchDashboards.pending, (state, action) => {
        const dashboards = draftDashboards(state);
        dashboards.loadId = action.meta.requestId;
        // A reload keeps what is shown (and an edit session on it) until it is answered.
        if (dashboards.status !== 'ready') dashboards.status = 'loading';
      })
      .addCase(fetchDashboards.fulfilled, (state, action) => {
        const dashboards = draftDashboards(state);
        if (dashboards.loadId !== action.meta.requestId) return;
        dashboards.status = 'ready';
        dashboards.items = action.payload;
        dashboards.rollback = shownDashboardView(action.payload)?.view.layout ?? null;
      })
      .addCase(fetchDashboards.rejected, (state, action) => {
        const dashboards = draftDashboards(state);
        if (dashboards.loadId !== action.meta.requestId) return;
        if (dashboards.status !== 'ready') dashboards.status = 'failed';
      })
      // Optimistic update so rapid consecutive edits (toggle/reorder/resize)
      // each read the latest layout instead of racing on the pre-PATCH store
      // value (lost-update bug).
      //
      // The first save of a burst remembers the layout it replaces; a save
      // that succeeds moves that mark forward. When a save fails and no other
      // is in flight, the store falls back to the mark (#3371) — without it the
      // dashboard showed a layout the server never took, until the next reload.
      // A save of dashboards that are no longer loaded (sign-out, another
      // tenant) is not in `saving` and settles nothing.
      .addCase(saveDashboardLayout.pending, (state, action) => {
        const dashboards = draftDashboards(state);
        const view = targetOf(dashboards.items, action.meta.arg);
        if (!view) return;
        if (dashboards.saving.length === 0) dashboards.rollback = view.layout;
        dashboards.saving.push(action.meta.requestId);
        view.layout = action.meta.arg.layout;
      })
      .addCase(saveDashboardLayout.fulfilled, settleSave)
      .addCase(saveDashboardLayout.rejected, settleSave);
  },
});

export const { clearError, dashboardStored } = userPreferencesSlice.actions;
export default userPreferencesSlice.reducer;
