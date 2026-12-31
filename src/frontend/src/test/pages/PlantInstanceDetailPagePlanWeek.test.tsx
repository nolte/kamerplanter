import { cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, it, expect, beforeEach, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import i18n from 'i18next';
import type { CurrentDosages, NoCurrentDosages, PlantInstance, Species } from '@/api/types';
import { setActiveTenantSlug } from '@/api/client';

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return {
    ...actual,
    useParams: () => ({ key: 'pi-1' }),
  };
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

const ganttWeeks = vi.hoisted((): Array<number | undefined> => []);
vi.mock('@/pages/duengung/PhaseGanttChart', () => ({
  default: ({ currentWeek }: { currentWeek?: number }) => {
    ganttWeeks.push(currentWeek);
    return null;
  },
}));
vi.mock('@/pages/duengung/PhaseDetailGantt', () => ({ default: () => null }));

import PlantInstanceDetailPage from '@/pages/pflanzen/PlantInstanceDetailPage';
import { renderWithProviders } from '../helpers';
import { server } from '../mocks/server';
import { WAIT_BUDGET } from '../waitBudget';

const ERROR_BODY = { error_id: 'e', error_code: 'X', message: 'boom', details: [] };

function makePlant(): PlantInstance {
  return {
    key: 'pi-1',
    instance_id: 'BASIL-0001',
    species_key: 'sp-basil',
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
  };
}

function makeSpecies(): Species {
  return {
    key: 'sp-basil',
    scientific_name: 'Ocimum basilicum',
    common_names: [],
    family_key: null,
    family_name: null,
    genus: 'Malus',
    hardiness_zones: [],
    native_habitat: '',
    growth_habit: 'tree',
    root_type: 'fibrous',
    allelopathy_score: 0,
    base_temp: 10,
    synonyms: [],
    taxonomic_authority: '',
    taxonomic_status: '',
    description: '',
    sowing_indoor_weeks_before_last_frost: null,
    sowing_outdoor_after_last_frost_days: null,
    direct_sow_months: [],
    harvest_months: [],
    bloom_months: [],
    harvest_from_year: null,
    bloom_from_year: null,
    frost_sensitivity: null,
    plant_category: null,
    kc_plant_type: null,
    harvest_pattern: null,
    harvested_part: null,
    climacteric: null,
    propagation_configs: [],
    allows_harvest: true,
    growing_periods: [],
    container_suitable: null,
    recommended_container_volume_l: null,
    min_container_depth_cm: null,
    mature_height_cm: null,
    mature_width_cm: null,
    spacing_cm: null,
    indoor_suitable: null,
    balcony_suitable: null,
    greenhouse_recommended: false,
    support_required: false,
    watering_guide: null,
    default_nutrient_plan_key: 'np-default',
    representative_image_url: null,
    representative_image_attribution: null,
    representative_image_license: null,
    created_at: '2024-01-01T00:00:00Z',
    updated_at: null,
  };
}

const PLAN = { key: 'np-1', name: 'Basil Plan', cycle_restart_from_sequence: null };

function entry(phase: string, sequence: number, start: number, end: number, npk: number[]) {
  return {
    key: `e-${phase}`,
    plan_key: 'np-1',
    phase_name: phase,
    sequence_order: sequence,
    week_start: start,
    week_end: end,
    npk_ratio: npk,
    calcium_ppm: null,
    magnesium_ppm: null,
    delivery_channels: [],
  };
}
const ENTRIES = [entry('vegetative', 1, 1, 4, [3, 1, 2]), entry('flowering', 2, 5, 9, [1, 3, 4])];
const YEARLY = { ...entry('dormancy', 3, 1, 52, [0, 0, 0]), time_base: 'calendar_year' };

function dosages(overrides: Partial<CurrentDosages> = {}): CurrentDosages {
  return {
    plan_key: 'np-1',
    plan_name: 'Basil Plan',
    entry_key: 'e-vegetative',
    phase_name: 'vegetative',
    week_start: 1,
    week_end: 4,
    time_base: 'from_planting',
    plan_week: 2,
    matched_by: 'phase',
    phase_overrun: false,
    overrun_weeks: 0,
    channels: [],
    ...overrides,
  };
}

/** Serves the page; returns the query strings `/current-dosages` was asked with. */
function seed(answer: CurrentDosages | NoCurrentDosages | null, options: { assigned: boolean; entries?: unknown[] } = { assigned: true }) {
  const asked: string[] = [];
  server.use(
    http.get('*/plant-instances/:key', () => HttpResponse.json(makePlant())),
    http.get('/api/v1/species/:key', () => HttpResponse.json(makeSpecies())),
    http.get('/api/v1/species/:key/cultivars', () => HttpResponse.json([])),
    http.get('*/plant-instances/:key/planting-runs', () => HttpResponse.json([])),
    http.get('*/plant-instances/:key/phases/current', () => HttpResponse.json(ERROR_BODY, { status: 404 })),
    http.get('*/plant-instances/:key/phases/history', () => HttpResponse.json([])),
    http.get('*/care-reminders/plants/:key/history', () => HttpResponse.json([])),
    http.get('*/care-reminders/plants/:key/profile', () => HttpResponse.json({ plant_key: 'pi-1' })),
    http.get('*/tasks', () => HttpResponse.json([])),
    http.get('*/tasks/plants/:plantKey', () => HttpResponse.json([])),
    http.get('*/watering-logs/plant/:key', () => HttpResponse.json([])),
    http.get('/api/v1/species/:key/lifecycle', () => HttpResponse.json({ key: 'lc', species_key: 'sp-basil' })),
    http.get('*/growth-phases', () => HttpResponse.json([])),
    http.get('*/plant-instances/:key/nutrient-plan', () => HttpResponse.json(options.assigned ? PLAN : null)),
    http.get('*/plant-instances/:key/current-dosages', ({ request }) => {
      asked.push(new URL(request.url).search);
      return answer ? HttpResponse.json(answer) : HttpResponse.json(ERROR_BODY, { status: 500 });
    }),
    http.get('*/nutrient-plans/np-default', () => HttpResponse.json({ ...PLAN, key: 'np-default' })),
    http.get('*/nutrient-plans/:key/entries', () => HttpResponse.json(options.entries ?? ENTRIES)),
    http.get('*/fertilizers', () => HttpResponse.json([])),
  );
  return asked;
}

const renderPage = () =>
  renderWithProviders(<PlantInstanceDetailPage />, { route: '/pflanzen/plant-instances/pi-1' });

/** #3401: planted in 2024, so any week counted on this side lies far past the plan. */
describe('PlantInstanceDetailPage — the plan week comes from the server', () => {
  beforeEach(async () => {
    ganttWeeks.length = 0;
    await i18n.changeLanguage('de');
    setActiveTenantSlug('test-tenant');
  });

  afterEach(async () => {
    cleanup();
    await i18n.changeLanguage('en');
  });

  it('shows the entry the server selected and sends no week', async () => {
    const asked = seed(dosages());
    renderPage();

    expect(await screen.findByText('3-1-2', {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();
    expect(asked).toEqual(['']);
    expect(screen.queryByTestId('plan-week-overrun')).toBeNull();
    expect(screen.queryByTestId('plan-week-other-phase')).toBeNull();
  });

  it('says that the phase has outlasted the plan', async () => {
    seed(dosages({ plan_week: 6, phase_overrun: true, overrun_weeks: 2 }));
    renderPage();

    const notice = await screen.findByTestId('plan-week-overrun', {}, { timeout: WAIT_BUDGET });
    expect(notice).toHaveTextContent('Die Phase „Vegetativ“ dauert schon 2 Wochen länger');
    expect(screen.getByText('3-1-2')).toBeInTheDocument();
  });

  it('keeps the Gantt marker in the bar of the phase the notice names', async () => {
    // Overrun of the vegetative entry (1-4): week 6 lies in the flowering bar (5-9).
    seed(dosages({ plan_week: 6, phase_overrun: true, overrun_weeks: 2 }));
    renderPage();
    await screen.findByTestId('plan-week-overrun', {}, { timeout: WAIT_BUDGET });

    await userEvent.setup().click(screen.getByRole('tab', { name: i18n.t('entities.nutrientPlan') }));

    await waitFor(() => expect(ganttWeeks.length).toBeGreaterThan(0), { timeout: WAIT_BUDGET });
    expect(new Set(ganttWeeks)).toEqual(new Set([4]));
  });

  it('says that the values belong to another phase', async () => {
    seed(dosages({ entry_key: 'e-flowering', phase_name: 'flowering', plan_week: 5, matched_by: 'week' }));
    renderPage();

    const notice = await screen.findByTestId('plan-week-other-phase', {}, { timeout: WAIT_BUDGET });
    expect(notice).toHaveTextContent('Planwoche 5 (Phase „Blüte“)');
  });

  it('marks the calendar chart only and says that the date decides (#3427)', async () => {
    const answer = dosages({
      entry_key: 'e-dormancy', phase_name: 'dormancy', week_start: 1, week_end: 52,
      time_base: 'calendar_year', plan_week: 22, matched_by: 'week',
    });
    seed(answer, { assigned: true, entries: [...ENTRIES, YEARLY] });
    renderPage();
    const notice = await screen.findByTestId('plan-week-other-phase', {}, { timeout: WAIT_BUDGET });
    expect(notice).toHaveTextContent('Kalenderwoche 22 im Plan (Phase „Ruhephase“)');

    await userEvent.setup().click(screen.getByRole('tab', { name: i18n.t('entities.nutrientPlan') }));

    await screen.findByTestId('calendar-year-gantt', {}, { timeout: WAIT_BUDGET });
    expect(new Set(ganttWeeks)).toEqual(new Set([undefined, 22]));
  });

  it("names the species' default plan when the plant follows none", async () => {
    const asked = seed(dosages(), { assigned: false });
    renderPage();

    await screen.findByText('3-1-2', {}, { timeout: WAIT_BUDGET });
    expect(asked).toEqual(['?plan_key=np-default']);
  });

  it('shows no entry when none applies', async () => {
    const asked = seed({ message: 'No plan or matching entry found', reason: 'no_matching_entry' });
    renderPage();

    await waitFor(() => expect(asked).toHaveLength(1), { timeout: WAIT_BUDGET });
    await screen.findByTestId('plant-instance-detail-page', {}, { timeout: WAIT_BUDGET });
    expect(screen.queryByText('3-1-2')).toBeNull();
    expect(screen.queryByTestId('plant-section-load-error')).toBeNull();
  });

  it('flags a failed read instead of guessing a week', async () => {
    seed(null);
    renderPage();

    expect(await screen.findByTestId('plant-section-load-error', {}, { timeout: WAIT_BUDGET })).toBeInTheDocument();
    expect(screen.queryByText('3-1-2')).toBeNull();
  });
});
