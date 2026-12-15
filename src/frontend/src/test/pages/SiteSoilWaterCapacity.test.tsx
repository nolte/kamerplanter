/**
 * F-29 acceptance-8 (vitest hook): the lead sets and clears the site default of the soil-water store capacity on the
 * site form; values outside 1-30 are refused; anyone else cannot change it. Every case renders the real form and
 * reads the request body at the API mock — the path production takes.
 */
import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import SiteDetailPage from '@/pages/standorte/SiteDetailPage';
import SiteCreateDialog from '@/pages/standorte/SiteCreateDialog';
import {
  renderWithProviders,
  createStoreWithExpertise,
  createTestStore,
  smartHomeState,
  tenantState,
} from '../helpers';
import { server } from '../mocks/server';

vi.mock('react-router-dom', async (orig) => {
  const actual = await orig<typeof import('react-router-dom')>();
  return { ...actual, useParams: () => ({ key: 'site-1' }), useNavigate: () => vi.fn() };
});

const FIELD = 'soil_water_capacity_default_mm_per_dm';

function useSite(capacity: number | null) {
  server.use(
    http.get('/api/v1/t/:tenant/sites/:key', () =>
      HttpResponse.json({
        key: 'site-1',
        name: 'Garden',
        type: 'outdoor',
        gps_coordinates: null,
        climate_zone: '8b',
        total_area_m2: 50,
        timezone: 'UTC',
        soil_water_capacity_default_mm_per_dm: capacity,
        created_at: '2024-01-01T00:00:00Z',
        updated_at: null,
      }),
    ),
    http.get('/api/v1/t/:tenant/sites/:key/sensors', () => HttpResponse.json([])),
  );
}

function capturePut(): Record<string, unknown>[] {
  const bodies: Record<string, unknown>[] = [];
  server.use(
    http.put('/api/v1/t/:tenant/sites/:key', async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      bodies.push(body);
      return HttpResponse.json({ key: 'site-1', ...body });
    }),
  );
  return bodies;
}

const renderPageAs = (role: 'viewer' | 'grower' | 'lead') =>
  renderWithProviders(<SiteDetailPage />, {
    store: createTestStore({ ...smartHomeState(), ...tenantState(role) }),
  });

function capacityInput(): HTMLInputElement {
  return within(screen.getByTestId(`form-field-${FIELD}`)).getByRole('spinbutton');
}

describe('Site form — soil-water capacity default (F-29 acceptance-8)', () => {
  beforeEach(() => {
    i18n.changeLanguage('de');
  });
  afterEach(() => {
    cleanup();
    i18n.changeLanguage('en');
  });

  it('lets the lead set the value and sends the number', async () => {
    useSite(null);
    const bodies = capturePut();
    const user = userEvent.setup();
    renderPageAs('lead');

    await screen.findByTestId('site-soil-water-section');
    const input = capacityInput();
    expect(input).toBeEnabled();
    expect(input).toHaveValue(null);
    await user.type(input, '14.5');
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0][FIELD]).toBe(14.5);
  });

  it('lets the lead clear the value: the emptied field sends null', async () => {
    useSite(12);
    const bodies = capturePut();
    const user = userEvent.setup();
    renderPageAs('lead');

    await screen.findByTestId('site-soil-water-section');
    const input = capacityInput();
    await waitFor(() => expect(input).toHaveValue(12));
    await user.clear(input);
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toHaveProperty(FIELD, null);
  });

  it.each([0.5, 31])('refuses %s (outside 1-30) and sends nothing', async (value) => {
    useSite(null);
    const bodies = capturePut();
    const user = userEvent.setup();
    renderPageAs('lead');

    await screen.findByTestId('site-soil-water-section');
    const input = capacityInput();
    await user.type(input, String(value));
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(input).toHaveAttribute('aria-invalid', 'true'));
    expect(bodies).toHaveLength(0);
  });

  it.each(['grower', 'viewer'] as const)(
    'shows the value read-only to a %s and leaves the key out of the save',
    async (role) => {
      useSite(12);
      const bodies = capturePut();
      const user = userEvent.setup();
      renderPageAs(role);

      await screen.findByTestId('site-soil-water-section');
      const input = capacityInput();
      await waitFor(() => expect(input).toHaveValue(12));
      expect(input).toBeDisabled();
      expect(screen.getByTestId('site-soil-water-lead-only-hint')).toHaveTextContent(
        i18n.t('pages.sites.soilWater.leadOnlyHint'),
      );
      // A disabled field takes no input: the value stays as stored.
      await user.type(input, '5');
      expect(input).toHaveValue(12);

      await user.click(screen.getByTestId('form-submit-button'));
      await waitFor(() => expect(bodies).toHaveLength(1));
      expect(bodies[0]).not.toHaveProperty(FIELD);
    },
  );

  it('names no example value and no recommended value in the help text (REQ-053 E-10)', async () => {
    useSite(null);
    renderPageAs('lead');

    await screen.findByTestId('site-soil-water-section');
    for (const lng of ['de', 'en']) {
      for (const key of ['intro', 'capacityDefaultHelper', 'capacityDefaultEmpty']) {
        expect(i18n.t(`pages.sites.soilWater.${key}`, { lng })).not.toMatch(/\d/);
      }
    }
  });
});

describe('Site create dialog — soil-water capacity default (F-29 acceptance-8)', () => {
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
      http.post('/api/v1/t/:tenant/sites', async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        bodies.push(body);
        return HttpResponse.json({ key: 'site-new', ...body }, { status: 201 });
      }),
    );
    return bodies;
  }

  it('sends the value the lead enters with the new site', async () => {
    const bodies = capturePost();
    const user = userEvent.setup();
    renderWithProviders(<SiteCreateDialog open onClose={() => {}} onCreated={() => {}} />, {
      store: createStoreWithExpertise('expert'),
    });

    await user.type(within(await screen.findByTestId('form-field-name')).getByRole('textbox'), 'Garden');
    await user.type(capacityInput(), '9');
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0][FIELD]).toBe(9);
  });

  it('keeps the field read-only for a grower and creates the site without the key', async () => {
    const bodies = capturePost();
    const user = userEvent.setup();
    renderWithProviders(<SiteCreateDialog open onClose={() => {}} onCreated={() => {}} />, {
      store: createTestStore({ ...createStoreWithExpertise('expert').getState(), ...tenantState('grower') }),
    });

    await user.type(within(await screen.findByTestId('form-field-name')).getByRole('textbox'), 'Garden');
    expect(capacityInput()).toBeDisabled();
    await user.click(screen.getByTestId('form-submit-button'));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).not.toHaveProperty(FIELD);
  });
});
