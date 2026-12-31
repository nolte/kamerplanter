import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { daysUntilDue, dueDayOf, toLocalIsoDate, toUtcIsoDate, utcCalendarDaysBetween, utcDayOf } from '@/utils/calendarDay';
import { computeCurrentWeek } from '@/utils/weekCalculation';

/**
 * #3016 — the two calendars, pinned in a zone east of UTC.
 *
 * Every assertion runs with the process in Europe/Berlin (UTC+1 in winter, UTC+2 in summer), where the
 * local day runs ahead of the UTC day for the first one or two hours after local midnight. On a UTC runner
 * the two calendars coincide and none of this could fail, so the zone is set for real (`process.env.TZ`
 * is re-read by Node on assignment) and checked before anything else.
 */
const BERLIN = 'Europe/Berlin';

describe('calendarDay (#3016)', () => {
  const zone = process.env.TZ;

  beforeEach(() => {
    process.env.TZ = BERLIN;
    vi.useFakeTimers({ toFake: ['Date'] });
  });

  afterEach(() => {
    vi.useRealTimers();
    if (zone === undefined) delete process.env.TZ;
    else process.env.TZ = zone;
  });

  it('really runs in a zone east of UTC (the premise of every test below)', () => {
    expect(new Date('2026-11-18T00:00:00Z').getTimezoneOffset()).toBe(-60);
    expect(new Date('2026-07-01T00:00:00Z').getTimezoneOffset()).toBe(-120);
  });

  describe('toLocalIsoDate — the default for a date the user enters', () => {
    it('is the local date at 00:30 CET, while UTC is still on the previous day', () => {
      vi.setSystemTime(new Date('2026-11-17T23:30:00Z')); // 2026-11-18 00:30 CET
      expect(toLocalIsoDate()).toBe('2026-11-18');
      expect(toUtcIsoDate()).toBe('2026-11-17');
    });

    it('is the local date at 00:30 CEST (UTC+2)', () => {
      vi.setSystemTime(new Date('2026-07-01T22:30:00Z')); // 2026-07-02 00:30 CEST
      expect(toLocalIsoDate()).toBe('2026-07-02');
    });

    it('is the local date at 23:30 local, the same day as UTC', () => {
      vi.setSystemTime(new Date('2026-11-17T22:30:00Z')); // 2026-11-17 23:30 CET
      expect(toLocalIsoDate()).toBe('2026-11-17');
      expect(toUtcIsoDate()).toBe('2026-11-17');
    });

    it('formats an explicit date with zero padding', () => {
      expect(toLocalIsoDate(new Date(2026, 0, 5, 12))).toBe('2026-01-05');
    });
  });

  describe('utcDayOf — read a stored value the way the backend does', () => {
    it('reads a value without a zone as UTC, not local time', () => {
      expect(utcDayOf('2026-11-17T23:30:00')).toBe('2026-11-17');
    });

    it('reads an offset value on the UTC calendar', () => {
      expect(utcDayOf('2026-11-18T00:30:00+01:00')).toBe('2026-11-17');
    });

    it('keeps a bare date as that day', () => {
      expect(utcDayOf('2026-11-17')).toBe('2026-11-17');
    });

    it('is null for an absent or unreadable value', () => {
      expect(utcDayOf(null)).toBeNull();
      expect(utcDayOf('')).toBeNull();
      expect(utcDayOf('not-a-date')).toBeNull();
    });
  });

  describe('utcCalendarDaysBetween', () => {
    it('counts whole UTC calendar days, not local ones', () => {
      // 00:30 CET on the 17th is 23:30 UTC on the 16th: six UTC days after the 10th, seven local ones.
      expect(utcCalendarDaysBetween('2026-11-10T12:00:00Z', new Date('2026-11-16T23:30:00Z'))).toBe(6);
    });

    it('is negative for a start that lies ahead and undefined for garbage', () => {
      expect(utcCalendarDaysBetween('2026-11-20', new Date('2026-11-18T12:00:00Z'))).toBe(-2);
      expect(utcCalendarDaysBetween('garbage', new Date('2026-11-18T12:00:00Z'))).toBeUndefined();
    });
  });

  describe('computeCurrentWeek — UTC calendar days like the server', () => {
    it('stays in week 1 at 00:30 local after six UTC days', () => {
      vi.setSystemTime(new Date('2026-11-16T23:30:00Z')); // 2026-11-17 00:30 CET
      expect(computeCurrentWeek('2026-11-10T12:00:00Z')).toBe(1);
    });
  });
});

describe('dueDayOf / daysUntilDue — the day a task is due, for the person who reads it (#1061)', () => {
  afterEach(() => vi.unstubAllEnvs());

  it.each([
    ['Europe/Berlin', '2026-03-10', '2026-03-10'],
    ['America/New_York', '2026-03-10', '2026-03-10'],
    ['America/New_York', '2026-03-10T00:00:00Z', '2026-03-10'],
    ['America/New_York', '2026-03-10T00:00:00+00:00', '2026-03-10'],
    ['America/New_York', '2026-03-10T00:00:00', '2026-03-10'],
    // The planner stores the end of the user's day.
    ['America/New_York', '2026-03-11T03:59:00Z', '2026-03-10'],
    ['Europe/Berlin', '2026-03-10T22:59:00Z', '2026-03-10'],
  ])('%s: %s is due on %s', (zone, due, day) => {
    vi.stubEnv('TZ', zone);
    expect(dueDayOf(due)).toBe(day);
  });

  it.each([
    ['Europe/Berlin', '2026-03-09T23:30:00Z', 0],
    ['Europe/Berlin', '2026-03-10T23:30:00Z', -1],
    ['America/New_York', '2026-03-11T02:00:00Z', 0],
    ['America/New_York', '2026-03-09T15:00:00Z', 1],
  ])('%s at %s: 10 March is %i day(s) ahead', (zone, now, days) => {
    vi.stubEnv('TZ', zone);
    expect(daysUntilDue('2026-03-10T00:00:00Z', new Date(now))).toBe(days);
  });

  it.each([null, undefined, '', 'soon'])('answers nothing for %j', (value) => {
    expect(dueDayOf(value)).toBeNull();
    expect(daysUntilDue(value)).toBeUndefined();
  });
});
