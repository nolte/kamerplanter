import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import type { TFunction } from 'i18next';
import type { ReachThresholds, Site, SiteCreate, SiteType, SunClassThresholds, WindowThresholds } from '@/api/types';
import {
  DEFAULT_REACH_THRESHOLDS,
  DEFAULT_SUN_CLASS_THRESHOLDS,
  DEFAULT_WINDOW_THRESHOLDS,
} from '@/features/gardenPlanner/model/siteThresholds';

/**
 * Shared form contract for the site create dialog and the site detail edit form
 * (REQ-046 follow-up). Both surfaces must expose the site `type` and the
 * `gps_coordinates`, otherwise the per-site weather-source section can never be
 * reached (it only renders for outdoor/greenhouse sites that carry GPS).
 */

/** All selectable site types, mirrored from the backend `SiteType` enum. */
export const SITE_TYPE_VALUES: readonly SiteType[] = [
  'outdoor',
  'greenhouse',
  'indoor',
  'windowsill',
  'balcony',
  'grow_tent',
] as const;

/**
 * Single source of truth for the "outdoor / weather-relevant" site types — the
 * types for which GPS coordinates, weather sources and frost warnings apply
 * (REQ-002/REQ-046). It mirrors the backend `WEATHER_RELEVANT_SITE_TYPES` (and,
 * by the same reasoning, `OVERWINTERING_SITE_TYPES`): a frost-exposed outdoor
 * location is exactly one whose local weather drives plant care.
 *
 * `balcony` is included — a balcony is a frost-exposed outdoor spot, so its
 * plants benefit from weather/frost data just like ground/greenhouse ones.
 * `indoor` / `windowsill` / `grow_tent` stay excluded (climate-controlled).
 *
 * Replaces the scattered `type === 'outdoor' || type === 'greenhouse'` checks
 * that previously omitted `balcony`, contradicting the frost classification.
 */
export const WEATHER_RELEVANT_SITE_TYPES: readonly SiteType[] = [
  'outdoor',
  'greenhouse',
  'balcony',
] as const;

/** Whether GPS/weather/frost features apply to a given site type. */
export function isWeatherRelevantSiteType(type: SiteType | undefined | null): boolean {
  return type != null && WEATHER_RELEVANT_SITE_TYPES.includes(type);
}

/**
 * A GPS coordinate input: either a number or the empty string (field cleared).
 * Both coordinates empty ⇒ no GPS at all; both filled ⇒ a `[lat, lon]` tuple.
 */
const coordinate = z.union([z.literal(''), z.number()]);

/** Upper bounds of the garden-planning thresholds, as the backend models them (WP 8.24). */
const MAX_SUN_HOURS = 24;
const MAX_REACH_M = 1000;

/** Hours of direct sun: more than 0, at most a day (GP-FR-164). */
const sunHours = z.number().gt(0).max(MAX_SUN_HOURS);
/** A reach threshold in metres: more than 0 (GP-FR-166). */
const reachMetres = z.number().gt(0).max(MAX_REACH_M);
/** How close a path must come to a bed edge, metres: 0 (touching) up to 1 m (#2703, `MAX_PATH_ACCESS_DISTANCE_M`). */
export const MAX_PATH_ACCESS_DISTANCE_M = 1;
const pathDistanceMetres = z.number().min(0).max(MAX_PATH_ACCESS_DISTANCE_M);
/** The radius around a window for the sun-window suggestion, metres: more than 0 up to 10 m (GP-FR-181, WP 10.7). */
export const MAX_WINDOW_SUGGESTION_RADIUS_M = 10;
const windowRadiusMetres = z.number().gt(0).max(MAX_WINDOW_SUGGESTION_RADIUS_M);

/**
 * Bounds of the site default of the soil-water store capacity, mm per dm of root zone (REQ-037 v1.6 §3.1, F-29),
 * as the backend models them (`MIN/MAX_SOIL_WATER_CAPACITY_MM_PER_DM`). There is no preset (REQ-053 E-10).
 */
export const MIN_SOIL_WATER_CAPACITY_MM_PER_DM = 1;
export const MAX_SOIL_WATER_CAPACITY_MM_PER_DM = 30;

/** The frost dates of a site, by their API name (REQ-015-A §4). */
export const FROST_DATE_KEYS = ['last_frost_date_avg', 'first_frost_date_avg', 'eisheilige_date'] as const;
export type FrostDateKey = (typeof FROST_DATE_KEYS)[number];

/** A day of the year; both `null` = no date. The number and month fields emit `null` when they are emptied. */
const dayOfYear = z.object({
  day: z.number().nullable(),
  month: z.number().nullable(),
});

export const siteFormSchema = z.object({
  name: z.string().min(1),
  type: z.enum(SITE_TYPE_VALUES),
  gps_lat: coordinate,
  gps_lon: coordinate,
  climate_zone: z.string(),
  total_area_m2: z.number().min(0),
  timezone: z.string(),
  // REQ-053 GP-FR-164/166 (WP 8.24): the garden-planning thresholds of the site.
  sun_class_thresholds: z.object({
    full_sun_min_hours: sunHours,
    partial_shade_min_hours: sunHours,
    shade_min_hours: sunHours,
    reference_month: z.number().int().min(1).max(12),
    reference_day: z.number().int().min(1).max(31),
  }),
  reach_thresholds: z.object({
    both_sides_m: reachMetres,
    one_side_m: reachMetres,
    path_access_max_distance_m: pathDistanceMetres,
  }),
  window_thresholds: z.object({
    suggestion_radius_m: windowRadiusMetres,
  }),
  // REQ-037 v1.6 (F-29): `null` = no default; the number field emits `null` when it is emptied.
  soil_water_capacity_default_mm_per_dm: z
    .number()
    .min(MIN_SOIL_WATER_CAPACITY_MM_PER_DM)
    .max(MAX_SOIL_WATER_CAPACITY_MM_PER_DM)
    .nullable(),
  frost_dates: z.object({
    last_frost_date_avg: dayOfYear,
    first_frost_date_avg: dayOfYear,
    eisheilige_date: dayOfYear,
  }),
});

export type SiteFormData = z.infer<typeof siteFormSchema>;

const GPS_LAT_MIN = -90;
const GPS_LAT_MAX = 90;
const GPS_LON_MIN = -180;
const GPS_LON_MAX = 180;

/**
 * Builds the resolver with the cross-field GPS validation (matches the backend
 * `Site.validate_gps`): coordinates come as a pair and stay within range. The
 * messages are translated, so the resolver is built per-render with `t`.
 */
export function buildSiteResolver(t: TFunction) {
  return zodResolver(
    siteFormSchema.superRefine((data, ctx) => {
      const latSet = data.gps_lat !== '';
      const lonSet = data.gps_lon !== '';
      if (latSet !== lonSet) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: [latSet ? 'gps_lon' : 'gps_lat'],
          message: t('pages.sites.gpsBothRequired'),
        });
      }
      if (latSet && (Number(data.gps_lat) < GPS_LAT_MIN || Number(data.gps_lat) > GPS_LAT_MAX)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['gps_lat'],
          message: t('pages.sites.gpsLatRange'),
        });
      }
      if (lonSet && (Number(data.gps_lon) < GPS_LON_MIN || Number(data.gps_lon) > GPS_LON_MAX)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['gps_lon'],
          message: t('pages.sites.gpsLonRange'),
        });
      }
      refineThresholds(data, ctx, t);
      refineFrostDates(data, ctx, t);
    }),
  );
}

/**
 * The cross-field rules of the thresholds, as the backend models them (`SunClassThresholds`,
 * `ReachThresholds`): the sun-class bounds strictly descending, the reference day a real day of the
 * year, one-side reach not above two-side reach. The server answers 422 to the same values.
 */
function refineThresholds(data: SiteFormData, ctx: z.RefinementCtx, t: TFunction): void {
  const sun = data.sun_class_thresholds;
  if (!(sun.full_sun_min_hours > sun.partial_shade_min_hours)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ['sun_class_thresholds', 'partial_shade_min_hours'],
      message: t('pages.sites.thresholds.partialBelowFull'),
    });
  }
  if (!(sun.partial_shade_min_hours > sun.shade_min_hours)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ['sun_class_thresholds', 'shade_min_hours'],
      message: t('pages.sites.thresholds.shadeBelowPartial'),
    });
  }
  if (!isDayOfYear(sun.reference_month, sun.reference_day)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ['sun_class_thresholds', 'reference_day'],
      message: t('pages.sites.thresholds.noSuchDay'),
    });
  }
  const reach = data.reach_thresholds;
  if (reach.one_side_m > reach.both_sides_m) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ['reach_thresholds', 'one_side_m'],
      message: t('pages.sites.thresholds.oneAboveBoth'),
    });
  }
}

/** A frost date needs both day and month, and the two must name a real day. */
function refineFrostDates(data: SiteFormData, ctx: z.RefinementCtx, t: TFunction): void {
  // The form hides the dates of the other types: an error there could not be seen, and nothing is sent.
  if (!isWeatherRelevantSiteType(data.type)) return;
  for (const key of FROST_DATE_KEYS) {
    const { day, month } = data.frost_dates[key];
    if (day === null && month === null) continue;
    if (day === null || month === null) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['frost_dates', key, day === null ? 'day' : 'month'],
        message: t('pages.sites.frostDates.bothRequired'),
      });
    } else if (!isDayOfYear(month, day)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['frost_dates', key, 'day'],
        message: t('pages.sites.frostDates.noSuchDay'),
      });
    }
  }
}

/** Whether month and day name a day of a leap year (29 February counts). */
export function isDayOfYear(month: number, day: number): boolean {
  if (!Number.isInteger(month) || !Number.isInteger(day)) return false;
  const date = new Date(Date.UTC(2000, month - 1, day));
  return date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

/** The form values of the thresholds from what the site answered; the defaults where it sent none. */
type ThresholdFields = Pick<SiteFormData, 'sun_class_thresholds' | 'reach_thresholds' | 'window_thresholds'>;
type SiteThresholdValues = Pick<Site, 'sun_class_thresholds' | 'reach_thresholds' | 'window_thresholds'>;

export function thresholdsToFields(site: SiteThresholdValues | null | undefined): ThresholdFields {
  return {
    sun_class_thresholds: { ...(site?.sun_class_thresholds ?? DEFAULT_SUN_CLASS_THRESHOLDS) },
    // Merged over the defaults: a backend before #2703 sends no path distance.
    reach_thresholds: { ...DEFAULT_REACH_THRESHOLDS, ...site?.reach_thresholds },
    window_thresholds: { ...(site?.window_thresholds ?? DEFAULT_WINDOW_THRESHOLDS) },
  };
}

function sameValues<T extends object>(a: T, b: T): boolean {
  return (Object.keys(a) as (keyof T)[]).every((key) => a[key] === b[key]);
}

/**
 * The thresholds the edit sends: a part the user did not change goes out as `null`, which keeps what is stored
 * (the server stores nothing for a site that never had them, so a later change of the defaults reaches it).
 */
export function thresholdsToPayload(
  data: ThresholdFields,
  site: SiteThresholdValues | null | undefined,
): {
  sun_class_thresholds: SunClassThresholds | null;
  reach_thresholds: ReachThresholds | null;
  window_thresholds: WindowThresholds | null;
} {
  const before = thresholdsToFields(site);
  return {
    sun_class_thresholds: sameValues(data.sun_class_thresholds, before.sun_class_thresholds)
      ? null
      : data.sun_class_thresholds,
    reach_thresholds: sameValues(data.reach_thresholds, before.reach_thresholds) ? null : data.reach_thresholds,
    window_thresholds: sameValues(data.window_thresholds, before.window_thresholds) ? null : data.window_thresholds,
  };
}

/**
 * The soil-water capacity default as the request carries it (REQ-037 v1.6, F-29). Only a lead sends it — a number
 * sets it, `null` clears it. Anyone else leaves the key out, which keeps the stored value: the field is read-only
 * for them, and a body without the key can never be the change the server refuses with 403.
 */
export function soilWaterDefaultToPayload(
  data: Pick<SiteFormData, 'soil_water_capacity_default_mm_per_dm'>,
  canChange: boolean,
): { soil_water_capacity_default_mm_per_dm?: number | null } {
  if (!canChange) return {};
  return { soil_water_capacity_default_mm_per_dm: data.soil_water_capacity_default_mm_per_dm ?? null };
}

/** Year written into a frost date. Only day and month count; a leap year holds 29 February. */
const FROST_DATE_YEAR = 2000;

/** The day and month of the site's frost dates as form values; the stored year is dropped. */
export function frostDatesToFields(
  site: Partial<Pick<Site, FrostDateKey>> | null | undefined,
): Pick<SiteFormData, 'frost_dates'> {
  const field = (key: FrostDateKey) => {
    const stored = site?.[key];
    if (!stored) return { day: null, month: null };
    const [, month, day] = stored.split('-').map(Number);
    return { day, month };
  };
  return {
    frost_dates: {
      last_frost_date_avg: field('last_frost_date_avg'),
      first_frost_date_avg: field('first_frost_date_avg'),
      eisheilige_date: field('eisheilige_date'),
    },
  };
}

/**
 * The frost dates the request carries: only those the user changed. A key that is left out keeps the stored date and
 * its origin; `null` clears it, and the server then falls back to the value of the climate zone, if there is one.
 * A site type whose form hides the dates sends none.
 */
export function frostDatesToPayload(
  data: Pick<SiteFormData, 'type' | 'frost_dates'>,
  site: Partial<Pick<Site, FrostDateKey>> | null | undefined,
): Partial<Record<FrostDateKey, string | null>> {
  const before = frostDatesToFields(site).frost_dates;
  const payload: Partial<Record<FrostDateKey, string | null>> = {};
  if (!isWeatherRelevantSiteType(data.type)) return payload;
  for (const key of FROST_DATE_KEYS) {
    const { day, month } = data.frost_dates[key];
    if (day === before[key].day && month === before[key].month) continue;
    payload[key] =
      day === null || month === null
        ? null
        : `${FROST_DATE_YEAR}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
  }
  return payload;
}

/**
 * The zone that applies to a site: the structured one, which the server prefers, else what the older `climate_zone`
 * field holds (a zone, or free text).
 */
export function shownClimateZone(site: Pick<Site, 'climate_zone' | 'hardiness_zone'>): string {
  return site.hardiness_zone || site.climate_zone;
}

/**
 * What `climate_zone` holds beside another zone that applies, or `null`: free text, or a zone chosen before #3517,
 * when a choice in the form had no effect. Shown next to the field, so that nobody loses it unseen.
 */
export function climateZoneWithoutEffect(
  site: Pick<Site, 'climate_zone' | 'hardiness_zone'> | null | undefined,
): string | null {
  if (!site?.hardiness_zone || !site.climate_zone) return null;
  // The server reads `7A` as `7a`; that is no other value.
  if (site.climate_zone.trim().toLowerCase() === site.hardiness_zone) return null;
  return site.climate_zone;
}

/**
 * The zone as the edit sends it: nothing unless the user changed it, so a zone derived from the coordinates stays
 * derived. A chosen zone replaces text in `climate_zone` only when that text was what the field showed.
 */
export function climateZoneToPayload(
  value: string,
  site: Pick<Site, 'climate_zone' | 'hardiness_zone'> | null | undefined,
): Pick<SiteCreate, 'climate_zone' | 'hardiness_zone'> {
  if (site && value === shownClimateZone(site)) return {};
  if (!value) return { climate_zone: '', hardiness_zone: null };
  return site?.hardiness_zone ? { hardiness_zone: value } : { climate_zone: value, hardiness_zone: value };
}

/** Maps the two coordinate fields to the API `gps_coordinates` tuple (or null). */
export function gpsToPayload(data: SiteFormData): [number, number] | null {
  if (data.gps_lat === '' || data.gps_lon === '') return null;
  return [Number(data.gps_lat), Number(data.gps_lon)];
}

/** Maps an API `gps_coordinates` tuple back to the two form coordinate fields. */
export function gpsToFields(
  gps: [number, number] | null | undefined,
): { gps_lat: number | ''; gps_lon: number | '' } {
  if (!gps) return { gps_lat: '', gps_lon: '' };
  return { gps_lat: gps[0], gps_lon: gps[1] };
}

/** Builds the translated `<Select>` options for the site type field. */
export function siteTypeOptions(t: TFunction): { value: SiteType; label: string }[] {
  return SITE_TYPE_VALUES.map((value) => ({
    value,
    label: t(`enums.siteType.${value}`),
  }));
}
