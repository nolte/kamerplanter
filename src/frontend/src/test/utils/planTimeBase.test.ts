import { describe, it, expect } from 'vitest';
import i18n from '@/i18n/i18n';
import { formatPlanWeeks } from '@/utils/planTimeBase';

describe('formatPlanWeeks (#3427)', () => {
  it.each([
    ['from_planting', 44, 60, 'Wochen 44–60 ab Pflanzung'],
    ['calendar_year', 9, 43, 'Kalenderwochen 9–43'],
    ['calendar_year', 44, 60, 'Kalenderwochen 44–8 (über den Jahreswechsel)'],
  ] as const)('reads %s %i-%i as "%s"', async (time_base, week_start, week_end, text) => {
    await i18n.changeLanguage('de');
    expect(formatPlanWeeks(i18n.t, { time_base, week_start, week_end })).toBe(text);
  });
});
