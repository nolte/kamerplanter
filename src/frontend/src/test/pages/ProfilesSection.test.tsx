import { screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import i18n from 'i18next';
import { renderWithProviders } from '../helpers';
import ProfilesSection from '@/pages/pflanzen/ProfilesSection';
import type { NutrientProfile, RequirementProfile } from '@/api/types';
import userEvent from '@testing-library/user-event';
import { ApiError } from '@/api/errors';

// ProfilesSection loads its data via the phases API on mount. Mock the module so
// each test controls exactly which nutrient profile the E7/E8 guidance renders.
vi.mock('@/api/endpoints/phases', () => ({
  getRequirementProfile: vi.fn(),
  getNutrientProfile: vi.fn(),
  generateDefaultProfiles: vi.fn(),
  updateRequirementProfile: vi.fn(),
  createNutrientProfile: vi.fn(),
}));

import {
  getRequirementProfile,
  getNutrientProfile,
  updateRequirementProfile,
} from '@/api/endpoints/phases';

const mockGetReq = vi.mocked(getRequirementProfile);
const mockGetNut = vi.mocked(getNutrientProfile);

/** The API's answer for a phase without that profile: 404, the normal "none" case. */
function notFound(): ApiError {
  return new ApiError(
    { error_id: 'e', error_code: 'ENTITY_NOT_FOUND', message: 'not found', details: [], timestamp: '', path: '/', method: 'GET' },
    404,
  );
}

/** Minimal but type-complete NutrientProfile with overridable guidance fields. */
function makeNutrientProfile(overrides: Partial<NutrientProfile> = {}): NutrientProfile {
  return {
    key: 'nut-1',
    phase_key: 'phase-flowering',
    npk_ratio: [1, 3, 2],
    target_ec_ms: 1.6,
    target_ph: 6.2,
    calcium_ppm: null,
    magnesium_ppm: null,
    micro_nutrients: {},
    feed: true,
    micros_available: true,
    ph_note: undefined,
    created_at: null,
    updated_at: null,
    ...overrides,
  };
}

describe('ProfilesSection — E7/E8 nutrient guidance', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // No requirement profile: keeps the render focused on the nutrient card while
    // still yielding hasProfiles === true so the card is shown.
    mockGetReq.mockRejectedValue(notFound());
  });

  it('renders the pH-lockout warning alert with the ph_note when micros are unavailable', async () => {
    const phNote = 'pH 6.5 liegt oberhalb des Zielbereichs — Eisen wird blockiert.';
    mockGetNut.mockResolvedValue(
      makeNutrientProfile({ micros_available: false, ph_note: phNote }),
    );

    renderWithProviders(
      <ProfilesSection phaseKey="phase-flowering" phaseName="Blüte" />,
    );

    // The MUI Alert severity="warning" exposes role="alert".
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(i18n.t('pages.profiles.microLockoutTitle'));
    expect(alert).toHaveTextContent(i18n.t('pages.profiles.microLockoutIntro'));
    expect(alert).toHaveTextContent(phNote);
  });

  it('omits the pH-lockout warning when micros are available', async () => {
    mockGetNut.mockResolvedValue(
      makeNutrientProfile({ micros_available: true }),
    );

    renderWithProviders(
      <ProfilesSection phaseKey="phase-flowering" phaseName="Blüte" />,
    );

    // Wait for the nutrient card to finish loading (npk_ratio row is always shown).
    await screen.findByText(i18n.t('pages.profiles.npkRatio'));

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(
      screen.queryByText(i18n.t('pages.profiles.microLockoutTitle')),
    ).not.toBeInTheDocument();
  });

  it('renders the no-feed chip when the phase is not fed (feed === false)', async () => {
    mockGetNut.mockResolvedValue(
      makeNutrientProfile({ feed: false }),
    );

    renderWithProviders(
      <ProfilesSection phaseKey="phase-flush" phaseName="Flush" />,
    );

    expect(
      await screen.findByText(i18n.t('pages.profiles.noFeed')),
    ).toBeInTheDocument();
  });

  it('omits the no-feed chip when the phase is fed (feed === true)', async () => {
    mockGetNut.mockResolvedValue(
      makeNutrientProfile({ feed: true }),
    );

    renderWithProviders(
      <ProfilesSection phaseKey="phase-veg" phaseName="Vegetativ" />,
    );

    await screen.findByText(i18n.t('pages.profiles.npkRatio'));

    await waitFor(() => {
      expect(
        screen.queryByText(i18n.t('pages.profiles.noFeed')),
      ).not.toBeInTheDocument();
    });
  });
});

function makeRequirementProfile(overrides: Partial<RequirementProfile> = {}): RequirementProfile {
  return {
    key: 'req-1',
    phase_key: 'phase-flowering',
    light_ppfd_target: 600,
    photoperiod_hours: 12,
    light_spectrum: {},
    temperature_day_c: 26,
    temperature_night_c: 20,
    humidity_day_percent: 50,
    humidity_night_percent: 55,
    vpd_target_kpa: 1.2,
    co2_ppm: null,
    irrigation_frequency_days: 1,
    irrigation_volume_ml_per_plant: 250,
    created_at: null,
    updated_at: null,
    ...overrides,
  };
}

/** #2857: the light hours are shown with where they came from, in words. */
describe('ProfilesSection — origin of the light hours', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockGetNut.mockRejectedValue(notFound());
  });

  it.each([
    ['sourced', 'enums.photoperiodSource.sourced'],
    ['generated', 'enums.photoperiodSource.generated'],
    ['default', 'enums.photoperiodSource.default'],
  ] as const)('names the origin %s next to the hours', async (source, key) => {
    mockGetReq.mockResolvedValue(makeRequirementProfile({ photoperiod_source: source }));

    renderWithProviders(<ProfilesSection phaseKey="phase-flowering" phaseName="Blüte" />);

    const detail = await screen.findByTestId('profile-photoperiod-source');
    expect(detail).toHaveTextContent(i18n.t(key));
    expect(i18n.t(key)).not.toBe(key);
    expect(screen.getByText('12 h')).toBeInTheDocument();
  });

  it.each([null, undefined])('says the origin is unknown for a profile from before the provenance (%s)', async (source) => {
    mockGetReq.mockResolvedValue(makeRequirementProfile({ photoperiod_source: source }));

    renderWithProviders(<ProfilesSection phaseKey="phase-flowering" phaseName="Blüte" />);

    expect(await screen.findByTestId('profile-photoperiod-source')).toHaveTextContent(
      i18n.t('pages.profiles.photoperiodSourceUnknown'),
    );
  });

  it.each(['generated', 'default', null] as const)('says what to do while the hours are not entered (%s)', async (source) => {
    mockGetReq.mockResolvedValue(makeRequirementProfile({ photoperiod_source: source }));

    renderWithProviders(<ProfilesSection phaseKey="phase-flowering" phaseName="Blüte" />);

    expect(await screen.findByTestId('profile-photoperiod-source-todo')).toHaveTextContent(
      i18n.t('pages.profiles.photoperiodSourceTodo'),
    );
  });

  it('asks for nothing once the hours are entered, nor from a reader who cannot edit', async () => {
    mockGetReq.mockResolvedValue(makeRequirementProfile({ photoperiod_source: 'sourced' }));
    const { unmount } = renderWithProviders(<ProfilesSection phaseKey="phase-flowering" phaseName="Blüte" />);
    await screen.findByTestId('profile-photoperiod-source');
    expect(screen.queryByTestId('profile-photoperiod-source-todo')).not.toBeInTheDocument();
    unmount();

    mockGetReq.mockResolvedValue(makeRequirementProfile({ photoperiod_source: 'generated' }));
    renderWithProviders(<ProfilesSection phaseKey="phase-flowering" phaseName="Blüte" readOnly />);
    await screen.findByTestId('profile-photoperiod-source');
    expect(screen.queryByTestId('profile-photoperiod-source-todo')).not.toBeInTheDocument();
  });
});

/** #3037: a failed read is not "no profile" — it offers no "generate defaults". */
describe('ProfilesSection — load failure vs. no profile', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('offers to generate the defaults only when neither profile exists (404)', async () => {
    mockGetReq.mockRejectedValue(notFound());
    mockGetNut.mockRejectedValue(notFound());
    renderWithProviders(<ProfilesSection phaseKey="phase-veg" phaseName="Vegetativ" />);

    expect(
      (await screen.findAllByRole('button', { name: i18n.t('pages.profiles.generateDefaults') })).length,
    ).toBeGreaterThan(0);
    expect(screen.queryByTestId('error-display')).toBeNull();
  });

  it('shows a failed read with a retry instead of "generate defaults", and the retry shows the profile', async () => {
    mockGetReq.mockRejectedValue(notFound());
    mockGetNut.mockRejectedValueOnce(new Error('boom')).mockResolvedValue(makeNutrientProfile());
    const user = userEvent.setup();
    renderWithProviders(<ProfilesSection phaseKey="phase-veg" phaseName="Vegetativ" />);

    await user.click(await screen.findByTestId('error-retry-button'));
    expect(screen.queryByRole('button', { name: i18n.t('pages.profiles.generateDefaults') })).toBeNull();
    expect(await screen.findByText(i18n.t('pages.profiles.npkRatio'))).toBeInTheDocument();
    expect(mockGetNut).toHaveBeenCalledTimes(2);
  });
});

/** #3417: a phase without a VPD target says so — no `null kPa`, and saving does not invent one. */
describe('ProfilesSection — phase without a VPD target', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockGetNut.mockRejectedValue(notFound());
    mockGetReq.mockResolvedValue(makeRequirementProfile({ vpd_target_kpa: null, irrigation_frequency_days: null }));
  });

  it('shows words instead of a number', async () => {
    renderWithProviders(<ProfilesSection phaseKey="phase-dormancy" phaseName="Winterruhe" />);

    expect(await screen.findByText(i18n.t('pages.profiles.vpdTargetNone'))).toBeInTheDocument();
    expect(i18n.t('pages.profiles.vpdTargetNone')).not.toBe('pages.profiles.vpdTargetNone');
    expect(screen.queryByText(/null/)).not.toBeInTheDocument();
  });

  it('keeps both fields empty when the profile is saved', async () => {
    const user = userEvent.setup();
    vi.mocked(updateRequirementProfile).mockResolvedValue(makeRequirementProfile());
    renderWithProviders(<ProfilesSection phaseKey="phase-dormancy" phaseName="Winterruhe" />);

    await user.click(await screen.findByTestId('edit-profiles-btn'));
    await user.click(await screen.findByRole('button', { name: i18n.t('common.save') }));

    await waitFor(() => expect(updateRequirementProfile).toHaveBeenCalledTimes(1));
    expect(vi.mocked(updateRequirementProfile).mock.calls[0][1]).toMatchObject({
      vpd_target_kpa: null,
      irrigation_frequency_days: null,
    });
  });
});
