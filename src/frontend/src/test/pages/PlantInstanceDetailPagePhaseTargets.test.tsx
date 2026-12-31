import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { Provider } from 'react-redux';
import { MemoryRouter } from 'react-router-dom';
import i18n from 'i18next';
import { setActiveTenantSlug } from '@/api/client';

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useParams: () => ({ key: 'plant-1' }) };
});

import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';
import PlantPhaseTargets from '@/pages/pflanzen/PlantPhaseTargets';
import { gardenPhaseTargets } from '../gardenPhaseTargets';
import { createTestStore, renderWithProviders } from '../helpers';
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

const TARGETS_URL = '*/plant-instances/:key/phases/current/targets';

let askedByPhaseKey: string[];

function answer(climate: typeof CLIMATE | null, nutrients: object | null, phase = 'vegetative') {
  return {
    phase,
    phase_key: 'entry-vegetative',
    growth_phase_key: climate || nutrients ? 'gp-veg' : null,
    requirement_profile: climate,
    climate: gardenPhaseTargets(climate),
    nutrient_profile: nutrients,
  };
}

function serve(climate: typeof CLIMATE | null, nutrients: object | null, phase = 'vegetative') {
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
    http.get(TARGETS_URL, () => HttpResponse.json(answer(climate, nutrients, phase))),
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
    expect(screen.getByText('1,4 mS/cm')).toBeInTheDocument();
    expect(screen.queryByText('9 h')).toBeNull();
    expect(askedByPhaseKey).toEqual([]);
  });

  it('shows the catalogue profile when the answer carries no garden targets', async () => {
    serve(CLIMATE, null);
    server.use(
      http.get(TARGETS_URL, () => {
        // JSON drops an undefined field: the answer of a server that does not know the garden's targets.
        return HttpResponse.json({ ...answer(CLIMATE, null), climate: undefined });
      }),
    );
    await openPhases();

    const targets = await screen.findByTestId('plant-phase-targets', {}, { timeout: WAIT_BUDGET });
    expect(within(targets).getByText('17 h')).toBeInTheDocument();
    expect(within(targets).queryByText(i18n.t('pages.profiles.noCatalogueValue'))).toBeNull();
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

  it('leads from the missing values to the species', async () => {
    serve(null, null);
    await openPhases();

    const empty = await screen.findByTestId('plant-phase-targets', {}, { timeout: WAIT_BUDGET });
    expect(within(empty).getByRole('button', { name: 'Zur Art' })).toBeInTheDocument();
  });

  it('names the phase the targets belong to', async () => {
    // The targets were read after a phase change the rest of the page has not seen yet.
    serve(CLIMATE, NUTRIENTS, 'flowering');
    await openPhases();

    expect(
      await screen.findByRole('heading', { name: 'Blüte – Profil' }, { timeout: WAIT_BUDGET }),
    ).toBeInTheDocument();
  });

  it('keeps a heading for a phase without a definition', async () => {
    serve(null, null, '');
    await openPhases();

    expect(
      await screen.findByRole('heading', { name: 'Profil der aktuellen Phase' }, { timeout: WAIT_BUDGET }),
    ).toBeInTheDocument();
  });

  it('explains the technical terms', async () => {
    serve(CLIMATE, NUTRIENTS);
    await openPhases();

    const targets = await screen.findByTestId('plant-phase-targets', {}, { timeout: WAIT_BUDGET });
    for (const term of ['ppfd', 'photoperiod', 'rh', 'vpd', 'npk', 'ec', 'ph']) {
      expect(within(targets).getByTestId(`help-tooltip-icon-${term}`)).toBeInTheDocument();
    }
  });

  it('reports a failed load as an error, and the retry loads the targets', async () => {
    serve(CLIMATE, NUTRIENTS);
    let failing = true;
    server.use(
      http.get(TARGETS_URL, () =>
        failing
          ? HttpResponse.json({ error_code: 'INTERNAL_ERROR', message: 'boom' }, { status: 500 })
          : HttpResponse.json(answer(CLIMATE, NUTRIENTS)),
      ),
    );
    await openPhases();

    const retry = await screen.findByTestId('error-retry-button', {}, { timeout: WAIT_BUDGET });
    expect(screen.queryByText(i18n.t('pages.profiles.noCatalogueValue'))).toBeNull();
    expect(screen.queryByText('17 h')).toBeNull();

    failing = false;
    await userEvent.click(retry);

    expect(await screen.findByText('17 h', {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();
    expect(screen.queryByTestId('error-display')).toBeNull();
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Vegetativ – Profil' })).toHaveFocus());
  });

  it('ignores a late retry answer after the plant was switched', async () => {
    let releaseRetry = () => {};
    const retryHeld = new Promise<void>((resolve) => {
      releaseRetry = resolve;
    });
    let retryAnswered = false;
    let calls = 0;
    server.use(
      http.get(TARGETS_URL, async ({ params }) => {
        if (params.key === 'plant-2') return HttpResponse.json(answer({ ...CLIMATE, photoperiod_hours: 12 }, null));
        calls += 1;
        if (calls === 1) return HttpResponse.json({ error_code: 'INTERNAL_ERROR', message: 'boom' }, { status: 500 });
        await retryHeld;
        retryAnswered = true;
        return HttpResponse.json(answer(CLIMATE, null));
      }),
    );
    const store = createTestStore();
    const show = (plantKey: string) => (
      <Provider store={store}>
        <MemoryRouter>
          <PlantPhaseTargets plantKey={plantKey} phaseKey="entry-vegetative" speciesKey="sp-1" speciesName="Tomate" />
        </MemoryRouter>
      </Provider>
    );
    const { rerender } = render(show('plant-1'));

    await userEvent.click(await screen.findByTestId('error-retry-button', {}, { timeout: WAIT_BUDGET }));
    await waitFor(() => expect(calls).toBe(2));
    rerender(show('plant-2'));
    expect(await screen.findByText('12 h', {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();

    releaseRetry();
    await waitFor(() => expect(retryAnswered).toBe(true));
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(screen.getByText('12 h')).toBeInTheDocument();
    expect(screen.queryByText('17 h')).toBeNull();
  });
});
