import type { TFunction } from 'i18next';
import type { To } from 'react-router-dom';
import type { EventOrigin, PlantEventType, PlantTimelineEvent } from '@/api/types';
import { phaseLabel } from '@/features/gardenPlanner/planting/phaseLabel';
import { formatNumberWithUnit, formatNumber } from '@/utils/formatting';

/** Every event type a source records today (REQ-055 §11.2), the everyday ones first: those are offered at once. */
export const COMMON_EVENT_TYPES = [
  'watered',
  'fertilized',
  'phase_changed',
  'photo_added',
  'journal_entry',
  'milestone',
] as const satisfies readonly PlantEventType[];

export const MORE_EVENT_TYPES = [
  'new_leaf',
  'flower',
  'fruit',
  'recovered',
  'measurement',
  'problem_noted',
  'care_done',
  'repotted',
  'pruned',
  'moved',
  'pest_detected',
  'disease_detected',
  'treatment_applied',
  'harvested',
  'propagated',
  'planted',
  'removed',
] as const satisfies readonly PlantEventType[];

/** The origins a source can have today; sensors, automations and imports record no plant event yet (REQ-055 §11.3). */
export const OFFERED_ORIGINS = [
  'user',
  'system',
  'ai',
  'backfill',
  'unknown',
] as const satisfies readonly EventOrigin[];

const DAY_MS = 24 * 60 * 60 * 1000;

/** Events of one type within 24 hours, newest first. A single event is a group of one. */
export interface TimelineGroup {
  type: PlantEventType;
  events: PlantTimelineEvent[];
}

/**
 * Put events of one type that lie within 24 hours of each other on one card (PS-EVT-004), whatever happened in between.
 * The card stands where its newest event stands; `events` must be newest first and is not changed.
 */
export function groupEvents(events: readonly PlantTimelineEvent[]): TimelineGroup[] {
  const groups: TimelineGroup[] = [];
  const open = new Map<PlantEventType, TimelineGroup>();
  for (const event of events) {
    const group = open.get(event.event_type);
    if (group && Date.parse(group.events[0].occurred_at) - Date.parse(event.occurred_at) < DAY_MS) {
      group.events.push(event);
      continue;
    }
    const next = { type: event.event_type, events: [event] };
    open.set(event.event_type, next);
    groups.push(next);
  }
  return groups;
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value !== '' ? value : null;
}

/** What happened, in a few words. */
export function eventText(t: TFunction, event: PlantTimelineEvent): string {
  const { event_type: type, payload } = event;
  if (type === 'phase_changed') {
    const label = text(payload.label);
    if (label) return t(`enums.phaseEventLabel.${label}`);
    const phase = text(payload.to_phase_label);
    if (phase) return t('pages.plantTimeline.newPhase', { phase: phaseLabel(t, phase) });
  }
  const care = text(payload.care_category);
  if (care) {
    return t('pages.plantTimeline.careDone', {
      care: t([`enums.taskCategory.${care}`, `enums.reminderType.${care}`, 'enums.plantEventType.care_done']),
    });
  }
  const kind = text(payload.milestone_kind);
  if (type === 'milestone' && kind && kind !== 'other') return t(`enums.milestoneKind.${kind}`);
  return t(`enums.plantEventType.${type}`);
}

const MEASURED: readonly [string, string][] = [
  ['height_cm', 'cm'],
  ['leaf_length_cm', 'cm'],
  ['stem_diameter_mm', 'mm'],
];

/** The details a source gives, title first; empty when there are none. */
export function eventDetails(t: TFunction, event: PlantTimelineEvent): string[] {
  const { payload } = event;
  const details: (string | null)[] = [event.title];
  for (const [name, unit] of MEASURED) {
    const value = payload[name];
    if (typeof value === 'number') {
      details.push(t(`pages.plantTimeline.measured.${name}`, { value: formatNumberWithUnit(value, unit) }));
    }
  }
  for (const name of ['leaf_count', 'count']) {
    const value = payload[name];
    if (typeof value === 'number') details.push(t(`pages.plantTimeline.measured.${name}`, { value: formatNumber(value) }));
  }
  details.push(text(payload.pest_name) ?? text(payload.label && event.event_type === 'disease_detected' ? payload.label : null));
  if (typeof payload.quantity === 'number') details.push(formatNumberWithUnit(payload.quantity, text(payload.unit) ?? '').trim());
  const harvest = text(payload.harvest_type);
  if (harvest) details.push(t(`enums.harvestType.${harvest}`));
  const method = text(payload.method);
  if (method) details.push(t(`enums.propagationMethod.${method}`));
  const role = text(payload.role);
  if (role) details.push(t(`pages.plantTimeline.propagationRole.${role}`));
  const termination = text(payload.termination_type);
  if (termination) details.push(t(`enums.terminationType.${termination}`));
  return details.filter((detail): detail is string => !!detail);
}

/** Who or what did it: „du“, a name, or the origin. An unknown origin reads as unknown (PS-UX-009). */
export function eventOriginText(t: TFunction, event: PlantTimelineEvent): string {
  const { actor, origin } = event;
  const who = actor.is_me
    ? t('pages.plantTimeline.actor.me')
    : (actor.name ?? (actor.kind === 'user' ? t('pages.plantTimeline.actor.someone') : null));
  if (who === null) return t(`enums.eventOrigin.${origin}`);
  return origin === 'user' ? who : `${t(`enums.eventOrigin.${origin}`)} · ${who}`;
}

export interface TimelineSourceLink {
  to: To;
  labelKey: string;
}

/**
 * Where the record of an event can be read. `null` for a record that is gone and for the collections no page shows
 * one by one (care confirmations, inspections, treatments, scans): no link is better than one to somewhere else.
 */
export function eventSourceLink(event: PlantTimelineEvent): TimelineSourceLink | null {
  const source = event.source_ref;
  if (!source) return null;
  switch (source.collection) {
    case 'plant_diary_entries':
      return { to: { hash: 'diary' }, labelKey: 'pages.plantTimeline.source.diary' };
    case 'phase_histories':
      return { to: { hash: 'phases' }, labelKey: 'pages.plantTimeline.source.phases' };
    case 'attachments':
      return { to: { hash: 'photos' }, labelKey: 'pages.plantTimeline.source.photos' };
    case 'watering_logs':
      return { to: `/giessprotokoll/${source.key}`, labelKey: 'pages.plantTimeline.source.watering' };
    case 'feeding_events':
      return { to: `/duengung/feeding-events/${source.key}`, labelKey: 'pages.plantTimeline.source.feeding' };
    case 'harvest_batches':
      return { to: `/ernte/batches/${source.key}`, labelKey: 'pages.plantTimeline.source.harvest' };
    case 'propagation_events':
      return { to: '/vermehrung', labelKey: 'pages.plantTimeline.source.propagation' };
    case 'plant_instances':
      return { to: { hash: '' }, labelKey: 'pages.plantTimeline.source.plant' };
    default:
      return null;
  }
}
