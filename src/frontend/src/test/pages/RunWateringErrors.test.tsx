/** Confirming the watering of a run: what a refusal or a lost answer says, and which id a repeat carries (#3493). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import { cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { setActiveTenantSlug } from '@/api/client';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { WAIT_BUDGET } from '../waitBudget';

vi.mock('@/pages/durchlaeufe/PlantingRunDetailsTab', () => ({ default: () => null }));
vi.mock('@/pages/durchlaeufe/PlantingRunPlantsTab', () => ({ default: () => null }));
vi.mock('@/pages/durchlaeufe/ActivityPlanTab', () => ({ default: () => null }));
vi.mock('@/pages/durchlaeufe/RunPhaseEditor', () => ({ default: () => null }));
vi.mock('@/pages/durchlaeufe/PhaseKamiTimeline', () => ({ default: () => null }));
vi.mock('@/pages/durchlaeufe/PlantingRunNutrientWateringTab', () => ({
  default: ({
    quickConfirming,
    onQuickConfirm,
  }: {
    quickConfirming: string | null;
    onQuickConfirm: (date: string, channelId?: string, stateKey?: string) => void;
  }) => (
    <>
      <span data-testid="quick-state">{quickConfirming ?? 'idle'}</span>
      <button type="button" onClick={() => onQuickConfirm('2026-12-30')}>quick</button>
      <button type="button" onClick={() => onQuickConfirm('2026-12-31')}>another day</button>
      <button type="button" onClick={() => onQuickConfirm('2026-12-30', 'tank', 'tank-2')}>another time</button>
    </>
  ),
}));

import PlantingRunDetailPage from '@/pages/durchlaeufe/PlantingRunDetailPage';
import WateringConfirmDialog from '@/pages/durchlaeufe/WateringConfirmDialog';

const T = '/api/v1/t/:tenant';
const refusal = (status: number, code: string) => () =>
  HttpResponse.json(
    { error_id: 'e', error_code: code, message: 'english', details: [], timestamp: '', path: '', method: 'POST' },
    { status },
  );

/** What the server answers -> the text in German and English. */
const CASES: [string, () => Response, RegExp, RegExp][] = [
  ['a write conflict', refusal(409, 'WRITE_CONFLICT'), /nichts gespeichert.*noch einmal bestätigen/, /Nothing was stored.*again/],
  [
    'the time limit',
    refusal(422, 'TRANSACTION_TIME_BUDGET_EXCEEDED'),
    /nichts gespeichert.*später.*in Teilen im Gießprotokoll/,
    /nothing was stored.*later.*in parts in the watering log/,
  ],
  ['no answer', () => HttpResponse.error(), /noch einmal.*zählt es nur einmal/, /again.*counts only once/],
  ['a proxy that gave up', () => new HttpResponse('<html>', { status: 504 }), /zählt es nur einmal/, /counts only once/],
  ['changed values after a lost answer', refusal(409, 'client_event.payload_mismatch'), /schon gespeichert.*nicht übernommen/, /already stored.*not taken over/],
  ['an answered task', refusal(409, 'task.already_closed'), /schon erledigt/, /already done/],
];

beforeEach(() => setActiveTenantSlug('test-tenant'));
afterEach(async () => {
  cleanup();
  await i18n.changeLanguage('en');
});

describe.each(['de', 'en'])('a refused or lost confirmation of a run (%s)', (language) => {
  beforeEach(() => i18n.changeLanguage(language));

  it.each(CASES)('says after %s in the dialog what to do', async (_name, respond, de, en) => {
    server.use(http.post(`${T}/watering-events/confirm`, respond));
    const onConfirmed = vi.fn();
    renderWithProviders(
      <WateringConfirmDialog open onClose={vi.fn()} runKey="r1" taskKey="2026-12-30" onConfirmed={onConfirmed} />,
    );

    await userEvent.click(screen.getByTestId('form-submit-button'));

    expect(await screen.findByText(language === 'de' ? de : en, {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();
    expect(onConfirmed).not.toHaveBeenCalled();
  });
});

const RUN = { key: 'r1', name: 'Run', run_type: 'monoculture', status: 'active', planned_quantity: 1, actual_quantity: 1 };
const STORED = { watering_event_key: 'w1', feeding_events_created: 1, task_completed: true, warnings: [] };
const lost = () => HttpResponse.error();
const stored = () => HttpResponse.json(STORED, { status: 201 });

/** Answer the requests in turn and keep what each has sent. */
function answers(route: string, ...responses: (() => Response)[]) {
  const sent: Record<string, unknown>[] = [];
  server.use(
    http.post(`${T}/watering-events/${route}`, async ({ request }) => {
      sent.push((await request.json()) as Record<string, unknown>);
      return responses[Math.min(sent.length, responses.length) - 1]();
    }),
  );
  return sent;
}

async function openRun() {
  server.use(
    http.get(`${T}/planting-runs/:key`, () => HttpResponse.json(RUN)),
    http.get(`${T}/planting-runs/:key/:part`, ({ params }) =>
      HttpResponse.json(params.part === 'nutrient-plan' ? { plan: null } : params.part === 'watering-schedule' ? null : []),
    ),
    http.get(`${T}/sites`, () => HttpResponse.json([])),
  );
  renderWithProviders(<PlantingRunDetailPage />, { route: '/run/r1', path: '/run/:key' });
  await userEvent.click(await screen.findByTestId('nutrient-plan-tab', {}, { timeout: WAIT_BUDGET }));
}

/** Press and wait until the request has been answered. */
async function pressQuick(name: string, sent: unknown[], count: number) {
  await userEvent.click(await screen.findByText(name, {}, { timeout: WAIT_BUDGET }));
  await waitFor(() => expect(sent).toHaveLength(count), { timeout: WAIT_BUDGET });
  await waitFor(() => expect(screen.getByTestId('quick-state')).toHaveTextContent('idle'), { timeout: WAIT_BUDGET });
}

it('says the same after the one-click confirmation in the run', async () => {
  await i18n.changeLanguage('de');
  const sent = answers('quick-confirm', lost);
  await openRun();

  await pressQuick('quick', sent, 1);

  expect(await screen.findByText(/zählt es nur einmal/, {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();
}, 30_000);

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

describe('the id of a one-click confirmation', () => {
  it('stays the same until it is stored, and the next one is another watering', async () => {
    const sent = answers('quick-confirm', lost, refusal(409, 'WRITE_CONFLICT'), stored, stored);
    await openRun();
    for (let press = 1; press <= 4; press += 1) await pressQuick('quick', sent, press);

    const ids = sent.map((body) => body.client_event_id);
    expect(ids[0]).toMatch(UUID);
    expect(ids.slice(0, 3)).toEqual([ids[0], ids[0], ids[0]]);
    expect(ids[3]).not.toBe(ids[0]);
  }, 30_000);

  it('belongs to one entry of the schedule', async () => {
    const sent = answers('quick-confirm', lost);
    await openRun();
    await pressQuick('quick', sent, 1);
    await pressQuick('another day', sent, 2);
    await pressQuick('another time', sent, 3);

    expect(new Set(sent.map((body) => body.client_event_id)).size).toBe(3);
  }, 30_000);
});

describe('the id of the dialog', () => {
  const dialog = () => (
    <WateringConfirmDialog open onClose={vi.fn()} runKey="r1" taskKey="2026-12-30" onConfirmed={vi.fn()} />
  );

  async function submit(sent: unknown[], count: number, liters?: string) {
    const volume = screen.queryByTestId('form-field-volume_liters')?.querySelector('input');
    if (liters && volume) {
      await userEvent.clear(volume);
      await userEvent.type(volume, liters);
    }
    await userEvent.click(screen.getByTestId('form-submit-button'));
    await waitFor(() => expect(sent).toHaveLength(count), { timeout: WAIT_BUDGET });
  }

  const settled = () =>
    waitFor(() => expect(screen.getByTestId('form-submit-button')).toBeEnabled(), { timeout: WAIT_BUDGET });

  it('stays the same over a repeat', async () => {
    const sent = answers('confirm', lost, refusal(409, 'WRITE_CONFLICT'), stored);
    renderWithProviders(dialog());
    for (let attempt = 1; attempt <= 3; attempt += 1) {
      await submit(sent, attempt);
      if (attempt < 3) await settled();
    }

    expect(sent[0].client_event_id).toMatch(UUID);
    expect(new Set(sent.map((body) => body.client_event_id)).size).toBe(1);
  });

  it('is a new one for other amounts after a refusal', async () => {
    const sent = answers('confirm', refusal(422, 'VALIDATION_ERROR'), stored);
    renderWithProviders(dialog());
    await submit(sent, 1, '2');
    await settled();
    await submit(sent, 2, '3');

    expect(sent.map((body) => body.volume_liters)).toEqual([2, 3]);
    expect(sent[1].client_event_id).not.toBe(sent[0].client_event_id);
  });

  it.each([
    ['lost', lost],
    ['answered by the proxy', () => new HttpResponse('<html>', { status: 504 })],
    ['answered with a server error', refusal(500, 'INTERNAL_ERROR')],
  ])('stays the same for other amounts when the first may be stored: %s', async (_name, first) => {
    const sent = answers('confirm', first, refusal(422, 'VALIDATION_ERROR'), stored);
    renderWithProviders(dialog());
    for (const [index, liters] of ['2', '3', '4'].entries()) {
      await submit(sent, index + 1, liters);
      if (index < 2) await settled();
    }

    expect(new Set(sent.map((body) => body.client_event_id)).size).toBe(1);
  });

  it('is a new one when the dialog is opened again', async () => {
    const sent = answers('confirm', lost);
    function Reopened() {
      const [open, setOpen] = useState(true);
      return (
        <>
          <WateringConfirmDialog
            open={open} onClose={() => setOpen(false)} runKey="r1" taskKey="2026-12-30" onConfirmed={vi.fn()}
          />
          <button type="button" onClick={() => setOpen(true)}>open</button>
        </>
      );
    }
    renderWithProviders(<Reopened />);
    await submit(sent, 1);
    await settled();
    await userEvent.click(screen.getByTestId('form-cancel-button'));
    await userEvent.click(await screen.findByRole('button', { name: 'open' }, { timeout: WAIT_BUDGET }));
    await submit(sent, 2);

    expect(sent[1].client_event_id).not.toBe(sent[0].client_event_id);
  });
});
