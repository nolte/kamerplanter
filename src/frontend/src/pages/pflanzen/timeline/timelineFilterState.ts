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

/**
 * An instant with the offset of the user's clock. The offset says which calendar day is meant: a record that knows only
 * its day is stored as midnight in UTC and compared by day (REQ-055 PS-EVT-001).
 */
function withOffset(date: Date): string {
  const offset = -date.getTimezoneOffset();
  const two = (value: number) => String(value).padStart(2, '0');
  const local = new Date(date.getTime() + offset * 60_000).toISOString().slice(0, -1);
  const minutes = Math.abs(offset);
  return `${local}${offset < 0 ? '-' : '+'}${two(Math.trunc(minutes / 60))}:${two(minutes % 60)}`;
}

/** The filters as the route takes them: a day is the whole day on the user's clock. */
export function timelineParams(filters: TimelineFilterState): PlantTimelineParams {
  return {
    event_types: filters.types.length > 0 ? filters.types : undefined,
    origins: filters.origins.length > 0 ? filters.origins : undefined,
    from: filters.from ? withOffset(new Date(`${filters.from}T00:00:00`)) : undefined,
    to: filters.to ? withOffset(new Date(`${filters.to}T23:59:59.999`)) : undefined,
  };
}
