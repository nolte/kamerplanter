import { errorKey, isApiError } from '@/api/errors';
import type { ConfirmedTextHint, TextHint } from '@/api/types';

/** What the server says about a profile, in the words of this tab. Everything else has a general text. */
const OWN_KEYS: Readonly<Record<string, string>> = {
  'identity.regulated_species': 'pages.plantIdentity.level.regulated',
  'identity.public_profiles_disabled': 'pages.plantIdentity.level.disabled',
  'identity.not_found': 'pages.plantIdentity.errors.changedMeanwhile',
  'identity.already_exists': 'pages.plantIdentity.errors.changedMeanwhile',
  'identity.invalid_transition': 'pages.plantIdentity.errors.changedMeanwhile',
  'identity.not_unlisted': 'pages.plantIdentity.errors.changedMeanwhile',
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
  return (
    isApiError(error) && OWN_KEYS[error.errorCode] === 'pages.plantIdentity.errors.changedMeanwhile'
  );
}

/** The findings of a 409 `identity.text_hints`, or `null` for every other error. */
export function textHintsOf(error: unknown): ConfirmedTextHint[] | null {
  if (!isApiError(error) || error.errorCode !== 'identity.text_hints') return null;
  return error.details.flatMap(({ field, hint, digest }) =>
    hint && digest ? [{ field, hint: hint as TextHint, digest }] : [],
  );
}
