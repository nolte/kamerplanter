import { useEffect, useMemo, useRef, useState, lazy, Suspense } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, type Location } from 'react-router-dom';
import Box from '@mui/material/Box';
import Stack from '@mui/material/Stack';
import Button from '@mui/material/Button';
import IconButton from '@mui/material/IconButton';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import Alert from '@mui/material/Alert';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Skeleton from '@mui/material/Skeleton';
import useMediaQuery from '@mui/material/useMediaQuery';
import { useTheme } from '@mui/material/styles';
import { visuallyHidden } from '@mui/utils';
import EditIcon from '@mui/icons-material/Edit';
import CloseIcon from '@mui/icons-material/Close';
import SettingsIcon from '@mui/icons-material/Settings';
import DesktopWindowsIcon from '@mui/icons-material/DesktopWindows';
import TabletIcon from '@mui/icons-material/Tablet';
import SmartphoneIcon from '@mui/icons-material/Smartphone';
import DashboardCustomizeIcon from '@mui/icons-material/DashboardCustomize';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingStatus from '@/components/common/LoadingStatus';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import PageTitle from '@/components/layout/PageTitle';
import { kamiStateDashboardWelcome } from '@/assets/brand/illustrations';
import DashboardReadonlyGrid from '@/components/dashboard/DashboardReadonlyGrid';
import { DashboardDataProvider, useDashboardPending } from '@/components/dashboard/DashboardDataContext';
import WidgetConfigDialog from '@/components/dashboard/WidgetConfigDialog';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { fetchWidgetCatalog, fetchAggregated } from '@/store/slices/dashboardSlice';
import { useDashboardLayout } from '@/hooks/useDashboardLayout';
import { useRequestLanguage } from '@/hooks/useRequestLanguage';
import {
  GRID_COLS_BY_BREAKPOINT,
  placementsForBreakpoint,
  widgetDefinition,
  widgetLabelKey,
} from '@/config/dashboardWidgetCatalog';
import {
  moveWidget,
  resizeWidget,
  removeWidget,
  setBreakpointPlacements,
  deriveBreakpointPlacements,
  copyPlacementsToAllBreakpoints,
  setWidgetConfig,
  sortByReadingOrder,
} from '@/lib/dashboardLayoutOps';
import {
  isPersonalizationHintDismissed,
  dismissPersonalizationHint,
} from '@/lib/dashboardLayoutStorage';
import type { DashboardLayout, DashboardWidgetInstance, WidgetPlacement } from '@/api/types';
import { settingsSectionPath } from '@/config/settingsGroups';

const DashboardEditGrid = lazy(() => import('@/components/dashboard/DashboardEditGrid'));

type Breakpoint = 'lg' | 'md' | 'sm';

/** A navigation to the page itself keeps it mounted, and the edit session with it. */
const staysOnDashboard = (current: Location, next: Location) => current.pathname === next.pathname;

/**
 * The dashboard's single loading announcement, as a child of
 * `DashboardDataProvider` rather than inline (#1373).
 *
 * It has to be a child: a component cannot read a context it renders itself, and
 * the signal it needs now includes the self-fetching widgets that register
 * through `usePendingWidget`. Inline, it could only ever see `aggregatedLoading`
 * — which is exactly the defect, the region going empty while two placeholders
 * still stand.
 */
function DashboardLoadingAnnouncement() {
  const { t } = useTranslation();
  const active = useDashboardPending();
  return (
    <LoadingStatus
      active={active}
      label={t('dashboard.loading.announcement')}
      data-testid="dashboard-loading-status"
    />
  );
}

export default function DashboardPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const dispatch = useAppDispatch();
  // The plant grid's species names are worded by the server in the UI language: reload on a switch (#2902).
  const requestLanguage = useRequestLanguage();
  const {
    viewKey,
    status,
    reload,
    layout,
    widgetUnavailableReason,
    isWidgetRenderable,
    catalogLoaded,
    persist,
    save,
    reset,
  } = useDashboardLayout();
  const loaded = status === 'ready';
  const aggregated = useAppSelector((s) => s.dashboard.aggregated);
  // The *aggregate* flag, not the catalogue one. They are different requests
  // with different durations, and the widget placeholders wait for this one.
  const aggregatedLoading = useAppSelector((s) => s.dashboard.aggregatedLoading);

  // REQ-045 §3.8 / UI-NFR-001 — below 600px the edit grid cannot work: its tiles
  // get narrower than the 48px resize handle and dragging is off anyway (#3360).
  const theme = useTheme();
  const isPhone = useMediaQuery(theme.breakpoints.down('sm'));

  const [editMode, setEditMode] = useState(false);
  // Whether the working copy differs from what `enterEdit` cloned.
  const [dirty, setDirty] = useState(false);
  const [breakpoint, setBreakpoint] = useState<Breakpoint>('lg');
  const [working, setWorking] = useState<DashboardLayout | null>(null);
  const [announcement, setAnnouncement] = useState('');
  const [hintDismissed, setHintDismissed] = useState(isPersonalizationHintDismissed());
  const [configTarget, setConfigTarget] = useState<DashboardWidgetInstance | null>(null);
  // #3371 — the write of "Save" is in flight / the last one failed.
  const [saving, setSaving] = useState(false);
  const [saveFailed, setSaveFailed] = useState<'failed' | 'conflict' | null>(null);
  // The state above arrives a render late; the ref stops a second "Save" at once.
  const savingRef = useRef(false);
  const saveButtonRef = useRef<HTMLButtonElement>(null);
  const editSurfaceRef = useRef<HTMLDivElement>(null);
  const tileRemovedRef = useRef(false);
  // REQ-045 §3.8 — unsaved changes were dropped because the garden changed.
  const [editEnded, setEditEnded] = useState(false);
  const [shownViewKey, setShownViewKey] = useState(viewKey);
  const viewKeyRef = useRef(viewKey);
  useEffect(() => {
    viewKeyRef.current = viewKey;
  }, [viewKey]);

  // Parallel initial load (O-001): catalog + aggregated fire independently of
  // the globally-loaded user preferences. The catalog is availability metadata
  // that does not change within a session, so it is fetched once and kept —
  // re-navigating onto the dashboard must not put the cached grid back into a
  // loading state. Same guard as DashboardSettingsTab, the other consumer.
  useEffect(() => {
    if (!catalogLoaded) void dispatch(fetchWidgetCatalog());
  }, [dispatch, catalogLoaded]);

  const activeWidgetKeys = useMemo(() => layout.widgets.map((w) => w.widget_key), [layout.widgets]);
  useEffect(() => {
    if (loaded && activeWidgetKeys.length) void dispatch(fetchAggregated(activeWidgetKeys));
  }, [dispatch, loaded, activeWidgetKeys.join(','), requestLanguage]); // eslint-disable-line react-hooks/exhaustive-deps

  // #3360 — an edit session that is open when the viewport drops below 600px
  // (a rotated phone, a narrowed window). Without unsaved changes it simply
  // ends, here during render, so no frame shows an edit surface on a phone.
  // With unsaved changes it is *paused* instead: the working copy stays, the
  // grid falls back to the read-only preview of it, and Save / Cancel remain —
  // the user decides, nothing is written or dropped on their behalf. An open
  // config dialog keeps the session too: its Save stages into the working
  // copy, and must not turn into an immediate write because the window shrank.
  if (editMode && isPhone && !dirty && configTarget === null) {
    setEditMode(false);
    setWorking(null);
  }

  // REQ-045 §3.8 — an edit session belongs to the view it started on. When another one is shown (the garden was
  // switched, or the active one was refused and re-picked) its working copy must not be saved there: "Save" would
  // name that view's current revision, so no conflict would stop it. The session ends here, during render; a write
  // already on its way is reported by `saveEdit`. No view is shown while the next ones load; "Save" is off then.
  if (viewKey !== null && viewKey !== shownViewKey) {
    setShownViewKey(viewKey);
    setConfigTarget(null);
    if (editMode) {
      setEditMode(false);
      setWorking(null);
      setDirty(false);
      setSaveFailed(null);
      if (dirty && !saving) setEditEnded(true);
    }
  }
  const gridEditable = editMode && !isPhone;
  const editPaused = editMode && isPhone && dirty;

  const effectiveLayout = editMode && working ? working : layout;

  const enterEdit = () => {
    setWorking(structuredClone(layout));
    setDirty(false);
    setSaveFailed(null);
    setEditEnded(false);
    setEditMode(true);
  };
  const cancelEdit = () => {
    setEditMode(false);
    setWorking(null);
    setDirty(false);
    setSaveFailed(null);
  };
  // UI-NFR-008 R-009 (#3371) — the session ends, and the unsaved-changes guard
  // lets go, only once the layout is stored. A failed write keeps the working
  // copy and the dirty state and says so; the store has rolled its optimistic
  // value back by then. After a conflict it holds the version saved elsewhere:
  // saving again replaces that one, and the button says so (REQ-045 §3.2).
  const saveEdit = async () => {
    if (savingRef.current) return;
    if (!working) {
      cancelEdit();
      return;
    }
    const savedViewKey = viewKeyRef.current;
    savingRef.current = true;
    setSaving(true);
    setSaveFailed(null);
    try {
      await save(working);
      cancelEdit();
    } catch (error) {
      if (viewKeyRef.current !== savedViewKey && viewKeyRef.current !== null) setEditEnded(true);
      else setSaveFailed(error === 'conflict' ? 'conflict' : 'failed');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  // The browser drops focus from "Save" while it is disabled. After a failed
  // write, hand it back so a keyboard user can retry from where they were.
  useEffect(() => {
    if (saveFailed && !saving && document.activeElement === document.body) {
      saveButtonRef.current?.focus();
    }
  }, [saveFailed, saving]);

  // UI-NFR-002 — a removed tile takes the focus with it (its button, or the menu that opened from it): keep a
  // keyboard user on the edit surface, or on "Save" when nothing is left to arrange.
  useEffect(() => {
    if (!tileRemovedRef.current) return;
    tileRemovedRef.current = false;
    (editSurfaceRef.current ?? saveButtonRef.current)?.focus();
  }, [working]);

  const mutate = (next: DashboardLayout, announce?: string) => {
    // The copy being written is the one the session ends with: a change made
    // while "Save" is in flight would be dropped with it, unasked.
    if (savingRef.current) return;
    // "Larger" at the maximum size, "Smaller" at the minimum and a config dialog
    // saved unchanged produce the layout the session already holds: no change,
    // nothing to announce, nothing to ask about when leaving (#3371).
    if (JSON.stringify(next) === JSON.stringify(working ?? layout)) return;
    setWorking(next);
    setDirty(true);
    if (announce) setAnnouncement(announce);
  };

  const orderedInstances = useMemo(() => {
    const placements = placementsForBreakpoint(effectiveLayout, breakpoint);
    const byId = new Map(effectiveLayout.widgets.map((w) => [w.instance_id, w]));
    return sortByReadingOrder(placements)
      .map((p) => byId.get(p.instance_id))
      .filter((w): w is DashboardWidgetInstance => Boolean(w));
  }, [effectiveLayout, breakpoint]);

  const widgetProps = (instance: DashboardWidgetInstance) => {
    const idx = orderedInstances.findIndex((w) => w.instance_id === instance.instance_id);
    const label = t(widgetLabelKey(instance.widget_key));
    return {
      isFirst: idx <= 0,
      isLast: idx === orderedInstances.length - 1,
      unavailableReasonKey: widgetUnavailableReason(instance.widget_key),
      hasConfig: widgetDefinition(instance.widget_key)?.hasConfig ?? false,
      onMoveUp: () =>
        mutate(
          moveWidget(working ?? layout, breakpoint, instance.instance_id, 'up'),
          t('dashboard.edit.movedUp', { widget: label }),
        ),
      onMoveDown: () =>
        mutate(
          moveWidget(working ?? layout, breakpoint, instance.instance_id, 'down'),
          t('dashboard.edit.movedDown', { widget: label }),
        ),
      onGrow: () =>
        mutate(
          resizeWidget(working ?? layout, breakpoint, instance.instance_id, 1, 1),
          t('dashboard.edit.grew', { widget: label }),
        ),
      onShrink: () =>
        mutate(
          resizeWidget(working ?? layout, breakpoint, instance.instance_id, -1, -1),
          t('dashboard.edit.shrank', { widget: label }),
        ),
      onRemove: () => {
        tileRemovedRef.current = !savingRef.current;
        mutate(
          removeWidget(working ?? layout, instance.instance_id),
          t('dashboard.edit.removed', { widget: label }),
        );
      },
      onConfigure: () => {
        // Not while "Save" is in flight: the dialog would outlive the session,
        // and its own save would then write at once instead of staging.
        if (!savingRef.current) setConfigTarget(instance);
      },
    };
  };

  const handleGridChange = (placements: WidgetPlacement[]) => {
    const base = working ?? layout;
    // Second line of defence: the edit grid already drops a gesture that moved
    // nothing (a plain click is a drag stop too). Placements equal to the stored
    // ones are no change either and must not mark the session dirty — a dirty
    // session pauses on a phone (#3360) and asks before leaving (#3363).
    const shown = new Map(
      deriveBreakpointPlacements(base, breakpoint, GRID_COLS_BY_BREAKPOINT[breakpoint]).map((p) => [
        p.instance_id,
        p,
      ]),
    );
    const unchanged =
      placements.length === shown.size &&
      placements.every((p) => {
        const s = shown.get(p.instance_id);
        return s !== undefined && s.x === p.x && s.y === p.y && s.w === p.w && s.h === p.h;
      });
    if (unchanged) return;
    mutate(setBreakpointPlacements(base, breakpoint, placements));
  };

  const handleConfigSave = (config: Record<string, unknown>) => {
    if (!configTarget) return;
    const base = working ?? layout;
    const next = setWidgetConfig(base, configTarget.instance_id, config);
    if (editMode) mutate(next);
    else persist(next);
  };

  const dismissHint = () => {
    dismissPersonalizationHint();
    setHintDismissed(true);
  };

  // The edit surface shows unavailable widgets as well, so they can be removed there (REQ-045 §3.6).
  const isEmpty = !effectiveLayout.widgets.some((w) => gridEditable || isWidgetRenderable(w.widget_key));

  return (
    <Box data-testid="dashboard-page">
      {/*
        UI-NFR-008 R-007 (#3363) — an edit session with unsaved changes asks
        before a navigation drops its working copy, at every width. That covers
        the session paused below 600px too (#3360), whose read-only preview has
        tiles that are links again (#439). A navigation that stays on this
        page (the sidebar's own dashboard entry) keeps the session and passes.
      */}
      <UnsavedChangesGuard dirty={editMode && dirty} allowNavigation={staysOnDashboard} />
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          flexWrap: 'wrap',
          gap: 1,
        }}
      >
        <PageTitle title={t('pages.dashboard.title')} />
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          {gridEditable && (
            <ToggleButtonGroup
              size="small"
              exclusive
              value={breakpoint}
              onChange={(_, v) => v && setBreakpoint(v)}
              aria-label={t('dashboard.edit.breakpointSwitcher')}
            >
              <ToggleButton
                value="lg"
                aria-label={t('dashboard.edit.desktop')}
                sx={{ minWidth: 48, minHeight: 48 }}
              >
                <DesktopWindowsIcon fontSize="small" />
              </ToggleButton>
              <ToggleButton
                value="md"
                aria-label={t('dashboard.edit.tablet')}
                sx={{ minWidth: 48, minHeight: 48 }}
              >
                <TabletIcon fontSize="small" />
              </ToggleButton>
              <ToggleButton
                value="sm"
                aria-label={t('dashboard.edit.mobile')}
                sx={{ minWidth: 48, minHeight: 48 }}
              >
                <SmartphoneIcon fontSize="small" />
              </ToggleButton>
            </ToggleButtonGroup>
          )}
          {gridEditable && (
            <Tooltip title={t('dashboard.edit.applyToAll')}>
              <Button
                size="small"
                startIcon={<DashboardCustomizeIcon />}
                disabled={saving}
                onClick={() =>
                  mutate(copyPlacementsToAllBreakpoints(working ?? layout, breakpoint))
                }
                sx={{ minHeight: 48 }}
              >
                {t('dashboard.edit.applyToAllShort')}
              </Button>
            </Tooltip>
          )}
          <Tooltip title={t('dashboard.manageWidgets')}>
            <IconButton
              aria-label={t('dashboard.manageWidgets')}
              onClick={() => navigate(settingsSectionPath('dashboard'))}
              sx={{ minWidth: 48, minHeight: 48 }}
              data-testid="dashboard-manage-link"
            >
              <SettingsIcon />
            </IconButton>
          </Tooltip>
          {editMode ? (
            <>
              <Button
                onClick={cancelEdit}
                disabled={saving}
                sx={{ minHeight: 48 }}
                data-testid="dashboard-edit-cancel"
              >
                {t('common.cancel')}
              </Button>
              <Button
                ref={saveButtonRef}
                variant="contained"
                onClick={() => void saveEdit()}
                loading={saving}
                disabled={!loaded}
                sx={{ minHeight: 48 }}
                data-testid="dashboard-edit-save"
              >
                {saveFailed === 'conflict' ? t('dashboard.edit.saveAnyway') : t('common.save')}
              </Button>
            </>
          ) : (
            // #3360 — not offered below 600px; the hint below says where to go.
            !isPhone && (
              <Button
                variant="outlined"
                startIcon={<EditIcon />}
                // A save that outlived its session (#3360 ends a session without
                // changes below 600px) must not close the next one when it lands.
                // Nor may an edit start on a dashboard that is not loaded.
                disabled={saving || !loaded}
                onClick={enterEdit}
                sx={{ minHeight: 48 }}
                data-testid="dashboard-edit-toggle"
              >
                {t('dashboard.edit.enter')}
              </Button>
            )
          )}
        </Stack>
      </Box>

      {!editMode && isPhone && (
        <Typography
          variant="body2"
          color="text.secondary"
          sx={{ mb: 2 }}
          data-testid="dashboard-edit-phone-hint"
        >
          {t('dashboard.edit.phoneHint')}
        </Typography>
      )}

      {editPaused && (
        <Alert severity="warning" sx={{ mb: 2 }} data-testid="dashboard-edit-paused">
          {t('dashboard.edit.pausedOnPhone')}
        </Alert>
      )}

      {editMode && saveFailed && (
        <Alert
          severity={saveFailed === 'conflict' ? 'warning' : 'error'}
          sx={{ mb: 2 }}
          data-testid={`dashboard-edit-save-${saveFailed}`}
        >
          {t(saveFailed === 'conflict' ? 'dashboard.edit.saveConflict' : 'dashboard.edit.saveFailed')}
        </Alert>
      )}

      {editEnded && (
        <Alert
          severity="warning"
          onClose={() => setEditEnded(false)}
          sx={{ mb: 2 }}
          data-testid="dashboard-edit-ended"
        >
          {t('dashboard.edit.endedByGardenChange')}
        </Alert>
      )}

      {/* The first-use coachmark advertises "Edit"; the phone hint replaces it. */}
      {!editMode && !isPhone && !hintDismissed && (
        <Alert
          severity="info"
          action={
            <IconButton
              aria-label={t('common.close')}
              color="inherit"
              size="small"
              onClick={dismissHint}
              sx={{ minWidth: 48, minHeight: 48 }}
            >
              <CloseIcon fontSize="small" />
            </IconButton>
          }
          sx={{ mb: 2 }}
          data-testid="dashboard-coachmark"
        >
          {t('dashboard.coachmark')}
        </Alert>
      )}

      <Box aria-live="polite" role="status" sx={visuallyHidden}>
        {announcement}
      </Box>

      {status === 'failed' ? (
        <ErrorDisplay error="dashboard.loadFailed" onRetry={reload} />
      ) : loaded && isEmpty ? (
        <Box sx={{ textAlign: 'center', py: 8 }} data-testid="dashboard-empty-state">
          <Box
            component="img"
            src={kamiStateDashboardWelcome}
            alt=""
            aria-hidden="true"
            sx={{ maxHeight: 180, maxWidth: '100%', objectFit: 'contain', mb: 2, opacity: 0.85 }}
          />
          <Typography variant="h6" component="h2" gutterBottom>
            {t('dashboard.empty.title')}
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
            {t('dashboard.empty.hint')}
          </Typography>
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={2}
            sx={{ justifyContent: 'center' }}
          >
            <Button
              variant="contained"
              onClick={() => navigate(settingsSectionPath('dashboard'))}
              sx={{ minHeight: 48 }}
            >
              {t('dashboard.empty.chooseWidgets')}
            </Button>
            <Button
              variant="outlined"
              onClick={reset}
              sx={{ minHeight: 48 }}
              data-testid="dashboard-empty-reset"
            >
              {t('dashboard.empty.restoreDefault')}
            </Button>
          </Stack>
        </Box>
      ) : (
        <DashboardDataProvider value={{ payloads: aggregated, loading: aggregatedLoading || !loaded }}>
          {/*
            Issue #1337 item 1 — the dashboard's single loading announcement.

            Every other loading placeholder in this frontend pairs its `aria-busy`
            wrapper with its own `LoadingStatus` live region (#1324/#1329). Five
            regions announcing the same FETCH is chatter, so the dashboard has
            exactly one loading announcer, mounted here.

            One *loading* announcer, not one region: the edit-mode move/resize
            announcer above is a second `role="status"` and stays separate on
            purpose. The two have disjoint sources and lifetimes, and merging them
            would let one message silently overwrite the other when a layout edit
            and a refetch land together. `DashboardPageLoadingAnnouncement.test.tsx`
            pins that separation through its `speakingRegions` helper.

            **#1373 closed the gap this comment used to describe as open.** The two
            self-fetching widgets — `weather_forecast` and `winter_protection` —
            are no longer outside the signal: they register through
            `usePendingWidget`, and `DashboardLoadingAnnouncement` reads the
            combined value. The region now stays active until every visible
            placeholder is gone, which is what it always claimed.

            The per-widget payload flag stays separate from that combined value on
            purpose; see the note in `DashboardDataContext`.
          */}
          <DashboardLoadingAnnouncement />
          {!loaded ? (
            <Skeleton variant="rounded" height={400} data-testid="dashboard-layout-loading" />
          ) : gridEditable ? (
            // Inert while "Save" is in flight (#3371): no drag, no tile menu.
            <Box
              ref={editSurfaceRef}
              tabIndex={-1}
              role="group"
              aria-label={t('pages.dashboard.title')}
              inert={saving}
              data-testid="dashboard-edit-surface"
            >
              <Suspense fallback={<Skeleton variant="rounded" height={400} />}>
                <DashboardEditGrid
                  layout={effectiveLayout}
                  breakpoint={breakpoint}
                  onChange={handleGridChange}
                  widgetProps={widgetProps}
                />
              </Suspense>
            </Box>
          ) : (
            <DashboardReadonlyGrid layout={effectiveLayout} renderableKeys={isWidgetRenderable} />
          )}
        </DashboardDataProvider>
      )}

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
