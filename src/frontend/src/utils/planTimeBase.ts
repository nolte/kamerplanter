import type { Translate } from '@/i18n/translate';
import type { NutrientPlanPhaseEntry, PlanTimeBase } from '@/api/types';

/** The weeks of an entry with what they count, e.g. "Calendar weeks 9–43" (REQ-004 v3.11, #3427). */
export function formatPlanWeeks(
  t: Translate,
  entry: { week_start: number; week_end: number; time_base: PlanTimeBase },
): string {
  return t(`pages.nutrientPlans.weekRange.${entry.time_base}`, { start: entry.week_start, end: entry.week_end });
}

/** The two parts of a plan. Their weeks count different things, so they never share one week axis. */
export function splitByTimeBase(entries: NutrientPlanPhaseEntry[]): {
  planted: NutrientPlanPhaseEntry[];
  calendar: NutrientPlanPhaseEntry[];
} {
  return {
    planted: entries.filter((e) => e.time_base !== 'calendar_year'),
    calendar: entries.filter((e) => e.time_base === 'calendar_year'),
  };
}
