import type { PreviousDayRain, SiteWaterBalanceResponse } from '@/api/types';
import { formatDateWith } from '@/utils/formatting';

/** From this difference on, yesterday's measured and forecast rain are shown side by side (REQ-037 §4). */
export const RAIN_DIVERGENCE_THRESHOLD_MM = 10;

/** Yesterday's rain pair with every value present. */
export type RainDivergence = PreviousDayRain & {
  measured_mm: number;
  forecast_mm: number;
  forecast_fetched_at: string;
};

/**
 * Yesterday's rain pair when the widget has to point it out, else `null`: both values present, at least
 * {@link RAIN_DIVERGENCE_THRESHOLD_MM} apart, and rain credited at a location of the site at all — which
 * also leaves out a site without a demand record.
 */
export function rainDivergence(balance: SiteWaterBalanceResponse): RainDivergence | null {
  const { measured_mm, forecast_mm, forecast_fetched_at } = balance.previous_day;
  if (measured_mm == null || forecast_mm == null || forecast_fetched_at == null) return null;
  const rainCounts = balance.runs.some((run) =>
    run.days.some((day) => day.rain_inputs.some((rain) => rain.credited)),
  );
  if (!rainCounts) return null;
  // Rounded to 0.01 mm so that a difference of exactly 10 mm is not lost to floating-point noise.
  const difference = Math.round(Math.abs(measured_mm - forecast_mm) * 100) / 100;
  if (difference < RAIN_DIVERGENCE_THRESHOLD_MM) return null;
  return { ...balance.previous_day, measured_mm, forecast_mm, forecast_fetched_at };
}

/** Date and time of an instant on the site's own clock; an unusable zone is UTC, as on the server. */
export function formatSiteDateTime(value: string, timezone: string): string {
  const options: Intl.DateTimeFormatOptions = {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  };
  try {
    return formatDateWith(value, { ...options, timeZone: timezone || 'UTC' });
  } catch {
    // `Intl` throws a RangeError for a zone it does not know.
    return formatDateWith(value, { ...options, timeZone: 'UTC' });
  }
}
