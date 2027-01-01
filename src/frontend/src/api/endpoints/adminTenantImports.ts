import client from '@/api/client';
import type {
  CredentialStepUp,
  ImportCarePlanResult,
  TenantImport,
  TenantImportListEntry,
  TenantImportStartRequest,
} from '@/api/types';

/**
 * Importing a tenant archive as a **new** tenant (REQ-056 §8.4, #2138) — platform admin only,
 * full mode only, never with an API key. Not to be confused with `import.ts`, the CSV import of
 * master data.
 */
const BASE = '/admin/platform/tenant-imports';

/**
 * How long the upload may take before the browser gives up. The server no longer opens the archive
 * before it answers (REQ-056 §8.4 v1.9), but a large archive of up to ~500 MiB still needs minutes
 * to upload and to be stored, not the seconds a JSON request needs.
 */
export const TENANT_IMPORT_UPLOAD_TIMEOUT_MS = 15 * 60 * 1000;

export interface TenantImportRequestInput {
  /** The archive as exported (`kamerplanter-tenant-export/2`, a ZIP file). */
  archive: File;
  /** The admin's own step-up for `tenant_import`, bound to `archive:<first 32 hex of the SHA-256>`. */
  stepUp: CredentialStepUp;
  /** Upload progress in percent (0–100), when the browser can tell the total. */
  onUploadProgress?: (percent: number) => void;
}

/**
 * Upload an archive for its pre-check — `202 Accepted` with the `pending` record (F-17).
 *
 * The server decides only what needs no archive (REQ-056 §8.4 v1.9): `403` without the platform-admin
 * role, `413` above the upload ceiling, `401`/`429 STEP_UP_LOCKED` for the step-up and `429` past
 * `RATE_LIMIT_TENANT_IMPORT`. The step-up counts as the uploader's own confirmation of this archive
 * for one hour. No garden is founded: the background pre-check reads the archive and leaves the
 * record `awaiting_start` with its preview (or `failed` with `failure_reason`). Mapping and plan are
 * no longer part of the upload — they go with {@link startTenantImport}.
 */
export async function requestTenantImport({
  archive,
  stepUp,
  onUploadProgress,
}: TenantImportRequestInput): Promise<TenantImport> {
  const form = new FormData();
  form.append('archive', archive, archive.name);
  if (stepUp.current_password !== undefined)
    form.append('current_password', stepUp.current_password);
  if (stepUp.step_up_code !== undefined) form.append('step_up_code', stepUp.step_up_code);
  if (stepUp.step_up_token !== undefined) form.append('step_up_token', stepUp.step_up_token);

  const { data } = await client.post<TenantImport>(BASE, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: TENANT_IMPORT_UPLOAD_TIMEOUT_MS,
    onUploadProgress: onUploadProgress
      ? (event) => {
          if (event.total)
            onUploadProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
        }
      : undefined,
  });
  return data;
}

/**
 * Confirm the record's archive with the admin's own step-up (F-17 acceptance-3) — no file, no
 * mapping. The step-up `tenant_import` is bound to the record's `step_up_target`; the answer is the
 * record with the member names and `confirmed_until` (one hour, for this admin only). `401`/`429`
 * refuse the step-up, `409 IMPORT_NOT_STARTABLE` a record that no longer waits.
 */
export async function confirmTenantImport(
  importKey: string,
  stepUp: CredentialStepUp,
): Promise<TenantImport> {
  const { data } = await client.post<TenantImport>(
    `${BASE}/${encodeURIComponent(importKey)}/confirm`,
    stepUp,
  );
  return data;
}

/**
 * Start a pre-checked import with the mapping and the plan the admin confirms — `202` with the
 * `queued` record (F-17). Refused synchronously, founding nothing and leaving the record startable:
 * `401 IMPORT_CONFIRMATION_REQUIRED` (no own confirmation ≤ 1 h — confirm, then start again),
 * `409 IMPORT_NOT_STARTABLE`, `422 IMPORT_MEMBER_NOT_FOUND` (`details[].reason` = the archive keys
 * of the refused rows), `422 VALIDATION_ERROR` (unknown plan), `422 MEMBER_LIMIT_REACHED`.
 */
export async function startTenantImport(
  importKey: string,
  body: TenantImportStartRequest,
): Promise<TenantImport> {
  const { data } = await client.post<TenantImport>(
    `${BASE}/${encodeURIComponent(importKey)}/start`,
    body,
  );
  return data;
}

/** The import's state and, once it ran, its report (counts per collection) — `404` for an unknown key. */
export async function getTenantImport(importKey: string): Promise<TenantImport> {
  const { data } = await client.get<TenantImport>(`${BASE}/${encodeURIComponent(importKey)}`);
  return data;
}

/**
 * Generate the shared care plans this import was refused for (F-57). No body: the server takes the plans from the
 * stored refusal. A plan that is there stays as it is, so repeating the call changes nothing.
 */
export async function generateImportCarePlans(importKey: string): Promise<ImportCarePlanResult[]> {
  const { data } = await client.post<ImportCarePlanResult[]>(
    `${BASE}/${encodeURIComponent(importKey)}/care-plans`,
  );
  return data;
}

/** Entries per page of the import list. */
export const TENANT_IMPORT_LIST_PAGE_SIZE = 50;

/**
 * Every pre-check and import, newest upload first (F-33) — one page (`offset`/`limit`, at most
 * 200). Never a member name. A page shorter than `limit` is the last one.
 */
export async function listTenantImports(
  offset = 0,
  limit = TENANT_IMPORT_LIST_PAGE_SIZE,
): Promise<TenantImportListEntry[]> {
  const { data } = await client.get<TenantImportListEntry[]>(BASE, { params: { offset, limit } });
  return data;
}
