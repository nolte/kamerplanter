import { describe, it, expect, beforeEach, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  client: { get: vi.fn(), post: vi.fn() },
}));

vi.mock('@/api/client', () => ({
  __esModule: true,
  default: mocks.client,
  tenantClient: mocks.client,
}));

import {
  TENANT_IMPORT_UPLOAD_TIMEOUT_MS,
  confirmTenantImport,
  getTenantImport,
  listTenantImports,
  requestTenantImport,
  startTenantImport,
} from '@/api/endpoints/adminTenantImports';

const client = mocks.client;
const ARCHIVE = new File(['zip-bytes'], 'garden.zip', { type: 'application/zip' });
// Credential-shaped values are assembled at runtime (GitGuardian, #1838).
const PASSWORD = ['import', 'admin', 'pw'].join('-');

function sentForm(): FormData {
  return client.post.mock.calls[0][1] as FormData;
}

beforeEach(() => {
  vi.clearAllMocks();
  client.post.mockResolvedValue({ data: { key: 'imp-1' } });
});

describe('adminTenantImports endpoints (REQ-056 §8.4, #2138)', () => {
  it('uploads the archive and the step-up as multipart fields — no mapping, no plan (F-17)', async () => {
    const result = await requestTenantImport({
      archive: ARCHIVE,
      stepUp: { current_password: PASSWORD },
    });

    expect(result).toEqual({ key: 'imp-1' });
    const [path, form, config] = client.post.mock.calls[0];
    expect(path).toBe('/admin/platform/tenant-imports');
    expect(config).toMatchObject({
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: TENANT_IMPORT_UPLOAD_TIMEOUT_MS,
    });
    expect((form as FormData).get('archive')).toBeInstanceOf(File);
    expect(((form as FormData).get('archive') as File).name).toBe('garden.zip');
    // The upload no longer carries them: the backend refuses a non-empty value with 422.
    expect((form as FormData).has('member_mapping')).toBe(false);
    expect((form as FormData).has('plan_key')).toBe(false);
    expect((form as FormData).get('current_password')).toBe(PASSWORD);
    expect((form as FormData).has('step_up_code')).toBe(false);
    expect((form as FormData).has('step_up_token')).toBe(false);
  });

  it('sends only the factor supplied: a code or a token instead of a password', async () => {
    await requestTenantImport({ archive: ARCHIVE, stepUp: { step_up_code: '123456' } });
    let form = sentForm();
    expect(form.has('current_password')).toBe(false);
    expect(form.get('step_up_code')).toBe('123456');

    client.post.mockClear();
    await requestTenantImport({ archive: ARCHIVE, stepUp: { step_up_token: 'tok' } });
    form = sentForm();
    expect(form.get('step_up_token')).toBe('tok');
  });

  it('confirms a record with the step-up as JSON, without a file (F-17 acceptance-3)', async () => {
    await confirmTenantImport('imp 1', { step_up_code: '654321' });
    expect(client.post).toHaveBeenCalledWith('/admin/platform/tenant-imports/imp%201/confirm', {
      step_up_code: '654321',
    });
  });

  it('starts a record with the mapping and the plan (F-17)', async () => {
    const body = {
      member_mapping: {
        'old-anna': {
          email: 'anna@example.org',
          role: 'lead' as const,
          admin_scopes: ['management' as const],
        },
      },
      plan_key: 'community',
    };
    await startTenantImport('imp-1', body);
    expect(client.post).toHaveBeenCalledWith('/admin/platform/tenant-imports/imp-1/start', body);
  });

  it('reports the upload progress in percent, and nothing when the total is unknown', async () => {
    const progress = vi.fn();
    await requestTenantImport({
      archive: ARCHIVE,
      stepUp: {},
      onUploadProgress: progress,
    });
    const onUploadProgress = client.post.mock.calls[0][2].onUploadProgress as (e: {
      loaded: number;
      total?: number;
    }) => void;
    onUploadProgress({ loaded: 25, total: 100 });
    onUploadProgress({ loaded: 50 });
    onUploadProgress({ loaded: 120, total: 100 });
    expect(progress.mock.calls).toEqual([[25], [100]]);
  });

  it('wires no progress handler when none is asked for', async () => {
    await requestTenantImport({ archive: ARCHIVE, stepUp: {} });
    expect(client.post.mock.calls[0][2].onUploadProgress).toBeUndefined();
  });

  it('reads one page of the import list, 50 by default (F-33)', async () => {
    client.get.mockResolvedValue({ data: [] });
    await expect(listTenantImports()).resolves.toEqual([]);
    expect(client.get).toHaveBeenCalledWith('/admin/platform/tenant-imports', {
      params: { offset: 0, limit: 50 },
    });
    await listTenantImports(50, 100);
    expect(client.get).toHaveBeenLastCalledWith('/admin/platform/tenant-imports', {
      params: { offset: 50, limit: 100 },
    });
  });

  it('reads one import by its encoded key', async () => {
    client.get.mockResolvedValue({ data: { key: 'a b' } });
    await expect(getTenantImport('a b')).resolves.toEqual({ key: 'a b' });
    expect(client.get).toHaveBeenCalledWith('/admin/platform/tenant-imports/a%20b');
  });
});
