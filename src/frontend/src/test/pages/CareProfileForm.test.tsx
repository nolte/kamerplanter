import { useState } from 'react';
import { screen, waitFor, fireEvent, within } from '@testing-library/react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { CareProfile } from '@/api/types';
import CareProfileForm from '@/pages/pflege/components/CareProfileForm';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';

function makeCareProfile(overrides: Partial<CareProfile> = {}): CareProfile {
  return {
    key: 'cp-1',
    care_style: 'tropical',
    watering_interval_days: 7,
    winter_watering_multiplier: 1.0,
    watering_method: 'top_water',
    water_quality_hint: null,
    fertilizing_interval_days: 14,
    fertilizing_active_months: [3, 4, 5, 6, 7, 8, 9],
    repotting_interval_months: 12,
    pest_check_interval_days: 7,
    location_check_enabled: false,
    location_check_months: [],
    humidity_check_enabled: false,
    humidity_check_interval_days: 3,
    adaptive_learning_enabled: false,
    auto_create_watering_task: true,
    auto_create_fertilizing_task: true,
    auto_create_repotting_task: false,
    auto_create_pest_check_task: false,
    watering_interval_learned: null,
    fertilizing_interval_learned: null,
    notes: null,
    auto_generated: true,
    plant_key: 'pi-1',
    created_at: '2024-06-01T00:00:00Z',
    updated_at: null,
    ...overrides,
  };
}

const QUERY_TIMEOUT = { timeout: 5000 } as const;

describe('CareProfileForm', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
  });

  it('saves the profile via careApi.updateProfile and reports the update to the host', async () => {
    const profile = makeCareProfile();
    const saved = makeCareProfile({ care_style: 'succulent' });
    let patched = false;
    server.use(
      http.patch('/api/v1/care-reminders/plants/:key/profile', () => {
        patched = true;
        return HttpResponse.json(saved);
      }),
    );

    const onUpdated = vi.fn();
    const onDone = vi.fn();
    renderWithProviders(
      <CareProfileForm profile={profile} onUpdated={onUpdated} onDone={onDone} embedded />,
    );

    fireEvent.click(screen.getByTestId('save-profile-button'));

    await waitFor(() => expect(patched).toBe(true), QUERY_TIMEOUT);
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(saved), QUERY_TIMEOUT);
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it('resets the profile via careApi.resetProfile after confirmation and refreshes the host state', async () => {
    const profile = makeCareProfile({ care_style: 'custom' });
    const reset = makeCareProfile({ care_style: 'tropical' });
    let didReset = false;
    server.use(
      http.post('/api/v1/care-reminders/plants/:key/reset-profile', () => {
        didReset = true;
        return HttpResponse.json(reset);
      }),
    );

    const onUpdated = vi.fn();
    renderWithProviders(<CareProfileForm profile={profile} onUpdated={onUpdated} embedded />);

    // Reset is destructive, so clicking it only opens the confirmation dialog;
    // the API call fires from the dialog's confirm action.
    fireEvent.click(screen.getByTestId('reset-profile-button'));
    expect(didReset).toBe(false);
    await screen.findByTestId('confirm-dialog', {}, QUERY_TIMEOUT);
    fireEvent.click(screen.getByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(didReset).toBe(true), QUERY_TIMEOUT);
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(reset), QUERY_TIMEOUT);
  });

  it('cancelling the reset confirmation leaves the profile untouched', async () => {
    let didReset = false;
    server.use(
      http.post('/api/v1/care-reminders/plants/:key/reset-profile', () => {
        didReset = true;
        return HttpResponse.json(makeCareProfile());
      }),
    );

    renderWithProviders(
      <CareProfileForm profile={makeCareProfile()} onUpdated={vi.fn()} embedded />,
    );

    fireEvent.click(screen.getByTestId('reset-profile-button'));
    await screen.findByTestId('confirm-dialog', {}, QUERY_TIMEOUT);
    fireEvent.click(screen.getByTestId('confirm-dialog-cancel'));

    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).toBeNull(), QUERY_TIMEOUT);
    expect(didReset).toBe(false);
  });

  it('shows an unsaved-changes hint once a field is edited and clears it once the saved profile round-trips back in', async () => {
    const profile = makeCareProfile();
    const saved = makeCareProfile({ care_style: 'succulent' });
    server.use(
      http.patch('/api/v1/care-reminders/plants/:key/profile', () => HttpResponse.json(saved)),
    );

    // A minimal stateful host, matching how the real embedding page feeds the
    // saved profile back in via `onUpdated` — that round-trip is what clears
    // the dirty state (the profile prop and the local baseline both change).
    function Host() {
      const [current, setCurrent] = useState(profile);
      return <CareProfileForm profile={current} onUpdated={setCurrent} embedded />;
    }

    renderWithProviders(<Host />);

    expect(screen.queryByTestId('care-profile-dirty-hint')).toBeNull();

    const combobox = within(screen.getByTestId('care-style-select')).getByRole('combobox');
    fireEvent.mouseDown(combobox);
    fireEvent.click(await screen.findByRole('option', { name: i18n.t('enums.careStyle.succulent') }));

    await waitFor(() => expect(screen.getByTestId('care-profile-dirty-hint')).toBeTruthy());

    fireEvent.click(screen.getByTestId('save-profile-button'));

    await waitFor(() => expect(screen.queryByTestId('care-profile-dirty-hint')).toBeNull(), QUERY_TIMEOUT);
  });

  it('omits the Cancel action for the inline (embedded) placement', () => {
    renderWithProviders(
      <CareProfileForm profile={makeCareProfile()} onUpdated={vi.fn()} embedded />,
    );
    // Inline placement is always-editable: Save + Reset, no cancel affordance.
    expect(screen.queryByTestId('cancel-button')).toBeNull();
    expect(screen.getByTestId('save-profile-button')).toBeTruthy();
    expect(screen.getByTestId('reset-profile-button')).toBeTruthy();
  });

  it('renders a Cancel action when onCancel is supplied (dialog usage)', () => {
    renderWithProviders(
      <CareProfileForm profile={makeCareProfile()} onUpdated={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(screen.getByTestId('cancel-button')).toBeTruthy();
  });

  describe('watering interval (#3465)', () => {
    const TOMATO = {
      watering_interval_days: 3,
      watering_interval_source: 'template',
      effective_watering_interval_days: 2,
      effective_watering_interval_source: 'phase',
    } as const;

    function renderAndCapture(overrides: Partial<CareProfile>) {
      const bodies: Record<string, unknown>[] = [];
      server.use(
        http.patch('/api/v1/care-reminders/plants/:key/profile', async ({ request }) => {
          bodies.push((await request.json()) as Record<string, unknown>);
          return HttpResponse.json(makeCareProfile(overrides));
        }),
      );
      renderWithProviders(
        <CareProfileForm profile={makeCareProfile(overrides)} onUpdated={vi.fn()} embedded />,
      );
      return bodies;
    }

    const slider = () =>
      within(screen.getByTestId('watering-interval-slider')).getByRole('slider', { hidden: true });
    const ownSwitch = () =>
      within(screen.getByTestId('own-watering-interval-switch')).getByRole('switch');
    const save = async (bodies: unknown[]) => {
      fireEvent.click(screen.getByTestId('save-profile-button'));
      await waitFor(() => expect(bodies).toHaveLength(1), QUERY_TIMEOUT);
    };

    it('shows the interval in force and its source, not the stored one', () => {
      renderAndCapture(TOMATO);
      expect(slider()).toHaveAttribute('aria-valuenow', '2');
      expect(screen.getByTestId('watering-interval-in-force')).toHaveTextContent(
        'Zurzeit gilt: 2 Tage (Wert der Wachstumsphase)',
      );
      expect(ownSwitch()).not.toBeChecked();
    });

    it('claims no interval when another field is saved', async () => {
      const bodies = renderAndCapture(TOMATO);
      await save(bodies);
      expect(bodies[0]).not.toHaveProperty('watering_interval_days');
      expect(bodies[0].use_own_watering_interval).toBe(false);
    });

    it('lets the user keep the shown value as their own', async () => {
      const bodies = renderAndCapture(TOMATO);
      fireEvent.click(ownSwitch());
      expect(screen.getByTestId('care-profile-dirty-hint')).toBeInTheDocument();
      await save(bodies);
      expect(bodies[0]).toMatchObject({ watering_interval_days: 2, use_own_watering_interval: true });
    });

    it('makes a moved slider the own interval, also at the stored value', async () => {
      const bodies = renderAndCapture(TOMATO);
      fireEvent.change(slider(), { target: { value: 3 } });
      expect(ownSwitch()).toBeChecked();
      await save(bodies);
      expect(bodies[0]).toMatchObject({ watering_interval_days: 3, use_own_watering_interval: true });
    });

    it('gives an own interval back', async () => {
      const bodies = renderAndCapture({
        watering_interval_days: 9,
        watering_interval_source: 'user',
        effective_watering_interval_days: 9,
        effective_watering_interval_source: 'user',
      });
      expect(ownSwitch()).toBeChecked();
      fireEvent.click(ownSwitch());
      await save(bodies);
      expect(bodies[0]).not.toHaveProperty('watering_interval_days');
      expect(bodies[0].use_own_watering_interval).toBe(false);
    });

    it('does not offer the interval of a rest phase as the own one', () => {
      renderAndCapture({
        watering_interval_days: 14,
        watering_interval_source: 'user',
        effective_watering_interval_days: 35,
        effective_watering_interval_source: 'rest',
      });
      expect(slider()).toHaveAttribute('aria-valuenow', '14');
      expect(screen.getByTestId('watering-interval-in-force')).toHaveTextContent('35 Tage');
    });

    describe('typed in the custom style', () => {
      const CUSTOM = { ...TOMATO, care_style: 'custom' } as const;
      const field = (testId = 'watering-interval-slider') =>
        within(screen.getByTestId(testId)).getByRole('spinbutton');

      it.each(['', '0', '91', '2.5'])('blocks saving "%s" with an error at the field', async (text) => {
        const bodies = renderAndCapture(CUSTOM);
        fireEvent.change(field(), { target: { value: text } });
        expect(field()).toHaveAttribute('aria-invalid', 'true');
        expect(field()).toHaveAccessibleDescription('Gib eine ganze Zahl von 1 bis 90 ein.');
        expect(ownSwitch()).not.toBeChecked();

        fireEvent.click(screen.getByTestId('save-profile-button'));
        expect(field()).toHaveFocus();

        fireEvent.change(field(), { target: { value: '12' } });
        expect(field()).toHaveAttribute('aria-invalid', 'false');
        await save(bodies);
        // One request in all: the blocked click sent none.
        expect(bodies[0]).toMatchObject({ watering_interval_days: 12, use_own_watering_interval: true });
      });

      it('blocks an empty field of another interval too', async () => {
        const bodies = renderAndCapture(CUSTOM);
        fireEvent.change(field('fertilizing-interval-slider'), { target: { value: '' } });
        fireEvent.click(screen.getByTestId('save-profile-button'));
        expect(field('fertilizing-interval-slider')).toHaveFocus();
        // A row that is switched off hides its field and blocks nothing; its interval stays as it was.
        fireEvent.click(within(screen.getByTestId('auto-create-fertilizing-task-switch')).getByRole('switch'));
        await save(bodies);
        expect(bodies[0]).toMatchObject({ fertilizing_interval_days: 14 });
      });
    });

    it('says that the generated value applies after saving once the own one is switched off', () => {
      renderAndCapture({
        watering_interval_days: 9,
        watering_interval_source: 'user',
        effective_watering_interval_days: 9,
        effective_watering_interval_source: 'user',
      });
      fireEvent.click(ownSwitch());
      expect(screen.getByTestId('watering-interval-in-force')).toHaveTextContent(
        /^Nach dem Speichern wählt Kamerplanter das Intervall wieder selbst\.$/,
      );
    });

    it('names the nutrient plan that waters the plant', () => {
      renderAndCapture({ ...TOMATO, watered_by_nutrient_plan: true });
      expect(screen.getByTestId('watering-interval-in-force')).toHaveTextContent(
        'Zurzeit gibt der Nährstoffplan die Termine vor. Ohne ihn gilt: 2 Tage',
      );
    });
  });
});
