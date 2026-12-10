import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { server } from '@/test/mocks/server';
import { createStoreWithTenantRole, renderWithProviders } from '@/test/helpers';
import WeatherSourceSection from '@/pages/standorte/WeatherSourceSection';
import type {
  AvailableSourcesResponse,
  WeatherSourceConfigResponse,
} from '@/api/types';

/**
 * REQ-046 §4.1 (PR-5) — weather-source configurator: two-way switch, HA gating
 * without a token, connection-test flow and up/down reordering (D3).
 */

const SITE = 'site-1';
const T = 'test-tenant';

const AVAILABLE: AvailableSourcesResponse = {
  ha_token_set: true,
  sources: [
    { source_name: 'open-meteo', kind: 'public', requires_api_key: false },
    { source_name: 'dwd', kind: 'public', requires_api_key: false },
    { source_name: 'openweathermap', kind: 'public', requires_api_key: true },
    { source_name: 'ha_weather', kind: 'home_assistant', requires_api_key: false },
  ],
};

const TWO_SOURCE_CONFIG: WeatherSourceConfigResponse = {
  site_key: SITE,
  enabled: true,
  sources: [
    { source_name: 'open-meteo', kind: 'public', enabled: true, public_config: { api_key_set: false } },
    { source_name: 'dwd', kind: 'public', enabled: true, public_config: { api_key_set: false } },
  ],
};

interface Opts {
  config?: WeatherSourceConfigResponse;
  available?: AvailableSourcesResponse;
  testReachable?: boolean;
  /** F-28: what the PUT answers (default: the loaded config). */
  putResponse?: WeatherSourceConfigResponse;
  sensorEntities?: { entity_id: string; friendly_name: string }[];
}

function setup(opts: Opts = {}, role: 'viewer' | 'grower' | 'lead' = 'lead') {
  let putBody: unknown = null;
  let testBody: unknown = null;

  const config = opts.config ?? {
    site_key: SITE,
    enabled: true,
    sources: [],
  };

  server.use(
    http.get(`/api/v1/t/${T}/sites/${SITE}/weather-source`, () => HttpResponse.json(config)),
    http.get(`/api/v1/t/${T}/weather-sources/available`, () =>
      HttpResponse.json(opts.available ?? AVAILABLE),
    ),
    http.put(`/api/v1/t/${T}/sites/${SITE}/weather-source`, async ({ request }) => {
      putBody = await request.json();
      return HttpResponse.json(opts.putResponse ?? config);
    }),
    http.post(`/api/v1/t/${T}/sites/${SITE}/weather-sources/test`, async ({ request }) => {
      testBody = await request.json();
      const reachable = opts.testReachable ?? true;
      return HttpResponse.json(
        reachable
          ? {
              reachable: true,
              preview: [
                {
                  forecast_date: '2026-07-06',
                  temp_min_c: 12,
                  temp_max_c: 24,
                  precipitation_mm: 0,
                  source: 'open-meteo',
                  data_kind: 'forecast',
                  is_current_conditions: false,
                },
              ],
              error: null,
            }
          : { reachable: false, preview: [], error: 'connection refused' },
      );
    }),
    http.get(`/api/v1/t/${T}/ha/weather-entities`, () =>
      HttpResponse.json([
        { entity_id: 'weather.home', friendly_name: 'Home' },
      ]),
    ),
    http.get(`/api/v1/t/${T}/ha/sensor-entities`, () =>
      HttpResponse.json(
        opts.sensorEntities ?? [{ entity_id: 'sensor.outdoor_temp', friendly_name: 'Outdoor temperature' }],
      ),
    ),
  );

  // MT-015 (#2112): the HA entity pickers need the `technical` scope.
  const result = renderWithProviders(<WeatherSourceSection siteKey={SITE} />, {
    store: createStoreWithTenantRole(role, ['technical']),
  });
  return { ...result, getPutBody: () => putBody, getTestBody: () => testBody };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe('WeatherSourceSection', () => {
  it('renders the loaded priority list with source + kind badges', async () => {
    setup({ config: TWO_SOURCE_CONFIG });
    expect(await screen.findByTestId('weather-entry-0')).toBeInTheDocument();
    const first = screen.getByTestId('weather-entry-0');
    expect(within(first).getByText('Open-Meteo')).toBeInTheDocument();
    expect(within(first).getByText('#1')).toBeInTheDocument();
    expect(screen.getByTestId('weather-entry-1')).toBeInTheDocument();
  });

  it('shows an empty state when no source is configured', async () => {
    setup();
    expect(await screen.findByTestId('weather-add-source-button')).toBeInTheDocument();
    expect(screen.queryByTestId('weather-entry-0')).not.toBeInTheDocument();
  });

  it('reorders sources with the up/down buttons (index 0 = highest priority)', async () => {
    const user = userEvent.setup();
    setup({ config: TWO_SOURCE_CONFIG });
    await screen.findByTestId('weather-entry-0');
    // Initially open-meteo is #1.
    expect(within(screen.getByTestId('weather-entry-0')).getByText('Open-Meteo')).toBeInTheDocument();
    // Move the second entry (dwd) up.
    await user.click(screen.getByTestId('weather-move-up-1'));
    await waitFor(() => {
      expect(
        within(screen.getByTestId('weather-entry-0')).getByText('German Weather Service (DWD)'),
      ).toBeInTheDocument();
    });
    // The top entry can no longer move up.
    expect(screen.getByTestId('weather-move-up-0')).toBeDisabled();
  });

  it('adds a public source via the two-way dialog (public branch)', async () => {
    const user = userEvent.setup();
    const { getPutBody } = setup();
    await user.click(await screen.findByTestId('weather-add-source-button'));
    expect(await screen.findByTestId('weather-source-add-dialog')).toBeInTheDocument();
    // Public is the default branch; provider select is shown.
    expect(screen.getByTestId('weather-provider-select')).toBeInTheDocument();
    await user.click(screen.getByTestId('weather-source-add-confirm'));
    // Entry appears in the list.
    expect(await screen.findByTestId('weather-entry-0')).toBeInTheDocument();
    // Save persists it via PUT.
    await user.click(screen.getByTestId('weather-save-button'));
    await waitFor(() => expect(getPutBody()).not.toBeNull());
    const body = getPutBody() as { sources: { source_name: string; kind: string }[] };
    expect(body.sources[0].kind).toBe('public');
  });

  it('switches to the Home Assistant branch and reveals mode toggles', async () => {
    const user = userEvent.setup();
    setup();
    await user.click(await screen.findByTestId('weather-add-source-button'));
    await screen.findByTestId('weather-source-add-dialog');
    await user.click(screen.getByTestId('weather-kind-ha'));
    // Mode toggles appear; default mode A shows the weather-entity autocomplete.
    expect(await screen.findByTestId('ha-mode-weather-entity')).toBeInTheDocument();
    expect(screen.getByTestId('ha-mode-sensor-mapping')).toBeInTheDocument();
    // Switch to mode B — per-field sensor pickers render.
    await user.click(screen.getByTestId('ha-mode-sensor-mapping'));
    expect(await screen.findByTestId('ha-sensor-temp_min_entity')).toBeInTheDocument();
    expect(screen.getByTestId('ha-sensor-pressure_entity')).toBeInTheDocument();
  });

  it('disables the HA option with a hint when no HA token is set', async () => {
    const user = userEvent.setup();
    setup({ available: { ...AVAILABLE, ha_token_set: false } });
    await user.click(await screen.findByTestId('weather-add-source-button'));
    await screen.findByTestId('weather-source-add-dialog');
    expect(screen.getByTestId('weather-kind-ha')).toBeDisabled();
    expect(screen.getByTestId('ha-token-missing-hint')).toBeInTheDocument();
  });

  it('runs a connection test and shows reachability + a value preview', async () => {
    const user = userEvent.setup();
    const { getTestBody } = setup({ config: TWO_SOURCE_CONFIG });
    await screen.findByTestId('weather-entry-0');
    await user.click(screen.getByTestId('weather-test-0'));
    const result = await screen.findByTestId('weather-test-result-0');
    expect(within(result).getByText(/reachable/i)).toBeInTheDocument();
    await waitFor(() => expect(getTestBody()).not.toBeNull());
  });

  it('shows a readable error when the tested source is unreachable', async () => {
    const user = userEvent.setup();
    setup({ config: TWO_SOURCE_CONFIG, testReachable: false });
    await screen.findByTestId('weather-entry-0');
    await user.click(screen.getByTestId('weather-test-0'));
    expect(await screen.findByTestId('weather-test-error-0')).toHaveTextContent('connection refused');
  });

  it('requires the OWM API-key field only for key-based providers', async () => {
    const user = userEvent.setup();
    setup();
    await user.click(await screen.findByTestId('weather-add-source-button'));
    await screen.findByTestId('weather-source-add-dialog');
    // Default provider (open-meteo) needs no key.
    expect(screen.queryByTestId('weather-api-key-field')).not.toBeInTheDocument();
    // Selecting OpenWeatherMap reveals the masked key field.
    const select = within(screen.getByTestId('weather-provider-select')).getByRole('combobox');
    await user.click(select);
    await user.click(await screen.findByRole('option', { name: 'OpenWeatherMap' }));
    const keyField = await screen.findByTestId('weather-api-key-field');
    expect(keyField.querySelector('input')?.type).toBe('password');
  });

  // REQ-049 §2.10 (#2181): the selection per site is the lead's. A grower sees
  // it — even with the technical scope — but gets no control the backend would
  // refuse with 403.
  it.each(['grower', 'viewer'] as const)('shows the selection read-only to a %s', async (role) => {
    setup({ config: TWO_SOURCE_CONFIG }, role);
    const first = await screen.findByTestId('weather-entry-0');
    expect(within(first).getByText('Open-Meteo')).toBeInTheDocument();
    expect(screen.getByTestId('weather-source-readonly-hint')).toBeInTheDocument();
    expect(screen.getByTestId('weather-enable-0')).toHaveClass('Mui-disabled');
    for (const id of [
      'weather-add-source-button',
      'weather-save-button',
      'weather-move-up-1',
      'weather-test-0',
      'weather-edit-0',
      'weather-remove-0',
    ]) {
      expect(screen.queryByTestId(id)).not.toBeInTheDocument();
    }
  });

  it('offers a grower no add action on an empty selection', async () => {
    setup({}, 'grower');
    expect(await screen.findByTestId('weather-source-readonly-hint')).toBeInTheDocument();
    expect(screen.queryByTestId('weather-add-source-button')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /add|hinzufügen/i })).not.toBeInTheDocument();
  });

  it('gives the lead the controls and no read-only hint', async () => {
    setup({ config: TWO_SOURCE_CONFIG }, 'lead');
    await screen.findByTestId('weather-entry-0');
    expect(screen.getByTestId('weather-save-button')).toBeInTheDocument();
    expect(screen.getByTestId('weather-test-0')).toBeInTheDocument();
    expect(screen.queryByTestId('weather-source-readonly-hint')).not.toBeInTheDocument();
  });

  // ── F-28: measured rain beside the forecast ───────────────────────────────

  const RAIN_CONFIG: WeatherSourceConfigResponse = {
    site_key: SITE,
    enabled: true,
    sources: [
      {
        source_name: 'ha_weather',
        kind: 'home_assistant',
        enabled: true,
        ha_config: {
          mode: 'sensor_mapping',
          sensor_mapping: { precipitation_entity: 'sensor.rain_today' },
          ungranted_fields: ['sensor_mapping.precipitation_entity'],
        },
      },
      { source_name: 'open-meteo', kind: 'public', enabled: true, public_config: { api_key_set: false } },
    ],
  };

  it('marks an imported binding without a grant as "Grant missing" with field names only', async () => {
    setup({ config: RAIN_CONFIG }, 'viewer');
    const first = within(await screen.findByTestId('weather-entry-0'));
    expect(first.getByTestId('weather-entry-grant-missing')).toHaveTextContent('Grant missing');
    expect(first.getByTestId('weather-entry-grant-missing-fields')).toHaveTextContent('Precipitation (mm)');
    const second = within(screen.getByTestId('weather-entry-1'));
    expect(second.queryByTestId('weather-entry-grant-missing')).not.toBeInTheDocument();
    // A field name, not the entity id (the member reads names only in this hint).
    expect(first.getByTestId('weather-entry-grant-missing-fields')).not.toHaveTextContent('sensor.rain_today');
  });

  it('does not send the grant status back when the lead saves', async () => {
    const user = userEvent.setup();
    const { getPutBody } = setup({ config: RAIN_CONFIG }, 'lead');
    await screen.findByTestId('weather-entry-0');
    await user.click(screen.getByTestId('weather-save-button'));
    await waitFor(() => expect(getPutBody()).not.toBeNull());
    const body = getPutBody() as { sources: { ha_config?: Record<string, unknown> }[] };
    expect(body.sources[0].ha_config).not.toHaveProperty('ungranted_fields');
    expect(body.sources[0].ha_config?.sensor_mapping).toEqual({ precipitation_entity: 'sensor.rain_today' });
  });

  it('shows the hints of the save beside the entry they concern', async () => {
    const user = userEvent.setup();
    setup(
      {
        config: RAIN_CONFIG,
        putResponse: {
          ...RAIN_CONFIG,
          hints: [
            { source_index: 0, field: 'sensor_mapping.precipitation_entity', code: 'unit_not_determinable' },
            {
              source_index: 0,
              field: 'sensor_mapping.precipitation_yesterday_entity',
              code: 'unit_missing_counts_as_millimetre',
            },
            { source_index: 0, field: 'sensor_mapping.precipitation_entity', code: 'device_class_not_precipitation' },
          ],
        },
      },
      'lead',
    );
    await screen.findByTestId('weather-entry-0');
    expect(screen.queryByTestId('weather-entry-hints')).not.toBeInTheDocument();
    await user.click(screen.getByTestId('weather-save-button'));
    const hints = await within(screen.getByTestId('weather-entry-0')).findByTestId('weather-entry-hints');
    expect(
      within(hints).getByTestId('weather-hint-sensor_mapping.precipitation_entity-unit_not_determinable'),
    ).toHaveTextContent(
      /unit of "Precipitation \(mm\)" could not be checked.*read as millimetres.*another unit, no measurement is read/,
    );
    expect(
      within(hints).getByTestId(
        'weather-hint-sensor_mapping.precipitation_yesterday_entity-unit_missing_counts_as_millimetre',
      ),
    ).toHaveTextContent(
      /reports no unit in Home Assistant.*counts as millimetres/,
    );
    expect(
      within(hints).getByTestId('weather-hint-sensor_mapping.precipitation_entity-device_class_not_precipitation'),
    ).toBeInTheDocument();
    expect(within(screen.getByTestId('weather-entry-1')).queryByTestId('weather-entry-hints')).not.toBeInTheDocument();
  });

  it('offers "Rain yesterday" only together with "Precipitation" and says the helper is read in mm', async () => {
    const user = userEvent.setup();
    const { getPutBody } = setup({
      sensorEntities: [
        { entity_id: 'sensor.rain_today', friendly_name: 'Rain today' },
        { entity_id: 'sensor.rain_yesterday', friendly_name: 'Rain yesterday' },
      ],
    });
    await user.click(await screen.findByTestId('weather-add-source-button'));
    await screen.findByTestId('weather-source-add-dialog');
    await user.click(screen.getByTestId('weather-kind-ha'));
    await user.click(await screen.findByTestId('ha-mode-sensor-mapping'));

    expect(screen.getByTestId('ha-rain-helper-hint')).toHaveTextContent(/mm/);
    const yesterday = within(screen.getByTestId('ha-sensor-precipitation_yesterday_entity')).getByRole('combobox');
    expect(yesterday).toBeDisabled();

    const today = within(screen.getByTestId('ha-sensor-precipitation_entity')).getByRole('combobox');
    await user.click(today);
    await user.click(await screen.findByRole('option', { name: /Rain today/ }));
    await waitFor(() => expect(yesterday).not.toBeDisabled());
    await user.click(yesterday);
    await user.click(await screen.findByRole('option', { name: /Rain yesterday/ }));

    await user.click(screen.getByTestId('weather-source-add-confirm'));
    await user.click(await screen.findByTestId('weather-save-button'));
    await waitFor(() => expect(getPutBody()).not.toBeNull());
    const body = getPutBody() as { sources: { ha_config: { sensor_mapping: Record<string, string> } }[] };
    expect(body.sources[0].ha_config.sensor_mapping).toMatchObject({
      precipitation_entity: 'sensor.rain_today',
      precipitation_yesterday_entity: 'sensor.rain_yesterday',
    });
  });
});
