/** Confirming the watering of a run: the text may ask to repeat only when nothing was stored (#3493). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, screen } from '@testing-library/react';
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
  default: ({ onQuickConfirm }: { onQuickConfirm: (date: string) => void }) => (
    <button type="button" onClick={() => onQuickConfirm('2026-12-30')}>quick</button>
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
  ['no answer', () => HttpResponse.error(), /Vielleicht ist das Gießen trotzdem gespeichert/, /may have been stored/],
  ['a proxy that gave up', () => new HttpResponse('<html>', { status: 504 }), /Vielleicht ist/, /may have been stored/],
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

it('says the same after the one-click confirmation in the run', async () => {
  await i18n.changeLanguage('de');
  const run = { key: 'r1', name: 'Run', run_type: 'monoculture', status: 'active', planned_quantity: 1, actual_quantity: 1 };
  server.use(
    http.get(`${T}/planting-runs/:key`, () => HttpResponse.json(run)),
    http.get(`${T}/planting-runs/:key/:part`, ({ params }) =>
      HttpResponse.json(params.part === 'nutrient-plan' ? { plan: null } : params.part === 'watering-schedule' ? null : []),
    ),
    http.get(`${T}/sites`, () => HttpResponse.json([])),
    http.post(`${T}/watering-events/quick-confirm`, () => HttpResponse.error()),
  );
  renderWithProviders(<PlantingRunDetailPage />, { route: '/run/r1', path: '/run/:key' });

  await userEvent.click(await screen.findByTestId('nutrient-plan-tab', {}, { timeout: WAIT_BUDGET }));
  await userEvent.click(await screen.findByText('quick', {}, { timeout: WAIT_BUDGET }));

  expect(await screen.findByText(/Vielleicht ist das Gießen trotzdem gespeichert/, {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();
}, 30_000);
