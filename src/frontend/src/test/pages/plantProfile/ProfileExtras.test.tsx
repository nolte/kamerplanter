import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { PhotoPair, PlantIdentity, PlantYearReview, TenantRole } from '@/api/types';
import PlantIdentityTab from '@/pages/pflanzen/profile/PlantIdentityTab';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { identity, NO_ANSWER, OWN_PHOTO, serveProfile, storeAs } from './profileServer';

/** REQ-055 PS-UX-016..018 (F-45) — views, the year in numbers, and then and now in the tab "Profil". */

const SHARED = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });
const review = (year: number, counts: Partial<PlantYearReview> = {}): PlantYearReview => ({
  year,
  watering_count: 0,
  new_leaf_count: 0,
  photo_count: 0,
  ...counts,
});
const PAIR: PhotoPair = {
  before: { occurred_on: '2025-12-20', alt_text: 'Mona, klein', member_photo_url: OWN_PHOTO },
  after: { occurred_on: '2026-12-24', alt_text: 'Mona, groß', member_photo_url: OWN_PHOTO },
};

beforeEach(async () => {
  await act(() => i18n.changeLanguage('de'));
});
afterEach(cleanup);

async function open(role: TenantRole = 'grower') {
  const user = userEvent.setup();
  renderWithProviders(<PlantIdentityTab plantInstanceKey="plant-1" />, { store: storeAs(role) });
  await screen.findByTestId('identity-card');
  return user;
}
const views = () => screen.findByTestId('identity-view-count');
const year = () => screen.findByTestId('identity-year-review');
const comparison = () => screen.findByTestId('identity-before-after');
const switchIn = async (card: HTMLElement) =>
  within(await within(card).findByTestId('extra-on-profile')).getByRole('switch');

describe('how often it was looked at (PS-UX-016)', () => {
  it('tells growers the number, and what counts', async () => {
    serveProfile({ stored: SHARED, views: 3 });
    await open();
    const card = await views();
    await waitFor(() => expect(card).toHaveTextContent('Dein Profil wurde 3-mal angesehen.'));
    expect(card).toHaveTextContent('Auch Besuche aus deinem Garten zählen mit');
    expect(card).toHaveTextContent(
      'Die Vorschau eines Links in WhatsApp und anderen Messengern zählt nicht',
    );
    expect(card).toHaveTextContent('Über die Besucher wird nichts gespeichert');
  });

  it('says it in words while nobody has looked', async () => {
    serveProfile({ stored: SHARED });
    await open();
    await waitFor(async () =>
      expect(await views()).toHaveTextContent('Dein Profil wurde noch nicht angesehen.'),
    );
  });

  it('neither shows nor asks for it for viewers', async () => {
    serveProfile({ stored: SHARED, views: 3, pair: PAIR });
    let asked = 0;
    server.use(
      http.get('*/identity/views', () => {
        asked += 1;
        return NO_ANSWER();
      }),
    );
    await open('viewer');
    await screen.findByTestId('photo-before');
    expect(screen.queryByTestId('identity-view-count')).toBeNull();
    expect(asked).toBe(0);
  });

  it('says so and tries again when it cannot be read', async () => {
    const world = serveProfile({ stored: SHARED, views: 7 });
    server.use(http.get('*/identity/views', NO_ANSWER, { once: true }));
    const user = await open();
    const card = await views();
    await user.click(await within(card).findByRole('button', { name: 'Erneut versuchen' }));
    await waitFor(() => expect(card).toHaveTextContent(`${world.views}-mal`));
    expect(within(card).queryByRole('alert')).toBeNull();
  });
});

describe('the year in numbers (PS-UX-017)', () => {
  it('has the last whole year and the running one, and says which one others can see', async () => {
    serveProfile({
      stored: SHARED,
      reviews: {
        2026: review(2026, { watering_count: 14, new_leaf_count: 2, photo_count: 5 }),
        2027: review(2027, { watering_count: 3 }),
      },
    });
    await open();
    const card = await year();
    expect(await within(card).findByTestId('year-review-last')).toHaveTextContent(
      'Mona wurde 2026 14× gegossen, hat 2 neue Blätter bekommen und 5 Fotos gesammelt.',
    );
    expect(within(card).getByTestId('year-review-running')).toHaveTextContent(
      'Mona wurde 2027 3× gegossen.',
    );
    expect(card).toHaveTextContent('zeigt das Profil nur das letzte ganze Jahr, 2026');
  });

  it.each([
    [
      { watering_count: 1, new_leaf_count: 1 },
      'Mona wurde 2026 1× gegossen und hat 1 neues Blatt bekommen.',
    ],
    [
      { watering_count: 2, photo_count: 1 },
      'Mona wurde 2026 2× gegossen und hat 1 Foto gesammelt.',
    ],
    [
      { new_leaf_count: 2, photo_count: 3 },
      'Mona hat 2026 2 neue Blätter bekommen und 3 Fotos gesammelt.',
    ],
    [{ new_leaf_count: 1 }, 'Mona hat 2026 1 neues Blatt bekommen.'],
    [{ photo_count: 2 }, 'Mona hat 2026 2 Fotos gesammelt.'],
  ])('leaves out what did not happen (%o)', async (counts, sentence) => {
    serveProfile({ stored: SHARED, reviews: { 2026: review(2026, counts) } });
    await open();
    expect(await screen.findByTestId('year-review-last')).toHaveTextContent(sentence);
    expect(screen.queryByTestId('year-review-running')).toBeNull();
  });

  it('goes on the profile with the switch, which says what others then see', async () => {
    const world = serveProfile({
      stored: SHARED,
      reviews: { 2026: review(2026, { photo_count: 5 }) },
    });
    const user = await open();
    const card = await year();
    expect(await switchIn(card)).not.toBeChecked();
    await user.click(await switchIn(card));
    await waitFor(async () => expect(await switchIn(card)).toBeChecked());
    expect(world.calls.filter(({ method }) => method === 'PATCH')).toEqual([
      { method: 'PATCH', part: 'fields', body: { show_year_review: true, confirm_hints: [] } },
    ]);
    expect(await switchIn(card)).toHaveAccessibleDescription(
      'Andere sehen auf dem Profil den Satz zum letzten ganzen Jahr, 2026. Das laufende Jahr bleibt in deinem Garten.',
    );
  });

  it('does not promise a sentence for a year without anything', async () => {
    serveProfile({
      stored: { ...SHARED, show_year_review: true },
      reviews: { 2027: review(2027, { watering_count: 3 }) },
    });
    await open();
    expect(await switchIn(await year())).toHaveAccessibleDescription(
      /für 2026 ist nichts festgehalten\. Andere sehen deshalb noch keinen Rückblick/,
    );
  });

  it('says "as soon as" while only the garden sees the profile', async () => {
    serveProfile({
      stored: identity({ show_year_review: true }),
      reviews: { 2026: review(2026, { photo_count: 5 }) },
    });
    await open();
    expect(await switchIn(await year())).toHaveAccessibleDescription(
      /^Sobald andere das Profil sehen dürfen/,
    );
  });
});

describe('then and now (PS-UX-018)', () => {
  it('shows both photos with their day, and goes on the profile with the switch', async () => {
    const world = serveProfile({ stored: SHARED, pair: PAIR });
    const user = await open();
    const card = await comparison();
    const before = await within(card).findByTestId('photo-before');
    expect(before).toHaveTextContent('Vorher20.12.2025');
    expect(within(before).getByRole('img', { name: 'Mona, klein' })).toBeInTheDocument();
    const after = within(card).getByTestId('photo-after');
    expect(after).toHaveTextContent('Nachher24.12.2026');
    expect(within(after).getByRole('img', { name: 'Mona, groß' })).toBeInTheDocument();

    await user.click(await switchIn(card));
    await waitFor(async () => expect(await switchIn(card)).toBeChecked());
    expect(world.stored?.show_before_after).toBe(true);
    expect(world.stored?.show_year_review).toBe(false);
  });

  it.each([
    [SHARED, 'Für den Vergleich braucht es zwei Fotos von verschiedenen Tagen'],
    [identity(), 'Solange das Profil in deinem Garten bleibt, gibt es noch keinen Vergleich.'],
  ])('says what is missing for it', async (stored: PlantIdentity, text) => {
    serveProfile({ stored });
    await open();
    await waitFor(async () => expect(await comparison()).toHaveTextContent(text));
    expect(screen.queryByTestId('photo-before')).toBeNull();
  });

  it('is read only for viewers', async () => {
    serveProfile({ stored: { ...SHARED, show_before_after: true }, pair: PAIR });
    await open('viewer');
    const card = await comparison();
    expect(await within(card).findByTestId('extra-on-profile')).toHaveTextContent(
      'Auf dem Profil zeigen: Ja',
    );
    expect(within(card).queryByRole('switch')).toBeNull();
  });
});

it.each(['paused', 'archived', 'suspended'] as const)(
  'says that a profile at rest has neither, and that nothing is added to the views (%s)',
  async (status) => {
    serveProfile({ stored: { ...SHARED, status }, views: 3 });
    await open();
    expect(await screen.findByTestId('identity-extras-resting')).toHaveTextContent(
      'Solange gibt es keinen Jahresrückblick und keinen Vergleich von Fotos.',
    );
    await waitFor(async () => expect(await views()).toHaveTextContent('3-mal'));
    expect(await views()).toHaveTextContent('Solange das Profil ruht, kommt nichts dazu.');
    expect(screen.queryByTestId('identity-year-review')).toBeNull();
    expect(screen.queryByTestId('identity-before-after')).toBeNull();
  },
);

describe('the two switches', () => {
  it('save one after the other, and keep the keyboard where it is', async () => {
    const world = serveProfile({ stored: SHARED, pair: PAIR, reviews: { 2026: review(2026) } });
    const sent: Partial<PlantIdentity>[] = [];
    let answer = () => undefined as void;
    server.use(
      http.patch('*/plant-instances/plant-1/identity', async ({ request }) => {
        sent.push((await request.json()) as Partial<PlantIdentity>);
        await new Promise<void>((done) => (answer = done));
        world.stored = { ...SHARED, show_before_after: true, updated_at: '2026-12-02T10:00:09Z' };
        return HttpResponse.json(world.stored);
      }),
    );
    const user = await open();
    const compared = await switchIn(await comparison());
    const yearly = await switchIn(await year());
    await user.click(compared);
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(compared).toHaveAttribute('aria-disabled', 'true');
    expect(yearly).toHaveAttribute('aria-disabled', 'true');
    expect(compared).toHaveFocus();
    await user.click(compared);
    await user.click(yearly);
    await act(async () => void (await new Promise((done) => setTimeout(done, 30))));
    expect(sent).toHaveLength(1);

    await act(async () => answer());
    await waitFor(() => expect(compared).toBeChecked());
    expect(compared).toHaveAttribute('aria-disabled', 'false');
    await user.click(yearly);
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]).toMatchObject({ show_year_review: true });
    await act(async () => answer());
  });
});
