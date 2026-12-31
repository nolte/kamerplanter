import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import YardIcon from '@mui/icons-material/Yard';
import * as dashboardApi from '@/api/endpoints/dashboard';
import type { DashboardPlantsOverview, PlantGrouping } from '@/api/types';
import type { WidgetComponentProps } from '@/components/dashboard/widgetRegistry';
import DataWidgetShell, { useWidgetListPath, WidgetLink } from '@/components/dashboard/widgets/DataWidgetShell';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useWidgetData } from '@/hooks/useWidgetData';
import { effectiveWidgetConfig } from '@/lib/widgetConfig';

/** A widget is an overview; the plants beyond these are told as a number. */
const SHOWN = 5;

/** REQ-009 §1.8 — how many plants per phase or location, and which of them have something overdue. */
export default function ActivePlantsWidget({ widgetKey, config, editMode = false }: WidgetComponentProps) {
  const { t } = useTranslation();
  const { canEdit } = useTenantPermissions();
  const settings = effectiveWidgetConfig(widgetKey, config) as { group_by: PlantGrouping };
  const { data, error, loading, retry } = useWidgetData(widgetKey, settings, dashboardApi.getPlantsOverview);
  const listPath = useWidgetListPath(widgetKey, editMode);
  const byLocation = settings.group_by === 'location';

  const groupLabel = ({ key, name }: DashboardPlantsOverview['groups'][number]) => {
    if (!key) return t(`dashboard.widgets.active_plants_summary.${byLocation ? 'noLocation' : 'noPhase'}`);
    return byLocation ? (name ?? key) : t(`enums.phaseName.${key}`, { defaultValue: name ?? key });
  };
  const reasons = ({ overdue_tasks, overdue_care }: DashboardPlantsOverview['attention'][number]) =>
    [
      ...(overdue_tasks ? [t('dashboard.widgets.active_plants_summary.overdueTasks', { count: overdue_tasks })] : []),
      ...(overdue_care.length
        ? [
            t('dashboard.widgets.active_plants_summary.overdueCare', {
              types: overdue_care.map((type) => t(`enums.reminderType.${type}`)).join(', '),
            }),
          ]
        : []),
    ].join(' · ');

  const more = data ? data.attention_total - Math.min(SHOWN, data.attention.length) : 0;

  return (
    <DataWidgetShell
      widgetKey={widgetKey}
      icon={<YardIcon fontSize="small" color="primary" />}
      editMode={editMode}
      loading={loading}
      error={error}
      onRetry={retry}
      empty={
        data?.plants_active === 0 ? (
          <>
            <Typography variant="body2">{t('dashboard.widgets.active_plants_summary.empty')}</Typography>
            {canEdit && listPath && (
              <Button component={RouterLink} to={listPath} sx={{ minHeight: 48 }}>
                {t('dashboard.widgets.active_plants_summary.add')}
              </Button>
            )}
          </>
        ) : null
      }
    >
      {data && (
        <>
          <Typography variant="body2" color="text.secondary">
            {t('dashboard.widgets.active_plants_summary.total', { count: data.plants_active })}
          </Typography>
          <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
            {data.groups.map((group) => {
              const label = groupLabel(group);
              return (
                <li key={group.key ?? 'none'} data-testid={`plant-group-${group.key ?? 'none'}`}>
                  <WidgetLink
                    // The list searches the names it shows, so the label finds the group.
                    to={listPath && group.key ? `${listPath}?${new URLSearchParams({ q: label })}` : null}
                    label={t('dashboard.widgets.active_plants_summary.openGroup', { group: label, count: group.count })}
                  >
                    <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 1 }}>
                      <Typography variant="body2" sx={{ overflowWrap: 'anywhere', minWidth: 0 }}>
                        {label}
                      </Typography>
                      <Typography variant="body2" sx={{ fontWeight: 600 }}>
                        {group.count}
                      </Typography>
                    </Box>
                  </WidgetLink>
                </li>
              );
            })}
          </Box>
          {data.attention_total === 0 ? (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              {t('dashboard.widgets.active_plants_summary.noAttention')}
            </Typography>
          ) : (
            <>
              <Typography variant="subtitle2" component="h3" sx={{ mt: 1 }}>
                {t('dashboard.widgets.active_plants_summary.attention', { count: data.attention_total })}
              </Typography>
              <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
                {data.attention.slice(0, SHOWN).map((plant) => (
                  <li key={plant.plant_key} data-testid={`plant-attention-${plant.plant_key}`}>
                    <WidgetLink to={editMode ? null : `/pflanzen/plant-instances/${plant.plant_key}`}>
                      <Typography variant="body2" sx={{ fontWeight: 600, overflowWrap: 'anywhere' }}>
                        {plant.plant_name}
                      </Typography>
                      <Typography variant="caption" color="error" sx={{ overflowWrap: 'anywhere' }}>
                        {reasons(plant)}
                      </Typography>
                    </WidgetLink>
                  </li>
                ))}
              </Box>
              {more > 0 && (
                <Typography variant="body2" color="text.secondary">
                  {t('dashboard.widgets.active_plants_summary.more', { count: more })}
                </Typography>
              )}
            </>
          )}
        </>
      )}
    </DataWidgetShell>
  );
}
