import type { i18n as I18n, TFunction } from 'i18next';
import type { PublicEventDetails, PublicPlantEvent } from '@/api/types';
import { formatNumber, formatNumberWithUnit } from '@/utils/formatting';

const MEASURED = [
  ['height_cm', 'cm'],
  ['leaf_length_cm', 'cm'],
  ['stem_diameter_mm', 'mm'],
  ['leaf_count', null],
  ['count', null],
] as const;

/** The details that are one of our own words, where their texts are, and where else to look. */
const NAMED: readonly [name: keyof PublicEventDetails, group: string, otherGroup?: string][] = [
  ['to_phase_label', 'phaseName'],
  ['care_category', 'taskCategory', 'reminderType'],
  ['milestone_kind', 'milestoneKind'],
  ['harvest_type', 'harvestType'],
  ['method', 'propagationMethod'],
  ['termination_type', 'terminationType'],
];

/** Whether some detail is a word from `enums.json`, which the public page loads only then. */
export function needsEnumTexts(events: readonly PublicPlantEvent[]): boolean {
  return events.some(({ details }) => details && NAMED.some(([name]) => details[name]));
}

/**
 * What an event says besides its sentence, in the language of the reader. A value nobody has a word for is left out,
 * except a phase a garden named itself.
 */
export function publicEventDetails(
  { t, i18n }: { t: TFunction; i18n: I18n },
  { details, event_type }: PublicPlantEvent,
): string[] {
  if (!details) return [];
  const found: (string | null | undefined)[] = [];
  const hasEnumTexts = i18n.exists('enums.phaseName.seedling');
  for (const [name, group, otherGroup = group] of hasEnumTexts ? NAMED : []) {
    const value = details[name];
    if (!value) continue;
    const key = String(value)
      .trim()
      .toLowerCase()
      .replace(/[\s-]+/g, '_');
    found.push(
      t([`enums.${group}.${key}`, `enums.${otherGroup}.${key}`], {
        defaultValue: name === 'to_phase_label' ? String(value) : '',
      }),
    );
  }
  for (const [name, unit] of MEASURED) {
    const value = details[name];
    if (typeof value !== 'number') continue;
    found.push(
      t(`pages.publicProfile.events.measured.${name}`, {
        value: unit ? formatNumberWithUnit(value, unit) : formatNumber(value),
      }),
    );
  }
  found.push(details.pest_name);
  // The word of a phase change is its sentence already.
  if (event_type !== 'phase_changed') found.push(details.label);
  if (typeof details.quantity === 'number')
    found.push(formatNumberWithUnit(details.quantity, details.unit ?? '').trim());
  if (details.role === 'parent' || details.role === 'child')
    found.push(t(`pages.publicProfile.events.role.${details.role}`));
  return found.filter((detail): detail is string => !!detail);
}
