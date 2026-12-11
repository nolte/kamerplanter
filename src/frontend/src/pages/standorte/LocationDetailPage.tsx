import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { Link as RouterLink, useParams, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Alert from '@mui/material/Alert';
import IconButton from '@mui/material/IconButton';
import Typography from '@mui/material/Typography';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/Delete';
import EditIcon from '@mui/icons-material/Edit';
import SensorsIcon from '@mui/icons-material/Sensors';
import GrassIcon from '@mui/icons-material/Grass';
import { useForm, useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import MobileCard from '@/components/common/MobileCard';
import PageTitle from '@/components/layout/PageTitle';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import DataTable, { type Column } from '@/components/common/DataTable';
import EmptyState from '@/components/common/EmptyState';
import { useTableLocalState } from '@/hooks/useTableState';
import Form from '@/components/form/Form';
import FormTextField from '@/components/form/FormTextField';
import FormSelectField from '@/components/form/FormSelectField';
import FormNumberField from '@/components/form/FormNumberField';
import FormTimeField from '@/components/form/FormTimeField';
import FormSwitchField from '@/components/form/FormSwitchField';
import FormActions from '@/components/form/FormActions';
import FormRow from '@/components/form/FormRow';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import WaterDropIcon from '@mui/icons-material/WaterDrop';
import LocationCreateDialog from './LocationCreateDialog';
import RainExposureField, { RAIN_EXPOSURE_VALUES, rainExposureFromApi, rainExposureToPayload } from './RainExposureField';
import SlotCreateDialog from './SlotCreateDialog';
import SensorCreateDialog from './SensorCreateDialog';
import WateringEventCreateDialog from './WateringEventCreateDialog';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useApiError } from '@/hooks/useApiError';
import { useAbortableLoad } from '@/hooks/useAbortableLoad';
import { useSmartHomeEnabled } from '@/hooks/useSmartHomeEnabled';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import { useAppDispatch, useAppStore } from '@/store/hooks';
import { setBreadcrumbs } from '@/store/slices/uiSlice';
import * as api from '@/api/endpoints/sites';
import * as tankApi from '@/api/endpoints/tanks';
import * as wateringApi from '@/api/endpoints/watering-events';
import * as runApi from '@/api/endpoints/plantingRuns';
import { listAllPlantInstancesAtLocation } from '@/api/endpoints/plantInstances';
import HaPublishToggle from '@/components/ha/HaPublishToggle';
import type { ChipProps } from '@mui/material/Chip';
import type { Location, PlantInstance, PlantingRun, PlantingRunStatus, Sensor, SiteType, Slot, Tank, WateringEvent, WateringStats } from '@/api/types';
import { getPlantDisplayName } from '@/utils/plantDisplay';
import { getBedSummary } from '@/features/gardenPlanner/bed/bedApi';
import TentRulesSection from '@/features/gardenPlanner/bed/TentRulesSection';
import type { BedSummary } from '@/features/gardenPlanner/bed/types';
import OfflineCacheMiss from '@/features/gardenPlanner/offline/OfflineCacheMiss';
import {
  bedSummaryEntry,
  isOfflineCacheMiss,
  readThrough,
  scopeFromState,
  sessionFromState,
} from '@/features/gardenPlanner/offline/planCache';
import { useReloadOnReconnect } from '@/features/gardenPlanner/offline/useReloadOnReconnect';
import { errorKey } from '@/api/errors';
import { captureHandledError } from '@/observability/errorTracking';
import { formatDate, formatDateTime } from '@/utils/formatting';

// The bed view (REQ-053 WP 3.5) and its renderer only load for a bed.
const BedView = lazy(() => import('@/features/gardenPlanner/bed/BedView'));
// The soil hazards of an area that is no bed (#2888 O3: juglone at a garden, zone or greenhouse soil); a bed shows them
// in its soil tab. Loaded only where the section appears.
const SoilHazardsSection = lazy(() => import('@/features/gardenPlanner/bed/SoilHazardsSection'));

const runStatusColor: Record<PlantingRunStatus, ChipProps['color']> = {
  planned: 'default',
  active: 'primary',
  harvesting: 'warning',
  completed: 'success',
  cancelled: 'error',
};

const timeRegex = /^\d{2}:\d{2}$/;

const schema = z.object({
  name: z.string().min(1),
  site_key: z.string(),
  area_m2: z.number().min(0),
  light_type: z.enum(['natural', 'led', 'hps', 'cmh', 'mixed']),
  irrigation_system: z.enum(['manual', 'drip', 'hydro', 'mist', 'nft', 'ebb_flow']),
  lights_on: z.string().regex(timeRegex).nullable().optional(),
  lights_off: z.string().regex(timeRegex).nullable().optional(),
  use_dynamic_sunrise: z.boolean(),
  frost_exposure: z.enum(['inherit', 'exposed', 'protected']),
  // REQ-037 v1.6 (F-29): the rain exposure override, lead only.
  rain_exposure: z.enum(RAIN_EXPOSURE_VALUES),
});

type FormData = z.infer<typeof schema>;

const FROST_EXPOSURE_OPTIONS = ['inherit', 'exposed', 'protected'] as const;

// Maps the tri-state UI value to the nullable `frost_exposed` API field:
// inherit → null (inherit from site), exposed → true, protected → false.
function frostExposureToApi(value: FormData['frost_exposure']): boolean | null {
  if (value === 'exposed') return true;
  if (value === 'protected') return false;
  return null;
}

// Maps the persisted `frost_exposed` API value back to the tri-state UI value
// so the current setting is pre-selected when editing.
function frostExposureFromApi(value: boolean | null | undefined): FormData['frost_exposure'] {
  if (value === true) return 'exposed';
  if (value === false) return 'protected';
  return 'inherit';
}

export default function LocationDetailPage() {
  const { key } = useParams<{ key: string }>();
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const dispatch = useAppDispatch();
  const notification = useNotification();
  // Deleting is lead-only backend-side (REQ-049 §2.3), so a grower must not be
  // offered a control that can only answer 403 (#1467).
  // The rain exposure override is lead only (REQ-037 v1.6 Autorisierung, F-29); a grower sees it read-only.
  const { canDelete, canEdit, canChangeSoilWaterSettings } = useTenantPermissions();
  const online = useOnlineStatus();
  const { handleError } = useApiError();
  // Issue #587: sensor UI is gated behind the smart-home toggle.
  const { isSmartHomeEnabled } = useSmartHomeEnabled();
  const [location, setLocation] = useState<Location | null>(null);
  const [slots, setSlots] = useState<Slot[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deletingSensor, setDeletingSensor] = useState(false);
  const [slotCreateOpen, setSlotCreateOpen] = useState(false);
  const [wateringEvents, setWateringEvents] = useState<WateringEvent[]>([]);
  const [wateringStats, setWateringStats] = useState<WateringStats | null>(null);
  const [wateringCreateOpen, setWateringCreateOpen] = useState(false);
  const [assignedTank, setAssignedTank] = useState<Tank | null>(null);
  const [childLocations, setChildLocations] = useState<Location[]>([]);
  const [sublocationCreateOpen, setSublocationCreateOpen] = useState(false);
  const [ancestorChain, setAncestorChain] = useState<{ key: string; name: string }[]>([]);
  const [siteName, setSiteName] = useState<string>('');
  // The site type names the default of the rain exposure (F-29); unknown while the site read failed.
  const [siteType, setSiteType] = useState<SiteType | null>(null);
  // REQ-053 GP-API-012: the head data of a bed. It is kept with its key, so the summary of the
  // location we came from is never shown (or written to) under the one we navigated to.
  const [loadedSummary, setLoadedSummary] = useState<BedSummary | null>(null);
  const bedSummary = loadedSummary !== null && loadedSummary.key === key ? loadedSummary : null;
  // REQ-053 WP 9.2: offline the summary comes from the plan cache; `cachedAt` is the online read it was stored by.
  // The scope is read from the store when the read needs it, not from the render that started the load (#3082): the
  // page load runs once per key, possibly before the profile and the tenant are known.
  const store = useAppStore();
  const [summaryRead, setSummaryRead] = useState<{ key: string; cachedAt: number | null; offlineMiss: boolean } | null>(
    null,
  );
  const summaryCachedAt = summaryRead !== null && summaryRead.key === key ? summaryRead.cachedAt : null;
  const summaryOfflineMiss = summaryRead !== null && summaryRead.key === key && summaryRead.offlineMiss;
  const [sensors, setSensors] = useState<Sensor[]>([]);
  // #3013 (A-02): sections whose secondary load failed render an error with retry, not their empty text.
  const [failedSections, setFailedSections] = useState<ReadonlySet<LocationSection>>(() => new Set());
  const [sensorDialogOpen, setSensorDialogOpen] = useState(false);
  const [editSensor, setEditSensor] = useState<Sensor | undefined>(undefined);
  const [deleteSensorKey, setDeleteSensorKey] = useState<string | null>(null);
  const [assignedRuns, setAssignedRuns] = useState<PlantingRun[]>([]);
  const [runPlantCounts, setRunPlantCounts] = useState<Map<string, number>>(new Map());
  const [standaloneInstances, setStandaloneInstances] = useState<PlantInstance[]>([]);
  const slotTableState = useTableLocalState({ defaultSort: { column: 'slotId', direction: 'asc' } });
  const runTableState = useTableLocalState({ defaultSort: { column: 'name', direction: 'asc' } });
  const instanceTableState = useTableLocalState({ defaultSort: { column: 'instance_id', direction: 'asc' } });
  const childTableState = useTableLocalState({ defaultSort: { column: 'name', direction: 'asc' } });
  const wateringTableState = useTableLocalState({ defaultSort: { column: 'wateredAt', direction: 'desc' } });
  const sensorTableState = useTableLocalState({ defaultSort: { column: 'name', direction: 'asc' } });

  const { control, handleSubmit, reset, formState: { isDirty } } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: '',
      site_key: '',
      area_m2: 0,
      light_type: 'natural',
      irrigation_system: 'manual',
      lights_on: null,
      lights_off: null,
      use_dynamic_sunrise: false,
      frost_exposure: 'inherit',
      rain_exposure: 'inherit',
    },
  });

  const lightType = useWatch({ control, name: 'light_type' });
  const isArtificial = lightType === 'led' || lightType === 'hps' || lightType === 'cmh';
  const isNaturalOrMixed = lightType === 'natural' || lightType === 'mixed';

  // The summary makes a location a bed (`is_bed`); a failed request leaves the plain location page.
  // `isCurrent` lets a superseded page load drop its summary answer (#3014).
  const readBedSummary = useCallback(async (isCurrent: () => boolean) => {
    if (!key) return;
    try {
      const read = await readThrough(
        {
          scope: () => scopeFromState(store.getState()),
          entry: (scope) => bedSummaryEntry(scope, key),
          session: () => sessionFromState(store.getState()),
        },
        () => getBedSummary(key),
      );
      if (!isCurrent()) return;
      setLoadedSummary(read.data);
      setSummaryRead({ key, cachedAt: read.cachedAt, offlineMiss: false });
    } catch (err) {
      if (!isCurrent()) return;
      setLoadedSummary(null);
      setSummaryRead({ key, cachedAt: null, offlineMiss: isOfflineCacheMiss(err) });
    }
  }, [key, store]);
  const loadBedSummary = useCallback(() => readBedSummary(() => true), [readBedSummary]);

  // A child-location link reuses this page instance: a late answer for the previous key must not land (#3014).
  const beginLoad = useAbortableLoad();

  const load = async () => {
    if (!key) return;
    const ticket = beginLoad();
    const stale = () => !ticket.isCurrent();
    setLoading(true);
    setError(null);
    setFailedSections(new Set());
    const failed = new Set<LocationSection>();
    const sectionFailed = (section: LocationSection, err: unknown) => {
      captureHandledError(err, { source: `LocationDetailPage.${section}` });
      failed.add(section);
    };
    // The summary decides whether this is a bed; it is asked for alongside the location, not after it.
    const summaryLoaded = readBedSummary(ticket.isCurrent);
    try {
      const loc = await api.getLocation(key);
      if (stale()) return;
      setLocation(loc);
      await summaryLoaded;
      if (stale()) return;
      // Build ancestor breadcrumb chain
      const ancestors: { key: string; name: string }[] = [];
      let current = loc;
      while (current.parent_location_key) {
        try {
          const parent = await api.getLocation(current.parent_location_key);
          ancestors.unshift({ key: parent.key, name: parent.name });
          current = parent;
        } catch (err) {
          // Breadcrumb only: the chain stops at the ancestor that failed to load.
          captureHandledError(err, { source: 'LocationDetailPage.ancestors' });
          break;
        }
      }
      if (stale()) return;
      setAncestorChain(ancestors);
      // Fetch site name for breadcrumb
      let fetchedSiteName = '';
      let fetchedSiteType: SiteType | null = null;
      try {
        const site = await api.getSite(loc.site_key);
        fetchedSiteName = site.name;
        fetchedSiteType = site.type;
      } catch (err) {
        // Breadcrumb and the named rain default only: the site name stays blank, the default unnamed.
        captureHandledError(err, { source: 'LocationDetailPage.siteName' });
        fetchedSiteName = '';
      }
      if (stale()) return;
      setSiteName(fetchedSiteName);
      setSiteType(fetchedSiteType);
      reset({
        name: loc.name,
        site_key: loc.site_key,
        area_m2: loc.area_m2,
        light_type: loc.light_type,
        irrigation_system: loc.irrigation_system,
        lights_on: loc.lights_on,
        lights_off: loc.lights_off,
        use_dynamic_sunrise: loc.use_dynamic_sunrise,
        frost_exposure: frostExposureFromApi(loc.frost_exposed),
        rain_exposure: rainExposureFromApi(loc.rain_exposed),
      });
      const [s, children] = await Promise.all([
        api.listSlots(key),
        api.listLocationChildren(key),
      ]);
      if (stale()) return;
      setSlots(s);
      setChildLocations(children);
      // Load assigned tank:
      // Primary: Location.tank_key (denormalized).
      // Fallback: find tank whose location_key matches this location.
      if (loc.tank_key) {
        try {
          const t = await tankApi.getTank(loc.tank_key);
          if (stale()) return;
          setAssignedTank(t);
        } catch (err) {
          if (stale()) return;
          sectionFailed('tank', err);
          setAssignedTank(null);
        }
      } else {
        try {
          // Filtered by the server (#3015): the tenant's whole tank list used to be read and searched here.
          const [match] = await tankApi.listAllTanksAtLocation(key);
          if (stale()) return;
          setAssignedTank(match ?? null);
        } catch (err) {
          if (stale()) return;
          sectionFailed('tank', err);
          setAssignedTank(null);
        }
      }
      // Load watering events and stats
      try {
        const [we, ws] = await Promise.all([
          wateringApi.getLocationWateringEvents(key),
          wateringApi.getLocationWateringStats(key),
        ]);
        if (stale()) return;
        setWateringEvents(we);
        setWateringStats(ws);
      } catch (err) {
        sectionFailed('watering', err);
      }
      // Load sensors
      try {
        const locationSensors = await api.getLocationSensors(key);
        if (stale()) return;
        setSensors(locationSensors);
      } catch (err) {
        sectionFailed('sensors', err);
      }
      // Load assigned planting runs + plant instances for this location
      try {
        const runs = await runApi.listAllPlantingRuns(undefined, undefined, key);
        if (stale()) return;
        setAssignedRuns(runs);
        // Load plant counts per run. Bounded by the runs of this one location; a run's plants may stand
        // elsewhere, so the count cannot be taken from the plants listed below.
        const counts = new Map<string, number>();
        const runKeys = new Set(runs.map((r) => r.key));
        await Promise.all(
          runs.map(async (r) => {
            try {
              const plants = await runApi.listRunPlants(r.key);
              counts.set(r.key, plants.length);
            } catch (err) {
              // Display enrichment only: the run's own planned quantity stands in for the count.
              captureHandledError(err, { source: 'LocationDetailPage.runPlantCount' });
              counts.set(r.key, r.actual_quantity);
            }
          }),
        );
        if (stale()) return;
        setRunPlantCounts(counts);
        // The plants at this location, filtered by the server (#3015) — the tenant's whole plant list used to be
        // read and filtered here. A plant is standalone unless one of its runs is a run of this location.
        try {
          const locationInstances = await listAllPlantInstancesAtLocation(key);
          if (stale()) return;
          setStandaloneInstances(
            locationInstances.filter((i) => !(i.planting_runs ?? []).some((run) => runKeys.has(run.key))),
          );
        } catch (err) {
          if (stale()) return;
          sectionFailed('plants', err);
          setStandaloneInstances([]);
        }
      } catch (err) {
        if (stale()) return;
        sectionFailed('plants', err);
        setAssignedRuns([]);
      }
      if (stale()) return;
      setFailedSections(failed);
    } catch (err) {
      // Offline the cached summary may still carry the bed view (WP 9.2): it decides before the error shows.
      await summaryLoaded;
      if (stale()) return;
      setError(errorKey(err, 'errors.loadFailed'));
    } finally {
      if (!stale()) setLoading(false);
    }
  };

  // A cached bed summary or an offline miss is read again once the connection is back (#2789 review C4).
  useReloadOnReconnect(summaryCachedAt !== null || summaryOfflineMiss, () => void load());

  // eslint-disable-next-line react-hooks/exhaustive-deps, react-hooks/set-state-in-effect
  useEffect(() => { load(); }, [key]);

  // Push dynamic breadcrumbs to global store
  useEffect(() => {
    if (!location) return;
    const crumbs: { label: string; path?: string }[] = [
      { label: 'nav.dashboard', path: '/dashboard' },
      { label: 'nav.sites', path: '/standorte/sites' },
    ];
    if (siteName) {
      crumbs.push({ label: siteName, path: `/standorte/sites/${location.site_key}` });
    }
    for (const a of ancestorChain) {
      crumbs.push({ label: a.name, path: `/standorte/locations/${a.key}` });
    }
    crumbs.push({ label: location.name });
    dispatch(setBreadcrumbs(crumbs));
  }, [location, siteName, ancestorChain, dispatch]);

  // Clear dynamic breadcrumbs on unmount
  useEffect(() => () => { dispatch(setBreadcrumbs([])); }, [dispatch]);

  const onSubmit = async (data: FormData) => {
    if (!key) return;
    try {
      setSaving(true);
      const { frost_exposure, rain_exposure, ...rest } = data;
      await api.updateLocation(key, {
        ...rest,
        lights_on: data.lights_on || undefined,
        lights_off: data.lights_off || undefined,
        frost_exposed: frostExposureToApi(frost_exposure),
        // F-29: the lead sends the override; anyone else leaves the key out, which keeps the stored value.
        ...rainExposureToPayload(rain_exposure, canChangeSoilWaterSettings),
      });
      notification.success(t('common.save'));
      load();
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
      await api.deleteLocation(key);
      notification.success(t('common.delete'));
      navigate(-1);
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
        // Scoped by the location: a sensor has no tenant of its own, so its
        // parent is the anchor the backend verifies (#1339).
        await api.deleteLocationSensor(key, deleteSensorKey);
        notification.success(t('pages.sensors.deleted'));
        load();
      } catch (err) {
        handleError(err);
      } finally {
        setDeletingSensor(false);
      }
    }
    setDeleteSensorKey(null);
  };

  const slotColumns: Column<Slot>[] = [
    { id: 'slotId', label: t('pages.slots.slotId'), render: (r) => r.slot_id },
    { id: 'capacity', label: t('pages.slots.capacity'), render: (r) => r.capacity_plants, align: 'right' as const },
    { id: 'occupied', label: t('pages.slots.occupied'), render: (r) => (
      <Chip label={r.currently_occupied ? t('common.yes') : t('common.no')} size="small" color={r.currently_occupied ? 'warning' : 'default'} />
    )},
  ];

  if (loading) return <LoadingSkeleton variant="form" />;
  if (error) {
    // REQ-053 WP 9.2: without a connection the bed view reads its summary from the plan cache. Only the
    // location's own master data (the "Details" tab) needs the server.
    if (bedSummary?.is_bed && summaryCachedAt !== null) {
      return (
        <Box data-testid="location-detail-page">
          <PageTitle title={bedSummary.name} />
          <Suspense fallback={<LoadingSkeleton variant="card" />}>
            <BedView
              summary={bedSummary}
              cachedAt={summaryCachedAt}
              details={<OfflineCacheMiss subject="bedDetails" testId="bed-details-offline" />}
              onReload={loadBedSummary}
            />
          </Suspense>
        </Box>
      );
    }
    if (summaryOfflineMiss) {
      return <OfflineCacheMiss subject="bed" testId="location-offline-miss" onRetry={() => void load()} />;
    }
    return <ErrorDisplay error={error} onRetry={() => void load()} />;
  }

  const PANEL_GAP = 4;

  const pageBody = (
    <>
      <Form onSubmit={handleSubmit(onSubmit)} sx={{ maxWidth: 1280, display: 'flex', flexDirection: 'column', gap: PANEL_GAP }}>
        <Typography variant="body2" color="text.secondary">
          {t('pages.locations.editIntro')}
        </Typography>

        <Card variant="outlined">
          <CardContent component="fieldset" sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}>
            <Typography component="legend" variant="h6" sx={{ pt: 1.5, mb: 0.5 }}>
              {t('pages.locations.sectionBasicData')}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.locations.sectionBasicDataDesc')}
            </Typography>
            <FormRow>
              <FormTextField name="name" control={control} label={t('pages.locations.name')} required autoFocus />
              <FormNumberField name="area_m2" control={control} label={t('pages.locations.area')} helperText={t('pages.locations.areaHelper')} min={0} />
            </FormRow>
            <FormSelectField
              name="frost_exposure"
              control={control}
              label={t('pages.locations.frostExposure')}
              helperText={t('pages.locations.frostExposureHelper')}
              options={FROST_EXPOSURE_OPTIONS.map((v) => ({
                value: v,
                label: t(`enums.frostExposure.${v}`),
              }))}
            />
            <RainExposureField
              name="rain_exposure"
              control={control}
              canChange={canChangeSoilWaterSettings}
              siteType={siteType}
            />
          </CardContent>
        </Card>

        <Card variant="outlined">
          <CardContent component="fieldset" sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}>
            <Typography component="legend" variant="h6" sx={{ pt: 1.5, mb: 0.5 }}>
              {t('pages.locations.sectionLightingIrrigation')}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              {t('pages.locations.sectionLightingIrrigationDesc')}
            </Typography>
            <FormRow>
              <FormSelectField
                name="light_type"
                control={control}
                label={t('pages.locations.lightType')}
                options={['natural', 'led', 'hps', 'cmh', 'mixed'].map((v) => ({
                  value: v, label: t(`enums.lightType.${v}`),
                }))}
              />
              <FormSelectField
                name="irrigation_system"
                control={control}
                label={t('pages.locations.irrigationSystem')}
                options={['manual', 'drip', 'hydro', 'mist', 'nft', 'ebb_flow'].map((v) => ({
                  value: v, label: t(`enums.irrigationSystem.${v}`),
                }))}
              />
            </FormRow>

            {(isArtificial || isNaturalOrMixed) && (
              <Box sx={{ display: 'flex', gap: 2 }}>
                <FormTimeField
                  name="lights_on"
                  control={control}
                  label={t('pages.locations.lightsOn')}
                  helperText={t('pages.locations.lightsOnHelper')}
                />
                <FormTimeField
                  name="lights_off"
                  control={control}
                  label={t('pages.locations.lightsOff')}
                  helperText={t('pages.locations.lightsOffHelper')}
                />
              </Box>
            )}

            {isNaturalOrMixed && (
              <FormSwitchField
                name="use_dynamic_sunrise"
                control={control}
                label={t('pages.locations.useDynamicSunrise')}
              />
            )}
          </CardContent>
        </Card>

        <Typography variant="caption" color="text.secondary">* {t('common.required')}</Typography>
        <FormActions onCancel={() => navigate(-1)} loading={saving} />
      </Form>

      {/* REQ-053 W-016: the location's own neighbourhood factor, its lighting and the light-schedule hints */}
      {key && bedSummary && (
        <TentRulesSection
          locationKey={key}
          supportsLayout={bedSummary.supports_layout === true}
          adjacencyFactor={bedSummary.adjacency_factor}
          lighting={bedSummary.lighting}
          hints={bedSummary.tent_hints}
          canEdit={canEdit && online && summaryCachedAt === null}
          onSaved={() => void loadBedSummary()}
        />
      )}

      {/* #2888 O3 (REQ-053 §11.3a Nr. 5 v1.60): an area that is no bed takes juglone, and its entry counts for the beds
          in it. Shown where the server says the location takes it, or where one is recorded already. */}
      {key && bedSummary && !bedSummary.is_bed &&
        (bedSummary.soil_hazard_scope === 'juglone_only' || (bedSummary.soil_hazards?.length ?? 0) > 0) && (
          <Box sx={{ maxWidth: 1280 }} data-testid="location-soil-hazards">
            <Suspense fallback={<LoadingSkeleton variant="card" />}>
              <SoilHazardsSection
                bedKey={key}
                bedName={bedSummary.name}
                scope={bedSummary.soil_hazard_scope}
                hazards={bedSummary.soil_hazards ?? []}
                canEdit={canEdit && online && summaryCachedAt === null}
                canDelete={canDelete}
                onChanged={loadBedSummary}
              />
            </Suspense>
          </Box>
        )}

      {/* Assigned Tank */}
      <Box sx={{ mt: 3, maxWidth: 600 }}>
        <Card variant="outlined">
          <CardContent sx={{ py: 1.5, '&:last-child': { pb: 1.5 } }}>
            <Typography variant="subtitle2" color="text.secondary" gutterBottom>
              {t('pages.locations.assignedTank')}
            </Typography>
            {failedSections.has('tank') ? (
              <SectionLoadError onRetry={() => void load()} testId="location-tank-load-error" />
            ) : assignedTank ? (
              <Chip
                label={`${assignedTank.name} (${assignedTank.volume_liters} L)`}
                size="small"
                color="primary"
                variant="outlined"
                component={RouterLink}
                to={`/standorte/tanks/${assignedTank.key}`}
                clickable
              />
            ) : (
              <Typography variant="body2" color="text.secondary">
                {t('pages.locations.noTank')}
              </Typography>
            )}
          </CardContent>
        </Card>

        {key && (
          <Card variant="outlined" sx={{ mt: 2 }}>
            <CardContent sx={{ py: 1.5, '&:last-child': { pb: 1.5 } }}>
              <HaPublishToggle entityType="location" entityKey={key} />
            </CardContent>
          </Card>
        )}
      </Box>

      {/* Plants & Runs at this location */}
      <Box sx={{ mt: 4 }}>
        <Typography variant="h6" sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
          <GrassIcon />
          {t('pages.locations.plantsAndRuns')}
        </Typography>
        {failedSections.has('plants') ? (
          <SectionLoadError onRetry={() => void load()} testId="location-plants-load-error" />
        ) : assignedRuns.length === 0 && standaloneInstances.length === 0 ? (
          <EmptyState message={t('pages.locations.noPlantsOrRuns')} />
        ) : (
          <>
            {assignedRuns.length > 0 && (
              <DataTable<PlantingRun>
                columns={[
                  { id: 'name', label: t('pages.plantingRuns.name'), render: (r) => r.name },
                  { id: 'status', label: t('pages.plantingRuns.status'), render: (r) => (
                    <Chip label={t(`enums.plantingRunStatus.${r.status}`)} size="small" color={runStatusColor[r.status] ?? 'default'} />
                  )},
                  { id: 'runType', label: t('pages.plantingRuns.runType'), render: (r) => t(`enums.plantingRunType.${r.run_type}`) },
                  { id: 'plants', label: t('pages.locations.plantCount'), render: (r) => (
                    <Chip
                      label={`${runPlantCounts.get(r.key) ?? r.actual_quantity} ${t('entities.plantInstances')}`}
                      size="small"
                      variant="outlined"
                    />
                  ), searchValue: (r) => String(runPlantCounts.get(r.key) ?? r.actual_quantity) },
                ]}
                rows={assignedRuns}
                getRowKey={(r) => r.key}
                getRowHref={(r) => `/durchlaeufe/planting-runs/${r.key}`}
                tableState={runTableState}
                ariaLabel={t('pages.locations.assignedRuns')}
                mobileCardRenderer={(r) => (
                  <MobileCard
                    title={r.name}
                    titleId="name"
                    chips={[
                      {
                        id: 'status',
                        content: (
                          <Chip label={t(`enums.plantingRunStatus.${r.status}`)} size="small" color={runStatusColor[r.status] ?? 'default'} />
                        ),
                      },
                    ]}
                    fields={[
                      { id: 'runType', label: t('pages.plantingRuns.runType'), value: t(`enums.plantingRunType.${r.run_type}`) },
                      { id: 'plants', label: t('pages.locations.plantCount'), value: `${runPlantCounts.get(r.key) ?? r.actual_quantity} ${t('entities.plantInstances')}` },
                    ]}
                  />
                )}
              />
            )}
            {standaloneInstances.length > 0 && (
              <Box sx={{ mt: assignedRuns.length > 0 ? 3 : 0 }}>
                <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>
                  {t('pages.locations.standalonePlants')}
                </Typography>
                <DataTable<PlantInstance>
                  columns={[
                    { id: 'instance_id', label: t('pages.plantInstances.instanceId'), render: (r) => r.instance_id },
                    { id: 'plant_name', label: t('pages.plantInstances.plantName'), render: (r) => {
                      const name = getPlantDisplayName(r, i18n.language);
                      return name === r.instance_id ? '—' : name;
                    }, searchValue: (r) => getPlantDisplayName(r, i18n.language) },
                    { id: 'current_phase', label: t('pages.plantInstances.currentPhase'), render: (r) => (
                      <Chip label={t(`enums.phaseName.${r.current_phase}`)} size="small" variant="outlined" />
                    ), searchValue: (r) => t(`enums.phaseName.${r.current_phase}`) },
                    { id: 'planted_on', label: t('pages.plantInstances.plantedOn'), render: (r) => r.planted_on ? formatDate(r.planted_on) : '—' },
                  ]}
                  rows={standaloneInstances}
                  getRowKey={(r) => r.key}
                  getRowHref={(r) => `/pflanzen/plant-instances/${r.key}`}
                  tableState={instanceTableState}
                  ariaLabel={t('pages.locations.standalonePlants')}
                  mobileCardRenderer={(r) => {
                    const displayName = getPlantDisplayName(r, i18n.language);
                    return (
                      <MobileCard
                        title={displayName}
                        titleId="plant_name"
                        subtitle={displayName !== r.instance_id ? r.instance_id : undefined}
                        subtitleId="instance_id"
                        chips={
                          r.current_phase
                            ? [
                                {
                                  id: 'current_phase',
                                  content: (
                                    <Chip label={t(`enums.phaseName.${r.current_phase}`)} size="small" variant="outlined" />
                                  ),
                                },
                              ]
                            : []
                        }
                        fields={r.planted_on ? [{ id: 'planted_on', label: t('pages.plantInstances.plantedOn'), value: formatDate(r.planted_on) }] : []}
                      />
                    );
                  }}
                />
              </Box>
            )}
          </>
        )}
      </Box>

      {/* Sub-Locations */}
      <Box sx={{ mt: 4 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
          <Typography variant="h6">{t('pages.locations.sublocations')}</Typography>
          <Button startIcon={<AddIcon />} onClick={() => setSublocationCreateOpen(true)} data-testid="add-sublocation-button">
            {t('pages.locations.addSublocation')}
          </Button>
        </Box>
        {childLocations.length === 0 ? (
          <EmptyState
            message={t('pages.locations.noSublocations')}
            actionLabel={t('pages.locations.addSublocation')}
            onAction={() => setSublocationCreateOpen(true)}
          />
        ) : (
          <DataTable<Location>
            columns={[
              { id: 'name', label: t('pages.locations.name'), render: (r) => r.name },
              { id: 'locationType', label: t('pages.locations.locationType'), render: (r) => r.location_type_key || '—' },
              { id: 'area', label: t('pages.locations.area'), render: (r) => `${r.area_m2} m²`, align: 'right', searchValue: (r) => String(r.area_m2) },
            ]}
            rows={childLocations}
            getRowKey={(r) => r.key}
            getRowHref={(r) => `/standorte/locations/${r.key}`}
            tableState={childTableState}
            ariaLabel={t('pages.locations.sublocations')}
            mobileCardRenderer={(r) => (
              <MobileCard
                title={r.name}
                titleId="name"
                subtitle={r.location_type_key || undefined}
                subtitleId="locationType"
                fields={[
                  { id: 'area', label: t('pages.locations.area'), value: `${r.area_m2} m²` },
                ]}
              />
            )}
          />
        )}
      </Box>

      <Box sx={{ mt: 4 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
          <Typography variant="h6">{t('pages.slots.title')}</Typography>
          <Button startIcon={<AddIcon />} onClick={() => setSlotCreateOpen(true)} data-testid="create-slot-button">
            {t('pages.slots.create')}
          </Button>
        </Box>
        {slots.length === 0 ? (
          <EmptyState
            message={t('pages.slots.noSlots')}
            actionLabel={t('pages.slots.create')}
            onAction={() => setSlotCreateOpen(true)}
          />
        ) : (
          <DataTable
            columns={slotColumns}
            rows={slots}
            getRowKey={(r) => r.key}
            getRowHref={(r) => `/standorte/slots/${r.key}`}
            tableState={slotTableState}
            ariaLabel={t('pages.slots.title')}
            mobileCardRenderer={(r) => (
              <MobileCard
                title={r.slot_id}
                titleId="slotId"
                chips={[
                  {
                    id: 'occupied',
                    content: (
                      <Chip
                        label={r.currently_occupied ? t('common.yes') : t('common.no')}
                        size="small"
                        color={r.currently_occupied ? 'warning' : 'default'}
                      />
                    ),
                  },
                ]}
                fields={[
                  { id: 'capacity', label: t('pages.slots.capacity'), value: String(r.capacity_plants) },
                ]}
              />
            )}
          />
        )}
      </Box>

      {/* Watering Events Section */}
      <Box sx={{ mt: 4 }}>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
          <Typography variant="h6" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <WaterDropIcon />
            {t('pages.wateringEvents.title')}
          </Typography>
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={() => setWateringCreateOpen(true)}
            data-testid="create-watering-button"
          >
            {t('pages.wateringEvents.create')}
          </Button>
        </Box>

        {wateringStats && (
          <Box sx={{ display: 'flex', gap: 2, mb: 2, flexWrap: 'wrap' }}>
            <Card sx={{ minWidth: 150 }}>
              <CardContent sx={{ py: 1.5, '&:last-child': { pb: 1.5 } }}>
                <Typography variant="caption" color="text.secondary">
                  {t('pages.wateringEvents.totalEvents')}
                </Typography>
                <Typography variant="h6">{wateringStats.total_events}</Typography>
              </CardContent>
            </Card>
            <Card sx={{ minWidth: 150 }}>
              <CardContent sx={{ py: 1.5, '&:last-child': { pb: 1.5 } }}>
                <Typography variant="caption" color="text.secondary">
                  {t('pages.wateringEvents.totalVolume')}
                </Typography>
                <Typography variant="h6">{wateringStats.total_volume} L</Typography>
              </CardContent>
            </Card>
            {wateringStats.by_method.map((m) => (
              <Card key={m.method} sx={{ minWidth: 150 }}>
                <CardContent sx={{ py: 1.5, '&:last-child': { pb: 1.5 } }}>
                  <Typography variant="caption" color="text.secondary">
                    {t(`enums.applicationMethod.${m.method}`)}
                  </Typography>
                  <Typography variant="h6">{m.count}× / {m.total_volume} L</Typography>
                </CardContent>
              </Card>
            ))}
          </Box>
        )}

        {failedSections.has('watering') ? (
          <SectionLoadError onRetry={() => void load()} testId="location-watering-load-error" />
        ) : (
        <DataTable<WateringEvent>
          columns={[
            {
              id: 'wateredAt',
              label: t('pages.wateringEvents.wateredAt'),
              render: (r) => r.watered_at ? formatDateTime(r.watered_at) : '—',
              searchValue: (r) => r.watered_at ? formatDateTime(r.watered_at) : '',
            },
            {
              id: 'applicationMethod',
              label: t('pages.wateringEvents.applicationMethod'),
              render: (r) => t(`enums.applicationMethod.${r.application_method}`),
              searchValue: (r) => t(`enums.applicationMethod.${r.application_method}`),
            },
            {
              id: 'volume',
              label: t('pages.wateringEvents.volumeLiters'),
              render: (r) => `${r.volume_liters} L`,
              align: 'right',
            },
            {
              id: 'plants',
              label: t('pages.wateringEvents.plantKeys'),
              render: (r) => String(r.plant_keys.length),
              align: 'right',
            },
            {
              id: 'waterSource',
              label: t('pages.wateringEvents.waterSource'),
              render: (r) => r.water_source ? t(`enums.waterSource.${r.water_source}`) : '—',
            },
          ]}
          rows={wateringEvents}
          getRowKey={(r) => r.key}
          tableState={wateringTableState}
          ariaLabel={t('pages.wateringEvents.title')}
          mobileCardRenderer={(r) => (
            <MobileCard
              title={r.watered_at ? formatDateTime(r.watered_at) : '—'}
              titleId="wateredAt"
              chips={[
                {
                  id: 'applicationMethod',
                  content: <Chip label={t(`enums.applicationMethod.${r.application_method}`)} size="small" />,
                },
              ]}
              fields={[
                { id: 'volume', label: t('pages.wateringEvents.volumeLiters'), value: `${r.volume_liters} L` },
                { id: 'plantKeys', label: t('pages.wateringEvents.plantKeys'), value: String(r.plant_keys.length) },
                ...(r.water_source ? [{ id: 'waterSource', label: t('pages.wateringEvents.waterSource'), value: t(`enums.waterSource.${r.water_source}`) }] : []),
              ]}
            />
          )}
        />
        )}

        <WateringEventCreateDialog
          open={wateringCreateOpen}
          onClose={() => setWateringCreateOpen(false)}
          onCreated={() => {
            setWateringCreateOpen(false);
            load();
          }}
        />
      </Box>

      {/* Sensors — issue #587: only when smart home is enabled */}
      {isSmartHomeEnabled && (
      <Box sx={{ mt: 4 }} data-testid="location-sensors-section">
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
          <Typography variant="h6" sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <SensorsIcon />
            {t('pages.sensors.title')}
          </Typography>
          <Button startIcon={<AddIcon />} onClick={() => { setEditSensor(undefined); setSensorDialogOpen(true); }} data-testid="add-sensor-button">
            {t('pages.sensors.add')}
          </Button>
        </Box>
        {failedSections.has('sensors') ? (
          <SectionLoadError onRetry={() => void load()} testId="location-sensors-load-error" />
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
                    <IconButton size="small" onClick={(e) => { e.stopPropagation(); setDeleteSensorKey(r.key); }} data-testid="location-sensor-delete-button">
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
    </>
  );

  return (
    <Box data-testid="location-detail-page">
      <UnsavedChangesGuard dirty={isDirty} />

      <PageTitle
        title={location?.name ?? t('entities.location')}
        action={
          canDelete ? (
            <Button variant="outlined" color="error" startIcon={<DeleteIcon />} onClick={() => setDeleteOpen(true)} data-testid="location-delete-button">
              {t('common.delete')}
            </Button>
          ) : undefined
        }
      />

      {bedSummary?.is_bed ? (
        <Suspense fallback={<LoadingSkeleton variant="card" />}>
          <BedView summary={bedSummary} cachedAt={summaryCachedAt} details={pageBody} onReload={loadBedSummary} />
        </Suspense>
      ) : (
        pageBody
      )}

      {isSmartHomeEnabled && key && (
        <SensorCreateDialog
          open={sensorDialogOpen}
          onClose={() => { setSensorDialogOpen(false); setEditSensor(undefined); }}
          context={{ parentType: 'location', parentKey: key }}
          sensor={editSensor}
          onSaved={() => { setSensorDialogOpen(false); setEditSensor(undefined); load(); }}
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

      {key && (
        <SlotCreateDialog
          locationKey={key}
          open={slotCreateOpen}
          onClose={() => setSlotCreateOpen(false)}
          onCreated={() => { setSlotCreateOpen(false); load(); }}
        />
      )}

      {key && location && (
        <LocationCreateDialog
          siteKey={location.site_key}
          parentLocationKey={key}
          parentLocationTypeKey={location.location_type_key}
          open={sublocationCreateOpen}
          onClose={() => setSublocationCreateOpen(false)}
          onCreated={() => { setSublocationCreateOpen(false); load(); }}
        />
      )}

      <ConfirmDialog
        open={deleteOpen}
        title={t('common.delete')}
        message={t('common.deleteConfirm', { name: location?.name })}
        onConfirm={onDelete}
        onCancel={() => setDeleteOpen(false)}
        destructive
        loading={deleting}
      />
    </Box>
  );
}

/** A secondary section of the location page that loads after the location itself (#3013). */
type LocationSection = 'tank' | 'watering' | 'sensors' | 'plants';

/** In-place error for a section whose load failed — instead of its "nothing here yet" text. */
function SectionLoadError({ onRetry, testId }: { onRetry: () => void; testId: string }) {
  const { t } = useTranslation();
  return (
    <Alert
      severity="error"
      data-testid={testId}
      action={
        <Button color="inherit" size="small" onClick={onRetry} sx={{ minHeight: 48 }}>
          {t('common.retry')}
        </Button>
      }
    >
      {t('pages.locations.sectionLoadFailed')}
    </Alert>
  );
}
