import { act, cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useParams: () => ({ key: 'plant-1' }) };
});
vi.mock('@/pages/pflege/components/CareConfirmDialog', () => ({ default: () => null }));
vi.mock('@/pages/pflege/components/CareProfileEditDialog', () => ({ default: () => null }));
vi.mock('@/pages/giessprotokoll/WateringLogCreateDialog', () => ({ default: () => null }));
vi.mock('@/pages/duengung/NutrientPlanAssignDialog', () => ({ default: () => null }));
vi.mock('@/pages/pflanzen/PhaseTransitionDialog', () => ({ default: () => null }));
vi.mock('@/pages/pflanzen/TerminationDialog', () => ({ default: () => null }));
vi.mock('@/pages/pflanzen/PlantTagDialog', () => ({ default: () => null }));
vi.mock('@/components/print/PlantLabelDialog', () => ({ PlantLabelDialog: () => null }));
vi.mock('@/components/pests/PestScanButton', () => ({ default: () => null }));
vi.mock('@/pages/aufgaben/TaskCreateDialog', () => ({ default: () => null }));

import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';
import type { PlantIdentity, TenantRole } from '@/api/types';
import { renderWithProviders } from '@/test/helpers';
import { server } from '@/test/mocks/server';
import { identity, serveProfile, storeAs } from './profileServer';

/** F-43 acceptance-6 — where the profile and the hint are on the page of a plant. */

const PLANT = {
  key: 'plant-1',
  instance_id: 'MONA-1',
  species_key: 'sp-missing',
  plant_name: 'Mona',
  planted_on: '2024-03-14',
  removed_on: null as string | null,
  current_phase: 'vegetative',
  created_at: '2024-03-14T00:00:00Z',
};

const WATERINGS = '/api/v1/t/test-tenant/watering-logs/plant/plant-1';
const waterings = { answered: 0 };

async function open(
  role: TenantRole = 'grower',
  plant = PLANT,
  stored: PlantIdentity | null = null,
) {
  const asked = { nudge: 0 };
  waterings.answered = 0;
  serveProfile({ stored });
  server.use(
    http.get('/api/v1/t/test-tenant/plant-instances/plant-1', () => HttpResponse.json(plant)),
    http.get('/api/v1/t/test-tenant/tasks', () => HttpResponse.json([])),
    http.get(WATERINGS, () => {
      waterings.answered += 1;
      return HttpResponse.json([{ key: 'w1', watered_at: '2026-04-01T10:00:00Z' }]);
    }),
    http.get('/api/v1/t/test-tenant/plant-instances/plant-1/identity/nudge', () => {
      asked.nudge += 1;
      return HttpResponse.json({ is_due: true });
    }),
  );
  renderWithProviders(<PlantInstanceDetailPage />, {
    store: storeAs(role),
  });
  await screen.findByTestId('identity-tab');
  return asked;
}

beforeEach(async () => {
  await i18n.changeLanguage('de');
});
afterEach(() => {
  cleanup();
  delete window.__RUNTIME_CONFIG__;
});

describe('a photo for the profile (F-45)', () => {
  it('can be taken on the first tab once the plant has a profile', async () => {
    await open('grower', PLANT, identity());
    expect(await screen.findByRole('button', { name: 'Foto zum Profil' })).toBeVisible();
  });

  it.each([
    ['viewer', PLANT],
    ['grower', { ...PLANT, removed_on: '2026-10-01' }],
  ] as const)('is not offered to a %s, or for a plant that is gone', async (role, plant) => {
    await open(role, plant, identity());
    await screen.findByTestId('info-open-gallery');
    await act(async () => void (await new Promise((done) => setTimeout(done, 100))));
    expect(screen.queryByTestId('photo-to-profile')).toBeNull();
  });
});

describe('the profile on the page of a plant', () => {
  it('is the last tab, so that no other tab moved', async () => {
    await open();
    const tabs = screen.getAllByRole('tab');
    expect(tabs).toHaveLength(12);
    expect(tabs.slice(-2).map((tab) => tab.textContent)).toEqual(['Verlauf', 'Profil']);
    await userEvent.click(screen.getByTestId('info-open-gallery'));
    expect(screen.getByTestId('photos-tab')).toHaveAttribute('aria-selected', 'true');
  });

  it('is there for a viewer too, who gets no hint', async () => {
    const asked = await open('viewer');
    await userEvent.click(screen.getByTestId('identity-tab'));
    expect(await screen.findByTestId('identity-empty-state')).toBeVisible();
    expect(asked.nudge).toBe(0);
  });

  it('is pointed to once there is something to show, and not on the tab itself', async () => {
    await open();
    expect(await screen.findByTestId('identity-nudge')).toHaveTextContent('Gib Mona ein Profil');
    await userEvent.click(screen.getByTestId('identity-nudge-open'));
    expect(await screen.findByTestId('identity-empty-state')).toBeVisible();
    expect(screen.queryByTestId('identity-nudge')).toBeNull();
  });

  /** The list of waterings is what the hint waits for: after its answer a hint would have been asked for. */
  const untilTheHintWouldAsk = () =>
    waitFor(() => expect(waterings.answered).toBeGreaterThan(0)).then(() =>
      act(() => new Promise((resolve) => setTimeout(resolve, 50))),
    );

  it('asks once for each visit', async () => {
    const asked = await open();
    await screen.findByTestId('identity-nudge');
    await untilTheHintWouldAsk();
    expect(asked.nudge).toBe(1);
  });

  it('is not pointed to when the operator switched that off', async () => {
    window.__RUNTIME_CONFIG__ = { SOCIAL_NUDGE_ENABLED: 'false' };
    const asked = await open();
    await untilTheHintWouldAsk();
    expect(asked.nudge).toBe(0);
  });

  it('is not pointed to for a plant that left', async () => {
    const asked = await open('grower', { ...PLANT, removed_on: '2026-11-01' });
    await untilTheHintWouldAsk();
    expect(asked.nudge).toBe(0);
  });
});
