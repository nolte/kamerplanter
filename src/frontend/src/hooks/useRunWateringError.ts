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
 * A repeat carries the id of the first attempt ({@link useClientEventIds}), so without an answer the user simply
 * confirms again. With changed amounts the server says that the first ones are stored. `lostBefore` says that the answer
 * to an earlier attempt was lost.
 */
export function useRunWateringError() {
  const { t } = useTranslation();
  const notification = useNotification();
  const { handleError: handleApiError } = useApiError();

  const handleError = useCallback(
    (error: unknown, lostBefore: boolean, applyFieldViolation?: FieldViolationHandler) => {
      const code = isApiError(error) ? error.errorCode : null;
      if (lostBefore && (code === 'WRITE_CONFLICT' || code === 'TRANSACTION_TIME_BUDGET_EXCEEDED')) {
        // This request stored nothing, but the one before it may still be at it.
        notification.error(t('pages.wateringSchedule.confirmStillOpen'));
      } else if (code === 'WRITE_CONFLICT') notification.error(t('pages.wateringSchedule.confirmConflict'));
      else if (code === 'client_event.payload_mismatch') notification.error(t('pages.wateringSchedule.confirmStoredBefore'));
      else if (code === 'TRANSACTION_TIME_BUDGET_EXCEEDED') notification.error(t('pages.wateringSchedule.confirmTooLong'));
      else if (isUnanswered(error)) notification.error(t('pages.wateringSchedule.confirmUnanswered'));
      else handleApiError(error, applyFieldViolation);
    },
    [t, notification, handleApiError],
  );

  return useMemo(() => ({ handleError }), [handleError]);
}
