/**
 * "Add with dimensions" (REQ-053 GP-UX-046): the keyboard and touch alternative to drawing. This
 * module turns the dialog's numbers into the geometry and the create operation; the dialog keeps
 * the text. The parent is inferred like for a drawn shape and the live validation (GP-UX-053)
 * decides before anything reaches the plan.
 */
import { roundLength } from '../../model/geometry';
import { newTempKey, type PlanModel } from '../../model/planModel';
import type { GardenObjectType, Geometry, PlanOperation, Point } from '../../model/types';
import type { SelectionRef } from '../../state/gardenPlanSlice';
import { AREA_SHAPES, FALLBACK_AREA_TYPE_KEY, type DrawShape } from './drawMachine';
import { DIRECTIONS, MAX_DUPLICATE_RINGS } from './duplicate';
import { defaultProps } from './objectTypes';
import { inferParentKey, violationOfNew } from './validation';

/** `area`: an area location (GP-UX-071, #2913) - a rect or a polygon, its parent only another area. */
export type DimensionTarget = 'area' | 'bed' | 'garden_object';

/** The shapes the dialog offers per target (§9.5): a bed is a surface, an area a rect or polygon, an object anything. */
export const DIMENSION_SHAPES: Record<DimensionTarget, readonly DrawShape[]> = {
  area: AREA_SHAPES,
  bed: ['rect', 'circle', 'polygon'],
  garden_object: ['rect', 'circle', 'polygon', 'polyline'],
};

export interface DimensionValues {
  target: DimensionTarget;
  /** `location_type_key` of a bed. */
  bedTypeKey: string;
  /** `location_type_key` of an area; absent = the fallback area type. */
  areaTypeKey?: string;
  objectType: GardenObjectType;
  name: string;
  shape: DrawShape;
  x: number | null;
  y: number | null;
  width: number | null;
  length: number | null;
  radius: number | null;
  rotation: number | null;
  strokeWidth: number | null;
  /** Height of a bed in metres (GP-FR-043); `null`/absent = not stated. */
  heightM?: number | null;
  /** Polygon and polyline points; `null` = a field that is not a number yet. */
  points: ([number, number] | null)[];
}

/** Which dialog fields a shape needs (the others are hidden). */
export const SHAPE_FIELDS: Record<
  DrawShape,
  readonly ('x' | 'y' | 'width' | 'length' | 'radius' | 'rotation' | 'strokeWidth' | 'points')[]
> = {
  rect: ['x', 'y', 'width', 'length', 'rotation'],
  circle: ['x', 'y', 'radius'],
  polygon: ['points'],
  polyline: ['points', 'strokeWidth'],
};

export type GeometryResult = { geometry: Geometry } | { missing: string };

/** The geometry the values describe, or the first field that is missing or not a number. */
export function geometryOfValues(values: DimensionValues): GeometryResult {
  switch (values.shape) {
    case 'rect': {
      const [x, y, w, l] = [values.x, values.y, values.width, values.length];
      if (x === null) return { missing: 'x' };
      if (y === null) return { missing: 'y' };
      if (w === null) return { missing: 'width' };
      if (l === null) return { missing: 'length' };
      return {
        geometry: {
          kind: 'rect',
          origin: [roundLength(x), roundLength(y)],
          width_m: roundLength(w),
          length_m: roundLength(l),
          rotation_deg: roundLength(values.rotation ?? 0),
        },
      };
    }
    case 'circle': {
      if (values.x === null) return { missing: 'x' };
      if (values.y === null) return { missing: 'y' };
      if (values.radius === null) return { missing: 'radius' };
      return {
        geometry: {
          kind: 'circle',
          origin: [roundLength(values.x), roundLength(values.y)],
          radius_m: roundLength(values.radius),
        },
      };
    }
    default: {
      const points: Point[] = [];
      for (let i = 0; i < values.points.length; i += 1) {
        const p = values.points[i];
        if (p === null) return { missing: `point${i}` };
        points.push([roundLength(p[0]), roundLength(p[1])]);
      }
      if (values.shape === 'polygon')
        return { geometry: { kind: 'polygon', points, rotation_deg: 0 } };
      if (values.strokeWidth === null) return { missing: 'strokeWidth' };
      return { geometry: { kind: 'polyline', points, width_m: roundLength(values.strokeWidth) } };
    }
  }
}

/** The bed the dialog starts with: 2 x 1 m. The start position is searched for a bed of this size. */
export const DEFAULT_BED_SIZE_M: Point = [2, 1];

/**
 * Where the dialog's default bed starts: `preferred` (the middle of the view) when the bed is allowed there, else the
 * first free position around it - searched like a duplicate (GP-FR-025): one bed size plus `stepM` further per try,
 * right first. Without it the second bed added in a row starts exactly on the first: it is then created below it
 * (the smallest location around it is its parent) and cannot be seen, or V-05 refuses it where the two only overlap.
 * `preferred` when nothing nearby is free.
 */
export function freeBedPosition(plan: PlanModel, preferred: Point, bedTypeKey: string, stepM: number): Point {
  const [width, length] = DEFAULT_BED_SIZE_M;
  const free = (origin: Point): boolean => {
    const geometry: Geometry = { kind: 'rect', origin, width_m: width, length_m: length, rotation_deg: 0 };
    const parentKey = inferParentKey(plan, geometry);
    // Lying completely on a bed is no refusal: the new bed would hang below it, hidden on top of it. Not a free spot.
    const parentType = parentKey === null ? undefined : plan.locations[parentKey]?.location_type_key;
    if (parentType !== undefined && plan.bedTypeKeys?.includes(parentType)) return false;
    return violationOfNew(plan, geometry, parentKey, bedTypeKey) === null;
  };
  const start: Point = [roundLength(preferred[0]), roundLength(preferred[1])];
  if (free(start)) return start;
  for (let ring = 1; ring <= MAX_DUPLICATE_RINGS; ring += 1) {
    for (const [dx, dy] of DIRECTIONS) {
      const origin: Point = [
        roundLength(start[0] + dx * ring * (width + stepM)),
        roundLength(start[1] + dy * ring * (length + stepM)),
      ];
      if (free(origin)) return origin;
    }
  }
  return start;
}

export type AddOutcome =
  { ok: true; ops: PlanOperation[]; selection: SelectionRef } | { ok: false; code: string };

/** The create operation for the values, or the reason the plan would refuse it. */
export function addWithDimensions(
  plan: PlanModel,
  values: DimensionValues,
  fallbackName: string,
): AddOutcome {
  const result = geometryOfValues(values);
  if ('missing' in result) return { ok: false, code: 'geometry.invalid' };
  const { geometry } = result;
  if (!DIMENSION_SHAPES[values.target].includes(values.shape)) return { ok: false, code: 'geometry.invalid' };
  // A new area never lies in a bed: its parent can only be another area (#2913).
  const parentKey = inferParentKey(plan, geometry, values.target === 'area');
  // V-05 (#2759) for a bed: the type decides whether it is one.
  const violation = violationOfNew(
    plan,
    geometry,
    parentKey,
    values.target === 'bed' ? values.bedTypeKey : undefined,
  );
  if (violation) return { ok: false, code: violation };
  const tempKey = newTempKey();
  if (values.target === 'area') {
    return {
      ok: true,
      ops: [
        {
          op: 'create_location',
          temp_key: tempKey,
          data: {
            name: values.name.trim() || fallbackName,
            location_type_key: values.areaTypeKey ?? FALLBACK_AREA_TYPE_KEY,
            geometry,
            ...(parentKey ? { parent_location_key: parentKey } : {}),
          },
        },
      ],
      selection: { entity: 'location', key: tempKey },
    };
  }
  if (values.target === 'bed') {
    return {
      ok: true,
      ops: [
        {
          op: 'create_location',
          temp_key: tempKey,
          data: {
            name: values.name.trim() || fallbackName,
            location_type_key: values.bedTypeKey,
            geometry,
            ...(parentKey ? { parent_location_key: parentKey } : {}),
            ...(values.heightM != null ? { height_m: roundLength(values.heightM) } : {}),
          },
        },
      ],
      selection: { entity: 'location', key: tempKey },
    };
  }
  return {
    ok: true,
    ops: [
      {
        op: 'create_garden_object',
        temp_key: tempKey,
        data: {
          object_type: values.objectType,
          label: values.name.trim(),
          geometry,
          props: defaultProps(values.objectType),
          ...(parentKey ? { parent_location_key: parentKey } : {}),
        },
      },
    ],
    selection: { entity: 'garden_object', key: tempKey },
  };
}
