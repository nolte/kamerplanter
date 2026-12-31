import { describe, expect, it } from 'vitest';
import contract from '@/contracts/sowing-frost-rule.json';
import type { Species } from '@/api/types';
import { DEFAULT_FROST_DAY, PROTECTED_LAST_FROST_DAY, isSowableOn } from '@/utils/frostRule';

/**
 * REQ-015-A §3.2 — the "Sow now" filter repeats the frost rule of the sowing calendar. The backend half runs the
 * calendar engine over the same cases:
 * `src/backend/tests/unit/guards/test_sow_now_filter_matches_the_sowing_calendar.py`.
 */
const monthDay = ({ month, day }: { month: number; day: number }) =>
  `${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;

describe('sowing frost rule contract', () => {
  it('assumes the shared dates', () => {
    expect({
      last_frost: monthDay(DEFAULT_FROST_DAY),
      last_frost_protected: monthDay(PROTECTED_LAST_FROST_DAY),
      eisheilige: monthDay(DEFAULT_FROST_DAY),
    }).toEqual(contract.assumed);
  });

  it.each(contract.cases)('$id', ({ frost_sensitivity, offset_days, months, date, sowable }) => {
    const [year, month, day] = date.split('-').map(Number);
    const species = {
      direct_sow_months: months,
      frost_sensitivity: frost_sensitivity as Species['frost_sensitivity'],
      sowing_outdoor_after_last_frost_days: offset_days,
    };
    expect(isSowableOn(species, new Date(year, month - 1, day))).toBe(sowable);
  });
});
