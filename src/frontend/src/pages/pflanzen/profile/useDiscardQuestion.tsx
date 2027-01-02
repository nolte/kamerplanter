import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import ConfirmDialog from '@/components/common/ConfirmDialog';
import { useReportUnsavedInput } from '@/kiosk/kioskSession';

interface DiscardQuestion {
  /** Runs `leave`, after asking when there is input that would be lost (UI-NFR-008). */
  leaving: (leave: () => void) => void;
  /** To be rendered by whoever uses this. */
  question: ReactNode;
}

/** What `FormDialog` does for a react-hook-form, for the steps and dialogs of this tab that are none. */
export function useDiscardQuestion(dirty: boolean): DiscardQuestion {
  const { t } = useTranslation();
  const [leave, setLeave] = useState<(() => void) | null>(null);
  useReportUnsavedInput(dirty);

  const leaving = useCallback(
    (then: () => void) => {
      if (dirty) setLeave(() => then);
      else then();
    },
    [dirty],
  );

  return useMemo(
    () => ({
      leaving,
      question: (
        <ConfirmDialog
          open={leave !== null}
          title={t('common.discardChangesTitle')}
          message={t('common.discardChangesMessage')}
          confirmLabel={t('common.discardChangesConfirm')}
          destructive
          onConfirm={() => {
            setLeave(null);
            leave?.();
          }}
          onCancel={() => setLeave(null)}
        />
      ),
    }),
    [leave, leaving, t],
  );
}
