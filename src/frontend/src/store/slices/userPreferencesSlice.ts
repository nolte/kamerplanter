import { createSlice, createAsyncThunk } from '@reduxjs/toolkit';
import type {
  UserPreference,
  ExperienceLevel,
  ModuleVisibilityState,
  DashboardLayout,
} from '@/api/types';
import * as api from '@/api/endpoints/userPreferences';
import { isLightMode } from '@/config/mode';
import {
  readLocalModuleVisibility,
  writeLocalModuleVisibility,
  clearLocalModuleVisibility,
} from '@/lib/moduleVisibilityStorage';
import {
  readLocalDashboardLayout,
  writeLocalDashboardLayout,
  clearLocalDashboardLayout,
} from '@/lib/dashboardLayoutStorage';
import type { RootState } from '@/store/store';
import { mayAdoptLocalData } from '@/lib/localDataOwner';
import { errorKey } from '@/api/errors';

/**
 * Bookkeeping for the optimistic dashboard-layout write: how many saves are in
 * flight, and the layout to fall back to when the last of them fails.
 */
interface DashboardLayoutSaves {
  inFlight: number;
  rollback: DashboardLayout | null;
}

interface UserPreferencesState {
  preferences: UserPreference | null;
  loading: boolean;
  error: string | null;
  /** Optional so a store seeded without it (tests, older call sites) still works. */
  dashboardLayoutSaves?: DashboardLayoutSaves;
}

const initialState: UserPreferencesState = {
  preferences: null,
  loading: false,
  error: null,
  dashboardLayoutSaves: { inFlight: 0, rollback: null },
};

/**
 * A reducer that replaces the whole preference while a layout save is in flight
 * also replaces what that save falls back to: the layout it just delivered.
 */
function refreshLayoutRollback(state: UserPreferencesState): void {
  if (state.dashboardLayoutSaves && state.dashboardLayoutSaves.inFlight > 0) {
    state.dashboardLayoutSaves.rollback = state.preferences?.dashboard_layout ?? null;
  }
}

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

/**
 * REQ-045 — persist the full personalized dashboard layout (set-semantics).
 * ``null`` resets to the experience-level default. In Light mode the layout
 * lives in localStorage; in Full mode it is PATCHed to the server.
 */
export const saveDashboardLayout = createAsyncThunk(
  'userPreferences/saveDashboardLayout',
  async (layout: DashboardLayout | null) => {
    if (isLightMode) {
      writeLocalDashboardLayout(layout);
      return layout;
    }
    const pref = await api.updatePreferences({ dashboard_layout: layout });
    return pref.dashboard_layout ?? null;
  },
);

/**
 * REQ-045 / REQ-027 — migrate a localStorage layout into the server-side
 * preference after a Light-mode user signs up. The local layout wins only when
 * the server has none yet.
 */
export const migrateLocalDashboardLayout = createAsyncThunk(
  'userPreferences/migrateLocalDashboardLayout',
  async (_: void, { getState }) => {
    if (isLightMode) return null;
    const local = readLocalDashboardLayout();
    if (!local) return null;
    const state = getState() as RootState;
    // Another account's leftovers on a shared browser stay where they are (#2117).
    if (!mayAdoptLocalData(state.auth?.user?.key)) return null;
    const serverHasLayout = state.userPreferences.preferences?.dashboard_layout != null;
    if (serverHasLayout) {
      clearLocalDashboardLayout();
      return null;
    }
    const pref = await api.updatePreferences({ dashboard_layout: local });
    clearLocalDashboardLayout();
    return pref;
  },
);

const userPreferencesSlice = createSlice({
  name: 'userPreferences',
  initialState,
  reducers: {
    clearError(state) {
      state.error = null;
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
        // In Light mode localStorage is the source of truth for overrides
        // and the personalized dashboard layout.
        if (isLightMode && state.preferences) {
          state.preferences.module_visibility = readLocalModuleVisibility();
          state.preferences.dashboard_layout = readLocalDashboardLayout();
        }
        refreshLayoutRollback(state);
      })
      .addCase(fetchPreferences.rejected, (state, action) => {
        state.loading = false;
        state.error = errorKey(action.error, 'errors.preferencesLoadFailed');
      })
      // Update
      .addCase(updateUserPreferences.fulfilled, (state, action) => {
        state.preferences = action.payload;
        refreshLayoutRollback(state);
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
      // REQ-045 dashboard layout — optimistic update so rapid consecutive
      // edits (toggle/reorder/resize) each read the latest layout instead of
      // racing on the pre-PATCH store value (lost-update bug).
      //
      // The first save of a burst remembers the layout it replaces; a save
      // that succeeds moves that mark forward. When a save fails and no other
      // is in flight, the store falls back to the mark (#3371) — without it the
      // dashboard showed a layout the server never took, until the next reload.
      .addCase(saveDashboardLayout.pending, (state, action) => {
        const saves = (state.dashboardLayoutSaves ??= { inFlight: 0, rollback: null });
        if (saves.inFlight === 0) {
          saves.rollback = state.preferences?.dashboard_layout ?? null;
        }
        saves.inFlight += 1;
        if (state.preferences) {
          state.preferences.dashboard_layout = action.meta.arg;
        }
      })
      .addCase(saveDashboardLayout.fulfilled, (state, action) => {
        const saves = (state.dashboardLayoutSaves ??= { inFlight: 0, rollback: null });
        saves.inFlight = Math.max(0, saves.inFlight - 1);
        saves.rollback = action.payload;
        if (state.preferences) {
          // Reconcile with the server-sanitized layout (unknown widgets dropped).
          state.preferences.dashboard_layout = action.payload;
        }
      })
      .addCase(saveDashboardLayout.rejected, (state) => {
        const saves = (state.dashboardLayoutSaves ??= { inFlight: 0, rollback: null });
        saves.inFlight = Math.max(0, saves.inFlight - 1);
        // A later save still in flight owns the optimistic value; it settles it.
        if (saves.inFlight === 0 && state.preferences) {
          state.preferences.dashboard_layout = saves.rollback;
        }
      })
      .addCase(migrateLocalDashboardLayout.fulfilled, (state, action) => {
        if (action.payload) {
          state.preferences = action.payload;
          refreshLayoutRollback(state);
        }
      });
  },
});

export const { clearError } = userPreferencesSlice.actions;
export default userPreferencesSlice.reducer;
