import type { GrowthPhase } from '@/api/types';
import * as phaseSequenceApi from '@/api/endpoints/phaseSequences';
import * as phasesApi from '@/api/endpoints/phases';
import { localizedText } from './localizedText';
import { growthPhaseFromEntry, linearPath } from './phaseSequenceMapper';

export interface SpeciesPhases {
  /** In the order the plant runs through them. */
  phases: GrowthPhase[];
  /** The lifecycle the phases come from; `null` when they come from a phase sequence. */
  lifecycleKey: string | null;
}

/**
 * The phases a plant of the species runs through: the entries of its phase sequence with the species' own durations
 * (#3402), or its growth phases when it has no sequence (#3433). The order the backend resolves them in.
 *
 * A failed sequence read rejects instead of falling back: the growth phases would show a path the plant is not on.
 * A species with neither answers 404 for the lifecycle; what that means is the caller's.
 */
export async function loadSpeciesPhases(speciesKey: string, language: string): Promise<SpeciesPhases> {
  const sequence = await phaseSequenceApi.getSpeciesPhaseSequence(speciesKey);
  if (sequence && sequence.entries.length > 0) {
    const phases = linearPath(sequence.entries).map((entry) => {
      const phase = growthPhaseFromEntry(entry);
      const label = { de: entry.phase_definition?.display_name_de, en: phase.display_name };
      return { ...phase, display_name: localizedText(language, label, phase.name) };
    });
    return { phases, lifecycleKey: null };
  }
  const lifecycle = await phasesApi.getLifecycleConfig(speciesKey);
  const phases = lifecycle?.key ? await phasesApi.listGrowthPhases(lifecycle.key) : [];
  return {
    phases: [...phases].sort((a, b) => a.sequence_order - b.sequence_order),
    lifecycleKey: lifecycle?.key ?? null,
  };
}
