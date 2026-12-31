import { tenantClient } from '../client';
import type { EventOrigin, PlantEventType, PlantTimelinePage } from '../types';

/**
 * REQ-055 §23.3 — the timeline of a plant: what happened to it, newest first. Read-only; an event comes from its
 * source (diary, watering log, phase, ...).
 */

export interface PlantTimelineParams {
  /** `next_cursor` of the previous page. */
  cursor?: string;
  limit?: number;
  event_types?: PlantEventType[];
  origins?: EventOrigin[];
  /** ISO instants with the user's offset, both inclusive. */
  from?: string;
  to?: string;
}

/** GET — one page of a plant's events. */
export async function listPlantTimeline(
  plantInstanceKey: string,
  params: PlantTimelineParams = {},
  signal?: AbortSignal,
): Promise<PlantTimelinePage> {
  const { data } = await tenantClient.get<PlantTimelinePage>(
    `/plant-instances/${plantInstanceKey}/timeline`,
    // FastAPI expects a repeated parameter without brackets.
    { params, paramsSerializer: { indexes: null }, signal },
  );
  return data;
}
