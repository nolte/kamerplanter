import { describe, expect, it } from 'vitest';
import { testPlan } from './toolTestKit';
import { addWithDimensions, freeBedPosition, geometryOfValues, type DimensionValues } from './addDimensions';

const base: DimensionValues = {
  target: 'bed',
  bedTypeKey: 'raised_bed',
  objectType: 'other',
  name: '',
  shape: 'rect',
  x: 14,
  y: 14,
  width: 2,
  length: 1,
  radius: null,
  rotation: 0,
  strokeWidth: null,
  points: [],
};

describe('geometryOfValues', () => {
  it('builds a rectangle and names the first missing field otherwise', () => {
    expect(geometryOfValues(base)).toEqual({
      geometry: { kind: 'rect', origin: [14, 14], width_m: 2, length_m: 1, rotation_deg: 0 },
    });
    expect(geometryOfValues({ ...base, width: null })).toEqual({ missing: 'width' });
  });
  it('builds a polygon from its point list and refuses an unfinished point', () => {
    const polygon = {
      ...base,
      shape: 'polygon' as const,
      points: [
        [0, 0],
        [2, 0],
        [1, 2],
      ] as [number, number][],
    };
    expect(geometryOfValues(polygon)).toMatchObject({ geometry: { kind: 'polygon' } });
    expect(geometryOfValues({ ...polygon, points: [[0, 0], null, [1, 2]] })).toEqual({
      missing: 'point1',
    });
  });
});

describe('addWithDimensions', () => {
  it('creates a bed of the chosen type with the typed name', () => {
    const out = addWithDimensions(testPlan(), { ...base, name: 'Herbs' }, 'Bed 9');
    expect(out.ok).toBe(true);
    if (out.ok) {
      expect(out.ops[0]).toMatchObject({
        op: 'create_location',
        data: { name: 'Herbs', location_type_key: 'raised_bed' },
      });
      expect(out.selection.entity).toBe('location');
    }
  });
  it('falls back to the suggested name for a blank one', () => {
    const out = addWithDimensions(testPlan(), base, 'Bed 9');
    expect(out.ok && out.ops[0]).toMatchObject({ data: { name: 'Bed 9' } });
  });
  it('creates a garden object with the props its type requires', () => {
    const out = addWithDimensions(
      testPlan(),
      { ...base, target: 'garden_object', objectType: 'trellis', shape: 'rect' },
      'x',
    );
    expect(out.ok && out.ops[0]).toMatchObject({
      op: 'create_garden_object',
      data: { object_type: 'trellis', props: { height_m: 1.8 } },
    });
  });
  it('refuses a shape outside the garden boundary with the live-validation code', () => {
    const out = addWithDimensions(testPlan(), { ...base, x: 30 }, 'x');
    expect(out).toEqual({ ok: false, code: 'geometry.outside_parent' });
  });
  it('refuses a missing number as invalid geometry', () => {
    expect(addWithDimensions(testPlan(), { ...base, length: null }, 'x')).toEqual({
      ok: false,
      code: 'geometry.invalid',
    });
  });
});

describe('freeBedPosition', () => {
  /** The test plan as the server reads it: it names its bed types, so V-05 and "lies on a bed" are decidable. */
  const plan = () => ({ ...testPlan(), bedTypeKeys: ['bed', 'raised_bed'] });
  const isBed = (p: ReturnType<typeof plan>, key: string) =>
    p.bedTypeKeys.includes(p.locations[key].location_type_key);

  it('keeps the preferred position when the default bed is allowed there', () => {
    expect(freeBedPosition(plan(), [14, 14], 'raised_bed', 0.1)).toEqual([14, 14]);
  });
  it('moves off a position that overlaps a bed to one the plan accepts', () => {
    const p = plan();
    expect(isBed(p, 'b1')).toBe(true);
    // (4, 4): the default 2 x 1 m bed half covers "Bed 1" - V-05 refuses it.
    expect(addWithDimensions(p, { ...base, x: 4, y: 4 }, 'x')).toEqual({ ok: false, code: 'bed.overlap' });
    const [x, y] = freeBedPosition(p, [4, 4], 'raised_bed', 0.1);
    expect([x, y]).not.toEqual([4, 4]);
    expect(addWithDimensions(p, { ...base, x, y }, 'x').ok).toBe(true);
  });
  it('moves off a position that lies completely on a bed: the new bed would vanish below it', () => {
    const p = plan();
    // (3, 3): the default bed lies inside "Bed 1" - accepted, but created as its child, on top of it.
    const onTop = addWithDimensions(p, { ...base, x: 3, y: 3 }, 'x');
    expect(onTop.ok && onTop.ops[0]).toMatchObject({ data: { parent_location_key: 'b1' } });
    const [x, y] = freeBedPosition(p, [3, 3], 'raised_bed', 0.1);
    expect([x, y]).not.toEqual([3, 3]);
    const added = addWithDimensions(p, { ...base, x, y }, 'x');
    expect(added.ok).toBe(true);
    const parent = added.ok ? (added.ops[0] as { data: { parent_location_key?: string } }).data.parent_location_key : 'b1';
    expect(parent === undefined || !isBed(p, parent)).toBe(true);
  });
});

describe('addWithDimensions - an area (GP-UX-071, #2913)', () => {
  /** The test plan with its `area` location marked an area, as the server reads it. */
  function areaPlan() {
    const plan = testPlan();
    return { ...plan, locations: { ...plan.locations, area: { ...plan.locations.area, is_area: true } } };
  }

  it('creates an area of the chosen type without a height, named by the suggestion when left blank', () => {
    const out = addWithDimensions(
      areaPlan(),
      { ...base, target: 'area', areaTypeKey: 'terrace', heightM: 0.4, x: 13, y: 13, width: 5, length: 4 },
      'Area 2',
    );
    expect(out.ok).toBe(true);
    if (out.ok) {
      expect(out.ops[0]).toMatchObject({
        op: 'create_location',
        data: { name: 'Area 2', location_type_key: 'terrace', geometry: { kind: 'rect', origin: [13, 13] } },
      });
      expect('height_m' in (out.ops[0] as { data: object }).data).toBe(false);
    }
  });

  it('hangs an area typed into a bed below the area around it, never below the bed', () => {
    const out = addWithDimensions(
      areaPlan(),
      { ...base, target: 'area', x: 3.2, y: 3.2, width: 1.5, length: 1.5 },
      'Area 2',
    );
    expect(out.ok && out.ops[0]).toMatchObject({ data: { parent_location_key: 'area', location_type_key: 'garden' } });
  });

  it('refuses a circle or a line for an area (§9.5)', () => {
    const circle = addWithDimensions(areaPlan(), { ...base, target: 'area', shape: 'circle', radius: 1 }, 'Area 2');
    expect(circle).toEqual({ ok: false, code: 'geometry.invalid' });
  });
});
