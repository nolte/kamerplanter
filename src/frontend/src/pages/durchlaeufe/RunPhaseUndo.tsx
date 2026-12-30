import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Typography from '@mui/material/Typography';
import UndoIcon from '@mui/icons-material/Undo';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { useApiError } from '@/hooks/useApiError';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { errorKeyForCode } from '@/api/errors';
import * as runApi from '@/api/endpoints/plantingRuns';
import type { RunPhaseUndoRefusal, RunPhaseUndoStatus } from '@/api/types';
import { formatDateTime } from '@/utils/formatting';

interface Props {
  runKey: string;
  status: RunPhaseUndoStatus;
  /** The run was undone, or the server refused: its state is not the one shown. */
  onChanged: () => void;
}

/** Without a phase change, or on an ended run, there is nothing a lead would look for. */
const SILENT_REASONS: readonly RunPhaseUndoRefusal[] = ['nothing_to_undo', 'run_ended'];

/** Undo of the last phase change of a planting run: for a lead, within 24 hours (REQ-013 §4.3b, #3420). */
export default function RunPhaseUndo({ runKey, status, onChanged }: Props) {
  const { t } = useTranslation();
  const { canUndoRunTransition } = useTenantPermissions();
  const { handleError } = useApiError();
  const notification = useNotification();
  const [open, setOpen] = useState(false);
  const [undoing, setUndoing] = useState(false);

  const phaseName = (name: string | null) => (name ? t(`enums.phaseName.${name}`, name) : '—');

  const onUndo = async () => {
    setUndoing(true);
    try {
      const result = await runApi.undoRunTransition(runKey);
      notification.success(
        t('pages.plantingRuns.undoTransitionSuccess', { phase: phaseName(result.restored_phase_name) }),
      );
    } catch (err) {
      handleError(err);
    } finally {
      setUndoing(false);
      setOpen(false);
      onChanged();
    }
  };

  const { last_undo: lastUndo, unavailable_reason: reason } = status;
  const offered = canUndoRunTransition && status.available;
  const reasonKey =
    canUndoRunTransition && reason && !SILENT_REASONS.includes(reason) ? errorKeyForCode(`run.undo_${reason}`) : null;
  if (!lastUndo && !offered && !reasonKey) return null;

  return (
    <Box sx={{ mb: 2 }} data-testid="run-phase-undo">
      {offered && (
        <Button
          variant="outlined"
          startIcon={<UndoIcon />}
          onClick={() => setOpen(true)}
          data-testid="run-phase-undo-button"
          sx={{ minHeight: 48 }}
        >
          {t('pages.plantingRuns.undoTransition')}
        </Button>
      )}
      {reasonKey && (
        <Typography variant="body2" color="text.secondary" data-testid="run-phase-undo-reason">
          {t(reasonKey)}
        </Typography>
      )}
      {lastUndo && (
        <Typography variant="body2" color="text.secondary" data-testid="run-phase-undo-last">
          {t(`pages.plantingRuns.${lastUndo.undone_by ? 'undoneTransition' : 'undoneTransitionUnnamed'}`, {
            phase: phaseName(lastUndo.undone_phase_name),
            date: formatDateTime(lastUndo.undone_at),
            name: lastUndo.undone_by,
          })}
        </Typography>
      )}
      <ConfirmDialog
        open={open}
        title={t('pages.plantingRuns.undoTransitionTitle')}
        message={[
          t('pages.plantingRuns.undoTransitionConfirm', {
            count: status.moved_plant_count,
            undone: phaseName(status.undoes_phase_name),
            restored: phaseName(status.restores_phase_name),
          }),
          t('pages.plantingRuns.undoTransitionStays'),
          t('pages.plantingRuns.undoTransitionUntil', { until: formatDateTime(status.available_until) }),
        ].join('\n\n')}
        confirmLabel={t('pages.plantingRuns.undoTransitionConfirmButton')}
        requiresConnectivity
        onConfirm={() => void onUndo()}
        onCancel={() => setOpen(false)}
        loading={undoing}
      />
    </Box>
  );
}
