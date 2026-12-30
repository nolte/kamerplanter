import { Children, isValidElement, type ElementType, type ReactElement, type ReactNode } from 'react';
import { render } from '@testing-library/react';
import { Provider } from 'react-redux';
import { combineReducers, configureStore } from '@reduxjs/toolkit';
import { createMemoryRouter, RouterProvider, type InitialEntry, type RouteObject } from 'react-router-dom';
import { SnackbarProvider } from 'notistack';
import type { DashboardLayout, UserDashboard } from '@/api/types';
import { ThemeContextProvider } from '@/theme';
import uiReducer from '@/store/slices/uiSlice';
import botanicalFamiliesReducer from '@/store/slices/botanicalFamiliesSlice';
import speciesReducer from '@/store/slices/speciesSlice';
import sitesReducer from '@/store/slices/sitesSlice';
import substratesReducer from '@/store/slices/substratesSlice';
import plantInstancesReducer from '@/store/slices/plantInstancesSlice';
import { dashboardsFollowTheTenant } from '@/store/dashboardsFollowTheTenant';
import dashboardsReducer, { shownDashboardView } from '@/store/slices/dashboardsSlice';
import userPreferencesReducer from '@/store/slices/userPreferencesSlice';
import authReducer from '@/store/slices/authSlice';
import identificationReducer from '@/store/slices/identificationSlice';
import aiStatusReducer from '@/store/slices/aiStatusSlice';
import pestDetectionReducer from '@/store/slices/pestDetectionSlice';
import ipmReducer from '@/store/slices/ipmSlice';
import tenantsReducer from '@/store/slices/tenantSlice';
import successionPlansReducer from '@/store/slices/successionPlansSlice';
import overwinteringProfilesReducer from '@/store/slices/overwinteringProfilesSlice';
import seasonReducer from '@/store/slices/seasonSlice';
import dashboardReducer from '@/store/slices/dashboardSlice';
import plantingRunsReducer from '@/store/slices/plantingRunsSlice';
import tasksReducer from '@/store/slices/tasksSlice';
import harvestReducer from '@/store/slices/harvestSlice';
import postHarvestReducer from '@/store/slices/postHarvestSlice';
import careRemindersReducer from '@/store/slices/careRemindersSlice';
import wateringLogsReducer from '@/store/slices/wateringLogsSlice';
import fertilizersReducer from '@/store/slices/fertilizersSlice';
import activitiesReducer from '@/store/slices/activitiesSlice';
import nutrientPlansReducer from '@/store/slices/nutrientPlansSlice';
import offlineReducer from '@/store/slices/offlineSlice';

const slices = combineReducers({
  ui: uiReducer,
  botanicalFamilies: botanicalFamiliesReducer,
  species: speciesReducer,
  sites: sitesReducer,
  substrates: substratesReducer,
  plantInstances: plantInstancesReducer,
  userPreferences: userPreferencesReducer,
  auth: authReducer,
  identification: identificationReducer,
  aiStatus: aiStatusReducer,
  pestDetection: pestDetectionReducer,
  ipm: ipmReducer,
  tenants: tenantsReducer,
  successionPlans: successionPlansReducer,
  overwinteringProfiles: overwinteringProfilesReducer,
  season: seasonReducer,
  dashboard: dashboardReducer,
  dashboards: dashboardsReducer,
  plantingRuns: plantingRunsReducer,
  tasks: tasksReducer,
  harvest: harvestReducer,
  postHarvest: postHarvestReducer,
  careReminders: careRemindersReducer,
  wateringLogs: wateringLogsReducer,
  fertilizers: fertilizersReducer,
  activities: activitiesReducer,
  // Every slice `@/hooks/useCatalogue` can read must be mounted here, or a page
  // that reads a catalogue through it crashes on `state.<slice>` being undefined
  // — which surfaces as an unrelated render error, not as a missing reducer
  // (#1560). The registry in `useCatalogue.ts` is the list.
  nutrientPlans: nutrientPlansReducer,
  // The app bar's offline write buffer host (REQ-053 WP 9.4) reads it in every MainLayout render.
  offline: offlineReducer,
});

const rootReducer: typeof slices = (state, action) =>
  dashboardsFollowTheTenant(state as Partial<ReturnType<typeof slices>> | undefined, slices(state, action));

// Loosely-typed preloaded state: only the slices a given test cares about need
// to be supplied. configureStore fills the rest from each reducer's initial state.
type PreloadedState = Record<string, unknown>;

/** `state.dashboards` as it stands once the user's one dashboard is loaded with this layout (REQ-045). */
export function loadedDashboards(layout: DashboardLayout | null, revision = 1) {
  return dashboardsState([userDashboard(layout, revision)]);
}

/** `state.dashboards` once these dashboards are loaded. */
export function dashboardsState(items: UserDashboard[]) {
  return { status: 'ready' as const, items, loadId: 'seeded', saving: {} };
}

/** A dashboard with these views (`view_id`: name), each empty and stored once. */
export function dashboardWithViews(
  key: string,
  name: string | null,
  views: Record<string, string | null>,
  isDefault = false,
): UserDashboard {
  const layout: DashboardLayout = { schema_version: 2, widgets: [], placements: {} };
  return {
    ...userDashboard(null),
    key,
    name,
    is_default: isDefault,
    views: Object.entries(views).map(([view_id, viewName]) => ({ view_id, name: viewName, revision: 1, layout })),
  };
}

export function userDashboard(layout: DashboardLayout | null, revision = 1): UserDashboard {
  return {
    key: 'dash-1',
    schema_version: 3,
    name: null,
    order: 0,
    is_default: true,
    views: [{ view_id: 'view-1', name: null, revision, layout }],
    created_at: null,
    updated_at: null,
  };
}

/** The layout the dashboard page shows. */
export function shownDashboardLayout(store: TestStore): DashboardLayout | null | undefined {
  return shownDashboardView(store.getState().dashboards.items)?.view.layout;
}

export function createTestStore(preloadedState?: PreloadedState) {
  return configureStore({
    reducer: rootReducer,
    preloadedState: preloadedState as never,
  });
}

export type TestStore = ReturnType<typeof createTestStore>;

type ExpertiseLevel = 'beginner' | 'intermediate' | 'expert';

/**
 * Store seeded with a loaded user-preference experience level. Components that
 * gate fields behind {@link useExpertiseLevel} (ExpertiseFieldWrapper) show the
 * intermediate/expert fields only when a preference is actually loaded.
 */
export function createStoreWithExpertise(
  level: ExpertiseLevel,
  // Issue #587: sensor/monitoring surfaces (e.g. the monitoring widget category)
  // only appear when smart home is on. Defaults to false (pre-#587 behaviour).
  smartHomeEnabled = false,
  // #1402 C: a suite driving an installation-wide catalogue write also has to
  // declare whether its caller is a platform admin. Defaults to false, which is
  // the pre-#1402 behaviour of every existing caller.
  { platformAdmin = false }: { platformAdmin?: boolean } = {},
): TestStore {
  return createTestStore({
    ...LEAD_TENANT,
    ...authState({ platformAdmin }),
    userPreferences: {
      preferences: {
        key: 'pref-1',
        user_key: 'user-1',
        experience_level: level,
        onboarding_completed: true,
        locale: 'de',
        theme: 'light',
        watering_can_liters: 5,
        smart_home_enabled: smartHomeEnabled,
        module_visibility: {},
      },
      loading: false,
      error: null,
    },
    dashboards: loadedDashboards(null),
  });
}

/**
 * The auth slice seeded with a signed-in user, optionally a platform admin.
 *
 * Seven catalogue routers are installation-wide and carry `require_platform_admin`
 * since #1402 C — growth phases, location types, profiles, lifecycle configs,
 * activities, crop-rotation successors, enrichment. `useCanEditInstallationCatalogue`
 * reads `is_platform_admin` off this slice, so a suite that drives one of those
 * writes has to say which caller it is acting as.
 *
 * One definition, not one per suite. The pattern already existed inline in
 * `AccountSettingsInstanceGating` and was about to be copied into eight more files;
 * a second copy is what drifts when the auth slice gains a field.
 */
export function authState({ platformAdmin = false }: { platformAdmin?: boolean } = {}): PreloadedState {
  return {
    auth: {
      user: {
        key: 'user-1',
        display_name: 'Tester',
        email: 'tester@example.org',
        locale: 'de',
        timezone: 'Europe/Berlin',
        is_platform_admin: platformAdmin,
      },
      accessToken: 'tok',
      isAuthenticated: true,
      isLoading: false,
      error: null,
      initialized: true,
    },
  };
}

/**
 * Store whose acting user is a platform admin, so installation-wide catalogue
 * writes are offered. Extra preloaded slices are merged on top.
 */
export function createPlatformAdminStore(preloadedState?: PreloadedState): TestStore {
  return createTestStore({ ...LEAD_TENANT, ...authState({ platformAdmin: true }), ...(preloadedState ?? {}) });
}

type ModuleVisibilityState = 'enabled' | 'disabled';

/**
 * Store seeded with a loaded experience level plus REQ-042 module-visibility
 * overrides — for components/hooks that combine both signals.
 */
export function createStoreWithModuleOverrides(
  level: ExpertiseLevel,
  overrides: Record<string, ModuleVisibilityState>,
  // Issue #587: smart-home-gated modules (e.g. automation) only appear when this
  // is true. Defaults to false to preserve the pre-#587 behaviour of callers.
  smartHomeEnabled = false,
): TestStore {
  return createTestStore({
    ...LEAD_TENANT,
    userPreferences: {
      preferences: {
        key: 'pref-1',
        user_key: 'user-1',
        experience_level: level,
        onboarding_completed: true,
        locale: 'de',
        theme: 'light',
        watering_can_liters: 5,
        smart_home_enabled: smartHomeEnabled,
        module_visibility: overrides,
      },
      loading: false,
      error: null,
    },
    dashboards: loadedDashboards(null),
  });
}

/**
 * Store seeded with an active tenant in which the acting user holds `role`
 * (REQ-049 §2.3) — what `<RequireRole>` and `useTenantPermissions` decide on.
 *
 * `activeTenant: null` is a *different* input, not "role viewer": it is the
 * auth-bootstrap / stale-slug-recovery window, in which the guard must NOT
 * restrict. Pass `createTestStore()` for that case rather than a role here.
 */
export function tenantState(
  role: 'viewer' | 'grower' | 'lead',
  adminScopes: readonly string[] = [],
): PreloadedState {
  return {
    tenants: {
      activeTenant: {
        key: 'tenant-1',
        name: 'Testgarten',
        slug: 'testgarten',
        tenant_type: 'organization',
        description: null,
        role,
        admin_scopes: [...adminScopes],
        avatar_url: null,
        owner_key: 'user-1',
        max_members: 50,
        created_at: null,
        updated_at: null,
      },
      myTenants: [],
      isLoading: false,
      error: null,
    },
  };
}

export function createStoreWithTenantRole(
  role: 'viewer' | 'grower' | 'lead',
  adminScopes: readonly string[] = [],
): TestStore {
  return createTestStore(tenantState(role, adminScopes));
}

/**
 * The membership every convenience store seeds unless the suite says otherwise:
 * an active tenant in which the acting user is a **lead** (#1467).
 *
 * Before #1467 these builders seeded no tenant at all, which made
 * `useTenantPermissions()` answer `canDelete: false` everywhere. That was
 * invisible while no control read the flag; the moment the destructive controls
 * were bound to it, suites were asserting a control no *rendered* user had.
 * A suite that wants a lower rank still passes `createStoreWithTenantRole`.
 */
const LEAD_TENANT = tenantState('lead');

/**
 * Store seeded with the smart-home toggle enabled (issue #587). Sensor/actuator
 * surfaces are hidden until `smart_home_enabled` is true, so tests that exercise
 * that UI need this store. Experience level is left unknown (matches the null
 * default), so expertise-gated behaviour is unchanged.
 */
export function smartHomeState(enabled = true): PreloadedState {
  return {
    userPreferences: {
      preferences: {
        smart_home_enabled: enabled,
      },
      loading: false,
      error: null,
    },
  };
}

export function createStoreWithSmartHome(enabled = true): TestStore {
  return createTestStore({ ...LEAD_TENANT, ...smartHomeState(enabled) });
}

/**
 * The store a suite gets when it does not name one.
 *
 * Seeds an **active tenant in which the acting user is a lead** (#1467). Before
 * that issue the default was `createTestStore()` — no active tenant — which made
 * `useTenantPermissions()` answer `canDelete: false` for every page test. That
 * was harmless only as long as no production control read the flag; once the
 * destructive controls were bound to it, ~160 assertions in 29 suites were
 * asserting a control that a *real* signed-in member does see.
 *
 * "No active tenant" stays expressible and stays a *different* input: pass
 * `createTestStore()` explicitly, which is what the bootstrap / stale-slug
 * suites already do (see {@link createStoreWithTenantRole}).
 */
export function defaultRenderStore(): TestStore {
  return createTestStore(LEAD_TENANT);
}

export function renderWithProviders(
  ui: ReactElement,
  {
    store = defaultRenderStore(),
    route = '/',
    path = '*',
  }: { store?: TestStore; route?: InitialEntry; /** The route's pattern, for a page that reads its parameters. */ path?: string } = {},
) {
  const router = createMemoryRouter(
    [{ path, element: ui }, ...(path === '*' ? [] : [{ path: '*', element: <div data-testid="other-page" /> }])],
    { initialEntries: [route] },
  );
  return {
    store,
    // Exposed so a test can assert where a real link led (`router.state.location`) instead of
    // mocking `useNavigate` (#3047).
    router,
    ...render(
      <Provider store={store}>
        <ThemeContextProvider>
          <SnackbarProvider>
            <RouterProvider router={router} />
          </SnackbarProvider>
        </ThemeContextProvider>
      </Provider>,
    ),
  };
}

/** One addressable route of the constructed router tree. */
export interface FlatRoute {
  path: string;
  element: ReactNode;
}

/**
 * Every addressable route of a router tree, depth-first (#1261, #1336).
 *
 * Lives here rather than in each route test because two suites assert route
 * decisions from two tables, and a second copy of the traversal is the thing
 * that drifts: the platform-admin suite would keep walking a tree the
 * domain-role suite had learned to walk differently.
 */
export function flattenRoutes(routes: RouteObject[]): FlatRoute[] {
  const flat: FlatRoute[] = [];
  for (const route of routes) {
    if (route.path) flat.push({ path: route.path, element: route.element });
    if (route.children) flat.push(...flattenRoutes(route.children));
  }
  return flat;
}

/** The flattened route registered at `path`, or a failure naming it. */
export function findFlatRoute(routes: FlatRoute[], path: string): FlatRoute {
  const match = routes.find((route) => route.path === path);
  if (!match) throw new Error(`Route "${path}" is not registered in AppRoutes.tsx`);
  return match;
}

/**
 * The first element of type `type` anywhere in `node`'s subtree, or `null`.
 *
 * Deliberately **not** "is the outermost element this type": a route may nest
 * guards (`<RequirePlatformAdmin><RequireRole …>`), and a check that read only
 * the outer one reported the inner as absent — measured on
 * `scripts/check_route_role_guards.py`, whose text scan had the same hole and
 * passed a route wrapped in one axis while the table declared the other. Both
 * measurements of that rule now walk the whole subtree.
 */
export function findElementOfType(node: ReactNode, type: ElementType): ReactElement | null {
  if (!isValidElement(node)) return null;
  if (node.type === type) return node;
  const { children } = node.props as { children?: ReactNode };
  for (const child of Children.toArray(children)) {
    const found = findElementOfType(child, type);
    if (found) return found;
  }
  return null;
}
