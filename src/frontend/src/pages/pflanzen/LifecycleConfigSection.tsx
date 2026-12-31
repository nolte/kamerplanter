import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Chip from '@mui/material/Chip';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import Form from '@/components/form/Form';
import FormSelectField from '@/components/form/FormSelectField';
import FormNumberField from '@/components/form/FormNumberField';
import FormSwitchField from '@/components/form/FormSwitchField';
import FormActions from '@/components/form/FormActions';
import FormRow from '@/components/form/FormRow';
import ExpertiseFieldWrapper from '@/components/common/ExpertiseFieldWrapper';
import HelpTooltip from '@/components/common/HelpTooltip';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import { errorKey, getExistingEntry, isApiError } from '@/api/errors';
import GrowthPhaseListSection from './GrowthPhaseListSection';
import { useNotification } from '@/hooks/useNotification';
import { useApiError } from '@/hooks/useApiError';
import { useCanEditInstallationCatalogue } from '@/hooks/useCanEditInstallationCatalogue';
import * as phasesApi from '@/api/endpoints/phases';
import * as phaseSequenceApi from '@/api/endpoints/phaseSequences';
import type { LifecycleConfig, PhaseSequence, PhotoperiodType } from '@/api/types';
import { captureHandledError } from '@/observability/errorTracking';

/** Cycle-type enum values — mirrors CycleType in api/types.ts. */
const CYCLE_TYPES = ['annual', 'biennial', 'perennial'] as const;

/** Flowering-strategy enum values — mirrors FloweringStrategy in api/types.ts (REQ-003). */
const FLOWERING_STRATEGIES = ['monocarpic', 'polycarpic'] as const;

/** Growth-determinacy enum values — mirrors GrowthDeterminacy in api/types.ts (REQ-003 E4). */
const GROWTH_DETERMINACIES = ['determinate', 'indeterminate', 'semi_determinate'] as const;

/** #2857: `unspecified` (nobody classified the species) is the default, not `day_neutral` - that is a statement. */
const PHOTOPERIOD_TYPES = [
  'unspecified',
  'short_day',
  'long_day',
  'day_neutral',
] as const satisfies readonly PhotoperiodType[];

const schema = z.object({
  cycle_type: z.enum(CYCLE_TYPES),
  // Empty string = "no selection" from the MUI select; normalised to null on submit.
  cultivation_cycle_type: z.enum(CYCLE_TYPES).or(z.literal('')).nullable(),
  flowering_strategy: z.enum(FLOWERING_STRATEGIES).or(z.literal('')).nullable(),
  growth_determinacy: z.enum(GROWTH_DETERMINACIES).or(z.literal('')).nullable(),
  typical_lifespan_years: z.number().nullable(),
  dormancy_required: z.boolean(),
  vernalization_required: z.boolean(),
  vernalization_min_days: z.number().nullable(),
  photoperiod_type: z.enum(PHOTOPERIOD_TYPES),
  critical_day_length_hours: z.number().nullable(),
});

type FormData = z.infer<typeof schema>;

/** Spacing between form panels (UI-NFR-008 R-039: 24px) */
const PANEL_GAP = 4;

interface Props {
  speciesKey: string;
}

export default function LifecycleConfigSection({ speciesKey }: Props) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [lifecycle, setLifecycle] = useState<LifecycleConfig | null>(null);
  const [phaseSequence, setPhaseSequence] = useState<PhaseSequence | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [exists, setExists] = useState(false);
  // A failed read is shown with a retry; only a 404 means "no lifecycle yet" and offers
  // to create one (#3037 SCR-013) — a create after a failed read would add a duplicate.
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  // REQ-003 lifecycle configs are installation-wide: one record per species, read
  // by every tenant. `POST/PUT /species/{key}/lifecycle` carries
  // `require_platform_admin` since #1402 C, so for everyone else this form is a
  // read view — `disabled` on `useForm` turns every registered field off in one
  // place, which is what keeps a newly added field from staying editable here.
  const canEdit = useCanEditInstallationCatalogue();

  const {
    control,
    handleSubmit,
    reset,
    formState: { isDirty },
  } = useForm<FormData>({
    disabled: !canEdit,
    resolver: zodResolver(schema),
    defaultValues: {
      cycle_type: 'annual',
      cultivation_cycle_type: null,
      flowering_strategy: null,
      growth_determinacy: null,
      typical_lifespan_years: null,
      dormancy_required: false,
      vernalization_required: false,
      vernalization_min_days: null,
      photoperiod_type: 'unspecified',
      critical_day_length_hours: null,
    },
  });

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError(null);
    const psPromise = phaseSequenceApi
      .getSpeciesPhaseSequence(speciesKey)
      .then((ps) => {
        setPhaseSequence(ps);
        return ps;
      })
      .catch((err: unknown) => {
        // The endpoint answers null for 'no sequence'; a failure leaves the lifecycle config as the source.
        captureHandledError(err, { source: 'LifecycleConfigSection.phaseSequence' });
        setPhaseSequence(null);
        return null;
      });

    const lcPromise = phasesApi
      .getLifecycleConfig(speciesKey)
      .then((lc) => {
        if (cancelled) return;
        setLifecycle(lc);
        setExists(true);
        reset({
          cycle_type: lc.cycle_type,
          cultivation_cycle_type: lc.cultivation_cycle_type ?? null,
          flowering_strategy: lc.flowering_strategy ?? null,
          growth_determinacy: lc.growth_determinacy ?? null,
          typical_lifespan_years: lc.typical_lifespan_years,
          dormancy_required: lc.dormancy_required,
          vernalization_required: lc.vernalization_required,
          vernalization_min_days: lc.vernalization_min_days,
          photoperiod_type: lc.photoperiod_type,
          critical_day_length_hours: lc.critical_day_length_hours,
        });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setExists(false);
        if (isApiError(err) && err.statusCode === 404) return;
        captureHandledError(err, { source: 'LifecycleConfigSection.lifecycle' });
        setLoadError(errorKey(err, 'errors.loadFailed'));
      });

    Promise.all([psPromise, lcPromise]).finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [speciesKey, reset, attempt]);

  const onSubmit = async (data: FormData) => {
    try {
      setSaving(true);
      const payload = {
        ...data,
        cultivation_cycle_type: data.cultivation_cycle_type || null,
        flowering_strategy: data.flowering_strategy || null,
        growth_determinacy: data.growth_determinacy || null,
      };
      let result: LifecycleConfig;
      if (exists && lifecycle) {
        result = await phasesApi.updateLifecycleConfig(speciesKey, lifecycle.key, payload);
      } else {
        result = await phasesApi.createLifecycleConfig(speciesKey, payload);
        setExists(true);
      }
      setLifecycle(result);
      notification.success(t('common.save'));
    } catch (err) {
      if (getExistingEntry(err) === null) handleError(err);
      else notification.error(t('pages.lifecycle.alreadyExists'));
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingSkeleton variant="form" />;
  if (loadError) return <ErrorDisplay error={loadError} onRetry={() => setAttempt((n) => n + 1)} />;

  return (
    // The section marker scopes the E2E locator for this tab's own submit
    // button. Several `form-submit-button` testids coexist in the species
    // detail page's DOM -- the edit tab's inline form, this one, and the
    // growth-phase dialog -- so an unscoped lookup resolves to whichever comes
    // first in document order (#778 A5).
    <Box data-testid="lifecycle-config-section">
      <UnsavedChangesGuard dirty={isDirty} />
      {!canEdit && (
        <Alert severity="info" sx={{ mb: 2 }} data-testid="lifecycle-readonly-notice">
          {t('pages.lifecycle.installationWideReadOnly')}
        </Alert>
      )}
      <Form
        onSubmit={handleSubmit(onSubmit)}
        sx={{ maxWidth: 1280, display: 'flex', flexDirection: 'column', gap: PANEL_GAP }}
      >
        {/* ── Panel 1: Lebenszyklus ── */}
        {/* UI-NFR-008 R-037/R-038: Card panel with h6 heading */}
        <Card variant="outlined">
          <CardContent
            component="fieldset"
            sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}
          >
            <Typography component="legend" variant="h6" sx={{ pt: 1.5, mb: 2 }}>
              {t('pages.lifecycle.title')}
            </Typography>
            <FormRow>
              <FormSelectField
                name="cycle_type"
                control={control}
                label={t('pages.lifecycle.cycleType')}
                helperText={t('pages.lifecycle.cycleTypeHelper')}
                options={CYCLE_TYPES.map((v) => ({
                  value: v,
                  label: t(`enums.cycleType.${v}`),
                }))}
              />
              <FormNumberField
                name="typical_lifespan_years"
                control={control}
                label={t('pages.lifecycle.lifespanYears')}
                min={1}
                helperText={t('pages.lifecycle.lifespanYearsHelper')}
              />
            </FormRow>
            {/* Phase A: botanical lifespan (cycle_type) vs. how the species is grown
              (cultivation_cycle_type, intermediate) and its reproductive strategy
              (flowering_strategy, expert) — REQ-003. Empty select → null on submit. */}
            <FormRow>
              <ExpertiseFieldWrapper minLevel="intermediate">
                <FormSelectField
                  name="cultivation_cycle_type"
                  control={control}
                  label={t('pages.lifecycle.cultivationCycleType')}
                  helperText={t('pages.lifecycle.cultivationCycleTypeHelper')}
                  options={[
                    { value: '', label: '—' },
                    ...CYCLE_TYPES.map((v) => ({
                      value: v,
                      label: t(`enums.cycleType.${v}`),
                    })),
                  ]}
                />
              </ExpertiseFieldWrapper>
              <ExpertiseFieldWrapper minLevel="expert">
                <FormSelectField
                  name="flowering_strategy"
                  control={control}
                  label={t('pages.lifecycle.floweringStrategy')}
                  helperText={t('pages.lifecycle.floweringStrategyHelper')}
                  options={[
                    { value: '', label: '—' },
                    ...FLOWERING_STRATEGIES.map((v) => ({
                      value: v,
                      label: t(`enums.floweringStrategy.${v}`),
                    })),
                  ]}
                />
              </ExpertiseFieldWrapper>
            </FormRow>
            {/* Derived read-only flag (WP-3): botanically non-annual but cultivated as
              an annual (tender perennial). Computed server-side; reflects the last
              persisted state, so it may lag unsaved edits to the cycle selects.
              Placed directly below cycle_type/cultivation_cycle_type since the flag
              is derived from a mismatch between those two fields. */}
            {lifecycle?.grown_as_annual && (
              <Box sx={{ mt: 1 }}>
                <Tooltip title={t('pages.lifecycle.grownAsAnnualHelper')}>
                  {/* tabIndex makes the (non-interactive) Chip keyboard-focusable so the
                    tooltip is reachable via Tab, not just hover/touch (UI-NFR-002). */}
                  <Chip
                    label={t('pages.lifecycle.grownAsAnnual')}
                    color="info"
                    variant="outlined"
                    size="small"
                    tabIndex={0}
                  />
                </Tooltip>
              </Box>
            )}
            {/* Growth determinacy (REQ-003 E4) — orthogonal to lifespan/flowering.
              Determinate species follow a linear path to a terminal phase; indeterminate
              species stay in a stable productive phase with concurrent veg/flower/fruit. */}
            <FormRow>
              <ExpertiseFieldWrapper minLevel="expert">
                <FormSelectField
                  name="growth_determinacy"
                  control={control}
                  label={t('pages.lifecycle.growthDeterminacy')}
                  helperText={t('pages.lifecycle.growthDeterminacyHelper')}
                  options={[
                    { value: '', label: '—' },
                    ...GROWTH_DETERMINACIES.map((v) => ({
                      value: v,
                      label: t(`enums.growthDeterminacy.${v}`),
                    })),
                  ]}
                />
              </ExpertiseFieldWrapper>
            </FormRow>
          </CardContent>
        </Card>

        {/* ── Panel 2: Photoperiode ── */}
        <Card variant="outlined">
          <CardContent
            component="fieldset"
            sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}
          >
            <Box
              component="legend"
              sx={{ display: 'flex', alignItems: 'center', gap: 0.5, pt: 1.5, mb: 2 }}
            >
              <Typography variant="h6">{t('pages.lifecycle.sectionPhotoperiod')}</Typography>
              <HelpTooltip term="photoperiod" iconOnly />
            </Box>
            <FormRow>
              <FormSelectField
                name="photoperiod_type"
                control={control}
                label={t('pages.lifecycle.photoperiodType')}
                options={PHOTOPERIOD_TYPES.map((v) => ({
                  value: v,
                  label: t(`enums.photoperiodType.${v}`),
                }))}
                helperText={t('pages.lifecycle.photoperiodTypeHelper')}
              />
              <FormNumberField
                name="critical_day_length_hours"
                control={control}
                label={t('pages.lifecycle.criticalDayLength')}
                min={0}
                max={24}
                step={0.5}
                helperText={t('pages.lifecycle.criticalDayLengthHelper')}
              />
            </FormRow>
          </CardContent>
        </Card>

        {/* ── Panel 3: Dormanz & Vernalisation ── */}
        <Card variant="outlined">
          <CardContent
            component="fieldset"
            sx={{ border: 'none', p: 0, m: 0, '&:last-child': { pb: 2 }, px: 2, pt: 2 }}
          >
            <Typography component="legend" variant="h6" sx={{ pt: 1.5, mb: 2 }}>
              {t('pages.lifecycle.sectionDormancy')}
            </Typography>
            <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.5 }}>
              <FormSwitchField
                name="dormancy_required"
                control={control}
                label={t('pages.lifecycle.dormancy')}
                helperText={t('pages.lifecycle.dormancyHelper')}
              />
              <HelpTooltip term="dormancy" iconOnly />
            </Box>
            <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 0.5 }}>
              <FormSwitchField
                name="vernalization_required"
                control={control}
                label={t('pages.lifecycle.vernalization')}
                helperText={t('pages.lifecycle.vernalizationHelper')}
              />
              <HelpTooltip term="vernalization" iconOnly />
            </Box>
            <FormNumberField
              name="vernalization_min_days"
              control={control}
              label={t('pages.lifecycle.vernalizationDays')}
              min={1}
              helperText={t('pages.lifecycle.vernalizationDaysHelper')}
            />
          </CardContent>
        </Card>

        {canEdit && (
          <FormActions
            onCancel={() => reset()}
            loading={saving}
            saveLabel={exists ? t('common.save') : t('common.create')}
          />
        )}
      </Form>

      {lifecycle && (
        <GrowthPhaseListSection
          lifecycleKey={lifecycle.key}
          phaseSequenceKey={lifecycle.phase_sequence_key ?? phaseSequence?.key}
          phaseSequenceName={phaseSequence?.display_name || phaseSequence?.name}
          speciesKey={speciesKey}
        />
      )}
    </Box>
  );
}
