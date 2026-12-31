import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import AddIcon from '@mui/icons-material/Add';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import ArrowDownwardIcon from '@mui/icons-material/ArrowDownward';
import ArrowForwardIcon from '@mui/icons-material/ArrowForward';
import ArrowUpwardIcon from '@mui/icons-material/ArrowUpward';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import DeleteIcon from '@mui/icons-material/Delete';
import DriveFileRenameOutlineIcon from '@mui/icons-material/DriveFileRenameOutline';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import Typography from '@mui/material/Typography';
import type { DashboardLayout, UserDashboard } from '@/api/types';
import type { DashboardChange, DashboardChangeResult } from '@/api/endpoints/dashboards';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import DashboardManageMenu, { type ManageAction } from '@/components/dashboard/DashboardManageMenu';
import { DASHBOARD_STARTS, type DashboardStart } from '@/config/dashboardStarts';
import { DASHBOARD_TEMPLATES, freeName, resolveTemplate } from '@/config/dashboardTemplates';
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
import { useAppDispatch, useAppSelector } from '@/store/hooks';
import { fetchWidgetCatalog } from '@/store/slices/dashboardSlice';
import { changeDashboards, saveDashboardLayout, type ShownDashboardView } from '@/store/slices/dashboardsSlice';

const DashboardNameDialog = lazy(() => import('@/components/dashboard/DashboardNameDialog'));

/** *list* with the item at *index* moved by one. */
function moved<Item>(list: Item[], index: number, by: -1 | 1): Item[] {
  const next = [...list];
  [next[index], next[index + by]] = [next[index + by], next[index]];
  return next;
}

type Scope = 'dashboard' | 'view';

interface OpenDialog {
  scope: Scope;
  step: 'create' | 'rename' | 'reset' | 'delete';
  /** What it was opened for (`targetOf`), and what that was called. */
  target: string | null;
  name: string;
}

interface ChangeOutcome {
  message: string;
  /** Where the page goes then; without it, it stays. */
  goTo?: (result: DashboardChangeResult) => string;
}

/**
 * REQ-045 §3.10 — the two menus that manage dashboards and views, at every width. A chunk of its own: looking at a
 * dashboard does not need it (UI-NFR-003 R-028).
 */
export default function DashboardManagement({
  shown,
  dashboards,
  levelDefault,
  unavailableReason,
  locked,
  onLeaving,
  focusShown,
}: {
  shown: ShownDashboardView;
  dashboards: UserDashboard[];
  /** The experience level's default layout: one of the starts of a new dashboard. */
  levelDefault: DashboardLayout;
  /** Why a widget is not available, and whether for a template, which the experience level does not narrow. */
  unavailableReason: (widgetKey: string, atEveryLevel: boolean) => string | null;
  /** An edit session is open: nothing is managed then, only looked at (§3.8). */
  locked: boolean;
  /** Called before the shown view may vanish by the user's own doing, and with `false` if it did not. */
  onLeaving: (leaving: boolean) => void;
  /** Puts the focus on the shown view. */
  focusShown: () => void;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const dispatch = useAppDispatch();
  const notification = useNotification();
  // Which widgets there are: a template could not say before what it leaves out.
  const catalogStatus = useAppSelector(({ dashboard: { catalogLoaded, loading, error } }) => {
    if (catalogLoaded) return 'ready';
    return error && !loading ? 'failed' : 'loading';
  });
  const [dialog, setDialog] = useState<OpenDialog | null>(null);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const { dashboard, view } = shown;
  const { views } = dashboard;
  const viewKey = `${dashboard.key}/${view.view_id}`;
  const names = { dashboard: dashboardName(t, dashboard), view: viewName(t, dashboard, view) };

  /** What a dialog acts on. A new dashboard belongs to nothing that is there. */
  const targetOf = (scope: Scope, step: OpenDialog['step']) => {
    if (step === 'create') return scope === 'dashboard' ? null : dashboard.key;
    return scope === 'dashboard' ? dashboard.key : viewKey;
  };
  // Something else is shown than what the dialog was opened for: it was deleted elsewhere, or the user went back. Its next
  // "Save" would be a change to this one. While its own change is on the way, that change may be the reason.
  const orphaned = dialog !== null && !busy && targetOf(dialog.scope, dialog.step) !== dialog.target;
  useEffect(() => {
    if (!orphaned || dialog === null) return;
    const { target } = dialog;
    const isThere = dashboards.some(
      (d) => d.key === target || d.views.some((v) => `${d.key}/${v.view_id}` === target),
    );
    if (!isThere) notification.warning(t('dashboard.views.dialogClosed', { name: dialog.name }));
    setDialog(null);
  }, [orphaned, dialog, dashboards, notification, t]);
  const openDialog = orphaned ? null : dialog;

  /** The end of a change made from a dialog, which stays open only to try the same name again. */
  const finish = (succeeded: boolean) => {
    busyRef.current = false;
    setBusy(false);
    const canRetry = dialog?.step === 'create' || dialog?.step === 'rename';
    // Not one opened meanwhile, over a change from the menu.
    if (succeeded || !canRetry) setDialog((current) => (current === dialog ? null : current));
  };

  // UI-NFR-002 — after another view took the place of the shown one, the focus goes to it. Otherwise it returns to the
  // menu button by itself.
  const leftView = useRef<string | null>(null);
  useEffect(() => {
    if (dialog !== null || leftView.current === null || leftView.current === viewKey) return;
    leftView.current = null;
    focusShown();
  }, [dialog, viewKey, focusShown]);

  /** A failure is told, and what is stored is shown (`changeDashboards`). */
  const apply = async (change: DashboardChange, { message, goTo }: ChangeOutcome): Promise<void> => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    // Only these take away what is shown.
    const leaves = change.type.startsWith('delete') || change.type === 'reset';
    if (leaves) onLeaving(true);
    let succeeded = false;
    try {
      const result = await dispatch(changeDashboards(change)).unwrap();
      if (goTo) {
        const kept = change.type === 'reset' && result.dashboard?.views[0].view_id === view.view_id;
        if (!kept) leftView.current = viewKey;
        // Not a step back to an address that no longer exists.
        navigate(goTo(result), { replace: leaves });
      }
      notification.success(message);
      succeeded = true;
    } catch (error) {
      if (leaves) onLeaving(false);
      notification.error(t(dashboardChangeErrorKey(error)));
    } finally {
      finish(succeeded);
    }
  };

  const done = (key: string, name: string, values = {}) => t(`dashboard.views.done.${key}`, { name, ...values });
  const toDashboard = ({ dashboard: d }: DashboardChangeResult) => (d ? dashboardPath(d.key) : DEFAULT_DASHBOARD_PATH);
  /** The view the shown dashboard did not have before. */
  const toNewView = ({ dashboard: d }: DashboardChangeResult) =>
    dashboardPath(dashboard.key, d?.views.find((v) => !views.some((old) => old.view_id === v.view_id))?.view_id);

  const templateOf = (start: DashboardStart) => {
    const template = DASHBOARD_TEMPLATES.find(({ key }) => key === start);
    return template && resolveTemplate(template, (key) => unavailableReason(key, true));
  };

  /** What a new dashboard is called until the user names it. */
  const suggestedName = (start: DashboardStart) =>
    DASHBOARD_TEMPLATES.some(({ key }) => key === start)
      ? freeName(
          t(`dashboard.views.starts.${start}.label`),
          dashboards.map((d) => d.name),
        )
      : t('dashboard.views.newDashboard', { number: dashboards.length + 1 });

  const create = (scope: Scope, name: string, start: DashboardStart) => {
    const layout =
      templateOf(start)?.layout ?? DASHBOARD_STARTS.find(({ key }) => key === start)!.layout(levelDefault);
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
      finish(true);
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
    const open = (step: OpenDialog['step']) => () =>
      setDialog({ scope, step, target: targetOf(scope, step), name: names[scope] });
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
        label: t(`dashboard.views.forward.${scope}`),
        icon: isDashboard ? <ArrowUpwardIcon fontSize="small" /> : <ArrowBackIcon fontSize="small" />,
        disabled: index === 0,
        run: () => void move(scope, index, -1),
      },
      {
        key: 'back',
        label: t(`dashboard.views.back.${scope}`),
        icon: isDashboard ? <ArrowDownwardIcon fontSize="small" /> : <ArrowForwardIcon fontSize="small" />,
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
  const otherViews = views.length - 1;
  const confirmMessage = ({ scope, step }: OpenDialog) => {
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
    <>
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
      {locked && (
        <Typography variant="body2" color="text.secondary">
          {t('dashboard.views.locked')}
        </Typography>
      )}
      {openDialog && (openDialog.step === 'create' || openDialog.step === 'rename') && (
        <Suspense fallback={null}>
          <DashboardNameDialog
            title={t(`dashboard.views.${openDialog.step === 'create' ? 'create' : 'renameTitle'}.${openDialog.scope}`)}
            name={
              openDialog.step === 'rename'
                ? names[openDialog.scope]
                : openDialog.scope === 'dashboard'
                  ? suggestedName('default')
                  : t('dashboard.views.unnamedView', { number: views.length + 1 })
            }
            withStart={openDialog.step === 'create'}
            templates={
              openDialog.scope === 'dashboard'
                ? {
                    suggestedName,
                    leftOut: (start) => templateOf(start)?.leftOut ?? [],
                    status: catalogStatus,
                    onRetry: () => void dispatch(fetchWidgetCatalog()),
                  }
                : undefined
            }
            saving={busy}
            onClose={close}
            onSubmit={(name, start) =>
              void (openDialog.step === 'create' ? create(openDialog.scope, name, start) : rename(openDialog.scope, name))
            }
          />
        </Suspense>
      )}
      {openDialog && (openDialog.step === 'reset' || openDialog.step === 'delete') && (
        <ConfirmDialog
          open
          destructive
          title={t(`dashboard.views.${openDialog.step}Title.${openDialog.scope}`)}
          message={confirmMessage(openDialog)}
          confirmLabel={openDialog.step === 'delete' ? t('common.delete') : t('dashboard.views.reset')}
          loading={busy}
          onConfirm={() => void (openDialog.step === 'delete' ? remove(openDialog.scope) : reset(openDialog.scope))}
          onCancel={close}
        />
      )}
    </>
  );
}
