import { cleanup, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { setActiveTenantSlug } from '@/api/client';

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useParams: () => ({ key: 'plant-1' }) };
});

import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { WAIT_BUDGET } from '../waitBudget';

/**
 * #3477: on a phase sequence the plant's phase key names a sequence entry. The page asked for the profiles of a
 * growth phase with that key and showed nothing - or the targets of a foreign phase that shares the key.
 */

const CLIMATE = {
  key: 'rp-1',
  phase_key: 'gp-veg',
  light_ppfd_target: 450,
  photoperiod_hours: 17,
  photoperiod_source: 'sourced',
  light_spectrum: {},
  temperature_day_c: 24,
  temperature_night_c: 19,
  humidity_day_percent: 61,
  humidity_night_percent: 66,
  vpd_target_kpa: 1.1,
  co2_ppm: null,
  irrigation_frequency_days: 2,
  irrigation_volume_ml_per_plant: 300,
  created_at: null,
  updated_at: null,
};
const NUTRIENTS = {
  key: 'np-1',
  phase_key: 'gp-veg',
  npk_ratio: [3, 1, 2],
  target_ec_ms: 1.4,
  target_ph: 6.1,
  calcium_ppm: null,
  magnesium_ppm: null,
  micro_nutrients: {},
  created_at: null,
  updated_at: null,
};

let askedByPhaseKey: string[];

function serve(climate: object | null, nutrients: object | null) {
  const plant = {
    key: 'plant-1',
    instance_id: 'TOM-001',
    species_key: 'sp-1',
    plant_name: 'Tomate',
    planted_on: '2026-05-01',
    removed_on: null,
    current_phase: 'vegetative',
    current_phase_key: 'entry-vegetative',
    created_at: '2026-05-01T00:00:00Z',
  };
  server.use(
    http.get('/api/v1/t/:tenant/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('/api/v1/species/:key', () =>
      HttpResponse.json({
        key: 'sp-1',
        scientific_name: 'Solanum lycopersicum',
        common_names: ['Tomate'],
        hardiness_zones: [],
        synonyms: [],
        direct_sow_months: [],
        harvest_months: [],
        bloom_months: [],
        propagation_configs: [],
        growing_periods: [],
      }),
    ),
    http.get('*/plant-instances/:key/phases/current', () =>
      HttpResponse.json({
        phase: 'vegetative',
        phase_key: 'entry-vegetative',
        days_in_phase: 12,
        next_phase: null,
        cycle_type: 'annual',
        cycle_number: 1,
        has_harvest_phase: true,
      }),
    ),
    http.get('*/plant-instances/:key/phases/history', () => HttpResponse.json([])),
    http.get('*/plant-instances/:key/phases/current/targets', () =>
      HttpResponse.json({
        phase: 'vegetative',
        phase_key: 'entry-vegetative',
        growth_phase_key: climate || nutrients ? 'gp-veg' : null,
        requirement_profile: climate,
        nutrient_profile: nutrients,
      }),
    ),
    // A foreign growth phase shares the entry's key: its targets must not appear.
    http.get('*/profiles/requirements/:phaseKey', ({ params }) => {
      askedByPhaseKey.push(String(params.phaseKey));
      return HttpResponse.json({ ...CLIMATE, photoperiod_hours: 9 });
    }),
    http.get('*/profiles/nutrients/:phaseKey', ({ params }) => {
      askedByPhaseKey.push(String(params.phaseKey));
      return HttpResponse.json({ ...NUTRIENTS, target_ec_ms: 9.9 });
    }),
  );
}

async function openPhases() {
  const user = userEvent.setup();
  renderWithProviders(<PlantInstanceDetailPage />);
  await user.click(await screen.findByTestId('phases-tab', {}, { timeout: WAIT_BUDGET }));
}

describe('PlantInstanceDetailPage — targets of the current phase', () => {
  beforeEach(async () => {
    askedByPhaseKey = [];
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
  });

  afterEach(() => cleanup());

  it('shows the climate and nutrient targets of a plant on a phase sequence', async () => {
    serve(CLIMATE, NUTRIENTS);
    await openPhases();

    expect(await screen.findByText('17 h', {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();
    expect(screen.getByText('1.4 mS/cm')).toBeInTheDocument();
    expect(screen.queryByText('9 h')).toBeNull();
    expect(askedByPhaseKey).toEqual([]);
  });

  it('says that the catalogue has no value and offers to generate nothing', async () => {
    serve(null, null);
    await openPhases();

    expect(
      await screen.findByText(
        'Für diese Phase gibt es im Katalog keine Klima- und Nährstoffziele.',
        {},
        { timeout: WAIT_BUDGET },
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: i18n.t('pages.profiles.generateDefaults') })).toBeNull();
    expect(screen.queryByTestId('edit-profiles-btn')).toBeNull();
  });

  it('names the half the catalogue lacks', async () => {
    serve(CLIMATE, null);
    await openPhases();

    const targets = await screen.findByTestId('plant-phase-targets', {}, { timeout: WAIT_BUDGET });
    expect(within(targets).getByText('17 h')).toBeInTheDocument();
    expect(
      within(targets).getByText('Für diese Phase gibt es im Katalog keine Nährstoffziele.'),
    ).toBeInTheDocument();
  });
});
