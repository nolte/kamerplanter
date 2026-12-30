import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNotification } from '@/hooks/useNotification';
import Box from '@mui/material/Box';
import Typography from '@mui/material/Typography';
import Accordion from '@mui/material/Accordion';
import AccordionSummary from '@mui/material/AccordionSummary';
import AccordionDetails from '@mui/material/AccordionDetails';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Switch from '@mui/material/Switch';
import Button from '@mui/material/Button';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import Chip from '@mui/material/Chip';
import Divider from '@mui/material/Divider';
import Stack from '@mui/material/Stack';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import { visuallyHidden } from '@mui/utils';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import DeleteIcon from '@mui/icons-material/Delete';
import AddIcon from '@mui/icons-material/Add';
import RemoveIcon from '@mui/icons-material/Remove';
import SettingsIcon from '@mui/icons-material/Settings';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import LockIcon from '@mui/icons-material/Lock';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import WidgetConfigDialog from '@/components/dashboard/WidgetConfigDialog';
import { useAppDispatch } from '@/store/hooks';
import type { DashboardSaveRefusal } from '@/store/slices/userPreferencesSlice';
import { fetchWidgetCatalog } from '@/store/slices/dashboardSlice';
import { useDashboardLayout } from '@/hooks/useDashboardLayout';
import { useSmartHomeEnabled } from '@/hooks/useSmartHomeEnabled';
import {
  dashboardWidgetCatalog,
  WIDGET_CATEGORIES,
  placementsForBreakpoint,
  widgetDefinition,
  widgetLabelKey,
  type WidgetKey,
} from '@/config/dashboardWidgetCatalog';
import {
  toggleWidget,
  moveWidget,
  removeWidget,
  resizeWidget,
  setWidgetConfig,
  copyPlacementsToAllBreakpoints,
  sortByReadingOrder,
} from '@/lib/dashboardLayoutOps';
import type { DashboardLayout, DashboardWidgetInstance } from '@/api/types';

type Breakpoint = 'lg' | 'md' | 'sm';

/**
 * REQ-045 §3.8 — the primary, fully keyboard-accessible personalization surface
 * (Settings → Dashboard, deep-link /settings/display#dashboard). Add/remove widgets,
 * per-widget config, accessible reorder/resize (UI-NFR-002), per-breakpoint
 * editing, and reset-to-default.
 */
export default function DashboardSettingsTab() {
  const { t } = useTranslation();
  const notification = useNotification();
  const dispatch = useAppDispatch();
  const { viewKey, status, reload, layout, catalogByKey, catalogLoaded, widgetUnavailableReason, save: saveLayout } =
    useDashboardLayout();
  const { isSmartHomeEnabled } = useSmartHomeEnabled();
  const [breakpoint, setBreakpoint] = useState<Breakpoint>('lg');

  // The settings tab is reachable directly via /settings/display#dashboard without
  // visiting /dashboard first — load the server-authoritative widget catalog so
  // gated widgets show as locked (not silently toggleable).
  useEffect(() => {
    if (!catalogLoaded) void dispatch(fetchWidgetCatalog());
  }, [dispatch, catalogLoaded]);
  const [announcement, setAnnouncement] = useState('');
  const [configTarget, setConfigTarget] = useState<DashboardWidgetInstance | null>(null);
  const arrangeHeadingRef = useRef<HTMLHeadingElement>(null);
  // Another garden's dashboard is shown: an open configuration belongs to a widget of the previous one.
  const [shownViewKey, setShownViewKey] = useState(viewKey);
  if (viewKey !== null && viewKey !== shownViewKey) {
    setShownViewKey(viewKey);
    setConfigTarget(null);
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
      const refusal = error as DashboardSaveRefusal;
      if (refusal === 'conflict') notification.error(t('dashboard.settings.saveConflict'));
      else if (refusal === 'otherDashboard') notification.error(t('dashboard.settings.gardenChanged'));
      else notification.error(t('dashboard.settings.saveFailed'));
      return;
    }
    if (announce) setAnnouncement(announce);
    notification.success(t('common.saved'));
  };

  const handleToggle = (widgetKey: WidgetKey) => {
    void save(toggleWidget(layout, widgetKey));
  };

  const handleConfigSave = (config: Record<string, unknown>) => {
    if (!configTarget) return;
    void save(setWidgetConfig(layout, configTarget.instance_id, config));
  };

  const grouped = useMemo(
    () =>
      WIDGET_CATEGORIES.map((category) => ({
        category,
        widgets: Object.values(dashboardWidgetCatalog).filter(
          (w) =>
            w.category === category &&
            // Issue #587: hide sensor/monitoring widgets from the picker entirely
            // while smart home is off (AC: "weder gerendert noch im Picker").
            (!w.requiresSmartHome || isSmartHomeEnabled),
        ),
      })).filter((group) => group.widgets.length > 0),
    [isSmartHomeEnabled],
  );

  if (status === 'failed') return <ErrorDisplay error="dashboard.loadFailed" onRetry={reload} />;
  if (status !== 'ready') return <LoadingSkeleton variant="card" />;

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
          onClick={() => void save(null)}
          sx={{ minHeight: 48 }}
          data-testid="dashboard-reset"
        >
          {t('dashboard.settings.reset')}
        </Button>
      </Box>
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
            <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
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
                const unavailableReasonKey = widgetUnavailableReason(instance.widget_key);
                const label = t(widgetLabelKey(instance.widget_key));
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
                    {/* The way to clean up below 600 px, where there is no edit mode (REQ-045 §3.6). */}
                    {unavailableReasonKey && (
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
                    )}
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

      {/* ── Widget catalog: add / remove ── */}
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
                  const entry = catalogByKey.get(def.key);
                  const gated = entry ? !entry.available : false;
                  const checked = activeKeys.has(def.key);
                  return (
                    <Box
                      key={def.key}
                      sx={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 1.5,
                        py: 1,
                        minHeight: 48,
                        opacity: gated ? 0.6 : 1,
                      }}
                      data-testid={`dashboard-widget-row-${def.key}`}
                    >
                      <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
                          <Typography variant="body1">{t(def.labelKey)}</Typography>
                          {gated && (
                            <Chip
                              size="small"
                              icon={<LockIcon />}
                              label={t(entry?.unavailable_reason ?? 'dashboard.gate.moduleHidden')}
                              color="default"
                            />
                          )}
                        </Stack>
                        <Typography variant="caption" color="text.secondary">
                          {t(def.descriptionKey)}
                        </Typography>
                      </Box>
                      <Switch
                        checked={checked}
                        disabled={gated}
                        onChange={() => handleToggle(def.key)}
                        slotProps={{ input: { 'aria-label': t(def.labelKey) } }}
                        data-testid={`dashboard-switch-${def.key}`}
                      />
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
          config={configTarget.config ?? {}}
          onClose={() => setConfigTarget(null)}
          onSave={handleConfigSave}
        />
      )}
    </Box>
  );
}
