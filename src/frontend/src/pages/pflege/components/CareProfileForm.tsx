import { useState, useCallback, useEffect, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import Slider from '@mui/material/Slider';
import Switch from '@mui/material/Switch';
import FormControlLabel from '@mui/material/FormControlLabel';
import FormControl from '@mui/material/FormControl';
import FormHelperText from '@mui/material/FormHelperText';
import InputLabel from '@mui/material/InputLabel';
import Select from '@mui/material/Select';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import Accordion from '@mui/material/Accordion';
import AccordionSummary from '@mui/material/AccordionSummary';
import AccordionDetails from '@mui/material/AccordionDetails';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Chip from '@mui/material/Chip';
import Collapse from '@mui/material/Collapse';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import OpacityIcon from '@mui/icons-material/Opacity';
import YardIcon from '@mui/icons-material/Yard';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import BugReportIcon from '@mui/icons-material/BugReport';
import WaterDropIcon from '@mui/icons-material/WaterDrop';
import PlaceIcon from '@mui/icons-material/Place';
import type { CareProfile, CareConfirmation, CareStyleType, WateringMethod } from '@/api/types';
import * as careApi from '@/api/endpoints/careReminders';
import { useNotification } from '@/hooks/useNotification';
import { useApiError } from '@/hooks/useApiError';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import { formatDate } from '@/utils/formatting';

// Every CareStyleType the backend can generate, in the enum's own order. It held
// only the nine houseplant styles until #1505: a plant the backend had given an
// outdoor style opened this form with a Select whose value matched no MenuItem,
// so the field rendered empty and saving silently replaced the style.
const CARE_STYLES: CareStyleType[] = [
  'tropical',
  'succulent',
  'orchid',
  'calathea',
  'herb_tropical',
  'mediterranean',
  'fern',
  'cactus',
  'outdoor_annual_veg',
  'outdoor_annual_ornamental',
  'outdoor_perennial',
  'fruit_tree',
  'berry_shrub',
  'rose',
  'frost_tender_tuber',
  'frost_tender_container',
  'winter_vegetable',
  'spring_bulb',
  'bromeliad',
  'aquatic',
  'custom',
];

const WATERING_METHODS: WateringMethod[] = [
  'soak',
  'drench_and_drain',
  'top_water',
  'bottom_water',
];

/**
 * The interval the form starts from: the one in force, so it never shows a value the reminders do not use (#3465).
 * In a rest phase that is the interval of the rest; the form then shows the stored one, which counts afterwards.
 */
function shownWateringInterval(profile: CareProfile): number {
  return profile.effective_watering_interval_source === 'rest'
    ? profile.watering_interval_days
    : (profile.effective_watering_interval_days ?? profile.watering_interval_days);
}

/** The limits the API accepts, by the test id of the control. The typed field checks against them. */
const INTERVAL_LIMITS: Record<string, [min: number, max: number]> = {
  'watering-interval-slider': [1, 90],
  'fertilizing-interval-slider': [7, 90],
  'repotting-interval-slider': [6, 60],
  'pest-check-interval-slider': [3, 90],
  'humidity-interval-slider': [3, 90],
};

function isAllowedInterval(testId: string, text: string): boolean {
  const [min, max] = INTERVAL_LIMITS[testId];
  const days = Number(text);
  return text.trim() !== '' && Number.isInteger(days) && days >= min && days <= max;
}

const MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];

export interface CareProfileFormProps {
  /** The profile whose editable fields seed the form state. */
  profile: CareProfile;
  /** Invoked with the saved (or reset) profile so the host refreshes its state. */
  onUpdated: (profile: CareProfile) => void;
  /**
   * Invoked after a successful save or reset. In the dialog wrapper this closes
   * the modal; inline (embedded) hosts typically leave it undefined so the form
   * stays open for further editing.
   */
  onDone?: () => void;
  /**
   * When provided, an explicit "Cancel" action is rendered (dialog usage). Omit
   * it for the always-editable inline placement.
   */
  onCancel?: () => void;
  /**
   * Renders the form for an inline (non-modal) placement: a top divider is added
   * above the action row so it reads as part of the surrounding page section, an
   * unsaved-changes hint appears next to the actions once the form is dirty, and
   * in-app navigation away from the page is guarded while changes are pending
   * (there is no modal boundary here to force a save/discard decision).
   */
  embedded?: boolean;
}

/**
 * A single task-type row: toggle + icon + label + interval control.
 * When the toggle is off, the interval control is hidden.
 */
function TaskTypeRow({
  icon,
  label,
  enabled,
  onToggle,
  children,
  testId,
}: {
  icon: React.ReactNode;
  label: string;
  enabled: boolean;
  onToggle: (enabled: boolean) => void;
  children?: React.ReactNode;
  testId: string;
}) {
  return (
    <Box
      sx={{
        border: 1,
        borderColor: enabled ? 'primary.main' : 'divider',
        borderRadius: 1,
        p: 1.5,
        bgcolor: enabled ? 'action.hover' : 'transparent',
        transition: 'all 0.15s',
      }}
    >
      <FormControlLabel
        control={
          <Switch
            checked={enabled}
            onChange={(e) => onToggle(e.target.checked)}
            data-testid={testId}
          />
        }
        label={
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            {icon}
            <Typography variant="body2" sx={{ fontWeight: enabled ? 600 : 400 }}>
              {label}
            </Typography>
          </Box>
        }
        sx={{ m: 0, width: '100%' }}
      />
      <Collapse in={enabled}>
        {children && <Box sx={{ pl: 6, pt: 1 }}>{children}</Box>}
      </Collapse>
    </Box>
  );
}

/**
 * The editable body of a plant's care profile. Extracted from
 * ``CareProfileEditDialog`` (#577) so the same form can be rendered inline on the
 * plant-instance Care tab as well as inside the dialog reused by the care
 * dashboard and task-queue list views.
 */
export default function CareProfileForm({
  profile,
  onUpdated,
  onDone,
  onCancel,
  embedded = false,
}: CareProfileFormProps) {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [submitting, setSubmitting] = useState(false);
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);

  const [careStyle, setCareStyle] = useState<CareStyleType>(profile.care_style);
  const [wateringInterval, setWateringInterval] = useState(() => shownWateringInterval(profile));
  const [ownWateringInterval, setOwnWateringInterval] = useState(
    profile.watering_interval_source === 'user',
  );
  const [wateringMethod, setWateringMethod] = useState<WateringMethod>(
    profile.watering_method,
  );
  const [fertilizingInterval, setFertilizingInterval] = useState(
    profile.fertilizing_interval_days,
  );
  const [repottingInterval, setRepottingInterval] = useState(
    profile.repotting_interval_months,
  );
  const [pestCheckInterval, setPestCheckInterval] = useState(
    profile.pest_check_interval_days,
  );
  const [adaptiveLearning, setAdaptiveLearning] = useState(
    profile.adaptive_learning_enabled,
  );
  const [autoCreateWateringTask, setAutoCreateWateringTask] = useState(
    profile.auto_create_watering_task,
  );
  const [autoCreateFertilizingTask, setAutoCreateFertilizingTask] = useState(
    profile.auto_create_fertilizing_task,
  );
  const [autoCreateRepottingTask, setAutoCreateRepottingTask] = useState(
    profile.auto_create_repotting_task,
  );
  const [autoCreatePestCheckTask, setAutoCreatePestCheckTask] = useState(
    profile.auto_create_pest_check_task,
  );
  const [humidityCheckEnabled, setHumidityCheckEnabled] = useState(
    profile.humidity_check_enabled,
  );
  const [humidityCheckInterval, setHumidityCheckInterval] = useState(
    profile.humidity_check_interval_days,
  );
  const [notes, setNotes] = useState(profile.notes ?? '');
  // What stands in a typed interval field while it is no interval (empty, out of range), by test id. The value above
  // keeps the last valid one, so such an input is never stored (#3465).
  const [invalidIntervals, setInvalidIntervals] = useState<Record<string, string>>({});

  const [winterWateringMultiplier, setWinterWateringMultiplier] = useState(
    profile.winter_watering_multiplier ?? 1.0,
  );
  const [waterQualityHint, setWaterQualityHint] = useState(
    profile.water_quality_hint ?? '',
  );
  const [fertilizingActiveMonths, setFertilizingActiveMonths] = useState<number[]>(
    profile.fertilizing_active_months ?? [3, 4, 5, 6, 7, 8, 9],
  );
  const [locationCheckEnabled, setLocationCheckEnabled] = useState(
    profile.location_check_enabled ?? false,
  );
  const [locationCheckMonths, setLocationCheckMonths] = useState<number[]>(
    profile.location_check_months ?? [],
  );

  // Confirmation history
  const [history, setHistory] = useState<CareConfirmation[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  // Current form values as the save payload shape. Also doubles as the dirty-
  // check snapshot below (UI-NFR-008 R-006): comparing this against the
  // profile-derived baseline tells the always-editable inline placement
  // whether there are unsaved changes to warn about.
  const formValues = useMemo(
    () => ({
      care_style: careStyle,
      ...(ownWateringInterval
        ? { watering_interval_days: wateringInterval, use_own_watering_interval: true }
        : { use_own_watering_interval: false }),
      watering_method: wateringMethod,
      fertilizing_interval_days: fertilizingInterval,
      repotting_interval_months: repottingInterval,
      pest_check_interval_days: pestCheckInterval,
      adaptive_learning_enabled: adaptiveLearning,
      auto_create_watering_task: autoCreateWateringTask,
      auto_create_fertilizing_task: autoCreateFertilizingTask,
      auto_create_repotting_task: autoCreateRepottingTask,
      auto_create_pest_check_task: autoCreatePestCheckTask,
      humidity_check_enabled: humidityCheckEnabled,
      humidity_check_interval_days: humidityCheckInterval,
      notes: notes || null,
      winter_watering_multiplier: winterWateringMultiplier,
      water_quality_hint: waterQualityHint || null,
      fertilizing_active_months: fertilizingActiveMonths,
      location_check_enabled: locationCheckEnabled,
      location_check_months: locationCheckMonths,
    }),
    [
      careStyle,
      wateringInterval,
      ownWateringInterval,
      wateringMethod,
      fertilizingInterval,
      repottingInterval,
      pestCheckInterval,
      adaptiveLearning,
      autoCreateWateringTask,
      autoCreateFertilizingTask,
      autoCreateRepottingTask,
      autoCreatePestCheckTask,
      humidityCheckEnabled,
      humidityCheckInterval,
      notes,
      winterWateringMultiplier,
      waterQualityHint,
      fertilizingActiveMonths,
      locationCheckEnabled,
      locationCheckMonths,
    ],
  );

  const baselineValues = useMemo(
    () => ({
      care_style: profile.care_style,
      ...(profile.watering_interval_source === 'user'
        ? { watering_interval_days: shownWateringInterval(profile), use_own_watering_interval: true }
        : { use_own_watering_interval: false }),
      watering_method: profile.watering_method,
      fertilizing_interval_days: profile.fertilizing_interval_days,
      repotting_interval_months: profile.repotting_interval_months,
      pest_check_interval_days: profile.pest_check_interval_days,
      adaptive_learning_enabled: profile.adaptive_learning_enabled,
      auto_create_watering_task: profile.auto_create_watering_task,
      auto_create_fertilizing_task: profile.auto_create_fertilizing_task,
      auto_create_repotting_task: profile.auto_create_repotting_task,
      auto_create_pest_check_task: profile.auto_create_pest_check_task,
      humidity_check_enabled: profile.humidity_check_enabled,
      humidity_check_interval_days: profile.humidity_check_interval_days,
      notes: profile.notes ?? null,
      winter_watering_multiplier: profile.winter_watering_multiplier ?? 1.0,
      water_quality_hint: profile.water_quality_hint ?? null,
      fertilizing_active_months: profile.fertilizing_active_months ?? [3, 4, 5, 6, 7, 8, 9],
      location_check_enabled: profile.location_check_enabled ?? false,
      location_check_months: profile.location_check_months ?? [],
    }),
    [profile],
  );

  const isCustom = careStyle === 'custom';
  // The fields on screen that block saving; a switched-off row hides its field.
  const blockingField = useMemo(() => {
    if (!isCustom) return undefined;
    const shown: Record<string, boolean> = {
      'watering-interval-slider': autoCreateWateringTask,
      'fertilizing-interval-slider': autoCreateFertilizingTask,
      'repotting-interval-slider': autoCreateRepottingTask,
      'pest-check-interval-slider': autoCreatePestCheckTask,
      'humidity-interval-slider': humidityCheckEnabled,
    };
    return Object.keys(shown).find((testId) => shown[testId] && testId in invalidIntervals);
  }, [
    isCustom,
    invalidIntervals,
    autoCreateWateringTask,
    autoCreateFertilizingTask,
    autoCreateRepottingTask,
    autoCreatePestCheckTask,
    humidityCheckEnabled,
  ]);

  const isDirty = useMemo(
    () => blockingField !== undefined || JSON.stringify(formValues) !== JSON.stringify(baselineValues),
    [blockingField, formValues, baselineValues],
  );

  // Re-seed the form whenever a different profile object arrives. In the dialog
  // this happens on each open (fresh mount); inline it happens after a save/reset
  // hands back the refreshed profile — both cases must reflect the latest values.
  useEffect(() => {
    setCareStyle(profile.care_style);
    setWateringInterval(shownWateringInterval(profile));
    setOwnWateringInterval(profile.watering_interval_source === 'user');
    setWateringMethod(profile.watering_method);
    setFertilizingInterval(profile.fertilizing_interval_days);
    setRepottingInterval(profile.repotting_interval_months);
    setPestCheckInterval(profile.pest_check_interval_days);
    setAdaptiveLearning(profile.adaptive_learning_enabled);
    setAutoCreateWateringTask(profile.auto_create_watering_task);
    setAutoCreateFertilizingTask(profile.auto_create_fertilizing_task);
    setAutoCreateRepottingTask(profile.auto_create_repotting_task);
    setAutoCreatePestCheckTask(profile.auto_create_pest_check_task);
    setHumidityCheckEnabled(profile.humidity_check_enabled);
    setHumidityCheckInterval(profile.humidity_check_interval_days);
    setNotes(profile.notes ?? '');
    setWinterWateringMultiplier(profile.winter_watering_multiplier ?? 1.0);
    setWaterQualityHint(profile.water_quality_hint ?? '');
    setFertilizingActiveMonths(profile.fertilizing_active_months ?? [3, 4, 5, 6, 7, 8, 9]);
    setLocationCheckEnabled(profile.location_check_enabled ?? false);
    setLocationCheckMonths(profile.location_check_months ?? []);
    setInvalidIntervals({});
    setHistory([]);
  }, [profile]);

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const data = await careApi.getHistory(profile.plant_key);
      setHistory(data);
    } catch (err) {
      handleError(err);
    } finally {
      setHistoryLoading(false);
    }
  }, [profile.plant_key, handleError]);

  const handleSave = useCallback(async () => {
    if (blockingField) {
      document.getElementById(`${blockingField}-input`)?.focus();
      return;
    }
    try {
      setSubmitting(true);
      const updated = await careApi.updateProfile(profile.plant_key, formValues);
      notification.success(t('common.save'));
      onUpdated(updated);
      onDone?.();
    } catch (err) {
      handleError(err);
    } finally {
      setSubmitting(false);
    }
  }, [blockingField, formValues, profile.plant_key, notification, handleError, onUpdated, onDone, t]);

  // The Reset action discards every customization on the profile — it is now
  // reached directly from the always-visible inline placement (no longer
  // gated behind an explicit "Edit" click into a modal), so an accidental tap
  // is more likely than before. A confirmation step (UI-NFR-008 R-029) guards
  // against that; the actual API call only fires from `confirmReset`.
  const confirmReset = useCallback(async () => {
    try {
      setSubmitting(true);
      const reset = await careApi.resetProfile(profile.plant_key);
      notification.success(t('pages.pflege.profileReset'));
      setResetConfirmOpen(false);
      onUpdated(reset);
      onDone?.();
    } catch (err) {
      handleError(err);
    } finally {
      setSubmitting(false);
    }
  }, [profile.plant_key, notification, handleError, onUpdated, onDone, t]);

  const handleMonthToggle = (
    _: React.MouseEvent<HTMLElement>,
    newMonths: number[],
    setter: (months: number[]) => void,
  ) => {
    setter(newMonths);
  };

  const intervalSlider = (
    value: number,
    onChange: (v: number) => void,
    min: number,
    max: number,
    marks: { value: number; label: string }[],
    unit: string,
    // Also used as the visible label of the "custom" numeric fallback field
    // and as the Slider's aria-label — neither had an accessible name before
    // (UI-NFR-002): the slider only exposed value/min/max to assistive tech,
    // with no indication of *what* it controls.
    ariaLabel: string,
    testId: string,
  ) =>
    isCustom ? (
      <TextField
        type="number"
        size="small"
        label={ariaLabel}
        id={`${testId}-input`}
        value={invalidIntervals[testId] ?? value}
        onChange={(e) => {
          const text = e.target.value;
          const allowed = isAllowedInterval(testId, text);
          setInvalidIntervals(({ [testId]: _previous, ...others }) =>
            allowed ? others : { ...others, [testId]: text },
          );
          if (allowed) onChange(Number(text));
        }}
        error={testId in invalidIntervals}
        helperText={
          testId in invalidIntervals
            ? t('pages.pflege.intervalOutOfRange', {
                min: INTERVAL_LIMITS[testId][0],
                max: INTERVAL_LIMITS[testId][1],
              })
            : undefined
        }
        slotProps={{ htmlInput: { min: INTERVAL_LIMITS[testId][0], max: INTERVAL_LIMITS[testId][1] } }}
        sx={{ width: '100%', maxWidth: 280 }}
        data-testid={testId}
      />
    ) : (
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, width: '100%' }}>
        <Slider
          value={value}
          onChange={(_, val) => onChange(val as number)}
          min={min}
          max={max}
          step={1}
          marks={marks}
          valueLabelDisplay="auto"
          aria-label={ariaLabel}
          data-testid={testId}
          sx={{ flex: 1 }}
        />
        <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: 'nowrap', minWidth: 50, textAlign: 'right' }}>
          {value} {unit}
        </Typography>
      </Box>
    );

  return (
    <Box
      data-testid="care-profile-form"
      sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: embedded ? 0 : 1 }}
    >

      {/* ── Section 1: Care style base ── */}
      <FormControl fullWidth size="small">
        <InputLabel id="care-style-label">{t('pages.pflege.careStyle')}</InputLabel>
        <Select
          labelId="care-style-label"
          value={careStyle}
          label={t('pages.pflege.careStyle')}
          onChange={(e) => setCareStyle(e.target.value as CareStyleType)}
          data-testid="care-style-select"
        >
          {CARE_STYLES.map((style) => (
            <MenuItem key={style} value={style}>
              {t(`enums.careStyle.${style}`)}
            </MenuItem>
          ))}
        </Select>
        <FormHelperText>{t('pages.pflege.careStyleHelper')}</FormHelperText>
      </FormControl>

      {/* ── Section 2: Task types — each as a card with toggle + inline interval ── */}
      <Typography variant="subtitle2" color="text.secondary">
        {t('pages.pflege.sectionTaskGeneration')}
      </Typography>

      {/* Watering */}
      <TaskTypeRow
        icon={<OpacityIcon fontSize="small" color="primary" />}
        label={t('enums.reminderType.watering')}
        enabled={autoCreateWateringTask}
        onToggle={setAutoCreateWateringTask}
        testId="auto-create-watering-task-switch"
      >
        <FormControl size="small" sx={{ minWidth: 160, mb: 1 }}>
          <InputLabel id="watering-method-label">
            {t('pages.pflege.wateringMethodLabel')}
          </InputLabel>
          <Select
            labelId="watering-method-label"
            value={wateringMethod}
            label={t('pages.pflege.wateringMethodLabel')}
            onChange={(e) => setWateringMethod(e.target.value as WateringMethod)}
            data-testid="watering-method-select"
          >
            {WATERING_METHODS.map((method) => (
              <MenuItem key={method} value={method}>
                {t(`enums.wateringMethod.${method}`)}
              </MenuItem>
            ))}
          </Select>
        </FormControl>
        {intervalSlider(
          wateringInterval,
          (days) => {
            setWateringInterval(days);
            setOwnWateringInterval(true);
          },
          1, Math.max(30, shownWateringInterval(profile)),
          [{ value: 1, label: '1' }, { value: 7, label: '7' }, { value: 14, label: '14' }, { value: 30, label: '30' }],
          t('common.days'), t('pages.pflege.wateringInterval'), 'watering-interval-slider',
        )}
        {profile.effective_watering_interval_source && (
          <Typography variant="caption" color="text.secondary" component="p" data-testid="watering-interval-in-force">
            {profile.watering_interval_source === 'user' && !ownWateringInterval
              ? t('pages.pflege.generatedIntervalAfterSaving')
              : t(
                  profile.watered_by_nutrient_plan
                    ? 'pages.pflege.wateringIntervalWithoutPlan'
                    : 'pages.pflege.wateringIntervalInForce',
                  {
                    count: profile.effective_watering_interval_days,
                    source: t(`pages.pflege.wateringIntervalSource.${profile.effective_watering_interval_source}`),
                  },
                )}
          </Typography>
        )}
        <FormControlLabel
          control={
            <Switch
              checked={ownWateringInterval}
              onChange={(e) => {
                setOwnWateringInterval(e.target.checked);
                if (e.target.checked) return;
                setWateringInterval(shownWateringInterval(profile));
                setInvalidIntervals(({ 'watering-interval-slider': _dropped, ...others }) => others);
              }}
              slotProps={{ input: { 'aria-describedby': 'own-watering-interval-helper' } }}
              data-testid="own-watering-interval-switch"
            />
          }
          label={t('pages.pflege.ownWateringInterval')}
        />
        <FormHelperText id="own-watering-interval-helper" sx={{ mt: 0 }}>
          {t(
            ownWateringInterval
              ? 'pages.pflege.ownWateringIntervalOnHelper'
              : 'pages.pflege.ownWateringIntervalOffHelper',
          )}
        </FormHelperText>
      </TaskTypeRow>

      {/* Fertilizing */}
      <TaskTypeRow
        icon={<YardIcon fontSize="small" color="success" />}
        label={t('enums.reminderType.fertilizing')}
        enabled={autoCreateFertilizingTask}
        onToggle={setAutoCreateFertilizingTask}
        testId="auto-create-fertilizing-task-switch"
      >
        {intervalSlider(
          fertilizingInterval, setFertilizingInterval, 7, 90,
          [{ value: 7, label: '7' }, { value: 14, label: '14' }, { value: 30, label: '30' }, { value: 90, label: '90' }],
          t('common.days'), t('pages.pflege.fertilizingInterval'), 'fertilizing-interval-slider',
        )}
        <Box sx={{ mt: 1 }}>
          <Typography variant="caption" color="text.secondary" gutterBottom>
            {t('pages.pflege.fertilizingActiveMonths')}
          </Typography>
          <ToggleButtonGroup
            value={fertilizingActiveMonths}
            onChange={(e, newMonths: number[]) =>
              handleMonthToggle(e, newMonths, setFertilizingActiveMonths)
            }
            size="small"
            sx={{ flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}
            aria-label={t('pages.pflege.fertilizingActiveMonths')}
            data-testid="fertilizing-active-months"
          >
            {MONTHS.map((month) => (
              <ToggleButton
                key={month}
                value={month}
                sx={{ flexDirection: 'column', lineHeight: 1.1, minWidth: 44, px: 1, py: 0.25 }}
                data-testid={`fertilizing-month-${month}`}
              >
                <Box component="span">{t(`pages.species.months.${month}`)}</Box>
                <Typography component="span" variant="caption" color="text.secondary" sx={{ lineHeight: 1 }}>
                  {month}
                </Typography>
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </Box>
      </TaskTypeRow>

      {/* Repotting */}
      <TaskTypeRow
        icon={<SwapHorizIcon fontSize="small" color="warning" />}
        label={t('enums.reminderType.repotting')}
        enabled={autoCreateRepottingTask}
        onToggle={setAutoCreateRepottingTask}
        testId="auto-create-repotting-task-switch"
      >
        {intervalSlider(
          repottingInterval, setRepottingInterval, 3, 36,
          [{ value: 3, label: '3' }, { value: 12, label: '12' }, { value: 24, label: '24' }, { value: 36, label: '36' }],
          t('common.months_unit'), t('pages.pflege.repottingInterval'), 'repotting-interval-slider',
        )}
      </TaskTypeRow>

      {/* Pest check */}
      <TaskTypeRow
        icon={<BugReportIcon fontSize="small" color="error" />}
        label={t('enums.reminderType.pest_check')}
        enabled={autoCreatePestCheckTask}
        onToggle={setAutoCreatePestCheckTask}
        testId="auto-create-pest-check-task-switch"
      >
        {intervalSlider(
          pestCheckInterval, setPestCheckInterval, 3, 30,
          [{ value: 3, label: '3' }, { value: 7, label: '7' }, { value: 14, label: '14' }, { value: 30, label: '30' }],
          t('common.days'), t('pages.pflege.pestCheckInterval'), 'pest-check-interval-slider',
        )}
      </TaskTypeRow>

      {/* Humidity check */}
      <TaskTypeRow
        icon={<WaterDropIcon fontSize="small" sx={{ color: 'info.main' }} />}
        label={t('pages.pflege.humidityCheck')}
        enabled={humidityCheckEnabled}
        onToggle={setHumidityCheckEnabled}
        testId="humidity-check-switch"
      >
        {intervalSlider(
          humidityCheckInterval, setHumidityCheckInterval, 1, 14,
          [{ value: 1, label: '1' }, { value: 7, label: '7' }, { value: 14, label: '14' }],
          t('common.days'), t('pages.pflege.humidityCheckInterval'), 'humidity-interval-slider',
        )}
      </TaskTypeRow>

      {/* Location check */}
      <TaskTypeRow
        icon={<PlaceIcon fontSize="small" sx={{ color: 'secondary.main' }} />}
        label={t('pages.pflege.locationCheck')}
        enabled={locationCheckEnabled}
        onToggle={setLocationCheckEnabled}
        testId="location-check-switch"
      >
        <Typography variant="caption" color="text.secondary">
          {t('pages.pflege.locationCheckMonths')}
        </Typography>
        <ToggleButtonGroup
          value={locationCheckMonths}
          onChange={(e, newMonths: number[]) =>
            handleMonthToggle(e, newMonths, setLocationCheckMonths)
          }
          size="small"
          sx={{ flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}
          aria-label={t('pages.pflege.locationCheckMonths')}
          data-testid="location-check-months"
        >
          {MONTHS.map((month) => (
            <ToggleButton
              key={month}
              value={month}
              sx={{ flexDirection: 'column', lineHeight: 1.1, minWidth: 44, px: 1, py: 0.25 }}
              data-testid={`location-month-${month}`}
            >
              <Box component="span">{t(`pages.species.months.${month}`)}</Box>
              <Typography component="span" variant="caption" color="text.secondary" sx={{ lineHeight: 1 }}>
                {month}
              </Typography>
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      </TaskTypeRow>

      {/* ── Section 3: Advanced (collapsed by default) ── */}
      <Accordion disableGutters elevation={0} sx={{ border: 1, borderColor: 'divider', borderRadius: 1, '&::before': { display: 'none' } }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="subtitle2" color="text.secondary">
            {t('pages.pflege.sectionAdvanced')}
          </Typography>
        </AccordionSummary>
        <AccordionDetails sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <TextField
            label={t('pages.pflege.winterWateringMultiplier')}
            type="number"
            size="small"
            value={winterWateringMultiplier}
            onChange={(e) => setWinterWateringMultiplier(Number(e.target.value))}
            slotProps={{ htmlInput: { min: 0.1, max: 3.0, step: 0.1 } }}
            fullWidth
            helperText={t('pages.pflege.winterWateringMultiplierHelper')}
            data-testid="winter-watering-multiplier-field"
          />
          <TextField
            label={t('pages.pflege.waterQualityHint')}
            size="small"
            value={waterQualityHint}
            onChange={(e) => setWaterQualityHint(e.target.value)}
            fullWidth
            data-testid="water-quality-hint-field"
          />
          <FormControlLabel
            control={
              <Switch
                checked={adaptiveLearning}
                onChange={(e) => setAdaptiveLearning(e.target.checked)}
                data-testid="adaptive-learning-switch"
              />
            }
            label={t('pages.pflege.adaptiveLearning')}
          />
          {/* Learned intervals (read-only) */}
          {(profile.watering_interval_learned != null || profile.fertilizing_interval_learned != null) && (
            <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap' }}>
              {profile.watering_interval_learned != null && (
                <Chip
                  size="small"
                  variant="outlined"
                  label={`${t('pages.pflege.wateringIntervalLearned')}: ${profile.watering_interval_learned} ${t('common.days')}`}
                  data-testid="watering-learned"
                />
              )}
              {profile.fertilizing_interval_learned != null && (
                <Chip
                  size="small"
                  variant="outlined"
                  label={`${t('pages.pflege.fertilizingIntervalLearned')}: ${profile.fertilizing_interval_learned} ${t('common.days')}`}
                  data-testid="fertilizing-learned"
                />
              )}
            </Box>
          )}
          <TextField
            label={t('pages.pflege.notes')}
            multiline
            rows={3}
            size="small"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            helperText={t('common.optional')}
            data-testid="care-notes-field"
          />
        </AccordionDetails>
      </Accordion>

      {/* ── Section 4: Confirmation history ── */}
      <Accordion disableGutters elevation={0} sx={{ border: 1, borderColor: 'divider', borderRadius: 1, '&::before': { display: 'none' } }} onChange={(_, expanded) => { if (expanded && history.length === 0) loadHistory(); }}>
        <AccordionSummary expandIcon={<ExpandMoreIcon />}>
          <Typography variant="subtitle2" color="text.secondary">
            {t('pages.pflege.confirmationHistory')}
          </Typography>
        </AccordionSummary>
        <AccordionDetails>
          {historyLoading ? (
            <CircularProgress size={24} />
          ) : history.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              {t('common.noData')}
            </Typography>
          ) : (
            history.map((h, i) => (
              <Box
                key={i}
                sx={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  py: 0.5,
                  borderBottom: '1px solid',
                  borderColor: 'divider',
                  gap: 1,
                }}
              >
                <Typography variant="body2">
                  {t(`enums.reminderType.${h.reminder_type}`)}
                </Typography>
                <Typography variant="body2">
                  {formatDate(h.confirmed_at)}
                </Typography>
                <Chip label={h.action} size="small" />
                {h.snooze_days && (
                  <Typography variant="body2">+{h.snooze_days}d</Typography>
                )}
              </Box>
            ))
          )}
        </AccordionDetails>
      </Accordion>

      {/* ── Action row ── */}
      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'flex-end',
          gap: 1,
          ...(embedded
            ? { borderTop: 1, borderColor: 'divider', pt: 2, mt: 1 }
            : {}),
        }}
      >
        {/* The form is always editable — nothing is written until "Save" is
            pressed. This hint (plus the unsaved-changes navigation guard
            below) makes that explicit so it doesn't read as auto-save. */}
        {isDirty && (
          <Typography
            variant="caption"
            color="text.secondary"
            sx={{ display: 'flex', alignItems: 'center', gap: 0.75, mr: 'auto' }}
            data-testid="care-profile-dirty-hint"
          >
            <Box
              component="span"
              sx={{ width: 8, height: 8, borderRadius: '50%', bgcolor: 'warning.main', flexShrink: 0 }}
            />
            {t('pages.pflege.unsavedChangesHint')}
          </Typography>
        )}
        {onCancel && (
          <Button onClick={onCancel} disabled={submitting} data-testid="cancel-button">
            {t('common.cancel')}
          </Button>
        )}
        <Button
          color="warning"
          onClick={() => setResetConfirmOpen(true)}
          disabled={submitting}
          data-testid="reset-profile-button"
        >
          {t('pages.pflege.resetProfile')}
        </Button>
        <Button
          variant="contained"
          onClick={handleSave}
          loading={submitting}
          data-testid="save-profile-button"
        >
          {t('common.save')}
        </Button>
      </Box>

      {/* Reset discards every customization on this profile; it is reached
          directly from the always-visible inline form now (no longer behind
          an explicit "Edit" click), so it is gated behind a confirmation
          step (UI-NFR-008 R-029). */}
      <ConfirmDialog
        open={resetConfirmOpen}
        title={t('pages.pflege.resetConfirmTitle')}
        message={t('pages.pflege.resetConfirmMessage')}
        confirmLabel={t('pages.pflege.resetProfile')}
        destructive
        loading={submitting}
        onConfirm={confirmReset}
        onCancel={() => setResetConfirmOpen(false)}
      />

      {/* Inline placement keeps unsaved edits alive across the whole page
          session — there is no modal boundary that forces a save/discard
          decision — so navigating away with pending changes must warn
          (UI-NFR-008 R-007/R-008). The dialog placement already has an
          explicit Cancel affordance and a bounded lifetime, so it is exempt. */}
      {embedded && <UnsavedChangesGuard dirty={isDirty} />}
    </Box>
  );
}
