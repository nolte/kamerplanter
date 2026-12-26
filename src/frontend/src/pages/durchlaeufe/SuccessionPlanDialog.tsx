import { useCallback, useEffect, useMemo, useRef, useState, useId } from 'react';
import { useCatalogue } from '@/hooks/useCatalogue';
import CatalogueLoadError from '@/components/common/CatalogueLoadError';
import { useTranslation } from 'react-i18next';
import FormDialog from '@/components/form/FormDialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import Typography from '@mui/material/Typography';
import Alert from '@mui/material/Alert';
import AlertTitle from '@mui/material/AlertTitle';
import Box from '@mui/material/Box';
import { useWatch } from 'react-hook-form';
import { useDialogForm } from '@/hooks/useDialogForm';
import { useFormFieldViolations } from '@/hooks/useFieldViolations';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Form from '@/components/form/Form';
import FormTextField from '@/components/form/FormTextField';
import FormSelectField from '@/components/form/FormSelectField';
import FormNumberField from '@/components/form/FormNumberField';
import FormDateField from '@/components/form/FormDateField';
import FormRow from '@/components/form/FormRow';
import FormActions from '@/components/form/FormActions';
import SpeciesAutocompleteField from '@/components/form/SpeciesAutocompleteField';
import LocationTreeSelect from '@/components/form/LocationTreeSelect';
import { useNotification } from '@/hooks/useNotification';
import { useApiError } from '@/hooks/useApiError';
import * as successionApi from '@/api/endpoints/successionPlans';
import * as speciesApi from '@/api/endpoints/species';
import * as sitesApi from '@/api/endpoints/sites';
import type {
  Cultivar,
  Site,
  SuccessionPlan,
} from '@/api/types';
import { captureHandledError } from '@/observability/errorTracking';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import { useAsyncOptions } from '@/hooks/useAsyncOptions';
import { toLocalIsoDate } from '@/utils/calendarDay';

const schema = z.object({
  name: z.string().min(1).max(200),
  species_key: z.string().min(1),
  cultivar_key: z.string().nullable().optional(),
  interval_days: z.number().int().min(1),
  start_date: z.string().min(1),
  end_date: z.string().min(1),
  plants_per_batch: z.number().int().min(1),
  reminder_days_before: z.number().int().min(0),
  batch_duration_days: z.number().int().min(1).max(1095).nullable().optional(),
  site_key: z.string().nullable().optional(),
  location_key: z.string().nullable().optional(),
  notes: z.string().nullable().optional(),
});

type FormData = z.infer<typeof schema>;

interface Props {
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
  /** When provided, the dialog operates in edit mode. */
  plan?: SuccessionPlan | null;
}

/** Derives how many staggered batches the schedule produces (client-side preview). */
function estimateBatches(
  startDate: string,
  endDate: string,
  intervalDays: number,
): number {
  if (!startDate || !endDate || !intervalDays || intervalDays < 1) return 0;
  const start = new Date(startDate);
  const end = new Date(endDate);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return 0;
  if (end < start) return 0;
  const spanDays = Math.floor((end.getTime() - start.getTime()) / 86_400_000);
  return Math.floor(spanDays / intervalDays) + 1;
}

function defaultsFor(plan?: SuccessionPlan | null): FormData {
  const today = toLocalIsoDate();
  return {
    name: plan?.name ?? '',
    species_key: plan?.species_key ?? '',
    cultivar_key: plan?.cultivar_key ?? null,
    interval_days: plan?.interval_days ?? 21,
    start_date: plan?.start_date ?? today,
    end_date: plan?.end_date ?? today,
    plants_per_batch: plan?.plants_per_batch ?? 1,
    reminder_days_before: plan?.reminder_days_before ?? 3,
    batch_duration_days: plan?.batch_duration_days ?? null,
    site_key: null,
    location_key: plan?.location_key ?? null,
    notes: plan?.notes ?? null,
  };
}

/** Stable empty list while no species is chosen, so dependants keep their identity. */
const NO_CULTIVARS: Cultivar[] = [];

export default function SuccessionPlanDialog({ open, onClose, onSaved, plan }: Props) {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [saving, setSaving] = useState(false);
  // The complete species catalogue through the shared reader (#1560): this site
  // asked for one page of 200 against 207 seeded species, and the picker filters
  // client-side, so the seven that never arrived read as "no such species".
  const speciesCatalogue = useCatalogue('species', { enabled: open });
  const speciesFieldId = useId();
  // Failed reads are shown with a retry, never as an empty picker (#3037).
  const loadSites = useCallback((): Promise<Site[]> => sitesApi.listAllSites(), []);
  const sitesLoad = useAsyncOptions(loadSites, { enabled: open });
  const sitesList = sitesLoad.options;

  const isEdit = Boolean(plan);

  // Guards the location-clear effect so the initial mount (and the async
  // site_key backfill in edit mode) does not wipe a pre-selected location.
  const skipLocationReset = useRef(true);

  const { control, handleSubmit, reset, setValue, getValues } = useDialogForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: defaultsFor(plan),
  });
  const applyFieldViolation = useFormFieldViolations(control);

  const speciesKey = useWatch({ control, name: 'species_key' });
  const siteKey = useWatch({ control, name: 'site_key' });
  const startDate = useWatch({ control, name: 'start_date' });
  const endDate = useWatch({ control, name: 'end_date' });
  const intervalDays = useWatch({ control, name: 'interval_days' });

  const previewBatches = useMemo(
    () => estimateBatches(startDate, endDate, Number(intervalDays)),
    [startDate, endDate, intervalDays],
  );

  const invalidRange = useMemo(
    () => Boolean(startDate && endDate && endDate < startDate),
    [startDate, endDate],
  );

  // The form is reset from the plan when the dialog opens or a *different* plan
  // arrives — keyed on `plan.key`, not on the object. A caller may hand over a
  // new object for the same plan at any time (the list page looks the addressed
  // plan up in the store on every render, and a re-fetch replaces the plans):
  // resetting on that identity threw away what the user had typed (#3276). The
  // plan itself is read through a ref, so it is the latest one at reset time.
  const planKey = plan?.key ?? null;
  const planRef = useRef(plan);
  useEffect(() => {
    planRef.current = plan;
  }, [plan]);

  useEffect(() => {
    if (!open) return;
    const current = planRef.current;
    skipLocationReset.current = true;
    reset(defaultsFor(current));
    // In edit mode the plan carries only location_key. Resolve its parent
    // site so LocationTreeSelect can display and preserve the assignment.
    if (!current?.location_key) return;
    // The answer can arrive after this reset is over — the dialog closed or
    // shows another plan — and must not write that plan's site then (#3276).
    let stale = false;
    sitesApi
      .getLocation(current.location_key)
      .then((loc) => {
        // Pre-fill only the empty site the reset left behind: a site the user
        // picked while the read was in flight is theirs, not the pre-fill's.
        // The reset always leaves the site empty, so "still empty" is "untouched
        // since the reset" — without relying on `getFieldState(...).isDirty`,
        // which react-hook-form only keeps current under a dirty-state subscription.
        if (stale || getValues('site_key')) return;
        skipLocationReset.current = true;
        setValue('site_key', loc.site_key);
      })
      .catch((err: unknown) => {
        // Edit pre-fill only: the stored location stays; only its site is not pre-selected.
        captureHandledError(err, { source: 'SuccessionPlanDialog.planLocation' });
      });
    return () => {
      stale = true;
    };
  }, [open, planKey, reset, setValue, getValues]);

  // Load cultivars whenever the selected species changes.
  const loadCultivars = useCallback(
    (): Promise<Cultivar[]> => speciesApi.listCultivars(speciesKey),
    [speciesKey],
  );
  const cultivarLoad = useAsyncOptions(loadCultivars, { enabled: Boolean(speciesKey) });
  const cultivarList = speciesKey ? cultivarLoad.options : NO_CULTIVARS;

  // Clear the location only on a genuine user-driven site change — never on the
  // initial mount or the async site backfill, which would drop a saved location.
  useEffect(() => {
    if (skipLocationReset.current) {
      skipLocationReset.current = false;
      return;
    }
    if (!siteKey) {
      setValue('location_key', null);
    }
  }, [siteKey, setValue]);

  const onSubmit = async (data: FormData) => {
    if (data.end_date < data.start_date) {
      notification.error(t('pages.successionPlans.endBeforeStart'));
      return;
    }
    try {
      setSaving(true);
      if (isEdit && plan) {
        await successionApi.updateSuccessionPlan(plan.key, {
          name: data.name,
          cultivar_key: data.cultivar_key || null,
          interval_days: data.interval_days,
          start_date: data.start_date,
          end_date: data.end_date,
          plants_per_batch: data.plants_per_batch,
          reminder_days_before: data.reminder_days_before,
          batch_duration_days: data.batch_duration_days ?? null,
          location_key: data.location_key || null,
          notes: data.notes || null,
        });
        notification.success(t('pages.successionPlans.planUpdated'));
      } else {
        await successionApi.createSuccessionPlan({
          name: data.name,
          species_key: data.species_key,
          cultivar_key: data.cultivar_key || null,
          interval_days: data.interval_days,
          start_date: data.start_date,
          end_date: data.end_date,
          plants_per_batch: data.plants_per_batch,
          reminder_days_before: data.reminder_days_before,
          batch_duration_days: data.batch_duration_days ?? null,
          location_key: data.location_key || null,
          notes: data.notes || null,
        });
        notification.success(t('pages.successionPlans.planCreated'));
      }
      onSaved();
    } catch (err) {
      handleError(err, applyFieldViolation);
    } finally {
      setSaving(false);
    }
  };

  return (
    <FormDialog
      control={control}
      fullScreen={fullScreen}
      open={open}
      onClose={onClose}
      maxWidth="sm"
      fullWidth
      aria-labelledby="succession-plan-dialog-title"
      data-testid="succession-plan-dialog"
    >
      <DialogTitle id="succession-plan-dialog-title">
        {isEdit
          ? t('pages.successionPlans.editTitle')
          : t('pages.successionPlans.createTitle')}
      </DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t('pages.successionPlans.intro')}
        </Typography>
        <Form onSubmit={handleSubmit(onSubmit)}>
          <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>
            {t('pages.successionPlans.sectionCulture')}
          </Typography>
          <FormTextField
            name="name"
            control={control}
            label={t('pages.successionPlans.name')}
            required
            autoFocus
          />
          <SpeciesAutocompleteField
            id={speciesFieldId}
            name="species_key"
            control={control}
            label={t('entities.species')}
            species={speciesCatalogue.items}
            required
            disabled={isEdit || speciesCatalogue.status !== 'ready'}
            helperText={
              isEdit
                ? t('pages.successionPlans.speciesLockedHelper')
                : speciesCatalogue.status === 'loading'
                  ? t('common.loading')
                  : undefined
            }
          />
          {/*
            A failed load is its own state, not an empty picker (#1628). In edit
            mode the field is locked anyway, so the failure only costs the
            species' display name there — and there is no picker to return
            focus to, so `focusTargetId` is only wired for the create case.
          */}
          <CatalogueLoadError
            reader={speciesCatalogue}
            impact={isEdit ? 'lookup' : 'picker'}
            focusTargetId={isEdit ? undefined : speciesFieldId}
          />
          <FormSelectField
            name="cultivar_key"
            control={control}
            label={t('entities.cultivar')}
            disabled={!speciesKey}
            options={[
              { value: '', label: '—' },
              ...cultivarList.map((c) => ({ value: c.key, label: c.name })),
            ]}
          />
          {speciesKey && cultivarLoad.error && (
            <OptionsLoadError onRetry={cultivarLoad.reload} data-testid="succession-cultivars-load-error" />
          )}
          <FormNumberField
            name="plants_per_batch"
            control={control}
            label={t('pages.successionPlans.plantsPerBatch')}
            min={1}
            step={1}
            helperText={t('pages.successionPlans.plantsPerBatchHelper')}
          />

          <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 0.5, mt: 2 }}>
            {t('pages.successionPlans.sectionSchedule')}
          </Typography>
          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mb: 1 }}>
            {t('pages.successionPlans.sectionScheduleIntro')}
          </Typography>
          <FormNumberField
            name="interval_days"
            control={control}
            label={t('pages.successionPlans.intervalDays')}
            min={1}
            step={1}
            suffix={t('pages.successionPlans.daysSuffix')}
            helperText={t('pages.successionPlans.intervalDaysHelper')}
          />
          <FormRow>
            <FormDateField
              name="start_date"
              control={control}
              label={t('pages.successionPlans.startDate')}
              required
            />
            <FormDateField
              name="end_date"
              control={control}
              label={t('pages.successionPlans.endDate')}
              required
              error={invalidRange}
              helperText={invalidRange ? t('pages.successionPlans.endBeforeStart') : undefined}
            />
          </FormRow>
          <FormNumberField
            name="reminder_days_before"
            control={control}
            label={t('pages.successionPlans.reminderDaysBefore')}
            min={0}
            step={1}
            suffix={t('pages.successionPlans.daysSuffix')}
            helperText={t('pages.successionPlans.reminderDaysBeforeHelper')}
          />
          <FormNumberField
            name="batch_duration_days"
            control={control}
            label={t('pages.successionPlans.batchDurationDays')}
            min={1}
            max={1095}
            step={1}
            suffix={t('pages.successionPlans.daysSuffix')}
            helperText={t('pages.successionPlans.batchDurationDaysHelper')}
          />

          <Alert
            severity={invalidRange ? 'error' : 'info'}
            sx={{ mt: 1, mb: 2 }}
            data-testid="batch-preview"
          >
            <AlertTitle>{t('pages.successionPlans.previewTitle')}</AlertTitle>
            <Box>
              {invalidRange
                ? t('pages.successionPlans.endBeforeStart')
                : t('pages.successionPlans.previewBatches', {
                    count: previewBatches,
                  })}
            </Box>
          </Alert>

          <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>
            {t('pages.successionPlans.sectionLocation')}
          </Typography>
          <FormRow>
            <FormSelectField
              name="site_key"
              control={control}
              label={t('entities.site')}
              options={[
                { value: '', label: '—' },
                ...sitesList.map((s) => ({ value: s.key, label: s.name })),
              ]}
            />
            {sitesLoad.error && (
              <OptionsLoadError onRetry={sitesLoad.reload} data-testid="succession-sites-load-error" />
            )}
            <LocationTreeSelect
              name="location_key"
              control={control}
              siteKey={siteKey}
              label={t('pages.successionPlans.location')}
            />
          </FormRow>

          <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1, mt: 2 }}>
            {t('pages.successionPlans.sectionNotes')}
          </Typography>
          <FormTextField
            name="notes"
            control={control}
            label={t('pages.successionPlans.notes')}
            multiline
            minRows={2}
            maxRows={4}
          />

          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 1 }}>
            * {t('common.required')}
          </Typography>

          <FormActions
            onCancel={onClose}
            loading={saving}
            saveLabel={isEdit ? t('common.save') : t('common.create')}
          />
        </Form>
      </DialogContent>
    </FormDialog>
  );
}
