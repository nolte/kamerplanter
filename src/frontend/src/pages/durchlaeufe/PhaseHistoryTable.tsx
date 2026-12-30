import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Chip from '@mui/material/Chip';
import CircularProgress from '@mui/material/CircularProgress';
import IconButton from '@mui/material/IconButton';
import TextField from '@mui/material/TextField';
import Tooltip from '@mui/material/Tooltip';
import EditIcon from '@mui/icons-material/Edit';
import SaveIcon from '@mui/icons-material/Save';
import CloseIcon from '@mui/icons-material/Close';
import DeleteIcon from '@mui/icons-material/Delete';
import EmptyState from '@/components/common/EmptyState';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import { errorKey, isApiError } from '@/api/errors';
import { captureHandledError } from '@/observability/errorTracking';
import MobileCard from '@/components/common/MobileCard';
import DataTable, { type Column } from '@/components/common/DataTable';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useApiError } from '@/hooks/useApiError';
import * as phasesApi from '@/api/endpoints/phases';
import type { PhaseHistoryEntry } from '@/api/types';
import { formatDateTime } from '@/utils/formatting';

interface Props {
  plantKey: string;
  onChanged?: () => void;
}

export default function PhaseHistoryTable({ plantKey, onChanged }: Props) {
  const { t } = useTranslation();
  // `DELETE .../phases/history/{key}` is guarded by
  // `require_active_tenant_role(TenantRole.LEAD)` (REQ-049 §2.3) (#1467).
  const { canDelete } = useTenantPermissions();
  const notification = useNotification();
  const { handleError } = useApiError();
  const [history, setHistory] = useState<PhaseHistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  // A failed read is shown with a retry, never as "no plants yet" (#3037).
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editEnteredAt, setEditEnteredAt] = useState('');
  const [editExitedAt, setEditExitedAt] = useState('');
  const [saving, setSaving] = useState(false);
  const [deleteKey, setDeleteKey] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadHistory = () => {
    setLoading(true);
    phasesApi
      .getPhaseHistoryWithUndone(plantKey)
      .then((data) => {
        setHistory(data);
        setLoadError(null);
      })
      .catch((err: unknown) => {
        captureHandledError(err, { source: 'PhaseHistoryTable' });
        setHistory([]);
        setLoadError(errorKey(err, 'errors.loadFailed'));
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadHistory();
  }, [plantKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const startEdit = (entry: PhaseHistoryEntry) => {
    setEditingKey(entry.key);
    // Convert to local datetime-local format
    setEditEnteredAt(entry.entered_at ? entry.entered_at.slice(0, 16) : '');
    setEditExitedAt(entry.exited_at ? entry.exited_at.slice(0, 16) : '');
  };

  const cancelEdit = () => {
    setEditingKey(null);
    setEditEnteredAt('');
    setEditExitedAt('');
  };

  /** A 409 means somebody else changed the entry: show the state the user has to decide on now (#3440). */
  const reloadAfterConflict = (err: unknown) => {
    if (!isApiError(err) || err.statusCode !== 409) return;
    cancelEdit();
    setDeleteKey(null);
    loadHistory();
    onChanged?.();
  };

  const saveEdit = async () => {
    if (!editingKey) return;
    try {
      setSaving(true);
      const payload: { entered_at?: string; exited_at?: string } = {};
      if (editEnteredAt) payload.entered_at = new Date(editEnteredAt).toISOString();
      if (editExitedAt) payload.exited_at = new Date(editExitedAt).toISOString();
      await phasesApi.updatePhaseHistoryDates(plantKey, editingKey, payload);
      notification.success(t('pages.plantingRuns.phaseDateUpdated'));
      cancelEdit();
      loadHistory();
      onChanged?.();
    } catch (err) {
      handleError(err);
      reloadAfterConflict(err);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteKey) return;
    try {
      setDeleting(true);
      await phasesApi.deletePhaseHistory(plantKey, deleteKey);
      notification.success(t('pages.phases.phaseDeleted'));
      setDeleteKey(null);
      loadHistory();
      onChanged?.();
    } catch (err) {
      handleError(err);
      reloadAfterConflict(err);
    } finally {
      setDeleting(false);
    }
  };

  const undoneLabel = t('pages.plantingRuns.undoneEntry');

  const columns: Column<PhaseHistoryEntry>[] = [
    {
      id: 'phase',
      label: t('entities.phase'),
      render: (r) => (
        <Box sx={{ display: 'flex', gap: 0.5, flexWrap: 'wrap' }}>
          <Chip label={r.phase_name} size="small" color={r.undone_at ? 'default' : 'primary'} />
          {r.undone_at && (
            <Chip label={undoneLabel} size="small" variant="outlined" data-testid={`phase-undone-${r.key}`} />
          )}
        </Box>
      ),
      searchValue: (r) => (r.undone_at ? `${r.phase_name} ${undoneLabel}` : r.phase_name),
    },
    {
      id: 'enteredAt',
      label: t('pages.plantingRuns.actualStart'),
      render: (r) => {
        if (editingKey === r.key) {
          return (
            <TextField
              type="datetime-local"
              size="small"
              value={editEnteredAt}
              onChange={(e) => setEditEnteredAt(e.target.value)}
              slotProps={{ inputLabel: { shrink: true } }}
              sx={{ minWidth: 180 }}
            />
          );
        }
        return formatDateTime(r.entered_at);
      },
    },
    {
      id: 'exitedAt',
      label: t('pages.plantingRuns.actualEnd'),
      render: (r) => {
        if (editingKey === r.key) {
          return (
            <TextField
              type="datetime-local"
              size="small"
              value={editExitedAt}
              onChange={(e) => setEditExitedAt(e.target.value)}
              slotProps={{ inputLabel: { shrink: true } }}
              sx={{ minWidth: 180 }}
            />
          );
        }
        return formatDateTime(r.exited_at);
      },
    },
    {
      id: 'duration',
      label: t('pages.plantingRuns.duration'),
      render: (r) => (r.actual_duration_days != null ? `${r.actual_duration_days}d` : '—'),
      align: 'right',
    },
    {
      id: 'reason',
      label: t('pages.phases.reason'),
      render: (r) => r.transition_reason || '—',
    },
    {
      id: 'actions',
      label: '',
      width: 120,
      sortable: false,
      searchable: false,
      render: (r) => {
        // The record of an undone run transition is neither edited nor deleted (REQ-013 §4.3b).
        if (r.undone_at) return null;
        if (editingKey === r.key) {
          return (
            <Box sx={{ display: 'flex', gap: 0.5 }}>
              <Tooltip title={t('common.save')}>
                <IconButton
                  size="small"
                  onClick={saveEdit}
                  disabled={saving}
                  color="primary"
                  aria-label={t('common.save')}
                  data-testid="save-phase-date-button"
                >
                  {saving ? <CircularProgress size={16} /> : <SaveIcon fontSize="small" />}
                </IconButton>
              </Tooltip>
              <Tooltip title={t('common.cancel')}>
                <IconButton
                  size="small"
                  onClick={cancelEdit}
                  aria-label={t('common.cancel')}
                  data-testid="cancel-phase-date-button"
                >
                  <CloseIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            </Box>
          );
        }
        return (
          <Box sx={{ display: 'flex', gap: 0.5 }}>
            <Tooltip title={t('pages.plantingRuns.editPhaseDate')}>
              <IconButton
                size="small"
                onClick={(e) => {
                  e.stopPropagation();
                  startEdit(r);
                }}
                aria-label={t('pages.plantingRuns.editPhaseDate')}
                data-testid={`edit-phase-date-${r.key}`}
              >
                <EditIcon fontSize="small" />
              </IconButton>
            </Tooltip>
            {canDelete && (
              <Tooltip title={t('common.delete')}>
                <IconButton
                  size="small"
                  onClick={(e) => {
                    e.stopPropagation();
                    setDeleteKey(r.key);
                  }}
                  color="error"
                  aria-label={t('common.delete')}
                  data-testid={`delete-phase-${r.key}`}
                >
                  <DeleteIcon fontSize="small" />
                </IconButton>
              </Tooltip>
            )}
          </Box>
        );
      },
    },
  ];

  if (loading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', py: 3 }}>
        <CircularProgress />
      </Box>
    );
  }

  if (loadError) {
    return <ErrorDisplay error={loadError} onRetry={loadHistory} />;
  }

  if (history.length === 0) {
    return <EmptyState message={t('pages.plantingRuns.noPlantsYet')} />;
  }

  return (
    <>
      <DataTable
        columns={columns}
        rows={history}
        getRowKey={(r) => r.key}
        variant="simple"
        ariaLabel={t('pages.plantingRuns.phaseTimeline')}
        mobileCardRenderer={(r) => (
          <MobileCard
            title={r.phase_name}
            titleId="phase"
            subtitle={formatDateTime(r.entered_at)}
            subtitleId="enteredAt"
            chips={[
              {
                id: 'phaseChip',
                content: <Chip label={r.phase_name} size="small" color={r.undone_at ? 'default' : 'primary'} />,
              },
              ...(r.undone_at
                ? [{ id: 'undoneChip', content: <Chip label={undoneLabel} size="small" variant="outlined" /> }]
                : []),
            ]}
            fields={[
              ...(r.actual_duration_days != null ? [{ id: 'duration', label: t('pages.plantingRuns.duration'), value: `${r.actual_duration_days}d` }] : []),
              ...(r.transition_reason ? [{ id: 'reason', label: t('pages.phases.reason'), value: r.transition_reason }] : []),
            ]}
          />
        )}
      />
      <ConfirmDialog
        open={!!deleteKey}
        title={t('pages.phases.deletePhaseTitle')}
        message={t('pages.phases.deletePhaseMessage')}
        onConfirm={handleDelete}
        onCancel={() => setDeleteKey(null)}
        loading={deleting}
      />
    </>
  );
}
