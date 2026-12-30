import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import RepeatIcon from '@mui/icons-material/Repeat';
import { useTranslation } from 'react-i18next';
import type { Fertilizer, NutrientPlanPhaseEntry } from '@/api/types';
import PhaseGanttChart from './PhaseGanttChart';

interface CalendarYearGanttProps {
  /** Entries with `time_base: 'calendar_year'`; renders nothing for an empty list. */
  entries: NutrientPlanPhaseEntry[];
  fertilizers: Fertilizer[];
  /** Calendar week to mark; leave out while the plant is still fed by the entries from planting. */
  currentWeek?: number;
  onEditEntry?: (entry: NutrientPlanPhaseEntry) => void;
  compactMode?: boolean;
}

/** The part of a nutrient plan that follows the calendar year, on a 52-week axis with months (REQ-004 v3.11). */
export default function CalendarYearGantt({
  entries,
  fertilizers,
  currentWeek,
  onEditEntry,
  compactMode,
}: CalendarYearGanttProps) {
  const { t } = useTranslation();
  if (entries.length === 0) return null;
  const sorted = [...entries].sort((a, b) => a.week_start - b.week_start);

  return (
    <Box sx={{ mt: 2 }} data-testid="calendar-year-gantt">
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 0.5 }}>
        <RepeatIcon fontSize="small" color="action" />
        <Typography variant="h6">{t('pages.nutrientPlans.calendarYearSection')}</Typography>
      </Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
        {t('pages.nutrientPlans.calendarYearDescription')}
      </Typography>
      <PhaseGanttChart
        entries={sorted}
        fertilizers={fertilizers}
        title=""
        currentWeek={currentWeek}
        weekLabel={t('pages.gantt.calendarWeek')}
        totalWeeksOverride={52}
        showMonthHeaders
        onEditEntry={onEditEntry}
        compactMode={compactMode}
      />
    </Box>
  );
}
