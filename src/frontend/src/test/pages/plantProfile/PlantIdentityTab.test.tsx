import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { PlantIdentity, TenantRole } from '@/api/types';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import {
  identity,
  LINK,
  MISSING,
  NO_ANSWER,
  refusal,
  serveProfile,
  START,
  storeAs,
} from './profileServer';

const mode = vi.hoisted(() => ({ light: false }));
vi.mock('@/config/mode', () => ({
  get KAMERPLANTER_MODE() {
    return mode.light ? 'light' : 'full';
  },
  get isLightMode() {
    return mode.light;
  },
  get isFullMode() {
    return !mode.light;
  },
}));

import PlantIdentityTab from '@/pages/pflanzen/profile/PlantIdentityTab';

/** REQ-055 §25.2, §25.3 (F-43) — the tab "Profil" of a plant. */

const writeText = vi.fn<(text: string) => Promise<void>>();

beforeEach(async () => {
  await i18n.changeLanguage('de');
  mode.light = false;
  writeText.mockReset().mockResolvedValue(undefined);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  act(() => void window.dispatchEvent(new Event('online')));
  Reflect.deleteProperty(navigator, 'share');
});

async function open(role: TenantRole = 'grower', props: { removed?: boolean } = {}) {
  const user = userEvent.setup();
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
  renderWithProviders(<PlantIdentityTab plantInstanceKey="plant-1" {...props} />, {
    store: storeAs(role),
  });
  await waitFor(() => expect(screen.queryByLabelText('Profil wird geladen')).toBeNull());
  return user;
}
type User = Awaited<ReturnType<typeof open>>;

const level = (name: string) =>
  within(screen.getByTestId(`identity-visibility-${name}`)).getByRole('radio');
const click = (user: User, testId: string) => user.click(screen.getByTestId(testId));

async function toPreview(user: User, chosen: 'internal' | 'unlisted' | 'public' = 'internal') {
  await click(user, 'identity-create');
  await click(user, 'identity-next');
  await screen.findByTestId('identity-step-2');
  if (chosen === 'public') await click(user, 'identity-more-options');
  if (chosen !== 'internal') await user.click(level(chosen));
  await click(user, 'identity-next');
  const last = await screen.findByTestId('identity-step-3');
  await within(last).findByTestId('identity-preview');
  return last;
}

const BASE = '/api/v1/t/test-tenant/plant-instances/plant-1/identity';
const chip = () => screen.getByTestId('identity-level-chip');
const linkField = () => within(screen.getByTestId('identity-link-url')).getByRole('textbox');

describe('without a profile (acceptance-1)', () => {
  it('says what a profile is, shows an example and what is already there', async () => {
    serveProfile();
    const user = await open();
    const empty = screen.getByTestId('identity-empty-state');
    expect(within(empty).getByRole('heading', { name: 'Gib Mona ein Profil' })).toBeVisible();
    expect(empty).toHaveTextContent(
      'Zeig Freunden, wie Mona wächst — mit einer Seite, die du per Link teilen kannst. Du entscheidest, was drauf steht.',
    );
    const example = screen.getByTestId('identity-example-card');
    expect(example).toHaveTextContent('Beispiel');
    expect(example).toHaveTextContent('Seit März 2024');
    expect(within(example).getAllByRole('listitem')).toHaveLength(2);
    expect(screen.getByTestId('identity-stock')).toHaveTextContent(
      'Dein Verlauf ist schon da: 3 Fotos, 12× gegossen, seit März 2024',
    );
    await click(user, 'identity-what-others-see');
    const explained = screen.getByTestId('identity-who-sees-what');
    expect(explained).toHaveTextContent(
      'Das sehen andere: Name, Art, Sorte, seit wann die Pflanze da ist und bis wann sie gelebt hat — auf den Monat genau, wenn du nichts anderes einstellst —, deine Texte und die Bilder und Links, die du auswählst. Dazu die Einträge aus dem Verlauf, die freigegeben sind, mit Tag und Fotos.',
    );
    expect(explained).toHaveTextContent(
      'Das sehen sie nie: Sensorwerte, wie viel du gießt oder düngst, welche Mittel du nimmst und den Text deiner Tagebucheinträge. Dein Name und dein Wohnort stehen nur drin, wenn du sie selbst einträgst.',
    );
  });

  it.each([
    [{ photo_count: null, watering_count: null }, 'Dein Verlauf ist schon da: seit März 2024'],
    [{ photo_count: 1, watering_count: 0 }, 'Dein Verlauf ist schon da: 1 Foto, seit März 2024'],
  ])('leaves out what it does not know (%#)', async (counts, text) => {
    serveProfile({ start: { ...START, ...counts } });
    await open();
    expect(screen.getByTestId('identity-stock')).toHaveTextContent(text);
  });

  it('gives a viewer no way to create one', async () => {
    serveProfile();
    await open('viewer');
    expect(screen.getByTestId('identity-empty-state')).toBeVisible();
    expect(screen.queryByTestId('identity-create')).toBeNull();
    expect(screen.getByTestId('identity-create-unavailable')).toHaveTextContent(
      'Gärtner und die Leitung',
    );
  });

  it('creates none for a plant that left the garden', async () => {
    serveProfile();
    await open('lead', { removed: true });
    expect(screen.queryByTestId('identity-create')).toBeNull();
    expect(screen.getByTestId('identity-create-unavailable')).toHaveTextContent(
      'nicht mehr in diesem Garten',
    );
  });

  it('says that loading failed, and does not call that "no profile"', async () => {
    serveProfile();
    server.use(
      http.get('/api/v1/t/test-tenant/plant-instances/plant-1/identity', () =>
        refusal(500, 'INTERNAL_ERROR'),
      ),
    );
    await open();
    expect(screen.queryByTestId('identity-empty-state')).toBeNull();
    expect(screen.getByRole('button', { name: /erneut|nochmal/i })).toBeVisible();
  });
});

describe('the three steps (acceptance-1, acceptance-3)', () => {
  it('lead from the empty state to the copied link, with the own photo before anything is saved', async () => {
    const world = serveProfile();
    const user = await open();
    await click(user, 'identity-create');
    const name = within(screen.getByTestId('identity-step-1')).getByRole('textbox');
    expect(name).toHaveValue('Mona');
    expect(screen.getByTestId('identity-tone-sample')).toHaveTextContent('ich bin Mona');
    await click(user, 'identity-tone-minimalist');
    expect(screen.getByTestId('identity-tone-sample')).toHaveTextContent(
      '„Mona hat ein neues Blatt.“',
    );
    await user.clear(name);
    await user.type(name, 'Monalisa');
    await click(user, 'identity-next');

    await screen.findByTestId('identity-step-2');
    expect(screen.getByRole('heading', { name: 'Wer darf das sehen?' })).toHaveFocus();
    expect(level('internal')).toBeChecked();
    expect(screen.queryByTestId('identity-visibility-public')).toBeNull();
    expect(screen.queryByTestId('identity-photo-hint')).toBeNull();
    await user.click(level('unlisted'));
    expect(screen.getByTestId('identity-photo-hint')).toHaveTextContent(
      'Auf deinen Fotos können Fenster, Straßenschilder oder Personen zu sehen sein. Schau kurz drüber.',
    );
    await click(user, 'identity-next');

    const last = await screen.findByTestId('identity-step-3');
    expect(await within(last).findByTestId('identity-preview-photo')).toBeVisible();
    expect(within(last).getByRole('heading', { name: 'Monalisa' })).toBeVisible();
    expect(world.calls).toEqual([]);
    expect(Object.fromEntries(world.previewed[0])).toEqual({
      visibility: 'unlisted',
      display_name: 'Monalisa',
    });
    expect(last).not.toHaveTextContent('mona-monstera');

    await click(user, 'identity-copy-link');
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(LINK));
    expect(await screen.findByText('Link kopiert')).toBeVisible();
    expect(world.calls).toEqual([
      {
        method: 'POST',
        part: 'create',
        body: { display_name: 'Monalisa', personality_preset: 'minimalist' },
      },
      {
        method: 'PUT',
        part: 'visibility',
        body: { visibility: 'unlisted', allow_indexing: false, confirm_hints: [] },
      },
    ]);
    expect(screen.getByTestId('identity-level-chip')).toHaveTextContent('Jeder mit dem Link');
    expect(writeText).toHaveBeenCalledTimes(1);
  });

  it('save without a link when only the garden may see it', async () => {
    const world = serveProfile();
    const user = await open();
    const last = await toPreview(user);
    expect(within(last).queryByTestId('identity-copy-link')).toBeNull();
    expect(within(last).queryByTestId('identity-share')).toBeNull();
    expect(screen.getByTestId('identity-publish')).toHaveTextContent('Speichern');
    await click(user, 'identity-publish');
    expect(await screen.findByTestId('identity-card')).toBeVisible();
    expect(world.calls.map((call) => call.part)).toEqual(['create']);
    expect(screen.getByTestId('identity-level-chip')).toHaveTextContent('Nur in diesem Garten');
    expect(screen.queryByTestId('identity-link')).toBeNull();
    expect(screen.queryByTestId('identity-hide')).toBeNull();
  });

  it('explain each level in a sentence', async () => {
    serveProfile();
    const user = await open();
    await click(user, 'identity-create');
    await click(user, 'identity-next');
    const step = await screen.findByTestId('identity-step-2');
    await user.click(level('unlisted'));
    for (const sentence of [
      'Alle, die in diesem Garten mitmachen, sehen das Profil. Sonst niemand.',
      'Wer den Link hat, kann das Profil sehen — auch wenn er ihn weitergibt. Dein Name und dein Wohnort stehen nur drin, wenn du sie selbst einträgst.',
      'Den Link finden Suchmaschinen nicht. Wer ihn hat, kann ihn aber weitergeben.',
      'Das sehen andere: Name, Art, Sorte, seit wann die Pflanze da ist und bis wann sie gelebt hat — auf den Monat genau, wenn du nichts anderes einstellst —, deine Texte und die Bilder und Links, die du auswählst. Dazu die Einträge aus dem Verlauf, die freigegeben sind, mit Tag und Fotos.',
      'Das sehen sie nie: Sensorwerte, wie viel du gießt oder düngst, welche Mittel du nimmst und den Text deiner Tagebucheinträge. Dein Name und dein Wohnort stehen nur drin, wenn du sie selbst einträgst.',
      'Neue Fotos und Meilensteine stehen meist sofort auf einem geteilten Profil, sobald du oder jemand anderes aus dem Garten sie selbst festhält. Ausschalten kannst du das im Profil unter „Was soll Mona erzählen?“.',
    ])
      expect(step).toHaveTextContent(sentence);
    expect(screen.queryByTestId('identity-indexing')).toBeNull();
    await click(user, 'identity-more-options');
    await user.click(level('public'));
    expect(step).toHaveTextContent(
      'Suchmaschinen finden das Profil erst, wenn du es unten erlaubst.',
    );
    expect(within(screen.getByTestId('identity-indexing')).getByRole('switch')).not.toBeChecked();
  });

  it('ask for a name', async () => {
    serveProfile();
    const user = await open();
    await click(user, 'identity-create');
    await user.clear(screen.getByRole('textbox'));
    await click(user, 'identity-next');
    expect(screen.getByTestId('identity-step-1')).toBeVisible();
    await waitFor(() => expect(screen.getByRole('textbox')).toBeInvalid());
  });

  it('stay where they are when creating failed, and keep the input', async () => {
    serveProfile();
    server.use(
      http.post('/api/v1/t/test-tenant/plant-instances/plant-1/identity', () =>
        refusal(422, 'PLANT_IDENTITY_LIMIT_REACHED'),
      ),
    );
    const user = await open();
    await toPreview(user, 'unlisted');
    await click(user, 'identity-copy-link');
    expect(await screen.findByTestId('identity-wizard-error')).toHaveTextContent(
      'keine weiteren Profile',
    );
    expect(screen.getByTestId('identity-copy-link')).toBeEnabled();
    expect(writeText).not.toHaveBeenCalled();
  });

  it('end at the saved profile when only the level could not be set, and say so', async () => {
    serveProfile({ refusals: [refusal(429, 'RATE_LIMIT_EXCEEDED')] });
    const user = await open();
    await toPreview(user, 'unlisted');
    await click(user, 'identity-copy-link');
    const notice = await screen.findByTestId('identity-notice');
    expect(notice).toHaveTextContent('Warte kurz');
    expect(notice).toHaveTextContent('Gewählt ist im Moment: Nur in diesem Garten.');
    expect(chip()).toHaveTextContent('Nur in diesem Garten');
    expect(writeText).not.toHaveBeenCalled();
  });

  it('say before the last step from when on who can see the profile, and name the level after it', async () => {
    serveProfile();
    const user = await open();
    const last = await toPreview(user, 'unlisted');
    const told = () => within(last).getByTestId('identity-what-happens');
    expect(told()).toHaveTextContent(
      'Noch ist nichts gespeichert. Sobald du den Link kopierst oder teilst, kann jeder das Profil sehen, der den Link hat.',
    );
    await click(user, 'identity-back');
    await click(user, 'identity-more-options');
    await user.click(level('public'));
    await click(user, 'identity-next');
    expect(await screen.findByTestId('identity-what-happens')).toHaveTextContent(
      'kann jeder im Netz das Profil sehen.',
    );
    await screen.findByTestId('identity-preview');
    await click(user, 'identity-copy-link');
    expect(
      await screen.findByText(
        'Mona hat jetzt ein Profil. Wer es sehen darf: Für alle im Netz auffindbar.',
      ),
    ).toBeVisible();
  });

  it.each([
    ['internal', ['identity-publish']],
    ['unlisted', ['identity-copy-link', 'identity-share']],
  ] as const)('save nothing before the preview was seen (%s)', async (chosen, buttons) => {
    serveProfile();
    let answer = () => {};
    const waiting = new Promise<void>((resolve) => (answer = resolve));
    let isBroken = true;
    server.use(
      http.get(`${BASE}/preview`, async () => {
        await waiting;
        return isBroken ? NO_ANSWER() : undefined;
      }),
    );
    const user = await open();
    await click(user, 'identity-create');
    await click(user, 'identity-next');
    await user.click(level(chosen));
    await click(user, 'identity-next');
    await screen.findByTestId('identity-step-3');
    for (const button of buttons) expect(screen.getByTestId(button)).toBeDisabled();
    answer();
    await screen.findByTestId('identity-preview-failed');
    for (const button of buttons) expect(screen.getByTestId(button)).toBeDisabled();
    isBroken = false;
    await user.click(screen.getByRole('button', { name: 'Erneut versuchen' }));
    await screen.findByTestId('identity-preview');
    for (const button of buttons) expect(screen.getByTestId(button)).toBeEnabled();
  });

  it('take the focus along: first step, back to the start, finished profile', async () => {
    serveProfile();
    const user = await open();
    expect(screen.getByRole('heading', { name: 'Gib Mona ein Profil' })).not.toHaveFocus();
    await click(user, 'identity-create');
    expect(screen.getByRole('heading', { name: 'Wie heißt deine Pflanze?' })).toHaveFocus();
    await click(user, 'identity-back');
    expect(screen.getByRole('heading', { name: 'Gib Mona ein Profil' })).toHaveFocus();
    await toPreview(user);
    await click(user, 'identity-publish');
    await screen.findByTestId('identity-card');
    expect(screen.getAllByRole('heading', { name: 'Mona' })[0]).toHaveFocus();
  });

  it('ask before typed input is thrown away', async () => {
    serveProfile();
    const user = await open();
    await click(user, 'identity-create');
    await user.type(screen.getByRole('textbox'), 'lisa');
    await click(user, 'identity-back');
    await user.click(await screen.findByTestId('confirm-dialog-cancel'));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).toBeNull());
    expect(screen.getByRole('textbox')).toHaveValue('Monalisa');
    await click(user, 'identity-back');
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    expect(await screen.findByTestId('identity-empty-state')).toBeVisible();
  });

  it('lead to the profile somebody else made meanwhile', async () => {
    const world = serveProfile();
    server.use(http.post(BASE, () => refusal(409, 'identity.already_exists')));
    const user = await open();
    await toPreview(user, 'unlisted');
    world.stored = identity({ display_name: 'Greta' });
    await click(user, 'identity-copy-link');
    const card = await screen.findByTestId('identity-card');
    expect(within(card).getAllByRole('heading', { name: 'Greta' })[0]).toBeVisible();
    expect(screen.getByTestId('identity-notice')).toHaveTextContent(
      'Hier steht jetzt der neue Stand',
    );
  });
});

describe('texts that may say too much (PS-SOC-072)', () => {
  const findings = [
    { field: 'display_name', hint: 'person_name', digest: 'd1', reason: 'English', code: 'x' },
    { field: 'scientific_name', hint: 'address', digest: 'd2', reason: 'English', code: 'x' },
  ];

  it('are asked about together, and the answer is sent along', async () => {
    const world = serveProfile({ refusals: [refusal(409, 'identity.text_hints', findings)] });
    const user = await open();
    await toPreview(user, 'unlisted');
    await click(user, 'identity-copy-link');
    const dialog = await screen.findByTestId('identity-hints-dialog');
    expect(dialog).toHaveTextContent(
      'Name: Darin könnte der Name einer Person stehen, die in diesem Garten mitmacht oder mitgemacht hat.',
    );
    expect(dialog).toHaveTextContent('Botanischer Name: Das könnte eine Adresse sein.');
    expect(dialog).not.toHaveTextContent('English');
    await click(user, 'identity-hints-keep');
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(LINK));
    expect(world.calls[world.calls.length - 1].body.confirm_hints).toEqual([
      { field: 'display_name', hint: 'person_name', digest: 'd1' },
      { field: 'scientific_name', hint: 'address', digest: 'd2' },
    ]);
  });

  it('leave the profile in the garden when somebody would rather change them', async () => {
    const world = serveProfile({ refusals: [refusal(409, 'identity.text_hints', findings)] });
    const user = await open();
    await toPreview(user, 'unlisted');
    await click(user, 'identity-copy-link');
    await screen.findByTestId('identity-hints-dialog');
    await click(user, 'identity-hints-change');
    expect(await screen.findByTestId('identity-notice')).toHaveTextContent(
      'noch nur in diesem Garten',
    );
    expect(world.calls.map((call) => call.part)).toEqual(['create', 'visibility']);
  });
});

describe('cannabis and the switch of the operator (acceptance-5)', () => {
  it.each([
    ['regulated_species', 'Werbung für Cannabis ist in Deutschland verboten (KCanG § 6)'],
    ['regulated_species', 'Wenn das ein Irrtum ist, melde es'],
    ['public_profiles_disabled', 'nur im eigenen Garten zu sehen'],
    ['operator_blocked', 'hat ein früheres Profil dieser Pflanze gesperrt'],
  ] as const)('%s: levels above the garden are off, with the reason (%s)', async (why, text) => {
    serveProfile({ start: { ...START, visibility_restriction: why } });
    const user = await open();
    await click(user, 'identity-create');
    await click(user, 'identity-next');
    await screen.findByTestId('identity-step-2');
    await click(user, 'identity-more-options');
    expect(level('unlisted')).toBeDisabled();
    expect(level('public')).toBeDisabled();
    expect(level('internal')).toBeEnabled();
    expect(screen.getByTestId('identity-level-restricted')).toHaveTextContent(text);
  });

  it('explains a profile that was visible before the species became cannabis', async () => {
    serveProfile({
      stored: identity({ visibility: 'unlisted', visibility_restriction: 'regulated_species' }),
      preview: { hidden_because: 'regulated_species', profile: null },
    });
    const user = await open();
    expect(screen.getByTestId('identity-restricted')).toHaveTextContent('KCanG § 6');
    expect(await screen.findByTestId('identity-no-link')).toBeVisible();
    expect(screen.queryByTestId('identity-copy-link')).toBeNull();
    expect(within(await screen.findByTestId('identity-preview')).getByText('Mona')).toBeVisible();
    await click(user, 'identity-change-level');
    expect(level('unlisted')).toBeDisabled();
  });
});

describe('a profile that exists', () => {
  const shared = (overrides = {}) =>
    identity({
      visibility: 'unlisted',
      effective_visibility: 'unlisted',
      published_at: '2026-12-01T10:00:00Z',
      ...overrides,
    });

  it('is read-only for a viewer', async () => {
    serveProfile({ stored: shared() });
    await open('viewer');
    expect(await screen.findByTestId('identity-preview')).toBeVisible();
    for (const action of ['edit', 'change-level', 'hide', 'more', 'link', 'copy-link'])
      expect(screen.queryByTestId(`identity-${action}`), action).toBeNull();
  });

  it('opens its public page as a document of its own', async () => {
    serveProfile({ stored: shared() });
    await open();
    const link = await screen.findByTestId('identity-open-profile');
    expect(link.tagName).toBe('A');
    expect(link).toHaveAttribute('href', LINK);
    expect(link).toHaveAttribute('target', '_blank');
  });

  it('does not show the photo hint again once others could see it', async () => {
    serveProfile({ stored: shared({ visibility: 'internal', effective_visibility: 'internal' }) });
    const user = await open();
    await click(user, 'identity-change-level');
    await user.click(level('unlisted'));
    expect(screen.queryByTestId('identity-photo-hint')).toBeNull();
    expect(screen.getByTestId('identity-who-sees-what')).toBeVisible();
  });

  it('sends the permission for search engines with the public level only', async () => {
    const world = serveProfile({ stored: shared() });
    const user = await open();
    await click(user, 'identity-change-level');
    await click(user, 'identity-more-options');
    await user.click(level('public'));
    await user.click(within(screen.getByTestId('identity-indexing')).getByRole('switch'));
    await click(user, 'identity-level-save');
    await waitFor(() =>
      expect(screen.getByTestId('identity-level-chip')).toHaveTextContent('Für alle im Netz'),
    );
    expect(world.calls[world.calls.length - 1].body).toMatchObject({
      visibility: 'public',
      allow_indexing: true,
    });
    await click(user, 'identity-change-level');
    await user.click(level('unlisted'));
    await click(user, 'identity-level-save');
    await waitFor(() =>
      expect(screen.getByTestId('identity-level-chip')).toHaveTextContent('Jeder mit dem Link'),
    );
    expect(world.calls[world.calls.length - 1].body).toMatchObject({
      visibility: 'unlisted',
      allow_indexing: false,
    });
  });

  it('says when a level is not in force yet, and confirms it by choosing it again', async () => {
    const world = serveProfile({
      stored: shared({ effective_visibility: 'internal', visibility_restriction: 'not_confirmed' }),
    });
    const user = await open();
    expect(screen.getByTestId('identity-not-confirmed')).toHaveTextContent(
      'Du hast „Jeder mit dem Link“ gewählt, aber zurzeit sieht nur dein Garten das Profil.',
    );
    await click(user, 'identity-confirm-level');
    expect(await screen.findByTestId('identity-copy-link')).toBeVisible();
    expect(screen.queryByTestId('identity-not-confirmed')).toBeNull();
    expect(world.calls.map((call) => call.body.visibility)).toEqual(['unlisted']);
  });

  it('names what is missing because of an unanswered name, and asks about it', async () => {
    const world = serveProfile({
      stored: shared(),
      preview: { withheld_names: ['scientific_name', 'cultivar'] },
      refusals: [
        refusal(409, 'identity.text_hints', [
          { field: 'cultivar', hint: 'person_name', digest: 'd', reason: '', code: '' },
        ]),
      ],
    });
    const user = await open();
    expect(await screen.findByTestId('identity-withheld-names')).toHaveTextContent(
      'Auf dem Profil fehlt: Botanischer Name, Sorte.',
    );
    await click(user, 'identity-check-names');
    await screen.findByTestId('identity-hints-dialog');
    world.preview = {};
    await click(user, 'identity-hints-keep');
    await waitFor(() => expect(screen.queryByTestId('identity-withheld-names')).toBeNull());
  });

  it.each([
    ['suspended', 'operator', 'identity-suspended-banner', 'gesperrt'],
    ['paused', 'user', 'identity-paused-banner', 'pausiert'],
    ['archived', 'user', 'identity-archive-banner', 'Archiv'],
    ['archived', 'plant_removed', 'identity-archive-banner', 'nicht mehr in diesem Garten'],
  ] as const)('explains that it is %s (%s)', async (status, status_reason, banner, text) => {
    serveProfile({
      stored: shared({
        status,
        status_reason,
        ...(status === 'suspended' ? { effective_visibility: 'internal' } : {}),
      }),
    });
    await open();
    expect(screen.getByTestId(banner)).toHaveTextContent(text);
    const [there, notThere] =
      status === 'suspended'
        ? ['identity-no-link', 'identity-copy-link']
        : ['identity-copy-link', 'identity-no-link'];
    await waitFor(() => expect(screen.getByTestId(there)).toBeEnabled());
    expect(screen.queryByTestId(notThere)).toBeNull();
    if (status_reason === 'plant_removed')
      expect(screen.getByTestId(banner)).toHaveTextContent('Der Link funktioniert weiter.');
  });
});

describe('a paused profile', () => {
  it('can go on, and is not called an archive', async () => {
    const world = serveProfile({ stored: identity({ status: 'paused', status_reason: 'user' }) });
    const user = await open();
    await user.click(screen.getByRole('button', { name: 'Fortsetzen' }));
    expect(await screen.findByText('Das Profil ist nicht mehr pausiert.')).toBeVisible();
    expect(world.calls[0].body.status).toBe('active');
  });
});

describe('sharing (PS-UX-019)', () => {
  const stored = identity({
    visibility: 'unlisted',
    effective_visibility: 'unlisted',
    bio: 'Groß.',
  });

  it('asks how the link may look in a messenger until that is allowed, and copies where nothing can be shared', async () => {
    const world = serveProfile({ stored });
    const user = await open();
    await user.click(await screen.findByTestId('identity-share'));
    const dialog = await screen.findByTestId('identity-messenger-dialog');
    expect(within(dialog).getByText('So sieht der Link in WhatsApp aus — ok?')).toBeVisible();
    expect(screen.getByTestId('identity-messenger-card')).toHaveTextContent('Mona · Fensterblatt');
    expect(writeText).not.toHaveBeenCalled();
    await click(user, 'identity-messenger-yes');
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(LINK));
    expect(world.calls[0].body).toEqual({ og_preview_enabled: true, confirm_hints: [] });
    await waitFor(() => expect(screen.queryByTestId('identity-messenger-dialog')).toBeNull());
    await user.click(screen.getByTestId('identity-share'));
    await waitFor(() => expect(writeText).toHaveBeenCalledTimes(2));
    expect(screen.queryByTestId('identity-messenger-dialog')).toBeNull();
  });

  it('takes the permission for messengers back where it was given', async () => {
    const world = serveProfile({ stored: { ...stored, og_preview_enabled: true } });
    const user = await open();
    const toggle = () =>
      within(screen.getByTestId('identity-messenger-switch')).getByRole('switch');
    await screen.findByTestId('identity-messenger-switch');
    expect(toggle()).toBeChecked();
    await user.click(toggle());
    await waitFor(() => expect(toggle()).not.toBeChecked());
    expect(world.calls[0].body).toEqual({ og_preview_enabled: false, confirm_hints: [] });
    await waitFor(() => expect(screen.getByTestId('identity-share')).toBeEnabled());
    await click(user, 'identity-share');
    expect(await screen.findByTestId('identity-messenger-dialog')).toHaveTextContent(
      'Ändern kannst du das später unter „Dein Link“.',
    );
  });

  it('leads from the question about messengers to the texts', async () => {
    serveProfile({ stored });
    server.use(
      http.patch(BASE, () =>
        refusal(409, 'identity.text_hints', [
          { field: 'bio', hint: 'address', digest: 'd', reason: '', code: '' },
        ]),
      ),
    );
    const user = await open();
    await waitFor(() => expect(screen.getByTestId('identity-share')).toBeEnabled());
    await click(user, 'identity-share');
    await user.click(await screen.findByTestId('identity-messenger-yes'));
    await user.click(await screen.findByTestId('identity-hints-change'));
    expect(await screen.findByTestId('identity-edit-because')).toHaveTextContent(
      'In Messengern erscheint weiter nur der Link.',
    );
    await waitFor(() => expect(screen.queryByTestId('identity-messenger-dialog')).toBeNull());
    expect(writeText).not.toHaveBeenCalled();
  });

  it('shares the plain link without the permission', async () => {
    const world = serveProfile({ stored });
    const share = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'share', { configurable: true, value: share });
    const user = await open();
    await user.click(await screen.findByTestId('identity-share'));
    await user.click(await screen.findByTestId('identity-messenger-no'));
    await waitFor(() => expect(share).toHaveBeenCalledWith({ title: 'Das ist Mona', url: LINK }));
    expect(world.calls).toEqual([]);
    expect(writeText).not.toHaveBeenCalled();
  });

  it.each([
    ['AbortError', 0],
    ['NotAllowedError', 1],
  ])(
    'copies instead when sharing fails, not when somebody closes it (%s)',
    async (name, copies) => {
      serveProfile({
        stored: identity({ visibility: 'public', effective_visibility: 'public' }),
      });
      const share = vi.fn().mockRejectedValue(new DOMException('', name));
      Object.defineProperty(navigator, 'share', { configurable: true, value: share });
      const user = await open();
      await user.click(await screen.findByTestId('identity-share'));
      await waitFor(() => expect(share).toHaveBeenCalled());
      await waitFor(() => expect(writeText).toHaveBeenCalledTimes(copies));
    },
  );

  it('shows the link to copy by hand when the browser lets nobody copy', async () => {
    serveProfile({ stored });
    writeText.mockRejectedValue(new Error('denied'));
    document.execCommand = vi.fn().mockReturnValue(false);
    const user = await open();
    await user.click(await screen.findByTestId('identity-copy-link'));
    expect(await screen.findByTestId('identity-copy-failed')).toHaveTextContent(
      'Markiere den Link',
    );
    expect(screen.queryByText('Link kopiert')).toBeNull();
  });
});

describe('hide, archive and delete are three things (acceptance-4)', () => {
  const stored = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });
  const confirm = (user: User) => user.click(screen.getByTestId('confirm-dialog-confirm'));

  it('hides in front, with a way back', async () => {
    const world = serveProfile({ stored });
    const user = await open();
    expect(screen.getByTestId('identity-card')).toHaveTextContent(
      'Du kannst das jederzeit rückgängig machen.',
    );
    await click(user, 'identity-hide');
    await confirm(user);
    await waitFor(() =>
      expect(screen.getByTestId('identity-level-chip')).toHaveTextContent('Nur in diesem Garten'),
    );
    expect(world.calls).toEqual([
      {
        method: 'PUT',
        part: 'visibility',
        body: { visibility: 'internal', allow_indexing: false, confirm_hints: [] },
      },
    ]);
  });

  it('archives and takes it out again', async () => {
    const world = serveProfile({ stored });
    const user = await open();
    await click(user, 'identity-more');
    await click(user, 'identity-archive');
    await confirm(user);
    expect(await screen.findByTestId('identity-archive-banner')).toBeVisible();
    await user.click(await screen.findByTestId('identity-unarchive'));
    await waitFor(() => expect(screen.queryByTestId('identity-archive-banner')).toBeNull());
    expect(world.calls.map((call) => call.body.status)).toEqual(['archived', 'active']);
  });

  it('is not for a grower to delete', async () => {
    serveProfile({ stored });
    const user = await open('grower');
    await click(user, 'identity-more');
    expect(screen.getByTestId('identity-delete')).toBeDisabled();
    expect(screen.getByText('Löschen kann nur die Leitung dieses Gartens.')).toBeVisible();
  });

  it('deletes for the lead, after the address and the confirmation of who it is', async () => {
    server.use(
      http.get('/api/v1/users/me/providers', () =>
        HttpResponse.json([{ key: 'l', provider: 'local', provider_email: null }]),
      ),
    );
    const world = serveProfile({ stored });
    const user = await open('lead');
    await click(user, 'identity-more');
    await click(user, 'identity-delete');
    const dialog = await screen.findByTestId('identity-delete-dialog');
    expect(dialog).toHaveTextContent('Die Pflanze, ihre Fotos und ihr Verlauf bleiben.');
    expect(dialog).toHaveTextContent('Was im Verlauf freigegeben ist, ist es danach nicht mehr.');
    expect(screen.getByTestId('identity-delete-hide-instead')).toBeVisible();
    const button = screen.getByTestId('identity-delete-confirm');
    const password = await waitFor(() => {
      const field = dialog.querySelector<HTMLInputElement>('input[type="password"]');
      expect(field).not.toBeNull();
      return field!;
    });
    await user.type(password, 'pw');
    const echo = within(screen.getByTestId('identity-delete-confirm-input')).getByRole('textbox');
    await user.type(echo, 'mona');
    expect(button).toBeDisabled();
    await user.type(echo, '-monstera');
    expect(button).toBeEnabled();
    await user.click(button);
    expect(await screen.findByTestId('identity-empty-state')).toBeVisible();
    expect(world.calls).toEqual([
      {
        method: 'DELETE',
        part: 'delete',
        body: { confirm_slug: 'mona-monstera', current_password: 'pw' },
      },
    ]);
  });

  it('asks in light mode for the address only', async () => {
    mode.light = true;
    const world = serveProfile({ stored });
    const user = await open('lead');
    await click(user, 'identity-more');
    await click(user, 'identity-delete');
    const dialog = await screen.findByTestId('identity-delete-dialog');
    expect(dialog.querySelector('input[type="password"]')).toBeNull();
    const button = screen.getByTestId('identity-delete-confirm');
    expect(button).toBeDisabled();
    await user.type(
      within(screen.getByTestId('identity-delete-confirm-input')).getByRole('textbox'),
      'mona-monstera',
    );
    await user.click(button);
    expect(await screen.findByTestId('identity-empty-state')).toBeVisible();
    expect(world.calls[0].body).toEqual({ confirm_slug: 'mona-monstera' });
  });

  it('offers to hide instead from inside the dialog', async () => {
    const world = serveProfile({ stored });
    const user = await open('lead');
    await click(user, 'identity-more');
    await click(user, 'identity-delete');
    await user.click(await screen.findByTestId('identity-delete-hide-instead'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(world.calls.map((call) => call.part)).toEqual(['visibility']));
  });

  it('reads again what is stored when somebody else was faster', async () => {
    const world = serveProfile({ stored });
    const user = await open('lead');
    await click(user, 'identity-hide');
    world.refusals = [MISSING()];
    world.stored = null;
    await confirm(user);
    expect(await screen.findByTestId('identity-empty-state')).toBeVisible();
    expect(await screen.findByText(/inzwischen geändert oder gelöscht/)).toBeVisible();
  });
});

describe('address and link', () => {
  const stored = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });

  async function openAddress(world: Parameters<typeof serveProfile>[0] = {}) {
    const served = serveProfile({ stored, ...world });
    const user = await open();
    await click(user, 'identity-more');
    await click(user, 'identity-change-address');
    const field = await screen.findByTestId('identity-slug-input');
    const save = async (address: string) => {
      await user.clear(field);
      await user.type(field, address);
      await click(user, 'identity-address-save');
    };
    return { served, user, field, save };
  }

  it.each([
    ['ab', 'Zu kurz'],
    ['-mona', 'Nur Kleinbuchstaben'],
    ['Mona!', 'Nur Kleinbuchstaben'],
    ['mona--lisa', 'Nur Kleinbuchstaben'],
    ['m'.repeat(41), 'Zu lang'],
  ])('tells what is wrong with "%s" without asking the server', async (address, text) => {
    const { served, save } = await openAddress();
    await save(address);
    expect(screen.getByTestId('identity-address-error')).toHaveTextContent(text);
    expect(served.calls).toEqual([]);
  });

  it('offers three free ones when it is taken', async () => {
    const { served, user, field, save } = await openAddress({
      refusals: [
        refusal(409, 'identity.slug_taken', [
          {
            field: 'public_slug',
            reason: '',
            code: '',
            suggestions: ['mona-2', 'mona-3', 'mona-4'],
          },
        ]),
      ],
    });
    await save('mona');
    expect(await screen.findByTestId('identity-address-error')).toHaveTextContent(
      'Diese Adresse ist schon vergeben',
    );
    const free = within(screen.getByTestId('identity-address-suggestions')).getAllByRole('button');
    expect(free.map((chip) => chip.textContent)).toEqual(['mona-2', 'mona-3', 'mona-4']);
    await user.click(free[1]);
    expect(field).toHaveValue('mona-3');
    await user.click(
      within(screen.getByTestId('identity-slug-mode-invalidate')).getByRole('radio'),
    );
    await click(user, 'identity-address-save');
    await waitFor(() =>
      expect(served.calls[served.calls.length - 1]?.body).toEqual({
        public_slug: 'mona-3',
        old_slug_mode: 'invalidate',
      }),
    );
  });

  it('says from when on it can be changed again', async () => {
    const { save } = await openAddress({
      refusals: [refusal(429, 'identity.slug_change_limit', [], { 'Retry-After': '86400' })],
    });
    await save('mona-im-flur');
    const tomorrow = new Date(Date.now() + 86_400_000);
    expect(await screen.findByTestId('identity-address-error')).toHaveTextContent(
      new RegExp(`Ab .*${tomorrow.getFullYear()}.* geht es wieder`),
    );
  });

  it('warns before the link is renewed, and then shows the new one', async () => {
    const world = serveProfile({ stored });
    const user = await open();
    await screen.findByTestId('identity-copy-link');
    await click(user, 'identity-more');
    await click(user, 'identity-link-rotate');
    expect(screen.getByTestId('confirm-dialog')).toHaveTextContent(
      'Der bisherige Link funktioniert dann nicht mehr',
    );
    // The answer has the new one: that it cannot be read again must not matter.
    server.use(http.get(`${BASE}/share-link`, NO_ANSWER));
    await user.click(screen.getByTestId('confirm-dialog-confirm'));
    await waitFor(() =>
      expect(within(screen.getByTestId('identity-link-url')).getByRole('textbox')).toHaveValue(
        `${LINK}-new`,
      ),
    );
    expect(world.calls.map((call) => call.part)).toEqual(['rotate']);
  });

  it('promises no new link while nobody could open it', async () => {
    serveProfile({
      stored: {
        ...stored,
        effective_visibility: 'internal',
        visibility_restriction: 'not_confirmed',
      },
    });
    const user = await open();
    await click(user, 'identity-more');
    await click(user, 'identity-link-rotate');
    await click(user, 'confirm-dialog-confirm');
    expect(await screen.findByText('Der alte Link funktioniert nicht mehr.')).toBeVisible();
  });
});

describe('a change nobody answered', () => {
  const stored = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });
  /** Saves the level, if at all, and does not say so. */
  const level504 = (world: ReturnType<typeof serveProfile>, saved: boolean) =>
    server.use(
      http.put(`${BASE}/visibility`, async ({ request }) => {
        const { visibility } = (await request.json()) as { visibility: 'internal' | 'unlisted' };
        if (saved && world.stored)
          world.stored = { ...world.stored, visibility, effective_visibility: visibility };
        return NO_ANSWER();
      }),
    );

  it('goes on in the wizard when the level was saved all the same', async () => {
    const world = serveProfile();
    level504(world, true);
    const user = await open();
    await toPreview(user, 'unlisted');
    await click(user, 'identity-copy-link');
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(LINK));
    expect(chip()).toHaveTextContent('Jeder mit dem Link');
    expect(screen.queryByTestId('identity-notice')).toBeNull();
  });

  it('names the saved level when it was not', async () => {
    const world = serveProfile();
    level504(world, false);
    const user = await open();
    await toPreview(user, 'unlisted');
    await click(user, 'identity-copy-link');
    expect(await screen.findByTestId('identity-notice')).toHaveTextContent(
      'Es kam keine eindeutige Antwort, deshalb haben wir nachgesehen. Kommt deine Änderung noch verspätet an, kann sich das hier gleich ändern. Gewählt ist im Moment: Nur in diesem Garten.',
    );
    expect(writeText).not.toHaveBeenCalled();
  });

  it('says that it does not know when nobody can look, and looks again', async () => {
    const world = serveProfile();
    const user = await open();
    await toPreview(user, 'unlisted');
    level504(world, true);
    let isDown = true;
    server.use(http.get(BASE, () => (isDown ? NO_ANSWER() : undefined)));
    await click(user, 'identity-copy-link');
    expect(await screen.findByTestId('identity-notice')).toHaveTextContent(
      'Vielleicht können andere das Profil sehen.',
    );
    expect(chip()).toHaveTextContent('Nicht sicher');
    expect(screen.getByTestId('identity-card')).not.toHaveTextContent('Nur in diesem Garten');
    isDown = false;
    await click(user, 'identity-look-again');
    await waitFor(() => expect(chip()).toHaveTextContent('Jeder mit dem Link'));
    expect(screen.getByTestId('identity-notice')).toHaveTextContent(
      'Gewählt ist im Moment: Jeder mit dem Link.',
    );
  });

  it.each(['hide', 'level'] as const)('is looked up after it on the card too (%s)', async (way) => {
    const world = serveProfile({ stored });
    level504(world, true);
    const user = await open();
    if (way === 'hide') {
      await click(user, 'identity-hide');
      await click(user, 'confirm-dialog-confirm');
    } else {
      await click(user, 'identity-change-level');
      await user.click(level('internal'));
      await click(user, 'identity-level-save');
    }
    expect(await screen.findByTestId('identity-notice')).toHaveTextContent(
      'Gewählt ist im Moment: Nur in diesem Garten.',
    );
    expect(chip()).toHaveTextContent('Nur in diesem Garten');
    await waitFor(() => expect(screen.queryByTestId('identity-level-dialog')).toBeNull());
  });

  it('offers no link to pass on while it does not know', async () => {
    serveProfile({ stored });
    const user = await open();
    await waitFor(() => expect(linkField()).toHaveValue(LINK));
    server.use(http.put(`${BASE}/visibility`, NO_ANSWER), http.get(BASE, NO_ANSWER));
    await click(user, 'identity-hide');
    await click(user, 'confirm-dialog-confirm');
    await waitFor(() => expect(chip()).toHaveTextContent('Nicht sicher'));
    expect(screen.queryByTestId('identity-link')).toBeNull();
    expect(screen.getByTestId('identity-card')).not.toHaveTextContent(/So s(eh|ieht)|So würde/);
  });

  it('still offers to hide a profile that may be live', async () => {
    const world = serveProfile();
    const user = await open();
    await toPreview(user, 'unlisted');
    level504(world, true);
    let isDown = true;
    server.use(http.get(BASE, () => (isDown ? NO_ANSWER() : undefined)));
    await click(user, 'identity-copy-link');
    await screen.findByTestId('identity-notice');
    isDown = false;
    await click(user, 'identity-hide');
    await click(user, 'confirm-dialog-confirm');
    await waitFor(() => expect(chip()).toHaveTextContent('Nur in diesem Garten'));
    expect(world.stored?.visibility).toBe('internal');
  });

  it('says that the old link may still work when the address was not answered', async () => {
    serveProfile({ stored });
    const user = await open();
    server.use(http.put(`${BASE}/slug`, NO_ANSWER));
    await click(user, 'identity-more');
    await click(user, 'identity-change-address');
    await user.type(await screen.findByTestId('identity-slug-input'), '-neu');
    await click(user, 'identity-address-save');
    expect(await screen.findByTestId('identity-notice')).toHaveTextContent(
      'Der bisherige Link funktioniert vielleicht noch.',
    );
    expect(screen.getByTestId('identity-look-again')).toBeVisible();
  });

  it('keeps what was typed into the texts, and looks when the dialog is left', async () => {
    const world = serveProfile({ stored });
    const user = await open();
    server.use(
      http.patch(BASE, () => {
        world.stored = { ...stored, display_name: 'Greta', updated_at: 'later' };
        return NO_ANSWER();
      }),
    );
    await click(user, 'identity-edit');
    const dialog = await screen.findByTestId('identity-edit-dialog');
    const name = within(dialog).getByRole('textbox', { name: /^Name/ });
    await user.clear(name);
    await user.type(name, 'Greta');
    await click(user, 'form-submit-button');
    expect(await screen.findByTestId('identity-edit-error')).toHaveTextContent(
      'Vielleicht ist schon alles gespeichert.',
    );
    expect(name).toHaveValue('Greta');
    await user.click(within(dialog).getByRole('button', { name: 'Abbrechen' }));
    const discard = screen.queryByTestId('confirm-dialog-confirm');
    if (discard) await user.click(discard);
    expect(await screen.findByTestId('identity-notice')).toHaveTextContent('nachgesehen');
    expect(
      within(screen.getByTestId('identity-card')).getAllByRole('heading', { name: 'Greta' })[0],
    ).toBeVisible();
  });

  it('sends a text again that was taken back after a try without an answer', async () => {
    const world = serveProfile({ stored });
    const user = await open();
    const sent: Record<string, unknown>[] = [];
    let isDown = true;
    server.use(
      http.patch(BASE, async ({ request }) => {
        const changes = (await request.json()) as Record<string, unknown>;
        sent.push(changes);
        world.stored = { ...world.stored!, ...changes };
        return isDown ? NO_ANSWER() : HttpResponse.json(world.stored);
      }),
    );
    await click(user, 'identity-edit');
    const dialog = await screen.findByTestId('identity-edit-dialog');
    const origin = within(dialog).getByRole('textbox', { name: /Herkunft|Woher/ });
    const before = (origin as HTMLInputElement).value;
    await user.type(origin, ' Gartenweg 3');
    await click(user, 'form-submit-button');
    await screen.findByTestId('identity-edit-error');
    isDown = false;
    await user.clear(origin);
    if (before) await user.type(origin, before);
    await click(user, 'form-submit-button');
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]).toMatchObject({ origin_text: before || null });
    expect(world.stored?.origin_text).toBe(before || null);
  });

  it('leads to the heading when hiding worked all the same', async () => {
    const world = serveProfile({ stored });
    level504(world, true);
    const user = await open();
    await click(user, 'identity-hide');
    await click(user, 'confirm-dialog-confirm');
    await waitFor(() => expect(chip()).toHaveTextContent('Nur in diesem Garten'));
    await waitFor(() => expect(screen.getAllByRole('heading', { name: 'Mona' })[0]).toHaveFocus());
  });
});

describe('a profile somebody else deleted meanwhile', () => {
  const stored = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });
  const more = async (user: User, action: string) => {
    await click(user, 'identity-more');
    await click(user, action);
  };

  it.each<[string, (user: User) => Promise<void>]>([
    [
      'level',
      async (user) => {
        await click(user, 'identity-change-level');
        await user.click(level('internal'));
        await click(user, 'identity-level-save');
      },
    ],
    [
      'address',
      async (user) => {
        await more(user, 'identity-change-address');
        await user.type(await screen.findByTestId('identity-slug-input'), '-neu');
        await click(user, 'identity-address-save');
      },
    ],
    [
      'texts',
      async (user) => {
        await click(user, 'identity-edit');
        const dialog = await screen.findByTestId('identity-edit-dialog');
        await user.type(within(dialog).getByLabelText('Herkunft'), 'Oma');
        await click(user, 'form-submit-button');
      },
    ],
    [
      'deletion',
      async (user) => {
        await more(user, 'identity-delete');
        const echo = await screen.findByTestId('identity-delete-confirm-input');
        await user.type(within(echo).getByRole('textbox'), 'mona-monstera');
        await click(user, 'identity-delete-confirm');
      },
    ],
  ])('is not shown any longer once the server said so (%s)', async (_, change) => {
    mode.light = true;
    const world = serveProfile({ stored });
    const user = await open('lead');
    world.stored = null;
    server.use(
      http.put(`${BASE}/visibility`, MISSING),
      http.put(`${BASE}/slug`, MISSING),
      http.patch(BASE, MISSING),
      http.delete(BASE, MISSING),
    );
    await change(user);
    expect(await screen.findByTestId('identity-empty-state')).toBeVisible();
    expect(screen.getByTestId('identity-notice')).toHaveTextContent(
      'Das Profil wurde inzwischen geändert oder gelöscht. Hier steht jetzt der neue Stand.',
    );
  });
});

describe('a link that leads nowhere any more', () => {
  const stored = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });

  async function renew(answer: () => Promise<Response>) {
    serveProfile({ stored });
    server.use(http.post(`${BASE}/link/rotate`, answer));
    const user = await open();
    await waitFor(() => expect(linkField()).toHaveValue(LINK));
    await click(user, 'identity-more');
    await click(user, 'identity-link-rotate');
    await click(user, 'confirm-dialog-confirm');
    return user;
  }

  it('is gone while it is renewed', async () => {
    let finish = () => {};
    const waiting = new Promise<void>((resolve) => (finish = resolve));
    await renew(async () => {
      await waiting;
      return HttpResponse.json({ url: `${LINK}-new`, og_preview_enabled: false });
    });
    await waitFor(() => expect(linkField()).toHaveValue(''));
    expect(screen.getByTestId('identity-copy-link')).toBeDisabled();
    expect(screen.queryByTestId('identity-open-profile')).toBeNull();
    expect(screen.queryByTestId('identity-no-link')).toBeNull();
    finish();
    await waitFor(() => expect(linkField()).toHaveValue(`${LINK}-new`));
  });

  it('is not shown again when renewing was not answered', async () => {
    await renew(async () => {
      server.use(
        http.get(`${BASE}/share-link`, () =>
          HttpResponse.json({ url: `${LINK}-renewed`, og_preview_enabled: false }),
        ),
      );
      return NO_ANSWER();
    });
    await waitFor(() => expect(linkField()).toHaveValue(`${LINK}-renewed`));
    expect(await screen.findByTestId('identity-notice')).toBeVisible();
  });

  it('is fetched when the profile changed while it was renewed', async () => {
    let finish = () => {};
    const waiting = new Promise<void>((resolve) => (finish = resolve));
    const user = await renew(async () => {
      await waiting;
      return HttpResponse.json({ url: `${LINK}-new`, og_preview_enabled: false });
    });
    await waitFor(() => expect(linkField()).toHaveValue(''));
    let read = 0;
    server.use(
      http.get(`${BASE}/share-link`, () => {
        read += 1;
        return HttpResponse.json({ url: LINK, og_preview_enabled: true });
      }),
    );
    await user.click(within(screen.getByTestId('identity-messenger-switch')).getByRole('switch'));
    await waitFor(() =>
      expect(
        within(screen.getByTestId('identity-messenger-switch')).getByRole('switch'),
      ).toBeChecked(),
    );
    await waitFor(() => expect(read).toBe(1));
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(linkField()).toHaveValue('');
    server.use(
      http.get(`${BASE}/share-link`, () =>
        HttpResponse.json({ url: `${LINK}-new`, og_preview_enabled: true }),
      ),
    );
    finish();
    await waitFor(() => expect(linkField()).toHaveValue(`${LINK}-new`));
  });

  it('offers to try again when it could not be read', async () => {
    serveProfile({ stored });
    let isDown = true;
    server.use(http.get(`${BASE}/share-link`, () => (isDown ? NO_ANSWER() : undefined)));
    const user = await open();
    const failed = await screen.findByTestId('identity-link-failed');
    expect(screen.queryByTestId('identity-no-link')).toBeNull();
    expect(screen.getByTestId('identity-copy-link')).toBeDisabled();
    isDown = false;
    await user.click(within(failed).getByRole('button', { name: 'Erneut versuchen' }));
    await waitFor(() => expect(linkField()).toHaveValue(LINK));
  });
});

describe('the focus goes to the heading when the button pressed is gone', () => {
  const stored = identity({ visibility: 'unlisted', effective_visibility: 'unlisted' });
  const heading = (name: string) => screen.getAllByRole('heading', { name })[0];

  it.each<[string, Partial<PlantIdentity>, string[]]>([
    ['hide', {}, ['identity-hide', 'confirm-dialog-confirm']],
    ['archive', {}, ['identity-more', 'identity-archive', 'confirm-dialog-confirm']],
    ['unarchive', { status: 'archived' }, ['identity-more', 'identity-unarchive']],
    ['resume', { status: 'paused' }, ['identity-resume']],
    [
      'confirm',
      { effective_visibility: 'internal', visibility_restriction: 'not_confirmed' },
      ['identity-confirm-level'],
    ],
  ])('%s', async (_, changes, steps) => {
    const world = serveProfile({ stored: { ...stored, ...changes } });
    const user = await open();
    for (const step of steps) await user.click(await screen.findByTestId(step));
    await waitFor(() => expect(world.calls).toHaveLength(1));
    await waitFor(() => expect(heading('Mona')).toHaveFocus());
  });

  it('after deleting, and after trying again', async () => {
    mode.light = true;
    const world = serveProfile({ stored });
    let isDown = true;
    server.use(http.get(BASE, () => (isDown ? NO_ANSWER() : undefined)));
    const user = await open('lead');
    isDown = false;
    await user.click(screen.getByRole('button', { name: 'Erneut versuchen' }));
    await screen.findByTestId('identity-card');
    expect(heading('Mona')).toHaveFocus();
    await click(user, 'identity-more');
    await click(user, 'identity-delete');
    const echo = await screen.findByTestId('identity-delete-confirm-input');
    await user.type(within(echo).getByRole('textbox'), 'mona-monstera');
    await click(user, 'identity-delete-confirm');
    await screen.findByTestId('identity-empty-state');
    expect(world.stored).toBeNull();
    expect(heading('Gib Mona ein Profil')).toHaveFocus();
  });
});

describe('the level dialog', () => {
  const stored = identity();

  it('offers no wider level for a blocked profile, and says why', async () => {
    serveProfile({ stored: identity({ status: 'suspended', status_reason: 'operator' }) });
    const user = await open();
    await click(user, 'identity-change-level');
    const choice = await screen.findByTestId('identity-level-dialog');
    expect(within(choice).getByTestId('identity-level-restricted')).toHaveTextContent('gesperrt');
    expect(level('unlisted')).toBeDisabled();
    expect(level('internal')).toBeEnabled();
  });

  it('leads to the texts, and says that the level is the old one', async () => {
    serveProfile({
      stored,
      refusals: [
        refusal(409, 'identity.text_hints', [
          { field: 'display_name', hint: 'person_name', digest: 'd', reason: '', code: '' },
        ]),
      ],
    });
    const user = await open();
    await click(user, 'identity-change-level');
    await user.click(level('unlisted'));
    await click(user, 'identity-level-save');
    await user.click(await screen.findByTestId('identity-hints-change'));
    expect(await screen.findByTestId('identity-edit-because')).toHaveTextContent(
      'Die Stufe ist noch die alte.',
    );
    await waitFor(() => expect(screen.queryByTestId('identity-level-dialog')).toBeNull());
    expect(chip()).toHaveTextContent('Nur in diesem Garten');
  });

  it('asks before a choice is thrown away, and not without one', async () => {
    serveProfile({ stored });
    const user = await open();
    await click(user, 'identity-change-level');
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByTestId('identity-level-dialog')).toBeNull());
    await click(user, 'identity-change-level');
    await user.click(level('unlisted'));
    await user.keyboard('{Escape}');
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(screen.queryByTestId('identity-level-dialog')).toBeNull());
    expect(chip()).toHaveTextContent('Nur in diesem Garten');
  });

  it('saves nothing without a connection, and says why', async () => {
    const world = serveProfile({ stored });
    const user = await open();
    await click(user, 'identity-change-level');
    await user.click(level('unlisted'));
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => void window.dispatchEvent(new Event('offline')));
    expect(screen.getByTestId('identity-level-save')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('identity-level-dialog')).toHaveTextContent(
      'Netzwerkverbindung erforderlich',
    );
    await click(user, 'identity-level-save');
    expect(world.calls).toEqual([]);
  });
});

describe('editing', () => {
  it('sends only what was changed, and says who sees the title picture', async () => {
    const world = serveProfile({ stored: identity({ bio: 'Alt', origin_text: 'Oma' }) });
    const user = await open();
    await click(user, 'identity-edit');
    const dialog = await screen.findByTestId('identity-edit-dialog');
    const header = await screen.findByTestId('identity-edit-header');
    expect(header).toHaveTextContent('Jeder, der das Profil sieht, sieht auch dieses Bild ganz.');
    await user.click(within(header).getByRole('button', { name: 'Foto 2' }));
    await user.clear(within(dialog).getByLabelText('Herkunft'));
    const bio = within(dialog).getByLabelText('Beschreibung');
    await user.clear(bio);
    await user.type(bio, 'Neu');
    await click(user, 'form-submit-button');
    await waitFor(() => expect(world.calls).toHaveLength(1));
    expect(world.calls[0].body).toEqual({
      bio: 'Neu',
      origin_text: null,
      header_attachment_id: 'second-photo',
      confirm_hints: [],
    });
    await waitFor(() => expect(screen.queryByTestId('identity-edit-dialog')).toBeNull());
  });

  it('refuses a link that is no https address', async () => {
    const world = serveProfile({ stored: identity() });
    const user = await open();
    await click(user, 'identity-edit');
    await user.click(await screen.findByTestId('identity-link-add'));
    await user.type(screen.getByLabelText(/Beschriftung/), 'Blog');
    await user.type(screen.getByLabelText(/Internetadresse/), 'http://blog.example');
    await click(user, 'form-submit-button');
    expect(await screen.findByText(/vollständige Adresse/)).toBeVisible();
    expect(world.calls).toEqual([]);
  });
});
