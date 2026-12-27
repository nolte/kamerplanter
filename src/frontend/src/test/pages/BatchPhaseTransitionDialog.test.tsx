import { describe, expect, it, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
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

async function openTargets(currentPhase: string) {
  server.use(
    http.get('/api/v1/species/:key/phase-sequence', () =>
      // The off-path entry comes first here, so a mere position in the list cannot hide it.
      HttpResponse.json({
        key: 'seq-1',
        entries: [entry('bolting', 0, true), entry('vegetative', 1), entry('ripening', 2)],
      }),
    ),
  );
  renderWithProviders(
    <BatchPhaseTransitionDialog
      open
      runKey="run-1"
      entries={[{ key: 'en-1', species_key: 'lactuca' } as PlantingRunEntry]}
      plants={[{ key: 'p-1', current_phase: currentPhase, detached_at: null } as PlantInRun]}
      onClose={vi.fn()}
      onTransitioned={vi.fn()}
    />,
  );
  const dialog = await screen.findByRole('dialog');
  await userEvent.setup().click(await within(dialog).findByRole('combobox'));
}

describe('BatchPhaseTransitionDialog — off-path bolting (REQ-003 E6)', () => {
  it('offers the following phases of the linear path only', async () => {
    await openTargets('vegetative');
    expect((await screen.findAllByRole('option')).map((o) => o.getAttribute('data-value'))).toEqual([
      'entry-ripening',
    ]);
  });

  it('offers nothing to a run whose plants have bolted', async () => {
    await openTargets('bolting');
    expect(await screen.findByRole('listbox')).toBeInTheDocument();
    expect(screen.queryAllByRole('option')).toHaveLength(0);
  });
});
