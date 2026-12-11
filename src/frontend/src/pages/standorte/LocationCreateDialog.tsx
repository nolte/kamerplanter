import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import FormDialog from '@/components/form/FormDialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import { useWatch } from 'react-hook-form';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Form from '@/components/form/Form';
import FormTextField from '@/components/form/FormTextField';
import FormSelectField from '@/components/form/FormSelectField';
import FormNumberField from '@/components/form/FormNumberField';
import FormTimeField from '@/components/form/FormTimeField';
import FormSwitchField from '@/components/form/FormSwitchField';
import FormActions from '@/components/form/FormActions';
import FormRow from '@/components/form/FormRow';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useApiError } from '@/hooks/useApiError';
import * as api from '@/api/endpoints/sites';
import type { LocationType } from '@/api/types';
import RainExposureField, { RAIN_EXPOSURE_VALUES, rainExposureToPayload } from './RainExposureField';

const timeRegex = /^\d{2}:\d{2}$/;

const timeOrEmpty = z.union([z.string().regex(timeRegex), z.literal('')]).nullable().optional();

const schema = z.object({
  name: z.string().min(1),
  location_type_key: z.string(),
  area_m2: z.number().min(0),
  light_type: z.enum(['natural', 'led', 'hps', 'cmh', 'mixed']),
  irrigation_system: z.enum(['manual', 'drip', 'hydro', 'mist', 'nft', 'ebb_flow']),
  lights_on: timeOrEmpty,
  lights_off: timeOrEmpty,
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

interface Props {
  siteKey: string;
  parentLocationKey?: string;
  parentLocationTypeKey?: string;
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}

export default function LocationCreateDialog({ siteKey, parentLocationKey, parentLocationTypeKey, open, onClose, onCreated }: Props) {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [saving, setSaving] = useState(false);
  const [locationTypes, setLocationTypes] = useState<LocationType[]>([]);
  // The rain exposure override is lead only (REQ-037 v1.6 Autorisierung, F-29).
  const { canChangeSoilWaterSettings } = useTenantPermissions();

  const { control, handleSubmit, reset } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: '',
      location_type_key: '',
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
  const applyFieldViolation = useFormFieldViolations(control);

  const lightType = useWatch({ control, name: 'light_type' });
  const isArtificial = lightType === 'led' || lightType === 'hps' || lightType === 'cmh';
  const isNaturalOrMixed = lightType === 'natural' || lightType === 'mixed';

  useEffect(() => {
    if (open) {
      api.listLocationTypes().then(setLocationTypes).catch((err) => {
        // Open #3013 follow-up: the type picker then reads as empty; logged so the failure stays visible.
        console.error('Failed to load location types', err);
      });
    }
  }, [open]);

  // Filter types: indoor parent → only indoor types
  const parentType = parentLocationTypeKey
    ? locationTypes.find((lt) => lt.key === parentLocationTypeKey)
    : undefined;
  const filteredTypes = parentType?.is_indoor
    ? locationTypes.filter((lt) => lt.is_indoor)
    : locationTypes;

  const onSubmit = async (data: FormData) => {
    try {
      setSaving(true);
      const { frost_exposure, rain_exposure, ...rest } = data;
      await api.createLocation({
        ...rest,
        site_key: siteKey,
        parent_location_key: parentLocationKey ?? null,
        lights_on: data.lights_on || undefined,
        lights_off: data.lights_off || undefined,
        frost_exposed: frostExposureToApi(frost_exposure),
        ...rainExposureToPayload(rain_exposure, canChangeSoilWaterSettings),
      });
      notification.success(t('common.create'));
      reset();
      onCreated();
    } catch (err) {
      handleError(err, applyFieldViolation);
    } finally {
      setSaving(false);
    }
  };

  const dialogTitle = parentLocationKey
    ? t('pages.locations.addSublocation')
    : t('pages.locations.create');

  return (
    <FormDialog control={control} fullScreen={fullScreen} open={open} onClose={onClose} maxWidth="sm" fullWidth aria-labelledby="location-create-dialog-title" data-testid="location-create-dialog">
      <DialogTitle id="location-create-dialog-title">{dialogTitle}</DialogTitle>
      <DialogContent>
        <Form onSubmit={handleSubmit(onSubmit)}>
          <FormTextField name="name" control={control} label={t('pages.locations.name')} required
        autoFocus
      />
          <FormSelectField
            name="location_type_key"
            control={control}
            label={t('pages.locations.locationType')}
            options={filteredTypes.map((lt) => ({
              value: lt.key,
              label: lt.name,
            }))}
          />
          {/* Placed right after location type: frost exposure is a physical/context
              property of the location, not a lighting or irrigation setting. */}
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
          <RainExposureField name="rain_exposure" control={control} canChange={canChangeSoilWaterSettings} />
          <FormNumberField name="area_m2" control={control} label={t('pages.locations.area')} helperText={t('pages.locations.areaHelper')} min={0} />
          <FormSelectField
            name="light_type"
            control={control}
            label={t('pages.locations.lightType')}
            options={['natural', 'led', 'hps', 'cmh', 'mixed'].map((v) => ({
              value: v,
              label: t(`enums.lightType.${v}`),
            }))}
          />
          <FormSelectField
            name="irrigation_system"
            control={control}
            label={t('pages.locations.irrigationSystem')}
            options={['manual', 'drip', 'hydro', 'mist', 'nft', 'ebb_flow'].map((v) => ({
              value: v,
              label: t(`enums.irrigationSystem.${v}`),
            }))}
          />

          {(isArtificial || isNaturalOrMixed) && (
            <FormRow>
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
            </FormRow>
          )}

          {isNaturalOrMixed && (
            <FormSwitchField
              name="use_dynamic_sunrise"
              control={control}
              label={t('pages.locations.useDynamicSunrise')}
            />
          )}

          <FormActions onCancel={onClose} loading={saving} saveLabel={t('common.create')} />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
