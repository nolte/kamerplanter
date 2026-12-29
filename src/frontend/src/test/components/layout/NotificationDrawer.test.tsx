import { useState, type ReactElement } from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';

import NotificationDrawer from '@/components/layout/NotificationDrawer';
import { createStoreWithTenantRole, renderWithProviders } from '../../helpers';
import { server } from '../../mocks/server';

const BASE = '/api/v1/t/test-tenant/notifications';

interface NotifOverrides {
  key: string;
  urgency?: string;
  title?: string;
  body?: string;
  read_at?: string | null;
  acted_at?: string | null;
  action_url?: string;
  task_key?: string;
  created_at?: string | null;
  actions?: { action_id: string; title: string; uri?: string | null }[];
  notification_type?: string;
}

function makeNotif(o: NotifOverrides) {
  return {
    key: o.key,
    tenant_key: 'test-tenant',
    user_key: 'user-1',
    notification_type: o.notification_type ?? 'care_reminder',
    title: o.title ?? `Titel ${o.key}`,
    body: o.body ?? `Body ${o.key}`,
    urgency: o.urgency ?? 'normal',
    data: {
      ...(o.action_url ? { action_url: o.action_url } : {}),
      ...(o.task_key ? { task_key: o.task_key } : {}),
    },
    actions: o.actions ?? [],
    image_url: null,
    group_key: null,
    channels_sent: [],
    channels_failed: [],
    status: 'delivered',
    read_at: o.read_at ?? null,
    acted_at: o.acted_at ?? null,
    escalation_level: 0,
    parent_notification_key: null,
    created_at: o.created_at === undefined ? new Date().toISOString() : o.created_at,
    updated_at: null,
  };
}

/** Registers a GET list handler backed by an in-memory, mutable list. */
function useList(items: ReturnType<typeof makeNotif>[]) {
  server.use(
    http.get(BASE, ({ request }) => {
      const url = new URL(request.url);
      const unreadOnly = url.searchParams.get('unread_only') === 'true';
      const offset = Number(url.searchParams.get('offset') ?? '0');
      const limit = Number(url.searchParams.get('limit') ?? '20');
      const visible = unreadOnly ? items.filter((n) => !n.read_at) : items;
      const page = visible.slice(offset, offset + limit);
      return HttpResponse.json({
        items: page,
        total: visible.length,
        unread_count: items.filter((n) => !n.read_at).length,
      });
    }),
    http.post(`${BASE}/:key/read`, ({ params }) => {
      const found = items.find((n) => n.key === params.key);
      const read = { ...(found ?? makeNotif({ key: String(params.key) })), read_at: new Date().toISOString() };
      if (found) found.read_at = read.read_at;
      return HttpResponse.json(read);
    }),
    http.post(`${BASE}/:key/act`, ({ params }) => {
      const now = new Date().toISOString();
      const found = items.find((n) => n.key === params.key);
      const acted = {
        ...(found ?? makeNotif({ key: String(params.key) })),
        acted_at: now,
        read_at: now,
      };
      if (found) {
        found.acted_at = now;
        found.read_at = now;
      }
      return HttpResponse.json(acted);
    }),
  );
}

const noop = () => undefined;

/**
 * The drawer rendered as a member of a known rank (#1441).
 *
 * Every case has to say which rank it acts as, because the one-tap confirm
 * affordance is rank-bound: it persists a `CareConfirmation` and a `WateringLog`,
 * which the backend refuses a viewer. `grower` is the default — the rank the
 * cases written before that gate implicitly assumed.
 */
function renderDrawer(
  ui: ReactElement,
  role: 'viewer' | 'grower' | 'lead' = 'grower',
) {
  return renderWithProviders(ui, { store: createStoreWithTenantRole(role) });
}

describe('NotificationDrawer', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
  });

  it('shows the empty state and reports a zero unread count', async () => {
    useList([]);
    const onCountChange = vi.fn();
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={onCountChange} />,
    );

    expect(await screen.findByText('Keine Benachrichtigungen')).toBeInTheDocument();
    await waitFor(() => expect(onCountChange).toHaveBeenCalledWith(0));
  });

  it('shows a failed load with a retry instead of the empty state (#3037)', async () => {
    let calls = 0;
    server.use(
      http.get(BASE, () => {
        calls += 1;
        return calls === 1
          ? HttpResponse.json({ message: 'boom' }, { status: 500 })
          : HttpResponse.json({ items: [makeNotif({ key: 'n1', title: 'Gießen' })], total: 1, unread_count: 1 });
      }),
    );
    renderDrawer(<NotificationDrawer open onClose={noop} onCountChange={noop} />);

    const retry = await screen.findByRole('button', { name: i18n.t('common.retry') });
    // A failed read is not "no notifications".
    expect(screen.queryByText('Keine Benachrichtigungen')).toBeNull();

    await userEvent.setup().click(retry);
    expect(await screen.findByText('Gießen')).toBeInTheDocument();
    expect(calls).toBe(2);
  });

  it('ignores a stale page that fails after the drawer was reopened (#3037)', async () => {
    let releaseFirst!: () => void;
    const firstGate = new Promise<void>((resolve) => {
      releaseFirst = resolve;
    });
    let calls = 0;
    server.use(
      http.get(BASE, async () => {
        calls += 1;
        if (calls === 1) {
          await firstGate;
          return HttpResponse.json({ message: 'boom' }, { status: 500 });
        }
        return HttpResponse.json({ items: [makeNotif({ key: 'n1', title: 'Frisch' })], total: 1, unread_count: 1 });
      }),
    );
    function Harness() {
      const [open, setOpen] = useState(true);
      return (
        <>
          <button type="button" data-testid="toggle-drawer" onClick={() => setOpen((o) => !o)} />
          <NotificationDrawer open={open} onClose={noop} onCountChange={noop} />
        </>
      );
    }
    renderDrawer(<Harness />);
    await waitFor(() => expect(calls).toBe(1));

    // Close and reopen: the reopen's read supersedes the pending first one. `fireEvent`,
    // because the open modal drawer marks the rest of the page aria-hidden.
    fireEvent.click(screen.getByTestId('toggle-drawer'));
    fireEvent.click(screen.getByTestId('toggle-drawer'));
    expect(await screen.findByText('Frisch')).toBeInTheDocument();

    // The superseded read now fails — its error must not cover the fresh list.
    releaseFirst();
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 100));
    });
    expect(screen.getByText('Frisch')).toBeInTheDocument();
    expect(screen.queryByTestId('error-display')).toBeNull();
  });

  it('does not render drawer content while closed', () => {
    useList([makeNotif({ key: 'n1' })]);
    renderDrawer(
      <NotificationDrawer open={false} onClose={noop} onCountChange={noop} />,
    );
    expect(screen.queryByTestId('notification-drawer')).toBeNull();
  });

  it('renders notification cards, an urgency chip, and reports the unread count', async () => {
    useList([
      makeNotif({ key: 'n1', title: 'Kritisch', urgency: 'critical', read_at: null }),
      makeNotif({ key: 'n2', title: 'Gelesen', urgency: 'normal', read_at: '2024-01-01T00:00:00Z' }),
    ]);
    const onCountChange = vi.fn();
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={onCountChange} />,
    );

    expect(await screen.findByText('Kritisch')).toBeInTheDocument();
    expect(screen.getByText('Gelesen')).toBeInTheDocument();
    // High/critical urgencies surface a chip labelled with the urgency value.
    expect(screen.getByText('critical')).toBeInTheDocument();
    // One unread → mark-all-read affordance is offered.
    expect(screen.getByTestId('mark-all-read-btn')).toBeInTheDocument();
    await waitFor(() => expect(onCountChange).toHaveBeenCalledWith(1));
  });

  it('marks all notifications as read and hides the bulk button', async () => {
    useList([
      makeNotif({ key: 'n1', title: 'Eins', read_at: null }),
      makeNotif({ key: 'n2', title: 'Zwei', read_at: null }),
    ]);
    const onCountChange = vi.fn();
    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={onCountChange} />,
    );

    const button = await screen.findByTestId('mark-all-read-btn');
    await user.click(button);

    await waitFor(() => expect(onCountChange).toHaveBeenLastCalledWith(0));
    await waitFor(() => expect(screen.queryByTestId('mark-all-read-btn')).toBeNull());
  });

  it('marks a clicked notification read and navigates + closes when it has an action url', async () => {
    useList([
      makeNotif({ key: 'n1', title: 'Mit Link', read_at: null, action_url: '/dashboard' }),
    ]);
    const onClose = vi.fn();
    const user = userEvent.setup();
    const { router } = renderDrawer(
      <NotificationDrawer open onClose={onClose} onCountChange={noop} />,
    );

    // A real link (#3047): it can be opened in a new tab and is announced as one.
    const action = await screen.findByTestId('notification-action-n1');
    expect(action.tagName).toBe('A');
    expect(action).toHaveAttribute('href', '/dashboard');
    await user.click(action);
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
    expect(router.state.location.pathname).toBe('/dashboard');
  });

  it('keeps the drawer open on a modified click, which opens the link in a new tab (#3047)', async () => {
    useList([
      makeNotif({ key: 'n1', title: 'Mit Link', read_at: null, action_url: '/dashboard' }),
    ]);
    const onClose = vi.fn();
    const user = userEvent.setup();
    const { router } = renderDrawer(
      <NotificationDrawer open onClose={onClose} onCountChange={noop} />,
    );

    const action = await screen.findByTestId('notification-action-n1');
    await user.keyboard('{Control>}');
    await user.click(action);
    await user.keyboard('{/Control}');
    expect(onClose).not.toHaveBeenCalled();
    expect(router.state.location.pathname).toBe('/');
  });

  it('ignores a right click: neither marks read nor closes (#3069 SCR-002)', async () => {
    const items = [
      makeNotif({ key: 'n1', title: 'Rechtsklick', read_at: null, action_url: '/dashboard' }),
      makeNotif({ key: 'n2', title: 'Mittelklick', read_at: null, action_url: '/dashboard' }),
    ];
    useList(items);
    const readKeys: string[] = [];
    server.use(
      http.post(`${BASE}/:key/read`, ({ params }) => {
        readKeys.push(String(params.key));
        const found = items.find((n) => n.key === params.key)!;
        return HttpResponse.json({ ...found, read_at: new Date().toISOString() });
      }),
    );
    const onClose = vi.fn();
    const { router } = renderDrawer(
      <NotificationDrawer open onClose={onClose} onCountChange={noop} />,
    );

    const rightClicked = await screen.findByTestId('notification-action-n1');
    fireEvent(rightClicked, new MouseEvent('auxclick', { bubbles: true, cancelable: true, button: 2 }));
    // Control: a middle click on the other card IS an activation — it marks read and keeps the drawer open.
    // Its request is issued after any the right click would have issued, so once it arrived, n1's would have.
    fireEvent(
      screen.getByTestId('notification-action-n2'),
      new MouseEvent('auxclick', { bubbles: true, cancelable: true, button: 1 }),
    );
    await waitFor(() => expect(readKeys).toContain('n2'));
    expect(readKeys).not.toContain('n1');
    expect(onClose).not.toHaveBeenCalled();
    expect(router.state.location.pathname).toBe('/');
  });

  it('does not follow an action url that leaves the app (#3012)', async () => {
    useList([
      makeNotif({ key: 'n1', title: 'Fremder Link', read_at: '2024-01-01T00:00:00Z', action_url: '/\\evil.com' }),
    ]);
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={onClose} onCountChange={noop} />,
    );

    const action = await screen.findByTestId('notification-action-n1');
    // `/\evil.com` is `//evil.com` to a browser: no link, no navigation, the drawer stays open.
    expect(action).not.toHaveAttribute('href');
    await user.click(action);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('does not close when a read notification without action url is clicked', async () => {
    useList([
      makeNotif({ key: 'n1', title: 'Ohne Link', read_at: '2024-01-01T00:00:00Z' }),
    ]);
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={onClose} onCountChange={noop} />,
    );

    await user.click(await screen.findByTestId('notification-action-n1'));
    // No action_url → drawer stays open.
    expect(onClose).not.toHaveBeenCalled();
  });

  it('renders a Done button only for actionable, not-yet-acted notifications', async () => {
    useList([
      makeNotif({
        key: 'care1',
        title: 'Monstera',
        notification_type: 'care.watering',
        read_at: null,
        actions: [{ action_id: 'confirm', title: 'Done', uri: '/pflege' }],
      }),
      // Already acted → no Done button.
      makeNotif({
        key: 'care2',
        title: 'Ficus',
        notification_type: 'care.watering',
        acted_at: '2024-01-01T00:00:00Z',
        actions: [{ action_id: 'confirm', title: 'Done', uri: '/pflege' }],
      }),
      // No actions → no Done button.
      makeNotif({ key: 'plain', title: 'Info', read_at: null }),
    ]);
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={noop} />,
    );

    expect(await screen.findByTestId('notification-action-done-care1')).toBeInTheDocument();
    expect(screen.queryByTestId('notification-action-done-care2')).toBeNull();
    expect(screen.queryByTestId('notification-action-done-plain')).toBeNull();
  });

  it('confirms the source and drops the unread count when Done is clicked', async () => {
    useList([
      makeNotif({
        key: 'care1',
        title: 'Monstera',
        notification_type: 'care.watering',
        read_at: null,
        actions: [{ action_id: 'confirm', title: 'Done', uri: '/pflege' }],
      }),
    ]);
    const onCountChange = vi.fn();
    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={onCountChange} />,
    );

    const done = await screen.findByTestId('notification-action-done-care1');
    await user.click(done);

    // Optimistic: the acted notification loses its Done button and the badge drops.
    await waitFor(() =>
      expect(screen.queryByTestId('notification-action-done-care1')).toBeNull(),
    );
    await waitFor(() => expect(onCountChange).toHaveBeenLastCalledWith(0));
  });

  it.each([
    ['names the task it shows', 'task-1', 'task-1'],
    ['names no task when the notification has none', undefined, null],
  ])('the Done request %s (#3397)', async (_label, taskKey, sent) => {
    const row = makeNotif({
      key: 'care1',
      notification_type: 'care.watering',
      task_key: taskKey,
      actions: [{ action_id: 'confirm', title: 'Done' }],
    });
    useList([row]);
    const requests: URLSearchParams[] = [];
    server.use(
      http.post(`${BASE}/:key/act`, ({ request }) => {
        requests.push(new URL(request.url).searchParams);
        return HttpResponse.json({ ...row, read_at: 'now', acted_at: 'now' });
      }),
    );
    renderDrawer(<NotificationDrawer open onClose={noop} onCountChange={noop} />);

    await userEvent.setup().click(await screen.findByTestId('notification-action-done-care1'));

    await waitFor(() => expect(requests).toHaveLength(1));
    expect(requests[0].get('action_id')).toBe('confirm');
    expect(requests[0].get('task_key')).toBe(sent);
  });

  it('keeps the confirmed notification read and lowers the count (#3397)', async () => {
    const row = makeNotif({
      key: 'care1',
      notification_type: 'care.watering',
      task_key: 'task-1',
      actions: [{ action_id: 'confirm', title: 'Done' }],
    });
    useList([row, makeNotif({ key: 'other' })]);
    const answered = vi.fn();
    server.use(
      http.post(`${BASE}/:key/act`, () => {
        answered();
        return HttpResponse.json({ ...row, read_at: 'now', acted_at: 'now', acted_action_id: 'confirm' });
      }),
    );
    const onCountChange = vi.fn();
    renderDrawer(<NotificationDrawer open onClose={noop} onCountChange={onCountChange} />);

    const done = await screen.findByTestId('notification-action-done-care1');
    onCountChange.mockClear();
    await userEvent.setup().click(done);

    await waitFor(() => expect(answered).toHaveBeenCalledOnce());
    await waitFor(() => expect(screen.getByTestId('notification-card-care1')).toHaveStyle({ opacity: '0.7' }));
    expect(screen.queryByTestId('notification-action-done-care1')).toBeNull();
    expect(onCountChange.mock.calls).toEqual([[1]]);
  });

  it('counts a confirmed notification the server answers as unread, with its Done button (#769)', async () => {
    const row = makeNotif({
      key: 'care1',
      notification_type: 'care.watering',
      task_key: 'task-1',
      actions: [{ action_id: 'confirm', title: 'Done' }],
    });
    useList([row]);
    server.use(http.post(`${BASE}/:key/act`, () => HttpResponse.json({ ...row, data: { task_key: 'task-2' } })));
    const onCountChange = vi.fn();
    renderDrawer(<NotificationDrawer open onClose={noop} onCountChange={onCountChange} />);

    await userEvent.setup().click(await screen.findByTestId('notification-action-done-care1'));

    await waitFor(() => expect(onCountChange).toHaveBeenLastCalledWith(1));
    expect(await screen.findByTestId('notification-action-done-care1')).toBeInTheDocument();
  });

  it('does not trigger card navigation when Done is clicked (Issue #439 regression)', async () => {
    useList([
      makeNotif({
        key: 'care1',
        title: 'Monstera',
        notification_type: 'care.watering',
        read_at: null,
        action_url: '/pflege',
        actions: [{ action_id: 'confirm', title: 'Done', uri: '/pflege' }],
      }),
    ]);
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={onClose} onCountChange={noop} />,
    );

    const done = await screen.findByTestId('notification-action-done-care1');
    await user.click(done);

    // The Done button sits in a `CardActions` sibling of `CardActionArea`, not
    // nested inside it — clicking it must not also fire the card's own click
    // handler (which would navigate + close the drawer via the action_url).
    await waitFor(() =>
      expect(screen.queryByTestId('notification-action-done-care1')).toBeNull(),
    );
    expect(onClose).not.toHaveBeenCalled();
  });

  it('rolls back the optimistic Done state and restores the unread count on failure', async () => {
    useList([
      makeNotif({
        key: 'care1',
        title: 'Monstera',
        notification_type: 'care.watering',
        read_at: null,
        actions: [{ action_id: 'confirm', title: 'Done', uri: '/pflege' }],
      }),
    ]);
    server.use(
      http.post(`${BASE}/:key/act`, () => new HttpResponse(null, { status: 500 })),
    );
    const onCountChange = vi.fn();
    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={onCountChange} />,
    );

    const done = await screen.findByTestId('notification-action-done-care1');
    await user.click(done);

    // Optimistic drop happens immediately …
    await waitFor(() => expect(onCountChange).toHaveBeenCalledWith(0));
    // … then the failed round-trip restores both the button and the badge.
    await waitFor(() =>
      expect(screen.getByTestId('notification-action-done-care1')).toBeInTheDocument(),
    );
    await waitFor(() => expect(onCountChange).toHaveBeenLastCalledWith(1));
    expect(await screen.findByText('Bestätigung konnte nicht gespeichert werden. Bitte versuche es erneut.')).toBeInTheDocument();
  });

  it('says when a reminder is due that cannot be confirmed yet, and takes the button away', async () => {
    useList([
      makeNotif({
        key: 'care1',
        notification_type: 'care.watering',
        read_at: null,
        task_key: 'k2',
        actions: [{ action_id: 'confirm', title: 'Done', uri: '/pflege' }],
      }),
    ]);
    server.use(
      http.post(`${BASE}/:key/act`, () =>
        HttpResponse.json(
          {
            error_id: 'err_1',
            error_code: 'VALIDATION_ERROR',
            message: 'This reminder is not due yet.',
            details: [{ field: 'task_key', reason: 'x', code: 'reminder_not_due', due_date: '2027-01-05' }],
            timestamp: '2026-12-29T10:00:00Z',
            path: '/',
            method: 'POST',
          },
          { status: 422 },
        ),
      ),
    );
    const onCountChange = vi.fn();
    const user = userEvent.setup();
    renderDrawer(<NotificationDrawer open onClose={noop} onCountChange={onCountChange} />);

    await user.click(await screen.findByTestId('notification-action-done-care1'));

    expect(await screen.findByText(/erst am 05\.01\.2027/)).toBeInTheDocument();
    expect(screen.queryByText(/Bitte versuche es erneut/)).toBeNull();
    expect(screen.queryByTestId('notification-action-done-care1')).toBeNull();
    // Nothing was recorded: the notification counts as unread again.
    expect(onCountChange).toHaveBeenLastCalledWith(1);
  });

  describe('the confirm affordance is rank-bound (#1441)', () => {
    const careNotif = () =>
      makeNotif({
        key: 'care1',
        title: 'Monstera',
        notification_type: 'care.watering',
        read_at: null,
        actions: [{ action_id: 'confirm', title: 'Done', uri: '/pflege' }],
      });

    it('withholds the Done button from a viewer on a care notification', async () => {
      useList([careNotif()]);
      renderDrawer(
        <NotificationDrawer open onClose={noop} onCountChange={noop} />,
        'viewer',
      );

      // The card itself is still there — a viewer reads their own inbox.
      expect(await screen.findByTestId('notification-card-care1')).toBeInTheDocument();
      expect(screen.queryByTestId('notification-action-done-care1')).toBeNull();
    });

    it('still offers a viewer the non-confirming action of a care notification', async () => {
      useList([
        makeNotif({
          key: 'care1',
          title: 'Monstera',
          notification_type: 'care.watering',
          read_at: null,
          actions: [{ action_id: 'snooze', title: 'Später', uri: null }],
        }),
      ]);
      renderDrawer(
        <NotificationDrawer open onClose={noop} onCountChange={noop} />,
        'viewer',
      );

      // Snoozing writes no care data, so it is not rank-bound.
      expect(await screen.findByTestId('notification-action-done-care1')).toBeInTheDocument();
    });

    it('still offers a viewer the action of a non-care notification', async () => {
      useList([
        makeNotif({
          key: 'task1',
          title: 'Aufgabe',
          notification_type: 'task.due',
          read_at: null,
          actions: [{ action_id: 'confirm', title: 'Done', uri: null }],
        }),
      ]);
      renderDrawer(
        <NotificationDrawer open onClose={noop} onCountChange={noop} />,
        'viewer',
      );

      // `mark_acted` on a non-care row is per-user state, open to every member.
      expect(await screen.findByTestId('notification-action-done-task1')).toBeInTheDocument();
    });

    it('offers it to a lead, so the gate is not a blanket refusal', async () => {
      useList([careNotif()]);
      renderDrawer(
        <NotificationDrawer open onClose={noop} onCountChange={noop} />,
        'lead',
      );

      expect(await screen.findByTestId('notification-action-done-care1')).toBeInTheDocument();
    });

    it('surfaces the backend refusal when the server is the one saying no', async () => {
      // Hiding the button is comfort, not the boundary: a stale role in the store,
      // a second tab, or a direct call all reach the same 403. The rollback path
      // has to tell the user the reminder was NOT confirmed.
      useList([careNotif()]);
      server.use(
        http.post(`${BASE}/:key/act`, () => new HttpResponse(null, { status: 403 })),
      );
      const onCountChange = vi.fn();
      const user = userEvent.setup();
      renderDrawer(
        <NotificationDrawer open onClose={noop} onCountChange={onCountChange} />,
        'grower',
      );

      await user.click(await screen.findByTestId('notification-action-done-care1'));

      await waitFor(() =>
        expect(screen.getByTestId('notification-action-done-care1')).toBeInTheDocument(),
      );
      await waitFor(() => expect(onCountChange).toHaveBeenLastCalledWith(1));
      expect(
        await screen.findByText(
          'Bestätigung konnte nicht gespeichert werden. Bitte versuche es erneut.',
        ),
      ).toBeInTheDocument();
    });
  });

  it('paginates via load-more, appending the next page', async () => {
    const firstPage = Array.from({ length: 20 }, (_, i) =>
      makeNotif({ key: `p1-${i}`, title: `Seite1-${i}`, read_at: '2024-01-01T00:00:00Z' }),
    );
    const secondPage = [makeNotif({ key: 'p2-0', title: 'Seite2-0', read_at: '2024-01-01T00:00:00Z' })];
    useList([...firstPage, ...secondPage]);

    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={noop} />,
    );

    // First page fills PAGE_SIZE (20) → load-more offered.
    expect(await screen.findByText('Seite1-0')).toBeInTheDocument();
    const loadMore = await screen.findByTestId('notification-load-more');
    await user.click(loadMore);

    expect(await screen.findByText('Seite2-0')).toBeInTheDocument();
    // Remaining page is short → no further load-more.
    await waitFor(() => expect(screen.queryByTestId('notification-load-more')).toBeNull());
  });

  it('renders urgency variants and formats relative timestamps across ranges', async () => {
    const now = Date.now();
    useList([
      makeNotif({ key: 'h', title: 'Hoch', urgency: 'high', created_at: new Date(now - 5 * 60_000).toISOString() }),
      makeNotif({ key: 'l', title: 'Niedrig', urgency: 'low', created_at: new Date(now - 3 * 3_600_000).toISOString() }),
      makeNotif({ key: 'd', title: 'Tage', urgency: 'normal', created_at: new Date(now - 2 * 86_400_000).toISOString() }),
      makeNotif({ key: 'd1', title: 'Gestern', urgency: 'normal', created_at: new Date(now - 30 * 3_600_000).toISOString() }),
      makeNotif({ key: 'o', title: 'Alt', urgency: 'normal', created_at: new Date(now - 10 * 86_400_000).toISOString() }),
      makeNotif({ key: 'n', title: 'Ohne Datum', urgency: 'normal', created_at: null }),
    ]);
    renderDrawer(
      <NotificationDrawer open onClose={noop} onCountChange={noop} />,
    );

    // high shows a warning chip; low shows none.
    expect(await screen.findByText('Hoch')).toBeInTheDocument();
    expect(screen.getByText('high')).toBeInTheDocument();
    expect(screen.queryByText('low')).toBeNull();
    // "5 minutes ago" range renders the minutes-ago label.
    expect(screen.getByText(/vor 5 Min\./)).toBeInTheDocument();
    // Counts go through i18next plurals (#3025 B-10): "vor 1 Tag", not "vor 1 Tagen".
    expect(screen.getByText('vor 2 Tagen')).toBeInTheDocument();
    expect(screen.getByText('vor 1 Tag')).toBeInTheDocument();
    // Older-than-a-week falls back to a locale date; the card still renders.
    expect(screen.getByText('Alt')).toBeInTheDocument();
    expect(screen.getByText('Ohne Datum')).toBeInTheDocument();
  });

  it('closes via the header close button', async () => {
    useList([]);
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderDrawer(
      <NotificationDrawer open onClose={onClose} onCountChange={noop} />,
    );

    await user.click(await screen.findByTestId('notification-drawer-close'));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
