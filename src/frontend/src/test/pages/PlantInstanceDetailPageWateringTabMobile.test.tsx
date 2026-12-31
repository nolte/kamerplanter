import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { PlantInstance, WateringLog } from '@/api/types';
import { setActiveTenantSlug } from '@/api/client';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';

// Force the mobile breakpoint so the watering-log table renders its MobileCards.
vi.mock('@mui/material/useMediaQuery', () => ({ default: () => true }));

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useParams: () => ({ key: 'pi-1' }) };
});

// Stub the interactive dialogs the page mounts; none matter for the card hooks.
vi.mock('@/pages/pflege/components/CareConfirmDialog', () => ({
  default: ({ open, onConfirm }: { open: boolean; onConfirm: () => void }) =>
    open ? <button data-testid="confirm-dialog-submit" onClick={() => onConfirm()} /> : null,
}));
vi.mock('@/pages/pflege/components/CareProfileEditDialog', () => ({ default: () => null }));
vi.mock('@/pages/giessprotokoll/WateringLogCreateDialog', () => ({ default: () => null }));
vi.mock('@/pages/duengung/NutrientPlanAssignDialog', () => ({ default: () => null }));
vi.mock('@/pages/pflanzen/PhaseTransitionDialog', () => ({ default: () => null }));
vi.mock('@/pages/pflanzen/TerminationDialog', () => ({ default: () => null }));
vi.mock('@/pages/pflanzen/PlantTagDialog', () => ({ default: () => null }));
vi.mock('@/components/print/PlantLabelDialog', () => ({ PlantLabelDialog: () => null }));
vi.mock('@/components/pests/PestScanButton', () => ({ default: () => null }));
vi.mock('@/pages/aufgaben/TaskCreateDialog', () => ({ default: () => null }));

// Import after the mocks so they are picked up.
import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';

const WATERING_ROUTE = '/pflanzen/plant-instances/pi-1#watering-log';
const QUERY_TIMEOUT = { timeout: 5000 } as const;

const plant = {
  key: 'pi-1',
  instance_id: 'BASIL-0001',
  species_key: 'sp-missing',
  cultivar_key: null,
  site_key: null,
  location_key: null,
  slot_key: null,
  substrate_batch_key: null,
  substrate_key: null,
  plant_name: 'Basil',
  planted_on: '2024-06-01',
  removed_on: null,
  termination_type: null,
  termination_cause: null,
  current_phase: 'vegetative',
  current_phase_key: null,
  current_phase_started_at: null,
  container_volume_liters: null,
  substrate_type_override: null,
  species: null,
  cultivar: null,
  mother_key: null,
  created_at: '2024-06-01T00:00:00Z',
  updated_at: null,
} as unknown as PlantInstance;

function makeLog(overrides: Partial<WateringLog> = {}): WateringLog {
  return {
    key: 'wl-1',
    logged_at: '2026-07-25T08:30:00Z',
    application_method: 'drench',
    is_supplemental: false,
    volume_liters: 1,
    plant_keys: ['pi-1'],
    slot_keys: [],
    tank_fill_event_key: null,
    nutrient_plan_key: null,
    task_key: null,
    channel_id: null,
    fertilizers_used: [],
    ec_before: null,
    ec_after: null,
    ph_before: null,
    ph_after: null,
    runoff_ec: null,
    runoff_ph: null,
    runoff_volume_liters: null,
    water_source: null,
    performed_by: null,
    notes: null,
    created_at: '2026-07-25T08:30:00Z',
    updated_at: null,
    resolved_plants: [{ key: 'pi-1', name: 'BASIL-0001' }],
    resolved_fertilizers: [],
    ...overrides,
  } as WateringLog;
}

function seed(logs: WateringLog[]) {
  server.use(
    http.get('/api/v1/t/:tenant/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('/api/v1/plant-instances/:key', () => HttpResponse.json(plant)),
    http.get('/api/v1/t/:tenant/watering-logs/plant/:plantKey', () => HttpResponse.json(logs)),
  );
}

describe('PlantInstanceDetailPage — watering-log cards at mobile width', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
  });

  afterEach(() => {
    cleanup();
  });

  it('keys every card value by the column id it mirrors', async () => {
    seed([makeLog()]);

    renderWithProviders(<PlantInstanceDetailPage />, { route: WATERING_ROUTE });

    const card = (await screen.findAllByTestId('data-table-row', {}, QUERY_TIMEOUT))[0];

    // Timestamp and application method are the card's title/subtitle: without
    // the title/subtitle hooks neither was addressable by its column id, so a
    // cross-view test could not compare this view against the global log.
    expect(within(card).getByTestId('card-field-loggedAt').textContent).not.toBe('');
    expect(within(card).getByTestId('card-field-applicationMethod').textContent).toBe(
      i18n.t('enums.applicationMethod.drench'),
    );
    expect(within(card).getByTestId('card-field-volume').textContent).toBe('1 L');
  });

  it('renders the supplemental field empty — not absent — for a plain watering', async () => {
    seed([makeLog({ is_supplemental: false })]);

    renderWithProviders(<PlantInstanceDetailPage />, { route: WATERING_ROUTE });

    const card = (await screen.findAllByTestId('data-table-row', {}, QUERY_TIMEOUT))[0];

    // As a conditional chip the column vanished for an ordinary watering, so
    // "the supplemental column must be empty" was unreadable rather than empty.
    expect(within(card).getByTestId('card-field-isSupplemental').textContent).toBe('');
  });

  it('renders the supplemental chip in the keyed field for a supplemental watering', async () => {
    seed([makeLog({ is_supplemental: true })]);

    renderWithProviders(<PlantInstanceDetailPage />, { route: WATERING_ROUTE });

    const card = (await screen.findAllByTestId('data-table-row', {}, QUERY_TIMEOUT))[0];

    expect(within(card).getByTestId('card-field-isSupplemental').textContent).toBe(
      i18n.t('common.yes'),
    );
  });

  it('shows the interval of the server with its source, and dates the next watering with it (#3465)', async () => {
    seed([]);
    server.use(
      http.get('*/care-reminders/plants/:key/profile', () =>
        HttpResponse.json({
          plant_key: 'pi-1',
          watering_interval_days: 7,
          effective_watering_interval_days: 17,
          effective_watering_interval_source: 'species',
          watering_interval_days_now: 25,
          next_watering_on: '2026-01-26',
        }),
      ),
      http.get('*/care-reminders/plants/:key/history', () =>
        HttpResponse.json([{ key: 'cc1', action: 'confirmed', confirmed_at: '2026-01-01T08:00:00Z' }]),
      ),
      http.get('*/tasks', () => HttpResponse.json([])),
    );

    renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1' });

    const interval = await screen.findByTestId('plant-watering-interval', {}, QUERY_TIMEOUT);
    expect(interval).toHaveTextContent('25 Tage');
    expect(interval).toHaveTextContent('Wert der Art oder Sorte, an den Winter angepasst');
    expect(await screen.findByText(/26\.0?1\.2026/, {}, QUERY_TIMEOUT)).toBeInTheDocument();
  });

  it.each([
    ['winter care', false, 'Zurzeit kein Gießen'],
    ['a nutrient plan', true, 'Termine kommen vom Nährstoffplan'],
  ])('dates no watering with the interval while %s decides (#3465)', async (_case, byPlan, text) => {
    seed([]);
    server.use(
      http.get('*/care-reminders/plants/:key/profile', () =>
        HttpResponse.json({
          plant_key: 'pi-1',
          watering_interval_days: 7,
          effective_watering_interval_days: 17,
          effective_watering_interval_source: 'species',
          watering_interval_days_now: null,
          watered_by_nutrient_plan: byPlan,
        }),
      ),
      http.get('*/care-reminders/plants/:key/history', () =>
        HttpResponse.json([{ key: 'cc1', action: 'confirmed', confirmed_at: '2026-01-01T08:00:00Z' }]),
      ),
      http.get('*/tasks', () => HttpResponse.json([])),
    );

    renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1' });

    expect(await screen.findByTestId('plant-watering-interval', {}, QUERY_TIMEOUT)).toHaveTextContent(text);
    expect(await screen.findByText(/0?1\.0?1\.2026/, {}, QUERY_TIMEOUT)).toBeInTheDocument();
    expect(screen.queryByText(i18n.t('pages.plantInstances.nextWatering'))).toBeNull();
  });

  it('keeps the new task and the interval when the profile cannot be read again (#3465)', async () => {
    seed([]);
    let confirmed = false;
    const task = (key: string, due: string) => ({ key, reminder_type: 'watering', due_date: due });
    server.use(
      http.get('*/care-reminders/plants/:key/profile', () =>
        confirmed
          ? HttpResponse.json({ error_code: 'INTERNAL_ERROR', message: 'x' }, { status: 500 })
          : HttpResponse.json({
              plant_key: 'pi-1',
              watering_interval_days: 7,
              effective_watering_interval_days: 17,
              effective_watering_interval_source: 'species',
              watering_interval_days_now: 17,
            }),
      ),
      http.get('*/care-reminders/plants/:key/history', () => HttpResponse.json([])),
      http.post('*/care-reminders/plants/:key/confirm', () => {
        confirmed = true;
        return HttpResponse.json({ key: 'cc2', action: 'confirmed', confirmed_at: '2026-03-01T08:00:00Z' }, { status: 201 });
      }),
      http.get('*/tasks', () =>
        HttpResponse.json([confirmed ? task('t-new', '2026-03-18') : task('t-old', '2026-03-01')]),
      ),
    );

    renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1' });
    await screen.findByTestId('plant-watering-interval', {}, QUERY_TIMEOUT);
    fireEvent.click(await screen.findByTestId('confirm-watering-button'));
    fireEvent.click(await screen.findByTestId('confirm-dialog-submit', {}, QUERY_TIMEOUT));

    expect(await screen.findByRole('link', { name: /18\.0?3\.2026/ }, QUERY_TIMEOUT)).toHaveAttribute(
      'href',
      '/aufgaben/tasks/t-new',
    );
    await waitFor(() => expect(screen.getByTestId('confirm-watering-button')).toBeEnabled(), QUERY_TIMEOUT);
    expect(screen.getByRole('link', { name: /18\.0?3\.2026/ })).toBeInTheDocument();
    expect(screen.getByTestId('plant-watering-interval')).toHaveTextContent('17 Tage');
  });
});
