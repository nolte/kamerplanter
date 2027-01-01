import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, screen, waitFor, cleanup, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { ApiError } from '@/api/errors';
import type { ApiErrorResponse, TenantExport } from '@/api/types';
import { createStoreWithTenantRole, renderWithProviders } from '@/test/helpers';
import { expectNoA11yViolations } from '@/test/a11y/expectNoA11yViolations';

/**
 * REQ-056 §8, §15 (#2138) — the section "Export garden" in the garden settings.
 *
 * A lead with the `management` scope requests an export with their own step-up
 * (`tenant_export`, bound to the garden's key), watches it while the background task writes it
 * and downloads the archive once it is completed. A second export while one runs (409) and the
 * daily limit (429) are explained in the card; a refused step-up stays inside the dialog.
 */

vi.mock('@/api/endpoints/tenants', () => ({
  listTenantExports: vi.fn(),
  requestTenantExport: vi.fn(),
  downloadTenantExport: vi.fn(),
}));

vi.mock('@/api/endpoints/auth', async () => ({
  ...(await vi.importActual<typeof import('@/api/endpoints/auth')>('@/api/endpoints/auth')),
  listProviders: vi.fn(),
  requestStepUpCode: vi
    .fn()
    .mockResolvedValue({ expires_at: '2026-10-12T12:10:00Z', expires_in: 600 }),
}));

const tenantApi = await import('@/api/endpoints/tenants');
const auth = await import('@/api/endpoints/auth');
const listExports = tenantApi.listTenantExports as ReturnType<typeof vi.fn>;
const requestExport = tenantApi.requestTenantExport as ReturnType<typeof vi.fn>;
const downloadExport = tenantApi.downloadTenantExport as ReturnType<typeof vi.fn>;

// Credential-shaped values are assembled at runtime (GitGuardian, #1838).
const PASSWORD = ['export', 'Lead', 'pw', '1'].join('-');
const FUTURE = '2099-01-03T09:00:00Z';

function exportRecord(overrides: Partial<TenantExport>): TenantExport {
  return {
    key: 'exp-1',
    status: 'pending',
    origin: 'tenant_management',
    failure_reason: null,
    failure_detail: null,
    failure_entries: [],
    size_bytes: null,
    counts: {},
    requested_at: '2026-10-12T08:00:00Z',
    completed_at: null,
    expires_at: null,
    ...overrides,
  };
}

const COMPLETED = exportRecord({
  key: 'exp-done',
  status: 'completed',
  size_bytes: 5 * 1024 * 1024,
  completed_at: '2026-10-12T08:05:00Z',
  expires_at: FUTURE,
});

function apiError(status: number, body: Partial<ApiErrorResponse>): ApiError {
  return new ApiError(
    {
      error_id: 'err',
      error_code: 'X',
      message: 'x',
      details: [],
      timestamp: '',
      path: '/x',
      method: 'POST',
      ...body,
    } as ApiErrorResponse,
    status,
  );
}

async function renderCard() {
  const { default: Card } = await import('@/components/tenants/TenantExportCard');
  return renderWithProviders(
    <Card slug="testgarten" tenantKey="tenant-1" tenantName="Testgarten" />,
    {
      store: createStoreWithTenantRole('lead', ['management']),
    },
  );
}

async function openDialog() {
  await renderCard();
  const button = await screen.findByTestId('request-tenant-export-btn');
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
  return screen.findByTestId('request-tenant-export-dialog');
}

async function confirmWithPassword(dialog: HTMLElement, password = PASSWORD) {
  await userEvent.type(
    within(dialog)
      .getByTestId('request-tenant-export-password')
      .querySelector('input') as HTMLInputElement,
    password,
  );
  await userEvent.click(within(dialog).getByTestId('request-tenant-export-confirm'));
}

describe('TenantExportCard (REQ-056 §8, #2138)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    vi.clearAllMocks();
    sessionStorage.clear();
    listExports.mockResolvedValue([]);
    requestExport.mockResolvedValue(exportRecord({}));
    (auth.listProviders as ReturnType<typeof vi.fn>).mockResolvedValue([{ provider: 'local' }]);
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    sessionStorage.clear();
  });

  it('explains the export and says when there is none yet', async () => {
    await renderCard();

    expect(await screen.findByTestId('tenant-export-empty')).toHaveTextContent(
      'Du hast für diesen Garten noch keinen Export angefordert.',
    );
    const card = screen.getByTestId('tenant-export-card');
    expect(within(card).getByRole('heading', { level: 2 })).toHaveTextContent('Garten exportieren');
    expect(card).toHaveTextContent('ohne E-Mail-Adressen');
    expect(listExports).toHaveBeenCalledWith('testgarten');
    expect(screen.getByTestId('request-tenant-export-btn')).toHaveAccessibleDescription(
      /Pro Tag sind höchstens drei Exporte möglich/,
    );
  });

  it("requests the export with the lead's own password, bound to the garden, then reads the list again", async () => {
    const dialog = await openDialog();
    expect(within(dialog).getByRole('alertdialog')).toHaveAccessibleDescription(/„Testgarten“/);
    listExports.mockResolvedValue([exportRecord({})]);

    await confirmWithPassword(dialog);

    await waitFor(() =>
      expect(requestExport).toHaveBeenCalledWith('testgarten', { current_password: PASSWORD }),
    );
    await waitFor(() => expect(screen.queryByTestId('request-tenant-export-dialog')).toBeNull());
    expect(
      await screen.findByText('Export angefordert – das Archiv wird jetzt erstellt.'),
    ).toBeInTheDocument();
    expect(await screen.findByTestId('tenant-export-status-exp-1')).toHaveTextContent(
      'Angefordert',
    );
    expect(listExports).toHaveBeenCalledTimes(2);
  });

  it('asks a federated lead for a code bound to the garden (step-up act tenant_export)', async () => {
    (auth.listProviders as ReturnType<typeof vi.fn>).mockResolvedValue([{ provider: 'github' }]);
    const dialog = await openDialog();

    await userEvent.click(await within(dialog).findByTestId('request-tenant-export-send-code'));

    await waitFor(() =>
      expect(auth.requestStepUpCode).toHaveBeenCalledWith('tenant_export', 'tenant-1'),
    );
  });

  it('keeps the dialog open and says why when the step-up is refused', async () => {
    requestExport.mockRejectedValue(
      apiError(401, { error_code: 'UNAUTHORIZED', message: 'Password confirmation failed.' }),
    );
    const dialog = await openDialog();

    await confirmWithPassword(dialog, 'wrong');

    expect(await within(dialog).findByTestId('request-tenant-export-error')).toHaveTextContent(
      i18n.t('pages.auth.stepUpRejected'),
    );
    expect(screen.queryByTestId('tenant-export-notice')).toBeNull();
    expect(listExports).toHaveBeenCalledTimes(1);
  });

  it('closes the dialog and explains a running export (409 EXPORT_ALREADY_RUNNING)', async () => {
    requestExport.mockRejectedValue(
      apiError(409, {
        error_code: 'EXPORT_ALREADY_RUNNING',
        message: 'An export of this tenant is already running.',
      }),
    );
    const dialog = await openDialog();
    listExports.mockResolvedValue([exportRecord({ status: 'running' })]);

    await confirmWithPassword(dialog);

    await waitFor(() => expect(screen.queryByTestId('request-tenant-export-dialog')).toBeNull());
    expect(await screen.findByTestId('tenant-export-notice')).toHaveTextContent(
      'Für diesen Garten wird bereits ein Export erstellt.',
    );
    expect(await screen.findByTestId('tenant-export-status-exp-1')).toHaveTextContent(
      'Wird erstellt',
    );
  });

  it('closes the dialog and explains the daily limit (429 RATE_LIMIT_EXCEEDED)', async () => {
    requestExport.mockRejectedValue(
      apiError(429, { error_code: 'RATE_LIMIT_EXCEEDED', message: 'Too many.' }),
    );
    const dialog = await openDialog();

    await confirmWithPassword(dialog);

    await waitFor(() => expect(screen.queryByTestId('request-tenant-export-dialog')).toBeNull());
    expect(await screen.findByTestId('tenant-export-notice')).toHaveTextContent(
      'in den letzten 24 Stunden schon drei Exporte angefordert',
    );
  });

  it('keeps a step-up lockout (429 STEP_UP_LOCKED) inside the dialog', async () => {
    requestExport.mockRejectedValue(
      apiError(429, {
        error_code: 'STEP_UP_LOCKED',
        message: 'Locked.',
        details: [
          { field: 'step_up', reason: 'locked', code: 'STEP_UP_LOCKED', retry_after_minutes: '15' },
        ],
      } as Partial<ApiErrorResponse>),
    );
    const dialog = await openDialog();

    await confirmWithPassword(dialog);

    expect(await within(dialog).findByTestId('request-tenant-export-error')).toBeInTheDocument();
    expect(screen.queryByTestId('tenant-export-notice')).toBeNull();
  });

  it('blocks a second request while one is on its way and polls until it is completed', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    listExports.mockResolvedValue([exportRecord({ status: 'running' })]);
    const { TENANT_EXPORT_POLL_MS } = await import('@/components/tenants/TenantExportCard');
    await renderCard();

    expect(await screen.findByTestId('tenant-export-status-exp-1')).toHaveTextContent(
      'Wird erstellt',
    );
    expect(screen.getByTestId('request-tenant-export-btn')).toBeDisabled();
    expect(screen.getByTestId('request-tenant-export-btn')).toHaveAccessibleDescription(
      /Ein Export wird gerade erstellt/,
    );
    expect(screen.queryByTestId('download-tenant-export-exp-1')).toBeNull();
    expect(listExports).toHaveBeenCalledTimes(1);

    listExports.mockResolvedValue([{ ...COMPLETED, key: 'exp-1' }]);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_EXPORT_POLL_MS);
    });

    expect(listExports).toHaveBeenCalledTimes(2);
    expect(await screen.findByTestId('download-tenant-export-exp-1')).toBeInTheDocument();
    expect(screen.getByTestId('tenant-export-status-exp-1')).toHaveTextContent('Fertig');
    expect(screen.getByTestId('request-tenant-export-btn')).toBeEnabled();

    // Nothing is on its way any more: the card stops asking.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_EXPORT_POLL_MS * 3);
    });
    expect(listExports).toHaveBeenCalledTimes(2);
  });

  it('says how many references to deleted entries the archive leaves out (F-61)', async () => {
    listExports.mockResolvedValue([
      { ...COMPLETED, counts: { nulled_references: 3 } },
      exportRecord({
        key: 'exp-clean',
        status: 'completed',
        counts: { 'collections/sites.jsonl': 1 },
      }),
    ]);
    await renderCard();

    expect(await screen.findByTestId('tenant-export-nulled-references-exp-done')).toHaveTextContent(
      'Das Archiv enthält 3 Verweise auf gelöschte Einträge nicht mehr.',
    );
    expect(screen.queryByTestId('tenant-export-nulled-references-exp-clean')).toBeNull();
  });

  it('warns that no import takes the archive until the entries are settled (F-56)', async () => {
    listExports.mockResolvedValue([
      {
        ...COMPLETED,
        catalogue_notes: [
          { catalogue: 'nutrient_plans', name: 'Tomate & Co', reason: 'ambiguous_in_source' },
          { catalogue: 'species', name: 'Capsicum rarum', reason: 'missing' },
        ],
      },
      exportRecord({ key: 'exp-clean', status: 'completed', catalogue_notes: [] }),
    ]);
    const { container } = await renderCard();

    const warning = await screen.findByTestId('tenant-export-catalogue-notes-exp-done');
    expect(warning).toHaveTextContent('Lösche den Garten nicht');
    expect(warning).toHaveTextContent('Jeder Import lehnt dieses Archiv ab');
    expect(
      within(warning)
        .getAllByRole('listitem')
        .map((entry) => entry.textContent),
    ).toEqual([
      'Nährstoffplan „Tomate & Co“: der Name ist mehrfach vergeben',
      'Art „Capsicum rarum“: gehört einem anderen Garten und steht hier nicht im gemeinsamen Katalog',
    ]);
    expect(warning).not.toHaveTextContent('nutrient_plans');
    expect(screen.queryByTestId('tenant-export-catalogue-notes-exp-clean')).toBeNull();
    // The archive stays downloadable: another installation or a later one may take it.
    expect(screen.getByTestId('download-tenant-export-exp-done')).toBeEnabled();
    await expectNoA11yViolations(container);
  });

  it('warns about an archive in a format no import takes any more (F-56)', async () => {
    listExports.mockResolvedValue([
      { ...COMPLETED, format_outdated: true },
      exportRecord({ key: 'exp-clean', status: 'completed', format_outdated: false }),
    ]);
    const { container } = await renderCard();

    const warning = await screen.findByTestId('tenant-export-format-outdated-exp-done');
    expect(warning).toHaveTextContent('Lösche den Garten nicht');
    expect(warning).toHaveTextContent('Exportiere den Garten neu');
    expect(screen.queryByTestId('tenant-export-format-outdated-exp-clean')).toBeNull();
    await expectNoA11yViolations(container);
  });

  it('names a doubled entry once and counts what it does not list (F-56)', async () => {
    const note = (name: string) => ({
      catalogue: 'pests',
      name,
      reason: 'ambiguous_in_source' as const,
    });
    listExports.mockResolvedValue([
      {
        ...COMPLETED,
        catalogue_notes: [
          note('Doppelt'),
          note('Doppelt'),
          ...Array.from({ length: 24 }, (_, i) => note(`Pest ${i}`)),
        ],
      },
    ]);
    await renderCard();

    const warning = await screen.findByTestId('tenant-export-catalogue-notes-exp-done');
    const entries = within(warning)
      .getAllByRole('listitem')
      .map((entry) => entry.textContent);
    expect(entries.filter((entry) => entry?.includes('Doppelt'))).toHaveLength(1);
    expect(entries).toHaveLength(21);
    expect(entries[entries.length - 1]).toBe('und 5 weitere Einträge');
  });

  it('counts the entries the record could not keep and shows no key (F-57)', async () => {
    listExports.mockResolvedValue([
      exportRecord({
        key: 'exp-many',
        status: 'completed',
        catalogue_notes: [
          { catalogue: 'nutrient_plans', name: 'Tomate Kokos', reason: 'ambiguous_in_source' },
          { catalogue: 'pests', name: '4711', reason: 'unnamed', named: false },
        ],
        catalogue_notes_total: 250,
      }),
    ]);
    await renderCard();

    const notes = await screen.findByTestId('tenant-export-catalogue-notes-exp-many');
    expect(notes).toHaveTextContent('Nährstoffplan „Tomate Kokos“: der Name ist mehrfach vergeben');
    expect(notes).toHaveTextContent('Schädling: 1 Eintrag ohne Namen');
    expect(notes).not.toHaveTextContent('4711');
    expect(notes).toHaveTextContent('und 248 weitere Einträge');
  });

  it('says where an archive with entries of another garden can still be imported (F-56)', async () => {
    listExports.mockResolvedValue([
      {
        ...COMPLETED,
        counts: { omitted_edges: 2 },
        catalogue_notes: [{ catalogue: 'species', name: 'Capsicum rarum', reason: 'missing' }],
      },
    ]);
    await renderCard();

    const warning = await screen.findByTestId('tenant-export-catalogue-notes-exp-done');
    expect(warning).toHaveTextContent('gemeinsame Katalog der Zielinstallation');
    expect(warning).not.toHaveTextContent('Jeder Import');
    expect(screen.getByTestId('tenant-export-omitted-edges-exp-done')).toHaveTextContent(
      'Im Archiv fehlen 2 Verknüpfungen, weil ihr anderes Ende nicht mitreist',
    );
  });

  it('downloads a completed archive under its export file name', async () => {
    listExports.mockResolvedValue([COMPLETED]);
    downloadExport.mockResolvedValue(new Blob(['zip'], { type: 'application/zip' }));
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => undefined);
    const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined);
    await renderCard();

    const row = await screen.findByTestId('tenant-export-row-exp-done');
    expect(row).toHaveTextContent('5 MB');
    expect(row).toHaveTextContent('Herunterladen kannst du es bis');
    const button = within(row).getByTestId('download-tenant-export-exp-done');
    expect(button).toHaveAccessibleName('Herunterladen');
    expect(button).toHaveAccessibleDescription(/Angefordert am/);

    await userEvent.click(button);

    await waitFor(() => expect(downloadExport).toHaveBeenCalledWith('testgarten', 'exp-done'));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
    const anchor = click.mock.instances[0] as unknown as HTMLAnchorElement;
    expect(anchor.download).toBe('kamerplanter-tenant-export-exp-done.zip');
    expect(revoke).toHaveBeenCalled();
    click.mockRestore();
    revoke.mockRestore();
  });

  it('says the archive expired when the download answers 404, and reads the list again', async () => {
    listExports.mockResolvedValue([COMPLETED]);
    downloadExport.mockRejectedValue(
      apiError(404, { error_code: 'NOT_FOUND', message: 'Not found.' }),
    );
    await renderCard();

    await userEvent.click(await screen.findByTestId('download-tenant-export-exp-done'));

    expect(await screen.findByTestId('tenant-export-notice')).toHaveTextContent(
      'Dieses Archiv ist abgelaufen und nicht mehr verfügbar.',
    );
    expect(listExports).toHaveBeenCalledTimes(2);
  });

  it('names any other download failure with its reason', async () => {
    listExports.mockResolvedValue([COMPLETED]);
    downloadExport.mockRejectedValue(
      apiError(503, { error_code: 'STORAGE', message: 'Storage unavailable.' }),
    );
    await renderCard();

    await userEvent.click(await screen.findByTestId('download-tenant-export-exp-done'));

    expect(await screen.findByTestId('tenant-export-notice')).toHaveTextContent(
      // #3013: the reason is the translated status, never the backend's English message.
      i18n.t('pages.tenants.export.downloadFailed', { reason: i18n.t('errors.server') }),
    );
  });

  it('names the import limit a not importable export would break, with the files concerned (#3140)', async () => {
    listExports.mockResolvedValue([
      exportRecord({
        key: 'exp-many',
        status: 'failed',
        failure_reason: 'not_importable',
        failure_detail: 'manifest.json is larger than 1048576 bytes (too many files)',
        failure_entries: ['attachments/a1: image/svg+xml'],
      }),
    ]);
    await renderCard();

    const row = await screen.findByTestId('tenant-export-row-exp-many');
    expect(row).toHaveTextContent('würde das Archiv ablehnen');
    expect(screen.getByTestId('tenant-export-failure-detail-exp-many')).toHaveTextContent(
      'Grenze: manifest.json is larger than 1048576 bytes (too many files)',
    );
    expect(screen.getByTestId('tenant-export-failure-entries-exp-many')).toHaveTextContent(
      'attachments/a1: image/svg+xml',
    );
    expect(screen.queryByTestId('download-tenant-export-exp-many')).toBeNull();
  });

  it('explains a failed and an expired export and offers neither for download', async () => {
    listExports.mockResolvedValue([
      exportRecord({ key: 'exp-big', status: 'failed', failure_reason: 'too_large' }),
      exportRecord({ key: 'exp-old', status: 'expired' }),
      { ...COMPLETED, key: 'exp-stale', expires_at: '2020-01-01T00:00:00Z' },
    ]);
    await renderCard();

    const failed = await screen.findByTestId('tenant-export-row-exp-big');
    expect(within(failed).getByTestId('tenant-export-status-exp-big')).toHaveTextContent(
      'Fehlgeschlagen',
    );
    expect(failed).toHaveTextContent('größer als die Exportgrenze');
    expect(screen.getByTestId('tenant-export-row-exp-old')).toHaveTextContent(
      'nach 72 Stunden gelöscht',
    );
    expect(screen.queryByTestId('download-tenant-export-exp-big')).toBeNull();
    expect(screen.queryByTestId('download-tenant-export-exp-old')).toBeNull();
    // Completed, but its expiry has passed: the route would answer 404.
    expect(screen.queryByTestId('download-tenant-export-exp-stale')).toBeNull();
  });

  it('says so when the list cannot be read and reads it again on retry', async () => {
    listExports.mockRejectedValueOnce(apiError(503, { message: 'boom' }));
    await renderCard();

    const alert = await screen.findByTestId('tenant-export-load-error');
    expect(alert).toHaveTextContent('Die Exporte konnten nicht geladen werden.');

    await userEvent.click(within(alert).getByTestId('tenant-export-retry'));

    expect(await screen.findByTestId('tenant-export-empty')).toBeInTheDocument();
    expect(listExports).toHaveBeenCalledTimes(2);
  });

  it('has no accessibility violations with a list of exports', async () => {
    listExports.mockResolvedValue([
      COMPLETED,
      exportRecord({ key: 'exp-big', status: 'failed', failure_reason: 'too_large' }),
    ]);
    await renderCard();
    await screen.findByTestId('download-tenant-export-exp-done');

    await expectNoA11yViolations(screen.getByTestId('tenant-export-card'), { minElements: 10 });
  });

  it('renders in English', async () => {
    await i18n.changeLanguage('en');
    listExports.mockResolvedValue([COMPLETED]);
    await renderCard();

    expect(await screen.findByTestId('download-tenant-export-exp-done')).toHaveTextContent(
      'Download',
    );
    expect(screen.getByTestId('tenant-export-card')).toHaveTextContent('Export garden');
    expect(screen.getByTestId('tenant-export-status-exp-done')).toHaveTextContent('Ready');
  });
});
