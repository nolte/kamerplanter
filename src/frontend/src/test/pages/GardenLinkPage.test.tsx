import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import type { ReactNode } from 'react';
import { Provider } from 'react-redux';
import {
  createMemoryRouter,
  matchRoutes,
  Outlet,
  RouterProvider,
  type RouteObject,
} from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ProtectedRoute from '@/auth/ProtectedRoute';
import { KioskContext } from '@/kiosk/KioskProvider';
import GardenLinkPage from '@/pages/tenants/GardenLinkPage';
import { router as appRouter } from '@/routes/AppRoutes';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import { authState, createTestStore } from '@/test/helpers';
import { server } from '@/test/mocks/server';

/**
 * #3518 — `/t/:slug/*`: what happens to an address that names a garden, for every relation the person can have to
 * that garden. The address of a printed label is the one `PrintService` prints
 * (`src/backend/tests/unit/guards/test_printed_addresses_reach_a_page.py`).
 */

const calls: string[] = [];
const mode = vi.hoisted(() => ({ light: false }));
vi.mock('@/config/mode', () => ({
  get isLightMode() {
    return mode.light;
  },
  get isFullMode() {
    return !mode.light;
  },
  KAMERPLANTER_MODE: 'full',
}));
vi.mock('@/pwa/offlineData', async () => ({
  ...(await vi.importActual<typeof import('@/pwa/offlineData')>('@/pwa/offlineData')),
  clearOfflineData: vi.fn(async () => {
    calls.push('clear');
  }),
}));

const HOME = {
  key: 't-1',
  slug: 'mein-garten',
  name: 'Mein Garten',
  tenant_type: 'personal',
  role: 'lead',
};
const CLUB = {
  key: 't-2',
  slug: 'gemeinschaft',
  name: 'Gemeinschaftsgarten',
  tenant_type: 'organization',
  role: 'grower',
};
const LABEL = '/t/mein-garten/plants/4711';
const CLUB_LABEL = '/t/gemeinschaft/plants/4711?from=label#care';
const PLANT = '/pflanzen/plant-instances/4711';

function locationOf(address: string) {
  const { pathname, search, hash } = new URL(address, 'https://kp.example');
  return { pathname, search, hash };
}

const tenants = (active: unknown, mine: unknown[], more: object = {}) => ({
  tenants: {
    activeTenant: active,
    myTenants: mine,
    isLoading: false,
    loaded: true,
    error: null,
    ...more,
  },
});

function open(
  address: string | { pathname: string; state: unknown },
  state: object,
  { kiosk = false, from }: { kiosk?: boolean; from?: ReactNode } = {},
) {
  const page = (testId: string) => <div data-testid={testId} />;
  const router = createMemoryRouter(
    [
      {
        element: <Outlet />,
        children: [
          { path: 't/:slug/*', element: <GardenLinkPage /> },
          { path: 'pflanzen/plant-instances/:key', element: page('plant-page') },
          { path: 'dashboard', element: page('dashboard') },
          { path: 'kiosk', element: page('kiosk-start') },
          { path: 'form', element: from },
          { path: '*', element: page('catch-all') },
        ],
      },
    ],
    { initialEntries: from ? ['/form'] : ['/dashboard', address] },
  );
  const store = createTestStore({ ...authState(), ...state });
  render(
    <Provider store={store}>
      <KioskContext.Provider value={{ isKiosk: kiosk } as never}>
        <RouterProvider router={router} />
      </KioskContext.Provider>
    </Provider>,
  );
  const at = () => {
    const { pathname, search, hash } = router.state.location;
    return pathname + search + hash;
  };
  return { router, store, at };
}

describe('GardenLinkPage', () => {
  let originalLocation: Location;

  beforeEach(async () => {
    calls.length = 0;
    mode.light = false;
    await i18n.changeLanguage('de');
    originalLocation = window.location;
    Object.defineProperty(window, 'location', {
      configurable: true,
      value: {
        ...originalLocation,
        origin: originalLocation.origin,
        reload: () => calls.push('reload'),
      },
    });
  });

  afterEach(() => {
    Object.defineProperty(window, 'location', { configurable: true, value: originalLocation });
  });

  it('opens the plant of a printed label when its garden is selected, and leaves no entry in the history', async () => {
    const { router, at } = open(LABEL, tenants(HOME, [HOME, CLUB]));

    expect(await screen.findByTestId('plant-page')).toBeInTheDocument();
    expect(at()).toBe(PLANT);
    await act(() => router.navigate(-1));
    expect(at()).toBe('/dashboard');
    expect(calls).toEqual([]);
  });

  it('asks before it switches to another garden of the person, then switches as the garden switcher does', async () => {
    const { router, store, at } = open(CLUB_LABEL, tenants(HOME, [HOME, CLUB]));

    const dialog = await screen.findByRole('alertdialog', {
      name: 'Zum Garten „Gemeinschaftsgarten“ wechseln?',
    });
    expect(calls).toEqual([]);
    expect(store.getState().tenants.activeTenant?.slug).toBe('mein-garten');

    await userEvent.click(within(dialog).getByRole('button', { name: 'Garten wechseln' }));

    await waitFor(() => expect(calls).toEqual(['clear', 'reload']));
    expect(store.getState().tenants.activeTenant?.slug).toBe('gemeinschaft');
    // The new garden is selected, but the page waits for the reload instead of opening with the old data: the address
    // of the garden itself is loaded anew, with query and fragment, and is checked again.
    expect(at()).toBe(CLUB_LABEL);
    expect(router.state.location.state).toEqual({ switchedTo: 'gemeinschaft' });
    expect(screen.queryByTestId('garden-link-failed')).toBeNull();
  });

  /** The page after the reload: the history entry keeps its state, the store starts anew. */
  const reloaded = { ...locationOf(CLUB_LABEL), state: { switchedTo: 'gemeinschaft' } };

  it('opens the target after the reload, once the garden is the selected one', async () => {
    const { at } = open(reloaded, tenants(CLUB, [HOME, CLUB]));

    expect(await screen.findByTestId('plant-page')).toBeInTheDocument();
    expect(at()).toBe(`${PLANT}?from=label#care`);
  });

  it('says so when the browser did not keep the garden, instead of opening the target or asking again', async () => {
    const { at } = open(reloaded, tenants(HOME, [HOME, CLUB]));

    expect(await screen.findByTestId('garden-link-failed')).toHaveTextContent(
      'Gemeinschaftsgarten',
    );
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(screen.queryByTestId('plant-page')).toBeNull();
    expect(at()).toBe(CLUB_LABEL);
    expect(calls).toEqual([]);
  });

  it('switches once on a double click', async () => {
    open(CLUB_LABEL, tenants(HOME, [HOME, CLUB]));

    await userEvent.dblClick(await screen.findByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(calls).toContain('reload'));
    expect(calls).toEqual(['clear', 'reload']);
  });

  it('does not switch while offline, and says why', async () => {
    const online = vi.spyOn(window.navigator, 'onLine', 'get').mockReturnValue(false);
    try {
      const { store } = open(CLUB_LABEL, tenants(HOME, [HOME, CLUB]));
      const confirm = await screen.findByTestId('confirm-dialog-confirm');

      expect(confirm).toHaveAttribute('aria-disabled', 'true');
      expect(screen.getByTestId('confirm-dialog-offline')).toBeInTheDocument();
      await userEvent.click(confirm);
      expect(calls).toEqual([]);
      expect(store.getState().tenants.activeTenant?.slug).toBe('mein-garten');
    } finally {
      online.mockRestore();
    }
  });

  it('keeps the garden when the person says no', async () => {
    const { store, at } = open(CLUB_LABEL, tenants(HOME, [HOME, CLUB]));

    await userEvent.click(await screen.findByTestId('confirm-dialog-cancel'));

    expect(await screen.findByTestId('dashboard')).toBeInTheDocument();
    expect(at()).toBe('/dashboard');
    expect(store.getState().tenants.activeTenant?.slug).toBe('mein-garten');
    expect(calls).toEqual([]);
  });

  it('gives a garden of somebody else and an unknown one the same answer, without asking the server', async () => {
    const requests: string[] = [];
    const listen = ({ request }: { request: Request }) => requests.push(request.url);
    server.events.on('request:start', listen);
    const answers = ['/t/nachbars-garten/plants/4711', '/t/gibt-es-nicht/plants/4711'].map(
      (address) => {
        const { at } = open(address, tenants(HOME, [HOME, CLUB]));
        const notice = screen.getByTestId('garden-link-unknown');
        const html = notice.innerHTML;
        expect(notice).not.toHaveTextContent(address.split('/')[2]!);
        expect(at()).toBe(address);
        document.body.innerHTML = '';
        return html;
      },
    );
    server.events.removeListener('request:start', listen);

    expect(answers[0]).toBe(answers[1]);
    expect(answers[0]).toContain('Garten nicht gefunden');
    expect(answers[0]).toContain('Gartenauswahl');
    expect(requests).toEqual([]);
  });

  it('offers the selected garden for a label printed before the garden was renamed', async () => {
    const { at } = open('/t/alter-name/plants/4711', tenants(HOME, [HOME]));

    // One garden: there is no other one to select.
    expect(screen.queryByText(/Gartenauswahl/)).toBeNull();
    await userEvent.click(await screen.findByRole('button', { name: 'In „Mein Garten“ öffnen' }));

    expect(await screen.findByTestId('plant-page')).toBeInTheDocument();
    expect(at()).toBe(PLANT);
  });

  it('says so to a person without any garden, and offers none', async () => {
    open(LABEL, tenants(null, []));

    expect(await screen.findByTestId('garden-link-unknown')).toBeInTheDocument();
    expect(screen.queryByTestId('garden-link-open-here')).toBeNull();
  });

  it('waits for the gardens of the person before it answers', async () => {
    const { store } = open(LABEL, tenants(null, [], { loaded: false }));

    expect(screen.getByTestId('loading-skeleton')).toBeInTheDocument();
    expect(screen.queryByTestId('garden-link-unknown')).toBeNull();
    act(() => {
      store.dispatch({ type: 'tenants/loadMyTenants/fulfilled', payload: [HOME] });
    });
    expect(await screen.findByTestId('plant-page')).toBeInTheDocument();
  });

  it('does not call a failed request an unknown garden, and can repeat it', async () => {
    server.use(http.get('/api/v1/tenants', () => HttpResponse.json([HOME])));
    open(LABEL, tenants(null, [], { loaded: false, error: 'errors.tenantsLoadFailed' }));

    expect(screen.queryByTestId('garden-link-unknown')).toBeNull();
    await userEvent.click(screen.getByTestId('error-retry-button'));
    expect(await screen.findByTestId('plant-page')).toBeInTheDocument();
  });

  it.each(['/t/a//evil.example', '/t/a/t/mein-garten/plants/1'])(
    'follows nothing for %s',
    async (address) => {
      open(address, tenants(HOME, [HOME, { ...CLUB, slug: 'a' }]));

      expect(await screen.findByTestId('not-found-page')).toBeInTheDocument();
      expect(screen.queryByRole('alertdialog')).toBeNull();
    },
  );

  it('opens the page directly in light mode, whatever garden the label names', async () => {
    mode.light = true;
    const { at } = open('/t/garten-im-vollmodus/plants/4711', tenants(null, [], { loaded: false }));

    expect(await screen.findByTestId('plant-page')).toBeInTheDocument();
    expect(at()).toBe(PLANT);
  });

  it('does not switch the garden of a kiosk, which has no way back', async () => {
    const { store } = open(CLUB_LABEL, tenants(HOME, [HOME, CLUB]), { kiosk: true });

    expect(await screen.findByTestId('garden-link-kiosk')).toHaveTextContent('Gemeinschaftsgarten');
    expect(screen.queryByRole('alertdialog')).toBeNull();
    await userEvent.click(screen.getByTestId('garden-link-home'));
    expect(await screen.findByTestId('kiosk-start')).toBeInTheDocument();
    expect(store.getState().tenants.activeTenant?.slug).toBe('mein-garten');
  });

  it('asks for unsaved input before it leaves the form for another garden', async () => {
    const { router, at } = open(CLUB_LABEL, tenants(HOME, [HOME, CLUB]), {
      from: <UnsavedChangesGuard dirty />,
    });

    void act(() => void router.navigate(CLUB_LABEL));
    const prompt = await screen.findByRole('alertdialog', {
      name: i18n.t('common.unsavedChanges'),
    });
    expect(at()).toBe('/form');
    await userEvent.click(within(prompt).getByTestId('confirm-dialog-confirm'));
    expect(
      await screen.findByRole('alertdialog', { name: /Gemeinschaftsgarten/ }),
    ).toBeInTheDocument();
  });

  it('is routed behind the sign-in, ahead of the catch-all', () => {
    const matches = matchRoutes(appRouter.routes as RouteObject[], LABEL) ?? [];

    expect(matches[matches.length - 1]?.route.path).toBe('t/:slug/*');
    expect(
      matches.some(
        ({ route }) => (route.element as { type?: unknown } | undefined)?.type === ProtectedRoute,
      ),
    ).toBe(true);
  });
});
