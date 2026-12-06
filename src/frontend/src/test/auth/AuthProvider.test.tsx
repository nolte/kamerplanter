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
import client from '@/api/client';
import { ApiError } from '@/api/errors';
import * as authApi from '@/api/endpoints/auth';
import * as tenantApi from '@/api/endpoints/tenants';
import * as preferencesApi from '@/api/endpoints/userPreferences';
import { createTestStore } from '@/test/helpers';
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
});
