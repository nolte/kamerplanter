import { cleanup, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { server } from '@/test/mocks/server';
import { renderWithProviders, createTestStore } from '@/test/helpers';
import { setActiveTenantSlug } from '@/api/client';
import type { PlantTimelineEvent, TenantRole } from '@/api/types';
import deEnums from '@/i18n/locales/de/enums.json';
import dePages from '@/i18n/locales/de/pages.json';
import enPages from '@/i18n/locales/en/pages.json';
import PlantTimelineTab from '@/pages/pflanzen/timeline/PlantTimelineTab';
import { timelineParams } from '@/pages/pflanzen/timeline/timelineFilterState';
import {
  COMMON_EVENT_TYPES,
  MORE_EVENT_TYPES,
  eventSourceLink,
  groupEvents,
} from '@/pages/pflanzen/timeline/timelineEvents';

/** REQ-055 §10, F-27 — the "Verlauf" tab of a plant. */

const URL_TIMELINE = '/api/v1/t/test-tenant/plant-instances/plant-1/timeline';
const HOUR = 3_600_000;
const NOW = Date.now();
const at = (hoursAgo: number) => new Date(NOW - hoursAgo * HOUR).toISOString();

function event(key: string, overrides: Partial<PlantTimelineEvent> = {}): PlantTimelineEvent {
  return {
    key,
    event_type: 'watered',
    occurred_at: at(72),
    origin: 'user',
    actor: { kind: 'user', is_me: true, name: null },
    visibility: 'internal',
    visibility_set_by_hand: false,
    effective_visibility: 'internal',
    hidden_because: null,
    source_ref: { collection: 'watering_logs', key: 'w1' },
    title: null,
    payload: {},
    ...overrides,
  };
}

/** Serve the pages by cursor and record what was asked. */
function serve(...pages: PlantTimelineEvent[][]) {
  const asked: URLSearchParams[] = [];
  server.use(
    http.get(URL_TIMELINE, ({ request }) => {
      const params = new URL(request.url).searchParams;
      asked.push(params);
      const index = Number(params.get('cursor') ?? 0);
      return HttpResponse.json({
        items: pages[index] ?? [],
        next_cursor: index + 1 < pages.length ? String(index + 1) : null,
      });
    }),
  );
  return asked;
}

function render(role: TenantRole = 'grower', props: { readOnly?: boolean } = {}) {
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
  return renderWithProviders(<PlantTimelineTab plantInstanceKey="plant-1" {...props} />, { store });
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
  setActiveTenantSlug('test-tenant');
});
afterEach(async () => {
  cleanup();
  await i18n.changeLanguage('en');
});

describe('a row (acceptance-1)', () => {
  it('says what, when, from whom, that nobody outside sees it, and leads to its record', async () => {
    const user = userEvent.setup();
    serve([event('e1')]);
    render();
    const row = await screen.findByTestId('timeline-item-e1');
    expect(row).toHaveTextContent('Gegossen');
    expect(row).toHaveTextContent('vor 3 Tagen');
    expect(within(row).getByTestId('timeline-origin-e1')).toHaveTextContent('Du');
    expect(within(row).getByTestId('timeline-status-e1')).toHaveTextContent(
      /^Nicht gezeigt$/,
    );
    expect(within(row).getByRole('link', { name: /Zum Gießprotokoll/ })).toHaveAttribute(
      'href',
      '/giessprotokoll/w1',
    );
    await user.hover(within(row).getByTestId('timeline-time-e1'));
    expect(await screen.findByRole('tooltip')).toHaveTextContent(/^\d\d\.\d\d\.\d{4}, \d\d:\d\d$/);
  });

  it.each<[string, Partial<PlantTimelineEvent>, string]>([
    ['another member', { actor: { kind: 'user', is_me: false, name: 'Kai' } }, 'Kai'],
    ['somebody not named', { actor: { kind: 'user', is_me: false, name: null } }, 'Jemand anderes'],
    ['Kamerplanter', { origin: 'system', actor: { kind: 'system', is_me: false, name: null } }, 'Kamerplanter'],
    ['an AI', { origin: 'ai', actor: { kind: 'ai', is_me: false, name: null } }, 'KI'],
    ['an added entry', { origin: 'backfill' }, 'Nachgetragen · Du'],
    ['nobody known', { origin: 'unknown', actor: { kind: 'unknown', is_me: false, name: null } }, 'Herkunft unbekannt'],
  ])('names %s as the origin', async (_case, overrides, expected) => {
    serve([event('e1', overrides)]);
    render();
    expect((await screen.findByTestId('timeline-origin-e1')).textContent).toBe(expected);
  });

  it.each<[Partial<PlantTimelineEvent>, string]>([
    [{ event_type: 'phase_changed', payload: { to_phase_label: 'seedling', label: 'germinated' } }, 'Gekeimt'],
    [{ event_type: 'phase_changed', payload: { to_phase_label: 'bolting' } }, 'Neue Phase: Schossen'],
    [{ event_type: 'care_done', payload: { care_category: 'pest_check' } }, 'Erledigt: Schädlingskontrolle'],
    [{ event_type: 'care_done', payload: { care_category: 'mulching' } }, 'Erledigt: Mulchen'],
    [{ event_type: 'milestone', payload: { milestone_kind: 'first_root' } }, 'Erste Wurzel'],
    [{ event_type: 'new_leaf', title: 'Endlich', payload: { leaf_length_cm: 34.5 } }, 'Endlich · Blattlänge 34,5 cm'],
    [{ event_type: 'harvested', payload: { quantity: 120, unit: 'g', harvest_type: 'final' } }, '120 g · Endernte'],
  ])('reads %o as "%s"', async (overrides, expected) => {
    serve([event('e1', overrides)]);
    render();
    expect(await screen.findByTestId('timeline-item-e1')).toHaveTextContent(expected);
  });

  it('has no link where the record is gone or no page shows it', async () => {
    serve([
      event('gone', { source_ref: null }),
      event('care', { event_type: 'care_done', source_ref: { collection: 'care_confirmations', key: 'c' } }),
    ]);
    render();
    await screen.findByTestId('timeline-item-gone');
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });

  it('leads to the diary tab for a diary entry', () => {
    const link = eventSourceLink(event('d', { source_ref: { collection: 'plant_diary_entries', key: 'd' } }));
    expect(link?.to).toEqual({ hash: 'diary' });
  });
});

describe('pages and filters (acceptance-1)', () => {
  it('loads older events behind the first page and keeps the order', async () => {
    const user = userEvent.setup();
    const asked = serve(
      [event('e3', { event_type: 'photo_added', occurred_at: at(1) })],
      [event('e2', { occurred_at: at(30) }), event('e1', { event_type: 'pruned', occurred_at: at(90) })],
    );
    render();
    await user.click(await screen.findByTestId('timeline-load-more'));
    await screen.findByTestId('timeline-item-e1');
    expect(screen.getAllByTestId(/^timeline-item-/).map((row) => row.dataset.testid)).toEqual([
      'timeline-item-e3',
      'timeline-item-e2',
      'timeline-item-e1',
    ]);
    expect(asked[1].get('cursor')).toBe('1');
    expect(screen.queryByTestId('timeline-load-more')).not.toBeInTheDocument();
    expect(screen.getByTestId('timeline-end')).toHaveFocus();
    expect(screen.getByTestId('timeline-live-region')).toHaveTextContent('3 Einträge geladen');
  });

  it('keeps the list and the button when the next page fails', async () => {
    const user = userEvent.setup();
    serve([event('e1')], [event('e0')]);
    render();
    const more = await screen.findByTestId('timeline-load-more');
    server.use(http.get(URL_TIMELINE, () => HttpResponse.json({}, { status: 500 })));
    await user.click(more);
    await waitFor(() => expect(more).toHaveAttribute('aria-disabled', 'false'));
    expect(screen.getByTestId('timeline-item-e1')).toBeInTheDocument();
  });

  it('asks the server for the chosen kinds, origins and days, and can be reset', async () => {
    const user = userEvent.setup();
    const asked = serve([]);
    render();
    const last = () => asked[asked.length - 1];
    await user.click(await screen.findByTestId('timeline-filter-watered'));
    await user.click(screen.getByTestId('timeline-filter-toggle'));
    await user.click(screen.getByTestId('timeline-filter-flower'));
    await user.click(screen.getByTestId('timeline-filter-origin-ai'));
    await user.type(screen.getByLabelText('Von'), '2026-05-04');
    await user.type(screen.getByLabelText('Bis'), '2026-05-05');
    const instant = (name: string) => Date.parse(last().get(name) ?? '');
    await waitFor(() => expect(instant('to')).toBe(new Date('2026-05-05T23:59:59.999').getTime()));
    expect(last().getAll('event_types')).toEqual(['watered', 'flower']);
    expect(last().getAll('origins')).toEqual(['ai']);
    expect(instant('from')).toBe(new Date('2026-05-04T00:00:00').getTime());
    expect(screen.getByTestId('timeline-filter-watered')).toHaveAttribute('aria-pressed', 'true');
    expect(await screen.findByText('Nichts gefunden')).toBeInTheDocument();

    await user.click(screen.getByTestId('timeline-filter-reset'));
    await waitFor(() => expect(last().toString()).toBe(''));
  });

  it('says so and asks nothing when the days are the wrong way round', async () => {
    const user = userEvent.setup();
    const asked = serve([]);
    render();
    await user.click(await screen.findByTestId('timeline-filter-toggle'));
    await user.type(screen.getByLabelText('Von'), '2026-05-05');
    await waitFor(() => expect(asked[asked.length - 1]?.get('from')).not.toBeNull());
    const before = asked.length;
    await user.type(screen.getByLabelText('Bis'), '2026-05-04');
    expect(await screen.findByText('Das Enddatum liegt vor dem Startdatum.')).toBeInTheDocument();
    expect(asked).toHaveLength(before);
  });

  it('loads no older events for days the wrong way round', async () => {
    const user = userEvent.setup();
    const asked = serve([event('e1')], [event('e0')]);
    render();
    await user.click(await screen.findByTestId('timeline-filter-toggle'));
    await user.type(screen.getByLabelText('Von'), '2026-05-05');
    await waitFor(() => expect(asked[asked.length - 1]?.get('from')).not.toBeNull());
    await user.type(screen.getByLabelText('Bis'), '2026-05-04');
    const before = asked.length;
    const more = await screen.findByTestId('timeline-load-more');
    expect(more).toHaveAttribute('aria-disabled', 'true');
    await user.click(more);
    expect(asked).toHaveLength(before);
  });

  it('shows that older events are being loaded', async () => {
    const user = userEvent.setup();
    serve([event('e1')], [event('e0')]);
    render();
    const more = await screen.findByTestId('timeline-load-more');
    let answer = () => {};
    const held = new Promise<void>((resolve) => (answer = resolve));
    server.use(
      http.get(URL_TIMELINE, async () => {
        await held;
        return HttpResponse.json({ items: [event('e0')], next_cursor: null });
      }),
    );
    await user.click(more);
    expect(more).toHaveTextContent('Wird geladen...');
    expect(within(more).getByRole('progressbar', { hidden: true })).toBeInTheDocument();
    expect(more).toHaveFocus();
    answer();
    expect(await screen.findByTestId('timeline-item-e0')).toBeInTheDocument();
  });

  describe('west of UTC', () => {
    const zone = process.env.TZ;
    beforeEach(() => {
      process.env.TZ = 'America/New_York';
    });
    afterEach(() => {
      if (zone === undefined) delete process.env.TZ;
      else process.env.TZ = zone;
    });

    it('sends the offset with the day, so the server knows which day is meant', () => {
      expect(new Date('2026-05-04T12:00:00Z').getTimezoneOffset()).toBe(240);
      expect(timelineParams({ types: [], origins: [], from: '2026-05-04', to: '2026-05-04' })).toMatchObject({
        from: '2026-05-04T00:00:00.000-04:00',
        to: '2026-05-04T23:59:59.999-04:00',
      });
    });
  });

  it('offers every kind of event as a filter', () => {
    expect([...COMMON_EVENT_TYPES, ...MORE_EVENT_TYPES].sort()).toEqual(
      Object.keys(deEnums.enums.plantEventType).sort(),
    );
  });
});

describe('the symbol of the kind', () => {
  it('stands once on every card, a single one and a group alike', async () => {
    serve([event('w1', { occurred_at: at(1) }), event('w2', { occurred_at: at(2) }), event('p', { event_type: 'pruned', occurred_at: at(3) })]);
    render();
    expect(within(await screen.findByTestId('timeline-group-w1')).getAllByTestId('timeline-type-icon-watered')).toHaveLength(1);
    expect(within(screen.getByTestId('timeline-card-p')).getAllByTestId('timeline-type-icon-pruned')).toHaveLength(1);
  });
});

describe('one card for a day (acceptance-3)', () => {
  const summary = (events: PlantTimelineEvent[]) =>
    groupEvents(events).map((group) => group.events.map((each) => each.key));

  it('takes events of one kind within 24 hours, also with something in between', () => {
    const events = [
      event('w3', { occurred_at: at(1) }),
      event('p', { event_type: 'photo_added', occurred_at: at(2) }),
      event('w2', { occurred_at: at(20) }),
      event('w1', { occurred_at: at(25) }),
    ];
    expect(summary(events)).toEqual([['w3', 'w2'], ['p'], ['w1']]);
  });

  it('keeps every event on the card, the rest behind a button', async () => {
    const user = userEvent.setup();
    serve([1, 2, 3, 4, 5].map((n) => event(`e${n}`, { occurred_at: at(n) })));
    render();
    const card = await screen.findByTestId('timeline-group-e1');
    expect(card).toHaveTextContent('5 × Gegossen');
    expect(within(card).getAllByTestId(/^timeline-item-/)).toHaveLength(3);
    const toggle = within(card).getByRole('button', { name: '2 weitere zeigen' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await user.click(toggle);
    expect(within(card).getAllByTestId(/^timeline-item-/)).toHaveLength(5);
  });
});

describe('gaps are not silence (PS-EVT-008)', () => {
  it('does not claim that nothing happened when the list is empty', async () => {
    serve([]);
    render();
    expect(await screen.findByText(/Das heißt nicht, dass nichts passiert ist/)).toBeInTheDocument();
  });

  it('says that older entries may be missing until the list reaches the planting', async () => {
    serve([event('e1')]);
    const { unmount } = render();
    expect(await screen.findByTestId('timeline-end')).toHaveTextContent('Älteres kann hier fehlen');
    unmount();
    serve([event('e1'), event('p', { event_type: 'planted', occurred_at: at(200) })]);
    render();
    expect(await screen.findByTestId('timeline-end')).toHaveTextContent('Mehr ist seit dem Pflanzen nicht festgehalten.');
  });

  it('shows an error with a retry, not an empty history', async () => {
    const user = userEvent.setup();
    server.use(http.get(URL_TIMELINE, () => HttpResponse.json({}, { status: 500 })));
    render();
    const retry = await screen.findByRole('button', { name: /erneut|wiederholen/i });
    expect(screen.queryByText('Hier steht noch nichts')).not.toBeInTheDocument();
    serve([event('e1')]);
    await user.click(retry);
    expect(await screen.findByTestId('timeline-item-e1')).toBeInTheDocument();
  });
});

describe('the one writing action (acceptance-2)', () => {
  it('writes a milestone to the diary and shows the event made of it', async () => {
    const user = userEvent.setup();
    const sent: Record<string, unknown>[] = [];
    serve([]);
    server.use(
      http.get('/api/v1/t/test-tenant/plant-instances/plant-1/environment', () =>
        HttpResponse.json(null, { status: 404 }),
      ),
      http.post('/api/v1/t/test-tenant/plant-instances/plant-1/diary', async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>);
        serve([event('new', { event_type: 'milestone' })]);
        return HttpResponse.json({ key: 'd1' }, { status: 201 });
      }),
    );
    render();
    await user.click(await screen.findByTestId('timeline-record-milestone'));
    const dialog = await screen.findByRole('dialog', { name: 'Meilenstein festhalten' });
    expect(within(dialog).queryByRole('combobox', { name: 'Art des Eintrags' })).not.toBeInTheDocument();
    expect(within(dialog).getByRole('combobox', { name: 'Art des Meilensteins' })).toBeInTheDocument();
    await user.type(within(dialog).getByRole('textbox', { name: /Beschreibung/ }), 'Endlich.');
    await user.click(within(dialog).getByRole('button', { name: /Speichern|Erstellen|Anlegen/ }));
    expect(await screen.findByTestId('timeline-item-new')).toBeInTheDocument();
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ entry_type: 'milestone', text: 'Endlich.' });
  });

  it.each<[TenantRole, boolean]>([
    ['viewer', false],
    ['grower', true],
  ])('is not offered to a %s of a plant that is gone (%s)', async (role, readOnly) => {
    serve([event('e1')]);
    render(role, { readOnly });
    expect(await screen.findByTestId('timeline-item-e1')).toBeInTheDocument();
    expect(screen.queryByTestId('timeline-record-milestone')).not.toBeInTheDocument();
  });
});

describe('words (acceptance-5)', () => {
  it('is called "Verlauf" and never "Timeline"', () => {
    expect(dePages.pages.plantTimeline.tabTitle).toBe('Verlauf');
    for (const texts of [dePages.pages.plantTimeline, enPages.pages.plantTimeline, deEnums.enums.plantEventType]) {
      expect(JSON.stringify(Object.values(texts))).not.toMatch(/timeline|mitglied|nutzer|identität/i);
    }
  });
});
