import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AppDispatch } from '@/store/store';

/** REQ-045 §3.7 — what the entry bundle decides about the take-over, and what the user is told. */

const takeover = vi.hoisted(() => ({ migrate: vi.fn(), enqueueSnackbar: vi.fn(), captured: vi.fn() }));
vi.mock('@/store/slices/dashboardsSlice', () => ({ migrateLocalDashboards: (into?: string) => into }));
vi.mock('notistack', () => ({ enqueueSnackbar: takeover.enqueueSnackbar }));
vi.mock('@/observability/errorTracking', () => ({ captureHandledError: takeover.captured }));

import { takeOverLocalDashboards } from '@/lib/localDashboards';
import '@/i18n/i18n';

const dispatch = ((into?: string) => ({ unwrap: () => takeover.migrate(into) })) as unknown as AppDispatch;
const browser = new Map<string, string>();

beforeEach(() => {
  browser.clear();
  browser.set('kp-dashboard-layout', '{}');
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => browser.get(key) ?? null,
    setItem: (key: string, value: string) => void browser.set(key, value),
    removeItem: (key: string) => void browser.delete(key),
  });
  for (const mock of Object.values(takeover)) mock.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe('takeOverLocalDashboards', () => {
  it('does nothing without a local dashboard', async () => {
    browser.clear();
    await takeOverLocalDashboards(dispatch);
    expect(takeover.migrate).not.toHaveBeenCalled();
  });

  it('names the garden and says how many stay in this browser, once', async () => {
    takeover.migrate.mockResolvedValue(2);
    await takeOverLocalDashboards(dispatch, 'mein-garten');
    await takeOverLocalDashboards(dispatch, 'mein-garten');
    expect(takeover.migrate).toHaveBeenCalledWith('mein-garten');
    expect(takeover.enqueueSnackbar).toHaveBeenCalledTimes(1);
    expect(takeover.enqueueSnackbar.mock.calls[0]).toEqual([
      expect.any(String),
      { variant: 'warning', autoHideDuration: null },
    ]);
  });

  it.each([0, null])('says nothing when none is left (%s)', async (left) => {
    takeover.migrate.mockResolvedValue(left);
    await takeOverLocalDashboards(dispatch);
    expect(takeover.enqueueSnackbar).not.toHaveBeenCalled();
  });

  it('records a failure instead of throwing it at the sign-in', async () => {
    takeover.migrate.mockRejectedValue(new Error('down'));
    await takeOverLocalDashboards(dispatch);
    expect(takeover.captured).toHaveBeenCalledTimes(1);
  });
});
