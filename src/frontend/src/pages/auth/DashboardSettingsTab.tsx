import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import { useNotification } from '@/hooks/useNotification';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import Accordion from '@mui/material/Accordion';
import AccordionSummary from '@mui/material/AccordionSummary';
import AccordionDetails from '@mui/material/AccordionDetails';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Button from '@mui/material/Button';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import Chip from '@mui/material/Chip';
import Divider from '@mui/material/Divider';
import Stack from '@mui/material/Stack';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import { visuallyHidden } from '@mui/utils';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import DeleteIcon from '@mui/icons-material/Delete';
import AddIcon from '@mui/icons-material/Add';
import RemoveIcon from '@mui/icons-material/Remove';
import SettingsIcon from '@mui/icons-material/Settings';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import DashboardCustomizeIcon from '@mui/icons-material/DashboardCustomize';
import LockIcon from '@mui/icons-material/Lock';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import WidgetConfigDialog from '@/components/dashboard/WidgetConfigDialog';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { shownDashboardView } from '@/store/slices/dashboardsSlice';
import { fetchWidgetCatalog } from '@/store/slices/dashboardSlice';
import { useDashboardLayout } from '@/hooks/useDashboardLayout';
import { useWidgetCatalogGroups } from '@/hooks/useWidgetCatalogGroups';
import { useWidgetLabel } from '@/hooks/useWidgetLabel';
import {
  placementsForBreakpoint,
  widgetDefinition,
  type WidgetKey,
} from '@/config/dashboardWidgetCatalog';
import {
  addWidget,
  MAX_WIDGETS,
  moveWidget,
  removeWidget,
  resizeWidget,
  setWidgetConfig,
  copyPlacementsToAllBreakpoints,
  sortByReadingOrder,
} from '@/lib/dashboardLayoutOps';
import { dashboardSaveErrorKey } from '@/lib/dashboardErrors';
import { DEFAULT_DASHBOARD_PATH, dashboardName, viewName, type DashboardAddress } from '@/lib/dashboardAddress';
import { lastDashboardView } from '@/lib/lastDashboardView';
import type { DashboardLayout, DashboardWidgetInstance } from '@/api/types';

type Breakpoint = 'lg' | 'md' | 'sm';

const addId = (widgetKey: WidgetKey) => `dashboard-widget-add-${widgetKey}`;
const statusId = (widgetKey: WidgetKey) => `dashboard-widget-status-${widgetKey}`;

/**
 * REQ-045 §3.8 — the section "Dashboard" of the settings (/settings/display#dashboard). From 600px the dashboard itself
 * is where everything is edited, and this only leads there; below, where it has no edit mode, this is.
 */
export default function DashboardSettingsTab() {
  const { t } = useTranslation();
  const theme = useTheme();
  const isPhone = useMediaQuery(theme.breakpoints.down('sm'));
  // A phone turned on its side while a widget is being configured must not drop what was entered.
  const [configuring, setConfiguring] = useState(false);
  if (isPhone || configuring) return <DashboardViewSettings onConfiguring={setConfiguring} />;

  return (
    <Box data-testid="dashboard-settings-link">
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {t('dashboard.settings.onTheDashboard')}
      </Typography>
      <Button
        component={RouterLink}
        to={DEFAULT_DASHBOARD_PATH}
        variant="outlined"
        startIcon={<DashboardCustomizeIcon />}
        sx={{ minHeight: 48 }}
      >
        {t('dashboard.settings.editDashboards')}
      </Button>
    </Box>
  );
}

/** The view to edit: the one the settings were opened from, else the one opened last, as long as it exists. */
function useEditedView(): DashboardAddress {
  const state = useLocation().state as { dashboardView?: DashboardAddress } | null;
  const items = useAppSelector((s) => s.dashboards?.items);
  const garden = useAppSelector((s) => s.tenants.activeTenant?.slug);
  const last = useMemo(() => lastDashboardView(garden), [garden]);
  return (
    [state?.dashboardView, last].find((address) => address && items && shownDashboardView(items, address)) ?? {}
  );
}

/**
 * The fully keyboard-accessible editor of one view, for phones: add a widget, remove, configure, order and size each
 * (UI-NFR-002), per breakpoint, and reset to the default.
 */
function DashboardViewSettings({ onConfiguring }: { onConfiguring: (configuring: boolean) => void }) {
  const { t } = useTranslation();
  const notification = useNotification();
  const dispatch = useAppDispatch();
  const {
    viewKey,
    shown,
    status,
    reload,
    layout,
    catalogLoaded,
    widgetUnavailableReason,
    save: saveLayout,
  } = useDashboardLayout(useEditedView());
  const [breakpoint, setBreakpoint] = useState<Breakpoint>('lg');

  // The section is reachable directly via /settings/display#dashboard without
  // visiting /dashboard first — load the server-authoritative widget catalog so
  // gated widgets show as locked (not silently toggleable).
  useEffect(() => {
    if (!catalogLoaded) void dispatch(fetchWidgetCatalog());
  }, [dispatch, catalogLoaded]);
  const [announcement, setAnnouncement] = useState('');
  const [configTarget, setConfigTarget] = useState<DashboardWidgetInstance | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const configuring = configTarget !== null;
  useEffect(() => onConfiguring(configuring), [configuring, onConfiguring]);
  const arrangeHeadingRef = useRef<HTMLHeadingElement>(null);
  // Another garden's dashboard is shown: an open configuration belongs to a widget of the previous one.
  const [shownViewKey, setShownViewKey] = useState(viewKey);
  if (viewKey !== null && viewKey !== shownViewKey) {
    setShownViewKey(viewKey);
    setConfigTarget(null);
    setConfirmReset(false);
  }

  const activeKeys = useMemo(
    () => new Set(layout.widgets.map((w) => w.widget_key)),
    [layout.widgets],
  );

  const orderedActive = useMemo(() => {
    const placements = placementsForBreakpoint(layout, breakpoint);
    const byId = new Map(layout.widgets.map((w) => [w.instance_id, w]));
    return sortByReadingOrder(placements)
      .map((p) => byId.get(p.instance_id))
      .filter((w): w is DashboardWidgetInstance => Boolean(w));
  }, [layout, breakpoint]);

  // "Saved" is said once it is: a change made elsewhere meanwhile, or a failed write, is reported instead.
  const save = async (next: DashboardLayout | null, announce?: string) => {
    try {
      await saveLayout(next);
    } catch (error) {
      notification.error(t(dashboardSaveErrorKey(error)));
      return false;
    }
    if (announce) setAnnouncement(announce);
    notification.success(t('common.saved'));
    return true;
  };

  // UI-NFR-002 — "Add" gives way to "On the dashboard", and comes back when that is not stored; the focus stays in the
  // row, unless the user has moved it meanwhile.
  const added = useRef<WidgetKey | null>(null);
  useEffect(() => {
    if (added.current === null || document.activeElement !== document.body) return;
    const id = activeKeys.has(added.current) ? statusId(added.current) : addId(added.current);
    document.getElementById(id)?.focus();
  }, [activeKeys]);
  const isFull = layout.widgets.length >= MAX_WIDGETS;
  const handleAdd = (widgetKey: WidgetKey, label: string) => {
    if (isFull) return;
    added.current = widgetKey;
    void save(addWidget(layout, widgetKey), t('dashboard.settings.added', { widget: label })).then((saved) => {
      if (saved && added.current === widgetKey) added.current = null;
    });
  };

  const handleConfigSave = (config: Record<string, unknown>) => {
    if (!configTarget) return;
    void save(setWidgetConfig(layout, configTarget.instance_id, config));
  };

  const labelOf = useWidgetLabel(layout.widgets);
  const grouped = useWidgetCatalogGroups();

  if (status === 'failed') return <ErrorDisplay error="dashboard.loadFailed" onRetry={reload} />;
  if (status !== 'ready' || !shown) return <LoadingSkeleton variant="card" />;

  return (
    <Box data-testid="dashboard-settings-tab">
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: 1,
          mb: 1,
        }}
      >
        <Typography variant="h6">{t('dashboard.settings.title')}</Typography>
        <Button
          startIcon={<RestartAltIcon />}
          onClick={() => setConfirmReset(true)}
          sx={{ minHeight: 48 }}
          data-testid="dashboard-reset"
        >
          {t('dashboard.settings.reset')}
        </Button>
      </Box>
      <Typography sx={{ mb: 1, overflowWrap: 'anywhere' }} data-testid="dashboard-settings-view">
        {t('dashboard.settings.editing', {
          dashboard: dashboardName(t, shown.dashboard),
          view: viewName(t, shown.dashboard, shown.view),
        })}
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {t('dashboard.settings.subtitle')}
      </Typography>

      <Box aria-live="polite" role="status" sx={visuallyHidden}>
        {announcement}
      </Box>

      {/* ── Active widgets: accessible reorder/resize (UI-NFR-002) ── */}
      <Card variant="outlined" sx={{ mb: 3 }}>
        <CardContent>
          <Box
            sx={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: 1,
            }}
          >
            <Typography ref={arrangeHeadingRef} tabIndex={-1} variant="subtitle1">
              {t('dashboard.settings.arrange')}
            </Typography>
            <Stack direction="row" spacing={1} useFlexGap sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
              <ToggleButtonGroup
                size="small"
                exclusive
                value={breakpoint}
                onChange={(_, v) => v && setBreakpoint(v)}
                aria-label={t('dashboard.edit.breakpointSwitcher')}
              >
                <ToggleButton value="lg" sx={{ minWidth: 48, minHeight: 48 }}>
                  {t('dashboard.edit.desktop')}
                </ToggleButton>
                <ToggleButton value="md" sx={{ minWidth: 48, minHeight: 48 }}>
                  {t('dashboard.edit.tablet')}
                </ToggleButton>
                <ToggleButton value="sm" sx={{ minWidth: 48, minHeight: 48 }}>
                  {t('dashboard.edit.mobile')}
                </ToggleButton>
              </ToggleButtonGroup>
              <Button
                size="small"
                onClick={() => void save(copyPlacementsToAllBreakpoints(layout, breakpoint))}
                sx={{ minHeight: 48 }}
              >
                {t('dashboard.edit.applyToAllShort')}
              </Button>
            </Stack>
          </Box>
          <Divider sx={{ my: 1.5 }} />
          {orderedActive.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              {t('dashboard.settings.noActive')}
            </Typography>
          ) : (
            <Stack divider={<Divider flexItem />} spacing={0.5}>
              {orderedActive.map((instance, idx) => {
                const def = widgetDefinition(instance.widget_key);
                const unavailableReasonKey = widgetUnavailableReason(instance.widget_key, instance.shown_at_every_level);
                const label = labelOf(instance);
                return (
                  <Box
                    key={instance.instance_id}
                    // The buttons move below the name when both do not fit (360 px).
                    sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1, py: 0.5 }}
                    data-testid={`dashboard-active-${instance.widget_key}`}
                  >
                    <Box sx={{ flex: '1 1 160px', minWidth: 0 }}>
                      <Typography variant="body2" sx={{ overflowWrap: 'anywhere' }}>
                        {label}
                      </Typography>
                      {unavailableReasonKey && (
                        <Typography variant="caption" color="warning.main">
                          {t('dashboard.unavailable')}: {t(unavailableReasonKey)}
                        </Typography>
                      )}
                    </Box>
                    <Tooltip title={t('dashboard.edit.remove')}>
                      <IconButton
                        size="small"
                        color="error"
                        aria-label={t('dashboard.edit.removeOf', { widget: label })}
                        onClick={() => {
                          // The row leaves with its button: keep the focus in this section (UI-NFR-002).
                          arrangeHeadingRef.current?.focus();
                          void save(
                            removeWidget(layout, instance.instance_id),
                            t('dashboard.edit.removed', { widget: label }),
                          );
                        }}
                        sx={{ minWidth: 48, minHeight: 48 }}
                        data-testid={`dashboard-remove-${instance.widget_key}`}
                      >
                        <DeleteIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                    <Tooltip title={t('dashboard.edit.moveUp')}>
                      <span>
                        <IconButton
                          size="small"
                          disabled={idx === 0}
                          aria-label={t('dashboard.edit.moveUpOf', { widget: label })}
                          onClick={() =>
                            void save(
                              moveWidget(layout, breakpoint, instance.instance_id, 'up'),
                              t('dashboard.edit.movedUp', { widget: label }),
                            )
                          }
                          sx={{ minWidth: 48, minHeight: 48 }}
                          data-testid={`dashboard-up-${instance.widget_key}`}
                        >
                          <ArrowUpwardIcon fontSize="small" />
                        </IconButton>
                      </span>
                    </Tooltip>
                    <Tooltip title={t('dashboard.edit.moveDown')}>
                      <span>
                        <IconButton
                          size="small"
                          disabled={idx === orderedActive.length - 1}
                          aria-label={t('dashboard.edit.moveDownOf', { widget: label })}
                          onClick={() =>
                            void save(
                              moveWidget(layout, breakpoint, instance.instance_id, 'down'),
                              t('dashboard.edit.movedDown', { widget: label }),
                            )
                          }
                          sx={{ minWidth: 48, minHeight: 48 }}
                          data-testid={`dashboard-down-${instance.widget_key}`}
                        >
                          <ArrowDownwardIcon fontSize="small" />
                        </IconButton>
                      </span>
                    </Tooltip>
                    {!unavailableReasonKey && (
                      <>
                        <Tooltip title={t('dashboard.edit.shrink')}>
                          <IconButton
                            size="small"
                            aria-label={t('dashboard.edit.shrinkOf', { widget: label })}
                            onClick={() =>
                              void save(
                                resizeWidget(layout, breakpoint, instance.instance_id, -1, -1),
                                t('dashboard.edit.shrank', { widget: label }),
                              )
                            }
                            sx={{ minWidth: 48, minHeight: 48 }}
                          >
                            <RemoveIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                        <Tooltip title={t('dashboard.edit.grow')}>
                          <IconButton
                            size="small"
                            aria-label={t('dashboard.edit.growOf', { widget: label })}
                            onClick={() =>
                              void save(
                                resizeWidget(layout, breakpoint, instance.instance_id, 1, 1),
                                t('dashboard.edit.grew', { widget: label }),
                              )
                            }
                            sx={{ minWidth: 48, minHeight: 48 }}
                          >
                            <AddIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </>
                    )}
                    {!unavailableReasonKey && def?.hasConfig && (
                      <Tooltip title={t('dashboard.edit.configure')}>
                        <IconButton
                          size="small"
                          aria-label={t('dashboard.edit.configureOf', { widget: label })}
                          onClick={() => setConfigTarget(instance)}
                          sx={{ minWidth: 48, minHeight: 48 }}
                          data-testid={`dashboard-config-${instance.widget_key}`}
                        >
                          <SettingsIcon fontSize="small" />
                        </IconButton>
                      </Tooltip>
                    )}
                  </Box>
                );
              })}
            </Stack>
          )}
        </CardContent>
      </Card>

      {/* ── Widget catalog: one of each kind; more of the same are added on the dashboard ── */}
      {isFull && (
        <Alert severity="info" sx={{ mb: 2 }}>
          {t('dashboard.catalog.full', { max: MAX_WIDGETS })}
        </Alert>
      )}
      {grouped.map(({ category, widgets }) => {
        const categoryHeadingId = `dashboard-category-heading-${category}`;
        return (
          <Accordion key={category} defaultExpanded data-testid={`dashboard-category-${category}`}>
            <AccordionSummary expandIcon={<ExpandMoreIcon />} id={categoryHeadingId}>
              <Typography>{t(`dashboard.categories.${category}`)}</Typography>
            </AccordionSummary>
            {/* role="group" + aria-labelledby link this widget list to its category
              heading so screen-readers announce the context (UI-NFR-002 R-010),
              analog ModulesSettingsTab.tsx (REQ-042). */}
            <AccordionDetails role="group" aria-labelledby={categoryHeadingId}>
              <Stack divider={<Divider flexItem />}>
                {widgets.map((def) => {
                  const reasonKey = widgetUnavailableReason(def.key);
                  const label = t(def.labelKey);
                  return (
                    <Box
                      key={def.key}
                      sx={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 1.5,
                        py: 1,
                        minHeight: 48,
                        opacity: reasonKey ? 0.7 : 1,
                      }}
                      data-testid={`dashboard-widget-row-${def.key}`}
                    >
                      <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                        {/* Below the name: next to it, neither fits a width of 360px. */}
                        <Stack spacing={0.5} sx={{ alignItems: 'flex-start', overflowWrap: 'anywhere' }}>
                          <Typography variant="body1">{label}</Typography>
                          {reasonKey && (
                            <Chip
                              data-testid="dashboard-widget-reason"
                              size="small"
                              icon={<LockIcon />}
                              label={t(reasonKey)}
                              color="default"
                              sx={{ maxWidth: '100%', height: 'auto', minHeight: 24, '& .MuiChip-label': { whiteSpace: 'normal' } }}
                            />
                          )}
                        </Stack>
                        <Typography variant="caption" color="text.secondary">
                          {t(def.descriptionKey)}
                        </Typography>
                      </Box>
                      {activeKeys.has(def.key) ? (
                        <Typography
                          id={statusId(def.key)}
                          tabIndex={-1}
                          variant="body2"
                          color="text.secondary"
                          sx={{ flexShrink: 0, maxWidth: 110, textAlign: 'right' }}
                        >
                          <Box component="span" sx={visuallyHidden}>
                            {`${label}: `}
                          </Box>
                          {t('dashboard.settings.isOnDashboard')}
                        </Typography>
                      ) : (
                        <Button
                          id={addId(def.key)}
                          variant="outlined"
                          startIcon={<AddIcon />}
                          disabled={reasonKey !== null}
                          aria-disabled={isFull || undefined}
                          onClick={() => handleAdd(def.key, label)}
                          aria-label={t('dashboard.catalog.addOf', { widget: label })}
                          sx={{ flexShrink: 0, minHeight: 48, ...(isFull && { opacity: 0.5 }) }}
                          data-testid={`dashboard-add-${def.key}`}
                        >
                          {t('common.add')}
                        </Button>
                      )}
                    </Box>
                  );
                })}
              </Stack>
            </AccordionDetails>
          </Accordion>
        );
      })}

      {configTarget && (
        <WidgetConfigDialog
          open
          widgetKey={configTarget.widget_key}
          label={labelOf(configTarget)}
          config={configTarget.config ?? {}}
          onClose={() => setConfigTarget(null)}
          onSave={handleConfigSave}
        />
      )}
      <ConfirmDialog
        open={confirmReset}
        destructive
        title={t('dashboard.views.resetTitle.view')}
        message={t('dashboard.views.confirm.reset', { name: viewName(t, shown.dashboard, shown.view) })}
        confirmLabel={t('dashboard.views.reset')}
        onConfirm={() => {
          setConfirmReset(false);
          void save(null, t('dashboard.settings.wasReset'));
        }}
        onCancel={() => setConfirmReset(false)}
      />
    </Box>
  );
}
