import { cleanup, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { setActiveTenantSlug } from '@/api/client';
import { toUtcIsoDate } from '@/utils/calendarDay';
import { formatDate } from '@/utils/formatting';

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useParams: () => ({ key: 'plant-1' }) };
});

import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { WAIT_BUDGET } from '../waitBudget';

/**
 * #3433: the page shows the expected harvest the server states and computes none of its own. The mocked species also
 * has the old growth phases (30 + 60 days, a harvest phase) whose sum the page used to add to the planting day.
 */

const inDays = (days: number) => toUtcIsoDate(new Date(Date.now() + days * 86_400_000));

function servePlant(expectedHarvest: string | null, isOpen = false) {
  const plant = {
    key: 'plant-1',
    instance_id: 'RUC-001',
    species_key: 'sp-1',
    plant_name: 'Rucola',
    planted_on: inDays(-10),
    removed_on: null,
    current_phase: 'vegetative',
    current_phase_key: 'entry-vegetative',
    created_at: '2026-05-01T00:00:00Z',
  };
  const definition = {
    key: 'def-veg',
    name: 'vegetative',
    display_name: 'Vegetative',
    display_name_de: 'Vegetative Phase',
    typical_duration_days: 45,
    stress_tolerance: 'high',
    watering_interval_days: 3,
  };
  server.use(
    http.get('/api/v1/t/:tenant/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('/api/v1/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('/api/v1/species/:key', () =>
      HttpResponse.json({
        key: 'sp-1',
        scientific_name: 'Eruca vesicaria',
        common_names: ['Rucola'],
        hardiness_zones: [],
        synonyms: [],
        direct_sow_months: [],
        harvest_months: [],
        bloom_months: [],
        propagation_configs: [],
        growing_periods: [],
      }),
    ),
    http.get('/api/v1/species/:key/phase-sequence', () =>
      HttpResponse.json({
        key: 'seq-1',
        name: 'annual_harvest',
        entries: [
          {
            key: 'entry-vegetative',
            sequence_order: 2,
            // The species' own duration, over the 45 days of the definition.
            override_duration_days: 14,
            is_terminal: false,
            allows_harvest: false,
            is_off_path: false,
            phase_definition: definition,
          },
        ],
      }),
    ),
    http.get('*/plant-instances/:key/phases/current', () =>
      HttpResponse.json({
        phase: 'vegetative',
        phase_key: 'entry-vegetative',
        days_in_phase: 3,
        next_phase: 'ripening',
        cycle_type: 'annual',
        cycle_number: 1,
        has_harvest_phase: true,
        is_off_path: false,
        expected_harvest_date: expectedHarvest,
        is_harvest_open: isOpen,
      }),
    ),
  );
}

describe('PlantInstanceDetailPage — expected harvest', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
  });

  afterEach(() => cleanup());

  it.each([
    ['ahead', 11, false, '11 Tage verbleibend'],
    ['due, but the phase was not changed', -6, false, '6 Tage überschritten'],
    ['open for some days', -6, true, 'seit 6 Tagen erntereif'],
    ['open since today', 0, true, 'Heute'],
  ])('shows the date of the server: %s', async (_case, days, isOpen, text) => {
    servePlant(inDays(days), isOpen);
    renderWithProviders(<PlantInstanceDetailPage />);
    const row = await screen.findByTestId('estimated-harvest', {}, { timeout: WAIT_BUDGET });
    expect(row).toHaveTextContent(formatDate(inDays(days)));
    expect(row).toHaveTextContent(text);
  });

  it('names no date when the server names none', async () => {
    servePlant(null);
    renderWithProviders(<PlantInstanceDetailPage />);
    await screen.findByTestId('phase-profile-card', {}, { timeout: WAIT_BUDGET });
    expect(screen.queryByTestId('estimated-harvest')).toBeNull();
  });

  it('shows the duration of the sequence entry in the phase profile', async () => {
    servePlant(null);
    renderWithProviders(<PlantInstanceDetailPage />);
    const card = await screen.findByTestId('phase-profile-card', {}, { timeout: WAIT_BUDGET });
    expect(card).toHaveTextContent('14 Tage');
  });
});
