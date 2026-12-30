/** #3420 — undo of the last phase change on the run detail page (REQ-013 §4.3b). */
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from 'i18next';
import { ApiError } from '@/api/errors';
import type { RunPhaseUndoRefusal, RunPhaseUndoStatus } from '@/api/types';
import { createStoreWithTenantRole, renderWithProviders } from '../helpers';

vi.mock('@/api/endpoints/plantingRuns', () => ({ undoRunTransition: vi.fn() }));

import { undoRunTransition } from '@/api/endpoints/plantingRuns';
import RunPhaseUndo from '@/pages/durchlaeufe/RunPhaseUndo';

const mockUndo = vi.mocked(undoRunTransition);

const AVAILABLE: RunPhaseUndoStatus = {
  available: true,
  available_until: '2026-06-02T09:00:00Z',
  unavailable_reason: null,
  undoes_phase_name: 'flowering',
  restores_phase_name: 'vegetative',
  moved_plant_count: 2,
  last_undo: null,
};

const refused = (unavailable_reason: RunPhaseUndoRefusal): RunPhaseUndoStatus => ({
  ...AVAILABLE,
  available: false,
  available_until: null,
  unavailable_reason,
});

function show(status: RunPhaseUndoStatus, role: 'lead' | 'grower' | 'viewer' = 'lead') {
  const onChanged = vi.fn();
  renderWithProviders(<RunPhaseUndo runKey="r1" status={status} onChanged={onChanged} />, {
    store: createStoreWithTenantRole(role),
  });
  return onChanged;
}

describe('RunPhaseUndo', () => {
  beforeEach(() => vi.clearAllMocks());

  it('says what goes back and until when, and undoes only after the confirmation', async () => {
    mockUndo.mockResolvedValue({
      run_key: 'r1',
      undone_phase_name: 'flowering',
      restored_phase_key: 'p1',
      restored_phase_name: 'vegetative',
      restored_phase_started_at: '2026-05-01T09:00:00Z',
      undone_at: '2026-06-01T11:00:00Z',
      restored_plant_keys: ['a', 'b'],
      returned_task_keys: [],
    });
    const user = userEvent.setup();
    const onChanged = show(AVAILABLE);
    await user.click(screen.getByTestId('run-phase-undo-button'));
    const dialog = await screen.findByTestId('confirm-dialog');
    expect(dialog).toHaveTextContent(i18n.t('enums.phaseName.flowering'));
    expect(dialog).toHaveTextContent(i18n.t('enums.phaseName.vegetative'));
    expect(dialog).toHaveTextContent('2 plants');
    expect(dialog).toHaveTextContent('2026');
    expect(mockUndo).not.toHaveBeenCalled();

    await user.click(screen.getByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    expect(mockUndo).toHaveBeenCalledExactlyOnceWith('r1');
  });

  it('shows why the server refused and reloads the run', async () => {
    mockUndo.mockRejectedValue(
      new ApiError(
        {
          error_id: 'e',
          error_code: 'run.undo_data_recorded',
          message: 'no',
          details: [],
          timestamp: '',
          path: '',
          method: 'POST',
        },
        422,
      ),
    );
    const user = userEvent.setup();
    const onChanged = show(AVAILABLE);
    await user.click(screen.getByTestId('run-phase-undo-button'));
    await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    expect(await screen.findByText(i18n.t('errors.runUndoDataRecorded'))).toBeInTheDocument();
    expect(onChanged).toHaveBeenCalledTimes(1);
  });

  it.each(['grower', 'viewer'] as const)('offers a %s nothing and explains nothing', (role) => {
    show(AVAILABLE, role);
    expect(screen.queryByTestId('run-phase-undo')).not.toBeInTheDocument();
  });

  it.each([
    ['already_undone', 'runUndoAlreadyUndone'],
    ['not_recorded', 'runUndoNotRecorded'],
    ['expired', 'runUndoExpired'],
    ['phase_changed', 'runUndoPhaseChanged'],
    ['plant_left', 'runUndoPlantLeft'],
    ['task_changed', 'runUndoTaskChanged'],
    ['data_recorded', 'runUndoDataRecorded'],
  ] as const)('tells the lead why the change stays: %s', (reason, key) => {
    show(refused(reason));
    expect(screen.queryByTestId('run-phase-undo-button')).not.toBeInTheDocument();
    expect(i18n.exists(`errors.${key}`)).toBe(true);
    expect(screen.getByTestId('run-phase-undo-reason')).toHaveTextContent(i18n.t(`errors.${key}`));
  });

  it.each(['nothing_to_undo', 'run_ended'] as const)('stays silent without a change to undo: %s', (reason) => {
    show(refused(reason));
    expect(screen.queryByTestId('run-phase-undo')).not.toBeInTheDocument();
  });

  it('names the last undo to every member', () => {
    const last_undo = { undone_at: '2026-06-01T11:00:00Z', undone_by: 'Kim', undone_phase_name: 'flowering' };
    show({ ...refused('already_undone'), last_undo }, 'viewer');
    expect(screen.getByTestId('run-phase-undo-last')).toHaveTextContent('Kim');
    expect(screen.queryByTestId('run-phase-undo-reason')).not.toBeInTheDocument();
  });
});
