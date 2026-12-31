import { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Avatar from '@mui/material/Avatar';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import CheckIcon from '@mui/icons-material/Check';
import LocalFloristIcon from '@mui/icons-material/LocalFlorist';
import SnoozeIcon from '@mui/icons-material/Snooze';
import * as careApi from '@/api/endpoints/careReminders';
import * as tasksApi from '@/api/endpoints/tasks';
import type { CareDashboardEntry, CareDashboardFilter, ReminderType } from '@/api/types';
import AuthImage from '@/components/common/AuthImage';
import type { WidgetComponentProps } from '@/components/dashboard/widgetRegistry';
import DataWidgetShell, { useWidgetListPath, WidgetLink } from '@/components/dashboard/widgets/DataWidgetShell';
import DueRow from '@/components/dashboard/widgets/DueRow';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useWidgetActions, useWidgetData } from '@/hooks/useWidgetData';
import { effectiveWidgetConfig } from '@/lib/widgetConfig';

/** What the widget is about; the other care types stay in the task list. */
const CARE_TYPES: ReminderType[] = ['watering', 'fertilizing', 'repotting'];
/** A widget is an overview: what is left is told as a number and found in the task list. */
const SHOWN = 10;
const PHOTO_PX = 48;

function PlantPhoto({ uri }: { uri: string | null | undefined }) {
  const [failed, setFailed] = useState(false);
  const fail = useCallback(() => setFailed(true), []);
  if (!uri || failed) {
    return (
      <Avatar variant="rounded" aria-hidden="true" sx={{ width: PHOTO_PX, height: PHOTO_PX }}>
        <LocalFloristIcon />
      </Avatar>
    );
  }
  return (
    <Box sx={{ width: PHOTO_PX, height: PHOTO_PX, flexShrink: 0, borderRadius: 1, overflow: 'hidden' }}>
      <AuthImage uri={uri} alt="" onError={fail} />
    </Box>
  );
}

/**
 * REQ-009 §1.8, REQ-022 §4 — watering, fertilising and repotting of the coming days, to confirm or postpone. What is
 * due and when is the server's verdict alone.
 */
export default function CareRemindersWidget({ widgetKey, config, editMode = false }: WidgetComponentProps) {
  const { t } = useTranslation();
  const { canEdit } = useTenantPermissions();
  const settings = effectiveWidgetConfig(widgetKey, config);
  const filter = {
    ...settings,
    reminder_type: settings.reminder_type ? [settings.reminder_type] : CARE_TYPES,
  } as CareDashboardFilter;
  const { data, error, loading, retry } = useWidgetData(widgetKey, filter, careApi.getDashboard);
  const { isBusy, run } = useWidgetActions();
  const listPath = useWidgetListPath(widgetKey, editMode);
  // A watering the rain has postponed is no task of the coming days; its note and the way back are in the task list.
  const entries = (data ?? []).filter((entry) => !entry.rain_deferred);
  const more = entries.length - SHOWN;

  const confirm = ({ task_key, plant_key, reminder_type, occurrence }: CareDashboardEntry) =>
    task_key
      ? tasksApi.completeTask(task_key, {})
      : careApi.confirmReminder(plant_key, reminder_type, { occurrence });

  return (
    <DataWidgetShell
      widgetKey={widgetKey}
      icon={<LocalFloristIcon fontSize="small" color="primary" />}
      editMode={editMode}
      loading={loading}
      error={error}
      onRetry={retry}
      hasLocation={Boolean(filter.location_key)}
      empty={
        entries.length === 0
          ? t(`dashboard.widgets.care_reminders.${filter.location_key ? 'emptyLocation' : 'empty'}`)
          : null
      }
    >
      <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
        {entries.slice(0, SHOWN).map((entry) => {
          const texts = { type: t(`enums.reminderType.${entry.reminder_type}`), plant: entry.plant_name };
          const id = `care:${entry.plant_key}:${entry.reminder_type}`;
          const disabled = editMode || isBusy(id);
          return (
            <DueRow
              key={id}
              testId={`care-reminder-${entry.plant_key}-${entry.reminder_type}`}
              urgency={entry.urgency === 'not_due' ? 'upcoming' : entry.urgency}
              dueDate={entry.due_date}
              media={<PlantPhoto uri={entry.photo_uri} />}
              actions={
                canEdit && (
                  <>
                    {entry.urgency !== 'upcoming' && (
                      <Button
                        size="small"
                        color="inherit"
                        startIcon={<SnoozeIcon />}
                        disabled={disabled}
                        aria-label={t('dashboard.widgets.care_reminders.snoozeReminder', texts)}
                        onClick={({ currentTarget }) =>
                          void run(
                            id,
                            () => careApi.snoozeReminder(entry.plant_key, entry.reminder_type, 1, entry.occurrence),
                            t('dashboard.widgets.care_reminders.snoozed', texts),
                            currentTarget,
                          )
                        }
                        sx={{ minHeight: 48 }}
                      >
                        {t('dashboard.widgets.care_reminders.later')}
                      </Button>
                    )}
                    <Button
                      size="small"
                      startIcon={<CheckIcon />}
                      disabled={disabled}
                      aria-label={t('dashboard.widgets.care_reminders.confirmReminder', texts)}
                      onClick={({ currentTarget }) =>
                        void run(
                          id,
                          () => confirm(entry),
                          t('dashboard.widgets.care_reminders.confirmed', texts),
                          currentTarget,
                        )
                      }
                      sx={{ minHeight: 48 }}
                      data-testid="care-reminder-confirm"
                    >
                      {t('dashboard.widgets.shared.done')}
                    </Button>
                  </>
                )
              }
            >
              <WidgetLink to={editMode ? null : `/pflanzen/plant-instances/${entry.plant_key}`}>
                <Typography variant="body2" sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}>
                  {entry.plant_name}
                </Typography>
                <Typography variant="caption" color="text.secondary" sx={{ overflowWrap: 'anywhere' }}>
                  {[texts.type, entry.location_name].filter(Boolean).join(' · ')}
                </Typography>
              </WidgetLink>
            </DueRow>
          );
        })}
      </Box>
      {more > 0 &&
        (listPath ? (
          <Button component={RouterLink} to={listPath} sx={{ minHeight: 48 }} data-testid={`widget-${widgetKey}-more`}>
            {t('dashboard.widgets.care_reminders.more', { count: more })}
          </Button>
        ) : (
          <Typography variant="body2" color="text.secondary">
            {t('dashboard.widgets.care_reminders.moreHidden', { count: more })}
          </Typography>
        ))}
    </DataWidgetShell>
  );
}
