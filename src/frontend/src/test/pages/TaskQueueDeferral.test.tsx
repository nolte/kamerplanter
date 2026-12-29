import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { delay, http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import type { TaskItem, WateringDeferral } from '@/api/types';
import TaskQueuePage from '@/pages/aufgaben/TaskQueuePage';
import { createStoreWithTenantRole, renderWithProviders } from '../helpers';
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
    reminder_type: 'watering',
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
      'Verschoben: 12 mm Regen bis 14.06.2026, Regenmesser',
    );
  });

  it('shows the note and brings back a task from the watering plan of a run (acceptance-8)', async () => {
    const planTask: Partial<TaskItem> = {
      ...reminder(noonIn(2), rain),
      key: 'plan-1',
      name: 'watering:run1:tap:2026-06-14',
      name_de: '',
      category: 'feeding',
      entity_key: null,
    };
    queue = [planTask];
    let restored = 0;
    server.use(
      http.post(`${TASKS}/plan-1/restore-deferral`, () => {
        restored += 1;
        queue = [{ ...planTask, due_date: noonIn(0), watering_deferral: null }];
        return HttpResponse.json(queue[0]);
      }),
    );
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });

    expect(await screen.findByTestId('task-deferral-plan-1')).toHaveTextContent(
      'Verschoben: 12 mm Regen bis 14.06.2026, Regenmesser',
    );
    await userEvent.click(screen.getByTestId('restore-deferral-plan-1'));

    await waitFor(() => expect(screen.queryByTestId('task-deferral-plan-1')).not.toBeInTheDocument());
    expect(restored).toBe(1);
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

  it('shows a viewer the note without the way back', async () => {
    queue = [reminder(noonIn(2), rain)];
    renderWithProviders(<TaskQueuePage />, {
      route: '/aufgaben/queue',
      store: createStoreWithTenantRole('viewer'),
    });

    const note = await screen.findByTestId('task-deferral-rem-1');
    expect(within(note).queryByRole('button')).not.toBeInTheDocument();
  });

  it('describes the card link and the action with the note', async () => {
    queue = [reminder(noonIn(2), rain)];
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });

    const reason = 'Verschoben: 12 mm Regen bis 14.06.2026, Regenmesser';
    expect(await screen.findByTestId('task-card-rem-1')).toHaveAccessibleDescription(reason);
    expect(screen.getByTestId('restore-deferral-rem-1')).toHaveAccessibleDescription(reason);
  });

  it('brings the task back, reloads the lists and keeps the focus on the task', async () => {
    queue = [reminder(noonIn(2), rain)];
    let restored = 0;
    let overdueReads = 0;
    server.use(
      http.get(`${TASKS}/overdue`, () => {
        overdueReads += 1;
        return HttpResponse.json([]);
      }),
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
    expect(
      await screen.findByText('Aufgabe zurückgeholt. Der ursprüngliche Termin gilt wieder.'),
    ).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('task-card-rem-1')).toHaveFocus());
    await waitFor(() => expect(overdueReads).toBe(2)); // on mount and after the restore
  });

  it('keeps the action disabled until the reloaded list has arrived', async () => {
    queue = [reminder(noonIn(2), rain)];
    let answerReload = () => {};
    const reload = new Promise<void>((resolve) => { answerReload = resolve; });
    renderWithProviders(<TaskQueuePage />, { route: '/aufgaben/queue' });
    const button = await screen.findByTestId('restore-deferral-rem-1');
    let reloading = false;
    server.use(
      http.get(`${TASKS}/queue`, async () => {
        reloading = true;
        await reload;
        return HttpResponse.json([reminder(noonIn(0), null)]);
      }),
    );

    await userEvent.click(button);
    await waitFor(() => expect(reloading).toBe(true));
    await delay(50);
    expect(screen.getByTestId('restore-deferral-rem-1')).toBeDisabled();

    answerReload();
    await waitFor(() => expect(screen.queryByTestId('restore-deferral-rem-1')).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId('complete-task-rem-1')).toBeEnabled());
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
    expect(
      await screen.findByText('Konflikt: Die Ressource wurde zwischenzeitlich geändert.'),
    ).toBeInTheDocument();
  });
});
