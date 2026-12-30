import type { Translate } from '@/i18n/translate';
import type { NutrientPlanPhaseEntry, PlanTimeBase } from '@/api/types';

const CALENDAR_WEEKS = 52;

/** The weeks of an entry with what they count, e.g. "Calendar weeks 9–43" (REQ-004 v3.11, #3427). */
export function formatPlanWeeks(
  t: Translate,
  entry: { week_start: number; week_end: number; time_base: PlanTimeBase },
): string {
  if (entry.time_base === 'calendar_year' && entry.week_start <= CALENDAR_WEEKS && entry.week_end > CALENDAR_WEEKS) {
    // Stored as 44-60: weeks past 52 are the first of the next year.
    return t('pages.nutrientPlans.weekRangeAcrossNewYear', {
      start: entry.week_start,
      end: entry.week_end - CALENDAR_WEEKS,
    });
  }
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
