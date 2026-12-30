import { lazy, Suspense, useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import Box from '@mui/material/Box';
import MenuItem from '@mui/material/MenuItem';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import AddIcon from '@mui/icons-material/Add';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import ArrowForwardIcon from '@mui/icons-material/ArrowForward';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import DeleteIcon from '@mui/icons-material/Delete';
import DriveFileRenameOutlineIcon from '@mui/icons-material/DriveFileRenameOutline';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import type { DashboardLayout, UserDashboard } from '@/api/types';
import type { DashboardChange, DashboardChangeResult } from '@/api/endpoints/dashboards';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import DashboardManageMenu, { type ManageAction } from '@/components/dashboard/DashboardManageMenu';
import { DASHBOARD_STARTS, type DashboardStart } from '@/config/dashboardStarts';
import { useNotification } from '@/hooks/useNotification';
import {
  DEFAULT_DASHBOARD_PATH,
  MAX_DASHBOARDS,
  MAX_VIEWS,
  copyName,
  dashboardName,
  dashboardPath,
  viewName,
} from '@/lib/dashboardAddress';
import { dashboardChangeErrorKey, dashboardSaveErrorKey } from '@/lib/dashboardErrors';
import { useAppDispatch } from '@/store/hooks';
import { changeDashboards, saveDashboardLayout, type ShownDashboardView } from '@/store/slices/dashboardsSlice';

const DashboardNameDialog = lazy(() => import('@/components/dashboard/DashboardNameDialog'));

/** What the tabs switch; a tab names it, and is its name. */
export const DASHBOARD_PANEL_ID = 'dashboard-view-panel';
export const dashboardTabId = (viewId: string) => `dashboard-tab-${viewId}`;

/** A tab is a link, which the browser follows on Enter; a tab answers to the space bar too. */
const openOnSpace = (event: KeyboardEvent<HTMLElement>) => {
  if (event.key !== ' ') return;
  event.preventDefault();
  event.currentTarget.click();
};

/** *list* with the item at *index* moved by one. */
function moved<Item>(list: Item[], index: number, by: -1 | 1): Item[] {
  const next = [...list];
  [next[index], next[index + by]] = [next[index + by], next[index]];
  return next;
}

type Scope = 'dashboard' | 'view';

interface ChangeOutcome {
  message: string;
  /** Where the page goes then; without it, it stays. */
  goTo?: (result: DashboardChangeResult) => string;
}

/**
 * REQ-045 §3.10 — which dashboard and which of its views, each choice an address of its own, and the two menus that
 * manage them at every width.
 */
export default function DashboardViewNav({
  shown,
  dashboards,
  levelDefault,
  locked,
  onLeaving,
  focusTitle,
}: {
  shown: ShownDashboardView;
  dashboards: UserDashboard[];
  /** The experience level's default layout: one of the starts of a new dashboard. */
  levelDefault: DashboardLayout;
  /** An edit session is open: nothing is managed then, only looked at (§3.8). */
  locked: boolean;
  /** Called before the shown view may vanish by the user's own doing, and with `false` if it did not. */
  onLeaving: (leaving: boolean) => void;
  focusTitle: () => void;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const dispatch = useAppDispatch();
  const notification = useNotification();
  const [dialog, setDialog] = useState<{ scope: Scope; step: 'create' | 'rename' | 'reset' | 'delete' } | null>(null);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const { dashboard, view } = shown;
  const { views } = dashboard;
  const viewKey = `${dashboard.key}/${view.view_id}`;
  const names = { dashboard: dashboardName(t, dashboard), view: viewName(t, dashboard, view) };

  // UI-NFR-002 — after another view took the place of the shown one, the focus goes to it: its tab, or the title when
  // it has none. Otherwise it returns to the menu button by itself.
  const selectedTab = useRef<HTMLAnchorElement>(null);
  const leftView = useRef<string | null>(null);
  useEffect(() => {
    if (dialog !== null || leftView.current === null || leftView.current === viewKey) return;
    leftView.current = null;
    if (selectedTab.current) selectedTab.current.focus();
    else focusTitle();
  }, [dialog, viewKey, focusTitle]);

  /** Resolves to whether it was done. A failure is told, and what is stored is shown (`changeDashboards`). */
  const apply = async (change: DashboardChange, { message, goTo }: ChangeOutcome): Promise<boolean> => {
    if (busyRef.current) return false;
    busyRef.current = true;
    setBusy(true);
    if (goTo) onLeaving(true);
    try {
      const result = await dispatch(changeDashboards(change)).unwrap();
      if (goTo) {
        const kept = change.type === 'reset' && result.dashboard?.views[0].view_id === view.view_id;
        if (!kept) leftView.current = viewKey;
        // Not a step back to an address that no longer exists.
        navigate(goTo(result), { replace: change.type.startsWith('delete') || change.type === 'reset' });
      }
      notification.success(message);
      return true;
    } catch (error) {
      if (goTo) onLeaving(false);
      notification.error(t(dashboardChangeErrorKey(error)));
      return false;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  const done = (key: string, name: string, values = {}) => t(`dashboard.views.done.${key}`, { name, ...values });
  const toDashboard = ({ dashboard: d }: DashboardChangeResult) => (d ? dashboardPath(d.key) : DEFAULT_DASHBOARD_PATH);
  /** The view the shown dashboard did not have before. */
  const toNewView = ({ dashboard: d }: DashboardChangeResult) =>
    dashboardPath(dashboard.key, d?.views.find((v) => !views.some((old) => old.view_id === v.view_id))?.view_id);

  const create = (scope: Scope, name: string, start: DashboardStart) => {
    const layout = DASHBOARD_STARTS.find(({ key }) => key === start)!.layout(levelDefault);
    return scope === 'dashboard'
      ? apply(
          { type: 'create', name, views: [{ name: null, layout }] },
          { message: done('created', name), goTo: toDashboard },
        )
      : apply(
          { type: 'createView', key: dashboard.key, view: { name, layout } },
          { message: done('created', name), goTo: toNewView },
        );
  };

  const rename = (scope: Scope, name: string) =>
    apply(
      scope === 'dashboard'
        ? { type: 'update', key: dashboard.key, name }
        : {
            type: 'update',
            key: dashboard.key,
            views: views.map((v) => ({ view_id: v.view_id, name: v === view ? name : v.name })),
          },
      { message: done('renamed', name) },
    );

  const duplicate = (scope: Scope) => {
    const name = copyName(t, names[scope]);
    return scope === 'dashboard'
      ? apply({ type: 'duplicate', key: dashboard.key, name }, { message: done('created', name), goTo: toDashboard })
      : apply(
          { type: 'duplicateView', key: dashboard.key, viewId: view.view_id, name },
          { message: done('created', name), goTo: toNewView },
        );
  };

  const move = (scope: Scope, index: number, by: -1 | 1) => {
    const position = { position: index + by + 1, total: scope === 'dashboard' ? dashboards.length : views.length };
    const message = done('moved', names[scope], position);
    if (scope === 'dashboard') {
      return apply({ type: 'order', keys: moved(dashboards, index, by).map((d) => d.key) }, { message });
    }
    // The address without a view means the first one, which may be another one in a moment.
    navigate(dashboardPath(dashboard.key, view.view_id), { replace: true });
    // A view without a name is called by its position, and would change its name with it.
    const named = views.map((v) => ({ view_id: v.view_id, name: viewName(t, dashboard, v) }));
    const order = moved(named, index, by);
    return apply({ type: 'update', key: dashboard.key, views: order }, { message });
  };

  const reset = async (scope: Scope) => {
    if (scope === 'dashboard') {
      await apply(
        { type: 'reset', key: dashboard.key },
        { message: done('reset', names.dashboard), goTo: toDashboard },
      );
      return;
    }
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    try {
      await dispatch(
        saveDashboardLayout({ layout: null, dashboardKey: dashboard.key, viewId: view.view_id }),
      ).unwrap();
      notification.success(done('reset', names.view));
    } catch (error) {
      notification.error(t(dashboardSaveErrorKey(error)));
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  const remove = (scope: Scope) =>
    scope === 'dashboard'
      ? apply(
          { type: 'delete', key: dashboard.key },
          { message: done('deleted', names.dashboard), goTo: () => DEFAULT_DASHBOARD_PATH },
        )
      : apply(
          { type: 'deleteView', key: dashboard.key, viewId: view.view_id },
          { message: done('deleted', names.view), goTo: toDashboard },
        );

  const actionsOf = (scope: Scope): ManageAction[] => {
    const isDashboard = scope === 'dashboard';
    const index = isDashboard ? dashboards.indexOf(dashboard) : views.indexOf(view);
    const count = isDashboard ? dashboards.length : views.length;
    const max = isDashboard ? MAX_DASHBOARDS : MAX_VIEWS;
    const full = count >= max ? t(`dashboard.views.limit.${scope}`, { max }) : undefined;
    const open = (step: 'create' | 'rename' | 'reset' | 'delete') => () => setDialog({ scope, step });
    return [
      {
        key: 'create',
        label: t(`dashboard.views.create.${scope}`),
        icon: <AddIcon fontSize="small" />,
        blocked: full,
        run: open('create'),
      },
      {
        key: 'rename',
        label: t('dashboard.views.rename'),
        icon: <DriveFileRenameOutlineIcon fontSize="small" />,
        run: open('rename'),
      },
      {
        key: 'duplicate',
        label: t('dashboard.views.duplicate'),
        icon: <ContentCopyIcon fontSize="small" />,
        blocked: full,
        run: () => void duplicate(scope),
      },
      ...(isDashboard && !dashboard.is_default
        ? [
            {
              key: 'default',
              label: t('dashboard.views.setDefault'),
              icon: <StarBorderIcon fontSize="small" />,
              run: () =>
                void apply(
                  { type: 'update', key: dashboard.key, isDefault: true },
                  { message: done('default', names.dashboard) },
                ),
            },
          ]
        : []),
      {
        key: 'forward',
        label: t('dashboard.views.forward'),
        icon: <ArrowBackIcon fontSize="small" />,
        disabled: index === 0,
        run: () => void move(scope, index, -1),
      },
      {
        key: 'back',
        label: t('dashboard.views.back'),
        icon: <ArrowForwardIcon fontSize="small" />,
        disabled: index === count - 1,
        run: () => void move(scope, index, 1),
      },
      {
        key: 'reset',
        label: t('dashboard.views.reset'),
        icon: <RestartAltIcon fontSize="small" />,
        run: open('reset'),
      },
      ...(count > 1
        ? [
            {
              key: 'delete',
              label: t('common.delete'),
              icon: <DeleteIcon fontSize="small" />,
              destructive: true,
              run: open('delete'),
            },
          ]
        : []),
    ];
  };

  const close = () => setDialog(null);
  const closeWhen = async (outcome: Promise<boolean>) => {
    if (await outcome) close();
  };
  const otherViews = views.length - 1;
  const confirmMessage = ({ scope, step }: NonNullable<typeof dialog>) => {
    const name = names[scope];
    if (step === 'delete') {
      return scope === 'dashboard'
        ? t('dashboard.views.confirm.deleteDashboard', { name, count: views.length })
        : t('dashboard.views.confirm.deleteView', { name });
    }
    return scope === 'dashboard' && otherViews > 0
      ? t('dashboard.views.confirm.resetDashboard', { name, count: otherViews })
      : t('dashboard.views.confirm.reset', { name });
  };

  return (
    <Box sx={{ mb: 2 }}>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
        {dashboards.length > 1 && (
          <TextField
            select
            size="small"
            label={t('dashboard.views.dashboard')}
            value={dashboard.key}
            onChange={({ target }) => navigate(dashboardPath(target.value))}
            sx={{ flex: '1 1 200px', maxWidth: 360, minWidth: 0, '& .MuiInputBase-root': { minHeight: 48 } }}
            data-testid="dashboard-select"
          >
            {dashboards.map((d) => (
              <MenuItem key={d.key} value={d.key} sx={{ minHeight: 48, whiteSpace: 'normal' }}>
                {dashboardName(t, d)}
              </MenuItem>
            ))}
          </TextField>
        )}
        {(['dashboard', 'view'] as const).map((scope) => (
          <DashboardManageMenu
            key={scope}
            scope={scope}
            label={t(`dashboard.views.${scope}`)}
            name={names[scope]}
            actions={actionsOf(scope)}
            disabled={locked}
          />
        ))}
      </Box>
      {views.length > 1 && (
        <Tabs
          value={view.view_id}
          variant="scrollable"
          allowScrollButtonsMobile
          aria-label={t('dashboard.views.tabs')}
          sx={{ mt: 1, borderBottom: 1, borderColor: 'divider' }}
          data-testid="dashboard-tabs"
        >
          {views.map((v) => (
            <Tab
              key={v.view_id}
              ref={v === view ? selectedTab : undefined}
              id={dashboardTabId(v.view_id)}
              value={v.view_id}
              label={viewName(t, dashboard, v)}
              component={RouterLink}
              to={dashboardPath(dashboard.key, v.view_id)}
              onKeyDown={openOnSpace}
              aria-controls={v === view ? DASHBOARD_PANEL_ID : undefined}
              sx={{ minHeight: 48, textTransform: 'none' }}
            />
          ))}
        </Tabs>
      )}

      {dialog && (dialog.step === 'create' || dialog.step === 'rename') && (
        <Suspense fallback={null}>
          <DashboardNameDialog
            title={t(`dashboard.views.${dialog.step === 'create' ? 'create' : 'renameTitle'}.${dialog.scope}`)}
            name={
              dialog.step === 'rename'
                ? names[dialog.scope]
                : dialog.scope === 'dashboard'
                  ? t('dashboard.views.newDashboard', { number: dashboards.length + 1 })
                  : t('dashboard.views.unnamedView', { number: views.length + 1 })
            }
            withStart={dialog.step === 'create'}
            saving={busy}
            onClose={close}
            onSubmit={(name, start) =>
              void closeWhen(dialog.step === 'create' ? create(dialog.scope, name, start) : rename(dialog.scope, name))
            }
          />
        </Suspense>
      )}
      {dialog && (dialog.step === 'reset' || dialog.step === 'delete') && (
        <ConfirmDialog
          open
          destructive
          title={t(`dashboard.views.${dialog.step}Title.${dialog.scope}`)}
          message={confirmMessage(dialog)}
          confirmLabel={dialog.step === 'delete' ? t('common.delete') : t('dashboard.views.reset')}
          loading={busy}
          onConfirm={() => void (dialog.step === 'delete' ? remove(dialog.scope) : reset(dialog.scope)).then(close)}
          onCancel={close}
        />
      )}
    </Box>
  );
}
