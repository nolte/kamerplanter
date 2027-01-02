/**
 * #3517: the climate zone in the real site form, read back at the API mock — which zone it shows, that a choice is
 * sent as the site's hardiness zone, and that an untouched zone is not sent at all.
 */
import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import SiteDetailPage from '@/pages/standorte/SiteDetailPage';
import { renderWithProviders, createTestStore, smartHomeState, tenantState } from '../helpers';
import { server } from '../mocks/server';

vi.mock('react-router-dom', async (orig) => {
  const actual = await orig<typeof import('react-router-dom')>();
  return { ...actual, useParams: () => ({ key: 'site-1' }), useNavigate: () => vi.fn() };
});

function renderSite(fields: Record<string, unknown>, detected?: Record<string, unknown>): Record<string, unknown>[] {
  const bodies: Record<string, unknown>[] = [];
  const site = {
    key: 'site-1',
    name: 'Garden',
    type: 'outdoor',
    gps_coordinates: null,
    climate_zone: '7b',
    hardiness_zone: '7b',
    hardiness_zone_source: 'derived_gps',
    total_area_m2: 50,
    timezone: 'UTC',
    created_at: '2024-01-01T00:00:00Z',
    updated_at: null,
    ...fields,
  };
  server.use(
    http.get('/api/v1/t/:tenant/sites/:key', () => HttpResponse.json(site)),
    http.post('/api/v1/t/:tenant/sites/:key/resolve-hardiness-zone', () => {
      Object.assign(site, detected);
      return HttpResponse.json({ site_key: 'site-1', zone: null, ...site });
    }),
    http.get('/api/v1/t/:tenant/sites/:key/sensors', () => HttpResponse.json([])),
    http.put('/api/v1/t/:tenant/sites/:key', async ({ request }) => {
      bodies.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json(site);
    }),
  );
  renderWithProviders(<SiteDetailPage />, {
    store: createTestStore({ ...smartHomeState(), ...tenantState('grower') }),
  });
  return bodies;
}

const zoneField = () => screen.findByTestId('form-field-climate_zone');

async function choose(user: ReturnType<typeof userEvent.setup>, option: string): Promise<void> {
  await user.click(within(await zoneField()).getByRole('combobox'));
  await user.click(await screen.findByTestId(`form-option-climate_zone-${option}`));
}

async function save(user: ReturnType<typeof userEvent.setup>, bodies: unknown[]): Promise<void> {
  await user.click(screen.getByTestId('form-submit-button'));
  await waitFor(() => expect(bodies).toHaveLength(1));
}

describe('Site form — climate zone', () => {
  beforeEach(() => {
    i18n.changeLanguage('en');
  });
  afterEach(() => {
    cleanup();
  });

  it('sends a chosen zone as the hardiness zone', async () => {
    const bodies = renderSite({});
    const user = userEvent.setup();

    await choose(user, '8a');
    await save(user, bodies);

    expect(bodies[0]).toHaveProperty('hardiness_zone', '8a');
  });

  it('sends no zone when it was not touched', async () => {
    const bodies = renderSite({});
    const user = userEvent.setup();

    await zoneField();
    await save(user, bodies);

    expect(bodies[0]).not.toHaveProperty('climate_zone');
    expect(bodies[0]).not.toHaveProperty('hardiness_zone');
  });

  it('clears the zone in both fields', async () => {
    const bodies = renderSite({});
    const user = userEvent.setup();

    await choose(user, 'none');
    await save(user, bodies);

    expect(bodies[0]).toMatchObject({ climate_zone: '', hardiness_zone: null });
  });

  it.each(['8a', 'temperate'])('shows the zone that applies and names the stored "%s"', async (stored) => {
    const bodies = renderSite({ climate_zone: stored });
    const user = userEvent.setup();

    expect(within(await zoneField()).getByRole('combobox')).toHaveTextContent('7b');
    expect(within(await zoneField()).getByRole('combobox')).toHaveAccessibleDescription(new RegExp(stored));

    await choose(user, '8a');
    await save(user, bodies);

    expect(bodies[0]).toHaveProperty('hardiness_zone', '8a');
    // The text in the older field is not overwritten by a choice made beside it.
    expect(bodies[0]).not.toHaveProperty('climate_zone');
  });

  it('shows text while there is no zone and replaces it with the chosen one', async () => {
    const bodies = renderSite({ climate_zone: 'temperate', hardiness_zone: null, hardiness_zone_source: 'manual' });
    const user = userEvent.setup();

    expect(within(await zoneField()).getByRole('combobox')).toHaveTextContent('temperate');
    expect(screen.queryByTestId('climate-zone-without-effect')).toBeNull();
    await choose(user, '8a');
    await save(user, bodies);

    expect(bodies[0]).toMatchObject({ climate_zone: '8a', hardiness_zone: '8a' });
  });

  it('reads another spelling of the same zone as no other value', async () => {
    renderSite({ climate_zone: '7B' });

    await zoneField();
    expect(screen.queryByTestId('climate-zone-without-effect')).toBeNull();
  });

  const gps = { gps_coordinates: [52.5, 13.4] };
  const nameInput = async () => within(await screen.findByTestId('form-field-name')).getByRole('textbox');

  it('keeps unsaved edits when the detection keeps the zone', async () => {
    const bodies = renderSite({ ...gps, hardiness_zone_source: 'manual' });
    const user = userEvent.setup();

    await user.type(await nameInput(), ' 2');
    await choose(user, '8a');
    await user.click(screen.getByTestId('hardiness-detect-button'));
    await screen.findByText(/chosen by hand and stays/);

    expect(await nameInput()).toHaveValue('Garden 2');
    await save(user, bodies);
    expect(bodies[0]).toMatchObject({ name: 'Garden 2', hardiness_zone: '8a' });
  });

  it('refreshes zone and frost dates after a detection and keeps the other unsaved edits', async () => {
    const bodies = renderSite(gps, {
      climate_zone: '6b',
      hardiness_zone: '6b',
      last_frost_date_avg: '2027-05-09',
      last_frost_date_source: 'zone',
    });
    const user = userEvent.setup();

    await user.type(await nameInput(), ' 2');
    await choose(user, '8a');
    await user.click(screen.getByTestId('hardiness-detect-button'));
    await waitFor(async () => expect(within(await zoneField()).getByRole('combobox')).toHaveTextContent('6b'));

    expect(await nameInput()).toHaveValue('Garden 2');
    expect(
      within(screen.getByTestId('form-field-frost_dates.last_frost_date_avg.day')).getByRole('spinbutton'),
    ).toHaveValue(9);
    await save(user, bodies);
    expect(bodies[0]).toMatchObject({ name: 'Garden 2' });
    expect(bodies[0]).not.toHaveProperty('hardiness_zone');
    expect(bodies[0]).not.toHaveProperty('last_frost_date_avg');
  });

  it('does not complete a half-entered frost date with the one of the zone', async () => {
    renderSite(gps, { last_frost_date_avg: '2027-05-09', last_frost_date_source: 'zone' });
    const user = userEvent.setup();
    const day = async () =>
      within(await screen.findByTestId('form-field-frost_dates.last_frost_date_avg.day')).getByRole('spinbutton');

    await user.type(await day(), '10');
    await user.click(screen.getByTestId('hardiness-detect-button'));
    await screen.findByText(/determined from coordinates/);

    await waitFor(async () => expect(await day()).toHaveValue(10));
    expect(screen.getByTestId('form-field-frost_dates.last_frost_date_avg.month')).not.toHaveTextContent('May');
  });
});
