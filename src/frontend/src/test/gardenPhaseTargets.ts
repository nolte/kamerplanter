import type { GardenPhaseTargets, PhaseTargetName, PhaseTargetNote, PhaseTargetSource } from '@/api/types';

const NAMES: readonly PhaseTargetName[] = [
  'light_ppfd_target',
  'photoperiod_hours',
  'temperature_day_c',
  'temperature_night_c',
  'humidity_day_percent',
  'humidity_night_percent',
  'vpd_target_kpa',
  'co2_ppm',
];

export type TargetValues = Partial<Record<PhaseTargetName, number | null>>;

/** The backend's answer for a phase with these own and catalogue values; `catalogue: null` = no profile. */
export function gardenPhaseTargets(
  catalogue: TargetValues | null,
  own: TargetValues & { no_vpd_target?: boolean } = {},
  rest: Partial<Omit<GardenPhaseTargets, 'targets'>> & { notes?: PhaseTargetNote[] } = {},
): GardenPhaseTargets {
  const target = (name: PhaseTargetName) => {
    const catalogueValue = catalogue?.[name] ?? null;
    const isOwn = own[name] != null || (name === 'vpd_target_kpa' && own.no_vpd_target === true);
    const source: PhaseTargetSource = isOwn ? 'garden' : catalogue ? 'catalogue' : 'none';
    return { value: isOwn ? (own[name] ?? null) : catalogueValue, catalogue_value: catalogueValue, source };
  };
  return {
    species_key: 'sp-1',
    phase_name: 'vegetative',
    phase_exists: true,
    has_catalogue_profile: catalogue !== null,
    has_own_values: Object.values(own).some((value) => value != null && value !== false),
    targets: Object.fromEntries(NAMES.map((name) => [name, target(name)])) as GardenPhaseTargets['targets'],
    notes: [],
    ...rest,
  };
}
