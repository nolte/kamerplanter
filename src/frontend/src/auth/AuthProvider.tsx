import { useEffect, useCallback, useRef } from 'react';
import { useAppDispatch, useAppSelector, useAppStore } from '@/store/hooks';
import {
  fetchProfile,
  refreshAccessToken,
  clearAuth,
  setAccessToken,
  RATE_LIMITED_REJECTION,
} from '@/store/slices/authSlice';
import { loadMyTenants } from '@/store/slices/tenantSlice';
import {
  fetchPreferences,
  migrateLocalModuleVisibility,
} from '@/store/slices/userPreferencesSlice';
import { takeOverLocalDashboards } from '@/lib/localDashboards';
import { isLightMode } from '@/config/mode';
import client, { setSessionRenewalHandler, tenantClient } from '@/api/client';
import type { AxiosError, AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import { isActRefusal } from './unauthorizedRefusal';

/** A request the session renewal already retried once after a refresh — never refreshed for again. */
interface RetriedRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

interface QueueItem {
  resolve: (token: string) => void;
  reject: (error: unknown) => void;
}

let isRefreshing = false;
let failedQueue: QueueItem[] = [];

function processQueue(error: unknown, token: string | null) {
  failedQueue.forEach((prom) => {
    if (error) {
      prom.reject(error);
    } else if (token) {
      prom.resolve(token);
    }
  });
  failedQueue = [];
}

export default function AuthProvider({ children }: { children: React.ReactNode }) {
  const dispatch = useAppDispatch();
  const store = useAppStore();
  const isAuthenticated = useAppSelector((s) => s.auth.isAuthenticated);
  // True while the start-up bootstrap loads profile, tenants and preferences
  // itself, so the "after login" effect below does not load them a second time (#3022).
  const bootstrapping = useRef(true);

  // What Light mode kept in this browser moves into the account that signed in (REQ-042, REQ-045 §3.7).
  const adoptLocalData = useCallback(() => {
    void dispatch(migrateLocalModuleVisibility());
    void takeOverLocalDashboards(dispatch);
  }, [dispatch]);

  // Request interceptor: attach Bearer token (skip in light mode)
  useEffect(() => {
    if (isLightMode) return;

    // The token is read from the store at request time, not from a ref synced by
    // an effect: the retry after a refresh runs before the next render, and a
    // stale header there costs a second `/auth/refresh` against its rate limit (#3022).
    const addAuth = (config: InternalAxiosRequestConfig) => {
      const token = store.getState().auth.accessToken;
      if (token && config.headers) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    };

    const requestInterceptor = client.interceptors.request.use(addAuth);
    const tenantRequestInterceptor = tenantClient.interceptors.request.use(addAuth);

    return () => {
      client.interceptors.request.eject(requestInterceptor);
      tenantClient.interceptors.request.eject(tenantRequestInterceptor);
    };
  }, [store]);

  // Session renewal: auto-refresh on 401 (skip in light mode). Registered with the client module,
  // which hands it the raw 401 of either client before mapping the envelope (#3222).
  useEffect(() => {
    if (isLightMode) return;

    const handle401 = async (error: AxiosError): Promise<AxiosResponse> => {
      // A 401 that refuses an act (a step-up factor, a missing import confirmation) is the page's
      // to answer: no refresh, no sign-out (#3140).
      if (isActRefusal(error)) throw error;
      const originalRequest = error.config as RetriedRequestConfig | undefined;
      if (!originalRequest) throw error;
      // One refresh per request: a 401 on the retry is final, not the start of a refresh loop.
      if (originalRequest._retry) throw error;

      // Don't retry auth endpoints
      const url = originalRequest.url || '';
      if (
        error.response?.status !== 401 ||
        url.includes('/auth/login') ||
        url.includes('/auth/refresh') ||
        url.includes('/auth/register')
      ) {
        throw error;
      }

      originalRequest._retry = true;

      // Determine which client to use for retry based on URL
      const isTenantScoped = url.includes('/t/');
      const retryClient = isTenantScoped ? tenantClient : client;

      if (isRefreshing) {
        return new Promise<string>((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then((token) => {
          if (originalRequest.headers) {
            originalRequest.headers.Authorization = `Bearer ${token}`;
          }
          return retryClient(originalRequest);
        });
      }

      isRefreshing = true;

      try {
        const result = await dispatch(refreshAccessToken()).unwrap();
        const newToken = result.access_token;
        dispatch(setAccessToken(newToken));
        processQueue(null, newToken);
        if (originalRequest.headers) {
          originalRequest.headers.Authorization = `Bearer ${newToken}`;
        }
        return retryClient(originalRequest);
      } catch (refreshError) {
        processQueue(refreshError, null);
        // 429 is not "your session is over" (#1131). `/auth/refresh` carries a
        // per-IP budget, and this interceptor fires on every 401 — behind a
        // shared address a burst of tabs can reach it. Clearing auth there would
        // sign the user out over a limit that expires within the minute, and
        // from a *still-valid* refresh token. Anything else — 401 above all —
        // means the credential really is gone, and that does end the session.
        //
        // Compared against the rejection **payload**, not with `isRateLimited`:
        // `unwrap()` re-throws what `rejectWithValue` was given, so no
        // `AxiosError` ever reaches this catch. The first version of this fix
        // checked the error type here and was inert — the reducer kept the
        // session and this line signed the user out on the way past.
        if (refreshError !== RATE_LIMITED_REJECTION) {
          dispatch(clearAuth());
        }
        throw refreshError;
      } finally {
        isRefreshing = false;
      }
    };

    setSessionRenewalHandler(handle401);

    return () => {
      setSessionRenewalHandler(null);
    };
  }, [dispatch]);

  // On mount: try to refresh and load profile + preferences
  const initAuth = useCallback(async () => {
    const AUTH_TIMEOUT_MS = 10_000;
    const timeout = new Promise<never>((_, reject) =>
      setTimeout(() => reject(new Error('Auth init timeout')), AUTH_TIMEOUT_MS),
    );

    const doInit = async () => {
      if (isLightMode) {
        // Light mode: skip JWT refresh, just fetch profile directly
        try {
          await dispatch(fetchProfile()).unwrap();
          dispatch(loadMyTenants());
          dispatch(fetchPreferences());
        } catch {
          // System user should always exist in light mode
        }
        return;
      }

      try {
        const result = await dispatch(refreshAccessToken()).unwrap();
        dispatch(setAccessToken(result.access_token));
        await dispatch(fetchProfile());
        dispatch(loadMyTenants());
        dispatch(fetchPreferences()).then(adoptLocalData);
      } catch {
        // Not authenticated — that's fine
      }
    };

    try {
      await Promise.race([doInit(), timeout]);
    } catch {
      // Timeout or error — clear auth state so UI exits loading
      dispatch(clearAuth());
    } finally {
      bootstrapping.current = false;
    }
  }, [dispatch, adoptLocalData]);

  useEffect(() => {
    initAuth();
  }, [initAuth]);

  // Fetch profile, tenants and preferences after login
  useEffect(() => {
    if (isAuthenticated && !isRefreshing && !bootstrapping.current) {
      const profile = dispatch(fetchProfile());
      dispatch(loadMyTenants());
      const preferences = dispatch(fetchPreferences());
      // The carry-over writes into the signed-in account's profile, so it waits
      // for the account to be known as well as for its preferences (#2117).
      void Promise.all([profile, preferences]).then(adoptLocalData);
    }
  }, [isAuthenticated, dispatch, adoptLocalData]);

  return <>{children}</>;
}
