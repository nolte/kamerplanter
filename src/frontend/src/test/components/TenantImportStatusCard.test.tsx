import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, cleanup, screen, within, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { ApiError } from '@/api/errors';
import type {
  ApiErrorResponse,
  CatalogueRefusal,
  CatalogueRefusalReason,
  TenantImport,
} from '@/api/types';
import TenantImportStatusCard, {
  TENANT_IMPORT_POLL_MS,
} from '@/components/admin/TenantImportStatusCard';
import { authState, createTestStore, renderWithProviders } from '@/test/helpers';
import { resizeViewport, restoreViewport, stubViewport } from '@/test/viewport';

/**
 * REQ-056 §8.4 / §15 "Fortschritt, Bericht" (#2138) — the card that follows one tenant import:
 * it polls while the import runs, then shows the report (counts per collection) and the new
 * garden, or explains the failure by its code. The signature state is visible throughout.
 */

vi.mock('@/api/endpoints/adminTenantImports', () => ({
  getTenantImport: vi.fn(),
  requestTenantImport: vi.fn(),
  generateImportCarePlans: vi.fn(),
}));

const api = await import('@/api/endpoints/adminTenantImports');
const getImport = api.getTenantImport as ReturnType<typeof vi.fn>;
const generate = api.generateImportCarePlans as ReturnType<typeof vi.fn>;

/** A refused pre-check naming these entries. */
function refused(
  refusals: CatalogueRefusal[],
  overrides: Partial<TenantImport> = {},
): TenantImport {
  return record({
    status: 'failed',
    failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
    failure_entries: refusals.map(({ catalogue, name }) => `${catalogue}/${name}`),
    failure_entries_total: refusals.length,
    catalogue_refusals: refusals,
    ...overrides,
  });
}

function entryLines(): (string | null)[] {
  return within(screen.getByTestId('tenant-import-missing-entries'))
    .getAllByRole('listitem')
    .map((entry) => entry.textContent);
}

function record(overrides: Partial<TenantImport> = {}): TenantImport {
  return {
    key: 'imp-1',
    status: 'pending',
    source_format: 'kamerplanter-tenant-export/2',
    target_tenant_key: null,
    plan_key: null,
    verified: true,
    step_up_target: 'archive:0123456789abcdef0123456789abcdef',
    source_name: null,
    source_slug: null,
    member_count: 0,
    members_visible: false,
    confirmed_until: null,
    members: [],
    requested_by_user_key: 'admin-1',
    started_by_user_key: null,
    started_at: null,
    phase: null,
    report: {},
    failure_reason: null,
    failure_entries: [],
    missing_catalog_entries: [],
    requested_at: '2026-10-12T08:00:00Z',
    completed_at: null,
    ...overrides,
  };
}

function apiError(status: number): ApiError {
  return new ApiError(
    {
      error_id: 'e',
      error_code: 'NOT_FOUND',
      message: 'x',
      details: [],
      timestamp: '',
      path: '/',
      method: 'GET',
    } as ApiErrorResponse,
    status,
  );
}

function renderCard(props: Partial<Parameters<typeof TenantImportStatusCard>[0]> = {}) {
  const onDismiss = vi.fn();
  renderWithProviders(
    <TenantImportStatusCard importKey="imp-1" onDismiss={onDismiss} {...props} />,
    {
      store: createTestStore(authState({ platformAdmin: true })),
    },
  );
  return { onDismiss };
}

describe('TenantImportStatusCard (REQ-056 §8.4, #2138)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    vi.clearAllMocks();
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it('polls while the import runs and shows the report and the new garden once completed', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    getImport
      .mockResolvedValueOnce(
        record({ status: 'running', target_tenant_key: 't-new', plan_key: 'community' }),
      )
      .mockResolvedValue(
        record({
          status: 'completed',
          target_tenant_key: 't-new',
          plan_key: 'community',
          report: {
            plant_instances: 12,
            sites: 1,
            locations: 3,
            // F-16, F-34: the written readings count, the skipped and rebuilt ones are only listed.
            'readings:raw': 40,
            'readings:hourly': 5,
            'skipped:readings:raw:before_cutoff': 7,
            'rebuilt:readings:hourly': 500,
            nulled_references: 2,
          },
          completed_at: '2026-10-12T08:05:00Z',
        }),
      );
    renderCard();

    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent(
      'Wird importiert',
    );
    expect(screen.getByRole('progressbar', { name: 'Import läuft' })).toBeInTheDocument();
    expect(screen.getByTestId('tenant-import-plan')).toHaveTextContent('community');
    // No way to hide the only handle on a running import.
    expect(screen.queryByTestId('tenant-import-dismiss')).toBeNull();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS);
    });

    // 12 + 1 + 3 records, 40 raw readings and 5 hourly values; the skipped rows, the values rebuilt instead of
    // written and the cleared references are no records written (F-16, F-34).
    expect(await screen.findByTestId('tenant-import-completed')).toHaveTextContent('61 Datensätze');
    expect(screen.getByTestId('tenant-import-status-chip')).toHaveTextContent('Abgeschlossen');
    const report = screen.getByTestId('tenant-import-report');
    const rows = within(report)
      .getAllByRole('term')
      .map((term) => term.textContent);
    expect(rows).toEqual([
      'locations',
      'nulled_references',
      'plant_instances',
      'readings:hourly',
      'readings:raw',
      'rebuilt:readings:hourly',
      'sites',
      'skipped:readings:raw:before_cutoff',
    ]);
    expect(screen.getByTestId('tenant-import-report-row-plant_instances')).toHaveTextContent('12');
    expect(screen.getByTestId('tenant-import-open-tenant')).toHaveAttribute(
      'href',
      '/admin/tenants/t-new',
    );
    expect(screen.queryByRole('progressbar')).toBeNull();

    // Completed: the polling stops.
    const calls = getImport.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS * 3);
    });
    expect(getImport.mock.calls.length).toBe(calls);
  });

  it('shows the record the upload answered with at once and says when the archive is not verified', async () => {
    getImport.mockResolvedValue(record({ verified: false }));
    renderCard({ initial: record({ verified: false }) });

    expect(screen.queryByTestId('loading-skeleton')).toBeNull();
    expect(screen.getByTestId('tenant-import-verified')).toHaveTextContent('Nicht verifiziert');
    expect(screen.getByTestId('tenant-import-status-body')).toHaveTextContent(
      'keine gültige Signatur',
    );
    // The plan is chosen at the start (F-17): an upload answer names none.
    expect(screen.queryByTestId('tenant-import-plan')).toBeNull();
  });

  it('explains a failure by its code and lists the missing catalogue entries', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
        missing_catalog_entries: ['species/ocimum-basilicum'],
        completed_at: '2026-10-12T08:05:00Z',
      }),
    );
    const { onDismiss } = renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(failed).toHaveTextContent('Import gescheitert');
    expect(failed).toHaveTextContent('Katalogeinträge');
    expect(screen.getByTestId('tenant-import-missing-entries')).toHaveTextContent(
      'Art „ocimum-basilicum“ – fehlt hier',
    );
    expect(screen.getByTestId('tenant-import-legacy-hint')).toHaveTextContent(
      'Lade das Archiv erneut hoch',
    );
    expect(screen.queryByTestId('tenant-import-advice')).toBeNull();
    expect(screen.getByTestId('tenant-import-verified')).toHaveTextContent('Signiert');

    await userEvent.click(screen.getByTestId('tenant-import-dismiss'));
    expect(onDismiss).toHaveBeenCalled();
  });

  it('names each catalogue entry with the reason it has no place here (F-56)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_AMBIGUOUS_CATALOG_ENTRIES',
        failure_entries: ['pests/Aphis & fabae', 'substrates/Kokos'],
        catalogue_refusals: [
          { catalogue: 'pests', name: 'Aphis & fabae', reason: 'ambiguous' },
          { catalogue: 'substrates', name: 'Kokos', reason: 'ambiguous_in_source' },
        ],
      }),
    );
    renderCard();

    expect(await screen.findByTestId('tenant-import-failed')).toHaveTextContent(
      'deren Name nicht eindeutig ist',
    );
    const entries = within(screen.getByTestId('tenant-import-missing-entries')).getAllByRole(
      'listitem',
    );
    expect(entries.map((entry) => entry.textContent)).toEqual([
      'Schädling „Aphis & fabae“ – Name hier mehrfach vergeben',
      'Substrat „Kokos“ – Name in der Quelle mehrfach vergeben',
    ]);
    expect(
      screen.getAllByTestId('tenant-import-advice').map((advice) => advice.textContent),
    ).toEqual([
      expect.stringContaining('im gemeinsamen Katalog um'),
      expect.stringContaining('exportiere den Garten dann neu'),
    ]);
  });

  it('does not ask to create an entry that belongs to a species of the garden (F-56)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
        failure_entries: ['harvest_indicators/Rosa mea / color'],
        catalogue_refusals: [
          { catalogue: 'harvest_indicators', name: 'Rosa mea / color', reason: 'own_species' },
        ],
      }),
    );
    renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(failed).toHaveTextContent('„Rosa mea / color“');
    expect(failed).toHaveTextContent('hier etwas anzulegen hilft nicht');
    expect(failed).toHaveTextContent('stammt das Archiv aus einer älteren Version');
    expect(failed).not.toHaveTextContent('Lege');
    expect(failed).not.toHaveTextContent('harvest_indicators');
  });

  it('names a species of the garden that already exists here (F-62)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_SPECIES_ALREADY_EXISTS',
        failure_entries: ['species/Rosa mea'],
        catalogue_refusals: [{ catalogue: 'species', name: 'Rosa mea', reason: 'already_exists' }],
      }),
    );
    renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(failed).toHaveTextContent('eigene Arten mit, die es hier schon gibt');
    expect(
      within(screen.getByTestId('tenant-import-missing-entries')).getByRole('listitem'),
    ).toHaveTextContent('„Rosa mea“ – gibt es hier schon');
    expect(screen.getByTestId('tenant-import-advice')).toHaveTextContent('nur einmal vergeben');
  });

  it.each<[CatalogueRefusalReason, string, string, string]>([
    ['missing', 'IMPORT_MISSING_CATALOG_ENTRIES', 'fehlt hier', 'Aktualisiere diese Installation'],
    [
      'ambiguous',
      'IMPORT_AMBIGUOUS_CATALOG_ENTRIES',
      'Name hier mehrfach vergeben',
      'Benenne Einträge',
    ],
    [
      'ambiguous_in_source',
      'IMPORT_AMBIGUOUS_CATALOG_ENTRIES',
      'Name in der Quelle mehrfach vergeben',
      'kläre die Einträge dort',
    ],
    [
      'name_reused',
      'IMPORT_AMBIGUOUS_CATALOG_ENTRIES',
      'inzwischen an einen anderen Eintrag vergeben',
      'Benenne den anderen um',
    ],
    [
      'own_species',
      'IMPORT_MISSING_CATALOG_ENTRIES',
      'gehört zu einer eigenen Art',
      'Exportiere den Garten dann neu',
    ],
    [
      'unnamed',
      'IMPORT_MISSING_CATALOG_ENTRIES',
      'in der Quelle keinen Namen',
      'Benenne sie in der Quelle',
    ],
    [
      'already_exists',
      'IMPORT_SPECIES_ALREADY_EXISTS',
      'gibt es hier schon',
      'nur einmal vergeben',
    ],
  ])(
    'says for "%s" what is wrong, for how many records and what helps (F-57)',
    async (reason, code, why, step) => {
      getImport.mockResolvedValue(
        refused(
          [{ catalogue: 'cultivars', name: 'Harzfeuer', reason, named: true, affected_records: 3 }],
          { failure_reason: code },
        ),
      );
      renderCard();

      expect(await screen.findByTestId('tenant-import-failed')).toHaveTextContent(
        'Es wurde nichts übernommen',
      );
      const [line] = entryLines();
      expect(line).toContain('Sorte „Harzfeuer“');
      expect(line).toContain(why);
      expect(line).toContain('3 Datensätze betroffen');
      expect(screen.getByTestId('tenant-import-advice')).toHaveTextContent(step);
    },
  );

  it('keeps the entries of one catalogue together under their next step (F-57)', async () => {
    const entry = (
      catalogue: string,
      name: string,
      reason: CatalogueRefusalReason = 'missing',
    ) => ({
      catalogue,
      name,
      reason,
    });
    getImport.mockResolvedValue(
      refused([
        entry('pests', 'A'),
        entry('species', 'B'),
        entry('pests', 'C', 'ambiguous'),
        entry('pests', 'D'),
      ]),
    );
    renderCard();

    await screen.findByTestId('tenant-import-failed');
    expect(entryLines()).toEqual([
      'Schädling „A“ – fehlt hier',
      'Schädling „D“ – fehlt hier',
      'Art „B“ – fehlt hier',
      'Schädling „C“ – Name hier mehrfach vergeben',
    ]);
    expect(screen.getAllByTestId('tenant-import-advice')).toHaveLength(3);
    expect(screen.getByTestId('tenant-import-open-duplicates')).toHaveAttribute(
      'href',
      '/admin/platform',
    );
  });

  it('shows no internal number, whatever the age of the record (F-57)', async () => {
    getImport.mockResolvedValue(
      refused([
        { catalogue: 'cultivars', name: '48213', reason: 'missing' },
        {
          catalogue: 'cultivars',
          name: 'f3a9-b2',
          reason: 'missing',
          named: false,
          affected_records: 2,
        },
        { catalogue: 'fertilizers', name: '4711', reason: 'missing', named: true },
      ]),
    );
    renderCard();

    await screen.findByTestId('tenant-import-failed');
    expect(entryLines()).toEqual([
      'Sorte: 2 Einträge ohne Namen – fehlt hier · 2 Datensätze betroffen',
      'Dünger „4711“ – fehlt hier',
    ]);
  });

  it('adds up the records of entries without a name and gives them advice of their own (F-57)', async () => {
    const unnamed = (key: string, affected_records: number, reason: CatalogueRefusalReason) => ({
      catalogue: 'pests',
      name: key,
      reason,
      named: false,
      affected_records,
    });
    getImport.mockResolvedValue(
      refused([
        unnamed('1', 2, 'missing'),
        unnamed('2', 3, 'missing'),
        unnamed('3', 1, 'unnamed'),
        { catalogue: 'pests', name: 'Thrips', reason: 'missing', named: true },
      ]),
    );
    renderCard();

    await screen.findByTestId('tenant-import-failed');
    expect(entryLines()).toEqual([
      'Schädling: 2 Einträge ohne Namen – fehlt hier · 5 Datensätze betroffen',
      'Schädling: 1 Eintrag ohne Namen · 1 Datensatz betroffen',
      'Schädling „Thrips“ – fehlt hier',
    ]);
    const advice = screen.getAllByTestId('tenant-import-advice').map((node) => node.textContent);
    expect(advice).toHaveLength(3);
    expect(advice[0]).toContain('auch in der Quelle nicht');
    expect(advice[0]).not.toContain('mit genau diesem Namen');
    expect(advice[2]).toContain('mit genau diesem Namen');
  });

  describe('links of the past that stay empty (#3510)', () => {
    const emptied: Partial<TenantImport> = {
      emptied_catalogue_entries: [
        {
          catalogue: 'nutrient_plans',
          name: 'Coco',
          reason: 'missing',
          named: true,
          affected_records: 1200,
        },
        {
          catalogue: 'task_templates',
          name: '4821',
          reason: 'missing',
          named: false,
          affected_records: 1,
        },
      ],
      emptied_catalogue_entries_total: 2,
      emptied_records: 1201,
    };

    it('says before the start which entries are missing and how many records lose the link', async () => {
      getImport.mockResolvedValue(record({ status: 'awaiting_start', ...emptied }));
      renderCard({ children: () => <div data-testid="start-form" /> });

      const note = await screen.findByTestId('tenant-import-emptied-links');
      expect(note).toHaveTextContent('1.201 Datensätze aus der Vergangenheit');
      expect(note).toHaveTextContent('behalten alles außer der Verknüpfung');
      expect(
        within(note)
          .getAllByRole('listitem')
          .map((entry) => entry.textContent),
      ).toEqual([
        'Nährstoffplan „Coco“ · 1.200 Datensätze betroffen',
        'Aufgabenvorlage: 1 Eintrag ohne Namen · 1 Datensatz betroffen',
      ]);
      expect(note).toHaveTextContent('starte noch nicht');
      expect(note).not.toHaveTextContent('4821');
      // The note stands above everything that leads to the start.
      expect(
        note.compareDocumentPosition(screen.getByTestId('start-form')) &
          Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    });

    it('says after the import what was left empty, without the advice to wait', async () => {
      getImport.mockResolvedValue(
        record({ status: 'completed', ...emptied, emptied_catalogue_entries_total: 250 }),
      );
      renderCard();

      const note = await screen.findByTestId('tenant-import-emptied-links');
      expect(note).toHaveTextContent('1.201 Datensätze aus der Vergangenheit wurden vollständig');
      expect(note).toHaveTextContent('Die Liste nennt 2 von 250 Einträgen.');
      expect(note).not.toHaveTextContent('starte noch nicht');
    });

    it('does not advise to wait for links that are dead in the source as well', async () => {
      getImport.mockResolvedValue(
        record({
          status: 'awaiting_start',
          emptied_catalogue_entries: emptied.emptied_catalogue_entries?.filter(
            ({ named }) => !named,
          ),
          emptied_catalogue_entries_total: 1,
          emptied_records: 1,
        }),
      );
      renderCard({ children: () => <div data-testid="start-form" /> });

      const note = await screen.findByTestId('tenant-import-emptied-links');
      expect(note).toHaveTextContent('1 Eintrag ohne Namen');
      expect(note).not.toHaveTextContent('starte noch nicht');
    });

    it.each<[string, Partial<TenantImport>]>([
      ['a record from before the count', {}],
      [
        'the last start refused catalogue entries the pre-check had not',
        {
          ...emptied,
          failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
          catalogue_refusals: [
            { catalogue: 'nutrient_plans', name: 'Coco', reason: 'missing', named: true },
          ],
        },
      ],
      ['nothing was emptied', { emptied_catalogue_entries: [], emptied_records: 0 }],
    ])('stays silent: %s', async (_case, fields) => {
      getImport.mockResolvedValue(record({ status: 'awaiting_start', ...fields }));
      renderCard({ children: () => <div data-testid="start-form" /> });

      await screen.findByTestId('start-form');
      expect(screen.queryByTestId('tenant-import-emptied-links')).not.toBeInTheDocument();
    });
  });

  it.each([
    ['pests', 'Lege fehlende Einträge mit genau diesem Namen'],
    ['activities', 'Lege fehlende Einträge mit genau diesem Namen'],
    ['phase_sequence_entries', 'Lege fehlende Einträge mit genau diesem Namen'],
    ['location_types', 'über die API'],
    ['harvest_indicators', 'über die API'],
    ['species', 'Aktualisiere diese Installation'],
    ['fertilizers', 'Aktualisiere diese Installation'],
    ['starter_kits', 'Aktualisiere diese Installation'],
    ['task_templates', 'Lösche nichts, was erledigt ist'],
    ['workflow_templates', 'Lösche nichts, was erledigt ist'],
    ['nutrient_plans', 'klone dort den Plan'],
  ])('asks to create a missing entry only where that helps: %s (F-57)', async (catalogue, text) => {
    getImport.mockResolvedValue(
      refused([{ catalogue, name: 'Eintrag', reason: 'missing', named: true }]),
    );
    renderCard();

    const advice = await screen.findByTestId('tenant-import-advice');
    expect(advice).toHaveTextContent(text);
    if (!text.startsWith('Lege')) expect(advice).not.toHaveTextContent('Lege fehlende Einträge');
  });

  it('shows a record from before the names sensibly (F-57)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
        failure_entries: ['cultivars/48213', 'cultivars/48214', 'species/77'],
      }),
    );
    renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(entryLines()).toEqual([
      'Sorte: 2 Einträge ohne Namen – fehlt hier',
      'Art: 1 Eintrag ohne Namen – fehlt hier',
    ]);
    expect(failed).toHaveTextContent('aus einer älteren Kamerplanter-Version');
    expect(failed).not.toHaveTextContent('48213');
  });

  it.each<[number | null, string]>([
    [250, 'Betroffene Einträge (200 von 250):'],
    [null, 'Betroffene Einträge (mindestens 200):'],
    [200, 'Betroffene Einträge (200):'],
  ])('states how many entries there are beside the 200 kept: %s (F-57)', async (total, title) => {
    const kept = Array.from({ length: 200 }, (_, i) => ({
      catalogue: 'species',
      name: `Art Nr. ${i}`,
      reason: 'missing' as const,
    }));
    getImport.mockResolvedValue(refused(kept, { failure_entries_total: total }));
    renderCard();

    expect(await screen.findByTestId('tenant-import-failed')).toHaveTextContent(title);
    expect(entryLines()).toHaveLength(200);
  });

  it('counts the entries it lists, not those of the other list (F-57)', async () => {
    getImport.mockResolvedValue(
      refused(
        ['A', 'B'].map((name) => ({ catalogue: 'pests', name, reason: 'missing' as const })),
        { failure_entries: ['pests/A', 'pests/B', 'pests/C'], failure_entries_total: 5 },
      ),
    );
    renderCard();

    expect(await screen.findByTestId('tenant-import-failed')).toHaveTextContent(
      'Betroffene Einträge (2 von 5):',
    );
    expect(entryLines()).toHaveLength(2);
  });

  it('renders a name from the archive as text and lets a long one wrap (F-57)', async () => {
    stubViewport({ width: 599 });
    const name = `<img src=x onerror=alert(1)>${'x'.repeat(200)}`;
    getImport.mockResolvedValue(refused([{ catalogue: 'species', name, reason: 'missing' }]));
    renderCard();

    await screen.findByTestId('tenant-import-failed');
    const list = within(screen.getByTestId('tenant-import-missing-entries')).getByRole('list');
    expect(list).toHaveTextContent(name);
    expect(list.querySelector('img')).toBeNull();
    expect(list).toHaveStyle({ overflowWrap: 'anywhere' });
    act(() => resizeViewport(320));
    expect(list).toHaveTextContent(name);
    restoreViewport();
  });

  describe('the shared care plans the server offers (F-57)', () => {
    const step = (name: string, plan: string): CatalogueRefusal => ({
      catalogue: 'task_templates',
      name: `${plan} / ${name}`,
      reason: 'missing',
      care_plan: plan,
    });
    const button = () => screen.getByTestId('tenant-import-generate-care-plans');

    beforeEach(() => {
      generate.mockReset();
    });

    it('generates them, says what became of each and what comes next', async () => {
      getImport.mockResolvedValue(
        refused([step('Ausgeizen', 'Tomate'), step('Ernten', 'Basilikum')]),
      );
      generate.mockResolvedValue([
        { name: 'Tomate', outcome: 'created' },
        { name: 'Basilikum', outcome: 'exists' },
      ]);
      renderCard();

      await screen.findByTestId('tenant-import-failed');
      expect(screen.getByTestId('tenant-import-advice')).toHaveTextContent(
        'Du musst sie nicht selbst anlegen',
      );
      expect(button()).toHaveTextContent('2 fehlende Pflegepläne erzeugen');
      await userEvent.click(button());

      const results = await screen.findByTestId('tenant-import-care-plan-results');
      expect(generate).toHaveBeenCalledExactlyOnceWith('imp-1');
      expect(results).toHaveTextContent('„Tomate“: erzeugt');
      expect(results).toHaveTextContent('„Basilikum“: war schon da');
      expect(results).toHaveTextContent('Lade das Archiv danach erneut hoch.');
      // Somebody else may be generating it at this moment.
      expect(results).toHaveTextContent('Warte einen Moment');
      expect(results).not.toHaveTextContent('nicht alle Einträge');
      expect(results).not.toHaveTextContent('übrigen Einträge');
    });

    it('points at the other entries, and at the start when the archive is still there', async () => {
      getImport.mockResolvedValue(
        refused(
          [step('Ausgeizen', 'Tomate'), { catalogue: 'species', name: 'Rosa', reason: 'missing' }],
          {
            status: 'awaiting_start',
          },
        ),
      );
      generate.mockResolvedValue([{ name: 'Tomate', outcome: 'created' }]);
      renderCard();

      await screen.findByTestId('tenant-import-last-run-failed');
      await userEvent.click(button());
      const results = await screen.findByTestId('tenant-import-care-plan-results');
      expect(results).toHaveTextContent('Starte den Import erneut');
      expect(results).toHaveTextContent('Kläre vorher auch die übrigen Einträge');
    });

    it.each([
      ['postponed', 'Klicke noch einmal'],
      ['unavailable', 'ob es die Art genau einmal gibt'],
    ])('explains a plan that is %s', async (outcome, text) => {
      getImport.mockResolvedValue(refused([step('Ausgeizen', 'Tomate')]));
      generate.mockResolvedValue([{ name: 'Tomate', outcome }]);
      renderCard();
      await screen.findByTestId('tenant-import-failed');
      await userEvent.click(button());
      expect(await screen.findByTestId('tenant-import-care-plan-results')).toHaveTextContent(text);
    });

    it('says that more entries may appear when the message does not name them all', async () => {
      getImport.mockResolvedValue(
        refused([step('Ausgeizen', 'Tomate')], { failure_entries_total: 250 }),
      );
      generate.mockResolvedValue([{ name: 'Tomate', outcome: 'created' }]);
      renderCard();
      await screen.findByTestId('tenant-import-failed');
      await userEvent.click(button());
      const results = await screen.findByTestId('tenant-import-care-plan-results');
      expect(results).toHaveTextContent('nicht alle Einträge');
      expect(results).not.toHaveTextContent('Warte einen Moment');
    });

    it('can be tried again after an error', async () => {
      getImport.mockResolvedValue(refused([step('Ausgeizen', 'Tomate')]));
      generate.mockRejectedValue(apiError(500));
      renderCard();
      await screen.findByTestId('tenant-import-failed');
      await userEvent.click(button());
      await waitFor(() => expect(button()).toBeEnabled());
      expect(screen.queryByTestId('tenant-import-care-plan-results')).toBeNull();
    });

    it('is not offered when no entry belongs to one', async () => {
      getImport.mockResolvedValue(
        refused([{ catalogue: 'species', name: 'Rosa', reason: 'missing' }]),
      );
      renderCard();
      await screen.findByTestId('tenant-import-failed');
      expect(screen.queryByTestId('tenant-import-care-plans')).toBeNull();
    });
  });

  it('asks to export again when the archive is of an older format (F-56)', async () => {
    getImport.mockResolvedValue(
      record({ status: 'failed', failure_reason: 'IMPORT_FORMAT_OUTDATED' }),
    );
    renderCard();

    expect(await screen.findByTestId('tenant-import-failed')).toHaveTextContent(
      'Es wurde nichts übernommen. Exportiere den Garten neu',
    );
  });

  it('names the entries of any failure code — here a member key the archive does not hold (#3140)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_MEMBER_NOT_FOUND',
        failure_entries: ['old-ghost', 'old-gone'],
        completed_at: '2026-10-12T08:05:00Z',
      }),
    );
    renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(failed).toHaveTextContent('kein Mitglied des Archivs');
    expect(failed).toHaveTextContent('Betroffene Einträge (2):');
    const entries = within(screen.getByTestId('tenant-import-missing-entries')).getAllByRole(
      'listitem',
    );
    expect(entries.map((item) => item.textContent)).toEqual(['old-ghost', 'old-gone']);
  });

  it('lists the records the data model refused by collection, key and field (F-32)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_DOCUMENT_INVALID',
        failure_entries: [
          'tenant.json: settings',
          'locations/l1: soil_hazards[0].hazard',
          'plant_instances/p1: failure_cause_class',
        ],
        completed_at: '2026-10-12T08:05:00Z',
      }),
    );
    renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(failed).toHaveTextContent('passen nicht zum Datenmodell');
    expect(failed).toHaveTextContent('der abgelehnte Wert wird nicht angezeigt');
    expect(failed).toHaveTextContent('Bereich (Collection), Schlüssel und Feld');
    expect(failed).toHaveTextContent('aus einer älteren Version stammen');
    expect(failed).toHaveTextContent('Betroffene Einträge (3):');
    const entries = within(screen.getByTestId('tenant-import-missing-entries')).getAllByRole(
      'listitem',
    );
    expect(entries.map((item) => item.textContent)).toEqual([
      'tenant.json: settings',
      'locations/l1: soil_hazards[0].hazard',
      'plant_instances/p1: failure_cause_class',
    ]);
    expect(failed).not.toHaveTextContent('IMPORT_DOCUMENT_INVALID');
  });

  it('explains a refused record in English as well (F-32)', async () => {
    await i18n.changeLanguage('en');
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_DOCUMENT_INVALID',
        failure_entries: ['plant_instances/p1: failure_cause_class'],
      }),
    );
    renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(failed).toHaveTextContent("do not match this installation's data model");
    expect(failed).toHaveTextContent('the refused value is not shown');
    expect(failed).toHaveTextContent('area (collection), key and field');
    expect(failed).toHaveTextContent('may also come from an older version');
  });

  it('names the reader’s reason for a damaged archive the upload had accepted', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'failed',
        failure_reason: 'IMPORT_FORMAT_UNSUPPORTED',
        verified: null,
        failure_entries: ['the archive cannot be read'],
      }),
    );
    renderCard();

    expect(await screen.findByTestId('tenant-import-missing-entries')).toHaveTextContent(
      'the archive cannot be read',
    );
    // The run never read a signature and never will: "not checked", not the pending hourglass.
    expect(screen.getByTestId('tenant-import-verified')).toHaveTextContent(
      'Signatur nicht geprüft',
    );
    expect(screen.getByTestId('tenant-import-verified')).not.toHaveTextContent('noch nicht');
    expect(screen.queryByText(/keine gültige Signatur/)).toBeNull();
  });

  it('says "not checked" for a cleanup_pending import whose run never read the signature', async () => {
    getImport.mockResolvedValue(
      record({ status: 'cleanup_pending', failure_reason: 'IMPORT_ABANDONED', verified: null }),
    );
    renderCard();

    expect(await screen.findByTestId('tenant-import-failed')).toBeInTheDocument();
    expect(screen.getByTestId('tenant-import-verified')).toHaveTextContent(
      'Signatur nicht geprüft',
    );
    expect(screen.getByTestId('tenant-import-verified')).not.toHaveTextContent('noch nicht');
  });

  it('says the signature is not checked yet while the upload waits for its run', async () => {
    getImport.mockResolvedValue(record({ status: 'pending', verified: null }));
    renderCard({ initial: record({ status: 'pending', verified: null }) });

    expect(screen.getByTestId('tenant-import-verified')).toHaveTextContent(
      'Signatur noch nicht geprüft',
    );
    expect(screen.queryByText(/keine gültige Signatur/)).toBeNull();
  });

  it('marks a rollback the sweep still has to finish, and shows an unknown code verbatim', async () => {
    getImport.mockResolvedValue(
      record({ status: 'cleanup_pending', failure_reason: 'SOMETHING_ELSE' }),
    );
    renderCard();

    const failed = await screen.findByTestId('tenant-import-failed');
    expect(failed).toHaveTextContent('Aufräumen ausstehend');
    expect(failed).toHaveTextContent('SOMETHING_ELSE');
    expect(failed).toHaveTextContent('stündlichen Aufräum-Job');
  });

  it('says when the import does not exist', async () => {
    getImport.mockRejectedValue(apiError(404));
    renderCard();
    expect(await screen.findByTestId('tenant-import-not-found')).toBeInTheDocument();
  });

  it('offers a retry after a failed read', async () => {
    getImport
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue(record({ status: 'validating' }));
    renderCard();

    expect(await screen.findByTestId('tenant-import-load-error')).toBeInTheDocument();
    await userEvent.click(screen.getByTestId('tenant-import-retry'));
    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent(
      'Wird geprüft',
    );
    expect(screen.getByTestId('tenant-import-status-body')).toHaveTextContent(
      'vollständig geprüft',
    );
  });

  it('keeps the last state when a poll fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    getImport
      .mockResolvedValueOnce(record({ status: 'pending' }))
      .mockRejectedValue(new Error('offline'));
    renderCard();

    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent('Angefordert');
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS);
    });
    expect(screen.getByTestId('tenant-import-status-chip')).toHaveTextContent('Angefordert');
    expect(screen.queryByTestId('tenant-import-load-error')).toBeNull();
  });

  it('reads in English', async () => {
    await i18n.changeLanguage('en');
    getImport.mockResolvedValue(record({ status: 'failed', failure_reason: 'IMPORT_ABANDONED' }));
    renderCard();
    expect(await screen.findByTestId('tenant-import-failed')).toHaveTextContent(
      'nothing happened for six hours',
    );
  });

  it('shows the origin of a pre-checked archive and names no plan before the start (F-17)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'awaiting_start',
        source_name: 'Gemeinschaftsgarten Nord',
        source_slug: 'nord',
        member_count: 3,
        members_visible: true,
      }),
    );
    renderCard();

    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent(
      'Wartet auf Start',
    );
    expect(screen.getByTestId('tenant-import-origin')).toHaveTextContent(
      'Herkunft: Gemeinschaftsgarten Nord (Kurzname nord)',
    );
    expect(screen.queryByTestId('tenant-import-plan')).toBeNull();
    // Waiting for the admin is not "on its way": no progress bar, the card may be hidden.
    expect(screen.queryByRole('progressbar')).toBeNull();
    expect(screen.getByTestId('tenant-import-dismiss')).toBeInTheDocument();
  });

  it('shows no origin while the record names none (before the pre-check read the archive)', async () => {
    // Since F-33 the API names the origin to every platform admin once the pre-check has read it; the card shows
    // nothing until then.
    getImport.mockResolvedValue(
      record({ status: 'awaiting_start', source_name: null, source_slug: null, member_count: 3 }),
    );
    renderCard();

    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent(
      'Wartet auf Start',
    );
    expect(screen.queryByTestId('tenant-import-origin')).toBeNull();
  });

  it('shows the phase of a running import (F-33 acceptance-3)', async () => {
    getImport.mockResolvedValue(record({ status: 'running', phase: 'writing' }));
    renderCard();

    expect(await screen.findByTestId('tenant-import-phase')).toHaveTextContent(
      'Aktuell: Phase: Datensätze schreiben',
    );
  });

  it('names the readings phase in German and English (F-16 acceptance-7)', async () => {
    getImport.mockResolvedValue(record({ status: 'running', phase: 'readings' }));
    renderCard();

    expect(await screen.findByTestId('tenant-import-phase')).toHaveTextContent(
      'Aktuell: Phase: Messwerte',
    );
    cleanup();
    await i18n.changeLanguage('en');
    renderCard();

    expect(await screen.findByTestId('tenant-import-phase')).toHaveTextContent('Phase: readings');
  });

  it('explains an expired pre-check: archive and member list deleted, nothing founded (F-33 acceptance-4)', async () => {
    const onStatusChange = vi.fn();
    getImport.mockResolvedValue(
      record({ status: 'expired', plan_key: null, completed_at: '2026-10-13T08:00:00Z' }),
    );
    renderCard({ onStatusChange });

    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent('Abgelaufen');
    const expired = screen.getByTestId('tenant-import-expired');
    expect(expired).toHaveTextContent('innerhalb von 24 Stunden nach dem Upload');
    expect(expired).toHaveTextContent('Lade das Archiv erneut hoch');
    expect(screen.queryByTestId('tenant-import-plan')).toBeNull();
    expect(screen.getByTestId('tenant-import-dismiss')).toBeInTheDocument();
    await waitFor(() => expect(onStatusChange).toHaveBeenCalledWith('expired'));
  });

  it('explains the failure of the last started run and says the record can be started again (F-17)', async () => {
    getImport.mockResolvedValue(
      record({
        status: 'awaiting_start',
        failure_reason: 'STORAGE_QUOTA_EXCEEDED',
        failure_entries: [],
      }),
    );
    renderCard();

    const alert = await screen.findByTestId('tenant-import-last-run-failed');
    expect(alert).toHaveTextContent('Der letzte Start ist gescheitert');
    expect(alert).toHaveTextContent('weniger Speicher');
    expect(alert).toHaveTextContent('ohne das Archiv neu hochzuladen');
    expect(screen.queryByTestId('tenant-import-failed')).toBeNull();
  });

  it('hands the record to its children and shows the record they replace it with, polling again while queued (F-17)', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    getImport
      .mockResolvedValueOnce(record({ status: 'awaiting_start' }))
      .mockResolvedValue(record({ status: 'running', plan_key: 'community' }));
    renderWithProviders(
      <TenantImportStatusCard importKey="imp-1" onDismiss={vi.fn()}>
        {({ record: current, replace }) => (
          <button
            type="button"
            data-testid="child-start"
            onClick={() => replace({ ...current, status: 'queued', plan_key: 'community' })}
          >
            {current.status}
          </button>
        )}
      </TenantImportStatusCard>,
      { store: createTestStore(authState({ platformAdmin: true })) },
    );

    expect(await screen.findByTestId('child-start')).toHaveTextContent('awaiting_start');
    await userEvent.click(screen.getByTestId('child-start'));
    expect(screen.getByTestId('tenant-import-status-chip')).toHaveTextContent('Gestartet');
    expect(screen.getByTestId('tenant-import-plan')).toHaveTextContent('community');

    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS);
    });
    expect(screen.getByTestId('tenant-import-status-chip')).toHaveTextContent('Wird importiert');
  });

  it('names the installation’s default plan for a started import without plan_key', async () => {
    getImport.mockResolvedValue(record({ status: 'queued', plan_key: null }));
    renderCard();
    expect(await screen.findByTestId('tenant-import-plan')).toHaveTextContent('Standard-Plan');
  });

  it('lets no slower read overwrite a record replaced after it was sent (SCR-009)', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let answerPoll: (value: TenantImport) => void = () => undefined;
    getImport.mockResolvedValueOnce(record({ status: 'queued' })).mockImplementationOnce(
      () =>
        new Promise<TenantImport>((resolve) => {
          answerPoll = resolve;
        }),
    );
    getImport.mockResolvedValue(record({ status: 'running' }));
    renderWithProviders(
      <TenantImportStatusCard importKey="imp-1" onDismiss={vi.fn()}>
        {({ record: current, replace }) => (
          <button
            type="button"
            data-testid="child-replace"
            onClick={() => replace({ ...current, status: 'completed', report: { sites: 1 } })}
          >
            {current.status}
          </button>
        )}
      </TenantImportStatusCard>,
      { store: createTestStore(authState({ platformAdmin: true })) },
    );
    expect(await screen.findByTestId('child-replace')).toHaveTextContent('queued');

    // The poll goes out and hangs; meanwhile a write answers with a newer record.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS);
    });
    expect(getImport).toHaveBeenCalledTimes(2);
    await userEvent.click(screen.getByTestId('child-replace'));
    expect(screen.getByTestId('child-replace')).toHaveTextContent('completed');

    await act(async () => {
      answerPoll(record({ status: 'queued' }));
    });
    expect(screen.getByTestId('child-replace')).toHaveTextContent('completed');
  });

  it('moves the focus to its heading only when asked, never on a poll (SCR-003)', async () => {
    getImport.mockResolvedValue(record({ status: 'awaiting_start' }));
    renderWithProviders(
      <TenantImportStatusCard importKey="imp-1" onDismiss={vi.fn()}>
        {({ focusStatus }) => (
          <button type="button" data-testid="child-focus" onClick={focusStatus}>
            focus
          </button>
        )}
      </TenantImportStatusCard>,
      { store: createTestStore(authState({ platformAdmin: true })) },
    );
    const heading = await screen.findByTestId('tenant-import-status-title');
    expect(heading).not.toHaveFocus();
    // The heading renders while loading; the children only once the data arrived.
    await userEvent.click(await screen.findByTestId('child-focus'));
    expect(heading).toHaveFocus();
  });
});
