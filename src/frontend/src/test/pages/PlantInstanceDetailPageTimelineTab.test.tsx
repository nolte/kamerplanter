/**
 * REQ-055 PS-UX-001, F-27 acceptance-4: the "Verlauf" tab belongs to every plant, in light and in full mode, and hangs
 * on no module. Harness as in `PlantInstanceDetailPageCatalogueState.test.tsx`.
 */
import { cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import { setActiveTenantSlug } from '@/api/client';

const mode = vi.hoisted(() => ({ isLightMode: false }));
vi.mock('@/config/mode', async () => ({
  ...(await vi.importActual<typeof import('@/config/mode')>('@/config/mode')),
  get isLightMode() {
    return mode.isLightMode;
  },
}));
vi.mock('react-router-dom', async () => ({
  ...(await vi.importActual<typeof import('react-router-dom')>('react-router-dom')),
  useParams: () => ({ key: 'pi-1' }),
}));

import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';

const event = (key: string, collection: string) => ({
  key,
  event_type: collection === 'plant_instances' ? 'planted' : 'journal_entry',
  occurred_at: '2026-05-04T09:30:00Z',
  origin: 'user',
  actor: { kind: 'user', is_me: true, name: null },
  visibility: 'internal',
  source_ref: { collection, key },
  title: null,
  payload: {},
});
const events = [event('entry', 'plant_diary_entries'), event('plant', 'plant_instances')];

describe('PlantInstanceDetailPage — the "Verlauf" tab', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
    const plant = {
      key: 'pi-1',
      instance_id: 'BASIL-0001',
      species_key: 'sp-missing',
      plant_name: 'Basil',
      planted_on: '2024-06-01',
      removed_on: null,
      current_phase: 'vegetative',
    };
    server.use(
      http.get('/api/v1/t/:tenant/plant-instances/:key', () => HttpResponse.json(plant)),
      http.get('/api/v1/t/:tenant/plant-instances/:key/timeline', () =>
        HttpResponse.json({ items: events, next_cursor: null }),
      ),
      http.get('/api/v1/t/:tenant/tasks/plants/:plantKey', () => HttpResponse.json([])),
      http.get('/api/v1/t/:tenant/tasks', () => HttpResponse.json([])),
    );
  });
  afterEach(async () => {
    cleanup();
    await i18n.changeLanguage('en');
  });

  it.each([false, true])('is the last tab and opens (light mode: %s)', async (light) => {
    mode.isLightMode = light;
    renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1#timeline' });
    expect(await screen.findByTestId('plant-timeline-tab', {}, { timeout: 5000 })).toBeInTheDocument();
    const tabs = screen.getAllByRole('tab');
    expect(tabs[tabs.length - 1]).toHaveAccessibleName('Verlauf');
    expect(tabs[tabs.length - 1]).toHaveAttribute('aria-selected', 'true');
  });

  it.each([
    ['entry', 'Tagebuch'],
    ['plant', 'Info'],
  ])('leads from the %s row to its tab on the same page', async (key, tab) => {
    const user = userEvent.setup();
    renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1#timeline' });
    await user.click(await screen.findByTestId(`timeline-source-${key}`, {}, { timeout: 5000 }));
    await waitFor(() =>
      expect(screen.getByRole('tab', { name: new RegExp(tab) })).toHaveAttribute('aria-selected', 'true'),
    );
  });
});
