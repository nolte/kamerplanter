import { beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { ModeratedProfile } from '@/api/types';
import PlantProfileModerationCard, { slugOf } from '@/components/admin/PlantProfileModerationCard';
import { authState, createTestStore, renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { expectNoA11yViolations } from '../a11y/expectNoA11yViolations';

/** REQ-055 §9.5 (F-42) — the platform admin blocks a single plant profile, with a fixed reason and a step-up. */

const mode = vi.hoisted(() => ({ full: true }));
vi.mock('@/config/mode', async (original) => ({
  ...(await original<typeof import('@/config/mode')>()),
  get isFullMode() {
    return mode.full;
  },
  get isLightMode() {
    return !mode.full;
  },
}));

const NOT_FOUND = {
  error_id: 'e',
  error_code: 'ENTITY_NOT_FOUND',
  message: 'no',
  details: [],
  timestamp: '',
  path: '',
  method: 'GET',
};
const OPEN: ModeratedProfile = {
  key: 'pid_1',
  public_slug: 'mona',
  status: 'active',
  is_blocked: false,
  is_deleted: false,
  updated_at: '2027-01-01T10:00:00Z',
};
const BLOCKED: ModeratedProfile = {
  ...OPEN,
  key: 'pid_2',
  public_slug: 'bert',
  status: 'suspended',
  is_blocked: true,
};
const LEFT_BEHIND: ModeratedProfile = {
  ...BLOCKED,
  key: 'pid_3',
  public_slug: null,
  status: 'deleted',
  is_deleted: true,
};

let asked: (string | null)[];
let acts: unknown[];

function serve({
  blocked = [] as ModeratedProfile[],
  found = null as ModeratedProfile | null,
} = {}) {
  asked = [];
  acts = [];
  server.use(
    http.get('/api/v1/admin/plant-profiles', ({ request }) => {
      const address = new URL(request.url).searchParams.get('address');
      const { searchParams } = new URL(request.url);
      const from = Number(searchParams.get('offset') ?? 0);
      if (address === null)
        return HttpResponse.json(
          blocked.slice(from, from + Number(searchParams.get('limit') ?? 50)),
        );
      asked.push(address);
      return found ? HttpResponse.json([found]) : HttpResponse.json(NOT_FOUND, { status: 404 });
    }),
    http.post('/api/v1/admin/plant-profiles/:key/:act', async ({ request, params }) => {
      acts.push([params.key, params.act, await request.json()]);
      return HttpResponse.json(OPEN);
    }),
  );
}

async function show() {
  renderWithProviders(<PlantProfileModerationCard />, {
    store: createTestStore(authState({ platformAdmin: true })),
  });
  await waitFor(() => expect(screen.queryByTestId('loading-skeleton')).not.toBeInTheDocument());
}

async function find(text: string) {
  await userEvent.type(screen.getByRole('textbox', { name: 'Adresse des Profils' }), text);
  await userEvent.click(screen.getByTestId('profile-find'));
}

async function choose(row: HTMLElement, reason: string) {
  await userEvent.click(within(row).getByRole('combobox', { name: /Grund/ }));
  await userEvent.click(await screen.findByRole('option', { name: reason }));
}

beforeEach(async () => {
  mode.full = true;
  await i18n.changeLanguage('de');
});

describe('PlantProfileModerationCard', () => {
  it.each([
    ['https://garden.example/p/mona~3f0c?app=1', 'mona'],
    ['https://garden.example/p/mona/', 'mona'],
    [' mona ', 'mona'],
    ['/p/mona#x', 'mona'],
    ['   ', ''],
  ])('reads the address from what somebody pasted: %s', (pasted, slug) => {
    expect(slugOf(pasted)).toBe(slug);
  });

  it('never sends the secret part of a pasted link', async () => {
    serve({ found: OPEN });
    await show();
    await find('https://garden.example/p/mona~3f0c');
    await screen.findByTestId('profile-found');
    expect(asked).toEqual(['mona']);
  });

  it('says when there is no profile at the address', async () => {
    serve();
    await show();
    await find('nobody');
    expect(await screen.findByTestId('profile-find-nothing')).toBeInTheDocument();
  });

  it.each([
    [200, false],
    [201, true],
  ])(
    'of %i blocked profiles it shows 200, and says when there are more',
    async (count, hasMore) => {
      serve({
        blocked: Array.from({ length: count }, (_, n) => ({
          ...BLOCKED,
          key: `b_${n}`,
          public_slug: `b-${n}`,
        })),
      });
      await show();
      expect(await screen.findAllByTestId(/^profile-row-/)).toHaveLength(200);
      expect(screen.queryByTestId('blocked-profiles-more') !== null).toBe(hasMore);
    },
  );

  it('needs a reason before it asks anything', async () => {
    serve({ found: OPEN });
    await show();
    await find('mona');
    await userEvent.click(await screen.findByTestId('profile-block-pid_1'));
    expect(screen.getByText(i18n.t('validation.required'))).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });

  it('full mode: asks for the sign-in again before it blocks', async () => {
    serve({ found: OPEN });
    await show();
    await find('mona');
    const row = await screen.findByTestId('profile-row-pid_1');
    await choose(row, 'Persönliche Daten');
    await userEvent.click(within(row).getByTestId('profile-block-pid_1'));
    const dialog = await screen.findByRole('alertdialog', { name: 'Profil sperren' });
    expect(dialog).toHaveTextContent('mona');
    expect(acts).toEqual([]);
    const password = within(dialog).getByTestId('moderate-profile-password').querySelector('input');
    await userEvent.type(password as HTMLInputElement, 'secret');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sperren' }));
    await waitFor(() =>
      expect(acts).toEqual([
        ['pid_1', 'block', { reason: 'personal_data', current_password: 'secret' }],
      ]),
    );
  });

  it('light mode: blocks after a plain confirmation', async () => {
    mode.full = false;
    serve({ found: OPEN });
    await show();
    await find('mona');
    const row = await screen.findByTestId('profile-row-pid_1');
    await choose(row, 'Persönliche Daten');
    await userEvent.click(within(row).getByTestId('profile-block-pid_1'));
    await userEvent.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(acts).toEqual([['pid_1', 'block', { reason: 'personal_data' }]]));
    await waitFor(() => expect(screen.queryByTestId('profile-found')).not.toBeInTheDocument());
  });

  it('lists blocked profiles, also one its garden deleted, and lifts the block', async () => {
    mode.full = false;
    serve({ blocked: [BLOCKED, LEFT_BEHIND] });
    await show();
    const row = await screen.findByTestId('profile-row-pid_3');
    expect(row).toHaveTextContent('Profil ohne Adresse');
    expect(row).toHaveTextContent('Vom Garten gelöscht');
    await choose(row, 'Die Sperre war ein Irrtum');
    await userEvent.click(within(row).getByTestId('profile-release-pid_3'));
    await userEvent.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(acts).toEqual([['pid_3', 'release', { reason: 'mistake' }]]));
  });

  it('a list that could not be loaded is not shown as empty', async () => {
    serve();
    server.use(
      http.get('/api/v1/admin/plant-profiles', () => HttpResponse.json({}, { status: 500 })),
    );
    await show();
    expect(await screen.findByTestId('blocked-profiles-error')).toBeInTheDocument();
    expect(screen.queryByTestId('blocked-profiles-empty')).not.toBeInTheDocument();
  });

  it('has no accessibility violations', async () => {
    serve({ blocked: [BLOCKED, LEFT_BEHIND] });
    await show();
    await screen.findByTestId('profile-row-pid_3');
    await expectNoA11yViolations(document.body);
  });
});
