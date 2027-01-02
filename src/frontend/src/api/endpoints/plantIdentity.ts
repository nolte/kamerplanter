import { tenantClient } from '../client';
import type {
  ConfirmedTextHint,
  IdentityVisibility,
  PersonalityPreset,
  PlantIdentity,
  PlantIdentityFields,
  PlantIdentityPreview,
  PlantIdentityStart,
  PlantShareLink,
} from '../types';

/** REQ-055 §23.1 — the profile of a plant, for the people of its garden. */

const base = (plantInstanceKey: string) => `/plant-instances/${plantInstanceKey}/identity`;

/** GET — 404 `identity.not_found` while the plant has none. */
export async function getPlantIdentity(
  plantInstanceKey: string,
  signal?: AbortSignal,
): Promise<PlantIdentity> {
  const { data } = await tenantClient.get<PlantIdentity>(base(plantInstanceKey), { signal });
  return data;
}

/** GET — what is known of a plant before it has a profile. */
export async function getPlantIdentityStart(
  plantInstanceKey: string,
  signal?: AbortSignal,
): Promise<PlantIdentityStart> {
  const { data } = await tenantClient.get<PlantIdentityStart>(`${base(plantInstanceKey)}/start`, {
    signal,
  });
  return data;
}

/** POST — a new profile, seen by its garden only. */
export async function createPlantIdentity(
  plantInstanceKey: string,
  fields: { display_name: string; personality_preset: PersonalityPreset },
): Promise<PlantIdentity> {
  const { data } = await tenantClient.post<PlantIdentity>(base(plantInstanceKey), fields);
  return data;
}

/** PATCH — only the fields sent. */
export async function updatePlantIdentity(
  plantInstanceKey: string,
  fields: Partial<PlantIdentityFields>,
  confirmHints: ConfirmedTextHint[] = [],
): Promise<PlantIdentity> {
  const { data } = await tenantClient.patch<PlantIdentity>(base(plantInstanceKey), {
    ...fields,
    confirm_hints: confirmHints,
  });
  return data;
}

/** GET — what the public page shows at `visibility`. With `displayName`: of a profile that does not exist yet. */
export async function previewPlantIdentity(
  plantInstanceKey: string,
  visibility: IdentityVisibility,
  displayName?: string,
  signal?: AbortSignal,
): Promise<PlantIdentityPreview> {
  const { data } = await tenantClient.get<PlantIdentityPreview>(
    `${base(plantInstanceKey)}/preview`,
    { params: { visibility, display_name: displayName }, signal },
  );
  return data;
}

/** PUT — who may see it. Choosing the same level again confirms it. */
export async function setPlantIdentityVisibility(
  plantInstanceKey: string,
  visibility: IdentityVisibility,
  allowIndexing: boolean,
  confirmHints: ConfirmedTextHint[] = [],
): Promise<PlantIdentity> {
  const { data } = await tenantClient.put<PlantIdentity>(`${base(plantInstanceKey)}/visibility`, {
    visibility,
    allow_indexing: visibility === 'public' && allowIndexing,
    confirm_hints: confirmHints,
  });
  return data;
}

/** PUT — another address. The old one leads on for a year, or stops working at once. */
export async function setPlantIdentityAddress(
  plantInstanceKey: string,
  address: string,
  oldAddress: 'redirect' | 'invalidate',
): Promise<PlantIdentity> {
  const { data } = await tenantClient.put<PlantIdentity>(`${base(plantInstanceKey)}/slug`, {
    public_slug: address,
    old_slug_mode: oldAddress,
  });
  return data;
}

/** POST — a new secret part; the link passed on so far stops working. */
export async function renewPlantIdentityLink(plantInstanceKey: string): Promise<PlantShareLink> {
  const { data } = await tenantClient.post<PlantShareLink>(`${base(plantInstanceKey)}/link/rotate`);
  return data;
}

/** GET — the link to pass on; for those who may edit. */
export async function getPlantShareLink(
  plantInstanceKey: string,
  signal?: AbortSignal,
): Promise<PlantShareLink> {
  const { data } = await tenantClient.get<PlantShareLink>(`${base(plantInstanceKey)}/share-link`, {
    signal,
  });
  return data;
}

/** POST — archive a profile, or take it up again. */
export async function setPlantIdentityStatus(
  plantInstanceKey: string,
  status: 'active' | 'archived',
): Promise<PlantIdentity> {
  const { data } = await tenantClient.post<PlantIdentity>(`${base(plantInstanceKey)}/status`, {
    status,
  });
  return data;
}

/** DELETE — for the lead, with the address typed and a step-up (none in light mode). */
export async function deletePlantIdentity(
  plantInstanceKey: string,
  confirmation: {
    confirm_slug: string;
    current_password?: string;
    step_up_code?: string;
    step_up_token?: string;
  },
): Promise<void> {
  await tenantClient.delete(base(plantInstanceKey), { data: confirmation });
}

/** GET — whether this person is to be pointed to the profile of the plant. */
export async function isPlantIdentityNudgeDue(
  plantInstanceKey: string,
  signal?: AbortSignal,
): Promise<boolean> {
  const { data } = await tenantClient.get<{ is_due: boolean }>(`${base(plantInstanceKey)}/nudge`, {
    signal,
  });
  return data.is_due;
}

/** POST — not again for this person and plant, on any device. */
export async function dismissPlantIdentityNudge(plantInstanceKey: string): Promise<void> {
  await tenantClient.post(`${base(plantInstanceKey)}/nudge/dismiss`);
}
