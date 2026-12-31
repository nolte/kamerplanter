import { describe, it, expect } from 'vitest';
import type { ReachThresholds, SiteType } from '@/api/types';
import { INDOOR_PLAN_SITE_TYPES } from '@/features/gardenPlanner/model/siteKind';
import {
  SITE_TYPE_VALUES,
  WEATHER_RELEVANT_SITE_TYPES,
  isWeatherRelevantSiteType,
  buildSiteResolver,
  gpsToPayload,
  gpsToFields,
  siteTypeOptions,
  isDayOfYear,
  thresholdsToFields,
  thresholdsToPayload,
  frostDatesToFields,
  frostDatesToPayload,
  type SiteFormData,
} from '@/pages/standorte/siteForm';

type Resolver = ReturnType<typeof buildSiteResolver>;
const identityT = ((key: string) => key) as unknown as Parameters<typeof buildSiteResolver>[0];

async function runResolver(resolver: Resolver, values: SiteFormData) {
  return resolver(
    values,
    undefined,
    { fields: {}, shouldUseNativeValidation: false, criteriaMode: 'firstError', names: [] },
  );
}

const baseForm: SiteFormData = {
  name: 'Site',
  type: 'balcony',
  gps_lat: '',
  gps_lon: '',
  climate_zone: '',
  total_area_m2: 0,
  timezone: 'UTC',
  ...thresholdsToFields(null),
  soil_water_capacity_default_mm_per_dm: null,
  ...frostDatesToFields(null),
};

describe('siteForm — WEATHER_RELEVANT_SITE_TYPES SSOT', () => {
  it('treats outdoor, greenhouse and balcony as weather-relevant', () => {
    expect(isWeatherRelevantSiteType('outdoor')).toBe(true);
    expect(isWeatherRelevantSiteType('greenhouse')).toBe(true);
    expect(isWeatherRelevantSiteType('balcony')).toBe(true);
  });

  it('keeps genuinely indoor types disabled', () => {
    expect(isWeatherRelevantSiteType('indoor')).toBe(false);
    expect(isWeatherRelevantSiteType('windowsill')).toBe(false);
    expect(isWeatherRelevantSiteType('grow_tent')).toBe(false);
  });

  it('handles null/undefined defensively', () => {
    expect(isWeatherRelevantSiteType(null)).toBe(false);
    expect(isWeatherRelevantSiteType(undefined)).toBe(false);
  });

  it('mirrors the frost-exposed set exactly (no drift)', () => {
    expect([...WEATHER_RELEVANT_SITE_TYPES].sort()).toEqual(
      (['balcony', 'greenhouse', 'outdoor'] satisfies SiteType[]).sort(),
    );
  });

  it('every weather-relevant type is a selectable site type', () => {
    for (const type of WEATHER_RELEVANT_SITE_TYPES) {
      expect(SITE_TYPE_VALUES).toContain(type);
    }
  });

  it('every selectable type is classified deterministically', () => {
    for (const type of SITE_TYPE_VALUES) {
      expect(typeof isWeatherRelevantSiteType(type)).toBe('boolean');
    }
  });
});

describe('siteForm — GPS mapping is site-type agnostic', () => {
  it('persists coordinates for a balcony site', () => {
    expect(gpsToPayload({ ...baseForm, type: 'balcony', gps_lat: 52.5, gps_lon: 13.4 })).toEqual([
      52.5, 13.4,
    ]);
  });

  it('returns null when a balcony site has no coordinates', () => {
    expect(gpsToPayload({ ...baseForm, type: 'balcony' })).toBeNull();
  });

  it('round-trips balcony coordinates back into form fields', () => {
    expect(gpsToFields([52.5, 13.4])).toEqual({ gps_lat: 52.5, gps_lon: 13.4 });
    expect(gpsToFields(null)).toEqual({ gps_lat: '', gps_lon: '' });
    expect(gpsToFields(undefined)).toEqual({ gps_lat: '', gps_lon: '' });
  });

  it('returns null when only one coordinate is filled', () => {
    expect(gpsToPayload({ ...baseForm, gps_lat: 52.5, gps_lon: '' })).toBeNull();
    expect(gpsToPayload({ ...baseForm, gps_lat: '', gps_lon: 13.4 })).toBeNull();
  });
});

describe('siteForm — buildSiteResolver GPS validation', () => {
  it('accepts a balcony site with a valid coordinate pair', async () => {
    const resolver = buildSiteResolver(identityT);
    const result = await runResolver(resolver, { ...baseForm, gps_lat: 48.1, gps_lon: 11.6 });
    expect(result.errors).toEqual({});
  });

  it('accepts a balcony site with no coordinates', async () => {
    const resolver = buildSiteResolver(identityT);
    const result = await runResolver(resolver, { ...baseForm });
    expect(result.errors).toEqual({});
  });

  it('rejects a single (unpaired) coordinate', async () => {
    const resolver = buildSiteResolver(identityT);
    const result = await runResolver(resolver, { ...baseForm, gps_lat: 48.1, gps_lon: '' });
    expect(result.errors.gps_lon).toBeTruthy();
  });

  it('rejects an out-of-range latitude', async () => {
    const resolver = buildSiteResolver(identityT);
    const result = await runResolver(resolver, { ...baseForm, gps_lat: 999, gps_lon: 11.6 });
    expect(result.errors.gps_lat).toBeTruthy();
  });

  it('rejects an out-of-range longitude', async () => {
    const resolver = buildSiteResolver(identityT);
    const result = await runResolver(resolver, { ...baseForm, gps_lat: 48.1, gps_lon: 999 });
    expect(result.errors.gps_lon).toBeTruthy();
  });
});

describe('siteForm — siteTypeOptions', () => {
  it('builds a translated option per selectable site type', () => {
    const t = ((key: string) => key) as unknown as Parameters<typeof siteTypeOptions>[0];
    const options = siteTypeOptions(t);
    expect(options).toHaveLength(SITE_TYPE_VALUES.length);
    expect(options.map((o) => o.value)).toEqual([...SITE_TYPE_VALUES]);
    expect(options.find((o) => o.value === 'balcony')?.label).toBe('enums.siteType.balcony');
  });
});

describe('siteForm — garden-planning thresholds (REQ-053 WP 8.24)', () => {
  const sun = (patch: Partial<SiteFormData['sun_class_thresholds']>) => ({
    ...baseForm,
    sun_class_thresholds: { ...baseForm.sun_class_thresholds, ...patch },
  });
  const reach = (patch: Partial<SiteFormData['reach_thresholds']>) => ({
    ...baseForm,
    reach_thresholds: { ...baseForm.reach_thresholds, ...patch },
  });

  it('starts from the RHS sun classes on 21 June, the reach 1.2 / 0.6 m and the window radius 1.5 m', () => {
    expect(thresholdsToFields(null)).toEqual({
      sun_class_thresholds: {
        full_sun_min_hours: 6,
        partial_shade_min_hours: 3,
        shade_min_hours: 2,
        reference_month: 6,
        reference_day: 21,
      },
      reach_thresholds: { both_sides_m: 1.2, one_side_m: 0.6, path_access_max_distance_m: 0.3 },
      window_thresholds: { suggestion_radius_m: 1.5 },
    });
  });

  it.each([0.1, 1.5, 10])('accepts a window radius of %s m (GP-FR-181)', async (value) => {
    const data = { ...baseForm, window_thresholds: { suggestion_radius_m: value } };
    const result = await runResolver(buildSiteResolver(identityT), data);
    expect(result.errors).toEqual({});
  });

  it.each([0, -1, 10.5])('refuses a window radius of %s m (GP-FR-181)', async (value) => {
    const data = { ...baseForm, window_thresholds: { suggestion_radius_m: value } };
    const result = await runResolver(buildSiteResolver(identityT), data);
    expect(result.errors.window_thresholds?.suggestion_radius_m).toBeTruthy();
  });

  it('fills the path distance a backend before #2703 does not send with its 0.3 m default', () => {
    const fields = thresholdsToFields({
      sun_class_thresholds: undefined,
      reach_thresholds: { both_sides_m: 1.4, one_side_m: 0.7 } as ReachThresholds,
    });
    expect(fields.reach_thresholds).toEqual({ both_sides_m: 1.4, one_side_m: 0.7, path_access_max_distance_m: 0.3 });
  });

  it.each([0, 0.3, 1])('accepts a path distance of %s m', async (value) => {
    const result = await runResolver(buildSiteResolver(identityT), reach({ path_access_max_distance_m: value }));
    expect(result.errors).toEqual({});
  });

  it.each([-0.1, 1.01, 30])('refuses a path distance of %s m (0 to 1 m)', async (value) => {
    const result = await runResolver(buildSiteResolver(identityT), reach({ path_access_max_distance_m: value }));
    expect(result.errors.reach_thresholds?.path_access_max_distance_m).toBeTruthy();
  });

  it('accepts the defaults and other descending bounds', async () => {
    const resolver = buildSiteResolver(identityT);
    expect((await runResolver(resolver, baseForm)).errors).toEqual({});
    expect(
      (await runResolver(resolver, sun({ full_sun_min_hours: 8, partial_shade_min_hours: 4, shade_min_hours: 1 })))
        .errors,
    ).toEqual({});
  });

  it.each([
    ['full_sun_min_hours', 0],
    ['partial_shade_min_hours', -1],
    ['shade_min_hours', 0],
  ] as const)('refuses %s = %s (bounds must be more than 0)', async (field, value) => {
    const result = await runResolver(buildSiteResolver(identityT), sun({ [field]: value }));
    expect(result.errors.sun_class_thresholds).toBeTruthy();
  });

  it('refuses bounds that are not strictly descending', async () => {
    const resolver = buildSiteResolver(identityT);
    const equal = await runResolver(resolver, sun({ partial_shade_min_hours: 6 }));
    expect(equal.errors.sun_class_thresholds?.partial_shade_min_hours?.message).toBe(
      'pages.sites.thresholds.partialBelowFull',
    );
    const inverted = await runResolver(resolver, sun({ shade_min_hours: 4 }));
    expect(inverted.errors.sun_class_thresholds?.shade_min_hours?.message).toBe(
      'pages.sites.thresholds.shadeBelowPartial',
    );
  });

  it('refuses a reference day that does not exist and takes 29 February', async () => {
    const resolver = buildSiteResolver(identityT);
    const result = await runResolver(resolver, sun({ reference_month: 2, reference_day: 30 }));
    expect(result.errors.sun_class_thresholds?.reference_day?.message).toBe('pages.sites.thresholds.noSuchDay');
    expect(isDayOfYear(2, 29)).toBe(true);
    expect(isDayOfYear(4, 31)).toBe(false);
  });

  it.each([
    [{ both_sides_m: 0 }],
    [{ one_side_m: -0.5 }],
  ])('refuses a reach of 0 or less: %o', async (patch) => {
    const result = await runResolver(buildSiteResolver(identityT), reach(patch));
    expect(result.errors.reach_thresholds).toBeTruthy();
  });

  it('refuses a one-side reach above the two-side reach', async () => {
    const result = await runResolver(buildSiteResolver(identityT), reach({ both_sides_m: 1, one_side_m: 1.1 }));
    expect(result.errors.reach_thresholds?.one_side_m?.message).toBe('pages.sites.thresholds.oneAboveBoth');
  });

  it('sends only the part that changed; an unchanged part keeps what is stored (null)', () => {
    const site = thresholdsToFields(null);
    expect(thresholdsToPayload(site, null)).toEqual({
      sun_class_thresholds: null,
      reach_thresholds: null,
      window_thresholds: null,
    });
    const changed = { ...site, reach_thresholds: { both_sides_m: 1.5, one_side_m: 0.6, path_access_max_distance_m: 0.3 } };
    expect(thresholdsToPayload(changed, null)).toEqual({
      sun_class_thresholds: null,
      reach_thresholds: { both_sides_m: 1.5, one_side_m: 0.6, path_access_max_distance_m: 0.3 },
      window_thresholds: null,
    });
    const window = { ...site, window_thresholds: { suggestion_radius_m: 2 } };
    expect(thresholdsToPayload(window, null)).toMatchObject({ window_thresholds: { suggestion_radius_m: 2 } });
  });
});

describe('INDOOR_PLAN_SITE_TYPES (REQ-053 WP 10.8, GP-FR-182)', () => {
  it('splits the site types with the weather-relevant ones, as the backend derives the one from the other', () => {
    const both = [...INDOOR_PLAN_SITE_TYPES, ...WEATHER_RELEVANT_SITE_TYPES];
    expect(new Set(both).size).toBe(both.length);
    expect([...both].sort()).toEqual([...SITE_TYPE_VALUES].sort());
  });
});

describe('siteForm — frost dates (#3467)', () => {
  const site = { last_frost_date_avg: '2026-05-08', first_frost_date_avg: null, eisheilige_date: '2026-05-13' };
  const dates = (last: { day: number | null; month: number | null }): SiteFormData => ({
    ...baseForm,
    frost_dates: { ...frostDatesToFields(null).frost_dates, last_frost_date_avg: last },
  });

  it('reads day and month and drops the stored year', () => {
    expect(frostDatesToFields(site).frost_dates).toEqual({
      last_frost_date_avg: { day: 8, month: 5 },
      first_frost_date_avg: { day: null, month: null },
      eisheilige_date: { day: 13, month: 5 },
    });
  });

  it('sends only a changed date, null for a cleared one', () => {
    const { frost_dates } = frostDatesToFields(site);
    expect(frostDatesToPayload({ type: 'outdoor', frost_dates }, site)).toEqual({});
    expect(
      frostDatesToPayload(
        {
          type: 'outdoor',
          frost_dates: {
            last_frost_date_avg: { day: null, month: null },
            first_frost_date_avg: { day: 29, month: 2 },
            eisheilige_date: frost_dates.eisheilige_date,
          },
        },
        site,
      ),
    ).toEqual({ last_frost_date_avg: null, first_frost_date_avg: '2000-02-29' });
  });

  it.each([
    [{ day: 15, month: null }, 'month', 'pages.sites.frostDates.bothRequired'],
    [{ day: null, month: 5 }, 'day', 'pages.sites.frostDates.bothRequired'],
    [{ day: 31, month: 4 }, 'day', 'pages.sites.frostDates.noSuchDay'],
  ])('refuses %o', async (value, field, message) => {
    const { errors } = await runResolver(buildSiteResolver(identityT), dates(value));
    expect(errors).toMatchObject({ frost_dates: { last_frost_date_avg: { [field]: { message } } } });
  });

  it('neither checks nor sends the dates of a type whose form hides them', async () => {
    const hidden: SiteFormData = { ...dates({ day: 15, month: null }), type: 'indoor' };
    const { errors } = await runResolver(buildSiteResolver(identityT), hidden);
    expect(errors).toEqual({});
    expect(frostDatesToPayload(hidden, site)).toEqual({});
  });

  it('accepts an empty date and 29 February', async () => {
    for (const value of [{ day: null, month: null }, { day: 29, month: 2 }]) {
      const { errors } = await runResolver(buildSiteResolver(identityT), dates(value));
      expect(errors).toEqual({});
    }
  });
});
