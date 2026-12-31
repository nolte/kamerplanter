import type { PhaseTargetName } from '@/api/types';

export interface TargetField {
  name: PhaseTargetName;
  /** i18n key of the label. */
  labelKey: string;
  unit: string;
  /** The server's limits (REQ-003 §3a); outside them a value is refused. */
  min: number;
  max: number;
  step: number;
  /** Stored as a whole number. */
  integer?: boolean;
  /** Glossary key of the technical term (UI-NFR-011). */
  helpTerm?: string;
  /**
   * Offered in the dialog from level `expert`, below it behind "show all fields" (operator decision 2026-12-31).
   * Not in `config/fieldConfigs.ts`: the sidebar loads that file, so every entry weighs on the first page load.
   */
  expert?: boolean;
}

/** The targets a garden can set, in display order. */
export const TARGET_FIELDS: readonly TargetField[] = [
  { name: 'light_ppfd_target', labelKey: 'pages.profiles.lightPpfd', unit: 'µmol/m²/s', min: 0, max: 2000, step: 10, integer: true, helpTerm: 'ppfd', expert: true },
  { name: 'photoperiod_hours', labelKey: 'pages.gardenTargets.photoperiod', unit: 'h', min: 0, max: 24, step: 0.5, helpTerm: 'photoperiod' },
  { name: 'temperature_day_c', labelKey: 'pages.profiles.tempDay', unit: '°C', min: -10, max: 45, step: 0.5 },
  { name: 'temperature_night_c', labelKey: 'pages.profiles.tempNight', unit: '°C', min: -10, max: 45, step: 0.5 },
  { name: 'humidity_day_percent', labelKey: 'pages.profiles.humidityDay', unit: '%', min: 0, max: 100, step: 1, integer: true, helpTerm: 'rh' },
  { name: 'humidity_night_percent', labelKey: 'pages.profiles.humidityNight', unit: '%', min: 0, max: 100, step: 1, integer: true },
  { name: 'vpd_target_kpa', labelKey: 'pages.profiles.vpdTarget', unit: 'kPa', min: 0, max: 5, step: 0.1, helpTerm: 'vpd', expert: true },
  { name: 'co2_ppm', labelKey: 'pages.gardenTargets.co2', unit: 'ppm', min: 0, max: 2000, step: 10, integer: true, expert: true },
];

export const targetField = (name: PhaseTargetName): TargetField =>
  TARGET_FIELDS.find((field) => field.name === name) as TargetField;
