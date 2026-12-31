import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import i18n from 'i18next';
import type { LifecycleConfig } from '@/api/types';
import { ApiError } from '@/api/errors';

const getLifecycleConfig = vi.fn();
const updateLifecycleConfig = vi.fn();
const createLifecycleConfig = vi.fn();
vi.mock('@/api/endpoints/phases', () => ({
  getLifecycleConfig: (...args: unknown[]) => getLifecycleConfig(...args),
  listGrowthPhases: vi.fn().mockResolvedValue([]),
  createLifecycleConfig: (...args: unknown[]) => createLifecycleConfig(...args),
  updateLifecycleConfig: (...args: unknown[]) => updateLifecycleConfig(...args),
}));
vi.mock('@/api/endpoints/phaseSequences', () => ({
  getSpeciesPhaseSequence: vi.fn().mockResolvedValue(null),
}));

import LifecycleConfigSection from '@/pages/pflanzen/LifecycleConfigSection';
import { createStoreWithExpertise, renderWithProviders } from '../helpers';

function makeLifecycle(overrides: Partial<LifecycleConfig> = {}): LifecycleConfig {
  return {
    key: 'lc-1',
    species_key: 'sp-1',
    cycle_type: 'perennial',
    cultivation_cycle_type: 'annual',
    flowering_strategy: 'polycarpic',
    // Derived server-side: perennial + cultivated-annual → grown as an annual.
    grown_as_annual: true,
    typical_lifespan_years: 10,
    dormancy_required: false,
    vernalization_required: false,
    vernalization_min_days: null,
    photoperiod_type: 'day_neutral',
    critical_day_length_hours: null,
    phase_sequence_key: null,
    created_at: '2024-01-01T00:00:00Z',
    updated_at: null,
    ...overrides,
  };
}

describe('LifecycleConfigSection — Phase A fields', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
    getLifecycleConfig.mockReset();
    updateLifecycleConfig.mockReset();
    createLifecycleConfig.mockReset();
    getLifecycleConfig.mockResolvedValue(makeLifecycle());
    updateLifecycleConfig.mockResolvedValue(makeLifecycle());
  });

  it('renders cultivation_cycle_type and flowering_strategy for an expert', async () => {
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });

    // cultivation_cycle_type (intermediate)
    const cct = await screen.findByTestId('form-field-cultivation_cycle_type');
    expect(within(cct).getByDisplayValue('annual')).toBeInTheDocument();

    // flowering_strategy (expert-only)
    const fs = screen.getByTestId('form-field-flowering_strategy');
    expect(within(fs).getByDisplayValue('polycarpic')).toBeInTheDocument();
  });

  it('hides the expert-only flowering_strategy field from a beginner', async () => {
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('beginner', false, { platformAdmin: true }),
    });

    // cycle_type is always present (ungated)
    await screen.findByTestId('form-field-cycle_type');
    expect(screen.queryByTestId('form-field-flowering_strategy')).toBeNull();
    expect(screen.queryByTestId('form-field-cultivation_cycle_type')).toBeNull();
  });

  it('carries a newly selected flowering_strategy value into the submit payload', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });

    const fs = within(await screen.findByTestId('form-field-flowering_strategy')).getByRole(
      'combobox',
    );
    await user.click(fs);
    await user.click(
      await screen.findByRole('option', { name: i18n.t('enums.floweringStrategy.monocarpic') }),
    );
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(updateLifecycleConfig).toHaveBeenCalled());
    expect(updateLifecycleConfig).toHaveBeenCalledWith(
      'sp-1',
      'lc-1',
      expect.objectContaining({ flowering_strategy: 'monocarpic' }),
    );
  });

  it('carries a newly selected growth_determinacy value into the submit payload', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });

    const gd = within(await screen.findByTestId('form-field-growth_determinacy')).getByRole(
      'combobox',
    );
    await user.click(gd);
    await user.click(
      await screen.findByRole('option', { name: i18n.t('enums.growthDeterminacy.indeterminate') }),
    );
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(updateLifecycleConfig).toHaveBeenCalled());
    expect(updateLifecycleConfig).toHaveBeenCalledWith(
      'sp-1',
      'lc-1',
      expect.objectContaining({ growth_determinacy: 'indeterminate' }),
    );
  });

  it('hides the expert-only growth_determinacy field from a beginner', async () => {
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('beginner', false, { platformAdmin: true }),
    });

    await screen.findByTestId('form-field-cycle_type');
    expect(screen.queryByTestId('form-field-growth_determinacy')).toBeNull();
  });

  it('normalises a cleared optional lifecycle select to null on submit', async () => {
    const user = userEvent.setup();
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });

    // The mock starts with cultivation_cycle_type = 'annual'; clearing it to the
    // empty option must serialise as null (not '') in the update payload.
    const cct = within(await screen.findByTestId('form-field-cultivation_cycle_type')).getByRole(
      'combobox',
    );
    await user.click(cct);
    await user.click(await screen.findByRole('option', { name: '—' }));
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(updateLifecycleConfig).toHaveBeenCalled());
    expect(updateLifecycleConfig).toHaveBeenCalledWith(
      'sp-1',
      'lc-1',
      expect.objectContaining({ cultivation_cycle_type: null }),
    );
  });

  /**
   * The lifecycle config is installation-wide — one record per species, read by
   * every tenant — and `POST/PUT /species/{key}/lifecycle` carries
   * `require_platform_admin` since #1402 C.
   *
   * The disabled assertion is the load-bearing one. `useForm({ disabled })` was
   * inert here until the same change taught `src/components/form/Form*Field` to
   * stop overwriting `field.disabled` with an absent explicit prop, so a test that
   * only checked for the missing save bar would have passed over an editable form.
   */
  describe('a caller who is not a platform admin', () => {
    it('shows the values, explains why, and offers no way to save them', async () => {
      renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
        store: createStoreWithExpertise('expert'),
      });

      // Control: the read happened and the value is on screen.
      const cct = await screen.findByTestId('form-field-cultivation_cycle_type');
      expect(within(cct).getByDisplayValue('annual')).toBeInTheDocument();

      expect(screen.getByTestId('lifecycle-readonly-notice')).toBeInTheDocument();
      expect(screen.queryByTestId('form-submit-button')).toBeNull();
      expect(within(cct).getByDisplayValue('annual')).toBeDisabled();
    });
  });
});

describe('LifecycleConfigSection — load failure vs. no lifecycle (#3037)', () => {
  const notFound = () =>
    new ApiError(
      { error_id: 'e', error_code: 'ENTITY_NOT_FOUND', message: 'nope', details: [], timestamp: '', path: '/', method: 'GET' },
      404,
    );

  beforeEach(() => {
    i18n.changeLanguage('de');
    getLifecycleConfig.mockReset();
    createLifecycleConfig.mockReset();
  });

  it('says that the species has a lifecycle when someone else created it meanwhile (F-55)', async () => {
    getLifecycleConfig.mockRejectedValue(notFound());
    const existing_parts = [{ code: 'Ocimum basilicum', display_name: '', display_name_de: '' }];
    const detail = { field: 'species_key', reason: 'taken', code: 'DUPLICATE_ENTRY', existing: 'Ocimum basilicum', existing_parts };
    createLifecycleConfig.mockRejectedValue(
      new ApiError(
        { error_id: 'e', error_code: 'DUPLICATE_ENTRY', message: 'x', details: [detail], timestamp: '', path: '/', method: 'POST' },
        409,
      ),
    );
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });

    await userEvent.click(await screen.findByTestId('form-submit-button'));

    expect(await screen.findByText(/Diese Art hat schon einen Lebenszyklus/)).toBeInTheDocument();
    expect(screen.queryByText(/mit diesem Namen/)).not.toBeInTheDocument();
  });

  it('shows a failed read with a retry instead of offering to create a lifecycle', async () => {
    getLifecycleConfig.mockRejectedValueOnce(new Error('boom')).mockResolvedValue(makeLifecycle());
    const user = userEvent.setup();
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });

    await user.click(await screen.findByTestId('error-retry-button'));
    // The retry loads the stored lifecycle: the form saves, it does not create.
    expect(await screen.findByTestId('lifecycle-config-section')).toBeInTheDocument();
    expect(screen.getByTestId('form-submit-button')).toHaveTextContent(i18n.t('common.save'));
    expect(getLifecycleConfig).toHaveBeenCalledTimes(2);
  });

  it('offers to create a lifecycle only when there is none (404)', async () => {
    getLifecycleConfig.mockRejectedValue(notFound());
    renderWithProviders(<LifecycleConfigSection speciesKey="sp-1" />, {
      store: createStoreWithExpertise('expert', false, { platformAdmin: true }),
    });

    expect(await screen.findByTestId('form-submit-button')).toHaveTextContent(i18n.t('common.create'));
    expect(screen.queryByTestId('error-display')).toBeNull();
  });
});
