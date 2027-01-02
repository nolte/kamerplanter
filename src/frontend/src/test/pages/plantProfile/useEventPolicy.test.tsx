import { act, renderHook, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { setActiveTenantSlug } from '@/api/client';
import { sent, withMode } from '@/pages/pflanzen/profile/eventPolicyRules';
import { useEventPolicy } from '@/pages/pflanzen/profile/useEventPolicy';
import { server } from '@/test/mocks/server';
import { identity, policy, serveProfile } from './profileServer';

/** F-44 — what is stored and what is shown must not drift apart when answers come in another order. */

const POLICY = '/api/v1/t/test-tenant/plant-instances/plant-1/identity/policy';
const ignore = () => undefined;

describe('the rules of a profile', () => {
  it('keeps what was saved when an older read answers last', async () => {
    setActiveTenantSlug('test-tenant');
    serveProfile({ stored: identity() });
    const { result } = renderHook(() => useEventPolicy('plant-1', ignore));
    await waitFor(() => expect(result.current.policy).not.toBeNull());
    let answer: () => void = () => undefined;
    const waiting = new Promise<void>((resolve) => (answer = resolve));
    let isAsked = false;
    server.use(
      http.get(POLICY, async () => {
        isAsked = true;
        await waiting;
        return HttpResponse.json(policy());
      }),
    );
    act(() => result.current.reload());
    await waitFor(() => expect(isAsked).toBe(true));
    const rules = policy();
    act(() => result.current.change(withMode(rules, ['watered'], 'auto')));
    await waitFor(() => expect(result.current.isSaved).toBe(true));
    await act(async () => {
      answer();
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    expect(result.current.policy?.rules.watered.mode).toBe('auto');
    expect(sent(result.current.policy!).show_own_actions_immediately).toBe(true);
  });
});
