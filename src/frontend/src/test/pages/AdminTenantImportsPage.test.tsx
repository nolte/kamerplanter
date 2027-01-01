import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { ApiError } from '@/api/errors';
import type {
  ApiErrorResponse,
  Plan,
  TenantImport,
  TenantImportListEntry,
  TenantImportMember,
} from '@/api/types';
import AdminTenantImportsPage, {
  TENANT_IMPORT_STEP_UP_SURFACE,
} from '@/pages/admin/AdminTenantImportsPage';
import { TENANT_IMPORT_POLL_MS } from '@/components/admin/TenantImportStatusCard';
import { TENANT_IMPORT_LIST_POLL_MS } from '@/components/admin/TenantImportList';
import { TENANT_IMPORT_CONFIRM_SURFACE } from '@/components/admin/TenantImportPreflight';
import { authState, createTestStore, renderWithProviders } from '@/test/helpers';
import { saveStepUpResume, storePendingStepUpToken } from '@/utils/stepUpReauth';
import { archiveStepUpTarget } from '@/utils/tenantImport';

/**
 * REQ-056 §8.4 / §15 "Admin › Importe" (#2138, F-17) — the platform admin uploads a tenant archive
 * with their own step-up (`tenant_import`, bound to the archive's hash); a refused step-up stays in
 * the dialog, a refused upload closes it and is explained on the page; an accepted upload is
 * followed by the status card, whose key goes into the URL. Once the background pre-check is done,
 * the preview shows origin, signature and members; an admin without an own confirmation confirms
 * against the target the record names, maps the members by e-mail with the role they confirm,
 * picks the plan and starts — without uploading the archive again.
 */

vi.mock('@/api/endpoints/adminTenantImports', () => ({
  requestTenantImport: vi.fn(),
  getTenantImport: vi.fn(),
  confirmTenantImport: vi.fn(),
  startTenantImport: vi.fn(),
  listTenantImports: vi.fn(),
  TENANT_IMPORT_LIST_PAGE_SIZE: 50,
}));

vi.mock('@/api/endpoints/adminPlans', () => ({
  listPlans: vi.fn(),
  createPlan: vi.fn(),
  updatePlan: vi.fn(),
  deletePlan: vi.fn(),
}));

vi.mock('@/api/endpoints/auth', async () => ({
  ...(await vi.importActual<typeof import('@/api/endpoints/auth')>('@/api/endpoints/auth')),
  listProviders: vi.fn(),
  requestStepUpCode: vi
    .fn()
    .mockResolvedValue({ expires_at: '2026-10-12T12:10:00Z', expires_in: 600 }),
}));

const importApi = await import('@/api/endpoints/adminTenantImports');
const plansApi = await import('@/api/endpoints/adminPlans');
const auth = await import('@/api/endpoints/auth');
const requestImport = importApi.requestTenantImport as ReturnType<typeof vi.fn>;
const getImport = importApi.getTenantImport as ReturnType<typeof vi.fn>;
const confirmImport = importApi.confirmTenantImport as ReturnType<typeof vi.fn>;
const startImport = importApi.startTenantImport as ReturnType<typeof vi.fn>;
const listImports = importApi.listTenantImports as ReturnType<typeof vi.fn>;
const listPlans = plansApi.listPlans as ReturnType<typeof vi.fn>;
const listProviders = auth.listProviders as ReturnType<typeof vi.fn>;
const requestStepUpCode = auth.requestStepUpCode as ReturnType<typeof vi.fn>;

// Credential-shaped values are assembled at runtime (GitGuardian, #1838).
const PASSWORD = ['import', 'Admin', 'pw', '1'].join('-');

const PLAN: Plan = {
  key: 'community',
  name: 'Gemeinschaftsgarten',
  description: null,
  limits: {},
  unlimited: [],
  is_default: false,
  tenant_count: 0,
  created_at: null,
  updated_at: null,
};
const DEFAULT_PLAN: Plan = { ...PLAN, key: 'standard', name: 'Standard', is_default: true };

/** The target the record names — deliberately not the hash of any file in these tests. */
const RECORD_TARGET = 'archive:fedcba9876543210fedcba9876543210';

const MEMBERS: TenantImportMember[] = [
  { user_key: 'old-anna', display_name: 'Anna Beet', role: 'lead', admin_scopes: ['management'] },
  { user_key: 'old-ben', display_name: 'Ben Kraut', role: 'grower', admin_scopes: ['technical'] },
  { user_key: 'old-cem', display_name: null, role: 'viewer', admin_scopes: [] },
];

/** A pre-checked record waiting for its start — names visible only with `confirmed`. */
function preview(confirmed: boolean, overrides: Partial<TenantImport> = {}): TenantImport {
  return importRecord({
    status: 'awaiting_start',
    plan_key: null,
    source_name: 'Gemeinschaftsgarten Nord',
    source_slug: 'nord',
    member_count: MEMBERS.length,
    members_visible: confirmed,
    confirmed_until: confirmed ? '2026-10-12T09:00:00Z' : null,
    members: confirmed ? MEMBERS : [],
    ...overrides,
  });
}

function importRecord(overrides: Partial<TenantImport> = {}): TenantImport {
  return {
    key: 'imp-1',
    status: 'pending',
    source_format: 'kamerplanter-tenant-export/2',
    target_tenant_key: null,
    plan_key: 'community',
    verified: true,
    step_up_target: RECORD_TARGET,
    source_name: null,
    source_slug: null,
    member_count: 0,
    members_visible: false,
    confirmed_until: null,
    members: [],
    requested_by_user_key: 'user-1',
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

function apiError(status: number, body: Partial<ApiErrorResponse>): ApiError {
  return new ApiError(
    {
      error_id: 'e',
      error_code: 'X',
      message: 'English',
      details: [],
      timestamp: '',
      path: '/admin/platform/tenant-imports',
      method: 'POST',
      ...body,
    } as ApiErrorResponse,
    status,
  );
}

function archive(name = 'garten.zip', content = 'zip-bytes', type = 'application/zip'): File {
  return new File([content], name, { type });
}

async function renderPage(route = '/admin/tenant-imports') {
  const rendered = renderWithProviders(<AdminTenantImportsPage />, {
    store: createTestStore(authState({ platformAdmin: true })),
    route,
  });
  await screen.findByTestId('tenant-import-admin-page');
  return rendered;
}

/** The page following the pre-checked record `imp-1` (as after a reload). */
async function renderPreview(record: TenantImport) {
  getImport.mockResolvedValue(record);
  const rendered = await renderPage('/admin/tenant-imports?import=imp-1');
  await screen.findByTestId('tenant-import-preflight');
  return rendered;
}

async function chooseFile(file: File = archive()) {
  await userEvent.upload(screen.getByTestId('tenant-import-file-input'), file);
  await waitFor(() => expect(screen.queryByTestId('tenant-import-hashing')).toBeNull());
}

function fieldInput(name: string): HTMLInputElement {
  return screen.getByTestId(`form-field-${name}`).querySelector('input') as HTMLInputElement;
}

async function selectOption(name: string, value: string) {
  fireEvent.mouseDown(within(screen.getByTestId(`form-field-${name}`)).getByRole('combobox'));
  await userEvent.click(await screen.findByTestId(`form-option-${name}-${value}`));
}

/** The upload form's submit (the preview has a submit of its own). */
async function upload() {
  await userEvent.click(
    within(screen.getByTestId('tenant-import-upload-form')).getByTestId('form-submit-button'),
  );
}

/** The preview's start button. */
async function clickStart() {
  await userEvent.click(
    within(screen.getByTestId('tenant-import-preflight')).getByTestId('form-submit-button'),
  );
}

async function confirmWithPassword(prefix = TENANT_IMPORT_STEP_UP_SURFACE) {
  const dialog = await screen.findByTestId(`${prefix}-dialog`);
  await userEvent.type(
    within(dialog).getByTestId(`${prefix}-password`).querySelector('input') as HTMLInputElement,
    PASSWORD,
  );
  await userEvent.click(within(dialog).getByTestId(`${prefix}-confirm`));
  return dialog;
}

describe('AdminTenantImportsPage — upload (REQ-056 §8.4, §15, #2138)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    vi.clearAllMocks();
    sessionStorage.clear();
    listPlans.mockResolvedValue([DEFAULT_PLAN, PLAN]);
    listProviders.mockResolvedValue([{ provider: 'local' }]);
    listImports.mockResolvedValue([]);
    requestImport.mockResolvedValue(importRecord());
    getImport.mockResolvedValue(importRecord());
  });
  afterEach(() => {
    cleanup();
    sessionStorage.clear();
    vi.useRealTimers();
  });

  it('explains what an import does, the member rules and the server-side size ceiling', async () => {
    await renderPage();

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Garten importieren');
    expect(screen.getByTestId('tenant-imports-rules')).toHaveTextContent(
      'die Werte aus dem Archiv sind nur vorausgewählt',
    );
    expect(screen.getByTestId('tenant-import-file-select')).toHaveAccessibleDescription(
      /standardmäßig 512 MB \(TENANT_IMPORT_MAX_UPLOAD_MB\)/,
    );
    expect(screen.getByTestId('tenant-import-file-info')).toHaveTextContent(
      'Noch kein Archiv ausgewählt.',
    );
    expect(screen.queryByTestId('tenant-import-status-card')).toBeNull();
    // No mapping and no plan before the archive is checked.
    expect(screen.queryByTestId('member-mapping-list')).toBeNull();
    expect(screen.queryByTestId('form-field-plan_key')).toBeNull();
  });

  it('asks for an archive before it opens the confirmation', async () => {
    await renderPage();
    await upload();

    expect(await screen.findByTestId('tenant-import-file-missing')).toBeInTheDocument();
    expect(screen.queryByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`)).toBeNull();
    expect(requestImport).not.toHaveBeenCalled();
  });

  it('uploads the archive with the own password only, then follows the pre-check', async () => {
    getImport.mockResolvedValue(importRecord({ status: 'validating' }));
    await renderPage();
    await chooseFile();
    expect(screen.getByTestId('tenant-import-file-info')).toHaveTextContent('garten.zip (1 kB)');
    await upload();

    const dialog = await screen.findByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`);
    expect(dialog).toHaveTextContent('„garten.zip“');
    expect(dialog).toHaveTextContent(
      'ein Garten entsteht erst, wenn du den Import danach startest',
    );
    await confirmWithPassword();

    await waitFor(() => expect(requestImport).toHaveBeenCalledTimes(1));
    const input = requestImport.mock.calls[0][0];
    expect(input.archive.name).toBe('garten.zip');
    expect(input.stepUp).toEqual({ current_password: PASSWORD });
    expect(input).not.toHaveProperty('memberMapping');
    expect(input).not.toHaveProperty('planKey');
    expect(typeof input.onUploadProgress).toBe('function');

    expect(await screen.findByTestId('tenant-import-status-card')).toHaveTextContent('imp-1');
    await waitFor(() =>
      expect(screen.queryByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`)).toBeNull(),
    );
    expect(
      await screen.findByText(
        'Archiv hochgeladen. Es wird jetzt geprüft; die Vorschau erscheint oben.',
      ),
    ).toBeInTheDocument();
    // The upload form starts over; the next import is a new file.
    expect(screen.getByTestId('tenant-import-file-info')).toHaveTextContent(
      'Noch kein Archiv ausgewählt.',
    );
  });

  it('binds an e-mailed code for the upload to "archive:" and the first 32 hex digits of the file’s SHA-256', async () => {
    // A federated-only account confirms with a code; the code is requested for this file only.
    listProviders.mockResolvedValue([{ provider: 'github' }]);
    const file = archive('garten.zip', 'exactly-these-bytes');
    const expected = await archiveStepUpTarget(file);
    expect(expected).toMatch(/^archive:[0-9a-f]{32}$/);

    await renderPage();
    await chooseFile(file);
    await upload();
    const dialog = await screen.findByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`);
    await userEvent.click(
      await within(dialog).findByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-send-code`),
    );

    await waitFor(() => expect(requestStepUpCode).toHaveBeenCalledWith('tenant_import', expected));
  });

  it('keeps a refused step-up inside the dialog', async () => {
    requestImport.mockRejectedValue(
      apiError(401, { error_code: 'UNAUTHORIZED', message: 'Current password is incorrect.' }),
    );
    await renderPage();
    await chooseFile();
    await upload();
    const dialog = await confirmWithPassword();

    expect(
      await within(dialog).findByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-error`),
    ).toBeInTheDocument();
    expect(screen.getByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`)).toBeInTheDocument();
    expect(screen.queryByTestId('tenant-import-refusal')).toBeNull();
  });

  it.each([
    ['RATE_LIMIT_EXCEEDED', 429, 'zu viele Importe'],
    ['UPLOAD_CAPACITY_EXHAUSTED', 503, 'zu viele Uploads'],
  ])('explains the upload refusal %s on the page', async (code, status, text) => {
    requestImport.mockRejectedValue(apiError(status, { error_code: code }));
    await renderPage();
    await chooseFile();
    await upload();
    await confirmWithPassword();

    const refusal = await screen.findByTestId('tenant-import-refusal');
    expect(refusal).toHaveTextContent(text);
    expect(refusal).toHaveTextContent('es wurde nichts geschrieben');
    await waitFor(() =>
      expect(screen.queryByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`)).toBeNull(),
    );
    // The file stays chosen for the next attempt.
    expect(screen.getByTestId('tenant-import-file-info')).toHaveTextContent('garten.zip');
    await userEvent.click(within(refusal).getByRole('button', { name: /schließen|close/i }));
    expect(screen.queryByTestId('tenant-import-refusal')).toBeNull();
  });

  it('surfaces the ceiling the server named when it refuses the size', async () => {
    requestImport.mockRejectedValue(
      apiError(413, {
        error_code: 'PAYLOAD_TOO_LARGE',
        message: 'File exceeds maximum allowed size of 128 MB.',
      }),
    );
    await renderPage();
    await chooseFile();
    await upload();
    await confirmWithPassword();

    const refusal = await screen.findByTestId('tenant-import-refusal');
    expect(refusal).toHaveTextContent('(128 MB, Einstellung TENANT_IMPORT_MAX_UPLOAD_MB)');
  });

  it('explains a 413 without a named limit (a proxy in front of the server)', async () => {
    requestImport.mockRejectedValue(apiError(413, { error_code: 'X', message: 'Too big' }));
    await renderPage();
    await chooseFile();
    await upload();
    await confirmWithPassword();

    expect(await screen.findByTestId('tenant-import-refusal')).toHaveTextContent('HTTP 413');
  });

  it('warns about a file above the default ceiling and about a file that is no ZIP, without blocking', async () => {
    await renderPage();
    const big = archive('riesig.zip');
    Object.defineProperty(big, 'size', { value: 600 * 1024 * 1024 });
    await chooseFile(big);
    expect(screen.getByTestId('tenant-import-file-too-large')).toHaveTextContent('512 MB');
    expect(screen.queryByTestId('tenant-import-file-not-zip')).toBeNull();
    expect(screen.getByTestId('tenant-import-file-info')).toHaveTextContent('600 MB');

    // `accept` only filters the picker; a file dropped past it still arrives — and gets the warning.
    const user = userEvent.setup({ applyAccept: false });
    await user.upload(
      screen.getByTestId('tenant-import-file-input'),
      archive('notizen.txt', 'x', 'text/plain'),
    );
    await waitFor(() => expect(screen.queryByTestId('tenant-import-hashing')).toBeNull());
    expect(screen.getByTestId('tenant-import-file-not-zip')).toBeInTheDocument();
    expect(screen.queryByTestId('tenant-import-file-too-large')).toBeNull();
    expect(screen.getByTestId('tenant-import-file-select')).toHaveTextContent(
      'Anderes Archiv wählen',
    );
    expect(
      within(screen.getByTestId('tenant-import-upload-form')).getByTestId('form-submit-button'),
    ).toBeEnabled();
  });

  it('opens the file picker from the button', async () => {
    await renderPage();
    const input = screen.getByTestId('tenant-import-file-input') as HTMLInputElement;
    const click = vi.spyOn(input, 'click');
    await userEvent.click(screen.getByTestId('tenant-import-file-select'));
    expect(click).toHaveBeenCalled();
  });

  it('keeps following the import named in the URL after a reload, and forgets it when hidden', async () => {
    getImport.mockResolvedValue(
      importRecord({ key: 'imp-9', status: 'completed', report: { sites: 1 } }),
    );
    await renderPage('/admin/tenant-imports?import=imp-9');

    expect(await screen.findByTestId('tenant-import-completed')).toBeInTheDocument();
    expect(getImport).toHaveBeenCalledWith('imp-9');
    // A completed import has nothing left to start.
    expect(screen.queryByTestId('tenant-import-preflight')).toBeNull();
    await userEvent.click(screen.getByTestId('tenant-import-dismiss'));
    expect(screen.queryByTestId('tenant-import-status-card')).toBeNull();
  });

  it('after a fresh sign-in asks for the same file again and then confirms with the token bound to it', async () => {
    const file = archive('garten.zip', 'same-file-again');
    const target = await archiveStepUpTarget(file);
    saveStepUpResume({
      surface: TENANT_IMPORT_STEP_UP_SURFACE,
      action: 'tenant_import',
      target,
      returnPath: '/admin/tenant-imports',
    });
    storePendingStepUpToken('reauth-token', 'tenant_import', target);
    listProviders.mockResolvedValue([{ provider: 'oidc', provider_key: 'kc' }]);

    await renderPage();
    expect(screen.getByTestId('tenant-import-resumed')).toHaveTextContent('Wähle das Archiv');
    // The dialog does not reopen on its own: the file did not survive the redirect.
    expect(screen.queryByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`)).toBeNull();

    await chooseFile(file);
    await upload();
    const dialog = await screen.findByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`);
    expect(
      await within(dialog).findByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-reauth-done`),
    ).toBeInTheDocument();
    await userEvent.click(within(dialog).getByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-confirm`));

    await waitFor(() => expect(requestImport).toHaveBeenCalled());
    expect(requestImport.mock.calls[0][0].stepUp).toEqual({ step_up_token: 'reauth-token' });
  });

  it('shows the upload progress inside the dialog while the archive is sent', async () => {
    let finish: (value: TenantImport) => void = () => undefined;
    requestImport.mockImplementation(
      (input: { onUploadProgress: (percent: number) => void }) =>
        new Promise<TenantImport>((resolve) => {
          input.onUploadProgress(40);
          finish = resolve;
        }),
    );
    await renderPage();
    await chooseFile();
    await upload();
    const dialog = await confirmWithPassword();

    expect(await within(dialog).findByText(/Hochgeladen: 40 %/)).toBeInTheDocument();
    expect(
      within(dialog).getByRole('progressbar', { name: 'Fortschritt des Uploads' }),
    ).toHaveAttribute('aria-valuenow', '40');
    const progress = requestImport.mock.calls[0][0].onUploadProgress as (percent: number) => void;
    progress(100);
    expect(
      await within(dialog).findByText(/Der Server nimmt das Archiv entgegen/),
    ).toBeInTheDocument();
    finish(importRecord());
    expect(await screen.findByTestId('tenant-import-status-card')).toBeInTheDocument();
  });

  it('cancels the confirmation without uploading', async () => {
    await renderPage();
    await chooseFile();
    await upload();
    const dialog = await screen.findByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`);
    await userEvent.click(within(dialog).getByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-cancel`));
    await waitFor(() =>
      expect(screen.queryByTestId(`${TENANT_IMPORT_STEP_UP_SURFACE}-dialog`)).toBeNull(),
    );
    expect(requestImport).not.toHaveBeenCalled();
  });

  it('reads in English', async () => {
    await i18n.changeLanguage('en');
    await renderPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Import a garden');
    expect(screen.getByTestId('tenant-imports-rules')).toHaveTextContent(
      "the archive's values are only pre-selected",
    );
  });
});

describe('AdminTenantImportsPage — preview, confirmation and start (F-17)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    vi.clearAllMocks();
    sessionStorage.clear();
    listPlans.mockResolvedValue([DEFAULT_PLAN, PLAN]);
    listProviders.mockResolvedValue([{ provider: 'local' }]);
    listImports.mockResolvedValue([]);
    confirmImport.mockResolvedValue(preview(true));
    startImport.mockResolvedValue(
      preview(true, { status: 'queued', plan_key: null, started_by_user_key: 'user-1' }),
    );
  });
  afterEach(() => {
    cleanup();
    sessionStorage.clear();
    vi.useRealTimers();
  });

  it('shows the preview once polling finds the pre-check done — origin, signature and members; nothing is founded yet (acceptance-1)', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    getImport
      .mockResolvedValueOnce(importRecord({ status: 'validating', verified: null }))
      .mockResolvedValue(preview(true, { verified: false }));
    await renderPage('/admin/tenant-imports?import=imp-1');

    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent(
      'Wird geprüft',
    );
    expect(screen.queryByTestId('tenant-import-preflight')).toBeNull();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS);
    });

    const panel = await screen.findByTestId('tenant-import-preflight');
    expect(screen.getByTestId('tenant-import-status-chip')).toHaveTextContent('Wartet auf Start');
    expect(screen.getByTestId('tenant-import-origin')).toHaveTextContent(
      'Gemeinschaftsgarten Nord (Kurzname nord)',
    );
    expect(screen.getByTestId('tenant-import-verified')).toHaveTextContent('Nicht verifiziert');
    expect(panel).toHaveTextContent('Noch ist kein Garten angelegt');
    expect(screen.getByTestId('tenant-import-member-count')).toHaveTextContent(
      'Das Archiv enthält 3 Mitglieder.',
    );
    expect(screen.getByTestId('member-mapping-row-old-anna')).toHaveTextContent('Anna Beet');
    expect(screen.getByTestId('member-mapping-previous-old-anna')).toHaveTextContent(
      'Bisher: Leitung · Verwaltung',
    );
    expect(screen.getByTestId('member-mapping-previous-old-ben')).toHaveTextContent(
      'Bisher: Gärtner · Technik',
    );
    expect(screen.getByTestId('member-mapping-row-old-cem')).toHaveTextContent(
      'Mitglied ohne Anzeigenamen',
    );
    expect(screen.getByTestId('tenant-import-confirmed-until')).toHaveTextContent(
      'Deine Bestätigung gilt bis',
    );
    expect(startImport).not.toHaveBeenCalled();
    // A poll the admin did not cause moves no focus.
    expect(screen.getByTestId('tenant-import-status-title')).not.toHaveFocus();
  });

  it('without an own confirmation shows the count but no names, and confirms against the target the record names — not a file (acceptance-3)', async () => {
    // A federated-only account confirms with an e-mailed code, bound to the record's target.
    listProviders.mockResolvedValue([{ provider: 'github' }]);
    await renderPreview(preview(false));

    expect(screen.getByTestId('tenant-import-member-count')).toHaveTextContent('3 Mitglieder');
    expect(screen.queryByText('Anna Beet')).toBeNull();
    expect(screen.queryByTestId('member-mapping-list')).toBeNull();
    expect(screen.getByTestId('tenant-import-confirm-needed')).toHaveTextContent(
      'gilt eine Stunde und nur für dich',
    );

    await userEvent.click(screen.getByTestId('tenant-import-confirm-open'));
    const dialog = await screen.findByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-dialog`);
    expect(dialog).toHaveTextContent('„Gemeinschaftsgarten Nord“');
    await userEvent.click(
      await within(dialog).findByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-send-code`),
    );
    await waitFor(() =>
      expect(requestStepUpCode).toHaveBeenCalledWith('tenant_import', RECORD_TARGET),
    );

    const codeInput = within(dialog)
      .getByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-code`)
      .querySelector('input') as HTMLInputElement;
    await userEvent.type(codeInput, '123456');
    await userEvent.click(within(dialog).getByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-confirm`));

    await waitFor(() =>
      expect(confirmImport).toHaveBeenCalledWith('imp-1', { step_up_code: '123456' }),
    );
    expect(await screen.findByText('Anna Beet')).toBeInTheDocument();
    expect(screen.getByTestId('tenant-import-confirmed-until')).toBeInTheDocument();
    // The focus goes to the list the confirmation opened.
    await waitFor(() => expect(screen.getByTestId('tenant-import-members-title')).toHaveFocus());
    expect(requestImport).not.toHaveBeenCalled();
  });

  it('pre-fills one row per member with the archive’s role and scopes pre-selected (acceptance-5)', async () => {
    await renderPreview(preview(true));

    expect(
      within(screen.getByTestId('form-field-members.0.role')).getByRole('combobox'),
    ).toHaveTextContent('Leitung');
    expect(
      within(screen.getByTestId('form-field-members.1.role')).getByRole('combobox'),
    ).toHaveTextContent('Gärtner');
    expect(
      within(screen.getByTestId('form-field-members.2.role')).getByRole('combobox'),
    ).toHaveTextContent('Betrachter');
    expect(fieldInput('members.0.management')).toBeChecked();
    expect(fieldInput('members.0.technical')).not.toBeChecked();
    expect(fieldInput('members.1.technical')).toBeChecked();
    expect(fieldInput('members.0.email')).toHaveValue('');
  });

  it('marks every member without an address as pseudonymised before the start (acceptance-5)', async () => {
    await renderPreview(preview(true));

    for (const key of ['old-anna', 'old-ben', 'old-cem']) {
      expect(screen.getByTestId(`member-mapping-state-${key}`)).toHaveTextContent(
        'Wird pseudonymisiert',
      );
    }
    await userEvent.type(fieldInput('members.0.email'), 'anna@example.org');
    expect(screen.getByTestId('member-mapping-state-old-anna')).toHaveTextContent(
      'Wird übernommen',
    );
    expect(screen.getByTestId('member-mapping-state-old-ben')).toHaveTextContent(
      'Wird pseudonymisiert',
    );
    expect(screen.getByTestId('tenant-import-mapping-summary')).toHaveTextContent(
      'Übernommen werden 1 von 3 Mitgliedern, pseudonymisiert 2.',
    );
  });

  it('starts with the roles and scopes from the form and the chosen plan, sending only mapped rows', async () => {
    await renderPreview(preview(true));

    await userEvent.type(fieldInput('members.0.email'), ' Anna@Example.org ');
    await userEvent.type(fieldInput('members.1.email'), 'ben@example.org');
    // The admin confirms other values than the archive's.
    await selectOption('members.1.role', 'lead');
    await userEvent.click(fieldInput('members.1.technical'));
    await userEvent.click(fieldInput('members.1.management'));
    await selectOption('plan_key', 'community');
    await clickStart();

    await waitFor(() => expect(startImport).toHaveBeenCalledTimes(1));
    expect(startImport).toHaveBeenCalledWith('imp-1', {
      member_mapping: {
        'old-anna': { email: 'Anna@Example.org', role: 'lead', admin_scopes: ['management'] },
        'old-ben': { email: 'ben@example.org', role: 'lead', admin_scopes: ['management'] },
      },
      plan_key: 'community',
    });
    expect(requestImport).not.toHaveBeenCalled();
    // The record the start answered with is shown at once, and the focus follows it (SCR-003).
    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent('Gestartet');
    expect(screen.queryByTestId('tenant-import-preflight')).toBeNull();
    expect(screen.getByTestId('tenant-import-status-title')).toHaveFocus();
  });

  it('sends no plan for the default and an empty mapping when nobody is mapped', async () => {
    await renderPreview(preview(true));
    await clickStart();

    await waitFor(() => expect(startImport).toHaveBeenCalled());
    expect(startImport.mock.calls[0][1]).toEqual({ member_mapping: {} });
  });

  it('refuses a second row with the same account before anything is sent', async () => {
    await renderPreview(preview(true));
    await userEvent.type(fieldInput('members.0.email'), 'same@example.org');
    await userEvent.type(fieldInput('members.1.email'), 'SAME@example.org');
    await clickStart();

    expect(await screen.findByTestId('form-field-members.1.email')).toHaveTextContent(
      'schon einem anderen Mitglied zugeordnet',
    );
    expect(startImport).not.toHaveBeenCalled();
  });

  it('marks exactly the rows the server could not resolve (422 IMPORT_MEMBER_NOT_FOUND) and keeps the record startable', async () => {
    startImport.mockRejectedValueOnce(
      apiError(422, {
        error_code: 'IMPORT_MEMBER_NOT_FOUND',
        message: 'Each mapped address must be an existing, active account.',
        details: [{ field: 'archive', reason: 'old-ben', code: 'IMPORT_MEMBER_NOT_FOUND' }],
      }),
    );
    await renderPreview(preview(true));
    await userEvent.type(fieldInput('members.0.email'), 'anna@example.org');
    await userEvent.type(fieldInput('members.1.email'), 'nobody@example.org');
    await clickStart();

    const refusal = await screen.findByTestId('tenant-import-start-refusal');
    expect(refusal).toHaveTextContent('es wurde kein Garten angelegt');
    expect(refusal).toHaveTextContent('Die betroffenen Zeilen sind markiert.');
    expect(screen.getByTestId('form-field-members.1.email')).toHaveTextContent(
      'kein aktives Konto',
    );
    expect(screen.getByTestId('form-field-members.0.email')).not.toHaveTextContent(
      'kein aktives Konto',
    );
    // The focus goes to the first refused row.
    expect(fieldInput('members.1.email')).toHaveFocus();

    // Corrected, the same record starts — no new upload.
    await userEvent.clear(fieldInput('members.1.email'));
    await userEvent.type(fieldInput('members.1.email'), 'ben@example.org');
    await clickStart();
    await waitFor(() => expect(startImport).toHaveBeenCalledTimes(2));
    expect(requestImport).not.toHaveBeenCalled();
  });

  it.each([
    ['MEMBER_LIMIT_REACHED', 422, 'weniger Mitglieder zu'],
    ['VALIDATION_ERROR', 422, 'Der Plan existiert nicht (mehr)'],
    ['IMPORT_NOT_STARTABLE', 409, 'wartet nicht (mehr) auf seinen Start'],
  ])('shows the start refusal %s with its text', async (code, status, text) => {
    startImport.mockRejectedValueOnce(apiError(status, { error_code: code }));
    await renderPreview(preview(true));
    await clickStart();

    expect(await screen.findByTestId('tenant-import-start-refusal')).toHaveTextContent(text);
  });

  it('explains a start refusal in English as well', async () => {
    await i18n.changeLanguage('en');
    startImport.mockRejectedValueOnce(apiError(422, { error_code: 'MEMBER_LIMIT_REACHED' }));
    await renderPreview(preview(true));
    await clickStart();

    const refusal = await screen.findByTestId('tenant-import-start-refusal');
    expect(refusal).toHaveTextContent('Start refused — no garden was created');
    expect(refusal).toHaveTextContent('admits fewer members than you map');
    expect(screen.getByTestId('member-mapping-state-old-anna')).toHaveTextContent(
      'Will be pseudonymised',
    );
  });

  it('opens the confirmation on 401 IMPORT_CONFIRMATION_REQUIRED instead of signing out, then starts with the same entries', async () => {
    startImport
      .mockRejectedValueOnce(
        apiError(401, {
          error_code: 'IMPORT_CONFIRMATION_REQUIRED',
          message: 'Confirm this archive with your step-up first.',
        }),
      )
      .mockResolvedValueOnce(preview(true, { status: 'queued' }));
    await renderPreview(preview(true));
    await userEvent.type(fieldInput('members.0.email'), 'anna@example.org');
    await clickStart();

    const dialog = await screen.findByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-dialog`);
    expect(dialog).toHaveTextContent('Deine Bestätigung dieses Archivs ist abgelaufen');
    // That the 401 neither refreshes nor signs out is pinned in `test/auth/AuthProvider.test.tsx`
    // (this page test mocks the endpoint module, so no interceptor runs here).
    expect(screen.queryByTestId('tenant-import-start-refusal')).toBeNull();
    // A fresh sign-in would leave the page: the dialog says the entries are lost then, and the
    // browser's leave warning stays armed while it is open (operator decision, variant A).
    expect(within(dialog).getByTestId('tenant-import-confirm-leaves-page')).toHaveTextContent(
      'der Import startet nicht von selbst',
    );
    const leave = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(leave);
    expect(leave.defaultPrevented).toBe(true);

    await confirmWithPassword(TENANT_IMPORT_CONFIRM_SURFACE);
    await waitFor(() =>
      expect(confirmImport).toHaveBeenCalledWith('imp-1', { current_password: PASSWORD }),
    );
    await waitFor(() => expect(startImport).toHaveBeenCalledTimes(2));
    expect(startImport.mock.calls[1][1]).toEqual(startImport.mock.calls[0][1]);
    expect(startImport.mock.calls[1][1].member_mapping['old-anna'].email).toBe('anna@example.org');
    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent('Gestartet');
    await waitFor(() => expect(screen.getByTestId('tenant-import-status-title')).toHaveFocus());
  });

  it('back from a fresh sign-in reopens the confirmation, starts nothing and asks for the addresses again (SCR-002)', async () => {
    saveStepUpResume({
      surface: TENANT_IMPORT_CONFIRM_SURFACE,
      action: 'tenant_import',
      target: RECORD_TARGET,
      returnPath: '/admin/tenant-imports?import=imp-1',
    });
    storePendingStepUpToken('reauth-token', 'tenant_import', RECORD_TARGET);
    listProviders.mockResolvedValue([{ provider: 'oidc', provider_key: 'kc' }]);
    await renderPreview(preview(false));

    const dialog = await screen.findByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-dialog`);
    expect(within(dialog).getByTestId('tenant-import-confirm-resumed')).toHaveTextContent(
      'gib die E-Mail-Adressen danach neu ein',
    );
    expect(
      await within(dialog).findByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-reauth-done`),
    ).toBeInTheDocument();
    await userEvent.click(within(dialog).getByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-confirm`));

    await waitFor(() =>
      expect(confirmImport).toHaveBeenCalledWith('imp-1', { step_up_token: 'reauth-token' }),
    );
    expect(await screen.findByText('Anna Beet')).toBeInTheDocument();
    expect(fieldInput('members.0.email')).toHaveValue('');
    expect(startImport).not.toHaveBeenCalled();
    // Nothing of a mapping was ever kept in the browser's storage.
    const stored = [sessionStorage, localStorage].flatMap((storage) =>
      Object.keys(storage).map((key) => storage.getItem(key) ?? ''),
    );
    expect(stored.some((value) => value.includes('@'))).toBe(false);
  });

  it('drops a refusal once the record moves on, so it does not return when the record waits again (SCR-001)', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    startImport.mockRejectedValueOnce(
      apiError(409, {
        error_code: 'IMPORT_NOT_STARTABLE',
        details: [{ field: 'status', reason: 'queued', code: 'IMPORT_NOT_STARTABLE' }],
      }),
    );
    await renderPreview(preview(true));
    const readsBefore = getImport.mock.calls.length;
    // Another admin started it meanwhile: the reload after the 409 finds it queued.
    getImport.mockResolvedValue(preview(true, { status: 'queued' }));
    await clickStart();

    await waitFor(() => expect(getImport.mock.calls.length).toBeGreaterThan(readsBefore));
    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent('Gestartet');
    expect(screen.queryByTestId('tenant-import-start-refusal')).toBeNull();

    // That run fails; the record waits for its start again.
    getImport.mockResolvedValue(preview(true, { failure_reason: 'IMPORT_FAILED' }));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS);
    });
    expect(await screen.findByTestId('tenant-import-preflight')).toBeInTheDocument();
    expect(screen.queryByTestId('tenant-import-start-refusal')).toBeNull();
  });

  it('hides the card at once when the mapping is untouched (SCR-004)', async () => {
    const { router } = await renderPreview(preview(true));
    await userEvent.click(screen.getByTestId('tenant-import-dismiss'));

    await waitFor(() => expect(screen.queryByTestId('tenant-import-status-card')).toBeNull());
    expect(screen.queryByTestId('confirm-dialog')).toBeNull();
    await waitFor(() => expect(router.state.location.search).toBe(''));
  });

  it('asks before hiding the card with an edited mapping, and asks only once (SCR-004)', async () => {
    const { router } = await renderPreview(preview(true));
    await userEvent.type(fieldInput('members.0.email'), 'anna@example.org');

    await userEvent.click(screen.getByTestId('tenant-import-dismiss'));
    let question = await screen.findByTestId('confirm-dialog');
    expect(question).toHaveTextContent('geht beim Ausblenden verloren');
    await userEvent.click(within(question).getByTestId('confirm-dialog-cancel'));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).toBeNull());
    expect(fieldInput('members.0.email')).toHaveValue('anna@example.org');

    await userEvent.click(screen.getByTestId('tenant-import-dismiss'));
    question = await screen.findByTestId('confirm-dialog');
    await userEvent.click(within(question).getByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(screen.queryByTestId('tenant-import-status-card')).toBeNull());
    await waitFor(() => expect(router.state.location.search).toBe(''));
    // No second question from the unsaved-changes guard for the URL update.
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).toBeNull());
  });

  it('keeps a refused confirmation inside its dialog', async () => {
    confirmImport.mockRejectedValueOnce(
      apiError(401, { error_code: 'UNAUTHORIZED', message: 'Current password is incorrect.' }),
    );
    await renderPreview(preview(false));
    await userEvent.click(screen.getByTestId('tenant-import-confirm-open'));
    const dialog = await confirmWithPassword(TENANT_IMPORT_CONFIRM_SURFACE);

    expect(
      await within(dialog).findByTestId(`${TENANT_IMPORT_CONFIRM_SURFACE}-error`),
    ).toBeInTheDocument();
    expect(screen.queryByText('Anna Beet')).toBeNull();
  });

  it('after a failed run shows the failure and starts the same record again without a new upload (acceptance-6)', async () => {
    await renderPreview(
      preview(true, {
        failure_reason: 'PHOTO_QUOTA_EXCEEDED',
        started_by_user_key: 'user-1',
        started_at: '2026-10-12T08:20:00Z',
      }),
    );

    const failure = screen.getByTestId('tenant-import-last-run-failed');
    expect(failure).toHaveTextContent('Der letzte Start ist gescheitert');
    expect(failure).toHaveTextContent('Fotos je Pflanze');
    await selectOption('plan_key', 'community');
    await clickStart();

    await waitFor(() => expect(startImport).toHaveBeenCalledTimes(1));
    expect(startImport.mock.calls[0][1]).toEqual({ member_mapping: {}, plan_key: 'community' });
    expect(requestImport).not.toHaveBeenCalled();
  });

  it('keeps the entries across a run that fails and returns the record to awaiting_start', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    getImport.mockResolvedValue(preview(true));
    await renderPage('/admin/tenant-imports?import=imp-1');
    await screen.findByTestId('tenant-import-preflight');
    await userEvent.type(fieldInput('members.0.email'), 'anna@example.org');
    await clickStart();
    expect(await screen.findByTestId('tenant-import-status-chip')).toHaveTextContent('Gestartet');

    getImport.mockResolvedValue(preview(true, { failure_reason: 'IMPORT_FAILED' }));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_POLL_MS);
    });

    expect(await screen.findByTestId('tenant-import-last-run-failed')).toBeInTheDocument();
    expect(fieldInput('members.0.email')).toHaveValue('anna@example.org');
  });

  it('offers the default plan and marks the installation’s default plan in the list', async () => {
    await renderPreview(preview(true));
    fireEvent.mouseDown(within(screen.getByTestId('form-field-plan_key')).getByRole('combobox'));
    expect(await screen.findByTestId('form-option-plan_key-standard')).toHaveTextContent(
      'Standard (Standard)',
    );
    expect(screen.getByTestId('form-option-plan_key-__default__')).toHaveTextContent(
      'Standard-Plan der Installation',
    );
  });

  it('says so when the plans cannot be read', async () => {
    listPlans.mockRejectedValue(new Error('offline'));
    await renderPreview(preview(true));
    expect(await screen.findByText(/Die Pläne konnten nicht geladen werden/)).toBeInTheDocument();
  });
});

/** One entry of the import list (F-33) — the server never sends member names. */
function listEntry(overrides: Partial<TenantImportListEntry> = {}): TenantImportListEntry {
  return {
    key: 'imp-1',
    status: 'completed',
    phase: null,
    verified: true,
    requested_at: '2026-10-12T08:00:00Z',
    started_at: '2026-10-12T08:20:00Z',
    completed_at: '2026-10-12T08:30:00Z',
    source_name: 'Gemeinschaftsgarten Nord',
    source_slug: 'nord',
    target_tenant_key: 't-new',
    target_tenant_name: 'Gemeinschaftsgarten Nord',
    target_tenant_slug: 'nord-2',
    requested_by_user_key: 'user-1',
    requested_by_name: 'Paula Admin',
    started_by_user_key: 'user-2',
    started_by_name: 'Sami Admin',
    failure_reason: null,
    failure_entries: [],
    ...overrides,
  };
}

describe('AdminTenantImportsPage — the import list (F-33)', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    vi.clearAllMocks();
    sessionStorage.clear();
    listPlans.mockResolvedValue([DEFAULT_PLAN, PLAN]);
    listProviders.mockResolvedValue([{ provider: 'local' }]);
    getImport.mockResolvedValue(importRecord());
    listImports.mockResolvedValue([]);
  });
  afterEach(() => {
    cleanup();
    sessionStorage.clear();
    vi.useRealTimers();
  });

  it('lists date, source, target garden, both admins and the state of every import (acceptance-1)', async () => {
    listImports.mockResolvedValue([listEntry()]);
    await renderPage();

    const row = await screen.findByTestId('tenant-import-row-imp-1');
    expect(listImports).toHaveBeenCalledWith(0, 50);
    const list = screen.getByTestId('tenant-import-list');
    expect(row).toHaveTextContent('12.10.2026');
    expect(list).toHaveTextContent('Gemeinschaftsgarten Nord');
    expect(list).toHaveTextContent('nord');
    expect(list).toHaveTextContent('nord-2');
    expect(screen.getByTestId('tenant-import-list-admins-imp-1')).toHaveTextContent(
      'Hochgeladen von Paula Admin',
    );
    expect(screen.getByTestId('tenant-import-list-admins-imp-1')).toHaveTextContent(
      'Gestartet von Sami Admin',
    );
    expect(screen.getByTestId('tenant-import-list-status-imp-1')).toHaveTextContent(
      'Abgeschlossen',
    );
    expect(list).toHaveTextContent('24 Stunden ab dem Upload startbar');
    expect(list).toHaveTextContent('30 Tage nach seinem Ende');
  });

  it('shows no member name in the list, even while the followed record shows them (acceptance-1)', async () => {
    listImports.mockResolvedValue([
      listEntry({ status: 'awaiting_start', started_by_user_key: null }),
    ]);
    await renderPreview(preview(true));
    await screen.findByTestId('tenant-import-row-imp-1');

    // The card above shows the names to the confirmed admin; the list below never does.
    expect(screen.getByTestId('tenant-import-preflight')).toHaveTextContent('Anna Beet');
    const list = screen.getByTestId('tenant-import-list');
    expect(list).not.toHaveTextContent('Anna Beet');
    expect(list).not.toHaveTextContent('Ben Kraut');
    expect(within(list).queryByText(/Gestartet von/)).toBeNull();
  });

  it('lists a pre-check that failed on the archive with its code and the entries it names (acceptance-2)', async () => {
    listImports.mockResolvedValue([
      listEntry({
        status: 'failed',
        started_by_user_key: null,
        started_by_name: null,
        target_tenant_key: null,
        target_tenant_name: null,
        target_tenant_slug: null,
        failure_reason: 'IMPORT_DOCUMENT_INVALID',
        failure_entries: [
          'plant_instances/p1: planted_on',
          'plant_instances/p2: planted_on',
          'locations/l1: area_m2',
          'locations/l2: area_m2',
          'sites/s1: name',
        ],
      }),
    ]);
    await renderPage();

    expect(await screen.findByTestId('tenant-import-list-status-imp-1')).toHaveTextContent(
      'Gescheitert',
    );
    const failure = screen.getByTestId('tenant-import-list-failure-imp-1');
    expect(failure).toHaveTextContent('IMPORT_DOCUMENT_INVALID');
    expect(failure).toHaveTextContent('plant_instances/p1: planted_on');
    expect(failure).toHaveTextContent('locations/l1: area_m2');
    expect(failure).not.toHaveTextContent('locations/l2: area_m2');
    expect(failure).toHaveTextContent('+2 weitere Einträge');
  });

  it('shows the entries of a refusal in the list as on the card, and how many more there are (F-57)', async () => {
    const kept = ['Rosa mea', 'Rosa alba', 'Rosa canina', 'Rosa gallica'];
    listImports.mockResolvedValue([
      listEntry({
        status: 'failed',
        failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
        failure_entries: ['cultivars/48213', ...kept.map((name) => `species/${name}`)],
        failure_entries_total: 250,
        catalogue_refusals: [
          { catalogue: 'cultivars', name: '48213', reason: 'missing', named: false },
          ...kept.map((name) => ({
            catalogue: 'species',
            name,
            reason: 'missing' as const,
            affected_records: 2,
          })),
        ],
      }),
    ]);
    await renderPage();

    const failure = await screen.findByTestId('tenant-import-list-failure-imp-1');
    expect(
      within(failure)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'Sorte: 1 Eintrag ohne Namen – fehlt hier',
      'Art „Rosa mea“ – fehlt hier · 2 Datensätze betroffen',
      'Art „Rosa alba“ – fehlt hier · 2 Datensätze betroffen',
      '+247 weitere Einträge',
    ]);
    expect(failure).toHaveTextContent('Es wurde nichts übernommen.');
  });

  it('counts what the list leaves out from the entries it shows (F-57)', async () => {
    listImports.mockResolvedValue([
      listEntry({
        status: 'failed',
        failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
        failure_entries: ['pests/A', 'pests/B', 'pests/C'],
        failure_entries_total: 5,
        catalogue_refusals: ['A', 'B'].map((name) => ({
          catalogue: 'pests',
          name,
          reason: 'missing' as const,
        })),
      }),
    ]);
    await renderPage();

    const failure = await screen.findByTestId('tenant-import-list-failure-imp-1');
    expect(failure).toHaveTextContent('+3 weitere Einträge');
  });

  it('shows the phase of a running import and reads the list again until it ends (acceptance-3)', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    listImports
      .mockResolvedValueOnce([
        listEntry({ status: 'running', phase: 'validating', completed_at: null }),
      ])
      .mockResolvedValueOnce([
        listEntry({ status: 'running', phase: 'writing', completed_at: null }),
      ])
      .mockResolvedValueOnce([
        listEntry({ status: 'running', phase: 'readings', completed_at: null }),
      ])
      .mockResolvedValue([listEntry()]);
    await renderPage();

    expect(await screen.findByTestId('tenant-import-list-phase-imp-1')).toHaveTextContent(
      'Phase: Archiv prüfen',
    );
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_LIST_POLL_MS);
    });
    await waitFor(() =>
      expect(screen.getByTestId('tenant-import-list-phase-imp-1')).toHaveTextContent(
        'Phase: Datensätze schreiben',
      ),
    );
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_LIST_POLL_MS);
    });
    // F-16 acceptance-7: while the readings are written and their hourly and daily values built.
    await waitFor(() =>
      expect(screen.getByTestId('tenant-import-list-phase-imp-1')).toHaveTextContent(
        'Phase: Messwerte',
      ),
    );
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_LIST_POLL_MS);
    });
    await waitFor(() =>
      expect(screen.getByTestId('tenant-import-list-status-imp-1')).toHaveTextContent(
        'Abgeschlossen',
      ),
    );
    expect(screen.queryByTestId('tenant-import-list-phase-imp-1')).toBeNull();
    const reads = listImports.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(TENANT_IMPORT_LIST_POLL_MS * 2);
    });
    expect(listImports.mock.calls.length).toBe(reads); // nothing on its way: no more reads
  });

  it('shows an expired pre-check as expired, with the failure of its last start (acceptance-4)', async () => {
    listImports.mockResolvedValue([
      listEntry({ status: 'expired', failure_reason: 'IMPORT_FAILED', target_tenant_key: null }),
    ]);
    await renderPage();

    expect(await screen.findByTestId('tenant-import-list-status-imp-1')).toHaveTextContent(
      'Abgelaufen',
    );
    expect(screen.getByTestId('tenant-import-list-failure-imp-1')).toHaveTextContent(
      'Fehler des letzten Starts',
    );
  });

  it('opens an entry in the status card and follows it in the URL', async () => {
    listImports.mockResolvedValue([listEntry({ key: 'imp-7', status: 'expired' })]);
    getImport.mockResolvedValue(importRecord({ key: 'imp-7', status: 'expired' }));
    const { router } = await renderPage();

    await userEvent.click(await screen.findByTestId('tenant-import-open-imp-7'));

    expect(await screen.findByTestId('tenant-import-expired')).toHaveTextContent(
      'Vorprüfung abgelaufen',
    );
    expect(getImport).toHaveBeenCalledWith('imp-7');
    await waitFor(() => expect(router.state.location.search).toBe('?import=imp-7'));
  });

  it('asks before opening another entry while the mapping is edited, and stays on cancel', async () => {
    listImports.mockResolvedValue([listEntry({ key: 'imp-2', status: 'failed' })]);
    await renderPreview(preview(true));
    await userEvent.type(fieldInput('members.0.email'), 'anna@example.org');

    await userEvent.click(await screen.findByTestId('tenant-import-open-imp-2'));
    let question = await screen.findByTestId('confirm-dialog');
    await userEvent.click(within(question).getByTestId('confirm-dialog-cancel'));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).toBeNull());
    expect(fieldInput('members.0.email')).toHaveValue('anna@example.org');
    expect(getImport).not.toHaveBeenCalledWith('imp-2');

    getImport.mockResolvedValue(importRecord({ key: 'imp-2', status: 'failed' }));
    await userEvent.click(screen.getByTestId('tenant-import-open-imp-2'));
    question = await screen.findByTestId('confirm-dialog');
    await userEvent.click(within(question).getByTestId('confirm-dialog-confirm'));

    await waitFor(() => expect(getImport).toHaveBeenCalledWith('imp-2'));
    expect(screen.queryByTestId('tenant-import-preflight')).toBeNull();
  });

  it('says so when the list cannot be read, and reads it again on request', async () => {
    listImports.mockRejectedValueOnce(new Error('network')).mockResolvedValue([listEntry()]);
    await renderPage();

    expect(await screen.findByTestId('tenant-import-list-error')).toHaveTextContent(
      'konnte nicht geladen werden',
    );
    await userEvent.click(screen.getByTestId('tenant-import-list-retry'));
    expect(await screen.findByTestId('tenant-import-row-imp-1')).toBeInTheDocument();
  });

  it('offers older entries when a page is full', async () => {
    const page = Array.from({ length: 50 }, (_, i) => listEntry({ key: `imp-${i}` }));
    listImports
      .mockResolvedValueOnce(page)
      .mockResolvedValue([...page, listEntry({ key: 'imp-old' })]);
    await renderPage();

    await userEvent.click(await screen.findByTestId('tenant-import-list-more'));

    expect(await screen.findByTestId('tenant-import-row-imp-old')).toBeInTheDocument();
    expect(listImports).toHaveBeenLastCalledWith(0, 100);
    expect(screen.queryByTestId('tenant-import-list-more')).toBeNull();
  });

  it('reads in English', async () => {
    await i18n.changeLanguage('en');
    listImports.mockResolvedValue([listEntry({ status: 'expired' })]);
    await renderPage();

    expect(await screen.findByTestId('tenant-import-list-status-imp-1')).toHaveTextContent(
      'Expired',
    );
    expect(screen.getByTestId('tenant-import-list')).toHaveTextContent(
      'Previous pre-checks and imports',
    );
    expect(screen.getByTestId('tenant-import-list-admins-imp-1')).toHaveTextContent(
      'Uploaded by Paula Admin',
    );
  });
});
