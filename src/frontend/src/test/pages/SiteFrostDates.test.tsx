/**
 * #3467: the frost dates of a site in the real form, read back at the API mock — entering, keeping and clearing a
 * date, the origin next to it, and that the year never shows.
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

function renderSite(fields: Record<string, unknown> = {}): Record<string, unknown>[] {
  const bodies: Record<string, unknown>[] = [];
  const site = {
    key: 'site-1',
    name: 'Garden',
    type: 'outdoor',
    gps_coordinates: null,
    climate_zone: '7a',
    total_area_m2: 50,
    timezone: 'UTC',
    last_frost_date_avg: null,
    first_frost_date_avg: null,
    eisheilige_date: null,
    created_at: '2024-01-01T00:00:00Z',
    updated_at: null,
    ...fields,
  };
  server.use(
    http.get('/api/v1/t/:tenant/sites/:key', () => HttpResponse.json(site)),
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

const dayInput = (key: string) =>
  within(screen.getByTestId(`form-field-frost_dates.${key}.day`)).getByRole('spinbutton');
const source = (key: string) => screen.getByTestId(`frost-date-source-${key}`);

describe('Site form — frost dates', () => {
  beforeEach(() => {
    i18n.changeLanguage('en');
  });
  afterEach(() => {
    cleanup();
  });

  it('sends an entered day and month and nothing for the untouched dates', async () => {
    const bodies = renderSite();
    const user = userEvent.setup();

    await screen.findByTestId('site-frost-dates');
    expect(source('last_frost_date_avg')).toHaveTextContent('No date stored. Kamerplanter assumes');
    await user.type(dayInput('last_frost_date_avg'), '20');
    await user.click(within(screen.getByTestId('form-field-frost_dates.last_frost_date_avg.month')).getByRole('combobox'));
    await user.click(await screen.findByTestId('form-option-frost_dates.last_frost_date_avg.month-4'));
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toMatchObject({ last_frost_date_avg: '2000-04-20' });
    expect(bodies[0]).not.toHaveProperty('first_frost_date_avg');
    expect(bodies[0]).not.toHaveProperty('eisheilige_date');
  });

  it('names the origin and sends null for a cleared date', async () => {
    const bodies = renderSite({
      last_frost_date_avg: '2026-05-08',
      last_frost_date_source: 'zone',
      first_frost_date_avg: '2019-10-15',
      first_frost_date_source: null,
      eisheilige_date: '2000-05-13',
    });
    const user = userEvent.setup();

    await waitFor(() => expect(dayInput('last_frost_date_avg')).toHaveValue(8));
    expect(source('last_frost_date_avg')).toHaveTextContent('climate zone');
    expect(source('first_frost_date_avg')).toHaveTextContent('origin unknown');
    expect(source('eisheilige_date')).toHaveTextContent('entered by you');
    expect(screen.getByTestId('site-frost-dates')).not.toHaveTextContent(/2026|2019|2000/);

    await user.click(screen.getByTestId('frost-date-clear-eisheilige_date'));
    expect(dayInput('eisheilige_date')).toHaveValue(null);
    expect(dayInput('eisheilige_date')).toHaveFocus();
    expect(source('eisheilige_date')).toHaveTextContent('After saving, Kamerplanter assumes May 15.');
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toHaveProperty('eisheilige_date', null);
    expect(bodies[0]).not.toHaveProperty('last_frost_date_avg');
  });

  it('asks for the month of a day and sends nothing', async () => {
    const bodies = renderSite();
    const user = userEvent.setup();

    await screen.findByTestId('site-frost-dates');
    await user.type(dayInput('eisheilige_date'), '11');
    await user.click(screen.getByTestId('form-submit-button'));

    expect(await screen.findByText(/enter day and month/)).toBeInTheDocument();
    expect(bodies).toEqual([]);
  });

  it('names the earlier assumption of a greenhouse', async () => {
    renderSite({ type: 'greenhouse' });

    await waitFor(() => expect(source('last_frost_date_avg')).toHaveTextContent(/assumes May 1\./));
    expect(source('eisheilige_date')).toHaveTextContent(/assumes May 15\./);
  });

  it('is not offered for a room', async () => {
    renderSite({ type: 'indoor' });

    await screen.findByTestId('site-soil-water-section');
    expect(screen.queryByTestId('site-frost-dates')).not.toBeInTheDocument();
  });
});
