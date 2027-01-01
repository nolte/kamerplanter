import axios from 'axios';
import i18n from 'i18next';
import type { Translate } from '@/i18n/translate';
import type { ApiErrorResponse, ApiErrorDetail, CatalogueNamePart } from './types';

export class ApiError extends Error {
  readonly errorId: string;
  readonly errorCode: string;
  /**
   * Same value as {@link errorCode}. Redux Toolkit's `miniSerializeError` copies
   * only `name`, `message`, `stack` and `code`, so this is how a slice's
   * `action.error` keeps the stable code instead of only the English message.
   */
  readonly code: string;
  readonly statusCode: number;
  readonly details: ApiErrorDetail[];
  readonly path: string;
  readonly method: string;
  /**
   * Seconds from the response's `Retry-After` header (429/503, NFR-007), or
   * `null` when the header is absent or unreadable. Set by the client
   * interceptor; the envelope itself carries no such field.
   */
  readonly retryAfterSeconds: number | null;

  constructor(response: ApiErrorResponse, statusCode: number, retryAfterSeconds: number | null = null) {
    super(response.message);
    this.name = 'ApiError';
    this.errorId = response.error_id;
    this.errorCode = response.error_code;
    this.code = response.error_code;
    this.statusCode = statusCode;
    // Defaulted, not trusted: `ApiErrorResponse` promises `details`, but the
    // interceptor builds this from whatever body came back — a proxy's error page
    // or an older deployment carries none, and every reader below would then walk
    // `undefined` and throw inside the caller's catch block (#1437).
    this.details = response.details ?? [];
    this.path = response.path;
    this.method = response.method;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

/**
 * Parse a `Retry-After` header value into whole seconds from `nowMs`.
 *
 * RFC 9110 §10.2.3 allows delay-seconds or an HTTP-date. Anything else — absent,
 * negative, unparsable — is `null`, so a caller falls back to its own source
 * instead of rendering "available in NaN seconds".
 */
export function parseRetryAfter(value: unknown, nowMs: number = Date.now()): number | null {
  if (typeof value !== 'string' && typeof value !== 'number') return null;
  const text = String(value).trim();
  if (text === '') return null;
  if (/^\d+$/.test(text)) return Number(text);
  // An HTTP-date names its weekday and month; a bare "-5" would parse as the year -5.
  if (!/[A-Za-z]/.test(text)) return null;
  const date = Date.parse(text);
  if (Number.isNaN(date)) return null;
  return Math.max(0, Math.ceil((date - nowMs) / 1000));
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

/** A stored record no longer fits its model: a 409 that only the operator can repair. */
const STORED_DOCUMENT_INVALID = 'STORED_DOCUMENT_INVALID';

/**
 * Whether the server refused because what the user sees is not what is stored any more (409).
 *
 * Not every 409: {@link STORED_DOCUMENT_INVALID} names a damaged record, and "somebody else was faster" or
 * "reload and try again" would be wrong for it (#3496). A reason of its own (a quota, a taken name) has a code.
 */
export function isStateConflict(error: unknown): boolean {
  return isApiError(error) && error.statusCode === 409 && error.errorCode !== STORED_DOCUMENT_INVALID;
}

/** Whether the request failed on a stored record that no longer fits its model (409). */
export function isStoredRecordInvalid(error: unknown): boolean {
  return isApiError(error) && error.errorCode === STORED_DOCUMENT_INVALID;
}

/**
 * Known backend `error_code`s (and transport codes) → i18n key (FRONTEND.md §10.3, #3013).
 *
 * A code that has a translation of its own under `errors.<code>` needs no entry here;
 * this table covers the codes whose key predates that convention (`ENTITY_NOT_FOUND`
 * → `errors.notFound`) and the dotted codes (`slot.occupied`), which would otherwise
 * read as a nested key path.
 */
export const QUOTA_ERROR_KEYS: Readonly<Record<string, string>> = {
  ORGANIZATION_LIMIT_REACHED: 'errors.quota.organizationLimitReached',
  MEMBER_LIMIT_REACHED: 'errors.quota.memberLimitReached',
  SERVICE_ACCOUNT_LIMIT_REACHED: 'errors.quota.serviceAccountLimitReached',
  STORAGE_QUOTA_EXCEEDED: 'errors.quota.storageQuotaExceeded',
  PHOTO_QUOTA_EXCEEDED: 'errors.quota.photoQuotaExceeded',
};

const ERROR_CODE_KEYS: Readonly<Record<string, string>> = {
  ...QUOTA_ERROR_KEYS,
  ENTITY_NOT_FOUND: 'errors.notFound',
  DUPLICATE_ENTRY: 'errors.duplicate',
  VALIDATION_ERROR: 'errors.validation',
  INTERNAL_ERROR: 'errors.server',
  FORBIDDEN: 'errors.forbidden',
  UNAUTHORIZED: 'errors.unauthorized',
  WRITE_CONFLICT: 'errors.conflict',
  PAYLOAD_TOO_LARGE: 'errors.tooLarge',
  RATE_LIMIT_EXCEEDED: 'errors.rateLimited',
  'soil_profile.stale': 'errors.soilProfileStale',
  'slot.occupied': 'errors.slotOccupied',
  'slot.already_planned': 'errors.slotAlreadyPlanned',
  'task.already_closed': 'errors.taskAlreadyClosed',
  'task.missing': 'errors.taskMissing',
  'care_reminder.already_answered': 'errors.careReminderAnswered',
  'client_event.payload_mismatch': 'errors.clientEventMismatch',
  'client_event.deleted': 'errors.clientEventDeleted',
  'phase.run_owned': 'errors.phaseRunOwned',
  'run.undo_run_ended': 'errors.runUndoRunEnded',
  'run.undo_nothing_to_undo': 'errors.runUndoNothingToUndo',
  'run.undo_already_undone': 'errors.runUndoAlreadyUndone',
  'run.undo_not_recorded': 'errors.runUndoNotRecorded',
  'run.undo_expired': 'errors.runUndoExpired',
  'run.undo_phase_changed': 'errors.runUndoPhaseChanged',
  'run.undo_plant_left': 'errors.runUndoPlantLeft',
  'run.undo_task_changed': 'errors.runUndoTaskChanged',
  'run.undo_data_recorded': 'errors.runUndoDataRecorded',
  'recurrence.rrule_required': 'errors.recurrenceRruleRequired',
  // Transport codes of axios — they reach a slice as `action.error.code`.
  ERR_NETWORK: 'errors.network',
  ECONNABORTED: 'errors.networkTimeout',
  ETIMEDOUT: 'errors.networkTimeout',
  ERR_CANCELED: 'errors.networkTimeout',
  ERR_BAD_RESPONSE: 'errors.server',
};

/** Matches a key of the `errors.*` namespace, e.g. `errors.loadFailed`. */
const ERROR_KEY_PATTERN = /^errors\.[A-Za-z0-9_.]+$/;

/** Whether `key` resolves to a translated **string** (not a nested object such as `errors.quota`). */
function hasTranslation(key: string): boolean {
  return i18n.exists(key) && typeof i18n.t(key, { returnObjects: true }) === 'string';
}

/** The i18n key a backend `error_code` maps to, or `null` when the code has none (#3013). */
export function errorKeyForCode(code: string): string | null {
  const own = `errors.${code}`;
  if (/^[A-Za-z0-9_]+$/.test(code) && hasTranslation(own)) return own;
  return Object.prototype.hasOwnProperty.call(ERROR_CODE_KEYS, code) ? ERROR_CODE_KEYS[code] : null;
}

function keyForStatus(status: number | undefined): string | null {
  if (status === undefined) return null;
  if (status === 401) return 'errors.unauthorized';
  if (status === 403) return 'errors.forbidden';
  if (status === 404) return 'errors.notFound';
  if (status === 409) return 'errors.conflict';
  if (status === 400) return 'errors.validation';
  if (status === 413) return 'errors.tooLarge';
  if (status === 415) return 'errors.UNSUPPORTED_MEDIA_TYPE';
  if (status === 422) return 'errors.validation';
  if (status === 429) return 'errors.rateLimited';
  if (status >= 500) return 'errors.server';
  return null;
}

/**
 * The i18n key for a failure — the error contract of FRONTEND.md §10.3 (#3013).
 *
 * The backend envelope's `error_code` is the contract; its `message` is English
 * (NFR-003) and is **never** returned. Accepts an {@link ApiError}, an axios
 * error, a Redux Toolkit `SerializedError` (whose `code` carries the
 * `error_code`, see {@link ApiError.code}) or a string that already is an
 * `errors.*` key. Everything else — an unknown code, a programming error, a
 * plain string — becomes `fallbackKey`, a translated generic text, so a
 * failure degrades visibly instead of in English.
 *
 * Slices store the result (a key, not text); `ErrorDisplay` translates it.
 */
export function errorKey(error: unknown, fallbackKey: string = 'errors.generic'): string {
  if (typeof error === 'string') {
    return ERROR_KEY_PATTERN.test(error) ? error : fallbackKey;
  }
  if (isApiError(error)) {
    return errorKeyForCode(error.errorCode) ?? keyForStatus(error.statusCode) ?? fallbackKey;
  }
  if (axios.isAxiosError(error)) {
    if (error.response) return keyForStatus(error.response.status) ?? fallbackKey;
    return (error.code ? errorKeyForCode(error.code) : null) ?? 'errors.network';
  }
  if (error instanceof Error && error.message === 'Network Error') return 'errors.network';
  if (typeof error === 'object' && error !== null && 'code' in error) {
    const code = (error as { code: unknown }).code;
    if (typeof code === 'string' && code.length > 0) return errorKeyForCode(code) ?? fallbackKey;
  }
  if (typeof error === 'object' && error !== null && 'message' in error) {
    // A serialized `Network Error` (axios without a response) keeps only its message.
    if ((error as { message: unknown }).message === 'Network Error') return 'errors.network';
  }
  return fallbackKey;
}

/**
 * The translated message for a failure (FRONTEND.md §10.3).
 *
 * Resolves the stable `error_code` through {@link errorKey}; the backend's
 * English `message` never reaches the UI.
 */
export function parseApiError(error: unknown, t: Translate, fallbackKey?: string): string {
  return t(errorKey(error, fallbackKey));
}

export function getFieldErrors(error: unknown): Record<string, string> {
  if (!isApiError(error)) return {};

  const fieldErrors: Record<string, string> = {};
  for (const detail of error.details) {
    if (detail.field) {
      const fieldName = detail.field.replace(/^body\./, '');
      fieldErrors[fieldName] = detail.reason;
    }
  }
  return fieldErrors;
}

/** One field-scoped entry of a backend error envelope, with the `body.` prefix stripped. */
export interface FieldViolation {
  /** Request-body field the violation is about, e.g. `plant_keys`. */
  field: string;
  /** The backend's own wording. **English** — see {@link getFieldViolations}. */
  reason: string;
  /** Stable machine-readable marker, e.g. `watering_target_required`. */
  code: string;
  /** The refused value and the one it was compared with, where the code states them (`NIGHT_NOT_COOLER`). */
  value?: number | null;
  referenceValue?: number | null;
}

/**
 * Field-scoped violations of an API error, `code` included.
 *
 * The difference to {@link getFieldErrors} is the `code`, and it matters
 * because `reason` is written by the backend and is **English**, while this app
 * renders German (NFR-003 keeps source and API messages English, the UI is
 * translated). Putting `reason` straight onto a form field therefore drops an
 * English sentence into a German form — which is why `HarvestCreateDialog`
 * overrides the reason it gets for a duplicate `batch_id`.
 *
 * `code` is the backend's stable contract for exactly this: a caller branches on
 * it and supplies its own translated message, while `reason` stays free to be
 * reworded. Callers that have no translation for a code should skip it and let
 * the generic validation toast stand, rather than showing the English text.
 *
 * Later entries win per field: the envelope may name one field twice, and the
 * last-checked rule is the more specific one.
 */
export function getFieldViolations(error: unknown): FieldViolation[] {
  if (!isApiError(error)) return [];

  return error.details
    .filter((detail) => !!detail.field)
    .map((detail) => ({
      field: detail.field.replace(/^body\./, ''),
      reason: detail.reason,
      code: detail.code,
      value: detail.value,
      referenceValue: detail.reference_value,
    }));
}

/**
 * The key of the planting run that owns the plant's phase, or `null` when the error is not a 409
 * `phase.run_owned` (REQ-003 §3 1a). The backend's `remediation` names an API path; a page links to the run instead.
 */
export function getOwningRunKey(error: unknown): string | null {
  if (!isApiError(error) || error.errorCode !== 'phase.run_owned') return null;
  return error.details.find((d) => d.run_key)?.run_key ?? null;
}

/**
 * The day (`YYYY-MM-DD`) from which a care reminder can be confirmed through its notification, or `null` when the
 * error is not that refusal (422 `reminder_not_due`, REQ-030 §7).
 */
export function getReminderDueDate(error: unknown): string | null {
  if (!isApiError(error)) return null;
  return error.details.find((d) => d.code === 'reminder_not_due')?.due_date ?? null;
}

/**
 * How many entries refer to the shared catalogue entry, or `null` when the error is not that refusal
 * (409 `catalogue_entry_in_use`, F-55).
 */
export function getGardenReferences(error: unknown): number | null {
  if (!isApiError(error)) return null;
  return error.details.find((d) => d.code === 'catalogue_entry_in_use')?.references ?? null;
}

/** What can keep a garden's own species from being deleted (#3505, backend `species_use.SPECIES_FIELDS`). */
export const SPECIES_USES = [
  'plants',
  'planting_runs',
  'succession_plans',
  'cultivars',
  'nutrient_plans',
  'workflow_templates',
  'phase_control_profiles',
  'propagation_events',
  'rooting_protocols',
  'crop_rotation',
] as const;

/**
 * What still uses the species that was to be deleted, or `null` when the error is not that refusal
 * (409 `catalogue_entry_in_use`, #3505). Empty when the server names nothing of this garden.
 */
export function getSpeciesUses(error: unknown): (typeof SPECIES_USES)[number][] | null {
  if (!isApiError(error)) return null;
  const detail = error.details.find((d) => d.code === 'catalogue_entry_in_use');
  return detail ? SPECIES_USES.filter((use) => detail.used_by?.includes(use)) : null;
}

/**
 * Whether a duplicated catalogue entry has been resolved elsewhere: it is gone (404), or the only one of its name by
 * now (409 `catalogue_entry_not_duplicated`, F-55).
 */
export function isCatalogueEntryResolved(error: unknown): boolean {
  if (!isApiError(error)) return false;
  return error.statusCode === 404 || error.details.some((d) => d.code === 'catalogue_entry_not_duplicated');
}

/** What the refusal of a second shared catalogue entry calls the one there is (409 `DUPLICATE_ENTRY`, F-55), or `null`. */
export function getExistingEntry(error: unknown): CatalogueNamePart[] | null {
  if (!isApiError(error)) return null;
  return error.details.find((d) => d.existing_parts)?.existing_parts ?? null;
}

/** Backend error code of a throttled step-up confirmation (429, #1816). */
const STEP_UP_LOCKED = 'STEP_UP_LOCKED';

/**
 * Minutes until a locked step-up may be retried, or `null` when the error is
 * not a `STEP_UP_LOCKED` refusal.
 *
 * Read from `details[].retry_after_minutes` (a string on the wire). A lockout
 * that carries no parseable wait still returns a value — the empty string — so
 * the caller shows the lockout rather than the backend's English message.
 */
export function getStepUpLockedMinutes(error: unknown): string | null {
  if (!isApiError(error)) return null;
  const detail = error.details.find((d) => d.code === STEP_UP_LOCKED);
  if (error.errorCode !== STEP_UP_LOCKED && !detail) return null;
  return detail?.retry_after_minutes ?? '';
}

/** Backend error code of a step-up code that could not be mailed (503, /code-review of #1862). */
const STEP_UP_CODE_UNDELIVERABLE = 'STEP_UP_CODE_UNDELIVERABLE';

/** Backend error code of a step-up that needs the e-mailed one-time code (401, #1815). */
const STEP_UP_CODE_REQUIRED = 'STEP_UP_CODE_REQUIRED';

/**
 * Whether the backend refused a step-up because the requester has no local
 * password and sent no e-mailed code (401 `STEP_UP_CODE_REQUIRED`, #1815).
 *
 * This is positive proof that the account confirms with a code, not a password.
 */
export function isStepUpCodeRequired(error: unknown): boolean {
  if (!isApiError(error)) return false;
  return (
    error.errorCode === STEP_UP_CODE_REQUIRED ||
    error.details.some((d) => d.code === STEP_UP_CODE_REQUIRED)
  );
}

/** Backend error code of a step-up that needs a fresh sign-in at the identity provider (401/422, #1815). */
const STEP_UP_REAUTH_REQUIRED = 'STEP_UP_REAUTH_REQUIRED';

/**
 * Whether the backend refused a step-up because the requester confirms by
 * signing in again at a linked identity provider (#1815): 401
 * `STEP_UP_REAUTH_REQUIRED` on the act itself (`details[0].field` is
 * `step_up_token`), or 422 with the same code when an e-mailed code was
 * requested for an account whose provider can prove a fresh sign-in.
 *
 * Positive proof that the account has no local password and should be offered
 * the "sign in again" button rather than the code form.
 */
export function isStepUpReauthRequired(error: unknown): boolean {
  if (!isApiError(error)) return false;
  return (
    error.errorCode === STEP_UP_REAUTH_REQUIRED ||
    error.details.some((d) => d.code === STEP_UP_REAUTH_REQUIRED)
  );
}

/** 422 from `POST /users/me/step-up/oidc` or `/step-up-code`: the account has a password — ask for it (#1815). */
const STEP_UP_PASSWORD_REQUIRED = 'STEP_UP_PASSWORD_REQUIRED';

/** 422 from `POST /users/me/step-up/oidc`: no linked provider can re-authenticate — the e-mailed code applies (#1815). */
const STEP_UP_REAUTH_UNAVAILABLE = 'STEP_UP_REAUTH_UNAVAILABLE';

function hasErrorCode(error: unknown, code: string): boolean {
  if (!isApiError(error)) return false;
  return error.errorCode === code || error.details.some((d) => d.code === code);
}

/** Whether the backend said the account confirms with its password (422 `STEP_UP_PASSWORD_REQUIRED`). */
export function isStepUpPasswordRequired(error: unknown): boolean {
  return hasErrorCode(error, STEP_UP_PASSWORD_REQUIRED);
}

/** Whether the backend said no linked provider can prove a fresh sign-in (422 `STEP_UP_REAUTH_UNAVAILABLE`). */
export function isStepUpReauthUnavailable(error: unknown): boolean {
  return hasErrorCode(error, STEP_UP_REAUTH_UNAVAILABLE);
}

/**
 * Whether the backend refused the **step-up itself** — a wrong or missing
 * factor (401) or the lockout (429). Only then is a sent step-up token spent;
 * any other refusal (e.g. 422 for a too-short new password) leaves it valid.
 */
export function isStepUpRejection(error: unknown): boolean {
  return isApiError(error) && (error.statusCode === 401 || error.statusCode === 429);
}

/**
 * The error codes the backend puts on `/auth/step-up/callback?error=…` (#1815),
 * mapped to their translation. Anything else reads as `step_up_failed`: the
 * query value is never rendered raw.
 */
const STEP_UP_REAUTH_CALLBACK_ERROR_KEYS: Readonly<Record<string, string>> = {
  step_up_failed: 'pages.auth.stepUpReauthFailed',
  step_up_stale: 'pages.auth.stepUpReauthStale',
  step_up_cancelled: 'pages.auth.stepUpReauthCancelled',
};

/** A whitelisted step-up callback error code; an unknown value becomes `step_up_failed`. */
export function normalizeStepUpReauthCallbackError(code: string | null | undefined): string {
  return code && Object.prototype.hasOwnProperty.call(STEP_UP_REAUTH_CALLBACK_ERROR_KEYS, code) ? code : 'step_up_failed';
}

/**
 * The message a step-up surface shows for a failed confirmation.
 *
 * One place for every irreversible action guarded by a step-up (tenant and
 * account deletion, the Art. 17 erasure request, the password change): a
 * `STEP_UP_LOCKED` refusal becomes the translated lockout with its minutes, a
 * `STEP_UP_REAUTH_REQUIRED` refusal asks for a fresh sign-in at the identity
 * provider, a `STEP_UP_CODE_REQUIRED` one for the e-mailed code, anything else
 * falls back to {@link parseApiError}.
 */
export function getStepUpErrorMessage(error: unknown, t: Translate): string {
  if (isStepUpReauthRequired(error)) return t('pages.auth.stepUpReauthRequired');
  if (isStepUpPasswordRequired(error)) return t('pages.auth.stepUpCodeNotNeeded');
  if (isStepUpReauthUnavailable(error)) return t('pages.auth.stepUpReauthUnavailable');
  if (isStepUpCodeRequired(error)) return t('pages.auth.stepUpCodeRequired');
  // 503: the code could not be mailed; only the operator can fix that (/code-review of #1862).
  if (isApiError(error) && error.errorCode === STEP_UP_CODE_UNDELIVERABLE) {
    return t('pages.auth.stepUpCodeUndeliverable');
  }
  const minutes = getStepUpLockedMinutes(error);
  // A plain 401 at a step-up is a wrong password or code, not an expired sign-in (#3013).
  if (minutes === null && isApiError(error) && error.errorCode === 'UNAUTHORIZED') {
    return t('pages.auth.stepUpRejected');
  }
  if (minutes === null) return parseApiError(error, t);
  return minutes
    ? t('pages.auth.stepUpLocked', { minutes })
    : t('pages.auth.stepUpLockedNoMinutes');
}

/**
 * The message for a failed fresh sign-in reported by `/auth/step-up/callback`
 * (#1815): failed, stale (the provider sign-in was older than five minutes — try
 * again) or cancelled.
 */
export function getStepUpReauthCallbackErrorMessage(code: string, t: Translate): string {
  return t(STEP_UP_REAUTH_CALLBACK_ERROR_KEYS[normalizeStepUpReauthCallbackError(code)]);
}
