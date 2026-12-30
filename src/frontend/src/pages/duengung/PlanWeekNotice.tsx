import Alert from '@mui/material/Alert';
import { useTranslation } from 'react-i18next';
import type { PlanWeek } from '@/api/types';

interface PlanWeekNoticeProps {
  /** The phase entry the server selected; `null` when none applies. */
  planWeek: PlanWeek | null;
}

/**
 * Says when the shown dosages are not the planned ones for today: the phase has outlasted the nutrient
 * plan, or the plan has no entry for the current phase (REQ-004 v3.10, #3399). An entry over the
 * calendar year is the planned one whatever the phase; the notice then says that the date decides (#3427). Renders nothing otherwise.
 */
export default function PlanWeekNotice({ planWeek }: PlanWeekNoticeProps) {
  const { t } = useTranslation();
  if (!planWeek) return null;
  const phase = t(`enums.phaseName.${planWeek.phase_name}`, planWeek.phase_name);

  if (planWeek.phase_overrun) {
    return (
      <Alert severity="warning" sx={{ mt: 2 }} data-testid="plan-week-overrun">
        {t('pages.nutrientPlans.phaseOverrun', { phase, count: planWeek.overrun_weeks })}
      </Alert>
    );
  }
  if (planWeek.matched_by === 'week') {
    return (
      <Alert severity="info" sx={{ mt: 2 }} data-testid="plan-week-other-phase">
        {t(
          planWeek.time_base === 'calendar_year'
            ? 'pages.nutrientPlans.followsCalendarYear'
            : 'pages.nutrientPlans.phaseNotInPlan',
          { phase, week: planWeek.plan_week },
        )}
      </Alert>
    );
  }
  return null;
}
