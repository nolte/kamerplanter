import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { PhotoPair, PlantTimelineEvent, TenantRole } from '@/api/types';
import PlantTimelineTab from '@/pages/pflanzen/timeline/PlantTimelineTab';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { identity, NO_ANSWER, OWN_PHOTO, serveProfile, storeAs } from './profileServer';

/** REQ-055 PS-UX-018 (F-45) — then and now in the tab "Verlauf". */

const PAIR: PhotoPair = {
  before: { occurred_on: '2025-12-20', alt_text: 'Mona, klein', member_photo_url: OWN_PHOTO },
  after: { occurred_on: '2026-12-24', alt_text: 'Mona, groß', member_photo_url: OWN_PHOTO },
};
const SHARED = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });
const PHOTO: PlantTimelineEvent = {
  key: 'e1',
  event_type: 'photo_added',
  occurred_at: '2026-12-24T08:00:00Z',
  origin: 'user',
  actor: { kind: 'user', is_me: true, name: null },
  visibility: 'public',
  visibility_set_by_hand: false,
  effective_visibility: 'public',
  hidden_because: null,
  source_ref: null,
  title: null,
  payload: {},
};

beforeEach(async () => {
  await act(() => i18n.changeLanguage('de'));
});
afterEach(cleanup);

async function open(world: Parameters<typeof serveProfile>[0], role: TenantRole = 'grower') {
  const served = serveProfile(world);
  const one = '*/plant-instances/plant-1/timeline/events/e1';
  server.use(
    http.get('*/plant-instances/plant-1/timeline', () =>
      HttpResponse.json({ items: [PHOTO], next_cursor: null }),
    ),
    http.get(one, () => HttpResponse.json({ ...PHOTO, withheld_texts: [] })),
    http.patch(one, () => {
      served.pair = null;
      return HttpResponse.json({
        ...PHOTO,
        visibility: 'internal',
        visibility_set_by_hand: true,
        effective_visibility: 'internal',
        withheld_texts: [],
      });
    }),
  );
  renderWithProviders(<PlantTimelineTab plantInstanceKey="plant-1" />, { store: storeAs(role) });
  await screen.findByTestId('timeline-item-e1');
}

describe('above the history', () => {
  it.each(['grower', 'viewer'] as const)('stands the pair, side by side (%s)', async (role) => {
    await open({ stored: SHARED, pair: PAIR }, role);
    const shown = await screen.findByTestId('identity-before-after');
    expect(within(shown).getByRole('heading', { name: 'Vorher und nachher' })).toBeVisible();
    expect(within(shown).getByRole('img', { name: 'Mona, klein' })).toBeInTheDocument();
    expect(within(shown).getByRole('img', { name: 'Mona, groß' })).toBeInTheDocument();
    expect(within(shown).queryByRole('switch')).toBeNull();
  });

  it('goes as soon as one of the photos is no longer on the profile', async () => {
    await open({ stored: SHARED, pair: PAIR });
    await screen.findByTestId('identity-before-after');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /ändern/ }));
    await user.click(
      within(await screen.findByTestId('event-visibility-internal')).getByRole('radio'),
    );
    await user.click(screen.getByTestId('event-visibility-save'));
    await waitFor(() => expect(screen.queryByTestId('identity-before-after')).toBeNull());
  });

  it('is there before the list, which then does not move under a finger', async () => {
    serveProfile({ stored: SHARED, pair: PAIR });
    let answer = () => undefined as void;
    let listed = 0;
    server.use(
      http.get('*/plant-instances/plant-1/timeline', () => {
        listed += 1;
        return HttpResponse.json({ items: [PHOTO], next_cursor: null });
      }),
      http.get('*/identity/before-after', async () => {
        await new Promise<void>((done) => (answer = done));
        return HttpResponse.json({ pair: PAIR });
      }),
    );
    renderWithProviders(<PlantTimelineTab plantInstanceKey="plant-1" />, {
      store: storeAs('grower'),
    });
    await waitFor(() => expect(listed).toBe(1));
    await act(async () => void (await new Promise((done) => setTimeout(done, 50))));
    expect(screen.queryByTestId('timeline-item-e1')).toBeNull();
    expect(screen.getByTestId('timeline-live-region')).toBeEmptyDOMElement();
    const filter = screen.getByTestId('timeline-filters');
    await act(async () => answer());
    await screen.findByTestId('timeline-item-e1');
    expect(screen.getByTestId('timeline-live-region')).not.toBeEmptyDOMElement();
    const shown = screen.getByTestId('identity-before-after');
    expect(filter.compareDocumentPosition(shown)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it('is not read again for somebody who only looks, so the dialog closes at once', async () => {
    await open({ stored: SHARED, pair: PAIR });
    let asked = 0;
    let looked = 0;
    server.use(
      http.get('*/identity/before-after', async () => {
        asked += 1;
        await new Promise(() => undefined);
      }),
      http.get('*/plant-instances/plant-1/timeline/events/e1', () => {
        looked += 1;
        return HttpResponse.json({ ...PHOTO, withheld_texts: [] });
      }),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /ändern/ }));
    await waitFor(() => expect(looked).toBe(1));
    await act(async () => void (await new Promise((done) => setTimeout(done, 50))));
    await user.click(screen.getByRole('button', { name: 'Abbrechen' }));
    await waitFor(() => expect(screen.queryByTestId('event-visibility-dialog')).toBeNull());
    expect(asked).toBe(0);
    expect(screen.getByTestId('timeline-item-e1')).toBeInTheDocument();
  });

  it('changes while the dialog still covers the page', async () => {
    await open({ stored: SHARED, pair: PAIR });
    let answer = () => undefined as void;
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /ändern/ }));
    await user.click(
      within(await screen.findByTestId('event-visibility-internal')).getByRole('radio'),
    );
    await act(async () => void (await new Promise((done) => setTimeout(done, 50))));
    let asked = 0;
    server.use(
      http.get('*/identity/before-after', async () => {
        asked += 1;
        await new Promise<void>((done) => (answer = done));
        return HttpResponse.json({ pair: null });
      }),
    );
    await user.click(screen.getByTestId('event-visibility-save'));
    await waitFor(() => expect(asked).toBe(1));
    await act(async () => void (await new Promise((done) => setTimeout(done, 400))));
    expect(screen.getByTestId('event-visibility-dialog')).toBeInTheDocument();
    expect(screen.getByTestId('timeline-item-e1')).toBeInTheDocument();
    await act(async () => answer());
    await waitFor(() => expect(screen.queryByTestId('event-visibility-dialog')).toBeNull());
    expect(screen.queryByTestId('identity-before-after')).toBeNull();
    expect(screen.getByRole('button', { name: /ändern/ })).toHaveFocus();
  });

  it.each(['grower', 'viewer'] as const)(
    'stands nothing for a plant without a profile (%s)',
    async (role) => {
      await open({ stored: null, pair: PAIR }, role);
      if (role === 'grower') await screen.findByTestId('timeline-profile-pointer');
      await act(async () => void (await new Promise((done) => setTimeout(done, 50))));
      expect(screen.queryByTestId('identity-before-after')).toBeNull();
      expect(screen.queryByRole('alert')).toBeNull();
    },
  );

  it('stands nothing when it cannot be read: the history is what people came for', async () => {
    serveProfile({ stored: SHARED, pair: PAIR });
    let asked = 0;
    server.use(
      http.get('*/plant-instances/plant-1/timeline', () =>
        HttpResponse.json({ items: [PHOTO], next_cursor: null }),
      ),
      http.get('*/identity/before-after', () => {
        asked += 1;
        return NO_ANSWER();
      }),
    );
    renderWithProviders(<PlantTimelineTab plantInstanceKey="plant-1" />, {
      store: storeAs('viewer'),
    });
    await screen.findByTestId('timeline-item-e1');
    await waitFor(() => expect(asked).toBe(1));
    expect(screen.queryByTestId('identity-before-after')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });
});
