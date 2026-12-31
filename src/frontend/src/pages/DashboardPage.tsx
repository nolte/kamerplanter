import { useCallback, useEffect, useMemo, useRef, useState, lazy, Suspense } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate, useParams, type Location } from 'react-router-dom';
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
import AddIcon from '@mui/icons-material/Add';
import SettingsIcon from '@mui/icons-material/Settings';
import DesktopWindowsIcon from '@mui/icons-material/DesktopWindows';
import TabletIcon from '@mui/icons-material/Tablet';
import SmartphoneIcon from '@mui/icons-material/Smartphone';
import DashboardCustomizeIcon from '@mui/icons-material/DashboardCustomize';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import ErrorDisplay from '@/components/common/ErrorDisplay';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import LoadingStatus from '@/components/common/LoadingStatus';
import UnsavedChangesGuard from '@/components/form/UnsavedChangesGuard';
import PageTitle from '@/components/layout/PageTitle';
import { kamiStateDashboardWelcome } from '@/assets/brand/illustrations';
import DashboardViewNav, { DASHBOARD_PANEL_ID, dashboardTabId } from '@/components/dashboard/DashboardViewNav';
import DashboardReadonlyGrid from '@/components/dashboard/DashboardReadonlyGrid';
import { DashboardDataProvider, useDashboardPending } from '@/components/dashboard/DashboardDataContext';
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { fetchWidgetCatalog, fetchAggregated } from '@/store/slices/dashboardSlice';
import { setBreadcrumbs } from '@/store/slices/uiSlice';
import { useDashboardEditSession } from '@/hooks/useDashboardEditSession';
import { useDashboardLayout } from '@/hooks/useDashboardLayout';
import { useNotification } from '@/hooks/useNotification';
import { useWidgetLabel } from '@/hooks/useWidgetLabel';
import { useRequestLanguage } from '@/hooks/useRequestLanguage';
import {
  GRID_COLS_BY_BREAKPOINT,
  placementsForBreakpoint,
  widgetDefinition,
  type WidgetKey,
} from '@/config/dashboardWidgetCatalog';
import {
  addWidget,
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
import { DEFAULT_DASHBOARD_PATH, dashboardTitle, viewName } from '@/lib/dashboardAddress';
import { dashboardSaveErrorKey } from '@/lib/dashboardErrors';
import { rememberDashboardView } from '@/lib/lastDashboardView';
import type { DashboardLayout, DashboardWidgetInstance, WidgetPlacement } from '@/api/types';
import { settingsSectionPath } from '@/config/settingsGroups';

const DashboardEditGrid = lazy(() => import('@/components/dashboard/DashboardEditGrid'));
const WidgetCatalogDialog = lazy(() => import('@/components/dashboard/WidgetCatalogDialog'));
const WidgetConfigDialog = lazy(() => import('@/components/dashboard/WidgetConfigDialog'));
const NotFoundPage = lazy(() => import('@/pages/NotFoundPage'));

type Breakpoint = 'lg' | 'md' | 'sm';

/** The page's own way out of an address the garden that is active now does not have. */
const GARDEN_CHANGED = { gardenChanged: true };

/**
 * What needs no question about unsaved changes: a navigation to the address itself keeps the page and the edit session,
 * and after a garden change there is nothing left to stay for.
 */
const passesUnasked = (current: Location, next: Location) =>
  current.pathname === next.pathname || (next.state as typeof GARDEN_CHANGED | null)?.gardenChanged === true;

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
  const notification = useNotification();
  // The plant grid's species names are worded by the server in the UI language: reload on a switch (#2902).
  const requestLanguage = useRequestLanguage();
  // REQ-045 §3.10 — `/dashboard/<dashboard>/<view>`; without them the first view of the default dashboard.
  const { dashboardKey, viewId } = useParams();
  const { key: visit } = useLocation();
  const place = `${dashboardKey ?? ''}/${viewId ?? ''}`;
  const {
    viewKey,
    shown,
    dashboards,
    status,
    reload,
    layout,
    levelDefault,
    widgetUnavailableReason,
    isWidgetRenderable,
    catalogLoaded,
    persist,
    save,
  } = useDashboardLayout({ dashboardKey, viewId });
  const loaded = status === 'ready';
  const aggregated = useAppSelector((s) => s.dashboard.aggregated);
  // The *aggregate* flag, not the catalogue one. They are different requests
  // with different durations, and the widget placeholders wait for this one.
  const aggregatedLoading = useAppSelector((s) => s.dashboard.aggregatedLoading);

  // REQ-045 §3.8 / UI-NFR-001 — below 600px the edit grid cannot work: its tiles
  // get narrower than the 48px resize handle and dragging is off anyway (#3360).
  const theme = useTheme();
  const isPhone = useMediaQuery(theme.breakpoints.down('sm'));

  const [breakpoint, setBreakpoint] = useState<Breakpoint>('lg');
  const [announcement, setAnnouncement] = useState('');
  const [hintDismissed, setHintDismissed] = useState(isPersonalizationHintDismissed());
  const [configTarget, setConfigTarget] = useState<DashboardWidgetInstance | null>(null);
  const [catalogOpen, setCatalogOpen] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const session = useDashboardEditSession({
    layout,
    viewKey,
    place,
    isPhone,
    staging: configTarget !== null || catalogOpen,
    save,
  });
  const { editing: editMode, working, dirty, saving, saveFailed, garden } = session;
  const pageRef = useRef<HTMLDivElement>(null);
  const saveButtonRef = useRef<HTMLButtonElement>(null);
  const editButtonRef = useRef<HTMLButtonElement>(null);
  const addButtonRef = useRef<HTMLButtonElement>(null);
  const editSurfaceRef = useRef<HTMLDivElement>(null);
  const tileRemovedRef = useRef(false);

  // An open configuration belongs to a widget of the view it was opened on.
  const [shownViewKey, setShownViewKey] = useState(viewKey);
  if (viewKey !== null && viewKey !== shownViewKey) {
    setShownViewKey(viewKey);
    setConfigTarget(null);
    setConfirmReset(false);
  }
  // REQ-045 §3.8 — nothing is added on the dashboard below 600px, and nothing outside an edit session.
  if (catalogOpen && (isPhone || !editMode)) setCatalogOpen(false);

  // REQ-045 §3.10 — the other garden does not have the address of this one's view.
  const shownGarden = useRef(garden);
  useEffect(() => {
    const before = shownGarden.current;
    shownGarden.current = garden;
    if (before === undefined || before === garden) return;
    if (dashboardKey !== undefined) navigate(DEFAULT_DASHBOARD_PATH, { replace: true, state: GARDEN_CHANGED });
  }, [garden, dashboardKey, navigate]);

  // The view the user is just deleting at its own address: it is gone a moment before the page is somewhere else. Until
  // then the navigation stays, which knows where to go and where to put the focus. It counts for this visit only, and
  // every navigation begins another one, also to the same address.
  const [leaving, setLeaving] = useState<string | null>(null);
  const [lastShown, setLastShown] = useState(shown);
  if (shown !== null && shown !== lastShown) setLastShown(shown);
  const navigated = shown ?? (leaving === visit ? lastShown : null);

  // REQ-045 §3.8 — what the settings section edits on a phone when it is opened directly.
  const shownDashboard = shown?.dashboard.key;
  const shownView = shown?.view.view_id;
  useEffect(() => {
    if (shownDashboard && shownView) rememberDashboardView(garden, { dashboardKey: shownDashboard, viewId: shownView });
  }, [garden, shownDashboard, shownView]);

  const title = navigated ? dashboardTitle(t, navigated.dashboard, navigated.view) : t('pages.dashboard.title');
  useEffect(() => {
    if (!shown || dashboardKey === undefined) return;
    dispatch(setBreadcrumbs([{ label: 'nav.dashboard', path: DEFAULT_DASHBOARD_PATH }, { label: title }]));
    return () => void dispatch(setBreadcrumbs([]));
  }, [dispatch, shown, dashboardKey, title]);

  // UI-NFR-002 — where the focus goes when what held it is gone.
  const focusTitle = useCallback(() => {
    const heading = pageRef.current?.querySelector<HTMLElement>('h1');
    heading?.setAttribute('tabindex', '-1');
    heading?.focus();
  }, []);

  // Parallel initial load (O-001): catalog + aggregated fire independently of
  // the globally-loaded user preferences. The catalog is availability metadata
  // that does not change within a session, so it is fetched once and kept —
  // re-navigating onto the dashboard must not put the cached grid back into a
  // loading state. Same guard as DashboardSettingsTab, the other consumer.
  useEffect(() => {
    if (!catalogLoaded) void dispatch(fetchWidgetCatalog());
  }, [dispatch, catalogLoaded]);

  // Those of the working copy too, so a widget just added shows its data while it is arranged.
  const activeWidgetKeys = useMemo(
    () => [...new Set([...layout.widgets, ...(working?.widgets ?? [])].map((w) => w.widget_key))],
    [layout.widgets, working?.widgets],
  );
  useEffect(() => {
    if (loaded && activeWidgetKeys.length) void dispatch(fetchAggregated(activeWidgetKeys));
  }, [dispatch, loaded, activeWidgetKeys.join(','), requestLanguage]); // eslint-disable-line react-hooks/exhaustive-deps

  const gridEditable = editMode && !isPhone;
  const editPaused = editMode && isPhone && dirty;
  // The view was deleted elsewhere while it is being edited here.
  const viewGone = editMode && loaded && !shown;

  const effectiveLayout = editMode && working ? working : layout;

  // The browser drops focus from "Save" while it is disabled. After a failed
  // write, hand it back so a keyboard user can retry from where they were.
  useEffect(() => {
    if (saveFailed && !saving && document.activeElement === document.body) {
      saveButtonRef.current?.focus();
    }
  }, [saveFailed, saving]);

  // UI-NFR-002 — "Save" and "Cancel" leave with the session.
  const wasEditing = useRef(false);
  useEffect(() => {
    if (wasEditing.current && !editMode && document.activeElement === document.body) {
      if (editButtonRef.current) editButtonRef.current.focus();
      else focusTitle();
    }
    wasEditing.current = editMode;
  }, [editMode, focusTitle]);

  // UI-NFR-002 — a removed tile takes the focus with it (its button, or the menu that opened from it): keep a
  // keyboard user on the edit surface, or on "Save" when nothing is left to arrange.
  useEffect(() => {
    if (!tileRemovedRef.current) return;
    tileRemovedRef.current = false;
    (editSurfaceRef.current ?? saveButtonRef.current)?.focus();
  }, [working]);

  const mutate = (next: DashboardLayout, announce?: string) => {
    if (session.change(next) && announce) setAnnouncement(announce);
  };

  // UI-NFR-002 — what opened the catalog may be gone (the gear, the button of the empty dashboard).
  const catalogWasOpen = useRef(false);
  useEffect(() => {
    if (catalogWasOpen.current && !catalogOpen) addButtonRef.current?.focus();
    catalogWasOpen.current = catalogOpen;
  }, [catalogOpen]);

  // A save that outlived its session (#3360 ends a session without
  // changes below 600px) must not close the next one when it lands.
  // Nor may an edit start on a dashboard that is not loaded, or is just being deleted or reset.
  const canEdit = loaded && !saving && leaving !== visit;
  const labelOf = useWidgetLabel(effectiveLayout.widgets);
  const addWidgets = () => {
    if (isPhone) {
      const state = shown && { dashboardView: { dashboardKey: shown.dashboard.key, viewId: shown.view.view_id } };
      navigate(settingsSectionPath('dashboard'), { state });
      return;
    }
    if (!canEdit || session.isSaving()) return;
    if (!editMode) session.enter();
    setCatalogOpen(true);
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
    const label = labelOf(instance);
    return {
      label,
      isFirst: idx <= 0,
      isLast: idx === orderedInstances.length - 1,
      unavailableReasonKey: widgetUnavailableReason(instance.widget_key, instance.shown_at_every_level),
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
        tileRemovedRef.current = !session.isSaving();
        mutate(
          removeWidget(working ?? layout, instance.instance_id),
          t('dashboard.edit.removed', { widget: label }),
        );
      },
      onConfigure: () => {
        // Not while "Save" is in flight: the dialog would outlive the session,
        // and its own save would then write at once instead of staging.
        if (!session.isSaving()) setConfigTarget(instance);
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

  const restoreDefault = async () => {
    setConfirmReset(false);
    focusTitle();
    try {
      await save(null);
    } catch (error) {
      notification.error(t(dashboardSaveErrorKey(error)));
    }
  };

  const dismissHint = () => {
    dismissPersonalizationHint();
    setHintDismissed(true);
    focusTitle();
  };

  // The edit surface shows unavailable widgets as well, so they can be removed there (REQ-045 §3.6).
  // Without them a view may show nothing and still not be empty: its widgets come back.
  const isUnavailable = effectiveLayout.widgets.length > 0;
  const isEmpty = !effectiveLayout.widgets.some((w) => gridEditable || isWidgetRenderable(w.widget_key, w.shown_at_every_level));

  if (loaded && !shown && !editMode && leaving !== visit) {
    return (
      <Suspense fallback={<LoadingSkeleton variant="card" />}>
        <NotFoundPage hint={t('dashboard.views.notFoundHint')} takesFocus />
      </Suspense>
    );
  }

  const hasTabs = shown !== null && shown.dashboard.views.length > 1;

  return (
    <Box ref={pageRef} data-testid="dashboard-page">
      {/*
        UI-NFR-008 R-007 (#3363) — an edit session with unsaved changes asks
        before a navigation drops its working copy, at every width. That covers
        the session paused below 600px too (#3360), whose read-only preview has
        tiles that are links again (#439). A navigation that stays on this
        page (the sidebar's own dashboard entry) keeps the session and passes.
      */}
      <UnsavedChangesGuard dirty={editMode && dirty} allowNavigation={passesUnasked} />
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          flexWrap: 'wrap',
          gap: 1,
        }}
      >
        <PageTitle title={title} />
        <Stack direction="row" spacing={1} useFlexGap sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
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
          {gridEditable ? (
            <Button
              ref={addButtonRef}
              variant="outlined"
              startIcon={<AddIcon />}
              disabled={saving}
              onClick={addWidgets}
              sx={{ minHeight: 48 }}
              data-testid="dashboard-add-widget"
            >
              {t('dashboard.catalog.title')}
            </Button>
          ) : (
            <Tooltip title={t('dashboard.manageWidgets')}>
              <IconButton
                aria-label={t('dashboard.manageWidgets')}
                aria-disabled={(!isPhone && !canEdit) || undefined}
                onClick={addWidgets}
                sx={{ minWidth: 48, minHeight: 48 }}
                data-testid="dashboard-manage-link"
              >
                <SettingsIcon />
              </IconButton>
            </Tooltip>
          )}
          {editMode ? (
            <>
              <Button
                onClick={session.cancel}
                disabled={saving}
                sx={{ minHeight: 48 }}
                data-testid="dashboard-edit-cancel"
              >
                {t('common.cancel')}
              </Button>
              <Button
                ref={saveButtonRef}
                variant="contained"
                onClick={() => void session.save()}
                loading={saving}
                disabled={!loaded || !shown}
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
                ref={editButtonRef}
                variant="outlined"
                startIcon={<EditIcon />}
                disabled={!canEdit}
                onClick={session.enter}
                sx={{ minHeight: 48 }}
                data-testid="dashboard-edit-toggle"
              >
                {t('dashboard.edit.enter')}
              </Button>
            )
          )}
        </Stack>
      </Box>

      {navigated && (
        <DashboardViewNav
          shown={navigated}
          dashboards={dashboards}
          levelDefault={levelDefault}
          unavailableReason={widgetUnavailableReason}
          locked={editMode}
          onLeaving={(isLeaving) => setLeaving(isLeaving ? visit : null)}
          focusTitle={focusTitle}
        />
      )}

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

      {viewGone && (
        <Alert severity="warning" sx={{ mb: 2 }} data-testid="dashboard-edit-gone">
          {t('dashboard.edit.viewGone')}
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

      {session.ended && (
        <Alert
          severity="warning"
          onClose={() => {
            session.dismissEnded();
            focusTitle();
          }}
          sx={{ mb: 2 }}
          data-testid="dashboard-edit-ended"
        >
          {t(session.ended === 'garden' ? 'dashboard.edit.endedByGardenChange' : 'dashboard.edit.endedByOtherView')}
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

      <Box
        id={DASHBOARD_PANEL_ID}
        {...(hasTabs && { role: 'tabpanel', 'aria-labelledby': dashboardTabId(shown.view.view_id) })}
      >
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
              {t(isUnavailable ? 'dashboard.empty.unavailableTitle' : 'dashboard.empty.title')}
            </Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
              {t(isUnavailable ? 'dashboard.empty.unavailableHint' : 'dashboard.empty.hint')}
            </Typography>
            <Stack
              direction={{ xs: 'column', sm: 'row' }}
              spacing={2}
              sx={{ justifyContent: 'center' }}
            >
              <Button
                variant="contained"
                onClick={addWidgets}
                sx={{ minHeight: 48 }}
                data-testid="dashboard-empty-choose"
              >
                {t('dashboard.empty.chooseWidgets')}
              </Button>
              {!editMode && !isUnavailable && (
                <Button
                  variant="outlined"
                  onClick={() => setConfirmReset(true)}
                  sx={{ minHeight: 48 }}
                  data-testid="dashboard-empty-reset"
                >
                  {t('dashboard.empty.restoreDefault')}
                </Button>
              )}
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
              <DashboardReadonlyGrid layout={effectiveLayout} isRenderable={isWidgetRenderable} />
            )}
          </DashboardDataProvider>
        )}
      </Box>

      {confirmReset && shown && (
        <ConfirmDialog
          open
          destructive
          title={t('dashboard.views.resetTitle.view')}
          message={t('dashboard.views.confirm.reset', { name: viewName(t, shown.dashboard, shown.view) })}
          confirmLabel={t('dashboard.views.reset')}
          onConfirm={() => void restoreDefault()}
          onCancel={() => setConfirmReset(false)}
        />
      )}
      <Suspense fallback={null}>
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
        {catalogOpen && (
          <WidgetCatalogDialog
            widgets={effectiveLayout.widgets}
            unavailableReason={widgetUnavailableReason}
            onAdd={(key: WidgetKey) => mutate(addWidget(working ?? layout, key))}
            onClose={() => setCatalogOpen(false)}
          />
        )}
      </Suspense>
    </Box>
  );
}
