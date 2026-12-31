import { utcCalendarDaysBetween, toLocalIsoDate } from '@/utils/calendarDay';
import { formatDateTime, formatDateWith, formatRelative } from '@/utils/formatting';

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAYS_PER_MONTH = 30.44;
const DAYS_PER_YEAR = 365.25;

/** A record that knows only the day is stored as its midnight in UTC; showing "02:00" would invent a time. */
const DAY_ONLY = /T00:00:00(?:\.0+)?(?:Z|\+00:00)$/;

export function isDayOnly(instant: string): boolean {
  return DAY_ONLY.test(instant);
}

/** The full date of an event: with the time of day, unless only the day is known. */
export function formatEventTime(instant: string): string {
  if (!isDayOnly(instant)) return formatDateTime(instant);
  return formatDateWith(instant, { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'UTC' });
}

/** "vor 5 Minuten", "gestern", "vor 3 Tagen", "vor 2 Monaten" in the language of the app; '—' for an invalid value. */
export function formatRelativeTime(instant: string, now: Date = new Date()): string {
  const at = new Date(instant);
  if (Number.isNaN(at.getTime())) return '—';
  const elapsed = at.getTime() - now.getTime();
  if (!isDayOnly(instant)) {
    if (Math.abs(elapsed) < MINUTE) return formatRelative(0, 'second');
    if (Math.abs(elapsed) < HOUR) return formatRelative(Math.trunc(elapsed / MINUTE), 'minute');
    if (Math.abs(elapsed) < 24 * HOUR) return formatRelative(Math.trunc(elapsed / HOUR), 'hour');
  }
  const day = isDayOnly(instant) ? instant : toLocalIsoDate(at);
  const days = -(utcCalendarDaysBetween(day, toLocalIsoDate(now)) ?? 0);
  if (Math.abs(days) <= 30) return formatRelative(days, 'day');
  if (Math.abs(days) < DAYS_PER_YEAR) return formatRelative(Math.trunc(days / DAYS_PER_MONTH), 'month', 'always');
  return formatRelative(Math.trunc(days / DAYS_PER_YEAR), 'year', 'always');
}
