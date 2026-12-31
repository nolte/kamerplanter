import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import CatalogueDuplicatesCard from '@/components/admin/CatalogueDuplicatesCard';
import i18n, { SUPPORTED_LOCALES } from '@/i18n';
import type { CatalogueDuplicateGroup } from '@/api/types';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import de from '@/i18n/locales/de/enums.json';
import en from '@/i18n/locales/en/enums.json';

/** F-55 acceptance-4 and -6: the platform admin sees duplicated shared catalogue entries and resolves them. */

const URL = '/api/v1/admin/catalogue-duplicates';

const part = (code: string, display_name = '', display_name_de = '') => ({ code, display_name, display_name_de });

const CULTIVAR: CatalogueDuplicateGroup = {
  catalogue: 'cultivars',
  label: 'Solanum lycopersicum / Roma',
  label_parts: [part('Solanum lycopersicum'), part('Roma')],
  resolved_by: 'rename',
  rows: [
    { key: 'a', name: 'Roma', created_at: '2026-01-02T10:00:00Z', dependents: null, differences: { breeder: 'Heinz', traits: ['early'] } },
    { key: 'b', name: 'roma', created_at: null, dependents: null, differences: { breeder: null, traits: [] } },
  ],
};
const LIFECYCLE: CatalogueDuplicateGroup = {
  catalogue: 'lifecycle_configs',
  label: 'Ocimum basilicum',
  label_parts: [part('Ocimum basilicum')],
  resolved_by: 'remove',
  rows: [
    { key: 'l1', name: null, created_at: null, dependents: 5, differences: {} },
    { key: 'l2', name: null, created_at: null, dependents: 1, differences: {} },
  ],
};

/** As the backend sends a default phase (`species.yaml`) and an entry of a shipped sequence. */
const PHASE: CatalogueDuplicateGroup = {
  catalogue: 'growth_phases',
  label: 'Ocimum basilicum / flowering',
  label_parts: [part('Ocimum basilicum'), part('flowering', 'Flowering')],
  resolved_by: 'remove',
  rows: [
    { key: 'p1', name: null, created_at: null, dependents: null, differences: {} },
    { key: 'p2', name: null, created_at: null, dependents: null, differences: {} },
  ],
};
const ENTRY: CatalogueDuplicateGroup = {
  ...PHASE,
  catalogue: 'phase_sequence_entries',
  label: 'indoor_default / vegetative',
  label_parts: [
    part('indoor_default', 'Indoor Standard', 'Indoor-Standard'),
    part('vegetative', 'Vegetative', 'Vegetative Phase'),
  ],
  rows: PHASE.rows.map((row) => ({ ...row, key: `e_${row.key}` })),
};

let groups: CatalogueDuplicateGroup[];

function refusal(errorCode: string, detail: Record<string, unknown>) {
  return HttpResponse.json(
    {
      error_id: 'err_1',
      error_code: errorCode,
      message: 'refused',
      details: [{ reason: 'refused', ...detail }],
      timestamp: '2026-01-01T00:00:00Z',
      path: '/',
      method: 'PATCH',
    },
    { status: 409 },
  );
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
  groups = [CULTIVAR, LIFECYCLE];
  server.use(http.get(URL, () => HttpResponse.json(groups)));
});

afterEach(async () => {
  vi.unstubAllGlobals();
  await i18n.changeLanguage('en');
});

describe('CatalogueDuplicatesCard — F-55', () => {
  it('lists each duplicate with its catalogue, name and differing details', async () => {
    renderWithProviders(<CatalogueDuplicatesCard />);

    const group = await screen.findByTestId('catalogue-duplicate-cultivars');
    expect(within(group).getByText('Sorten')).toBeInTheDocument();
    expect(within(group).getByRole('heading', { name: 'Solanum lycopersicum / Roma' })).toBeInTheDocument();
    const first = within(group).getByTestId('catalogue-duplicate-row-a');
    expect(first).toHaveTextContent('Züchter');
    expect(first).toHaveTextContent('Heinz');
    expect(within(group).getByTestId('catalogue-duplicate-row-b')).toHaveTextContent('keine Angabe');
    expect(screen.getByTestId('catalogue-duplicate-row-l1')).toHaveTextContent('5 Wachstumsphasen gehören dazu');
    expect(screen.getByTestId('catalogue-duplicate-row-l1')).toHaveTextContent('Keine abweichenden Angaben.');
  });

  it('says so when there is nothing to resolve', async () => {
    groups = [];
    renderWithProviders(<CatalogueDuplicatesCard />);

    expect(await screen.findByTestId('catalogue-duplicates-empty')).toHaveTextContent(
      'Kein gemeinsamer Katalogeintrag trägt einen Namen doppelt.',
    );
  });

  it('offers a retry when the list does not load', async () => {
    server.use(http.get(URL, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-duplicates-error-retry'));

    expect(await screen.findByTestId('catalogue-duplicate-cultivars')).toBeInTheDocument();
    expect(screen.queryByTestId('catalogue-duplicates-error')).not.toBeInTheDocument();
  });

  it('renames an entry, which then leaves the list', async () => {
    const sent: unknown[] = [];
    server.use(
      http.patch(`${URL}/cultivars/b`, async ({ request }) => {
        sent.push(await request.json());
        groups = [LIFECYCLE];
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    const input = within(await screen.findByTestId('catalogue-rename-dialog')).getByRole('textbox');
    await userEvent.clear(input);
    await userEvent.type(input, 'Roma alt');
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Umbenennen' }));

    await waitFor(() => expect(screen.queryByTestId('catalogue-duplicate-cultivars')).not.toBeInTheDocument());
    expect(sent).toEqual([{ name: 'Roma alt' }]);
  });

  it('marks the name field when the name is taken', async () => {
    server.use(
      http.patch(`${URL}/cultivars/b`, () => refusal('DUPLICATE_ENTRY', { field: 'name', code: 'DUPLICATE_ENTRY' })),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    await userEvent.type(within(await screen.findByRole('dialog')).getByRole('textbox'), ' VF');
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Umbenennen' }));

    expect(await screen.findByText('Diesen Namen trägt schon ein gemeinsamer Eintrag.')).toBeInTheDocument();
  });

  it('removes a duplicate only after a confirmation that names what goes with it', async () => {
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () => {
        groups = [CULTIVAR];
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    const confirm = await screen.findByTestId('confirm-dialog-confirm');
    expect(screen.getByRole('alertdialog')).toHaveTextContent('mit seinen Wachstumsphasen');
    expect(screen.getByTestId('catalogue-duplicate-lifecycle_configs')).toBeInTheDocument();
    await userEvent.click(confirm);

    await waitFor(() =>
      expect(screen.queryByTestId('catalogue-duplicate-lifecycle_configs')).not.toBeInTheDocument(),
    );
  });

  it('says how many entries of gardens hold a duplicate', async () => {
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () =>
        refusal('RESOURCE_IN_USE', { field: 'key', code: 'catalogue_entry_in_use', references: 3 }),
      ),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    await userEvent.click(await screen.findByTestId('confirm-dialog-confirm'));

    expect(
      await screen.findByText('Nicht entfernt: 3 Einträge in Gärten verweisen noch darauf.'),
    ).toBeInTheDocument();
    expect(screen.getByTestId('catalogue-duplicate-lifecycle_configs')).toBeInTheDocument();
  });

  it('asks for the entry itself: its number, its date, what goes with it and what stays', async () => {
    const third = { key: 'l3', name: null, created_at: null, dependents: 0, differences: {} };
    const phase = { ...LIFECYCLE.rows[0], dependents: null };
    groups = [
      { ...LIFECYCLE, rows: [LIFECYCLE.rows[0], { ...LIFECYCLE.rows[1], created_at: '2026-01-02T10:00:00Z' }, third] },
      { ...PHASE, rows: [{ ...phase, key: 'p1' }, { ...phase, key: 'p2' }] },
    ];
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    const confirm = await screen.findByRole('alertdialog');
    expect(confirm).toHaveTextContent(/Eintrag 2 – angelegt am 0?2\.0?1\.2026/);
    expect(confirm).toHaveTextContent('Die anderen 2 Einträge bleiben.');
    await userEvent.click(within(confirm).getByRole('button', { name: 'Abbrechen' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());

    await userEvent.click(screen.getByTestId('catalogue-remove-p1'));
    const phaseConfirm = await screen.findByRole('alertdialog');
    expect(phaseConfirm).toHaveTextContent('mit ihren Klima- und Nährstoffzielen, ihren Übergangsregeln');
    expect(phaseConfirm).toHaveTextContent('Der andere Eintrag bleibt.');
  });

  it.each([
    ['is gone', () => HttpResponse.json({ error_id: 'e', error_code: 'ENTITY_NOT_FOUND', message: 'x', details: [] }, { status: 404 })],
    ['is the only one left', () => refusal('RESOURCE_IN_USE', { field: 'key', code: 'catalogue_entry_not_duplicated' })],
  ])('reloads the list and says so when the entry %s', async (_case, answer) => {
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () => {
        groups = [CULTIVAR];
        return answer();
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    await userEvent.click(await screen.findByTestId('confirm-dialog-confirm'));

    expect(await screen.findByText('Inzwischen geklärt, die Liste wurde neu geladen.')).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByTestId('catalogue-duplicate-lifecycle_configs')).not.toBeInTheDocument(),
    );
  });

  it('reloads the list when the entry to rename is gone, and keeps the dialog when the name is taken', async () => {
    let status = 409;
    server.use(
      http.patch(`${URL}/cultivars/b`, () => {
        if (status === 409) return refusal('DUPLICATE_ENTRY', {
          field: 'name',
          code: 'DUPLICATE_ENTRY',
          existing: 'Solanum lycopersicum / Roma VF',
          existing_parts: [part('Solanum lycopersicum'), part('Roma VF')],
        });
        groups = [LIFECYCLE];
        return HttpResponse.json({ error_id: 'e', error_code: 'ENTITY_NOT_FOUND', message: 'x', details: [] }, { status });
      }),
    );
    let loads = 0;
    server.use(
      http.get(URL, () => {
        loads += 1;
        return HttpResponse.json(groups);
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    const dialog = await screen.findByRole('dialog');
    await userEvent.type(within(dialog).getByRole('textbox'), ' VF');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Umbenennen' }));
    expect(await screen.findByText('Im gemeinsamen Katalog gibt es schon „Solanum lycopersicum / Roma VF“.')).toBeInTheDocument();
    await waitFor(() => expect(loads).toBe(2));
    expect(screen.getByRole('dialog')).toBeInTheDocument();

    status = 404;
    await userEvent.click(within(dialog).getByRole('button', { name: 'Umbenennen' }));
    expect(await screen.findByText('Inzwischen geklärt, die Liste wurde neu geladen.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('does not send the name the entry already has', async () => {
    const sent = vi.fn();
    server.use(
      http.patch(`${URL}/cultivars/b`, () => {
        sent();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    const dialog = await screen.findByRole('dialog', { name: 'Eintrag 2 umbenennen' });
    const input = within(dialog).getByRole('textbox');
    await userEvent.clear(input);
    await userEvent.type(input, ' ROMA ');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Umbenennen' }));

    expect(await within(dialog).findByText(/Das ist derselbe Name/)).toBeInTheDocument();
    expect(sent).not.toHaveBeenCalled();
  });

  it('moves focus to the heading once the closing dialog has given it back', async () => {
    // A frame that comes before React has closed the dialog - 5 of 88 runs lost the focus to that.
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
      callback(0);
      return 0;
    });
    server.use(
      http.patch(`${URL}/cultivars/b`, () => {
        groups = [LIFECYCLE];
        return new HttpResponse(null, { status: 204 });
      }),
      http.delete(`${URL}/lifecycle_configs/l2`, () => {
        groups = [];
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);
    const heading = () => screen.getByRole('heading', { name: 'Doppelte Katalogeinträge' });

    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    const dialog = await screen.findByRole('dialog');
    await userEvent.type(within(dialog).getByRole('textbox'), ' alt');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Umbenennen' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await waitFor(() => expect(heading()).toHaveFocus());

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    await userEvent.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
    await waitFor(() => expect(heading()).toHaveFocus());
    await screen.findByTestId('catalogue-duplicates-empty');
    expect(heading()).toHaveFocus();
  });

  it('calls phases and sequences as the other pages do, and a name that can be changed by itself', async () => {
    const ripe = { ...CULTIVAR, label: 'Solanum lycopersicum / Mature', label_parts: [part('Solanum lycopersicum'), part('Mature')] };
    groups = [ripe, PHASE, ENTRY];
    renderWithProviders(<CatalogueDuplicatesCard />);

    expect(await screen.findByRole('heading', { name: 'Ocimum basilicum / Blüte' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Indoor-Standard / Vegetative Phase' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Solanum lycopersicum / Mature' })).toBeInTheDocument();
    expect(screen.getByTestId('catalogue-remove-p2')).toHaveAccessibleName(/Ocimum basilicum \/ Blüte/);
    await userEvent.click(screen.getByTestId('catalogue-remove-e_p1'));
    expect(await screen.findByRole('alertdialog')).toHaveTextContent(
      '„Indoor-Standard / Vegetative Phase“, Eintrag 1: Dieser Eintrag des Phasenablaufs',
    );
  });

  it('sends one removal, however often the button is pressed until the dialog is gone', async () => {
    const sent = vi.fn();
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () => {
        sent();
        groups = [CULTIVAR];
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    const confirm = await screen.findByTestId('confirm-dialog-confirm');
    await userEvent.click(confirm);
    await screen.findByText('Eintrag entfernt');
    fireEvent.click(confirm);

    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
    expect(sent).toHaveBeenCalledTimes(1);
  });

  it('can be used when it is opened again while it fades out', async () => {
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () => HttpResponse.json({ error_code: 'X' }, { status: 409 })),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);

    const opener = await screen.findByTestId('catalogue-remove-l2');
    await userEvent.click(opener);
    const confirm = await screen.findByTestId('confirm-dialog-confirm');
    fireEvent.click(confirm);
    // The refusal closes the dialog; the button behind it is pressed again before the fade-out has ended.
    await waitFor(() => expect(document.querySelector('.MuiDialog-container')).toHaveStyle({ opacity: '0' }));
    fireEvent.click(screen.getByTestId('catalogue-remove-l2'));

    await waitFor(() => expect(screen.getByTestId('confirm-dialog-confirm')).toBeEnabled());
    expect(screen.getByTestId('confirm-dialog-cancel')).toBeEnabled();
  });

  it.each([
    ['the entry has left the list', () => HttpResponse.json([CULTIVAR]), 'catalogue-rename-b'],
    ['the list does not load any more', () => HttpResponse.json({}, { status: 500 }), 'catalogue-duplicates-error'],
  ])('moves focus to the heading when after "gardens refer to it" %s', async (_case, answer, shown) => {
    let release: () => void = () => undefined;
    server.use(
      http.delete(`${URL}/lifecycle_configs/l2`, () => {
        server.use(
          http.get(URL, async () => {
            await new Promise<void>((resolve) => {
              release = resolve;
            });
            return answer();
          }),
        );
        return refusal('RESOURCE_IN_USE', { field: 'key', code: 'catalogue_entry_in_use', references: 3 });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);
    await userEvent.click(await screen.findByTestId('catalogue-remove-l2'));
    await userEvent.click(await screen.findByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
    expect(screen.getByTestId('catalogue-remove-l2')).toHaveFocus();

    release();

    await waitFor(() => expect(screen.queryByTestId('catalogue-remove-l2')).not.toBeInTheDocument());
    expect(screen.getByTestId(shown)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Doppelte Katalogeinträge' })).toHaveFocus());
  });

  it('moves focus to the heading when the entry left the list while the name was refused', async () => {
    server.use(
      http.patch(`${URL}/cultivars/b`, () => {
        groups = [LIFECYCLE];
        return refusal('DUPLICATE_ENTRY', { field: 'name', code: 'DUPLICATE_ENTRY' });
      }),
    );
    renderWithProviders(<CatalogueDuplicatesCard />);
    await userEvent.click(await screen.findByTestId('catalogue-rename-b'));
    const dialog = await screen.findByRole('dialog');
    const input = within(dialog).getByRole('textbox');
    await userEvent.type(input, 'x');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Umbenennen' }));
    await waitFor(() => expect(screen.queryByTestId('catalogue-rename-b')).not.toBeInTheDocument());
    await userEvent.type(input, '{Backspace}');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abbrechen' }));

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Doppelte Katalogeinträge' })).toHaveFocus());
  });

  it('does not call the list empty while it loads again after an error', async () => {
    let answer: () => void = () => undefined;
    server.use(http.get(URL, () => HttpResponse.json({}, { status: 500 }), { once: true }));
    renderWithProviders(<CatalogueDuplicatesCard />);
    const retry = await screen.findByTestId('catalogue-duplicates-error-retry');
    server.use(
      http.get(URL, async () => {
        await new Promise<void>((resolve) => {
          answer = resolve;
        });
        return HttpResponse.json([]);
      }),
    );

    await userEvent.click(retry);

    expect(await screen.findByTestId('loading-skeleton')).toBeInTheDocument();
    expect(screen.queryByTestId('catalogue-duplicates-empty')).not.toBeInTheDocument();
    answer();
    expect(await screen.findByTestId('catalogue-duplicates-empty')).toBeInTheDocument();
  });

  it('puts values into words: no field name, no enum value, no JSON', async () => {
    const differences = {
      seed_type: 'open_pollinated',
      composition: { kokosfaser_fein: 0.7, eigene_erde: 0.3 },
      watering_guide_override: { interval_days: 3, watering_method: 'top_water', practical_tip: null, seasonal_adjustments: [{ months: [1, 2], interval_days: 9 }] },
      phase_watering_overrides: { flowering: 2 },
      watering_schedule: { schedule_mode: 'weekdays', weekday_schedule: [0, 2] },
      mix_components: [{ substrate_key: '4711', fraction: 0.5 }],
      breeding_year: 1998,
      some_old_field: 'x',
    };
    groups = [{ ...CULTIVAR, rows: [{ ...CULTIVAR.rows[0], differences }, CULTIVAR.rows[1]] }];
    renderWithProviders(<CatalogueDuplicatesCard />);

    const row = await screen.findByTestId('catalogue-duplicate-row-a');
    for (const text of [
      'Samenfest',
      'Feine Kokosfaser: 0,7, Eigene Erde: 0,3',
      'Intervall (Tage): 3, Gießmethode: Von oben gießen, Anpassungen nach Jahreszeit: Monate: Januar, Februar, Intervall (Tage): 9',
      'Blüte: 2',
      'Rhythmus: Feste Wochentage, Wochentage: Montag, Mittwoch',
      'Anteil: 0,5',
      '1998',
      'Weitere Angabe',
    ]) {
      expect(row).toHaveTextContent(text);
    }
    expect(row.textContent).not.toMatch(/[{}_]|4711/);
  });

  it('names every catalogue in both languages', () => {
    expect(SUPPORTED_LOCALES).toEqual(['de', 'en']);
    expect(Object.keys(en.enums.sharedCatalogue)).toEqual(Object.keys(de.enums.sharedCatalogue));
    expect(Object.keys(de.enums.sharedCatalogue)).toHaveLength(9);
  });
});
