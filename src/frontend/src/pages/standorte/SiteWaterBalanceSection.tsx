import { useId, useMemo, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import Collapse from '@mui/material/Collapse';
import type { ChipProps } from '@mui/material/Chip';
import Grid from '@mui/material/Grid';
import LinearProgress from '@mui/material/LinearProgress';
import Skeleton from '@mui/material/Skeleton';
import Stack from '@mui/material/Stack';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import EmptyState from '@/components/common/EmptyState';
import LoadingStatus from '@/components/common/LoadingStatus';
import WeatherProvenanceBadge from '@/components/weather/WeatherProvenanceBadge';
import { useSiteWaterBalance } from '@/hooks/useSiteWaterBalance';
import type {
  EtQuality,
  RunWaterBalance,
  WaterBalanceDay,
  WaterBalanceRainInput,
} from '@/api/types';
import { formatDate, formatDateWith, formatFixed } from '@/utils/formatting';
import { formatSiteDateTime, rainDivergence } from './waterBalance';

const QUALITY_COLOR: Record<EtQuality, ChipProps['color']> = {
  high: 'success',
  medium: 'warning',
  low: 'default',
};

const T = 'pages.irrigation.waterBalance';

function Value({
  label,
  testId,
  children,
}: {
  label: string;
  testId: string;
  children: ReactNode;
}) {
  return (
    <Box data-testid={testId}>
      <Typography component="dt" variant="caption" color="text.secondary">
        {label}
      </Typography>
      <Box component="dd" sx={{ m: 0, typography: 'body2', overflowWrap: 'anywhere' }}>
        {children}
      </Box>
    </Box>
  );
}

function Rain({
  rain,
  showDate,
  testId,
}: {
  rain: WaterBalanceRainInput;
  showDate: boolean;
  testId: string;
}) {
  const { t } = useTranslation();
  return (
    <Value
      label={showDate ? t(`${T}.rainOnDay`, { date: formatDate(rain.day) }) : t(`${T}.rain`)}
      testId={testId}
    >
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 0.5 }}>
        {rain.origin === 'gap' ? (
          <span>{t(`${T}.rainNoValue`)}</span>
        ) : (
          <>
            <span>{formatFixed(rain.amount_mm, 1)} mm</span>
            <WeatherProvenanceBadge
              dataKind={rain.origin === 'measured' ? 'observed' : 'forecast'}
            />
          </>
        )}
        {!rain.credited && <Chip label={t(`${T}.notCredited`)} size="small" variant="outlined" />}
      </Box>
    </Value>
  );
}

function Day({ run, day, today }: { run: RunWaterBalance; day: WaterBalanceDay; today: string }) {
  const { t } = useTranslation();
  const testId = `water-balance-day-${run.run_key}-${day.demand_date}`;
  const date = formatDateWith(day.demand_date, {
    weekday: 'short',
    day: '2-digit',
    month: '2-digit',
  });
  const isFallback = run.balance_tier === 'fallback';
  const hasStore = day.store_end_mm != null && run.capacity_mm != null && run.capacity_mm > 0;

  return (
    <Card variant="outlined" sx={{ height: '100%' }} data-testid={testId}>
      <CardContent>
        <Typography variant="subtitle2" component="h4" sx={{ mb: 1 }}>
          {day.demand_date === today ? t(`${T}.today`, { date }) : date}
        </Typography>
        <Stack component="dl" spacing={1} sx={{ m: 0 }}>
          <Value label={t(`${T}.netDemand`)} testId={`${testId}-net-demand`}>
            <strong>
              {t(`${T}.netDemandValue`, {
                mm: formatFixed(day.net_demand_mm, 1),
                liters: formatFixed(day.recommended_volume_liters, 1),
              })}
            </strong>
          </Value>
          {day.rain_inputs.length === 0 ? (
            <Value label={t(`${T}.rain`)} testId={`${testId}-rain`}>
              {t(`${T}.rainUnknown`)}
            </Value>
          ) : (
            // A location without a store has up to two amounts, of the previous and of the current day.
            day.rain_inputs.map((rain) => (
              <Rain
                key={rain.day}
                rain={rain}
                showDate={isFallback}
                testId={`${testId}-rain-${rain.day}`}
              />
            ))
          )}
          {hasStore && (
            <Value label={t(`${T}.store`)} testId={`${testId}-store`}>
              {t(`${T}.storeValue`, {
                level: formatFixed(day.store_end_mm, 1),
                capacity: formatFixed(run.capacity_mm, 1),
              })}
              {/* The same value as the text beside it, so it is kept from assistive technology. */}
              <LinearProgress
                aria-hidden="true"
                variant="determinate"
                value={Math.min(100, (100 * (day.store_end_mm ?? 0)) / (run.capacity_mm ?? 1))}
                sx={{ mt: 0.5, borderRadius: 1 }}
              />
            </Value>
          )}
          <Value label={t(`${T}.et0`)} testId={`${testId}-et0`}>
            {formatFixed(day.et0_mm, 1)} mm
          </Value>
          <Value label={t(`${T}.etc`)} testId={`${testId}-etc`}>
            {formatFixed(day.etc_mm, 1)} mm
          </Value>
          <Value label={t(`${T}.method`)} testId={`${testId}-method`}>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 0.5 }}>
              <span>{t(`enums.etMethod.${day.et_method}`, { defaultValue: day.et_method })}</span>
              {/* `describeChild`: as a name the hint would replace the chip's visible text (WCAG 2.5.3). */}
              <Tooltip
                title={t(`enums.etQualityHint.${day.quality}`)}
                describeChild
                arrow
                enterDelay={300}
              >
                <Chip
                  label={t(`enums.etQuality.${day.quality}`)}
                  size="small"
                  color={QUALITY_COLOR[day.quality]}
                  tabIndex={0}
                />
              </Tooltip>
            </Box>
          </Value>
        </Stack>
      </CardContent>
    </Card>
  );
}

function Run({ run, today }: { run: RunWaterBalance; today: string }) {
  const { t } = useTranslation();
  const rainIgnored = run.days.some((day) => day.rain_inputs.some((rain) => !rain.credited));

  return (
    <Box
      component="section"
      aria-label={run.run_name}
      data-testid={`water-balance-run-${run.run_key}`}
    >
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
        <Typography variant="subtitle1" component="h3" sx={{ overflowWrap: 'anywhere' }}>
          {run.run_name}
        </Typography>
        {run.run_status === 'completed' && (
          <Chip label={t(`${T}.completedRun`)} size="small" variant="outlined" />
        )}
      </Box>
      {run.location_name && (
        <Typography variant="body2" color="text.secondary">
          {run.location_name}
        </Typography>
      )}
      {run.fallback_reason && (
        <Typography
          variant="body2"
          sx={{ mt: 0.5 }}
          data-testid={`water-balance-reason-${run.run_key}`}
        >
          {t(`enums.waterBalanceFallbackReason.${run.fallback_reason}`)}
        </Typography>
      )}
      {rainIgnored && (
        <Typography
          variant="body2"
          sx={{ mt: 0.5 }}
          data-testid={`water-balance-not-credited-${run.run_key}`}
        >
          {t(`${T}.notCreditedHint`)}
        </Typography>
      )}
      {/* Cards instead of a table: one below the other on a phone, so nothing scrolls sideways. */}
      <Grid container spacing={1.5} sx={{ mt: 1 }}>
        {run.days.map((day) => (
          <Grid key={day.demand_date} size={{ xs: 12, sm: 6, lg: 3 }}>
            <Day run={run} day={day} today={today} />
          </Grid>
        ))}
      </Grid>
    </Box>
  );
}

/** A text button that opens and closes the region *controls*; the label stays, `aria-expanded` tells the state. */
function DisclosureButton({
  expanded,
  controls,
  onToggle,
  testId,
  children,
}: {
  expanded: boolean;
  controls: string;
  onToggle: () => void;
  testId: string;
  children: ReactNode;
}) {
  return (
    <Button
      size="small"
      onClick={onToggle}
      aria-expanded={expanded}
      aria-controls={controls}
      endIcon={expanded ? <ExpandLessIcon /> : <ExpandMoreIcon />}
      sx={{ minHeight: 48, textAlign: 'left' }}
      data-testid={testId}
    >
      {children}
    </Button>
  );
}

/** What ET₀ and ETc mean, as visible text: a tooltip is hard to reach on a phone. */
function ValuesHelp() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const id = useId();

  return (
    <Box>
      <DisclosureButton
        expanded={open}
        controls={id}
        onToggle={() => setOpen((shown) => !shown)}
        testId="water-balance-help-button"
      >
        {t(`${T}.helpTitle`)}
      </DisclosureButton>
      <Collapse in={open} id={id} data-testid="water-balance-help">
        <Stack spacing={1} sx={{ pt: 1 }}>
          {(['et0', 'etc'] as const).map((value) => (
            <Typography key={value} variant="body2">
              <strong>{t(`${T}.${value}`)}:</strong> {t(`${T}.${value}Help`)}
            </Typography>
          ))}
        </Stack>
      </Collapse>
    </Box>
  );
}

interface Props {
  siteKey: string;
}

/**
 * REQ-037 §4 — "Wasserbilanz" on the site detail page: per planting run today and the following days of the
 * look-ahead, and a notice when yesterday's measured and forecast rain are far apart. It shows the stored
 * values and changes none of them.
 */
export default function SiteWaterBalanceSection({ siteKey }: Props) {
  const { t } = useTranslation();
  const { loading, error, balance, refetch } = useSiteWaterBalance(siteKey);
  const [showCompleted, setShowCompleted] = useState(false);
  const completedId = useId();

  const { current, completed } = useMemo(() => {
    const runs = balance?.runs ?? [];
    return {
      current: runs.filter((run) => run.run_status !== 'completed'),
      completed: runs.filter((run) => run.run_status === 'completed'),
    };
  }, [balance]);
  const divergence = useMemo(() => (balance ? rainDivergence(balance) : null), [balance]);

  // With nothing but completed runs there is nothing to tidy away behind the button.
  const canToggle = current.length > 0 && completed.length > 0;
  const completedVisible = showCompleted || !canToggle;
  const visible = completedVisible ? [...current, ...completed] : current;
  const hasFollowingDays = visible.some((run) => run.days.some((day) => day.is_lookahead));

  return (
    <Card variant="outlined" sx={{ mt: 4 }} data-testid="water-balance-widget">
      <CardContent>
        <Typography variant="h6" component="h2" sx={{ mb: 0.5 }}>
          {t(`${T}.title`)}
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t(`${T}.description`)}
        </Typography>

        {loading && (
          <Box aria-busy="true" data-testid="water-balance-loading-skeleton">
            <LoadingStatus label={t(`${T}.loading`)} />
            <Skeleton variant="rectangular" height={180} sx={{ borderRadius: 1 }} />
          </Box>
        )}

        {error && (
          <Alert
            severity="error"
            data-testid="water-balance-error"
            action={
              <Button
                color="inherit"
                size="small"
                onClick={refetch}
                data-testid="water-balance-retry-button"
              >
                {t('common.retry')}
              </Button>
            }
          >
            {t(`${T}.loadError`)}
          </Alert>
        )}

        {balance && balance.runs.length === 0 && (
          <Box data-testid="water-balance-empty">
            <EmptyState message={t(`${T}.emptyTitle`)} description={t(`${T}.empty`)} />
          </Box>
        )}

        {balance && balance.runs.length > 0 && (
          <Stack spacing={3}>
            {divergence && (
              // Information, not an emergency: `status` does not interrupt a screen reader as `alert` would.
              <Alert severity="info" role="status" data-testid="water-balance-divergence">
                <AlertTitle>{t(`${T}.divergenceTitle`)}</AlertTitle>
                {t(`${T}.divergence`, {
                  day: formatDate(divergence.day),
                  measured: formatFixed(divergence.measured_mm, 1),
                  forecast: formatFixed(divergence.forecast_mm, 1),
                  fetchedAt: formatSiteDateTime(divergence.forecast_fetched_at, balance.timezone),
                })}
              </Alert>
            )}
            <Box>
              {hasFollowingDays && (
                <Typography variant="body2" data-testid="water-balance-not-additive">
                  {t(`${T}.notAdditive`)}
                </Typography>
              )}
              <ValuesHelp />
            </Box>
            {current.map((run) => (
              <Run key={run.run_key} run={run} today={balance.today} />
            ))}
            {canToggle && (
              <Box>
                <DisclosureButton
                  expanded={showCompleted}
                  controls={completedId}
                  onToggle={() => setShowCompleted((shown) => !shown)}
                  testId="water-balance-completed-button"
                >
                  {t(`${T}.completedRuns`, { count: completed.length })}
                </DisclosureButton>
              </Box>
            )}
            {completed.length > 0 && (
              // Always there, so that `aria-controls` points at an element while the runs are hidden.
              <Box id={completedId} hidden={!completedVisible}>
                {completedVisible && (
                  <Stack spacing={3}>
                    {completed.map((run) => (
                      <Run key={run.run_key} run={run} today={balance.today} />
                    ))}
                  </Stack>
                )}
              </Box>
            )}
          </Stack>
        )}
      </CardContent>
    </Card>
  );
}
