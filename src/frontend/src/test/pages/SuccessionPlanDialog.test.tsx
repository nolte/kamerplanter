import { useState } from 'react';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import SuccessionPlanDialog from '@/pages/durchlaeufe/SuccessionPlanDialog';
import * as sitesApi from '@/api/endpoints/sites';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import type { Location, SuccessionPlan } from '@/api/types';

const existingPlan: SuccessionPlan = {
  key: 'sp-1',
  name: 'Salat Staffelanbau',
  species_key: 'sp-1',
  cultivar_key: null,
  interval_days: 21,
  start_date: '2024-04-01',
  end_date: '2024-09-01',
  plants_per_batch: 6,
  total_batches: 8,
  completed_batches: 2,
  status: 'active',
  reminder_days_before: 3,
  location_key: null,
  notes: null,
  created_at: '2024-01-01T00:00:00Z',
  updated_at: null,
};

describe('SuccessionPlanDialog', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
  });

  it('renders the create title and the batch preview', async () => {
    renderWithProviders(
      <SuccessionPlanDialog open onClose={() => {}} onSaved={() => {}} />,
    );
    expect(await screen.findByText('Staffelanbau anlegen')).toBeTruthy();
    // Preview alert is always shown; with equal start/end and interval 21 => 1 batch
    const preview = screen.getByTestId('batch-preview');
    expect(within(preview).getByText(/1 Staffeln/)).toBeTruthy();
  });

  it('shows an edit title and locks the species field in edit mode', async () => {
    renderWithProviders(
      <SuccessionPlanDialog open plan={existingPlan} onClose={() => {}} onSaved={() => {}} />,
    );
    expect(await screen.findByText('Staffelanbau bearbeiten')).toBeTruthy();
    const speciesInput = screen.getByTestId('form-field-species_key').querySelector('input');
    expect(speciesInput?.disabled).toBe(true);
  });

  it('creates a plan and calls onSaved', async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    renderWithProviders(
      <SuccessionPlanDialog open onClose={() => {}} onSaved={onSaved} />,
    );

    await user.type(
      screen.getByTestId('form-field-name').querySelector('input')!,
      'Neuer Staffelplan',
    );

    // Pick a species from the autocomplete. mockSpecies lists "Tomato" first; the
    // German UI leads the option with the German name (#2902).
    const speciesInput = screen
      .getByTestId('form-field-species_key')
      .querySelector('input')!;
    await user.click(speciesInput);
    await user.type(speciesInput, 'Tom');
    const option = await screen.findByText('Tomate, Tomato');
    await user.click(option);

    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => {
      expect(onSaved).toHaveBeenCalled();
    });
  });

  it('updates an existing plan in edit mode and calls onSaved', async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    renderWithProviders(
      <SuccessionPlanDialog
        open
        plan={existingPlan}
        onClose={() => {}}
        onSaved={onSaved}
      />,
    );

    await screen.findByText('Staffelanbau bearbeiten');
    const nameInput = screen
      .getByTestId('form-field-name')
      .querySelector('input')!;
    await user.clear(nameInput);
    await user.type(nameInput, 'Salat Staffelanbau v2');

    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(onSaved).toHaveBeenCalled());
  });

  it('preserves the assigned location when editing only the notes', async () => {
    const planWithLocation: SuccessionPlan = {
      ...existingPlan,
      location_key: 'loc-1',
    };
    let capturedBody: Record<string, unknown> | null = null;
    server.use(
      http.put(
        '/api/v1/t/:tenant/succession-plans/:key',
        async ({ params, request }) => {
          capturedBody = (await request.json()) as Record<string, unknown>;
          return HttpResponse.json({
            ...planWithLocation,
            key: params.key as string,
            ...capturedBody,
          });
        },
      ),
    );

    const user = userEvent.setup();
    const onSaved = vi.fn();
    renderWithProviders(
      <SuccessionPlanDialog
        open
        plan={planWithLocation}
        onClose={() => {}}
        onSaved={onSaved}
      />,
    );

    await screen.findByText('Staffelanbau bearbeiten');

    // The resolved site backfills so the saved location stays selected.
    await waitFor(() => {
      const locationInput = screen
        .getByTestId('form-field-location_key')
        .querySelector('input');
      expect(locationInput?.value).toBe('loc-1');
    });

    // Change only the notes, leaving the location untouched.
    const notesInput = screen
      .getByTestId('form-field-notes')
      .querySelector('textarea')!;
    await user.type(notesInput, 'Nur eine Notiz');

    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(capturedBody).not.toBeNull();
    expect(capturedBody!.location_key).toBe('loc-1');
  });

  it('sends the time in the bed per batch, and null once it is cleared (GP-FR-074)', async () => {
    const bodies: Record<string, unknown>[] = [];
    server.use(
      http.put('/api/v1/t/:tenant/succession-plans/:key', async ({ params, request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        bodies.push(body);
        return HttpResponse.json({ ...existingPlan, key: params.key as string, ...body });
      }),
    );
    const user = userEvent.setup();
    const onSaved = vi.fn();
    const { unmount } = renderWithProviders(
      <SuccessionPlanDialog open plan={existingPlan} onClose={() => {}} onSaved={onSaved} />,
    );
    await screen.findByText('Staffelanbau bearbeiten');
    const duration = screen.getByTestId('form-field-batch_duration_days').querySelector('input')!;
    expect(duration.value).toBe('');
    await user.type(duration, '42');
    await user.click(screen.getByTestId('form-submit-button'));
    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1));
    expect(bodies[0].batch_duration_days).toBe(42);
    unmount();

    renderWithProviders(
      <SuccessionPlanDialog
        open
        plan={{ ...existingPlan, batch_duration_days: 42 }}
        onClose={() => {}}
        onSaved={onSaved}
      />,
    );
    await screen.findByText('Staffelanbau bearbeiten');
    const filled = screen.getByTestId('form-field-batch_duration_days').querySelector('input')!;
    expect(filled.value).toBe('42');
    await user.clear(filled);
    await user.click(screen.getByTestId('form-submit-button'));
    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(2));
    expect(bodies[1].batch_duration_days).toBeNull();
  });

  it('recomputes the live batch preview from the schedule window', async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <SuccessionPlanDialog open onClose={() => {}} onSaved={() => {}} />,
    );

    await screen.findByTestId('batch-preview');
    // start defaults to today; widen the window so the preview grows beyond 1.
    const startField = screen.getByLabelText(/Beginn/) as HTMLInputElement;
    const endField = screen.getByLabelText(/Ende/) as HTMLInputElement;
    await user.clear(startField);
    await user.type(startField, '2024-04-01');
    await user.clear(endField);
    await user.type(endField, '2024-06-01');

    // 61-day span / 21-day interval + 1 => 3 staggered batches.
    await waitFor(() => {
      expect(screen.getByTestId('batch-preview').textContent).toMatch(
        /3 Staffeln/,
      );
    });
  });

  it('loads and offers cultivar options once a species is selected', async () => {
    server.use(
      http.get('/api/v1/species/:key/cultivars', () =>
        HttpResponse.json([
          { key: 'cv-1', name: 'Marmande', species_key: 'sp-1' },
        ]),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <SuccessionPlanDialog open onClose={() => {}} onSaved={() => {}} />,
    );

    const speciesInput = screen
      .getByTestId('form-field-species_key')
      .querySelector('input')!;
    await user.click(speciesInput);
    await user.type(speciesInput, 'Tom');
    await user.click(await screen.findByText('Tomate, Tomato'));

    // Cultivar select becomes enabled and renders the mapped option.
    const cultivarField = await screen.findByTestId('form-field-cultivar_key');
    await user.click(within(cultivarField).getByRole('combobox'));
    expect(
      await within(await screen.findByRole('listbox')).findByText('Marmande'),
    ).toBeTruthy();
  });

  it('blocks submission when the end date is before the start date', async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    renderWithProviders(
      <SuccessionPlanDialog open onClose={() => {}} onSaved={onSaved} />,
    );

    await user.type(
      screen.getByTestId('form-field-name').querySelector('input')!,
      'Ungueltiger Plan',
    );

    const speciesInput = screen
      .getByTestId('form-field-species_key')
      .querySelector('input')!;
    await user.click(speciesInput);
    await user.type(speciesInput, 'Tom');
    await user.click(await screen.findByText('Tomate, Tomato'));

    // Set an end date before the start date (start defaults to today).
    // FormDateField has no testid, so locate it by its label.
    const endField = screen.getByLabelText(/Ende/) as HTMLInputElement;
    await user.clear(endField);
    await user.type(endField, '2000-01-01');

    await waitFor(() => {
      expect(screen.getByTestId('batch-preview').textContent).toMatch(
        /Ende muss am oder nach dem Beginn/i,
      );
    });

    await user.click(screen.getByTestId('form-submit-button'));
    expect(onSaved).not.toHaveBeenCalled();
  });

  /**
   * #1628 UI review: the species picker was disabled while the catalogue
   * loaded with no visible reason — indistinguishable, at a glance, from a
   * field the form itself decided to lock. `PropagationEventDialog` already
   * showed a loading helper text for the same shared field component; this
   * follows that pattern instead of leaving the disablement unexplained.
   */
  it('shows a loading helper text on the species field while the catalogue is in flight', async () => {
    let resolveSpecies!: () => void;
    const pending = new Promise<void>((resolve) => {
      resolveSpecies = resolve;
    });
    server.use(
      http.get('/api/v1/species', async () => {
        await pending;
        return HttpResponse.json({ items: [], total: 0, offset: 0, limit: 200 });
      }),
    );

    renderWithProviders(<SuccessionPlanDialog open onClose={() => {}} onSaved={() => {}} />);

    const field = screen.getByTestId('form-field-species_key');
    expect(field.querySelector('input')?.disabled).toBe(true);
    expect(field.textContent).toContain(i18n.t('common.loading'));

    resolveSpecies();

    await waitFor(() => {
      expect(field.querySelector('input')?.disabled).toBe(false);
    });
    expect(field.textContent).not.toContain(i18n.t('common.loading'));
  });

  /**
   * #3276 F-4 — opening a plan with a location starts a read of that location to pre-select
   * its site. The answer can arrive after the dialog moved on: to another plan, or after the
   * user picked a site. It must not land then. The location read is held by a spy so the
   * test decides when it answers, and awaits that answer before asserting.
   */
  describe('the site pre-fill of a plan with a location', () => {
    const secondSite = {
      key: 'site-2',
      name: 'Raised Beds',
      type: 'outdoor',
      gps_coordinates: null,
      climate_zone: '8b',
      total_area_m2: 20,
      created_at: '2024-01-01T00:00:00Z',
      updated_at: null,
    };

    function locationOn(key: string, siteKey: string): Location {
      return {
        key,
        site_key: siteKey,
        name: key,
        location_type_key: 'lt-bed',
        parent_location_key: null,
        depth: 0,
        path: key,
        created_at: '2024-01-01T00:00:00Z',
        updated_at: null,
      } as unknown as Location;
    }

    /** Holds the location read until the test answers it with `loc-1` on `site-1`. */
    function holdFirstLocation(): { answer: () => Promise<void> } {
      let resolveHeld: (loc: Location) => void = () => {};
      const held = new Promise<Location>((resolve) => {
        resolveHeld = resolve;
      });
      vi.spyOn(sitesApi, 'getLocation').mockReturnValue(held);
      return {
        answer: async () => {
          resolveHeld(locationOn('loc-1', 'site-1'));
          // The dialog's `.then` was chained onto `held` before this await, so it has run
          // by the time the await returns.
          await act(async () => {
            await held;
          });
        },
      };
    }

    function siteValue(): string | undefined {
      return screen.getByTestId('form-field-site_key').querySelector('input')?.value;
    }

    beforeEach(() => {
      server.use(
        http.get('/api/v1/t/:tenant/sites', () =>
          HttpResponse.json([
            {
              key: 'site-1',
              name: 'Main Greenhouse',
              type: 'greenhouse',
              gps_coordinates: null,
              climate_zone: '8b',
              total_area_m2: 50,
              created_at: '2024-01-01T00:00:00Z',
              updated_at: null,
            },
            secondSite,
          ]),
        ),
      );
    });

    afterEach(() => {
      vi.restoreAllMocks();
    });

    it('does not write the previous plan’s site once the dialog shows another plan', async () => {
      const first = holdFirstLocation();
      const planA: SuccessionPlan = { ...existingPlan, location_key: 'loc-1' };
      // Without a location of its own, plan B leaves the site empty — so only the staleness
      // of A's answer, not the "site already chosen" rule, can keep A's site out.
      const planB: SuccessionPlan = {
        ...existingPlan,
        key: 'sp-2',
        name: 'Radieschen Sukzession',
        location_key: null,
      };
      let showPlan: (plan: SuccessionPlan) => void = () => {};
      function Harness() {
        const [plan, setPlan] = useState<SuccessionPlan>(planA);
        showPlan = setPlan;
        return <SuccessionPlanDialog open plan={plan} onClose={() => {}} onSaved={() => {}} />;
      }
      renderWithProviders(<Harness />);
      await screen.findByText('Staffelanbau bearbeiten');
      await waitFor(() => expect(sitesApi.getLocation).toHaveBeenCalledWith('loc-1'));

      act(() => showPlan(planB));
      const nameInput = screen.getByTestId('form-field-name').querySelector('input')!;
      await waitFor(() => expect(nameInput.value).toBe('Radieschen Sukzession'));

      await first.answer();

      expect(siteValue()).toBe('');
    });

    it('does not overwrite a site the user picked before the pre-fill arrived', async () => {
      const first = holdFirstLocation();
      const user = userEvent.setup();
      renderWithProviders(
        <SuccessionPlanDialog
          open
          plan={{ ...existingPlan, location_key: 'loc-1' }}
          onClose={() => {}}
          onSaved={() => {}}
        />,
      );
      await screen.findByText('Staffelanbau bearbeiten');
      await waitFor(() => expect(sitesApi.getLocation).toHaveBeenCalledWith('loc-1'));

      await user.click(within(screen.getByTestId('form-field-site_key')).getByRole('combobox'));
      await user.click(await screen.findByTestId('form-option-site_key-site-2'));
      await waitFor(() => expect(siteValue()).toBe('site-2'));

      await first.answer();

      expect(siteValue()).toBe('site-2');
    });

    it('still pre-selects the site of the plan’s location', async () => {
      const first = holdFirstLocation();
      renderWithProviders(
        <SuccessionPlanDialog
          open
          plan={{ ...existingPlan, location_key: 'loc-1' }}
          onClose={() => {}}
          onSaved={() => {}}
        />,
      );
      await screen.findByText('Staffelanbau bearbeiten');
      await waitFor(() => expect(sitesApi.getLocation).toHaveBeenCalledWith('loc-1'));

      await first.answer();

      expect(siteValue()).toBe('site-1');
    });
  });
});
