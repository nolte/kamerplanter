/**
 * "At a free position" (REQ-053 V-05, V-26): where a bed can lie when the spot the user chose is taken by another
 * bed. The search is the duplicate's (GP-FR-025): one extent plus a grid step further per try, right first, until the
 * live validation accepts the shape. Used for the start position of "add with dimensions" and for the offer the
 * editor makes when it refuses a bed on a bed.
 */
import { boundingBox, roundLength } from '../../model/geometry';
import { newTempKey, type PlanModel } from '../../model/planModel';
import type { CreateLocationData, Geometry, PlanOperation, Point } from '../../model/types';
import type { SelectionRef } from '../../state/gardenPlanSlice';
import { DIRECTIONS, MAX_DUPLICATE_RINGS } from './duplicate';
import { translateGeometry } from './geometryEdit';
import { inferParentKey, violationOfNew } from './validation';

/** Whether a new bed of `bedTypeKey` with this shape passes the live validation where it lies. */
function isFree(plan: PlanModel, geometry: Geometry, bedTypeKey: string): boolean {
  return violationOfNew(plan, geometry, inferParentKey(plan, geometry), bedTypeKey) === null;
}

/**
 * `geometry` itself when a bed is allowed there, else the same shape at the first free position around it; `null`
 * when nothing nearby is free.
 */
export function freeGeometryNear(
  plan: PlanModel,
  geometry: Geometry,
  bedTypeKey: string,
  stepM: number,
): Geometry | null {
  if (isFree(plan, geometry, bedTypeKey)) return geometry;
  const [x0, y0, x1, y1] = boundingBox(geometry);
  const pitch: Point = [x1 - x0 + stepM, y1 - y0 + stepM];
  for (let ring = 1; ring <= MAX_DUPLICATE_RINGS; ring += 1) {
    for (const [dx, dy] of DIRECTIONS) {
      const moved = translateGeometry(geometry, [
        roundLength(dx * ring * pitch[0]),
        roundLength(dy * ring * pitch[1]),
      ]);
      if (isFree(plan, moved, bedTypeKey)) return moved;
    }
  }
  return null;
}

/** The notice when no free position was found near the chosen one. */
export const NOTICE_NO_FREE_POSITION = 'bed.no_free_position';

/**
 * The create operation for the bed `data` describes, moved to the first free position near its geometry; `null` when
 * there is none. The parent is inferred again for the new position.
 */
export function bedAtFreePosition(
  plan: PlanModel,
  data: CreateLocationData,
  stepM: number,
): { ops: PlanOperation[]; selection: SelectionRef } | null {
  const geometry = freeGeometryNear(plan, data.geometry, data.location_type_key, stepM);
  if (geometry === null) return null;
  const parentKey = inferParentKey(plan, geometry);
  const tempKey = newTempKey();
  return {
    ops: [
      {
        op: 'create_location',
        temp_key: tempKey,
        // The parent of the refused position does not apply to the new one.
        data: { ...data, geometry, parent_location_key: parentKey },
      },
    ],
    selection: { entity: 'location', key: tempKey },
  };
}
