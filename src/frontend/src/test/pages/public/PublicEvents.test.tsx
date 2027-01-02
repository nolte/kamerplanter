import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { beforeEach, describe, expect, it } from 'vitest';
import type { PublicPlant, PublicPlantEvent } from '@/api/types';
import { needsEnumTexts } from '@/components/plantProfile/publicEventDetails';
import PublicPlantPage from '@/pages/public/PublicPlantPage';
import { server } from '@/test/mocks/server';
import { ThemeContextProvider } from '@/theme';
import { publicEvent } from '../plantProfile/profileServer';

/** REQ-055 §23.6 (F-44) — the history on the page for people without an account. Without store and sign-in on purpose. */

const PLANT: PublicPlant = {
  slug: 'mona',
  language: 'de',
  allow_indexing: false,
  can_report: false,
  shows_footer: false,
  profile: {
    display_name: 'Mona',
    scientific_name: null,
    common_name: null,
    cultivar: null,
    bio: null,
    ambience_text: null,
    origin_text: null,
    since: null,
    location_label: null,
    links: [],
    avatar_url: null,
    header_url: null,
    lifespan: null,
  },
};

const asked: URL[] = [];

function serve(...pages: PublicPlantEvent[][]) {
  server.use(
    http.get('*/api/v1/public/plants/:address', () => HttpResponse.json(PLANT)),
    http.get('*/api/v1/public/plants/:address/events', ({ request }) => {
      const url = new URL(request.url);
      asked.push(url);
      const index = Number(url.searchParams.get('cursor') ?? 0);
      return HttpResponse.json({
        slug: 'mona',
        language: 'de',
        items: pages[index] ?? [],
        next_cursor: index + 1 < pages.length ? String(index + 1) : null,
      });
    }),
  );
}

async function open(address = 'mona') {
  const router = createMemoryRouter([{ path: '/p/:address', element: <PublicPlantPage /> }], {
    initialEntries: [`/p/${address}`],
  });
  render(
    <ThemeContextProvider>
      <RouterProvider router={router} />
    </ThemeContextProvider>,
  );
  await screen.findByTestId('public-events');
}

beforeEach(async () => {
  asked.length = 0;
  await act(() => i18n.changeLanguage('de'));
});

describe('an event', () => {
  it('has its sentence, its day, what was released, and its photos', async () => {
    serve([
      publicEvent('a', {
        title: 'Das fünfte Blatt',
        caption: 'Endlich <b>offen</b>',
        details: { leaf_length_cm: 24.5, milestone_kind: 'new_leaf' },
        photos: [
          {
            url: '/api/v1/public/media/large',
            thumbnail_url: '/api/v1/public/media/small',
            alt_text: 'Foto von Mona',
          },
        ],
      }),
    ]);
    await open('mona~secret');
    const entry = await screen.findByTestId('public-event-a');
    for (const text of [
      '🍃 Ein neues Blatt.',
      '24.12.2026',
      'Das fünfte Blatt',
      'Endlich <b>offen</b>',
      'Neues Blatt · Blattlänge 24,5 cm',
    ])
      expect(entry).toHaveTextContent(text);
    expect(entry).not.toHaveTextContent('automatisch');
    const photo = within(entry).getByRole('img', { name: 'Foto von Mona' });
    expect(photo).toHaveAttribute('src', '/api/v1/public/media/small');
    expect(within(entry).getByRole('link')).toHaveAttribute('href', '/api/v1/public/media/large');
    expect(asked[0].pathname).toBe('/api/v1/public/plants/mona~secret/events');
  });

  it.each([
    ['2024', '2024'],
    ['2024-03', 'März 2024'],
    ['2024-03-14', '14.03.2024'],
  ])('is dated as exactly as the garden chose: %s', async (occurred_on, text) => {
    serve([publicEvent('a', { event_type: 'planted', text: '🌱 Gepflanzt.', occurred_on })]);
    await open();
    const day = (await screen.findByTestId('public-event-a')).querySelector('time');
    expect(day?.textContent).toBe(text);
    expect(day).toHaveAttribute('datetime', occurred_on);
  });

  it('says when nobody did it by hand', async () => {
    serve([publicEvent('a', { is_automatic: true })]);
    await open();
    expect(await screen.findByTestId('public-event-a')).toHaveTextContent('automatisch');
  });

  it.each([
    [{ to_phase_label: 'seedling', label: 'germinated' }, 'phase_changed', 'Sämling'],
    [{ to_phase_label: 'Meine Phase' }, 'phase_changed', 'Meine Phase'],
    [{ care_category: 'pest_check' }, 'care_done', 'Schädlingskontrolle'],
    [{ quantity: 120, unit: 'g', harvest_type: 'final' }, 'harvested', 'Endernte · 120 g'],
    [{ label: 'Echter Mehltau' }, 'disease_detected', 'Echter Mehltau'],
    [{ method: 'something_new', role: 'child' }, 'propagated', 'als Nachkomme'],
  ] as const)('reads the details %o', async (details, event_type, text) => {
    serve([publicEvent('a', { event_type, text: 'Satz.', details })]);
    await open();
    const entry = await screen.findByTestId('public-event-a');
    const expected = text === 'Sämling' ? i18n.t('enums.phaseName.seedling') : text;
    await waitFor(() => expect(entry.lastElementChild).toHaveTextContent(expected));
    expect(entry).not.toHaveTextContent(/something_new|germinated|enums\./);
  });

  it('needs the texts of the app only for details that are words', () => {
    expect(needsEnumTexts([publicEvent('a', { details: { height_cm: 3 } })])).toBe(false);
    expect(needsEnumTexts([publicEvent('a', { details: { care_category: 'watering' } })])).toBe(
      true,
    );
  });
});

describe('the list', () => {
  it('goes on with older ones and takes the keyboard along', async () => {
    serve([publicEvent('a')], [publicEvent('b')]);
    const user = userEvent.setup();
    await open();
    await screen.findByTestId('public-event-a');
    await user.click(screen.getByTestId('public-events-more'));
    await screen.findByTestId('public-event-b');
    expect(screen.getByTestId('public-event-a')).toBeInTheDocument();
    expect(asked.map((url) => url.searchParams.get('cursor'))).toEqual([null, '1']);
    expect(screen.queryByTestId('public-events-more')).toBeNull();
    expect(screen.getByTestId('public-events-end')).toHaveFocus();
  });

  it('says that there is nothing only when the server said so', async () => {
    serve([]);
    await open();
    expect(await screen.findByTestId('public-events-empty')).toHaveTextContent(
      'Hier ist noch kein Eintrag zu sehen.',
    );
    expect(screen.queryByTestId('public-events-failed')).toBeNull();
  });

  it.each([404, 429, 500])(
    'says only that the events are missing when they do not load (%i), and keeps the profile',
    async (status) => {
      serve([publicEvent('a')]);
      let isDown = true;
      server.use(
        http.get('*/api/v1/public/plants/:address/events', () =>
          isDown ? HttpResponse.json({}, { status }) : undefined,
        ),
      );
      const user = userEvent.setup();
      await open();
      expect(await screen.findByTestId('public-events-failed')).toHaveTextContent(
        'Die Einträge konnten gerade nicht geladen werden.',
      );
      expect(screen.getByRole('heading', { level: 1, name: 'Mona' })).toBeInTheDocument();
      expect(screen.queryByTestId('public-events-empty')).toBeNull();
      isDown = false;
      await user.click(screen.getByTestId('public-events-more'));
      await screen.findByTestId('public-event-a');
      await waitFor(() => expect(screen.getByRole('heading', { name: 'Verlauf' })).toHaveFocus());
    },
  );

  it('keeps what is there when older ones do not load', async () => {
    serve([publicEvent('a')], [publicEvent('b')]);
    let isDown = true;
    server.use(
      http.get('*/api/v1/public/plants/:address/events', ({ request }) =>
        isDown && new URL(request.url).searchParams.has('cursor')
          ? HttpResponse.error()
          : undefined,
      ),
    );
    const user = userEvent.setup();
    await open();
    await screen.findByTestId('public-event-a');
    await user.click(screen.getByTestId('public-events-more'));
    expect(await screen.findByTestId('public-events-failed')).toHaveTextContent('Ältere Einträge');
    expect(screen.getByTestId('public-event-a')).toBeInTheDocument();
    isDown = false;
    await user.click(screen.getByTestId('public-events-more'));
    await screen.findByTestId('public-event-b');
    expect(screen.queryByTestId('public-events-failed')).toBeNull();
  });
});
