import { afterAll, afterEach, beforeEach, describe, expect, it } from 'vitest';
import i18n from 'i18next';
import { formatEventTime, formatRelativeTime } from '@/utils/relativeTime';

/** REQ-055 PS-UX-010 — the date of a timeline entry, relative and exact, in the language of the app. */

// A day-only record is midnight in UTC. Only west of UTC is that another day on the local clock; in UTC, where CI
// runs, nothing below could tell a right answer from a wrong one. Node reads TZ again on assignment.
const zone = process.env.TZ;
process.env.TZ = 'America/New_York';
afterAll(() => {
  if (zone === undefined) delete process.env.TZ;
  else process.env.TZ = zone;
});

const NOW = new Date(2026, 4, 10, 12, 0, 0);
const ago = (minutes: number) => new Date(NOW.getTime() - minutes * 60_000).toISOString();

it('really runs west of UTC (the premise of the tests below)', () => {
  expect(NOW.getTimezoneOffset()).toBe(240);
});

describe('formatRelativeTime', () => {
  beforeEach(() => i18n.changeLanguage('de'));
  afterEach(() => i18n.changeLanguage('en'));

  it.each([
    [ago(0), 'jetzt'],
    [ago(5), 'vor 5 Minuten'],
    [ago(180), 'vor 3 Stunden'],
    [new Date(2026, 4, 9, 11, 0).toISOString(), 'gestern'],
    [new Date(2026, 4, 7, 23, 0).toISOString(), 'vor 3 Tagen'],
    ['2026-05-10T00:00:00Z', 'heute'],
    ['2026-05-09T00:00:00+00:00', 'gestern'],
    ['2026-05-12T00:00:00Z', 'übermorgen'],
    ['2026-03-01T00:00:00Z', 'vor 2 Monaten'],
    ['2024-05-01T00:00:00Z', 'vor 2 Jahren'],
    ['nonsense', '—'],
  ])('%s reads %s', (instant, expected) => {
    expect(formatRelativeTime(instant, NOW)).toBe(expected);
  });

  it('follows the language of the app', async () => {
    await i18n.changeLanguage('en');
    expect(formatRelativeTime(ago(5), NOW)).toBe('5 minutes ago');
  });
});

describe('formatEventTime', () => {
  beforeEach(() => i18n.changeLanguage('de'));
  afterEach(() => i18n.changeLanguage('en'));

  it('shows no time of day for a record that knows only the day', () => {
    expect(formatEventTime('2026-05-04T00:00:00Z')).toBe('04.05.2026');
    expect(formatEventTime(new Date(2026, 4, 4, 9, 30).toISOString())).toBe('04.05.2026, 09:30');
  });
});
