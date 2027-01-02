import axios from 'axios';
import { isApiError } from '@/api/errors';
import { getPlantIdentity } from '@/api/endpoints/plantIdentity';
import type { IdentityVisibility, PlantIdentity } from '@/api/types';

/** What the tab says above the profile about the last thing that was tried. */
export interface ProfileNotice {
  /** i18n key */
  textKey: string;
  /** What is stored now; named whenever somebody could believe something else. */
  savedLevel?: IdentityVisibility;
  /** Nobody knows what is stored. */
  isUnknown?: boolean;
  /** The change can still arrive: offers to look again. */
  canLookAgain?: boolean;
  /** It was about the link: the one from before may still work. */
  wasAboutLink?: boolean;
}

export const CHANGED_MEANWHILE = 'pages.plantIdentity.errors.changedMeanwhile';
export const LOOKED_UP = 'pages.plantIdentity.notice.lookedUp';

/** No answer, or one that says nothing about the change: it may have been saved all the same. */
export function isOutcomeUnknown(error: unknown): boolean {
  if (isApiError(error)) return error.statusCode >= 500;
  const status = axios.isAxiosError(error) ? error.response?.status : undefined;
  return status === undefined || status >= 500;
}

/** After an unknown outcome: what is stored, or that nobody can say. */
export async function readAgain(
  plantInstanceKey: string,
  wasAboutLink = false,
): Promise<{ identity: PlantIdentity | null; notice: ProfileNotice }> {
  try {
    const identity = await getPlantIdentity(plantInstanceKey);
    const notice = { textKey: LOOKED_UP, savedLevel: identity.visibility };
    return { identity, notice: { ...notice, wasAboutLink, canLookAgain: true } };
  } catch {
    // The notice says so, and "look again" shows whatever is wrong.
    const notice = { textKey: 'pages.plantIdentity.notice.unknown', isUnknown: true };
    return { identity: null, notice: { ...notice, wasAboutLink, canLookAgain: true } };
  }
}
