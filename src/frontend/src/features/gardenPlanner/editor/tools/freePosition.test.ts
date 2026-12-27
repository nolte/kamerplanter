import { describe, expect, it } from 'vitest';
import type { Geometry } from '../../model/types';
import { bedAtFreePosition, freeGeometryNear } from './freePosition';
import { testPlan } from './toolTestKit';
import { violationOfNew, inferParentKey } from './validation';

/** The test plan as the server reads it: it names its bed types, so V-05 and V-26 are decidable. */
const plan = () => ({ ...testPlan(), bedTypeKeys: ['bed', 'raised_bed'] });
const rect = (x: number, y: number, w = 2, l = 1): Geometry => ({
  kind: 'rect',
  origin: [x, y],
  width_m: w,
  length_m: l,
  rotation_deg: 0,
});

describe('freeGeometryNear', () => {
  it('keeps a shape that is allowed where it lies', () => {
    expect(freeGeometryNear(plan(), rect(14, 14), 'bed', 0.1)).toEqual(rect(14, 14));
  });
  it('moves a bed off the bed it lies on (V-26) and off the bed it overlaps (V-05), keeping its size', () => {
    const p = plan();
    for (const [x, y, code] of [
      [3, 3, 'bed.inside_bed'],
      [4, 4, 'bed.overlap'],
    ] as const) {
      const taken = rect(x, y);
      expect(violationOfNew(p, taken, inferParentKey(p, taken), 'bed')).toBe(code);
      const free = freeGeometryNear(p, taken, 'bed', 0.1)!;
      expect(free).toMatchObject({ kind: 'rect', width_m: 2, length_m: 1 });
      expect(free).not.toEqual(taken);
      expect(violationOfNew(p, free, inferParentKey(p, free), 'bed')).toBeNull();
    }
  });
  it('says so when nothing nearby is free: a bed as large as the garden', () => {
    expect(freeGeometryNear(plan(), rect(0, 0, 20, 20), 'bed', 0.1)).toBeNull();
  });
});

describe('bedAtFreePosition', () => {
  it('creates the refused bed at the free position with the parent of that position, never the bed it lay on', () => {
    const p = plan();
    const out = bedAtFreePosition(
      p,
      { name: 'Bed 6', location_type_key: 'bed', geometry: rect(3, 3), parent_location_key: 'b1' },
      0.1,
    )!;
    expect(out.ops).toHaveLength(1);
    const op = out.ops[0];
    if (op.op !== 'create_location') throw new Error('expected a create_location');
    expect(op.data.name).toBe('Bed 6');
    expect(op.data.parent_location_key).not.toBe('b1');
    expect(violationOfNew(p, op.data.geometry, op.data.parent_location_key ?? null, 'bed')).toBeNull();
    expect(out.selection).toEqual({ entity: 'location', key: op.temp_key });
  });
});
