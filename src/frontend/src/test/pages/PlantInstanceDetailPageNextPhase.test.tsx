import { cleanup, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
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
 * #3403: the API names the next phase of a plant on a phase sequence by its catalogue name
 * (`flowering`). The page shows it in the user's language, like the current phase beside it.
 */

function servePlant(nextPhase: string | null) {
  const plant = {
    key: 'plant-1',
    instance_id: 'SAL-001',
    species_key: 'sp-1',
    plant_name: 'Salat',
    planted_on: '2026-05-01',
    removed_on: null,
    current_phase: 'vegetative',
    current_phase_key: 'entry-vegetative',
    created_at: '2026-05-01T00:00:00Z',
  };
  server.use(
    http.get('/api/v1/t/:tenant/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('/api/v1/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('/api/v1/species/:key', () =>
      HttpResponse.json({
        key: 'sp-1',
        scientific_name: 'Lactuca sativa',
        common_names: ['Salat'],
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
        next_phase: nextPhase,
        cycle_type: 'annual',
        cycle_number: 1,
        has_harvest_phase: true,
        is_off_path: false,
      }),
    ),
  );
}

describe('PlantInstanceDetailPage — next phase', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
  });

  afterEach(() => cleanup());

  it('shows the translated name', async () => {
    servePlant('flowering');
    renderWithProviders(<PlantInstanceDetailPage />);
    expect(await screen.findByTestId('next-phase', {}, { timeout: WAIT_BUDGET })).toHaveTextContent(
      /^Blüte$/,
    );
  });

  it('falls back to the name of a phase without a translation', async () => {
    servePlant('my_own_phase');
    renderWithProviders(<PlantInstanceDetailPage />);
    expect(await screen.findByTestId('next-phase', {}, { timeout: WAIT_BUDGET })).toHaveTextContent(
      /^my_own_phase$/,
    );
  });

  it('shows no next phase when nothing follows', async () => {
    servePlant(null);
    renderWithProviders(<PlantInstanceDetailPage />);
    await screen.findByText(i18n.t('pages.phases.daysInPhase'), {}, { timeout: WAIT_BUDGET });
    expect(screen.queryByTestId('next-phase')).toBeNull();
  });
});
