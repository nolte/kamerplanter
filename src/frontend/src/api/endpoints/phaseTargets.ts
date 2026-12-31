import { tenantClient } from '../client';
import type { GardenPhaseTargets, GardenPhaseTargetsUpdate } from '../types';

const base = (speciesKey: string) => `/species/${speciesKey}/phase-targets`;

/** The phases of the species the garden set own targets for, those of a phase that no longer exists included. */
export async function listOwnPhaseTargets(speciesKey: string): Promise<GardenPhaseTargets[]> {
  const { data } = await tenantClient.get<{ phases: GardenPhaseTargets[] }>(base(speciesKey));
  return data.phases;
}

/** Set or reset own targets for all plants of the species in the phase, in the active garden (REQ-003 §3a). */
export async function changePhaseTargets(
  speciesKey: string,
  phaseName: string,
  changes: GardenPhaseTargetsUpdate,
): Promise<GardenPhaseTargets> {
  const { data } = await tenantClient.patch<GardenPhaseTargets>(`${base(speciesKey)}/phase`, changes, {
    params: { phase_name: phaseName },
  });
  return data;
}
