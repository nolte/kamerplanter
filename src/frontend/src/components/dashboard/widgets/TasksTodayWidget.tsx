import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import AssignmentIcon from '@mui/icons-material/Assignment';
import CheckIcon from '@mui/icons-material/Check';
import * as dashboardApi from '@/api/endpoints/dashboard';
import * as tasksApi from '@/api/endpoints/tasks';
import type { DueTasksFilter } from '@/api/types';
import type { WidgetComponentProps } from '@/components/dashboard/widgetRegistry';
import DataWidgetShell, { useWidgetListPath, WidgetLink } from '@/components/dashboard/widgets/DataWidgetShell';
import DueRow from '@/components/dashboard/widgets/DueRow';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useWidgetActions, useWidgetData } from '@/hooks/useWidgetData';
import { effectiveWidgetConfig } from '@/lib/widgetConfig';
import { localizedText } from '@/utils/localizedText';

/** REQ-009 §1.8 — tasks due today and overdue ones, to tick off or open. Care reminders have their own widget. */
export default function TasksTodayWidget({ widgetKey, config, editMode = false }: WidgetComponentProps) {
  const { t, i18n } = useTranslation();
  const { canEdit } = useTenantPermissions();
  const filter = effectiveWidgetConfig(widgetKey, config) as unknown as DueTasksFilter;
  const { data, error, loading, retry } = useWidgetData(widgetKey, filter, dashboardApi.getDueTasks);
  const { isBusy, run } = useWidgetActions();
  const listPath = useWidgetListPath(widgetKey, editMode);
  const tasks = data?.items ?? [];

  return (
    <DataWidgetShell
      widgetKey={widgetKey}
      icon={<AssignmentIcon fontSize="small" color="primary" />}
      editMode={editMode}
      loading={loading}
      error={error}
      onRetry={retry}
      hasLocation={Boolean(filter.location_key)}
      empty={
        tasks.length === 0
          ? t(`dashboard.widgets.tasks_today.${filter.location_key ? 'emptyLocation' : 'empty'}`)
          : null
      }
    >
      <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
        {tasks.map((task) => {
          const name = task.is_planned_watering
            ? [t('dashboard.widgets.tasks_today.plannedWatering'), task.planned_run].filter(Boolean).join(' – ')
            : localizedText(i18n.language, { de: task.name_de, en: task.name });
          const id = `task:${task.key}`;
          return (
            <DueRow
              key={task.key}
              testId={`due-task-${task.key}`}
              urgency={task.urgency}
              dueDate={task.due_date}
              actions={
                canEdit && (
                  <Button
                    size="small"
                    startIcon={<CheckIcon />}
                    disabled={editMode || isBusy(id)}
                    aria-label={t('dashboard.widgets.tasks_today.doneTask', { task: name })}
                    onClick={({ currentTarget }) =>
                      void run(
                        id,
                        () => tasksApi.completeTask(task.key, {}),
                        t('dashboard.widgets.tasks_today.completed', { task: name }),
                        currentTarget,
                      )
                    }
                    sx={{ minHeight: 48 }}
                  >
                    {t('dashboard.widgets.shared.done')}
                  </Button>
                )
              }
            >
              <WidgetLink to={editMode ? null : `/aufgaben/tasks/${task.key}`}>
                <Typography variant="body2" sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}>
                  {name}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>
                  {[task.plant_name, task.location_name, task.planned_channel].filter(Boolean).join(' · ')}
                </Typography>
              </WidgetLink>
            </DueRow>
          );
        })}
      </Box>
      {data?.has_more && listPath && (
        <Button component={RouterLink} to={listPath} sx={{ minHeight: 48 }} data-testid={`widget-${widgetKey}-more`}>
          {t('dashboard.widgets.tasks_today.more')}
        </Button>
      )}
    </DataWidgetShell>
  );
}
