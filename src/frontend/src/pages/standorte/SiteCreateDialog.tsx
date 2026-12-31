import { useEffect, useMemo, useState, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import FormDialog from '@/components/form/FormDialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import Typography from '@mui/material/Typography';
import Alert from '@mui/material/Alert';
import { useWatch } from 'react-hook-form';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';
import Form from '@/components/form/Form';
import FormTextField from '@/components/form/FormTextField';
import FormNumberField from '@/components/form/FormNumberField';
import FormSelectField from '@/components/form/FormSelectField';
import FormClimateZoneField from '@/components/form/FormClimateZoneField';
import FormTimezoneField from '@/components/form/FormTimezoneField';
import FormRow from '@/components/form/FormRow';
import FormActions from '@/components/form/FormActions';
import ExpertiseFieldWrapper from '@/components/common/ExpertiseFieldWrapper';
import ShowAllFieldsToggle from '@/components/common/ShowAllFieldsToggle';
import WaterSourceSection, { TAP_WATER_DEFAULTS, RO_WATER_DEFAULTS } from '@/components/water/WaterSourceSection';
import { useExpertiseLevel } from '@/hooks/useExpertiseLevel';
import { useAppDispatch } from '@/store/hooks';
import { resetShowAllFields } from '@/store/slices/uiSlice';
import { useResetShowAllFieldsOnClose } from '@/hooks/useResetShowAllFieldsOnClose';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useApiError } from '@/hooks/useApiError';
import { siteFieldConfig } from '@/config/fieldConfigs';
import * as api from '@/api/endpoints/sites';
import type { SiteWaterConfig } from '@/api/types';
import GpsDetectButton from './GpsDetectButton';
import {
  buildSiteResolver,
  gpsToPayload,
  frostDatesToFields,
  frostDatesToPayload,
  isWeatherRelevantSiteType,
  siteTypeOptions,
  soilWaterDefaultToPayload,
  thresholdsToFields,
  type SiteFormData,
} from './siteForm';
import SoilWaterCapacityField from './SoilWaterCapacityField';
import SiteFrostDatesFields from './SiteFrostDatesFields';

// The garden-planning thresholds are not part of the create dialog: a new site starts with the defaults
// (WP 8.24) and they are changed on the site page. They sit in the form values so the shared schema holds.
const DEFAULT_VALUES: SiteFormData = {
  name: '',
  type: 'indoor',
  gps_lat: '',
  gps_lon: '',
  climate_zone: '',
  total_area_m2: 0,
  timezone: 'UTC',
  ...thresholdsToFields(null),
  // REQ-037 v1.6 (F-29): no preset (REQ-053 E-10).
  soil_water_capacity_default_mm_per_dm: null,
  ...frostDatesToFields(null),
};

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}

export default function SiteCreateDialog({ open, onClose, onCreated }: Props) {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const dispatch = useAppDispatch();
  const [saving, setSaving] = useState(false);
  const { showAllOverride, toggleShowAll, level } = useExpertiseLevel();
  // REQ-037 v1.6 (F-29): only the lead may give the new site a soil-water capacity default.
  const { canChangeSoilWaterSettings } = useTenantPermissions();

  useResetShowAllFieldsOnClose(open);
  const handleClose = useCallback(() => {
    dispatch(resetShowAllFields());
    onClose();
  }, [dispatch, onClose]);
  const [waterConfig, setWaterConfig] = useState<SiteWaterConfig>({
    has_ro_system: false,
    tap_water_profile: { ...TAP_WATER_DEFAULTS },
    ro_water_profile: { ...RO_WATER_DEFAULTS },
  });

  const resolver = useMemo(() => buildSiteResolver(t), [t]);
  const typeOptions = useMemo(() => siteTypeOptions(t), [t]);
  const { control, handleSubmit, reset, setValue } = useDialogForm<SiteFormData>({
    resolver,
    defaultValues: DEFAULT_VALUES,
  });
  const applyFieldViolation = useFormFieldViolations(control);
  // REQ-046 follow-up — the weather/frost section only ever unlocks for
  // weather-relevant sites (outdoor/greenhouse/balcony, see
  // WEATHER_RELEVANT_SITE_TYPES and WeatherSourceSection in SiteDetailPage).
  // Watching the live type keeps the discreet hint below the GPS fields in
  // sync as the user picks a different type, without waiting for submit.
  const watchedType = useWatch({ control, name: 'type' });
  const weatherEnabledForType = isWeatherRelevantSiteType(watchedType);
  useEffect(() => {
    if (!open) {
      reset(DEFAULT_VALUES);
    }
  }, [open, reset]);


  const onSubmit = async (data: SiteFormData) => {
    try {
      setSaving(true);
      await api.createSite({
        name: data.name,
        type: data.type,
        gps_coordinates: gpsToPayload(data),
        climate_zone: data.climate_zone,
        total_area_m2: data.total_area_m2,
        timezone: data.timezone,
        water_config: waterConfig,
        ...soilWaterDefaultToPayload(data, canChangeSoilWaterSettings),
        ...frostDatesToPayload(data, null),
      });
      notification.success(t('common.create'));
      reset();
      setWaterConfig({ has_ro_system: false, tap_water_profile: { ...TAP_WATER_DEFAULTS }, ro_water_profile: { ...RO_WATER_DEFAULTS } });
      onCreated();
    } catch (err) {
      handleError(err, applyFieldViolation);
    } finally {
      setSaving(false);
    }
  };

  const fc = siteFieldConfig;

  return (
    <FormDialog control={control} fullScreen={fullScreen} open={open} onClose={handleClose} maxWidth="sm" fullWidth aria-labelledby="site-create-dialog-title" data-testid="site-create-dialog">
      <DialogTitle id="site-create-dialog-title">{t('pages.sites.create')}</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('pages.sites.createIntro')}
        </Typography>
        <Form onSubmit={handleSubmit(onSubmit)}>
          {/* beginner */}
          <FormTextField name="name" control={control} label={t('pages.sites.name')} helperText={t('pages.sites.nameHelper')} required autoFocus />
          <ExpertiseFieldWrapper minLevel={fc.type.level}>
            <FormSelectField name="type" control={control} label={t('pages.sites.type')} options={typeOptions} helperText={t('pages.sites.typeHelper')} required />
          </ExpertiseFieldWrapper>
          {/* intermediate */}
          <ExpertiseFieldWrapper minLevel={fc.gps.level}>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1, mb: 0.5 }}>
              {t('pages.sites.gpsHelper')}
            </Typography>
            <FormRow>
              <FormNumberField name="gps_lat" control={control} label={t('pages.sites.gpsLat')} min={-90} max={90} />
              <FormNumberField name="gps_lon" control={control} label={t('pages.sites.gpsLon')} min={-180} max={180} />
            </FormRow>
            <GpsDetectButton setValue={setValue} />
            {!weatherEnabledForType && (
              <Alert severity="info" variant="outlined" icon={false} role="status" sx={{ py: 0.5, mb: 1.5 }} data-testid="site-weather-type-hint">
                <Typography variant="caption">
                  {t('pages.sites.weatherTypeHint', {
                    outdoorLabel: t('enums.siteType.outdoor'),
                    greenhouseLabel: t('enums.siteType.greenhouse'),
                    balconyLabel: t('enums.siteType.balcony'),
                  })}
                </Typography>
              </Alert>
            )}
            {watchedType === 'balcony' && (
              <Alert severity="info" variant="outlined" icon={false} role="status" sx={{ py: 0.5, mb: 1.5 }} data-testid="site-balcony-weather-hint">
                <Typography variant="caption">
                  {t('pages.sites.balconyWeatherHint')}
                </Typography>
              </Alert>
            )}
          </ExpertiseFieldWrapper>
          <ExpertiseFieldWrapper minLevel={fc.climate_zone.level}>
            <FormClimateZoneField name="climate_zone" control={control} label={t('pages.sites.climateZone')} helperText={t('pages.sites.climateZoneHelper')} />
          </ExpertiseFieldWrapper>
          <ExpertiseFieldWrapper minLevel={fc.total_area_m2.level}>
            <FormNumberField name="total_area_m2" control={control} label={t('pages.sites.totalArea')} helperText={t('pages.sites.totalAreaHelper')} min={0} />
          </ExpertiseFieldWrapper>
          {weatherEnabledForType && (
            <ExpertiseFieldWrapper minLevel={fc.frost_dates.level}>
              <Typography variant="subtitle1" component="h2" sx={{ mt: 1 }}>
                {t('pages.sites.frostDates.title')}
              </Typography>
              <SiteFrostDatesFields control={control} setValue={setValue} />
            </ExpertiseFieldWrapper>
          )}
          {/* water config (intermediate+) */}
          <ExpertiseFieldWrapper minLevel={fc.water_config.level}>
            <WaterSourceSection value={waterConfig} onChange={setWaterConfig} />
          </ExpertiseFieldWrapper>
          {/* expert */}
          <ExpertiseFieldWrapper minLevel={fc.soil_water_capacity_default.level}>
            <SoilWaterCapacityField control={control} canChange={canChangeSoilWaterSettings} />
          </ExpertiseFieldWrapper>
          <ExpertiseFieldWrapper minLevel={fc.timezone.level}>
            <FormTimezoneField name="timezone" control={control} label={t('pages.sites.timezone')} helperText={t('pages.sites.timezoneHelper')} required />
          </ExpertiseFieldWrapper>
          {level !== 'expert' && (
            <ShowAllFieldsToggle showAll={showAllOverride} onToggle={toggleShowAll} />
          )}
          <FormActions onCancel={handleClose} loading={saving} saveLabel={t('common.create')} />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
