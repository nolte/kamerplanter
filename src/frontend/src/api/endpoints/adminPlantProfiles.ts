import client from '../client';
import type { ModeratedProfile, ProfileModeration } from '../types';

/**
 * F-42 (REQ-055 §9.5) — the platform admin blocks a single plant profile or lifts the block. Both modes; in light mode
 * the operator is the admin and confirms nothing.
 */
const BASE = '/admin/plant-profiles';

/** How many blocked profiles are shown: the most one answer holds. */
export const BLOCKED_PROFILES_SHOWN = 200;

/** GET — the blocked profiles, latest first. One more than {@link BLOCKED_PROFILES_SHOWN} says that there are more. */
export async function listBlockedProfiles(): Promise<ModeratedProfile[]> {
  const read = async (offset: number, limit: number) =>
    (await client.get<ModeratedProfile[]>(BASE, { params: { offset, limit } })).data;
  const shown = await read(0, BLOCKED_PROFILES_SHOWN);
  if (shown.length < BLOCKED_PROFILES_SHOWN) return shown;
  return [...shown, ...(await read(BLOCKED_PROFILES_SHOWN, 1))];
}

/** GET — the profile at an address, blocked or not; 404 when there is none. */
export async function findProfile(address: string): Promise<ModeratedProfile | null> {
  const { data } = await client.get<ModeratedProfile[]>(BASE, { params: { address } });
  return data[0] ?? null;
}

/** POST — nobody outside the garden sees the profile any more. */
export async function blockProfile(
  key: string,
  body: ProfileModeration,
): Promise<ModeratedProfile> {
  const { data } = await client.post<ModeratedProfile>(
    `${BASE}/${encodeURIComponent(key)}/block`,
    body,
  );
  return data;
}

/** POST — the level the garden chose applies again. */
export async function releaseProfile(
  key: string,
  body: ProfileModeration,
): Promise<ModeratedProfile> {
  const { data } = await client.post<ModeratedProfile>(
    `${BASE}/${encodeURIComponent(key)}/release`,
    body,
  );
  return data;
}
