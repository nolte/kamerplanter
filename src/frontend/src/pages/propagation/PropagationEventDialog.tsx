import { useId } from 'react';
import { useCatalogue } from '@/hooks/useCatalogue';
import CatalogueLoadError from '@/components/common/CatalogueLoadError';
import { useTranslation } from 'react-i18next';
import FormDialog from '@/components/form/FormDialog';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import Divider from '@mui/material/Divider';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import { useWatch } from 'react-hook-form';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import FormSelectField from '@/components/form/FormSelectField';
import FormNumberField from '@/components/form/FormNumberField';
import FormTextField from '@/components/form/FormTextField';
import FormRow from '@/components/form/FormRow';
import FormActions from '@/components/form/FormActions';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import SpeciesAutocompleteField from '@/components/form/SpeciesAutocompleteField';
import PlantInstanceAutocompleteField from '@/components/form/PlantInstanceAutocompleteField';
import HelpTooltip from '@/components/common/HelpTooltip';
import { useApiError } from '@/hooks/useApiError';
import { usePlantInstanceOptions } from '@/hooks/usePlantInstanceOptions';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import * as api from '@/api/endpoints/propagation';
import type { PropagationEventMethod } from '@/api/types';

const methods: PropagationEventMethod[] = [
  'seed',
  'cutting',
  'clone',
  'graft',
  'division',
  'layering',
  'offset',
  'other',
];

const schema = z.object({
  method: z.enum([
    'seed',
    'cutting',
    'clone',
    'graft',
    'division',
    'layering',
    'offset',
    'other',
  ]),
  quantity: z.number().int().min(1).max(1000),
  parent_plant_keys: z.array(z.string()),
  child_plant_keys: z.array(z.string()),
  species_key: z.string(),
  notes: z.string().nullable(),
});

type FormData = z.infer<typeof schema>;

/** Stable for `useFormFieldViolations`: a cycle is marked on the result plants (#3468). */
const VIOLATIONS = { messageKeys: { LINEAGE_CYCLE: 'errors.LINEAGE_CYCLE' } };

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}

export default function PropagationEventDialog({ open, onClose, onCreated }: Props) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { handleError } = useApiError();

  // The complete species catalogue through the shared reader (#1560): this site
  // asked for one page of 200 against 207 seeded species, and the picker filters
  // client-side, so the seven that never arrived read as "no such species".
  const speciesCatalogue = useCatalogue('species', { enabled: open });
  const speciesFieldId = useId();
  const {
    instances: plantInstances,
    loading: plantsLoading,
    error: plantsError,
    reload: reloadPlants,
  } = usePlantInstanceOptions(open);

  const defaults: FormData = {
    method: 'cutting',
    quantity: 1,
    parent_plant_keys: [],
    child_plant_keys: [],
    species_key: '',
    notes: null,
  };

  const {
    control,
    handleSubmit,
    reset,
    formState: { isDirty, isSubmitting },
  } = useDialogForm<FormData>({ resolver: zodResolver(schema), defaultValues: defaults });
  const applyFieldViolation = useFormFieldViolations(control, VIOLATIONS);

  const method = useWatch({ control, name: 'method' });
  const isGraft = method === 'graft';
  const isCutting = method === 'cutting';
  const isSeed = method === 'seed';


  const onSubmit = async (data: FormData) => {
    try {
      await api.createPropagationEvent({
        method: data.method,
        quantity: data.quantity,
        parent_plant_keys: data.parent_plant_keys,
        child_plant_keys: data.child_plant_keys,
        species_key: data.species_key.trim() || null,
        notes: data.notes,
      });
      reset(defaults);
      onCreated();
    } catch (error) {
      // A 422 violation on a rendered field lands on that field (#3019); the
      // English `reason` never reaches the form, the toast stays the floor.
      handleError(error, applyFieldViolation);
    }
  };

  const handleClose = () => {
    reset(defaults);
    onClose();
  };

  return (
    <FormDialog control={control} open={open} onClose={handleClose} fullScreen={fullScreen} fullWidth maxWidth="sm" data-testid="propagation-event-dialog" aria-labelledby="propagation-event-dialog-title">
      <DialogTitle id="propagation-event-dialog-title">{t('pages.propagation.createEvent')}</DialogTitle>
      <DialogContent>
        <UnsavedChangesGuard dirty={isDirty} />
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mb: 0.5 }}>
            <Typography variant="subtitle2">
              {t('pages.propagation.fields.sectionWhat')}
            </Typography>
            <HelpTooltip term="vermehrung" iconOnly />
            {isCutting && <HelpTooltip term="steckling" iconOnly />}
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            {t('pages.propagation.fields.sectionWhatIntro')}
          </Typography>
          <FormRow>
            <FormSelectField
              name="method"
              control={control}
              label={t('pages.propagation.fields.method')}
              required
              autoFocus
              options={methods.map((v) => ({
                value: v,
                label: t(`enums.propagationEventMethod.${v}`),
              }))}
            />
            <FormNumberField
              name="quantity"
              control={control}
              label={t('pages.propagation.fields.quantity')}
              min={1}
              max={1000}
              step={1}
              required
            />
          </FormRow>
          <SpeciesAutocompleteField
            id={speciesFieldId}
            name="species_key"
            control={control}
            label={t('pages.propagation.fields.speciesKey')}
            species={speciesCatalogue.items}
            disabled={speciesCatalogue.status !== 'ready'}
            helperText={
              speciesCatalogue.status === 'loading'
                ? t('pages.propagation.fields.speciesLoading')
                : t('pages.propagation.fields.speciesKeyHelper')
            }
          />
          {/*
            A failed load is its own state, not an empty picker (#1628). A
            successful retry returns focus to the species field.
          */}
          <CatalogueLoadError
            reader={speciesCatalogue}
            focusTargetId={speciesFieldId}
          />

          <Divider sx={{ my: 2 }} />

          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mb: 0.5 }}>
            <Typography variant="subtitle2">
              {t('pages.propagation.fields.sectionPlants')}
            </Typography>
            {isGraft && <HelpTooltip term="veredelung" iconOnly />}
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            {t('pages.propagation.fields.sectionPlantsIntro')}
          </Typography>
          {plantsError && (
            <OptionsLoadError onRetry={reloadPlants} data-testid="propagation-plants-load-error" />
          )}
          <PlantInstanceAutocompleteField
            name="parent_plant_keys"
            control={control}
            multiple
            instances={plantInstances}
            disabled={plantsLoading}
            label={
              isGraft
                ? t('pages.propagation.fields.parentKeysGraft')
                : t('pages.propagation.fields.parentKeys')
            }
            helperText={
              plantsLoading
                ? t('pages.propagation.fields.plantsLoading')
                : isSeed
                  ? t('pages.propagation.fields.parentPlantsHelperSeed')
                  : t('pages.propagation.fields.parentPlantsHelper')
            }
          />
          <PlantInstanceAutocompleteField
            name="child_plant_keys"
            control={control}
            multiple
            instances={plantInstances}
            disabled={plantsLoading}
            label={
              isGraft
                ? t('pages.propagation.fields.childKeysGraft')
                : t('pages.propagation.fields.childKeys')
            }
            helperText={
              plantsLoading
                ? t('pages.propagation.fields.plantsLoading')
                : t('pages.propagation.fields.childPlantsHelper')
            }
          />
          <FormTextField
            name="notes"
            control={control}
            label={t('pages.propagation.fields.notes')}
            multiline
            minRows={2}
          />
          <FormActions onCancel={handleClose} loading={isSubmitting} />
        </form>
      </DialogContent>
    </FormDialog>
  );
}
