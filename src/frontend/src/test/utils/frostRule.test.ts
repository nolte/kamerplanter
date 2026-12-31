import { describe, expect, it } from 'vitest';
import { isSowableOn } from '@/utils/frostRule';

/** The "sow now" filter of the species list follows the frost rule of the sowing calendar (REQ-015-A §3.2, #3467). */
const species = (
  direct_sow_months: number[],
  frost_sensitivity: 'sensitive' | 'moderate' | null = 'sensitive',
  sowing_outdoor_after_last_frost_days: number | null = null,
) => ({ direct_sow_months, frost_sensitivity, sowing_outdoor_after_last_frost_days });

const on = (month: number, day: number) => new Date(2027, month - 1, day);

describe('isSowableOn', () => {
  it('holds a frost-sensitive species back until the day after the Ice Saints', () => {
    expect(isSowableOn(species([5, 6]), on(5, 15))).toBe(false);
    expect(isSowableOn(species([5, 6]), on(5, 16))).toBe(true);
  });

  it('adds the offset of the species to the last frost', () => {
    expect(isSowableOn(species([5, 6], 'sensitive', 14), on(5, 28))).toBe(false);
    expect(isSowableOn(species([5, 6], 'sensitive', 14), on(5, 29))).toBe(true);
  });

  it('leaves other and unknown sensitivity to the months', () => {
    expect(isSowableOn(species([4, 5], 'moderate'), on(4, 1))).toBe(true);
    expect(isSowableOn(species([4, 5], null), on(4, 1))).toBe(true);
    expect(isSowableOn(species([4, 5], null), on(6, 1))).toBe(false);
  });

  it('does not touch autumn and year-crossing windows', () => {
    expect(isSowableOn(species([9, 10]), on(9, 1))).toBe(true);
    expect(isSowableOn(species([11, 12, 1, 2]), on(1, 10))).toBe(true);
    expect(isSowableOn(species([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]), on(1, 10))).toBe(false);
  });
});
