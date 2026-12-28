import { describe, expect, it, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import BatchPhaseTransitionDialog from '@/pages/durchlaeufe/BatchPhaseTransitionDialog';
import type { PlantInRun, PlantingRunEntry } from '@/api/types';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';

function entry(name: string, order: number, isOffPath = false) {
  return {
    key: `entry-${name}`,
    sequence_order: order,
    override_duration_days: null,
    is_terminal: isOffPath,
    allows_harvest: false,
    is_off_path: isOffPath,
    phase_definition: { name, display_name: name, typical_duration_days: 21 },
    created_at: null,
    updated_at: null,
  };
}

const SEQUENCE_URL = '/api/v1/species/:key/phase-sequence';

function serveSequence() {
  server.use(
    http.get(SEQUENCE_URL, () =>
      // The off-path entry comes first here, so a mere position in the list cannot hide it.
      HttpResponse.json({
        key: 'seq-1',
        entries: [
          entry('bolting', 0, true),
          entry('seedling', 1),
          entry('vegetative', 2),
          entry('ripening', 3),
        ],
      }),
    ),
  );
}

/** A row of `GET /planting-runs/{key}/plants`: `current_phase` is the name of the plant's phase. */
function plant(key: string, currentPhase: string, overrides: Partial<PlantInRun> = {}): PlantInRun {
  return {
    key,
    instance_id: key.toUpperCase(),
    species_key: 'lactuca',
    cultivar_key: null,
    plant_name: null,
    planted_on: '2026-05-01',
    removed_on: null,
    current_phase: currentPhase,
    species: null,
    cultivar: null,
    detached_at: null,
    detach_reason: null,
    ...overrides,
  };
}

function renderDialog(plants: PlantInRun[], currentPhaseKey: string | null = 'entry-vegetative') {
  renderWithProviders(
    <BatchPhaseTransitionDialog
      open
      runKey="run-1"
      currentPhaseKey={currentPhaseKey}
      entries={[{ key: 'en-1', species_key: 'lactuca' } as PlantingRunEntry]}
      plants={plants}
      onClose={vi.fn()}
      onTransitioned={vi.fn()}
    />,
  );
  return userEvent.setup();
}

async function targets(user: ReturnType<typeof userEvent.setup>): Promise<(string | null)[]> {
  await user.click(within(await screen.findByTestId('batch-target-phase-select')).getByRole('combobox'));
  return (await screen.findAllByRole('option')).map((o) => o.getAttribute('data-value'));
}

describe('BatchPhaseTransitionDialog — off-path bolting (REQ-003 E6)', () => {
  it('offers the following phases of the linear path only', async () => {
    serveSequence();
    expect(await targets(renderDialog([plant('p-1', 'vegetative')]))).toEqual(['entry-ripening']);
  });

  it('offers the next phases of the run when plants have bolted, and says that they stay', async () => {
    serveSequence();
    const user = renderDialog([plant('p-1', 'bolting'), plant('p-2', 'bolting'), plant('p-3', 'vegetative')]);
    expect(await screen.findByTestId('batch-bolted-stay-hint')).toHaveTextContent(
      i18n.t('pages.plantingRuns.runBoltedStay', { count: 2 }),
    );
    expect(await targets(user)).toEqual(['entry-ripening']);
  });

  it('announces only the plants that change their phase', async () => {
    serveSequence();
    const user = renderDialog([
      plant('p-1', 'bolting'),
      plant('p-2', 'vegetative'),
      plant('p-3', 'vegetative'),
      plant('p-4', 'vegetative', { detached_at: '2026-06-01T00:00:00Z' }),
    ]);
    expect(screen.getByTestId('batch-target-phases-loading')).toHaveAccessibleName(i18n.t('common.loading'));
    await targets(user);
    await user.click(screen.getByRole('option'));
    expect(
      await screen.findByText(i18n.t('pages.plantingRuns.runTransitionConfirm', { count: 2, phase: 'ripening' })),
    ).toBeInTheDocument();
  });

  it('explains instead of an empty select that a bolted run has no next phase', async () => {
    serveSequence();
    renderDialog([
      plant('p-1', 'bolting'),
      plant('p-2', 'vegetative', { detached_at: '2026-06-01T00:00:00Z' }),
      plant('p-3', 'vegetative', { removed_on: '2026-06-01' }),
    ]);
    expect(await screen.findByTestId('batch-run-bolted-hint')).toBeInTheDocument();
    expect(screen.queryByTestId('batch-target-phase-select')).toBeNull();
    expect(screen.getByTestId('batch-transition-confirm')).toBeDisabled();
  });
});

describe('BatchPhaseTransitionDialog — the run is the source of the current phase (#3404)', () => {
  it.each([
    ['ahead of', 'ripening', 'entry-seedling', ['entry-vegetative', 'entry-ripening']],
    ['behind', 'seedling', 'entry-vegetative', ['entry-ripening']],
  ])('follows the run when its plants stand %s it', async (_case, plantPhase, runPhase, expected) => {
    serveSequence();
    const user = renderDialog([plant('p-1', plantPhase), plant('p-2', plantPhase)], runPhase);
    expect(await targets(user)).toEqual(expected);
    expect(screen.queryByTestId('batch-bolted-stay-hint')).toBeNull();
  });

  it.each([null, 'gp-legacy'])('offers every phase to a run standing on %s', async (runPhase) => {
    serveSequence();
    const user = renderDialog([plant('p-1', 'vegetative')], runPhase);
    expect(await targets(user)).toEqual(['entry-seedling', 'entry-vegetative', 'entry-ripening']);
  });

  it.each([
    [1, ['Row 1']],
    [2, ['Row 1', 'P-2']],
    [6, ['Row 1', 'P-2', 'P-3', 'P-4', 'P-5', '…']],
  ])('names the %i plants that stay because they are further along', async (count, names) => {
    serveSequence();
    const plants = Array.from({ length: count }, (_, i) =>
      plant(`p-${i + 1}`, 'ripening', i === 0 ? { plant_name: 'Row 1' } : {}),
    );
    server.use(
      http.post('*/planting-runs/run-1/transition', () =>
        HttpResponse.json({
          run_key: 'run-1',
          previous_phase: 'entry-seedling',
          new_phase: 'entry-vegetative',
          new_phase_name: 'vegetative',
          transitioned_at: '2026-06-01T00:00:00Z',
          moved_plant_keys: [],
          skipped: plants.map((p) => ({ plant_key: p.key, reason: 'ahead_of_run' })),
        }),
      ),
    );
    const user = renderDialog(plants, 'entry-seedling');
    await targets(user);
    await user.click(screen.getAllByRole('option')[0]);
    await user.click(screen.getByTestId('batch-transition-confirm'));
    expect(
      await screen.findByText(i18n.t('pages.plantingRuns.runTransitionAhead', { count, names: names.join(', ') })),
    ).toBeInTheDocument();
  });

  it('names the plants whose species has no such phase', async () => {
    serveSequence();
    server.use(
      http.post('*/planting-runs/run-1/transition', () =>
        HttpResponse.json({
          run_key: 'run-1',
          previous_phase: 'entry-vegetative',
          new_phase: 'entry-ripening',
          new_phase_name: 'ripening',
          transitioned_at: '2026-06-01T00:00:00Z',
          moved_plant_keys: ['p-1'],
          skipped: [
            { plant_key: 'p-2', reason: 'phase_not_in_sequence' },
            { plant_key: 'p-3', reason: 'bolted' },
          ],
        }),
      ),
    );
    const user = renderDialog([plant('p-1', 'vegetative'), plant('p-2', 'establishment'), plant('p-3', 'bolting')]);
    await targets(user);
    await user.click(screen.getByRole('option'));
    await user.click(screen.getByTestId('batch-transition-confirm'));
    expect(
      await screen.findByText(i18n.t('pages.plantingRuns.runTransitionWithoutPhase', { count: 1 })),
    ).toBeInTheDocument();
  });
});

describe('BatchPhaseTransitionDialog — source of the phases', () => {
  it('shows a failed sequence read with a retry and never the legacy phases', async () => {
    const legacy = vi.fn();
    server.use(
      http.get(SEQUENCE_URL, () => new HttpResponse(null, { status: 500 })),
      http.get('/api/v1/growth-phases', () => {
        legacy();
        return HttpResponse.json([]);
      }),
    );
    const user = renderDialog([plant('p-1', 'vegetative')]);
    const retry = await screen.findByTestId('batch-target-phases-load-error-retry');
    expect(legacy).not.toHaveBeenCalled();

    serveSequence();
    await user.click(retry);
    expect(await targets(user)).toEqual(['entry-ripening']);
  });

  it('falls back to the legacy phases when the species has no sequence', async () => {
    // Default handlers: no sequence, growth phases vegetative and flowering.
    expect(await targets(renderDialog([plant('p-1', 'vegetative')], 'gp-veg'))).toEqual(['gp-flower']);
  });

  it('shows a failed legacy read as a failure', async () => {
    server.use(http.get('/api/v1/growth-phases', () => new HttpResponse(null, { status: 500 })));
    renderDialog([plant('p-1', 'vegetative')]);
    expect(await screen.findByTestId('batch-target-phases-load-error')).toBeInTheDocument();
  });
});
