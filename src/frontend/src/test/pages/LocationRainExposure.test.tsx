/**
 * F-29 acceptance-10 (UI side): the three-valued "rain counts here" override of a location — the site type's default
 * (`null`), yes (`true`), no (`false`) — set by the lead on the location form; read-only for everyone else, whose
 * save leaves the key out. Every case renders the real form and reads the request body at the API mock.
 */
import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import LocationDetailPage from '@/pages/standorte/LocationDetailPage';
import LocationCreateDialog from '@/pages/standorte/LocationCreateDialog';
import { renderWithProviders, createTestStore, tenantState } from '../helpers';
import { server } from '../mocks/server';

vi.mock('react-router-dom', async (orig) => {
  const actual = await orig<typeof import('react-router-dom')>();
  return { ...actual, useParams: () => ({ key: 'loc-1' }), useNavigate: () => vi.fn() };
});

const location = {
  key: 'loc-1',
  site_key: 'site-1',
  name: 'Cold frame',
  location_type_key: 'lt-bed',
  parent_location_key: null,
  depth: 0,
  path: 'Cold frame',
  area_m2: 2,
  orientation: null,
  light_type: 'natural',
  irrigation_system: 'manual',
  lights_on: null,
  lights_off: null,
  use_dynamic_sunrise: false,
  frost_exposed: null,
  tank_key: null,
  created_at: '2024-01-01T00:00:00Z',
  updated_at: null,
};

function useLocation(rainExposed: boolean | null, siteType = 'outdoor') {
  server.use(
    http.get('/api/v1/t/:tenant/locations/:key', () => HttpResponse.json({ ...location, rain_exposed: rainExposed })),
    http.get('/api/v1/t/:tenant/sites/:key', () =>
      HttpResponse.json({ key: 'site-1', name: 'Garden', type: siteType }),
    ),
    http.get('/api/v1/t/:tenant/locations/:key/children', () => HttpResponse.json([])),
    http.get('/api/v1/t/:tenant/slots', () => HttpResponse.json([])),
    http.get('/api/v1/t/:tenant/tanks', () => HttpResponse.json([])),
    http.get('/api/v1/t/:tenant/locations/:key/sensors', () => HttpResponse.json([])),
    http.get('/api/v1/t/:tenant/planting-runs', () => HttpResponse.json([])),
    http.get('/api/v1/t/:tenant/plant-instances', () => HttpResponse.json([])),
  );
}

function capturePut(): Record<string, unknown>[] {
  const bodies: Record<string, unknown>[] = [];
  server.use(
    http.put('/api/v1/t/:tenant/locations/:key', async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      bodies.push(body);
      return HttpResponse.json({ ...location, ...body });
    }),
  );
  return bodies;
}

const renderPageAs = (role: 'viewer' | 'grower' | 'lead') =>
  renderWithProviders(<LocationDetailPage />, { store: createTestStore(tenantState(role)) });

const rainSelect = () => within(screen.getByTestId('form-field-rain_exposure')).getByRole('combobox');

describe('Location form — rain exposure override (F-29 acceptance-10)', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
  });
  afterEach(() => {
    cleanup();
    i18n.changeLanguage('en');
  });

  it.each([
    ['not_counted', false],
    ['counts', true],
    ['inherit', null],
  ] as const)('lets the lead choose "%s" and sends rain_exposed=%s', async (option, expected) => {
    // Start from a different stored value each time, so every choice is a real change.
    useLocation(expected === null ? true : null);
    const bodies = capturePut();
    const user = userEvent.setup();
    renderPageAs('lead');

    await screen.findByTestId('location-rain-exposure');
    await user.click(rainSelect());
    await user.click(await screen.findByTestId(`form-option-rain_exposure-${option}`));
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toHaveProperty('rain_exposed', expected);
  });

  it.each([
    ['outdoor', 'pages.locations.rainExposureEffectCounts'],
    ['greenhouse', 'pages.locations.rainExposureEffectNotCounted'],
    ['balcony', 'pages.locations.rainExposureEffectNotCounted'],
  ] as const)('names the default of a %s site in the default option', async (siteType, effectKey) => {
    useLocation(null, siteType);
    const user = userEvent.setup();
    renderPageAs('lead');

    await screen.findByTestId('location-rain-exposure');
    await user.click(rainSelect());
    const option = await screen.findByTestId('form-option-rain_exposure-inherit');
    expect(option).toHaveTextContent(i18n.t(effectKey));
    expect(option).toHaveTextContent(i18n.t(`enums.siteType.${siteType}`));
  });

  it.each(['grower', 'viewer'] as const)(
    'shows the override read-only to a %s and leaves the key out of the save',
    async (role) => {
      useLocation(false);
      const bodies = capturePut();
      const user = userEvent.setup();
      renderPageAs(role);

      await screen.findByTestId('location-rain-exposure');
      const select = rainSelect();
      await waitFor(() => expect(select).toHaveTextContent(i18n.t('enums.rainExposure.not_counted')));
      expect(select).toHaveAttribute('aria-disabled', 'true');
      expect(screen.getByTestId('location-rain-exposure-lead-only-hint')).toHaveTextContent(
        i18n.t('pages.locations.rainExposureLeadOnlyHint'),
      );
      await user.click(select);
      expect(screen.queryByTestId('form-option-rain_exposure-counts')).toBeNull();

      await user.click(screen.getByTestId('form-submit-button'));
      await waitFor(() => expect(bodies).toHaveLength(1));
      expect(bodies[0]).not.toHaveProperty('rain_exposed');
    },
  );
});

describe('Location create dialog — rain exposure override (F-29 acceptance-10)', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
  });
  afterEach(() => {
    cleanup();
    i18n.changeLanguage('en');
  });

  function capturePost(): Record<string, unknown>[] {
    const bodies: Record<string, unknown>[] = [];
    server.use(
      http.post('/api/v1/t/:tenant/locations', async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        bodies.push(body);
        return HttpResponse.json({ ...location, ...body }, { status: 201 });
      }),
    );
    return bodies;
  }

  it('sends the override the lead chooses with the new location', async () => {
    const bodies = capturePost();
    const user = userEvent.setup();
    renderWithProviders(<LocationCreateDialog siteKey="site-1" open onClose={() => {}} onCreated={() => {}} />, {
      store: createTestStore(tenantState('lead')),
    });

    await user.type(within(await screen.findByTestId('form-field-name')).getByRole('textbox'), 'Cold frame');
    await user.click(rainSelect());
    await user.click(await screen.findByTestId('form-option-rain_exposure-not_counted'));
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toHaveProperty('rain_exposed', false);
  });

  it('keeps the override read-only for a grower and creates the location without the key', async () => {
    const bodies = capturePost();
    const user = userEvent.setup();
    renderWithProviders(<LocationCreateDialog siteKey="site-1" open onClose={() => {}} onCreated={() => {}} />, {
      store: createTestStore(tenantState('grower')),
    });

    await user.type(within(await screen.findByTestId('form-field-name')).getByRole('textbox'), 'Cold frame');
    expect(rainSelect()).toHaveAttribute('aria-disabled', 'true');
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).not.toHaveProperty('rain_exposed');
  });
});
