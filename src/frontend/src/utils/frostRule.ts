import type { Species } from '@/api/types';

/**
 * Last frost and Ice Saints assumed without a stored date (REQ-015-A §4). Mirrors `DEFAULT_LAST_FROST` and
 * `DEFAULT_EISHEILIGE` in the backend's `sowing_calendar_engine.py`; the calendar itself reads the server's dates.
 */
export const DEFAULT_FROST_DAY = { month: 5, day: 15 } as const;

/** Last frost assumed on a protected site (`DEFAULT_LAST_FROST_PROTECTED`), where frost holds nothing back. */
export const PROTECTED_LAST_FROST_DAY = { month: 5, day: 1 } as const;

/** The frost rule covers sowing windows that open in the first half of the year (`LAST_FROST_RULE_MONTH`). */
const LAST_FROST_RULE_MONTH = 6;

/** First month of the unbroken (possibly year-crossing) run of sowing months that contains `month`. */
function windowStart(months: readonly number[], month: number): number {
  if (new Set(months).size >= 12) return 1;
  let start = month;
  for (let previous = start === 1 ? 12 : start - 1; months.includes(previous); previous = start === 1 ? 12 : start - 1) {
    start = previous;
  }
  return start;
}

/**
 * Whether the species' fixed sowing months allow sowing outdoors on `date`, with the frost rule of REQ-015-A §3.2:
 * a frost-sensitive species waits for the day after the Ice Saints and for last frost plus its offset. Without a
 * site there are no local frost dates, so the default day counts. `contracts/sowing-frost-rule.json` holds this
 * copy against the calendar engine.
 */
export function isSowableOn(
  species: Pick<Species, 'direct_sow_months' | 'frost_sensitivity' | 'sowing_outdoor_after_last_frost_days'>,
  date: Date,
): boolean {
  const months = species.direct_sow_months ?? [];
  const month = date.getMonth() + 1;
  if (!months.includes(month)) return false;
  if (species.frost_sensitivity !== 'sensitive' || windowStart(months, month) > LAST_FROST_RULE_MONTH) return true;
  const offsetDays = Math.max(1, species.sowing_outdoor_after_last_frost_days ?? 0);
  const earliest = new Date(date.getFullYear(), DEFAULT_FROST_DAY.month - 1, DEFAULT_FROST_DAY.day + offsetDays);
  return date >= earliest;
}
