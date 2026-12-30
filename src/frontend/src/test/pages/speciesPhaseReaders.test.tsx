import { cleanup, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useParams: () => ({ speciesKey: 'sp-1', cultivarKey: 'cv-1' }) };
});

import WorkflowPhaseDialog from '@/pages/aufgaben/WorkflowPhaseDialog';
import CultivarDetailPage from '@/pages/stammdaten/CultivarDetailPage';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { WAIT_BUDGET } from '../waitBudget';

/**
 * #3433: the phase table of a cultivar and the phase templates of a workflow show the species' phase sequence. The
 * default handlers serve old growth phases (`Blüte`, 60 days) for the same species; neither may show them.
 */
const SPECIES = {
  key: 'sp-1',
  scientific_name: 'Eruca vesicaria',
  common_names: ['Rucola'],
  common_names_i18n: {},
  hardiness_zones: [],
  synonyms: [],
  harvest_months: [],
  bloom_months: [],
  direct_sow_months: [],
  growing_periods: [],
  propagation_configs: [],
};

describe('readers of a species’ phases', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    server.use(
      http.get('/api/v1/species/:key', () => HttpResponse.json(SPECIES)),
      http.get('/api/v1/species/:key/cultivars/:cultivar', () =>
        HttpResponse.json({
          key: 'cv-1',
          name: 'Runway',
          species_key: 'sp-1',
          traits: [],
          disease_resistances: [],
          patent_status: '',
          phase_watering_overrides: { ripening: 4 },
          created_at: null,
          updated_at: null,
        }),
      ),
      http.get('/api/v1/species/:key/phase-sequence', () =>
        HttpResponse.json({
          key: 'seq-1',
          entries: [
            {
              key: 'e1',
              sequence_order: 3,
              override_duration_days: 17,
              is_terminal: false,
              allows_harvest: true,
              is_off_path: false,
              phase_definition: {
                name: 'ripening',
                display_name: 'Ripening',
                display_name_de: 'Reife',
                typical_duration_days: 30,
                stress_tolerance: 'medium',
                watering_interval_days: 2,
              },
            },
          ],
        }),
      ),
    );
  });

  afterEach(() => cleanup());

  it('the cultivar table lists the phase with the species’ duration and keeps its override', async () => {
    renderWithProviders(<CultivarDetailPage />);
    const field = await screen.findByTestId('phase-override-ripening', {}, { timeout: WAIT_BUDGET });
    expect(field.querySelector('input')).toHaveValue(4);
    expect(field.closest('tr')).toHaveTextContent(/Reife17 Tage2 Tage/);
    expect(screen.queryByText('Blüte')).toBeNull();
  });

  it('the workflow dialog fills a phase from the sequence', async () => {
    server.use(
      http.get('/api/v1/species', () => HttpResponse.json({ items: [SPECIES], total: 1, offset: 0, limit: 200 })),
    );
    const user = userEvent.setup();
    renderWithProviders(<WorkflowPhaseDialog open onClose={vi.fn()} workflowKey="wf-1" onSaved={vi.fn()} />);
    await screen.findByTestId('workflow-phase-dialog');
    await user.click(screen.getByLabelText(i18n.t('pages.tasks.selectSpecies'), { exact: false }));
    await user.click(await screen.findByRole('option', { name: /Rucola|Eruca/ }));
    await user.click(await screen.findByRole('button', { name: 'Reife' }));
    expect(screen.getByTestId('form-field-duration_days').querySelector('input')).toHaveValue(17);
    expect(screen.queryByRole('button', { name: 'Blüte' })).toBeNull();
  });
});
