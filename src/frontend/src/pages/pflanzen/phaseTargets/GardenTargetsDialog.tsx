import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useWatch } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import IconButton from '@mui/material/IconButton';
import InputAdornment from '@mui/material/InputAdornment';
import Tooltip from '@mui/material/Tooltip';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import { changePhaseTargets } from '@/api/endpoints/phaseTargets';
import type { FieldViolation } from '@/api/errors';
import type { GardenPhaseTargets, GardenPhaseTargetsUpdate, PhaseTargetName } from '@/api/types';
import ShowAllFieldsToggle from '@/components/common/ShowAllFieldsToggle';
import Form from '@/components/form/Form';
import FormActions from '@/components/form/FormActions';
import FormDialog from '@/components/form/FormDialog';
import FormNumberField from '@/components/form/FormNumberField';
import FormSwitchField from '@/components/form/FormSwitchField';
import { useApiError } from '@/hooks/useApiError';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useExpertiseLevel } from '@/hooks/useExpertiseLevel';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';
import { useNotification } from '@/hooks/useNotification';
import { useResetShowAllFieldsOnClose } from '@/hooks/useResetShowAllFieldsOnClose';
import { formatNumber, formatNumberWithUnit } from '@/utils/formatting';
import { TARGET_FIELDS, type TargetField } from './targetFields';

/** The server's code for a night that is not cooler than the day. */
const NIGHT_NOT_COOLER = 'NIGHT_NOT_COOLER';

const numberIn = ({ min, max, integer }: TargetField) => {
  const number = z.number().min(min).max(max);
  return (integer ? number.int() : number).nullable();
};

/** An empty field follows the catalogue. */
const schema = z.object({
  ...(Object.fromEntries(TARGET_FIELDS.map((field) => [field.name, numberIn(field)])) as Record<
    PhaseTargetName,
    ReturnType<typeof numberIn>
  >),
  no_vpd_target: z.boolean(),
});

type FormData = z.infer<typeof schema>;

interface Props {
  open: boolean;
  onClose: () => void;
  onSaved: (climate: GardenPhaseTargets) => void;
  climate: GardenPhaseTargets;
  speciesName: string;
  phaseLabel: string;
}

function ownValues({ targets }: GardenPhaseTargets): FormData {
  const own = (name: PhaseTargetName) => (targets[name].source === 'garden' ? targets[name].value : null);
  return {
    ...(Object.fromEntries(TARGET_FIELDS.map(({ name }) => [name, own(name)])) as Record<PhaseTargetName, number | null>),
    no_vpd_target: targets.vpd_target_kpa.source === 'garden' && targets.vpd_target_kpa.value === null,
  };
}

/** Only what the user changed, so two people changing different targets do not undo each other. */
function changedValues(before: FormData, after: FormData): GardenPhaseTargetsUpdate {
  const changes: GardenPhaseTargetsUpdate = {};
  for (const { name } of TARGET_FIELDS) {
    if (after[name] !== before[name]) changes[name] = after[name];
  }
  if (after.no_vpd_target !== before.no_vpd_target) changes.no_vpd_target = after.no_vpd_target || null;
  return changes;
}

/** The garden's own climate and light targets for a species in a phase; never the catalogue's (REQ-003 §3a, #3460). */
export default function GardenTargetsDialog({ open, onClose, onSaved, climate, speciesName, phaseLabel }: Props) {
  const { t } = useTranslation();
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const notification = useNotification();
  const { handleError } = useApiError();
  const { level, isFieldVisible, showAllOverride, toggleShowAll } = useExpertiseLevel();
  useResetShowAllFieldsOnClose(open);
  const [saving, setSaving] = useState(false);

  const { control, getValues, handleSubmit, reset, setValue, setError } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: ownValues(climate),
  });
  const values = useWatch({ control }) as FormData;
  const applyFieldViolation = useFormFieldViolations(control);

  useEffect(() => {
    if (open) reset(ownValues(climate));
  }, [open, climate, reset]);

  const applyViolation = useCallback(
    (violation: FieldViolation) => {
      const { code, value: night, referenceValue: day } = violation;
      if (code !== NIGHT_NOT_COOLER || night == null || day == null) return applyFieldViolation(violation);
      // The server's numbers: the page may still show the values from before another member's change.
      const entered = getValues();
      const shown = (name: 'temperature_night_c' | 'temperature_day_c', value: number) => {
        const number = formatNumberWithUnit(value, '°C');
        const fromCatalogue = entered[name] === null && climate.targets[name].catalogue_value === value;
        return fromCatalogue ? t('pages.gardenTargets.fromCatalogueValue', { value: number }) : number;
      };
      const pair = { night: shown('temperature_night_c', night), day: shown('temperature_day_c', day) };
      setError(
        'temperature_night_c',
        { type: code, message: t('pages.gardenTargets.nightNotCooler', pair) },
        { shouldFocus: true },
      );
      return true;
    },
    [applyFieldViolation, climate, getValues, setError, t],
  );

  const change = (name: keyof FormData, value: null | false) =>
    setValue(name, value, { shouldDirty: true, shouldValidate: true });

  const resetAll = () => {
    for (const { name } of TARGET_FIELDS) change(name, null);
    change('no_vpd_target', false);
  };

  const onSubmit = async (data: FormData) => {
    const wanted = data.no_vpd_target ? { ...data, vpd_target_kpa: null } : data;
    const changes = changedValues(ownValues(climate), wanted);
    if (Object.keys(changes).length === 0) {
      onClose();
      return;
    }
    setSaving(true);
    try {
      const changed = await changePhaseTargets(climate.species_key, climate.phase_name, changes);
      notification.success(t(changed.notes.length > 0 ? 'pages.gardenTargets.savedWithNotes' : 'pages.gardenTargets.saved'));
      onSaved(changed);
    } catch (err) {
      handleError(err, applyViolation);
    } finally {
      setSaving(false);
    }
  };

  const catalogueHint = ({ name, unit }: TargetField): string => {
    const value = climate.targets[name].catalogue_value;
    if (value !== null) return t('pages.gardenTargets.emptyFollows', { value: formatNumberWithUnit(value, unit) });
    return name === 'vpd_target_kpa' && climate.has_catalogue_profile
      ? t('pages.gardenTargets.emptyFollows', { value: t('pages.gardenTargets.noVpdTarget') })
      : t('pages.gardenTargets.noCatalogueValue');
  };

  const field = (target: TargetField) => {
    const label = t(target.labelKey);
    return (
      <FormNumberField
        key={target.name}
        name={target.name}
        control={control}
        label={label}
        helpTerm={target.helpTerm}
        min={target.min}
        max={target.max}
        step={target.step}
        disabled={target.name === 'vpd_target_kpa' && values.no_vpd_target}
        helperText={`${t('pages.gardenTargets.range', {
          min: formatNumber(target.min),
          max: formatNumberWithUnit(target.max, target.unit),
        })} ${catalogueHint(target)}`}
        endAdornment={
          <InputAdornment position="end">
            {target.unit}
            {values[target.name] !== null && (
              <Tooltip title={t('pages.gardenTargets.resetOne', { field: label })}>
                <IconButton
                  edge="end"
                  onClick={(event) => {
                    // The button goes with the value; the focus stays on the field.
                    event.currentTarget.closest('.MuiInputBase-root')?.querySelector('input')?.focus();
                    change(target.name, null);
                  }}
                  aria-label={t('pages.gardenTargets.resetOne', { field: label })}
                  sx={{ width: 48, height: 48 }}
                  data-testid={`reset-garden-target-${target.name}`}
                >
                  <RestartAltIcon />
                </IconButton>
              </Tooltip>
            )}
          </InputAdornment>
        }
      />
    );
  };

  // A value that is set, stored or just entered, stays in sight whatever the level.
  const isSet = (data: FormData, name: PhaseTargetName) =>
    data[name] !== null || (name === 'vpd_target_kpa' && data.no_vpd_target);
  const before = ownValues(climate);
  const visible = TARGET_FIELDS.filter(
    ({ name, expert }) => !expert || isFieldVisible('expert') || isSet(before, name) || isSet(values, name),
  );

  return (
    <FormDialog
      control={control}
      open={open}
      onClose={onClose}
      fullScreen={fullScreen}
      maxWidth="sm"
      fullWidth
      aria-labelledby="garden-targets-dialog-title"
      data-testid="garden-targets-dialog"
    >
      <DialogTitle id="garden-targets-dialog-title">
        {t('pages.gardenTargets.dialogTitle', { phase: phaseLabel })}
      </DialogTitle>
      <DialogContent>
        <Alert severity="info" sx={{ mb: 2 }} data-testid="garden-targets-scope">
          {t('pages.gardenTargets.scope', { species: speciesName, phase: phaseLabel })}
        </Alert>
        <Form onSubmit={handleSubmit(onSubmit)}>
          {level !== 'expert' && <ShowAllFieldsToggle showAll={showAllOverride} onToggle={toggleShowAll} />}
          {visible.map((target) => (
            <div key={target.name}>
              {field(target)}
              {target.name === 'vpd_target_kpa' && (
                <FormSwitchField
                  name="no_vpd_target"
                  control={control}
                  label={t('pages.gardenTargets.noVpdTarget')}
                  helperText={t('pages.gardenTargets.noVpdTargetHelp')}
                />
              )}
            </div>
          ))}
          <Button
            startIcon={<RestartAltIcon />}
            onClick={resetAll}
            sx={{ minHeight: 48, mb: 1 }}
            data-testid="reset-all-garden-targets"
          >
            {t('pages.gardenTargets.resetAll')}
          </Button>
          <FormActions onCancel={onClose} loading={saving} saveLabel={t('common.save')} />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
