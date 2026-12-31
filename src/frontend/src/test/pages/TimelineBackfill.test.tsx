import { cleanup, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { server } from '@/test/mocks/server';
import { renderWithProviders, createTestStore } from '@/test/helpers';
import { setActiveTenantSlug } from '@/api/client';
import type { TenantRole } from '@/api/types';
import PlantTimelineTab from '@/pages/pflanzen/timeline/PlantTimelineTab';

/** REQ-055 PS-EVT-006, F-26 acceptance-2 — adding the past of a plant from its "Verlauf" tab. */

const TIMELINE = '/api/v1/t/test-tenant/plant-instances/plant-1/timeline';

/** Answer the count and the start; records which of the two was asked. */
function serve(preview: { total: number; left_out: number }, start: { status: number; code?: string } = { status: 202 }) {
  const asked: string[] = [];
  server.use(
    http.get(TIMELINE, () => {
      asked.push('read');
      return HttpResponse.json({ items: [], next_cursor: null });
    }),
    http.post(`${TIMELINE}/backfill`, ({ request }) => {
      if (new URL(request.url).searchParams.get('dry_run') === 'true') {
        asked.push('count');
        return HttpResponse.json({ dry_run: true, by_type: {}, ...preview });
      }
      asked.push('start');
      return start.code
        ? HttpResponse.json(
            { error_id: 'x', error_code: start.code, message: 'no', details: [], timestamp: '', path: '', method: '' },
            { status: start.status },
          )
        : HttpResponse.json({ dry_run: false }, { status: start.status });
    }),
  );
  return asked;
}

function render(role: TenantRole, readOnly = false) {
  const store = createTestStore({
    tenants: {
      activeTenant: {
        key: 't1',
        name: 'Test',
        slug: 'test-tenant',
        tenant_type: 'personal',
        description: null,
        avatar_url: null,
        owner_key: 'u1',
        max_members: 5,
        created_at: null,
        updated_at: null,
        role,
      },
      myTenants: [],
      isLoading: false,
      error: null,
    },
  });
  return renderWithProviders(<PlantTimelineTab plantInstanceKey="plant-1" readOnly={readOnly} />, { store });
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
  setActiveTenantSlug('test-tenant');
});
afterEach(async () => {
  cleanup();
  await i18n.changeLanguage('en');
});

describe('adding earlier entries', () => {
  it.each<[TenantRole, boolean]>([
    ['grower', false],
    ['lead', false],
    ['grower', true],
  ])('a %s (plant removed: %s) sees the count first and then starts it', async (role, removed) => {
    const user = userEvent.setup();
    const asked = serve({ total: 240, left_out: 3 });
    render(role, removed);
    await user.click(await screen.findByTestId('timeline-backfill'));
    const dialog = await screen.findByTestId('confirm-dialog');
    expect(dialog).toHaveTextContent('240 Einträge');
    expect(dialog).toHaveTextContent('3 weitere lassen sich dieser Pflanze nicht sicher zuordnen');
    expect(asked).not.toContain('start');

    await user.click(screen.getByTestId('confirm-dialog-confirm'));
    expect(await screen.findByTestId('timeline-backfill-notice')).toHaveTextContent('werden nachgetragen');
    expect(asked.filter((what) => what === 'start')).toHaveLength(1);

    const reads = asked.filter((what) => what === 'read').length;
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());
    await user.click(screen.getByTestId('timeline-backfill-refresh'));
    await waitFor(() => expect(asked.filter((what) => what === 'read')).toHaveLength(reads + 1));
  });

  it('is not offered to a viewer', async () => {
    serve({ total: 1, left_out: 0 });
    render('viewer');
    await screen.findByText('Hier steht noch nichts');
    expect(screen.queryByTestId('timeline-backfill')).not.toBeInTheDocument();
  });

  it('says that nothing is missing and asks nothing', async () => {
    const user = userEvent.setup();
    const asked = serve({ total: 0, left_out: 0 });
    render('grower');
    await user.click(await screen.findByTestId('timeline-backfill'));
    expect(await screen.findByTestId('timeline-backfill-notice')).toHaveTextContent('Es fehlt nichts');
    expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument();
    expect(asked).not.toContain('start');
  });

  it('says how many records are left out when nothing can be added', async () => {
    const user = userEvent.setup();
    serve({ total: 0, left_out: 3 });
    render('grower');
    await user.click(await screen.findByTestId('timeline-backfill'));
    const notice = await screen.findByTestId('timeline-backfill-notice');
    expect(notice).toHaveTextContent('3 Einträge lassen sich dieser Pflanze nicht sicher zuordnen');
    expect(notice).not.toHaveTextContent('Es fehlt nichts');
  });

  it('starts nothing when it is cancelled', async () => {
    const user = userEvent.setup();
    const asked = serve({ total: 1, left_out: 0 });
    render('grower');
    await user.click(await screen.findByTestId('timeline-backfill'));
    expect(await screen.findByTestId('confirm-dialog')).toHaveTextContent('1 Eintrag');
    await user.click(screen.getByTestId('confirm-dialog-cancel'));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());
    expect(asked).not.toContain('start');
  });

  it.each([
    [409, 'timeline.backfill_running', 'wird gerade nachgetragen'],
    [429, 'RATE_LIMIT_EXCEEDED', 'schon oft nachgetragen'],
    [503, 'timeline.backfill_unavailable', 'geht gerade nicht'],
  ])('explains a %d', async (status, code, text) => {
    const user = userEvent.setup();
    serve({ total: 2, left_out: 0 }, { status, code });
    render('grower');
    await user.click(await screen.findByTestId('timeline-backfill'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    expect(await screen.findByTestId('timeline-backfill-notice')).toHaveTextContent(text);
  });
});
