import { cleanup, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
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

/**
 * REQ-003 E6 (F-35): what the page hands to the phase-change dialog. The dialog is the real one, so a
 * prop the page stops passing is noticed here and not only in production.
 */

const QUERY_TIMEOUT = { timeout: 5000 } as const;

function entry(name: string, order: number, isOffPath = false) {
  return {
    key: `entry-${name}`,
    sequence_order: order,
    override_duration_days: null,
    is_terminal: isOffPath,
    allows_harvest: name === 'ripening',
    is_off_path: isOffPath,
    phase_definition: { name, display_name: name, typical_duration_days: 21 },
    created_at: null,
    updated_at: null,
  };
}

function servePlantStandingOn(phase: string) {
  const plant = {
    key: 'plant-1',
    instance_id: 'SAL-001',
    species_key: 'sp-1',
    plant_name: 'Salat',
    planted_on: '2026-05-01',
    removed_on: null,
    current_phase: phase,
    current_phase_key: `entry-${phase}`,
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
        premature_bolting_from_phases: ['vegetative', 'ripening'],
      }),
    ),
    http.get('/api/v1/species/:key/phase-sequence', () =>
      HttpResponse.json({
        key: 'seq-1',
        entries: [entry('vegetative', 1), entry('ripening', 2), entry('bolting', 3, true)],
      }),
    ),
  );
}

async function openDialog() {
  const user = userEvent.setup();
  renderWithProviders(<PlantInstanceDetailPage />);
  await user.click(await screen.findByTestId('transition-button', {}, QUERY_TIMEOUT));
  return user;
}

describe('PlantInstanceDetailPage — premature bolting in the phase change', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
  });

  afterEach(() => cleanup());

  it('offers it to a plant of a declared species in a declared phase', async () => {
    servePlantStandingOn('ripening');
    const user = await openDialog();
    await user.click(
      within(await screen.findByTestId('target-phase-select', {}, QUERY_TIMEOUT)).getByRole('combobox'),
    );
    expect(await screen.findByTestId('target-phase-premature-bolting')).toBeInTheDocument();
  });

  it('offers no phase change to a plant that has bolted', async () => {
    servePlantStandingOn('bolting');
    await openDialog();
    expect(await screen.findByTestId('transition-off-path-hint', {}, QUERY_TIMEOUT)).toBeInTheDocument();
  });
});
