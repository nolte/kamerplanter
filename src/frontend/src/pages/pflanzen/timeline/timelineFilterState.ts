import type { PlantTimelineParams } from '@/api/endpoints/plantTimeline';
import type { EventOrigin, PlantEventType } from '@/api/types';

export interface TimelineFilterState {
  types: PlantEventType[];
  origins: EventOrigin[];
  /** Local calendar days (`YYYY-MM-DD`), empty when open. */
  from: string;
  to: string;
}

export const NO_TIMELINE_FILTERS: TimelineFilterState = { types: [], origins: [], from: '', to: '' };

export function hasFilters(filters: TimelineFilterState): boolean {
  return filters.types.length > 0 || filters.origins.length > 0 || filters.from !== '' || filters.to !== '';
}

export function isRangeInvalid(filters: TimelineFilterState): boolean {
  return filters.from !== '' && filters.to !== '' && filters.to < filters.from;
}

/** The filters as the route takes them: a day is the whole day on the user's clock. */
export function timelineParams(filters: TimelineFilterState): PlantTimelineParams {
  return {
    event_types: filters.types.length > 0 ? filters.types : undefined,
    origins: filters.origins.length > 0 ? filters.origins : undefined,
    from: filters.from ? new Date(`${filters.from}T00:00:00`).toISOString() : undefined,
    to: filters.to ? new Date(`${filters.to}T23:59:59.999`).toISOString() : undefined,
  };
}
