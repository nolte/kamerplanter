import { useState, useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import Dialog from '@mui/material/Dialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import DialogActions from '@mui/material/DialogActions';
import Button from '@mui/material/Button';
import TextField from '@mui/material/TextField';
import MenuItem from '@mui/material/MenuItem';
import Alert from '@mui/material/Alert';
import CircularProgress from '@mui/material/CircularProgress';
import * as phasesApi from '@/api/endpoints/phases';
import * as phaseSequenceApi from '@/api/endpoints/phaseSequences';
import * as runApi from '@/api/endpoints/plantingRuns';
import { useNotification } from '@/hooks/useNotification';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import RequiresConnectivity from '@/components/common/RequiresConnectivity';
import { useApiError } from '@/hooks/useApiError';
import { useAsyncOptions } from '@/hooks/useAsyncOptions';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import { isApiError } from '@/api/errors';
import { growthPhaseFromEntry } from '@/utils/phaseSequenceMapper';
import type {
  PlantingRunEntry,
  PlantInRun,
  GrowthPhase,
  PhaseSequence,
  RunTransitionResponse,
} from '@/api/types';

/** How many plants the toast names before it says „…“. */
const MAX_NAMED_PLANTS = 5;

interface PhaseOption {
  phase: GrowthPhase;
  isOffPath: boolean;
  /** The phase the next season begins with; only for a species grown as a perennial. */
  startsNextSeason: boolean;
}

/**
 * The order the sequence restarts at, or `null` when the species does not begin another season. Reads what the server
 * decides by: the sequence's restart entry and the species' cycle, where the grown cycle outranks the botanical one.
 */
async function restartOrder(sequence: PhaseSequence, speciesKey: string): Promise<number | null> {
  if (sequence.cycle_restart_entry_order == null) return null;
  let cycle = sequence.cycle_type;
  try {
    const lifecycle = await phasesApi.getLifecycleConfig(speciesKey);
    cycle = lifecycle.cultivation_cycle_type ?? lifecycle.cycle_type;
  } catch (err) {
    // Without a lifecycle the sequence states the cycle.
    if (!isApiError(err) || err.statusCode !== 404) throw err;
  }
  return cycle === 'perennial' ? sequence.cycle_restart_entry_order : null;
}

interface Props {
  open: boolean;
  runKey: string;
  /** Key of the phase the run stands on; the targets follow from it (REQ-013 §4.3). */
  currentPhaseKey: string | null;
  entries: PlantingRunEntry[];
  plants: PlantInRun[];
  onClose: () => void;
  onTransitioned: (result: RunTransitionResponse) => void;
}

export default function BatchPhaseTransitionDialog({
  open,
  runKey,
  currentPhaseKey,
  entries,
  plants,
  onClose,
  onTransitioned,
}: Props) {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [targetPhaseKey, setTargetPhaseKey] = useState('');
  const [saving, setSaving] = useState(false);
  // UI-NFR-012 R-020a/R-020e: the server validates every transition of the run's plants.
  const online = useOnlineStatus();

  const speciesKeys = useMemo(
    () => [...new Set(entries.map((e) => e.species_key))],
    [entries],
  );

  const loadPhases = useCallback(async (): Promise<PhaseOption[]> => {
    if (speciesKeys.length === 0) return [];
    // The endpoint answers null for a species without a sequence; only then do the legacy phases stand in.
    const sequence = await phaseSequenceApi.getSpeciesPhaseSequence(speciesKeys[0]);
    if (sequence && sequence.entries.length > 0) {
      const nextSeasonOrder = await restartOrder(sequence, speciesKeys[0]);
      return sequence.entries.map((entry) => ({
        phase: growthPhaseFromEntry(entry),
        isOffPath: entry.is_off_path ?? false,
        startsNextSeason: entry.sequence_order === nextSeasonOrder,
      }));
    }
    try {
      const lifecycle = await phasesApi.getLifecycleConfig(speciesKeys[0]);
      const growthPhases = await phasesApi.listGrowthPhases(lifecycle.key);
      return growthPhases.map((phase) => ({ phase, isOffPath: false, startsNextSeason: false }));
    } catch (err) {
      // A species without a lifecycle has no phases to offer.
      if (isApiError(err) && err.statusCode === 404) return [];
      throw err;
    }
  }, [speciesKeys]);
  const phasesLoad = useAsyncOptions(loadPhases, { enabled: open });

  // The run owns the phase, so the targets follow the run and never its plants. The plants only say who has
  // bolted: such a plant left the path on its own and stays where it is (REQ-003 E6).
  const { phases, nextSeasonKey, isBolted, movingCount, boltedCount } = useMemo(() => {
    const offPathNames = new Set(phasesLoad.options.filter((o) => o.isOffPath).map((o) => o.phase.name));
    const linear = phasesLoad.options
      .filter((o) => !o.isOffPath)
      .map((o) => o.phase)
      .sort((a, b) => a.sequence_order - b.sequence_order);
    const linearNames = new Set(linear.map((p) => p.name));
    const isOff = (p: PlantInRun) => offPathNames.has(p.current_phase) && !linearNames.has(p.current_phase);

    const standing = plants.filter((p) => !p.detached_at && !p.removed_on);
    const moving = standing.filter((p) => !isOff(p));
    // A run without a phase, or on one outside this sequence, can enter any phase of it.
    const currentIdx = linear.findIndex((p) => p.key === currentPhaseKey);
    const current = linear[currentIdx];
    // From its last phase a perennial run goes back to where its sequence restarts, the one step back there is.
    const nextSeason = current?.is_terminal
      ? phasesLoad.options.find(
          (o) => o.startsNextSeason && !o.isOffPath && o.phase.sequence_order < current.sequence_order,
        )?.phase
      : undefined;
    return {
      phases: [...linear.slice(currentIdx + 1), ...(nextSeason ? [nextSeason] : [])],
      nextSeasonKey: nextSeason?.key,
      isBolted: standing.length > 0 && moving.length === 0,
      movingCount: moving.length,
      boltedCount: standing.length - moving.length,
    };
  }, [phasesLoad.options, plants, currentPhaseKey]);

  const selectedPhase = phases.find((p) => p.key === targetPhaseKey);

  const handleTransition = async () => {
    if (!targetPhaseKey || !selectedPhase) return;
    try {
      setSaving(true);
      const result = await runApi.transitionRun(runKey, {
        target_phase_key: targetPhaseKey,
        target_phase_name: selectedPhase.name,
      });
      // The run always reaches the phase, so the message names it. A plant that stays because it bolted was
      // announced above; one that is already further along, or whose species has no such phase, is known only to the
      // server, which compares within the sequence of the plant's own species (REQ-013 §4.3).
      notification.success(
        t('pages.plantingRuns.runTransitionSuccess', {
          phase: result.new_phase_name || selectedPhase.display_name || selectedPhase.name,
        }),
      );
      const ahead = (result.skipped ?? []).filter((s) => s.reason === 'ahead_of_run').map((s) => s.plant_key);
      if (ahead.length > 0) {
        const names = ahead.slice(0, MAX_NAMED_PLANTS).map((key) => {
          const plant = plants.find((p) => p.key === key);
          return plant?.plant_name || plant?.instance_id || key;
        });
        if (ahead.length > names.length) names.push('…');
        notification.info(t('pages.plantingRuns.runTransitionAhead', { count: ahead.length, names: names.join(', ') }));
      }
      const withoutPhase = (result.skipped ?? []).filter((s) => s.reason === 'phase_not_in_sequence').length;
      if (withoutPhase > 0) {
        notification.warning(t('pages.plantingRuns.runTransitionWithoutPhase', { count: withoutPhase }));
      }
      onTransitioned(result);
    } catch (err) {
      handleError(err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog fullScreen={fullScreen} open={open} onClose={onClose} maxWidth="sm" fullWidth data-testid="batch-phase-transition-dialog"
      aria-labelledby="batch-phase-transition-dialog-title">
      <DialogTitle id="batch-phase-transition-dialog-title">{t('pages.plantingRuns.runTransition')}</DialogTitle>
      <DialogContent>
        {phasesLoad.loading || !phasesLoad.settled ? (
          <CircularProgress
            aria-label={t('common.loading')}
            sx={{ display: 'block', mx: 'auto', my: 2 }}
            data-testid="batch-target-phases-loading"
          />
        ) : phasesLoad.error ? (
          <OptionsLoadError
            onRetry={phasesLoad.reload}
            messageKey="pages.phases.targetPhasesLoadFailed"
            data-testid="batch-target-phases-load-error"
          />
        ) : isBolted ? (
          <Alert severity="info" sx={{ mt: 1 }} data-testid="batch-run-bolted-hint">
            {t('pages.plantingRuns.runBoltedHint')}
          </Alert>
        ) : (
          <>
            {speciesKeys.length > 1 && (
              <Alert severity="info" sx={{ mb: 2, mt: 1 }}>
                {t('pages.plantingRuns.mixedCultureWarning')}
              </Alert>
            )}
            {boltedCount > 0 && (
              <Alert severity="info" sx={{ mb: 2, mt: 1 }} data-testid="batch-bolted-stay-hint">
                {t('pages.plantingRuns.runBoltedStay', { count: boltedCount })}
              </Alert>
            )}
            <TextField
              select
              fullWidth
              label={t('pages.phases.targetPhase')}
              value={targetPhaseKey}
              onChange={(e) => setTargetPhaseKey(e.target.value)}
              sx={{ mb: 2, mt: 1 }}
              data-testid="batch-target-phase-select"
            >
              {phases.map((p) => (
                <MenuItem key={p.key} value={p.key}>
                  {p.key === nextSeasonKey
                    ? t('pages.plantingRuns.nextSeasonTarget', { phase: p.display_name || p.name })
                    : `${p.display_name || p.name} (${p.typical_duration_days}d)`}
                </MenuItem>
              ))}
            </TextField>
            {selectedPhase && (
              <Alert severity="warning">
                {selectedPhase.key === nextSeasonKey
                  ? t('pages.plantingRuns.nextSeasonConfirm', {
                      phase: selectedPhase.display_name || selectedPhase.name,
                    })
                  : t('pages.plantingRuns.runTransitionConfirm', {
                      count: movingCount,
                      phase: selectedPhase.display_name || selectedPhase.name,
                    })}
              </Alert>
            )}
          </>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t('common.cancel')}</Button>
        <RequiresConnectivity offline={!online} showReason>
          <Button
            variant="contained"
            onClick={handleTransition}
            disabled={!targetPhaseKey || saving}
            data-testid="batch-transition-confirm"
          >
            {saving ? <CircularProgress size={20} aria-label={t('common.loading')} /> : t('common.confirm')}
          </Button>
        </RequiresConnectivity>
      </DialogActions>
    </Dialog>
  );
}
