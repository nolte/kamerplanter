import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import i18n from 'i18next';
import { renderWithProviders, createStoreWithTenantRole } from '../helpers';
import { ApiError } from '@/api/errors';
import type { PhaseHistoryEntry } from '@/api/types';

// PhaseHistoryTable loads and mutates history through the phases endpoint module.
vi.mock('@/api/endpoints/phases', () => ({
  getPhaseHistoryWithUndone: vi.fn(),
  updatePhaseHistoryDates: vi.fn(),
  deletePhaseHistory: vi.fn(),
}));

// Controllable viewport: DataTable switches to its mobile-card renderer when
// useMediaQuery reports a narrow screen. Default is desktop (false).
let isMobileViewport = false;
vi.mock('@mui/material/useMediaQuery', () => ({ default: () => isMobileViewport }));

import PhaseHistoryTable from '@/pages/durchlaeufe/PhaseHistoryTable';
import { getPhaseHistoryWithUndone, updatePhaseHistoryDates, deletePhaseHistory } from '@/api/endpoints/phases';

const mockGet = vi.mocked(getPhaseHistoryWithUndone);
const mockUpdate = vi.mocked(updatePhaseHistoryDates);
const mockDelete = vi.mocked(deletePhaseHistory);

function makeHistory(overrides: Partial<PhaseHistoryEntry> = {}): PhaseHistoryEntry {
  return {
    key: 'h-1',
    phase_name: 'vegetative',
    entered_at: '2024-03-01T10:00:00Z',
    exited_at: '2024-03-15T10:00:00Z',
    actual_duration_days: 14,
    transition_reason: 'manual',
    performance_score: null,
    ...overrides,
  };
}

describe('PhaseHistoryTable', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    isMobileViewport = false;
  });

  it('shows a spinner while the history is loading', () => {
    mockGet.mockReturnValue(new Promise(() => {}));
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
  });

  it('shows the empty state when there is no history', async () => {
    mockGet.mockResolvedValue([]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    expect(await screen.findByText(i18n.t('pages.plantingRuns.noPlantsYet'))).toBeInTheDocument();
  });

  it.each([false, true])('marks an undone run transition and offers no change of it (mobile: %s)', async (mobile) => {
    isMobileViewport = mobile;
    mockGet.mockResolvedValue([
      makeHistory(),
      makeHistory({ key: 'h-2', phase_name: 'flowering', undone_at: '2024-03-15T12:00:00Z' }),
    ]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />, { store: createStoreWithTenantRole('lead') });
    expect(await screen.findAllByText(i18n.t('pages.plantingRuns.undoneEntry'))).toHaveLength(1);
    expect(screen.queryByTestId('edit-phase-date-h-2')).not.toBeInTheDocument();
    expect(screen.queryByTestId('delete-phase-h-2')).not.toBeInTheDocument();
    if (!mobile) expect(screen.getByTestId('delete-phase-h-1')).toBeInTheDocument();
  });

  it('shows a failed load with a retry, not the empty state (#3037)', async () => {
    mockGet.mockRejectedValueOnce(new Error('boom')).mockResolvedValueOnce([]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    const retry = await screen.findByRole('button', { name: i18n.t('common.retry') });
    expect(screen.queryByText(i18n.t('pages.plantingRuns.noPlantsYet'))).toBeNull();

    await userEvent.setup().click(retry);
    expect(await screen.findByText(i18n.t('pages.plantingRuns.noPlantsYet'))).toBeInTheDocument();
    expect(mockGet).toHaveBeenCalledTimes(2);
  });

  it('renders history rows with duration and reason', async () => {
    mockGet.mockResolvedValue([makeHistory()]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    // NOTE: the component renders raw enum values (phase_name / transition_reason)
    // untranslated — a known i18n gap vs. the sibling PhaseGanttChart/Kami views,
    // which resolve `enums.phaseName.*`. These assertions mirror that current
    // behaviour; when the component is fixed to translate, update them to the
    // localized labels ("Vegetativ" / the translated reason).
    expect(await screen.findByText('vegetative')).toBeInTheDocument();
    expect(screen.getByText('14d')).toBeInTheDocument();
    expect(screen.getByText('manual')).toBeInTheDocument();
  });

  it('renders em-dashes for missing exit date, duration and reason', async () => {
    mockGet.mockResolvedValue([
      makeHistory({ key: 'h-2', exited_at: null, actual_duration_days: null, transition_reason: '' }),
    ]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    await screen.findByText('vegetative');
    // exit-date cell, duration cell and reason cell all fall back to '—'.
    expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(3);
  });

  it('saves an edited phase date and notifies the parent', async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    mockGet.mockResolvedValue([makeHistory()]);
    mockUpdate.mockResolvedValue(makeHistory());

    renderWithProviders(<PhaseHistoryTable plantKey="p1" onChanged={onChanged} />);
    await screen.findByText('vegetative');

    await user.click(screen.getByTestId('edit-phase-date-h-1'));
    await user.click(screen.getByTestId('save-phase-date-button'));

    await waitFor(() => expect(mockUpdate).toHaveBeenCalled());
    expect(mockUpdate).toHaveBeenCalledWith(
      'p1',
      'h-1',
      expect.objectContaining({ entered_at: expect.any(String), exited_at: expect.any(String) }),
    );
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it('cancels editing and restores the action buttons', async () => {
    const user = userEvent.setup();
    mockGet.mockResolvedValue([makeHistory()]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    await screen.findByText('vegetative');

    await user.click(screen.getByTestId('edit-phase-date-h-1'));
    expect(screen.getByTestId('save-phase-date-button')).toBeInTheDocument();

    await user.click(screen.getByTestId('cancel-phase-date-button'));
    expect(screen.getByTestId('edit-phase-date-h-1')).toBeInTheDocument();
    expect(screen.queryByTestId('save-phase-date-button')).toBeNull();
  });

  it('handles a save error without crashing', async () => {
    const user = userEvent.setup();
    mockGet.mockResolvedValue([makeHistory()]);
    mockUpdate.mockRejectedValue(new Error('save failed'));

    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    await screen.findByText('vegetative');

    await user.click(screen.getByTestId('edit-phase-date-h-1'));
    await user.click(screen.getByTestId('save-phase-date-button'));

    await waitFor(() => expect(mockUpdate).toHaveBeenCalled());
    // Editor stays open on failure; the table survives the rejected promise.
    expect(screen.getByTestId('save-phase-date-button')).toBeInTheDocument();
  });

  it.each(['edit', 'delete'])('reloads after a conflict (%s): somebody else changed the entry (#3440)', async (action) => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    const envelope = { error_id: 'e', error_code: 'WRITE_CONFLICT', message: 'conflict', details: [], timestamp: '', path: '', method: '' };
    const conflict = new ApiError(envelope, 409);
    mockGet.mockResolvedValueOnce([makeHistory()]).mockResolvedValue([makeHistory({ phase_name: 'flowering' })]);
    mockUpdate.mockRejectedValue(conflict);
    mockDelete.mockRejectedValue(conflict);

    renderWithProviders(<PhaseHistoryTable plantKey="p1" onChanged={onChanged} />, {
      store: createStoreWithTenantRole('lead'),
    });
    await screen.findByText('vegetative');
    if (action === 'edit') {
      await user.click(screen.getByTestId('edit-phase-date-h-1'));
      await user.click(screen.getByTestId('save-phase-date-button'));
    } else {
      await user.click(screen.getByTestId('delete-phase-h-1'));
      await user.click(await screen.findByTestId('confirm-dialog-confirm'));
    }

    expect(await screen.findByText('flowering')).toBeInTheDocument();
    expect(screen.queryByTestId('save-phase-date-button')).toBeNull();
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).toBeNull());
    expect(onChanged).toHaveBeenCalledTimes(1);
  });

  it('offers the row delete to a lead only — the rank the backend enforces (#1467)', async () => {
    mockGet.mockResolvedValue([makeHistory()]);

    const { unmount } = renderWithProviders(<PhaseHistoryTable plantKey="p1" />, {
      store: createStoreWithTenantRole('grower'),
    });
    await screen.findByText('vegetative');
    // The edit affordance stays: `PUT .../history/{key}` is grower-writable.
    expect(screen.getByTestId('edit-phase-date-h-1')).toBeInTheDocument();
    expect(screen.queryByTestId('delete-phase-h-1')).toBeNull();
    unmount();

    renderWithProviders(<PhaseHistoryTable plantKey="p1" />, {
      store: createStoreWithTenantRole('lead'),
    });
    await screen.findByText('vegetative');
    expect(screen.getByTestId('delete-phase-h-1')).toBeInTheDocument();
  });

  it('deletes a phase after confirmation', async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    mockGet.mockResolvedValue([makeHistory()]);
    mockDelete.mockResolvedValue(undefined);

    renderWithProviders(<PhaseHistoryTable plantKey="p1" onChanged={onChanged} />);
    await screen.findByText('vegetative');

    await user.click(screen.getByTestId('delete-phase-h-1'));
    expect(await screen.findByTestId('confirm-dialog')).toBeInTheDocument();

    await user.click(screen.getByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(mockDelete).toHaveBeenCalledWith('p1', 'h-1'));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it('renders mobile cards with duration and reason fields on a narrow viewport', async () => {
    isMobileViewport = true;
    mockGet.mockResolvedValue([makeHistory()]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    // Mobile card renders the phase name plus the optional duration/reason fields.
    expect(await screen.findAllByText('vegetative')).not.toHaveLength(0);
    expect(screen.getByText('14d')).toBeInTheDocument();
    expect(screen.getByText('manual')).toBeInTheDocument();
  });

  it('omits optional fields in the mobile card when data is missing', async () => {
    isMobileViewport = true;
    mockGet.mockResolvedValue([
      makeHistory({ exited_at: null, actual_duration_days: null, transition_reason: '' }),
    ]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    await screen.findAllByText('vegetative');
    // No duration/reason chips when the underlying values are absent.
    expect(screen.queryByText('14d')).toBeNull();
    expect(screen.queryByText('manual')).toBeNull();
  });

  it('closes the delete dialog on cancel without deleting', async () => {
    const user = userEvent.setup();
    mockGet.mockResolvedValue([makeHistory()]);
    renderWithProviders(<PhaseHistoryTable plantKey="p1" />);
    await screen.findByText('vegetative');

    await user.click(screen.getByTestId('delete-phase-h-1'));
    await screen.findByTestId('confirm-dialog');
    await user.click(screen.getByTestId('confirm-dialog-cancel'));

    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).toBeNull());
    expect(mockDelete).not.toHaveBeenCalled();
  });
});
