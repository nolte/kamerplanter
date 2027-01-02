import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { EventMode, PlantEventType, TenantRole } from '@/api/types';
import PlantIdentityTab from '@/pages/pflanzen/profile/PlantIdentityTab';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import {
  identity,
  NO_ANSWER,
  policy,
  publicEvent,
  refusal,
  serveProfile,
  storeAs,
} from './profileServer';

/** REQ-055 §25.4 PS-UX-005, §12.2 PS-SOC-004a (F-44) — „Was soll {Name} erzählen?“ and the events of the preview. */

const BASE = '/api/v1/t/test-tenant/plant-instances/plant-1/identity';
const SHARED = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
});

async function open(role: TenantRole = 'grower') {
  const user = userEvent.setup();
  renderWithProviders(<PlantIdentityTab plantInstanceKey="plant-1" />, { store: storeAs(role) });
  await screen.findByTestId('policy-own-actions');
  return user;
}
type User = Awaited<ReturnType<typeof open>>;

const modeIn = (row: string, mode: EventMode) =>
  within(screen.getByTestId(row)).getByTestId(`policy-mode-${mode}`);
const chosen = (row: string) =>
  within(screen.getByTestId(row))
    .getAllByRole('button', { pressed: true })
    .map((button) => button.textContent);
const openKinds = async (user: User) => {
  await user.click(screen.getByTestId('policy-more'));
  await screen.findByTestId('policy-every-kind');
};
const kinds = () =>
  [...screen.getByTestId('policy-every-kind').querySelectorAll('[data-testid^="policy-row-"]')].map(
    (row) => row.getAttribute('data-testid')!.replace('policy-row-', ''),
  );

describe('the three questions', () => {
  it('read the default rules as one answer each, and say what the answers mean without an account', async () => {
    serveProfile({ stored: SHARED });
    await open();
    const section = screen.getByRole('region', { name: 'Was soll Mona erzählen?' });
    expect(chosen('policy-simple-highlights')).toEqual(['Erst fragen']);
    expect(chosen('policy-simple-watering')).toEqual(['Nicht erzählen']);
    expect(chosen('policy-simple-other')).toEqual(['Nicht erzählen']);
    expect(section).toHaveTextContent(
      'Erst fragen: Es erscheint erst, wenn du den Eintrag im Verlauf freigibst.',
    );
    expect(section).not.toHaveTextContent('Einmal pro Woche');
  });

  it('change every kind behind them and nothing else, and send the whole policy', async () => {
    const world = serveProfile({ stored: SHARED });
    const user = await open();
    await user.click(modeIn('policy-simple-highlights', 'auto'));
    await waitFor(() => expect(world.calls).toHaveLength(1));
    const sent = world.calls[0].body as { rules: Record<PlantEventType, { mode: EventMode }> };
    expect(world.calls[0]).toMatchObject({ method: 'PUT', part: 'policy' });
    expect(Object.keys(sent.rules)).toHaveLength(23);
    expect(sent).toMatchObject({ show_own_actions_immediately: true, base_revision: 3 });
    const told = Object.entries(sent.rules).filter(([, rule]) => rule.mode === 'auto');
    expect(told.map(([type]) => type).sort()).toEqual(
      Object.entries(policy().defaults)
        .filter(([, mode]) => mode === 'review')
        .map(([type]) => type)
        .sort(),
    );
    expect(sent.rules.watered.mode).toBe('none');
    await waitFor(() =>
      expect(screen.getByTestId('policy-saving')).toHaveTextContent('Gespeichert.'),
    );
    expect(chosen('policy-simple-highlights')).toEqual(['Gleich erzählen']);
  });

  it('show no answer where the kinds differ, and say so', async () => {
    serveProfile({ stored: SHARED, policy: policy({ flower: 'auto' }) });
    await open();
    const row = screen.getByTestId('policy-simple-highlights');
    expect(within(row).queryAllByRole('button', { pressed: true })).toEqual([]);
    expect(row).toHaveTextContent('Hier ist Verschiedenes eingestellt.');
  });

  it('keep two quick changes', async () => {
    const world = serveProfile({ stored: SHARED });
    const user = await open();
    await user.click(modeIn('policy-simple-watering', 'auto'));
    await user.click(modeIn('policy-simple-other', 'review'));
    await waitFor(() =>
      expect(screen.getByTestId('policy-saving')).toHaveTextContent('Gespeichert.'),
    );
    expect(world.policy.rules.watered.mode).toBe('auto');
    expect(world.policy.rules.fertilized.mode).toBe('review');
  });
});

describe('own photos and milestones at once', () => {
  it('is the first switch, explains itself, and is repeated where a rule says otherwise', async () => {
    const world = serveProfile({ stored: SHARED });
    const user = await open();
    const control = within(screen.getByTestId('policy-own-actions')).getByRole('switch');
    expect(control).toBeChecked();
    expect(control).toHaveAccessibleDescription(
      /steht es meist sofort auf dem geteilten Profil, auch wenn unten „Nicht erzählen“ gewählt ist/,
    );
    const first = screen.getByTestId('policy').querySelector('[data-testid^="policy-"]');
    expect(first).toHaveAttribute('data-testid', 'policy-own-actions');
    await openKinds(user);
    for (const type of ['photo_added', 'new_leaf', 'flower', 'recovered', 'milestone'])
      expect(
        within(screen.getByTestId(`policy-row-${type}`)).getByTestId('policy-own-note'),
      ).toHaveTextContent('Neue eigene erscheinen meist trotzdem sofort.');
    expect(screen.getByTestId('policy-row-journal_entry')).toHaveTextContent(
      'Neue eigene Einträge der Art „Foto“ erscheinen meist trotzdem sofort.',
    );
    expect(
      within(screen.getByTestId('policy-row-watered')).queryByTestId('policy-own-note'),
    ).toBeNull();

    await user.click(control);
    await waitFor(() => expect(world.policy.show_own_actions_immediately).toBe(false));
    expect(screen.queryByTestId('policy-own-note')).toBeNull();
    expect(control).toHaveAccessibleDescription(/gilt, was unten gewählt ist/);
  });

  it.each([
    [true, 'Neue Fotos und Meilensteine stehen meist sofort auf einem geteilten Profil'],
    [false, null],
  ])('is said where a shared level is chosen (on: %s)', async (isOn, text) => {
    serveProfile({
      stored: SHARED,
      policy: policy({}, { show_own_actions_immediately: isOn }),
    });
    const user = await open();
    await user.click(screen.getByTestId('identity-change-level'));
    const dialog = await screen.findByTestId('identity-level-dialog');
    const note = within(dialog).queryByTestId('identity-own-actions');
    if (text) expect(note).toHaveTextContent(text);
    else expect(note).toBeNull();
  });

  it('is not claimed to be off when the rules could not be read', async () => {
    serveProfile({ stored: SHARED });
    server.use(http.get(`${BASE}/policy`, NO_ANSWER));
    const user = userEvent.setup();
    renderWithProviders(<PlantIdentityTab plantInstanceKey="plant-1" />, {
      store: storeAs('grower'),
    });
    expect(await screen.findByTestId('policy-notice')).toHaveTextContent(
      'Was Mona erzählt, konnte nicht geladen werden.',
    );
    expect(screen.queryByTestId('policy-own-actions')).toBeNull();
    await user.click(screen.getByTestId('identity-change-level'));
    expect(await screen.findByTestId('identity-own-actions')).toHaveTextContent(
      'können sofort auf einem geteilten Profil stehen',
    );
  });
});

describe('every kind of event', () => {
  it('leaves out the rare ones a beginner does not have, and never one that has a rule of its own', async () => {
    serveProfile({
      stored: SHARED,
      policy: policy({ moved: 'auto' }),
      rareTypes: ['harvested'],
    });
    const user = await open();
    await openKinds(user);
    await waitFor(() => expect(kinds()).toContain('harvested'));
    expect(kinds()).toContain('moved');
    expect(kinds()).toContain('repotted');
    expect(kinds()).not.toContain('pest_detected');
    expect(screen.getByTestId('policy-every-kind')).toHaveTextContent('Seltene Arten wie Ernte');
  });

  it('finds a harvest behind more care entries than one page has', async () => {
    serveProfile({
      stored: SHARED,
      rareTypes: [...Array<PlantEventType>(60).fill('care_done'), 'harvested'],
    });
    const user = await open();
    await openKinds(user);
    await waitFor(() => expect(kinds()).toContain('harvested'));
    expect(kinds()).toContain('care_done');
    expect(kinds()).not.toContain('pest_detected');
  });

  it('shows all of them when it cannot find out which ones there are', async () => {
    serveProfile({ stored: SHARED });
    server.use(http.get('/api/v1/t/test-tenant/plant-instances/plant-1/timeline', NO_ANSWER));
    const user = await open();
    await openKinds(user);
    await waitFor(() => expect(kinds()).toHaveLength(23));
  });

  it('offers only the details the server lets out, and sends the change', async () => {
    const world = serveProfile({ stored: SHARED });
    const user = await open();
    await openKinds(user);
    const row = within(screen.getByTestId('policy-row-new_leaf'));
    await user.click(row.getByTestId('policy-details'));
    expect(
      row.getAllByRole('checkbox').map((box) => box.parentElement?.parentElement?.textContent),
    ).toEqual(['Bildtext', 'Blattlänge', 'Titel aus dem Tagebuch']);
    await user.click(row.getByRole('checkbox', { name: 'Blattlänge' }));
    await waitFor(() => expect(world.policy.rules.new_leaf.disclose).toEqual(['leaf_length_cm']));

    const watered = within(screen.getByTestId('policy-row-watered'));
    await user.click(watered.getByTestId('policy-details'));
    expect(watered.queryByRole('checkbox')).toBeNull();
    expect(screen.getByTestId('policy-row-watered')).toHaveTextContent(
      'Nie: Gieß- und Düngermengen, Mittel, Sensorwerte und der Text aus dem Tagebuch.',
    );
  });

  it('returns to the defaults after a question that names what comes back', async () => {
    const world = serveProfile({
      stored: SHARED,
      policy: policy({ watered: 'auto' }, { show_own_actions_immediately: false }),
    });
    const user = await open();
    await openKinds(user);
    await user.click(screen.getByTestId('policy-reset'));
    const question = await screen.findByRole('alertdialog');
    expect(question).toHaveTextContent(
      'Der Schalter für neue eigene Fotos und Meilensteine ist danach wieder an.',
    );
    await user.click(within(question).getByRole('button', { name: 'Standard wiederherstellen' }));
    await waitFor(() => expect(chosen('policy-simple-watering')).toEqual(['Nicht erzählen']));
    expect(world.calls.map((call) => call.part)).toEqual(['policy/reset']);
    expect(within(screen.getByTestId('policy-own-actions')).getByRole('switch')).toBeChecked();
    await waitFor(() => expect(screen.getByTestId('policy-reset')).toHaveFocus());
  });
});

describe('who may change it', () => {
  it('is not a viewer, who reads the same in words', async () => {
    serveProfile({ stored: SHARED, policy: policy({ new_leaf: 'auto' }) });
    const user = await open('viewer');
    const section = screen.getByTestId('policy');
    expect(within(section).queryByRole('switch')).toBeNull();
    expect(screen.getByTestId('policy-own-actions')).toHaveTextContent('sofort zeigen: Ja');
    expect(screen.getByTestId('policy-simple-watering')).toHaveTextContent('Nicht erzählen');
    await openKinds(user);
    expect(screen.getByTestId('policy-row-new_leaf')).toHaveTextContent('Gleich erzählen');
    expect(screen.queryByTestId('policy-mode-auto')).toBeNull();
    expect(screen.queryByTestId('policy-reset')).toBeNull();
  });

  it('is nobody without a connection, and it says why', async () => {
    serveProfile({ stored: SHARED });
    await open();
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    expect(await screen.findByTestId('policy-offline')).toBeVisible();
    expect(modeIn('policy-simple-watering', 'auto')).toBeDisabled();
    expect(within(screen.getByTestId('policy-own-actions')).getByRole('switch')).toBeDisabled();
  });
});

describe('a change of the rules that fails', () => {
  it('goes back to what is stored when it is refused', async () => {
    serveProfile({ stored: SHARED, refusals: [refusal(429, 'RATE_LIMIT_EXCEEDED')] });
    const user = await open();
    await user.click(modeIn('policy-simple-watering', 'auto'));
    expect(await screen.findByText(/Das waren viele Änderungen auf einmal/)).toBeInTheDocument();
    expect(chosen('policy-simple-watering')).toEqual(['Nicht erzählen']);
    expect(screen.getByTestId('policy-saving')).toBeEmptyDOMElement();
  });

  it.each(['rule', 'reset'])(
    'overwrites nothing somebody else changed since this page was opened (%s)',
    async (kind) => {
      const world = serveProfile({ stored: SHARED });
      const user = await open();
      await openKinds(user);
      const others = policy({}, { show_own_actions_immediately: false, revision: 4 });
      world.policy = others;
      if (kind === 'rule') await user.click(modeIn('policy-simple-watering', 'auto'));
      else {
        await user.click(screen.getByTestId('policy-reset'));
        await user.click(await screen.findByTestId('confirm-dialog-confirm'));
      }
      expect(
        await screen.findByText(/^Jemand hat die Einstellungen inzwischen geändert/),
      ).toBeInTheDocument();
      expect(world.policy).toEqual(others);
      const own = () => within(screen.getByTestId('policy-own-actions')).getByRole('switch');
      await waitFor(() => expect(own()).not.toBeChecked());
      expect(chosen('policy-simple-watering')).toEqual(['Nicht erzählen']);
      // Seen, and now meant: the same change goes through and keeps the other one.
      await user.click(modeIn('policy-simple-watering', 'auto'));
      await waitFor(() => expect(world.policy.rules.watered.mode).toBe('auto'));
      expect(world.policy.show_own_actions_immediately).toBe(false);
    },
  );

  it('reads again and shows what is stored when nobody answered', async () => {
    const world = serveProfile({ stored: SHARED });
    server.use(
      http.put(`${BASE}/policy`, () => {
        // Somebody's change arrived, but not this one.
        world.policy = policy({ fertilized: 'auto' }, { revision: 4 });
        return NO_ANSWER();
      }),
    );
    const user = await open();
    await user.click(modeIn('policy-simple-watering', 'auto'));
    expect(await screen.findByTestId('policy-notice')).toHaveTextContent(
      'Hier steht, was gespeichert ist.',
    );
    await waitFor(() => expect(chosen('policy-simple-watering')).toEqual(['Nicht erzählen']));
    expect(screen.getByTestId('policy-simple-other')).toHaveTextContent('Verschiedenes');
  });

  it('shows no rule at all while nobody knows, and looks again', async () => {
    serveProfile({ stored: SHARED });
    const user = await open();
    let isDown = true;
    server.use(
      http.put(`${BASE}/policy`, NO_ANSWER),
      http.get(`${BASE}/policy`, () => (isDown ? NO_ANSWER() : undefined)),
    );
    await user.click(modeIn('policy-simple-watering', 'auto'));
    await waitFor(() =>
      expect(screen.getByTestId('policy-notice')).toHaveTextContent(
        'Wir wissen nicht, ob das gespeichert wurde.',
      ),
    );
    expect(screen.queryByTestId('policy-simple-watering')).toBeNull();
    isDown = false;
    await user.click(screen.getByTestId('policy-look-again'));
    await screen.findByTestId('policy-simple-watering');
  });
});

describe('the events of the preview', () => {
  const OWN = '/api/v1/t/test-tenant/attachments/leaf/thumbnails/512';
  const item = (id: string, photos = false) => ({
    event_key: `key-${id}`,
    member_photo_urls: photos ? [OWN] : [],
    event: publicEvent(id, {
      photos: photos
        ? [
            {
              url: '/api/v1/public/media/l',
              thumbnail_url: '/api/v1/public/media/s',
              alt_text: 'Foto von Mona',
            },
          ]
        : [],
    }),
  });

  it('come from the server page by page, with the photos as the garden may load them', async () => {
    serveProfile({ stored: SHARED, eventPages: [[item('a', true)], [item('b')]] });
    const user = await open();
    const entry = await screen.findByTestId('public-event-a');
    expect(entry).toHaveTextContent('🍃 Ein neues Blatt.');
    expect(entry).toHaveTextContent('24.12.2026');
    const photo = await within(entry).findByRole('img', { name: 'Foto von Mona' });
    await waitFor(() => expect(photo.getAttribute('src') ?? 'blob:').toMatch(/^blob:/));
    await user.click(screen.getByTestId('public-events-more'));
    await screen.findByTestId('public-event-b');
    expect(screen.getByTestId('public-event-a')).toBeInTheDocument();
    expect(screen.getByTestId('public-events-end')).toHaveFocus();
  });

  it('are read again after a change of the rules', async () => {
    const world = serveProfile({ stored: SHARED });
    const user = await open();
    expect(await screen.findByTestId('public-events-empty')).toHaveTextContent(
      'Noch ist kein Eintrag aus dem Verlauf zu sehen.',
    );
    world.eventPages = [[item('a')]];
    await user.click(modeIn('policy-simple-highlights', 'auto'));
    await screen.findByTestId('public-event-a');
  });

  it('do not stay with a withdrawn one when somebody asks for older ones meanwhile', async () => {
    const world = serveProfile({ stored: SHARED, eventPages: [[item('a')], [item('b')]] });
    const user = await open();
    await screen.findByTestId('public-event-a');
    let answer: () => void = () => undefined;
    const waiting = new Promise<void>((resolve) => (answer = resolve));
    let isRefreshing = false;
    server.use(
      http.get(`${BASE}/preview/events`, async ({ request }) => {
        if (new URL(request.url).searchParams.has('cursor')) return undefined;
        isRefreshing = true;
        await waiting;
        return undefined;
      }),
    );
    world.eventPages = [[item('c')], [item('d')]];
    await user.click(within(screen.getByTestId('policy-own-actions')).getByRole('switch'));
    await waitFor(() => expect(isRefreshing).toBe(true));
    await user.click(screen.getByTestId('public-events-more'));
    answer();
    await screen.findByTestId('public-event-c');
    expect(screen.queryByTestId('public-event-a')).toBeNull();
    await user.click(screen.getByTestId('public-events-more'));
    await screen.findByTestId('public-event-d');
  });

  it('are read again after looking again at the rules', async () => {
    const world = serveProfile({ stored: SHARED });
    let isDown = true;
    server.use(http.get(`${BASE}/policy`, () => (isDown ? NO_ANSWER() : undefined)));
    const user = userEvent.setup();
    renderWithProviders(<PlantIdentityTab plantInstanceKey="plant-1" />, {
      store: storeAs('grower'),
    });
    await screen.findByTestId('public-events-empty');
    await user.click(await screen.findByTestId('policy-look-again'));
    isDown = false;
    world.eventPages = [[item('a')]];
    await user.click(await screen.findByTestId('policy-look-again'));
    await screen.findByTestId('public-event-a');
  });

  it('are not shown where the profile itself has no public view', async () => {
    serveProfile({
      stored: identity({ status: 'suspended' }),
      preview: { hidden_because: 'suspended', profile: null },
    });
    await open();
    await screen.findByTestId('identity-preview');
    expect(screen.queryByTestId('public-events')).toBeNull();
  });

  it('fail without taking the profile along', async () => {
    serveProfile({ stored: SHARED, eventPages: [[item('a')]] });
    let isDown = true;
    server.use(
      http.get(`${BASE}/preview/events`, () => (isDown ? HttpResponse.error() : undefined)),
    );
    const user = await open();
    await screen.findByTestId('public-events-failed');
    expect(screen.getByTestId('identity-preview')).toHaveTextContent('Fensterblatt');
    expect(screen.queryByTestId('public-events-empty')).toBeNull();
    isDown = false;
    await user.click(screen.getByTestId('public-events-more'));
    await screen.findByTestId('public-event-a');
  });
});

describe('a profile that tells nothing new', () => {
  it.each(['paused', 'archived', 'suspended'] as const)(
    'says what happens to new entries (%s)',
    async (status) => {
      serveProfile({ stored: { ...SHARED, status } });
      await open();
      const banner = {
        paused: 'identity-paused-banner',
        archived: 'identity-archive-banner',
        suspended: 'identity-suspended-banner',
      }[status];
      expect(screen.getByTestId(banner)).toHaveTextContent(
        'Was jetzt dazukommt, erscheint nicht von selbst, auch später nicht.',
      );
    },
  );

  it('is not what an active one says', async () => {
    serveProfile({ stored: SHARED });
    await open();
    expect(screen.queryByText(/Was jetzt dazukommt/)).toBeNull();
  });
});
