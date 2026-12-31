import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { setActiveTenantSlug } from '@/api/client';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useParams: () => ({ key: 'pi-1' }) };
});
vi.mock('@/pages/pflege/components/CareConfirmDialog', () => ({
  default: ({ open, onConfirm }: { open: boolean; onConfirm: () => void }) =>
    open ? <button data-testid="confirm-dialog-submit" onClick={() => onConfirm()} /> : null,
}));

import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';

const QUERY_TIMEOUT = { timeout: 5000 } as const;

const plant = {
  key: 'pi-1',
  instance_id: 'BASIL-0001',
  species_key: 'sp-missing',
  plant_name: 'Basil',
  planted_on: '2024-06-01',
  removed_on: null,
  current_phase: 'vegetative',
  created_at: '2024-06-01T00:00:00Z',
};

interface Seed {
  next?: string | null;
  history?: { key: string; action: string; confirmed_at: string; snooze_days?: number }[];
  taskDue?: string;
}

const WATERED = { key: 'cc1', action: 'confirmed', confirmed_at: '2026-03-01T08:00:00Z' };

function seed({ next, history = [WATERED], taskDue }: Seed) {
  server.use(
    http.get('*/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('*/watering-logs/plant/:plantKey', () => HttpResponse.json([])),
    http.get('*/care-reminders/plants/:key/profile', () =>
      HttpResponse.json({
        plant_key: 'pi-1',
        watering_interval_days: 7,
        effective_watering_interval_days: 7,
        effective_watering_interval_source: 'species',
        watering_interval_days_now: 7,
        next_watering_on: next,
      }),
    ),
    http.get('*/care-reminders/plants/:key/history', () => HttpResponse.json(history)),
    http.get(/\/tasks(\/plants\/pi-1)?$/, () =>
      HttpResponse.json(taskDue ? [{ key: 't1', name: 'Water', name_de: 'Gießen', category: 'care_reminder', status: 'pending', priority: 'medium', reminder_type: 'watering', due_date: taskDue }] : []),
    ),
  );
}

/** Only the clock stands still; timers keep running, so queries and requests work. */
function at(instant: string) {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(instant) });
}

const open = () => renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1' });

describe('PlantInstanceDetailPage — next watering (#1061)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllEnvs();
  });

  it('shows the date of the server after a postponement, and the last real watering', async () => {
    at('2026-03-10T10:00:00Z');
    seed({
      next: '2026-03-13',
      history: [
        { key: 'cc3', action: 'snoozed', confirmed_at: '2026-03-10T08:00:00Z', snooze_days: 3 },
        { key: 'cc2', action: 'skipped', confirmed_at: '2026-03-08T08:00:00Z' },
        WATERED,
      ],
    });
    open();

    expect(await screen.findByTestId('plant-next-watering', {}, QUERY_TIMEOUT)).toHaveTextContent(
      '13.03.2026 (in 3 Tagen)',
    );
    expect(screen.getByTestId('plant-last-watered')).toHaveTextContent('01.03.2026');
  });

  it('names no last watering when the reminder was only postponed', async () => {
    at('2026-03-10T10:00:00Z');
    seed({
      next: '2026-03-13',
      history: [{ key: 'cc3', action: 'snoozed', confirmed_at: '2026-03-10T08:00:00Z', snooze_days: 3 }],
    });
    open();

    expect(await screen.findByTestId('plant-next-watering', {}, QUERY_TIMEOUT)).toHaveTextContent('13.03.2026');
    expect(screen.getByTestId('plant-last-watered')).toHaveTextContent('—');
  });

  it.each([null, undefined])('computes no date itself when the server states %s', async (next) => {
    at('2026-03-03T10:00:00Z');
    seed({ next });
    open();

    await screen.findByTestId('plant-watering-interval', {}, QUERY_TIMEOUT);
    await waitFor(() => expect(screen.getByTestId('plant-last-watered')).toHaveTextContent('01.03.2026'), QUERY_TIMEOUT);
    expect(screen.queryByTestId('plant-next-watering')).toBeNull();
  });

  // 10 March on the server is 10 March for the gardener; "today" is the gardener's own day.
  it.each([
    ['Europe/Berlin', '2026-03-09T23:30:00Z', '2026-03-10T00:00:00Z', 'heute', 'Heute'],
    ['Europe/Berlin', '2026-03-10T22:30:00Z', '2026-03-10T00:00:00Z', 'heute', 'Heute'],
    ['Europe/Berlin', '2026-03-10T23:30:00Z', '2026-03-10T00:00:00Z', 'überfällig', 'Gestern fällig'],
    ['Europe/Berlin', '2026-03-10T10:00:00Z', '2026-03-10T22:59:00Z', 'heute', 'Heute'],
    ['Europe/Berlin', '2026-03-09T10:00:00Z', '2026-03-10T22:59:00Z', 'morgen', 'Morgen'],
    ['America/New_York', '2026-03-10T15:00:00Z', '2026-03-10T00:00:00Z', 'heute', 'Heute'],
    ['America/New_York', '2026-03-11T02:00:00Z', '2026-03-10T00:00:00Z', 'heute', 'Heute'],
    ['America/New_York', '2026-03-10T15:00:00Z', '2026-03-11T03:59:00Z', 'heute', 'Heute'],
    ['America/New_York', '2026-03-08T15:00:00Z', '2026-03-10T00:00:00Z', 'in 2 Tagen', '2 Tagen'],
  ])('%s at %s: a task due %s is "%s" on the card and in the task tab', async (zone, now, due, card, row) => {
    vi.stubEnv('TZ', zone);
    at(now);
    seed({ taskDue: due });
    open();
    expect(await screen.findByTestId('plant-next-watering', {}, QUERY_TIMEOUT)).toHaveTextContent(
      `10.03.2026 (${card})`,
    );
    cleanup();

    renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1#tasks' });
    const cell = await screen.findByTestId('task-due-label', {}, QUERY_TIMEOUT);
    expect(cell.textContent?.toLowerCase()).toContain(row.toLowerCase());
  });

  it('names no date before the first answer to a reminder, as before', async () => {
    at('2026-03-10T10:00:00Z');
    seed({ next: '2026-03-02', history: [] });
    open();

    await screen.findByTestId('plant-watering-interval', {}, QUERY_TIMEOUT);
    expect(screen.queryByTestId('plant-next-watering')).toBeNull();
  });

  it('shows no outdated date when the profile cannot be read again after a watering', async () => {
    at('2026-03-10T10:00:00Z');
    seed({ next: '2026-03-10' });
    open();
    expect(await screen.findByTestId('plant-next-watering', {}, QUERY_TIMEOUT)).toHaveTextContent('heute');
    server.use(
      http.get('*/care-reminders/plants/:key/profile', () =>
        HttpResponse.json({ error_code: 'INTERNAL_ERROR', message: 'x' }, { status: 500 }),
      ),
      http.post('*/care-reminders/plants/:key/confirm', () =>
        HttpResponse.json({ key: 'cc9', action: 'confirmed', confirmed_at: '2026-03-10T10:00:00Z' }, { status: 201 }),
      ),
    );

    fireEvent.click(screen.getByTestId('confirm-watering-button'));
    fireEvent.click(await screen.findByTestId('confirm-dialog-submit', {}, QUERY_TIMEOUT));

    await waitFor(() => expect(screen.queryByTestId('plant-next-watering')).toBeNull(), QUERY_TIMEOUT);
    expect(screen.getByTestId('plant-last-watered')).toHaveTextContent('10.03.2026');
  });
});
