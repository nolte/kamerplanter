import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Divider from '@mui/material/Divider';
import Grid from '@mui/material/Grid';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Chip from '@mui/material/Chip';
import Tooltip from '@mui/material/Tooltip';
import HelpTooltip from '@/components/common/HelpTooltip';
import type { RequirementProfile, NutrientProfile } from '@/api/types';
import { formatNumber, formatNumberWithUnit } from '@/utils/formatting';

interface Props {
  reqProfile: RequirementProfile | null;
  nutProfile: NutrientProfile | null;
  readOnly?: boolean;
  /** Stands in for the card of `reqProfile`, e.g. the garden's own targets. */
  climateCard?: ReactNode;
}

/** The climate and the nutrient targets of one phase, side by side; a missing one is left out. */
export default function ProfileCards({ reqProfile, nutProfile, readOnly, climateCard }: Props) {
  const { t } = useTranslation();

  return (
    <Grid container spacing={2}>
      {climateCard && <Grid size={{ xs: 12, md: 6 }}>{climateCard}</Grid>}
      {reqProfile && (
        <Grid size={{ xs: 12, md: 6 }}>
          <Card variant="outlined">
            <CardContent>
              <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1.5 }}>
                {t('pages.profiles.requirements')}
              </Typography>
              <ProfileRow term="ppfd" label={t('pages.profiles.lightPpfd')} value={formatNumberWithUnit(reqProfile.light_ppfd_target, 'µmol/m²/s')} />
              <ProfileRow
                term="photoperiod"
                label={t('pages.profiles.photoperiodHours')}
                value={formatNumberWithUnit(reqProfile.photoperiod_hours, 'h')}
                detail={
                  reqProfile.photoperiod_source
                    ? t(`enums.photoperiodSource.${reqProfile.photoperiod_source}`)
                    : t('pages.profiles.photoperiodSourceUnknown')
                }
                detailTestId="profile-photoperiod-source"
              />
              {!readOnly && reqProfile.photoperiod_source !== 'sourced' && (
                <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 0.5 }} data-testid="profile-photoperiod-source-todo">
                  {t('pages.profiles.photoperiodSourceTodo')}
                </Typography>
              )}
              <Divider sx={{ my: 1 }} />
              <ProfileRow label={t('pages.profiles.tempDay')} value={formatNumberWithUnit(reqProfile.temperature_day_c, '°C')} />
              <ProfileRow label={t('pages.profiles.tempNight')} value={formatNumberWithUnit(reqProfile.temperature_night_c, '°C')} />
              <ProfileRow term="rh" label={t('pages.profiles.humidityDay')} value={formatNumberWithUnit(reqProfile.humidity_day_percent, '%')} />
              <ProfileRow label={t('pages.profiles.humidityNight')} value={formatNumberWithUnit(reqProfile.humidity_night_percent, '%')} />
              <ProfileRow term="vpd" label={t('pages.profiles.vpdTarget')} value={reqProfile.vpd_target_kpa === null ? t('pages.profiles.vpdTargetNone') : formatNumberWithUnit(reqProfile.vpd_target_kpa, 'kPa')} />
            </CardContent>
          </Card>
        </Grid>
      )}

      {nutProfile && (
        <Grid size={{ xs: 12, md: 6 }}>
          <Card variant="outlined">
            <CardContent>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap', mb: 1.5 }}>
                <Typography variant="subtitle2" color="text.secondary">
                  {t('pages.profiles.nutrients')}
                </Typography>
                {nutProfile.feed === false && (
                  <Tooltip title={t('pages.profiles.noFeedTooltip')} arrow enterTouchDelay={0}>
                    <Box
                      component="span"
                      sx={{ display: 'inline-flex', cursor: 'help' }}
                      tabIndex={0}
                      role="note"
                      aria-label={t('pages.profiles.noFeedTooltip')}
                    >
                      <Chip
                        label={t('pages.profiles.noFeed')}
                        size="small"
                        color="info"
                        variant="outlined"
                      />
                    </Box>
                  </Tooltip>
                )}
              </Box>
              {nutProfile.micros_available === false && (
                <Alert severity="warning" sx={{ mb: 1.5 }}>
                  <AlertTitle>{t('pages.profiles.microLockoutTitle')}</AlertTitle>
                  {t('pages.profiles.microLockoutIntro')}
                  {nutProfile.ph_note ? (
                    <Typography variant="body2" sx={{ mt: 1 }}>
                      {nutProfile.ph_note}
                    </Typography>
                  ) : null}
                </Alert>
              )}
              <ProfileRow term="npk" label={t('pages.profiles.npkRatio')} value={nutProfile.npk_ratio.map((part) => formatNumber(part)).join(' – ')} />
              <Divider sx={{ my: 1 }} />
              <ProfileRow term="ec" label="EC" value={formatNumberWithUnit(nutProfile.target_ec_ms, 'mS/cm')} />
              <ProfileRow term="ph" label="pH" value={formatNumber(nutProfile.target_ph)} />
              {nutProfile.calcium_ppm != null && <ProfileRow label="Ca" value={formatNumberWithUnit(nutProfile.calcium_ppm, 'ppm')} />}
              {nutProfile.magnesium_ppm != null && <ProfileRow label="Mg" value={formatNumberWithUnit(nutProfile.magnesium_ppm, 'ppm')} />}
            </CardContent>
          </Card>
        </Grid>
      )}
    </Grid>
  );
}

interface ProfileRowProps {
  label: string;
  value: string;
  /** Glossary key of a technical term in the label (UI-NFR-011). */
  term?: string;
  /** A second line under the value, e.g. where the value came from (#2857). */
  detail?: string;
  detailTestId?: string;
}

function ProfileRow({ label, value, term, detail, detailTestId }: ProfileRowProps) {
  return (
    <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 1, py: 0.5 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
        <Typography variant="body2" color="text.secondary">{label}</Typography>
        {term && <HelpTooltip term={term} iconOnly />}
      </Box>
      <Box sx={{ textAlign: 'right' }}>
        <Typography variant="body2">{value}</Typography>
        {detail && (
          <Typography variant="caption" color="text.secondary" data-testid={detailTestId}>
            {detail}
          </Typography>
        )}
      </Box>
    </Box>
  );
}
