import { cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import type { TaskItem, WateringDeferral } from '@/api/types';
import TaskQueuePage from '@/pages/aufgaben/TaskQueuePage';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';

const TASKS = '/api/v1/t/:tenant/tasks';

/** Local noon `days` from today: the same calendar day in every zone the test may run in. */
function noonIn(days: number): string {
  const day = new Date();
  day.setDate(day.getDate() + days);
  day.setHours(12, 0, 0, 0);
  return day.toISOString();
}

function reminder(due: string, deferral: WateringDeferral | null): Partial<TaskItem> {
  return {
    key: 'rem-1',
    name: 'Tomate — watering',
    name_de: 'Tomate — Gießen',
    category: 'care_reminder',
    status: 'pending',
    priority: 'medium',
    origin: 'system',
    due_date: due,
    watering_deferral: deferral,
  };
}

const rain: WateringDeferral = { original_due_date: noonIn(0), rain_mm: 12, rain_day: '2026-06-14' };

let queue: Partial<TaskItem>[];

describe('TaskQueuePage — deferred watering reminder (F-30)', () => {
  beforeEach(async () => {
    server.use(
      http.get(`${TASKS}/queue`, () => HttpResponse.json(queue)),
      http.get(`${TASKS}/overdue`, () => HttpResponse.json([])),
      http.get('/api/v1/t/:tenant/care-reminders/dashboard', () => HttpResponse.json([])),
      http.get(TASKS, () => HttpResponse.json([])),
    );
    await i18n.changeLanguage('de');
  });

  afterEach(async () => {
    cleanup();
    await i18n.changeLanguage('de');
  });

  it('names the rain and the day it was measured', async () => {
    queue = [reminder(noonIn(2), rain)];
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });

    expect(await screen.findByTestId('task-deferral-rem-1')).toHaveTextContent(
      'Verschoben: 12 mm Regen am 14.06.2026, Regenmesser',
    );
  });

  it('says the soil is moist when no measured rain contributed', async () => {
    queue = [reminder(noonIn(2), { ...rain, rain_mm: null, rain_day: null })];
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });

    expect(await screen.findByTestId('task-deferral-rem-1')).toHaveTextContent('Boden noch ausreichend feucht');
  });

  it.each([
    ['is due again', noonIn(0), rain],
    ['was never deferred', noonIn(2), null],
  ])('shows neither note nor action on a task that %s', async (_case, due, deferral) => {
    queue = [reminder(due, deferral)];
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });

    await screen.findByTestId('task-card-rem-1');
    expect(screen.queryByTestId('task-deferral-rem-1')).not.toBeInTheDocument();
  });

  it('brings the task back and reloads the list', async () => {
    queue = [reminder(noonIn(2), rain)];
    let restored = 0;
    server.use(
      http.post(`${TASKS}/rem-1/restore-deferral`, () => {
        restored += 1;
        queue = [reminder(noonIn(0), null)];
        return HttpResponse.json(queue[0]);
      }),
    );
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });

    await userEvent.click(
      await screen.findByRole('button', { name: 'Verschobene Aufgabe zurückholen: Tomate — Gießen' }),
    );

    await waitFor(() => expect(screen.queryByTestId('task-deferral-rem-1')).not.toBeInTheDocument());
    expect(restored).toBe(1);
    expect(screen.getByTestId('task-card-rem-1')).toBeInTheDocument();
  });

  it('reloads the list when the server refuses because the task has changed', async () => {
    queue = [reminder(noonIn(2), rain)];
    server.use(
      http.post(`${TASKS}/rem-1/restore-deferral`, () => {
        queue = [];
        return HttpResponse.json({ error_code: 'task.not_deferred', message: 'changed' }, { status: 409 });
      }),
    );
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });

    await userEvent.click(await screen.findByTestId('restore-deferral-rem-1'));

    await waitFor(() => expect(screen.queryByTestId('task-card-rem-1')).not.toBeInTheDocument());
  });
});
