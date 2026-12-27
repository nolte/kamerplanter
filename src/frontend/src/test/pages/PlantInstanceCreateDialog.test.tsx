import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import PlantInstanceCreateDialog, {
  type PlantInstanceDuplicateData,
} from '@/pages/pflanzen/PlantInstanceCreateDialog';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { contributeReferenceImage } from '@/api/endpoints/identification';

// The undici multipart parser in the test env cannot re-read a File field from
// `request.formData()`, so we spy on the reference endpoint directly to assert
// the arguments instead of round-tripping the multipart body through MSW.
vi.mock('@/api/endpoints/identification', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/endpoints/identification')>();
  return {
    ...actual,
    contributeReferenceImage: vi
      .fn()
      .mockResolvedValue({ indexed: true, species_key: 'sp-1', dim: 768 }),
  };
});
const contributeReferenceMock = vi.mocked(contributeReferenceImage);

// Mode is mocked through a mutable holder so a test can switch to the Light mode
// without rebuilding the module graph (same pattern as PlantIdentificationDialog).
const modeMock = vi.hoisted(() => ({ isLightMode: false, isFullMode: true }));
vi.mock('@/config/mode', () => ({
  get isLightMode() {
    return modeMock.isLightMode;
  },
  get isFullMode() {
    return modeMock.isFullMode;
  },
  KAMERPLANTER_MODE: 'full',
}));

const REFERENCE_CONSENT = {
  purpose: 'reference_contribution',
  label: 'Referenzbeitrag',
  description: '',
  legal_basis: 'consent',
  required: false,
  granted_at: null,
  revoked_at: null,
};

describe('PlantInstanceCreateDialog', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
    contributeReferenceMock.mockClear();
    modeMock.isLightMode = false;
    modeMock.isFullMode = true;
  });

  it('renders the create dialog with the create title when open', async () => {
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
    );
    expect(await screen.findByTestId('plant-instance-create-dialog')).toBeTruthy();
    expect(within(screen.getByRole('dialog')).getByText('Pflanze erstellen')).toBeTruthy();
  });

  it('does not render content when closed', () => {
    renderWithProviders(
      <PlantInstanceCreateDialog open={false} onClose={() => {}} onCreated={() => {}} />,
    );
    expect(screen.queryByTestId('plant-instance-create-dialog')).toBeNull();
  });

  it('prefills the instance id from a generated value', async () => {
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
    );
    const idField = within(await screen.findByTestId('form-field-instance_id')).getByRole('textbox');
    await waitFor(() => {
      expect((idField as HTMLInputElement).value.length).toBeGreaterThan(0);
    });
  });

  /**
   * #3016: `planted_on` defaulted to the UTC day (`toISOString()` cut to the date), so between 00:00 and
   * 02:00 CEST a plant created "today" was planted yesterday. The default is the user's local date.
   */
  it('defaults planted_on to the local date at 00:30 CET, not the UTC day', async () => {
    const zone = process.env.TZ;
    process.env.TZ = 'Europe/Berlin';
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-11-17T23:30:00Z')); // 2026-11-18 00:30 CET
    try {
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      const field = await screen.findByTestId('form-field-planted_on');
      expect((field.querySelector('input') as HTMLInputElement).value).toBe('2026-11-18');
    } finally {
      vi.useRealTimers();
      if (zone === undefined) delete process.env.TZ;
      else process.env.TZ = zone;
    }
  });

  it('frames the current-phase field as actual-state capture via helper text', async () => {
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
    );
    await screen.findByTestId('plant-instance-create-dialog');
    // The descriptive helper text makes the phase an intentional actual-state
    // choice (REQ-003 #539 gap 3), not a silent auto-selection.
    expect(
      within(screen.getByRole('dialog')).getByText(/Aktueller Ist-Stand der Pflanze/),
    ).toBeTruthy();
  });

  it('shows the duplicate title and disables species when duplicating', async () => {
    const duplicateFrom: PlantInstanceDuplicateData = {
      species_key: 'sp-1',
      cultivar_key: null,
      plant_name: 'Big Red',
      substrate_key: null,
      substrate_type_override: null,
      current_phase_key: null,
      slot_key: null,
    };
    renderWithProviders(
      <PlantInstanceCreateDialog
        open
        onClose={() => {}}
        onCreated={() => {}}
        duplicateFrom={duplicateFrom}
      />,
    );
    expect(
      within(await screen.findByRole('dialog')).getByText('Pflanze duplizieren'),
    ).toBeTruthy();
  });

  it('submits a new plant instance and calls onCreated with the new key', async () => {
    const user = userEvent.setup();
    const onCreated = vi.fn();
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={() => {}} onCreated={onCreated} />,
    );

    // species + instance_id are required; pick species via the autocomplete
    const speciesInput = within(await screen.findByTestId('form-field-species_key')).getByRole('combobox');
    await user.click(speciesInput);
    await user.type(speciesInput, 'Solanum');
    const option = await screen.findByRole('option', { name: /Solanum lycopersicum/ });
    await user.click(option);

    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => {
      expect(onCreated).toHaveBeenCalledOnce();
    });
    expect(onCreated).toHaveBeenCalledWith('plant-new');
  });

  it('surfaces a server error without calling onCreated', async () => {
    server.use(
      http.post('/api/v1/plant-instances', () =>
        HttpResponse.json(
          { error_id: 'e', error_code: 'CONFLICT', message: 'dup', details: [], timestamp: '', path: '', method: '' },
          { status: 409 },
        ),
      ),
      http.post('/api/v1/t/:tenant/plant-instances', () =>
        HttpResponse.json(
          { error_id: 'e', error_code: 'CONFLICT', message: 'dup', details: [], timestamp: '', path: '', method: '' },
          { status: 409 },
        ),
      ),
    );
    const user = userEvent.setup();
    const onCreated = vi.fn();
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={() => {}} onCreated={onCreated} />,
    );

    const speciesInput = within(await screen.findByTestId('form-field-species_key')).getByRole('combobox');
    await user.click(speciesInput);
    await user.type(speciesInput, 'Solanum');
    await user.click(await screen.findByRole('option', { name: /Solanum lycopersicum/ }));

    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => {
      expect(screen.getByTestId('form-submit-button')).not.toBeDisabled();
    });
    expect(onCreated).not.toHaveBeenCalled();
  });

  it('calls onClose when cancelled', async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={onClose} onCreated={() => {}} />,
    );
    await user.click(await screen.findByTestId('form-cancel-button'));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('resolves the location cascade from a duplicated slot', async () => {
    // Duplicating from a plant with a slot_key triggers getSlot → getLocation →
    // listSlots and pre-populates site/location/slot via the skip-reset refs.
    const duplicateFrom: PlantInstanceDuplicateData = {
      species_key: 'sp-1',
      cultivar_key: null,
      plant_name: 'Big Red',
      substrate_key: null,
      substrate_type_override: 'coco',
      current_phase_key: null,
      slot_key: 'slot-1',
    };
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} duplicateFrom={duplicateFrom} />,
    );

    // The slot select becomes populated once the cascade resolves
    await waitFor(() => {
      expect(screen.getByTestId('form-field-slot_key')).toBeTruthy();
    });
    // Species is locked for duplicates
    const speciesInput = within(screen.getByTestId('form-field-species_key')).getByRole('combobox');
    expect(speciesInput).toBeDisabled();
  });

  it('selecting a site populates the location select cascade', async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
    );

    const siteSelect = within(await screen.findByTestId('form-field-site_key')).getByRole('combobox');
    await user.click(siteSelect);
    await user.click(await screen.findByRole('option', { name: 'Main Greenhouse' }));

    // The location field reacts to the selected site without throwing
    await waitFor(() => {
      expect(screen.getByTestId('form-field-slot_key')).toBeTruthy();
    });
  });

  // ── Species favorite toggle (issue #546) ────────────────────────────
  describe('species favorite toggle', () => {
    async function selectTomato(user: ReturnType<typeof userEvent.setup>) {
      const speciesInput = within(
        await screen.findByTestId('form-field-species_key'),
      ).getByRole('combobox');
      await user.click(speciesInput);
      await user.type(speciesInput, 'Solanum');
      await user.click(await screen.findByRole('option', { name: /Solanum lycopersicum/ }));
    }

    it('disables the favorite toggle while no species is selected', async () => {
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      const toggle = await screen.findByTestId('favorite-toggle-species');
      expect(toggle).toBeDisabled();
    });

    it('enables the favorite toggle once a species is selected', async () => {
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);
      const toggle = screen.getByTestId('favorite-toggle-species');
      await waitFor(() => expect(toggle).not.toBeDisabled());
      // Not yet a favorite → aria-pressed is false.
      expect(toggle).toHaveAttribute('aria-pressed', 'false');
    });

    it('reflects an already-favorited species from the loaded favorites', async () => {
      server.use(
        http.get('/api/v1/t/:tenant/favorites', () =>
          HttpResponse.json([
            {
              key: 'fav-1',
              target_key: 'sp-1',
              target_type: 'species',
              source: 'manual',
              cascade_from_key: null,
              favorited_at: '2026-01-01T00:00:00Z',
            },
          ]),
        ),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);
      const toggle = screen.getByTestId('favorite-toggle-species');
      await waitFor(() => expect(toggle).toHaveAttribute('aria-pressed', 'true'));
    });

    it('adds the selected species to favorites on click and persists it', async () => {
      const addedKeys: string[] = [];
      server.use(
        http.get('/api/v1/t/:tenant/favorites', () => HttpResponse.json([])),
        http.post('/api/v1/t/:tenant/favorites', async ({ request }) => {
          const body = (await request.json()) as { target_key: string; source: string };
          addedKeys.push(body.target_key);
          return HttpResponse.json(
            {
              key: 'fav-new',
              target_key: body.target_key,
              target_type: 'species',
              source: body.source,
              cascade_from_key: null,
              favorited_at: '2026-01-01T00:00:00Z',
            },
            { status: 201 },
          );
        }),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);
      const toggle = screen.getByTestId('favorite-toggle-species');
      await waitFor(() => expect(toggle).not.toBeDisabled());

      await user.click(toggle);

      // Optimistic UI flips to favorited immediately …
      await waitFor(() => expect(toggle).toHaveAttribute('aria-pressed', 'true'));
      // … and the backend persists the selected species key.
      await waitFor(() => expect(addedKeys).toEqual(['sp-1']));
    });

    it('does not interfere with the create submission after favoriting', async () => {
      const createdPayloads: Array<{ species_key: string }> = [];
      server.use(
        http.get('/api/v1/t/:tenant/favorites', () => HttpResponse.json([])),
        http.post('/api/v1/t/:tenant/favorites', () =>
          HttpResponse.json(
            {
              key: 'fav-new',
              target_key: 'sp-1',
              target_type: 'species',
              source: 'manual',
              cascade_from_key: null,
              favorited_at: '2026-01-01T00:00:00Z',
            },
            { status: 201 },
          ),
        ),
        http.post('/api/v1/t/:tenant/plant-instances', async ({ request }) => {
          const body = (await request.json()) as { species_key: string };
          createdPayloads.push({ species_key: body.species_key });
          return HttpResponse.json({ key: 'plant-new', ...body }, { status: 201 });
        }),
      );
      const user = userEvent.setup();
      const onCreated = vi.fn();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={onCreated} />,
      );
      await selectTomato(user);
      const toggle = screen.getByTestId('favorite-toggle-species');
      await waitFor(() => expect(toggle).not.toBeDisabled());
      await user.click(toggle);

      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
      // The favorite action left the form intact: species_key still submits.
      expect(createdPayloads).toEqual([{ species_key: 'sp-1' }]);
    });
  });

  // ── Per-instance cultivation cycle (ADR-006 E1, #565 Phase 2) ────────
  describe('cultivation cycle override', () => {
    async function selectTomato(user: ReturnType<typeof userEvent.setup>) {
      const speciesInput = within(
        await screen.findByTestId('form-field-species_key'),
      ).getByRole('combobox');
      await user.click(speciesInput);
      await user.type(speciesInput, 'Solanum');
      await user.click(await screen.findByRole('option', { name: /Solanum lycopersicum/ }));
    }

    it('defaults to "same as the species" and submits null', async () => {
      const payloads: Array<{ cultivation_cycle_type: string | null }> = [];
      server.use(
        http.post('/api/v1/t/:tenant/plant-instances', async ({ request }) => {
          const body = (await request.json()) as { cultivation_cycle_type: string | null };
          payloads.push({ cultivation_cycle_type: body.cultivation_cycle_type });
          return HttpResponse.json({ key: 'plant-new', ...body }, { status: 201 });
        }),
      );
      const user = userEvent.setup();
      const onCreated = vi.fn();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={onCreated} />,
      );
      await selectTomato(user);
      // Tomato is a facultative species, so the cultivation-cycle field is rendered
      // and defaults to "same as the species".
      expect(await screen.findByTestId('form-field-cultivation_cycle_type')).toBeTruthy();
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
      expect(payloads).toEqual([{ cultivation_cycle_type: null }]);
    });

    it('hides the cycle select and shows an informative note for a non-facultative species (#615)', async () => {
      // ADR-006 E6: a species that is not cultivation_flexible offers no per-instance
      // cycle choice — the select is hidden and a caption explains the cycle follows
      // the species default.
      server.use(
        http.get('/api/v1/species', () =>
          HttpResponse.json({
            items: [
              {
                key: 'sp-lettuce',
                scientific_name: 'Lactuca sativa',
                common_names: ['Lettuce'],
                family_key: 'fam-1',
                genus: 'Lactuca',
                hardiness_zones: ['4-9'],
                native_habitat: 'Mediterranean',
                growth_habit: 'herb',
                root_type: 'fibrous',
                allelopathy_score: 0,
                base_temp: 5,
                cultivation_flexible: false,
                created_at: '2024-01-01T00:00:00Z',
                updated_at: null,
              },
            ],
            total: 1,
            offset: 0,
            limit: 50,
          }),
        ),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      const speciesInput = within(
        await screen.findByTestId('form-field-species_key'),
      ).getByRole('combobox');
      await user.click(speciesInput);
      await user.type(speciesInput, 'Lactuca');
      await user.click(await screen.findByRole('option', { name: /Lactuca sativa/ }));

      await waitFor(() =>
        expect(screen.getByTestId('cultivation-cycle-fixed-note')).toBeTruthy(),
      );
      expect(screen.queryByTestId('form-field-cultivation_cycle_type')).toBeNull();
    });

    it('submits the chosen cycle when the grower overrides it per plant', async () => {
      const payloads: Array<{ cultivation_cycle_type: string | null }> = [];
      server.use(
        http.post('/api/v1/t/:tenant/plant-instances', async ({ request }) => {
          const body = (await request.json()) as { cultivation_cycle_type: string | null };
          payloads.push({ cultivation_cycle_type: body.cultivation_cycle_type });
          return HttpResponse.json({ key: 'plant-new', ...body }, { status: 201 });
        }),
      );
      const user = userEvent.setup();
      const onCreated = vi.fn();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={onCreated} />,
      );
      await selectTomato(user);

      const cycleSelect = within(
        await screen.findByTestId('form-field-cultivation_cycle_type'),
      ).getByRole('combobox');
      await user.click(cycleSelect);
      await user.click(await screen.findByRole('option', { name: 'Mehrjährig' }));

      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
      expect(payloads).toEqual([{ cultivation_cycle_type: 'perennial' }]);
    });
  });

  // ── Start-phase source resolution (issue #626) ───────────────────────
  describe('current-phase source resolution', () => {
    async function selectTomato(user: ReturnType<typeof userEvent.setup>) {
      const speciesInput = within(
        await screen.findByTestId('form-field-species_key'),
      ).getByRole('combobox');
      await user.click(speciesInput);
      await user.type(speciesInput, 'Solanum');
      await user.click(await screen.findByRole('option', { name: /Solanum lycopersicum/ }));
    }

    // The default start phase comes from an asynchronous lookup, and submitting before it
    // has landed sends `null`. The select shows the chosen phase's name once the default is
    // set (an empty select renders only a zero-width space), so that is what to wait for.
    async function waitForPhaseOptions() {
      const field = await screen.findByTestId('form-field-current_phase_key');
      await waitFor(() => {
        const shown = (within(field).getByRole('combobox').textContent ?? '').replace(/[\u200b\s]/g, '');
        expect(shown).not.toBe('');
      });
    }

    function phaseSequenceWithEntries() {
      // Entry keys (seq-entry-*) deliberately differ from the LifecycleConfig
      // growth-phase keys (gp-*) so the assertion proves the default came from
      // the PhaseSequence, not the fallback source.
      return {
        key: 'seq-1',
        name: 'tomato-sequence',
        display_name: 'Tomato Sequence',
        display_name_de: 'Tomaten-Sequenz',
        description: '',
        description_de: '',
        species_key: 'sp-1',
        cycle_type: 'annual',
        is_repeating: false,
        cycle_restart_entry_order: null,
        typical_lifespan_years: null,
        dormancy_required: false,
        vernalization_required: false,
        vernalization_min_days: null,
        photoperiod_type: 'day_neutral',
        critical_day_length_hours: null,
        is_system: true,
        tags: [],
        entries: [
          {
            key: 'seq-entry-flowering',
            phase_sequence_key: 'seq-1',
            phase_definition_key: 'pd-flowering',
            sequence_order: 2,
            override_duration_days: null,
            effective_duration_days: 60,
            is_terminal: true,
            allows_harvest: true,
            is_recurring: false,
            phase_definition: {
              key: 'pd-flowering',
              name: 'flowering',
              display_name: 'Flowering',
              display_name_de: 'Blüte',
              description: '',
              description_de: '',
              typical_duration_days: 60,
              stress_tolerance: 'low',
              watering_interval_days: null,
              illustration: '',
              tags: [],
              is_system: true,
              usage_count: 0,
              created_at: null,
              updated_at: null,
            },
            created_at: null,
            updated_at: null,
          },
          {
            key: 'seq-entry-germination',
            phase_sequence_key: 'seq-1',
            phase_definition_key: 'pd-germination',
            sequence_order: 1,
            override_duration_days: null,
            effective_duration_days: 7,
            is_terminal: false,
            allows_harvest: false,
            is_recurring: false,
            phase_definition: {
              key: 'pd-germination',
              name: 'germination',
              display_name: 'Germination',
              display_name_de: 'Keimung',
              description: '',
              description_de: '',
              typical_duration_days: 7,
              stress_tolerance: 'low',
              watering_interval_days: null,
              illustration: '',
              tags: [],
              is_system: true,
              usage_count: 0,
              created_at: null,
              updated_at: null,
            },
            created_at: null,
            updated_at: null,
          },
        ],
        created_at: null,
        updated_at: null,
      };
    }

    it('defaults current_phase_key from the PhaseSequence entries, not LifecycleConfig (#626)', async () => {
      const payloads: Array<{ current_phase_key: string | null }> = [];
      server.use(
        http.get('/api/v1/species/:key/phase-sequence', () =>
          HttpResponse.json(phaseSequenceWithEntries()),
        ),
        http.post('/api/v1/t/:tenant/plant-instances', async ({ request }) => {
          const body = (await request.json()) as { current_phase_key: string | null };
          payloads.push({ current_phase_key: body.current_phase_key });
          return HttpResponse.json({ key: 'plant-new', ...body }, { status: 201 });
        }),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);
      await waitForPhaseOptions();
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(payloads).toHaveLength(1));
      // The unchanged form pre-selects the first PhaseSequence entry (ordered by
      // sequence_order) — a key in the backend's _valid_phase_keys set — instead
      // of a LifecycleConfig growth-phase key (gp-veg), so create no longer 422s.
      expect(payloads[0].current_phase_key).toBe('seq-entry-germination');
    });

    it('duplicates a bolted plant into the first phase, since none can start off the path (REQ-003 E6)', async () => {
      const payloads: Array<{ current_phase_key: string | null }> = [];
      const sequence = phaseSequenceWithEntries();
      server.use(
        http.get('/api/v1/species/:key/phase-sequence', () =>
          HttpResponse.json({
            ...sequence,
            entries: [...sequence.entries, { ...sequence.entries[0], key: 'seq-entry-bolting', sequence_order: 9, is_off_path: true }],
          }),
        ),
        http.post('/api/v1/t/:tenant/plant-instances', async ({ request }) => {
          const body = (await request.json()) as { current_phase_key: string | null };
          payloads.push({ current_phase_key: body.current_phase_key });
          return HttpResponse.json({ key: 'plant-new', ...body }, { status: 201 });
        }),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog
          open
          onClose={() => {}}
          onCreated={() => {}}
          duplicateFrom={{
            species_key: 'sp-1',
            cultivar_key: null,
            plant_name: 'Bolted',
            substrate_key: null,
            substrate_type_override: null,
            current_phase_key: 'seq-entry-bolting',
            slot_key: null,
          }}
        />,
      );
      await waitForPhaseOptions();
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(payloads).toHaveLength(1));
      expect(payloads[0].current_phase_key).toBe('seq-entry-germination');
    });

    it('labels the PhaseSequence phases with the German catalogue name in the German UI (#2889)', async () => {
      server.use(
        http.get('/api/v1/species/:key/phase-sequence', () =>
          HttpResponse.json(phaseSequenceWithEntries()),
        ),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);
      await waitForPhaseOptions();
      const field = screen.getByTestId('form-field-current_phase_key');
      // The pre-selected first entry is germination: `display_name_de` "Keimung", never the English "Germination".
      expect(within(field).getByRole('combobox')).toHaveTextContent('Keimung');
      expect(within(field).getByRole('combobox')).not.toHaveTextContent('Germination');
    });

    it('falls back to LifecycleConfig growth phases when the species has no PhaseSequence (#626)', async () => {
      const payloads: Array<{ current_phase_key: string | null }> = [];
      server.use(
        http.get('/api/v1/species/:key/phase-sequence', () => HttpResponse.json(null)),
        http.post('/api/v1/t/:tenant/plant-instances', async ({ request }) => {
          const body = (await request.json()) as { current_phase_key: string | null };
          payloads.push({ current_phase_key: body.current_phase_key });
          return HttpResponse.json({ key: 'plant-new', ...body }, { status: 201 });
        }),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);
      await waitForPhaseOptions();
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(payloads).toHaveLength(1));
      // No sequence → default comes from the first LifecycleConfig growth phase
      // (gp-veg, sequence_order 1) — unchanged behaviour for LifecycleConfig-only
      // species.
      expect(payloads[0].current_phase_key).toBe('gp-veg');
    });

    it('shows a failed phase read with a retry, and the retry offers the phases (#3037)', async () => {
      let failed = false;
      server.use(
        http.get('/api/v1/species/:key/phase-sequence', () => {
          if (failed) return HttpResponse.json(phaseSequenceWithEntries());
          failed = true;
          return HttpResponse.json(
            { error_id: 'e', error_code: 'X', message: 'boom', details: [] },
            { status: 500 },
          );
        }),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);

      await user.click(await screen.findByTestId('plant-create-phases-load-error-retry'));
      await waitForPhaseOptions();
      expect(screen.queryByTestId('plant-create-phases-load-error')).toBeNull();
      expect(
        within(screen.getByTestId('form-field-current_phase_key')).getByRole('combobox'),
      ).toHaveTextContent('Keimung');
    });

    it('treats a species without a lifecycle (404) as having no phases, not as a failure (#3037)', async () => {
      let lifecycleCalls = 0;
      server.use(
        http.get('/api/v1/species/:key/phase-sequence', () => HttpResponse.json(null)),
        http.get('/api/v1/species/:key/lifecycle', () => {
          lifecycleCalls += 1;
          return HttpResponse.json(
            { error_id: 'e', error_code: 'ENTITY_NOT_FOUND', message: 'nope', details: [] },
            { status: 404 },
          );
        }),
      );
      const user = userEvent.setup();
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await selectTomato(user);

      await waitFor(() => expect(lifecycleCalls).toBeGreaterThan(0));
      expect(screen.queryByTestId('plant-create-phases-load-error')).toBeNull();
    });
  });

  // ── Identification photo carry-over (issue #447) ─────────────────────
  describe('identification photo carry-over', () => {
    function makePhoto(): File {
      return new File([new Uint8Array([1, 2, 3])], 'capture.jpg', { type: 'image/jpeg' });
    }

    it('hides the photo section when no identification photo is provided', async () => {
      renderWithProviders(
        <PlantInstanceCreateDialog open onClose={() => {}} onCreated={() => {}} />,
      );
      await screen.findByTestId('plant-instance-create-dialog');
      expect(screen.queryByTestId('identification-photo-section')).toBeNull();
    });

    it('shows the gallery toggle (default on) and hides the reference toggle without DINOv2', async () => {
      renderWithProviders(
        <PlantInstanceCreateDialog
          open
          onClose={() => {}}
          onCreated={() => {}}
          initialSpeciesKey="sp-1"
          identificationPhoto={makePhoto()}
        />,
      );
      expect(await screen.findByTestId('identification-photo-section')).toBeTruthy();
      const galleryToggle = within(screen.getByTestId('toggle-save-gallery-photo')).getByRole(
        'switch',
      );
      expect(galleryToggle).toBeChecked();
      // Reference toggle only exists in DINOv2 mode.
      expect(screen.queryByTestId('toggle-use-as-reference')).toBeNull();
    });

    it('shows the reference toggle (default off) when DINOv2 mode is available', async () => {
      renderWithProviders(
        <PlantInstanceCreateDialog
          open
          onClose={() => {}}
          onCreated={() => {}}
          initialSpeciesKey="sp-1"
          identificationPhoto={makePhoto()}
          allowReferenceContribution
        />,
      );
      const referenceToggle = within(
        await screen.findByTestId('toggle-use-as-reference'),
      ).getByRole('switch');
      expect(referenceToggle).not.toBeChecked();
    });

    it('uploads the photo to the new plant gallery when the toggle stays on', async () => {
      const uploadUrls: string[] = [];
      server.use(
        http.post('/api/v1/t/:tenant/plant-instances/:key/photos', ({ params }) => {
          uploadUrls.push(String(params.key));
          return HttpResponse.json(
            { attachment_id: 'att-1', uri: '/x', thumbnail_uris: null, is_cover: true, mime_type: 'image/jpeg', byte_size: 3, caption: null, taken_on: null, quality_assessment: null, created_at: null },
            { status: 201 },
          );
        }),
      );
      const user = userEvent.setup();
      const onCreated = vi.fn();
      renderWithProviders(
        <PlantInstanceCreateDialog
          open
          onClose={() => {}}
          onCreated={onCreated}
          initialSpeciesKey="sp-1"
          identificationPhoto={makePhoto()}
        />,
      );

      await screen.findByTestId('identification-photo-section');
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
      expect(uploadUrls).toEqual(['plant-new']);
    });

    it('skips the gallery upload when the toggle is turned off', async () => {
      let uploadCalled = false;
      server.use(
        http.post('/api/v1/t/:tenant/plant-instances/:key/photos', () => {
          uploadCalled = true;
          return HttpResponse.json({}, { status: 201 });
        }),
      );
      const user = userEvent.setup();
      const onCreated = vi.fn();
      renderWithProviders(
        <PlantInstanceCreateDialog
          open
          onClose={() => {}}
          onCreated={onCreated}
          initialSpeciesKey="sp-1"
          identificationPhoto={makePhoto()}
        />,
      );

      await screen.findByTestId('identification-photo-section');
      await user.click(within(screen.getByTestId('toggle-save-gallery-photo')).getByRole('switch'));
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
      expect(uploadCalled).toBe(false);
    });

    it('contributes the photo as a reference only when the DINOv2 toggle is enabled', async () => {
      server.use(
        http.post('/api/v1/t/:tenant/plant-instances/:key/photos', () =>
          HttpResponse.json({}, { status: 201 }),
        ),
        http.post('/api/v1/privacy/consents', () =>
          HttpResponse.json({ ...REFERENCE_CONSENT, granted: true }, { status: 201 }),
        ),
      );
      const user = userEvent.setup();
      const onCreated = vi.fn();
      const photo = makePhoto();
      renderWithProviders(
        <PlantInstanceCreateDialog
          open
          onClose={() => {}}
          onCreated={onCreated}
          initialSpeciesKey="sp-1"
          identificationPhoto={photo}
          allowReferenceContribution
        />,
      );

      await screen.findByTestId('identification-photo-section');
      await user.click(within(screen.getByTestId('toggle-use-as-reference')).getByRole('switch'));
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
      expect(contributeReferenceMock).toHaveBeenCalledWith('sp-1', 'Solanum lycopersicum', photo);
    });

    it('does not contribute a reference when the DINOv2 toggle stays off', async () => {
      server.use(
        http.post('/api/v1/t/:tenant/plant-instances/:key/photos', () =>
          HttpResponse.json({}, { status: 201 }),
        ),
      );
      const user = userEvent.setup();
      const onCreated = vi.fn();
      renderWithProviders(
        <PlantInstanceCreateDialog
          open
          onClose={() => {}}
          onCreated={onCreated}
          initialSpeciesKey="sp-1"
          identificationPhoto={makePhoto()}
          allowReferenceContribution
        />,
      );

      await screen.findByTestId('identification-photo-section');
      await user.click(screen.getByTestId('form-submit-button'));

      await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
      expect(contributeReferenceMock).not.toHaveBeenCalled();
    });

    // The switch IS the `reference_contribution` consent (#2174, operator
    // decision 2026-10-09): hidden in the Light mode, granted before contributing.
    describe('reference consent', () => {
      function renderWithReference(onCreated = vi.fn()) {
        renderWithProviders(
          <PlantInstanceCreateDialog
            open
            onClose={() => {}}
            onCreated={onCreated}
            initialSpeciesKey="sp-1"
            identificationPhoto={makePhoto()}
            allowReferenceContribution
          />,
        );
        return onCreated;
      }

      function photoUploadOk() {
        return http.post('/api/v1/t/:tenant/plant-instances/:key/photos', () =>
          HttpResponse.json({}, { status: 201 }),
        );
      }

      it('hides the reference toggle in the Light mode even with DINOv2 active', async () => {
        modeMock.isLightMode = true;
        modeMock.isFullMode = false;
        renderWithReference();

        expect(await screen.findByTestId('identification-photo-section')).toBeTruthy();
        expect(screen.getByTestId('toggle-save-gallery-photo')).toBeTruthy();
        expect(screen.queryByTestId('toggle-use-as-reference')).toBeNull();
      });

      it('explains what is shared once the toggle is switched on', async () => {
        const user = userEvent.setup();
        renderWithReference();

        await screen.findByTestId('identification-photo-section');
        expect(screen.queryByTestId('reference-consent-notice')).toBeNull();
        await user.click(within(screen.getByTestId('toggle-use-as-reference')).getByRole('switch'));

        const notice = screen.getByTestId('reference-consent-notice');
        // Polite, and announced together with the switch it explains.
        expect(notice).toHaveAttribute('role', 'status');
        expect(
          within(screen.getByTestId('toggle-use-as-reference')).getByRole('switch'),
        ).toHaveAttribute('aria-describedby', notice.id);
        expect(notice).toHaveTextContent(/gemeinsamen Erkennungsindex/);
        expect(notice).toHaveTextContent(/Administration/);
        expect(within(notice).getByRole('link')).toHaveAttribute('href', '/privacy');
      });

      it('grants reference_contribution before the photo is contributed', async () => {
        const order: string[] = [];
        const grantedPurposes: unknown[] = [];
        server.use(
          photoUploadOk(),
          http.post('/api/v1/privacy/consents', async ({ request }) => {
            const body = (await request.json()) as { purpose: string };
            grantedPurposes.push(body.purpose);
            order.push('grant');
            return HttpResponse.json({ ...REFERENCE_CONSENT, granted: true }, { status: 201 });
          }),
          http.post('/api/v1/t/:tenant/plant-instances', async ({ request }) => {
            order.push('create');
            const body = (await request.json()) as Record<string, unknown>;
            return HttpResponse.json({ key: 'plant-new', ...body }, { status: 201 });
          }),
        );
        contributeReferenceMock.mockImplementationOnce(async () => {
          order.push('contribute');
          return { indexed: true, species_key: 'sp-1', dim: 768 };
        });
        const user = userEvent.setup();
        const onCreated = renderWithReference();

        await screen.findByTestId('identification-photo-section');
        await user.click(within(screen.getByTestId('toggle-use-as-reference')).getByRole('switch'));
        await user.click(screen.getByTestId('form-submit-button'));

        await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
        expect(grantedPurposes).toEqual(['reference_contribution']);
        expect(order).toEqual(['grant', 'create', 'contribute']);
      });

      it('stops the save with a visible error when the grant fails', async () => {
        const scrolled: Element[] = [];
        // jsdom has no layout, hence no scrollIntoView to spy on.
        Element.prototype.scrollIntoView ??= () => {};
        const scrollSpy = vi
          .spyOn(Element.prototype, 'scrollIntoView')
          .mockImplementation(function (this: Element) {
            scrolled.push(this);
          });
        let created = false;
        server.use(
          photoUploadOk(),
          http.post('/api/v1/privacy/consents', () =>
            HttpResponse.json(
              {
                error_id: 'e',
                error_code: 'INTERNAL',
                message: 'boom',
                details: [],
                timestamp: '',
                path: '',
                method: '',
              },
              { status: 500 },
            ),
          ),
          http.post('/api/v1/t/:tenant/plant-instances', () => {
            created = true;
            return HttpResponse.json({ key: 'plant-new' }, { status: 201 });
          }),
        );
        const user = userEvent.setup();
        const onCreated = renderWithReference();

        await screen.findByTestId('identification-photo-section');
        await user.click(within(screen.getByTestId('toggle-use-as-reference')).getByRole('switch'));
        await user.click(screen.getByTestId('form-submit-button'));

        expect(await screen.findByTestId('reference-consent-error')).toHaveTextContent(
          /Einwilligung zur Nutzung als Referenzbild konnte nicht gespeichert werden/,
        );
        expect(onCreated).not.toHaveBeenCalled();
        expect(created).toBe(false);
        expect(contributeReferenceMock).not.toHaveBeenCalled();
        // Brought into view: on a narrow screen the switch is far above the button.
        await waitFor(() =>
          expect(scrolled).toContain(screen.getByTestId('reference-consent-error')),
        );
        scrollSpy.mockRestore();
      });

      it('skips the grant when the consent is already granted', async () => {
        let grantCalls = 0;
        server.use(
          photoUploadOk(),
          http.get('/api/v1/privacy/consents', () =>
            HttpResponse.json([{ ...REFERENCE_CONSENT, granted: true }]),
          ),
          http.post('/api/v1/privacy/consents', () => {
            grantCalls += 1;
            return HttpResponse.json({ ...REFERENCE_CONSENT, granted: true }, { status: 201 });
          }),
        );
        const user = userEvent.setup();
        const onCreated = renderWithReference();

        await screen.findByTestId('identification-photo-section');
        await user.click(within(screen.getByTestId('toggle-use-as-reference')).getByRole('switch'));
        await user.click(screen.getByTestId('form-submit-button'));

        await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
        expect(grantCalls).toBe(0);
        expect(contributeReferenceMock).toHaveBeenCalledOnce();
      });

      it('neither reads nor grants a consent when the toggle stays off', async () => {
        let consentRequests = 0;
        server.use(
          photoUploadOk(),
          http.all('/api/v1/privacy/consents', () => {
            consentRequests += 1;
            return HttpResponse.json([]);
          }),
        );
        const user = userEvent.setup();
        const onCreated = renderWithReference();

        await screen.findByTestId('identification-photo-section');
        await user.click(screen.getByTestId('form-submit-button'));

        await waitFor(() => expect(onCreated).toHaveBeenCalledWith('plant-new'));
        expect(consentRequests).toBe(0);
      });
    });
  });
});
