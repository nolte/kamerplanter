import { useCallback, useMemo, useSyncExternalStore } from 'react';
import { useTranslation } from 'react-i18next';
import { isApiError, isStateConflict } from '@/api/errors';
import { usePendingWidget } from '@/components/dashboard/DashboardDataContext';
import { useApiError } from '@/hooks/useApiError';
import { useNotification } from '@/hooks/useNotification';
import {
  busyWidgetActions,
  refreshWidgetData,
  retryWidgetData,
  runWidgetAction,
  subscribeWidgetActions,
  subscribeWidgetData,
  widgetDataSnapshot,
  type WidgetData,
} from '@/lib/widgetDataStore';
import { useAppSelector } from '@/store/hooks';

interface WidgetDataResult<T> extends WidgetData<T> {
  retry: () => void;
}

/**
 * The data of one self-loading widget instance (REQ-009 §1.8). `params` are its settings; instances of the same
 * widget with the same settings share one request.
 */
export function useWidgetData<P extends object, T>(
  widgetKey: string,
  params: P,
  load: (params: P) => Promise<T>,
): WidgetDataResult<T> {
  const { i18n } = useTranslation();
  const tenant = useAppSelector((s) => s.tenants.activeTenant?.slug ?? '');
  const question = JSON.stringify(params);
  const key = [widgetKey, tenant, i18n.language, question].join('|');

  const subscribe = useCallback(
    (listener: () => void) => subscribeWidgetData(key, () => load(JSON.parse(question) as P), listener),
    [key, question, load],
  );
  const state = useSyncExternalStore(subscribe, () => widgetDataSnapshot(key)) as WidgetData<T>;
  usePendingWidget(widgetKey, state.loading);

  const retry = useCallback(() => retryWidgetData(key), [key]);
  return useMemo(() => ({ ...state, retry }), [state, retry]);
}

interface WidgetActions {
  isBusy: (id: string) => boolean;
  /** Run `action`, tell its outcome and load every widget again. `button` is what the user pressed. */
  run: (id: string, action: () => Promise<unknown>, done: string, button: HTMLElement) => Promise<void>;
}

/**
 * Actions of the widgets. One already answered elsewhere (409) or on something deleted (404) is no error for the
 * user: it is told as a notice, and the widgets show what is left.
 */
export function useWidgetActions(): WidgetActions {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError } = useApiError();
  const busy = useSyncExternalStore(subscribeWidgetActions, busyWidgetActions);

  const run = useCallback(
    async (id: string, action: () => Promise<unknown>, done: string, button: HTMLElement) => {
      const list = button.closest<HTMLElement>('[data-widget-body]');
      await runWidgetAction(id, async () => {
        try {
          await action();
          notification.success(done);
        } catch (error) {
          if (!isStateConflict(error) && !(isApiError(error) && error.statusCode === 404)) {
            handleError(error);
            return;
          }
          notification.info(t('dashboard.widgets.shared.alreadyDone'));
        }
        await refreshWidgetData();
      });
      // The button was disabled meanwhile, or its row is gone, and the focus with it: a keyboard user goes on at the
      // button or in the list, not at the top of the page.
      setTimeout(() => {
        if (document.activeElement === document.body) (button.isConnected ? button : list)?.focus();
      });
    },
    [handleError, notification, t],
  );

  return useMemo(() => ({ isBusy: (id: string) => busy.has(id), run }), [busy, run]);
}
