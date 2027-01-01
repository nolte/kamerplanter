import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen } from '@testing-library/react';
import i18n from 'i18next';
import type { NutrientPlanPhaseEntry, PlanWeek } from '@/api/types';
import type { RunNutrientData } from '@/hooks/useRunNutrientData';

vi.mock('@/pages/duengung/PhaseGanttChart', () => ({
  default: (props: { entries: NutrientPlanPhaseEntry[]; currentWeek?: number }) => (
    <div data-testid="stub-gantt" data-entries={props.entries.map((e) => e.key).join(',')} data-week={props.currentWeek ?? ''} />
  ),
}));
vi.mock('@/pages/duengung/PhaseDetailGantt', () => ({ default: () => null }));
vi.mock('@/pages/duengung/NutrientPlanAssignDialog', () => ({ default: () => null }));

import PlantingRunNutrientWateringTab from '@/pages/durchlaeufe/PlantingRunNutrientWateringTab';
import { renderWithProviders } from '../helpers';

const entry = (key: string, phase_name: string, sequence_order: number, time_base: string) =>
  ({ key, phase_name, sequence_order, time_base, week_start: 1, week_end: 8, delivery_channels: [] }) as unknown as NutrientPlanPhaseEntry;

const PLAN_WEEK: PlanWeek = {
  plan_key: 'p', plan_name: 'Monstera', entry_key: 'c1', phase_name: 'dormancy', week_start: 1, week_end: 8,
  time_base: 'calendar_year', plan_week: 5, matched_by: 'week', phase_overrun: false, overrun_weeks: 0,
};

describe('PlantingRunNutrientWateringTab — entries over the calendar year (#3427)', () => {
  beforeEach(() => i18n.changeLanguage('de'));

  it('shows both counts on charts of their own and names the calendar week', () => {
    const nutrientData: RunNutrientData = {
      ganttEpoch: null, currentWeek: 5, planWeek: PLAN_WEEK, ganttWeek: undefined, currentDosages: null,
      adaptedEntries: [entry('p1', 'seedling', 1, 'from_planting'), entry('c1', 'dormancy', 2, 'calendar_year')],
    };
    renderWithProviders(
      <PlantingRunNutrientWateringTab
        runStatus="active" wateringLoading={false} assignedPlan={{ key: 'p', name: 'Monstera' }}
        nutrientData={nutrientData} fertilizers={[]} wateringCalendar={null} quickConfirming={new Set()}
        phaseTimelines={[]} planKey={null} siteKey={null} onAssignPlan={vi.fn()} onOpenRemovePlan={vi.fn()}
        onQuickConfirm={vi.fn()} onOpenConfirmDialog={vi.fn()}
      />,
    );

    expect(screen.getAllByTestId('stub-gantt').map((el) => [el.dataset.entries, el.dataset.week])).toEqual([
      ['p1', ''],
      ['c1', '5'],
    ]);
    expect(screen.getByTestId('run-plan-week')).toHaveTextContent('Kalenderwoche 5 im Plan');
  });
});
