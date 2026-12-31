/**
 * The auth bootstrap loads profile, tenants and preferences once per app start (#3022).
 *
 * Before the fix the "after login" effect fired as soon as the bootstrap's own
 * refresh made the session authenticated, so every start sent `/auth/me`, the
 * tenant list and the preferences twice.
 */
import { cleanup, render, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { Provider } from 'react-redux';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import AuthProvider from '@/auth/AuthProvider';
import client, { setActiveTenantSlug, tenantClient } from '@/api/client';
import { ApiError } from '@/api/errors';
import * as authApi from '@/api/endpoints/auth';
import * as tenantApi from '@/api/endpoints/tenants';
import * as preferencesApi from '@/api/endpoints/userPreferences';
import { createTestStore, userDashboard } from '@/test/helpers';
import { server } from '@/test/mocks/server';

vi.mock('@/config/mode', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/config/mode')>()),
  isLightMode: false,
}));
vi.mock('@/api/endpoints/auth');
vi.mock('@/api/endpoints/tenants');
vi.mock('@/api/endpoints/userPreferences');

beforeEach(() => {
  vi.mocked(authApi.refresh).mockResolvedValue({ access_token: 'token-1' } as never);
  vi.mocked(authApi.getProfile).mockResolvedValue({ key: 'u1' } as never);
  vi.mocked(tenantApi.listMyTenants).mockResolvedValue([]);
  vi.mocked(preferencesApi.getPreferences).mockResolvedValue({} as never);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('AuthProvider bootstrap', () => {
  it('loads the profile, the tenants and the preferences once per app start', async () => {
    const store = createTestStore();

    render(
      <Provider store={store}>
        <AuthProvider>
          <span />
        </AuthProvider>
      </Provider>,
    );

    await waitFor(() => expect(store.getState().auth.initialized).toBe(true));
    await waitFor(() => expect(preferencesApi.getPreferences).toHaveBeenCalled());

    expect(authApi.refresh).toHaveBeenCalledTimes(1);
    expect(authApi.getProfile).toHaveBeenCalledTimes(1);
    expect(tenantApi.listMyTenants).toHaveBeenCalledTimes(1);
    expect(preferencesApi.getPreferences).toHaveBeenCalledTimes(1);
  });
});

describe('AuthProvider — what Light mode left in this browser (REQ-045 §3.7)', () => {
  const layout = {
    schema_version: 2,
    widgets: [{ instance_id: 'w-1', widget_key: 'tasks_today', config: {} }],
    placements: {},
  };

  it('takes the local dashboard over into the account after sign-in', async () => {
    const written: unknown[] = [];
    server.use(
      http.post('/api/v1/t/:tenant/dashboards', async ({ request }) => {
        const body = (await request.json()) as { views: { layout: typeof layout }[] };
        written.push(body);
        return HttpResponse.json(userDashboard(body.views[0].layout), { status: 201 });
      }),
    );
    const values = new Map([['kp-dashboard-layout', JSON.stringify(layout)]]);
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => void values.set(key, value),
      removeItem: (key: string) => void values.delete(key),
    });
    vi.mocked(tenantApi.listMyTenants).mockResolvedValue([{ key: 't1', slug: 'mein-garten', role: 'lead' }] as never);
    try {
      render(
        <Provider store={createTestStore()}>
          <AuthProvider>
            <span />
          </AuthProvider>
        </Provider>,
      );

      await waitFor(() => expect(written).toEqual([{ name: null, views: [{ name: null, layout }], replace_untouched: true }]));
      await waitFor(() => expect(values.has('kp-dashboard-layout')).toBe(false));
    } finally {
      vi.unstubAllGlobals();
      setActiveTenantSlug(null);
    }
  });
});

describe('AuthProvider 401 handling', () => {
  it('leaves a start refused with 401 IMPORT_CONFIRMATION_REQUIRED to the page — no refresh, no sign-out (F-17)', async () => {
    server.use(
      http.post('/api/v1/admin/platform/tenant-imports/:key/start', () =>
        HttpResponse.json(
          {
            error_id: 'err-1',
            error_code: 'IMPORT_CONFIRMATION_REQUIRED',
            message:
              'Confirm this archive with your step-up first; a confirmation is valid for one hour.',
            details: [],
            timestamp: '2026-12-06T12:00:00Z',
            path: '/api/v1/admin/platform/tenant-imports/imp-1/start',
            method: 'POST',
          },
          { status: 401 },
        ),
      ),
    );
    const store = createTestStore();
    render(
      <Provider store={store}>
        <AuthProvider>
          <span />
        </AuthProvider>
      </Provider>,
    );
    await waitFor(() => expect(store.getState().auth.isAuthenticated).toBe(true));
    expect(authApi.refresh).toHaveBeenCalledTimes(1);

    const refusal = await client
      .post('/admin/platform/tenant-imports/imp-1/start', { member_mapping: {} })
      .catch((error: unknown) => error);

    expect(refusal).toBeInstanceOf(ApiError);
    expect((refusal as ApiError).errorCode).toBe('IMPORT_CONFIRMATION_REQUIRED');
    // Only the bootstrap refreshed; the confirmation refusal neither refreshed nor signed out.
    expect(authApi.refresh).toHaveBeenCalledTimes(1);
    expect(store.getState().auth.isAuthenticated).toBe(true);
  });

  it('ends a raw 401 after one refresh and one retry — no refresh loop', async () => {
    let calls = 0;
    server.use(
      http.get('/api/v1/f17-probe', () => {
        calls += 1;
        return new HttpResponse(null, { status: 401 });
      }),
    );
    const store = await renderSignedIn();

    await expect(client.get('/f17-probe')).rejects.toBeTruthy();

    // Bootstrap refresh + exactly one for the probe; the retry's 401 is final.
    expect(authApi.refresh).toHaveBeenCalledTimes(2);
    expect(calls).toBe(2);
    expect(store.getState().auth.isAuthenticated).toBe(true);
  });

  /**
   * The answer the backend really gives: every `KamerplanterError` — `UnauthorizedError` included —
   * arrives as an envelope (#3222). These cases run through the interceptors exactly as production
   * registers them (the client module at load, the provider on mount), for both clients.
   */
  describe('with the enveloped 401 the backend sends', () => {
    function envelope(code: string, path = '/api/v1/f3222-probe') {
      return HttpResponse.json(
        {
          error_id: 'err-2',
          error_code: code,
          message: 'refused',
          details: [],
          timestamp: '2026-12-06T12:00:00Z',
          path,
          method: 'POST',
        },
        { status: 401 },
      );
    }

    afterEach(() => setActiveTenantSlug(null));

    it('refreshes once and retries the request on the global client', async () => {
      const authorizations: (string | null)[] = [];
      server.use(
        http.get('/api/v1/f3222-probe', ({ request }) => {
          authorizations.push(request.headers.get('authorization'));
          return authorizations.length === 1
            ? envelope('UNAUTHORIZED')
            : HttpResponse.json({ ok: true });
        }),
      );
      const store = await renderSignedIn();
      vi.mocked(authApi.refresh).mockResolvedValue({ access_token: 'token-2' } as never);

      const response = await client.get('/f3222-probe');

      expect(response.data).toEqual({ ok: true });
      // Bootstrap refresh + exactly one for the expired token; the retry carries the new token.
      expect(authApi.refresh).toHaveBeenCalledTimes(2);
      expect(authorizations).toEqual(['Bearer token-1', 'Bearer token-2']);
      expect(store.getState().auth.isAuthenticated).toBe(true);
    });

    it('refreshes once and retries the request on the tenant client', async () => {
      const authorizations: (string | null)[] = [];
      server.use(
        http.get('/api/v1/t/acme/f3222-probe', ({ request }) => {
          authorizations.push(request.headers.get('authorization'));
          return authorizations.length === 1
            ? envelope('UNAUTHORIZED', '/api/v1/t/acme/f3222-probe')
            : HttpResponse.json({ ok: true });
        }),
      );
      const store = await renderSignedIn();
      setActiveTenantSlug('acme');
      vi.mocked(authApi.refresh).mockResolvedValue({ access_token: 'token-2' } as never);

      const response = await tenantClient.get('/f3222-probe');

      expect(response.data).toEqual({ ok: true });
      expect(authApi.refresh).toHaveBeenCalledTimes(2);
      expect(authorizations).toEqual(['Bearer token-1', 'Bearer token-2']);
      expect(store.getState().auth.isAuthenticated).toBe(true);
    });

    it('ends an enveloped 401 on the retry as an ApiError — no refresh loop', async () => {
      let calls = 0;
      server.use(
        http.get('/api/v1/f3222-probe', () => {
          calls += 1;
          return envelope('UNAUTHORIZED');
        }),
      );
      const store = await renderSignedIn();

      const refusal = await client.get('/f3222-probe').catch((error: unknown) => error);

      expect(refusal).toBeInstanceOf(ApiError);
      expect((refusal as ApiError).errorCode).toBe('UNAUTHORIZED');
      expect(authApi.refresh).toHaveBeenCalledTimes(2);
      expect(calls).toBe(2);
      expect(store.getState().auth.isAuthenticated).toBe(true);
    });

    it('signs out when the refresh itself is refused', async () => {
      server.use(http.get('/api/v1/f3222-probe', () => envelope('UNAUTHORIZED')));
      const store = await renderSignedIn();
      vi.mocked(authApi.refresh).mockRejectedValue(new Error('refresh token expired'));

      await expect(client.get('/f3222-probe')).rejects.toBeTruthy();

      expect(authApi.refresh).toHaveBeenCalledTimes(2);
      expect(store.getState().auth.isAuthenticated).toBe(false);
    });

    it('ends a refresh that is itself refused with an enveloped 401 — it is not refreshed for', async () => {
      let refreshCalls = 0;
      server.use(
        http.get('/api/v1/f3222-probe', () => envelope('UNAUTHORIZED')),
        http.post('/api/v1/auth/refresh', () => {
          refreshCalls += 1;
          return envelope('UNAUTHORIZED', '/api/v1/auth/refresh');
        }),
      );
      const store = await renderSignedIn();
      // The refresh goes out through the real client, so its own 401 re-enters the renewal.
      vi.mocked(authApi.refresh).mockImplementation(
        async () => (await client.post('/auth/refresh')).data as never,
      );

      await expect(client.get('/f3222-probe')).rejects.toBeTruthy();

      expect(refreshCalls).toBe(1);
      expect(store.getState().auth.isAuthenticated).toBe(false);
    });

    describe('with two requests refused while one refresh is in flight', () => {
      let stale = 0;

      /** Resolves once both requests were refused, so the second one meets a refresh in flight. */
      async function bothRefused() {
        await vi.waitFor(() => {
          if (stale < 2) throw new Error('waiting for both refusals');
        });
      }

      beforeEach(() => {
        stale = 0;
        // Answered by the token a request carries, not by arrival order.
        const answer = ({ request }: { request: Request }) => {
          if (request.headers.get('authorization') === 'Bearer token-2') {
            return HttpResponse.json({ ok: true });
          }
          stale += 1;
          return envelope('UNAUTHORIZED');
        };
        server.use(
          http.get('/api/v1/f3222-probe', answer),
          http.get('/api/v1/t/acme/f3222-probe', answer),
        );
      });

      it('refreshes once and retries both with the new token', async () => {
        const store = await renderSignedIn();
        setActiveTenantSlug('acme');
        vi.mocked(authApi.refresh).mockImplementation(async () => {
          await bothRefused();
          return { access_token: 'token-2' } as never;
        });

        const responses = await Promise.all([
          client.get('/f3222-probe'),
          tenantClient.get('/f3222-probe'),
        ]);

        expect(responses.map((response) => response.data)).toEqual([{ ok: true }, { ok: true }]);
        expect(authApi.refresh).toHaveBeenCalledTimes(2);
        expect(stale).toBe(2);
        expect(store.getState().auth.isAuthenticated).toBe(true);
      });

      it('rejects both when the refresh fails', async () => {
        const store = await renderSignedIn();
        setActiveTenantSlug('acme');
        vi.mocked(authApi.refresh).mockImplementation(async () => {
          await bothRefused();
          throw new Error('refresh token expired');
        });

        const outcomes = await Promise.allSettled([
          client.get('/f3222-probe'),
          tenantClient.get('/f3222-probe'),
        ]);

        expect(outcomes.map((outcome) => outcome.status)).toEqual(['rejected', 'rejected']);
        expect(authApi.refresh).toHaveBeenCalledTimes(2);
        expect(stale).toBe(2);
        expect(store.getState().auth.isAuthenticated).toBe(false);
      });
    });

    it.each([['IMPORT_CONFIRMATION_REQUIRED'], ['STEP_UP_CODE_REQUIRED']])(
      'never refreshes for %s, on either client',
      async (code) => {
        server.use(
          http.post('/api/v1/f3222-probe', () => envelope(code)),
          http.post('/api/v1/t/acme/f3222-probe', () => envelope(code)),
        );
        const store = await renderSignedIn();
        setActiveTenantSlug('acme');

        const refusals = [
          await client.post('/f3222-probe', {}).catch((error: unknown) => error),
          await tenantClient.post('/f3222-probe', {}).catch((error: unknown) => error),
        ];

        for (const refusal of refusals) {
          expect(refusal).toBeInstanceOf(ApiError);
          expect((refusal as ApiError).errorCode).toBe(code);
        }
        expect(authApi.refresh).toHaveBeenCalledTimes(1);
        expect(store.getState().auth.isAuthenticated).toBe(true);
      },
    );

    it('leaves an enveloped 401 of the sign-in itself alone', async () => {
      server.use(http.post('/api/v1/auth/login', () => envelope('UNAUTHORIZED', '/api/v1/auth/login')));
      await renderSignedIn();

      const refusal = await client.post('/auth/login', {}).catch((error: unknown) => error);

      expect(refusal).toBeInstanceOf(ApiError);
      expect(authApi.refresh).toHaveBeenCalledTimes(1);
    });
  });
});

async function renderSignedIn() {
  const store = createTestStore();
  render(
    <Provider store={store}>
      <AuthProvider>
        <span />
      </AuthProvider>
    </Provider>,
  );
  await waitFor(() => expect(store.getState().auth.isAuthenticated).toBe(true));
  // The bootstrap's tenant list resets the active tenant when it lands; a test that sets one
  // afterwards must not race it.
  await waitFor(() => expect(tenantApi.listMyTenants).toHaveBeenCalled());
  await waitFor(() => expect(store.getState().tenants.isLoading).toBe(false));
  expect(authApi.refresh).toHaveBeenCalledTimes(1);
  return store;
}
