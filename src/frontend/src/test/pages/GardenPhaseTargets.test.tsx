import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { setActiveTenantSlug } from '@/api/client';
import type { GardenPhaseTargets } from '@/api/types';
import PlantPhaseTargets from '@/pages/pflanzen/PlantPhaseTargets';
import OrphanedTargetsSection from '@/pages/pflanzen/phaseTargets/OrphanedTargetsSection';
import { expectNoA11yViolations } from '../a11y/expectNoA11yViolations';
import { gardenPhaseTargets } from '../gardenPhaseTargets';
import { createStoreWithExpertise, createTestStore, renderWithProviders, tenantState } from '../helpers';
import { server } from '../mocks/server';
import { restoreViewport, stubViewport } from '../viewport';
import { WAIT_BUDGET } from '../waitBudget';

/** F-59 (#3460): a garden sees and changes its own climate and light targets on the plant page. */

const CATALOGUE = {
  light_ppfd_target: 450,
  photoperiod_hours: 17,
  temperature_day_c: 24,
  temperature_night_c: 19,
  humidity_day_percent: 61,
  humidity_night_percent: 66,
  vpd_target_kpa: 1.1,
};
const PATCH_URL = '*/t/test-tenant/species/:species/phase-targets/phase';
const LONG = { timeout: WAIT_BUDGET };

let changes: unknown[];

const TARGETS_URL = '*/plant-instances/:key/phases/current/targets';

const plantTargets = (climate: GardenPhaseTargets, profile: object | null = null) => ({
  phase: climate.phase_name,
  phase_key: 'entry-1',
  growth_phase_key: null,
  requirement_profile: profile,
  climate,
  nutrient_profile: null,
});

/** The plant's targets before and after a change; the answer to the change is the later one. */
function serve(climate: GardenPhaseTargets, changed: GardenPhaseTargets = climate) {
  server.use(
    http.get(TARGETS_URL, () => HttpResponse.json(plantTargets(changes.length > 0 ? changed : climate))),
    http.patch(PATCH_URL, async ({ request, params }) => {
      changes.push({
        species: params.species,
        phase: new URL(request.url).searchParams.get('phase_name'),
        body: await request.json(),
      });
      return HttpResponse.json(changed);
    }),
  );
}

type Store = ReturnType<typeof createTestStore>;

async function show(store: Store = createStoreWithExpertise('expert')) {
  const user = userEvent.setup();
  renderWithProviders(
    <PlantPhaseTargets plantKey="plant-1" phaseKey="entry-1" speciesKey="sp-1" speciesName="Tomate (Solanum lycopersicum)" />,
    { store },
  );
  await screen.findByTestId('garden-targets-card', {}, LONG);
  return user;
}

async function openDialog(store?: Store) {
  const user = await show(store);
  await user.click(screen.getByTestId('edit-garden-targets-button'));
  const dialog = await screen.findByTestId('garden-targets-dialog', {}, LONG);
  return { user, dialog };
}

const input = (name: string) => within(screen.getByTestId(`form-field-${name}`)).getByRole('spinbutton');
const row = (name: string) => screen.getByTestId(`garden-target-${name}`);
const save = () => screen.getByRole('button', { name: i18n.t('common.save') });

beforeEach(async () => {
  changes = [];
  await i18n.changeLanguage('de');
  setActiveTenantSlug('test-tenant');
});

afterEach(() => {
  cleanup();
  restoreViewport();
});

describe('Own phase targets on the plant page', () => {
  it('shows an own value with the catalogue value beside it, and where the others come from', async () => {
    serve(gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16 }));
    await show();

    expect(row('photoperiod_hours')).toHaveTextContent('Eigener Wert');
    expect(row('photoperiod_hours')).toHaveTextContent('16 h');
    expect(row('photoperiod_hours')).toHaveTextContent('Katalog: 17 h');
    expect(row('temperature_day_c')).toHaveTextContent('24 °C');
    expect(row('temperature_day_c')).toHaveTextContent('aus dem Katalog');
    expect(row('co2_ppm')).toHaveTextContent('Kein Katalogwert');
  });

  it('sends only the changed target for the species and phase, and shows the answer', async () => {
    serve(gardenPhaseTargets(CATALOGUE), gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16 }));
    const { user } = await openDialog();

    await user.type(input('photoperiod_hours'), '16');
    await user.click(save());

    await waitFor(() => expect(row('photoperiod_hours')).toHaveTextContent('Eigener Wert'), LONG);
    expect(changes).toEqual([{ species: 'sp-1', phase: 'vegetative', body: { photoperiod_hours: 16 } }]);
    await waitFor(() => expect(screen.queryByTestId('garden-targets-dialog')).toBeNull(), LONG);
  });

  it('says before saving which plants the change reaches', async () => {
    serve(gardenPhaseTargets(CATALOGUE));
    const { dialog } = await openDialog();

    expect(screen.getByRole('dialog', { name: 'Eigene Ziele: Vegetativ' })).toBeInTheDocument();
    const scope = within(dialog).getByTestId('garden-targets-scope');
    expect(scope).toHaveTextContent('Tomate (Solanum lycopersicum)');
    expect(scope).toHaveTextContent('Vegetativ');
    expect(scope).toHaveTextContent('in deinem Garten für alle Pflanzen');
    expect(screen.getByTestId('form-field-photoperiod_hours')).toHaveTextContent('Möglich: 0 bis 24 h.');
    expect(screen.getByTestId('form-field-photoperiod_hours')).toHaveTextContent('17 h');
  });

  it('resets one target to the catalogue value of today and keeps the focus in the field', async () => {
    serve(
      gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16, temperature_day_c: 25 }),
      gardenPhaseTargets({ ...CATALOGUE, photoperiod_hours: 18 }, { temperature_day_c: 25 }),
    );
    const { user } = await openDialog();

    await user.click(screen.getByRole('button', { name: 'Lichtstunden pro Tag auf den Katalogwert zurücksetzen' }));
    expect(input('photoperiod_hours')).toHaveFocus();
    await user.click(save());

    await waitFor(() => expect(row('photoperiod_hours')).toHaveTextContent('18 h'), LONG);
    expect(row('photoperiod_hours')).not.toHaveTextContent('Eigener Wert');
    expect(changes).toMatchObject([{ body: { photoperiod_hours: null } }]);
  });

  it('resets all own targets at once', async () => {
    serve(
      gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16, temperature_day_c: 25, no_vpd_target: true }),
      gardenPhaseTargets(CATALOGUE),
    );
    const { user } = await openDialog();

    await user.click(screen.getByTestId('reset-all-garden-targets'));
    await user.click(save());

    await waitFor(() => expect(screen.queryByText('Eigener Wert')).toBeNull(), LONG);
    expect(changes).toMatchObject([
      { body: { photoperiod_hours: null, temperature_day_c: null, no_vpd_target: null } },
    ]);
  });

  it('keeps a contradicting VPD target and names the VPD of the climate and the humidity that fits', async () => {
    serve(
      gardenPhaseTargets(
        CATALOGUE,
        { vpd_target_kpa: 0.8 },
        {
          notes: [
            { code: 'vpd_mismatch', field: 'vpd_target_kpa', value: 0.8, reference_value: 1.16, matching_humidity_percent: 73 },
          ],
        },
      ),
    );
    await show();

    expect(row('vpd_target_kpa')).toHaveTextContent('0,8 kPa');
    const note = screen.getByTestId('garden-target-note-vpd_mismatch');
    expect(note).toHaveTextContent('1,16 kPa');
    expect(note).toHaveTextContent('73 %');
    expect(note).toHaveTextContent('Es gilt dein VPD-Ziel.');
  });

  it('names a computed VPD target as computed', async () => {
    const climate = gardenPhaseTargets(CATALOGUE, { humidity_day_percent: 75 });
    climate.targets.vpd_target_kpa = { value: 0.75, catalogue_value: 1.1, source: 'climate' };
    serve(climate);
    await show();

    expect(row('vpd_target_kpa')).toHaveTextContent('0,75 kPa');
    expect(row('vpd_target_kpa')).toHaveTextContent('aus deiner Temperatur und Luftfeuchtigkeit berechnet. Katalog: 1,1 kPa');
    expect(row('vpd_target_kpa')).not.toHaveTextContent('Eigener Wert');
  });

  it('stores a value far from the catalogue and shows the note', async () => {
    serve(
      gardenPhaseTargets(CATALOGUE),
      gardenPhaseTargets(
        CATALOGUE,
        { temperature_day_c: 32 },
        {
          notes: [
            { code: 'far_from_catalogue', field: 'temperature_day_c', value: 32, reference_value: 24, matching_humidity_percent: null },
          ],
        },
      ),
    );
    const { user } = await openDialog();

    await user.type(input('temperature_day_c'), '32');
    await user.click(save());

    const note = await screen.findByTestId('garden-target-note-far_from_catalogue', {}, LONG);
    expect(note).toHaveTextContent('Dein Wert 32 °C liegt weit weg vom Katalogwert 24 °C.');
  });

  it('names the origin of the catalogue value again after the reset of an own light duration', async () => {
    const own = gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16 });
    const reset = gardenPhaseTargets(CATALOGUE);
    serve(own, reset);
    server.use(
      http.get(TARGETS_URL, () =>
        HttpResponse.json(
          changes.length > 0
            ? plantTargets(reset, { photoperiod_hours: 17, photoperiod_source: 'generated' })
            : plantTargets(own, { photoperiod_hours: 16, photoperiod_source: 'sourced' }),
        ),
      ),
    );
    const { user } = await openDialog();

    await user.click(screen.getByTestId('reset-garden-target-photoperiod_hours'));
    await user.click(save());

    const source = await screen.findByTestId('profile-photoperiod-source', {}, LONG);
    await waitFor(() => expect(source).toHaveTextContent('aus der Phasenvorlage erzeugt'), LONG);
  });

  it('shows the plant what applies to it after a change, not the answer for the phase name', async () => {
    // Two phases of the species share the name: the answer to the change knows no catalogue value, the plant does.
    serve(gardenPhaseTargets(CATALOGUE), gardenPhaseTargets(null, { photoperiod_hours: 16 }));
    server.use(
      http.get(TARGETS_URL, () =>
        HttpResponse.json(plantTargets(gardenPhaseTargets(CATALOGUE, changes.length > 0 ? { photoperiod_hours: 16 } : {}))),
      ),
    );
    const { user } = await openDialog();

    await user.type(input('photoperiod_hours'), '16');
    await user.click(save());

    await waitFor(() => expect(row('photoperiod_hours')).toHaveTextContent('Eigener Wert'), LONG);
    await waitFor(() => expect(row('photoperiod_hours')).toHaveTextContent('Katalog: 17 h'), LONG);
  });

  it('keeps the saved value in sight when the targets cannot be read again', async () => {
    serve(gardenPhaseTargets(CATALOGUE), gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16 }));
    let reads = 0;
    server.use(
      http.get(TARGETS_URL, () => {
        reads += 1;
        return changes.length > 0
          ? HttpResponse.json({ error_code: 'INTERNAL_ERROR', message: 'x' }, { status: 500 })
          : HttpResponse.json(plantTargets(gardenPhaseTargets(CATALOGUE), { photoperiod_source: 'generated' }));
      }),
    );
    const { user } = await openDialog();

    await user.type(input('photoperiod_hours'), '16');
    await user.click(save());

    await waitFor(() => expect(reads).toBe(2), LONG);
    await waitFor(() => expect(row('photoperiod_hours')).toHaveTextContent('Eigener Wert'), LONG);
    expect(screen.queryByTestId('error-display')).toBeNull();
  });

  it('keeps what is typed into the reopened dialog when the targets are read again', async () => {
    serve(gardenPhaseTargets(CATALOGUE), gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16 }));
    let answer = () => {};
    let answered = false;
    const held = new Promise<void>((resolve) => {
      answer = resolve;
    });
    server.use(
      http.get(TARGETS_URL, async () => {
        if (changes.length === 0) return HttpResponse.json(plantTargets(gardenPhaseTargets(CATALOGUE)));
        await held;
        answered = true;
        // Another member changed the humidity meanwhile, so the arrival of the answer shows on the card.
        return HttpResponse.json(
          plantTargets(gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16, humidity_day_percent: 58 })),
        );
      }),
    );
    const { user } = await openDialog();
    await user.type(input('photoperiod_hours'), '16');
    await user.click(save());
    await waitFor(() => expect(screen.queryByTestId('garden-targets-dialog')).toBeNull(), LONG);

    await user.click(screen.getByTestId('edit-garden-targets-button'));
    await screen.findByTestId('garden-targets-dialog', {}, LONG);
    await user.type(input('co2_ppm'), '900');
    answer();
    await waitFor(() => expect(row('humidity_day_percent')).toHaveTextContent('58'), LONG);

    expect(answered).toBe(true);
    expect(input('co2_ppm')).toHaveValue(900);
    await user.click(save());
    await waitFor(() => expect(changes).toHaveLength(2), LONG);
    expect(changes[1]).toMatchObject({ body: { co2_ppm: 900 } });
  });

  it('states the two temperatures the server compared, not the ones on the page', async () => {
    serve(gardenPhaseTargets(CATALOGUE));
    server.use(
      http.patch(PATCH_URL, () =>
        HttpResponse.json(
          {
            error_id: 'err_1',
            error_code: 'VALIDATION_ERROR',
            message: 'x',
            details: [
              {
                field: 'temperature_night_c',
                reason: 'English reason',
                code: 'NIGHT_NOT_COOLER',
                value: 23,
                // Another member lowered the day meanwhile; the page still shows 24 °C.
                reference_value: 21.5,
              },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    const { user } = await openDialog();

    await user.type(input('temperature_night_c'), '23');
    await user.click(save());

    await waitFor(
      () => expect(screen.getByTestId('form-field-temperature_night_c')).toHaveTextContent('Nacht: 23 °C, Tag: 21,5 °C.'),
      LONG,
    );
  });

  it('explains a refused night at the field with both values and keeps the dialog open', async () => {
    serve(gardenPhaseTargets(CATALOGUE));
    server.use(
      http.patch(PATCH_URL, () =>
        HttpResponse.json(
          {
            error_id: 'err_1',
            error_code: 'VALIDATION_ERROR',
            message: 'x',
            details: [
              { field: 'temperature_night_c', reason: 'English reason', code: 'NIGHT_NOT_COOLER', value: 26, reference_value: 24 },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    const { user } = await openDialog();

    await user.type(input('temperature_night_c'), '26');
    await user.click(save());

    await waitFor(
      () =>
        expect(screen.getByTestId('form-field-temperature_night_c')).toHaveTextContent(
          'Die Nacht muss kühler sein als der Tag. Nacht: 26 °C, Tag: 24 °C (Katalogwert).',
        ),
      LONG,
    );
    expect(screen.queryByText('English reason')).toBeNull();
  });

  it('refuses an impossible value at the field without asking the server', async () => {
    serve(gardenPhaseTargets(CATALOGUE));
    const { user } = await openDialog();

    await user.type(input('photoperiod_hours'), '25');
    await user.click(save());

    await waitFor(() => expect(input('photoperiod_hours')).toBeInvalid(), LONG);
    expect(changes).toEqual([]);
  });

  it.each(['viewer', 'grower', 'lead'] as const)('lets a %s see values and origin; only grower and lead change', async (role) => {
    serve(gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16 }));
    await show(createTestStore(tenantState(role)));

    expect(row('photoperiod_hours')).toHaveTextContent('Eigener Wert');
    expect(row('photoperiod_hours')).toHaveTextContent('Katalog: 17 h');
    expect(screen.queryAllByTestId('edit-garden-targets-button')).toHaveLength(role === 'viewer' ? 0 : 1);
  });

  it.each(['beginner', 'intermediate', 'expert'] as const)('shows every target at level %s; the dialog holds back three', async (level) => {
    serve(gardenPhaseTargets(CATALOGUE));
    const { user } = await openDialog(createStoreWithExpertise(level));
    const expertFields = ['light_ppfd_target', 'vpd_target_kpa', 'co2_ppm'];

    for (const name of expertFields) {
      expect(row(name)).toBeInTheDocument();
      expect(screen.queryAllByTestId(`form-field-${name}`)).toHaveLength(level === 'expert' ? 1 : 0);
    }
    expect(input('temperature_day_c')).toBeInTheDocument();
    if (level === 'expert') return;
    await user.click(screen.getByTestId('show-all-fields-toggle'));
    for (const name of expertFields) expect(input(name)).toBeInTheDocument();
  });

  it('shows a beginner an expert target the garden already set', async () => {
    serve(gardenPhaseTargets(CATALOGUE, { co2_ppm: 900, no_vpd_target: true }));
    await openDialog(createStoreWithExpertise('beginner'));

    expect(input('co2_ppm')).toHaveValue(900);
    expect(screen.getByTestId('form-field-no_vpd_target')).toBeInTheDocument();
    expect(screen.queryByTestId('form-field-light_ppfd_target')).toBeNull();
  });

  it('says that the catalogue has no value and still takes an own one', async () => {
    serve(gardenPhaseTargets(null), gardenPhaseTargets(null, { temperature_day_c: 22 }));
    const { user } = await openDialog();
    expect(row('temperature_day_c')).toHaveTextContent('Kein Katalogwert');

    await user.type(input('temperature_day_c'), '22');
    await user.click(save());

    await waitFor(() => expect(row('temperature_day_c')).toHaveTextContent('22 °C'), LONG);
    expect(row('temperature_day_c')).toHaveTextContent('Kein Katalogwert');
  });

  it('tells "no VPD target" from "not set" and saves it', async () => {
    serve(gardenPhaseTargets(null), gardenPhaseTargets(null, { no_vpd_target: true }));
    const { user } = await openDialog();
    expect(row('vpd_target_kpa')).not.toHaveTextContent('Kein VPD-Ziel');

    await user.type(input('vpd_target_kpa'), '1');
    await user.click(screen.getByRole('switch', { name: 'Kein VPD-Ziel' }));
    expect(input('vpd_target_kpa')).toBeDisabled();
    await user.click(save());

    await waitFor(() => expect(row('vpd_target_kpa')).toHaveTextContent('Kein VPD-Ziel'), LONG);
    expect(row('vpd_target_kpa')).toHaveTextContent('Eigener Wert');
    expect(changes).toMatchObject([{ body: { no_vpd_target: true } }]);
    expect((changes[0] as { body: object }).body).not.toHaveProperty('vpd_target_kpa');
  });

  it('is accessible, card and dialog, and fills the screen at 599 px', async () => {
    stubViewport({ width: 599 });
    serve(gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 16 }));
    const { user, dialog } = await openDialog();

    expect(dialog.querySelector('.MuiDialog-paperFullScreen')).not.toBeNull();
    await expectNoA11yViolations(document.body, { minElements: 25 });

    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByTestId('garden-targets-dialog')).toBeNull(), LONG);
    expect(screen.getByTestId('edit-garden-targets-button')).toHaveFocus();
    await expectNoA11yViolations(document.body, { minElements: 25 });
  });
});

describe('Own targets of a phase that is gone', () => {
  const ORPHAN = gardenPhaseTargets(null, { photoperiod_hours: 16 }, { phase_name: 'old-phase', phase_exists: false });
  const LIVE = gardenPhaseTargets(CATALOGUE, { photoperiod_hours: 15 });

  function serveOwn(...phases: GardenPhaseTargets[]) {
    serve(ORPHAN, gardenPhaseTargets(null, {}, { phase_name: 'old-phase', phase_exists: false }));
    server.use(http.get('*/t/test-tenant/species/:species/phase-targets', () => HttpResponse.json({ phases })));
  }

  it('lists only them and removes them after a confirmation', async () => {
    serveOwn(LIVE, ORPHAN);
    const user = userEvent.setup();
    renderWithProviders(<OrphanedTargetsSection speciesKey="sp-1" />, { store: createTestStore(tenantState('grower')) });

    const orphan = await screen.findByTestId('orphaned-targets-row-old-phase', {}, LONG);
    expect(orphan).toHaveTextContent('Lichtstunden pro Tag: 16 h');
    expect(screen.queryByTestId('orphaned-targets-row-vegetative')).toBeNull();

    await user.click(screen.getByTestId('remove-orphaned-targets-old-phase'));
    expect(changes).toEqual([]);
    await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Werte entfernen' }));

    await waitFor(() => expect(screen.queryByTestId('orphaned-targets-row-old-phase')).toBeNull(), LONG);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Eigene Ziele ohne Phase' })).toHaveFocus(), LONG);
    expect(screen.getByTestId('orphaned-targets')).toHaveTextContent('Alle Werte ohne Phase sind entfernt.');
    expect(changes).toMatchObject([
      { species: 'sp-1', phase: 'old-phase', body: { photoperiod_hours: null, no_vpd_target: null } },
    ]);
  });

  it('shows nothing when every own target has its phase', async () => {
    let answered = false;
    serve(LIVE);
    server.use(
      http.get('*/t/test-tenant/species/:species/phase-targets', () => {
        answered = true;
        return HttpResponse.json({ phases: [LIVE] });
      }),
    );
    renderWithProviders(<OrphanedTargetsSection speciesKey="sp-1" />, { store: createTestStore(tenantState('grower')) });

    await waitFor(() => expect(answered).toBe(true), LONG);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByTestId('orphaned-targets')).toBeNull();
  });

  it('offers a viewer no removal', async () => {
    serveOwn(ORPHAN);
    renderWithProviders(<OrphanedTargetsSection speciesKey="sp-1" />, { store: createTestStore(tenantState('viewer')) });

    await screen.findByTestId('orphaned-targets-row-old-phase', {}, LONG);
    expect(screen.queryByTestId('remove-orphaned-targets-old-phase')).toBeNull();
  });
});
