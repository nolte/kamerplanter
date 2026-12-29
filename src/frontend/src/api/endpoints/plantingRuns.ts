import { tenantClient as client } from '../client';
import { CATALOGUE_PAGE_SIZE, fetchAllPages } from '../paginate';
import type {
  AdoptPlantsResponse,
  BatchCreatePlantsResponse,
  BatchRemoveRequest,
  BatchRemoveResponse,
  CurrentDosages,
  MixedCultureCreate,
  MixedCultureResponse,
  RunPhaseUndoResponse,
  RunTransitionRequest,
  RunTransitionResponse,
  NoCurrentDosages,
  NutrientPlanAssignResponse,
  PlantInRun,
  PlantingRun,
  PlantingRunCreate,
  PlantingRunEntry,
  PlantingRunEntryCreate,
  PlantingRunUpdate,
  SpeciesPhaseTimeline,
  WateringScheduleCalendarResponse,
} from '../types';

const BASE = '/planting-runs';

// ── Run CRUD ──────────────────────────────────────────────────────────

export async function listPlantingRuns(
  offset = 0,
  limit = 50,
  status?: string,
  runType?: string,
  locationKey?: string,
): Promise<PlantingRun[]> {
  const params: Record<string, string | number> = { offset, limit };
  if (status) params.status = status;
  if (runType) params.run_type = runType;
  if (locationKey) params.location_key = locationKey;
  const { data } = await client.get<PlantingRun[]>(BASE, { params });
  return data;
}

/**
 * Every planting run matching the filters, paged until a short page (#3015). `listPlantingRuns` returns one bounded
 * page; a picker or a run map built from it silently drops every run past it.
 */
export async function listAllPlantingRuns(
  status?: string,
  runType?: string,
  locationKey?: string,
  pageSize = CATALOGUE_PAGE_SIZE,
): Promise<PlantingRun[]> {
  return fetchAllPages(
    (offset, limit) => listPlantingRuns(offset, limit, status, runType, locationKey),
    pageSize,
  );
}

export async function getPlantingRun(key: string): Promise<PlantingRun> {
  const { data } = await client.get<PlantingRun>(`${BASE}/${key}`);
  return data;
}

/** #2463: the per-species runs of a mixed culture on one bed, created in one transaction. */
export async function createMixedCulture(payload: MixedCultureCreate): Promise<MixedCultureResponse> {
  const { data } = await client.post<MixedCultureResponse>(`${BASE}/mixed-culture`, payload);
  return data;
}

export async function createPlantingRun(
  payload: PlantingRunCreate,
): Promise<PlantingRun> {
  const { data } = await client.post<PlantingRun>(BASE, payload);
  return data;
}

export async function updatePlantingRun(
  key: string,
  payload: PlantingRunUpdate,
): Promise<PlantingRun> {
  const { data } = await client.put<PlantingRun>(`${BASE}/${key}`, payload);
  return data;
}

export async function deletePlantingRun(key: string): Promise<void> {
  await client.delete(`${BASE}/${key}`);
}

// ── Entry management ──────────────────────────────────────────────────

export async function listEntries(
  runKey: string,
): Promise<PlantingRunEntry[]> {
  const { data } = await client.get<PlantingRunEntry[]>(
    `${BASE}/${runKey}/entries`,
  );
  return data;
}

export async function addEntry(
  runKey: string,
  payload: PlantingRunEntryCreate,
): Promise<PlantingRunEntry> {
  const { data } = await client.post<PlantingRunEntry>(
    `${BASE}/${runKey}/entries`,
    payload,
  );
  return data;
}

export async function updateEntry(
  runKey: string,
  entryKey: string,
  payload: Partial<PlantingRunEntryCreate>,
): Promise<PlantingRunEntry> {
  const { data } = await client.put<PlantingRunEntry>(
    `${BASE}/${runKey}/entries/${entryKey}`,
    payload,
  );
  return data;
}

export async function deleteEntry(
  runKey: string,
  entryKey: string,
): Promise<void> {
  await client.delete(`${BASE}/${runKey}/entries/${entryKey}`);
}

// ── Batch operations ──────────────────────────────────────────────────

export async function batchCreatePlants(
  runKey: string,
): Promise<BatchCreatePlantsResponse> {
  const { data } = await client.post<BatchCreatePlantsResponse>(
    `${BASE}/${runKey}/create-plants`,
  );
  return data;
}

export async function adoptPlants(
  runKey: string,
  plantKeys: string[],
): Promise<AdoptPlantsResponse> {
  const { data } = await client.post<AdoptPlantsResponse>(
    `${BASE}/${runKey}/adopt-plants`,
    { plant_keys: plantKeys },
  );
  return data;
}

/**
 * Move the whole planting run to a phase (#1334).
 *
 * Was `batchTransition` posting to `/batch-transition`, which no backend route
 * has ever served — the button 404'd, and the unit test asserted the wrong path,
 * so it was green throughout.
 */
export async function transitionRun(
  runKey: string,
  payload: RunTransitionRequest,
): Promise<RunTransitionResponse> {
  const { data } = await client.post<RunTransitionResponse>(
    `${BASE}/${runKey}/transition`,
    payload,
  );
  return data;
}

/** Undo the last phase change of the run, within 24 hours and as a lead (REQ-013 §4.3b). */
export async function undoRunTransition(runKey: string): Promise<RunPhaseUndoResponse> {
  const { data } = await client.post<RunPhaseUndoResponse>(
    `${BASE}/${runKey}/phase-transitions/undo`,
  );
  return data;
}

export async function batchRemove(
  runKey: string,
  payload?: BatchRemoveRequest,
): Promise<BatchRemoveResponse> {
  const { data } = await client.post<BatchRemoveResponse>(
    `${BASE}/${runKey}/batch-remove`,
    payload ?? { reason: 'batch_remove' },
  );
  return data;
}

// ── Plant management ──────────────────────────────────────────────────

export async function listRunPlants(
  runKey: string,
  includeDetached = false,
): Promise<PlantInRun[]> {
  const { data } = await client.get<PlantInRun[]>(
    `${BASE}/${runKey}/plants`,
    { params: { include_detached: includeDetached } },
  );
  return data;
}

export async function detachPlant(
  runKey: string,
  plantKey: string,
  reason: string,
): Promise<void> {
  await client.post(`${BASE}/${runKey}/plants/${plantKey}/detach`, { reason });
}

// ── Nutrient plan assignment ─────────────────────────────────────────

export async function assignNutrientPlan(
  runKey: string,
  planKey: string,
  assignedBy?: string,
): Promise<NutrientPlanAssignResponse> {
  const { data } = await client.post<NutrientPlanAssignResponse>(
    `${BASE}/${runKey}/nutrient-plan`,
    { plan_key: planKey, assigned_by: assignedBy ?? '' },
  );
  return data;
}

export async function getRunNutrientPlan(
  runKey: string,
): Promise<{ plan: Record<string, unknown> | null }> {
  const { data } = await client.get<{ plan: Record<string, unknown> | null }>(
    `${BASE}/${runKey}/nutrient-plan`,
  );
  return data;
}

export async function removeRunNutrientPlan(
  runKey: string,
): Promise<void> {
  await client.delete(`${BASE}/${runKey}/nutrient-plan`);
}

/**
 * The phase entry and dosages the server applies to this run today, or `null` when none does (#3016). The
 * server derives the plan week from the phase most plants of the run are in (#3401), so this is the single
 * source of the run's week and dosages.
 */
export async function getRunCurrentDosages(runKey: string): Promise<CurrentDosages | null> {
  const { data } = await client.get<CurrentDosages | NoCurrentDosages>(`${BASE}/${runKey}/current-dosages`);
  return 'message' in data ? null : data;
}

// ── Phase timeline ──────────────────────────────────────────────────

export async function getPhaseTimeline(
  runKey: string,
): Promise<SpeciesPhaseTimeline[]> {
  const { data } = await client.get<SpeciesPhaseTimeline[]>(
    `${BASE}/${runKey}/phase-timeline`,
  );
  return data;
}

export interface BatchUpdatePhaseDatesRequest {
  phase_key: string;
  entered_at?: string;
  exited_at?: string;
}

export interface BatchUpdatePhaseDatesResponse {
  run_key: string;
  phase_key: string;
  updated_count: number;
  skipped_count: number;
}

export async function batchUpdatePhaseDates(
  runKey: string,
  payload: BatchUpdatePhaseDatesRequest,
): Promise<BatchUpdatePhaseDatesResponse> {
  const { data } = await client.patch<BatchUpdatePhaseDatesResponse>(
    `${BASE}/${runKey}/batch-update-phase-dates`,
    payload,
  );
  return data;
}

// ── Watering schedule ────────────────────────────────────────────────

export async function getWateringSchedule(
  runKey: string,
  daysAhead = 14,
): Promise<WateringScheduleCalendarResponse> {
  const { data } = await client.get<WateringScheduleCalendarResponse>(
    `${BASE}/${runKey}/watering-schedule`,
    { params: { days_ahead: daysAhead } },
  );
  return data;
}
