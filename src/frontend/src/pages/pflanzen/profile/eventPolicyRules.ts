import type { EventMode, EventPolicy, EventPolicyUpdate, PlantEventType } from '@/api/types';
import { COMMON_EVENT_TYPES, MORE_EVENT_TYPES } from '../timeline/timelineEvents';

/** Kinds few houseplants ever have (PS-UX-005): offered once the plant has one, its rule differs, or to experts. */
export const RARE_EVENT_TYPES = [
  'harvested',
  'fruit',
  'treatment_applied',
  'pest_detected',
  'disease_detected',
  'care_done',
  'moved',
  'propagated',
] as const satisfies readonly PlantEventType[];

/** PS-SOC-004a — photos and milestones: one's own new ones appear at once, whatever their rule says. */
export const OWN_ACTION_TYPES: ReadonlySet<PlantEventType> = new Set([
  'photo_added',
  'new_leaf',
  'flower',
  'fruit',
  'recovered',
  'milestone',
]);

export const QUESTIONS = ['highlights', 'watering', 'other'] as const;
export type Question = (typeof QUESTIONS)[number];

/** Every kind the server has a rule for, in the order of the timeline; one this page does not know comes last. */
export function eventTypesOf(policy: EventPolicy): PlantEventType[] {
  const known: readonly PlantEventType[] = [...COMMON_EVENT_TYPES, ...MORE_EVENT_TYPES];
  const all = Object.keys(policy.rules) as PlantEventType[];
  return [
    ...known.filter((type) => all.includes(type)),
    ...all.filter((type) => !known.includes(type)),
  ];
}

/**
 * The kinds behind each of the three questions, so that together they are all of them. What is asked about by default
 * belongs to the special events; that way the default rules read as one answer per question.
 */
export function typesOf(question: Question, policy: EventPolicy): PlantEventType[] {
  return eventTypesOf(policy).filter((type) => {
    if (type === 'watered') return question === 'watering';
    return question === (policy.defaults[type] === 'none' ? 'other' : 'highlights');
  });
}

/** The answer all of these kinds share; `null` when they differ. */
export function sharedMode(
  policy: EventPolicy,
  types: readonly PlantEventType[],
): EventMode | null {
  const modes = new Set(types.map((type) => policy.rules[type].mode));
  return modes.size === 1 ? [...modes][0] : null;
}

/** The whole policy with another mode for these kinds. */
export function withMode(
  policy: EventPolicy,
  types: readonly PlantEventType[],
  mode: EventMode,
): EventPolicyUpdate {
  const changed = types.map((type) => [type, { ...policy.rules[type], mode }]);
  return { ...sent(policy), rules: { ...policy.rules, ...Object.fromEntries(changed) } };
}

/** The whole policy with one more or one less detail for a kind. */
export function withField(
  policy: EventPolicy,
  type: PlantEventType,
  field: string,
  isShown: boolean,
): EventPolicyUpdate {
  const rule = policy.rules[type];
  const others = rule.disclose.filter((name) => name !== field);
  const disclose = isShown ? [...others, field] : others;
  return { ...sent(policy), rules: { ...policy.rules, [type]: { ...rule, disclose } } };
}

export function sent(policy: EventPolicy): EventPolicyUpdate {
  return {
    rules: policy.rules,
    show_own_actions_immediately: policy.show_own_actions_immediately,
  };
}

/** Whether somebody changed the rule of this kind. */
export function differs(policy: EventPolicy, type: PlantEventType): boolean {
  const { mode, disclose } = policy.rules[type];
  return mode !== policy.defaults[type] || disclose.length > 0;
}
