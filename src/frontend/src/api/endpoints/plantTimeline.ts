import { tenantClient } from '../client';
import type {
  ConfirmedTextHint,
  EventOrigin,
  EventVisibility,
  PlantEventType,
  PlantTimelineEventDetail,
  PlantTimelinePage,
  TimelineBackfillPreview,
} from '../types';

/**
 * REQ-055 §23.3 — the timeline of a plant: what happened to it, newest first. An event comes from its source
 * (diary, watering log, phase, ...), also when it is added later.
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

const eventPath = (plantInstanceKey: string, eventKey: string) =>
  `/plant-instances/${plantInstanceKey}/timeline/events/${eventKey}`;

/** GET — one event. */
export async function getPlantTimelineEvent(
  plantInstanceKey: string,
  eventKey: string,
  signal?: AbortSignal,
): Promise<PlantTimelineEventDetail> {
  const { data } = await tenantClient.get<PlantTimelineEventDetail>(eventPath(plantInstanceKey, eventKey), {
    signal,
  });
  return data;
}

/** PATCH — who may see one event. `null`: what the rules of the profile say. */
export async function setPlantEventVisibility(
  plantInstanceKey: string,
  eventKey: string,
  visibility: EventVisibility | null,
  confirmHints: ConfirmedTextHint[] = [],
): Promise<PlantTimelineEventDetail> {
  const { data } = await tenantClient.patch<PlantTimelineEventDetail>(eventPath(plantInstanceKey, eventKey), {
    visibility,
    confirm_hints: confirmHints,
  });
  return data;
}

/** POST — count what {@link startTimelineBackfill} would add; writes nothing. */
export async function previewTimelineBackfill(plantInstanceKey: string): Promise<TimelineBackfillPreview> {
  const { data } = await tenantClient.post<TimelineBackfillPreview>(
    `/plant-instances/${plantInstanceKey}/timeline/backfill`,
    undefined,
    { params: { dry_run: true } },
  );
  return data;
}

/** POST — add the earlier records of the plant to its timeline, in the background (202). */
export async function startTimelineBackfill(plantInstanceKey: string): Promise<void> {
  await tenantClient.post(`/plant-instances/${plantInstanceKey}/timeline/backfill`);
}
