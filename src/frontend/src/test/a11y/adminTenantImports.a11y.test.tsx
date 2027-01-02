/**
 * Axe pass for the tenant import page (REQ-056 §8.4 / §15, #2138, #1094).
 *
 * Scanned in the states a platform admin reaches: the upload form with a chosen archive, the step-up
 * confirmation, a refusal with its entries, the pre-check preview without and with an own
 * confirmation (F-17: member rows, plan, start) and its confirmation dialog, and a completed import
 * with its report.
 * Dialogs render into a portal, so the container is `document.body`; the element floor stops a scan
 * of a loading skeleton or an empty portal from counting.
 */

import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import i18n from 'i18next';
import { ApiError } from '@/api/errors';
import type { ApiErrorResponse, TenantImport } from '@/api/types';
import AdminTenantImportsPage from '@/pages/admin/AdminTenantImportsPage';
import { createTestStore, authState, renderWithProviders } from '@/test/helpers';
import { expectNoA11yViolations } from './expectNoA11yViolations';

vi.mock('@/api/endpoints/adminTenantImports', () => ({
  requestTenantImport: vi.fn(),
  getTenantImport: vi.fn(),
  confirmTenantImport: vi.fn(),
  startTenantImport: vi.fn(),
  generateImportCarePlans: vi.fn(),
  listTenantImports: vi.fn().mockResolvedValue([]),
  TENANT_IMPORT_LIST_PAGE_SIZE: 50,
}));
vi.mock('@/api/endpoints/adminPlans', () => ({
  listPlans: vi.fn().mockResolvedValue([]),
  createPlan: vi.fn(),
  updatePlan: vi.fn(),
  deletePlan: vi.fn(),
}));
vi.mock('@/api/endpoints/auth', async () => ({
  ...(await vi.importActual<typeof import('@/api/endpoints/auth')>('@/api/endpoints/auth')),
  listProviders: vi.fn().mockResolvedValue([{ provider: 'local' }]),
}));

const api = await import('@/api/endpoints/adminTenantImports');

const COMPLETED: TenantImport = {
  key: 'imp-1',
  status: 'completed',
  source_format: 'kamerplanter-tenant-export/2',
  target_tenant_key: 't-new',
  plan_key: null,
  verified: false,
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
  report: { plant_instances: 4, sites: 1 },
  failure_reason: null,
  failure_entries: [],
  missing_catalog_entries: [],
  requested_at: '2026-10-12T08:00:00Z',
  completed_at: '2026-10-12T08:05:00Z',
};

async function renderPage(route = '/admin/tenant-imports') {
  renderWithProviders(<AdminTenantImportsPage />, {
    store: createTestStore(authState({ platformAdmin: true })),
    route,
  });
  await screen.findByTestId('tenant-import-admin-page');
}

async function fillForm() {
  await userEvent.upload(
    screen.getByTestId('tenant-import-file-input'),
    new File(['zip'], 'garten.zip', { type: 'application/zip' }),
  );
  await waitFor(() => expect(screen.queryByTestId('tenant-import-hashing')).toBeNull());
}

function preview(confirmed: boolean): TenantImport {
  return {
    ...COMPLETED,
    status: 'awaiting_start',
    target_tenant_key: null,
    report: {},
    completed_at: null,
    // The API shows the origin only with an own confirmation (F-17 review SEC-002).
    source_name: confirmed ? 'Gemeinschaftsgarten Nord' : null,
    source_slug: confirmed ? 'nord' : null,
    member_count: 2,
    members_visible: confirmed,
    confirmed_until: confirmed ? '2026-10-12T09:00:00Z' : null,
    members: confirmed
      ? [
          {
            user_key: 'old-anna',
            display_name: 'Anna',
            role: 'lead',
            admin_scopes: ['management'],
          },
          { user_key: 'old-ben', display_name: null, role: 'grower', admin_scopes: [] },
        ]
      : [],
  };
}

function uploadButton(): HTMLElement {
  return within(screen.getByTestId('tenant-import-upload-form')).getByTestId('form-submit-button');
}

describe('tenant import page a11y', () => {
  beforeEach(() => i18n.changeLanguage('de'));

  it('the upload form with an archive has no critical axe violations', async () => {
    await renderPage();
    await fillForm();
    // The upload form alone (F-17 moved mapping and plan into the preview): a smaller floor.
    await expectNoA11yViolations(document.body, { minElements: 30 });
  });

  it('the step-up confirmation has no critical axe violations', async () => {
    await renderPage();
    await fillForm();
    await userEvent.click(uploadButton());
    await screen.findByTestId('tenant-import-dialog');
    await expectNoA11yViolations(document.body, { minElements: 45 });
  });

  it('a refusal with its entries has no critical axe violations', async () => {
    (api.requestTenantImport as ReturnType<typeof vi.fn>).mockRejectedValue(
      new ApiError(
        {
          error_id: 'e',
          error_code: 'IMPORT_MISSING_CATALOG_ENTRIES',
          message: 'x',
          details: [
            { field: 'archive', reason: 'species/abc', code: 'IMPORT_MISSING_CATALOG_ENTRIES' },
          ],
          timestamp: '',
          path: '/',
          method: 'POST',
        } as ApiErrorResponse,
        422,
      ),
    );
    await renderPage();
    await fillForm();
    await userEvent.click(uploadButton());
    const dialog = await screen.findByTestId('tenant-import-dialog');
    await userEvent.type(dialog.querySelector('input[type="password"]') as HTMLInputElement, 'pw');
    await userEvent.click(screen.getByTestId('tenant-import-confirm'));
    await screen.findByTestId('tenant-import-refusal');
    await waitFor(() => expect(screen.queryByTestId('tenant-import-dialog')).toBeNull());
    await expectNoA11yViolations(document.body, { minElements: 40 });
  });

  it('a refused import with its reasons and generated care plans has no critical axe violations (F-57)', async () => {
    (api.getTenantImport as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...COMPLETED,
      status: 'failed',
      target_tenant_key: null,
      report: {},
      failure_reason: 'IMPORT_MISSING_CATALOG_ENTRIES',
      failure_entries: ['pests/Aphis fabae', 'task_templates/Tomate / Ausgeizen'],
      failure_entries_total: 250,
      catalogue_refusals: [
        { catalogue: 'pests', name: 'Aphis fabae', reason: 'ambiguous', affected_records: 2 },
        {
          catalogue: 'task_templates',
          name: 'Tomate / Ausgeizen',
          reason: 'missing',
          affected_records: 3,
          care_plan: 'Tomate',
        },
      ],
    });
    (api.generateImportCarePlans as ReturnType<typeof vi.fn>).mockResolvedValue([
      { name: 'Tomate', outcome: 'created' },
    ]);
    await renderPage('/admin/tenant-imports?import=imp-1');
    await userEvent.click(await screen.findByTestId('tenant-import-generate-care-plans'));
    await screen.findByTestId('tenant-import-care-plan-results');
    await expectNoA11yViolations(document.body, { minElements: 60 });
  });

  it('the preview without an own confirmation has no critical axe violations', async () => {
    (api.getTenantImport as ReturnType<typeof vi.fn>).mockResolvedValue(preview(false));
    await renderPage('/admin/tenant-imports?import=imp-1');
    await screen.findByTestId('tenant-import-confirm-needed');
    await expectNoA11yViolations(document.body, { minElements: 60 });
  });

  it('the preview that names links of the past has no critical axe violations (#3510)', async () => {
    (api.getTenantImport as ReturnType<typeof vi.fn>).mockResolvedValue({
      ...preview(false),
      emptied_catalogue_entries: [
        { catalogue: 'nutrient_plans', name: 'Coco', reason: 'missing', affected_records: 3 },
      ],
      emptied_catalogue_entries_total: 1,
      emptied_records: 3,
    });
    await renderPage('/admin/tenant-imports?import=imp-1');
    await screen.findByTestId('tenant-import-emptied-links');
    await expectNoA11yViolations(document.body, { minElements: 60 });
  });

  it('the confirmation dialog of the preview has no critical axe violations', async () => {
    (api.getTenantImport as ReturnType<typeof vi.fn>).mockResolvedValue(preview(false));
    await renderPage('/admin/tenant-imports?import=imp-1');
    await userEvent.click(await screen.findByTestId('tenant-import-confirm-open'));
    await screen.findByTestId('tenant-import-preflight-dialog');
    await expectNoA11yViolations(document.body, { minElements: 60 });
  });

  it('the member mapping with plan and start has no critical axe violations', async () => {
    (api.getTenantImport as ReturnType<typeof vi.fn>).mockResolvedValue(preview(true));
    await renderPage('/admin/tenant-imports?import=imp-1');
    await screen.findByTestId('member-mapping-row-old-ben');
    await expectNoA11yViolations(document.body, { minElements: 60 });
  });

  it('the import list with a failed and a running entry has no critical axe violations (F-33)', async () => {
    const entry = {
      key: 'imp-9',
      status: 'failed' as const,
      phase: null,
      verified: null,
      requested_at: '2026-10-12T08:00:00Z',
      started_at: null,
      completed_at: '2026-10-12T08:01:00Z',
      source_name: null,
      source_slug: null,
      target_tenant_key: null,
      target_tenant_name: null,
      target_tenant_slug: null,
      requested_by_user_key: 'user-1',
      requested_by_name: 'Paula Admin',
      started_by_user_key: null,
      started_by_name: null,
      failure_reason: 'IMPORT_FORMAT_UNSUPPORTED',
      failure_entries: ['the archive cannot be read'],
    };
    (api.listTenantImports as ReturnType<typeof vi.fn>).mockResolvedValue([
      entry,
      {
        ...entry,
        key: 'imp-8',
        status: 'running',
        phase: 'writing',
        failure_reason: null,
        failure_entries: [],
      },
    ]);
    await renderPage();
    await screen.findByTestId('tenant-import-row-imp-9');
    await expectNoA11yViolations(document.body, { minElements: 40 });
  });

  it('a completed import with its report has no critical axe violations', async () => {
    (api.getTenantImport as ReturnType<typeof vi.fn>).mockResolvedValue(COMPLETED);
    await renderPage('/admin/tenant-imports?import=imp-1');
    await screen.findByTestId('tenant-import-report');
    await expectNoA11yViolations(document.body, { minElements: 60 });
  });
});
