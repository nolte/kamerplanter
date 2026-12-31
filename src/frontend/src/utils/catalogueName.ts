import type { TFunction } from 'i18next';
import type { CatalogueNamePart } from '@/api/types';
import { tentPhaseLabel, type PhaseLabelI18n } from '@/features/gardenPlanner/bed/tentPhaseLabel';

/** `PhaseSequence`, `NutrientPlan` and the task models take 200 characters. */
export const CATALOGUE_NAME_MAX = 200;

/** How the backend compares the names of shared catalogue entries (`comparison_key`, F-55). */
export function comparedName(name: string): string {
  return name.normalize('NFC').trim().toLowerCase();
}

/** "Name (copy)", "Name (copy 2)", ...: a shared name exists once, whatever its letter case, and has a maximum length. */
export function copyName(name: string, suffix: string, existing: readonly { name: string }[]): string {
  const taken = new Set(existing.map((entry) => comparedName(entry.name)));
  for (let number = 1; ; number += 1) {
    const ending = number === 1 ? ` (${suffix})` : ` (${suffix} ${number})`;
    // The cut may fall inside a character of two code units; the half that is left goes too.
    const kept = name.slice(0, CATALOGUE_NAME_MAX - ending.length).replace(/[\uD800-\uDBFF]$/, '');
    const copy = `${kept.trimEnd()}${ending}`;
    if (!taken.has(comparedName(copy))) return copy;
  }
}

/**
 * The names of a shared entry in the reader's language, e.g. "Ocimum basilicum / Blüte". Only a part that has a
 * display name is translated: any other one is the name itself, and a cultivar may be called like a phase.
 */
export function catalogueEntryLabel(parts: readonly CatalogueNamePart[], t: TFunction, i18n: PhaseLabelI18n): string {
  return parts
    .map((part) => (part.display_name || part.display_name_de ? tentPhaseLabel(t, i18n, part) : part.code))
    .join(' / ');
}
