import { describe, it, expect, beforeAll, beforeEach, afterEach, vi } from 'vitest';
import {
  ENVIRONMENTS,
  captureHandledError,
  initErrorTracking,
  isErrorTrackingActive,
  resetErrorTrackingForTests,
  stopErrorTracking,
  withoutSenders,
} from '@/observability/errorTracking';
import {
  isSensitiveName,
  maskPath,
  maskUrlsInText,
  redactRecord,
  scrubBreadcrumb,
  scrubEvent,
  scrubUrl,
} from '@/observability/errorTrackingScrub';
import {
  CONSENT_STORAGE_KEY,
  INITIAL_CONSENT_STATE,
  accountEpoch,
  recordAccountDecision,
  resetConsentStoreForTests,
  setAccountConsent,
  setAuthStatus,
  writeConsent,
} from '@/observability/consent';

/**
 * The SDK is behind a dynamic `import()`; the hoisted factory intercepts it so
 * `initErrorTracking` can be driven to its `Sentry.init` call without loading
 * the real chunk. Only the two members this module touches are stubbed.
 */
const sentryStub = vi.hoisted(() => {
  const clientOptions: { enabled?: boolean } = {};
  const isolationScope = { clearBreadcrumbs: vi.fn() };
  const currentScope = { clearBreadcrumbs: vi.fn() };
  return {
    clientOptions,
    isolationScope,
    currentScope,
    init: vi.fn(),
    captureException: vi.fn(),
    close: vi.fn(() => Promise.resolve(true)),
    getClient: vi.fn(() => ({ getOptions: () => clientOptions })),
    getIsolationScope: vi.fn(() => isolationScope),
    getCurrentScope: vi.fn(() => currentScope),
  };
});
vi.mock('@sentry/react', () => sentryStub);

/** `isLightMode` is a module constant; a getter lets a case flip it. */
const modeMock = vi.hoisted(() => ({ isLightMode: false }));
vi.mock('@/config/mode', () => ({
  get isLightMode() {
    return modeMock.isLightMode;
  },
  get isFullMode() {
    return !modeMock.isLightMode;
  },
  get KAMERPLANTER_MODE() {
    return modeMock.isLightMode ? 'light' : 'full';
  },
}));

/**
 * #777 — the browser half of the error-tracking contract.
 *
 * Two properties matter and both fail silently in production if they break:
 * the optionality contract (no DSN => the SDK chunk is never even fetched) and
 * the scrubbing rules (nothing personal leaves the browser).
 *
 * #2159 adds the third: the consent gates the SDK — since #3025 the purpose
 * `browser_error_reports`, decided over device, sign-in state and account
 * (UI-NFR-013 §5.4). Unless a test says otherwise the person is signed out, so
 * the device decision is the one that counts.
 */
const DSN = 'https://key@tracker.example/1';

/** Persist a decision the way a previous visit would have left it. */
function storeDecision(errorTracking: boolean | null): void {
  window.localStorage.setItem(
    CONSENT_STORAGE_KEY,
    JSON.stringify({
      ...INITIAL_CONSENT_STATE,
      browser_error_reports: errorTracking,
    }),
  );
}

/** A decision made in the running page (banner click, settings switch). */
function decideNow(errorTracking: boolean): void {
  writeConsent({
    ...INITIAL_CONSENT_STATE,
    browser_error_reports: errorTracking,
    timestamp: new Date().toISOString(),
  });
}

/** Let the store listener's async start (dynamic import) settle. */
async function settle(): Promise<void> {
  await vi.waitFor(() => undefined);
  for (let i = 0; i < 5; i += 1) await Promise.resolve();
}

describe('errorTracking', () => {
  beforeAll(async () => {
    // Resolve the mocked SDK once up front. Two `import('@sentry/react')` calls
    // racing on a cold mock registry (the grant -> revoke -> grant case) were
    // measured to hand one of them the real module instead of the stub.
    await import('@sentry/react');
  });

  beforeEach(() => {
    resetErrorTrackingForTests();
    resetConsentStoreForTests();
    setAuthStatus({ kind: 'signed_out' });
    window.localStorage.removeItem(CONSENT_STORAGE_KEY);
    delete window.__RUNTIME_CONFIG__;
  });

  afterEach(() => {
    resetErrorTrackingForTests();
    resetConsentStoreForTests();
    window.localStorage.removeItem(CONSENT_STORAGE_KEY);
    delete window.__RUNTIME_CONFIG__;
    sentryStub.init.mockReset();
    sentryStub.captureException.mockReset();
    sentryStub.close.mockClear();
    sentryStub.isolationScope.clearBreadcrumbs.mockClear();
    sentryStub.currentScope.clearBreadcrumbs.mockClear();
    delete sentryStub.clientOptions.enabled;
    modeMock.isLightMode = false;
    vi.restoreAllMocks();
  });

  describe('optionality', () => {
    it('does nothing when no runtime config was served at all', async () => {
      await expect(initErrorTracking()).resolves.toBe(false);
      expect(isErrorTrackingActive()).toBe(false);
      // The chunk contract: nothing was even imported, let alone initialised.
      expect(sentryStub.init).not.toHaveBeenCalled();
    });

    it('does nothing when the DSN is present but empty', async () => {
      // A Helm value or entrypoint default of "" arrives as a blank string,
      // not as an absent key — the shape every deployment ships by default.
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: '   ' };

      await expect(initErrorTracking()).resolves.toBe(false);
      expect(isErrorTrackingActive()).toBe(false);
      // The chunk contract: nothing was even imported, let alone initialised.
      expect(sentryStub.init).not.toHaveBeenCalled();
    });
  });

  describe('consent gate (UI-NFR-013 CI-001/CW-003, #2159)', () => {
    it.each([
      ['undecided (null)', null],
      ['declined (false)', false],
    ] as const)('initialises nothing while the decision is %s', async (_label, decision) => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(decision);

      await expect(initErrorTracking()).resolves.toBe(false);

      expect(sentryStub.init).not.toHaveBeenCalled();
      expect(isErrorTrackingActive()).toBe(false);
      // No event can leave either: the handled-error path is a no-op.
      captureHandledError(new Error('boom'));
      expect(sentryStub.captureException).not.toHaveBeenCalled();
    });

    it('initialises nothing when no decision was ever stored', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };

      await expect(initErrorTracking()).resolves.toBe(false);

      expect(sentryStub.init).not.toHaveBeenCalled();
      expect(isErrorTrackingActive()).toBe(false);
    });

    // #3025 B-2: before the auth bootstrap it is unknown who is signed in — nothing starts.
    it('initialises nothing before the sign-in state is known, even with a device grant', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      resetConsentStoreForTests(); // back to "sign-in unknown"
      storeDecision(true);

      await expect(initErrorTracking()).resolves.toBe(false);
      expect(sentryStub.init).not.toHaveBeenCalled();

      setAuthStatus({ kind: 'signed_out' });
      await vi.waitFor(() => expect(isErrorTrackingActive()).toBe(true));
    });

    // #3025 B-1: signed in, a device grant is not the person's consent.
    it('stops on sign-in with only a device grant and starts with the account grant', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();
      expect(isErrorTrackingActive()).toBe(true);

      setAuthStatus({ kind: 'signed_in', account: 'user-a' });
      expect(isErrorTrackingActive()).toBe(false);
      expect(sentryStub.clientOptions.enabled).toBe(false);

      setAccountConsent('user-a', { kind: 'granted', confirmedAt: Date.now() }, accountEpoch());
      await vi.waitFor(() => expect(isErrorTrackingActive()).toBe(true));
    });

    // #3025 operator decision 3: a device decline holds against the account grant.
    it('never starts with an account grant when this device declined', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(false);
      setAuthStatus({ kind: 'signed_in', account: 'user-a' });
      recordAccountDecision('user-a', { kind: 'granted', confirmedAt: Date.now() });

      await expect(initErrorTracking()).resolves.toBe(false);
      expect(sentryStub.init).not.toHaveBeenCalled();
    });

    // CP-006/CP-011: a grant not re-read for 30 minutes stops events at `beforeSend`.
    it('drops events once the account grant is older than 30 minutes', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true); // v1.5: this device confirmed
      setAuthStatus({ kind: 'signed_in', account: 'user-a' });
      const confirmedAt = Date.now();
      recordAccountDecision('user-a', { kind: 'granted', confirmedAt });
      await initErrorTracking();
      const beforeSend = sentryStub.init.mock.calls[0]![0].beforeSend as (e: object) => unknown;
      expect(beforeSend({ message: 'x' })).not.toBeNull();

      vi.spyOn(Date, 'now').mockReturnValue(confirmedAt + 30 * 60_000 + 1);

      expect(beforeSend({ message: 'x' })).toBeNull();
    });

    it('initialises once consent is true and reports handled errors', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);

      await expect(initErrorTracking()).resolves.toBe(true);

      expect(sentryStub.init).toHaveBeenCalledTimes(1);
      expect(isErrorTrackingActive()).toBe(true);
      captureHandledError(new Error('boom'));
      expect(sentryStub.captureException).toHaveBeenCalledTimes(1);
    });

    it('starts tracking when consent is granted after boot, without a reload', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      await initErrorTracking();
      expect(isErrorTrackingActive()).toBe(false);

      decideNow(true);
      await vi.waitFor(() => expect(isErrorTrackingActive()).toBe(true));

      expect(sentryStub.init).toHaveBeenCalledTimes(1);
    });

    it('closes the client immediately on revoke and stays silent afterwards', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();
      expect(isErrorTrackingActive()).toBe(true);

      decideNow(false);

      expect(sentryStub.close).toHaveBeenCalledTimes(1);
      expect(isErrorTrackingActive()).toBe(false);
      captureHandledError(new Error('after revoke'));
      expect(sentryStub.captureException).not.toHaveBeenCalled();
    });

    it('follows a revoke made in another tab (storage event)', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();

      storeDecision(false);
      window.dispatchEvent(new StorageEvent('storage', { key: CONSENT_STORAGE_KEY }));

      expect(sentryStub.close).toHaveBeenCalledTimes(1);
      expect(isErrorTrackingActive()).toBe(false);
    });

    it('discards an init whose chunk was still loading when the user revoked', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      await initErrorTracking();

      decideNow(true);
      // Revoke before the dynamic import resolves.
      decideNow(false);
      await settle();

      expect(sentryStub.init).not.toHaveBeenCalled();
      expect(isErrorTrackingActive()).toBe(false);
    });

    it('subscribes once even when initialised twice', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      await initErrorTracking();
      await initErrorTracking();

      decideNow(true);
      await vi.waitFor(() => expect(isErrorTrackingActive()).toBe(true));
      await settle();

      expect(sentryStub.init).toHaveBeenCalledTimes(1);
    });

    it('subscribes to nothing without a DSN, so a later grant loads nothing', async () => {
      await initErrorTracking();

      decideNow(true);
      await settle();

      expect(sentryStub.init).not.toHaveBeenCalled();
      expect(isErrorTrackingActive()).toBe(false);
    });

    it('keeps a revoke when localStorage refuses the write (review W3)', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();
      expect(isErrorTrackingActive()).toBe(true);
      // Quota exceeded: the old grant stays readable in storage.
      vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
        throw new DOMException('quota', 'QuotaExceededError');
      });

      decideNow(false);

      expect(isErrorTrackingActive()).toBe(false);
      expect(sentryStub.close).toHaveBeenCalledTimes(1);
    });

    it('stays off in Light mode even with a stored grant (review W4)', async () => {
      // e.g. a grant left over from before the instance switched full -> light.
      modeMock.isLightMode = true;
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);

      await expect(initErrorTracking()).resolves.toBe(false);
      decideNow(true);
      await settle();

      expect(sentryStub.init).not.toHaveBeenCalled();
      expect(isErrorTrackingActive()).toBe(false);
    });

    it('disables the client before closing it, so nothing is sent during the flush (review W1)', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();
      let enabledWhenCloseRan: boolean | undefined;
      sentryStub.close.mockImplementationOnce(() => {
        enabledWhenCloseRan = sentryStub.clientOptions.enabled;
        return Promise.resolve(true);
      });

      decideNow(false);

      expect(enabledWhenCloseRan).toBe(false);
    });

    it('drops events and breadcrumbs the still-installed SDK hands over after a revoke (review W1/W2)', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();
      const options = sentryStub.init.mock.calls[0]![0] as {
        beforeSend: (event: Record<string, unknown>) => Record<string, unknown> | null;
        beforeBreadcrumb: (crumb: Record<string, unknown>) => Record<string, unknown> | null;
      };
      expect(options.beforeSend({ message: 'before' })).not.toBeNull();

      decideNow(false);

      expect(options.beforeSend({ message: 'after revoke' })).toBeNull();
      expect(options.beforeBreadcrumb({ category: 'navigation', data: { to: '/x' } })).toBeNull();
    });

    it('clears the breadcrumbs of the revoked session so a re-grant cannot ship them (review W2)', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();

      decideNow(false);

      expect(sentryStub.isolationScope.clearBreadcrumbs).toHaveBeenCalledTimes(1);
      expect(sentryStub.currentScope.clearBreadcrumbs).toHaveBeenCalledTimes(1);
    });

    it('initialises exactly once on grant -> revoke -> grant while the chunk loads', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      await initErrorTracking();

      decideNow(true);
      decideNow(false);
      decideNow(true);
      await vi.waitFor(() => expect(isErrorTrackingActive()).toBe(true));
      await settle();

      expect(sentryStub.init).toHaveBeenCalledTimes(1);
    });

    it('treats a stop while off as a no-op', () => {
      stopErrorTracking();
      expect(sentryStub.close).not.toHaveBeenCalled();
    });
  });

  describe('init options', () => {
    it('turns every dataCollection category off explicitly (Sentry 11 defaults are permissive)', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);

      await expect(initErrorTracking()).resolves.toBe(true);

      expect(sentryStub.init).toHaveBeenCalledTimes(1);
      const options = sentryStub.init.mock.calls[0]![0] as Record<string, unknown>;
      // Restated literally rather than imported from the module: the point is
      // that a drift in the block (a category dropped, a value flipped to the
      // SDK's permissive default) fails here. `sendDefaultPii` no longer exists
      // in v11, so the block below is the only thing keeping default-PII off.
      expect(options.dataCollection).toEqual({
        userInfo: false,
        cookies: false,
        httpHeaders: { request: false, response: false },
        httpBodies: [],
        urlQueryParams: false,
        graphQL: { document: false, variables: false },
        genAI: { inputs: false, outputs: false },
        mcp: { inputs: false, outputs: false },
        databaseQueryData: false,
        stackFrameVariables: false,
      });
      expect(options).not.toHaveProperty('sendDefaultPii');
    });

    // UI-NFR-013 CI-005 (#3025 F-1): nothing may leave outside `beforeSend`.
    it('sends no sessions and no client reports — only events through beforeSend', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();

      const options = sentryStub.init.mock.calls[0]![0] as {
        sendClientReports?: boolean;
        tracesSampleRate?: number;
        integrations: (defaults: { name: string }[]) => { name: string }[];
      };
      expect(options.sendClientReports).toBe(false);
      expect(options.tracesSampleRate).toBe(0);
      expect(options.integrations).toBe(withoutSenders);

      // Against the defaults of the SDK actually installed, not a list from memory.
      const browser = await vi.importActual<typeof import('@sentry/browser')>('@sentry/browser');
      const defaults = browser.getDefaultIntegrations({});
      const kept = options.integrations(defaults).map((i) => i.name);
      expect(defaults.map((i) => i.name)).toContain('BrowserSession');
      expect(kept).not.toContain('BrowserSession');
      // Every other default is assessed in UI-NFR-013 §5.3; a new one fails here until it is.
      expect(kept.sort()).toEqual(
        [
          'Breadcrumbs',
          'BrowserApiErrors',
          'Console',
          'ConversationId',
          'Dedupe',
          'EventFilters',
          'FunctionToString',
          'GlobalHandlers',
          'HttpContext',
          'LinkedErrors',
        ].sort(),
      );
    });

    // CI-006 (#3025 F-6): the wiring of the masking, through the options handed to the SDK.
    it('masks tenant slug and record keys in what beforeSend and beforeBreadcrumb pass on', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);
      await initErrorTracking();
      const options = sentryStub.init.mock.calls[0]![0] as {
        beforeSend: (event: Record<string, unknown>) => Record<string, unknown>;
        beforeBreadcrumb: (crumb: Record<string, unknown>) => Record<string, unknown> | null;
      };

      const sent = options.beforeSend({
        request: { url: 'https://kp.example/pflanzen/plant-instances/48213' },
        exception: {
          values: [
            {
              value:
                'Request failed with status code 500 (GET /api/v1/t/max-mustermann/sites/48213)',
            },
          ],
        },
      });
      expect((sent.request as Record<string, unknown>).url).toBe(
        'https://kp.example/pflanzen/plant-instances/:key',
      );
      expect(JSON.stringify(sent)).not.toContain('max-mustermann');
      expect(JSON.stringify(sent)).not.toContain('48213');

      const crumb = options.beforeBreadcrumb({
        category: 'fetch',
        data: { url: '/api/v1/t/max-mustermann/plant-instances/48213/photos', method: 'GET' },
      })!;
      expect((crumb.data as Record<string, unknown>).url).toBe(
        '/api/v1/t/:tenant/plant-instances/:id/photos',
      );
    });

    it('wires the scrubbing hooks the PII policy relies on', async () => {
      window.__RUNTIME_CONFIG__ = { SENTRY_DSN: DSN };
      storeDecision(true);

      await expect(initErrorTracking()).resolves.toBe(true);

      const options = sentryStub.init.mock.calls[0]![0] as {
        beforeSend: (event: Record<string, unknown>) => Record<string, unknown>;
        beforeBreadcrumb: (crumb: Record<string, unknown>) => Record<string, unknown> | null;
      };
      // Driven through the options actually handed to the SDK, not through
      // `scrubEvent` directly: the wiring is what this case certifies.
      const sent = options.beforeSend({ request: { cookies: { session: 'x' }, url: '/plants' } });
      expect((sent.request as Record<string, unknown>).cookies).toBeUndefined();
      expect((sent.request as Record<string, unknown>).url).toBe('/plants');
      expect(options.beforeBreadcrumb({ category: 'ui.input' })).toBeNull();
    });
  });

  describe('scrubUrl', () => {
    it('keeps the path and redacts credential-shaped parameters by name', () => {
      expect(scrubUrl('/api/v1/plants?page=2&api_key=s3cr3t&sort=name')).toBe(
        '/api/v1/plants?page=2&api_key=[redacted]&sort=name',
      );
    });

    it('leaves a URL without a query string untouched', () => {
      expect(scrubUrl('/api/v1/plants')).toBe('/api/v1/plants');
    });

    it('leaves a valueless parameter alone rather than guessing', () => {
      expect(scrubUrl('/x?flag')).toBe('/x?flag');
    });

    it('redacts credential-shaped parameters in the fragment too (#1815)', () => {
      // The step-up callback carries its one-time token in the fragment; the
      // history breadcrumb of stripping it records the old URL as `from`.
      const value = ['a1', 'b2', 'c3'].join('');
      expect(scrubUrl(`/auth/step-up/callback#step_up_token=${value}&action=account_erasure`)).toBe(
        '/auth/step-up/callback#step_up_token=[redacted]&action=[redacted]',
      );
      expect(scrubUrl(`/x?api_key=${value}#step_up_token=${value}`)).toBe(
        '/x?api_key=[redacted]#step_up_token=[redacted]',
      );
    });

    it('leaves a plain tab fragment untouched', () => {
      expect(scrubUrl('/account#security')).toBe('/account#security');
    });
  });

  // UI-NFR-013 v1.6 CI-006 b (S-1): every value but a positive list of paging/sorting parameters.
  describe('query and fragment values (S-1)', () => {
    it.each([
      ['/pflanzen?q=max+mustermann', '/pflanzen?q=[redacted]'],
      ['/standorte/sites/12/plan?bed=meinbeet', '/standorte/sites/:key/plan?bed=[redacted]'],
      ['/x?name=Max&tenant=max-mustermann', '/x?name=[redacted]&tenant=[redacted]'],
      ['/login?redirect=/standorte/sites/hochbeet', '/login?redirect=[redacted]'],
      [
        '/x?e-mail=a%40b.de&mail=a&user=max&code=123456',
        '/x?e-mail=[redacted]&mail=[redacted]&user=[redacted]&code=[redacted]',
      ],
      [
        '/pflanzen?page=2&pageSize=25&sort=name&dir=asc&tab=list',
        '/pflanzen?page=2&pageSize=25&sort=name&dir=asc&tab=list',
      ],
      ['/kalender?year=2026&mode=month', '/kalender?year=2026&mode=month'],
      ['/pflanzen?page=zwei&sort=name%20Max', '/pflanzen?page=[redacted]&sort=[redacted]'],
      ['/x#q=geheim&tab=export', '/x#q=[redacted]&tab=export'],
    ])('%s -> %s', (url, scrubbed) => {
      expect(scrubUrl(url)).toBe(scrubbed);
    });

    it('applies to request.url, Referer, breadcrumbs and URLs in text', () => {
      const event = scrubEvent({
        request: {
          url: 'https://kp.example/pflanzen?q=Tomate+Berta',
          headers: { Referer: 'https://kp.example/ernte?q=Berta' },
        },
        exception: { values: [{ value: 'GET /api/v1/t/x/plants?q=Berta failed' }] },
      });
      expect(JSON.stringify(event)).not.toContain('Berta');
      const crumb = scrubBreadcrumb({
        category: 'navigation',
        data: { from: '/a?q=Berta', to: '/b' },
      })!;
      expect(JSON.stringify(crumb)).not.toContain('Berta');
    });
  });

  // N-e: origin credentials, nested values, frontend paths in free text.
  describe('further address and value rules (N-e)', () => {
    it('drops credentials from the origin', () => {
      // Assembled at runtime: a URL-with-password literal trips the credential-shape guard.
      const userInfo = ['max', 'geheim'].join(':');
      expect(scrubUrl(`https://${userInfo}@kp.example/pflanzen`)).toBe(
        'https://kp.example/pflanzen',
      );
    });

    it('masks frontend paths inside free text (React Router message)', () => {
      expect(
        maskUrlsInText('No routes matched location "/standorte/sites/hochbeet-sued/plan"'),
      ).toBe('No routes matched location "/standorte/sites/:key/plan"');
    });

    it('masks nested values and redacts sensitive names at any depth', () => {
      const event = scrubEvent({
        extra: { context: { url: '/api/v1/t/max-mustermann/x', inner: [{ token: 'abc' }] } },
      });
      expect(event.extra).toEqual({
        context: { url: '/api/v1/t/:tenant/x', inner: [{ token: '[redacted]' }] },
      });
    });
  });

  describe('maskPath / maskUrlsInText (UI-NFR-013 CI-006)', () => {
    it.each([
      ['/api/v1/t/max-mustermann/plant-instances/48213', '/api/v1/t/:tenant/plant-instances/:id'],
      ['/api/v1/t/gemeinschaftsgarten-lindenhof/sites/', '/api/v1/t/:tenant/sites/'],
      ['/api/v1/tenants/max-mustermann/members', '/api/v1/tenants/:tenant/members'],
      ['/api/v1/invitations/k7Qm2vXz9bLwR4tYp1sD8fGh/accept', '/api/v1/invitations/:token/accept'],
      ['/api/v1/admin/platform/tenants/90412', '/api/v1/admin/platform/tenants/:tenant'],
      ['/api/v1/species/0f8fad5b-d9cb-469f-a165-70867728950e', '/api/v1/species/:id'],
      ['/api/v1/privacy/consents', '/api/v1/privacy/consents'],
      ['/api/v1/t/max-mustermann/succession-plans', '/api/v1/t/:tenant/succession-plans'],
      ['/standorte/sites/hochbeet/plan', '/standorte/sites/:key/plan'],
      [
        '/stammdaten/species/tomate/cultivars/san-marzano',
        '/stammdaten/species/:speciesKey/cultivars/:cultivarKey',
      ],
      ['/password-reset/k7Qm2vXz9bLwR4tYp1sD8fGh', '/password-reset/:token'],
      // #3518 — an address that names a garden: the slug and everything behind it, by the rules of the app's routes.
      ['/t/max-mustermann/plants/hochbeet', '/t/:slug/plants/:key'],
      [
        '/t/max-mustermann/pflanzen/plant-instances/hochbeet',
        '/t/:slug/pflanzen/plant-instances/:key',
      ],
      ['/t/max-mustermann/password-reset/geheim', '/t/:slug/password-reset/:token'],
      ['/t/max-mustermann/aufgaben/queue', '/t/:slug/aufgaben/queue'],
      ['/t/max-mustermann', '/t/:tenant'],
      // The router ignores the case of a route's words.
      ['/T/max-mustermann', '/T/:tenant'],
      ['/T/max-mustermann/aufgaben/queue', '/T/:slug/aufgaben/queue'],
      ['/T/max-mustermann/Plants/hochbeet', '/T/:slug/Plants/:key'],
      ['/dashboard', '/dashboard'],
      ['/', '/'],
    ])('%s -> %s', (path, masked) => {
      expect(maskPath(path)).toBe(masked);
    });

    it('masks the path of an absolute URL and keeps origin and query rules', () => {
      expect(scrubUrl('https://kp.example/api/v1/t/max-mustermann/tasks/77?token=x#tab')).toBe(
        'https://kp.example/api/v1/t/:tenant/tasks/:id?token=[redacted]#tab',
      );
    });

    it('masks URLs inside free text (Axios messages, console lines)', () => {
      expect(
        maskUrlsInText(
          'GET https://kp.example/api/v1/t/max-mustermann/sites/12 failed; retry /api/v1/t/max-mustermann/x',
        ),
      ).toBe('GET https://kp.example/api/v1/t/:tenant/sites/:id failed; retry /api/v1/t/:tenant/x');
      expect(maskUrlsInText('no url here')).toBe('no url here');
    });

    it('masks the Referer header, the transaction and console breadcrumbs', () => {
      const event = scrubEvent({
        request: {
          headers: { Referer: 'https://kp.example/standorte/sites/77', 'User-Agent': 'UA' },
        },
        transaction: '/pflanzen/plant-instances/4711',
      });
      const headers = (event.request as Record<string, unknown>).headers as Record<string, unknown>;
      expect(headers.Referer).toBe('https://kp.example/standorte/sites/:key');
      expect(event.transaction).toBe('/pflanzen/plant-instances/:key');
      expect(
        scrubBreadcrumb({ category: 'console', message: 'xhr /api/v1/t/max-mustermann/a/9 404' })!
          .message,
      ).toBe('xhr /api/v1/t/:tenant/a/:id 404');
    });
  });

  describe('isSensitiveName / redactRecord', () => {
    it('matches on the name, never on the value', () => {
      expect(isSensitiveName('Authorization')).toBe(true);
      expect(isSensitiveName('refresh_token')).toBe(true);
      expect(isSensitiveName('plantName')).toBe(false);
    });

    it('treats coordinates as personal data (site GPS, own position GP-UX-026)', () => {
      for (const name of ['latitude', 'longitude', 'gps_coordinates', 'coords', 'geolocation']) {
        expect(isSensitiveName(name)).toBe(true);
      }
      expect(scrubUrl('https://kp.example/x?latitude=52.52&longitude=13.4&tab=map')).toBe(
        'https://kp.example/x?latitude=[redacted]&longitude=[redacted]&tab=map',
      );
    });

    it('redacts in place and keeps the key visible', () => {
      const record: Record<string, unknown> = { tenant: 'acme', access_token: 'abc' };
      redactRecord(record);
      // The key survives so a reader can tell a credential was present here.
      expect(record).toEqual({ tenant: 'acme', access_token: '[redacted]' });
    });
  });

  describe('scrubEvent', () => {
    it('drops the request body and cookies but keeps the route', () => {
      const event: Record<string, unknown> = {
        request: {
          url: 'https://kp.example/plants/new?token=abc',
          data: { note: 'private observation' },
          cookies: { session: 'xyz' },
        },
      };

      const request = scrubEvent(event).request as Record<string, unknown>;

      expect(request.data).toBeUndefined();
      expect(request.cookies).toBeUndefined();
      expect(request.url).toBe('https://kp.example/plants/new?token=[redacted]');
    });

    it('keeps only the join keys on the user context', () => {
      const event: Record<string, unknown> = {
        user: { id: 'users/42', tenant: 'acme', email: 'grower@example.org', username: 'grower' },
      };

      expect(scrubEvent(event).user).toEqual({ id: 'users/42', tenant: 'acme' });
    });

    it('redacts extra, tags and contexts by key name', () => {
      const event: Record<string, unknown> = {
        extra: { plantId: 'plants/1', sessionToken: 'abc' },
        tags: { release: 'x' },
        contexts: { apiKey: 'nope' },
      };

      const scrubbed = scrubEvent(event);

      expect(scrubbed.extra).toEqual({ plantId: 'plants/1', sessionToken: '[redacted]' });
      expect(scrubbed.tags).toEqual({ release: 'x' });
      expect(scrubbed.contexts).toEqual({ apiKey: '[redacted]' });
    });

    it('tolerates an event carrying none of those sections', () => {
      // The hook runs on every event; a throw here would drop it entirely.
      expect(scrubEvent({ message: 'boom' })).toEqual({ message: 'boom' });
    });
  });

  describe('scrubBreadcrumb', () => {
    it('drops ui.input breadcrumbs wholesale', () => {
      expect(scrubBreadcrumb({ category: 'ui.input', message: 'input[name=email]' })).toBeNull();
    });

    it('keeps navigation breadcrumbs but scrubs their URLs', () => {
      const crumb = scrubBreadcrumb({
        category: 'navigation',
        data: { from: '/login?token=a', to: '/dashboard' },
      });

      expect(crumb).not.toBeNull();
      expect((crumb!.data as Record<string, unknown>).from).toBe('/login?token=[redacted]');
      expect((crumb!.data as Record<string, unknown>).to).toBe('/dashboard');
    });

    it('redacts credential-shaped keys in breadcrumb data', () => {
      const crumb = scrubBreadcrumb({ category: 'fetch', data: { authorization: 'Bearer x' } })!;

      expect((crumb.data as Record<string, unknown>).authorization).toBe('[redacted]');
    });
  });

  it('declares the same stage vocabulary as the Python side', () => {
    // Alert rules filter on these exact strings across every component; a
    // divergence here means a stage that silently never alerts.
    expect(ENVIRONMENTS).toEqual(['development', 'e2e', 'staging', 'production']);
  });
});
