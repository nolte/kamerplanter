import { errorKey, isApiError } from '@/api/errors';
import type { ConfirmedTextHint, TextHint } from '@/api/types';
import { CHANGED_MEANWHILE } from './profileNotice';

/** What the server says about a profile, in the words of this tab. Everything else has a general text. */
const OWN_KEYS: Readonly<Record<string, string>> = {
  'identity.regulated_species': 'pages.plantIdentity.level.regulated',
  'identity.public_profiles_disabled': 'pages.plantIdentity.level.disabled',
  'identity.not_found': CHANGED_MEANWHILE,
  'identity.already_exists': CHANGED_MEANWHILE,
  'identity.invalid_transition': CHANGED_MEANWHILE,
  'identity.not_unlisted': CHANGED_MEANWHILE,
  PLANT_IDENTITY_LIMIT_REACHED: 'pages.plantIdentity.errors.limit',
  PLANT_IDENTITY_ADDRESS_LIMIT_REACHED: 'pages.plantIdentity.errors.limit',
  RATE_LIMIT_EXCEEDED: 'pages.plantIdentity.errors.tooMany',
};

export function profileErrorKey(error: unknown): string {
  const own = isApiError(error) ? OWN_KEYS[error.errorCode] : undefined;
  return own ?? errorKey(error, 'errors.unknown');
}

/** The plant has no profile (yet, or any more). */
export function isProfileMissing(error: unknown): boolean {
  return isApiError(error) && error.errorCode === 'identity.not_found';
}

/** What is on the page is not what is stored: read it again. */
export function isProfileOutdated(error: unknown): boolean {
  return isApiError(error) && OWN_KEYS[error.errorCode] === CHANGED_MEANWHILE;
}

/** Somebody else changed it since it was read, and nothing was stored. Not a question about texts. */
export function isWriteConflict(error: unknown): boolean {
  return isApiError(error) && error.errorCode === 'WRITE_CONFLICT';
}

/** The findings of a 409 `identity.text_hints`, or `null` for every other error. */
export function textHintsOf(error: unknown): ConfirmedTextHint[] | null {
  if (!isApiError(error) || error.errorCode !== 'identity.text_hints') return null;
  return error.details.flatMap(({ field, hint, digest }) =>
    hint && digest ? [{ field, hint: hint as TextHint, digest }] : [],
  );
}
