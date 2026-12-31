import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { PhaseSequenceEntry } from '@/api/types';
import PhaseSequenceEntryDialog from '@/pages/phasen/PhaseSequenceEntryDialog';
import { createPlatformAdminStore, renderWithProviders } from '../helpers';
import { server } from '../mocks/server';

const ENTRY = {
  key: 'e1',
  phase_definition_key: 'd1',
  sequence_order: 1,
  override_duration_days: null,
  is_terminal: false,
  allows_harvest: false,
  is_recurring: false,
} as PhaseSequenceEntry;

describe('PhaseSequenceEntryDialog — a phase that is there already (F-55)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
  });

  it('says so beside the phase instead of speaking of a name nobody entered', async () => {
    const existing_parts = [
      { code: 'indoor_default', display_name: 'Indoor Standard', display_name_de: 'Indoor-Standard' },
      { code: 'flowering', display_name: 'Flowering', display_name_de: 'Blüte' },
    ];
    const detail = {
      field: 'phase_definition_key',
      reason: 'taken',
      code: 'DUPLICATE_ENTRY',
      existing: 'indoor_default / flowering',
      existing_parts,
    };
    server.use(
      http.get('/api/v1/phase-definitions', () =>
        HttpResponse.json([{ key: 'd1', name: 'flowering', display_name: 'Flowering', display_name_de: 'Blüte' }]),
      ),
      http.put('/api/v1/phase-sequences/seq-1/entries/e1', () =>
        HttpResponse.json(
          { error_id: 'e', error_code: 'DUPLICATE_ENTRY', message: 'x', details: [detail], timestamp: '', path: '/', method: 'PUT' },
          { status: 409 },
        ),
      ),
    );
    const onSaved = vi.fn();
    renderWithProviders(
      <PhaseSequenceEntryDialog open onClose={vi.fn()} sequenceKey="seq-1" entry={ENTRY} onSaved={onSaved} />,
      { store: createPlatformAdminStore() },
    );

    await userEvent.click(await screen.findByTestId('form-submit-button'));

    expect(await screen.findByText('Diese Phase steht schon im Ablauf.')).toBeInTheDocument();
    expect(screen.queryByText(/mit diesem Namen/)).not.toBeInTheDocument();
    expect(onSaved).not.toHaveBeenCalled();
  });
});
