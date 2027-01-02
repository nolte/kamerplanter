import { useEffect, useMemo, useRef, useState, useCallback } from 'react';
import { useParams, useNavigate, Link as RouterLink } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Alert from '@mui/material/Alert';
import IconButton from '@mui/material/IconButton';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/Delete';
import EditIcon from '@mui/icons-material/Edit';
import GridViewOutlinedIcon from '@mui/icons-material/GridViewOutlined';
import MapOutlinedIcon from '@mui/icons-material/MapOutlined';
import SensorsIcon from '@mui/icons-material/Sensors';
import { useForm, useWatch } from 'react-hook-form';
import MobileCard from '@/components/common/MobileCard';
import PageTitle from '@/components/layout/PageTitle';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import EmptyState from '@/components/common/EmptyState';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import { captureHandledError } from '@/observability/errorTracking';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import DataTable, { type Column } from '@/components/common/DataTable';
import { useTableLocalState } from '@/hooks/useTableState';
import Form from '@/components/form/Form';
import FormTextField from '@/components/form/FormTextField';
import FormNumberField from '@/components/form/FormNumberField';
import FormSelectField from '@/components/form/FormSelectField';
import FormClimateZoneField from '@/components/form/FormClimateZoneField';
import FormTimezoneField from '@/components/form/FormTimezoneField';
import FormActions from '@/components/form/FormActions';
import FormRow from '@/components/form/FormRow';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import WaterSourceSection, { TAP_WATER_DEFAULTS, RO_WATER_DEFAULTS } from '@/components/water/WaterSourceSection';
import GpsDetectButton from './GpsDetectButton';
import HardinessZoneDetectButton from './HardinessZoneDetectButton';
import LocationTreeSection from './LocationTreeSection';
import SiteRunsSection from './SiteRunsSection';
import WeatherSourceSection from './WeatherSourceSection';
import SiteWaterBalanceSection from './SiteWaterBalanceSection';
import SiteClimateSection from './SiteClimateSection';
import SensorCreateDialog from './SensorCreateDialog';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useApiError } from '@/hooks/useApiError';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { useSmartHomeEnabled } from '@/hooks/useSmartHomeEnabled';
import { useModuleVisibility } from '@/hooks/useModuleVisibility';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { fetchSite, clearCurrent } from '@/store/slices/sitesSlice';
import { setBreadcrumbs } from '@/store/slices/uiSlice';
import * as api from '@/api/endpoints/sites';
import type { Sensor, SiteHardinessResponse, SiteWaterConfig } from '@/api/types';
import {
  buildSiteResolver,
  gpsToFields,
  gpsToPayload,
  frostDatesToFields,
  frostDatesToPayload,
  isWeatherRelevantSiteType,
  shownClimateZone,
  FROST_DATE_KEYS,
  climateZoneToPayload,
  climateZoneWithoutEffect,
  siteTypeOptions,
  thresholdsToFields,
  soilWaterDefaultToPayload,
  thresholdsToPayload,
  type SiteFormData,
} from './siteForm';
import SiteThresholdsSection from './SiteThresholdsSection';
import SoilWaterCapacityField from './SoilWaterCapacityField';
import SiteFrostDatesFields from './SiteFrostDatesFields';

const DEFAULT_VALUES: SiteFormData = {
  name: '',
  type: 'indoor',
  gps_lat: '',
  gps_lon: '',
  climate_zone: '',
  total_area_m2: 0,
  timezone: 'UTC',
  ...thresholdsToFields(null),
  soil_water_capacity_default_mm_per_dm: null,
  ...frostDatesToFields(null),
};

export default function SiteDetailPage() {
  const { key } = useParams<{ key: string }>();
  const { t } = useTranslation();
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const notification = useNotification();
  const { handleError } = useApiError();
  // Issue #587: sensor UI is gated behind the smart-home toggle.
  const { isSmartHomeEnabled } = useSmartHomeEnabled();
  // Deleting is lead-only backend-side (`require_permission(SITE|SENSOR, DELETE)`),
  // so a grower must not be offered a control that can only answer 403 (#1467).
  // REQ-037 v1.6 (F-29): the soil-water capacity default is lead only; a grower sees it read-only.
  const { canDelete, canChangeSoilWaterSettings } = useTenantPermissions();
  // REQ-042 §4.3: the plan lies in the path space of the core `locations` module, so its entry point
  // is gated here by module key, not by path prefix.
  const { isModuleVisible } = useModuleVisibility();
  const showGardenPlan = isModuleVisible('garden_planner');
  const { currentSite: current, loading, error } = useAppSelector((s) => s.sites);
  const [saving, setSaving] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deletingSensor, setDeletingSensor] = useState(false);
  const [sensors, setSensors] = useState<Sensor[]>([]);
  // A failed read is shown with a retry, never as "no sensors" (#3037).
  const [sensorsError, setSensorsError] = useState(false);
  const [sensorDialogOpen, setSensorDialogOpen] = useState(false);
  const [editSensor, setEditSensor] = useState<Sensor | undefined>(undefined);
  const [deleteSensorKey, setDeleteSensorKey] = useState<string | null>(null);
  const [waterConfig, setWaterConfig] = useState<SiteWaterConfig>({
    has_ro_system: false,
    tap_water_profile: { ...TAP_WATER_DEFAULTS },
    ro_water_profile: { ...RO_WATER_DEFAULTS },
  });
  const sensorTableState = useTableLocalState({ defaultSort: { column: 'name', direction: 'asc' } });

  const resolver = useMemo(() => buildSiteResolver(t), [t]);
  const typeOptions = useMemo(() => siteTypeOptions(t), [t]);
  const { control, handleSubmit, reset, setValue, getValues, getFieldState, formState: { isDirty } } = useForm<SiteFormData>({
    resolver,
    defaultValues: DEFAULT_VALUES,
  });
  // REQ-046 follow-up — the weather/frost section further down this page only
  // ever unlocks for weather-relevant sites (outdoor/greenhouse/balcony, see
  // WEATHER_RELEVANT_SITE_TYPES) with GPS coordinates; the discreet hint below
  // keeps that connection visible while editing.
  const watchedType = useWatch({ control, name: 'type' });
  const weatherEnabledForType = isWeatherRelevantSiteType(watchedType);

  // Latest-wins for the sensor list: a late answer for the previous site must not land (#3014).
  const beginSensorLoad = useAbortableLoad();
  const loadSensors = useCallback(async () => {
    if (!key) return;
    const ticket = beginSensorLoad();
    try {
      const s = await api.getSiteSensors(key);
      if (!ticket.isCurrent()) return;
      setSensors(s);
      setSensorsError(false);
    } catch (err) {
      if (!ticket.isCurrent()) return;
      captureHandledError(err, { source: 'SiteDetailPage.sensors' });
      setSensorsError(true);
    }
  }, [key, beginSensorLoad]);

  // Which unsaved edits the reload after a zone detection keeps; `null` is an ordinary load.
  const keepEditsRef = useRef<'all' | 'all but the zone' | null>(null);
  const siteRequestRef = useRef<{ abort: () => void } | null>(null);
  useEffect(() => {
    keepEditsRef.current = null;
    if (!key) return () => { dispatch(clearCurrent()); };
    // Aborting the superseded fetch keeps its late answer out of `currentSite` (#3014);
    // the slice ignores the abort's own `rejected` action.
    const siteRequest = dispatch(fetchSite(key));
    siteRequestRef.current = siteRequest;
    loadSensors();
    return () => {
      siteRequestRef.current?.abort();
      siteRequestRef.current = null;
      dispatch(clearCurrent());
    };
  }, [key, dispatch, loadSensors]);

  // The error display's retry re-runs the load in place instead of leaving the page (#3037).
  const retryLoad = useCallback(() => {
    if (!key) return;
    siteRequestRef.current?.abort();
    siteRequestRef.current = dispatch(fetchSite(key));
    loadSensors();
  }, [key, dispatch, loadSensors]);

  useEffect(() => {
    if (current) {
      const keepEdits = keepEditsRef.current;
      keepEditsRef.current = null;
      const values: SiteFormData = {
        name: current.name,
        type: current.type,
        ...gpsToFields(current.gps_coordinates),
        climate_zone: shownClimateZone(current),
        total_area_m2: current.total_area_m2,
        timezone: current.timezone ?? 'UTC',
        ...thresholdsToFields(current),
        soil_water_capacity_default_mm_per_dm: current.soil_water_capacity_default_mm_per_dm ?? null,
        ...frostDatesToFields(current),
      };
      if (keepEdits) {
        // Day and month are one date: with one of them edited, the other must not come from the zone.
        const editedDates = FROST_DATE_KEYS.map((name) => `frost_dates.${name}` as const)
          .filter((name) => getFieldState(`${name}.day`).isDirty || getFieldState(`${name}.month`).isDirty)
          // A copy: the reset below writes into the object `getValues` returns.
          .map((name) => ({ name, value: { ...getValues(name) } }));
        reset(values, { keepDirtyValues: true });
        for (const { name, value } of editedDates) setValue(name, value, { shouldDirty: true });
        if (keepEdits === 'all but the zone') setValue('climate_zone', values.climate_zone, { shouldDirty: true });
        // The water configuration lives outside the form, and the detection does not change it.
        return;
      }
      reset(values);
      const wc = current.water_config;
      setWaterConfig({
        has_ro_system: wc?.has_ro_system ?? false,
        tap_water_profile: wc?.tap_water_profile ?? { ...TAP_WATER_DEFAULTS },
        ro_water_profile: wc?.ro_water_profile ?? { ...RO_WATER_DEFAULTS },
      });
    }
  }, [current, reset, setValue, getFieldState, getValues]);

  const refreshZone = useCallback(
    (result: SiteHardinessResponse) => {
      if (!key) return;
      const kept = result.hardiness_zone_source === 'manual';
      // A kept zone changes nothing, unless the server just took it over from the older field.
      if (kept && result.hardiness_zone === current?.hardiness_zone) return;
      keepEditsRef.current = kept ? 'all' : 'all but the zone';
      dispatch(fetchSite(key));
    },
    [key, current, dispatch],
  );

  // Dynamic breadcrumbs
  useEffect(() => {
    if (!current) return;
    dispatch(setBreadcrumbs([
      { label: 'nav.dashboard', path: '/dashboard' },
      { label: 'nav.sites', path: '/standorte/sites' },
      { label: current.name },
    ]));
  }, [current, dispatch]);

  // Clear dynamic breadcrumbs on unmount
  useEffect(() => () => { dispatch(setBreadcrumbs([])); }, [dispatch]);

  const onSubmit = async (data: SiteFormData) => {
    if (!key) return;
    try {
      setSaving(true);
      await api.updateSite(key, {
        name: data.name,
        type: data.type,
        gps_coordinates: gpsToPayload(data),
        // #3517: only a changed zone goes out, so a derived one stays derived.
        ...climateZoneToPayload(data.climate_zone, current),
        total_area_m2: data.total_area_m2,
        timezone: data.timezone,
        water_config: waterConfig,
        // REQ-053 WP 8.24: only a changed part goes out; `null` keeps what is stored.
        ...thresholdsToPayload(data, current),
        // REQ-037 v1.6 (F-29): the lead sends the value (`null` clears it); anyone else leaves the key out.
        ...soilWaterDefaultToPayload(data, canChangeSoilWaterSettings),
        // #3467: only a changed frost date goes out; `null` clears it.
        ...frostDatesToPayload(data, current),
      });
      notification.success(t('common.save'));
      dispatch(fetchSite(key));
    } catch (err) {
      handleError(err);
    } finally {
      setSaving(false);
    }
  };

  const onDelete = async () => {
    if (!key) return;
    setDeleting(true);
    try {
      await api.deleteSite(key);
      notification.success(t('common.delete'));
      navigate('/standorte/sites');
    } catch (err) {
      handleError(err);
    } finally {
      setDeleting(false);
    }
    setDeleteOpen(false);
  };

  const handleDeleteSensor = async () => {
    if (deleteSensorKey && key) {
      setDeletingSensor(true);
      try {
        // Scoped by the site: a sensor has no tenant of its own, so its parent
        // is the anchor the backend verifies (#1339).
        await api.deleteSiteSensor(key, deleteSensorKey);
        notification.success(t('pages.sensors.deleted'));
        loadSensors();
      } catch (err) {
        handleError(err);
      } finally {
        setDeletingSensor(false);
      }
    }
    setDeleteSensorKey(null);
  };

  if (loading) return <LoadingSkeleton variant="form" />;
  if (error) return <ErrorDisplay error={error} onRetry={retryLoad} />;

  const PANEL_GAP = 4;
  const zoneWithoutEffect = climateZoneWithoutEffect(current);

  return (
    <Box data-testid="site-detail-page">
      <UnsavedChangesGuard dirty={isDirty} />
      <PageTitle
        title={current?.name ?? t('entities.site')}
        action={
          showGardenPlan || canDelete ? (
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
              {showGardenPlan && key && (
                <Button
                  component={RouterLink}
                  to={`/standorte/sites/${key}/plan`}
                  variant="outlined"
                  startIcon={<MapOutlinedIcon />}
                  data-testid="garden-plan-open-link"
                  sx={{ minHeight: 44 }}
                  title={t('pages.gardenPlan.openHint')}
                >
                  {t('pages.gardenPlan.open')}
                </Button>
              )}
              {showGardenPlan && key && (
                <Button
                  component={RouterLink}
                  to={`/standorte/sites/${key}/rotation-matrix`}
                  variant="outlined"
                  startIcon={<GridViewOutlinedIcon />}
                  data-testid="rotation-matrix-open-link"
                  sx={{ minHeight: 44 }}
                  title={t('pages.rotationMatrix.openHint')}
                >
                  {t('pages.rotationMatrix.open')}
                </Button>
              )}
              {canDelete && (
                <Button variant="outlined" color="error" startIcon={<DeleteIcon />} onClick={() => setDeleteOpen(true)} data-testid="site-delete-button">
                  {t('common.delete')}
                </Button>
              )}
            </Box>
          ) : undefined
        }
      />

      <Form onSubmit={handleSubmit(onSubmit)} sx={{ maxWidth: 1280, display: 'flex', flexDirection: 'column', gap: PANEL_GAP }}>
        <Typography variant="body2" color="text.secondary">
          {t('pages.sites.editIntro')}
        </Typography>

        <Card variant="outlined">
          <CardContent component="fieldset" sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}>
            <Typography component="legend" variant="h6" sx={{ pt: 1.5, mb: 0.5 }}>
              {t('pages.sites.sectionBasicData')}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.sites.sectionBasicDataDesc')}
            </Typography>
            <FormRow>
              <FormTextField name="name" control={control} label={t('pages.sites.name')} required autoFocus />
              <FormSelectField name="type" control={control} label={t('pages.sites.type')} options={typeOptions} helperText={t('pages.sites.typeHelper')} required />
            </FormRow>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1, mb: 0.5 }}>
              {t('pages.sites.gpsHelper')}
            </Typography>
            <FormRow>
              <FormNumberField name="gps_lat" control={control} label={t('pages.sites.gpsLat')} min={-90} max={90} />
              <FormNumberField name="gps_lon" control={control} label={t('pages.sites.gpsLon')} min={-180} max={180} />
            </FormRow>
            <GpsDetectButton setValue={setValue} />
            {!weatherEnabledForType && (
              <Alert severity="info" variant="outlined" icon={false} role="status" sx={{ py: 0.5, mb: 2 }} data-testid="site-weather-type-hint">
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
              <Alert severity="info" variant="outlined" icon={false} role="status" sx={{ py: 0.5, mb: 2 }} data-testid="site-balcony-weather-hint">
                <Typography variant="caption">
                  {t('pages.sites.balconyWeatherHint')}
                </Typography>
              </Alert>
            )}
            <FormRow>
              <Box>
                <FormClimateZoneField
                  name="climate_zone"
                  control={control}
                  label={t('pages.sites.climateZone')}
                  // One helper text, so that the select is described by the second line as well.
                  helperText={
                    <>
                      {t('pages.sites.climateZoneHelper')}{' '}
                      {zoneWithoutEffect && (
                        <Box component="span" sx={{ display: 'block' }} data-testid="climate-zone-without-effect">
                          {t('pages.sites.climateZoneWithoutEffect', { value: zoneWithoutEffect })}
                        </Box>
                      )}
                    </>
                  }
                />
                {/* Grouped directly under the field it fills in — placing it
                    below the whole FormRow would visually associate it with
                    the unrelated area field instead (UI-NFR-008 field grouping). */}
                {key && (
                  <HardinessZoneDetectButton
                    siteKey={key}
                    gpsPresent={current?.gps_coordinates != null}
                    onResolved={refreshZone}
                  />
                )}
              </Box>
              <FormNumberField name="total_area_m2" control={control} label={t('pages.sites.totalArea')} helperText={t('pages.sites.totalAreaHelper')} min={0} />
            </FormRow>
            <FormTimezoneField name="timezone" control={control} label={t('pages.sites.timezone')} helperText={t('pages.sites.timezoneHelper')} required />
          </CardContent>
        </Card>

        {weatherEnabledForType && (
          <Card variant="outlined" data-testid="site-frost-dates-section">
            <CardContent component="fieldset" sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}>
              <Typography component="legend" variant="h6" sx={{ pt: 1.5, mb: 0.5 }}>
                {t('pages.sites.frostDates.title')}
              </Typography>
              <SiteFrostDatesFields control={control} setValue={setValue} site={current} />
            </CardContent>
          </Card>
        )}

        {showGardenPlan && (
          <SiteThresholdsSection
            control={control}
            onResetDefaults={() => {
              const defaults = thresholdsToFields(null);
              setValue('sun_class_thresholds', defaults.sun_class_thresholds, { shouldDirty: true, shouldValidate: true });
              setValue('reach_thresholds', defaults.reach_thresholds, { shouldDirty: true, shouldValidate: true });
              setValue('window_thresholds', defaults.window_thresholds, { shouldDirty: true, shouldValidate: true });
            }}
          />
        )}

        <Card variant="outlined" data-testid="site-soil-water-section">
          <CardContent component="fieldset" sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}>
            <Typography component="legend" variant="h6" sx={{ pt: 1.5, mb: 0.5 }}>
              {t('pages.sites.soilWater.title')}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.sites.soilWater.intro')}
            </Typography>
            <SoilWaterCapacityField control={control} canChange={canChangeSoilWaterSettings} />
          </CardContent>
        </Card>

        <Card variant="outlined">
          <CardContent>
            <WaterSourceSection
              value={waterConfig}
              onChange={setWaterConfig}
              warnings={current?.water_config_warnings}
            />
          </CardContent>
        </Card>

        <Typography variant="caption" color="text.secondary">* {t('common.required')}</Typography>
        <FormActions onCancel={() => navigate(-1)} loading={saving} />
      </Form>

      {/* Sensors — issue #587: only when smart home is enabled */}
      {isSmartHomeEnabled && (
      <Box sx={{ mt: 4 }} data-testid="site-sensors-section">
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
          <Typography variant="h6" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <SensorsIcon />
            {t('pages.sensors.title')}
          </Typography>
          <Button startIcon={<AddIcon />} onClick={() => { setEditSensor(undefined); setSensorDialogOpen(true); }} data-testid="add-sensor-button">
            {t('pages.sensors.add')}
          </Button>
        </Box>
        {sensorsError ? (
          <OptionsLoadError
            messageKey="errors.loadFailed"
            onRetry={() => void loadSensors()}
            data-testid="site-sensors-load-error"
          />
        ) : sensors.length === 0 ? (
          <EmptyState
            message={t('pages.sensors.noSensors')}
            actionLabel={t('pages.sensors.add')}
            onAction={() => { setEditSensor(undefined); setSensorDialogOpen(true); }}
          />
        ) : (
          <DataTable<Sensor>
            columns={[
              { id: 'name', label: t('pages.sensors.name'), render: (r) => r.name },
              { id: 'metricType', label: t('pages.sensors.metricType'), render: (r) => r.metric_type },
              { id: 'haEntityId', label: t('pages.sensors.haEntityId'), render: (r) => r.ha_entity_id || '—' },
              { id: 'active', label: t('pages.sensors.active'), render: (r) => (
                <Chip label={r.is_active ? t('common.yes') : t('common.no')} size="small" color={r.is_active ? 'success' : 'default'} />
              )},
              { id: 'actions', label: '', render: (r) => (
                <Box sx={{ display: 'flex', gap: 0.5 }}>
                  <IconButton size="small" onClick={(e) => { e.stopPropagation(); setEditSensor(r); setSensorDialogOpen(true); }}>
                    <EditIcon fontSize="small" />
                  </IconButton>
                  {canDelete && (
                    <IconButton size="small" onClick={(e) => { e.stopPropagation(); setDeleteSensorKey(r.key); }} data-testid="site-sensor-delete-button">
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  )}
                </Box>
              )},
            ] satisfies Column<Sensor>[]}
            rows={sensors}
            getRowKey={(r) => r.key}
            tableState={sensorTableState}
            ariaLabel={t('pages.sensors.title')}
            mobileCardRenderer={(r) => (
              <MobileCard
                title={r.name}
                titleId="name"
                subtitle={r.ha_entity_id || undefined}
                subtitleId="haEntityId"
                chips={[
                  {
                    id: 'active',
                    content: (
                      <Chip
                        label={r.is_active ? t('common.yes') : t('common.no')}
                        size="small"
                        color={r.is_active ? 'success' : 'default'}
                      />
                    ),
                  },
                ]}
                fields={[
                  { id: 'metricType', label: t('pages.sensors.metricType'), value: r.metric_type },
                ]}
              />
            )}
          />
        )}
      </Box>
      )}

      {isSmartHomeEnabled && key && (
        <SensorCreateDialog
          open={sensorDialogOpen}
          onClose={() => { setSensorDialogOpen(false); setEditSensor(undefined); }}
          context={{ parentType: 'site', parentKey: key }}
          sensor={editSensor}
          onSaved={() => { setSensorDialogOpen(false); setEditSensor(undefined); loadSensors(); }}
        />
      )}

      <ConfirmDialog
        open={!!deleteSensorKey}
        title={t('common.delete')}
        message={t('common.deleteConfirm', { name: sensors.find((s) => s.key === deleteSensorKey)?.name })}
        onConfirm={handleDeleteSensor}
        onCancel={() => setDeleteSensorKey(null)}
        destructive
        loading={deletingSensor}
      />

      {key && <LocationTreeSection siteKey={key} />}
      {key && <SiteRunsSection siteKey={key} />}
      {/* REQ-037 §4 — the water balance per run; its empty state names the missing GPS coordinates. */}
      {key && current && isWeatherRelevantSiteType(current.type) && <SiteWaterBalanceSection key={key} siteKey={key} />}
      {key && current && isWeatherRelevantSiteType(current.type) && (
        current.gps_coordinates != null ? (
          <>
            <WeatherSourceSection siteKey={key} />
            {/* REQ-041 — long-term climate normals (NASA POWER) for the site. */}
            <SiteClimateSection siteKey={key} />
          </>
        ) : (
          <Alert severity="info" role="status" sx={{ mt: 4 }} data-testid="weather-source-gps-hint">
            {t('pages.weatherSource.gpsRequiredHint')}
          </Alert>
        )
      )}

      <ConfirmDialog
        open={deleteOpen}
        title={t('common.delete')}
        message={t('common.deleteConfirm', { name: current?.name })}
        onConfirm={onDelete}
        onCancel={() => setDeleteOpen(false)}
        destructive
        loading={deleting}
      />
    </Box>
  );
}
