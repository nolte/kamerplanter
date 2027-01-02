import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { PlantIdentity, PlantTimelineEvent, TenantRole } from '@/api/types';
import PlantTimelineTab from '@/pages/pflanzen/timeline/PlantTimelineTab';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { identity, MISSING, NO_ANSWER, refusal, storeAs } from './plantProfile/profileServer';

/** REQ-055 PS-EVT-005, PS-PRI-001, PS-SOC-004a (F-44) — who may see one event, chosen in the timeline. */

const PLANT = '/api/v1/t/test-tenant/plant-instances/plant-1';
const ONE = `${PLANT}/timeline/events/:key`;
const SHARED = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });

function event(overrides: Partial<PlantTimelineEvent> = {}): PlantTimelineEvent {
  return {
    key: 'e1',
    event_type: 'watered',
    occurred_at: '2026-12-24T08:00:00Z',
    origin: 'user',
    actor: { kind: 'user', is_me: true, name: null },
    visibility: 'internal',
    visibility_set_by_hand: false,
    effective_visibility: 'internal',
    hidden_because: null,
    source_ref: null,
    title: null,
    payload: {},
    ...overrides,
  };
}

interface World {
  stored: PlantTimelineEvent;
  withheld: string[];
  refusals: Response[];
  sent: { visibility: string | null; confirm_hints: unknown[] }[];
}

function serve(
  stored: PlantTimelineEvent,
  profile: PlantIdentity | null = SHARED,
  initial: Partial<World> = {},
): World {
  const world: World = { stored, withheld: [], refusals: [], sent: [], ...initial };
  const isSeen = profile?.effective_visibility !== 'internal';
  const answer = () => HttpResponse.json({ ...world.stored, withheld_texts: world.withheld });
  server.use(
    http.get(`${PLANT}/identity`, () => (profile ? HttpResponse.json(profile) : MISSING())),
    http.get(`${PLANT}/timeline`, () =>
      HttpResponse.json({ items: [world.stored], next_cursor: null }),
    ),
    http.get(ONE, answer),
    http.patch(ONE, async ({ request }) => {
      const body = (await request.json()) as World['sent'][number];
      world.sent.push(body);
      const refused = world.refusals.shift();
      if (refused) return refused;
      const isPublic = body.visibility === 'public';
      world.stored = {
        ...world.stored,
        visibility: isPublic ? 'public' : 'internal',
        visibility_set_by_hand: body.visibility !== null,
        effective_visibility: isPublic && isSeen ? 'public' : 'internal',
        hidden_because: isPublic && !isSeen ? 'profile' : null,
      };
      return answer();
    }),
  );
  return world;
}

async function open(role: TenantRole = 'grower', props: { readOnly?: boolean } = {}) {
  const user = userEvent.setup();
  renderWithProviders(<PlantTimelineTab plantInstanceKey="plant-1" {...props} />, {
    store: storeAs(role),
  });
  await screen.findByTestId('timeline-item-e1');
  return user;
}
type User = Awaited<ReturnType<typeof open>>;

const status = () => screen.getByTestId('timeline-status-e1');
const button = () =>
  waitFor(() => {
    expect(status().tagName).toBe('BUTTON');
    return status();
  });
async function choose(user: User, choice: 'rule' | 'public' | 'internal') {
  await user.click(await button());
  await user.click(
    within(await screen.findByTestId(`event-visibility-${choice}`)).getByRole('radio'),
  );
  await user.click(screen.getByTestId('event-visibility-save'));
}

const SHOWN = event({
  visibility: 'public',
  visibility_set_by_hand: true,
  effective_visibility: 'public',
});
const heading = () => screen.getByRole('heading', { name: 'Was mit dieser Pflanze passiert ist' });
/** Closes the choice, and says yes when it asks whether to leave something unsaved. */
async function close(user: User) {
  const dialog = screen.getByTestId('event-visibility-dialog');
  await user.click(within(dialog).getByRole('button', { name: 'Abbrechen' }));
  const leave = screen.queryByTestId('confirm-dialog-confirm');
  if (leave) await user.click(leave);
  await waitFor(() => expect(screen.queryByTestId('event-visibility-dialog')).toBeNull());
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

describe('what a row says', () => {
  it.each<[string, Partial<PlantTimelineEvent>, string, string]>([
    ['the rule keeps it', {}, 'Nicht gezeigt', 'Nach den Regeln.'],
    [
      'the rule shows it',
      { visibility: 'public', effective_visibility: 'public' },
      'Auf dem Profil',
      'Nach den Regeln.',
    ],
    ['somebody keeps it', { visibility_set_by_hand: true }, 'Nicht gezeigt', 'Einzeln gewählt.'],
    [
      'only the garden sees the profile',
      { visibility: 'public', visibility_set_by_hand: true, hidden_because: 'profile' },
      'Nicht gezeigt',
      'Freigegeben, aber zurzeit sieht nur dein Garten das Profil. Einzeln gewählt.',
    ],
    [
      'it was recorded while the profile rested',
      { hidden_because: 'waiting' },
      'Nicht gezeigt',
      'Wartet auf eine Freigabe: Der Eintrag oder etwas darin kam dazu, während das Profil pausiert, gesperrt oder ein Archiv war. Nach den Regeln.',
    ],
    [
      'the day says too much',
      {
        event_type: 'planted',
        visibility: 'public',
        visibility_set_by_hand: true,
        hidden_because: 'date',
      },
      'Nicht gezeigt',
      'Freigegeben, aber der Tag würde verraten, was das Profil nicht zeigt: seit wann die Pflanze da ist oder wie lange sie gelebt hat. Einzeln gewählt.',
    ],
  ])('goes by what applies: %s', async (_case, overrides, shown, why) => {
    serve(event(overrides));
    await open();
    expect(await button()).toHaveTextContent(new RegExp(`^${shown}$`));
    expect(screen.getByTestId('timeline-why-e1').textContent).toBe(why);
  });

  it('leaves a viewer the words without a control', async () => {
    serve(event({ visibility: 'public', visibility_set_by_hand: true, hidden_because: 'profile' }));
    await open('viewer');
    expect(status().tagName).toBe('SPAN');
    expect(screen.getByTestId('timeline-why-e1')).toHaveTextContent('Freigegeben');
    expect(screen.queryByTestId('timeline-profile-pointer')).toBeNull();
  });

  it('points to the profile while there is none, and offers no choice', async () => {
    serve(event(), null);
    await open();
    const pointer = await screen.findByTestId('timeline-profile-pointer');
    expect(within(pointer).getByRole('link', { name: 'Zum Profil' })).toHaveAttribute(
      'href',
      expect.stringContaining('#identity'),
    );
    expect(status().tagName).toBe('SPAN');
  });

  it('does not call a profile that could not be read missing', async () => {
    serve(event());
    let isDown = true;
    server.use(http.get(`${PLANT}/identity`, () => (isDown ? NO_ANSWER() : undefined)));
    const user = await open();
    const alert = await screen.findByTestId('timeline-profile-failed');
    expect(screen.queryByTestId('timeline-profile-pointer')).toBeNull();
    isDown = false;
    await user.click(within(alert).getByRole('button'));
    await button();
  });
});

describe('choosing for one event', () => {
  it('shows it on the profile, says so, and gives the focus back', async () => {
    const world = serve(event());
    const user = await open();
    await user.click(await button());
    const dialog = await screen.findByRole('dialog', { name: 'Wer darf das sehen?' });
    expect(within(dialog).getAllByRole('radio')).toHaveLength(3);
    expect(dialog).not.toHaveTextContent('Mastodon');
    expect(within(screen.getByTestId('event-visibility-rule')).getByRole('radio')).toBeChecked();
    await user.click(within(screen.getByTestId('event-visibility-public')).getByRole('radio'));
    await user.click(screen.getByTestId('event-visibility-save'));
    expect(await screen.findByText('Der Eintrag steht auf dem Profil.')).toBeInTheDocument();
    expect(world.sent).toEqual([{ visibility: 'public', confirm_hints: [] }]);
    expect(status()).toHaveTextContent('Auf dem Profil');
    await waitFor(() => expect(status()).toHaveFocus());
  });

  it('starts from what is stored now, not from what the list said a while ago', async () => {
    const world = serve(event());
    const user = await open();
    await button();
    world.stored = SHOWN;
    await user.click(status());
    const isChosen = (choice: string) =>
      within(screen.getByTestId(`event-visibility-${choice}`)).getByRole('radio');
    await screen.findByTestId('event-visibility-dialog');
    await waitFor(() => expect(isChosen('public')).toBeChecked());
    await close(user);
    expect(status()).toHaveTextContent('Auf dem Profil');
  });

  it('keeps what somebody chose before the stored level was there', async () => {
    const world = serve(event());
    let answer: () => void = () => undefined;
    const waiting = new Promise<void>((resolve) => (answer = resolve));
    server.use(
      http.get(ONE, async () => {
        await waiting;
        return HttpResponse.json({ ...SHOWN, withheld_texts: ['title'] });
      }),
    );
    const user = await open();
    await user.click(await button());
    const internal = within(await screen.findByTestId('event-visibility-internal'));
    await user.click(internal.getByRole('radio'));
    answer();
    await waitFor(() => expect(status()).toHaveTextContent('Auf dem Profil'));
    expect(internal.getByRole('radio')).toBeChecked();
    await user.click(screen.getByTestId('event-visibility-save'));
    await waitFor(() => expect(world.sent.map((sent) => sent.visibility)).toEqual(['internal']));
  });

  it('goes back to the rule', async () => {
    const world = serve(
      event({
        visibility: 'public',
        visibility_set_by_hand: true,
        effective_visibility: 'public',
      }),
    );
    const user = await open();
    await choose(user, 'rule');
    await waitFor(() => expect(world.sent.map((body) => body.visibility)).toEqual([null]));
    await waitFor(() =>
      expect(screen.getByTestId('timeline-why-e1')).toHaveTextContent('Nach den Regeln.'),
    );
  });

  it('says that nobody outside sees it yet when the profile is not shared', async () => {
    serve(event(), identity());
    const user = await open();
    await user.click(await button());
    expect(await screen.findByTestId('event-visibility-dialog')).toHaveTextContent(
      'Der Eintrag erscheint mit Tag und Fotos, sobald andere es sehen dürfen.',
    );
    await user.click(within(screen.getByTestId('event-visibility-public')).getByRole('radio'));
    await user.click(screen.getByTestId('event-visibility-save'));
    await waitFor(() =>
      expect(screen.getByTestId('timeline-why-e1')).toHaveTextContent(
        'Freigegeben, aber zurzeit sieht nur dein Garten das Profil.',
      ),
    );
    expect(screen.queryByText('Der Eintrag steht auf dem Profil.')).toBeNull();
  });

  it('says that no rule shows an entry that was added later', async () => {
    serve(event({ origin: 'backfill' }));
    const user = await open();
    await user.click(await button());
    expect(await screen.findByTestId('event-visibility-dialog')).toHaveTextContent(
      'Die Regeln im Tab „Profil“ zeigen ihn nie von selbst.',
    );
  });

  it('does not promise that the rules show what waits, and lets somebody release it', async () => {
    const world = serve(event({ hidden_because: 'waiting' }));
    const user = await open();
    await user.click(await button());
    const dialog = await screen.findByTestId('event-visibility-dialog');
    expect(dialog).toHaveTextContent(
      'Nach den Regeln wartet er weiter und erscheint nicht von selbst.',
    );
    expect(dialog).not.toHaveTextContent('Was Mona von selbst erzählt');
    await user.click(within(screen.getByTestId('event-visibility-public')).getByRole('radio'));
    await user.click(screen.getByTestId('event-visibility-save'));
    await waitFor(() => expect(status()).toHaveTextContent('Auf dem Profil'));
    expect(world.sent.map((sent) => sent.visibility)).toEqual(['public']);
  });

  it('says that an entry waits again when it goes back to the rules', async () => {
    serve(SHOWN);
    server.use(
      http.patch(ONE, () =>
        HttpResponse.json({ ...event({ hidden_because: 'waiting' }), withheld_texts: [] }),
      ),
    );
    const user = await open();
    await choose(user, 'rule');
    await waitFor(() =>
      expect(screen.getByTestId('timeline-why-e1')).toHaveTextContent('Wartet auf eine Freigabe'),
    );
    await waitFor(() => expect(screen.queryByTestId('event-visibility-dialog')).toBeNull());
  });

  it('works for a plant that left the garden', async () => {
    serve(event());
    await open('grower', { readOnly: true });
    await button();
  });

  it('asks about texts as the profile does, and sends the answer', async () => {
    const hint = { field: 'title', hint: 'person_name', digest: 'd1' };
    const world = serve(event(), SHARED, {
      refusals: [refusal(409, 'identity.text_hints', [hint])],
    });
    const user = await open();
    await choose(user, 'public');
    const question = await screen.findByTestId('identity-hints-dialog');
    expect(question).toHaveTextContent('Titel: Darin könnte der Name einer Person');
    await user.click(screen.getByTestId('identity-hints-keep'));
    await waitFor(() => expect(world.sent[1]?.confirm_hints).toEqual([hint]));
  });

  it('saves nothing when somebody would rather change the text', async () => {
    const world = serve(event(), SHARED, {
      refusals: [
        refusal(409, 'identity.text_hints', [{ field: 'caption', hint: 'address', digest: 'd' }]),
      ],
    });
    const user = await open();
    await choose(user, 'public');
    await user.click(await screen.findByTestId('identity-hints-change'));
    expect(await screen.findByTestId('event-visibility-problem')).toHaveTextContent(
      'Es ist nichts gespeichert.',
    );
    expect(world.sent).toHaveLength(1);
  });

  it('names the texts that are missing on the profile', async () => {
    serve(
      event({ visibility: 'public', effective_visibility: 'public', visibility_set_by_hand: true }),
      SHARED,
      { withheld: ['title', 'pest_name'] },
    );
    const user = await open();
    await user.click(await button());
    expect(await screen.findByTestId('event-visibility-withheld')).toHaveTextContent(
      'Auf dem Profil fehlt: Titel, Name des Schädlings.',
    );
  });

  it('does not say that only a text is missing when nobody else sees the entry', async () => {
    serve(event());
    // Only the single event knows that it waits, so this sentence shows that it was read.
    server.use(
      http.get(ONE, () =>
        HttpResponse.json({ ...event({ hidden_because: 'waiting' }), withheld_texts: ['title'] }),
      ),
    );
    const user = await open();
    await user.click(await button());
    expect(await screen.findByText(/Nach den Regeln wartet er weiter/)).toBeInTheDocument();
    expect(screen.queryByTestId('event-visibility-withheld')).toBeNull();
  });

  it('is locked without a connection', async () => {
    const world = serve(event());
    const user = await open();
    await user.click(await button());
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    const save = screen.getByTestId('event-visibility-save');
    await waitFor(() => expect(save).toHaveAttribute('aria-disabled', 'true'));
    await user.click(save);
    expect(world.sent).toEqual([]);
  });
});

describe('a choice that fails', () => {
  it('is looked up when nobody answered: it was saved', async () => {
    const world = serve(event());
    server.use(
      http.patch(ONE, () => {
        world.stored = {
          ...world.stored,
          visibility: 'public',
          visibility_set_by_hand: true,
          effective_visibility: 'public',
        };
        return NO_ANSWER();
      }),
    );
    const user = await open();
    await choose(user, 'public');
    expect(await screen.findByText('Der Eintrag steht auf dem Profil.')).toBeInTheDocument();
    expect(status()).toHaveTextContent('Auf dem Profil');
  });

  it('shows what is stored when it was not saved', async () => {
    serve(event());
    server.use(http.patch(ONE, NO_ANSWER));
    const user = await open();
    await choose(user, 'public');
    expect(await screen.findByTestId('event-visibility-problem')).toHaveTextContent(
      'Gespeichert ist, was hier gewählt ist.',
    );
    expect(within(screen.getByTestId('event-visibility-rule')).getByRole('radio')).toBeChecked();
  });

  it('claims nothing when it cannot look either', async () => {
    const world = serve(event());
    server.use(http.patch(ONE, NO_ANSWER), http.get(ONE, NO_ANSWER));
    const user = await open();
    await choose(user, 'public');
    expect(await screen.findByTestId('event-visibility-problem')).toHaveTextContent(
      'Wir wissen nicht, ob das gespeichert wurde.',
    );
    // It was stored after all: closing must not leave "Nicht gezeigt" on a row others can see.
    world.stored = SHOWN;
    await close(user);
    await waitFor(() => expect(status()).toHaveTextContent('Auf dem Profil'));
    await waitFor(() => expect(heading()).toHaveFocus());
  });

  it('reads the list again after closing when the change may still arrive', async () => {
    const world = serve(event());
    server.use(http.patch(ONE, NO_ANSWER));
    const user = await open();
    await choose(user, 'public');
    await screen.findByText(/Gespeichert ist, was hier gewählt ist/);
    world.stored = SHOWN;
    await close(user);
    await waitFor(() => expect(status()).toHaveTextContent('Auf dem Profil'));
  });

  it('asks nothing about texts when the profile changed meanwhile, reads again, and can be tried again', async () => {
    const world = serve(event(), SHARED, { refusals: [refusal(409, 'WRITE_CONFLICT')] });
    const user = await open();
    let reads = 0;
    server.events.on('request:start', ({ request }) => {
      if (request.method === 'GET' && request.url.endsWith('/identity')) reads += 1;
    });
    await choose(user, 'public');
    expect(
      await screen.findByText(
        /^Es ist nichts gespeichert, weil sich am Profil oder am Eintrag gerade etwas geändert hat/,
      ),
    ).toBeInTheDocument();
    expect(screen.queryByTestId('identity-hints-dialog')).toBeNull();
    await waitFor(() => expect(screen.queryByTestId('event-visibility-dialog')).toBeNull());
    await waitFor(() => expect(reads).toBe(1));
    server.events.removeAllListeners();
    await waitFor(() => expect(heading()).toHaveFocus());
    await choose(user, 'public');
    await waitFor(() => expect(status()).toHaveTextContent('Auf dem Profil'));
    expect(world.sent).toHaveLength(2);
  });

  it('points to the profile when it was deleted meanwhile', async () => {
    serve(event(), SHARED, { refusals: [refusal(409, 'WRITE_CONFLICT')] });
    const user = await open();
    server.use(http.get(`${PLANT}/identity`, () => refusal(404, 'identity.not_found')));
    await choose(user, 'public');
    expect(await screen.findByTestId('timeline-profile-pointer')).toBeInTheDocument();
  });

  it('reads the list again when the event is gone', async () => {
    serve(event(), SHARED, { refusals: [refusal(404, 'event.not_found')] });
    const user = await open();
    server.use(
      http.get(`${PLANT}/timeline`, () => HttpResponse.json({ items: [], next_cursor: null })),
    );
    await choose(user, 'public');
    expect(
      await screen.findByText('Den Eintrag oder das Profil gibt es nicht mehr.'),
    ).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId('timeline-item-e1')).toBeNull());
    await waitFor(() => expect(heading()).toHaveFocus());
  });
});
