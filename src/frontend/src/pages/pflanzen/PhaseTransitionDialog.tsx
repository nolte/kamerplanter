import { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import Dialog from '@mui/material/Dialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import DialogActions from '@mui/material/DialogActions';
import Button from '@mui/material/Button';
import TextField from '@mui/material/TextField';
import MenuItem from '@mui/material/MenuItem';
import ListItemText from '@mui/material/ListItemText';
import Alert from '@mui/material/Alert';
import CircularProgress from '@mui/material/CircularProgress';
import FormControlLabel from '@mui/material/FormControlLabel';
import Switch from '@mui/material/Switch';
import * as phasesApi from '@/api/endpoints/phases';
import * as phaseSequenceApi from '@/api/endpoints/phaseSequences';
import { useNotification } from '@/hooks/useNotification';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';
import RequiresConnectivity from '@/components/common/RequiresConnectivity';
import { useApiError } from '@/hooks/useApiError';
import { useAsyncOptions } from '@/hooks/useAsyncOptions';
import OptionsLoadError from '@/components/common/OptionsLoadError';
import { getOwningRunKey } from '@/api/errors';
import { growthPhaseFromEntry } from '@/utils/phaseSequenceMapper';
import type { GrowthPhase, PlantInstance } from '@/api/types';

/** Phase name of the off-path entry a declared species can bolt into (REQ-003 E6). */
const BOLTING_PHASE_NAME = 'bolting';

interface PhaseOption {
  phase: GrowthPhase;
  isOffPath: boolean;
}

interface Props {
  plantKey: string;
  /** Key of the phase the plant stands in: an entry of its species' sequence, or a legacy growth phase. */
  currentPhaseKey: string | null;
  speciesKey?: string | null;
  /** The species' declared start phases of premature bolting; without any, bolting is never offered. */
  prematureBoltingFromPhases: string[] | null;
  lifecycleKey: string | null;
  open: boolean;
  onClose: () => void;
  onTransitioned: (plant: PlantInstance) => void;
}

export default function PhaseTransitionDialog({
  plantKey,
  currentPhaseKey,
  speciesKey,
  prematureBoltingFromPhases,
  lifecycleKey,
  open,
  onClose,
  onTransitioned,
}: Props) {
  const theme = useTheme();
  const fullScreen = useMediaQuery(theme.breakpoints.down('sm'));
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [targetPhaseKey, setTargetPhaseKey] = useState('');
  const [reason, setReason] = useState('manual');
  const [force, setForce] = useState(false);
  const [saving, setSaving] = useState(false);
  // The run that refused the last change (409 `phase.run_owned`, REQ-003 §3 1a).
  const [owningRunKey, setOwningRunKey] = useState<string | null>(null);
  // UI-NFR-012 R-020a/R-020e: the server validates every transition (order, allowed edges, cycle restarts).
  const online = useOnlineStatus();

  useEffect(() => {
    if (!open) return;
    setTargetPhaseKey('');
    setReason('manual');
    setForce(false);
    setOwningRunKey(null);
  }, [open]);

  // #3013 (A-02): the target phases are the only input of this dialog. A failed load used to
  // leave the select empty without a word, so a phase change was silently impossible; it now
  // renders an error with retry.
  const loadPhases = useCallback(async (): Promise<PhaseOption[]> => {
    // The endpoint answers null for a species without a sequence; only then do the legacy phases stand in.
    // A failed read says nothing about the sequence: spinach still carries a retired `bolting` among its
    // legacy phases (REQ-003 E6).
    if (speciesKey) {
      const sequence = await phaseSequenceApi.getSpeciesPhaseSequence(speciesKey);
      if (sequence && sequence.entries.length > 0) {
        return sequence.entries.map((entry) => ({
          phase: growthPhaseFromEntry(entry),
          isOffPath: entry.is_off_path ?? false,
        }));
      }
    }
    if (!lifecycleKey) return [];
    const growthPhases = await phasesApi.listGrowthPhases(lifecycleKey);
    return growthPhases.map((phase) => ({ phase, isOffPath: false }));
  }, [speciesKey, lifecycleKey]);
  const phasesLoad = useAsyncOptions(loadPhases, { enabled: open });
  const phases = phasesLoad.options.filter((o) => !o.isOffPath).map((o) => o.phase);
  const current = phasesLoad.options.find((o) => o.phase.key === currentPhaseKey);
  // Off the linear path there is no next phase, and no correction either: the plant is ended instead.
  const isOffLinearPath = current?.isOffPath ?? false;
  // Which of the two views applies is known only after the first load, so neither is shown before.
  const showsForm = phasesLoad.settled && !isOffLinearPath;
  // The declaration names phases of the bound sequence, so only a plant standing on one of its entries matches.
  const prematureBolting =
    current && prematureBoltingFromPhases?.includes(current.phase.name)
      ? phasesLoad.options.find((o) => o.isOffPath && o.phase.name === BOLTING_PHASE_NAME)?.phase
      : undefined;
  const isBoltingChosen = prematureBolting !== undefined && targetPhaseKey === prematureBolting.key;

  const phaseLabel = (p: GrowthPhase) => `${p.display_name || p.name} (${p.typical_duration_days}d)`;
  const renderTarget = (value: unknown) => {
    if (prematureBolting && value === prematureBolting.key) return t('pages.phases.prematureBolting');
    const chosen = phases.find((p) => p.key === value);
    return chosen ? phaseLabel(chosen) : '';
  };

  const handleTransition = async () => {
    if (!targetPhaseKey) return;
    try {
      setSaving(true);
      setOwningRunKey(null);
      const plant = await phasesApi.transitionPhase(plantKey, {
        target_phase_key: targetPhaseKey,
        reason: force ? (reason || 'correction') : reason,
        force,
      });
      notification.success(t('pages.phases.transition'));
      onTransitioned(plant);
    } catch (err) {
      // Shown in the dialog, not as a toast: the way on is a link to the run.
      const runKey = getOwningRunKey(err);
      if (runKey) setOwningRunKey(runKey);
      else handleError(err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog fullScreen={fullScreen} open={open} onClose={onClose} maxWidth="sm" fullWidth aria-labelledby="phase-transition-dialog-title" data-testid="phase-transition-dialog">
      <DialogTitle id="phase-transition-dialog-title">{t('pages.phases.transition')}</DialogTitle>
      <DialogContent>
        {phasesLoad.error && (
          <OptionsLoadError
            onRetry={phasesLoad.reload}
            messageKey="pages.phases.targetPhasesLoadFailed"
            data-testid="target-phases-load-error"
          />
        )}
        {!phasesLoad.error && !phasesLoad.loading && open && showsForm && phases.length === 0 && (
          <Alert severity="info" sx={{ mt: 1 }} data-testid="target-phases-empty">
            {t('pages.phases.noTargetPhases')}
          </Alert>
        )}
        {!phasesLoad.settled && (
          <CircularProgress
            aria-label={t('common.loading')}
            sx={{ display: 'block', mx: 'auto', my: 2 }}
            data-testid="target-phases-loading"
          />
        )}
        {isOffLinearPath && (
          <Alert severity="info" sx={{ mt: 1 }} data-testid="transition-off-path-hint">
            {t('pages.phases.noTransitionFromBolting')}
          </Alert>
        )}
        {showsForm && (
          <>
            <TextField
              select
              fullWidth
              disabled={phasesLoad.loading || phasesLoad.error}
              label={t('pages.phases.targetPhase')}
              value={targetPhaseKey}
              onChange={(e) => {
                setTargetPhaseKey(e.target.value);
                setOwningRunKey(null);
              }}
              sx={{ mb: 2, mt: 1 }}
              data-testid="target-phase-select"
              helperText={t('pages.phases.targetPhaseHelper')}
              slotProps={{ select: { renderValue: renderTarget } }}
            >
              {phases.map((p) => (
                <MenuItem key={p.key} value={p.key}>
                  {phaseLabel(p)}
                </MenuItem>
              ))}
              {prematureBolting && (
                <MenuItem
                  value={prematureBolting.key}
                  sx={{ borderTop: 1, borderColor: 'divider', whiteSpace: 'normal' }}
                  data-testid="target-phase-premature-bolting"
                >
                  <ListItemText
                    primary={t('pages.phases.prematureBolting')}
                    secondary={t('pages.phases.prematureBoltingHint')}
                  />
                </MenuItem>
              )}
            </TextField>
            {owningRunKey && (
              <Alert
                severity="warning"
                sx={{ mb: 2 }}
                data-testid="phase-run-owned"
                action={
                  <Button
                    component={RouterLink}
                    to={`/durchlaeufe/planting-runs/${owningRunKey}`}
                    color="inherit"
                    size="small"
                    data-testid="phase-run-owned-link"
                  >
                    {t('pages.phases.openRun')}
                  </Button>
                }
              >
                {t('errors.phaseRunOwned')}
              </Alert>
            )}
            {/* Repeated outside the menu: the choice cannot be taken back in this dialog. */}
            {isBoltingChosen && (
              <Alert severity="warning" sx={{ mb: 2 }} data-testid="premature-bolting-hint">
                {t('pages.phases.prematureBoltingHint')}
              </Alert>
            )}
            <TextField
              fullWidth
              label={t('pages.phases.reason')}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              sx={{ mb: 2 }}
              helperText={t('pages.phases.reasonHelper')}
              data-testid="transition-reason"
            />
            <FormControlLabel
              control={
                <Switch
                  checked={force}
                  onChange={(e) => {
                    setForce(e.target.checked);
                    if (e.target.checked) setReason('correction');
                    else setReason('manual');
                  }}
                  data-testid="force-transition-switch"
                />
              }
              label={t('pages.phases.forceCorrection')}
              sx={{ mb: 1, mt: 1 }}
            />
            {force && (
              <Alert severity="warning" sx={{ mb: 2 }}>
                {t('pages.phases.forceCorrectionHint')}
              </Alert>
            )}
          </>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} data-testid="transition-cancel">
          {isOffLinearPath ? t('common.close') : t('common.cancel')}
        </Button>
        {showsForm && (
          <RequiresConnectivity offline={!online} showReason>
            <Button
              variant="contained"
              onClick={handleTransition}
              disabled={!targetPhaseKey || saving}
              color={force ? 'warning' : 'primary'}
              data-testid="transition-confirm"
            >
              {force ? t('pages.phases.forceTransition') : t('common.confirm')}
            </Button>
          </RequiresConnectivity>
        )}
      </DialogActions>
    </Dialog>
  );
}
