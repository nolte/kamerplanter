import { afterEach, describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import type { DashboardLayout, TakeoverStatus, TenantWithRole } from '@/api/types';
import LightModeTakeoverDialog from '@/components/tenants/LightModeTakeoverDialog';
import { getActiveTenantSlug, setActiveTenantSlug } from '@/api/client';
import { migrateLocalDashboardLayout } from '@/store/slices/userPreferencesSlice';
import { authState, createTestStore, renderWithProviders, userDashboard } from '@/test/helpers';

/**
 * REQ-027 Szenario 5/6 (#1855) — after the switch from light to full mode the platform admin (or the
 * first account) is asked whether the light-mode garden becomes theirs. Accepting switches to it,
 * declining keeps it, "later" only closes the dialog.
 */

vi.mock('@/api/endpoints/system', () => ({
  getTakeoverStatus: vi.fn(),
  decideTakeover: vi.fn(),
}));
vi.mock('@/api/endpoints/auth', async () => ({
  ...(await vi.importActual<typeof import('@/api/endpoints/auth')>('@/api/endpoints/auth')),
  getProfile: vi.fn(),
  listProviders: vi.fn(),
}));
vi.mock('@/api/endpoints/tenants', async () => ({
  ...(await vi.importActual<typeof import('@/api/endpoints/tenants')>('@/api/endpoints/tenants')),
  listMyTenants: vi.fn(),
}));

const dashboardsApi = vi.hoisted(() => ({ listDashboards: vi.fn(), updateDashboardView: vi.fn() }));
vi.mock('@/api/endpoints/dashboards', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/endpoints/dashboards')>()),
  ...dashboardsApi,
}));

const systemApi = await import('@/api/endpoints/system');
const authApi = await import('@/api/endpoints/auth');
const tenantApi = await import('@/api/endpoints/tenants');
const getStatus = systemApi.getTakeoverStatus as ReturnType<typeof vi.fn>;
const decide = systemApi.decideTakeover as ReturnType<typeof vi.fn>;

const OPEN: TakeoverStatus = {
  pending: true,
  eligible: true,
  tenant_key: 'system-tenant',
  tenant_name: 'Mein Garten',
  tenant_slug: 'mein-garten',
  resource_counts: { plants: 30, sites: 3, planting_runs: 0, nutrient_plans: 1, tasks: 0 },
};

const TAKEN_OVER = {
  key: 'system-tenant',
  name: 'Tester',
  slug: 'mein-garten',
  tenant_type: 'personal',
  role: 'lead',
  admin_scopes: ['management', 'technical'],
  is_active: true,
} as unknown as TenantWithRole;

const PROFILE = {
  key: 'user-1',
  display_name: 'Tester',
  email: 'tester@example.org',
  locale: 'de',
  timezone: 'Europe/Berlin',
  is_platform_admin: true,
};

// Credential-shaped values are assembled at runtime (GitGuardian, #1838).
const PASSWORD = ['takeover', 'Owner', 'pw', '1'].join('-');

async function confirmWithPassword() {
  const field = await screen.findByTestId('light-mode-takeover-step-up-password');
  await userEvent.type(field.querySelector('input') as HTMLInputElement, PASSWORD);
  await userEvent.click(screen.getByTestId('light-mode-takeover-step-up-confirm'));
}

function renderDialog() {
  const store = createTestStore(authState());
  renderWithProviders(<LightModeTakeoverDialog />, { store });
  return store;
}

describe('LightModeTakeoverDialog (REQ-027 §7a, #1855)', () => {
  beforeEach(async () => {
    getStatus.mockReset();
    decide.mockReset();
    (authApi.getProfile as ReturnType<typeof vi.fn>).mockResolvedValue(PROFILE);
    (tenantApi.listMyTenants as ReturnType<typeof vi.fn>).mockResolvedValue([TAKEN_OVER]);
    (authApi.listProviders as ReturnType<typeof vi.fn>).mockResolvedValue([{ provider: 'local' }]);
    await i18n.changeLanguage('de');
  });

  it('lists what the light-mode garden holds, leaving out empty counts', async () => {
    getStatus.mockResolvedValue(OPEN);
    renderDialog();

    expect(await screen.findByTestId('light-mode-takeover-dialog')).toHaveTextContent('Mein Garten');
    expect(screen.getByTestId('light-mode-takeover-count-plants')).toHaveTextContent('30 Pflanzen');
    expect(screen.getByTestId('light-mode-takeover-count-sites')).toHaveTextContent('3 Standorte');
    expect(screen.getByTestId('light-mode-takeover-count-nutrient_plans')).toHaveTextContent('1 eigener Nährstoffplan');
    expect(screen.queryByTestId('light-mode-takeover-count-tasks')).toBeNull();
  });

  it('accepts with the step-up, switches to the taken-over garden and closes', async () => {
    getStatus.mockResolvedValue(OPEN);
    decide.mockResolvedValue({ accepted: true, tenant_slug: 'mein-garten', platform_admin_granted: true });
    const store = renderDialog();

    await userEvent.click(await screen.findByTestId('light-mode-takeover-accept'));
    await confirmWithPassword();

    await waitFor(() => expect(decide).toHaveBeenCalledWith(true, { current_password: PASSWORD }));
    await waitFor(() => expect(screen.queryByTestId('light-mode-takeover-step-up-dialog')).toBeNull());
    expect(screen.queryByTestId('light-mode-takeover-dialog')).toBeNull();
    expect(store.getState().tenants.activeTenant?.slug).toBe('mein-garten');
  });

  it('declines with the step-up without switching the garden', async () => {
    getStatus.mockResolvedValue(OPEN);
    decide.mockResolvedValue({ accepted: false, tenant_slug: null, platform_admin_granted: true });
    renderDialog();

    await userEvent.click(await screen.findByTestId('light-mode-takeover-decline'));
    await confirmWithPassword();

    await waitFor(() => expect(decide).toHaveBeenCalledWith(false, { current_password: PASSWORD }));
    await waitFor(() => expect(screen.queryByTestId('light-mode-takeover-step-up-dialog')).toBeNull());
    expect(tenantApi.listMyTenants).not.toHaveBeenCalled();
  });

  it('keeps the step-up dialog open with the error when the decision fails', async () => {
    getStatus.mockResolvedValue(OPEN);
    decide.mockRejectedValue(new Error('Only the platform administrator or the first account can decide.'));
    renderDialog();

    await userEvent.click(await screen.findByTestId('light-mode-takeover-accept'));
    await confirmWithPassword();

    expect(await screen.findByTestId('light-mode-takeover-step-up-error')).toBeInTheDocument();
    expect(screen.getByTestId('light-mode-takeover-step-up-dialog')).toBeInTheDocument();
  });

  it('"later" only closes the dialog and decides nothing', async () => {
    getStatus.mockResolvedValue(OPEN);
    renderDialog();

    await userEvent.click(await screen.findByTestId('light-mode-takeover-later'));

    await waitFor(() => expect(screen.queryByTestId('light-mode-takeover-dialog')).toBeNull());
    expect(decide).not.toHaveBeenCalled();
  });

  it('shows nothing to an account that may not decide, or when nothing is open', async () => {
    getStatus.mockResolvedValueOnce({ ...OPEN, eligible: false, tenant_name: null, resource_counts: null });
    renderDialog();
    await waitFor(() => expect(getStatus).toHaveBeenCalled());
    expect(screen.queryByTestId('light-mode-takeover-dialog')).toBeNull();
  });
});

describe('the dashboard this browser kept in light mode (REQ-045 §3.7)', () => {
  const layout: DashboardLayout = {
    schema_version: 2,
    widgets: [{ instance_id: 'w-1', widget_key: 'tasks_today', config: {} }],
    placements: {},
  };
  const PERSONAL = { ...TAKEN_OVER, key: 'personal', slug: 'tester' };
  let values: Map<string, string>;
  let writtenTo: (string | null)[];

  beforeEach(() => {
    values = new Map([['kp-dashboard-layout', JSON.stringify(layout)]]);
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => void values.set(key, value),
      removeItem: (key: string) => void values.delete(key),
    });
    writtenTo = [];
    dashboardsApi.listDashboards.mockReset().mockResolvedValue([userDashboard(null, 0)]);
    dashboardsApi.updateDashboardView.mockReset().mockImplementation(async (_key, _view, sent) => {
      writtenTo.push(getActiveTenantSlug());
      return userDashboard(sent, 1);
    });
    setActiveTenantSlug('tester');
    (tenantApi.listMyTenants as ReturnType<typeof vi.fn>).mockResolvedValue([PERSONAL, TAKEN_OVER]);
    getStatus.mockReset().mockResolvedValue(OPEN);
    decide.mockReset();
  });
  afterEach(() => vi.unstubAllGlobals());

  function renderInPersonalGarden() {
    const store = createTestStore({
      ...authState(),
      tenants: { myTenants: [PERSONAL], activeTenant: PERSONAL, isLoading: false, error: null },
    });
    renderWithProviders(<LightModeTakeoverDialog />, { store });
    return store;
  }

  it('waits for the decision instead of going to the personal garden', async () => {
    const store = renderInPersonalGarden();

    await store.dispatch(migrateLocalDashboardLayout());

    expect(writtenTo).toEqual([]);
    expect(values.has('kp-dashboard-layout')).toBe(true);
  });

  it('goes to the garden taken over', async () => {
    decide.mockImplementation(async () => {
      getStatus.mockResolvedValue({ ...OPEN, pending: false });
      return { accepted: true, tenant_slug: 'mein-garten', platform_admin_granted: true };
    });
    renderInPersonalGarden();

    await userEvent.click(await screen.findByTestId('light-mode-takeover-accept'));
    await confirmWithPassword();

    await waitFor(() => expect(writtenTo).toEqual(['mein-garten']));
    await waitFor(() => expect(values.has('kp-dashboard-layout')).toBe(false));
  });

  it('goes to the active garden when the take-over is declined', async () => {
    decide.mockImplementation(async () => {
      getStatus.mockResolvedValue({ ...OPEN, pending: false });
      return { accepted: false, tenant_slug: null, platform_admin_granted: true };
    });
    renderInPersonalGarden();

    await userEvent.click(await screen.findByTestId('light-mode-takeover-decline'));
    await confirmWithPassword();

    await waitFor(() => expect(writtenTo).toEqual(['tester']));
  });
});
