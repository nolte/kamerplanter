import { useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import axios from 'axios';
import { isApiError } from '@/api/errors';
import { useApiError, type FieldViolationHandler } from './useApiError';
import { useNotification } from './useNotification';

/** Whether the request may have been carried out all the same: only its answer is missing. */
function isUnanswered(error: unknown): boolean {
  // Without the error envelope a 5xx comes from the proxy, which gave up waiting for the backend.
  return axios.isAxiosError(error) && (error.response?.status ?? 500) >= 500;
}

/**
 * {@link useApiError} for confirming the watering of a whole run, which is stored completely or not at all (#3493).
 *
 * A day can be confirmed any number of times, so a text may ask to repeat only when nothing was stored; without an
 * answer the user has to look first.
 */
export function useRunWateringError() {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError: handleApiError } = useApiError();

  const handleError = useCallback(
    (error: unknown, applyFieldViolation?: FieldViolationHandler) => {
      const code = isApiError(error) ? error.errorCode : null;
      if (code === 'WRITE_CONFLICT') notification.error(t('pages.wateringSchedule.confirmConflict'));
      else if (code === 'TRANSACTION_TIME_BUDGET_EXCEEDED') notification.error(t('pages.wateringSchedule.confirmTooLong'));
      else if (isUnanswered(error)) notification.error(t('pages.wateringSchedule.confirmUnanswered'));
      else handleApiError(error, applyFieldViolation);
    },
    [t, notification, handleApiError],
  );

  return useMemo(() => ({ handleError }), [handleError]);
}
