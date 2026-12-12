import { useEffect, useMemo, useState } from 'react';
import { useCatalogue } from '@/hooks/useCatalogue';
import CatalogueLoadError from '@/components/common/CatalogueLoadError';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import type { ChipProps } from '@mui/material/Chip';
import Typography from '@mui/material/Typography';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import Dialog from '@mui/material/Dialog';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import DialogActions from '@mui/material/DialogActions';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemAvatar from '@mui/material/ListItemAvatar';
import ListItemText from '@mui/material/ListItemText';
import Avatar from '@mui/material/Avatar';
import Alert from '@mui/material/Alert';
import AddIcon from '@mui/icons-material/Add';
import EditIcon from '@mui/icons-material/Edit';
import DeleteIcon from '@mui/icons-material/Delete';
import PlaylistAddIcon from '@mui/icons-material/PlaylistAdd';
import MobileCard from '@/components/common/MobileCard';
import PageTitle from '@/components/layout/PageTitle';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import DataTable, { type Column } from '@/components/common/DataTable';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { fetchSuccessionPlans } from '@/store/slices/successionPlansSlice';
import { useTableUrlState } from '@/hooks/useTableState';
import { useNotification } from '@/hooks/useNotification';
import { useTenantPermissions } from '@/hooks/useTenantPermissions';
import { useApiError } from '@/hooks/useApiError';
import * as successionApi from '@/api/endpoints/successionPlans';
import type {
  GenerateRunsResponse,
  SuccessionPlan,
  SuccessionPlanStatus,
} from '@/api/types';
import SuccessionPlanDialog from './SuccessionPlanDialog';
import { kamiPlantingRuns } from '@/assets/brand/illustrations';
import { getLocalizedCommonName } from '@/utils/plantDisplay';
import { formatDate } from '@/utils/formatting';

const statusColor: Record<SuccessionPlanStatus, ChipProps['color']> = {
  planned: 'default',
  active: 'primary',
  completed: 'success',
  cancelled: 'error',
};

/** The list; `${SUCCESSION_PLANS_PATH}/<key>` is the same page opened on one plan. */
const SUCCESSION_PLANS_PATH = '/durchlaeufe/succession-plans';

/** A plan date in the UI language; an unparseable value is shown as sent. */
function planDate(value: string | null): string {
  if (!value) return '—';
  const shown = formatDate(value);
  return shown === '—' ? value : shown;
}

export default function SuccessionPlanListPage() {
  const { t, i18n } = useTranslation();
  const theme = useTheme();
  const fullScreenResultDialog = useMediaQuery(theme.breakpoints.down('sm'));
  const dispatch = useAppDispatch();
  const notification = useNotification();
  const { handleError } = useApiError();
  // `require_permission(SUCCESSION_PLAN, DELETE)` is lead-only (REQ-049 §2.3) (#1467).
  const { canDelete } = useTenantPermissions();
  const { plans, loading } = useAppSelector((s) => s.successionPlans);
  // `/durchlaeufe/succession-plans/:key` (#3250): the address of one plan — a row
  // leads there, and so does the link the MCP server hands out for a plan. A plan
  // has no page of its own; the route opens the list with that plan's dialog on
  // top. A key no loaded plan carries (deleted, another tenant) shows the list.
  const { key: routeKey } = useParams<{ key: string }>();
  const navigate = useNavigate();
  // The table keeps search, sort and page in the query: a plan's address carries it along,
  // so the list behind the dialog — and after it — is the one the user had arranged.
  const { search } = useLocation();
  const routePlan = routeKey ? (plans.find((p) => p.key === routeKey) ?? null) : null;
  const tableState = useTableUrlState({ defaultSort: { column: 'name', direction: 'asc' } });

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editPlan, setEditPlan] = useState<SuccessionPlan | null>(null);
  const [deleteKey, setDeleteKey] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [generating, setGenerating] = useState<string | null>(null);
  const [generatedResult, setGeneratedResult] = useState<GenerateRunsResponse | null>(null);
  // The complete species catalogue through the shared reader (#1560). This site
  // asked for one page of 200 against 207 seeded species, so seven of them were
  // absent — and because the lookup below is client-side, absent reads as
  // "unknown species", not as "still loading".
  const speciesCatalogue = useCatalogue('species');

  useEffect(() => {
    dispatch(fetchSuccessionPlans({}));
  }, [dispatch]);

  const speciesNameByKey = useMemo(() => {
    const map = new Map<string, string>();
    for (const sp of speciesCatalogue.items) {
      map.set(sp.key, getLocalizedCommonName(sp, i18n.language) ?? sp.scientific_name);
    }
    return map;
  }, [speciesCatalogue.items, i18n.language]);

  // Defensive ordering for the "generated runs" preview: always show the staggered
  // batches in chronological/sequence order regardless of API response order, so the
  // timeline-style list reads top-to-bottom the way the user expects.
  const sortedGeneratedRuns = useMemo(() => {
    const runs = generatedResult?.runs ?? [];
    return [...runs].sort((a, b) => (a.succession_sequence ?? 0) - (b.succession_sequence ?? 0));
  }, [generatedResult]);

  const reload = () => {
    dispatch(fetchSuccessionPlans({}));
  };

  /** Closes the plan dialog; a dialog opened by the address goes back to the list's address. */
  const closeDialog = () => {
    setDialogOpen(false);
    if (routeKey) navigate({ pathname: SUCCESSION_PLANS_PATH, search }, { replace: true });
  };

  const handleCreate = () => {
    setEditPlan(null);
    setDialogOpen(true);
  };

  const handleEdit = (plan: SuccessionPlan) => {
    setEditPlan(plan);
    setDialogOpen(true);
  };

  const handleGenerate = async (plan: SuccessionPlan) => {
    try {
      setGenerating(plan.key);
      const result = await successionApi.generateRuns(plan.key);
      setGeneratedResult(result);
      notification.success(
        t('pages.successionPlans.runsGenerated', { count: result.generated_count }),
      );
      reload();
    } catch (err) {
      handleError(err);
    } finally {
      setGenerating(null);
    }
  };

  const deleteTarget = plans.find((p) => p.key === deleteKey);

  const handleDelete = async () => {
    if (!deleteKey) return;
    setDeleting(true);
    try {
      await successionApi.deleteSuccessionPlan(deleteKey);
      notification.success(t('pages.successionPlans.planDeleted'));
      setDeleteKey(null);
      reload();
    } catch (err) {
      handleError(err);
    } finally {
      setDeleting(false);
    }
  };

  const speciesLabel = (plan: SuccessionPlan): string =>
    speciesNameByKey.get(plan.species_key) ?? plan.species_key;

  const batchProgress = (plan: SuccessionPlan): string =>
    `${plan.completed_batches} / ${plan.total_batches}`;

  // A short, layperson-friendly explanation of what each status means — shown as a
  // tooltip on the status chip so users don't have to guess when a plan becomes "active".
  const statusHelpText = (status: SuccessionPlanStatus): string =>
    t(`pages.successionPlans.statusHelp.${status}`);

  const statusChip = (plan: SuccessionPlan) => (
    <Tooltip title={statusHelpText(plan.status)}>
      <Chip
        label={t(`enums.successionPlanStatus.${plan.status}`)}
        size="small"
        color={statusColor[plan.status] ?? 'default'}
        data-testid={`status-chip-${plan.key}`}
      />
    </Tooltip>
  );

  // Column order follows information hierarchy: identification (name, species) first,
  // status next (most glanceable signal), then schedule details, then actions.
  const columns: Column<SuccessionPlan>[] = [
    { id: 'name', label: t('pages.successionPlans.name'), render: (p) => p.name },
    {
      id: 'species',
      label: t('entities.species'),
      render: (p) => speciesLabel(p),
      searchValue: (p) => speciesLabel(p),
    },
    {
      id: 'status',
      label: t('pages.successionPlans.status'),
      render: (p) => statusChip(p),
      searchValue: (p) => t(`enums.successionPlanStatus.${p.status}`),
    },
    {
      id: 'interval',
      label: t('pages.successionPlans.intervalDays'),
      render: (p) => t('pages.successionPlans.everyNDays', { count: p.interval_days }),
      searchValue: (p) => String(p.interval_days),
      align: 'right',
      hideBelowBreakpoint: 'md',
    },
    {
      id: 'batches',
      label: t('pages.successionPlans.batches'),
      render: (p) => batchProgress(p),
      searchValue: (p) => batchProgress(p),
      align: 'right',
    },
    {
      id: 'window',
      label: t('pages.successionPlans.window'),
      render: (p) => `${planDate(p.start_date)} – ${planDate(p.end_date)}`,
      hideBelowBreakpoint: 'lg',
    },
    {
      id: 'actions',
      label: t('common.actions'),
      align: 'right',
      sortable: false,
      searchable: false,
      render: (p) => (
        <Box onClick={(e) => e.stopPropagation()} sx={{ whiteSpace: 'nowrap' }}>
          <Tooltip title={t('pages.successionPlans.generateRuns')}>
            <span>
              <IconButton
                size="small"
                color="primary"
                onClick={() => handleGenerate(p)}
                disabled={generating === p.key}
                aria-label={t('pages.successionPlans.generateRuns')}
                data-testid={`generate-runs-${p.key}`}
              >
                <PlaylistAddIcon fontSize="small" />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title={t('common.edit')}>
            <IconButton
              size="small"
              onClick={() => handleEdit(p)}
              aria-label={t('common.edit')}
              data-testid={`edit-plan-${p.key}`}
            >
              <EditIcon fontSize="small" />
            </IconButton>
          </Tooltip>
          {canDelete && (
            <Tooltip title={t('common.delete')}>
              <IconButton
                size="small"
                color="error"
                onClick={() => setDeleteKey(p.key)}
                aria-label={t('common.delete')}
                data-testid={`delete-plan-${p.key}`}
              >
                <DeleteIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          )}
        </Box>
      ),
    },
  ];

  return (
    <Box data-testid="succession-plan-list-page">
      <PageTitle
        title={t('pages.successionPlans.title')}
        action={
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={handleCreate}
            data-testid="create-button"
          >
            {t('pages.successionPlans.create')}
          </Button>
        }
      />
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {t('pages.successionPlans.listIntro')}
      </Typography>
      {/* Lookup only: a failed load leaves species as raw keys in the table (#1628). */}
      <CatalogueLoadError reader={speciesCatalogue} impact="lookup" />
      <DataTable
        columns={columns}
        rows={plans}
        loading={loading}
        getRowKey={(p) => p.key}
        getRowHref={(p) => `${SUCCESSION_PLANS_PATH}/${p.key}${search}`}
        emptyActionLabel={t('pages.successionPlans.create')}
        onEmptyAction={handleCreate}
        emptyMessage={t('pages.successionPlans.empty')}
        emptyIllustration={kamiPlantingRuns}
        tableState={tableState}
        ariaLabel={t('pages.successionPlans.title')}
        mobileCardRenderer={(p) => (
          <Box>
            <MobileCard
              title={p.name}
              titleId="name"
              subtitle={speciesLabel(p)}
              subtitleId="species"
              chips={[
                {
                  id: 'status',
                  content: (
                    <Tooltip title={statusHelpText(p.status)}>
                      <Chip
                        label={t(`enums.successionPlanStatus.${p.status}`)}
                        size="small"
                        color={statusColor[p.status] ?? 'default'}
                      />
                    </Tooltip>
                  ),
                },
                {
                  id: 'interval',
                  content: (
                    <Chip
                      label={t('pages.successionPlans.everyNDays', { count: p.interval_days })}
                      size="small"
                      variant="outlined"
                    />
                  ),
                },
              ]}
              fields={[
                { id: 'batches', label: t('pages.successionPlans.batches'), value: batchProgress(p) },
                { id: 'plantsPerBatch', label: t('pages.successionPlans.plantsPerBatch'), value: String(p.plants_per_batch) },
                {
                  id: 'window',
                  label: t('pages.successionPlans.window'),
                  value: `${planDate(p.start_date)} – ${planDate(p.end_date)}`,
                },
              ]}
            />
            {/* UI-NFR-001 R-011: 48x48px minimum touch target on mobile — these are the
                row actions; the card itself opens the plan. */}
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 0.5, mb: 1 }}>
              <Button
                startIcon={<PlaylistAddIcon />}
                onClick={() => handleGenerate(p)}
                disabled={generating === p.key}
                data-testid={`generate-runs-mobile-${p.key}`}
                sx={{ minHeight: 48 }}
              >
                {t('pages.successionPlans.generateRuns')}
              </Button>
              <Button
                startIcon={<EditIcon />}
                onClick={() => handleEdit(p)}
                sx={{ minHeight: 48 }}
              >
                {t('common.edit')}
              </Button>
              {canDelete && (
                <Button
                  color="error"
                  startIcon={<DeleteIcon />}
                  onClick={() => setDeleteKey(p.key)}
                  sx={{ minHeight: 48 }}
                  data-testid="succession-plan-card-delete-button"
                >
                  {t('common.delete')}
                </Button>
              )}
            </Box>
          </Box>
        )}
      />

      <SuccessionPlanDialog
        open={dialogOpen || routePlan !== null}
        plan={routePlan ?? editPlan}
        onClose={closeDialog}
        onSaved={() => {
          closeDialog();
          reload();
        }}
      />

      <ConfirmDialog
        open={!!deleteKey}
        title={t('pages.successionPlans.deleteTitle')}
        message={t('pages.successionPlans.deleteConfirm', { name: deleteTarget?.name ?? '' })}
        onConfirm={handleDelete}
        onCancel={() => setDeleteKey(null)}
        destructive
        loading={deleting}
      />

      <Dialog
        open={!!generatedResult}
        onClose={() => setGeneratedResult(null)}
        fullScreen={fullScreenResultDialog}
        maxWidth="sm"
        fullWidth
        aria-labelledby="generated-runs-dialog-title"
        data-testid="generated-runs-dialog"
      >
        <DialogTitle id="generated-runs-dialog-title">
          {t('pages.successionPlans.generatedRunsTitle')}
        </DialogTitle>
        <DialogContent>
          <Alert severity="success" sx={{ mb: 2 }}>
            {t('pages.successionPlans.runsGenerated', {
              count: generatedResult?.generated_count ?? 0,
            })}
          </Alert>
          {sortedGeneratedRuns.length > 0 ? (
            <List
              dense
              data-testid="generated-runs-list"
              sx={{ maxHeight: 360, overflow: 'auto' }}
            >
              {sortedGeneratedRuns.map((run) => (
                <ListItem key={run.run_key} divider disableGutters>
                  {run.succession_sequence != null && (
                    <ListItemAvatar>
                      <Avatar
                        sx={{ width: 32, height: 32, fontSize: '0.8rem', bgcolor: 'primary.main' }}
                        // The label carries "of N", which no visible text
                        // repeats, so it must survive: a role that accepts a
                        // name, not a role-less div that drops it (#1337).
                        role="img"
                        aria-label={t('pages.successionPlans.runSequenceLabel', {
                          name: run.name,
                          index: run.succession_sequence,
                          total: run.succession_total ?? run.succession_sequence,
                        })}
                      >
                        {run.succession_sequence}
                      </Avatar>
                    </ListItemAvatar>
                  )}
                  <ListItemText
                    primary={run.name}
                    secondary={
                      run.planned_start_date
                        ? t('pages.successionPlans.plannedStartLabel', {
                            date: planDate(run.planned_start_date),
                          })
                        : undefined
                    }
                    slotProps={{ secondary: { sx: { color: 'text.primary', fontWeight: 500 } } }}
                  />
                </ListItem>
              ))}
            </List>
          ) : (
            <Typography variant="body2" color="text.secondary">
              {t('pages.successionPlans.noRunsGenerated')}
            </Typography>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setGeneratedResult(null)} data-testid="generated-runs-close">
            {t('common.close')}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
