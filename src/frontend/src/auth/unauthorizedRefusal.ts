import axios from 'axios';
import { isApiError } from '@/api/errors';

/**
 * 401 codes that refuse an **act**, not the session (#3140): the step-up factors of an
 * irreversible action (`STEP_UP_*`) and a tenant import's missing confirmation
 * (`IMPORT_CONFIRMATION_REQUIRED`). The page that sent the request answers them (a dialog, a
 * retry with the factor); refreshing the access token cannot change them, and signing out over
 * them would end a perfectly valid session.
 *
 * A plain `UNAUTHORIZED` stays ambiguous — the backend uses it for an expired token as well as for
 * a wrong step-up password — and keeps the refresh path.
 */
const ACT_REFUSAL_CODES: ReadonlySet<string> = new Set(['IMPORT_CONFIRMATION_REQUIRED']);
const ACT_REFUSAL_PREFIX = 'STEP_UP_';

/** The envelope's `error_code`, whether the error is already an `ApiError` or still raw axios. */
function envelopeCode(error: unknown): string | null {
  if (isApiError(error)) return error.errorCode;
  if (axios.isAxiosError(error)) {
    const data: unknown = error.response?.data;
    if (data && typeof data === 'object' && 'error_code' in data) {
      const code = (data as { error_code: unknown }).error_code;
      return typeof code === 'string' ? code : null;
    }
  }
  return null;
}

/**
 * Whether a 401 refuses an act rather than the session — such an answer never reaches the token
 * refresh or the sign-out. Independent of the interceptor order: it reads the code from an
 * `ApiError` (the global client's mapping ran first, as today) and from a raw axios error (the
 * order is ever reversed).
 */
export function isActRefusal(error: unknown): boolean {
  const code = envelopeCode(error);
  return code !== null && (ACT_REFUSAL_CODES.has(code) || code.startsWith(ACT_REFUSAL_PREFIX));
}
