import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Typography from '@mui/material/Typography';
import ErrorOutlineIcon from '@mui/icons-material/ErrorOutlined';
import WarningAmberIcon from '@mui/icons-material/WarningAmber';
import WaterDropIcon from '@mui/icons-material/WaterDrop';
import * as tanksApi from '@/api/endpoints/tanks';
import type { TankOverviewItem } from '@/api/types';
import type { WidgetComponentProps } from '@/components/dashboard/widgetRegistry';
import DataWidgetShell, { WidgetLink } from '@/components/dashboard/widgets/DataWidgetShell';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useWidgetData } from '@/hooks/useWidgetData';
import { effectiveWidgetConfig } from '@/lib/widgetConfig';
import { formatDate, formatDateTime, formatNumber } from '@/utils/formatting';

/** Not asked for its visibility: whoever has the widget but not the module gets the page's way to show it. */
const TANKS_PATH = '/standorte/tanks';

/** REQ-009 §1.9 — the tanks of the garden with their latest fill level and next maintenance step. */
export default function TankStatusWidget({ widgetKey, config, editMode = false }: WidgetComponentProps) {
  const { t } = useTranslation();
  const { canEdit } = useTenantPermissions();
  const settings = effectiveWidgetConfig(widgetKey, config) as { only_conspicuous: boolean };
  const { data, error, loading, retry } = useWidgetData(widgetKey, settings, tanksApi.getTankOverview);

  const emptyText = () => {
    if (!data || data.items.length > 0) return null;
    if (data.tanks_total > 0) return t('dashboard.widgets.tank_status.nothingConspicuous');
    return (
      <>
        <Typography variant="body2">{t('dashboard.widgets.tank_status.empty')}</Typography>
        {canEdit && !editMode && (
          <Button component={RouterLink} to={TANKS_PATH} sx={{ minHeight: 48 }}>
            {t('dashboard.widgets.tank_status.add')}
          </Button>
        )}
      </>
    );
  };
  const more = data ? data.total - data.items.length : 0;

  return (
    <DataWidgetShell
      widgetKey={widgetKey}
      icon={<WaterDropIcon fontSize="small" color="primary" />}
      editMode={editMode}
      loading={loading}
      error={error}
      onRetry={retry}
      empty={emptyText()}
    >
      {data && (
        <>
          <Box component="ul" sx={{ listStyle: 'none', m: 0, p: 0 }}>
            {data.items.map((tank) => (
              <Box
                component="li"
                key={tank.tank_key}
                data-testid={`tank-row-${tank.tank_key}`}
                sx={{ py: 0.5, borderBottom: 1, borderColor: 'divider', '&:last-of-type': { borderBottom: 0 } }}
              >
                <WidgetLink to={editMode ? null : `${TANKS_PATH}/${tank.tank_key}`}>
                  <TankRow tank={tank} />
                </WidgetLink>
              </Box>
            ))}
          </Box>
          {more > 0 && (
            <WidgetLink to={editMode ? null : TANKS_PATH}>
              <Typography variant="body2">{t('dashboard.widgets.tank_status.more', { count: more })}</Typography>
            </WidgetLink>
          )}
        </>
      )}
    </DataWidgetShell>
  );
}

function TankRow({ tank }: { tank: TankOverviewItem }) {
  const { t } = useTranslation();
  const step = tank.next_step;
  const conspicuousStep = step?.status === 'overdue' || step?.status === 'never_performed';
  const levels = [
    ...(tank.fill_level_percent === null
      ? []
      : [`${formatNumber(tank.fill_level_percent)} % · ${formatDateTime(tank.fill_percent_at)}`]),
    ...(tank.fill_level_liters === null
      ? []
      : [`${formatNumber(tank.fill_level_liters)} l · ${formatDateTime(tank.fill_liters_at)}`]),
  ];
  const stepText = () => {
    if (!step) return t('dashboard.widgets.tank_status.noSchedule');
    const wording = step.status === 'overdue' || step.status === 'never_performed' ? step.status : 'due';
    return t(`dashboard.widgets.tank_status.step.${wording}`, {
      type: t(`enums.maintenanceType.${step.maintenance_type}`),
      date: formatDate(step.next_due),
    });
  };

  return (
    <>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 1 }}>
        <Typography variant="body2" sx={{ fontWeight: 600, overflowWrap: 'anywhere', minWidth: 0 }}>
          {tank.tank_name}
        </Typography>
        {tank.is_low && (
          <Chip
            size="small"
            variant="outlined"
            color="warning"
            icon={<WarningAmberIcon />}
            label={t('dashboard.widgets.tank_status.low')}
          />
        )}
      </Box>
      {(levels.length ? levels : [t('dashboard.widgets.tank_status.noReading')]).map((level) => (
        <Typography key={level} variant="body2" color="text.secondary">
          {level}
        </Typography>
      ))}
      <Typography
        variant="body2"
        color={step?.status === 'overdue' ? 'error' : 'text.secondary'}
        sx={{ display: 'flex', alignItems: 'center', gap: 0.5, overflowWrap: 'anywhere' }}
      >
        {conspicuousStep && <ErrorOutlineIcon fontSize="inherit" aria-hidden />}
        <span>{stepText()}</span>
      </Typography>
    </>
  );
}
