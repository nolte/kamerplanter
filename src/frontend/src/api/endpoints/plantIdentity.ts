import { tenantClient } from '../client';
import type {
  ConfirmedTextHint,
  EventPolicy,
  EventPolicyUpdate,
  IdentityVisibility,
  PersonalityPreset,
  PhotoPair,
  PlantIdentity,
  PlantIdentityEventPreview,
  PlantIdentityFields,
  PlantIdentityPreview,
  PlantIdentityStart,
  PlantProfileViews,
  PlantShareLink,
  PlantYearReviewAnswer,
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

/** GET — one page of the events the public page shows at `visibility`. */
export async function previewPlantIdentityEvents(
  plantInstanceKey: string,
  visibility: IdentityVisibility,
  cursor?: string,
  signal?: AbortSignal,
): Promise<PlantIdentityEventPreview> {
  const { data } = await tenantClient.get<PlantIdentityEventPreview>(
    `${base(plantInstanceKey)}/preview/events`,
    { params: { visibility, cursor, limit: 10 }, signal },
  );
  return data;
}

/** GET — how often it was looked at; for those who may edit. */
export async function getPlantProfileViews(
  plantInstanceKey: string,
  signal?: AbortSignal,
): Promise<PlantProfileViews> {
  const { data } = await tenantClient.get<PlantProfileViews>(`${base(plantInstanceKey)}/views`, {
    signal,
  });
  return data;
}

/** GET — one year of the plant in numbers; without `year` the running one. */
export async function getPlantYearReview(
  plantInstanceKey: string,
  year?: number,
  signal?: AbortSignal,
): Promise<PlantYearReviewAnswer> {
  const { data } = await tenantClient.get<PlantYearReviewAnswer>(
    `${base(plantInstanceKey)}/year-review`,
    { params: { year }, signal },
  );
  return data;
}

/** GET — the two photos to compare; `null` while there are no two of different days on the profile. */
export async function getPlantBeforeAfter(
  plantInstanceKey: string,
  signal?: AbortSignal,
  { timeout }: { timeout?: number } = {},
): Promise<PhotoPair | null> {
  const { data } = await tenantClient.get<{ pair: PhotoPair | null }>(
    `${base(plantInstanceKey)}/before-after`,
    { signal, timeout },
  );
  return data.pair;
}

/** GET — what the profile tells by itself, for every kind of event. */
export async function getPlantEventPolicy(
  plantInstanceKey: string,
  signal?: AbortSignal,
): Promise<EventPolicy> {
  const { data } = await tenantClient.get<EventPolicy>(`${base(plantInstanceKey)}/policy`, {
    signal,
  });
  return data;
}

/** PUT — all rules at once: a kind that is left out is told nothing of. 409 when `revision` is not the stored one. */
export async function setPlantEventPolicy(
  plantInstanceKey: string,
  { rules, show_own_actions_immediately }: EventPolicyUpdate,
  revision: number,
): Promise<EventPolicy> {
  const { data } = await tenantClient.put<EventPolicy>(`${base(plantInstanceKey)}/policy`, {
    rules,
    show_own_actions_immediately,
    base_revision: revision,
  });
  return data;
}

/** POST — back to the rules of a new profile. Levels chosen for single events stay. */
export async function resetPlantEventPolicy(
  plantInstanceKey: string,
  revision: number,
): Promise<EventPolicy> {
  const { data } = await tenantClient.post<EventPolicy>(`${base(plantInstanceKey)}/policy/reset`, {
    base_revision: revision,
  });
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
