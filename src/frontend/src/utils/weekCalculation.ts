import { utcCalendarDaysBetween } from '@/utils/calendarDay';
import { formatMonthName } from '@/utils/formatting';

export const MS_PER_WEEK = 7 * 24 * 60 * 60 * 1000;

/**
 * Whole weeks since the epoch date (1-based), counted in UTC calendar days, the server's clock
 * (BACKEND.md §12a). For display on a time axis: the nutrient-plan week that selects a dosage comes from
 * the server (`plan_week`, #3401). `undefined` for an unreadable or future epoch.
 */
export function computeCurrentWeek(epoch: string, now: Date = new Date()): number | undefined {
  const days = utcCalendarDaysBetween(epoch, now);
  if (days === undefined || days < 0) return undefined;
  return Math.floor(days / 7) + 1;
}

/** Calculate the current day (1-based) relative to the epoch date, counted in UTC calendar days. */
export function computeCurrentDay(epoch: string, now: Date = new Date()): number | undefined {
  const days = utcCalendarDaysBetween(epoch, now);
  if (days === undefined || days < 0) return undefined;
  return days + 1;
}

/**
 * Calendar week (UTC, ISO 8601) on the 52-week year of a `calendar_year` plan entry; week 53 counts as 52,
 * like the server's `plan_calendar_week`. For a page without a plant: with one, the server's `plan_week`
 * applies, which also knows the hemisphere.
 */
export function planCalendarWeek(now: Date = new Date()): number {
  const thursday = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  thursday.setUTCDate(thursday.getUTCDate() + 4 - (thursday.getUTCDay() || 7));
  const yearStart = Date.UTC(thursday.getUTCFullYear(), 0, 1);
  return Math.min(52, Math.floor((thursday.getTime() - yearStart) / MS_PER_WEEK) + 1);
}

/** Approximate mapping of ISO calendar weeks to months (sums to 52). */
export interface MonthWeekSpan {
  /** 0-based month index (0=Jan, 11=Dec) */
  month: number;
  weekStart: number;
  weekEnd: number;
  /** Number of week-columns this month spans */
  span: number;
}

export const MONTH_WEEK_SPANS: MonthWeekSpan[] = [
  { month: 0,  weekStart: 1,  weekEnd: 4,  span: 4 },  // Jan
  { month: 1,  weekStart: 5,  weekEnd: 8,  span: 4 },  // Feb
  { month: 2,  weekStart: 9,  weekEnd: 13, span: 5 },  // Mar
  { month: 3,  weekStart: 14, weekEnd: 17, span: 4 },  // Apr
  { month: 4,  weekStart: 18, weekEnd: 22, span: 5 },  // May
  { month: 5,  weekStart: 23, weekEnd: 26, span: 4 },  // Jun
  { month: 6,  weekStart: 27, weekEnd: 30, span: 4 },  // Jul
  { month: 7,  weekStart: 31, weekEnd: 35, span: 5 },  // Aug
  { month: 8,  weekStart: 36, weekEnd: 39, span: 4 },  // Sep
  { month: 9,  weekStart: 40, weekEnd: 43, span: 4 },  // Oct
  { month: 10, weekStart: 44, weekEnd: 48, span: 5 },  // Nov
  { month: 11, weekStart: 49, weekEnd: 52, span: 4 },  // Dec
];

/** Get the short month name for a 0-based month index in the active UI language. */
export function getShortMonthName(monthIndex: number): string {
  return formatMonthName(monthIndex + 1, 'short');
}
