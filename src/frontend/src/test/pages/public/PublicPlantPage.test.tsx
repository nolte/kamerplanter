import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { PublicPlant } from '@/api/types';
import PublicPlantPage from '@/pages/public/PublicPlantPage';
import { server } from '@/test/mocks/server';
import { ThemeContextProvider } from '@/theme';

/**
 * REQ-055 §23.6 (F-42) — the page of a plant profile for people without an account. Rendered without store, sign-in
 * and app layout on purpose: if a component here starts to need one of them, these tests fail.
 */

const PLANT: PublicPlant = {
  slug: 'mona',
  language: 'en',
  allow_indexing: false,
  can_report: true,
  shows_footer: true,
  profile: {
    display_name: 'Mona',
    scientific_name: 'Monstera deliciosa',
    common_name: 'Swiss cheese plant',
    cultivar: 'Thai Constellation',
    bio: 'First line\nSecond line <b>not bold</b>',
    ambience_text: 'East window',
    origin_text: 'A cutting from a friend',
    since: '2023-04',
    location_label: 'Hamburg',
    links: [{ label: 'Blog', url: 'https://plants.example/mona' }],
    avatar_url: '/api/v1/public/media/avatar',
    header_url: '/api/v1/public/media/header',
    lifespan: null,
  },
};
const BARE: PublicPlant = {
  ...PLANT,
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

const seen: Request[] = [];

/** What is in the history is the matter of PublicEvents.test.tsx. */
function serve(answer: () => Response, address = ':address') {
  server.use(
    http.get('*/api/v1/public/plants/:address/events', () =>
      HttpResponse.json({ slug: 'mona', language: 'en', items: [], next_cursor: null }),
    ),
    http.get(`*/api/v1/public/plants/${address}`, ({ request }) => {
      seen.push(request.clone());
      return answer();
    }),
  );
}

async function open(path = '/p/mona') {
  const router = createMemoryRouter([{ path: '/p/:address', element: <PublicPlantPage /> }], {
    initialEntries: [path],
  });
  render(
    <ThemeContextProvider>
      <RouterProvider router={router} />
    </ThemeContextProvider>,
  );
  await waitFor(() => expect(screen.queryByTestId('public-loading')).not.toBeInTheDocument());
  return router;
}

beforeEach(async () => {
  seen.length = 0;
  document.querySelector('meta[name="robots"]')?.remove();
  document.head.insertAdjacentHTML('beforeend', '<meta name="robots" content="noindex">');
  await act(() => i18n.changeLanguage('de'));
});

describe('the extras of a profile (F-45)', () => {
  const photo = (day: string, name: string) => ({
    occurred_on: day,
    url: `/api/v1/public/media/${name}-large`,
    thumbnail_url: `/api/v1/public/media/${name}`,
    alt_text: `Mona, ${name}`,
  });

  it('shows the last whole year in one sentence', async () => {
    const year_review = { year: 2026, watering_count: 14, new_leaf_count: 2, photo_count: 5 };
    serve(() => HttpResponse.json({ ...PLANT, year_review }));
    await open();
    const shown = await screen.findByTestId('public-year-review');
    expect(within(shown).getByRole('heading', { level: 2, name: 'Jahresrückblick' })).toBeVisible();
    expect(shown).toHaveTextContent(
      'Mona wurde 2026 14× gegossen, hat 2 neue Blätter bekommen und 5 Fotos gesammelt.',
    );
    expect(screen.queryByTestId('public-before-after')).toBeNull();
  });

  it('shows two photos side by side, each with its day, its description and a link', async () => {
    const before_after = {
      before: photo('2025-12-20', 'small'),
      after: photo('2026-12', 'tall'),
    };
    serve(() => HttpResponse.json({ ...PLANT, before_after }));
    await open();
    const shown = await screen.findByTestId('public-before-after');
    expect(within(shown).getByTestId('photo-before')).toHaveTextContent('Vorher20.12.2025');
    expect(within(shown).getByTestId('photo-after')).toHaveTextContent('NachherDezember 2026');
    expect(within(shown).getByRole('img', { name: 'Mona, small' })).toHaveAttribute(
      'src',
      '/api/v1/public/media/small',
    );
    expect(
      within(shown).getByRole('link', { name: 'Mona, tall größer, in einem neuen Tab' }),
    ).toHaveAttribute('href', '/api/v1/public/media/tall-large');
    expect(screen.queryByTestId('public-year-review')).toBeNull();
  });

  it('has nothing of both where the answer has none', async () => {
    serve(() => HttpResponse.json(PLANT));
    await open();
    await screen.findByTestId('public-events-empty');
    expect(screen.queryByTestId('public-year-review')).toBeNull();
    expect(screen.queryByTestId('public-before-after')).toBeNull();
  });
});

describe('a profile that can be seen', () => {
  it('shows everything the garden released, as text', async () => {
    serve(() => HttpResponse.json(PLANT));
    await open();

    const page = screen.getByTestId('public-profile');
    expect(within(page).getByRole('heading', { level: 1, name: 'Mona' })).toHaveAttribute(
      'lang',
      'en',
    );
    for (const text of [
      'Monstera deliciosa',
      'Swiss cheese plant',
      'Thai Constellation',
      'East window',
      'A cutting from a friend',
      'Hamburg',
    ])
      expect(within(page).getByText(text)).toBeInTheDocument();
    expect(within(page).getByText(/<b>not bold<\/b>/)).toBeInTheDocument();
    expect(within(page).getByText('April 2023')).toBeInTheDocument();
    expect(within(page).getByRole('img', { name: 'Profilfoto von Mona' })).toHaveAttribute(
      'src',
      '/api/v1/public/media/avatar',
    );
    expect(screen.getByTestId('public-footer')).toHaveTextContent('Erstellt mit Kamerplanter');
    // Title and robots follow in an effect, which may run after the profile is on the page.
    await waitFor(() => expect(document.title).toBe('Mona'));
  });

  it('tells no other site where a visitor came from', async () => {
    serve(() => HttpResponse.json(PLANT));
    await open();
    const link = screen.getByRole('link', { name: /Blog/ });
    expect(link).toHaveAttribute('rel', 'noopener noreferrer nofollow ugc');
    expect(link).toHaveAttribute('target', '_blank');
  });

  it('leaves out what the garden shows nothing of', async () => {
    serve(() => HttpResponse.json(BARE));
    await open();
    expect(screen.getByRole('heading', { level: 1, name: 'Mona' })).toBeInTheDocument();
    expect(await screen.findByTestId('public-events-empty')).toBeInTheDocument();
    expect(
      screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent),
    ).toEqual(['Verlauf']);
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(screen.queryByTestId('public-report')).not.toBeInTheDocument();
    expect(screen.queryByTestId('public-footer')).not.toBeInTheDocument();
  });

  it('offers no report when the operator takes none', async () => {
    serve(() => HttpResponse.json({ ...PLANT, can_report: false }));
    await open();
    expect(screen.getByTestId('public-footer')).toBeInTheDocument();
    expect(screen.queryByTestId('public-report')).not.toBeInTheDocument();
  });

  it.each([
    [{ since: '2020', until: '2024-03-14' }, '2020 bis 14.03.2024'],
    [{ since: null, until: '2024' }, 'bis 2024'],
  ])('says how long a plant lived that left its garden: %o', async (lifespan, text) => {
    serve(() => HttpResponse.json({ ...PLANT, profile: { ...PLANT.profile, lifespan } }));
    await open();
    expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.queryByText('Dabei seit')).not.toBeInTheDocument();
  });

  it.each([
    [true, 'all'],
    [false, 'noindex'],
  ])(
    'search engines may list it only when the garden said so: %s',
    async (allow_indexing, robots) => {
      serve(() => HttpResponse.json({ ...PLANT, allow_indexing }));
      await open();
      await waitFor(() =>
        expect(document.querySelector('meta[name="robots"]')).toHaveAttribute('content', robots),
      );
    },
  );

  it('asks with the secret part, without a credential, and drops the mark of the preview page', async () => {
    serve(() => HttpResponse.json(PLANT));
    const fetched = vi.spyOn(globalThis, 'fetch');
    const router = await open('/p/mona~secret?app=1');
    expect(new URL(seen[0].url).pathname).toBe('/api/v1/public/plants/mona~secret');
    // Read where it leaves the page: the mock server builds a request of its own and loses it.
    expect((fetched.mock.calls[0][0] as Request).credentials).toBe('omit');
    fetched.mockRestore();
    expect(seen[0].headers.get('authorization')).toBeNull();
    await waitFor(() => expect(router.state.location.search).toBe(''));
    expect(router.state.location.pathname).toBe('/p/mona~secret');
    expect(seen).toHaveLength(1);
  });

  it('moves on to the current address after a former one, with the secret part', async () => {
    serve(() => HttpResponse.json(PLANT));
    const router = await open('/p/old-mona~secret');
    await waitFor(() => expect(router.state.location.pathname).toBe('/p/mona~secret'));
    expect(screen.getByTestId('public-profile')).toBeInTheDocument();
  });
});

describe('a picture that does not load', () => {
  it('is replaced by the first letter of the name', async () => {
    vi.stubGlobal(
      'Image',
      class {
        onerror?: () => void;
        set src(_: string) {
          queueMicrotask(() => this.onerror?.());
        }
      },
    );
    serve(() =>
      HttpResponse.json({ ...PLANT, profile: { ...PLANT.profile, display_name: 'änne' } }),
    );
    await open();
    expect(await screen.findByTestId('public-avatar')).toHaveTextContent(/^Ä$/);
    vi.unstubAllGlobals();
  });
});

describe('what a screen reader hears', () => {
  it.each([
    [() => HttpResponse.json({}, { status: 404 }), 'Dieses Profil gibt es nicht'],
    [() => HttpResponse.json({}, { status: 429 }), 'versuche es'],
  ])('comes into a region that was there before: case %#', async (answer, text) => {
    let answerNow = () => {};
    const waiting = new Promise<void>((resolve) => (answerNow = resolve));
    server.use(
      http.get('*/api/v1/public/plants/:address', async () => {
        await waiting;
        return answer();
      }),
    );
    const opened = open();
    const region = await screen.findByRole('status');
    answerNow();
    await opened;
    expect(screen.getByRole('status')).toBe(region);
    expect(region.textContent?.toLowerCase()).toContain(text.toLowerCase());
  });
});

describe('nothing to see', () => {
  it('says the same for every reason, and offers nothing that would tell them apart', async () => {
    serve(() => HttpResponse.json({ error_code: 'public_profile.not_found' }, { status: 404 }));
    await open('/p/nobody?app=1');
    const page = screen.getByTestId('public-not-found');
    expect(page).toHaveTextContent('Dieses Profil gibt es nicht oder es ist nicht öffentlich.');
    expect(page).not.toHaveTextContent('nobody');
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(document.title).toBe('Pflanzenprofil');
  });

  it.each([
    [() => HttpResponse.json({}, { status: 429 }), 'public-busy'],
    [() => HttpResponse.json({}, { status: 502 }), 'public-failed'],
    [() => HttpResponse.error(), 'public-failed'],
  ])('can be tried again when it was not a no: case %#', async (answer, testId) => {
    serve(answer);
    await open();
    expect(screen.getByTestId(testId)).toBeInTheDocument();
    serve(() => HttpResponse.json(PLANT));
    await userEvent.click(screen.getByTestId('public-retry'));
    expect(await screen.findByTestId('public-profile')).toBeInTheDocument();
  });
});

describe('the report form', () => {
  async function openForm() {
    serve(() => HttpResponse.json(PLANT));
    await open('/p/mona~secret');
    await userEvent.click(screen.getByTestId('public-report'));
    return await screen.findByTestId('public-report-dialog');
  }

  async function choose(reason: string) {
    await userEvent.click(screen.getByRole('combobox', { name: /Grund/ }));
    await userEvent.click(await screen.findByRole('option', { name: reason }));
  }

  it('sends reason and text, with the secret part the visitor has', async () => {
    const sent: unknown[] = [];
    server.use(
      http.post('*/api/v1/public/plants/:address/report', async ({ request, params }) => {
        sent.push([params.address, await request.json()]);
        return HttpResponse.json({ status: 'accepted' }, { status: 202 });
      }),
    );
    await openForm();
    await choose('Werbung oder Spam');
    await userEvent.type(screen.getByRole('textbox', { name: /aufgefallen/ }), ' Ein Shop ');
    await userEvent.click(screen.getByRole('button', { name: 'Melden' }));
    expect(await screen.findByTestId('public-report-sent')).toBeInTheDocument();
    expect(sent).toEqual([['mona~secret', { reason: 'spam', message: 'Ein Shop' }]]);
  });

  it('needs a reason', async () => {
    await openForm();
    await userEvent.click(screen.getByRole('button', { name: 'Melden' }));
    expect(await screen.findByText(i18n.t('validation.required'))).toBeInTheDocument();
  });

  it.each([
    [429, 'Für heute sind keine weiteren Meldungen möglich'],
    [503, 'Hier werden zurzeit keine Meldungen angenommen'],
    [500, 'Deine Meldung konnte nicht gesendet werden'],
  ])('keeps what was written when it is refused with %i', async (status, text) => {
    server.use(
      http.post('*/api/v1/public/plants/:address/report', () => HttpResponse.json({}, { status })),
    );
    await openForm();
    await choose('Etwas anderes');
    await userEvent.type(screen.getByRole('textbox', { name: /aufgefallen/ }), 'Text');
    await userEvent.click(screen.getByRole('button', { name: 'Melden' }));
    expect(await screen.findByTestId('public-report-error')).toHaveTextContent(text);
    expect(screen.getByRole('textbox', { name: /aufgefallen/ })).toHaveValue('Text');
  });
});
